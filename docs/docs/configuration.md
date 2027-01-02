# Configuration

Janus has two kinds of settings:

- **Instance settings** such as the secret key, paths, the database URL and network options. They come from a file, `.env` or the environment, and take effect when Janus starts.
- **App settings** such as the AI model, mail accounts, automations and tool permissions. They live in the database and you change them in the web app under **Settings**.

## Where instance settings come from

Janus reads each instance setting from the first source that has it, highest priority first:

| Priority | Source | Notes |
|---|---|---|
| 1 | Environment variables | For example `JANUS_SECRET_KEY` or `DATABASE_URL`. |
| 2 | `.env` in the current directory | Same names as the environment variables. Janus reads it from the directory you start it in. |
| 3 | `~/.config/janus/settings.toml` | Lowercase keys such as `secret_key`. Created by `janus config init`. |
| 4 | Built-in defaults | See [All settings](#all-settings). |

Each setting is named once in each form: the TOML key (`server_mode`) and the environment variable (`JANUS_SERVER_MODE`). Six settings have no `JANUS_` prefix in the environment: `DATABASE_URL`, `HOST`, `PORT`, `ALLOWED_ORIGINS`, `ALGORITHM` and `ACCESS_TOKEN_EXPIRE_MINUTES`. `base_url` accepts both `JANUS_BASE_URL` and `BASE_URL`.

In the environment, `ALLOWED_ORIGINS` and `JANUS_ALLOWED_HOSTS` are comma-separated lists. The coding-agent list and table settings are JSON, for example `JANUS_CODING_AGENTS_ENV_PASSTHROUGH='["OPENAI_API_KEY"]'`.

## The settings file

```bash
janus config init     # write ~/.config/janus/settings.toml with every key commented out
janus config show     # print the effective settings, secrets masked
janus config doctor   # check for common mistakes
```

- `init` never overwrites an existing file. `task setup` runs it in a git checkout.
- `show` says which file it loaded, then prints the main settings. It masks the secret key and any password in the database URL.
- `doctor` reports errors and warnings and exits with code 1 when it finds an error.

`janus config doctor` checks:

| Check | Level |
|---|---|
| `secret_key` is still the placeholder | Error |
| `port` differs from the port in a localhost `base_url` | Error |
| `DATABASE_URL` needs a driver that is not installed (for example PostgreSQL without the `postgres` extra) | Error |
| The bind address origin is neither the `base_url` origin nor in `allowed_origins` | Warning |
| The `base_url` host is missing from `allowed_hosts` | Warning |
| The Fernet key file does not exist yet (it is created on the first start) | Warning |
| `server_mode` with a plain-HTTP public `base_url`, or with a localhost `base_url` | Warning |

A minimal file for a local install:

```toml
secret_key = "output of: openssl rand -hex 32"
```

Keep the file private (`chmod 600`) once it holds secrets such as `google_client_secret`.

## Files and directories

Janus follows the XDG base directories. Each one honours its `XDG_*_HOME` variable.

| What | Default path | Setting |
|---|---|---|
| Settings file | `~/.config/janus/settings.toml` | `XDG_CONFIG_HOME` |
| CLI login token | `~/.config/janus/token.json` | `XDG_CONFIG_HOME` |
| Database (SQLite) | `~/.local/share/janus/janus.db` | `database_url` |
| Encryption key | `~/.local/share/janus/.janus_key` | `fernet_key_path` |
| Generated images, files attached in chat | `~/.local/share/janus/images/` | `image_storage_dir` |
| Log file | `~/.local/state/janus/janus.log` | `log_file_path` |
| Instance lock | `janus.lock` next to the log file | follows `log_file_path` |
| Pre-update database snapshot | `janus.pre-release.db` next to `janus.db` | follows `database_url` |

`fernet_key_path`, `log_file_path` and `image_storage_dir` must be absolute paths. Keep the database and the key file on persistent storage, and back them up together: without the key, stored passwords and API keys cannot be decrypted.

## All settings

### Core and network

| TOML key | Environment variable | Default | Meaning |
|---|---|---|---|
| `secret_key` | `JANUS_SECRET_KEY` | placeholder | Signs login tokens. Required: Janus refuses to start with the placeholder. |
| `database_url` | `DATABASE_URL` | `sqlite:////home/you/.local/share/janus/janus.db` | SQLAlchemy URL. See [Database](#database). |
| `fernet_key_path` | `JANUS_FERNET_KEY_PATH` | `~/.local/share/janus/.janus_key` | Key that encrypts stored credentials. Created on first start with mode 0600. |
| `log_file_path` | `JANUS_LOG_FILE_PATH` | `~/.local/state/janus/janus.log` | Runtime log. |
| `server_mode` | `JANUS_SERVER_MODE` | `false` | Turns off the tray icon and desktop notifications. Same as `janus start --server-mode`. |
| `host` | `HOST` | `127.0.0.1` | Address the server binds to. |
| `port` | `PORT` | `8080` | Port the server listens on. |
| `base_url` | `JANUS_BASE_URL` or `BASE_URL` | `http://localhost:8080` | Public address of Janus, used for OAuth redirect URIs and links. |
| `allowed_origins` | `ALLOWED_ORIGINS` | `http://localhost:5173`, `http://127.0.0.1:5173` | Extra browser origins allowed for CORS and WebSocket connections. The origin of `base_url` (scheme, host and port) is always allowed in addition, so list only other addresses you open Janus at, such as `http://127.0.0.1:8080`. |
| `allowed_hosts` | `JANUS_ALLOWED_HOSTS` | `localhost`, `127.0.0.1`, `[::1]` | Host headers Janus accepts. Other hosts get 400. |
| `trusted_proxy_hops` | `JANUS_TRUSTED_PROXY_HOPS` | `0` | Reverse proxies whose `Forwarded` / `X-Forwarded-*` headers Janus trusts. |
| `public_api_docs_enabled` | `JANUS_PUBLIC_API_DOCS_ENABLED` | `false` | Serves `/apidocs`, `/apiredoc` and `/openapi.json`. |
| `public_setup_enabled` | `JANUS_PUBLIC_SETUP_ENABLED` | `false` | Enables the browser setup screen and its one-time token. |
| `algorithm` | `ALGORITHM` | `HS256` | Login token signature algorithm. |
| `access_token_expire_minutes` | `ACCESS_TOKEN_EXPIRE_MINUTES` | `10080` (7 days) | Login token lifetime. |

### Workers, chat and tools

| TOML key | Environment variable | Default | Meaning |
|---|---|---|---|
| `runtime_trigger_worker_enabled` | `JANUS_RUNTIME_TRIGGER_WORKER_ENABLED` | `true` | Runs queued, scheduled and event automations. When off, automations stay queued. See [Automations](runtime-triggers.md). |
| `runtime_trigger_max_attempts` | `JANUS_RUNTIME_TRIGGER_MAX_ATTEMPTS` | `3` | Attempts per automation run before it is marked exhausted. |
| `runtime_trigger_retry_backoff_seconds` | `JANUS_RUNTIME_TRIGGER_RETRY_BACKOFF_SECONDS` | `30` | Seconds before a failed run is tried again; doubled after each further failure, at most 15 minutes, and varied a little each time. `0` retries on the next poll. See [Retries](runtime-triggers.md#retries). |
| `backup_enabled` | `JANUS_BACKUP_ENABLED` | `true` | Writes a nightly backup of the data directory. See [Backups](operations.md#backups). |
| `backup_dir` | `JANUS_BACKUP_DIR` | `backups` in the data directory | Where backups are written. |
| `backup_keep` | `JANUS_BACKUP_KEEP` | `14` | How many backups are kept. |
| `backup_passphrase` | `JANUS_BACKUP_PASSPHRASE` | (none) | Encrypts backups. Without it they are plain files readable by their owner only. |
| `retention_event_log_days` | `JANUS_RETENTION_EVENT_LOG_DAYS` | `90` | Days the event log keeps a row. `0` keeps it forever. |
| `retention_run_days` | `JANUS_RETENTION_RUN_DAYS` | `180` | Days a finished automation run keeps its row, step details and transcript, at least 30. `0` keeps them forever. Chats, memory and mail never leave. |
| `knowledge_index_worker_enabled` | `JANUS_KNOWLEDGE_INDEX_WORKER_ENABLED` | `true` | Ingests sources and embeds memory facts and topics. See [Knowledge](knowledge.md). |
| `chat_tool_approval_timeout_seconds` | `JANUS_CHAT_TOOL_APPROVAL_TIMEOUT_SECONDS` | `900` | How long a reply waits for the answer to an approval card before it goes on without the result. The card itself stays open until you answer. |
| `chat_max_steps` | `JANUS_CHAT_MAX_STEPS` | `15` | Steps (model rounds, each with its tool calls) one chat reply may take. At the limit Janus says that it paused and offers **Continue**. See [Chat](chat.md#when-a-reply-pauses). |
| `llm_prices` | `JANUS_LLM_PRICES` | `{}` | Prices for the cost estimates, as JSON: for each `provider/model` the US dollars per million input and per million output tokens, for example `{"openai/gpt-6-luna": [0.25, 2.0]}`. Use the names the **Stats** page lists under usage by model. A model without a price has no estimate. See [Cost and limits](runtime-triggers.md#cost-and-limits). |
| `chat_ui_action_timeout_seconds` | `JANUS_CHAT_UI_ACTION_TIMEOUT_SECONDS` | `10` | How long Janus waits for the page to confirm a page action or answer a page question. |
| `tool_selection_enabled` | `JANUS_TOOL_SELECTION_ENABLED` | `true` | Lets the utility model narrow the offered tools to what a task needs. See [Tools and permissions](tools.md). |
| `tool_selection_mode` | `JANUS_TOOL_SELECTION_MODE` | `on_demand` | How a chat message gets its tools: `on_demand` offers a fixed small set and lets Janus load the rest when it needs it, `selector` asks the utility model before every reply. See [Tools and permissions](tools.md#how-janus-picks-tools). |
| `tool_selection_timeout_seconds` | `JANUS_TOOL_SELECTION_TIMEOUT_SECONDS` | `10` | After this, every allowed tool is offered. |
| `image_storage_dir` | `JANUS_IMAGE_STORAGE_DIR` | `~/.local/share/janus/images` | Generated images and files attached in chat, one folder per user. |
| `image_storage_limit_mb` | `JANUS_IMAGE_STORAGE_LIMIT_MB` | `200` | Per-user cap for generated images and files attached in chat. |

### Shell and coding-agent tools

Both are off and meant only for a personal, local install. Only admins get them, and in chat every call waits for approval. See [Tools and permissions](tools.md).

| TOML key | Default | Meaning |
|---|---|---|
| `shell_tool_enabled` | `false` | Lets Janus run commands on this machine. |
| `shell_tool_working_dir` | your home directory | Where commands run. |
| `shell_tool_timeout_seconds` | `30` | Time limit per command (at most 600). |
| `shell_tool_output_max_bytes` | `16000` | Output above this stops the command. |
| `shell_tool_allow_shell_syntax` | `false` | Runs commands through `/bin/sh -c`, so pipes and redirection work. |
| `coding_agents_enabled` | `false` | Lets Janus ask an installed `claude` or `codex` CLI for help. |
| `coding_agents_working_dir` | your home directory | Where the agents run. |
| `coding_agents_timeout_seconds` | `300` | Time limit per question (at most 3600). |
| `coding_agents_output_max_bytes` | `50000` | Answer size cap. |
| `coding_agents_allow_edits` | `false` | Lets the agents edit files in their working directory. |
| `coding_agents_env_passthrough` | `[]` | Extra environment variables passed to the agents. `JANUS_*` names are never passed. |
| `coding_agents_commands` | `{}` | Replaces the `claude` or `codex` command line. Exactly one argument must be `{prompt}`. |

The environment variable is the TOML key in upper case with a `JANUS_` prefix, for example `JANUS_SHELL_TOOL_ENABLED`.

### Accounts and cloud services

| TOML key | Default | Meaning |
|---|---|---|
| `google_client_id`, `google_client_secret` | empty | OAuth client for Google sign-in and **Connect Google**. Empty keeps both off. |
| `microsoft_client_id`, `microsoft_tenant_id` | empty | Entra ID app for **Connect Microsoft** and Microsoft 365. Empty keeps it off. |
| `microsoft_mail_send` | `false` | **Connect Microsoft** also asks for `Mail.Send`, so Janus can send from connected Outlook mailboxes. Add the permission to the app registration first. |
| `polar_client_id`, `polar_client_secret` | empty | Polar client that lets a [coach](coaches.md#with-a-polar-watch) read a Polar watch. Empty keeps it off. |
| `azure_enabled` | `false` | Turns on the read-only Azure resource tools. |

See [Integrations](integrations.md) for how to register the OAuth apps. The environment variables use the `JANUS_` prefix.

### Automatic updates

| TOML key | Default | Meaning |
|---|---|---|
| `auto_update_enabled` | `true` | Installs new GitHub releases and restarts. See [Operations](operations.md#updates). |
| `auto_update_repository` | `thomasniebler/janus` | Repository (`owner/name`) whose releases are installed. |
| `auto_update_interval_minutes` | `60` | Minutes between checks (at least 15). |

### Test-only settings

`JANUS_GOOGLE_API_BASE_URL`, `JANUS_POLAR_API_BASE_URL`, `JANUS_TELEGRAM_API_BASE_URL` (default `https://api.telegram.org`) and `JANUS_AZURE_OPENAI_ALLOW_LOOPBACK_HTTP` point Janus at local fakes for the end-to-end tests. Leave them unset on a real install.

## Database

### SQLite (default)

Janus stores everything in one SQLite file, `~/.local/share/janus/janus.db`, in WAL mode. It creates the file on first start.

For a SQLite URL, an absolute path needs four slashes: `sqlite:////home/you/janus.db`. A relative path uses three: `sqlite:///./janus.db`. Janus refuses `sqlite:///home/you/janus.db`, which SQLAlchemy would read as a relative path.

Semantic search loads the `sqlite-vec` extension, and keyword search uses SQLite FTS5. Both depend on your Python's `sqlite3` build:

```bash
uv run python -c "import sqlite3; print(hasattr(sqlite3.connect(':memory:'), 'enable_load_extension'))"
```

If extension loading is missing, search falls back to keywords. Without FTS5, keyword search matches the words of a question as substrings, in any word form, and lists what holds more of them first. **Settings → System Status** shows the state under **Knowledge search**.

### Migrations

`janus start` brings the schema up to date before it serves requests, so you never run migrations by hand. `janus user bootstrap-admin`, `janus brief` and `janus digest` do the same. In a git checkout, `uv run alembic upgrade head` also works.

### PostgreSQL

1. Install the driver: the `postgres` extra (see [Optional features](quickstart.md#optional-features)). It provides psycopg2, which Janus uses for a plain `postgresql://` URL.
2. Create an empty database.
3. Stop Janus and copy your data into it:

    ```bash
    janus db copy --target postgresql://user:password@host:5432/janus
    ```

    `--source` defaults to the configured `DATABASE_URL`. The command migrates the target first, refuses a target that already holds Janus data, and copies in one transaction. The source must be at the current schema (start Janus on it once if it is not).

4. Set `DATABASE_URL` to the PostgreSQL URL, keep the same key file, and start Janus.

Stored credentials are copied still encrypted, so the key file must move with the data. WhatsApp pairing sessions live in their own files and stay where they are.

!!! note "Semantic search on PostgreSQL"
    PostgreSQL has no vector index yet. Memory and topic search match substrings there, and no embeddings are computed.

## Settings in the app

Everything below is stored in the database. Instance-wide cards are editable by admins only; other users see them read-only.

The tabs are ordered by what they are for: **Setup** (AI & Models, Connections, Tools & Safety), **Assistant** (Character), **Account** (Security, Appearance) and **Monitoring**. Terminal shows these group names in its sidebar on wide screens; the other looks list the tabs in one or two slim rows, and a phone folds them into one button. AI & Models and Connections have sub-tabs.

**Explanations are behind the question marks.** Press the question mark beside a heading or field to read what it does or how to set it up; press it again, press elsewhere or use Escape to close it. Warnings, for example about costs or data that leaves your machine, are always visible. Other pages, such as memory, mail and tasks, use the same question marks.

**On a phone**, the navigation is one button at the top that names the open tab; tap it to switch. Under **Tools & Safety** the tool categories start folded; tap one to open it.

| Tab | Sub-tab | What you set there | Scope |
|---|---|---|---|
| AI & Models | Models | **AI Configuration** (provider, model, keys), **Models per surface** | Admin |
| AI & Models | Search, speech & images | **Semantic search** (embeddings), **Web search**, **Speech**, **Image generation** | Admin |
| Connections | Mail | IMAP, Google and Microsoft mailboxes; **Mail Ingestion** (how many emails the first sync of a mailbox fetches) | Mailboxes per user, ingestion admin |
| Connections | Calendar & tasks | Connect Google and Microsoft accounts, allow Google Drive | Per user |
| Connections | Messaging | WhatsApp accounts and pairing; your Telegram bot | Per user |
| Connections | Developer | GitHub and Linear credentials | Admin |
| Tools & Safety | | Tool permissions, MCP servers, remote agents, prompt-injection check, self-evolution | Mixed |
| Character | | Character profile and character state | Per user |
| Automations | | Automations, built-in automations, suggested automations | Per user |
| Daily Briefing | | Briefing options, the secretary and vacation mode | Per user |
| Security | | Change your password (signs out your other sessions); a login code as a second step at sign-in; device tokens for the action inbox | Per user |
| Appearance | | Owl, Terminal or Plain look; the switch of the [History](history.md) page | Per user |
| System Status, Stats, System Events, Error Groups | | Monitoring; see [Operations](operations.md#monitoring) | Error Groups is admin only |

Links to the earlier tabs (`?tab=accounts`, `whatsapp`, `mail-ingestion`, `github`, `linear`) open the matching Connections sub-tab.

### Login code

Under **Security → Login code** you add a second step to signing in with your password: six digits from an authenticator app on your phone (any app that reads standard codes, such as Google Authenticator, Microsoft Authenticator, 1Password or Apple Passwords).

1. Enter your password and choose **Set up a login code**.
2. Add Janus to the app: scan the picture, open **Open in my authenticator app** on your phone, or type the key.
3. Enter the code the app shows. Only now is the login code on.
4. Save the eight recovery codes. They are shown once. Each signs you in one time when your phone is not at hand.

From then on the sign-in page asks for the code after your password, and so does `janus login`. Signing in with Google and devices with their own token are not asked. To switch the code off, enter your password and a code or recovery code on the same card. If phone and recovery codes are both gone, run `janus user reset-login-code NAME` on the server.

### AI & Models

- **AI Configuration** picks the default model. Providers: Ollama, OpenAI, OpenRouter, Gemini, Anthropic, GitHub Models and Azure OpenAI. The model field lists the models the provider offers and also accepts free text. API keys are stored encrypted and never returned by the API. Use **Test Selected Backend** before **Save Backend Settings**.
- **Models per surface** lets **Chat** and **Utility** (small helper calls such as titles, the memory review and tool selection) use another provider or model. Each automation picks its own model in its editor on the **Automations** page. A model that cannot be used fails loudly; Janus never falls back to the default model silently.
- **Reasoning** needs no setting. Models with adjustable reasoning think little for small jobs (sorting mail, extraction, titles), a medium amount for chat and automations, and a lot for the Secretary, the wiki and memory reviews. More reasoning means better answers, but also more output tokens and longer waits; **Stats** shows the tokens used. See [which models are covered](tech-spec/llm-agent-safety.md#reasoning-level).
- **Semantic search** adds an embedding model (Ollama, OpenAI or Gemini) so memory and knowledge search also match by meaning. `janus knowledge reembed` embeds everything at once.
- **Web search** is off until an admin picks a provider: SearXNG or Brave, or OpenAI, Gemini, Anthropic or OpenRouter, which search with their own tool using the key stored on the Models sub-tab.
- **Speech** picks who listens and who reads aloud in chat: the browser, OpenAI (listening only), Gemini or your own server. See [Chat](chat.md#who-listens-and-who-speaks).
- **Image generation** is off until an admin picks an image provider (OpenAI, Gemini or OpenRouter).

The pickers on the Search, speech & images sub-tab list every provider of the Models sub-tab and grey out the ones that do not offer that capability.

A cloud provider chosen for any of these receives the data that surface works on. Ollama keeps it on your machine.
