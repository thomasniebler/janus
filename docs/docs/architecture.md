# Architecture

Janus is one program you run on your own machine or server. It holds your mail, calendar, notes and chats in a local database, and runs one personal agent for each user. You talk to it through the web app, the `janus` command line, or the iOS app. Everything else, from the morning briefing to processing new mail, happens in the background as **automations**.

```mermaid
flowchart LR
    subgraph Surfaces
        WEB[Web app]
        CLI[janus CLI]
        IOS[iOS app]
    end
    subgraph Janus["Janus process"]
        API[REST API and WebSockets]
        RT[Agent runtime]
        TR[Triggers and workers]
    end
    subgraph Storage["Data and services"]
        DB[(SQLite database)]
        LLM[LLM providers]
        CON[Connectors]
    end
    WEB --> API
    CLI --> API
    IOS --> API
    API --> RT
    API --> TR
    TR --> RT
    RT --> LLM
    RT --> DB
    TR --> CON
    API --> DB
    CON --> DB
```

## Surfaces

The **web app** is the main way to use Janus: chat, Day, Memory, Automations and Settings, in one of three looks (Owl, Terminal, Plain). The **CLI** starts and manages the server (`janus start`, `janus update`, `janus service install`) and has quick commands such as `janus brief`. The **iOS app** shows the inbox, chats (including approval requests), today's dashboard, runs and skills, and notifies you about new inbox items by polling your instance. All three talk to the same API. See [Frontend](tech-spec/frontend.md) and [Mobile iOS](tech-spec/mobile-ios.md).

## REST API and WebSockets

One FastAPI server answers every request. Each request is checked for a valid login, and every query is limited to the data of the user who asked, so users on a shared install never see each other's mail, chats or notes. Three WebSockets stream live data: `/ws/chat` for chat, `/ws/briefing` for the morning briefing, and `/ws/changes`, which tells your open tabs to refresh when something changed in the background. See [Backend and API](tech-spec/backend-api.md) and [Authentication and Security](tech-spec/auth-security.md).

## Agent runtime

Every piece of agent work, a chat message or a background run, goes through one runtime. It builds Janus's instructions from your [character profile](knowledge.md#character-profile), a short [memory index](knowledge.md#the-memory-index) and a one-line index of the skill library, picks the toolboxes the task needs, and checks each one against your [tool permissions](tools.md#how-permissions-work) before the model may use it. In chat, risky tools such as sending mail ask you first with an approval card. Text from outside (mail, web pages, messages) is marked as untrusted, and a suspected prompt injection blocks consequential tools for the rest of the turn. Janus keeps every chat but reads little of it: the newest part, notes on what is still open, and one line for each finished piece of work, which leaves after 30 days and stays searchable. See [Background Workers and Runtime](tech-spec/background-workers-runtime.md) [LLM and Agent Safety](tech-spec/llm-agent-safety.md) and [Memory](tech-spec/memory.md).

## Automations and workers

Background threads in the same process keep Janus up to date: one per mail account (IMAP IDLE or Outlook polling), one per WhatsApp account and Telegram bot, a planner sync every 30 minutes (every minute for tasks kept in a to-do service and for calendars that report a change), a knowledge indexer, a status probe and the auto-updater. The automation worker runs **automations**: scheduled ones such as the Morning briefing, event-driven ones such as Mail processing, and the ones Janus schedules or that you define yourself. Unattended runs use only the tools you allowed for them. See [Automations](runtime-triggers.md) for how to use them and the [Architecture Overview](tech-spec/architecture-overview.md) for the process model.

## Database

All state lives in one database: SQLite by default, PostgreSQL if you configure it. Passwords and API keys are encrypted with a key file next to the database; back up both together. Janus migrates the database itself when it starts or updates. See [Data Model and Migrations](tech-spec/data-model-migrations.md).

## LLM providers

Janus works with a local model through Ollama, or with OpenAI, OpenRouter, Gemini, Anthropic, GitHub Models or Azure OpenAI. You can use a different model for chat, for small background tasks, and for each automation. Anything but a local model sends the text it works on to that provider. See [Configuration](configuration.md) and [LLM and Agent Safety](tech-spec/llm-agent-safety.md#llm-providers).

## Connectors

Connectors bring outside data in and, where you allow it, act on it: IMAP and Outlook mail, Google and Microsoft calendars, Google Tasks, Microsoft To Do, Jira, WhatsApp, Telegram, GitHub, Linear, web search, remote MCP servers, remote agents and signed webhooks. Imported calendars are read-only, except Google Calendar events once you allow changes. Your tasks live in one place you choose: Janus, Google Tasks or Microsoft To Do. Jira issues are read-only. See [Integrations](integrations.md).

## Deployment

Janus runs as a single process per database: from a git checkout, as an installed Python tool, as a systemd user service, or in a [container](docker.md). It can update itself from GitHub releases. See [Operations](operations.md) and [Deployment and Operations](tech-spec/deployment-operations.md). The full technical index is the [Technical Specification](tech-spec.md).
