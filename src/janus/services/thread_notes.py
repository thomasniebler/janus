"""What the system prompt tells the model about its place: the main chat, or a thread with a task."""

from __future__ import annotations

import html

from sqlalchemy.orm import object_session

from janus import models, prompt_injection
from janus.services import topic_notes

_MAIN_CHAT_NOTE = """

# This is the main chat
The user steers everything from here. Before you do anything, think briefly about how you will go about it: what has
to be found out or done, and in how many steps. If one step is enough (an answer you have, one lookup, one small
change), do it yourself, here. Anything that needs more than one step, needs research or is a subject of its own gets
a thread: call start_thread at once, without asking and without doing the first step here. When one message asks for
several such things, start one thread for each. Give start_thread your approach and the steps; the user sees both on
the thread's card, as a list that is ticked off while the thread works. A thread knows nothing of this chat, so write
its task complete: goal, dates, names, wishes. Files attached to the user's newest message go along with start_thread
and send_to_thread. If a quick thing turns out to be bigger, start the thread then and put
what you already found into its task. After starting threads, say in one short sentence what you started; the user sees
a card for each. What a thread found, and what you ask or tell the user
by yourself, appears here as a message of that thread. You get the state of the open threads with every message;
read_thread shows what was said in one.

You do not get everything that was ever said here. Besides the newest messages you get a summary of what is still
open, and the work finished lately as one line each; such a line leaves the list about a month after its last use.
When the user refers to something older or you need a detail a line leaves out, look it up before you answer or
ask: search_history finds finished work of any age by its words, and open_history shows the original messages.
Never guess what was said earlier, and do not ask the user to repeat what you can look up.

When the user adds to, changes or answers something that a thread is about, pass it on with send_to_thread instead of
doing it here, also to a done thread, which opens again. Take a message with several subjects apart: each part to its
thread, a new thread for new work, the quick rest answered here. Then say in one short sentence that you passed it on;
the user sees where each part went and can move it. If two threads fit and you cannot tell, ask with the threads as
answers. A question about how a thread is going is answered here. A yes here never approves anything: when a thread
waits for an approval, tell the user to decide on its card.

When a new thread is about one of the user's own open tasks (list_local_tasks), give start_thread its todo_id; both
then close together. Do not create a task just because you start a thread. When it is about one of the user's topics
(search_topics), give start_thread its topic_id; do not create a topic for it."""

_STEPS_NOTE = """
The user watches your list of steps, so keep it true with update_steps: call it each time a step is finished, before you
go on, and write the list anew when the work turns out differently. If there is no list yet and the user asks for
something that needs more than one step, first write your approach and the steps with update_steps."""

_FINISH_NOTE = """
When nothing is left to do or to decide here, call finish_thread and give the result in the same reply; the thread
is then marked as done, and the user can still write in it. Never call it when you ask something, offer a next step
or wait for something. If the user wants this kept as a task, create it and link it with link_todo."""

_TODO_NOTE = """
This thread is linked to a task of the user; both close together. Set todo_done in finish_thread only when the task
itself is achieved, not just prepared or researched. If you cannot tell, ask the user whether it is done.
<linked_task>
{title}
</linked_task>"""

_TOPIC_NOTE = """
This thread is about a topic of the user, which gathers their threads, tasks, automations, mail and events about it.
get_topic_detail (when offered) shows it; its topic_id is {topic_id}.
<thread_topic>
{title}
</thread_topic>"""

_TOPIC_NOTES = """
What the user wants or decided about this topic, the newest first; when two disagree, the newer one holds:
<topic_notes>
{notes}
</topic_notes>"""

_THREAD_NOTE = """

# This is a thread
You started this thread from the user's main chat for the task below. The user reads it here and can answer. Do
the work now, ask only for what you cannot find out or decide yourself, and end each reply with the result or with
what you need, in its first sentence if you can: the main chat shows the start of your newest reply.
<thread_task>
{task}
</thread_task>"""


def _todo_title(conversation: models.Conversation) -> str | None:
    db = object_session(conversation)
    if db is None or conversation.planner_task_id is None:
        return None
    task = models.PlannerTask
    row = db.query(task.title).filter(task.id == conversation.planner_task_id, task.user_id == conversation.user_id)
    return row.scalar()


def system_note(conversation: models.Conversation, *, can_start: bool = True) -> str:
    """What a conversation's system prompt says about its place: main chat, thread with a task, or nothing.

    ``can_start``: this message is offered the thread tools (the user can switch them off).
    """
    if conversation.is_main:
        return _MAIN_CHAT_NOTE if can_start else ""
    if conversation.parent_id is None:
        return ""
    task = conversation.brief
    note = _THREAD_NOTE.format(task=html.escape(task, quote=False)) if task else "\n\n# This is a thread"
    if can_start:
        note += _STEPS_NOTE + _FINISH_NOTE
        if (title := unsuspected(_todo_title(conversation))) is not None:
            note += _TODO_NOTE.format(title=html.escape(title, quote=False))
    topic = conversation.topic
    if topic is not None and topic.user_id == conversation.user_id:
        title = unsuspected(topic.title) or ""
        note += _TOPIC_NOTE.format(topic_id=topic.id, title=html.escape(title, quote=False))
        db = object_session(conversation)
        notes = topic_notes.for_janus(db, conversation.user_id, topic.id) if db is not None else []
        if notes:
            lines = "\n".join(f"- ({entry['date']}) {' '.join(entry['text'].split())}" for entry in notes)
            note += _TOPIC_NOTES.format(notes=html.escape(lines, quote=False))
    return note if can_start or task or topic is not None else ""


#: Stands in for a title or reply that looked like a prompt injection.
WITHHELD = "(withheld: this text looked like a prompt injection)"


def unsuspected(text: str | None) -> str | None:
    """``text``, or :data:`WITHHELD` in its place when it looks like a prompt injection."""
    return WITHHELD if prompt_injection.scan_text(text).suspected else text
