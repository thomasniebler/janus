# Backend and API Architecture

The backend is a FastAPI app built by `app_factory.create_fastapi_app()`. Routers in `src/janus/api/` are thin: they authenticate, validate with pydantic schemas (`src/janus/schemas/`), call one service, and map the result. Domain logic lives in `src/janus/services/` and the runtime modules.

## App assembly

`app_factory.py`:

- builds the app with `/apidocs` and `/openapi.json` only when `JANUS_PUBLIC_API_DOCS_ENABLED` is on;
- adds CORS (from `request_origin.browser_origins`: `ALLOWED_ORIGINS` plus the `base_url` origin) and `TrustedProxyHeadersMiddleware` (forwarded headers, host and origin checks, security headers; see [auth and security](auth-security.md#proxy-host-origin-and-cookie-policy));
- includes every router with the CSRF dependency (`security.enforce_csrf_for_cookie_auth`), which applies to cookie sessions on mutating methods;
- mounts the built frontend's `/assets` (`frontend/dist`, or the wheel's `janus/_data/frontend`) and serves `index.html` for every other non-API path (`serve_spa`);
- registers the three WebSockets.

## Auth guards

| Dependency | Use |
| --- | --- |
| `security.get_current_user` | default for every route; `401` without a valid session |
| `security.admin_required` | admin-only routes (user management, error groups, instance settings writes) |
| `security.get_user_or_none` | routes that may be anonymous (setup status, login helpers) |
| `security.get_websocket_user_or_none` | WebSockets; authenticates on its own short-lived session that is closed before the socket opens |
| `api/inbox.get_inbox_user` | the action inbox: a web session, or a device token of the `inbox` scope |
| none, checked in `api/capture.py` | quick capture: a device token of the `tasks` scope only |

The token comes from the `access_token` cookie or an `Authorization: Bearer` header. Semgrep rule `janus-route-without-auth-dependency` flags a route with no auth dependency; the few public routes are listed exceptions.

Instance-wide settings (the shared `settings` row: LLM, web search, GitHub, Linear, mail sync limit) are readable by every user and writable only by admins.

## Ownership rule

Every user-owned read or write goes through a service method named `*_for_user` that filters on the owner in the same query. It returns `None`/`False` for a row that is missing or foreign, and the router maps both to the same `404`. So a foreign id never discloses that it exists.

The same rule applies to everything that reads on a user's behalf:

- Mail is owned through its account. Every mail read starts from `EmailService.query_emails_for_user`; `send_email` sends only from the owner's own active account.
- Rule learning and rule evaluation use only the mail owner's rules.
- Reminders, planner context and briefing context take the owner's id.
- Agent tools read with the run owner (`ToolContext.user`), never a model-supplied user.

Semgrep rule `janus-unscoped-owned-row-lookup` flags `db.get(models.X, id)` on owned models in routers, toolboxes and WebSocket handlers.

## Routers

| Prefix | Module | Purpose |
| --- | --- | --- |
| `/api/auth` | `auth.py` | login, logout, setup, CSRF token, `me`, UI preference, password change, users (admin), session revocation, Google sign-in and linking |
| `/api/auth/login-code` | `login_codes.py` | the [one-time login code](auth-security.md#one-time-login-code): state, `start`, `confirm`, `off` |
| `/api/first-run` | `first_run.py` | `POST /done` ends the first steps after setup: it clears `users.first_run_pending`, which only the setup page's admin starts with and which `me` carries to the browser |
| `/api/character` | `character.py` | character profile, preview, sample reply, character state, envelope, history, rollback, state proposals |
| `/api/conversations` | `conversations.py` | chat history with what runs in each chat (`activity`, and `state`, `preview`, `report` and `work_steps` for threads), the main chat (`GET /main`) and its threads (`POST /main/threads`, `PATCH /{id}` with `done`, `POST /{id}/continue`, `POST /{id}/read`, which also sets `seen_at`), what a thread's linked task is (`todo`) and whether to ask about it (`close_asked`), messages with tool calls and UI blocks, newest ones (`message_limit`) or the page before one (`GET /{id}/messages?before=`), delegations of a conversation; `chat_episodes.py`: `GET /main/episodes` lists the lines of finished work that are still active, `POST /main/episodes/{id}/open` returns the original of one and counts as a recall ([Memory](memory.md#api)); `chat_handovers.py`: `GET /main/handovers` lists which words went from the main chat into which thread, `POST /main/handovers/{id}/move` puts them into another thread (`thread_id`), a new one (`new_thread`) or, without either, only takes them back (the client then sends them in the main chat), `POST /{id}/close` answers whether a thread stops whose task was ticked off (`close`); `chat_questions.py`: `POST /{id}/ui-blocks/{block_id}/answer` keeps an answer or a skip (with `send`, it also sends the answer to a thread nobody has open; `409` while Janus works there), `POST /{id}/ui-blocks/{block_id}/mail` sends the reply on a mail card or skips it (`409` when it was already settled, `502` when the mail server refused, which leaves the card open), `POST /{id}/skip` marks a conversation read and skips its one open question |
| `/api/dashboard` | `dashboard.py` | dashboard data (emails, WhatsApp, events, task tree, topics), widget preferences |
| `/api/desktop` | `desktop.py` | `summary` JSON for desktop widgets |
| `/api/emails` | `emails.py` | mail accounts, rules, notification preferences, mail settings, email list, one email (`GET /{id}`) and relabel, the mail beside the chat (`GET /relevant`), and taking a mail off those that need an answer (`DELETE /{id}/needs-reply`) |
| `/api/errors` | `errors.py` | error groups (admin) |
| `/api/events` | `events.py` | event log, owner-scoped (admins see all), paginated, filterable |
| `/api/inbox` | `inbox.py` | action inbox and device tokens |
| `/api/waiting` | `waiting.py` | everything that waits for the user, and the answer to an approval |
| `/api/capture` | `capture.py` | add tasks from a device; see [Quick capture](#quick-capture) |
| `/api/mcp` | `mcp_server.py` | the one endpoint MCP clients post to; see [Janus as an MCP server](#janus-as-an-mcp-server) |
| `/api/push` | `push.py` | Web Push subscriptions of the signed-in user, what they are notified about, and `POST /actions`: a button pressed on a notification (authorized by its action token, no session) |
| `/api/github`, `/api/linear` | `github.py`, `linear.py` | instance-wide integration settings |
| `/api/artifacts` | `artifacts.py` | what Janus made and the user keeps: list (`text` searches titles), one with its versions, `GET /{id}/versions/{number}` (what a version holds), `PATCH` (title), `DELETE` |
| `/api/images` | `images.py` | generated images, owner-scoped, `no-store` |
| `/api/memory` | `memory.py` | memory facts (with their review state and category; a `PATCH` that carries the summary confirms the fact, `confirmed` alone confirms it with its text unchanged, a category alone does not), compaction, `PUT /{id}/pin` (pin into or hide from the memory index) |
| `/api/topics` | `topics.py`, `topic_notes.py` | tracked topics and their evidence; `GET /overview` (every topic and knowledge entry, and which belong together), `PUT`/`DELETE /{id}/knowledge/{entity_id}` (links), `POST /knowledge` (a concept), `DELETE /knowledge/{entity_id}` (409 while a source mentions it), `PUT /knowledge/{entity_id}/place` (into a group, into none, or away), `PATCH`/`DELETE /knowledge/groups/{id}`, `POST /knowledge/groups/decisions` (answers to suggested groups, all or none), `POST /knowledge/groups/again`; `GET`/`POST /{id}/backfill` (older mail and existing topics that fit a group: preview, then apply for the picked topics); `GET /{id}/contents` (threads, tasks, automations, artifacts and mentions of one topic), `GET`/`POST /{id}/notes` and `PATCH`/`DELETE /{id}/notes/{note_id}` (what matters for the topic only), `PUT /links` (puts a thread, a task, an automation or an artifact under a topic, `topic_id` null takes it out) |
| `/api/knowledge` | `knowledge.py` | uploads, sources, extraction settings, entities, merge suggestions, search, flagged passages, graph |
| `/api/wiki` | `wiki.py` | wiki pages, revisions, proposals, provenance, the page tree (`PUT /pages/{id}/parent`, `POST /groups`) and backlinks |
| `/api/planner` | `planner.py`, `planner_sources.py`, `planner_items.py`, `planner_events.py`, `planner_tasks.py`, `planner_suggestions.py`, `llm_models.py` | planner accounts and sync, imported events and tasks, tasks and local events, where new events go (`GET`/`PUT /event-calendars`; `POST /local/events` takes a `calendar_id`), where the tasks live (`GET /task-backends`, `PUT /task-backend`), reminders from mail (list, complete, reopen), suggestions and bulk dismissal, time blocks for what is due today (`POST /suggestions/day-plan` with the browser's time zone; `services/day_plan.py` computes them without a model and stores them as pending event suggestions), LLM settings, model listing and connection test |
| `/api/history` | `history.py` | the optional history timeline: `GET`/`PUT /settings` (the user's switch), `GET /timeline?days=` (topics with their decisions, 404 while switched off), `GET /decisions/{id}/context` (the messages around a decision); see [Memory](memory.md#history-timeline) |
| `/api/coaches` | `coaches.py` | coaches: list, create, settings, reports, undo, spreadsheet search and preview; see [Coaches](coaches.md#api) |
| `/api/polar` | `polar.py` | connect a Polar watch for a coach: `auth-url`, `callback`; see [Coaches](coaches.md#watch) |
| `/api/connections` | `connections.py` | Google and Microsoft OAuth connections (`files=true` also asks for Google Drive, `tasks=true` for changing tasks), mailbox creation; `sign-in-options` (public: which sign-in buttons the login page shows) |
| `/api/runtime/triggers` | `runtime_triggers.py` | queue an ad-hoc trigger, run history, worker status |
| `/api/runtime/definitions` | `trigger_definitions.py` | trigger definitions, event catalog, run now (`?dry_run=true` for a [trial](llm-agent-safety.md#trial-runs)), runs per definition, usage per automation (`/usage?days=`), the daily limits (`/budget`, see [Cost and daily limits](background-workers-runtime.md#cost-and-daily-limits)), proposals (approve, reject) |
| `/api/runtime/tasks/triggers/{id}/retry` | `runtime_tasks.py` | queue an exhausted run again ([retry policy](background-workers-runtime.md#retry-policy)) |
| `/api/runtime/tasks` | `runtime_tasks.py` | The Runs tab: automation runs, one-off runs and background steps, with step traces and their chat; `DELETE /triggers/{id}` and `DELETE /delegations/{id}` take one that has not started out of the queue (`409` once it has) |
| `/api/tools` | `tools.py` | tool registry (each entry with its Tools page category, service card and line, from `tool_catalog.py`; `available` is false for a tool whose outside service is not connected, from `capability_profile.unavailable_tool_ids`), tool policies, category policies (`PUT /category-policies/{category}/{scope}`), policy modes, injection classifier, remote MCP servers and OAuth |
| `/api/tools/a2a-agents` | `a2a.py` | remote A2A agents (static token or Janus pairing secret); `pending` answers still awaited; `{id}/inbound` lets a paired Janus ask back over a connection |
| `/api/a2a/peers` | `a2a_peers.py` | paired A2A peers: pair, share tools, answer tier, rotate secret, switch off, unpair; `questions` with approve and decline |
| `/.well-known/agent-card.json`, `/api/a2a/token`, `/api/a2a/rpc`, `/api/a2a/connect` | `a2a_peers.py` | public A2A server: card, secret-for-token exchange, JSON-RPC, long poll of peers that cannot be called (bearer token) |
| `/api/chat/attachments` | `chat_attachments.py` | files for chat messages: upload before sending (`POST`, multipart), show or download (`GET /{id}`), take back an unsent one (`DELETE /{id}`) |
| `/api/suggestions/counts` | `suggestions.py` | open suggestions by kind (planner, skills, character, wiki, knowledge) for the navigation's counts |
| `/api`, `/api/skills/suggestions` | `skills.py`, `skill_suggestions.py` | skill library, catalog discovery and import; skill suggestions: list, dismiss, and the threshold (`/settings`) |
| `/api/stats` | `stats.py` | per-user stats: mail, triggers, memory, messaging, approvals, LLM usage with estimated cost |
| `/api/year-review` | `year_review.py` | one calendar year (`year`, `timezone`) as totals and a timeline per top-level topic; computed on request without a model; `POST /wrapped` adds a story with texts by the chat model, not stored |
| `/api/status` | `status.py` | `health`, `workers`, `summary`, `version` |
| `/api/web-search` | `web_search.py` | web search backend settings |
| `/api/self-evolution` | `self_evolution.py` | self-evolution settings, caps and audit |
| `/api/whatsapp` | `whatsapp.py` | accounts, pairing sessions, conversations, messages |
| `/api/speech` | `speech.py` | speech settings (change: admin), recording to text, text to audio; see [Speech](#speech) |
| `/api/telegram` | `telegram.py` | link, test and unlink the user's bot, switch the Telegram chat |
| `/api/vacation` | `vacation.py` | vacation mode: status, plan, change, end, confirm or dismiss a calendar proposal, VIP senders |
| `/api/webhooks` | `webhooks.py` | webhook endpoints, plus the public `POST /api/webhooks/in/{key}` |
| `/api/docs` | `docs.py` | in-app documentation (login required) |
| `/dev/storybook` | `dev.py` | the built Storybook, admin only |

The router list in `app_factory.py` is the source of truth; `src/janus/api/CODEMAP.md` maps each file.

## Speech

`services/speech.py` turns recordings into text and replies into audio. Listening and speaking are separate choices in `settings` (`speech_provider`, `voice_provider`); without one, or while its key or address is missing, the browser does that half.

| Provider | Listens | Speaks | Credential |
| --- | --- | --- | --- |
| `openai` | `gpt-transcribe` | no: its text-to-speech endpoint shuts down in January 2027 | the stored OpenAI key |
| `gemini` | `gemini-transcribe-1` | `gemini-3.8-flash-lite-tts` | the stored Gemini key |
| `local` | `whisper-1` | `tts-1` | none; any server with OpenAI's audio endpoints at `speech_base_url` |

Models, voice and language can be changed.

- `POST /api/speech/transcribe` takes a recording (at most 15 MB) and optionally the caller's `conversation_id`. The provider also gets hints: the last 600 characters of that conversation, the character's name and up to 40 active topic titles. The model uses them while it listens; nothing rewrites the text afterwards. Neither the recording nor the text is stored; Gemini is called with `store: false`.
- `POST /api/speech/speak` takes at most 2,000 characters and answers with an audio file (`no-store`).
- Every signed-in user may use both; `PUT /api/speech` and reading `speech_base_url` need an administrator. A provider failure is a 502 with a short message that never contains the key.

## WebSockets

All three authenticate with `get_websocket_user_or_none` (cookie or bearer JWT), check `Origin` against `request_origin.browser_origins`, and close anonymous connections with code 1008. None holds a database session while idle.

### `/ws/chat`

Each browser tab watches one conversation at a time (`websocket/chat.py`; sockets of a session: `websocket/chat_inbox.py`). The conversation's session works on without a socket, and a socket that opens it joins (see [Chat](background-workers-runtime.md#chat)). The server sends text frames; control frames start with a marker:

| Frame | Meaning |
| --- | --- |
| `__CONVERSATION_ID__:<id>` | the conversation this socket is bound to |
| `__TOOL_SELECTION__:<json>` | the step's authorized tools, denials and toolset choice |
| `__START__` / `__END__` | a reply begins / is committed |
| `__TURN_SOURCES__:<json>` | before `__END__`, only to clients with tool events: the memory facts and history lines the turn's tools returned (`kind`, `id`, `text`, `conversation_id`), from `TurnTrace.sources`; not stored |
| plain text | reply text, streamed |
| `__TOOL_EVENT__:<json>` | one phase of a tool call (`start`, then `end`, `error` or `blocked`) |
| `__PLAN_EVENT__:<json>` | a turn step (one model round that called tools) changed status |
| `__TOOL_APPROVAL__:<json>` | an approval card for a `confirmation="required"` call |
| `__UI_ACTION__:<json>` | a page action for the client to perform |
| `__UI_INTROSPECT__:<json>` | a request for the page outline or element styles |
| `__UI_BLOCK__:<json>` | a structured block for the reply |
| `__RESUME__:<json>` | with `resume=1`, after `__CONVERSATION_ID__` of a stored conversation: `running`, `user_message_id` (the message the running reply answers), `last_message_id`, `queued` (`id`, `text` and, with files, the number of `attachments` of messages waiting on the server) and `error` (why an unwatched reply failed). The frames of the running turn so far follow |
| `__USER_MESSAGE__:{"id","text"}` | with `resume=1`: a message this socket did not send is answered next; with files also `attachments` |
| `__STEERED__:{"id","mode","text"}` | a `steer` message was read by the running reply (`inline`) or runs as the next turn (`next`) |
| `__STOPPED__` | the reply was stopped; its `__END__` follows |
| `__ERROR__:<message>` | the turn failed; the socket closes |

The structured frames go only to clients that open `/ws/chat?tool_events=1`. Others get only text, `__START__`, `__END__` and errors. A client without a web page (the iOS app) adds `&page_ui=0`: it keeps tool events, plan events and approval requests, while page actions, UI blocks and introspection requests are refused as for a client that did not opt in. Inbound frames are a plain-text message, a JSON message with `page_context`, an optional client `id` (and `"input_mode": "voice"` for a spoken one), a `tool_approval` answer, a `ui_action_result`, a `ui_introspection_result`, `{"type": "stop"}` or `{"type": "steer", "id", "text"}`.

A message frame may name up to 6 uploaded files in `attachments` (ids from `POST /api/chat/attachments`); its `text` may then be empty. Unknown and foreign ids are ignored.

A conversation runs one turn at a time; different conversations run side by side. A message sent during a turn is queued and runs after it (the web client holds its own queue, sends the next message once `__END__` arrived, and hands the rest over when the user leaves the chat). `stop` ends the running turn: a call waiting for approval is refused (`stopped`), calls that have not started are refused, and a call already running finishes first; the partial reply is stored with a closing `_Stopped._`. `steer` adds a message to the running turn: the agent reads it at its next step, and it is stored as a user message before the reply; one the turn did not reach runs as the next message. Outside a turn, `steer` is an ordinary message. The runtime side of every frame is in [Background workers and runtime](background-workers-runtime.md#chat).

### `/ws/briefing`

Sends today's completed Morning briefing run (today in the definition's timezone). When there is none, or the client passes `?refresh=1`, it runs the built-in inline first. `?timezone=` lets the server move a still-unedited briefing off UTC. The text arrives as one message.

### `/ws/changes`

Tells a tab which data domains changed so it can refetch (`websocket/changes.py`, `domain_changes.py`).

- **Frames (server to client only):** `{"type":"ready"}` on subscribe, `{"type":"changed","domains":[...]}` after a commit (bursts within 100 ms coalesced), `{"type":"ping"}` every 25 s. The session is re-validated before each ping; a logged-out or revoked session is closed with 1008.
- **Payload:** domain names only, never ids or content. A user hears only about rows they own; the global skill library (`skills`) is broadcast.
- **Emission:** `domain_changes.py` hooks SQLAlchemy session events (`after_flush` for ORM instances, `do_orm_execute` for bulk updates and deletes), resolves each tracked row's owner (directly or through a parent row), and publishes on commit. A rollback drops the pending changes. Routers and services publish nothing themselves, so REST writes, chat tools, trigger runs and workers all emit the same events.
- **Domains:** `domain_changes.DOMAINS`, mirrored by `DOMAIN_QUERY_KEYS` in `frontend/src/lib/domainChanges.ts`; `tests/test_domain_changes.py` fails when they differ.
- **Limits:** the bus is in-process, so only sockets of the same process are reached. Raw SQL outside an ORM session is not observed. Domain changes never start a trigger run.

## Waiting for you

Both lists below read one registry (`services/question_sources.py`): a feature that asks the user something registers a `QuestionSource` (its kind, how to find the open items, whether it blocks work, and how a device sees it and may act on it). The shipped sources are in `services/waiting_sources.py`. A new kind of question is one registration there and no change in either list; a source without a device side is never announced to devices.

`GET /api/waiting` (`services/waiting_list.py`) is the one list behind the owl's number, its question and the `/waiting` page. It stores nothing: each item belongs to the feature that asks and is answered through that feature's route.

- `items`, blocking ones first (`is_blocking`), newest first in both parts. Blocking: `approval` and `question` (an open `replies` block with answers under the newest message of an open thread, at most 14 days old; the main chat's own questions are left out). Others: `mail`, `planner_suggestion`, `coach_question`, `peer_question`, `conversation` (unread, started by Janus, and not listed as a question), `trigger_proposal`, `vacation_proposal`, `memory_check` (an old fact Janus asks about, see `services/memory_aging.py`; answered by the fact's own `PATCH` or `DELETE`), `memory_question` (an entry Janus is unsure whether to remember, see `services/memory_proposals.py`; answered by `POST /api/memory/proposals/{id}`).
- `tidying`: counts of `knowledge`, `wiki`, `skills` and `character` suggestions, not part of the owl's number.
- `POST /api/waiting/approvals/{id}` with `{"decision": "approve" | "deny" | "always"}` answers a [parked approval](background-workers-runtime.md#chat); `404` once it is answered. It needs a web session.

## Action inbox

`services/inbox_service.py` aggregates what waits for the user: tool calls that have waited for approval in a chat for 20 seconds (`chat_approval`, read from `chat_approvals`, gone once answered), unread Janus-started conversations, pending planner suggestions, proposed trigger definitions, vacations found in the calendar, open questions of [coaches](coaches.md) and peer questions waiting for approval. `GET /api/inbox` returns at most 50 items (20 per source), newest first, with an `ETag` for cheap polling. Titles and summaries are untrusted text, cut and stripped of control and bidi characters. `POST /api/inbox/{kind}/{id}/{action}` runs `mark_read` (conversations) or `dismiss` (planner suggestions, vacation proposals, coach questions); anything else is `404`. Chat approvals, trigger proposals and peer questions are listed but can only be approved in the web app. A device token never gets items that arrived during a [vacation](background-workers-runtime.md#vacation-mode). Device tokens are covered in [auth and security](auth-security.md#device-tokens).


## Janus as an MCP server

`POST /api/mcp` (`api/mcp_server.py`, `services/mcp_server.py`, tools in `services/mcp_server_tools.py`) speaks the Model Context Protocol over Streamable HTTP, opened by a [device token](auth-security.md#device-tokens) of the `mcp` scope. Every request gets one JSON object; there is no stream, no session and no server-initiated request, so `GET` and `DELETE` answer `405`.

- **Two eras on one endpoint.** A request that carries `io.modelcontextprotocol/protocolVersion` in `params._meta` is served statelessly as revision `2026-07-28`: `server/discover`, `tools/list` and `tools/call`, results with `resultType: "complete"`, and the caching hints `ttlMs` and `cacheScope: "public"` on the first two (the tool list is the same for every caller). An `initialize` request and what follows it are served as revisions `2025-03-26` to `2025-11-25` expect, including `ping`. Notifications are accepted with `202`.
- **Header checks (2026-07-28).** `MCP-Protocol-Version`, `Mcp-Method` and, for `tools/call`, `Mcp-Name` (plain or in the Base64 sentinel form) must be present and equal the body, else `400` with JSON-RPC error `-32020`. An unsupported version answers `400` with `-32022` and the supported versions; an unknown method answers `404` with `-32601` (in the handshake era: `200` with `-32601`).
- **Tools.** `list_tasks`, `search_memory` and `search`, all marked `readOnlyHint`. They read through `LocalPlannerService.list_tasks`, `MemoryService.list_facts` (without counting as a use of the fact) and `find.find` over mail, tasks and topics, always for the token's owner. An unknown tool is JSON-RPC error `-32602`; arguments that do not fit come back as a tool result with `isError: true`, so the calling model can correct itself.
- **Limits.** `tools/call` is limited to 120 a minute per user and process (`429`, error `-32000`). A request whose `Origin` is not one of this install's own browser origins is refused with `403`.
- `tests/test_mcp_server.py` pins the wire format of both eras.

## Quick capture

`POST /api/capture/tasks` lets a phone add tasks with a [device token](auth-security.md#device-tokens) of the `tasks` scope. The body is `{"text": "..."}`, at most 4,000 characters, one task per line: `title | day`. `services/task_capture.py` reads it without a model:

- The part after the last `|` is a day in German or English words, a date, and optionally a time, resolved on the owner's clock (the Secretary's timezone). A day without a time is stored as noon there. Words that name no day stay in the title.
- The sender is expected to be a small on-device model. It splits a note; it does no calendar arithmetic.
- The answer is `201` with `created` and `summary` (one task per line with the date understood). No task, more than 20, or suspected prompt injection is `422` and adds nothing; more than ten captures a minute is `429`.

## Undo for tool calls

`services/tool_undo.py` keeps, for ten minutes (`WINDOW`), what the inverse of a chat tool call needs. Both routes need the web session.

| Route | Purpose |
| --- | --- |
| `GET /api/tool-undos` | the user's calls that can still be undone (`call_id`, `tool_name`, `kind`, `expires_at`); never the stored payload |
| `POST /api/tool-undos/{call_id}` | run the inverse once; `404` for an unknown or another user's call, `410` once it is undone or its time is up, `409` when the inverse failed (the offer stays open) |

- **Offer.** `create_local_task`, `update_calendar_event`, `relabel_email`, `relabel_emails_batch` and `add_memory_fact` call `tool_undo.offer` after they succeeded. The row in `tool_undos` is keyed by the call's id, the one its `__TOOL_EVENT__` frames and its `conversation_tool_calls` row carry. `AgentLoop` and `parked_approvals.py` set that id around the tool (`services/tool_call_scope.py`, a context variable that reaches the tool's worker thread). A run without the user sets none, so it offers nothing and reads no state beforehand.
- **Inverses** (`services/tool_undo_inverses.py`). `task_created` deletes the task through `task_sync.delete_task`, so also at its service. `event_changed` patches the event with the summary, location, description, start and end Google had before the change (`GoogleCalendarWriter.before_change` / `restore`). `mail_filed` restores priority, reasoning, confidence, read state and `corrected_at` of each mail, deletes the rules the correction created and restores the ones it changed. `fact_remembered` deletes the fact.
- **Once.** One `UPDATE ... WHERE undone_at IS NULL AND expires_at > now` claims the row before the inverse runs, so two presses or two tabs undo once. A failed inverse releases the claim.
- **The model hears of it.** `tool_undo.with_outcomes` puts one note before the user's next message in that conversation ("The user pressed Undo on ..."), once per undone call (`told`).
- **Cleanup.** Rows go with their conversation and their user.

## Web Push

A browser, or the web app installed to a Home Screen, subscribes to notifications. All routes need the web session.

| Route | Purpose |
| --- | --- |
| `GET /api/push/config` | the VAPID public key for `pushManager.subscribe` |
| `GET /api/push/subscriptions` | the user's subscriptions, with their endpoints so a browser recognizes its own |
| `POST /api/push/subscriptions` | store a subscription (`name`, `endpoint`, `keys.p256dh`, `keys.auth`); `422` for an endpoint outside the allowlist, malformed keys, or an eleventh device |
| `DELETE /api/push/subscriptions/{id}` | remove one; `404` for another user's |
| `POST /api/push/subscriptions/{id}/test` | send a test notification now; returns `{ok, error}` |
| `GET`/`PUT /api/push/preferences` | the occasions, `remind`, the quiet hours and `daily_limit`, per user; `GET` takes the browser's `timezone` for seeding and returns the clock in use |

- **Sending.** `services/web_push.py` implements the protocol on `cryptography`, `pyjwt` and `httpx`: the payload is encrypted for the browser with `aes128gcm` (RFC 8291) and the request is signed with a VAPID ES256 token (RFC 8292). Redirects are not followed. `404` and `410` mean the subscription is gone.
- **What is sent.** The `web-push` worker checks each subscribed user every 60 seconds. `services/push_notices.py` lists what there is to tell: the action inbox (always) and the occasions of `push_preferences` that are on: `replies` (an unread chat the user wrote in), `questions` (open questions of threads; one the user has seen only after 10 minutes), `tasks` (open tasks that are due) and `mail` (unread important mail that passes the user's sender and keyword filters). An open question replaces the notification about the reply that asks it. Replies, mail and tasks older than a day are not announced.
- **New.** Each subscription stores the keys it was told about (`seen_keys`) and the occasions they cover (`watched_occasions`). The first check of a device, and of an occasion that was switched on, only records what is there. Later checks send one message per new notice (`title`, `body`, `url`, `tag`, `badge` the open count without mail), or a single summary for more than three.
- **Reminders.** Approvals, questions (also of coaches and peers) and due tasks are repeated after 1 hour, 3 more hours and three times a day apart (`REMIND_AFTER`) until they are settled, unless `remind` is off. `reminders` holds the count and time per key. More than three at once become one summary.
- **Buttons.** A message for one notice gets `actions` and an `action_token` from `push_buttons.for_notice` when the notice is a question with at most two answers (the answers and Skip) or a waiting tool call (Deny). `POST /api/push/actions` applies a pressed button; see [answering from a notification](auth-security.md#answering-from-a-notification).
- **Quiet hours and the day's limit.** Web Push asks the [notification gate](background-workers-runtime.md#notification-gate) before it sends. From `quiet_start_hour` to `quiet_end_hour` nothing is sent, and the next check after them catches up. They run on the owner's clock (`coaches.setup.owner_timezone`). `daily_limit` is the most notifications of a day on all channels together (`0`: no limit); a notification counts once, however many devices show it. The test notification ignores both.
- **Failures.** A gone subscription is deleted. Any other failure is recorded on the row (`failure_count`, `last_error`) and the unsent notices are retried on the next check; after three failed checks they are given up.
- **Limits.** Ten subscriptions per user. An endpoint that is subscribed again replaces its row, also across users, so a browser belongs to the user who subscribed last.

The browser side is covered in [frontend](frontend.md#installable-web-app-and-web-push), the trust boundary in [auth and security](auth-security.md#web-push).

## Status and events

- `GET /api/status/health`: public liveness with version; `500` with `unhealthy_account_count` when a mail monitor is stale; it never names an account. Used by deploy checks.
- `GET /api/status/summary`: service groups (mail, planner, WhatsApp, LLM, knowledge search) with `operational`, `degraded`, `outage` or `unknown`; the overall state is the worst top-level state. Built by `status_service.get_status_overview` from worker state, sync timestamps and the stored LLM probe.
- `GET /api/status/version?since=X.Y.Z`: running version, changelog path, and up to five release-note entries newer than `since` (`services/changelog_service.py`).
- `GET /api/events`: newest-first pages (`limit` ≤ 200) filtered by type, source and time range. Admins read every row; other users read rows with their own `user_id` (`services/event_service.visible_events_condition`).

## In-app documentation API

`services/docs_service.py` serves both `/api/docs` and the agent's `docs` toolbox.

- `GET /api/docs/nav` parses `docs/zensical.toml` so the app shows the same navigation as the docs site.
- `GET /api/docs/{path}` returns one Markdown file from `docs/docs`. The path must resolve to a regular file inside `docs/docs`; `..`, absolute paths and outward symlinks are "not found".
- Two root files are served through aliases: `tech-spec.md` (the root `TECH_SPEC.md`) and `changelog.md` (`CHANGELOG.md`).
- The router requires a login. The agent toolbox additionally skips `docs/docs/reviews/`.

## OpenAPI and generated types

The schema is exported offline by `scripts/export_openapi.py`: it builds the app object in-process, with no server, startup hooks, workers, database or network, and does not depend on `/openapi.json` being served. The committed schema is `frontend/src/generated/openapi.json`; `npm run generate:types` writes `frontend/src/generated/api.d.ts` from it.

- `task openapi:generate` refreshes both after an API change.
- `task openapi:check` (CI job `openapi-check`) fails when either file drifts from the backend.

Response shapes must therefore be stable pydantic models. Critical responses are also validated at runtime in the frontend (see [frontend](frontend.md#api-client-and-validation)).
