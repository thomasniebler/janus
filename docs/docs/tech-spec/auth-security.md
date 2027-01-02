# Authentication and Security Model

## Sessions and tokens

- **JWT.** `security.SecurityService` signs HS256 tokens with `JANUS_SECRET_KEY` (startup refuses the placeholder). Lifetime is `ACCESS_TOKEN_EXPIRE_MINUTES` (default 10080, seven days). Claims: `sub` (username), `sid` (session id), `sg` (session generation) and `csrf` (the session's CSRF token).
- **Transport.** The web app gets an HTTP-only `access_token` cookie; the CLI and the iOS chat socket send `Authorization: Bearer <jwt>`. `security.get_token` reads either, through plain FastAPI `Header`/`Cookie` parameters, so the same dependency works for HTTP and WebSocket handshakes.
- **Revocation.** Logout stores the token's `sid` in `revoked_sessions`. Password change and admin "revoke sessions" increment `users.session_generation`, which invalidates every older token, and revoke the user's device tokens. Expired `revoked_sessions` rows are pruned opportunistically.
- **WebSockets.** `get_websocket_user_or_none` authenticates on its own short-lived database session and closes it before the socket opens, so an open tab never pins a pooled connection. `/ws/changes` re-validates the session before every heartbeat.

## Password hashing

`bcrypt` directly (`hashpw`/`checkpw`, cost 12, `$2b$`). A new password longer than 72 UTF-8 bytes is rejected (`422` from the schemas, `ValueError` from `get_password_hash` for other callers) rather than pre-hashed. `verify_password` truncates to 72 bytes to match hashes written by the older passlib stack. An invalid stored hash verifies as `False`.

## One-time login code

A user can add a second step to the password sign-in: a six-digit code from an authenticator app (TOTP, RFC 6238: SHA-1, 30 seconds; `services/totp.py`, standard library only).

- **Enrolment.** Settings → Security → Login code. `POST /api/auth/login-code/start` takes the current password and answers a new secret, its `otpauth://` address and, where the optional `segno` library is installed, a QR picture. The secret is stored Fernet-encrypted in `login_codes`. Sign-in is unchanged until `POST /confirm` receives a first valid code; that sets `confirmed_at` and answers eight recovery codes once. Only their SHA-256 digests are stored.
- **Sign-in.** `POST /api/auth/login` checks the password first. With a confirmed code it then answers `401` with `detail: "login_code_required"` until the request also carries `code`; the web app and `janus login` show their code field on that detail. A wrong password never reveals whether a code is set up. A code is accepted for its own 30-second step and the step before and after, and only once (`last_step`). A recovery code is accepted once.
- **Throttling.** Wrong codes count per client IP and per user, like wrong passwords, and are written to the event log.
- **Recovery.** A recovery code signs in when the phone is not at hand. Switching the code off (`POST /off`) takes the password and a code or recovery code. With neither, `janus user reset-login-code NAME` on the server removes it; whoever can run commands there can read the database anyway.
- **What it does not cover.** Google sign-in (Google's own second step applies), device tokens, bearer clients that already hold a token, and sessions that are already open. A password-only client such as the iOS prototype cannot sign in to an account with a code. Tools are not re-confirmed with the code.

## First-run setup

No default credentials exist. The first admin is created in one of two ways:

- **CLI:** `janus user bootstrap-admin` writes the admin directly (the path for hosted installs).
- **Browser:** with `JANUS_PUBLIC_SETUP_ENABLED` on, startup prints a one-time setup token; `GET /api/auth/setup` reports whether setup is needed, and `POST /api/auth/setup` creates the admin and invalidates the token. With the setting off, the setup endpoints answer `404` and the web app treats that as "no setup required".

## Abuse resistance

Login and setup throttle repeated failures per client IP and per submitted username. Failed and throttled attempts are written to the event log (`log_auth_throttle`). Throttling uses the client IP after trusted-proxy reconstruction.

## CSRF

`security.enforce_csrf_for_cookie_auth` runs on every router. A mutating request (not `GET`/`HEAD`/`OPTIONS`) that authenticates with the cookie must send `X-CSRF-Token` equal to the token's `csrf` claim, compared in constant time; otherwise `403`. Requests without the cookie (bearer clients) are exempt, as are login, logout, setup and Google sign-in (`CSRF_EXEMPT_PATHS`) and inbound webhooks (`CSRF_EXEMPT_PREFIXES`, authenticated by signature). The web app reads the token from `GET /api/auth/csrf`.

## Device tokens

Scripts and small devices that cannot hold a browser session use a device token (`services/device_token_service.py`, `device_tokens`). Each has one `scope`, set at creation: `inbox` (the default; the [iOS app](mobile-ios.md#authentication) creates one per sign-in for its inbox poll), `tasks` ([quick capture](backend-api.md#quick-capture), for an iPhone Shortcut) or `mcp` ([Janus as an MCP server](backend-api.md#janus-as-an-mcp-server): read tasks and memory, search stored mail, tasks and topics).

- `POST /api/inbox/tokens` returns the plaintext `jdt_...` token once; only its SHA-256, a display prefix, the scope, `last_used_at` and `revoked_at` are stored. At most ten active tokens per user.
- `api/inbox.get_inbox_user` accepts the `inbox` scope, and only when no valid web session is present; `POST /api/capture/tasks` accepts the `tasks` scope and no session. `authenticate` filters on the scope, so neither opens the other's routes. Every other route parses bearers as JWTs, so a device token gets `401` there.
- An `inbox` token can read the inbox and run `mark_read` or `dismiss`. A `tasks` token can only add tasks; the answer repeats what was sent and nothing else. Approvals and token management need the web session.
- **Residual risk of a leaked `tasks` token.** It can fill the planner with tasks whose titles later reach the model. Captured text is scanned with `prompt_injection.scan_text` and refused when suspicious, titles are one line, and captures are limited to 20 tasks each and ten a minute per user and process.
- **Residual risk of a leaked `mcp` token.** It reads the owner's tasks and memory facts and can search stored mail, tasks and topics, 120 calls a minute. It writes nothing and opens no other route.
- Password change and session revocation revoke all device tokens; deleting a user deletes them.

## Web Push

A Web Push subscription lets the server send notifications to one browser through that browser vendor's push service (`services/web_push.py`, `push_subscriptions`).

- **Outbound requests are fenced.** The endpoint is a URL the browser supplies, so `web_push.validate_endpoint` accepts only `https` on the default port, without credentials, on a known push service host (`ALLOWED_ENDPOINT_HOSTS`: Apple, Google FCM, Mozilla, Windows). It runs when a subscription is stored and again before every send, and redirects are not followed.
- **Content is end-to-end encrypted.** The push service sees the endpoint, the timing and the size of a message, not its text. The VAPID token names the instance's `base_url` as contact when that is `https`, otherwise the project URL.
- **Server key.** The VAPID private key is a P-256 key in `.janus_vapid_key` beside the Fernet key, mode `0600`, created on first use. Losing it invalidates every subscription.
- **Lifecycle.** A subscription grants nothing on the server; it only receives. Password change and session revocation delete all of the user's subscriptions together with the device tokens (`services/device_access.py`), as does deleting the user.
- **Service worker.** `frontend/public/sw.js` opens only same-origin paths from a notification and has no fetch handler, so it cannot serve stale or altered app code. Its one request is the pressed button below, sent without cookies.

### Answering from a notification

A notification for one question or one waiting tool call can carry buttons. `POST /api/push/actions` applies a pressed one (`push_actions.perform`). It is the one route under `/api/push` without a session, because a notification is answered while the app is closed; the **action token** in the push payload authorizes it instead.

- **What the token is.** A JWT signed with the server's secret, with `purpose: "push-action"`, the user, the push subscription it was sent to, and one question or approval request (`services/push_buttons.py`). It has no `sub`, so it is not accepted as a session, and a session token has no such purpose, so it is not accepted here.
- **How long it holds.** 24 hours, and only while that subscription exists. Removing the device, a password change and session revocation delete subscriptions and so end their tokens.
- **Where it travels.** Only inside the push payload, which is encrypted to the device's keys; the push service cannot read it. The worker sends it back with `credentials: "omit"`, and the route is exempt from the CSRF check because no cookie authorizes it.
- **What it can do.** Answer or skip that one question, or deny that one request. The action is checked against the item, not trusted from the token: an unknown answer is refused, and a second press finds the item answered.
- **What it cannot do.** Allow a tool call. A notification shows a title and not the call's arguments, and allowing stays a decision made in a signed-in session (`/api/waiting/approvals/{id}`). Whoever holds the unlocked device can therefore at most decline or answer a question with one of its own answers.

## Proxy, host, origin and cookie policy

`TrustedProxyHeadersMiddleware` (`request_origin.py`) runs before routing:

- **Forwarded headers.** Trusted only for `JANUS_TRUSTED_PROXY_HOPS` hops (default 0). uvicorn's own proxy-header handling is off, so the middleware is the only authority. The reconstructed scheme and host drive cookie flags, OAuth callback URLs and redirects.
- **Host allowlist.** The effective `Host` must be in `JANUS_ALLOWED_HOSTS`; anything else is rejected before routing.
- **Origin allowlist.** `request_origin.browser_origins` (`ALLOWED_ORIGINS` plus the origin of `base_url`) drives CORS and WebSocket `Origin` checks. A WebSocket handshake with a missing or unknown origin is refused, which is why the iOS client sets `Origin` itself.
- **Cookies.** `HttpOnly`, and `Secure` whenever the effective scheme is HTTPS.
- **Headers.** Every response gets a Content-Security-Policy (`script-src 'self'`, `frame-ancestors 'none'`), `X-Content-Type-Options: nosniff`, frame protection and `Referrer-Policy: strict-origin-when-cross-origin`.

## Public surface

Closed by default: `/openapi.json`, `/apidocs` and `/apiredoc` exist only with `JANUS_PUBLIC_API_DOCS_ENABLED`; browser setup only with `JANUS_PUBLIC_SETUP_ENABLED`; `/api/docs/*` requires a login. Intentionally public routes: login, the login page's sign-in options (`/api/connections/sign-in-options`), setup (when enabled), OAuth callbacks, `GET /api/status/health`, and `POST /api/webhooks/in/{key}`. Release validation checks that the docs and setup surfaces stay closed in production.

## Inbound webhooks

`POST /api/webhooks/in/{key}` (`services/webhook_service.py`) is public and authenticated by HMAC-SHA256 with the endpoint's secret:

- either a timestamped `X-Janus-Signature` (5-minute window) or GitHub's `X-Hub-Signature-256`, compared in constant time;
- the URL key is stored only as its SHA-256 and the secret Fernet-encrypted; both are shown once;
- JSON bodies up to 64 KB, at most 60 deliveries a minute per endpoint;
- a valid delivery emits `webhook.received` for the endpoint's owner.

## A2A peers (inbound)

Another Janus instance (or any A2A client) the owner pairs may ask this instance read-only questions over the Agent2Agent protocol (`a2a_server.py`, `services/a2a_peer_service.py`, routes in `api/a2a_peers.py`). This is a data source for the asking side, not a sync: nothing is pushed and no state is shared.

- **Pairing.** `POST /api/a2a/peers` (signed-in owner) creates an `a2a_peers` row and shows a pairing secret (`jpair_…`) once; only its SHA-256 is stored. The owner picks `allowed_tool_ids` from `GET /api/a2a/peers/shareable-tools` (read-only, never locked; see [LLM and agent safety](llm-agent-safety.md#a2a-peer-questions)) and an `auto_tier` (default `pointer`). Rotating the secret, switching the peer off or deleting it drops its live tokens at once.
- **Answer tiers and approval.** A peer may ask at most 30 questions a day. Each question is an `a2a_peer_questions` row (`services/a2a_peer_questions.py`) holding the peer's tier at the time of asking. Only the tiers up to it reach the peer; anything above is a draft the owner approves (optionally edited), declines, or lets expire after seven days, through `GET /api/a2a/peers/questions` and `POST /api/a2a/peers/questions/{id}/approve|decline` (web session only; the action inbox lists waiting questions as `peer_question` items without device actions). Drafts never leave the instance. While a draft waits, the peer's task is `working` with `janusAwaitingApproval` in its status metadata; afterwards it is `completed`, or `rejected` when declined or expired.
- **Short-lived bearer tokens.** The peer trades the secret at the public `POST /api/a2a/token` (`client_credentials` shape) for an opaque `jat_…` token valid for `ACCESS_TOKEN_TTL_SECONDS` (1 hour), stored as its SHA-256 in `a2a_peer_tokens`. Expired rows are removed on the next exchange. A user's own JWT is never accepted here and a peer token is never accepted anywhere else. Wrong secrets answer `401`; ten failures a minute from one client address answer `429`.
- **Public surface.** `GET /.well-known/agent-card.json` exists only while at least one peer is switched on and says nothing about the owner. `POST /api/a2a/rpc` needs `Authorization: Bearer <token>` (`401` otherwise), takes bodies up to 64 KB and answers `SendMessage`/`GetTask` (and the 0.x names `message/send`/`tasks/get`). A question starts a task and returns its id at once; streaming, push notifications, files and cancellation are not offered.
- **Reachability.** The card advertises `JANUS_BASE_URL`. An instance on a laptop behind NAT can ask a hosted instance; to be asked by it, it holds a connection itself (next section). Outbound URLs still pass the MCP registry's SSRF check.
- **Late answers on the asking side.** When a remote task does not finish in time, or waits for its owner, `ask_agent` records it in `a2a_pending_answers` (`services/a2a_pending_service.py`, at most 50 per user). The trigger worker's tick starts the checks on their own daemon thread (one pass at a time, so an unreachable peer never delays triggers) and checks each one again, every 15 seconds at first and every five minutes later, for up to eight days; a task the remote no longer knows (JSON-RPC `-32001`) ends at once. The outcome arrives as an unread Janus conversation with the remote text inside `<remote_agent_output>` markers in a code block, so its links stay inert and it stays marked as untrusted. `GET /api/tools/a2a-agents/pending` lists what is still awaited.
- **Client side.** A remote agent saved with a pairing secret instead of a static token (`a2a_agents.encrypted_pairing_secret`) is renewed by Janus itself: the cached token (`encrypted_access_token`, `access_token_expires_at`) is reused until 60 s before it ends, and one rejected request triggers one fresh exchange. Adding the agent, refreshing its card and saving a new secret run one exchange right away, so a refused secret shows during setup (`last_error`, or `422` for a replaced secret, which keeps the old one). An agent whose card names another origin than its URL cannot be switched on while it has a credential, nor when the card names a loopback address for a remote agent (a peer without `JANUS_BASE_URL`). The secret and tokens go only to the agent URL's own origin and are dropped when that URL changes.
- **Residual risk.** The pairing secret is itself a long-lived credential on the asking instance; the one-hour bearer token limits what travels on each request, not what a stolen secret can do. Rotate it to cut a peer off.

## A2A connections (asking an unreachable peer)

A paired Janus without a public address holds a long-poll connection to the reachable one and collects questions there (`services/a2a_connection_service.py`, `workers/a2a_connection.py`). The direction of the TCP connection and of the credential does not change: the unreachable side always connects, with the pairing secret it already has.

- **Consent on the answering side.** `PUT /api/tools/a2a-agents/{id}/inbound` (signed-in owner, agents with a pairing secret only) stores `enabled`, `allowed_tool_ids` and `auto_tier` as an `a2a_peers` row with `agent_id`. Off by default. Its secret is random and never shown, `exchange_secret` ignores such rows, they do not publish the agent card, and the peer routes do not list or change them. Questions then pass through `a2a_peer_runtime.start_task` like those of any peer, so read-only tools, answer tiers, approval, the daily limit and the log apply unchanged.
- **Transport.** `POST /api/a2a/connect` on the reachable side takes the peer's `jat_…` bearer token and `{"updates": [{"id", "state", "text"}], "wait_seconds": 0..20}` (at most five updates, 512 KB) and answers `{"questions": [{"id", "question"}]}`. The request is held until a question waits, a newer poll of the same peer arrives, the process shuts down, or the time is over; it holds no thread or transaction meanwhile. The token is checked again before anything is handed out.
- **Asking side.** The first poll creates an `a2a_agents` row with `peer_id` (named like the peer, switched on, no URL or credential), which chat offers like any remote agent, with approval of every prompt. A question waits in `a2a_connection_questions` until the peer reports a state for it, for at most eight days and 20 per peer. A peer can only report on its own questions, and a final state is not replaced. Late answers use `a2a_pending_answers`; the final report makes them due at once. Deleting the peer deletes the agent and the questions.
- **Delivery.** At least once: the answering side stores the asking side's id (`a2a_peer_questions.remote_id`) with the task in one transaction, recognizes a repeated question by it, and reports each new state until a request with it succeeded (`remote_state`).
- **Ending it.** Switching it off on either side, rotating the secret, or deleting either row. Consent does not follow the agent to another base URL or survive removing its pairing, and answers to earlier questions are then never reported.
- **Residual risk.** Whoever controls the reachable instance can ask within the shared tools and tier, without the approval its chat would ask for. The answering side's own limits are the boundary.

## Tenant isolation

- **Service-layer ownership.** User-owned rows are read and changed through `*_for_user` methods that filter on the owner in the same query; a foreign id answers like a missing one. See [Backend and API](backend-api.md#ownership-rule).
- **Mail through its account.** An email belongs to its account's owner. Mail reads, the briefing's mail, and the mail tools start from `EmailService.query_emails_for_user`. `send_email` sends only from the owner's own active account, and a reply names an email the owner holds. The search in the mailboxes themselves (`mail_search.py`) uses only the owner's active accounts and checks the account in a `ref` against the owner on every read. The route follows the account, never the caller: a password goes only to the account's own SMTP server, a Google token only to `smtp.gmail.com`, and an Outlook mailbox sends over Graph with a `Mail.Send` token.
- **Rules.** Rules, mail accounts and planner accounts always have an owner (`user_id NOT NULL`). Rule evaluation and rule learning touch only the mail owner's rules.
- **Derived context.** Reminders (owned through their source mail), the planner outlook, calendar and task tools, topic capture and IMPORTANT-mail notifications all follow the mail or account owner.
- **Event log.** `events.user_id` records whom an event concerns. Interactive admins see every row; everyone else, and every unattended run, sees only the owner's rows (see [LLM and agent safety](llm-agent-safety.md#event-log-and-trigger-history)).
- **User deletion.** `DELETE /api/auth/users/{username}` deletes owned rows that SQLite would not cascade (device tokens, webhook endpoints, remote A2A agents, A2A peers and their tokens, the Telegram bot, collected notes, character state) and turns the user's events into system rows, so a reused id inherits nothing.

## Secrets at rest

- Mail passwords, API keys, OAuth tokens, bot tokens and similar fields are Fernet-encrypted with the key at `JANUS_FERNET_KEY_PATH` (default `<data dir>/.janus_key`). The key file must move with the database.
- Settings responses return only "configured" booleans for secrets, never the values.
- A stored LLM key goes only to its own base URL: a model listing or connection test with a draft base URL and no draft key never sends the stored key there.

## Google Calendar permission

Connecting asks for `calendar.readonly` (required) and `calendar.events` (optional; the owner can untick it). `calendar_write_ready` in `GET /api/connections` and the `calendar.write` capability are read from the granted scopes, so a connection from before the scope existed keeps reading until the owner signs in again.

## Permission to change tasks

Google: connecting asks for `tasks.readonly` (required) and `tasks` (optional). Microsoft: `Tasks.ReadWrite` is asked for only by **Allow changes** (`GET /api/connections/microsoft/auth-url?tasks=true`) and again on every reconnect of a connection that has it, so a registration without the permission keeps working. `services/task_backends.py` reads what is allowed from the granted scopes; a backend cannot be chosen without the write scope.

## Google Drive permission

The full `drive` scope is asked for only by **Allow Google Drive** (`GET /api/connections/google/auth-url?files=true`), never by signing in or connecting. A connection that has it asks for it again on every reconnect. The stored credential lists the scopes Google really granted, because every token refresh asks for exactly those; `files_ready` is read from the same list. What may be done with it is limited in code, see [Coaches](coaches.md#writing-into-the-owners-spreadsheet).

## Microsoft 365 sign-in

Outlook and Teams use delegated Microsoft Graph permissions through Janus's own Entra ID app (`JANUS_MICROSOFT_CLIENT_ID`, `JANUS_MICROSOFT_TENANT_ID`) and MSAL's `PublicClientApplication` (`services/microsoft_auth_service.py`). `janus microsoft login` runs the one-time interactive browser flow; every other call is silent, so background code never opens a browser and an expired sign-in is an error naming the login command. MSAL's token cache is Fernet-encrypted at `<data dir>/microsoft_token_cache.enc` (mode `0600`). The sign-in is one identity per instance, so the Microsoft tools are admin-only. Mailboxes connected through Settings → Connections use per-user OAuth instead (`services/mailbox_oauth_service.py`).

## Regex safety

User rules are compiled and matched with `re2` (linear time), and patterns are validated on save (`tests/test_redos.py`). The prompt-injection detector uses `re2` too.

## Dependency vulnerability audit

`scripts/dependency_audit.py` (`task audit:deps`) checks pinned dependencies for known vulnerabilities. The `Dependency audit` workflow runs it daily on `main` and from CI when a PR changes a manifest, a lockfile, the script or its exceptions. It reports and blocks; it never upgrades.

- **Python:** `uv export --frozen` per scope (production, dev group, and the `documents`, `whatsapp` and `desktop` extras), checked by a pinned `pip-audit` through `uvx`. Every Python finding blocks (the data has no severity).
- **npm:** `npm audit --package-lock-only` over the root, `frontend/` and `modules/todo-chat/frontend/` lockfiles. High and critical findings block.
- **Rust:** every crates.io package pinned in `modules/todo-chat/src-tauri/Cargo.lock` is looked up on OSV.dev (RustSec advisories; needs network access to `api.osv.dev`). A vulnerability blocks; an advisory that only says a crate is unmaintained is reported without blocking. Only the lockfile is read, so the audit needs no Rust toolchain.
- **Exceptions:** `[[tool.janus.dependency_audit.exceptions]]` in `pyproject.toml` with advisory id, package, reason and `expires`. An expired or unmatched entry fails the audit.
- A scanner that cannot run exits 2 and fails the job.

## Static security scan (Semgrep)

`scripts/semgrep_scan.py` (`task security:semgrep`) runs a pinned Semgrep with community rules from a pinned commit of `semgrep/semgrep-rules` (security directories for Python, FastAPI, JWT, SQLAlchemy, JS/TS, React and secrets) plus the Janus rules in `.semgrep/janus.yml`:

| Rule | Flags |
| --- | --- |
| `janus-route-without-auth-dependency` | an API route with no `get_current_user`/`admin_required` dependency |
| `janus-websocket-without-auth-dependency` | a WebSocket handler with no auth dependency |
| `janus-async-route-with-session` | an `async def` route in `api/` that takes a database session (it would block the event loop) |
| `janus-unscoped-owned-row-lookup` | `db.get(models.X, id)` on an owned model in routers, toolboxes or WebSocket handlers |

The scan first runs `semgrep --test` against `.semgrep/janus.py`. ERROR findings block; WARNING findings are reported. Accepted findings are `[[tool.janus.semgrep.exceptions]]` entries (rule, path, optional line text, reason, `expires`); an expired or unmatched entry fails the scan. The weekly `Semgrep` workflow scans `main`; CI calls it when a PR touches scanned source or the scan config.
