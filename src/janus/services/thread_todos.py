"""Closing threads, and the local task a thread can be linked to.

A thread and its task close together, whoever closes which: Janus at the end of a reply (``finish_thread``), the user
in the thread, or a tick on the task anywhere (:func:`follow_task`, called by ``LocalPlannerService``). A task ticked
off while its thread still works, or waits for an approval, stops nothing by itself: ``conversations.close_asked``
makes the app ask, and :func:`answer_close` takes the answer. Undo opens both again.

Every task of the user can be linked, whichever backend holds it; Jira issues and other read-only ones cannot.
"""

from __future__ import annotations

from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from janus import models
from janus.services import chat_approvals, chat_threads, live_chats, task_backends, work_steps
from janus.services.chat_threads import ChatThreadError
from janus.time_utils import utcnow

#: UI blocks that wait for the user: a thread whose last reply shows one is not finished.
_ASKING_BLOCKS = frozenset({"replies", "mail"})


def _todo(db: Session, thread: models.Conversation) -> models.PlannerTask | None:
    if thread.planner_task_id is None:
        return None
    task = models.PlannerTask
    return db.query(task).filter(task.id == thread.planner_task_id, task.user_id == thread.user_id).first()


def todos_of(db: Session, threads: list[models.Conversation]) -> dict[int, models.PlannerTask]:
    """The linked task of each given thread that has one, by thread id."""
    by_task = {thread.planner_task_id: thread for thread in threads if thread.planner_task_id is not None}
    if not by_task:
        return {}
    rows = db.query(models.PlannerTask).filter(models.PlannerTask.id.in_(by_task))
    return {by_task[row.id].id: row for row in rows if row.user_id == by_task[row.id].user_id}


def link(db: Session, thread: models.Conversation, todo_id: int) -> None:
    """Link a thread to one of its owner's open local tasks."""
    if thread.parent_id is None:
        raise ChatThreadError("only a thread can be linked to a task")
    chat_threads.check_todo(db, thread.user_id, todo_id, thread_id=thread.id)
    thread.planner_task_id = todo_id
    flag_modified(thread, "updated_at")  # sorting threads by their last message: keep the date
    db.commit()


def _is_busy(db: Session, thread: models.Conversation) -> bool:
    runner = chat_threads.runner
    waiting = runner.waiting(thread.user_id) if runner is not None else frozenset()
    return thread.id in live_chats.activities(thread.user_id) or thread.id in waiting or _waits(db, thread)


def _waits(db: Session, thread: models.Conversation) -> bool:
    """Whether the thread waits for an approval."""
    return bool(chat_approvals.waiting(db, thread.user_id, thread.id))


def _close(db: Session, thread: models.Conversation, *, by_janus: bool) -> None:
    thread.done_at = utcnow()
    thread.done_by_janus = by_janus
    thread.close_asked = False
    chat_approvals.drop_waiting(db, thread.id)  # nobody works on it any more
    todo = _todo(db, thread)
    if todo is not None and todo.status != models.TaskStatus.DONE:
        todo.status = models.TaskStatus.DONE
        todo.completed_at = utcnow()


def set_done(db: Session, thread: models.Conversation, done: bool) -> None:
    """The user marks a thread as done, or opens it again; its task follows."""
    if thread.parent_id is None:
        raise ChatThreadError("only a thread can be marked as done")
    if done:
        _close(db, thread, by_janus=False)
        thread.unread = False
    else:
        todo = _todo(db, thread)
        if thread.done_at is not None and todo is not None and todo.status == models.TaskStatus.DONE:
            todo.status = models.TaskStatus.TODO
            todo.completed_at = None
            task_backends.reopen(db, todo)
        thread.done_at = None
    flag_modified(thread, "updated_at")
    db.commit()
    db.refresh(thread)


def check_can_finish(db: Session, thread: models.Conversation, *, todo_done: bool) -> None:
    """Refuse to close a thread whose steps or task are still to do: a result is not always the end of the task."""
    work_steps.check_finished(thread)
    if _waits(db, thread):
        raise ChatThreadError("the user has not answered your approval request yet")
    todo = _todo(db, thread)
    if todo is not None and todo.status != models.TaskStatus.DONE and not todo_done:
        raise ChatThreadError(
            "the linked task is still open; if you cannot tell whether it is done, ask the user in your reply"
        )


def after_reply(db: Session, thread: models.Conversation, *, finished: bool, block_types: set[str]) -> None:
    """Close a thread after a reply that asks nothing: Janus said it is finished, or its task is ticked off.

    No commit of its own. The report stays new: the user has not seen the result yet.
    """
    if thread.parent_id is None or thread.done_at is not None or block_types & _ASKING_BLOCKS or _waits(db, thread):
        return
    todo = _todo(db, thread)
    if finished or (todo is not None and todo.status == models.TaskStatus.DONE):
        _close(db, thread, by_janus=True)


def follow_task(db: Session, task: models.PlannerTask, *, was_done: bool) -> None:
    """Take a changed task's status over to its thread (no commit); a thread at work is asked about, not stopped."""
    is_done = task.status == models.TaskStatus.DONE
    if is_done == was_done:
        return
    conversation = models.Conversation
    thread = (
        db.query(conversation)
        .filter(conversation.planner_task_id == task.id, conversation.user_id == task.user_id)
        .first()
    )
    if thread is None:
        return
    if not is_done:
        thread.done_at = None
        thread.close_asked = False
    elif thread.done_at is None and _is_busy(db, thread):
        thread.close_asked = True
    elif thread.done_at is None:
        _close(db, thread, by_janus=False)
        thread.unread = False
    flag_modified(thread, "updated_at")


def answer_close(db: Session, thread: models.Conversation, *, close: bool) -> None:
    """The user's answer: stop the thread now, or let it finish; it then closes by itself (:func:`after_reply`)."""
    if not thread.close_asked:
        return  # answered on another device, or the thread finished meanwhile
    thread.close_asked = False
    if close:
        _close(db, thread, by_janus=False)
        thread.unread = False
    flag_modified(thread, "updated_at")
    if close and chat_threads.runner is not None:
        chat_threads.runner.forget(db, thread.user_id, thread.id)
    db.commit()
    if close:
        live_chats.stop(thread.user_id, thread.id, drop_waiting=True)


def withdraw_question(db: Session, thread_id: int | None) -> None:
    """Ask nothing when the thread itself ticked off its task: it closes after this reply."""
    thread = db.get(models.Conversation, thread_id) if thread_id is not None else None
    if thread is not None and thread.close_asked:
        thread.close_asked = False
        flag_modified(thread, "updated_at")
        db.commit()


def forget_task(db: Session, user_id: int, task_id: int) -> None:
    """A deleted task leaves its thread as it is; its id may be given to another task (no commit)."""
    conversation = models.Conversation
    db.query(conversation).filter(conversation.user_id == user_id, conversation.planner_task_id == task_id).update(
        {conversation.planner_task_id: None, conversation.close_asked: False}, synchronize_session=False
    )
