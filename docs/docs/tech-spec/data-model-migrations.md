# Data Model and Migrations

Janus keeps all durable state in one SQL database through SQLAlchemy 2.1: SQLite by default, PostgreSQL optionally. Files outside the database are the Fernet key, generated images, the Microsoft token cache, logs and update bookkeeping.

## Where the models live

- `src/janus/models/`: one module per domain (`users`, `auth`, `email`, `planner`, `reminders`, `topics`, `memory`, `conversations`, `events`, `triggers`, `delegation`, `agents`, `settings`, `mcp`, `a2a`, `whatsapp`, `telegram`, `webhooks`, `skill_suggestions`, `llm_usage`, and the shared `enums`). `janus.models` re-exports them.
- `models_character.py`, `models_history.py`, `models_images.py`, `models_knowledge.py`, `models_safety.py`, `models_self_evolution.py`, `models_toolsets.py`: feature modules.
- Columns use `Column(...)`. Timestamps are stored as naive UTC.

## Table groups

| Group | Tables |
| --- | --- |
| Users and auth | `users` (`first_run_pending`: the first steps after setup are still ahead, migration `f4b8d2a6c0e3`), `revoked_sessions`, `login_codes` (a user's one-time login code: encrypted secret, last accepted step, digests of unused recovery codes; migration `a5c9e3b7d1f4`), `device_tokens`, `push_subscriptions`, `push_preferences`, `oauth_connections`, `oauth_states` |
| Settings | `settings` (one instance-wide row: LLM providers and keys, embeddings, images, web search, GitHub, Linear, mail sync limit, topic defaults), `notification_preferences`, `dashboard_widget_preferences` |
| Mail | `email_accounts`, `emails`, `rules`, `email_clarification_requests` |
| Planner | `planner_accounts` (with the names and colours of its `calendars` and the owner's `write_calendar_id`, migration `f4c8a2e6b0d3`), `calendar_events` (`all_day` as the provider says, migration `c7e1a5d9f3b6`), `tasks` (read-only imports; `calendar.write` changes Google events in Google and mirrors them); `planner_tasks` (the owner's tasks, with their `backend` and the `remote_*` columns of [task backends](background-workers-runtime.md#task-backends), migration `e7b3c9d1f5a2`; the choice is `users.task_backend`), `planner_events`, `planner_links`, `planner_suggestions` (Janus-owned) |
| Reminders and topics | `reminder_memory`, `tracked_topics`, `topic_evidence`, `topic_notes` (what matters for one topic only, migration `a9c4e6b2d8f1`), `topic_knowledge`, `topic_suggestions`, `topic_tracking_preferences` |
| Memory | `agent_memory_facts` (with the memory review's `verification`, `verified_at`, `evidence_quote`, `review_due_at`, `access_count`, `promoted` and the user's `pin`, migration `f3c5e7a9b1d4`; `category`, one of `AgentMemoryCategory`, `NULL` until sorted, migration `c1a7e5d30b48`; `screened_at`, `NULL` until checked for belonging in memory, migration `a9c4e6b2d8f1`; `user_confirmed_at`, when the user last wrote, edited or confirmed the fact, and `confirm_asked_at`, since when Janus asks whether it is still true, migration `d2f6b0e4a8c1`; `status` is `active`, `archived`, `proposed` (waits for the user's word) or `declined` (a merge the user turned down), and `proposed_from` holds the ids a proposed merge would replace, migration `e3a7c1f5b9d2`), `agent_memory_compaction_runs` |
| Knowledge | `knowledge_sources`, `knowledge_chunks`, `knowledge_embeddings`, `knowledge_entities`, `knowledge_mentions`, `knowledge_relations`, `knowledge_relation_evidence`, `knowledge_merge_suggestions`, `knowledge_groups`, `knowledge_group_suggestions`, `knowledge_preferences`, `knowledge_llm_usage`, `wiki_pages`, `wiki_page_revisions` |
| History timeline | `history_timeline_settings` (the user's switch), `history_decisions` (a decision with the message it was made in), `history_scans` (how far a conversation was read); only [the timeline](memory.md#history-timeline) reads them, migration `e5a1c7d3b9f2` |
| Chat | `conversations`, `chat_episodes` (lines of finished work, see [Memory](memory.md)), `janus_notes` (what the Secretary collects for the day's delivery), `conversation_messages` (`step_ends`: where each note before a tool call ends, migration `d7b3f1a9c5e2`), `conversation_tool_calls`, `conversation_ui_blocks` (also what the user pressed under a question or on a mail card), `generated_images`, `chat_attachments` (a file the user uploaded for a message: kind, name, path, a document's extracted text) and `conversation_message_attachments` (the messages it stands in; a file passed on to a thread stands in both), migration `e5a0c3f7b9d2` |
| Approvals | `chat_approvals` (tool calls that wait for the user's answer, arguments encrypted), migration `d3f7a1c9e5b2` |
| Undo | `tool_undos` (what the inverse of a chat tool call needs, for ten minutes; one row per call id), migration `b0d4f8c2e6a9` |
| Threads | `thread_replies` (replies still owed in threads nobody has open, so a restart takes them up again), migration `b3d7f1a5c9e2` |
| Artifacts | `artifacts`, `artifact_versions` (what Janus made and the user keeps), migration `b9e4c1d7a3f2` |
| Character and skills | `character_profiles`, `character_states`, `character_state_proposals`, `character_state_changes`, `agent_skills`, `skill_suggestions` (the written skill and what became of it) |
| Runtime | `runtime_triggers`, `trigger_definitions`, `plan_runtime_states`, `runtime_delegations`, `runtime_tool_selections`, `run_transcript_entries` (migration `f4b8d2a6c1e7`), `automation_budgets` |
| Vacation mode | `vacation_periods`, `vacation_items` (copies of Teams messages, calendar changes and held alerts, deleted 30 days after the digest) |
| Coaches | `coaches` (`kind` names its [definition](coaches.md#what-a-coach-is), migration `b6d0f4c8e2a5`), `coach_checkins` (one per coach and day), `coach_reviews` (one per week), `coach_changes` (every value a coach wrote, with the one before); `watch_connections` (one Polar sign-in per user, encrypted), `watch_runs` and `watch_nights` (what the watch recorded, kept 60 days), migration `d8f2b6c4e1a7`; see [Coaches](coaches.md#watch) |
| Tool policy and safety | `tool_policies`, `tool_category_policies`, `tool_policy_modes`, `injection_classifier_settings`, `injection_classifications` |
| Integrations | `mcp_servers`, `mcp_discovered_tools`, `mcp_credentials`, `a2a_agents`, `a2a_pending_answers`, `a2a_peers`, `a2a_peer_tokens`, `a2a_peer_questions`, `a2a_connection_questions`, `webhook_endpoints`, `telegram_bots`, `whatsapp_accounts`, `whatsapp_conversations`, `whatsapp_messages`, `whatsapp_setup_sessions` |
| Self-evolution | `self_evolution_settings`, `self_evolution_actions` |
| Observability | `events`, `error_groups`, `llm_usage_days` |

`email_clarification_requests` and `topic_suggestions` are kept so existing databases upgrade without data loss; nothing creates or reviews their rows (deleting a topic only unlinks its old suggestions). The `character_profiles.exploration_rate` column stays for the same reason; nothing reads or writes it.

Not ORM tables: the `knowledge_fts_*` FTS5 tables (created and backfilled at startup when SQLite has FTS5) and the sqlite-vec virtual table behind `services/vector_index.py`. Both are excluded from Alembic's autogenerate comparison.

## Key records

- **`runtime_triggers`.** One run: owner, `task_id`, `idempotency_key` (unique together), `status`, claim token and `claimed_at`, attempt count and next attempt time, `ended_reason` (why an exhausted run is not tried again) and `manual_retries` (migration `a9c3e7b1d5f8`), `skipped_occurrences` (scheduled occurrences that passed during downtime and that this run stands for; migration `d6f0b4a8c2e5`), `dry_run` (a [trial](llm-agent-safety.md#trial-runs); migration `e7a1c5f9b3d6`), what the run used (`llm_calls`, `input_tokens`, `output_tokens`, `llm_model`, `write_calls`; migration `f8b2d6a0c4e7`, zero for runs stored before it), `payload` (never returned by APIs), `definition_id` and a `definition_name` snapshot, `output`, `parent_trigger_id`, `chain_depth` and `conversation_id` (the chat a follow-up was scheduled in; cleared when that chat is deleted).
- **`trigger_definitions`.** Reusable automation: objective, `tool_ids`, kind and schedule or event (with `event_filter`, `max_runs_per_hour`, rate-limit counters), timezone, `origin`, `builtin_key`, model choice, run limits, and the proposal and approval columns (`proposal_status`, `proposal_source`, `supersedes_id`, `approved_by_user_id`, `approved_at`, `approval_fingerprint`, rejection fields).
- **`plan_runtime_states`.** The serialized plan graph per owner and task, with a revision for optimistic writes. Step results and errors live here; history views decode them.
- **`run_transcript_entries`.** One line of a run per row, in id order: a text the model wrote or a tool call (`kind`), by owner, `task_id`, `step_id` and `attempt`. Arguments and answers are redacted and capped like `conversation_tool_calls`.
- **`runtime_delegations`.** Parent task and step, child task, objective, requested and allowed tools, status, claim token, `requeue_count`, model choice, result or error, conversation link.
- **`conversations`.** `is_main` marks a user's one main chat (partial unique index on `user_id`), `parent_id` a thread of it, `parent_message_id` the message it was started from, `brief` the task Janus wrote, `work_steps` its approach and steps with how many are finished (JSON), `reported_message_id` the message it shows in the main chat, `done_at` when it was marked as done and `done_by_janus` by whom, `planner_task_id` the local task it is linked to (unique: one thread per task), `close_asked` that this task was ticked off while the thread worked and the user has not said yet what becomes of it. `summary` and `summary_until_id` hold the notes on what is still open in the older part of the main chat, `seen_at` when the user last had the conversation in front of them.
- **`chat_episodes`** (migration `d4f9b2e6a8c1`). One row per finished thread (`kind = thread`, `conversation_id` the thread) or finished subject of the main chat (`kind = section`, `conversation_id` the main chat, `first_message_id` to `last_message_id` its messages); unique on `(conversation_id, first_message_id)`. `title` and `result` are the line, `result_by` says where the result came from (`preview`, `model`, `kept`), `happened_at`, `recalled_at` and `recall_count` drive the fading. Rows go with their user and their conversation (`ON DELETE CASCADE`).
- **`chat_handovers`.** Words of a main-chat message that went into a thread: `thread_id`, `text`, `joined` (the thread was working and took them into its running reply), `reopened` (it was done before), `moved_at` (the user moved them out of this thread again). Deleted with the thread.
- **`tool_policies`.** Optional override per user and toolbox: `unattended_allowed` (nullable = default) and `chat_mode` (`ask`, `off`, `always`). **`tool_category_policies`:** the same two columns per user, category id and `scope` (`read` or `write`; unique together), applying to every toolbox of that category and class that has no override of its own. **`tool_policy_modes`:** one row per user with `unattended_mode` and `chat_mode` (`per_tool`, `allow_all`).
- **Corrected mail.** `corrected_from` (migration `c1e5a9d3f7b0`) keeps the label Janus had chosen before the user's first correction; `mail/correction_stats.py` reads from it how much of the mail shown as important was left there and how much important mail was found, for `/api/stats` (`mail.corrections`). Uncorrected mail counts as sorted right, so both shares are the best case. `corrected_at` on the email row (migration `a6c2e8f4b1d9`) is the time the user last chose the label themselves; the classifier reads these rows as examples.
- **Mail conversations.** `conversation_key` on the email row names the first message of its thread (first id of `References`, else `In-Reply-To`, else the mail itself; `graph:<conversationId>` for Outlook). `sent_mails` holds the mail the user sent, per mailbox and message id: conversation, recipients, subject, the first characters of the user's own text, whether that text asks something, and whether the user stopped waiting (migration `e4a8c2f6b0d3`). Rows go with their mailbox. When a newly recorded sent mail promises something by a day that has not passed (`mail/promises.py`: wording alone, English and German, no model), `sent.record` offers a pending task suggestion with the sentence as title, the day as `due_at` and `dedupe_key` `promise:<message id>`.
- **Automation limits.** `automation_budgets` has one row per user: `daily_tokens` and `per_automation_daily_tokens` (`0` for none) and `notified_day`, the UTC day the user was last told that runs are skipped (migration `f8b2d6a0c4e7`). See [Cost and daily limits](background-workers-runtime.md#cost-and-daily-limits). The row goes with its user.
- **Notification gate.** `push_preferences` carries the day's limit (`daily_limit`, `0` for none) and the count of the owner's current day (`sent_day`, `sent_count`). `held_messages` holds what the gate held back for Telegram or WhatsApp: kind, reason (`quiet` or `limit`), the automation it came from, the text, the conversation it waits in, and when it went out (migration `c5e9a3f7d1b4`). Rows go with their user.
- **Mail that needs an answer.** `needs_reply` on the email row is set while Janus processes a new mail and cleared by a sent reply or Skip.
- **`events`.** Event log with nullable `user_id` (`NULL` = system row).
- **What belongs to a topic.** `conversations.topic_id`, `planner_tasks.topic_id`, `trigger_definitions.topic_id` (`SET NULL`, migration `a7d2f4b8c1e6`) and `artifacts.topic_id` give each thread, task, automation and artifact at most one topic. `services/topic_links.py` sets them without touching `updated_at`, frees them before a topic is deleted, and derives the rest: a run takes the topic of its automation, else of its chat; mail belongs through `topic_evidence`, an event through its `planner_links`. A group topic holds no items.
- **Artifacts.** `artifacts` holds the owner, `kind` (`text`, `table`, `chart`, `image`, `google_doc`, `google_sheet`), title, topic and, for a Google file, `external_id` and `external_url`. `artifact_versions` holds the numbered versions: `content` (a text or a UI block, `NULL` for a file that could not be read), `image_id`, a note, and the chat or automation it was made in (`SET NULL`). `services/artifacts.py` is the only writer. Ids of deleted artifacts are never reused (SQLite `AUTOINCREMENT`), because chat cards keep them. An artifact does not belong to a chat: before a chat is deleted, `keep_images` clears `generated_images.conversation_id` for the images that are versions; the others are deleted with the chat. An image file is removed when neither a version nor a chat shows it.
- **Topics and knowledge.** `topic_knowledge` (migration `c4e8a2f6b1d9`) links topics and `knowledge_entities` many to many; the migration made links of the entity pages filed under a topic's page. `knowledge_entities.kept` marks what the user linked or created, so pruning leaves it. Deleting a topic deletes its links, a merge moves them. `services/topic_knowledge.py` writes them and builds both lists. `wiki_hierarchy.gathered` gives synthesis the subpages and the linked pages of a topic, without pages above it, so two texts never feed each other.
- **Knowledge groups.** `knowledge_entities.group_id` (`SET NULL`, migration `f5a9c3e7d2b4`) puts an entity into one `knowledge_groups` row at most. `put_away` marks one not worth a page: its page is deleted unless the user edited it, and `ensure_pages` makes no new one. `sorted_at` is when Janus last looked for a group. `knowledge_group_suggestions` holds `kind` (`group`, `put_away`), a name, the entity ids and a `status`. `services/knowledge_groups.py` is the only writer, except that linking to a topic brings an entity back and a merge keeps the group.
- **Topic and wiki trees.** `tracked_topics.parent_id` and `wiki_pages.parent_id` (both `SET NULL`, migration `e4b7c2d9a1f3`) give each topic and page at most one parent; `services/wiki_hierarchy.py` rejects cycles and lifts children a level when their parent is deleted, since SQLite does not enforce the foreign key. A topic page follows its topic's parent; any page can also be filed under an entity page, and its topic then has no parent topic. `tracked_topics.is_group` marks a group topic: a manual topic that gathers other topics and pages, and with `marker_keywords` (optional for a group) also new mail. `services/topic_markers.py` picks at most one group per mail ([rules](../knowledge.md#how-groups-gather-mail)); a topic extracted from that mail gets the group as `parent_id` when its row is created, without `user_confirmed`, and is never created for a single ticket. Existing topics and stored mail change only on request: `services/topic_backfill.py` previews and applies one group's backfill (idempotent, one `TopicBackfill` event per run with the filed topic ids; it keeps `status`, `user_confirmed` and `last_seen_at`). Backlinks are not stored; they are found by scanning page bodies for `[[Title]]` or `[[slug]]`.

## Ownership

- Every user-owned table has a `user_id`, or is owned through a parent (an email through its account, topic evidence through its topic, a reminder through its source email, an imported event or task through its planner account).
- `rules.user_id`, `email_accounts.user_id` and `planner_accounts.user_id` are `NOT NULL`.
- SQLite does not enforce foreign keys here, and it reuses freed ids. Code therefore deletes or unlinks dependent rows explicitly: deleting a user deletes coaches with their rows, the watch and what it recorded, device tokens, webhook endpoints, A2A agents and their pending answers, A2A peers with their tokens, questions and connections, the Telegram bot, collected notes and character state, and turns events into system rows; deleting a definition unlinks its runs.
- `agent_skills` is the one instance-wide content table; only admins write it.

## Secrets

Sensitive columns (mail passwords, provider keys, OAuth tokens, bot tokens, webhook secrets, MCP and A2A credentials; peer pairing secrets and tokens are stored only as SHA-256) are Fernet-encrypted with the key file at `JANUS_FERNET_KEY_PATH`. Without that file the encrypted values are unreadable, so it must be backed up and moved with the database. Embeddings are stored unencrypted.

## Retention

`services/retention.py` removes bookkeeping that only grows; nothing the user wrote or Janus remembers ever leaves by age (conversations, memory, mail, tasks, artifacts).

| Kind | Rows | Setting | Default |
| --- | --- | --- | --- |
| Event log | `events` older than the limit | `retention_event_log_days` | 90 days |
| Finished runs | `runtime_triggers` in `completed`, `exhausted` or `cancelled`, by `updated_at`, and the `plan_runtime_states` of a task once its last run is gone | `retention_run_days` | 180 days, never below 30 |
| Transcripts | `run_transcript_entries` by `created_at`, also those of background steps | `retention_run_days` | as above |

`0` keeps a kind forever. The trigger scheduler tick calls `prune_due`, which works at most once an hour by the real clock and in batches of 500 rows, 20 batches per kind, each in its own transaction. References to a run that left are plain ids (`conversations.origin_trigger_id`, `runtime_triggers.parent_trigger_id`): they resolve to nothing and the chat or follow-up stays. A run keeps its idempotency key for at least 30 days, far longer than a schedule or event can be redelivered.

## Startup migration

`janus start` (and `janus brief`/`digest`) call `database.ensure_schema_up_to_date()`:

1. create the SQLite directory when needed;
2. stamp the initial revision on a pre-Alembic database that already has app tables;
3. repair known orphaned revision ids (`_repair_orphaned_revisions`);
4. `alembic upgrade head`;
5. mark the schema ready for this process.

The wheel ships `alembic.ini` and `alembic/` under `janus/_data`, and `resources.py` finds them in a checkout or an install. A deploy or self-update runs the same upgrade (and a pre-release snapshot) before the new code serves.

## SQLite settings

`database.create_app_engine` sets, on every connection to an on-disk SQLite file: `journal_mode=WAL`, `busy_timeout=30000` (also the driver timeout) and `synchronous=NORMAL`. Many threads share one file (worker, chat, mail monitors, vector index), and WAL lets readers proceed while one writer commits. WAL adds `janus.db-wal` and `janus.db-shm`: back up with SQLite's online backup API or copy all three files while stopped, never `janus.db` alone.

SQLite takes one writer at a time, and chat commits on the event loop. A write left open during a model call, a network request or an `event_logger.log` (which writes on its own connection) therefore stops the whole server until it ends or the 30 s timeout passes. Commit first, or write only afterwards.

The connection pool has no upper limit (`max_overflow=-1`), on PostgreSQL too: it keeps five connections and closes extra ones on return. A capped pool can hang the whole server, because the auth dependency queries on the event loop: while it waits there for a connection, no request can end and give one back.

Optional SQLite capabilities, probed once at startup (`startup.prepare_knowledge_search`): extension loading and sqlite-vec for vector search, FTS5 for ranked keyword search. Without them search degrades to keyword or substring matching; startup never fails on them. The substring match looks for the words of the query in any word form (`services/search_terms.py`), without filler words and punctuation, and puts what holds more of the words first, newest first on a tie.

## PostgreSQL

`DATABASE_URL` may point at PostgreSQL (the `postgres` extra, which installs psycopg2). A plain `postgresql://` URL is pinned to psycopg2 (`database.pin_postgres_driver`, used by the app engine, `janus db copy` and `alembic/env.py`), because SQLAlchemy 2.1 would otherwise pick psycopg 3; a URL that names its driver is used as given. Vector search is unavailable there (keyword search uses `ILIKE`). `janus db copy` (`services/database_copy_service.py`) copies all data from one database to another while Janus is stopped; the Fernet key file moves with it.

## Migration rules

- **Models and migrations must match.** `tests/test_database_migrations.py` upgrades a fresh SQLite database to head and fails on any autogenerate difference or `alembic check` finding.
- **Both backends.** CI's `migration-tests` job runs the chain, a downgrade/upgrade round trip and an enum-parity check on PostgreSQL (`tests/test_postgres_migrations.py`). PostgreSQL rules:
    - widen a native enum with `ALTER TYPE ... ADD VALUE IF NOT EXISTS`; values cannot be dropped, so downgrades leave them;
    - reference an existing enum type as `postgresql.ENUM(..., create_type=False)`;
    - native enum types store member names (`RUNNING`), not values;
    - identifiers are at most 63 characters; `batch_alter_table(recreate="always")` is SQLite-only.
- **Single head.** Merge revisions resolve parallel heads.
- **Additive by default.** New columns are nullable or server-defaulted so existing rows keep their behavior without a backfill. Seeded data (built-in definitions) is created at runtime, not in migrations.
- **Say when it is lossy.** A migration that drops data or cannot be reversed exactly says so in its docstring.
- **Preserve ownership and history.** Never orphan memory facts, trigger runs or plan state; keep imported and Janus-owned planner records separate.
- **Regression tests.** Schema and startup bug fixes ship with a test against a realistic existing database.
- `uv run alembic revision --autogenerate -m "..."` creates a revision; review it by hand.
