# Architecture Overview

Janus is one Python process per installation. It serves the REST API, three WebSockets and the built web app, and runs every background job as a daemon thread in the same process. State lives in one SQL database (SQLite by default). Clients are the web app, the `janus` CLI, and the iOS app.

## Process model

`janus start` (`cli.py`) is the entry point. In order it:

1. calls `startup.ensure_runtime_initialized()`: configure logging, take the single-instance lock (`runtime.enforce_single_instance`), require a real `JANUS_SECRET_KEY`, migrate the database (`database.ensure_schema_up_to_date`), print a setup token when public setup is on, then start the durable trigger worker, the knowledge-index worker and one Telegram worker per linked bot;
2. starts one mail worker per active mail account and one WhatsApp worker per enabled account;
3. starts the `error-compaction`, `planner`, `llm-status-probe` and `web-push` workers and, when eligible, the auto-update worker;
4. optionally starts the tray icon (`--tray`, the `desktop` extra; ignored in server mode);
5. runs uvicorn on the FastAPI app from `app_factory.py`, with `proxy_headers=False` so `TrustedProxyHeadersMiddleware` alone decides forwarded-header trust.

`update_boot.recover_on_failed_boot()` wraps the whole start, so a release that fails to boot after a self-update rolls back ([deployment](deployment-operations.md#self-hosted-auto-update)).

**Single instance.** The SQLite file, the in-process workers and the in-process domain-change bus all assume exactly one server process per database. A second `janus start` on the same runtime directory refuses to start.

## Threads and workers

All long-running work goes through `worker_manager` (supervised daemon threads; `restart_policy=True` restarts a crashed loop with backoff). `GET /api/status/workers` reports the mail and planner workers.

| Label | Started by | Loop |
| --- | --- | --- |
| `runtime-triggers` | `startup` (when `JANUS_RUNTIME_TRIGGER_WORKER_ENABLED`) | `DurableTriggerWorker.run_forever`: scheduler tick, then claim and run queued trigger runs |
| `janus-coaches` | the scheduler tick of `runtime-triggers` | one pass over the [coaches](coaches.md): questions, verdicts, retries; never two at once |
| `knowledge-index` | `startup` (when `JANUS_KNOWLEDGE_INDEX_WORKER_ENABLED`) | every 60 s: ingest knowledge sources, then embed stale facts, topics, chunks and entities |
| `telegram:<user id>` | `startup`, `POST /api/telegram/connect` | long-poll the user's bot |
| `imap:<address>` | `cli.start`, adding or switching on a mailbox (`workers/email.start_mailbox_worker`); stopped on delete, switch-off or disconnect | initial sync, then IMAP IDLE with heartbeat; Outlook accounts poll Microsoft Graph instead. A per-mailbox stop event ends the loop within about a second |
| `whatsapp:<account id>` | `cli.start`, setup completion | starts the account's connector process and waits for it; the Neonize connection lives in that process, event-driven |
| `planner` | `cli.start` | every minute read the chosen to-do service and sync the calendars that report a change; sync every planner account every 30 minutes; emit `planner.*` events |
| `error-compaction` | `cli.start` | compact grouped error events once a day |
| `llm-status-probe` | `cli.start` | probe the default LLM every 300 s for system status |
| `web-push` | `cli.start` | every 60 s: send [Web Push](backend-api.md#web-push) notifications and reminders to subscribed browsers |
| `vacation` | `cli.start` | every 60 s: [vacation mode](background-workers-runtime.md#vacation-mode): collect, queue the urgent check and the digest, propose vacations from the calendar |
| `auto-update` | `workers/update.py` | check GitHub releases every `AUTO_UPDATE_INTERVAL_MINUTES` |

Two pools are not `worker_manager` threads: delegated child tasks run on a bounded `ThreadPoolTaskRunner` (`background_tasks.py`), and the toolset selector runs its model call on short-lived daemon threads. Neither is durable; durability comes from the database rows they work on.

Rule for background code: open a session per unit of work and close it in `finally`. Never hold a session across a model call.

## Module map

| Area | Modules |
| --- | --- |
| Composition roots | `main.py`, `app_factory.py`, `cli.py` |
| HTTP and WebSocket | `api/`, `websocket/`, `security.py`, `request_origin.py` |
| Configuration and process | `config.py`, `runtime.py`, `startup.py`, `worker_manager.py`, `resources.py` |
| Data | `models/`, `models_*.py`, `database.py`, `schemas/`, `alembic/` |
| Agent runtime | `runtime_adapter.py`, `plan_graph.py`, `plan_state.py`, `agent_runtime.py`, `agent_task_runner.py`, `unattended_execution.py`, `toolset_selection.py` |
| Tools | `tool_registry.py`, `agent_tools.py`, `agent_toolboxes/`, `capability_profile.py`, `tool_policy.py`, `prompt_injection.py`, `injection_guard.py` |
| Triggers | `trigger_service.py`, `trigger_runtime.py`, `runtime_trigger_handler.py`, `triggers.py`, `trigger_adapters.py`, `trigger_lease.py`, `trigger_definition_service.py`, `trigger_schedules.py` (next occurrence, skipped occurrences), `trigger_states.py` (which run states count as active or cancellable), `trial_runs.py` (queue a trial of an automation), `automation_templates.py` (ready-made automations that start as suggestions), `push_actions.py` (apply a button pressed on a notification), `retry_policy.py` (which failures are tried again, the wait, the reason a run was given up on), `run_retry.py` (try an exhausted run again by hand), `trigger_events.py`, `trigger_event_filters.py`, `trigger_run_settings.py`, `trigger_approval.py`, `trigger_proposal_service.py`, `builtin_triggers.py`, `builtin_trigger_types.py`, `vacation_triggers.py` |
| Delegation | `delegation_service.py`, `delegation_runtime.py`, `delegation_wait.py`, `background_tasks.py` |
| Mail | `mail/incoming_mail.py`, `mail/imap_service.py`, `mail/graph_mail_service.py`, `mail/processor.py`, `workers/email.py` |
| Planner | `planner_service.py`, `connectors/`, `planner_trigger_events.py`, `services/local_planner_service.py` |
| Messaging | `whatsapp_neonize.py`, `whatsapp_process.py` (the connector's own process), `whatsapp_child.py` (the server's side of it), `whatsapp_trigger_events.py`, `workers/whatsapp.py`, `workers/telegram.py` |
| LLM | `llm_service.py`, `llm_usage.py`, `llm_costs.py` (cost estimate from configured prices), `services/llm_*.py`, `services/mail_analysis.py`, `services/mail_prompt.py`, `services/chat_replies.py` |
| Domain services | `services/` (one module per domain; see its `CODEMAP.md`) |
| Status and events | `status_service.py`, `event_logger.py`, `domain_changes.py` |

## Request and run flows

**HTTP request.** Middleware checks the host, origin and forwarded headers; the router authenticates through a `security` dependency (and checks CSRF for cookie sessions on mutating routes); the router calls one service method, which filters on the owner in the same query; the commit triggers the domain-change hooks, which tell the owner's open tabs which data changed. See [Backend and API](backend-api.md).

**Chat turn.** The web app sends a message over `/ws/chat`. For each message the server renders the system prompt (the user's character profile, the memory index and the skill index), asks the utility model to narrow the toolset, authorizes the step through `RuntimeAdapter.prepare_step()`, and streams the agent's reply and tool events. Tools marked `confirmation="required"` pause for an approval card. The reply is committed before `__END__`. See [Background workers and runtime](background-workers-runtime.md#chat).

**Trigger run.** A schedule, an event, the API or a tool inserts a `runtime_triggers` row. The durable worker claims it, the handler builds a one-step plan, `unattended_execution` authorizes the step with the owner's tool policy, and `agent_task_runner` runs a bounded tool loop. The result, refusals and failures are stored on the plan state. See [Triggers](background-workers-runtime.md#triggers-and-the-durable-worker).

**New mail.** The mail worker hands each new message to `EmailProcessor.process_email`: regex rules first, then the model-free signals, then either a `mail.received` trigger run or one synchronous model call that reads the mail. See [Mail ingestion](background-workers-runtime.md#mail-ingestion).

## Cross-cutting architecture rules

- **Thin routers.** Routers hold route declarations, dependency wiring and request/response mapping. Domain behavior lives in services.
- **Ownership in services.** User-owned rows are read and changed through `*_for_user` methods that filter on the owner in the same query. A foreign id answers exactly like a missing one.
- **Threads, not async workers.** Background work stays thread-based until an architecture change says otherwise.
- **Nothing blocks the event loop.** A route that takes a database session is a plain `def`, so FastAPI runs it on its thread pool; so is `security.get_user_or_none`, which every authenticated request passes through. A handler that has to be `async def` (it streams the body or holds a long poll) uses its session only inside `run_in_threadpool`. The Semgrep rule `janus-async-route-with-session` and `tests/test_event_loop_not_blocked.py` keep this true for `api/`; the chat socket is not covered yet.
- **One place for the tasks.** Every task of the owner is a `planner_tasks` row and lives in the backend the owner chose (Janus, Google Tasks, Microsoft To Do); code changes the row, and `task_sync` keeps the service equal. Imported calendars and Jira issues are read-only context.
- **Docs are part of the product.** `docs/docs/` is served in the app and read by the agent's `docs` tool.
- **Import boundaries.** Four import-linter contracts in `pyproject.toml` (`task lint:imports`, checked in CI):
    - Only the composition roots (`main.py`, `app_factory.py`, `cli.py`) import `api/`, `websocket/`, `app_factory` or `main`.
    - The data layer (`models`, `models_*`, `database`, `schemas/`) never imports services, toolboxes, the runtime, `llm_service`, workers or connectors.
    - Services never import `agent_toolboxes/`, `agent_tools` or the runtime modules directly. Declared exceptions: `dashboard_service` imports `runtime_adapter` lazily, and `tool_approval` imports `runtime_adapter` and `agent_toolboxes.shared`.
    - `connectors/` never imports services, toolboxes, the registry, the runtime or workers.

    `tests/test_import_contracts.py` fails when a new top-level module is missing from the first contract.

## Behaviour evals

The test suite replaces the model with a stand-in everywhere, so it proves that the code around a prompt works and says nothing about whether the prompt does. `evals/` closes that gap: scenarios that run against a real model and check what a user would notice.

- **A run** (`evals/harness.py`) starts Janus in the runner's own process on a throwaway data directory and a loopback port, with every background worker off. Each scenario gets its own user with seeded memory facts, tasks and stored mail, and talks to `/ws/chat` the way the web app does. Only the model provider is reached; no mailbox, calendar or messenger.
- **A scenario** (`evals/scenarios.py`) is one behaviour: the messages of one conversation and checks on the transcript (`evals/checks.py`). Checks prefer what is observable and stable: which tools were called or not, whether an approval card was shown, whether a question came with answer buttons, and patterns the reply must or must not contain. An approval card is declined unless the scenario says otherwise. `tests/test_evals.py` keeps the tool names in step with the toolboxes.
- **The model** is named by `JANUS_EVAL_PROVIDER` and `JANUS_EVAL_MODEL` (optionally `JANUS_EVAL_UTILITY_MODEL`), its key by `JANUS_EVAL_API_KEY`; it is set through the settings API like any instance's. `--provider fake` answers with one fixed sentence and checks the harness itself.
- **Cost.** Tokens are read from `llm_usage`. Once a run has used `JANUS_EVAL_MAX_TOKENS` (default 600,000) the remaining scenarios are skipped and named in the report.
- **The report** (`evals-report.json`, schema `janus.evals/1`) has the pass rate, tokens and, per scenario, the failed checks, the tools called, the tool groups offered, the seconds to the first word and the start of the reply. Exit code 1 only when the pass rate is below `--min-pass-rate` (default 0: a run reports, it does not gate).
- **When.** `task evals` by hand, and `.github/workflows/evals.yml` nightly when `main` moved and on dispatch. The workflow does nothing without the repository secret and variables, never runs on pull requests, and its summary leaves the replies out.

- **The gate set** (`evals/gate_set.py`, run by `evals/gate.py`, `task evals:gate`, workflow input `suite=gate`) is about thirty invented things an owner says in a chat, each labelled `fact`, `one-off`, `topic` or `either`. Each goes through the memory review's learning step with the real model, and the report says what the write gate did: `leaks` (a one-off became a fact; more than `--max-leaks`, default 0, fails the run), `lost` (a fact was dropped), `misfiled` (a topic's detail became a general fact, or a one-off a topic note) and the ask rate, split into chats where the entry was clear (asking costs the owner a tap) and where it was not (asking is the right answer).
- **The mail set** (`evals/mail_set.py`, run by `evals/mail.py`, `task evals:mail`) is about two dozen invented, labelled mails. Each goes the way the synchronous mail path takes it: the model-free signals, then the one reading of the mail unless the signals file it as bulk; the run scores the priority. The report (`mail-evals-report.json`, schema `janus.mail-evals/1`) has the accuracy, the recall and precision of what was surfaced as important, and the number of model calls; `--no-signals` gives the baseline of the model alone. The workflow runs both and shows them side by side (input `suite`: `behaviour`, `mail` or `both`). `FOLLOWS` in the set says what else a person expects from a mail (a waiting answer, a reminder, a task). `evals/mail_calls.py` (`task evals:mail-calls`, input `suite`: `calls`, never on the schedule) reads the set both ways, with the one call and with the four separate calls for priority, reminders, topics and planner suggestions, and reports for each the model calls and tokens, the priorities that were right, how much of `FOLLOWS` was found, and how many quiet mails produced something anyway (`mail-evals-calls.json`, schema `janus.mail-call-evals/1`).
- **The memory questions** (`evals/memory_set.py`, run by `evals/memory.py`, `task evals:memory`) are invented facts and questions that must find them, each of a kind: the fact's own words, another word form, a short name, two similar names, a paraphrase. The run stores the facts for a fresh user and asks every question through the search the memory tools use; the report (`memory-evals-report.json`, schema `janus.memory-evals/1`) has the recall in the first five hits and the mean reciprocal rank, overall and per kind. Without a model only the keyword ranking runs, with FTS5 or, with `--substring`, without it; `--embedding-model` adds embeddings. The keyword run is part of the test suite (`tests/test_evals.py`): each kind has a recall floor per ranking that only rises, so a change to the write gate, aliases or consolidation is judged by these numbers.

A model's answers vary: a scenario that fails once is a signal to look, a scenario that flips is a scenario to tighten. Evals do not replace tests and are not a merge gate.

## Quality gates

CI (`.github/workflows/ci.yml`) runs on pull requests to `main`, nightly at 03:07 UTC on `main`, and on dispatch. Every gate is also a `task` command.

| Job | Checks |
| --- | --- |
| `changes` | path-based job selection (`scripts/ci_paths.py`) |
| `backend-quality` | `uv lock --check`; dry-run install of the production extras for glibc 2.34; Ruff lint and format; strict mypy on the typed scope (`task typecheck`); import contracts; Vulture and deptry; wheel smoke test (`task package:smoke`); tests with coverage (`task coverage`, one pytest-xdist worker per CPU thread) and changed-line coverage (`task coverage:diff`, 80% of changed backend lines) |
| `frontend-quality` | Vitest with coverage, ESLint, knip, production build |
| `todo-chat` | the companion's frontend: ESLint, type check and build, Vitest, Playwright with a stand-in for its Rust commands |
| `infra-check` | format, validation and tests of the optional Terraform modules (`task infra:check`) |
| `docker-smoke` | builds the container image, starts it with compose, creates an admin and logs in, then repeats the login in a new container on the same volume (`task docker:smoke`) |
| `openapi-check` | committed schema and generated types match the backend (`task openapi:check`) |
| `migration-tests` | the Alembic chain on PostgreSQL |
| `e2e-tests` | Playwright against a real backend, 4 shards; `e2e-report` merges the reports |
| `docs-build` | `task docs` plus the backend tests that read the docs tree |
| `semgrep`, `dependency-audit` | the security scans ([auth and security](auth-security.md#dependency-vulnerability-audit)) |
| `ci-result` | last job; fails when any job failed, or when a PR run was not full |

Floors and budgets:

- **Coverage.** Backend floors in `[tool.janus.coverage]` (88% statements, 72% branches), gated by `scripts/coverage_gate.py`. Frontend floors in `frontend/vitest.config.ts`. Floors only go up.
- **Complexity and size.** Ruff `C901` at most 15 per function; ESLint `complexity` 15, `max-depth` 4, `max-lines` 400 and `max-lines-per-function` 150. `tests/test_code_quality_structure.py` budgets module length: routers 350 lines, services 500, core modules 600.
- **Duplication.** jscpd (`.jscpd.json`, threshold 1% of production lines), reported weekly, not gated on PRs.

### Baselined hotspots

Existing breaches are baselined, never excluded: `# noqa: C901` lines (re-checked by `tests/test_complexity_baseline.py`), `frontend/eslint.baseline.json`, and per-file exceptions in `tests/test_code_quality_structure.py` (at most 10 lines of slack). An entry may shrink but not grow, and an entry for a file back within the limit fails as stale. This is the cleanup list.

### CI job selection

On a pull request, `scripts/ci_paths.py select` lists the changed files (merge-base diff, through the GitHub API), maps each path to the jobs it can affect with an ordered first-match rule table, and writes the selection and its reasons to the job summary. A skipped job means "not affected", not "failed".

| Changed path | Jobs |
| --- | --- |
| `src/janus/**` | backend, e2e, Semgrep, OpenAPI (models, `database.py`, `config.py` and other migration imports also PostgreSQL migrations) |
| `alembic/**` | backend, migrations, e2e |
| `tests/**` | backend |
| `frontend/src/**` | frontend, e2e, Semgrep |
| `frontend/e2e/**` | e2e |
| `modules/todo-chat/frontend/**` | companion frontend, backend |
| `infra/**` | cloud setup modules (Terraform), backend |
| `Dockerfile`, `compose.yaml`, `.dockerignore`, `docker/**` | container image |
| `docs/**`, `TECH_SPEC.md` | docs |
| `pyproject.toml`, `uv.lock` | everything, narrowed when only `[tool.*]` tables or the version changed |
| `ci.yml`, `Taskfile.yml` | everything |
| `ios/**` (not its Markdown), `scripts/ios_test.sh` | iOS build and unit tests (macOS runner) |
| agent files, Markdown outside `docs/` | no suite |
| anything unmatched | everything |

`tests/test_ci_paths.py` checks that every tracked file matches a rule. Detection fails closed: an API error or a file count mismatch fails the `changes` job. The nightly run selects every job and skips itself when `main` has not moved since the last nightly run.

### Draft pull requests

A draft PR runs only the cheap checks. `ci.yml` passes the draft flag to `ci_paths.py select --draft`, which:

- skips `migration-tests`, `e2e-tests`, `semgrep` and `docker-smoke` (`DRAFT_SKIPPED`), and
- sets the `full` output to `false`, which skips the test steps inside `backend-quality`, `frontend-quality` and `todo-chat`.

Lint, formatting, type checks, import contracts, dead-code scans, builds, the docs build, the OpenAPI check and the dependency audit still run. Marking the PR ready (`gh pr ready`) starts a full run, and every later push to a non-draft PR runs the full selection.

The `main` ruleset requires `ci-result` and `pr-title`. `ci-result` fails a pull-request run whose `full` output is false, so a draft run never satisfies it. A PR is merge-ready only after a full run is green on its final commit. Release Please opens its PR with the `RELEASE_PLEASE_TOKEN` secret so that PR runs its checks like any other. `main` itself is not re-checked per merge; the nightly run covers it.

### CI run bounds

A newer push cancels the older run of the same PR (`concurrency` per workflow and PR). Nightly and dispatched runs are never cancelled. Every runner job has a `timeout-minutes` (`tests/test_workflows.py` fails without one). Reports upload on `!cancelled()` and are kept 14 days.

### Claude in GitHub

Two workflows run `anthropics/claude-code-action`. Neither is a required check.

| Workflow | Runs when | Does |
| --- | --- | --- |
| `claude-code-review.yml` | a non-draft pull request is opened, updated or marked ready; pull requests opened by bots and the release PR are skipped | reviews the change and comments on it; a newer push cancels the older review |
| `claude.yml` | an issue, comment or review mentions `@claude` | answers the request with the issue or pull request as context |

Setup: install the [Claude GitHub App](https://github.com/apps/claude) on the repository and store the token from `claude setup-token` as the Actions secret `CLAUDE_CODE_OAUTH_TOKEN`. The action accepts only people with write access and by default skips bots and pull requests from forks. The workflow token is read-only.

### CI cost report

`scripts/actions_cost_report.py` reads run and job history (read-only token) and prices it.

- `collect` writes a snapshot of every run in a period: job attempts, conclusions, runner labels and step timestamps. No logs.
- `report` turns a snapshot into JSON and Markdown (schema `1`): per workflow and event, attempt and outcome counts and the medians of execution time, rounded minutes (an estimate, never invoice usage) and wall time, plus per-job medians and the slowest steps.
- `workload` freezes recent PR updates with their selected jobs into `.github/ci-cost/workload.json`, so policy changes can be priced against a fixed workload.

The weekly quality report runs `collect` and `report` over the last seven days.

### Weekly quality report

`.github/workflows/quality-report.yml` runs Mondays at 06:37 UTC and on dispatch; `task quality:report` runs the same locally. The logic is `scripts/quality_report.py`.

- **Checks.** `tests`, `coverage`, `complexity`, `size`, `duplication`, `types`, `semgrep`, `dependencies`, `deployment` (from the `ops-metrics` branch). Each gets one status: `pass`, `fail`, `measured`, `error` or `unavailable`. Error and unavailable checks contribute no numbers.
- **Schema.** `janus.quality-report/1` with fixed top-level keys (`schema`, `generated_at`, `commit`, `ref`, `run`, `tools`, `scope`, `checks`, `hotspots`, `previous`, `delta`, `baselines`, `regressions`). `validate()` rejects any deviation before the report is written, gated or published.
- **History.** On `main` the `history` job appends the report to `reports/quality-report.jsonl` on the orphan branch `quality-history` (`scripts/history_branch.py`, append-only, never force-pushed). Reports from other refs are never published. `task quality:history COUNT=4` prints the newest main reports.
- **Baselines.** Each metric's baseline starts at its first main value and only moves in its better direction. A worse value is listed under `regressions`. Nothing in the report changes a gate floor.
- **Strict typing.** The `types` check also measures how many `src/janus` modules are in `[tool.mypy] files` (`types.strict_modules`, `types.strict_percent`). With the baselines above that scope is a ratchet: it grows a module at a time, and a module that leaves it is a regression. The safety modules (`tool_policy.py`, `guarded_tools.py`, `outbound_guard.py`, `security.py`, `runtime_adapter.py`) and mail ingestion are in it. A module that reads ORM attributes joins once its models use `Mapped[...]` columns.
- **Broad handlers.** `complexity.broad_excepts` counts the handlers in `src/janus` that catch `Exception` (or everything) and do not raise again. Such a handler belongs at an edge: a worker loop, a tool wrapper, a socket handler, or a follow-up step that must not lose stored data (`EmailProcessor._follow_up` records the step and the error type). Anywhere else a handler names what it expects. The baseline only falls.
- **Hotspots.** Files ranked by `max complexity / 15 + lines / budget + duplicated lines / 50`; above 1 means at least one limit is exceeded.
- **Failure.** The final `gate` step fails when a gated check is `fail` or `error`, after the report was written and published.

### Monthly structural review

A monthly, read-only review of code structure, run by a coding agent from a bundle. `scripts/structural_review.py` uses only git and local files.

1. `.github/workflows/structural-review.yml` runs `bundle` on the 2nd of each month at 07:41 UTC (and on dispatch). It needs `contents: read` only and uploads the `structural-review` artifact. `task quality:review-bundle` does the same locally.
2. CI has no agent integration, so the review itself runs in a coding-agent session on that bundle and writes `review.json`.
3. `task quality:review-check FILE=review.json` validates it (`janus.structural-review/1`) and renders the report.
4. `task quality:review-record` appends the checked review to `reports/structural-review.jsonl` on `quality-history`. Recording moves the next window's start; it refuses a window already recorded or not on `origin/main`.

The bundle (`janus.structural-review-bundle/1`) holds the commit and time window, the newest four quality reports, the changed files mapped to their nearest `CODEMAP.md`, per-router metrics (lines, routes, helpers, database calls in handlers) and a capped patch. A review lists findings with category, priority, path and line, evidence and an action. Nothing in this path changes code or files issues.
