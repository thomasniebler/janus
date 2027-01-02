# Janus Package Code Map

Main Python package; behavior lives in [`docs/docs/tech-spec/`](../../docs/docs/tech-spec/).
Import boundaries (import-linter, contracts in `pyproject.toml`): [architecture-overview](../../docs/docs/tech-spec/architecture-overview.md#cross-cutting-architecture-rules).

- [`api/`](api/CODEMAP.md): HTTP routers
- [`services/`](services/CODEMAP.md): domain services
- [`models/`](models/CODEMAP.md): ORM schema
- [`mail/`](mail/CODEMAP.md): mail ingestion (fetch, rules, classification)
- [`coaches/`](coaches/CODEMAP.md): coaches (plan, evening question, weekly verdict)
- [`connectors/`](connectors/CODEMAP.md): planner and Microsoft Graph clients

| Area | Files |
| --- | --- |
| Entry points | `main.py` (re-exports), `app_factory.py` (app and router wiring), `startup.py` (shared init), `cli.py`, `cli_*.py`, `websocket/` |
| Agent runtime | `runtime_adapter.py` (task -> authorized toolset), `agent_runtime.py` (system prompt), `plan_graph.py`, `plan_state.py`, `agent_tools.py` (tool entries), `tool_registry.py`, `toolset_selection.py`, `offered_tools.py` (tools added to a running reply), `guarded_tools.py` (what wraps every tool), `tool_policy.py` (unattended/in-chat switches), `tool_catalog.py` (Tools page category/service/line of each entry), `tool_category_policy.py` (category switches), `capability_profile.py`, `prompt_injection.py` (+ `prompt_injection_rules.py`, `prompt_injection_text.py` scan views), `injection_guard.py` (escalation around tool calls), `outbound_guard.py` (send-tool recipient check), `character.py`, `agent_toolboxes/`, `agent_task_runner.py`, `parked_approvals.py` (runs a call approved after its reply), `unattended_execution.py` |
| Triggers | `triggers.py`, `trigger_*.py`, `runtime_trigger_handler.py`, `builtin_triggers.py` (+ `builtin_trigger_types.py`, `trigger_contexts.py`, `vacation_triggers.py`), `planner_trigger_events.py`, `whatsapp_trigger_events.py`, `automation_templates.py` (ready-made automations) |
| Delegation | `delegation_*.py` |
| A2A server | `a2a_server.py` (card, JSON-RPC), `a2a_peer_runtime.py` (shareable tools, starts a peer's task), `workers/a2a_connection.py` (holds the connection to a paired Janus) |
| Mail | `mail/incoming_mail.py` (a fetched mail), `mail/signals.py` (what a mail tells without a model), `mail/processor.py` (rules, classification), `mail/imap_service.py`, `mail/graph_mail_service.py` (Outlook) |
| Planner | `planner_service.py`, `reminder_service.py` |
| WhatsApp | `whatsapp_neonize.py`, `whatsapp_process.py` (the connector's own process, `python -m`), `whatsapp_child.py` (the server's side: start, protocol, how it ended), `whatsapp_translate.py`, `whatsapp_names.py` (names of people and groups) |
| LLM | `llm_service.py` (building the model), `llm_usage.py` (calls and tokens per day and per run), `llm_costs.py` (cost estimate from configured prices); its prompts: `services/mail_analysis.py`, `services/chat_replies.py` |
| Persistence | `database.py`, `models_*.py` (re-exported by `models/`), `schemas/` (Pydantic) |
| Workers | `workers/`, `worker_manager.py`, `background_tasks.py` |
| Config/infra | `config.py`, `settings_template.py` (what `janus config init` writes), `security.py` (auth, encryption), `request_origin.py`, `resources.py` (shipped-file paths), `runtime.py` (paths, logging, lock), `status_service.py`, `domain_changes.py` (feeds `/ws/changes`), `notifications.py`, `event_logger.py`, `time_utils.py`, `desktop/` (tray, owl icon `janus-tray.png`) |
