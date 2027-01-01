# Getting Started with Janus

Janus is a privacy-first, local-first personal AI agent. It runs on your own machine or server, keeps its data in a local database, and can use a local model through Ollama, so nothing has to leave your computer. Cloud models and services are optional, and you choose them.

Janus watches your mail, calendar, tasks and messages, briefs you in the morning, answers in chat, and runs automations for you in the background. Every tool it may use sits behind a switch you control.

!!! tip "New to Janus?"
    Start with the [Quickstart](quickstart.md). It takes you from installation to your first admin account, a connected model and a monitored mailbox.

## What Janus does

| Area | What you get | Read more |
|---|---|---|
| Chat | One main chat in every page, with threads for longer work. Janus uses tools, shows each tool call as a chip, asks before risky actions, and can act on the page you are looking at. | [Chat](chat.md) |
| Inbox | Mail sorted into Important, Digest, Ignore and Spam by your rules and the model. The action inbox collects everything that waits for your decision. | [Inbox](inbox.md) |
| Automations | The morning briefing, the afternoon digest, mail processing and your own jobs, started by a schedule or an event. | [Automations](runtime-triggers.md) |
| Tools | Toolboxes for mail, planner, messaging, knowledge, the web and more. Each one has an **Unattended** switch and, where it matters, an **In chat** switch. | [Tools and permissions](tools.md) |
| Knowledge | Memory facts, topics, ingested documents, a knowledge graph and a wiki, all searchable from chat. | [Knowledge](knowledge.md) |
| Planner | Google Calendar and Tasks, Outlook calendars, Jira and the local Janus planner, with suggestions from your mail. | [Planner](planner.md) |
| History | An optional page: your topics as bars over time, with the decisions made in them. | [History](history.md) |
| Coaches | A coach keeps a plan with you, from a Google Sheet or a weekly number, and makes it easier when needed. | [Coaches](coaches.md) |
| Integrations | Google, Google Drive, Microsoft 365, WhatsApp, Telegram, GitHub, Linear, remote MCP servers, remote agents and webhooks. | [Integrations](integrations.md) |
| Desktop | A tray icon, a status-bar widget and the Todo Chat companion for Hyprland. | [Desktop](desktop.md) |

You choose one of five looks for the web app under **Settings → Appearance**: Classic, Terminal, Rusty Console, Owl or Plain. All five show the same pages; Owl adds its own home page.

## Ask Janus about Janus

Janus reads this documentation. Ask it in chat, for example "how do I connect my calendar?" or "why did my automation say BLOCKED?", and it answers from these pages and names the page it used. You can also read the docs in the app under **Documentation**.

## Where to go next

- **Install and set up:** [Quickstart](quickstart.md).
- **Tune settings, paths and the database:** [Configuration](configuration.md).
- **Run Janus long-term, update it, back it up:** [Operations](operations.md).
- **Run Janus in a container, at home or in a cloud:** [Docker](docker.md).
- **Understand how it is built:** the [architecture overview](architecture.md) and the [technical specification](tech-spec/index.md).
