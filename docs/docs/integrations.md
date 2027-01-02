# Integrations

Each integration below says what it gives Janus, what you need to set, and where. Instance settings (`JANUS_*`) go in the environment or in `settings.toml`; see [Configuration](configuration.md). Everything else is set in the web UI.

Some integrations are **instance-wide**: one credential, set by an admin, that every user's Janus shares. The rest are **per user**.

| Integration | Scope | Where |
|---|---|---|
| Google (with Google Drive), Microsoft (Connect) | Per user | Settings → Connections → Calendar & tasks |
| Microsoft 365 for the agent | Instance-wide | `janus microsoft login` |
| GitHub, Linear | Instance-wide, admin | Settings → Connections → Developer |
| Jira | Per user | `janus planner add` |
| WhatsApp | Per user | Settings → Connections → Messaging |
| Telegram | Per user | Settings → Connections → Messaging |
| Inbound webhooks | Per user | Automations |
| Remote MCP servers, A2A agents | Per user | Settings → Tools & Safety |
| Web search | Instance-wide, admin | Settings → AI & Models → Search, speech & images |
| Speech | Instance-wide, admin | Settings → AI & Models → Search, speech & images ([Chat](chat.md#who-listens-and-who-speaks)) |
| Image generation | Instance-wide, admin | Settings → AI & Models → Search, speech & images |
| Polar watch | Each user, on a [coach](coaches.md#with-a-polar-watch) | `JANUS_POLAR_CLIENT_ID` and `JANUS_POLAR_CLIENT_SECRET` |
| Azure resources | Instance-wide, admin | `JANUS_AZURE_ENABLED` |
| Shell, coding agents | Instance-wide, admin | `JANUS_SHELL_TOOL_ENABLED`, `JANUS_CODING_AGENTS_ENABLED` |
| Self-evolution loop | Admin | Settings → Tools & Safety |

What a connected integration lets Janus *do* is governed by its toolboxes and their switches; see [Tools](tools.md#how-permissions-work).

## How the connections work

Janus opens almost every connection itself, so a Janus on your own computer needs no public address for them. Only two kinds come in from outside: webhooks, and questions from another Janus. An arrow starts at the side that opens the connection.

```mermaid
flowchart TB
    HOOK["Services that<br/>send webhooks"] --> J
    PEER["Another Janus<br/>that asks"] --> J
    J(("Janus"))
    J --> LIVE["<b>Listens all the time</b><br/>Mailboxes<br/>WhatsApp<br/>Telegram"]
    J --> SYNC["<b>Syncs regularly</b><br/>Calendars<br/>Google Tasks, To Do<br/>Jira<br/>Polar watch"]
    J --> DEMAND["<b>Asks when needed</b><br/>Google Drive<br/>GitHub, Linear<br/>Web search<br/>MCP, remote agents"]
```

## Google

**Connect Google** gives Janus your Google Calendar, Google Tasks and Gmail. Calendars and tasks appear on the Day page; Gmail is added as a mailbox under Settings → Connections → Mail. The same OAuth client also enables **Sign in with Google** and linking a Google account to your Janus login.

!!! note "What you see depends on what is available"
    Janus leaves out what Google or Microsoft cannot do for you yet. A provider without a client on this
    server has no card, no mailbox button and, for Google, no button on the login page; the question mark
    beside **Accounts** in Settings → Connections → Calendar & tasks says how to set it up. A tool of a
    service you have not connected (also Jira, WhatsApp, Telegram, GitHub and Linear) is missing from the
    Tools page and from the tool lists of automations and other Janus instances. Its switches come back unchanged once you connect.

An operator sets it up once (parts of it can be done [by command or as code](cloud-setup.md)):

1. In Google Cloud, create an OAuth client of type **Web application**.
2. In the same project, enable the **Google Calendar API** and the **Google Tasks API** (APIs & Services → Library). Gmail is read over IMAP, so the Gmail API is not needed.
3. Add `<base_url>/api/connections/google/callback` as its redirect URI. `<base_url>` is `JANUS_BASE_URL`.
4. Set `JANUS_GOOGLE_CLIENT_ID` and `JANUS_GOOGLE_CLIENT_SECRET`.

Then each user clicks **Connect** on the Google card in Settings → Connections → Calendar & tasks. Janus asks for Calendar, Tasks and full Gmail access (IMAP over XOAUTH2 has no narrower scope). After connecting, add the Gmail mailbox under Settings → Connections → Mail; Janus starts reading it right away. The same access lets Janus send from the mailbox, over Gmail's SMTP server, after you approve the mail.

This is what happens when you click **Connect**. [Connect Microsoft](#connect-microsoft-per-user) works the same way:

```mermaid
sequenceDiagram
    actor You
    participant J as Janus
    participant G as Google
    You->>J: Click Connect
    J-->>You: Send you to Google's sign-in page
    You->>G: Sign in and allow access
    G-->>You: Send you back with a one-time code
    You->>J: Hand over the code (automatic)
    J->>G: Trade the code for tokens
    G-->>J: Tokens
    J->>J: Store the tokens encrypted
    J-->>You: Settings shows the account as connected
```

Janus never sees your Google password. One connected account then serves several parts of Janus:

```mermaid
flowchart LR
    CAL[Google Calendar] --> DAY[Day page]
    TASKS[Google Tasks] --> DAY
    GMAIL[Gmail] --> MAIL[Emails page]
    DRIVE["Google Drive<br/>(allowed separately)"] --> CHAT[Chat and coaches]
```

When you ask in chat for a changed event, a changed file or a mail, Janus shows you first what it is about to do. ([Tasks](tools.md#change-your-tasks) change without asking, unless you set *Ask every time*.)

```mermaid
flowchart LR
    ASK[You ask in chat] --> CARD{You approve?}
    CARD -->|Yes| G["Google changes the event<br/>or file, or sends the mail"]
    CARD -->|No| N[Nothing happens]
```

### Calendar changes

**Connect Google** also asks for permission to change calendar events. It is optional: without it Janus only reads. The Google card in Settings → Connections → Calendar & tasks says whether changes are allowed; if not, press **Allow calendar changes** and leave the calendar boxes ticked on Google's page. If the operator's consent screen lists its scopes, it needs `https://www.googleapis.com/auth/calendar.events` as well.

Janus then creates, changes and deletes events when you ask for it in chat, after you approve each one, and adds events from the Day page to [the calendar you pick](planner.md#where-new-events-go). See [Change Google Calendar](tools.md#change-google-calendar) for the limits.

### Changing Google Tasks

**Connect Google** also asks for permission to change your tasks. It is optional: without it Janus only reads them. With it, you can [keep all your tasks in Google Tasks](planner.md#where-your-tasks-live) and tick them off in Janus. If the operator's consent screen lists its scopes, it needs `https://www.googleapis.com/auth/tasks` as well.

### Google Drive

Drive is asked for separately, because it is a wide permission. It lets you use a [coach](coaches.md) whose plan is in a Google Sheet, and lets Janus search, read, create and change your Google Docs and Sheets in chat.

1. The operator enables the **Google Drive API**, the **Google Sheets API** and the **Google Docs API** in the same Google Cloud project. If the consent screen lists its scopes, add `https://www.googleapis.com/auth/drive`.
2. Each user presses **Allow Google Drive** on the Google card in Settings → Connections → Calendar & tasks, or when starting a coach.

Google then grants access to your whole Drive. What Janus does with it is narrower: it searches and reads files, and it creates or changes a Google Doc or Sheet only after you approve that change in chat. A coach writes into the sheet you chose for it. Janus has no function to delete, move or share a file. An automation cannot use Drive unless you allow [Read Google Drive](tools.md#read-google-drive) or [Change Google Docs and Sheets](tools.md#change-google-docs-and-sheets) for unattended runs. Disconnecting Google ends the access.

## Microsoft

Janus talks to Microsoft in two separate ways. Both use the same Entra ID app registration: set `JANUS_MICROSOFT_CLIENT_ID` and `JANUS_MICROSOFT_TENANT_ID` (a tenant id, or `common`). The registration can also be created [as code](cloud-setup.md).

```mermaid
flowchart LR
    USER["<b>Connect Microsoft</b><br/>each user signs in"] --> A["Calendars, mail and,<br/>if allowed, To Do"]
    A --> PAGES["Day and Emails pages<br/>of that user"]
    HOST["<b>janus microsoft login</b><br/>one sign-in for the instance"] --> B["Mail, calendar<br/>and Teams chats"]
    B --> TOOLS["microsoft.* toolboxes<br/>for admins"]
```

### Connect Microsoft (per user)

Gives Janus your Outlook calendars and your Outlook / Microsoft 365 mail. Calendars appear on the Day page; mail is polled through Microsoft Graph and appears on the Mail page.

1. In the app registration, add a **Mobile and desktop** (public client) redirect URI of `<base_url>/api/connections/microsoft/callback`.
2. Grant the delegated permissions `Calendars.Read.Shared` and `Mail.Read`.
3. Each user clicks **Connect** on the Microsoft card in Settings → Connections → Calendar & tasks. Then add the Outlook mailbox under Settings → Connections → Mail; Janus starts reading it right away.

Reading works with that. To let Janus also **send** from the mailbox (each mail still asks for your approval), grant the delegated permission `Mail.Send` in the app registration, then do one of these:

- Give admin consent for the tenant. Connected mailboxes can send right away, without signing in again.
- Or set `JANUS_MICROSOFT_MAIL_SEND=true`, restart, and have each user disconnect and connect Microsoft again to consent themselves. Leave it off while the registration lacks the permission: Microsoft may otherwise refuse the whole sign-in.

Without the permission, sending answers that Microsoft has not allowed it; reading is not affected.

#### Microsoft To Do

To let users [keep their tasks in Microsoft To Do](planner.md#where-your-tasks-live), add the delegated permission `Tasks.ReadWrite` to the app registration. Janus asks for it only when a user presses **Allow changes** next to Microsoft To Do, so nobody else is affected.

### Microsoft 365 for the agent (instance-wide)

The `microsoft.*` toolboxes read and send Outlook mail, read the calendar, and read and post Teams chats. They use one instance-wide sign-in, made on the Janus host. It needs more from the app registration than the per-user connection:

1. Add a second **Mobile and desktop** redirect URI: `http://localhost` (the sign-in uses a local loopback).
2. Grant the delegated permissions `User.Read`, `Mail.Read`, `Calendars.Read` and `Chat.Read`, plus `Mail.Send` and `Chat.ReadWrite` for the send tools. Get tenant admin consent if your organization requires it.
3. Sign in on the Janus host:

```bash
janus microsoft login    # opens a browser once
janus microsoft status   # who is signed in, and which Graph permissions the token has
janus microsoft logout
```

The sign-in requests `.default`, so the token carries exactly what the registration has consented: a missing permission shows up as an error on that tool, not as a failed sign-in. An `az login` token does not work here, because it lacks the mail and Teams permissions.

The token cache is stored in `microsoft_token_cache.enc` in the data directory (mode `0600`), encrypted with Janus's Fernet key. These toolboxes are offered to admins only. Sending mail or Teams messages asks for approval in chat and is Off for unattended runs by default.

## GitHub

The `github` toolbox lets Janus list and merge pull requests, and `github.issues` lets it [create issues](tools.md#github-issues). An admin sets both up in Settings → Connections → Developer:

1. Create a **fine-grained token** on the target repository with **Pull requests: Read and write** and **Contents: Read and write** (needed to merge), plus **Issues: Read and write** to file issues from chat. The self-evolution loop also needs **Checks: Read** and **Commit statuses: Read**. A classic token with the `repo` scope covers all of these.
2. Paste it as **Personal Access Token**.
3. Optionally set a **Default Repository** (`owner/name`). Pull requests and issues go there unless you name another one.

The token is stored encrypted and shared by every user. Both toolboxes ask for approval in chat.

## Linear

The `linear` toolbox lets Janus read, create and update Linear issues. An admin sets it up in Settings → Connections → Developer:

1. In Linear, open **Settings → API** and create a personal API key.
2. Paste it as **Personal API Key**.
3. Optionally set a **Default Team**: the team key from issue ids (`ENG` for `ENG-123`) or the team UUID.

## Jira

Jira issues are imported into the planner. Add a Jira source from the CLI:

```bash
janus planner add "Work Jira" jira --api-url https://your-site.atlassian.net
```

Janus prompts for the token: either `email:api_token` for Jira Cloud, or a personal access token. See [Planner](planner.md) for how sources sync.

## Polar

A [coach](coaches.md#with-a-polar-watch) can take runs, sleep and pulse from a Polar watch, through Polar's AccessLink service.

An operator sets it up once:

1. Sign in at [admin.polaraccesslink.com](https://admin.polaraccesslink.com) with a Polar Flow account and create a client.
2. Enter `<base_url>/api/polar/callback` as its redirect URL. `<base_url>` is `JANUS_BASE_URL`; the question mark beside **Accounts** in Settings → Connections → Calendar & tasks shows the full address.
3. Set `JANUS_POLAR_CLIENT_ID` and `JANUS_POLAR_CLIENT_SECRET` and restart Janus.

Then each user presses **Connect Polar** on a coach. Janus asks Polar for new data itself, so it needs no public address.

## WhatsApp

Janus reads your WhatsApp chats through Neonize, a client for the WhatsApp multi-device protocol. Each account runs in a supervised process of its own, beside the Janus server, and reacts to events as they arrive. If that process crashes, Janus keeps running: the account shows **degraded** with "The connection to WhatsApp was lost" in Settings and under System Status, and Janus starts the connection again by itself within about a minute. Messages that arrived in between are not fetched later.

### Install

WhatsApp needs the optional `whatsapp` extra:

```bash
uv sync --extra whatsapp                      # git checkout
uv tool install 'janus-assistant[whatsapp]'   # tool install
```

!!! warning "glibc 2.34 or newer"
    Neonize's native library needs glibc 2.34 or newer. On an older host it cannot load. Janus tries the load once, in a separate process, and reports the account as unavailable instead of retrying.

### Pair an account

In Settings → Connections → Messaging, open **WhatsApp Setup**:

1. Enter a **Display Name**.
2. Choose **Pair in Janus** and scan the QR code with WhatsApp on your phone (**Linked devices**).
3. Click **Finish**.

Past messages arrive once, shortly after pairing, as many as WhatsApp chooses to send. After that Janus sees only messages that arrive while it is connected; restarting the account does not fetch missed ones.

Janus shows people under the name from your phone's address book, otherwise the name they chose in WhatsApp, otherwise their number. Group names, members and names for older messages follow a few seconds after connecting. A person whose number WhatsApp hides and who has set no name stays without one.

If you already have a Neonize session database, **Fallback import** takes its path instead.

### Events and toolboxes

New incoming messages emit events that can start an automation:

| Event | When |
|---|---|
| `whatsapp.direct_message_received` | A direct message arrives |
| `whatsapp.group_message_received` | A group message arrives |
| `whatsapp.group_mention` | Someone mentions you in a group |

Messages you send, including those Janus sends for you, emit nothing. The `whatsapp` toolbox reads chats, `whatsapp.send` sends a message (it asks for approval in chat), and `whatsapp.notify_me` lets an automation run message you.

## Telegram

You link your own Telegram bot to your own private chat. Then you can chat with Janus there, or let your messages start automations, and Janus can message you.

1. In Telegram, create a bot with **@BotFather** and copy its token.
2. In Settings → Connections → Messaging, paste it as **Bot token** and click **Connect**. Janus checks the token and shows a pairing code.
3. Send `/start <code>` to your bot from a **private** chat. That chat becomes the only one Janus listens and writes to; everyone else is ignored.
4. Click **Send test message** to check the link.

Janus long-polls the bot in a background worker. Then:

- With **Chat with Janus in Telegram** off (the default), a text message in the linked chat emits `telegram.message_received`.
- Urgent chats Janus starts are also sent there.
- The `telegram.notify` toolbox lets automation runs send you a short text message, at most 20 a day. It is not offered in chat.

### Chat with Janus in Telegram

Switch on **Chat with Janus in Telegram** in the same card. Your messages are then ordinary chat and no longer start Telegram automations.

- It is your [main chat](chat.md#main-chat-and-threads): same tools, same history, and you can go on in the app where you stopped in Telegram.
- When Janus needs your approval, it shows what it wants to do with **Approve** and **Deny**. Requests too long for Telegram have to be answered in the app.
- `/new` starts a thread and writes there, `/main` goes back to the main chat, `/stop` stops the reply. After 30 minutes without a message in a thread, your next message goes to the main chat again.
- An urgent thread Janus started has an **Answer here** button. Press it, or reply to that message, and your next message goes there. If you were not chatting in the last 30 minutes, your next message answers it anyway. The likely answers and **Skip** are buttons there too.
- Voice messages work once an administrator has chosen a [speech recognition](chat.md#who-listens-and-who-speaks) provider. Janus shows what it understood and answers in writing.

!!! note "Privacy"
    Chats with a Telegram bot are not end-to-end encrypted: Telegram can read them. Anyone who can use your Telegram account can talk to Janus as you.

## Inbound webhooks

A webhook is a URL that any service can POST to. Each delivery emits `webhook.received`, which your automations can react to.

For example, GitHub reports a failed build and Janus tells you on your phone:

```mermaid
sequenceDiagram
    participant GH as GitHub
    participant J as Janus
    participant R as Your automation
    participant T as Telegram
    GH->>J: POST to your webhook URL, signed
    J->>J: Check the signature
    J-->>GH: 202 accepted
    J->>R: webhook.received starts a run
    R->>R: Read the build result
    R->>T: Send you a short message
```

### Create an endpoint

On the **Automations** page, under **Webhooks**, enter a **Webhook name** and click **Create webhook**. Janus shows two values once:

- the delivery path, `/api/webhooks/in/<key>`; prepend your public base URL;
- the HMAC secret.

Copy both right away. **New secret** issues a fresh secret; **Switch off** pauses the endpoint. You can have up to 20 webhooks.

### Sign deliveries

The body must be JSON, at most 64 KB. Janus accepts one of two signatures:

=== "Janus style (replay-protected)"

    ```text
    X-Janus-Timestamp: <unix seconds>
    X-Janus-Signature: sha256=<hex HMAC-SHA256 of "<timestamp>." + body>
    ```

    The timestamp must be within 5 minutes of the server's clock.

=== "GitHub style"

    ```text
    X-Hub-Signature-256: sha256=<hex HMAC-SHA256 of body>
    ```

    GitHub's own webhooks work unchanged.

For example:

```bash
ts=$(date +%s)
body='{"status":"deployed"}'
sig=$(printf '%s.%s' "$ts" "$body" | openssl dgst -sha256 -hmac "$SECRET" -hex | sed 's/^.* //')
curl -X POST "https://janus.example.com/api/webhooks/in/$KEY" \
  -H "Content-Type: application/json" \
  -H "X-Janus-Timestamp: $ts" -H "X-Janus-Signature: sha256=$sig" \
  -d "$body"
```

A valid delivery answers `202`. The run sees the webhook name, the sender's event header (`X-GitHub-Event`, `X-GitLab-Event`, `X-Event-Type` or `X-Janus-Event`), the time and the body. The same delivery sent twice starts at most one run per automation, and each endpoint accepts at most 60 deliveries a minute. The body is untrusted: narrow it with a payload filter on the automation. See [Automations](runtime-triggers.md).

## Remote MCP servers

Janus is an MCP **client**: it can call tools on remote MCP servers over HTTP. It is not an MCP server itself.

In Settings → Tools & Safety, click **Add MCP server**:

1. Enter a **Provider name** and the **HTTP MCP endpoint**. The endpoint must use HTTPS and resolve to a public address; plain HTTP is accepted only on loopback.
2. Choose how to authenticate:
    - **OAuth (PKCE):** fill in the authorization endpoint, token endpoint, client id and scopes, save, then click **Authorize**. Register `<base_url>/api/tools/oauth/callback` as the redirect URI with the provider.
    - **Bearer token:** paste a fixed token. Saving a token replaces the server's OAuth connection.
3. Click **Discover** to list the server's tools. You can switch each tool off on its own.

If a server shows **Token rejected**, save a new token and click **Discover** again. Changing the endpoint drops the saved token unless you enter a new one at the same time.

Each discovered tool becomes a toolbox named `mcp.<server>.<tool>`. Remote tools are offered **in chat only**. A tool the server marks read-only runs without asking; every other tool asks for approval of its exact arguments. Automation runs get remote tools only when you set unattended runs to **Allow everything**.

## A2A remote agents

Janus can hand a question to another agent that speaks the Agent2Agent (A2A) protocol over JSON-RPC.

In Settings → Tools & Safety, under remote agents, click **Add remote agent**:

1. Enter a **Name** and the **Agent URL** (the base address that serves `/.well-known/agent-card.json`), plus an optional **Bearer token**. To connect to your own other Janus instance, enter its **Pairing secret** instead (see [Letting another Janus ask this one](#letting-another-janus-ask-this-one)); never both.
2. Click **Add and fetch card**. Janus fetches the agent card and shows the skills the agent advertises.
3. Click **Switch on**. New agents start switched off.

Each agent becomes a toolbox `a2a.<id>`, offered in chat only, and each call asks for approval of the exact prompt. The token is sent only to the agent URL's own origin. **Refresh card** fetches the card again. Automation runs get remote agents only under **Allow everything**.

### Letting another Janus ask this one

Use this to let your own instances, or colleagues' instances, answer each other's occasional questions. It is not a sync: the asking instance sends one question, and the answering instance replies from the data you chose to share. Nothing is copied.

1. On the instance that **answers**, open Settings → Tools & Safety → **Janus peers** and click **Pair a peer**. Give it a name, tick the tools it may read (only read-only tools are offered; nothing ticked shares nothing) and choose what goes out **without asking you** (see below). **Pair and show secret** shows the pairing secret once; copy it now.
2. On the instance that **asks**, add a remote agent as above with the answering instance's address, choose **Pairing secret from another Janus** and paste the secret. Janus tests the secret at once, trades it for a bearer token that lasts one hour and renews it by itself.
3. Ask in chat as with any remote agent. Each question needs your approval and reaches the other instance as one text message.

**What goes out without asking you** is set per peer, lowest first:

| Setting | Sent automatically |
| --- | --- |
| Nothing automatic | nothing; you approve even "I have context" |
| Whether I have context | yes or no |
| Context and where to look | plus which shared tools found it, such as "Found with: search_emails" (the default; good for colleagues) |
| Full answers | everything, including Janus's own one-line "where"; only for your own instances |

Anything above that waits under **Questions from peers** on the same page, and the Settings entry in the navigation shows how many wait. Edit the drafted answer if you like, then **Approve and send** or **Decline**. A question you do not decide within seven days expires, and the peer is told so. The same list keeps a log of what every peer asked and what was sent. A new setting applies to questions asked after the change. Anything Janus writes in its own words, even a short "where", needs your approval below **Full answers**, because the asking side wrote the question and could try to steer what Janus writes. Each peer may ask at most 30 questions a day.

On the asking side, an answer that waits for the other owner does not hold up your chat: Janus says it will check back, checks in the background for up to eight days (every few seconds at first, every five minutes later), and posts the answer as a new unread conversation. **Remote agents** lists the questions it is still waiting for.

On the answering instance, **Shared tools** changes what a peer may read, **New secret** issues a new secret and ends every live token at once (enter it on the asking instance with **New credential** on the remote agent), and **Switch off** or **Unpair** cuts the peer off (unpairing asks first, because it also deletes the peer's questions). The agent card is published only while a peer is switched on. Peers can only read what your unattended-run switches also allow. With mail shared, a peer without **Full answers** reaches only the mail Janus stored, not the mailboxes themselves.

The asking instance must be able to reach the answering one over the network. A hosted instance (public HTTPS) can be asked by a laptop. For the other direction, let the laptop hold the connection (see [Asking a Janus that is not reachable](#asking-a-janus-that-is-not-reachable)); no tunnel is needed. Set `JANUS_BASE_URL` on the answering instance to its public address, because the agent card advertises it; without it the card names `http://localhost:8080`, and the asking instance refuses to switch the agent on and says so.

### Asking a Janus that is not reachable

A Janus on your own computer usually has no public address, so a hosted one cannot call it. Instead, the computer opens an outgoing HTTPS connection to the hosted Janus, keeps it open and collects its questions there. You need no tunnel, port forwarding or third party. One of the two must be reachable, and both need a version with this feature.

```mermaid
sequenceDiagram
    actor You
    participant H as Hosted Janus
    participant C as Janus on your computer
    C->>H: Open a connection and wait for questions
    You->>H: Ask in chat and approve the question
    H-->>C: Hand over the question
    C->>C: Read only what you ticked
    opt The answer goes beyond what is sent without asking
        You->>C: Approve and send
    end
    C->>H: Send the answer
    H-->>You: Show it in chat
```

1. Pair as above: **Pair a peer** on the hosted Janus, then **Add remote agent** with the pairing secret on the computer.
2. On the computer, open that remote agent and click **Allow…** next to **May ask me too**. Tick what the hosted Janus may read (nothing ticked refuses every question), choose what is **Sent without asking you**, and click **Allow questions**.
3. Within a few seconds the computer appears under **Remote agents** on the hosted Janus, switched on and named like the peer. Ask it in chat; you approve every question before it is queued.

Both sides show whether the connection works and when it was last seen. While the computer is off, a question waits for up to eight days: chat says that it is not connected, and the answer arrives later in the main chat. Everything else is as for any peer: questions only read, at most 30 a day, and anything above the chosen setting waits under **Questions from peers** on the computer until you approve it.

**Stop** on the computer ends the connection at once. So does **New secret**, **Switch off** or **Unpair** on the hosted Janus, or giving the remote agent another address. On the hosted Janus, **Switch off** on the remote agent only stops chat from asking.

Whoever controls the hosted Janus can ask your computer questions within what you ticked. Start with **Context and where to look** rather than **Full answers** if the hosted server is more exposed than your computer.

If the connection keeps dropping, look at the message under **May ask me too**. The hosted Janus holds each request for up to 20 seconds; if a proxy in front of it cuts requests off earlier, the computer asks more often by itself.

## Web search and web fetch

**Web search** lets Janus search the public web. An admin picks a **Provider** in Settings → AI & Models → Search, speech & images:

| Provider | Setting | Where the query goes |
|---|---|---|
| SearXNG (self-hosted) | **SearXNG base URL**; the instance must have JSON output enabled | Your own instance |
| Brave Search API | **Brave Search API key** | Brave |
| OpenAI, Gemini, Anthropic, OpenRouter | **Search model** (optional); reuses the API key stored for that provider under AI & Models → Models | That provider |

The last row uses the provider's own search tool: Janus sends the query to a model with search switched on and keeps the sources it cites (title, URL and the cited passage). Each search is a model call billed to that account, so pick a small model that supports web search; the field shows the default. If the provider has no API key stored yet, the card says so and Janus cannot search until you add one.

Only the query Janus writes leaves the machine, never your mail or chat. Results are treated as untrusted content. The `web_search` toolbox is on for automation runs unless you switch it Off.

**Web fetch** (`web_fetch`) reads one public web page by URL and needs no setup. It refuses private and local addresses. In chat it asks for approval; for unattended runs it is Off by default.

## Azure resources

The `azure.resources` toolbox lists Azure subscriptions, resource groups and resources. It is read-only and offered to admins only.

1. Set `JANUS_AZURE_ENABLED=true`.
2. Give the host an Azure identity: a service principal in `AZURE_CLIENT_ID`, `AZURE_TENANT_ID` and `AZURE_CLIENT_SECRET`, a managed identity, or an `az login` session.

Janus uses the standard Azure credential chain and stores nothing itself.

## Shell and coding agents

Both are meant for a local, personal install. An operator turns them on with environment settings; then only admins get them.

### Shell

The `shell` toolbox runs one command on the Janus host.

| Setting | Default | Meaning |
|---|---|---|
| `JANUS_SHELL_TOOL_ENABLED` | `false` | Offer the tool at all |
| `JANUS_SHELL_TOOL_WORKING_DIR` | home | Working directory |
| `JANUS_SHELL_TOOL_TIMEOUT_SECONDS` | `30` | Wall-clock limit |
| `JANUS_SHELL_TOOL_OUTPUT_MAX_BYTES` | `16000` | Output cap |
| `JANUS_SHELL_TOOL_ALLOW_SHELL_SYNTAX` | `false` | Run through `/bin/sh -c` (pipes, redirection) |

By default the command is split into arguments and run without a shell, with a scrubbed environment and no stdin.

### Coding agents

The `coding_agents` toolbox hands a focused task to a coding-agent CLI you already installed and logged in to: Claude Code (`claude`) or the OpenAI Codex CLI (`codex`). Only agents found on `PATH` are offered.

| Setting | Default | Meaning |
|---|---|---|
| `JANUS_CODING_AGENTS_ENABLED` | `false` | Offer the tool at all |
| `JANUS_CODING_AGENTS_WORKING_DIR` | home | Working directory |
| `JANUS_CODING_AGENTS_TIMEOUT_SECONDS` | `300` | Wall-clock limit |
| `JANUS_CODING_AGENTS_OUTPUT_MAX_BYTES` | `50000` | Output cap |
| `JANUS_CODING_AGENTS_ALLOW_EDITS` | `false` | Use each agent's edit mode instead of read-only |
| `JANUS_CODING_AGENTS_ENV_PASSTHROUGH` | `[]` | Extra environment variables to pass, such as an API key |
| `JANUS_CODING_AGENTS_COMMANDS` | `{}` | Adjust a preset's command; it needs exactly one `{prompt}` argument |

Both toolboxes ask for approval of the exact command or prompt in chat, and are Off for unattended runs until you switch them on.

## Image generation

Image generation stays off until an admin picks an **Image provider** and an **Image model** in Settings → AI & Models → Search, speech & images. The picker lists every provider from the Models tab, but only OpenAI, Gemini and OpenRouter can generate images; the others are greyed out. Each reuses the API key stored for the chat provider of the same name, so there is no second credential.

Every image is kept as an [artifact](knowledge.md#artifacts), also after its chat is deleted, and counts toward the [storage limit](configuration.md) until you delete it.

The `images` toolbox is chat-only. Automation runs get it only under **Allow everything**.

## Self-evolution loop

The self-evolution loop lets Janus work on its own code without a human approving each step:

1. It files a Linear issue for a gap it noticed.
2. It starts an implementation job in Claude Code through a Routine API trigger.
3. It merges the resulting pull request, then the release PR.
4. It runs a production self-check after the release, and opens a revert PR if the check fails.

It is opt-in and admin-only. It needs the GitHub integration and the Linear integration with a **Default Team**. Write the Routine's prompt so it carries out the fire payload Janus sends (for example "Implement the Linear issue described in the routine fire payload, following its rules"), and keep the payload's instruction to name the session and issue in the PR description: Janus merges only PRs that name a session it started. In Settings → Tools & Safety, the admin sets:

- **Claude Code Routine trigger id** and **Routine API token**;
- **GitHub repository** (empty uses the GitHub default);
- **Production base URL for self-checks**;
- the switch itself, off by default.

Gates enforced in code, whatever the prompt says:

- **Daily caps** over a rolling day: 5 issues, and 3 each of jobs, feature merges, release merges, self-checks and revert PRs.
- **Merge gates:** the PR is open, not a draft, from a branch of the same repository, mergeable, and every check passed. It must come from a job the loop started, a minor or patch Dependabot bump, or a revert the loop opened.
- **Scope fence:** a self-merged PR may not touch authentication, the tool policy, the prompt-injection guard, CI and release automation, migrations, or the loop's own code.
- **Audit trail:** every attempt, refusal and outcome is recorded and shown under **Recent actions**.

The `self_evolution` toolbox follows this switch rather than an Unattended switch.
