# Service Layer Code Map

Owner-scoped domain logic behind `../api/`, `../agent_toolboxes/`, and the workers; behavior lives in docstrings and `../../../docs/docs/tech-spec/`.

| Area | Files |
| --- | --- |
| Core domain | `auth_service.py`, `email_service.py`, `email_sender.py` (outgoing mail), `mail_search.py` (search in the mailboxes themselves), `search_terms.py` (word forms for the history and stored-mail searches), `stored_mail_search.py` (search in the stored mail), `find.py` (one search over mail, finished work, tasks, topics, WhatsApp, memory and knowledge), `mail_analysis.py` (what a model reads out of a mail), `mail_prompt.py` (mail as untrusted prompt text), `mailbox_service.py`, `conversation_service.py`, `janus_notes.py` (the Secretary's collected notes), `chat_questions.py` (answers and Skip under a question), `mail_cards.py` (mail cards in the chat, relevant mail beside it), `speech.py` (recognition and voices), `dashboard_service.py`, `desktop_service.py`, `inbox_service.py`, `waiting_list.py` ("Waiting for you"), `question_sources.py` + `waiting_sources.py` (the registry both lists read, and the shipped sources), `device_token_service.py`, `push_subscription_service.py` + `web_push.py` (Web Push subscriptions, reminders, encryption and sending), `push_notices.py` (what is announced), `push_buttons.py` (the answer buttons of a notification and their action token), `push_preferences.py` (switches, quiet hours, day's limit), `notification_gate.py` (the one gate before Web Push, Telegram and WhatsApp alerts; what it held back), `telegram_held.py` (held Telegram messages, sent in one), `mail_alert_filters.py`, `device_access.py` (revoke tokens and subscriptions together), `stats_service.py`, `run_reliability.py` (follow-ups completed, interrupted runs recovered or given up), `automation_budget.py` (what automations used, daily token limits for unattended work), `year_review_service.py` (Year in Review timeline), `year_wrapped.py` (its story, with model texts), `error_service.py`, `event_service.py`, `memory_service.py`, `memory_curation.py` (memory index, merged-fact review state), `memory_review.py` (nightly Memory review built-in; `memory_learning.py` learns facts from chats, `memory_screening.py` archives stored ones that are no facts, `memory_sorting.py` groups them), `topic_*.py`, `character_*.py`, `docs_service.py`, `changelog_service.py`, `base.py` (shared base patterns) |
| Agent runs | `runtime_task_service.py` (read model of the Runs tab), `run_transcript.py` (what a run says and does, kept while it works), `run_chats.py` (the chat a run belongs to), `toolset_store.py` (persisted per-task tool selections), `secretary_service.py` (proactive Secretary built-in), `vacation_*.py` (vacation mode; entry: `vacation_service.py`), `skill_catalog_service.py`, `skill_proposer.py` (step of `memory_review.py`) |
| Chat turn | `page_context.py` (inbound frames, page context), `chat_replies.py` (the streamed reply, titles), `tool_call_events.py`, `plan_step_events.py`, `chat_history.py` + `llm_messages.py` (history sent to the model, replayed tool calls), `chat_condense.py` (notes on what is open in the main chat's older turns), `chat_episodes.py` (lines of finished work, fading, search), `chat_attachments.py` (files attached to messages), `chat_threads.py` (main chat and threads), `work_steps.py` (a thread's approach and steps), `thread_handovers.py` (messages passed on to threads), `thread_todos.py` (closing threads with their tasks), `tool_approval.py` (per-call approval broker), `chat_approvals.py` (stored requests), `ui_*.py`, `image_*.py` |
| LLM | `llm_*.py` (reasoning level per surface: `llm_reasoning.py`), `azure_*.py`, `embedding_service.py`, `model_locality.py`, `injection_classifier.py` |
| Knowledge | `knowledge_*.py` (entry: `knowledge_sources.py`), `vector_index.py`, `wiki_*.py` |
| Planner | `local_planner_service.py`, `planner_*.py`, `event_calendars.py` (which calendar an event is in, where new ones go), `task_backends.py` (where the tasks live), `task_sync.py` (keeping them equal with the service), `task_sending.py` (sending a change at once), `task_refresh.py` (fetching when someone looks), `task_moves.py` (choosing and moving), `task_capture.py` (lines of text from a device into tasks) |
| Coaches | `coach_*.py` (entry: `coach_rhythm.py`; files: `coach_service.py`; from chat: `coach_setup.py`; pure rules: `coach_rules.py`, `coach_plan.py`; from a watch: `coach_watch.py`), `watch_service.py` (Polar sign-in and recordings), `drive_service.py`, `drive_write_service.py` (Google Drive: read; approved changes) |
| Integrations | `connect_providers.py` (connectable-provider registry), `oauth_connection_service.py`, `google_*.py`, `microsoft_*.py`, `mailbox_oauth_service.py`, `github_service.py`, `linear_*.py`, `mcp_*.py` (entry: `mcp_service.py`), `a2a_*.py` (remote agents: `a2a_client.py`, `a2a_service.py`; inbound peers and tokens: `a2a_peer_service.py`; answer tiers and approval: `a2a_peer_questions.py`; late answers: `a2a_pending_service.py`; peers that connect themselves: `a2a_connection_service.py`), `webhook_service.py`, `telegram_service.py`, `whatsapp_*.py` |
| Tool backends | `web_*.py`, `shell_service.py`, `coding_agent_service.py`, `self_evolution_*.py` |
| Operations | `update_*.py` (self-update), `systemd_unit.py` (`janus service`), `database_copy_service.py` (`janus db copy`) |

## Where to look

- Router for a service -> `../api/CODEMAP.md`; toolbox using it -> `../agent_toolboxes/`
- Chat WebSocket frames -> the chat-turn files, then `../websocket/chat.py` (`ChatSession`); what a client of a session is -> `../websocket/chat_transport.py`; the frames and their kinds -> `../websocket/chat_frames.py`
- Stop, steer and voice turns in chat -> `../websocket/chat_turn_control.py`
- Chat over Telegram -> `telegram_service.py`, `../websocket/telegram_chat.py`
- Chats that work without a browser, joining one -> `../websocket/chat_inbox.py`; which chats are busy -> `live_chats.py`
- Nightly backup, its check and restore -> `backup_service.py`, `../cli_db.py` (`janus db ...`)
- What leaves with age (event log, finished runs) -> `retention.py`
- Optional history timeline (topics, noted decisions) -> `history_timeline.py`, `../models_history.py`, `../api/history.py`
- What the main chat remembers -> `chat_episodes.py`, `chat_condense.py`, spec `docs/docs/tech-spec/memory.md`
- Mail filed under topics and groups by marker keywords -> `topic_markers.py`; older mail and existing topics on request -> `topic_backfill.py`
- Links between topics and knowledge, and the overview of both -> `topic_knowledge.py`; groups of knowledge and suggestions for them -> `knowledge_groups.py`
- What belongs to a topic (subtopics, threads, tasks, automations, artifacts, mentions) -> `topic_links.py`
- Notes on a topic, from the user, the chat and the memory review -> `topic_notes.py`
- What Janus made and the user keeps, with versions -> `artifacts.py`
- What goes with a deleted user -> `user_deletion.py`
- Main chat and its threads -> `chat_threads.py`, `../agent_toolboxes/threads.py`; what the model is told about its place there -> `thread_notes.py`; running them -> `../websocket/thread_runner.py`
- What earlier turns the model sees (tool calls included) -> `chat_history.py`, `llm_messages.py`; the tool-calling loop of chat and unattended runs -> `agent_loop.py`; a chat run of it, repeated without images a model refuses, and its step limit -> `agent_events.py`
- Numbers in the navigation -> `suggestion_counts.py`
- Vacation mode -> `vacation_service.py`, `../workers/vacation.py`, `../vacation_triggers.py`
- Built-in trigger work (Secretary, extraction, wiki) -> the service, then `../builtin_triggers.py`
