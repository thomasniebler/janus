# Memory

What Janus keeps, what it can find, and what it reads without being asked. The user's side is in [Chat](../chat.md#what-janus-remembers-of-the-main-chat) and [Knowledge](../knowledge.md#agent-memory).

## Three layers

Keeping something and reading it are separate decisions. Everything is kept; little is read.

| Layer | What it holds | Who reads it |
| --- | --- | --- |
| **History** | every message, tool call and UI block of every conversation (`conversation_messages` and its children) | nobody by default; the user by scrolling or opening a thread, Janus through `read_thread` and `open_history` |
| **Searchable memory** | memory facts (`agent_memory_facts`), lines of finished work (`chat_episodes`), the knowledge index (`knowledge_chunks`, entities, wiki) | Janus, when it searches: `search_memory`, `search_history`, `search_knowledge` |
| **Active memory** | what stands in a prompt without a search | every model call |

A row moves between the layers by rules the code owns, never by a model's choice alone: the memory review promotes facts, the condenser folds the main chat, and time lets finished work leave.

## Active memory

What a turn of the main chat carries, and its bound:

| Part | Bound | Source |
| --- | --- | --- |
| Memory index | 15 facts, 2,000 characters | `memory_curation.index_facts` ([memory index](background-workers-runtime.md#chat)) |
| Notes on what is still open | 4,000 characters (`MAX_SUMMARY_CHARS`) | `conversations.summary` |
| Newest turns, word for word | 20 to 40 turns (`KEEP_TURNS`, `CONDENSE_AT_TURNS`) | the session history |
| Open threads | 15, each with state and the start of its newest reply | `ChatThreadService.overview` |
| Finished work | 12 lines (`PROMPT_LINES`) of the last 30 days | `chat_episodes.prompt_block` |

A thread carries its task and its own messages, an automation run the memory index. Neither gets the lines of finished work or the main chat's notes.

The bound does not grow with the age of the instance: the notes hold only what is open, and finished work is one line that leaves after 30 days.

## Notes on a topic

A memory fact is true everywhere; a `topic_notes` row matters for one topic only ("to Ruhpolding by car, not by bus"). `services/topic_notes.py` owns them. A topic is a subject, not a calendar event: an event belongs to a topic through the mail or topic it came from, and has no notes of its own.

- **Written by** the user (topic page, `by_user`), by `add_topic_note` in a chat, and by the [memory review](background-workers-runtime.md#memory-review), which also moves stored facts there. The same text is kept once per topic. A note carries the time it was said (the chat's last change, or the moved fact's), so what the review writes at night never outranks what the user wrote since.
- **Choosing the topic.** The review offers the model the 60 topics last heard of and takes an id or a title. An unknown title becomes a `candidate` topic (`origin=auto`), which mail can later confirm. A group, an ignored topic and a suspicious title get no note.
- **Read by** the prompt of a thread about the topic (20 newest, escaped, in `<topic_notes>`), and by `search_topics` and `get_topic_detail`. They are in neither the memory index nor the prompt of other chats. A note that looks like a prompt injection is left out.
- **Deleted** with their topic. After a suspected injection `add_topic_note` and `delete_topic_note` do nothing.

## Lines of finished work

A `chat_episodes` row is what stays in active memory of something that is finished: a title, one line of result, when it happened, and where the original is. `services/chat_episodes.py` owns them.

| Kind | Stands for | Original | Written by |
| --- | --- | --- | --- |
| `thread` | a thread marked as done | the thread (`conversation_id`) | `sync_threads`, from `conversations.done_at` |
| `section` | a finished subject of the main chat | messages `first_message_id` to `last_message_id` of the main chat | the condenser, through `add_sections` |

- **Thread lines follow the thread.** `sync_threads` runs before every turn of the main chat and when the lines are listed. A done thread gets a line, a thread that was opened again loses it, and a thread that was done anew gets a new date. Nothing else has to tell the module that a thread closed.
- **The result line.** A new thread line starts with the start of the thread's newest reply (`result_by = preview`). `start_writing` then lets the utility model write one line from the thread (a daemon thread, at most `LINES_PER_PASS` lines, one attempt per user in `RETRY_SECONDS`), stored with `result_by = model`. When the model fails or answers nothing, the preview stays (`kept`). A line the condenser wrote is `model` from the start.
- **Sections.** The condenser answers with JSON: the notes on what is open, and `finished`, each entry with a title, a result and the numbers of the first and last message it covers. `add_sections` maps the numbers to message ids and stores a line for each, one per first message. An answer that lacks either part folds nothing, so no message leaves the model's history without notes.
- **Fading.** `fade` is the time since the line was last used (`recalled_at`, else `happened_at`) over `ACTIVE_FOR` (30 days). Below 1 the line is active: it stands in the prompt and in the main chat, paler with age. From 1 it is in neither, and stays searchable for good. Nothing is deleted by age.
- **Recall.** Opening the original restarts the 30 days and counts (`recall_count`): `open_history` by Janus, the line's button or opening the done thread by the user (`recall`, `recall_thread`). Reading the list or a search hit does not.
- **Search.** `search` matches the words of a query against title and result, and at half weight against the original messages of the hit's range, newest first on a tie. It is a substring match in SQL, the same on SQLite and PostgreSQL. Word forms are handled on the query side (`services/search_terms.py`): each word is cut to a stem its other forms contain ("Rechnungen" to "rechnung", "invoices" to "invoic") and searched with and without umlauts, so no index and no language setting is needed; meaning-based search over chats is the knowledge index's part.

### In the prompt

`websocket/chat.py` adds two blocks to each message of the main chat, neither stored: the open threads, and the active lines under the sentence that names `search_history` and `open_history`. `_MAIN_CHAT_NOTE` in the system prompt says that Janus does not get everything, and that it must look before it says what was said earlier.

Titles and results come from a model that read mail, pages and tool output. They are data: the block is spotlighted as `finished_work` ([prompt assembly](llm-agent-safety.md#prompt-assembly)), a line with a suspicious title or result is withheld (`chat_threads.unsuspected`), and a section the condenser wrote from messages with a suspected injection is not stored. `open_history` returns the original as untrusted output.

### Tools

The `threads` toolbox gives the main chat two more tools ([Threads](../tools.md#threads)):

- `search_history(query)`: up to 10 lines, active or faded, each with its `memory_id`.
- `open_history(memory_id)`: the original, the newest 20 messages of the thread or of the section, and a recall.

### API

`api/chat_episodes.py`, for the signed-in user only:

- `GET /api/conversations/main/episodes`: the active lines, newest first, at most 40, with `fade` and `fades_at`.
- `POST /api/conversations/main/episodes/{id}/open`: the original of a line and a recall. A section comes with its messages; a thread line names its thread, which the client opens as a chat.

## What a visit shows

The main chat opens short. The client decides it from two times, without a second copy of the messages:

- `conversations.seen_at` is when the user last had the main chat in front of them. `POST /api/conversations/{id}/read` sets it.
- `lib/chatVisit.ts` keeps one visit per tab: `since` is `seen_at` when the visit began. It tells the server at the start, when the tab is hidden and when it comes back. A tab that was hidden for more than two minutes (`AWAY_MS`) begins a new visit.

`transcriptWindow` in `components/features/chatWindow.ts` builds the rows from the newest page of messages: everything after `since` under a divider ("3 new since yesterday"), four messages above it (`KEPT_ABOVE_NEW`), or the newest six when nothing is new (`KEPT_WITHOUT_NEW`). A further pull at the top shows 20 more (`EARLIER_STEP`) and loads older pages as needed.

Done threads the user has seen are not shown as cards and reports: they are lines. `FinishedWork` shows the newest five above the transcript with the rest behind a count; a line opens its thread, or unfolds the messages of its section in place. A question that is still open in an earlier part stays in view, whatever its age.

`ChatTranscript` opens at the divider, or at the newest message when nothing is new, and holds that place until the user scrolls by hand.

## History timeline

An optional page that shows the layers above as a picture: topics as bars over time, with the decisions made in them. The user's side is in [History](../history.md).

It is built as an add-on that depends on the chat and its memory, never the other way round:

- **Own code and tables.** `services/history_timeline.py`, `api/history.py`, `models_history.py` (`history_timeline_settings`, `history_decisions`, `history_scans`). Nothing in the chat, the prompt, the tools or the memory imports them or reads these tables, so a model never sees a noted decision.
- **Off by default, per user.** `GET /api/history/timeline` answers 404 and nothing is read while the switch is off. Switching off keeps what was noted; a pass that is running stops before its next model call and drops the answer it was waiting for.
- **Topics need no data of their own.** `timeline` reads the open threads and the `chat_episodes` rows: a thread runs from `created_at` to `done_at`, a subject of the main chat from its first to its last message. A line that has faded from active memory is `faded`.
- **Decisions are the one thing it adds.** `collect` runs beside a request for the timeline, at most one pass per user at a time and one every two minutes (15 after a failure). A pass reads up to 4 conversations (the main chat and its threads) from where the last pass stopped (`history_scans`), 60 messages of each, and asks the utility model for `{"decisions": [{"text", "at"}]}`. A conversation is read once it has 6 new messages, or any when the thread is done. A chat that existed before the first pass is read from its newest 300 messages on. An answer that is not that JSON leaves the part unread.
- **A decision** keeps its conversation and the message it was made in. In the main chat it belongs to the finished subject whose range holds that message, else to the row "Main chat". `GET /api/history/decisions/{id}/context` returns two messages before and after.
- **Safety.** The conversation goes to the model escaped inside `<conversation>` with a do-not-follow sentence. A decision is cut to one line of 140 characters and dropped when it reads like a prompt injection. It is shown as plain text.
- **Deleting.** The rows go with their conversation through ORM cascades declared in `models_history.py`, so the chat's own model does not name the timeline.

A general plugin mechanism does not exist. The timeline shows the shape one would take: own module, own tables, a per-user switch, and reads only through the services of what it extends.

## Storage

Selective memory needs no other database. The lines are rows with two short text columns, the search is a substring match over a few hundred rows per user, and the vector side stays where it is ([knowledge index](data-model-migrations.md#postgresql)). SQLite and PostgreSQL behave the same here.

## Limits

- Lines exist for the main chat only. The iOS app and the companion show the main chat without them.
- Memory facts do not fade by themselves; their life is the [memory review's](background-workers-runtime.md#memory-review), which asks the user once about an old fact Janus keeps using (`services/memory_aging.py`).
- The review does not decide everything by itself: an entry it cannot tell from a one-off, and a merge of overlapping facts, wait as proposals for the user's word (`services/memory_proposals.py`).
- Without a utility model nothing is condensed, so no sections are written. Thread lines still appear, with the start of the newest reply as their result.
