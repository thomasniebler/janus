# Automations

Everything Janus does outside chat is an **automation**: the morning briefing, the
afternoon digest, processing each new email, and everything you set up yourself.
An automation runs with nobody watching. It speaks as your character profile, sees your
memory index and skill library, and records what it did so you can check afterwards.

The **Automations** page (`/automations`) has three tabs: **Automations** to manage
them, **Runs** for what they did, and **Daily briefing** for the settings of the
briefing, the Secretary and vacation mode.

## Automations and runs

- An **automation** says what to do, with which tools, and when. Yours and the
  built-in ones are listed under **Your automations**.
- A **run** is one execution. A schedule tick, an event and **Run now** each
  create one run. API calls can start a one-off run without an automation.

Runs execute one at a time on a background worker. It is on by default; the
Automations page shows whether it is **running**, **enabled but not running**,
or **disabled by configuration** (`runtime_trigger_worker_enabled`, see
[Configuration](configuration.md)).

## Creating an automation

Click **New automation** and fill in:

| Field | What it means |
| --- | --- |
| **Name** | Shown on the card and on every run. |
| **Objective** | The prompt: what Janus should do on each run. |
| **Tools** | The toolboxes the run may use (*Tools this automation may use*). Only these are offered, plus *Core tools* (the time, and reading your skills), which every run has. |
| **Model** | Optional. *Default model* follows Settings → AI & Models. Pick a provider and model to use another one. If that model cannot be used, the run fails instead of falling back. |
| **Run limits** | Optional. Tool-calling rounds per run (default 8, up to 500) and seconds per run (default 180, up to 24 h). Each can be left at the default, set, or switched to **No limit**. A run that hits a limit fails and is retried. |
| **When** | When it runs (below). |

### When it runs

- **Manual**: runs only when you press **Run now**.
- **Recurring schedule**:
    - **Daily at a time**, optionally on selected weekdays, in a timezone you choose.
    - **Every N minutes**, from 5 minutes to 7 days.

    If Janus was down when runs were due, the automation runs once when it
    is back. A briefing missed for three days fires once. That run says in the
    run list how many scheduled runs were skipped.
- **Event**: one run per event. Pick a **Subsystem**, then one of its events.
  The editor lists the payload fields each run receives.

**Run now** works for every automation.

### Try it first

**Try it** runs one of your own automations once without changing anything.
Tools that only read work as usual: mail, calendar, tasks, the web. Every
other tool is not run. It records what it was called with instead, so nothing
is sent, created, changed or deleted, and Janus starts no conversation with
you. The run appears in the run list marked **Trial run**, and its result
lists each skipped call, for example
`Would have run: send_email {"subject": "Status", "to": ["boss@example.com"]}`.

A trial is as close to a real run as it can be, with three limits:

- Tools that both read and write, such as memory and topics, are recorded as
  a whole, so a trial does not read through them.
- The model decides again on every run. A real run can turn out differently.
- Built-in automations cannot be tried. They do work of their own before and
  after the model.

### Cost and limits

Every run shows what it used under its result: how many times it called the
model, how many tokens that took, and how many of its tool calls went to tools
that can send, create, change or delete something. A run without such a call
says **only read**. Tools that both read and write, such as memory and topics,
count as writing even when a call only read.

The **Cost and limits** card on the Automations page sums this up per
automation for the last 7, 30 or 90 days: runs, runs with writing tools,
tokens, and the estimated cost. Trial runs are not counted. Runs from before
this counting existed count as runs with no tokens.

A cost in dollars appears only when the person who runs your Janus has set the
prices of the models in use
([`llm_prices`](configuration.md#workers-chat-and-tools)). Without a price
Janus shows tokens and no cost, rather than a cost that is too low.
**Settings → Stats** shows the estimated cost per day and what one morning
briefing costs on average.

The same card sets two daily limits, in tokens, both off at first (`0`):

- **All automations** together: once the day's unattended work has used this
  many tokens, further runs of that day are skipped.
- **Each automation** on its own.

A skipped run appears in the run list with the reason, and Janus tells you
once per day under **Waiting for you**. The next day the automations run
again. Three things to know:

- The limit is checked before a run starts. The run that crosses the limit
  finishes, so a day can end somewhat above it.
- Runs you start yourself with **Run now** or **Try it** always run.
- A day is a UTC day. The limit counts for built-in automations too,
  including the morning briefing and the checks of vacation mode.

## Event catalog

| Event | Fires when | Payload fields |
| --- | --- | --- |
| `mail.received` | A new email was stored and no SPAM/IGNORE rule filtered it out. | `email_id`, `account`, `from`, `subject`, `received_at`, `priority_from_rule`, `body` |
| `whatsapp.direct_message_received` | Someone sent you a message in a one-to-one chat. | WhatsApp fields (below) |
| `whatsapp.group_message_received` | Someone sent a message in a group you are in. | WhatsApp fields |
| `whatsapp.group_mention` | Someone @-mentioned you, or replied to you, in a group. The message also fires *New group message*. | WhatsApp fields |
| `planner.task_created` | The planner sync saw a Google Tasks, Microsoft To Do or Jira task for the first time. | Task fields (below) |
| `planner.task_changed` | A synced task's title, status or due date changed. | Task fields + `changes` |
| `planner.calendar_event_created` | The planner sync saw a calendar event for the first time. | Calendar fields (below) |
| `planner.calendar_event_changed` | A synced event's title, start, end or location changed. | Calendar fields + `changes` |
| `webhook.received` | One of your webhook URLs received a correctly signed JSON request. | `webhook`, `webhook_id`, `event_header`, `received_at`, `body` |
| `telegram.message_received` | You sent a message to your Janus bot from your linked chat. | `message_id`, `bot`, `sender`, `received_at`, `body` |

- **WhatsApp fields:** `message_id`, `account`, `chat`, `chat_id`, `sender`,
  `sender_id`, `received_at`, `message_type`, `body`, `attachment`. `chat` and
  `sender` are names and can change; `chat_id` and `sender_id` are stable.
- **Task fields:** `task_id`, `account`, `provider`, `external_id`, `title`,
  `status`, `due_date`.
- **Calendar fields:** `calendar_event_id`, `account`, `provider`,
  `external_id`, `summary`, `start_time`, `end_time`, `location`.
- `body` holds the first 4,000 characters. `changes` lists what changed as
  `field: old -> new` lines.

What each subsystem counts:

- **WhatsApp:** only live messages from other people. Your own messages, the
  history replayed when you pair, Status updates, broadcasts, channels,
  reactions, edits and deletions never fire.
- **Planner:** what the 30-minute planner sync finds. The first sync
  of an account or of a newly ticked calendar is a baseline and fires nothing.
  The sync covers today and the next six weeks, so *New calendar event* fires
  when an event enters that window, for a repeating event about six weeks
  ahead. Removed items fire nothing.
- **Telegram:** only messages from the chat you linked, and only while
  [chatting with Janus in Telegram](integrations.md#chat-with-janus-in-telegram)
  is off. Everyone else is ignored.

An automation that still points at an event Janus no longer publishes is
flagged in the editor and never fires.

## Narrowing an event automation

Two optional settings keep an event automation quiet and cheap:

- **Only when**: conditions on the payload fields. All of them must hold.
  Each condition is *is one of*, *is not one of*, or *contains*
  (case-insensitive). Examples: `chat_id` *is one of* your family group,
  `from` *contains* `@work.example`, `webhook` *is one of* `github`. For
  WhatsApp chats and senders the editor suggests the chats Janus has seen.
- **Max runs per hour**: at most this many runs in any rolling hour. Empty
  means no limit. New automations on busy events start with a default:
  10 for *New group message* and *Mentioned in a group*, 30 for webhooks and
  Telegram.

An event that a condition rules out, or that is over the limit, starts no run
and costs no model call. The card counts the skipped events and shows when
the last one was.

Mail that no enabled `mail.received` automation accepts is read directly with
one model call instead, so it never waits for a run that will not come. Clear
bulk mail, such as newsletters, starts a run only of an automation whose own
condition names it.

## Built-in automations

Janus creates these automations for every user. You can edit their objective,
tools, model and schedule, or disable them. You cannot delete them or change
whether a schedule or an event starts them. Janus never overwrites your edits.

| Built-in | Key | Runs | Default | What it does |
| --- | --- | --- | --- | --- |
| **Morning briefing** | `builtin.briefing` | Daily at 06:30 | On | Writes today's briefing from your schedule, tasks, reminders, topics and mail. The Day page shows it. |
| **Afternoon digest** | `builtin.digest` | Daily at 16:00 | Follows your digest notification settings | Summarizes the `DIGEST` mail since the last digest, grouped by topic. With no new digest mail it finishes without a model call. |
| **Mail processing** | `builtin.mail` | On `mail.received` | On | Files each new email and records its reminders, topics and planner suggestions. A confirmation (payment received, booking confirmed) closes the reminder and suggestion it settles. |
| **Secretary** | `builtin.secretary` | Every 60 min, within your waking hours (default 08:00 to 21:00) | On | Looks ahead across calendar, planner, mail, WhatsApp, topics and memory. Does the safe parts itself, checks whether a matter is already settled, and asks what you should decide, with [buttons](chat.md#answer-with-a-button): collected once a day, urgent things at once. It does not bring up again what you skipped. Skips the hour without a model call when nothing changed. |
| **Knowledge extraction** | `builtin.knowledge` | Every 30 min | Off | Extracts people, organizations, projects and their relations from newly ingested text. |
| **Wiki synthesis** | `builtin.wiki` | Every 60 min | Off | Keeps wiki pages for active topics and frequent entities up to date, and suggests groups for the knowledge list. |
| **Memory review** | `builtin.memory_review` | Daily at 03:17 UTC | On | Checks the facts Janus remembered against the chats they came from, fixes or archives wrong ones, merges duplicates, picks the facts for the [memory index](knowledge.md#the-memory-index), and [suggests skills](knowledge.md#skill-suggestions). |
| **Vacation urgent check** | `builtin.vacation_watch` | During a vacation, about every 15 min when something new arrived | On | Sends you a WhatsApp alert for something that cannot wait. See [Vacation mode](planner.md#vacation-mode). |
| **Vacation digest** | `builtin.vacation_digest` | When a vacation ends | On | Writes one digest of everything held, grouped by topic. |

Notes:

- The briefing and the Secretary start in UTC. The first time you open the
  Day page or the Automations page, they switch once to your browser's timezone,
  as long as you have not edited them.
- During a [vacation](planner.md#vacation-mode) the briefing, the digest and the
  Secretary skip their scheduled runs. **Run now** still works.
- The digest's time and on/off state stay in sync with your digest
  notification settings.
- Set the Secretary's waking hours and WhatsApp alerts on **Automations → Daily briefing**. Switch knowledge extraction and wiki synthesis on from the
  Memory page (see [Knowledge](knowledge.md)).
- Knowledge extraction, wiki synthesis and the memory review share one
  monthly token budget. With a cloud utility model, the memory review sends
  the source chats of the facts it checks to that provider; switch
  it off on this page if you do not want that.
- `janus brief` and `janus digest` run the briefing and digest right away and
  print the result. The refresh button on the Day page's briefing card reruns the briefing.

!!! warning "One run per email"
    With Mail processing enabled, every new email that is not clear bulk mail
    is a full Janus run, including each message of a mailbox's first sync.
    With a paid model provider, that costs money. Disable Mail processing to
    have each mail read with a single model call instead. See [Inbox](inbox.md) for how mail is sorted.

## Running and history

Each automation has an enabled toggle, **Run now**, **Try it** (your own
automations only), **Edit**, **Runs** (its run history) and **Delete**. Switching an automation off, or deleting it,
cancels its queued and retry-waiting runs. A run already in progress finishes.

**Recent runs**, at the bottom of the page, lists every run. Filter it by
status, kind (manual, scheduled, event), automation (or *One-off runs*) and
time range, and page with **Newer** / **Older**.

A run card shows its status, times, attempt count, any scheduled retry, the
error, and a **Result** block: the model used, the tools authorized and
invoked, **Refused tool calls**, **Failed tool calls**, and Janus's answer.

| Status | Meaning |
| --- | --- |
| `queued` | Waiting for its time, the worker, or a retry window. |
| `running` | Claimed by the worker. |
| `waiting` | Paused until its background steps have finished. |
| `completed` | Finished. |
| `failed` | Failed and will be retried. |
| `exhausted` | Retries stopped. |
| `cancelled` | Withdrawn before it ran. |

**Steps and tool trace** on a run card opens it on the **Runs** tab.
That tab lists everything Janus ran without you: automation runs, one-off runs
and background steps, newest first, filterable by source and status. Open a run
to see each step with its tools, refusals, failures, suspected prompt injections
and answer, plus links to its automation, its parent run, and its background
steps.

A run that belongs to a chat links to it, in the list and on its own page: the
chat Janus scheduled a follow-up in, the chat the run opened, or the chat that
delegated it. A follow-up without such a link was scheduled outside a
chat, or before Janus recorded it.

### Read along while a run works

Open a running run to follow it live. Its **Transcript** grows as Janus works:
the short notes it writes between its steps, and each tool call, which opens to
show its arguments and answer. You do not need to reload the page. A background
step that a chat started has the link **Read along** in that chat.

The transcript stays after the run, also when the run failed. If Janus tried a
run again, the earlier attempt is folded above the last one. Credentials in the
arguments are replaced by `[redacted]`, long texts are shortened, and a run keeps
at most 300 lines per attempt. Only you can read it, and it leaves with the run's
details after `retention_run_days` ([Configuration](configuration.md)). Runs from
before Janus kept transcripts have none.

### Delete a run that has not started

**Delete** takes a queued run out of the queue at once; it will not run. A run
that waits for a retry can be deleted, too. Deleting one run of an automation
leaves the automation on: its next run comes as planned. To stop all of them,
switch the automation off. A run that is already in progress cannot be deleted.

Deleted runs leave the list. Choose the status **Cancelled** to see them.

## Retries

A failed run is tried again automatically, from the start, up to
`runtime_trigger_max_attempts` attempts (default 3). Janus waits between
attempts: about `runtime_trigger_retry_backoff_seconds` (default 30) after the
first failure and twice as long after each further one, at most 15 minutes.
The exact wait varies a little, so that runs which failed together do not all
come back at the same moment. `0` retries on the next worker poll.

Only failures that another attempt can fix are tried again: a timeout, a lost
connection, a rate limit, an error on the provider's side, and any error Janus
does not know. A failure that would repeat goes straight to `exhausted`: a
tool the run may not use, a malformed request, or a provider that rejects the
key or the request.

A run that ends `exhausted` says why under its error:

| It says | Meaning |
|---|---|
| **Gave up after 3 attempts.** | Every attempt failed; the error shown is the last one. |
| **Not tried again: another attempt would fail the same way.** | The failure would repeat. Fix the cause first. |
| **Skipped, not failed: nothing was attempted.** | A [daily limit](#cost-and-limits) was reached. |

**Try again** on such a run queues it once more with a fresh set of attempts.
It starts from the beginning, so tools that earlier attempts already ran can
run again; a mail that was sent before the failure is sent a second time.
A run whose automation is switched off or deleted cannot be tried again.

If Janus itself stops while a run is in progress, for example on a restart,
the run is not lost. It shows as running for up to five minutes and is then
taken up again as a further attempt. The same limit applies: a step that was
interrupted starts over.

## Start from a template

**Start from a template** on the Automations page lists ready-made
automations. Only templates whose services you have connected are shown: the
mail template needs a mailbox, the calendar ones a calendar.

| Template | Runs | What it does | Tools |
| --- | --- | --- | --- |
| Follow up on unanswered mail | weekdays at 08:00 | Finds important mail you still owe an answer and your own questions nobody answered, and opens one chat with what to do next | Core, Read mail, Memory, Start conversations |
| Prepare tomorrow's meetings | weekdays at 18:00 | Reads tomorrow's calendar, recent mail and memory, and writes a briefing per meeting as the run's result | Core, Calendar, Read mail, Memory |
| The week ahead | Mondays at 07:30 | Lists overdue tasks, tasks due this week, crowded days and one suggestion | Core, Read your tasks, Calendar |
| Warn me about calendar clashes | when a new calendar event appears, at most 10 times an hour | Opens a chat only when the new event overlaps another one | Core, Calendar, Start conversations |

**Use this template** does not start anything. It adds the automation to
**Suggested automations**, marked *From a template*, where you read the whole
objective, see every tool and approve, edit or reject it like an automation
Janus drafted (see below). A tool you switched off for automations has its
own **Allow** checkbox there, unticked. The times are in your browser's
timezone; change them with **Edit then approve**.

No template sends mail, changes the calendar or changes a task. The mail
template proposes answers in a chat; a reply leaves only when you press
**Send reply** on its card there.

While a template waits for your review or is approved, its row says so and
cannot be added a second time. After you rejected or deleted it, you can use
it again.

## Automations Janus proposes

When you describe a recurring job in chat ("remind me every Monday to review
open pull requests"), Janus can draft an automation with the
[Propose automations](tools.md#propose-automations) toolbox. Janus proposes,
you approve.

- A draft is saved **disabled**. It never runs, is never triggered by an
  event, and cannot be run manually until you approve it.
- It appears under **Suggested automations** on the Automations page. A count
  badge shows on **Automations** in the navigation and on the tab.
  It is also listed in the [action inbox](inbox.md).
- The card shows the name, the schedule or event, the full objective exactly
  as it will run, Janus's reason (*Janus says*) and every tool.
- A tool whose Unattended switch is Off gets its own **Allow** checkbox,
  unticked by default. Approving keeps a ticked tool and drops an unticked
  one.
- **Drafted after reading … content** marks a draft written after Janus read
  outside content (mail, web pages, WhatsApp and so on). A red warning shows
  when something read in that turn looked like a prompt injection. Read the
  objective carefully.

Your choices:

- **Approve** (with **Enable now**, on by default) makes it an ordinary
  automation.
- **Edit then approve** opens the automation editor. Saving is your approval, and
  you may add any tool there.
- **Reject** takes an optional reason that Janus sees. Janus does not suggest
  the same automation again for 30 days.
- **History** lists recent decisions.

To change an approved automation, Janus drafts a **replacement**. Its card
shows the changes against the approved one, which keeps running until you
approve the replacement. Janus never edits, enables, runs or deletes an active
automation itself.

### The approval fingerprint

Approving stores a fingerprint of the automation's content: objective, tools,
kind, schedule, timezone, event, model, and the event filter and rate
limit. The tools you approved count as allowed only while the content still
matches that fingerprint.

When **you** edit an approved automation, the fingerprint is renewed, so your
edits keep the approval. If anything else changed it, its runs fall back to
your Unattended switches, and the mismatch is logged.

### Proposal limits

| Limit | Value |
| --- | --- |
| Suggestions awaiting review | 5 |
| New suggestions | 3 per 24 hours, 1 per chat turn |
| Objective length | 4,000 characters |
| Shortest repeat interval | 60 minutes |
| Tools Janus may pick | Core, Run history, Read mail, Relabel mail, Calendar, Jira, Read your tasks, Dashboard, Memory, Topics |

Every other tool can only be added by you while reviewing. Drafting works in
chat only: no automation run or background step can propose one.

## One-time automations

With the [Schedule automations](tools.md#schedule-automations) toolbox, Janus can set up its
own one-time automation, a follow-up ("check again tomorrow") from chat or from an automation run.
It can also list and cancel its pending automations.

- A follow-up is due at most 365 days ahead, and you can have at most 25
  active automations at once.
- Each one is listed with the *By Janus* and *Runs once* badges. It runs once and needs no approval. You can **Cancel
  automation** or delete it, but not edit or rerun it.
- A follow-up gets only the tools your Unattended switches allow. It cannot
  delete memory facts or change dashboard widget prompts.

### The follow-up chain guard

A follow-up that an automation run schedules is bounded in code, whatever the
objective says:

- **Two levels deep at most.** A follow-up of a follow-up cannot schedule a
  third. A follow-up you schedule in chat starts a new chain.
- **Three follow-ups per run**, cancelled ones included.
- **Ten per day** from all your automation runs together. Chat follow-ups don't
  count.
- **At least 15 minutes ahead.**
- **One-time only.** A run can never create a recurring automation.
- A run may cancel only Janus's own follow-ups, never a run of an automation
  you saved.

A refused request is listed under **Failed tool calls**. To stop automation runs
from scheduling anything, switch *Schedule automations* Off for unattended runs.

## Background steps

With the [Background steps](tools.md#background-steps) toolbox, Janus can look something up
in the background, from chat or from a run, and use the result.

- A background step is **read-only**. It gets only read tools, and only ones the
  chat or run it belongs to had.
- It cannot start background steps of its own. You can have at most 4 active at
  once.
- An automation run can wait for its background steps: it pauses as `waiting` and
  continues automatically with their results. A run waits at most once, and
  the built-in automations never wait.
- A background step cut off by a restart is started again once; if that fails too, it is
  reported as failed.

Background steps appear on the Runs tab. Those started from a chat are also
listed in that chat under **Background steps**.

## Webhooks and Telegram

- **Webhooks:** create a webhook under **Webhooks** on the Automations page.
  Outside services send signed JSON to its URL, and each accepted request
  fires `webhook.received`. Filter on `webhook` to react to one sender only.
- **Telegram:** link your own bot on Settings → Connections → Messaging. A message you
  send it fires `telegram.message_received`, unless you chat with Janus there. An automation with
  [Telegram alerts](tools.md#telegram-alerts) can answer you there.

Setup and signing are in [Integrations](integrations.md).

## What unattended runs may do

Nobody can approve a tool call during a run. Instead, each toolbox has an
**Unattended: Allowed / Off** switch on Settings → Tools & Safety. The
toolboxes with the biggest effects (sending mail, GitHub, Linear and so on)
default to Off. A tool that is Off answers `BLOCKED` and is listed under
**Refused tool calls**. Tools you pick on an automation you wrote, or on an
approved proposal, are allowed for that automation even when they are Off.
Some tools are chat-only and never run unattended. See
[How permissions work](tools.md#how-permissions-work) for the full rules.
