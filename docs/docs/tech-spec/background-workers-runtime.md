# Background Workers and Runtime Model

Janus is one agent per user. Its identity is the user's **character profile** (`character.py`, `character_profiles`) plus the shared skill library (`agent_skills`). Everything it does outside chat is a **trigger** (one run, a `runtime_triggers` row), usually of a saved **trigger definition** (`trigger_definitions`). There are no agent definitions and no handoffs between agents. The safety rules these mechanics enforce are specified in [LLM and agent safety](llm-agent-safety.md).

## Plan-driven runtime

Every unit of agent work, in chat or unattended, goes through the same pipeline.

| Module | Role |
| --- | --- |
| `plan_graph.py` | `Plan`, `PlanStep`, `PlanGraph`; plan statuses `draft`, `active`, `waiting`, `completed`, `failed`; step statuses `pending`, `running`, `waiting`, `completed`, `failed` |
| `agent_runtime.py` | `TaskContext`, `PlanDrivenRuntime` (`run`/`resume`), system prompt assembly (`build_janus_system_prompt`) |
| `plan_state.py` | persists a plan graph per owner and task in `plan_runtime_states` with optimistic revisions; decodes step results for history views |
| `runtime_adapter.py` | `RuntimeAdapter.prepare_step()`: the one place a step's toolset is authorized and built |
| `unattended_execution.py` | authorizes and runs an unattended step (trigger, automation, delegated), formats its result |
| `services/agent_loop.py` | the one tool-calling loop (`AgentLoop`): chat streams it, unattended steps run it to the end |
| `agent_task_runner.py` | the bounded synchronous tool loop for unattended steps |
| `toolset_selection.py` | the utility-model pick that narrows a step's toolset |

A chat turn is one plan step (`step_id` `chat-conversation-<id>::message-<n>`). A trigger run is a one-step plan whose task id is the trigger's. A delegated child is its own one-step plan under a child task id.

**System prompt.** Every surface renders `build_janus_system_prompt(character, skill_library, character_state=..., memory_index=...)`: the constitution (with its `additional_instructions`), the current adaptive character state, the shared tool-availability rules, the untrusted-content policy, the memory guidance (`MEMORY_GUIDANCE`), the memory index and the skill index. The always-injected layer stays small and works as an index, following Anthropic's "The components of agent memory" (2026):

- **Memory guidance** says what memory is *for* (a future session relies on it without the user repeating it), asks Janus to look in memory before answering something that depends on the user's preferences, people, projects or decisions, and to write a fact when asked or when something is clearly worth remembering. It sets no fixed rules about what to write.
- **Memory index** (`services/memory_curation.py`, `index_facts`): at most 15 active facts (`INDEX_MAX_FACTS`) and 2,000 characters (`INDEX_MAX_CHARS`), each line `- [fact <id>] <summary>`. Pinned facts come first, then facts the [Memory review](#memory-review) promoted after confirming them; hidden facts never appear. It is rendered inside an escaped `<memory_index>` data block.
- **Skill index**: one line per skill (`- **<name>**: <description>`, 300 characters). Janus loads a skill's full text with `read_skill(name)`, a `core` tool and therefore offered on every surface and in every task mode (`tool_policy.ALWAYS_ON_TOOL_IDS`); the index asks it to look for a fitting skill before it starts a task. The mail classifier is one tool-less model call, so `build_janus_mail_ingestion_guidance` still renders the skills' full text.

 Chat adds `CHAT_PROGRESS_UPDATES` (a short plan before the first tool call and one line per round) and `CHAT_ASKING` (act on a yes in the same reply, look for evidence before asking whether something happened, ask with buttons, leave skipped questions alone). Unattended callers append run guidance (nobody is present; report `BLOCKED` and `ERROR` answers plainly). `/ws/chat` renders the prompt per message, so an approved character change applies from the next message.

## Tool registry

`tool_registry.py` defines `ToolRegistryEntry`; `agent_tools.py` builds `DEFAULT_TOOL_REGISTRY` from the toolbox modules in `agent_toolboxes/`. An entry is a whole toolbox; its id is what policies, definitions and the UI refer to.

| Field | Meaning |
| --- | --- |
| `id` | toolbox id, e.g. `mail.send` |
| `operation` | `read`, `write`, `mixed` or `admin`; only `read` entries are delegable |
| `risk_level` | `low`, `medium`, `high` (shown in the UI and on approval cards) |
| `confirmation` | `never`, `recommended` or `required`; `required` means an approval card in chat and *Off* by default unattended |
| `always_allowed_in_chat` | a `required` entry whose chat value defaults to `always` (`planner.local.write`: its writes stay in Janus and delete nothing); unattended it is still *Off* |
| `required_capabilities` | capabilities the step must hold (from `capability_profile`) |
| `enabled_when` | a predicate over real state: connected integrations, admin, plan-step identity, task mode, operator settings |
| `reads_untrusted_content` | output is spotlighted and scanned for prompt injection |
| `docs_ref` | the section of the user page `tools.md` that explains it; cited by refusals |

**Capabilities.** `capability_profile.user_connected_capabilities()` derives capabilities from real state: an active mail account grants the mail capabilities, an enabled WhatsApp account grants `whatsapp`, a configured web search backend grants `web_search`, and so on. `core`, `memory`, `topics`, `knowledge`, `wiki`, `planner.local`, `triggers`, `skills` and `mcp` are always granted.

**Toolboxes.** The `required` entries (approval in chat, *Off* unattended by default) are marked.

| Group | Entries |
| --- | --- |
| Core and history | `core`, `events`, `trigger-history`, `docs` |
| Mail | `mail`, `mail.label`, `mail.processing`, `mail.send` (required), `rules`, `rules.write` (required) |
| Planner | `calendar`, `calendar.write` (required), `jira`, `planner.local`, `planner.local.write` (required), `planner.suggestions`, `planner.suggestions.review`, `planner.suggest`, `coaches`, `coaches.start` (required, chat only) |
| Microsoft and Azure | `microsoft.mail`, `microsoft.calendar`, `microsoft.teams`, `microsoft.mail.send` (required), `microsoft.teams.send` (required), `azure.resources` |
| Messaging | `whatsapp`, `whatsapp.send` (required), `whatsapp.notify_me`, `telegram.notify`, `conversations.start`, `threads` (main chat and its threads only) |
| Knowledge | `memory`, `topics`, `knowledge`, `artifacts`, `drive`, `drive.write` (both required), `wiki`, `wiki.propose` (required), `character`, `character.propose` |
| Web and integrations | `web_search`, `web_fetch` (required), `github` (required), `github.issues` (required), `linear` (required), `dashboard` |
| Automation | `triggers`, `triggers.propose`, `delegation`, `skills` (required, admin) |
| Chat UI | `ui_actions`, `ui_blocks`, `ui_introspection`, `images` |
| Operator opt-in | `shell` (required, admin), `coding_agents` (required, admin), `self_evolution` (required, own switch) |
| Per user, at run time | `mcp.<server>.<tool>` (remote MCP), `a2a.<id>` (remote agents) |

**Managed registry.** Chat builds its registry per message with `agent_tools.build_managed_registry(db, user)`: the default registry plus the user's remote MCP tools (enabled server and tool, last discovery `ready`; `agent_toolboxes/remote_mcp.py`) and switched-on remote agents with a fetched card (`agent_toolboxes/remote_agents.py`). Remote entries are `reads_untrusted_content` and enabled only in chat, unless the owner chose *Unattended: Allow everything*. A remote MCP tool is `confirmation="never"` only when the server marks it `readOnlyHint: true`; every other remote entry is `required`.

## Task modes

| Mode | Used by | Allowed entries |
| --- | --- | --- |
| `chat` | `/ws/chat` | fixed list `TASK_MODE_ALLOWED_TOOL_IDS["chat"]` plus the user's remote ids |
| `briefing`, `digest` | audit-only step recorded while building briefing context | fixed lists |
| `ingestion` | audit-only step of the synchronous mail classifier | fixed list |
| `trigger` | ad-hoc API runs, Janus follow-ups | every entry the tool policy offers |
| `automation` | definition runs, built-ins included | the definition's `tool_ids` plus `core`, minus locked entries |
| `delegated` | child tasks | the stored parent grant plus `core` (a peer's question: only what the owner picked), read-only entries only |

`runtime_adapter.KNOWN_TASK_MODES` is the union. The unattended modes have no fixed list; `tool_policy.unattended_tool_sets` computes theirs.

## Step authorization

`RuntimeAdapter.prepare_step()` turns a request into a `PreparedStep` (tools, denials, the turn trace, the effective toolset). In order:

1. **Authorize.** `ToolRegistry.authorize()` intersects the requested ids with the allowed ids, `enabled_when` and the granted capabilities. Denials carry a stable reason: `unknown_tool`, `not_allowlisted`, `disabled_by_context`, `missing_capability`.
2. **Narrow.** A toolset choice (below) keeps only authorized entries it names, plus the anchors (`core`, `docs`, `threads`, `ui_blocks`).
3. **Confirm.** Entries with `confirmation="required"` must be in `confirmed_tool_ids`, else they are denied `confirmation_required`. Entries in `blocked_tool_ids` are refused whatever their level. In chat, an `approval_gate` builds the unconfirmed `required` entries anyway and wraps each tool so the call waits for the user.
4. **Withhold names.** `TASK_MODE_WITHHELD_TOOL_NAMES["trigger"]` drops `delete_fact`, `set_dashboard_widget_prompt` and `clear_dashboard_widget_prompt` from ad-hoc trigger runs.
5. **Build and wrap.** Each tool is wrapped (outermost first): approval gate, error guard, trace. The trace records every successful call in the step's `TurnTrace`, spotlights output of `reads_untrusted_content` entries, scans it, and after a detection refuses consequential tools for the rest of the step.
6. **Stubs.** Unattended steps pass `refusal_stubs=True`: an entry denied `confirmation_required`, `missing_capability` or `disabled_by_context` is still offered with its real name and arguments, but answers `BLOCKED: <tool> was not run because <reason>. Nothing was changed. See the docs: <docs_ref>.`, logs a `WARNING` and is recorded in the step's `ToolCallLog`. Unknown and not-allowlisted entries get no stub.
7. **Error guard.** With `guard_tool_errors=True` (chat and unattended) a raising tool answers `ERROR: <tool> failed: <detail>` instead of aborting.

`unattended_execution.format_step_result` appends `Refused tool calls:`, `Failed tool calls:`, `Suspected prompt injection:` and `Tool selection:` lines to a stored result, so a run cannot silently claim an action it was refused.

## Brain-selected toolsets

`toolset_selection.py` lets the utility model pick the toolboxes a task needs, which shrinks the prompt (about 63 tools to 8 on a typical chat turn).

- **Selector.** `choose_toolset()` makes one utility-model call (one line per candidate plus the task in `<task>` tags) on a daemon thread, bounded by `JANUS_TOOL_SELECTION_TIMEOUT_SECONDS` (default 10) on a client with no retries. At most four selections run at once; when all slots are busy the step falls back immediately.
- **Parsing.** Only `{"tool_ids": [...], "reason": "..."}` is accepted (at most 40 ids). Errors, timeouts, malformed or empty answers, or no utility model give `source="fallback"`: the full authorized set. Three or fewer candidates give `source="unnarrowed"` without a call. `JANUS_TOOL_SELECTION_ENABLED=false` turns selection off.
- **Untrusted input.** `narrow()` runs after authorization and before confirmation, so the pick can only shrink the authorized set; unauthorized ids are trimmed and recorded. It narrows the grant a delegated child inherits too.
- **Where.** Every chat message; ad-hoc `trigger` runs; delegated children whose step names no tools. Definition runs keep their configured tools.
- **Persistence.** `runtime_tool_selections` (unique per user, task and step) via `services/toolset_store.py`. A retried step, a re-picked-up child or a continuation step reuses the stored pick (`source="persisted"`), re-trimmed against current policy.
- **Widening.** Chat carries the previous pick forward and adds `request_tools(tool_ids, reason)`, which accepts only authorized-but-unselected ids, stores them, and offers them from the next model call of the same reply (`offered_tools.py`; `prepare_step(build_left_out=True)` built them with every guard of the step). The selector also sees the end of the reply the user answers, because "yes, do it" names no tool. It answers `BLOCKED` after a suspected injection. Unattended runs never get it.
- **On demand (chat, the default).** With `tool_selection_mode = on_demand`, `core_selector` stands in for the utility model: no model call, the choice is `CORE_TOOL_IDS` (memory, knowledge, tasks, read mail) plus the anchors and what the conversation already loaded. `request_tools` lists every other authorized toolbox with one line on what it does. The choice is stored and traced like a selected one.
- **Trace.** `__TOOL_SELECTION__` carries the choice; the Runs tab shows the `Tool selection:` line of each step.

## Tool policy mechanics

`tool_policy.py` decides what an unattended run may use and what chat runs without asking (`tool_category_policy.py` stores the category settings it reads). Storage: `tool_policies` (one optional override row per user and entry: `unattended_allowed`, `chat_mode`), `tool_category_policies` (one optional row per user, category and operation class, same two columns) and `tool_policy_modes` (per user: `unattended_mode`, `chat_mode`, each `per_tool` or `allow_all`).

**Layers.** For one entry and one switch, the first of these that has a value wins; a locked entry never gets past the lock:

1. the entry's own override (`tool_policies`);
2. its category's setting for the entry's class (`tool_category_policies`): the category comes from `tool_catalog.PLACEMENTS` (an entry outside it, such as a remote tool, has no category layer), and the class is `read` for `operation="read"` and `write` for `write`, `mixed` and `admin`;
3. the user's mode (`allow_all`);
4. the registry default (`default_unattended_allowed`, `default_chat_mode`).

So a specific setting beats its category's, which beats the blanket mode. *Allow everything* is the weakest layer: an entry or category that is explicitly *Off* (or, in chat, *Ask every time*) stays so. `describe_policies` reports which layer sets the shown switch as `unattended_source` and `chat_source` (`tool`, `category`, `default`, `locked`), and its `default_*` fields are what a Reset returns to (the category's value, else the registry default); `effective_*` also count the mode.

**Unattended.** `unattended_tool_sets(db, user_id, entries, task_mode=, narrowed_to=, definition=)` returns `(offered, confirmed)`:

- *offered* = every entry not locked (`locked_reason`: `LOCKED_UNATTENDED`, plus every `mcp.*`/`a2a.*` id), intersected with `narrowed_to` (a definition's tools plus `core`, or a child's stored grant), and for `delegated` only `operation="read"` entries;
- *confirmed* = offered ∩ (entries the user allows ∪ a user-authored definition's `tool_ids` ∪ an approved Janus-drafted definition's `tool_ids` while its approval fingerprint matches);
- the adapter gets `allowed_tool_ids=offered`, `confirmed_tool_ids=confirmed`, `blocked_tool_ids=offered − confirmed`.

The default switch value is *Allowed* unless the entry is `confirmation="required"` (`default_unattended_allowed`). `PUT /api/tools/policies/{tool_id}` with `{"unattended_allowed": true|false|null}` overrides it (`null` resets); a locked entry answers `422`. `SWITCH_GOVERNED` entries (`self_evolution`) have no override: their allowance is their own feature switch, and a definition naming them never overrides it.

With `unattended_mode = "allow_all"`, *offered* also includes `images` (`ALLOW_ALL_UNLOCKS`) and the remote ids (the run then builds the managed registry and sets `ToolBuildContext.unattended_allow_all`), and *confirmed* is every offered entry that no entry or category setting turns off, except a switch-governed one whose switch is off. Delegated narrowing, withheld names, the chain guard and injection escalation still apply.

**Chat.** Only `required` entries have a chat value (`ask`, `always`, `off`), taken from the layers above (the mode counts as `always` while the user's chat mode is `allow_all`; the default is `ask`, or `always` for an entry with `always_allowed_in_chat`). `chat_preconfirmed_tool_ids` = every non-`required` entry plus `required` entries whose value is `always`. `chat_withheld_tool_ids` = `required` entries whose value is `off`; they are removed from the request, so they are neither built nor offered. An approval card's **Always allow** answer stores `always` for that entry.

**Category settings.** `PUT /api/tools/category-policies/{category}/{scope}` (`scope` = `read` or `write`) with `{"unattended_allowed": true|false|null, "chat_mode": "ask"|"always"|"off"|null}` sets or (`null`) resets a field; an unknown category or scope answers `404`. `GET /api/tools/registry` returns each category with its stored `read` and `write` values. A category setting never changes a locked entry and never reaches a switch-governed one.

## Chat

Every conversation has its own session, independent of every other and of the browser (`websocket/chat.py`, one `serve_chat` loop per live conversation). The session knows no WebSocket: each client is a `ChatTransport` (`websocket/chat_transport.py`, text frames in and out), which a browser's socket, a thread without a browser and the linked Telegram chat each implement; `ws_chat` only accepts the socket and hands it over. A session is a `ChatSession`; each turn has three parts, `_prepare` (store the message, choose the tools, build what the model is sent), `_run` (stream the reply) and `_finish` (store the reply), with a `ChatTurn` carrying what one part hands to the next. What the session tells its clients are events with one wire form each, a text frame (`websocket/chat_frames.py`): the session and the inbox build them there, and a client that is no browser reads them with `chat_frames.parse` instead of looking at prefixes. Per inbound message the session:

1. parses the frame (`services/page_context.parse_message_frame`): plain text, or `{"type":"message","text":...,"page_context":{...}}`, optionally with `"input_mode":"voice"`;
2. renders the system prompt and builds the managed registry and `RuntimeAdapter` fresh (nothing is cached for the session);
3. drops *Off in chat* entries, asks the selector for a toolset (off the event loop), and calls `prepare_step(approval_gate=..., turn_guard=..., guard_tool_errors=True)`;
4. renders the page snapshot into the model's copy of the message as an untrusted `<page_context>` block (never stored); a voice message also gets a note asking for a short reply without markdown (never stored);
5. streams `__TOOL_SELECTION__`, `__START__`, the reply and the side frames;
6. commits the assistant message, its tool calls and UI blocks before `__END__`; then the title of a new conversation commits separately.

Details:

- **Independent of the browser.** The user message is committed before the turn starts. A socket that closes only leaves: the turn, the messages already sent and a waiting approval go on, and the session ends once nobody watches and nothing is left to do. A socket that opens a conversation whose session is live joins it, so several tabs can watch one chat. `services/live_chats.py` is the in-process registry of live sessions, keyed by owner and conversation; it also feeds `activity` (`running`, `approval`) of the conversation list, and changes publish the `conversations` domain. A reply that ends unwatched marks the conversation `unread`; an unwatched failure is kept in memory and told on the next visit. Deleting a conversation stops its running turn.
- **Joining a running turn.** `ChatInbox` keeps the frames of the running turn. A joining socket gets them, without approval requests that are already settled, then the live ones. Page actions and introspection requests go to one attached web page, are never replayed, and answer `disconnected` while none is attached.
- **Restart.** Sessions live in the process: a restart ends them. The backend waits at most 20 seconds for running turns (`timeout_graceful_shutdown`), and closing sockets for a restart (1012) refuses waiting approvals.
- **Worker threads.** Chat tools, also the ones waiting for approval, block a thread of the event loop's default executor, sized to 64 at startup (`app_factory.CHAT_WORKER_THREADS`) so waiting chats do not hold up others.
- **Database sessions.** The chat's session must not hold a write transaction while tools run: mutating tools write through `run_isolated_tool_mutation` (`agent_toolboxes/shared.py`) on a second session. The model may call several tools at once, and each runs on its own worker thread with the chat's session, so `guarded_tools.py` runs them one at a time (`database.exclusive_session`): two threads on one SQLite connection crash the process. A tool that waits for the web gives the session back meanwhile (`database.released_session`). A conversation deleted mid-turn rolls the turn back and ends the session with `__ERROR__:This conversation was deleted.`
- **Inbound reader.** `ChatInbox` (`websocket/chat_inbox.py`) owns `receive_text()` of every attached socket: approval, page-action and introspection answers resolve pending futures, `stop` and `steer` go to the turn control; everything else queues as the next message (at most 8; one more ends the session with 1008).
- **Stop and steer.** `websocket/chat_turn_control.py` (`TurnControl`, one per session). `stop` refuses waiting approvals (`stopped`) and, through the `turn_guard` wrapper inside the approval gate, every call that has not started (`BLOCKED`, call log `user_stopped`). `stoppable()` then waits until no call runs (none inside the guard, none with a `start` event but no end), cancels the model stream, and the turn stores the partial reply with `_Stopped._` and sends `__STOPPED__` before `__END__`. A running tool is never interrupted, so no worker thread still uses the chat's database session when the turn commits. `steer` messages wait in the control until the agent's next step: `format_scratchpad` (the agent's `message_formatter`) places each after the steps before it, as a human message, so the model reads it before deciding what to do next. Each one read is stored as a user message before the reply and announced as `__STEERED__` `inline`; the history joins consecutive user messages into one turn. One the turn did not reach (it was writing its final answer, or was stopped) runs as the next message, announced as `next`.
- **The loop.** `AgentLoop` (`services/agent_loop.py`) is the one tool-calling loop of chat and of unattended steps: a round is one model call; the model answers, or asks for tools whose results it reads in the next round. It binds the tools anew before every round (so `request_tools` takes effect in the same reply), answers a tool name that does not exist instead of failing, and ends at its round or time limit with `limit_reached` instead of a made-up answer. Tools of one round run one after the other: they share the reply's database session, which must never be used by two threads at once. Chat reads the loop as events (`on_chat_model_*`, `on_tool_*`); `TurnControl.format_scratchpad` places steering messages between its steps.
- **Step limit.** A chat reply takes at most `chat_max_steps` model rounds (`StepLimit` in `services/agent_events.py`, handed to `LLMService.stream_agent_chat`). When the agent stops there unfinished, the session ends the reply with a note and a `replies` block whose one answer is *Continue*; the answer is an ordinary message, so the next turn goes on from the stored history with its tool calls. A client that shows no blocks reads in the note what to write.
- **Tool events.** `services/tool_call_events.py` turns LangChain tool events into `__TOOL_EVENT__` frames (`call_id`, `tool_id`, `tool_name`, `phase`, redacted `args`, `result_preview` cut to 4 KB, `duration_ms`, `step_id`, `approval`). Argument keys that look like secrets, and whole `Bearer …`/`Basic …` values, are replaced with `[redacted]`. The last frame of each call is stored as a `conversation_tool_calls` row whether or not the client opted in. A finished call also yields a private `__TOOL_HISTORY__` frame just before its terminal frame (so a stopped reply cannot lose it), never sent to a client: the redacted arguments with strings kept whole (16,000 characters) and the answer exactly as the model saw it, spotlighted when untrusted (24,000 characters, a cut boundary closed again). They are stored as `model_args` and `model_output`; the conversations API does not serve them.
- **History.** Each turn the model gets the conversation so far, rebuilt from the stored messages (`services/chat_history.py`) and extended in memory after each turn. A turn keeps its reply's tool calls, replayed by `services/llm_messages.py` as the same tool-call and tool-result messages the model produced and read in that turn, so what a tool read (a mail, a page) is still there after the user corrects a draft. Replayed call ids are rebuilt per position (`janus_history_<turn>_<call>`), so a provider switch mid-conversation still gets valid ids. Calls keep full arguments and results within the newest 6 turns and 60,000 characters of arguments and results in all, newest call first. Other calls of the newest 20 turns, at most 40, stay listed with shortened arguments (600 characters) and a note to call the tool again; older turns are text only. Untrusted results replayed in full are recorded in the turn trace like reads of this turn, so a draft automation is still labelled as made after untrusted content. A call that never finished gets a "no result" note, a reply that was never stored a placeholder, and a result that carried the suspected-injection warning is withheld (see [LLM and agent safety](llm-agent-safety.md#prompt-injection-guardrails)). Rows from before `model_output` existed replay `args` and `result_preview`. The main chat's older turns come as one summary ([Main chat and threads](#main-chat-and-threads)).
- **Approval gate.** `services/tool_approval.py` (`ToolApprovalBroker`). The tool's worker thread blocks while the event loop sends `__TOOL_APPROVAL__` (tool, reason, redacted args, timeout) and awaits a per-call future. Answers: `approve`, `always`, `deny`. Deny, a stopped reply, or a client without `tool_events=1` answer `BLOCKED` and are stored in `approval` (`denied`, `stopped`, `unavailable`). No answer within `JANUS_CHAT_TOOL_APPROVAL_TIMEOUT_SECONDS` (900), or the end of the session, parks the call (`waiting`): the tool tells the model that the request is still open, and the reply goes on. An approval covers exactly one call with the arguments shown. Leaving the chat does not refuse the call: it waits on, and the same user answers it after opening that conversation again. No other conversation or user can. A call that waits longer than 20 seconds is listed in the action inbox as `chat_approval`, which also sends a [Web Push](backend-api.md#web-push) message that opens the chat.
- **Parked approvals.** Every request is a row in `chat_approvals` (`services/chat_approvals.py`) from the moment it is asked, so it survives a restart. The same call asked again while it waits adds no second request. `POST /api/waiting/approvals/{id}` answers it (`parked_approvals.py`): a reply that still waits gets the decision; otherwise a daemon thread runs the stored call and starts a turn in that conversation in which the model reads the outcome (`WAITING` to `RUNNING` to `RAN`, or `DENIED`). If a turn is already running there, the next one reads it. The stored tool call then shows the outcome, and the row is deleted. A call that was running when the process ended is reported as unclear and never repeated. Closing a thread deletes its open requests; Janus cannot close a thread that has one.
- **Turn steps.** `services/plan_step_events.py` turns each model round that called tools into a step and streams `__PLAN_EVENT__` frames (`step_id`, `index`, `status`, `tool_names`). Steps are live only, never stored; the reply keeps only where the note written before each of them ends (`StepTextEnds`, `conversation_messages.step_ends`, UTF-16 offsets into `content`).
- **Page actions.** `ui_actions` tools (`navigate`, `set_filter`, `open_item`, `highlight`, `scroll_to`, `prefill_form`) send `__UI_ACTION__` and wait up to `JANUS_CHAT_UI_ACTION_TIMEOUT_SECONDS` (10) for the client's `ui_action_result`. The answer is the client's result. Server allowlists live in `services/ui_actions.py`.
- **Introspection.** `ui_introspection` tools send `__UI_INTROSPECT__` and wait for the page outline or one element's styles; `services/ui_introspection.py` re-sanitizes the answer (200 nodes, 24 KB).
- **UI blocks.** `render_ui` validates a block against the catalog in `services/ui_blocks.py` and streams `__UI_BLOCK__`; blocks are stored in `conversation_ui_blocks`.
- **Mail cards.** A `mail` block shows a stored mail of the user. The model gives `email_id`, a note and an optional draft; `services/mail_cards.py` fills in subject, sender, address and date from the mailbox and refuses a mail that is not the user's. The reply is sent by the user's press, never by a tool: the row is claimed first (`answered_at`), so a second press sends nothing, and released when sending fails. `answer` holds the sent text, nothing for Skip. The next turn is told which cards were settled (`with_outcomes`).
- **Questions.** A `replies` block is a question (`title`) with up to five answers; the clients add Skip. `services/chat_questions.py` keeps the outcome on the row (`answered_at`, `answer`; no `answer` = skipped). An answer is an ordinary chat message made of the visible text only, because user messages are trusted by the [recipient check](llm-agent-safety.md#recipient-check). Each question is answered on its own: in the open chat, answers given while Janus replies wait in the outbox; a reply in a thread may ask only one, because the main chat shows a thread's newest report. Skip runs no turn: the next one is told of the latest ten skipped questions in a note that is never stored.
- **Attached files.** `services/chat_attachments.py` stores what the user uploads for a message beside the generated images, under the same quota. Images are recognised by their first bytes (PNG, JPEG, WebP, at most 3.5 MB); a document (at most 10 MB) is parsed at upload with the parsers of Knowledge and keeps up to 400,000 characters of text. An upload that was never sent goes at the user's next upload once it is a day old; deleting a chat deletes the files only it shows. `services/llm_messages.py` puts files into the model's input within an `AttachmentBudget` (6 images and 120,000 characters over the last `REPLAY_MAX_TURNS` turns, newest first); older ones are only named. When a model refuses images, the turn runs once more without them and the model is told. Files go along with `POST /main/threads`, `send_to_thread` and a move; a message with files is never steered into a running reply.
- **Images.** `generate_image` calls the admin-configured provider (`services/image_generation.py`), stores the file under the per-user image directory (`services/image_store.py`, quota `JANUS_IMAGE_STORAGE_LIMIT_MB`) and adds an `image` block.
- **Artifacts.** `save_artifact` stores a text, table or chart as a new artifact or a new version of one; `generate_image` and the tools that write Google files do the same for what they make (`services/artifacts.py`, `agent_toolboxes/artifacts.py`). The turn shows an `artifact` block with id, kind, title and version number, one per artifact and reply; the client loads the rest. In a run there is no chat, so the artifact keeps the automation as its source. A Google file Janus did not create does not become an artifact. The **Ask for a change** message names the artifact by id only, because user messages are trusted text.
- **No memory from a turn.** A chat writes memory only when the user asks Janus to remember something (`add_memory_fact`). Everything else is learned by the nightly [Memory review](#memory-review), which also releases the chat to the knowledge index.
- **Models.** The chat model comes from the chat surface choice, the title from the utility model. An explicit choice that cannot be built closes the socket with the error; there is no silent fallback.

### Main chat and threads

Every user has one main chat (`conversations.is_main`, created on first use) that cannot be deleted. A thread is an ordinary conversation whose `parent_id` is the main chat: its own session, history, tools, approvals and unread state. `services/chat_threads.py` holds the data side, `websocket/thread_runner.py` runs replies nobody has open.

- **Starting.** The user opens one (`POST /api/conversations/main/threads`, with or without a first message), or Janus calls `start_thread(title, task, approach, steps)`. The main chat's prompt has the model think about its approach first and start a thread for anything that needs more than one step; when a reply there has taken `QUICK_ROUNDS` (2) rounds of tool calls without starting or using a thread, the model is reminded once (`threads.bigger_than_quick` through `TurnControl.remind`), and may still answer. The `threads` entry is built for turns of the main chat and of its threads, with different tools for each: only the main chat can start, read and write to threads. Unattended runs never get it; the toolset selector always keeps it. At most four starts per message (`MAX_THREADS_PER_TURN`). What Janus says by itself (a run's `start_conversation`, the collected notes, a vacation digest, a late answer of a remote agent) is a thread too: `ChatThreadService.open_by_janus` creates it unread with Janus's message in it.
- **The task.** What Janus writes for a thread is stored in `conversations.brief`, stands in the thread's system prompt as `<thread_task>`, and is never stored as a message: everything that trusts the user's own words must not trust it (see [Recipient check](llm-agent-safety.md#recipient-check)).
- **Topic.** A thread can be about one of the user's topics (`conversations.topic_id`): the user sets it, or Janus with `start_thread(topic_id=…)` or `link_to_topic`. `thread_notes.py` names it in the thread's prompt, escaped, and withholds a title that looks like a prompt injection; the topic's [notes](memory.md#notes-on-a-topic) follow the same way. `link_to_topic` does nothing after a suspected injection.
- **Steps.** `conversations.work_steps` holds `{approach, steps, done}` (`services/work_steps.py`): `done` counts the finished steps from the top, and the next one is the current one. `start_thread` is refused without an approach and steps. In the thread, `update_steps(done, steps, approach)` moves the count or rewrites the list (at most 12 steps), and the thread's prompt carries the list as it stands. The text is the model's and may repeat what it read, so a suspicious list is refused. Each write announces the `conversations` domain, so cards and open threads follow live. `GET /api/conversations/` sends it as `work_steps`.
- **Running.** `ThreadRunner` hands one frame to `serve_chat` through `ThreadClient`, which then leaves; the session works on and a browser that opens the thread joins it. A `{"type": "continue"}` frame answers what has no reply yet: the task, or the last user message. At most `MAX_RUNNING` (4) conversations per user hold a slot; the others wait in order. The runner starts its work in an empty context, because LangChain would otherwise report the thread's events to the main chat's running agent.
- **Owed replies.** What waits or runs is also a `thread_replies` row (`conversation_id`, `user_id`, `queued_at`, `attempts`), written off the event loop by one worker thread so that the order holds. The row goes when the reply is stored or failed; a reply the process was stopped in keeps it. At startup `ThreadRunner.resume_owed` lines the rows up again, oldest first. `attempts` counts how often a reply was begun: one that was cut off `MAX_ATTEMPTS` (2) times is dropped and shows as `interrupted`, since a reply that takes the process down would do so at every start. A reply that is begun again starts over, so a tool it had already called can be called a second time; tools that need approval ask again. A failed reply is never retried by itself.
- **State.** `ChatThreadService.statuses` derives it: `running` and `approval` from the live session, `waiting` from the runner, `done` from `done_at`, `interrupted` when the last message (or the task) has no reply and nothing works on it, `empty`, else `open`. `POST /api/conversations/{id}/continue` picks an `interrupted` thread up. A message in a done thread opens it again.
- **Reports.** `conversations.reported_message_id` is the message a thread shows in the main chat: what Janus opened it with, or the newest reply nobody watched (set by the chat session). `GET /api/conversations/` sends it as `report` with its UI blocks, cut to `MAX_REPORT_CHARS` (1,200), for the newest `MAX_REPORTS` (40). It is display only: the main chat stores no copy, and its model sees the thread through the `<threads>` block. A question in a report is answered without opening the thread: `chat_questions.answer_from_outside` keeps the answer and `ChatThreadService.say` stores it as the user's message in the thread and lets the runner answer it. A thread Janus opened is done once all its questions were skipped and the user wrote nothing in it.
- **What the main chat knows.** Each message there carries a `<threads>` block (never stored): id, title, state and the start of the newest reply of the 15 newest open threads. Done threads stand below it as lines of finished work, one each, for 30 days ([Memory](memory.md#lines-of-finished-work)); `search_history` finds older ones and `open_history` shows the original. `read_thread` returns a thread's newest 12 messages as untrusted output. A thread knows only its task and its own messages.
- **Passing on.** `send_to_thread(thread_id, words)` hands part of the user's message to a thread (`services/thread_handovers.py`, at most `MAX_PER_TURN` per message). The words must be whole sentences of what the user wrote since the last reply; they are stored as the user's message in the thread. A thread at work takes them as a steer (`LiveChat.post`), any other answers them through the runner, and a done one opens again. A thread that waits for an approval gets them after it: words never answer an approval. Each handover is a `chat_handovers` row the user can move. Before the thread answers, moving takes the message out; while it answers, it stops the reply; later the thread keeps it, and its next turn is told in a note that is never stored.
- **Closing.** `finish_thread` marks the thread as done after the reply (`thread_todos.after_reply`), unless the reply was stopped, asks something (a `replies` or `mail` block) or another message waits. It is refused while a step is open, and while the linked task is open, except with `todo_done`. The report stays unread, so the user sees the result.
- **Tasks.** `conversations.planner_task_id` links a thread to one local task. `services/thread_todos.py` closes and reopens both; `LocalPlannerService` calls `follow_task` on every status change, so it does not matter where a task was ticked off. When the thread is at work then, `close_asked` is set and nothing stops: `POST /api/conversations/{id}/close` either closes the thread, stops its reply, refuses its approval and drops the messages that wait there, or lets it finish, after which it closes by itself. Deleting the task unlinks the thread.
- **Long history.** Once 40 turns of the main chat are kept word for word, `services/chat_condense.py` folds the oldest with the utility model, beside the session, until 20 are left (at most 40 per pass). Its JSON answer has two parts: notes on what is still open, kept in `conversations.summary` (4,000 characters), and the subjects that are finished, each stored as a line of finished work with the range of messages it stands for ([Memory](memory.md)). The messages stay stored and shown. The notes replace them in the model's history only, as Janus's words. Without a utility model, when it fails, or when its answer is not that JSON, nothing is folded.

## Triggers and the durable worker

**Lifecycle.** `runtime_triggers.status`: `queued → running → completed | failed | exhausted`, plus `waiting` (parked on delegated children) and `cancelled`. `trigger_service.py` owns the transitions.

- **Enqueue.** `enqueue_trigger` dedupes on `(task_id, idempotency_key)`; a cross-owner collision answers `409` without exposing the row. At most 25 claimable rows per owner (`MAX_ACTIVE_TRIGGERS_PER_OWNER`).
- **Claim.** Atomic for `queued`, retry-due `failed`, and `running` rows whose lease (300 s) expired. A claim stores a private token; completion and failure must match it, so a stale worker cannot finalize a reclaimed run.
- **Lease heartbeat.** While a handler runs, `trigger_lease.lease_heartbeat` renews the claim every third of the lease on its own session, so a long run is not reclaimed. A crashed worker stops renewing.
- **Retries.** A handler failure records `failed`; the row is retried up to `JANUS_RUNTIME_TRIGGER_MAX_ATTEMPTS` (3) with optional exponential backoff (`JANUS_RUNTIME_TRIGGER_RETRY_BACKOFF_SECONDS`, 0), then becomes `exhausted`. A `TerminalTriggerError` skips the remaining attempts.
- **Waiting.** A handler that returns a waiting plan parks the row `waiting` (not claimable, token cleared); `release_waiting_trigger` moves it back to `queued`.
- **Scheduled rows.** A row keeps its occurrence time as `created_at`; scheduled rows are claimable only once that time has passed.

**Worker.** `DurableTriggerWorker` (label `runtime-triggers`) polls every 5 s. Each poll first runs the scheduler tick (`startup._run_trigger_scheduler_tick`: seed missing built-ins for every user, enqueue due schedules, then delegation maintenance), then claims up to 10 runnable rows oldest first and runs each. Sessions are phase-scoped: selection, claim and each transition use short sessions; the handler runs outside any transaction. `DurableTriggerDispatcher` runs one envelope the same way for an inline caller. `JANUS_RUNTIME_TRIGGER_WORKER_ENABLED=false` leaves runs queued; `GET /api/runtime/triggers/worker` reports `{enabled, running}`.

**Ingress adapters.** `trigger_adapters.py`: `ScheduledTriggerSpec` derives the idempotency key from `(schedule_id, due_at)`, `EventTriggerSpec` from `(source, event_id)`. The payload contract is narrow: `objective` (required), `task_mode`, `max_steps` (≤ 100). A payload never carries tool policy or authorization.

**Handler.** `trigger_runtime.build_runtime_trigger_handler` (registered by `startup`):

1. resolves the definition from `RuntimeTrigger.definition_id`, never from the payload; a definition run uses `automation`, everything else `trigger`;
2. runs the built-in's `prepare` hook, which may add context or return `skip_output` (complete without a model call);
3. authorizes the step through `unattended_execution` with the policy sets above and the run's `trigger_id` threaded into `ToolBuildContext`;
4. runs `agent_task_runner.run_agent_task()`: at most 8 tool-calling rounds and 180 s by default; a definition may override with `max_tool_calls`/`max_run_seconds` (`0` = no limit). Hitting a limit raises rather than storing LangChain's "Agent stopped" placeholder;
5. stores the plan state, the raw answer on `RuntimeTrigger.output`, and runs the built-in's `finalize` hook (a failure is logged, the run stays completed).

A failed plan raises after its state is persisted, so the row's status follows the plan: `TerminalTriggerRunFailedError` (an explicitly requested tool denied for an immutable reason, missing owner, malformed payload, unusable explicit model) exhausts at once; anything else is retried. For ad-hoc runs a denial is fatal only when the payload named the tool; definition runs never fail up front on a denial, they rely on refusal stubs.

**History.** `GET /api/runtime/triggers/` pages runs (filters: status, kind, definition, time range) with each step's `result`/`step_error` decoded from plan state; the raw payload is never returned. `GET /api/runtime/tasks/` (the Runs tab) lists trigger, automation and delegated runs with step traces, and cancelled ones only with `status=cancelled`. Each names its chat (`conversation_id`, `conversation_title`): `runtime_triggers.conversation_id`, set when a follow-up is scheduled in a chat and inherited by a run's own follow-ups, else the conversation the run opened, else the delegation's. `can_delete` marks what has not started.

**Deleting.** `DELETE /api/runtime/tasks/triggers/{id}` and `/delegations/{id}` set `cancelled` in one conditional update, so a run the worker claimed first wins (`409`). The row stays: its idempotency key keeps the scheduler from queueing the same occurrence again. `trigger_cancellation.cancel_run` also switches off the definition of a one-time follow-up. The `trigger-history` toolbox reads the same owner-scoped data.

## Trigger definitions

`trigger_definition_service.py` owns validation, scheduling, event fan-out and enqueueing for `trigger_definitions`.

- **Fields.** `name`, `objective`, `tool_ids` (validated against the registry), `kind` (`manual`, `schedule`, `event`), `schedule`, IANA `timezone`, `event_type`, `event_filter`, `max_runs_per_hour`, `enabled`, `origin` (`user`, `system`, `agent`), `builtin_key`, `llm_provider`/`llm_model`, `max_tool_calls`/`max_run_seconds`, `next_run_at`, `last_run_at`, and the proposal columns below.
- **Schedules.** `{"type":"daily","time":"HH:MM","days":[0-6]}` in the definition's timezone, or `{"type":"interval","minutes":N}` with 5 ≤ N ≤ 10080. `once` exists only for Janus follow-ups.
- **Scheduling is pull-based.** `run_due_schedules()` enqueues each enabled schedule whose `next_run_at` passed and advances it from now, so after downtime only the latest missed occurrence runs.
- **Every activation is a durable run.** `enqueue_definition_run()` uses a fresh task id per occurrence (`trigger-def-<id>-<hash>`) and the occurrence key (`manual:<ts>`, `schedule:<ts>`, `event:<type>:<id>`, `inline:<ts>`) as idempotency key.
- **Run now and inline.** `POST /api/runtime/definitions/{id}/run` queues a manual run (also for a disabled definition). `run_definition_inline()` claims and runs one in the calling thread; the dashboard briefing, `janus brief` and `janus digest` use it, and it works with the worker off.
- **Disable and delete.** Disabling or deleting cancels the definition's queued, waiting and retry-pending runs in the same transaction; delete also unlinks its runs (`definition_id = NULL`), because SQLite reuses ids. Built-ins cannot be deleted, only disabled or edited.
- **Model choice.** A definition's model runs through `ModelChoice`; an unusable explicit choice is terminal, never a fallback. Each result starts with a `Model: <provider>/<model>` line.

### Events and filters

`trigger_events.py` is the single catalog. Producers emit catalog members only; `emit_event()` rejects anything else, and adding an event means adding the member, its `EventSpec` (label, description, payload fields) and the producer call in one change. `GET /api/runtime/definitions/event-catalog` serves it to the editor.

| Event | Producer |
| --- | --- |
| `mail.received` | `mail/processor.py`, for mail not filed as SPAM or IGNORE |
| `whatsapp.direct_message_received`, `whatsapp.group_message_received`, `whatsapp.group_mention` | `whatsapp_trigger_events.py`, for new live incoming messages with content |
| `planner.task_created`, `planner.task_changed`, `planner.calendar_event_created`, `planner.calendar_event_changed` | `planner_trigger_events.py`, after a committed sync |
| `webhook.received` | `services/webhook_service.py`, after signature verification |
| `telegram.message_received` | `workers/telegram.py`, messages from the linked chat |

`emit_event(db, owner_id, event_type, event_id, data)` enqueues one run per enabled, runnable definition of that owner subscribed to the type. The key `event:<type>:<event_id>` makes re-emission idempotent. Before enqueueing, `trigger_event_filters.admit()` checks the definition's `event_filter` (conditions `{field, op: in|not_in|contains, values}` on catalogued payload fields, all must match, case-insensitive, on the raw payload) and `max_runs_per_hour` (rolling hour). A dropped event increments `rate_limited_count`. New definitions get the event's default limit (10 for WhatsApp group events). The event data is HTML-escaped into an untrusted `<event_data>` block (12,000 characters) and stored under `payload.event`. The durable queue is the event bus; there is no other.

### Janus follow-ups

`create_scheduled_trigger` (the `triggers` toolbox) creates a one-time `agent`-origin definition (`schedule={"type":"once",...}`, empty `tool_ids`, `proposal_status = NULL`) and enqueues its single run. Follow-ups run without approval in `trigger` mode with the default model. They accept only `enabled=false` as an edit, and cannot be run again. An unattended run's follow-ups are bounded by the chain guard (`RuntimeTrigger.parent_trigger_id`, `chain_depth`; limits in [safety](llm-agent-safety.md#follow-up-chain-guard)). The schedule horizon is one year.

### Janus-started conversations

`start_conversation(title, message, options=None, urgent=False)` (`conversations.start`, `trigger` and `automation` modes only) creates a new thread of the owner's main chat whose first message is Janus's (`conversations.origin = "janus"`, `unread = true`, `origin_trigger_id`). `services/conversation_service.py` fails closed without a durable run, allows one per run and five per owner per rolling day (counted again inside the write transaction), caps title and message, and refuses URLs, links and images (in `options` too). Every such conversation opens with a `replies` block: its title is the question, `options` are the answers. The main chat shows it as a [report](#main-chat-and-threads); the action inbox lists them while unread.

**Collected notes.** What a Secretary run, or a follow-up one of them scheduled, writes without `urgent` becomes a `janus_notes` row instead (`services/janus_notes.py`): the same content rules, one per run, ten per owner per rolling day. The trigger scheduler delivers all waiting notes once a day, each as a conversation with its own question, after `notification_preferences.secretary_notes_hour` (default 17) on the Secretary's clock. Notes wait while the owner is away. Any other trigger opens its conversation at once, because the owner asked for that trigger.

**Urgent.** The conversation opens at once and `telegram_service.announce_conversation` also sends it to the linked Telegram chat, within the daily limit of `telegram.notify`; with a button per answer, Skip and **Answer here**; the tool result says whether it went out. Not during a vacation.

### Proposals

**Automations.** From chat, `triggers.propose` (`agent_toolboxes/automation_proposals.py`) drafts definitions with `origin="agent"`, `proposal_status="proposed"`, `enabled=false`. `trigger_proposal_service.py` enforces the limits (5 open, 3 per day, 1 per turn, 4,000-character objective, 60-minute interval floor, proposable tools only, fingerprint dedupe including 30 days of rejections). Drafts are inert: the scheduler, `emit_event`, edits, run-now and delete skip or refuse them, and the runtime fails a run of a definition that is not `NULL` or `approved`. Only `POST /api/runtime/definitions/{id}/approve` (user session) writes the approval: `approved_by_user_id`, `approved_at` and `approval_fingerprint` (`trigger_approval.py`). A replacement draft names `supersedes_id`; approving it supersedes and disables the old one. Statuses: `proposed`, `approved`, `rejected`, `withdrawn`, `superseded`. The draft records which untrusted sources the turn read and whether it saw a suspected injection; the review card shows both.

**Other proposal flows**, all approved by the user in the app: wiki edits (`wiki.propose`), character state changes (`character.propose`), planner suggestions (`planner.suggest`, the mail tools and the secretary), skill suggestions (`services/skill_proposer.py`, from repeated tool sequences), knowledge groups (`services/knowledge_groups.py`) and knowledge-graph merge suggestions. The action inbox (`services/inbox_service.py`) lists what waits.

**Skill suggestions** are written by the [Memory review](#memory-review), step 6, and saved to the library by an admin.

## Built-in triggers

`builtin_triggers.py` seeds these per user (`origin="system"`) on every scheduler tick and before inline runs. It only creates missing ones and never overwrites edits.

| Key | Name | Seed | Tools | Hooks |
| --- | --- | --- | --- | --- |
| `builtin.briefing` | Morning briefing | daily 06:30 | core, calendar, jira, planner.local, topics, memory, mail | `prepare`: planner summary and widget instructions as `<prepared_context>`; `finalize`: mark topics briefed |
| `builtin.digest` | Afternoon digest | daily 16:00 (from the user's digest preference when set) | core, mail, topics, memory, planner.local, mail.processing | `prepare`: DIGEST mail since the last digest (newest 50) with topic threads, or `skip_output`; `finalize`: record the digest, notify |
| `builtin.mail` | Mail processing | event `mail.received` | core, mail, mail.processing, rules, memory, topics, planner.local, calendar, reminders, planner.suggestions.review | `prepare`: open reminders and pending suggestions as context, with the ids to close them (`trigger_contexts.py`) |
| `builtin.secretary` | Secretary | every 60 min | core, calendar, jira, planner.local, topics, memory, mail, whatsapp, knowledge, wiki, web_search, triggers, planner.suggest, conversations.start, whatsapp.notify_me, reminders, planner.suggestions.review | see below |
| `builtin.knowledge` | Knowledge extraction | every 30 min, off | none | `prepare`: entity and relation extraction, always `skip_output` |
| `builtin.wiki` | Wiki synthesis | every 60 min, off | none | `prepare`: create, refresh and prune wiki pages, file topic pages under their parent topic's page, suggest groups for ungrouped knowledge entries, always `skip_output` |
| `builtin.memory_review` | Memory review | daily 03:17 UTC, **on** | none | `prepare`: verify, merge and promote memory facts (see [Memory review](#memory-review)), always `skip_output` |
| `builtin.vacation_watch` | Vacation urgent check | queued by the `vacation` worker | core, mail, memory, topics, whatsapp.notify_me | `prepare`: what arrived since the last check, or `skip_output`; `finalize`: move the watermarks (see [Vacation mode](#vacation-mode)) |
| `builtin.vacation_digest` | Vacation digest | queued by the `vacation` worker | core, mail, memory, topics | `prepare`: everything held, or `skip_output`; `finalize`: deliver the digest conversation |

Built-ins are seeded in UTC. `adopt_client_timezone()` moves a still-unedited briefing and secretary to the browser's timezone the first time one is reported. Knowledge extraction, wiki synthesis and the memory review make direct model calls within one shared per-user monthly token budget. Self-evolution self-checks are not seeded: each is a one-time definition with `builtin_key = "selfevo.check:<id>"` whose `prepare` runs the check without a model.

### Proactive secretary

The secretary is an ordinary hourly definition whose `prepare` hook (`services/secretary_service.py`) decides in code whether the hour costs a model call:

1. `skip_output` outside the owner's waking hours (`secretary_active_start_hour`/`secretary_active_end_hour`, default 8 to 21, in the definition's timezone);
2. `skip_output` when the last run that thought is younger than six hours and nothing changed since: new mail, WhatsApp messages, reminders, planner events, or a changed fingerprint of calendar events and tasks (stored by `finalize`);
3. otherwise context: the clock, change counts, the last four findings, and the outcome of each conversation it started in the last 14 days (answered, skipped, replied, ignored), all in `<prepared_context>` blocks.

The objective tells it to look for evidence that a matter is settled before raising it, to treat few things as urgent, to drop what the owner skipped, and to end with `NOTHING_TO_REPORT` when nothing deserves attention. Delivery is `start_conversation` ([collected or urgent](#janus-started-conversations)), whose notes and conversations of the last 14 days the run sees again, or, for urgent items, `notify_me_on_whatsapp`: recipient fixed to the owner's configured number, one per run, three per day, 600 characters, no links.

### Vacation mode

A vacation is a `vacation_periods` row: `proposed` (found in a calendar), `confirmed`, `dismissed`, `cancelled` or `delivered`. Days are read in the period's timezone and stored as naive UTC `starts_at` and exclusive `ends_at`; a vacation that starts today starts now. One is at most 90 days long and confirmed ones never overlap. The owner is away while a confirmed period covers now (`vacation_service.is_away`).

**While away nothing interrupts.** Each delivery path asks `vacation_service`:

- the scheduler advances the briefing, afternoon digest and secretary without running them (`PAUSED_BUILTINS`; **Run now** still works). Mail processing and the owner's own definitions keep running;
- [coaches](coaches.md) ask nothing;
- desktop notifications for mail and conversations are not shown, Web Push records what is new as seen without sending it and drops open reminders, and device tokens never get items that arrived during a vacation, also not afterwards, because devices announce every item they have not seen (the web app lists them);
- `notify_me_on_whatsapp` and `notify_me_on_telegram` store the text as a held item instead of sending it. Exceptions: the urgent check itself, and an answer to a Telegram message the owner just wrote.

**Collecting.** Mail stays in `emails`. The rest is copied to `vacation_items`: Teams chat messages of other people every 15 minutes (`vacation_collect.py`; administrators only, because the Microsoft sign-in is instance-wide; chats, not channels), calendar changes every hour (the difference to a snapshot taken at the first read, over the 90 days from the start), and held alerts. A failed read is remembered on the period, continues from the last good read, and is named in the digest. Items are deleted 30 days after the digest.

**Urgent check.** Every 15 minutes, if something new arrived and WhatsApp alerts are set up, the worker queues `builtin.vacation_watch`. Its objective allows an alert only when waiting would cause serious, irreversible harm and the owner has to act; entries from the owner's VIP senders are marked and judged more leniently. A VIP entry containing `@` is compared with the real address, never the display name. Mail waits until it is classified; `SPAM` and `IGNORE` are not checked. The watermarks move only in `finalize`, so a failed check is repeated. The alert limits of the secretary apply (one per run, three per day, 600 characters, no links). An alert that WhatsApp cannot deliver, or that exceeds the day's limit, is stored and sent later in the vacation by the worker.

**Digest.** When the period is over, the worker reads all sources once more and queues `builtin.vacation_digest`. The answer, with links removed, becomes one unread conversation started by Janus, grouped by topic; code appends notes on what was left out (spam, entries that looked like prompt injection, unreadable sources, entries beyond the 60,000-character budget). A failed run is queued again after 30 minutes. After three hours, or at once when the trigger worker or the definition is off, `deliver_plain` lists the items without a model. The next afternoon digest continues from the end of the vacation.

**Detection.** Without an active vacation the worker looks through the calendars every six hours for events of at least two days in the next 60 days whose title names a vacation or an absence (English and German), joins adjacent ones across weekends, and stores a `proposed` period. It changes nothing until the owner confirms it; a dismissed one is not proposed again.

## Delegation

A chat or trigger step's `delegate_task(objective, tool_ids)` (`delegation` toolbox) creates a `runtime_delegations` row and a child task.

- **Execution.** Children run on `delegation_runtime.DELEGATION_RUNNER`, a `ThreadPoolTaskRunner` of `MAX_ACTIVE_DELEGATIONS_PER_OWNER` (4) workers, through `unattended_execution` in `delegated` mode with the same prompt, policy and refusal machinery as triggers. The child inherits the parent's model choice.
- **Reach.** Requested tools must be authorized for the parent, read-only and unlocked (`tool_policy.delegable_tool_ids`); the stored grant is narrowed again when the child runs. Depth is 1 (`delegation` is not read-only, so a child never gets it). At most four active per owner.
- **Results.** Chat polls `get_delegated_task`/`list_delegated_tasks`. A trigger's first step may call `wait_for_delegated_tasks` once (up to four ids it created); the run parks `waiting` (`delegation_wait.py`) and a continuation step runs when every child is done, re-authorized afresh.
- **Re-pickup.** Delegation maintenance on each scheduler tick requeues an interrupted child once (`MAX_DELEGATION_REQUEUES`), clearing its claim token; a second interruption fails it. Lease: 300 s.
- **Peers.** A paired A2A peer's question is a delegation with parent id `a2a-peer:<peer id>`, run with peer guidance and polled over A2A instead of by a parent task (see [LLM and agent safety](llm-agent-safety.md#a2a-peer-questions)). Its `a2a_peer_questions` row is settled lazily whenever the peer, the owner or the inbox reads it; no sweeper runs.
- **Late remote answers.** The trigger worker's tick also starts `a2a_pending_service.poll_due` on a daemon thread (`startup._start_pending_answer_checks`, skipped while the previous pass still runs, because the checks call other hosts). Each pass checks at most 20 due `a2a_pending_answers` rows, each in its own session, and delivers finished ones as unread Janus conversations.
- **A2A connections.** `workers/a2a_connection.py` runs one supervised worker per paired Janus that may ask this one (`a2a-connection:<agent id>`; started at startup, when the owner allows it, and by the trigger worker's tick when one is missing). It long-polls `/api/a2a/connect` there: the first poll and those while a question runs are short, others are held for up to 20 s, halved down to 5 s when a proxy cuts them. Failures back off up to 60 s (300 s for a refused secret or an instance without the endpoint), are shown as `a2a_agents.connection_error`, and a settings change ends the wait. All state that matters is in the database. See [Authentication and security](auth-security.md#a2a-connections-asking-an-unreachable-peer).
- **Deleting.** A queued child can be cancelled from the Runs tab (`delegation_service.cancel_owned_delegation`). `cancelled` is terminal: a parent that waits for it goes on and reads that the user deleted it, and a peer's question counts as unanswered.
- **Views.** `GET /api/conversations/{id}/delegations` and the Runs tab of the Automations page.

`background_tasks.py` is the minimal runner abstraction (`submit`, `status`, idempotent by key). It is not durable; durability comes from the rows and the worker's maintenance tick.

## Adaptive character state

`character_state_service.py` holds a typed state per user (`character_states`): `tone`, `verbosity`, `proactivity`, `current_focus` (one line, ≤ 200 characters). The owner sets an envelope (`character_profiles.state_envelope`: allowed values, defaults, whether a focus may be set); every write is checked against it. Janus proposes changes only from chat (`propose_character_state`, one per turn, five open), into `character_state_proposals`; the owner approves on Settings → Character. Every change writes a `character_state_changes` row (actor, action `edit`/`proposal`/`rollback`/`reset`/`envelope`, before and after, revision), and any earlier state can be restored. The constitution itself is never changed by Janus.

## Self-evolution loop

An opt-in, admin-only loop (`services/self_evolution_*.py`, `agent_toolboxes/self_evolution.py`): file a Linear issue, fire a Claude Code routine, merge the resulting PR and the release PR, then self-check production. Each step is a row in `self_evolution_actions`, reserved against daily caps before any outbound call. The gates (scope fence, merge provenance, CI, caps, revert) are specified in [safety](llm-agent-safety.md#self-evolution-gates).

## Mail ingestion

Each mail worker (`workers/email.py`) does a bounded initial sync (default 100 messages per account), then listens with IMAP IDLE and a heartbeat (`mail/imap_service.py`); Outlook mailboxes poll Microsoft Graph (`mail/graph_mail_service.py`). Both monitors hand every fetched message over as an `IncomingMail` (`mail/incoming_mail.py`): mailbox, Message-ID and UID or Graph id, sender name and address, recipients (To and Cc), subject, text, time, attachments, and the list and thread headers (`KEPT_HEADERS`). Each one goes to `EmailProcessor.process_email` (`mail/processor.py`):

1. store the email for its account's owner. A message is known within its mailbox only, by its UID or its Message-ID: the same Message-ID in another mailbox is that mailbox's own copy, and a message without a Message-ID is known by its UID (`EmailProcessor._stored`). The `mail.received` event id is the account id and that key;
2. apply the owner's regex rules (`re2`); a SPAM or IGNORE rule is final;
3. if the trigger worker is enabled and the owner has an enabled `mail.received` definition whose filter admits this mail, emit `mail.received`: the Mail processing run decides through `mail.processing` (`set_email_priority`, which also sets `emails.needs_reply` and files the mail by topic marker keywords, `create_reminder`, `track_email_topic`, `suggest_planner_item`), which write only Janus-local state;
4. otherwise run the synchronous path: a constrained JSON classifier guided by the character profile, plus the reminder, topic and planner-suggestion extractors;
5. stage attachments as knowledge sources (not for SPAM/IGNORE).

Categories: IMPORTANT (kept unread, may notify), DIGEST (marked read on the server, goes to the digest), IGNORE, SPAM. Each Janus-assigned category stores reasoning and a confidence. A user relabel (`PATCH /api/emails/{id}/priority`) saves an owner-scoped rule for similar mail. With the event path active, every new mail is one agent run.

**Mailbox search.** `search_emails` merges the stored rows with `services/mail_search.py`, which asks every active mailbox at once, on one daemon thread each, with a deadline for all of them. IMAP uses a short-lived connection of its own with read-only folder selection: Gmail searches All Mail with `X-GM-RAW`, other servers each folder with `TEXT`; Outlook uses Graph `$search` (`MicrosoftGraphClient.search_mailbox`). Queries are reduced to plain words, so no provider operator gets through. Nothing is stored; `read_mailbox_email` opens a hit by its `ref` (account id, then UIDVALIDITY, UID and folder, or the Graph id), and the account's owner is checked again. A mailbox that fails or is late is returned in `not_searched`.

## Planner sync and events

The `planner` worker runs `PlannerService.sync_all` every 30 minutes over Google Calendar, Google Tasks, Microsoft Calendar and Jira connectors (`connectors/`); `models.CONNECTED_PLANNER_PROVIDERS` names these four; the enum keeps `ado` and `o365` only so old rows load, and the planner API and `janus planner add` refuse them. `capability_profile` maps calendar providers to the `calendar` capability and Jira to `jira`. Each sync fetches the open tasks and the events from the start of today (UTC) to one day past `reminder_service.PREPARATION_HORIZON` (six weeks), the span the briefing and the Secretary look at. The store mirrors that answer: tasks no longer listed as open, and events in the window that the provider no longer returns, are deleted; past events stay. Connectors therefore raise on any failure and read every page, because a short list would delete rows; a failed sync rolls back. Only added, changed and removed items are logged. Synced datetimes are stored as naive UTC. Each synced task and event is compared with its stored row; new and changed items emit `planner.*` events after the sync commits. An account's first (baseline) sync emits nothing; neither does the first sync over a newly selected calendar or, for accounts from before the six-week window, over that window (`planner_accounts.baselined_calendar_ids`); deletions emit nothing. Accounts sync one by one, so a failing one does not stop the others. Sync errors land in `last_sync_error`; `connectors/google_errors.py` turns a Google API error into a short message, which for an API disabled in the Google Cloud project ends with the address of its enable page. Tasks and local events (`services/local_planner_service.py`) are the writable planner; tasks follow [Task backends](#task-backends). `calendar.write` changes Google Calendar events through `services/google_calendar_service.py`: Google first, then the stored row, so the next sync finds its own change and emits no event.

### Event calendars

`services/event_calendars.py` knows which calendar an event is in and where a new one goes. After fetching the events, the sync stores the provider's calendars (id, name, colour, whether the user may write) in `planner_accounts.calendars`; a failed lookup keeps the names known so far and does not fail the sync. An imported event carries no name of its own: `calendar_events.external_id` starts with the calendar id, and `primary` stands for Google's main calendar. The API adds `calendar_name` and `calendar_color` to each event, and the read-only calendar tools name it.

New events stay in Janus (`planner_events`) or go into a Google calendar that is synced and writable. `planner_accounts.write_calendar_id` is the owner's default; one that is no longer synced or writable counts as none. `create_calendar_event` without a calendar uses that default, else the main calendar, and `ToolRegistryEntry.approval_note` puts the calendar a call would change on its approval card.

### Task backends

`users.task_backend` names where the owner's tasks live (`services/task_backends.py`): `local`, `google` or `microsoft`. Every task is a `planner_tasks` row with its own `backend`; lists show the open rows of the current backend and finished rows of any. Until the owner chooses, new tasks are local and Google Tasks are mirrored read-only into `tasks`.

- **Snapshot sync** (`services/task_sync.py`). `remote_snapshot` holds the fields both sides last agreed on (title, notes, done, due date, parent, exact due time). A field that differs from it in the row still has to be sent; a field that differs at the service is taken over, unless the row changed it too. A row that left the service's open list is fetched by id: finished there, or deleted there and so deleted here.
- **When.** An `after_commit` hook on sessions that changed tasks asks one background thread to send (`services/task_sending.py`). `PlannerService.sync_task_backends` pulls, then sends what is left: every 5 minutes in the `planner` worker, and in the background when a page with tasks is read, at most every 2 minutes per user (`services/task_refresh.py`); these runs log only new errors. One lock per owner keeps the two apart. A failed send lands in the `last_sync_error` of the backend's planner account, and a later successful send takes back only that message, never the one of a failed fetch; one refused task does not hold up the others, a refused sign-in stops the run. A row the service will not show by id stays as it is.
- **What stays here.** Both services keep only the day of a due date; it is read as local midnight in the owner's time zone. Urgency, order, the time of day and deeper subtasks never leave Janus.
- **Moving** (`services/task_moves.py`). The new service is asked first, so nothing changes when it does not answer. Rows change their backend at once and are then saved there; `moved_from` remembers an original to delete, which happens only after the copy has an id. Equal tasks (title, the owner's day, compatible notes) become one row, which keeps the subtasks, thread, links and suggestions of both; two that each have a thread stay two. Google tasks assigned from Docs or Chat are fetched too (`showAssigned`) and never deleted, neither on a move nor by the user, since that would delete the assignment.
- **Leaving.** Disconnecting a provider turns its rows into local ones.
- **Clients** (`connectors/task_lists.py`, `google_task_lists.py`, `microsoft_todo.py`) share one protocol; text from them is untrusted content for the model.

## Messaging connectors

- **WhatsApp** (`whatsapp_neonize.py`, optional `whatsapp` extra). One supervised thread per enabled account holds a Neonize connection. Messages arrive as live events or a one-time history push after pairing; there is no pull API. Each event handler uses its own session. Pairing runs a separate short-lived, unsupervised connector per setup session:
  - Every pairing attempt opens a new session store, `whatsapp_sessions/setup-<id>-<random>.db`. Neonize logs in as the first device stored in an existing file instead of offering a QR code, so a reused file would resume a stale, possibly unlinked device.
  - A `LoggedOutEv` or `ConnectFailureEv` during pairing marks the setup session `FAILED` with the reason and stops the client, so the wizard reports the failure instead of waiting for a QR code. In account mode `ConnectFailureEv` marks the account `DEGRADED`.
  - A setup connector ends with the client's `stop()`, not `disconnect()`: in Neonize `disconnect()` leaves the blocking `connect()` running, so the pairing thread would never end. Account connectors are supervised and keep their own shutdown path.
  - Event translation lives in `whatsapp_translate.py`.
  - Names live in `whatsapp_names.py`, because events mostly carry ids (phone number, anonymous LID, group id). A person's name is, in this order: the owner's address-book entry, the name on the message, the stored profile name, the phone number. Contacts are looked up under both ids of a person, in Neonize's local store. Group names and members come from one `get_joined_groups` request, made in a background thread 5 seconds after connecting, a history push, a group change or a message from an unnamed group, and at most every 5 minutes. The same pass corrects chats and senders already stored; an id or number never replaces a stored name. If the store holds no address book, it is downloaded once per connection.
  - Text a model reads names the author through `WhatsAppMessage.author`: `User` for the owner's own messages, never their stored name or the chat's id, which a model would take for the other person. The read tools add `from_user` to each message and `latest_message_from_user` to each chat.

  A failed native import is probed once per process and never retried, because a re-import can crash the process.
- **Telegram** (`workers/telegram.py`). One worker per linked bot long-polls `getUpdates` (25 s), reloads the bot row each poll, and commits after every update. Messages from the linked chat emit `telegram.message_received`, or go to the [Telegram chat](#telegram-chat) when it is on. `telegram.notify` sends only to that chat.

### Telegram chat

With `telegram_bots.chat_enabled` (off by default, `PUT /api/telegram/chat`) the linked chat is one more window on ordinary conversations, and its messages start no triggers. The polling thread hands texts, voice messages and button presses to `telegram_service.chat_bridge`; `websocket/telegram_chat.py` provides it and runs everything on the app's event loop.

- **Same session as the app.** `TelegramClient` is a chat client like a browser's socket and runs `serve_chat`, so tools, policies, approvals and storage are those of the app, and it joins the live session of a conversation that is open there. It leaves once its own messages are answered; replies to messages written in the app are not repeated in Telegram. It offers no page tools (`page_ui=False`), and a note asks the model for plain text.
- **Which conversation.** The main chat, unless `telegram_bots.conversation_id` names a thread. `/new` starts a thread, `/main` goes back, `/stop` stops the reply. An urgent thread Janus started carries an **Answer here** button; pressing it, or replying to that message, moves the chat there; when no message was written for 30 minutes, the chat moves by itself and the message says so. A thread is left again 30 minutes after its last message, unless the user has written nothing in it yet (`telegram_service.current_thread`).
- **Limits.** Five messages may wait for their reply; more are refused with a notice. Replies are split at 3,500 characters.
- **Approvals.** The full arguments with **Approve** and **Deny**. The buttons carry a random token that belongs to the user, works once and is kept in memory only. A call too long to show in full can only be approved in the app. There is no "always allow".
- **Voice messages** are recognised by the [speech provider](backend-api.md#speech), at most 15 MB, and their text is echoed before the reply.

## Knowledge and memory workers

- **Knowledge index** (`services/knowledge_index.py`). Every 60 s: ingest up to 50 knowledge sources (staged attachments and uploads parsed with markitdown when the `documents` extra is installed; mail, chats, events and tasks rebuilt as sources; a Janus chat only once the memory review has read all of it), then embed stale facts, topics, chunks and entities. It does nothing without an embedding provider or without sqlite-vec. Memory and topic writes also embed inline after commit. `janus knowledge backfill` and `janus knowledge reembed` run the same passes from the CLI.
- **Memory compaction** runs on a background thread started from the Memory page; it merges overlapping facts and archives the originals (`memory_curation.apply_compactions`, shared with the memory review).
- **Memory review** is the `builtin.memory_review` trigger, below.
- **Topics** are captured from mail (by marker keywords once a mail has its priority, on both paths of [Mail ingestion](#mail-ingestion), and by the model), corroborated by several mails before promotion, and read by the briefing, the digest and the topic tools.

## Memory review

`services/memory_review.py` is the `prepare` hook of `builtin.memory_review`: the offline pass the article calls *dreaming*. It runs daily, on by default, with no tools and no agent step: direct calls to the utility model (or the definition's model) within the knowledge budget, stopping before a call that would exceed it.

1. **Learn.** `services/memory_learning.py` reads the owner's chats with changes since the last review (`conversations.reviewed_at` empty or before `updated_at`) that had no change for 30 minutes, oldest first, at most 30 a night (`CHATS_PER_RUN`). One call per chat gets its new messages (the newest 16,000 characters, 3,000 per message, HTML-escaped as untrusted data), the user's memory instructions (default `DEFAULT_MEMORY_INSTRUCTIONS`) and the 60 newest facts, and answers at most 5 facts. A fact is stored (`source=agent`, `unverified`, the chat as its source) only with a verbatim quote from the user's own messages. The model labels each entry `fact`, `topic` or `one-off` by `WHAT_IS_A_FACT`: a fact describes someone or something and would help in an entirely different conversation half a year later; a job for Janus or a wish about one detail of one piece of work is a one-off; what matters for one lasting subject only belongs to its topic. `_store` drops one-offs and keeps a `topic` entry as a [note on the topic](memory.md#notes-on-a-topic); this rule holds whatever the user's memory instructions say. Replies with a safety notice are left out. `reviewed_at` is then set to the `updated_at` that was read, which releases the chat to the knowledge index. A chat the budget does not cover waits for the next night. An unusable answer counts as read, so one chat cannot block the rest.

   **Screen stored facts.** `services/memory_screening.py` then reads the active facts Janus wrote that have no `screened_at`, 60 a call and at most 5 calls a night, and has each labelled by the same `WHAT_IS_A_FACT`. A `one-off` is archived with `verification=one-off`. What belongs to a topic becomes a note there and is archived with `verification=moved`; without a usable topic it stays a fact. Facts the user wrote, confirmed or pinned are never offered, and a fact changed during the call stays. Every labelled fact gets `screened_at`, so it is read once until its text changes; one the answer leaves out waits for the next night. A fact written by `add_memory_fact` or `update_fact` in a chat has `screened_at` from the start, because the user asked for it.
2. **Verify.** Up to 8 due facts (`FACTS_PER_RUN`) are checked against their source conversation, the ground truth. Due means: active, `source` `agent` or `compaction`, a source conversation the user owns, and `review_due_at` empty or past. Facts the user wrote or edited themselves are `confirmed` without a quote and never due. Order: unverified first, then by `access_count`, then by `last_accessed_at`. The transcript is the conversation's numbered messages (2,000 characters each); above 12,000 characters only the messages sharing the most words with the fact, and their neighbours, are kept. Fact and transcript are HTML-escaped inside `<fact>` and `<transcript>` with a do-not-follow sentence. The model answers a verdict, a quote and whether the fact is volatile:

   | Verdict | Effect |
   | --- | --- |
   | `confirmed` | `verification=confirmed`, the quote stored as `evidence_quote` |
   | `corrected` | summary and detail rewritten from the transcript, `verification=corrected`, quote stored, re-embedded |
   | `contradicted` | archived, `verification=contradicted`, removed from the index |
   | `unsupported` | kept, `verification=unsupported`, never promoted |

   The quote must appear in the transcript (whitespace and case ignored, at most 500 characters); a `confirmed` or `corrected` answer without such a quote counts as `unsupported`. A checked fact is due again after 90 days (`REVIEW_STABLE`), 14 days when volatile (`REVIEW_VOLATILE`), 30 days when unsupported, each halved when Janus read the fact in the last 7 days. An unusable answer leaves the fact due again in a day.
3. **Merge.** When an active fact changed in the last day, the 100 most recently updated active facts Janus wrote go through `suggest_memory_compactions`, as the on-demand compaction. Facts the user wrote or edited (`source=user`, or `confirmed` without a quote) are never offered: only the user's own **Compact Memory** merges them. A merged fact keeps the newest source conversation, `confirmed` (with the sources' quotes) when every source was confirmed or corrected, the summed access count, the promotion of any source, and the sources' pin (pinned wins).
4. **Promote.** When the run changed something, or no fact is promoted yet, the model picks at most `15 − pinned` facts from up to 80 confirmed or corrected, unpinned facts (`promoted`). These form the memory index with the user's pins.
5. **Sort.** `services/memory_sorting.py`: one call gives up to 60 active facts without a `category` (`FACTS_PER_RUN`) one of `people`, `habits`, `likes`, `ongoing` or `other`, for the groups of the Memory page. A category that is set, by the user or an earlier run, is never changed, and `updated_at` stays. A merged fact keeps the category its sources share, else it is sorted again. Facts the answer leaves out wait for the next night.
6. **Suggest skills.** `services/skill_proposer.py`, for admins whose threshold (`users.skill_suggestion_min_chats`: 3, 5 by default, 10, or 0 for never) is not 0. It reads the owner's turns of the last 30 days that called a tool, without the tools of `ANCHOR_TOOL_IDS` and `request_tools` (they say nothing about how a request is handled), replies with a safety notice, and turns an earlier suggestion already used. The request is the user message before the reply, or a thread's `brief` when Janus started it. Without a request in the last 26 hours the step ends; no model is called.
   - **Find.** One call gets the 120 newest requests (200 characters each) with their tool names and groups those that want the same thing. Code decides what counts: known ids only, at least the threshold of different chats (each UTC day of the main chat is one), and a tool that at least 60% of the group's turns used. The three groups from the most chats go on.
   - **Check.** One call per group gets its six newest examples (request, tools with redacted arguments, the start of the answer, what the user said next), the skill index, and the goals suggested or dismissed before. It answers `useful`, the goal, and the skill to extend. A no is stored as `rejected` and never shown.
   - **Write.** One more call writes name, description, a summary for the card, and the content, or the next version of the extended skill. Incomplete answers, more than 8,000 characters, and text the injection rules match are dropped, and the group is tried again the next night.

   `skill_suggestions` keeps every outcome (`open`, `saved`, `dismissed`, `rejected`) with the message ids it used, so the same requests are never paid for twice and a dismissed wish returns only after as many new chats. Saving is the ordinary `POST /api/skills` (or `PUT` for an extended skill) with `suggestion_id`. A suggestion that extends a skill edited or deleted since is hidden at once and removed by the next run.

`access_count` is bumped whenever Janus's `memory` tools return a fact, and `last_accessed_at` also when the Memory page lists it (raw SQL, no `updated_at` change). The run's output is one summary line.

## State in the process

Janus runs as one backend process. What a restart must not lose is in the database; the rest is listed here, with what a restart does to it. State that is new and must outlive a restart gets a table, not a module-level dictionary.

| State | Where | A restart |
| --- | --- | --- |
| Queued and running trigger runs | `runtime_triggers` rows with a claim | Keeps them: an expired claim is taken again (see [Triggers and the durable worker](#triggers-and-the-durable-worker)). |
| Thread replies that wait or run | `thread_replies` rows, mirrored by `ThreadRunner` | Keeps them: `resume_owed` lines them up again; a reply starts over, at most `MAX_ATTEMPTS` times. |
| Approval requests | `chat_approvals` rows; the waiting call itself is a future in `ToolApprovalBroker` | Keeps the request, ends the waiting reply: the answer runs the stored call (see *Parked approvals*). |
| Delegated children | `runtime_delegations` rows; the pool `DELEGATION_RUNNER` is memory | Requeues or fails the rows the pool had taken (see [Delegation](#delegation)). |
| Live chat sessions, the running reply of a chat somebody has open, frames kept for joining sockets | `services/live_chats.py`, `ChatInbox` | Ends them. The user's message is stored, the reply is not resumed; messages that waited behind the running reply (at most 8) are lost. |
| Why a reply nobody watched failed | `live_chats._errors` | Forgets it. |
| Failed logins, wrong pairing secrets, webhook and task-capture rates | `auth_failure_rate_limiter`, `a2a_peer_service._failures`, `webhook_service._recent`, `task_capture._recent` | Starts every count at zero. |
| Passes that run beside a chat (finished-work lines, condensing, the history timeline) | thread maps in `chat_episodes.py`, `chat_condense.py`, `history_timeline.py` | Drops a pass in progress; the next occasion starts it again from the stored messages. |
| When something was last asked or searched (task refresh, vacation detection), what was last reported about task sync | `task_refresh._asked`, `workers/vacation._last_detection`, `task_sync._refusals` | Asks, searches and reports once more. |
| Caches (model lists, Azure deployments, release notes, schema checks) | `llm_model_catalog`, `azure_deployment_models`, `changelog_service`, `database._schema_ready_urls` | Fills them again on first use. |
| Connections and worker threads (mail, WhatsApp, Telegram, supervised workers) | `workers/`, `worker_manager` | Starts and connects them again at startup. |

## Live UI refresh

Every background writer (trigger runs, delegations, mail ingestion, planner sync, connectors, knowledge workers) commits through ORM sessions, so `domain_changes.py` publishes the owner's changed domains to `/ws/changes` without any extra code. See [Backend and API](backend-api.md#wschanges).
