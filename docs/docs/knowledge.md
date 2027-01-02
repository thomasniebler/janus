# Knowledge and memory

Janus keeps what it learns about you in a few layers. Each layer has a tab or a settings page where you can read, correct, or delete it.

| Layer | What it holds | Where you manage it |
|---|---|---|
| Agent memory | Short facts about you and your work, checked overnight | `/memory` → **About you**, **All facts** |
| Topics | What is going on in your life, backed by evidence from mail | `/memory` → **Topics** |
| Knowledge entries | What lasts: concepts, people, places and more, each with a page and its topics | `/memory` → **Topics** → **Knowledge** |
| Documents | Files and mail attachments Janus can search | `/memory` → **Documents** |
| Knowledge | Searchable passages, plus people, organizations and projects and how they relate | `/memory?tab=knowledge`, linked from **About you** |
| Year in Review | Your year as a timeline per topic, computed from the layers above | `/memory` → **Year in Review** |
| Character | Who Janus is and how it talks to you | Settings → **Character** |
| Skills | Reusable instructions Janus loads when they apply | Memory → **Skills** |

**Mail rules** at the bottom of **About you** holds your mail rules; see [Inbox](inbox.md).

Everything here is per user, except the skill library, which every user on the instance shares.

## Agent memory

Janus keeps everything and reads little. What it knows sits in three layers:

| Layer | What is in it | When Janus reads it |
| --- | --- | --- |
| History | every message of every chat | only when it opens a thread or an older part on purpose |
| Searchable memory | your facts, one line for each finished piece of work, documents and chats in the knowledge search | when it searches |
| Active memory | the [memory index](#the-memory-index), the newest part of the chat, notes on what is still open, finished work of the last 30 days | always |

Facts stay until you or the [memory review](#memory-review) change them. Finished work fades: see [What Janus remembers of the main chat](chat.md#what-janus-remembers-of-the-main-chat).

A memory fact is one short summary, with optional detail. Janus reads your facts in chat and in automation runs.

Facts come from three places:

- **You.** Write one under **Something I should remember** on the About you tab, or add, edit and delete facts under **All facts**.
- **Janus in chat.** With the `memory` toolbox, Janus lists, searches, adds, updates, deletes and groups facts. In a chat it writes a fact only when you ask it to remember something; an automation run may also write one that is clearly worth remembering.
- **Overnight, from your chats.** The [Memory review](#memory-review) reads the chats of the day and learns what is worth keeping. Until then a chat's content stays in that chat. Your **Memory instructions** on Settings → Character decide what is worth keeping.

### About you

The first tab of `/memory` shows what Janus knows about you in groups: **People**, **Habits**, **Likes**, **Going on** (current plans and projects) and **Other**. Click a fact to see its detail, change it or have Janus forget it. The nightly [Memory review](#memory-review) sorts new facts into groups; until then they are under **Other**. You can pick the group yourself with **Change**.

**New: did I get this right?** lists what Janus learned in the last seven days. **Right** confirms a fact, **Change** corrects it, **Forget** deletes it. You can ignore the list: a fact you do not answer simply stays.

**Should I remember this?** lists what Janus picked up but could not place: words that may be a standing rule as well as a wish about one piece of work, such as "keep it short". Each line shows your own words and leads to the chat. **Remember** makes it a fact, **Only this once** drops it. Until you answer, it is not in memory, and it also stands under **Waiting for you**. Janus asks about at most five entries from one night.

**These say nearly the same. One instead?** lists merges the Memory review proposes: the one fact that would replace several, and the facts it would replace. **Merge** archives those and keeps the one; **Keep both** leaves them as they are, and the same facts are not proposed again.

**I keep using these. Are they still true?** lists old facts: ones you have not written, changed or confirmed for half a year (or that Janus learned that long ago) and that Janus has looked up at least five times. Each line says when you last confirmed it, or when Janus learned it, and how often it was used. **Still true** confirms it for another half year, **Change** corrects it, **Forget** deletes it. At most three are asked at a time, each only once, and they also stand under **Waiting for you**. A fact you do not answer stays as it is.

The search box finds facts by meaning and by words. **All facts, with their sources** lists every fact with its evidence, verification and place in the memory index.

Adding a fact whose summary matches an active fact (ignoring case) refreshes that fact instead of creating a duplicate.

### Verification

Each fact shows how far it was checked:

| Badge | Meaning |
|---|---|
| unverified | Janus wrote it and the memory review has not checked it yet |
| confirmed | You wrote or edited it, or its chat supports it as written |
| corrected | The memory review rewrote it to match its chat |
| unsupported | Its chat does not mention it. It is kept, but never added to the memory index on its own |
| contradicted | Its chat says otherwise, so the memory review archived it |
| one-off | It only mattered for one piece of work, so the memory review archived it |
| moved | It only matters for one topic, so the memory review made it a note there and archived it here |

A checked fact shows the **Evidence**: the exact words from the chat that support it.

### Memory review

The **Memory review** built-in automation runs every night (03:17 UTC; change or switch it off on the Automations page). It is the "dreaming" step from Anthropic's research on agent memory:

1. **Learn.** The review reads up to 30 chats that changed since it last read them and had no message for 30 minutes, and stores at most 5 facts per chat. Each fact needs an exact quote from something you wrote yourself. A fact describes you or something else in broad strokes: who someone is, a general preference, a standing wish ("always answer in German"), a decision or plan that matters. A job ("create a topic") or a wish about one detail of one piece of work ("make that button light green") is not stored, unless you ask Janus to remember it. What matters for one subject only ("to Ruhpolding by car, not by bus") becomes a [note on its topic](#notes-on-a-topic). Replies with a prompt-injection notice are left out. A chat that was read also becomes searchable on the Search and connections tab. Entries that are already stored but are no facts in this sense are archived, never deleted, or become a note on their topic: tick **Show archived** under **All facts** to see them. What you wrote, confirmed or pinned, or asked Janus to remember in a chat, is left alone.
2. **Check.** Up to 8 facts Janus wrote are compared with the chat they came from. Unchecked facts go first, then the ones Janus uses most. A fact is only confirmed with an exact quote from the chat.
3. **Propose merges.** For facts that say the same thing the review proposes one fact instead. Nothing is merged until you say so on the Memory page.
4. **Promote.** The review picks the confirmed facts every chat should start with: the memory index.
5. **Sort.** Facts without a group get one for the About you tab.
6. **Suggest skills.** What you keep asking for can become a [skill](#skill-suggestions).

Facts you wrote or edited yourself are never checked, changed or offered for a merge by the review; only your own **Compact Memory** merges them, and that one merges at once because you asked for it. When Janus edits one of your facts, it becomes Janus's fact and is checked against the chat it was edited in. A checked fact is checked again after 90 days, or after 14 days when it is likely to change (a plan, a current status), and twice as often when Janus uses it. The review shares the monthly token budget of knowledge extraction and wiki synthesis. With a cloud utility model, the chats it reads are sent to that provider. When you switch the review off, Janus learns nothing from your chats by itself, suggests no skills, and new chats are not added to the knowledge search.

### The memory index

Janus starts every chat and every automation run with a short memory index: at most 15 facts, about 2,000 characters. It holds the facts you pinned and the ones the memory review confirmed and promoted. Everything else stays searchable, and Janus is told to look there before it answers something that depends on your preferences, people, projects or earlier decisions.

Use the **Index** menu on a fact to decide yourself:

- **automatic**: the memory review decides;
- **pinned**: always in the index, first;
- **hidden**: never in the index.

### Compaction

Facts pile up and overlap. Click **Compact Memory** on the All facts tab to clean them up:

1. The utility model reads your 100 most recently updated active facts.
2. It merges facts that say the same thing into one new fact.
3. The originals are archived, not deleted, and point to the merged fact.

The **Compaction status** card shows the last run's status and summary. Only one run per user runs at a time.

### Search

Memory facts and topics are searchable by meaning and by keyword once an embedding model is set (Settings → AI & Models → Search, speech & images). The knowledge-index worker embeds new and changed facts in the background. To embed everything at once, run:

```bash
janus knowledge reembed          # missing or stale embeddings only
janus knowledge reembed --force  # everything, and rebuild the keyword index
```

Without an embedding model, search falls back to keyword matching.

## Topics

A topic is something going on, such as a project, a deal or a trip, and it ends one day. **Knowledge** is what stays: a concept, a person, a place, an organization. The Topics tab holds both, and the switch at the top of the list changes between them. Every topic and every knowledge entry has one page.

- **Topics** lists the running topics, pinned ones first, then the latest. The arrow next to a topic shows its subtopics and its knowledge. **Watching**, **Snoozed**, **Finished** and **Ignored** are folded away below.
- **Knowledge** lists the entries under their [groups](#group-knowledge). Without groups it is one list, by date or name and by kind.
- **The search** covers both lists and the text of the pages.
- **New versions to check** names the pages for which Janus [proposes a new text](#reading-and-editing).

On a wide screen a page opens beside the list, on a phone in its place.

### Link topics and knowledge

Knowledge can belong to any number of topics. It stays when a topic is finished or deleted.

- **On a topic's page**, **Link something** finds concepts, people, places and other topics by name. When nothing has the name, **New concept** makes an entry. Below, Janus offers what the topic's mail mentions often.
- **On an entry's page**, **Came up in** names its topics, finished ones too. **Link a topic** adds one.
- **×** takes something out. Both sides stay.
- Linking a topic files it under the other one as a **subtopic**. A topic sits under one other topic at most, so it moves there.

What you link or create is kept even when no source mentions it. You can delete an entry as long as no source mentions it; otherwise Janus would find it again.

### Group knowledge

Groups are the headings of the Knowledge list, such as "Travel" or "Home and building". An entry is in one group at most.

Janus suggests groups when at least 10 entries have none. **I can sort this list** appears above the entries; **Look at it** shows every suggested group:

- Change its name, or take entries out with **×**.
- **Use this group** or **No** answers one, **Use all groups** takes them all with your changes.
- **Put away** is for entries that only came up in passing, such as the sender of a newsletter. They lose their text and leave the list, and the search still finds them. Janus never suggests this for what you linked, created or edited.

Nothing moves before you answer, and Janus asks about each entry once. **Suggest groups for these**, under **Not in a group yet**, lets it think again.

You can also do it by hand. An entry's page has **Put into a group**, which makes a new group when none has the name, and **Put away** or **Bring back**. Unfold a group to **Rename** or **Dissolve** it; its entries stay. Linking an entry that is put away to a topic brings it back.

The suggestions come from the automation that [writes the pages](#writing-pages), so they need **Wiki synthesis** switched on. The utility model sees the names, kinds, short descriptions and topics of the entries.

Janus uses active topics to group the digest and as context in chat.

### How topics appear

- **From mail.** When mail is processed, Janus extracts topics from messages in scope. By default that is IMPORTANT and DIGEST mail; SPAM and IGNORE mail never counts.
- **Manually.** Create a topic with **New** on the Topics tab, with a title, a description and **marker keywords**. Mail that contains a marker keyword is attached to the topic.
- **In chat.** The `topics` toolbox lets Janus list, search, create and update topics, and put threads, tasks and automations under one.
- **As a group.** **New** → **Group** creates a topic that only gathers others, such as "ETO Explorer" above its parts, or "AI" above everything about AI. Fill it with **Link something** on its page. With marker keywords it also [gathers new mail](#how-groups-gather-mail). It stays out of the dashboard's topic widget and the briefing.

An extracted topic starts as a **candidate**. It becomes **active** once enough distinct emails mention it (two by default).

| Status | Meaning |
|---|---|
| candidate | Seen, not yet confirmed |
| active | Tracked and shown |
| snoozed | Hidden until a date |
| resolved | Done |
| ignored | Never updated again |

You can **pin** a topic to keep it visible. A pinned topic also gets a text written by Janus.

### How groups gather mail

Give a group **marker keywords** when you create it, or later on its topic page under **What Janus knows this topic by**. They are optional, and so is a group's description. New IMPORTANT and DIGEST mail that contains one of them in its sender, subject or text goes to the group.

- **Whole words.** A group's keyword matches whole words, in upper or lower case: "AI" matches "AI weekly" but not "mail", and "CCS" matches "CCS-1234". The keywords of other topics also match inside longer words.
- **One group per mail.** When several groups match, the narrower one wins if one sits above the other. Otherwise a keyword in the sender or subject counts more than one in the text, then more matching keywords, then the longer keyword, then the older group.
- **New topics go under the group.** A topic Janus finds in such a mail is filed under the group. It still starts as a candidate and needs a second mail.
- **No topic per ticket.** When the subject or the topic's title names a ticket such as `CCS-1234`, the mail stays with the group and Janus starts no topic for it. You can still create one yourself.
- **What is there stays.** Topics that exist already are not moved by themselves and keep getting their mail. To sort them and older mail in, see below.
- **Closed groups rest.** A resolved or ignored group takes no mail.

In the digest, a mail that belongs to a group is listed under the group.

**Older mail and topics.** Keywords only sort new mail. **Look for what fits** on the group's page searches what is already there and shows it before anything changes:

- **Mail** that the rules above would give to this group and that is in no group yet.
- **Topics** that are filed nowhere yet and whose title contains a keyword, or else more than half of whose mail fits. Untick what should stay where it is.

Then **Add … and file …** adds the mail and makes the ticked topics subtopics. Nothing is deleted, and a topic keeps its status and its mail. You can repeat it at any time; it finds only what is new. To take a topic out again, use **×** next to it on the group's page.

### The topic page

The list and every topic label in the app lead to the page of a topic. It shows its text, or its description until one is written, what you [linked](#link-topics-and-knowledge), and what happens about it:

- **Threads**, with what Janus is doing in each. **Talk about this** starts a new one; Janus knows what topic it is about.
- **Your tasks**. Tick them off there, or add one.
- **Automations**, with their last and next run.
- **Artifacts** Janus made for it, such as a comparison or a letter.
- **Mentioned in:** the newest mail about the topic, and events made from the topic or from that mail.

Above all that stand its [notes](#notes-on-a-topic). The page of a group shows only what is linked to it and its mail.

A thread, a task, an automation or an artifact belongs to one topic at most. Choose **Add to a topic** at the top of a thread or on an automation's card, or tell Janus in chat. A task you add on the topic page belongs to it, and shows the topic on the Day page and beside the chat; Janus can file any other task when you ask in chat. Janus can also put a new thread under a topic by itself. A [run](runtime-triggers.md) shows the topic of its automation, or else of its chat. Deleting a topic deletes its text and its notes and keeps everything else that belonged to it.

### Notes on a topic

A note holds what matters for one topic and nowhere else, such as "to Ruhpolding by car, not by bus". Something that is true in general ("prefers the car") is a [memory fact](#agent-memory) instead.

- **You** write, change and delete notes under **Notes** on the topic page.
- **Janus** writes one when you ask it in a chat to remember something about a topic, and the nightly [Memory review](#memory-review) takes them from your chats. When the subject has no topic yet, the review creates one as a **candidate**, without asking you.

A thread about the topic knows its 20 newest notes, and Janus sees them whenever it looks up the topic. When two notes disagree, the newer one counts. A topic is not a calendar event: a trip can have several events or none, and its notes stay with the topic.

### Evidence

Mail that mentions a topic is the evidence behind it. **What Janus knows this topic by**, at the end of the topic page, shows the newest of it and the marker keywords.

### Preferences

Topic tracking follows per-user preferences. They have no settings page yet, so the defaults apply:

| Preference | Default |
|---|---|
| Extraction scope | IMPORTANT and DIGEST mail |
| Minimum confidence | medium |
| Mentions to confirm a candidate | 2 |
| Most active topics in context | 10 |
| Link reminders, group the digest, chat context | on |

## Year in Review

The **Year in Review** tab (`/memory?tab=review`) shows a calendar year grouped by topic. Use the arrows to go back to earlier years, as far as Janus has data.

- **Totals:** emails, finished tasks, past events, new topics, new memory facts, and the chats you started.
- **Topics through the year:** one row per topic and one column per month. The number is how much happened; a stronger color means a busier month.
- **Timeline:** select a topic to read its year month by month. Tasks, events and important mail come first when a month is crowded, and an email thread is listed once.

A subtopic counts toward the topic at the top of its tree, so filing topics [under a group](#link-topics-and-knowledge) also tidies the review.

What a topic's timeline contains:

- mail Janus linked to the topic, except SPAM and IGNORE;
- planner tasks you finished and past planner events that came from the topic or from its mail.

Finished tasks and events with no topic appear under **Without a topic**. Topics that are still candidates, and ignored ones, are left out. Events and tasks from imported calendars and boards are not included, because they carry no topic.

The review is computed when you open it. No model is called, and nothing leaves your instance.

### Year wrapped

**Wrap up** turns the shown year into a short story, just for fun: your numbers, your rhythm (busiest month, fullest day, longest streak of days with a finished task) and up to five noteworthy topics. Move with **Next** and **Back** or the arrow keys.

- Janus counts the numbers itself. Your [chat model](configuration.md#ai-models) picks the topics and writes the texts.
- The model is only called when you press the button. It gets the names of your 12 busiest topics, up to six mail subjects for each, and counts; no mail text, senders, task or event titles. With a cloud provider, that data leaves your instance.
- The story is not stored. It stays available until you reload the page; **Write again** asks the model for a new one.
- When the model cannot be reached, you still get the numbers and your busiest topics.

## Documents

The Documents tab lists every knowledge source and lets you upload files. Janus also stages mail attachments automatically.

- **Formats:** PDF, Word (`.docx`), Excel (`.xlsx`), PowerPoint (`.pptx`), text, Markdown, CSV, HTML and mail (`.eml`).
- **Size:** up to 10 MB per file.
- **Parsing:** PDF and Office files need the optional `documents` extra (`uv sync --extra documents`). Without it, only plain text, Markdown and CSV are read; other files are listed as skipped, with the reason.

Filter the list by **Source type** to see mail, chats, WhatsApp chats, calendar events, planner tasks or uploads. Deleting a source removes its passages and everything the knowledge graph learned from it.

## Artifacts

An artifact is something Janus made and you keep: a letter, a comparison, a picture. It belongs to you, not to the chat it was made in, so it stays when you delete that chat. The Artifacts tab lists them all, last changed first, and searches their titles.

- **What becomes an artifact.** A text, a table or a chart that Janus saves, because you asked for it or because you will want it again. Every picture Janus draws, and every Google Doc or Sheet it creates, becomes one by itself. A file you give Janus is a [document](#documents), not an artifact.
- **In the chat** it is a card with its title and version. **Open** shows it beside the chat.
- **Versions.** When you ask for a change, Janus adds a version, with a short note on what changed. Every version says where it was made, and you can open each one again. The last 50 are kept. A changed picture is drawn anew from the new wish, so details can differ.
- **Topic.** An artifact made in a thread or by an automation starts with the topic of that thread or automation. Change it under **Belongs to**.
- **Ask for a change** starts a chat message about this artifact.
- **Delete** removes the artifact with all its versions. Janus cannot delete one. A Google file stays in your Drive, and a picture stays in a chat that still shows it.

For a Google file, Janus knows only the versions it made itself. What you changed in Google since then is in Google; **Open in Google Docs** or **Open in Google Sheets** leads there.

## Knowledge graph

### Ingestion

Janus turns your data into knowledge sources and splits each one into passages (chunks):

- mail (not SPAM or IGNORE) and its attachments,
- chats with Janus, once the nightly [Memory review](#memory-review) has read them, and WhatsApp chats,
- planner tasks and calendar events,
- uploaded documents.

The knowledge-index worker picks up new and changed data in small batches and embeds the passages. It runs unless `JANUS_KNOWLEDGE_INDEX_WORKER_ENABLED` is off. To ingest everything that exists already, run `janus knowledge backfill`.

### Search

**Search your knowledge** on the Search and connections tab searches mail, chats, calendar, tasks and documents. In chat, Janus uses the `knowledge` toolbox for the same search.

Retrieval is hybrid. Janus filters candidates first (by source type, date or entity), then fuses two rankings:

- **direct:** vector similarity plus keyword matches on the passages;
- **graph:** passages that mention the entities your query names, and their neighbours up to two relation hops away.

Only your query is embedded; no chat model reads your data during a search.

### Flagged passages

When a passage Janus finds looks like instructions aimed at an AI, the reply ends with a **Safety notice**, and Janus holds back actions with outside or lasting effects for that reply. Ordinary text can look like that too, such as a signature line `Assistant: Maria` or a mail about chat software.

**Flagged passages** on the Search and connections tab shows you which ones they are. Click **Check passages**: Janus runs the same detector over your stored passages, newest first, without calling a model. Each result names its source and the rule, and marks the words that match. Invisible characters are written out, such as `‹U+200B›`. The text is shown as plain text, and Janus itself cannot read this list. To get rid of a passage, delete its source (the mail, the chat, or the document).

### Entity extraction

The **Knowledge extraction** card switches the built-in automation `builtin.knowledge` on or off. It is off by default.

When on, every 30 minutes the utility model reads newly ingested passages and records:

- **entities** of six types: person, organization, project, place, product and concept;
- **relations** between them, each with the passage that supports it.

Extraction stays within a **monthly token budget** (2,000,000 tokens by default). The card shows the tokens used this month, the calls made and the passages waiting. Set your own budget there. Wiki synthesis draws from the same budget.

!!! warning "Cloud models"
    If your utility model is a cloud model, turning extraction on sends the text of all ingested sources to that provider. Pick an Ollama model as the utility model under Settings → AI & Models to keep it local.

### Merge review

Janus merges two entities on its own only when their normalized names or aliases match exactly. Similar names, such as "ACME" and "Acme Corp", land under **Possible duplicates** instead. Names that only sound alike are usually different entities, so a suggestion needs one of:

- one name holds every word of the other ("ACME" and "Acme Corp"); for people, the shorter name needs at least two words, so "Stefan" is never matched to every Stefan;
- one typo in one word of at least six letters, with the same first letter ("Northwind Logistcs" and "Northwind Logistics"); never for people, so "Stefan Abert" and "Stefan Ebert" stay two people.


- **Accept** merges the duplicate into the suggested entity, with its mentions, relations and names.
- **Reject** keeps both. The pair is never suggested again.

The **Entities** list below can be searched and filtered by type. Select an entity to see its mentions and relations.

## Page texts

Janus can write the text of a page: for every active or pinned topic, and for every entity mentioned in at least five passages or linked by you, unless it is [put away](#group-knowledge). These pages are your wiki. Each text is Markdown written from the passages and memory facts behind its subject. Statements cite their sources with `[n]` markers.

### Writing pages

The **Wiki synthesis** switch behind the gear on the Topics tab turns the built-in automation `builtin.wiki` on or off. It is off by default. When on, it runs every 60 minutes:

1. It creates missing pages.
2. It finds pages whose inputs changed.
3. It rewrites up to five of them with the utility model.
4. It [suggests groups](#group-knowledge) for entries that have none.

The same cloud-model warning as for entity extraction applies.

### Reading and editing

Each page has two views:

- **Page:** the text. Click a `[n]` marker to jump to its source.
- **Sources:** every citation with the passage or memory fact it points to, the linked entities and the linked facts. A source deleted since the page was written is marked as unavailable.

You can edit a page yourself. From then on it is marked **Edited by you**, and Janus no longer overwrites it: its rewrites arrive as **proposed revisions** that you accept or dismiss.

**Write it myself** starts the text of a topic that has none yet. **History** lists every published revision. **Restore** brings an earlier one back.

### Links between pages

Below the text, **Linked from** lists the pages whose text links here, and **Subpages** the pages that were filed under an entry's page.

Pages link each other with `[[Page Title]]` (or `[[Page Title|label]]`). When Janus writes a page, it is told the titles of its parent, its subpages, the knowledge linked to it and the pages named in its sources, and links those where the text mentions them. A new page shows up as a link the next time Janus rewrites a page anyway.

A topic's text is written from its own sources plus the passages that its subtopics and its linked knowledge cite, so a group has something to cite even without sources of its own. It is rewritten when they, or the passages they cite, change.

### Proposed edits from chat

With the `wiki.propose` toolbox, Janus can propose a new text for a page from chat. The proposal waits on the page until you accept or dismiss it. The `wiki` toolbox lets Janus list and read pages, including the pages above and below the one it reads.

### Graph view

**Graph** at the top of the Topics tab shows how your topics and entities connect:

- **topic → entity** edges, weighted by the passages that link them;
- **entity → entity** edges, labelled with the relation.

Select a node to highlight its links and **Open wiki page**. **Show table** lists every link as text.

## Character

Settings → Character holds two things: the stable **character profile** and the adaptive **character state**.

### Character profile

The character profile is Janus's constitution. It is rendered into every system prompt, in chat and in automation runs. Your identity text and additional instructions come back at the very end of the prompt, after all tool and safety rules, so they shape how every message sounds. A character text longer than 1,500 characters is not repeated there, so keep what matters for the voice short.

The voice applies to what Janus says to you. Mail, messages and documents it writes for others stay neutral unless you ask for something else.

| Field | What it does |
|---|---|
| Name, identity | Who Janus is |
| Values and boundaries | Core values and non-negotiables, one per line |
| Additional instructions | Free text appended to the constitution |
| Memory instructions | Replaces the built-in rules for which chat facts get remembered |

**Hear a sample** answers a message of your choice as the character you are editing, before you save. It makes one call to your chat model, talks about an invented day, and reads none of your data. It uses the saved character state, so save a new tone first.

**Prompt preview** shows the rendered system prompt and the effective memory rules before you save.

### Character state

The character state is the part Janus may adapt:

| Dimension | Values |
|---|---|
| Tone | neutral, warm, formal, direct, playful |
| Verbosity | brief, balanced, detailed |
| Proactivity | reactive, balanced, proactive |
| Current focus | One line of free text, up to 200 characters |

**Neutral** and **balanced** add nothing to the prompt: your character text alone decides. Every other value is explained to the model in a sentence, for example what playful means and when to drop the jokes.

You control it in four places:

- **Current adaptive state:** edit it directly. Your edits apply at once. **Reset to defaults** restores the defaults from your bounds.
- **Bounds and defaults:** choose which values are allowed per dimension, and the default. A state outside the bounds is refused, whoever asks. Narrowing the bounds pulls the current state back inside them.
- **Proposals:** in chat, Janus can propose a change with the `character.propose` toolbox. **Approve** or **Reject** it. You can have at most five open proposals. Automation runs can never propose changes.
- **History:** every change, who made it and the state before it. **Restore** returns to an earlier state.

Janus reads its own state with the `character` toolbox. A proposed focus that looks like a prompt injection is refused.

## Skills

A skill is a named block of instructions, in the `SKILL.md` format. Janus's system prompt lists every skill in one line, its name and description, so write the description as "when to use it". Janus loads a skill's full instructions with the `read_skill` tool when it needs them. The mail classifier, which has no tools, still gets every skill's full text.

Every signed-in user can read the library on Memory → Skills. Admins can also:

- create, edit and delete skills;
- describe a goal under **What should this skill do?** and let the design assistant draft the skill;
- **Import from GitHub community catalog**: Janus lists the `SKILL.md` files in the `anthropics/skills` repository and imports the one you pick.

### Skill suggestions

When you keep asking for the same thing and Janus keeps handling it the same way, Janus writes a skill for it and suggests it (to admins). The nightly [Memory review](#memory-review) does this in three steps:

1. **Find.** It compares what you asked for in the last 30 days and how Janus handled it, and groups the requests that want the same thing. A group counts when it comes from at least five different chats and most of its requests used the same tool. Repeating a request within one chat does not count again; in the main chat, which never ends, each day (UTC) counts as one chat.
2. **Check.** It reads those requests again, with the answers and what you said next, and decides whether a skill is worth writing. If not, you see nothing.
3. **Write.** It writes the finished skill, with the corrections you gave. If a skill in the library already covers part of it, it writes the next version of that skill.

The suggestion says what you asked for, in how many chats, and what Janus would do from now on. **Read the whole skill** shows the text.

- **Save skill** puts it in the library.
- **Change it** opens it in the editor first.
- **Not useful** closes it for good. Janus looks at the same wish again only after as many new chats, and then knows that you turned it down.

**Suggest a skill when I ask for the same thing in** sets how often is enough: 3, 5 or 10 chats, or never.

At most three groups are checked per night, within the monthly token budget of the memory review. With a cloud utility model, the requests, the tools used and the beginnings of the answers are sent to that provider. What the tools returned is not. Everyone on the instance shares the library, so Janus is told to leave private details out of a skill; read it before you save it.

### Who can change skills

The library is shared by every user on the instance, so a skill steers everyone's Janus.

- In chat, only admins get the `skills` toolbox. It always asks for approval.
- On Memory → Skills, only admins can create, edit, delete or import skills. Other users see the library read-only; the API answers their writes with 403.

See [Tools](tools.md) for how toolboxes and approvals work, and [Automations](runtime-triggers.md) for the built-in automations mentioned above.
