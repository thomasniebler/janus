"""Service for processing incoming emails and determining their priority."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING, Any, Protocol

import re2
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from janus import (
    agent_runtime,
    config,
    database,
    event_logger,
    llm_service,
    models,
    planner_service,
    time_utils,
    trigger_definition_service,
    trigger_event_filters,
)
from janus.capability_profile import user_connected_capabilities
from janus.mail import conversations
from janus.mail import corrections as mail_corrections
from janus.mail import reading as mail_reading
from janus.mail import signals as mail_signals
from janus.mail.incoming_mail import IncomingMail, MailAttachment
from janus.services import knowledge_sources
from janus.services.character_state_service import prompt_character
from janus.services.email_service import EmailService
from janus.services.local_planner_service import LocalPlannerService
from janus.services.topic_service import TopicService
from janus.trigger_events import TriggerEvent

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from janus.runtime_adapter import PreparedStep

logger = logging.getLogger(__name__)


class _Pattern(Protocol):
    """What the processor uses of a compiled re2 pattern."""

    def search(self, text: str) -> object | None: ...


def _compile_regex(pattern: str, *, case_sensitive: bool = True) -> _Pattern:
    """Compiles a regex with re2's options-based API."""
    options = re2.Options()
    options.case_sensitive = case_sensitive
    compiled: _Pattern = re2.compile(pattern, options=options)
    return compiled


def validate_regex(pattern: str) -> bool:
    """Returns whether a rule pattern can be compiled by re2."""
    try:
        _compile_regex(pattern)
    except Exception:
        return False
    return True


#: What follows a stored mail, each with the component its failure is logged under and the wording of that entry.
_FOLLOW_UPS = {
    "attachments": ("KnowledgeSources", "stage attachments of"),
    "reminders": ("ReminderService", "capture reminders for"),
    "topics": ("TopicService", "capture topics for"),
    "planner suggestions": ("LocalPlannerService", "capture planner suggestions for"),
}

#: Reasoning stored on an email that waits for its ``mail.received`` trigger run.
PENDING_TRIGGER_PROCESSING_REASON = "Waiting for Janus mail processing"


class EmailProcessor:
    """Processor for categorizing and saving incoming emails."""

    def __init__(self, db: Session | None = None) -> None:
        """Initializes the EmailProcessor.

        Args:
            db (Session, optional): A database session. Defaults to a new SessionLocal.
        """
        self.db = db or database.SessionLocal()
        self.llm: llm_service.LLMService | None = None
        self.planner: planner_service.PlannerService | None = None
        self.local_planner: LocalPlannerService | None = None
        self._mail_ingestion_guidance_by_user: dict[int, str] = {}

    def _get_llm(self) -> llm_service.LLMService:
        """Creates the LLM service lazily so regex-only paths stay offline-safe."""
        if self.llm is None:
            self.llm = llm_service.small_job_service()
        return self.llm

    def _get_planner(self) -> planner_service.PlannerService:
        """Creates the planner service lazily for LLM-backed classification paths."""
        if self.planner is None:
            self.planner = planner_service.PlannerService(self.db)
        return self.planner

    def _get_local_planner(self) -> LocalPlannerService:
        """Creates the local planner service lazily for planner-aware ingestion."""
        if self.local_planner is None:
            self.local_planner = LocalPlannerService(self.db)
        return self.local_planner

    def _resolve_user_id(self, account_id: int) -> int | None:
        """Resolve the owning user for an incoming email when possible."""
        account = self.db.get(models.EmailAccount, account_id)
        if account is not None and account.user_id is not None:
            return int(account.user_id)
        # Mail of a mailbox without an owner belongs to the first user, like the rest of background mail work.
        return self.db.execute(select(models.User.id).order_by(models.User.id.asc()).limit(1)).scalar_one_or_none()

    def _get_mail_ingestion_guidance(self, user_id: int | None) -> str | None:
        """Return classifier guidance from the owning user's character constitution and the skill library.

        Sourced from ``janus.character`` (JAN-201). Cached per user for the lifetime of this processor. Returns
        ``None`` (built-in classifier only) when no owning user resolves.
        """
        if user_id is None:
            return None
        if user_id not in self._mail_ingestion_guidance_by_user:
            constitution, character_state = prompt_character(self.db, user_id)
            self._mail_ingestion_guidance_by_user[user_id] = agent_runtime.build_janus_mail_ingestion_guidance(
                constitution, agent_runtime.load_skill_library(self.db), character_state=character_state
            )
        return self._mail_ingestion_guidance_by_user[user_id]

    def _prepare_ingestion_runtime_step(self, mail: IncomingMail, user_id: int | None) -> PreparedStep | None:
        """Authorize the plan-driven runtime step backing this classification decision.

        Mail ingestion keeps regex rules as its fast path (see ``process_email``
        docstring); this only runs for the LLM judgment-call fallback so that
        fallback shares the same registry/adapter, capability gating, and
        auditable denial trail as chat and briefing (JAN-164). It intentionally
        does not change what ``classify_email`` does today -- it authorizes and
        records the bounded ingestion toolset the runtime allows, which is the
        seam later ingestion tool-calls (e.g. "look up planner context") can use.
        """
        if user_id is None:
            return None
        user = self.db.get(models.User, user_id)
        if user is None:
            return None
        # Imported lazily: the runtime adapter builds the tool registry, whose
        # rule toolbox imports this module.
        from janus.runtime_adapter import RuntimeAdapter

        adapter = RuntimeAdapter(self.db, user)
        registry_entries = adapter.registry.entries()
        requested_tool_ids = tuple(entry.id for entry in registry_entries)
        granted_capabilities = user_connected_capabilities(self.db, user)
        subject = mail.subject.strip() or "(no subject)"
        task_id = f"ingestion-{mail.message_id or subject}"[:200]
        try:
            return adapter.prepare_step(
                task_id=task_id,
                objective=f"Classify email: {subject}",
                requested_tool_ids=requested_tool_ids,
                task_mode="ingestion",
                granted_capabilities=granted_capabilities,
                confirmed_tool_ids=frozenset(requested_tool_ids),
            )
        except ValueError:
            # A malformed task/step identity should never block classification.
            return None

    def process_email(self, mail: IncomingMail) -> models.EmailRecord:
        """Processes incoming email data, categorizes it, and saves to the database.

        Args:
            mail: The fetched mail to file.

        Returns:
            EmailRecord: The saved email record.
        """
        # Everything logged while filing this message belongs to the
        # account's owner (JAN-272); an unowned account logs system rows.
        with event_logger.owned_by(self._resolve_user_id(mail.account_id)):
            return self._process_email(mail)

    def _process_email(self, mail: IncomingMail) -> models.EmailRecord:
        """File one message; see :meth:`process_email`."""
        # Check if email already exists
        existing = self._stored(mail)
        if existing:
            return existing

        # Determine priority: rules -> signals -> one reading by the model -> default (DIGEST)
        priority = self._evaluate_rules(mail)
        signals = corrections = None
        if priority is None:
            account = self.db.get(models.EmailAccount, mail.account_id)
            signals = mail_signals.of(self.db, mail, account)
            corrections = mail_corrections.of(self.db, mail, account)
        # A sender the user keeps marking important is looked at, list headers or not.
        wanted = corrections is not None and corrections.wants_sender
        bulk_reason = (signals.digest_reason if signals is not None and not wanted else None) or None
        handed_over = self._hand_over_to_triggers(mail, priority, is_bulk=bulk_reason is not None)
        if handed_over is not None:
            return handed_over
        reasoning = "Matched user rule"
        confidence = models.ConfidenceLevel.HIGH
        reading: mail_reading.Reading | None = None
        around: dict[str, Any] = {}
        if bulk_reason is not None:
            priority, reasoning = models.Priority.DIGEST, bulk_reason
            confidence = models.ConfidenceLevel.MEDIUM
        elif priority not in {models.Priority.SPAM, models.Priority.IGNORE}:
            # One call says everything a model has to say about this mail; a rule's priority stays.
            reading, around = self._read(mail, signals, corrections)
            if priority is None and reading is not None:
                priority, reasoning, confidence = reading.priority, reading.reasoning, reading.confidence

        # Final fallback
        if priority is None:
            event_logger.log(
                models.EventType.INFO,
                "EmailProcessor",
                f"LLM did not classify email {mail.subject}. Defaulting to DIGEST.",
                {"email_subject": mail.subject, "email_sender": mail.sender},
            )
            priority = models.Priority.DIGEST
            reasoning = "Fallback default"
            confidence = models.ConfidenceLevel.LOW

        new_email = models.EmailRecord(
            message_id=mail.message_id,
            account_id=mail.account_id,
            imap_uid=mail.uid,
            graph_message_id=mail.graph_message_id,
            subject=mail.subject,
            sender=mail.sender,
            snippet=mail.snippet,
            body=mail.body or mail.snippet,
            priority=priority,
            reasoning=reasoning,
            classification_confidence=confidence,
            received_at=self._resolve_received_at(mail),
            conversation_key=conversations.key(mail.message_id, mail.headers, mail.provider_conversation),
            needs_reply=reading is not None and reading.needs_reply,
        )

        try:
            self.db.add(new_email)
            self.db.commit()
            self.db.refresh(new_email)
            self._stage_attachments(new_email, mail, self._resolve_user_id(mail.account_id))
            if reading is None:
                # Mail no model read (bulk, unwanted, or the model failed): only its place under topics that name it.
                self._follow_up("topics", new_email, self._file_by_topic_markers)
            else:
                found, db = reading, self.db
                self._follow_up("reminders", new_email, lambda email: mail_reading.store_reminders(db, email, found))
                self._follow_up("topics", new_email, lambda email: mail_reading.store_topics(db, email, found, around))
                self._follow_up(
                    "planner suggestions", new_email, lambda email: mail_reading.store_suggestions(db, email, found)
                )
            event_logger.log(
                models.EventType.SUCCESS,
                "EmailProcessor",
                f"Email {new_email.message_id} processed with priority {priority.value}.",
                {"subject": new_email.subject, "sender": new_email.sender, "reasoning": new_email.reasoning},
            )
            return new_email
        except IntegrityError as exc:
            self.db.rollback()
            existing = self._stored(mail)
            if existing is not None:
                return existing
            event_logger.log(
                models.EventType.ERROR,
                "EmailProcessor",
                f"Failed to save email {new_email.message_id} to database: {exc}",
                {"subject": new_email.subject, "sender": new_email.sender},
            )
            raise
        except Exception as e:
            self.db.rollback()
            event_logger.log(
                models.EventType.ERROR,
                "EmailProcessor",
                f"Failed to save email {new_email.message_id} to database: {e}",
                {"subject": new_email.subject, "sender": new_email.sender},
            )
            raise

    def _stored(self, mail: IncomingMail) -> models.EmailRecord | None:
        """The row this message already has in its own mailbox, if any.

        A message is the same one only within its account: the same Message-ID in another mailbox is that
        mailbox's own copy. A message without a Message-ID is known by its UID alone, never by the missing id.
        """
        in_account = self.db.query(models.EmailRecord).filter(models.EmailRecord.account_id == mail.account_id)
        if mail.uid is not None:
            existing = in_account.filter(models.EmailRecord.imap_uid == mail.uid).first()
            if existing is not None:
                return existing
        if mail.message_id:
            return in_account.filter(models.EmailRecord.message_id == mail.message_id).first()
        return None

    @staticmethod
    def _mail_event_id(mail: IncomingMail) -> str:
        """What makes a ``mail.received`` event of this message unique: its mailbox, then its id or UID."""
        return mail.stable_key

    def _hand_over_to_triggers(
        self, mail: IncomingMail, rule_priority: models.Priority | None, *, is_bulk: bool = False
    ) -> models.EmailRecord | None:
        """Store the email for ``mail.received`` trigger runs, or ``None`` to classify it synchronously."""
        owner_id = self._mail_event_owner(mail, rule_priority, is_bulk=is_bulk)
        if owner_id is None:
            return None
        return self._store_for_trigger_processing(mail, rule_priority, owner_id)

    def _mail_event_owner(
        self, mail: IncomingMail, rule_priority: models.Priority | None, *, is_bulk: bool = False
    ) -> int | None:
        """Return the owner whose ``mail.received`` triggers should process this email, if any (JAN-232).

        Event-driven processing needs the durable trigger worker and at least
        one enabled event definition for ``mail.received``; otherwise (and for
        emails a rule already filed as SPAM/IGNORE) the synchronous classifier
        below stays in charge, so mail is never left unprocessed.

        Bulk mail (``is_bulk``: the signals would file it without a model) starts no run of a
        definition that takes every mail; a definition whose own filter names it still gets it.
        """
        if rule_priority in {models.Priority.SPAM, models.Priority.IGNORE}:
            return None
        if not config.settings.runtime_trigger_worker_enabled:
            return None
        user_id = self._resolve_user_id(mail.account_id)
        if user_id is None:
            return None
        subscribed = (
            self.db.query(models.TriggerDefinition)
            .filter(
                models.TriggerDefinition.user_id == user_id,
                models.TriggerDefinition.enabled.is_(True),
                models.TriggerDefinition.kind == models.TriggerDefinitionKind.EVENT.value,
                models.TriggerDefinition.event_type == TriggerEvent.MAIL_RECEIVED.value,
            )
            .all()
        )
        # Only hand mail over when a definition will take it (JAN-363): mail every definition's
        # filter or rate limit turns away is classified here instead of waiting forever.
        data = self._mail_event_data(mail, rule_priority)
        takers = [d for d in subscribed if d.event_filter or not is_bulk]
        accepted = any(trigger_event_filters.admit(self.db, d, data, record=False) for d in takers)
        return user_id if accepted else None

    def _mail_event_data(
        self, mail: IncomingMail, rule_priority: models.Priority | None, email: models.EmailRecord | None = None
    ) -> dict[str, Any]:
        """The ``mail.received`` payload; before the email is stored, ``email_id`` is unknown."""
        account = email.account if email is not None else self.db.get(models.EmailAccount, mail.account_id)
        received_at = email.received_at if email is not None else self._resolve_received_at(mail)
        body = mail.body or mail.snippet or ""
        return {
            "email_id": email.id if email is not None else None,
            "account": account.email if account is not None else None,
            "from": mail.sender,
            "subject": mail.subject,
            "received_at": received_at.isoformat() if received_at else None,
            "priority_from_rule": rule_priority.value if rule_priority is not None else None,
            "body": body[:4000],
        }

    def _stage_attachments(self, email_record: models.EmailRecord, mail: IncomingMail, user_id: int | None) -> None:
        """Stages the email's attachments as knowledge sources (JAN-242); never fails the ingestion."""
        attachments = mail.attachments
        skipped = email_record.priority in (models.Priority.SPAM, models.Priority.IGNORE)
        if not attachments or user_id is None or skipped:
            return
        self._follow_up("attachments", email_record, lambda email: self._stage(email, attachments, user_id))

    def _stage(self, email: models.EmailRecord, attachments: tuple[MailAttachment, ...], user_id: int) -> None:
        for part, attachment in enumerate(attachments):
            knowledge_sources.stage_document(
                self.db,
                user_id=user_id,
                source_type=models.KnowledgeSourceType.EMAIL_ATTACHMENT,
                owner_id=email.id,
                part=part,
                filename=attachment.filename,
                mime_type=attachment.mime_type,
                data=attachment.data,
            )
        self.db.commit()

    def _file_by_topic_markers(self, email: models.EmailRecord) -> None:
        user_id = self._resolve_user_id(email.account_id) if email.account_id is not None else None
        if user_id is not None:
            TopicService(self.db).file_by_markers(email, user_id=user_id)
            self.db.commit()

    def _read(
        self,
        mail: IncomingMail,
        signals: mail_signals.MailSignals | None,
        corrections: mail_corrections.Corrections | None,
    ) -> tuple[mail_reading.Reading | None, dict[str, Any]]:
        """The model's one reading of a mail, with what it was shown; ``None`` when the model is unavailable."""
        event_logger.log(
            models.EventType.INFO,
            "EmailProcessor",
            f"Reading {mail.subject} with the model...",
            {"email_subject": mail.subject, "email_sender": mail.sender},
        )
        try:
            user_id = self._resolve_user_id(mail.account_id)
            planner_context = (
                self._get_local_planner().build_context_data(user_id)
                if user_id is not None
                else self._get_planner().get_context_data()
            )
            prepared_step = self._prepare_ingestion_runtime_step(mail, user_id)
            if prepared_step is not None and prepared_step.denials:
                event_logger.log(
                    models.EventType.INFO,
                    "EmailProcessor",
                    "Ingestion runtime step denied some tools for this classification.",
                    {
                        "task_id": prepared_step.task.task_id,
                        "denied": [
                            {"tool_id": denial.tool_id, "reason": denial.reason} for denial in prepared_step.denials
                        ],
                    },
                )
            around = mail_reading.context(self.db, user_id, mail, planner_context)
            guidance = self._get_mail_ingestion_guidance(user_id)
            reading = mail_reading.read(
                self._get_llm(), mail, around, signals=signals, corrections=corrections, guidance=guidance
            )
            return reading, around
        except Exception as exc:
            self.db.rollback()
            event_logger.log(
                models.EventType.ERROR,
                "EmailProcessor",
                f"LLM-backed classification unavailable: {exc}",
                {"email_subject": mail.subject, "email_sender": mail.sender, "error_type": type(exc).__name__},
            )
            return None, {}

    def _follow_up(self, step: str, email: models.EmailRecord, work: Callable[[models.EmailRecord], object]) -> None:
        """Run one follow-up of a stored mail. A failure is recorded with its step and error type; the mail stays."""
        component, wording = _FOLLOW_UPS[step]
        try:
            work(email)
        except Exception as exc:  # noqa: BLE001 - the edge of mail follow-ups: no failure may lose the stored mail
            self.db.rollback()
            event_logger.log(
                models.EventType.WARNING,
                component,
                f"Failed to {wording} email {email.message_id}: {exc}",
                {
                    "message_id": email.message_id,
                    "account_id": email.account_id,
                    "step": step,
                    "error_type": type(exc).__name__,
                },
            )

    def _store_for_trigger_processing(
        self, mail: IncomingMail, rule_priority: models.Priority | None, user_id: int
    ) -> models.EmailRecord | None:
        """Store the email and hand it to the owner's ``mail.received`` trigger definitions.

        Returns ``None`` when no definition took it after all: the pre-check in
        ``_mail_event_owner`` is a read, so a concurrent email can use up the last
        rate-limit slot first (JAN-363). The stored row is then removed and the
        caller classifies the email synchronously, so it never waits for a run
        that will not come.
        """
        pending = rule_priority is None
        new_email = models.EmailRecord(
            message_id=mail.message_id,
            account_id=mail.account_id,
            imap_uid=mail.uid,
            graph_message_id=mail.graph_message_id,
            subject=mail.subject,
            sender=mail.sender,
            snippet=mail.snippet,
            body=mail.body or mail.snippet,
            # Provisional until Janus classifies it with set_email_priority.
            priority=models.Priority.DIGEST if pending else rule_priority,
            reasoning=PENDING_TRIGGER_PROCESSING_REASON if pending else "Matched user rule",
            classification_confidence=models.ConfidenceLevel.LOW if pending else models.ConfidenceLevel.HIGH,
            received_at=self._resolve_received_at(mail),
            conversation_key=conversations.key(mail.message_id, mail.headers, mail.provider_conversation),
        )
        try:
            self.db.add(new_email)
            self.db.commit()
            self.db.refresh(new_email)
        except IntegrityError:
            self.db.rollback()
            existing = self._stored(mail)
            if existing is not None:
                return existing
            raise
        try:
            runs = trigger_definition_service.emit_event(
                self.db,
                user_id,
                TriggerEvent.MAIL_RECEIVED,
                self._mail_event_id(mail),
                self._mail_event_data(mail, rule_priority, new_email),
            )
        except Exception as exc:
            self.db.rollback()
            logger.warning("Handing email %s to mail.received triggers failed: %s", new_email.message_id, exc)
            runs = []
        if not runs:
            self.db.delete(new_email)
            self.db.commit()
            return None
        self._stage_attachments(new_email, mail, user_id)
        event_logger.log(
            models.EventType.INFO,
            "EmailProcessor",
            f"Email {new_email.message_id} stored and handed to mail.received triggers.",
            {"subject": new_email.subject, "sender": new_email.sender},
        )
        return new_email

    def _resolve_received_at(self, mail: IncomingMail) -> datetime:
        """The mail's time as naive UTC; a mail without one is filed under the time it arrived."""
        received = time_utils.to_naive_utc(time_utils.normalize_timestamp(mail.received_at))
        return received if received is not None else time_utils.utcnow().replace(tzinfo=None)

    def _safe_search(self, pattern: str, text: str, timeout: float = 1.0) -> bool:
        """Executes a rule match with re2.

        Args:
            pattern (str): The regex pattern to search for.
            text (str): The text to search in.
            timeout (float): Retained for backward compatibility with existing tests.

        Returns:
            bool: True if a match was found, else False.
        """
        del timeout
        try:
            compiled = _compile_regex(pattern, case_sensitive=False)
            return bool(compiled.search(text))
        except Exception as exc:
            logger.error("Error in regex search: %s", exc)
            return False

    def _evaluate_rules(self, mail: IncomingMail) -> models.Priority | None:
        """Evaluates the mail owner's rules (sender, subject) against the incoming email.

        Only the rules of the mail's owner (the receiving account's owner, see
        :meth:`_resolve_user_id`) apply, so another user's rule never
        classifies this mail (JAN-295). Every rule has an owner (JAN-338).

        Args:
            mail: The fetched mail to evaluate.

        Returns:
            Optional[Priority]: The priority if a rule matched, else None.
        """
        # Evaluate the owner's rules in ascending order; first match wins
        rules = EmailService(self.db).get_active_rules_for_mail_owner(self._resolve_user_id(mail.account_id))

        for rule in rules:
            field_value = mail.rule_field(rule.field or "")
            if field_value and rule.pattern and self._safe_search(rule.pattern, field_value):
                event_logger.log(
                    models.EventType.INFO,
                    "EmailProcessor",
                    f"Rule '{rule.name}' matched for {rule.field}: {rule.pattern}",
                    {"email_subject": mail.subject, "email_sender": mail.sender},
                )
                return rule.priority

        return None
