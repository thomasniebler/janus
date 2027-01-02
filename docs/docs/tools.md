# Tools and permissions

Janus acts through **toolboxes**. Each toolbox has a registry id (such as
`mail.send`) and holds one or more tools. Each toolbox section below is the
page its `docs_ref` points to, so a `BLOCKED` answer names the section that
explains it.

**Settings → Tools & Safety → Built-in Janus tools** files the toolboxes
under categories (Messaging, Planning, Knowledge & memory, Web, Automation,
Developer, Janus itself). Click a category's heading to collapse it. Inside a
category, one card stands for one service, and each toolbox of that service is
a line on it: the card *WhatsApp* has the lines *Read*, *Send* and *Alerts to
me*. Every line keeps its own switches, so you can allow reading and keep
sending off.

Each line shows what it does and how risky it is, by icon or colour and
always by word:

| Mark | Meaning |
| --- | --- |
| eye, **read** | Only looks at things. |
| pencil, **write** | Changes something or sends something out. |
| eye and pencil, **read / write** | Does both; one toolbox holds reading and writing tools. |
| **low / medium / high risk** (green, amber, red) | How much harm a wrong call can do. |

Every toolbox has a **confirmation level**:

- **never**: reads or harmless actions. Runs without asking.
- **recommended**: changes Janus's own records. Runs without asking.
- **required**: the biggest effects. Asks in chat and is Off for unattended
  runs by default.

## How permissions work

Two switches decide what a toolbox may do, one for chat and one for runs
nobody watches. Both are yours alone: other users' settings never apply to
you.

### Unattended switch

Automations, automations and background steps run with nobody watching, so they
cannot ask you. Each toolbox has an **Unattended: Allowed / Off** switch
instead.

- **Defaults:** toolboxes with confirmation level `required` start Off.
  Everything else starts Allowed. **Reset** returns a toolbox to its default.
- **BLOCKED answer:** a tool whose Unattended switch is Off is still offered
  to a saved automation that lists it. Calling it answers
  `BLOCKED: ... was not run because the user has switched it off for
  unattended runs`, changes nothing, and is listed under **Refused tool
  calls**.
- **No tool list:** a one-time automation or background step that names no tools
  is offered only the Allowed ones. One that names an Off tool fails before
  anything runs.
- Switching a writing toolbox to Allowed asks you to confirm first.
- **Outside services:** the toolboxes of Google, Microsoft, Jira, WhatsApp,
  Telegram, GitHub and Linear appear only once that service is connected. A
  connected Google account without permission for Drive or for calendar changes
  still shows them, marked as not connected.

`BLOCKED` also appears when the integration behind a tool is not connected,
and after something Janus read in the same turn looked like a prompt
injection. Then every tool with outside or lasting effects answers `BLOCKED`
for the rest of that reply or run.

### Recipient check

Sending mail, WhatsApp or Teams messages only reaches recipients you named
yourself: in your chat messages (a steer sent while Janus replies counts
too), or in the objective of an automation you
wrote or approved. Your own mail addresses always count; writing `@example.com`
trusts a whole domain. Addresses that only appear in mail, web pages or other
content Janus read do not count. In chat, a send to anyone else shows its
approval card, under *Always allow* and *Allow all* as well. An unattended run
has nobody to ask, so there it answers `BLOCKED: ... the user never named this
recipient`.

### In chat switch

Toolboxes with confirmation level `required` also have an **In chat** switch:

| Value | Effect |
| --- | --- |
| **Ask every time** (default for most) | Each call shows an approval card. |
| **Always allow** | Runs without a card. The call still shows as a chip. |
| **Off in chat** | Janus does not see the toolbox in chat at all. |

[Change your tasks](#change-your-tasks) and
[Read Google Drive](#read-google-drive) start on **Always allow**: the first
stays inside Janus and cannot delete tasks, the second only reads. Set them to
*Ask every time* to get the card back.

The **approval card** shows the tool, the reason, and the exact arguments
(secrets shown as `[redacted]`):

- **Approve** runs this one call.
- **Always allow** runs it and switches the toolbox to *Always allow*.
- **Deny** does not run it. Janus is told `BLOCKED` and carries on.
- Without an answer nothing runs, and the card stays open until you decide,
  also when you close the chat or Janus restarts. After 15 minutes
  (`chat_tool_approval_timeout_seconds`) Janus finishes its reply without the
  result. When you approve later, the call runs then, and Janus goes on in that
  chat. Every open card is listed under
  [Waiting for you](chat.md#waiting-for-you). With [notifications](mobile.md)
  on, Janus tells your phone that a card is waiting.

A card always shows the whole call. A call too long to show in full is
refused without a card.

The iOS app shows the same approval cards. A client that cannot show them
gets `BLOCKED` for these toolboxes. Other toolboxes have no In chat switch and
run without asking.

### Category settings

Each category on the page opens with a **general settings** card for its
*reading* tools and its *writing and sending* tools. Each of the two has an
**In chat** and an **Unattended** value, or **Inherit**.

- A category value applies to every tool of that category and kind that has no
  setting of its own. Example: set *Messaging → Writing and sending →
  Unattended: Off*, and no unattended run sends mail or WhatsApp messages,
  except from a tool you switched to Allowed yourself.
- **Which setting wins:** the tool's own setting, then its category's, then the
  mode below, then the tool's default. **Reset** on a line goes back to the
  category's value (or the default when the category says Inherit).
- A line that takes its value from its category says so.
- Allowing the writing tools of a category unattended asks you to confirm
  first, like allowing one writing tool.
- **In chat** only reaches tools that ask before every call. *Off in chat*
  hides them from chat; *Always allow* lets them run without a card.
- Locked toolboxes stay locked and *Self-evolution* keeps its own switch,
  whatever a category says.

### Modes: per_tool and allow_all

Above the list sit two modes, one per switch. Both default to `per_tool`,
which follows each toolbox's own switch. Settings asks you to confirm before
`allow_all`.

- **Unattended: Allow everything** confirms every toolbox for unattended runs
  that you have not switched Off, on the toolbox or on its category. It also
  unlocks *Image generation*, *Remote MCP tools* and *Remote agents* for those
  runs. It is the weakest setting: an Off you set stays Off.
- **In chat: Allow all** runs every toolbox in chat without an approval card.
  Toolboxes or categories set to *Ask every time* or *Off in chat* keep that
  setting.

### Locked for unattended runs

These toolboxes are chat-only. Their Unattended switch is locked, and no
automation can use them:

- *Propose automations* (`triggers.propose`)
- *Page actions* (`ui_actions`)
- *UI blocks* (`ui_blocks`)
- *Page introspection* (`ui_introspection`)
- *Propose character changes* (`character.propose`)
- *Image generation* (`images`), *Remote MCP tools* and *Remote agents*,
  unless Unattended is set to **Allow everything**

### Tools picked on an automation

A saved automation gets the toolboxes selected on it, plus *Core tools*, which
every run has.

- On an **automation you wrote**, selecting a toolbox allows it for that
  automation even when its Unattended switch is Off.
- An **automation Janus proposed** gets the same only after you approve it,
  and only while its approval fingerprint still matches. See
  [Automations Janus proposes](runtime-triggers.md#automations-janus-proposes).
- **Built-in automations** do not get this. They follow your switches.

### Read-only in the background

A [background step](#background-steps) gets only read-only toolboxes, and only
ones the chat or run it belongs to had. *Allow everything* does not change this. Locked toolboxes, *Shell*,
*Coding agents* and remote tools never reach one.

### Follow-up chain guard

The *Schedule automations* toolbox is Allowed by default because it guards itself. A
follow-up scheduled by an automation run is at most two levels deep, at most three
per run, at most ten per day per user, at least 15 minutes ahead, and one-time
only. See [The follow-up chain guard](runtime-triggers.md#the-follow-up-chain-guard).

### Self-evolution has its own switch

*Self-evolution tools* ignore the Unattended switch and *Allow everything*.
They run unattended exactly when the self-evolution loop is switched on, and
never when it is off, not even on an automation that lists them.

## How Janus picks tools

Janus does not offer the model every allowed toolbox.

**In chat** every message gets the same small set: memory, knowledge search,
the one search over everything,
your tasks and reading mail, besides *Core tools*, *Janus documentation*,
*Threads* and *UI blocks*. Janus loads any other toolbox itself with
`request_tools` the moment it needs it, and goes on in the same reply. What it
loaded stays for the conversation. No extra model call delays the reply, and
the fixed set lets the provider cache the prompt.

**One-off runs and background steps** get their tools from a quick call to the
utility model (Settings → AI & Models), which picks the toolboxes the request
needs.

- **It only narrows.** What is offered is limited to what your switches, an
  automation's tool list or a background step's grant already allow. Approval cards
  still appear.
- **It fails safe.** Without a usable utility model, or after a timeout
  (`tool_selection_timeout_seconds`, default 10), Janus offers everything it
  is allowed to use.
- Saved automations, built-ins included, always get exactly their own tool list.
- In chat, *Tools picked for this message*, behind the chat's **ⓘ** button, shows what was offered and why. If a tool
  is missing, ask for it ("use the calendar").
- An administrator can have the utility model pick for chat too
  (`tool_selection_mode = "selector"`), or turn narrowing off altogether with
  `tool_selection_enabled = false`.

## Toolbox reference

Unless noted, a toolbox is offered in chat and to unattended runs. "Unattended
Off" means its Unattended switch starts Off.

## Core tools

`core` · never. `get_current_datetime`, and `read_skill`, which loads one
skill's full instructions: the system prompt lists each skill in one line, and
Janus checks that list before it starts a task. Every chat, automation and
background step has the core tools. They only read, and they have no switch. Only
[another Janus](integrations.md) that asks yours gets them just when you pick
them for it.

## System introspection tools

`events` · never. `list_recent_events` reads the event log. In chat an admin
sees the whole log; everywhere else Janus reads only your own entries.

## Run history

`trigger-history` · never. `list_my_trigger_history` reads the outcomes of
your own automation runs, so a run can check what earlier runs found.

## Read mail

`mail` · never. Search and read all mail in your own accounts, and list
the mailboxes Janus can send from (`list_mail_accounts`). Needs a
connected mail account. Mail text is untrusted content.

`search_emails` looks at the mail Janus stored and asks every switched-on
mailbox itself, so it also finds mail that was never synced. In stored mail a
word is found in its other forms too ("Rechnung" finds "Rechnungen"), and a
mail counts when it has most of the words you asked for: see
[Searching all your mail](inbox.md#searching-all-your-mail). A hit that is not
stored opens with `read_mailbox_email`, straight from the mailbox. Questions
from a [peer](integrations.md#letting-another-janus-ask-this-one) without
**Full answers** see only stored mail.

`list_waiting_mail` lists what waits for an answer in both directions: mail
of the last two weeks that needs your reply, and mail you sent with a question
that nobody answered for two days or more, as the
[Day page](inbox.md) shows them.

## Relabel mail

`mail.label` · recommended. Change a message's label (IMPORTANT, DIGEST,
IGNORE, SPAM). Needs a connected mail account. After something read in the
same turn looked like a prompt injection, Janus may still raise a label but
never lower one to IGNORE or SPAM, so an injected mail cannot hide itself.

## Send mail

`mail.send` · required, Unattended Off. `send_email` sends mail from one of
your active accounts: a password mailbox through its own SMTP server, a Gmail
one through Gmail's (both STARTTLS on port 587, certificate verified), and an
Outlook one through Microsoft Graph, which needs the
[`Mail.Send` permission](integrations.md#connect-microsoft-per-user).

A reply (`reply_to_email_id`) stays in the original conversation and goes out
from the mailbox the original arrived on. It adds no recipients: only the ones
in the call, which you see on the approval card, get the mail. Needs a
connected mail account. Recipients pass the
[recipient check](#recipient-check).

`save_email_draft` puts a mail into the **Drafts** folder of the mailbox
instead of sending it, so you can finish and send it in your own mail program.
A draft of an answer belongs to the original conversation. It needs the same
approval as sending. It works for password (IMAP) and Gmail mailboxes; an
Outlook mailbox cannot take drafts, because Janus has no permission to change
it (`Mail.ReadWrite`). The Drafts folder is the one the server marks as such,
or one with a usual name (`Drafts`, `Entwürfe`).

## Mail processing

`mail.processing` · recommended. Sets an email's priority and records its
reminders, topics and planner suggestions. Used by the Mail processing
built-in; not offered in chat. A mail that looks like a prompt injection is
never set to IGNORE or SPAM.

## Read WhatsApp

`whatsapp` · never. List your accounts, list and search chats, and read
messages Janus stored. Each message and each chat's latest message says whether
you or someone else wrote it. Read-only; nothing reaches WhatsApp. Needs an
enabled WhatsApp account. Message text is untrusted content.

## Send WhatsApp

`whatsapp.send` · required, Unattended Off. `send_whatsapp_message` sends
plain text (up to 4,096 characters) as you, into a stored chat or to a phone
number. Needs a live WhatsApp connection.

## Notify me on WhatsApp

`whatsapp.notify_me` · recommended. Sends one short alert to **your own**
number: at most one per run and three a day, 600 characters, no links.
Unattended runs only. Needs a connected WhatsApp account and *WhatsApp alerts*
with your number on Automations → Daily briefing. During a
[vacation](planner.md#vacation-mode) only really urgent alerts are sent; the
rest waits for the digest. In your [quiet hours](mobile.md#quiet-hours), and
past the day's limit, an alert is not sent and waits under **Waiting for you**.

## Telegram alerts

`telegram.notify` · recommended. `notify_me_on_telegram` sends one short
message to the Telegram chat you linked: 600 characters, no links, at most 20
a day. Unattended runs only. Needs a linked bot (see
[Integrations](integrations.md)). During a [vacation](planner.md#vacation-mode)
alerts wait for the digest. In your
[quiet hours](mobile.md#quiet-hours), and past the day's limit, an alert waits
under **Waiting for you** and arrives afterwards with the others in one message.
To chat with Janus there, see
[Chat with Janus in Telegram](integrations.md#chat-with-janus-in-telegram).

## Calendar tools

`calendar` · never. Read events from your connected calendars and reminders
Janus created. Needs a connected calendar. While Janus may not change your
Google Calendar, it tells you here how to allow it.

## Change Google Calendar

`calendar.write` · required, Unattended Off. `create_calendar_event`,
`update_calendar_event` and `delete_calendar_event` work on the Google calendars
you may edit; a new event goes into the one you name, else where
[new events go](planner.md#where-new-events-go), else into your main one. The
approval card names the calendar. Janus
cannot invite guests, does not notify the guests an event already has, and does
not create repeating events; of an existing series it changes one occurrence.
Needs [calendar changes](integrations.md#calendar-changes) to be allowed.

## Microsoft Outlook mail

`microsoft.mail` · never. List, search and read your Outlook mailbox through
Microsoft Graph. Administrators only; needs the Microsoft sign-in
(`janus microsoft login`).

## Microsoft Outlook calendar

`microsoft.calendar` · never. List your Outlook calendar events.
Administrators only; needs the Microsoft sign-in.

## Microsoft Teams chats

`microsoft.teams` · never. List your Teams chats and read their messages.
Administrators only; needs the Microsoft sign-in.

## Send Microsoft Outlook mail

`microsoft.mail.send` · required, Unattended Off. Send plain-text mail from
your Outlook mailbox. Administrators only; needs the Microsoft sign-in.

## Send Microsoft Teams messages

`microsoft.teams.send` · required, Unattended Off. Post a plain-text message
into one of your Teams chats as you. Administrators only; needs the Microsoft
sign-in.

## Azure resources

`azure.resources` · never. List subscriptions, resource groups and resources
the machine's Azure identity can see. Read-only. Administrators only; needs
`JANUS_AZURE_ENABLED=true`.

## Jira task tools

`jira` · never. Read tasks from your Jira integration, and Google Tasks that
Janus can only read so far. Needs a connected account.

## Read your tasks

`planner.local` · never. Read your tasks, wherever
[they live](planner.md#where-your-tasks-live). Always available.

## Change your tasks

`planner.local.write` · required, In chat Always allow, Unattended Off. Create,
update, complete, move and reorder your tasks. A change also reaches Google
Tasks or Microsoft To Do if your tasks live there. In chat this runs
without an approval card unless you set *Ask every time*.

## Reminders

`reminders` · recommended. `list_reminders` reads the open reminders Janus took
from your mail (bills, deadlines, appointments); `complete_reminder` closes one
that is settled, for example once a payment confirmation has arrived. Another
mail about the same date does not reopen it.

## Planner suggestions

Three toolboxes:

- `planner.suggestions` · never. List pending suggestions and find
  duplicates.
- `planner.suggestions.review` · recommended. Dismiss suggestions in bulk,
  dismiss duplicates, restore dismissed ones. Never changes the planner.
- `planner.suggest` · recommended. Propose a planner item no single email
  caused (the Secretary uses it). Not offered in chat.

## Read coaches

`coaches` · never. `list_coaches` reads your [coaches](coaches.md): goal, this
week and the next one, the weekly verdicts and what was shortened. Janus cannot
change a coach from chat. Pulse, sleep and distances from a
[watch](coaches.md#with-a-polar-watch) are left out. Plan text is untrusted content.

## Start coaches

`coaches.start` · required, chat only. `start_coach` starts a
[coach](coaches.md#start-a-coach) on a Google Sheet or with a number of times a
week. One approval starts it; from then on it follows its fixed rules and writes
into its sheet without asking.

## Dashboard tools

`dashboard` · recommended. Read the briefing and dashboard widgets, change
widgets and widget prompts. Needs a connected calendar or task tracker. One-off
runs never get the widget-prompt tools.

## GitHub tools

`github` · required, Unattended Off. List and merge pull requests with the
instance's GitHub token, which an administrator sets up.

## GitHub issues

`github.issues` · required, Unattended Off. `create_github_issue` files a new
issue with a title and a Markdown text, for example a bug you describe in chat.
The approval card shows the full text and the repository; without a named one it
is the default repository. An open issue with the same title is not filed again;
you get its link instead. *Always allow* here covers issues only, not merging
pull requests. The [GitHub token](integrations.md#github) needs
**Issues: Read and write**. Anyone can read the issues of a public repository.

## Linear tools

`linear` · required, Unattended Off. List teams and issues; create, update,
comment on and assign issues with the instance's Linear API key, which an
administrator sets up.

## Web search

`web_search` · never. Sends only the short query Janus writes to the
configured search provider (SearXNG, Brave, or the search tool of OpenAI, Gemini,
Anthropic or OpenRouter). Results are untrusted content. Needs a search provider
set up by an administrator under **Settings → AI & Models → Search, speech & images**.
After a suspected prompt injection it answers `BLOCKED` for the rest of the
reply or run, because a query could carry data out.

## Web page reader

`web_fetch` · required, Unattended Off. `web_fetch` opens one public `http(s)`
page and returns its readable text (up to 20,000 characters). Private and
local addresses are refused. The approval card shows the exact URL, because
the URL itself reaches that site.

## Memory tools

`memory` · recommended. List, search, add, update, group and delete the facts
Janus remembers about you. One-off runs never get `delete_fact`. Each fact
comes back with its review state (`verification`, `evidence_quote`,
`in_memory_index`). A fact Janus adds or edits becomes Janus's own (`agent`), takes the
conversation as its source, and stays unverified until the
[memory review](knowledge.md#memory-review) checks it against that conversation.

## Topic tools

`topics` · recommended. List, search, create and update topics, and put
threads, tasks, automations and artifacts under [the topic they are about](knowledge.md#the-topic-page). Keep or delete
[notes](knowledge.md#notes-on-a-topic) on a topic.

## Artifacts

`artifacts` · never. `save_artifact` keeps a text, a table or a chart Janus
made for you as an [artifact](knowledge.md#artifacts), or adds a new version to
one; `list_artifacts` and `read_artifact` find it again. Images and Google files
Janus creates are kept without it. Nothing in this toolbox deletes anything.

## Knowledge search

`knowledge` · never. Search everything Janus ingested, and look up extracted
people, organizations and projects with their relations.

## Search everything

`find` · never. One search over what Janus has stored: mail, finished chats and
threads, tasks, topics, WhatsApp, memory and knowledge. Janus starts here when
it does not know where something is, and gets the best hit of every source
first. The tool adds no access of its own: a source is only asked when its own
toolbox is available in that run, and the answer names every source that was
not asked or failed. Mail that Janus has not stored is found with
[Read mail](#read-mail).

## Read Google Drive

`drive` · required, starts on *Always allow* in chat, Unattended Off.
`search_drive` finds files by name and content, `read_drive_file` reads one as
text: Google Docs, Sheets and Slides, PDFs and text files, up to 40,000
characters. `check_plan_sheet` says whether a sheet holds a plan a
[coach](coaches.md#what-a-sheet-needs) can follow. Nothing in this toolbox
writes. Needs [Google Drive](integrations.md#google-drive) to be allowed; until
then Janus tells you in chat how to allow it. File content is untrusted.

## Change Google Docs and Sheets

`drive.write` · required, Unattended Off. `create_google_doc` and
`create_google_sheet` put a new file into your Drive. `change_google_doc` adds
text at the end or replaces one passage; `change_google_sheet` writes cells or
adds rows. Each change shows its approval card with the file's name, and is
refused when the file has another name. Janus never overwrites a cell with a
formula, writes no formulas, and cannot delete, move or share a file. The version
history in Google keeps the earlier text. Needs
[Google Drive](integrations.md#google-drive) to be allowed.

## Read the wiki

`wiki` · never. List and read your wiki pages.

## Propose wiki edits

`wiki.propose` · required, Unattended Off. Propose a new text for a wiki page.
Nothing changes until you accept it.

## Schedule automations

`triggers` · recommended. Schedule, list, inspect and cancel one-time
automations, such as "check again tomorrow". Bounded by the
[follow-up chain guard](runtime-triggers.md#the-follow-up-chain-guard).

## Threads

`threads` · recommended. `start_thread` lets Janus start a
[thread](chat.md#main-chat-and-threads) for anything that needs more than one
step, at most four per message, with its approach and its
[steps](chat.md#steps-of-a-thread); `read_thread` reads what was said in one, and `send_to_thread` passes
on what you just wrote, word for word. `search_history` finds finished work
by its words in any of their forms, also what has [left the main chat](chat.md#what-janus-remembers-of-the-main-chat),
and `open_history` reads the original of one. These five work in your main chat only,
so a thread cannot start threads. In a thread, `update_steps` ticks its steps
off or rewrites them, and `finish_thread` marks it as done after the reply, once
no step is open. `link_todo` links a thread to one of your
[tasks](chat.md#threads-and-tasks). What a thread does asks for the same
approvals as any chat. Chat only (locked).

## Start conversations

`conversations.start` · recommended. Lets an automation run open a
[thread](chat.md#chats-janus-starts) with you, which shows in the main
chat. At most one per run and five a day, no
outside links. The Secretary's messages are collected and arrive once a
day, each as its own thread (at most ten notes), unless they are urgent; urgent ones also go to your
linked Telegram chat. Each one comes with up to five answers as buttons, and
always **Skip** (see [Answer with a button](chat.md#answer-with-a-button)).
Unattended runs only; background steps never get it.

## Propose automations

`triggers.propose` · recommended. Draft automations that stay disabled
until you approve them on the Automations page. Chat only (locked). See
[Automations Janus proposes](runtime-triggers.md#automations-janus-proposes).

## Character state

`character` · never. `get_character_state` reads Janus's adaptive character
state: tone, verbosity, proactivity, focus, their bounds, recent changes and
open proposals.

## Propose character changes

`character.propose` · recommended. Propose a change to the character state
within the bounds you set. Nothing changes until you approve it on Settings →
Character. Chat only (locked).

## Read mail rules

`rules` · never. List mail classification rules. Needs a connected mail
account.

## Manage mail rules

`rules.write` · required, Unattended Off. Create, update and delete rules.
Needs a connected mail account.

## Background steps

`delegation` · recommended. `delegate_task`, `get_delegated_task` and
`list_delegated_tasks` look something up in the background,
read-only. In an automation run, `wait_for_delegated_tasks` pauses the run until its
background steps finish. See [Background steps](runtime-triggers.md#background-steps).
The result is untrusted content. After a suspected prompt injection,
`delegate_task` answers `BLOCKED`; if a step itself read something that
looked like one, reading its result has the same effect.

## Skill library tools

`skills` · required, Unattended Off. Create, update, search and import skills
in the shared skill library. Administrators only, because skills steer every
user's Janus.

## Janus documentation

`docs` · never. `list_docs`, `read_doc` and `search_docs` read this
documentation, so Janus can answer "how do I…" or "why was my tool call
BLOCKED" from the docs. Always available. Dated review reports are not
offered.

## Page actions

`ui_actions` · never. Navigate, set a filter, open, highlight or scroll to an
item, or prefill a form on the page you have open. Only items on your screen;
forms are never submitted. Chat only (locked), in the web UI. Timeout:
`chat_ui_action_timeout_seconds` (10 s).

## Page introspection

`ui_introspection` · never. `get_ui_snapshot` and `get_element_styles` read
an outline of your open page and one element's styles. Never sees form
values, passwords or the chat panel. Chat only (locked), in the web UI.

## UI blocks

`ui_blocks` · never. `render_ui` adds a card, table, chart, checklist, facts
list, buttons, a question with its likely answers, an image, or one of your
mails with a draft of the reply. Display only: a button just sends a chat
message, **Skip** sends nothing, and a drafted reply leaves only when you press
**Send reply**. Chat only (locked), in the web UI.

## Image generation

`images` · recommended. `generate_image` sends a prompt to the image provider
an administrator chose and shows the picture in chat. Each image is a paid
request. Images are stored per user (200 MB by default) and kept as
[artifacts](knowledge.md#artifacts) until you delete them there; a changed image
is a new version. Chat only (locked) unless Unattended is set to **Allow
everything**. Needs an image provider set up by an administrator.

## Self-evolution tools

`self_evolution` · required. File improvement issues, start implementation
jobs, merge gated pull requests and releases, and schedule production
self-checks. Administrators only; needs GitHub and Linear and the
self-evolution loop switched on (Settings → Tools & Safety). Its
Unattended switch follows that setting.

## Shell

`shell` · required, Unattended Off. `run_shell_command` runs one command on
the Janus host: no shell syntax by default, a timeout, an output cap, and a
minimal environment. Administrators only; off until the operator sets
`shell_tool_enabled = true`.

## Coding agents

`coding_agents` · required, Unattended Off. `ask_coding_agent` asks a local
coding-agent CLI (Claude Code or Codex) one question, read-only unless the
operator allows edits. Administrators only; off until the operator sets
`coding_agents_enabled = true` and a CLI is installed.

## Remote MCP tools

`mcp.<server>.<tool>`. Tools from the MCP servers you added on Settings →
Tools & Safety. A tool the server marks read-only (`readOnlyHint`) is
`never`; every other one is `required` and asks before each call. Output and
descriptions are untrusted content. Chat only (locked) unless Unattended is
set to **Allow everything**. See [Integrations](integrations.md).

## Remote agents

`a2a.<id>` · required. `ask_agent_<id>` sends one prompt to an Agent2Agent
(A2A) agent you added and switched on. The agent sees only that prompt. Its
answer is untrusted content. Chat only (locked) unless Unattended is set to
**Allow everything**. Another Janus instance can be added with a pairing secret
instead of a token; when its owner has to approve an answer, Janus checks back
in the background and posts the answer in the main chat. A paired Janus that
cannot be reached connects by itself and then appears here too; while it is away,
questions wait. See [Integrations](integrations.md#letting-another-janus-ask-this-one).

## Janus as an MCP server

The other direction: another assistant that speaks the Model Context Protocol can
read from your Janus. The tools change nothing.

| Tool | What it answers |
| --- | --- |
| `list_tasks` | Your open tasks, most pressing first, with status and due day. `include_done` adds finished ones; `limit` up to 200. |
| `search_memory` | What Janus remembers about you that matches `query`; without one, the most recent facts. `limit` up to 100. |
| `search` | Titles and short excerpts from your stored mail, tasks and topics for `query`, as the search field of the web app finds them. `limit` up to 40. |

To connect a client:

1. Under Settings → Security → Device access, create a token with **Read as an
   MCP client**. Copy it; it is shown once.
2. In the client, add a server with the address `https://<your Janus>/api/mcp`
   (Streamable HTTP) and the token as bearer token
   (`Authorization: Bearer jdt_...`).

Whoever holds the token can read these three things and nothing else, at most
120 calls a minute. Revoke it on the same card; changing your password revokes
every token. What the tools return is your data and goes to the client and its
model, so give the token only to an assistant you would show your mail to.
Protocol details: [Backend API](tech-spec/backend-api.md#janus-as-an-mcp-server).

