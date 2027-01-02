# Chat

Chat is where you talk to Janus. Janus answers in the voice of your character
profile, streams its reply as it writes, and uses tools along the way.

## Where you chat

There are two views of the same chat:

- **The Chat page** (`/chat`): the full-width view, with your threads on the
  left and the transcript on the right. Janus opens here.
- **The chat panel** beside every other page on wide screens (from 1024 px): a
  drawer in the Terminal shell and a broad column in the Plain shell. In the
  Owl shell the panel stays closed until you press **Talk to Janus**.

On a phone the Chat page takes the whole screen. The menu button at its top
left leads to the other pages, and its number says how many things wait there.
On narrow screens the other pages show no chat; the **Chat** entry in the
navigation leads back to it.

Both views show one chat session per browser tab. Moving between pages,
switching shells, or opening `/chat` keeps the open chat and your
unsent draft. The Chat page shows no panel, so the conversation never appears
twice.

With the panel, Janus sees which page you have open (the page, its filters, and
the items listed on it) with every message, so "open the mail from Anna" or "what does
this error mean?" work without extra context.

If the connection drops, a notice with a **Reconnect** button appears above the
transcript. Janus also reconnects by itself when you return to the tab.

## Search

**Ctrl+K** (on a Mac **Cmd+K**) opens a search field on every page; the
magnifier in the navigation does the same, on a phone it is the **Search** line
of the menu. Type two letters or more. Pages and Settings sections are found by
their name at once; your stored mail, tasks and topics follow when you pause,
with word forms (a search for "closing" also finds "closed"). The arrow keys
choose a line and **Enter** opens it: a mail opens on the **Emails** page, a
task leads to **Day**, a topic to **Memory**. If a source could not be
searched, the field says so. Chats are not searched here; ask Janus for those.

## Main chat and threads

Janus has one **main chat**. It is where Janus opens, it never ends, and
everything between you and Janus arrives there: your questions, what Janus
wants to tell or ask you by itself, and what its longer work found. That work moves into **threads**: chats of their own
that belong to the main chat, so several things can go on at once without
mixing.

- **Janus starts threads.** Ask for something that needs more than one step, or for
  several things at once, and Janus opens a thread for each and gets to work.
  It does not ask first. What takes a single step it answers right in the main chat.
- **You start threads.** Choose **New thread**, or **Continue in a thread**
  under one of your messages in the main chat.
- **Cards.** Each thread has a card in the main chat with its title, what it is
  doing (**Working…**, **Waiting to start**, **Needs your approval**,
  **New reply**, **Interrupted**, **Done**). Click the card to open the thread. On a wide screen it opens beside the main
  chat; on a phone it takes the whole screen, and the **Main chat** and
  **Threads** tabs take you around.
- **Results come to you.** A reply you did not watch in its thread appears as a
  message in the main chat, under the thread's title. A long one shows its
  start; **Thread** opens the rest. Seen in the main chat, it counts as read.
- **Janus speaks up by itself.** An automation run, the day's notes or a late answer
  of another agent open a thread and show in the main chat the same way (see
  [What Janus starts](#chats-janus-starts)).
- **A thread is a full chat.** You can answer, correct and stop Janus there. It
  uses the same tools and shows the same [approval cards](#approval-cards); an
  approval is given in the thread, not on its card. A thread cannot start
  threads.
- **The main chat knows its threads.** Ask "how is the trip going?" there:
  Janus knows the title, the state and the newest reply of your open threads,
  one line of each finished one, and can read more of one. A thread knows only its own task and what is said in it.
- **Janus passes messages on.** What you add in the main chat to something a
  thread works on goes into that thread, in your words. A message about several
  things is taken apart, and a finished thread opens again. Under your message
  you see where each part went. **Move** puts it into another thread, a new one,
  or back into the main chat. What the thread did with it by then is not undone.
- **A yes in the main chat approves nothing.** An approval always needs its card.
- **Done.** Janus marks a thread as done when the result is there and nothing
  waits for you; **Undo** under the result opens it again. You can mark one
  yourself, too. It stays readable, and writing in it opens it again. In the
  main chat it becomes [one line](#what-janus-remembers-of-the-main-chat).

### Steps of a thread

When Janus starts a thread, it first says how it will go about the task and
lists the steps. Both show on the thread's card in the main chat, and the list
is ticked off while Janus works: finished steps are struck through, and the one
it works on is marked. If the work turns out differently, Janus rewrites the
list.

- **Click the card**, or any step on it, to open the thread beside the main
  chat. On a phone it takes the whole screen.
- **In the open thread** one line at the top names the current step. Click it to
  see the approach and all steps.
- Once every step is done, the card shows one line, and it goes when the thread
  is done. Janus cannot mark a thread as done while a step is open.
- A thread you start has no list until its work needs more than one step.

### A short main chat

The main chat does not open with everything. You see:

- **What is new**, under a line such as **3 new since yesterday**, and the few
  messages before it. When nothing is new, the newest few messages.
- **Finished work**, as one line each above the messages: a title and what came
  of it. The lines grow paler with age and leave the chat after 30 days.
  Click a line to open its thread, or to unfold the messages it stands for.
  **more finished things** shows the older lines.
- **What is still open.** A question of Janus you have not answered stays in
  view, however old it is.

Pull or scroll up once more at the top to read earlier messages. Nothing is
deleted: every message stays in the chat, and every finished thread under
**Done** in the list of threads.

To look back over weeks instead of messages, switch on the [History](history.md)
page: topics as bars over time, with the decisions made in them.

### What Janus remembers of the main chat

Janus does not read the whole main chat again with every message. It gets:

- the newest part, word for word (the last 20 to 40 exchanges);
- notes on what is **still open** in the older part: decisions that still
  matter, dates ahead, things it promised;
- **one line for each thing that is finished**, a done thread or a subject you
  settled in the main chat, for 30 days;
- the [memory index](knowledge.md#the-memory-index).

Everything else it has to look up, and it is told to do so instead of guessing:
it searches finished work by its words and reads the original. When you or
Janus open a finished thing again, its line stays for another 30 days. After
that Janus still finds it by searching, and you find it under **Done**.

The notes and lines are written by the utility model. If you want Janus to
message someone you named only in an older part, it asks for your approval
again. Without a utility model nothing is condensed, and a finished thread's
line shows the start of its last reply.

### Threads and tasks

A thread can belong to one of your [tasks](planner.md#your-tasks). Janus
links the two when the task already exists, or when you ask for one; it does not
create a task for each thread. In the [panel beside the
chat](#tasks-and-mail-beside-the-chat) the task leads to its thread.

- **They close together.** When Janus finishes the thread, the task is ticked
  off; when you tick the task off, the thread is done. **Undo** opens both. A
  result is not always the end of the task: if Janus cannot tell, it asks.
- **Ticked off too early?** If the thread still works or waits for your approval,
  Janus asks. **Close both** stops the thread and refuses the open approval.
  **Keep running** lets it finish; it is then marked as done by itself.
- Tasks from Google, Microsoft or Jira cannot be linked.

### Limits

At most four threads that Janus works on by itself run at once; others wait
their turn. A restart of Janus, for example for an update, does not lose
them: Janus takes up what was running or waiting again by itself. Only a reply
that was cut off twice shows **Interrupted**; **Continue** lets Janus pick up
the open message.

You can switch the thread tools off in chat like any other tool, under
**Settings → Tools & Safety** ([Threads](tools.md#threads)).

## Chats

Every chat is saved. The list shows the main chat first, then
your open threads, finished ones under **Done**, and chats from before the main
chat under **Earlier chats**. The chat panel shows no list.

- Click a chat in the list to reopen it and continue where you left off.
- The trash icon next to a chat deletes it after you confirm.
  The pictures Janus drew in it stay with your
  [artifacts](knowledge.md#artifacts). The main chat cannot be deleted.
- Janus names a chat after your first message (a short title from the
  utility model, or the start of your message if that fails).

A browser tab opens the main chat first and then remembers its own open
conversation, so two tabs can hold two different chats.

### Chats run side by side

Every chat is its own session. You can send a message in one, open another and
send there right away; no chat waits for another.

- **Leaving a chat stops nothing.** Janus finishes the reply without you, also
  when you close the tab. Messages you had queued there run too. Use **Stop**
  to end a reply.
- The chat list shows **Working…** while a reply runs, **Needs your
  approval** when an [approval card](#approval-cards) waits, and **New** when a
  reply finished that you have not seen.
- When you come back, you see the running reply from its start and any card
  that still waits.
- A restart or update of Janus ends replies that are still running. Approval
  cards stay open.

What you say in one chat is not known in another right away. The nightly
[Memory review](knowledge.md#memory-review) reads your chats, remembers what is
worth keeping and makes them searchable. To have something remembered at once,
ask Janus: "remember that …".

Janus keeps what its tools found earlier in the conversation, not only what
was said. If it read a mail and drafted an answer, you can correct the draft in
your next message and Janus still has the mail. This also holds after
reopening the conversation later. Results from the last six messages are kept
in full, up to a size limit; for older ones Janus knows which tool it called
and calls it again if it needs the result. Very old messages keep only their
text. A result that looked like a prompt
injection is not repeated in later messages.

### Chats Janus starts

An automation run can open a thread with you when it finds something you should
read or decide, for example the Secretary noticing that a flight moved. Such a
thread:

- appears in the main chat as a message, with its
  [answers as buttons](#answer-with-a-button). You can answer right there,
  without opening the thread; Janus goes on in it and reports back;
- sits among your threads, with **New** until you answered, skipped or opened
  it. Skipping all it asks marks it as done;
- adds a count to the **Chat** entry of the navigation, in every shell;
- carries a note above its transcript that Janus started it;
- shows a desktop notification on a local install (see
  [Desktop](desktop.md#desktop-notifications)).

What can wait is collected: the Secretary's notes of a day arrive together,
each as a thread with its own question, at 17:00 unless you pick another hour in the
[Secretary settings](planner.md#secretary-settings). Something urgent opens at
once and also goes to your [Telegram chat](integrations.md#telegram), if you
linked one.

Reply in it like in any other chat. Besides the collected notes, Janus starts at
most five such chats a day. Unread ones are also listed in the
[action inbox](inbox.md#the-action-inbox).

## The briefing

The morning briefing is the built-in **Morning briefing** automation, which runs
daily at 06:30. You read it in the **Briefing** card at the top of the
[Day page](planner.md). The card shows today's finished run and folds a long
one until you press **Show all**. If none exists yet, **Write it now** runs the
automation; the refresh button (**Refresh briefing**) runs it again.

Edit the briefing's objective, tools, and schedule on the **Automations** page.
**Automations → Daily briefing** adds extra instructions and an optional email
window on top. See [Automations](runtime-triggers.md) for how built-in
automations work.

## While Janus works

The message box never locks. While Janus works on a reply:

- **Keep typing.** Press **Enter** to send (**Shift+Enter** starts a new line).
  A message sent while a reply runs waits in a queue above the box and is sent
  when the reply ends, one per reply. Up to 8 messages can wait.
- **Change your mind.** Each queued message has an edit button (moves the text
  back into the box) and a remove button.
- **Send now.** Adds a queued message to the reply Janus is working on: Janus
  reads it at its next step, for example after the tool it is running. If the
  reply ends before that, it is sent as the next message instead.
- **Stop.** The square button stops the reply. What Janus already wrote stays,
  marked *Stopped.* A tool that is already running finishes first ("Stopping
  after … finishes"); no new tool starts and a waiting approval card is
  refused.
- **Status line.** Above the box, a line says what Janus is doing: getting
  started, thinking, replying, or which tools it is using.

Your unsent draft and its files survive a reload of the tab.

## Images and documents

The paper clip in the message box attaches up to 6 files to a message. On a
phone it also offers the camera. You can paste an image or drop files on the
box, too, and send files without any text.

| Files | Formats | Size |
| --- | --- | --- |
| Images | JPEG, PNG, WebP; the browser converts others it can show | shrunk to 2048 px before the upload |
| Documents | PDF, Word, Excel, PowerPoint, text, Markdown, CSV, HTML, e-mail (`.eml`) | up to 10 MB |

- **What Janus reads.** The text of a document, and the images if your model can
  see images. If it cannot, Janus is told so and answers from the text. A scanned PDF has no text to read: send
  it as a photo.
- **How long.** Janus has the files of the last 6 exchanges in view, up to 6 images
  and about 120,000 characters of text; the newest come first and a longer text is
  cut. Of older files it knows only the name, so attach one again to ask about it.
- **Where they go.** With a cloud model, the files go to its provider like the
  rest of the chat. Photos lose their location before the upload.
- **Where they stay.** In the chat, until you delete it. They count towards the
  [storage limit](configuration.md) for images. They are not added to
  [Knowledge](knowledge.md); upload a document there to find it from any chat.
- **In threads.** Files go along when a message continues in a thread or Janus
  passes it on.
- **While Janus works.** A message with files waits for the reply to end; **Send
  now** is for text only.

A document can contain text aimed at an AI. Janus treats what it reads there as
information, not as your instructions, and warns you when it finds such text.

## Talk to Janus

Click the sound-wave button next to the message box to start **talk mode**:
speak, Janus answers aloud, then listens again. The transcript keeps both
sides as text, and Janus answers in short spoken sentences.

- Tap the orb or **Interrupt** while Janus thinks or speaks to cut it off and
  speak again. The microphone is off while Janus speaks, so it does not hear
  itself.
- **Pause** stops listening; after three rounds without speech talk mode
  pauses by itself. **Talk** resumes, **End talk mode** returns to the box.

For a quick message, the microphone button **dictates** into the message box
instead; you check and send the text yourself.

### Who listens and who speaks

Out of the box your browser does both, in your browser's language. In Chrome and
Edge, its recognition runs on Google's or Microsoft's servers. Browsers without
speech recognition (for example Firefox) show no voice buttons then.

An administrator can choose better ones under **Settings → AI & Models →
Search, speech & images → Speech**:

| | Speech recognition | Voice for spoken replies |
|---|---|---|
| **OpenAI** | yes | no, OpenAI is shutting its simple text-to-speech down |
| **Google Gemini** | yes | yes |
| **Your own server** | yes | yes |

- OpenAI and Gemini use the key stored on the **Models** tab.
- *Your own server* is any program with OpenAI's audio endpoints, for example a
  self-hosted Whisper. Enter its address; nothing leaves your network.
- **Language you speak** helps the recognition. Leave it on automatic if you
  switch languages.

These recognise speech in context: with your recording they get the end of the
current chat, your character's name and your active topics, so names and terms
are more likely to be heard right. A cloud provider therefore sees that text
too. Janus stores no recordings. If the chosen voice fails, your device reads
the sentence.

## Following a reply

While Janus works, the line above the input says what it is doing. How it worked
on the latest reply is behind the small **ⓘ** button at the top of the chat. The
button appears once there is something to tell, and gets a red dot when a step
failed. It opens over the chat; press it again, press Escape, or click elsewhere
to close it. It shows:

- **This turn**: the turn timeline. Each round in which Janus asked for tools
  is a step (running, waiting for approval, completed, or failed), with its
  tool calls as chips.
- **Tools picked for this message**: when Janus narrowed its toolset for your
  message, which tools it kept and why.
- **Tools unavailable this turn**: tools withheld for this message, with the
  reason.
- **Facts I looked up in my memory** and **Finished work I looked up**: what
  Janus read about you for this reply, each with a link to the chat it comes
  from, or to the Memory page. The few facts Janus always has at hand (the
  ones marked on the Memory page) are in every reply and are not listed.

In the Terminal shell the wide Chat page shows the timeline in the right sidebar
instead. The timeline is live only: a reloaded chat shows no steps.

When a reply takes several steps, Janus writes a short note before each one.
These notes stand small and grey along a line with dots, and the answer follows
below in normal text. They stay that way when you open the chat again. In older
replies they are ordinary paragraphs.

Under each reply, one line counts the tools Janus used and says if any failed or
were blocked, such as **7 tools used, 1 failed**. Click it to list the calls, and
click a call for its arguments and results. A single call is listed right away,
and so are actions on your page, which you can undo. While a tool runs, a
**Running tool** line names it.

For multi-step requests Janus also writes a short plan first and one line after
each round. See [Tools](tools.md).

## Undo what Janus just did

When Janus created a task, changed a calendar event, filed a mail under another
label or remembered a fact in a chat, the tool call under its reply has an
**Undo** button for ten minutes. It stays in sight even when the other tool
calls of the reply are folded into one line.

| Janus did | Undo |
| --- | --- |
| Created a task | deletes the task, also in Google Tasks or Microsoft To Do when your tasks live there |
| Changed a calendar event | puts title, time, place and description back as they were |
| Filed a mail under another label | gives the mail its old label back, and removes or restores the rule Janus learned from the correction |
| Remembered a fact | forgets the fact |

Undo works once. After ten minutes, or after you pressed it, the button is gone
and the change stays; tell Janus in the chat to change it back instead. Janus
hears of an Undo with your next message and does not repeat the call. If the
calendar or the task list refuses, the button says why and you can press it
again.

Undo exists for these four changes in a chat only. Automations and other runs
without you offer none, and a sent mail or a deleted event cannot be taken back.

## Waiting for you

**Waiting for you** lists everything that needs your answer, and you answer it
right there. The owl says how much it is, such as **3 things need you**; click
that line to open the list (`/waiting`).

- **I can't go on without you**: work that stands still. These are
  [approval cards](#approval-cards), with everything the call would do, and
  questions Janus asked in a thread. A thread's question stays on the list for
  14 days, afterwards only in its thread. Questions in the main chat are not
  listed, because you see them there.
- **When you have a moment**: mail that needs an answer, planner suggestions
  from your mail, a coach's question, a question from another agent, news from
  Janus you have not read, suggested automations and vacation mode for a
  vacation in your calendar.
- **Tidying up**: possible duplicates, wiki changes, suggested skills and
  changes to Janus's character. The line is folded and not part of the owl's
  number.

**Write a reply** has Janus draft the answer to a mail in the chat; nothing is
sent without you. What another agent may know is decided in Settings, where you
see the whole answer.

## Approval cards

Some tools change things outside Janus, such as sending mail. Changes to
Janus's own planner tasks run right away. When Janus wants to use a tool that
asks, the reply pauses and shows an approval card: **Janus wants
to use …**, with the tool, its risk level, and the exact arguments.

| Button | Effect |
| --- | --- |
| **Approve** | Runs this one call, with exactly these arguments. |
| **Always allow** | Runs this call and stops asking for this tool in chat. |
| **Deny** | Refuses the call; Janus continues without it. |

Stopping the reply refuses a card that is still waiting. Opening another chat or
page does not: the card stays open until you answer it, also after a restart.

A reply waits up to 15 minutes for your answer. Then Janus finishes it without
the result, and the card stays at the end of the chat and under
[Waiting for you](#waiting-for-you). When you approve it later, Janus runs
exactly that call and goes on in the same chat. When you deny it, Janus goes on
without it. A yes written in the chat approves nothing, and closing a thread
drops its open cards.

Whether a tool asks, is off, or always runs in chat is its **In chat** switch
(**Ask / Off / Always allow**) in **Settings → Tools & Safety**. The
**Allow all** mode skips the card for every tool not switched Off. See
[How permissions work](tools.md#how-permissions-work) for the full rules,
including what unattended runs may do.

## Answer with a button

When Janus asks you something, the likely answers stand under the question as
buttons, and so does **Skip**.

- **An answer** is sent as your message, and Janus goes on at once.
- **Skip** sends nothing and costs no model call. Janus leaves the topic alone
  from then on.
- You can always write your own answer instead.

Threads Janus starts have the buttons too, in the main chat and in the thread.
Pressed in the main chat, the answer goes to the thread, and what Janus says to
it appears in the main chat again. The owl's **Now** page can skip such a thread without opening it; when it holds several questions, that
only marks it as read.

## When a reply pauses

A reply takes a limited number of steps (a step is one round of thinking with its
tool calls; 15 unless an administrator changed
[`chat_max_steps`](configuration.md#workers-chat-and-tools)). At the limit Janus
ends the reply with _I paused after 15 steps._ and asks **Shall I go on?**

- **Continue** goes on where the reply stopped, with everything it found so far.
- **Skip** leaves it there.

In Telegram and other places without buttons, write "Continue".

## Mail in the chat

When Janus tells you about a mail, it can show the mail itself as a card: subject,
sender, time, and in a sentence what it is about. The card often carries a draft
of a reply.

- **Send reply** sends exactly the text on the card, to the address on the
  card, as a reply in the original mail thread.
- **Edit** lets you change the draft first.
- **Skip** sends nothing, and Janus stops counting the mail as waiting for
  your answer.
- **Open mail** shows the mail in the full list.

Nothing leaves without your press. When the mail server refuses the reply, the
card says so and keeps your text. Sent and skipped cards stay in the
conversation with their outcome, on every device.

## Tasks and mail beside the chat

The Chat page has a panel with your open tasks and the mail that matters. It
opens by itself when Janus reads or changes your tasks, and with **Tasks and
mail** in the chat header; the cross closes it. On narrow screens and phones it
is one line above the message field, such as "5 tasks, 1 just changed" (or
"Tasks and mail" when there is nothing to count). Tap it to
unfold the panel over the chat.

- **Tasks** lists them by due date. What changed since your last message is
  marked ("New", "Moved from tomorrow", "Done") and has an **Undo** button, except
  for a new task. You can tick tasks off and add one. Tasks from Google or Jira
  are read-only.
- **Mail** shows **Needs your answer** first, for 14 days, and **Good to know**, the
  important mail of the last two days. **Reply** asks Janus for a draft; **Skip**
  takes the mail off the list. Everything else is one link to the full list.
- **Artifact** is there once you open an [artifact](knowledge.md#artifacts) from
  its card. It shows what Janus made and its versions.

Janus notes that a mail needs an answer while the [Mail processing
automation](inbox.md#how-new-mail-is-sorted) handles it. Mail that came in earlier, or
that Janus sorted without the automation, is not marked.

## Page actions, UI blocks, and images

These tools work only in the web chat, never in an automation run (images are the
one exception; see [Tools](tools.md#how-permissions-work)).

- **Page actions**: Janus can act on the page you have open: navigate, set a
  filter, open or highlight a listed item, scroll, or prefill a form. Your
  browser performs the action, and each one appears as a chip under the reply,
  most with an **Undo** button. Janus never submits a form.
- **Page introspection**: when you ask about what you see ("why is this button
  greyed out?"), Janus can read an outline of the page and an element's
  styles. It never reads what you typed into form fields.
- **UI blocks**: Janus can answer with a card, table, chart, checklist, list
  of facts, row of buttons, image, or [mail](#mail-in-the-chat). Blocks are saved with the conversation.
  A button sends a normal chat message, so any tool it leads to still asks for
  approval. Questions have [buttons of their own](#answer-with-a-button).
- **Images**: Janus can draw a picture when you ask, once an administrator has
  set an image provider. The picture appears in the reply with a **Download**
  link and is kept with your [artifacts](knowledge.md#artifacts), also when you
  delete the chat.
- **Artifacts**: a text, table or chart you will want again, and every Google file
  Janus creates, shows as a card. **Open** shows it [beside the
  chat](#tasks-and-mail-beside-the-chat), with its earlier versions.

Details and limits are in [Tools](tools.md).

## Background steps

Janus can hand a read-only sub-question to a background task and keep chatting.
Those of the open chat appear as a collapsed **Background steps (n)**
line above the transcript. Open it to see each task's status (queued, running,
completed, or failed), its question, the tools it could use, and its answer.

Everything Janus ran without you watching is on **Automations → Runs** (`/automations?tab=runs`):
automation runs and background steps, each with its steps
and tool trace. A run that belongs to a chat links to it, and one that has not
started can be [deleted](runtime-triggers.md#delete-a-run-that-has-not-started).
**Read along** on a running background step opens it there, where you can
[follow it live](runtime-triggers.md#read-along-while-a-run-works).

## Submit an idea to Linear

When Linear is connected (**Settings → Connections → Developer**), the chat header shows
**Submit Idea**, which files a Linear issue from a title and description you
enter.

## UI shells

Janus has three app shells. A new account starts in Owl. They show the same pages and data; only the chrome
around them differs, and Owl has its own home page. In every look the owl peeks
over the top of the page, drawn to match: its left eye is a clock, its right eye
counts what waits for you, and a line beside it says what that is.

| Shell | Look | Chat on wide screens |
| --- | --- | --- |
| **Terminal (UIv2)** | Near-black CRT look, lime accents, monospaced chrome, icon-only command bar on top. | Right-hand drawer; the **Chat** icon in the top bar shows or hides it. |
| **Owl (UIv4)** | Light and warm: an owl that shows how things stand and asks one question at a time. Navigation at the bottom. | Closed; **Talk to Janus** opens a panel over the page. |
| **Plain (UIv5)** | Dark and quiet: one ground, thin lines instead of boxes, one green accent, monospaced type. Pages down the left edge. | A broad column on the right; the button next to the owl folds it away. On a phone the chat is a page of its own and is not repeated under the other pages. |

### Wide screens in Terminal

Terminal uses the width of large and ultrawide screens. Content grows up to
1800 px, and the sidebars sit right next to it, so the leftover space ends up
at the screen edges.

- **Top bar:** only icons. The page you are on also shows its name; hover or
  focus any other icon to see its name.
- **Chat page:** the chat list is a sidebar on the left. The plan steps
  and [tasks and mail](#tasks-and-mail-beside-the-chat) are a sidebar on the right.
- **Settings:** the list of sections is a sidebar on the left.

Below 1280 px these lists appear inside the page, as in the other shells.

### The owl

In every look an owl sits at the top of the page, next to a line that says what
waits for you. The line opens [Waiting for you](#waiting-for-you). In the Owl
look its left eye is a clock and its right eye counts what waits.

The owl changes with the situation: alert when it needs your approval, thinking
while Janus replies, ruffled on a day with six or more booked hours, asleep in
vacation mode, unwell when your planner cannot be read, and content when
nothing is left today.

### Numbers in the navigation

A number on a navigation entry says how much waits for you there:

| Entry | Counts |
| --- | --- |
| **Chat** | threads with something new from Janus |
| **Memory** | suggested skills (for admins), suggested wiki changes, possible duplicates in Knowledge |
| **Day** | suggested tasks and events |
| **Coaches** | open questions of your coaches |
| **Settings** | suggested automations and character changes, questions of other agents |

On Memory and Settings, the same number stands on the section it belongs to.

### Switch shells

Open **Settings → Appearance** and pick a shell. The switch is instant and is
saved to your account, so it follows you to other browsers and devices.

### If a shell does not load

Add `?ui=v2`, `?ui=v4`, or `?ui=v5` to any Janus URL to force that shell for
one page load, for example `http://localhost:8080/settings?ui=v4`. Your saved
choice still applies once you drop the parameter. To change it for good, open
**Settings → Appearance** while the override is active and pick a shell.
