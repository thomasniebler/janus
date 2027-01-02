# API Router Code Map

Thin FastAPI routers; registration and mount order live in `../app_factory.py`, request models in `../schemas/`.
Each router delegates to the like-named service in `../services/` (`memory.py` -> `memory_service.py`).

| Routers | Look next |
| --- | --- |
| `auth.py`, `character.py`, `chat_questions.py`, `conversations.py`, `dashboard.py`, `desktop.py`, `inbox.py`, `waiting.py`, `push.py`, `tool_undos.py`, `first_run.py`, `login_codes.py`, `emails.py`, `errors.py`, `events.py`, `memory.py`, `topics.py`, `topic_notes.py` (notes on a topic), `artifacts.py`, `stats.py`, `year_review.py`, `docs.py`, `github.py`, `linear.py`, `web_search.py`, `speech.py`, `self_evolution.py`, `telegram.py`, `whatsapp.py`, `webhooks.py`, `wiki.py`, `a2a.py`, `runtime_tasks.py` | like-named service; auth also `../security.py` |
| `chat_attachments.py` | `../services/chat_attachments.py` (files attached to chat messages) |
| `suggestions.py` | `../services/suggestion_counts.py` (counts in the navigation) |
| `chat_episodes.py` | `../services/chat_episodes.py` |
| `chat_handovers.py` | `../services/thread_handovers.py`, `../services/thread_todos.py` |
| `a2a_peers.py` | `../a2a_server.py`, `../a2a_peer_runtime.py`, `../services/a2a_peer_service.py` (A2A server: peers, token, card, JSON-RPC) |
| `planner*.py` | `../planner_service.py`, `../services/planner_*.py`, `../connectors/` |
| `mcp_server.py` | `../services/mcp_server.py` (Janus as an MCP server: both protocol eras), `../services/mcp_server_tools.py` (its three read-only tools) |
| `capture.py` | `../services/task_capture.py` (tasks from a phone, by device token) |
| `history.py` | `../services/history_timeline.py` |
| `coaches.py` | `../services/coach_service.py`, `../services/coach_rhythm.py` |
| `polar.py` | `../services/watch_service.py`, `../services/coach_watch.py` (a coach's Polar watch) |
| `connections.py` | `../services/connect_providers.py` (OAuth connect) |
| `runtime_triggers.py`, `trigger_definitions.py`, `automation_templates.py` (`../automation_templates.py`) | `../trigger_service.py`, `../trigger_definition_service.py`, `../trigger_cancellation.py` |
| `tools.py` | `../services/mcp_service.py`, `../tool_policy.py` |
| `knowledge.py` | `../services/knowledge_*.py` |
| `search.py` (the web app's search field) | `../services/find.py` |
| `skills.py`, `skill_suggestions.py` | `../services/skill_*.py` |
| `llm_models.py`, `images.py` | `../services/llm_model_catalog.py`, `../services/image_store.py` |
| `vacation.py` | `../services/vacation_status.py`, `../services/vacation_service.py` |
| `status.py` | `../status_service.py` |
| `dev.py` | admin-only Storybook serving |

Mount order: `skill_suggestions.py` before `skills.py`; `a2a.py` before `tools.py`.
