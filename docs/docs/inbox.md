# Mail and the action inbox

Janus reads your mailboxes, sorts each new mail into a priority, and pulls
tasks, reminders, and topics out of it. What needs your decision collects in
the action inbox.

## Email accounts

Manage mailboxes in **Settings → Connections → Mail** (the same list also sits at
the top of the **Emails** page).

| Button | Mailbox | How Janus reads it |
| --- | --- | --- |
| **Custom IMAP** | Any IMAP server, with a username and a password or app password | IMAP IDLE |
| **Connect Google** / **Add Google mailbox** | Gmail, through your connected Google account (no password) | IMAP IDLE, signed in with Google |
| **Connect Microsoft** / **Add Microsoft mailbox** | Outlook, through your connected Microsoft account | Microsoft Graph, polled every 60 seconds |

The Google and Microsoft buttons first sign you in (**Connect …**) and then add
the mailbox in one click (**Add … mailbox**). They are disabled until an
administrator configured the provider. If your connected account has not granted
mail access yet, the button reads **Connect …** again, and signing in once more
grants it. See [Integrations](integrations.md).

Each account card has buttons to edit, test the connection, and delete. IMAP
passwords and tokens are stored encrypted. Janus starts reading a mailbox as
soon as it is added or switched on, and stops when it is switched off or
deleted; changing its address, server or login reconnects it.

A few things differ for Outlook mailboxes: Janus never marks their mail read on
the server, and a message moved into the inbox later is not picked up.

### First sync

A new mailbox does not import its whole history. The first sync looks at mail
from the last 30 days and takes at most the newest **Initial Sync Email Limit**
messages (default 100). After that, Janus only fetches new mail. Older mail stays
in the mailbox, where Janus can still [search it](#searching-all-your-mail).

An administrator sets that limit in **Settings → Connections → Mail**. Other users
see it read-only.

### Searching all your mail

Ask in chat, for example "find the Telekom invoice from 2015". Janus searches
the mail it stored and, at the same time, each switched-on mailbox itself:
Gmail, Outlook and any other IMAP server. That covers years before the first
sync, archived and sent mail, and every other folder. Spam, trash and drafts
are left out.

- All words must occur in the mail. Search operators such as `from:` have no effect.
- Janus reads the hits from the mailbox and does not store them, so they do not
  show up on the **Emails** page and are not marked read.
- When a mailbox cannot be reached or searched completely, Janus gets the
  results of the others and is told which one is missing.
- How a word matches is up to the mail server: most IMAP servers also find parts
  of words, Gmail and Outlook usually only whole words.
- On very large results, Janus looks at the newest 1,000 hits per IMAP
  folder or Outlook mailbox. A narrower time range finds older ones.

## How new mail is sorted

Every new mail ends up with one of four priorities:

| Priority | Meaning |
| --- | --- |
| **Important** | Needs your attention. On a local install it also shows a desktop notification. |
| **Digest** | Worth knowing; collected for the afternoon digest. |
| **Ignore** | Not worth your attention; kept, but not surfaced. |
| **Spam** | Kept apart from the inbox list. |

Sorting happens in this order:

1. **Your rules.** Janus checks your active mail prioritization rules, in
   order. The first match sets the priority.
2. **Bulk mail.** Clear bulk mail (a mailing list or an automatic sender
   writing to many, not a reply) and automatic replies such as out-of-office
   notes are filed as Digest without asking the LLM; the note on the mail says
   so. Such mail starts no run of the Mail processing automation either, unless
   an automation's own filter names it. It only lands under the topics whose
   marker keywords it contains.
3. **The Mail processing automation.** If no rule filed the mail as Spam or
   Ignore, and your built-in **Mail processing** automation (or another automation
   on `mail.received`) will take it, Janus hands the mail over. Until the run
   decides, the mail shows as Digest with the note "Waiting for Janus mail
   processing".
4. **Direct reading.** Otherwise (the automation is off, or its filter or
   rate limit turned the mail away), Janus reads the mail itself, with one
   call to the LLM. The LLM gets the mail together with what Janus knows
   without reading it: whether it is addressed to you, whether it is a reply,
   and how much earlier mail from that sender was important. Its one answer
   sets the priority, notes whether the sender waits for your answer, and
   names reminders, topics, and planner suggestions, which Janus records. A
   priority from one of your rules stays; mail a rule files as Spam or Ignore
   is not read. If the LLM fails, the mail falls back to Digest.

The **Mail processing** run sets the priority with its reasoning, notes whether
the mail waits for your answer (see [Tasks and mail beside the
chat](chat.md#tasks-and-mail-beside-the-chat)), and can add
reminders, track topics, and propose planner items. You edit its objective,
tools, payload filter, and rate limit like any other automation on the **Automations** page. See [Automations](runtime-triggers.md).

On the **Emails** page, filter by **all**, **important**, **digest**, or
**spam**, and open a mail to see why Janus sorted it the way it did.

### Conversations and who waits

Janus keeps the conversation of every new mail. On the **Emails** page a
conversation stands once, where its newest mail is; **Show N more in this
conversation** unfolds the earlier ones. Mail that arrived before Janus kept
conversations stands alone.

Janus also reads the **Sent** folder of each mailbox (every 15 minutes, the last
30 days the first time). It keeps the recipients, the subject and the first 200
characters of what you wrote, not the whole mail. With that it knows two things,
shown on the **Day** page under **Waiting for an answer**:

- **You owe an answer.** Mail Janus found to be waiting for your reply. A line
  goes away when you answer, from Janus or from any other mail program, or with
  **Skip**.
- **No answer yet.** Mail you sent with a question in your own text (the quoted
  mail does not count) that nobody answered for two days. A line goes away when
  an answer arrives in that conversation, when you write again, after 30 days,
  or with **Stop waiting**.

The Sent folder is the one the mail server marks as such; without that mark
Janus looks for the usual names (`Sent`, `Sent Items`, `Gesendet` and similar).
A mailbox without such a folder only knows the mail Janus sent itself.

### From an important mail to a sent answer

With the template **Follow up on unanswered mail**
([Start from a template](runtime-triggers.md#start-from-a-template)) the two
lists above turn into a routine that needs you twice: once to approve the
automation, and once per reply.

1. An important mail arrives and Janus marks it as waiting for your answer.
2. The next weekday morning the automation reads both lists, looks up what it
   remembers about the sender, and starts one chat, **Mail waiting for an
   answer**, with a line per mail and the buttons **Draft the replies** and
   **Not now**. The run itself cannot send, draft or relabel mail.
3. **Draft the replies** puts a card with a draft under each mail. You edit the
   text and press **Send reply**; only then the mail leaves, to the address
   your mailbox has for the sender.
4. The sent reply counts as your answer. If it asks something and nobody
   answers for two days, a later morning run lists it under *No answer yet* and
   suggests a reminder in a new chat.
5. When the answer arrives, the conversation is closed and the run ends with
   "No mail waits for an answer".

Every run and its result is in the automation's history on the
[Automations](runtime-triggers.md#running-and-history) page.

## Mail prioritization rules

Rules live in **Memory → Mail rules** (`/memory?tab=rules`).

Each rule has:

| Field | Values |
| --- | --- |
| **Rule Name** | A label for you. |
| **Field** | **Sender**, **Subject**, or **Snippet** (the start of the body). |
| **Pattern (Regex or Keyword)** | A regular expression or a plain keyword, matched case-insensitively anywhere in the field. |
| **Priority** | **Important**, **Digest**, **Ignore**, or **Spam**. |

Rules run top to bottom; use the arrows to reorder them. Patterns run on RE2, a
linear-time regex engine, so no rule can stall mail processing. Janus rejects a
pattern RE2 cannot compile, such as one with backreferences or lookarounds.
Rules apply only to mail in your own mailboxes.

### Rules from corrections

When you change a mail's priority on the **Emails** page (with the
**Important**, **Digest**, **Ignore**, and **Spam** buttons), Janus saves the
correction as an active rule for similar mail, or updates the matching rule
it already has.

Janus also learns from the correction itself. Your newest 20 corrections go to
the classifier as examples, so a similar mail from another sender is sorted the
same way without a rule. For the sender of a new mail it also counts how often
you marked that sender's mail important: a newsletter you keep marking
important is read by the classifier instead of being filed as bulk mail. A
correction you ask for in chat counts too; a relabel by an automation does not.

You can also ask Janus in chat to draft or change a rule. Changing rules from an
automation run needs the `rules.write` toolbox, which is Off for unattended runs
by default (see [Tools](tools.md#how-permissions-work)).

### How well the sorting works

**Settings → Stats** shows two figures under **Mail**, read from your
corrections: how much of the mail Janus marked important you left there, and how
much of the mail that turned out important Janus had marked so. Mail you did not
correct counts as sorted right, so both are the best case. A correction made
before Janus kept the first label is not counted.

## The action inbox

The action inbox is one list of what is waiting for you, for a desktop popup or
a script to show without opening the web app.

| Item | Where it comes from | Action from a device | Where to approve |
| --- | --- | --- | --- |
| Tool call waiting for your approval for more than 20 seconds | A chat | none | Open it in Chat |
| Chat Janus started, unread | An automation run, such as the Secretary | `mark_read` | Open it in Chat |
| Planner suggestion | Mail processing, digest, Secretary | `dismiss` | Day → Shall I add this? |
| Vacation found in your calendar | [Vacation mode](planner.md#vacation-mode) | `dismiss` | Day, or Automations → Daily briefing |
| Question from a coach | [Coaches](coaches.md) | `dismiss` (skips it) | Coaches page |
| Automation Janus proposed | `triggers.propose` in chat | none | Automations |

A device can only mark a conversation read or dismiss a planner suggestion, a
vacation proposal or a coach's question. Items that arrive during a vacation
stay in the web app; a device does not get them.
**Approving stays in the web app**: an approval can let an unattended run use a
tool, and a token on a laptop should not be able to grant that. Items marked
`needs_web` (automation proposals, waiting tool calls) can only be opened.

The web app lists everything under [Waiting for you](chat.md#waiting-for-you).
The same items also show up where they live: the **New** badge on
Chat, **Shall I add this?** on the Day page, and the proposal count on
**Automations**.

### Device tokens

A script authenticates with a device token instead of your password.

1. Open **Settings → Security → Desktop and device access**.
2. Give the device a name (for example "Laptop popup"), leave **What it may
   do** on **Read the action inbox**, and press **Create token**.
3. Copy the token. It starts with `jdt_` and is shown only once.

You can have up to ten active tokens. Press **Revoke** next to a token to stop
it at once. Changing your password or revoking your sessions revokes every
device token too.

Such a token opens only the inbox endpoints; everything else answers `401`. A
token with **Add tasks** is the opposite: it adds tasks and cannot read the
inbox (see [Add tasks from an iPhone](mobile.md#add-tasks-from-an-iphone-shortcut)).
Store it in a file only you can read (`chmod 600`).

### The API

```text
GET  /api/inbox                          -> {"items": [...]}   newest first, at most 50
POST /api/inbox/{kind}/{id}/{action}     -> 204
Authorization: Bearer jdt_...
```

Each item has:

| Field | Content |
| --- | --- |
| `kind` | `chat_approval`, `conversation`, `planner_suggestion`, `trigger_proposal`, `peer_question`, `vacation_proposal`, or `coach_question` |
| `id` | The item's id within its kind |
| `title`, `summary` | Short plain text (at most 120 and 300 characters) |
| `created_at` | When the item appeared |
| `risk` | `low`, or `needs_web` when no device action exists |
| `actions` | The actions a device may take: `mark_read` or `dismiss` |
| `open_url` | A path inside Janus; append it to your Janus address |

`title` and `summary` come from mail, calendars, and models. Show them as plain
text, never as markup or links.

`GET /api/inbox` returns an `ETag`. Send it back as `If-None-Match`, and an
unchanged inbox answers `304` with no body, so polling once a minute is cheap.
An unknown item, another user's item, or an action that kind does not offer
answers `404`.

For a ready-made desktop popup, see
[Desktop](desktop.md#action-inbox-popups). To be notified on your phone, see
[Phone and notifications](mobile.md).
