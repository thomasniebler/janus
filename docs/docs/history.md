# History

The **History** page shows what you and Janus worked on as bars over time, and the decisions made on the way. It is a page of its own, apart from the chat: the [main chat stays short](chat.md#a-short-main-chat), and History is where you look back.

It is optional and off until you switch it on.

## Switch it on

Open **Settings → Appearance** and tick **Show the History page and note decisions for it**. **History** then appears in the navigation. Untick it and the page is gone again.

While it is on, the utility model reads your main chat and your threads to note decisions. With a cloud utility model, that text is sent to its provider. While it is off, nothing is read for it. The chat and [what Janus remembers](chat.md#what-janus-remembers-of-the-main-chat) do not depend on the page in either state.

## What you see

Each row is a topic:

- a **thread**, from its start until it was marked as done;
- a **subject you settled in the main chat**, from its first message to its last.

| Mark | Meaning |
| --- | --- |
| Yellow bar to the right edge | Still open |
| Green bar with ✓ | Finished, and Janus still has its line in mind |
| Grey bar with ✓ | Finished and faded: Janus finds it only by searching |
| Blue diamond | A decision |

Press a row to see the topic below: when it ran, what came of it, and its decisions with their dates. Press a decision to read the messages around it. **Open the thread** takes you to the original.

**Decisions** hides or shows the diamonds, **Open only** leaves out what is finished, and **30 days**, **3 months** and **Year** set the time shown.

On a phone the same topics are a list by month, with the decisions under each.

## Where decisions come from

The utility model reads new parts of your main chat and threads now and then, after you open the page, and notes what was decided: an option that was taken, a date, a price or a rule that was fixed. A decision made in the main chat outside any finished subject stands in the row **Main chat**.

- A chat from before you switched the page on is read from its newest 300 messages on, a part at a time, so older decisions appear over the following visits.
- What counts as a decision is the model's judgment. It can miss one or note something that was only an idea.
- A decision is one line of text. It is never an instruction to Janus, and Janus does not read this list.
- Deleting a thread deletes its decisions. Switching the page off keeps what was noted.
- Without a utility model the page shows the topics without decisions.
