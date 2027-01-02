# Planner

The planner brings your calendars and task lists into Janus and adds a planner
of Janus's own. Janus reads all of it for the briefing, the Secretary, and chat,
and proposes new tasks and events for you to approve.

## Sources

| Source | What Janus reads | How you connect it |
| --- | --- | --- |
| **Google Calendar** | Events of the calendars you pick | **Settings → Connections → Calendar & tasks** → connect Google |
| **Google Tasks** | Your tasks | Same Google connection |
| **Microsoft To Do** | Your tasks | **Settings → Connections → Calendar & tasks** → [Where your tasks live](#where-your-tasks-live) |
| **Outlook Calendar** | Events of the calendars you pick, through Microsoft Graph | **Settings → Connections → Calendar & tasks** → connect Microsoft |
| **Jira** | Open issues assigned to you, as tasks | `janus planner add` (below) |
| **Janus planner** | Your own tasks and events | Built in; nothing to connect |

Janus can write to your Google Calendar once you
[allow it](integrations.md#calendar-changes): add events [to the calendar you
pick](#where-new-events-go), and change or delete them when you ask in chat. Tasks can be
changed in the place [you choose for them](#where-your-tasks-live). Outlook
calendars and Jira are never written to. The Janus planner can be edited by you
and by Janus.

The Google and Microsoft buttons work only after an administrator configured
the provider's OAuth client. See [Integrations](integrations.md).

### Jira

Add a Jira source from the command line:

```bash
janus login <username>
janus planner add "Work Jira" jira --api-url https://example.atlassian.net
```

The command prompts for the token. Enter `email:api_token` for Jira Cloud, or
a personal access token on its own. `janus planner list` shows your sources.

`PROVIDER` is one of `jira`, `google_calendar`, `google_tasks` or
`microsoft_calendar`; connect Google and Outlook in Settings rather than with
this command. Any other provider is refused before the token prompt.

## Where your tasks live

All your tasks live in one place. Under **Settings → Connections → Calendar &
tasks → Where your tasks live** you pick it: only **Janus**, **Google Tasks** or
**Microsoft To Do**. The card appears when there is a choice.

- **Google Tasks** needs permission to change tasks. **Allow changes** opens
  Google's page; leave the box for tasks ticked. A connection made before Janus
  asked for this permission needs it once.
- **Microsoft To Do** is asked for the same way. An administrator may have to
  add the [permission](integrations.md#microsoft-to-do) first.
- Until you choose, new tasks stay in Janus, and Google Tasks can be read but
  not ticked off.

From then on every task you or Janus add goes there, and both sides show the
same. A change you make in Janus is sent right away. A change made at the
service arrives with the next [sync](#sync). When both sides changed the same
field, the one made in Janus stays. If the service cannot be reached, the card
and the Day page say so, and Janus sends the change with a later sync.

Every task names its place and its list, with a link to it where the service
offers one. Some things stay in Janus because the services have no room for
them: the time of a due date, the urgency, the order, and subtasks (below the
first level for Google Tasks, all of them for Microsoft To Do). The list of
flagged mails in Microsoft To Do is left out.

### Move your tasks

When you pick another place while you have open tasks elsewhere, Janus asks:

- **Move** takes the open tasks along. Tasks with the same title, date and notes
  become one. If you tick the box, Janus then deletes the originals at the old
  service, each only once its copy is saved. Google tasks that were assigned in
  a document or a chat are never deleted.
- **Switch without moving** leaves them where they are. Janus no longer shows
  them. **Move here** on the card takes them along later, as long as Janus knows
  them.

Finished tasks stay where they are. Disconnecting a service keeps its tasks in
Janus.

## Sync

Janus syncs every active source every 30 minutes. Each sync fetches your open
tasks and the calendar events of today and the next six weeks.

In between, Janus asks your Google and Outlook calendars once a minute whether
anything changed, and syncs a calendar right away when it did. A new or moved
event is in Janus within about a minute. An event deleted in Outlook disappears
with the next full sync, because Outlook does not report deletions this way;
Google does. Jira is read on the 30-minute sync only.

If your tasks live in Google Tasks or Microsoft To Do, Janus fetches them every
minute, and also when you open a page that shows them (at most every
2 minutes). **Where your tasks live** and the Day page say when that last
happened and what went wrong. **Sync now** fetches everything at once. While
your tasks live in Janus, those of a connected service are not synced.

Google Tasks that were assigned to you in a document or a chat are included. You
can tick them off in Janus, but Janus does not delete them, because Google would
delete them in the document or chat too.

Janus mirrors the source: an event you cancel there, and a task you complete,
delete or hand over there, disappears from Janus with the next sync. Past
events stay. When a source cannot be reached, nothing is removed, the
error shows on the source, and the other sources sync as usual. If a Google
API is switched off in the Google Cloud project, the message names it and
**Enable at Google** opens the page to switch it on.

Changes found by a sync emit the `planner.task_created`,
`planner.task_changed`, `planner.calendar_event_created`, and
`planner.calendar_event_changed` events, which an event automation can act on.
The first sync of a new source or a newly ticked calendar only records a
baseline and emits nothing. See
[Automations](runtime-triggers.md).

## The Day page

The **Day** page (`/day`) shows the next two weeks on one page.

- **Days.** Each day lists its events by time, then its open tasks. Overdue
  tasks come first, today is always shown, other days only when something is
  planned, and tasks due after two weeks are under **Later**. An event over
  several days stands on each of them. Tasks without a
  date have their own card. Each event names its [calendar](#choose-calendars). Tick a task to complete it; **Undo** brings it back.
  The trash icon deletes a task, also at the service it lives in, or a local
  event. Items Janus cannot change have no checkbox and name their source.
- **Add.** Type a title, then choose **Add task** (with or without a time) or
  **Add event** (needs a time; without an end it lasts one hour). The field
  beside it shows [the calendar the event goes into](#where-new-events-go).
- **Suggestions.** What Janus found in your mail waits under **Shall I add
  this?**. A suggested change of an event is shown under that event. **Skip**
  dismisses it. To change a suggestion, accept it and edit the task or event.
- **Reminders.** What Janus took from [your mail](#preparation-reminders-from-mail)
  to remind you of, with its notes and the mail. Tick a reminder when it is
  settled; **Undo** brings it back. They also stand below the tasks beside the
  chat.
- **Waiting for an answer.** Who waits for whom in your mail (see
  [Conversations and who waits](inbox.md#conversations-and-who-waits)). The card
  is absent while nobody waits.
- **Mail that matters.** The newest important mails. **All mail** opens the full
  list.
- **Sources.** One line names your connected calendars and the last sync.
  **Sync now** syncs right away instead of waiting for the next cycle. A source
  that fails adds one line; **×** hides it until the source has worked and
  fails again, or you press **Sync now**.

## Choose calendars

Under **Settings → Connections → Calendar & tasks**, each connected provider
lists every calendar of the account (owned, shared, and subscribed). Tick the
ones Janus should sync and press **Save selection**. The card shows the last
sync time and the latest sync error. Unticking a calendar removes its imported
events.

Every imported event shows the name of its calendar with a dot in the colour it
has in Google or Outlook, so you can tell work from family at a glance. Events that exist only in
Janus then say **Janus**. A new name or colour arrives with the next sync. Until
a calendar's name was read once, its events name the source, such as Google
Calendar.

### Where new events go

Once Janus [may change your Google Calendar](integrations.md#calendar-changes),
the card **New events** in the same place asks where new events go: **Only in
Janus**, which is the default, or one of the ticked Google calendars you may
write to. The form on the Day page starts with your choice, and you can pick
another calendar for each event.

In chat, name the calendar if you want a certain one. Otherwise Janus uses your
choice, or your main Google calendar if you chose none. The approval card says
which calendar an event goes into or is in.

Outlook calendars are read-only and not offered. An event from a
[suggestion](#planner-suggestions) you accept stays in Janus.

## Your tasks

Tasks support subtasks (any depth), an urgency (`low`, `normal`,
`high`, `critical`), and an explicit order among siblings. Completing a parent
does not complete its children. Janus refuses a move that would put a task
under itself or one of its own subtasks.

In chat, Janus can read and change your tasks with its planner tools. A task
can have a [thread](chat.md#threads-and-tasks) that works on it; both close
together. The
[Todo Chat companion](desktop.md#todo-chat-companion) is a desktop sidebar for
the same tasks.

## Planner suggestions

Janus does not add items to your planner on its own. It proposes them, and you
decide. Suggestions come from:

- **Mail processing**, for mail that implies a task, an event, or a change to
  one;
- **the afternoon digest**;
- **Janus runs** not tied to one email, such as the Secretary (labelled *Janus
  agent*);
- **Plan my day** on the Day page, see below;
- **mail you sent**: when you promise something by a day ("I'll send you the
  figures by Friday", "Ich melde mich morgen"), Janus offers a task with your
  sentence as its title and that day as its due date. It reads this from the
  wording alone, in English and German, so a promise worded another way is
  not found. Your mail text is not sent to a model for this.

A suggestion is a new task, a new event, or an update to an existing task
or event. They wait under **Shall I add this?** on the Day page. You accept one
(Janus creates or updates the local item) or skip it.

### Plan my day

**Plan my day** on the Day page offers a 45-minute time block today for each
open task that is overdue, due today or scheduled for today: overdue ones
first, then by priority. Blocks lie between 9:00 and 18:00 in your browser's
time zone, start on the quarter hour, and keep 15 minutes to your events and
to each other. All-day events, such as a birthday or a holiday, take no time.
At most five are offered at once. Each block is a suggestion ("Time for: ...")
with **Add** and **Skip**; nothing enters your calendar until you add it.
Asking again offers nothing twice, and a block you skipped is not offered
again that day. When the day has no room left, Janus says for how many tasks.

### Bulk review

Above the list:

| Control | Effect |
| --- | --- |
| **Select all** | Ticks every listed suggestion. |
| **Dismiss selected (n)** | Dismisses the ticked suggestions. |
| **Dismiss duplicates (n)** | Keeps the newest of each duplicate group and dismisses the rest. |
| **Dismiss all** | Dismisses every pending suggestion, after you confirm. |

Dismissing never changes your planner. Ask Janus in chat to restore dismissed
suggestions if you change your mind.

### Duplicates

Mail often mentions the same thing more than once. A new suggestion therefore
updates a pending one instead of piling up when it targets the same local item,
or has the same title and type. Titles are compared ignoring case,
punctuation, and spacing. A suggestion you dismissed or approved for the same
day is not proposed again for 90 days.

Pending planner suggestions also appear in the
[action inbox](inbox.md#the-action-inbox).

## Preparation reminders from mail

When Janus processes a mail, it may find:

- an **event reminder**: something that happens at a known time;
- a **preparation reminder**: work to do before a known event or deadline.

Janus keeps these as reminder memory. A later mail about the same thing
refreshes the reminder instead of adding a second one. Each active reminder is
mirrored as a calendar entry titled `[Prep] …` or `[Event] …`.

The [Day page](#the-day-page) lists them. The morning briefing and the Secretary see your active reminders and the next
six weeks of synced events, and point out what needs preparation now.

Reminders expire on their own: event reminders 24 hours after they are due,
preparation reminders 72 hours after their preparation time (or due time).
Spam and ignored mail never create reminders. Reminders belong to the owner
of the mailbox the mail arrived in.

## The Secretary

The Secretary is the built-in **Secretary** automation. Every hour it looks across
your mail, calendar, tasks, topics, and memory, and works out what is coming,
stuck, or worth your attention. It can:

- create reminders, track topics, and propose planner items;
- tell you what you should decide or read, collected and delivered once a day,
  or at once when it is urgent (see
  [Chat](chat.md#chats-janus-starts));
- send you a WhatsApp alert for something time-critical, if you turned that on;
- stay silent when there is nothing to report.

It runs only during your waking hours. Within them, it skips an hour without
calling a model when nothing changed since its last real run (new mail, new
WhatsApp messages, changed reminders, or changed calendar and task data), but
it re-checks at least every six hours. It learns from which of its
conversations you opened or answered in the last 14 days.

### Secretary settings

Open **Automations → Daily briefing → Secretary**.

| Setting | Default | Meaning |
| --- | --- | --- |
| **Active from** / **Active until** | 08:00 / 21:00 | The waking hours, in the automation's timezone. |
| **Collected notes at** | 17:00 | When the day's notes arrive, each as a thread of its own, in the automation's timezone. Urgent things do not wait. |
| **WhatsApp alerts for time-critical items** | Off | Allow one short WhatsApp message per run, at most three a day. |
| **Your WhatsApp number** | empty | The only number alerts go to, in international form (`+4915112345678`). Needs a connected WhatsApp account. |

Press **Save Secretary Settings**. To change the Secretary's objective, tools,
schedule, or model, or to turn it off, edit the automation on the **Automations** page.

!!! note "Cost and privacy"
    With a cloud model, each Secretary run sends excerpts of your planner,
    mail, and memory to the provider. Waking hours and the change check keep
    the number of runs down. Point the automation at a local model, or disable
    it, if that matters to you.

## Vacation mode

While you are away, Janus keeps collecting but does not disturb you. When you
are back, you get one digest grouped by topic.

Open **Automations → Daily briefing → Vacation Mode**, enter your first and last
day away, and press **Plan vacation**. A vacation that starts today starts at
once. Janus also looks for vacations in your calendar (events of at least two
days called, for example, *Vacation*, *Out of office* or *Urlaub*). It asks
before it turns vacation mode on: on the Day page, in the settings card, and
as a notification.

During the vacation:

- **Collected for the digest:** mail, messages from other people in your Teams
  chats, new, moved and cancelled calendar events, and everything Janus wanted
  to tell you.
- **Paused:** the morning briefing, the afternoon digest, the Secretary, and
  notifications on your desktop, phone and Telegram. Mail is still sorted, and
  your own automations still run.
- **Still sent:** really urgent things, as a short WhatsApp message to your own
  number.

The Day page shows how much is held. Press **End now** there if you are back
early, or change the last day in the settings.

### Urgent alerts

Janus checks new items about every 15 minutes. It alerts you only when waiting
would cause serious harm that cannot be undone, such as someone's safety, your
home, a large loss of money or a legal deadline, and when you are the one who
has to act. When in doubt, it waits for the digest. There are at most three
alerts a day.

Under **VIP senders**, name people whose urgent requests should reach you more
easily, separated by commas: a name (`Mum`), an address (`boss@example.com`) or
a domain (`@school.example`). Not every message of theirs is sent. Anyone can
use someone's name, so an address is safer.

Alerts use the number and the switch from the
[Secretary settings](#secretary-settings) and need a connected WhatsApp
account. The card warns you when they cannot be sent. Set this up before you
leave.

### The digest

The digest arrives in the main chat: first what still needs you,
then one section per topic. It says when a source could not be read or when
messages were left out because they looked like an attack on Janus. If no model
is reachable for three hours, you get plain lists instead of a summary.

!!! note "Limits and privacy"
    Janus mentions Teams only where it can read it. Teams messages need the server's Microsoft sign-in
    (`janus microsoft login`) and are collected for administrators only, from
    chats but not from channels. Janus stores copies of the collected Teams
    messages and calendar changes and deletes them 30 days after the digest.
    With a cloud model, the urgent check and the digest send what they read to
    the provider.
