"""One place for all tasks: choosing it, keeping it equal with its service, and moving the open tasks there."""

from dataclasses import dataclass, field, replace
from datetime import date, datetime
from types import SimpleNamespace

import pytest
from sqlalchemy import event

from janus import domain_changes, models, planner_service, trigger_definition_service
from janus.connectors.task_lists import RemoteTask, TaskGoneError, TaskListError
from janus.services import (
    oauth_connection_service,
    task_backends,
    task_moves,
    task_refresh,
    task_sending,
    task_sync,
    thread_todos,
)
from janus.services.local_planner_service import LocalPlannerService
from janus.trigger_events import TriggerEvent
from janus.workers import planner as planner_worker

GOOGLE, MICROSOFT, LOCAL = task_backends.GOOGLE, task_backends.MICROSOFT, task_backends.LOCAL
DONE, TODO = models.TaskStatus.DONE, models.TaskStatus.TODO


@dataclass
class FakeService:
    """A to-do service in memory, with the answers that Janus relies on."""

    has_subtasks: bool = True
    tasks: dict[str, RemoteTask] = field(default_factory=dict)
    writes: list[str] = field(default_factory=list)
    error: TaskListError | None = None
    refused_titles: set[str] = field(default_factory=set)

    def add(self, title: str, **values) -> RemoteTask:
        """Put a task at the service."""
        task_id = f"r{len(self.tasks) + 1}"
        defaults = {"notes": None, "done": False, "due": None, "list_id": "main", "list_name": "Private"}
        self.tasks[task_id] = RemoteTask(id=task_id, title=title, **{**defaults, **values})
        return self.tasks[task_id]

    def titles(self) -> list[str]:
        """The titles of its open tasks."""
        return sorted(task.title for task in self.tasks.values() if not task.done)

    def change(self, task_id: str, **values) -> None:
        """Change a task at the service itself."""
        self.tasks[task_id] = replace(self.tasks[task_id], **values)

    def _check(self, title: str = "") -> None:
        if self.error:
            raise self.error
        if title in self.refused_titles:
            raise TaskListError("Refused.")

    def open_tasks(self):
        """What a sync reads."""
        self._check()
        return [task for task in self.tasks.values() if not task.done]

    def get(self, list_id, task_id):
        """One task, open or finished."""
        self._check()
        return self.tasks.get(task_id)

    def create(self, changes):
        """Save a new task."""
        self._check(changes["title"])
        self.writes.append(f"create {changes['title']}")
        return self.add(**{**changes, "list_id": changes.get("list_id", "main")})

    def update(self, list_id, task_id, changes):
        """Save changed fields."""
        self._check(self.tasks[task_id].title if task_id in self.tasks else "")
        if task_id not in self.tasks:
            raise TaskGoneError("gone")
        self.writes.append(f"update {task_id} {sorted(changes)}")
        self.change(task_id, **changes)

    def delete(self, list_id, task_id):
        """Delete a task."""
        self._check()
        self.writes.append(f"delete {task_id}")
        self.tasks.pop(task_id, None)

    def close(self):
        """Nothing to close."""
        pass


@pytest.fixture
def world(db, monkeypatch):
    """A user in Berlin whose Google and Microsoft sign-ins allow Janus to change tasks."""
    services = {GOOGLE: FakeService(), MICROSOFT: FakeService(has_subtasks=False)}
    monkeypatch.setattr(task_backends, "client", lambda db, user_id, backend, zone: services[backend.id])
    monkeypatch.setattr(task_sync.coach_setup, "owner_timezone", lambda db, user_id: "Europe/Berlin")
    monkeypatch.setattr(task_sending, "request_send", lambda user_id: None)
    user = models.User(username="owner", hashed_password="x")
    db.add(user)
    db.commit()
    for backend in task_backends.REMOTE.values():
        oauth_connection_service.upsert_connection(
            db, user.id, backend.id, account_email="me@example.com", credentials="{}", scopes=[backend.write_scope]
        )
    db.add(models.PlannerAccount(name="Google Tasks", provider=models.Provider.GOOGLE_TASKS, user_id=user.id, token=""))
    db.commit()
    planner = LocalPlannerService(db)

    def choose(target, move=False, delete_originals=False):
        task_moves.choose(db, user.id, target, move=move, delete_originals=delete_originals)
        task_sync.send_changes(db, user.id)

    def sync():
        planner_service.PlannerService(db).sync_all(user.id)
        db.expire_all()

    def row(title):
        db.expire_all()
        return db.query(models.PlannerTask).filter(models.PlannerTask.title == title).one()

    return SimpleNamespace(
        db=db,
        user=user,
        google=services[GOOGLE],
        microsoft=services[MICROSOFT],
        planner=planner,
        choose=choose,
        sync=sync,
        row=row,
        open=lambda: sorted(task["title"] for task in planner.list_tasks(user.id)),
        send=lambda: task_sync.send_changes(db, user.id),
        account=lambda: task_backends.account_of(db, user.id, task_backends.REMOTE[GOOGLE]),
    )


def test_a_google_task_can_be_ticked_off_and_reopened(world):
    """A Google task can be ticked off and reopened."""
    remote = world.google.add("Buy milk", due=date(2026, 12, 31), url="https://tasks.google.com/task/1")
    world.choose(GOOGLE)

    [task] = world.planner.list_tasks(world.user.id)
    assert (task["read_only"], task["source_label"], task["list_name"]) == (False, "Google Tasks", "Private")
    assert task["external_url"] == "https://tasks.google.com/task/1"
    assert task["due_at"] == datetime(2026, 12, 30, 23)  # midnight in Berlin

    world.planner.complete_task(world.user.id, task["id"])
    world.send()
    assert world.google.tasks[remote.id].done
    assert world.open() == []

    world.planner.update_task(world.user.id, task["id"], {"status": TODO})
    world.send()
    assert not world.google.tasks[remote.id].done
    assert world.google.writes == ["update r1 ['done']", "update r1 ['done']"]


def test_new_changed_finished_and_deleted_tasks_of_the_service_arrive(world):
    """New changed finished and deleted tasks of the service arrive."""
    first, second, third = (world.google.add(title) for title in ("One", "Two", "Three"))
    world.choose(GOOGLE)
    world.google.change(first.id, title="One more", notes="With notes", due=date(2027, 1, 2))
    world.google.change(second.id, done=True)
    del world.google.tasks[third.id]
    world.google.add("Four")
    world.sync()

    assert world.open() == ["Four", "One more"]
    changed = world.row("One more")
    assert (changed.description, changed.due_at) == ("With notes", datetime(2027, 1, 1, 23))
    assert world.row("Two").status == DONE
    assert world.db.query(models.PlannerTask).filter(models.PlannerTask.title == "Three").count() == 0
    assert world.google.writes == []


def test_a_sync_without_news_writes_nothing(world):
    """A sync without news writes nothing."""
    world.google.add("One", notes="n", due=date(2027, 1, 2))
    world.choose(GOOGLE)
    before = world.row("One").updated_at
    world.sync()
    world.sync()
    assert world.google.writes == []
    assert world.row("One").updated_at == before


def test_a_change_on_both_sides_keeps_the_one_made_in_janus(world):
    """A change on both sides keeps the one made in Janus."""
    remote = world.google.add("Call", due=date(2027, 1, 2))
    world.choose(GOOGLE)
    world.planner.update_task(world.user.id, world.row("Call").id, {"due_at": None, "description": "Ask for Kim"})
    world.google.change(remote.id, due=date(2027, 1, 5), title="Call the doctor")
    world.sync()

    task = world.row("Call the doctor")
    assert (task.due_at, task.description) == (None, "Ask for Kim")
    assert (world.google.tasks[remote.id].due, world.google.tasks[remote.id].notes) == (None, "Ask for Kim")


def test_the_time_of_day_stays_in_janus(world):
    """The time of day stays in Janus."""
    world.choose(GOOGLE)
    world.planner.create_task(world.user.id, {"title": "Dentist", "due_at": "2027-01-04T08:30:00+01:00"})
    world.send()
    world.sync()
    assert world.google.tasks["r1"].due == date(2027, 1, 4)
    assert world.row("Dentist").due_at == datetime(2027, 1, 4, 7, 30)
    assert world.google.writes == ["create Dentist"]


def test_a_new_time_zone_moves_no_date_at_the_service(world, monkeypatch):
    """A new time zone moves no date at the service."""
    world.google.add("Rent", due=date(2027, 1, 2))
    world.choose(GOOGLE)
    monkeypatch.setattr(task_sync.coach_setup, "owner_timezone", lambda db, user_id: "America/New_York")
    world.sync()
    assert world.google.writes == []


def test_subtasks_go_below_their_parent_and_deeper_levels_stay_in_janus(world):
    """Subtasks go below their parent and deeper levels stay in Janus."""
    world.choose(GOOGLE)
    ids = {}
    for title, parent in (("Move", None), ("Pack", "Move"), ("Books", "Pack")):
        ids[title] = world.planner.create_task(world.user.id, {"title": title, "parent_task_id": ids.get(parent)})["id"]
    world.send()
    world.sync()
    remote = {task.title: task for task in world.google.tasks.values()}
    assert remote["Pack"].parent == remote["Move"].id
    assert remote["Books"].parent is None
    assert world.row("Books").parent_task_id == ids["Pack"]

    child = world.google.add("Boxes", parent=remote["Move"].id)
    world.sync()
    assert world.row("Boxes").parent_task_id == ids["Move"]
    world.google.change(child.id, parent=None)
    world.sync()
    assert world.row("Boxes").parent_task_id is None


def test_a_failed_write_is_shown_and_sent_with_the_next_sync(world):
    """A failed write is shown and sent with the next sync."""
    world.google.add("One")
    world.choose(GOOGLE)
    world.google.error = TaskListError("Google is busy right now.", stops_sync=True)
    world.planner.complete_task(world.user.id, world.row("One").id)
    world.send()
    assert world.account().last_sync_error == "Google is busy right now."
    overview = task_moves.overview(world.db, world.user.id)
    assert (overview.unsent, overview.error) == (1, "Google is busy right now.")

    world.google.error = None
    world.sync()
    assert world.google.tasks["r1"].done
    assert world.account().last_sync_error is None
    assert task_moves.overview(world.db, world.user.id).unsent == 0


def test_one_refused_task_does_not_hold_up_the_others(world):
    """One refused task does not hold up the others."""
    world.choose(GOOGLE)
    world.google.refused_titles = {"Bad"}
    for title in ("Bad", "Good"):
        world.planner.create_task(world.user.id, {"title": title})
    world.send()
    assert world.google.titles() == ["Good"]
    assert world.account().last_sync_error == "“Bad” was not saved. Refused."


def test_a_task_saved_just_before_a_crash_is_not_added_twice(world):
    """A task saved just before a crash is not added twice."""
    world.choose(GOOGLE)
    world.planner.create_task(world.user.id, {"title": "Once"})
    world.google.add("Once")  # the answer never arrived
    world.sync()
    assert world.open() == ["Once"]
    assert world.google.titles() == ["Once"]


def test_a_deleted_task_is_deleted_at_the_service_or_kept(world):
    """A deleted task is deleted at the service or kept."""
    world.google.add("One")
    world.choose(GOOGLE)
    task_id = world.row("One").id
    world.google.error = TaskListError("Google is busy right now.")
    with pytest.raises(TaskListError):
        task_sync.delete_task(world.db, world.user.id, task_id)
    assert world.open() == ["One"]

    world.google.error = None
    assert task_sync.delete_task(world.db, world.user.id + 1, task_id) is False
    assert task_sync.delete_task(world.db, world.user.id, task_id) is True
    assert (world.open(), world.google.titles()) == ([], [])


def test_choosing_without_moving_leaves_the_others_where_they_are(world):
    """Choosing without moving leaves the others where they are."""
    world.planner.create_task(world.user.id, {"title": "Local"})
    world.google.add("Remote")
    world.choose(GOOGLE)
    assert world.open() == ["Remote"]
    assert world.google.titles() == ["Remote"]
    counts = {option.id.value: option.open_tasks for option in task_moves.overview(world.db, world.user.id).options}
    assert counts == {LOCAL: 1, GOOGLE: 1, MICROSOFT: 0}

    world.choose(GOOGLE, move=True)  # the offer still stands later
    assert world.google.titles() == ["Local", "Remote"]
    assert world.open() == ["Local", "Remote"]


def test_moving_to_janus_first_fetches_the_tasks_that_were_only_shown(world):
    """Moving to Janus first fetches the tasks that were only shown."""
    account = world.account()
    world.db.add(models.TaskRecord(planner_account_id=account.id, external_id="r1", title="Remote", status=TODO))
    world.db.commit()
    world.google.add("Remote", notes="Keep me")
    world.choose(LOCAL, move=True)

    assert world.open() == ["Remote"]
    task = world.row("Remote")
    assert (task.backend, task.description, task.remote_id) == (LOCAL, "Keep me", None)
    assert world.google.titles() == ["Remote"]  # a copy stays unless the user wants it gone
    assert world.db.query(models.TaskRecord).count() == 0
    assert world.account().is_active is False


def test_moving_between_services_deletes_an_original_only_once_its_copy_is_safe(world):
    """Moving between services deletes an original only once its copy is safe."""
    world.google.add("Mine", due=date(2027, 1, 2))
    world.google.add("From a document", assigned=True)
    world.choose(GOOGLE)
    world.microsoft.refused_titles = {"Mine"}
    world.choose(MICROSOFT, move=True, delete_originals=True)
    # Deleting an assigned task would delete it in the document too.
    assert world.google.titles() == ["From a document", "Mine"]
    assert world.microsoft.titles() == ["From a document"]

    world.microsoft.refused_titles = set()
    world.sync()
    assert world.google.titles() == ["From a document"]
    assert world.microsoft.titles() == ["From a document", "Mine"]
    assert world.open() == ["From a document", "Mine"]
    assert world.row("Mine").moved_from is None


def test_there_and_back_again_makes_no_doubles_and_loses_nothing(world):
    """There and back again makes no doubles and loses nothing."""
    world.google.add("One", notes="n")
    world.google.add("Two")
    world.choose(GOOGLE)
    world.choose(LOCAL, move=True)
    world.choose(GOOGLE, move=True)
    assert world.google.titles() == ["One", "Two"]
    assert world.open() == ["One", "Two"]

    # Back before the originals were deleted: the copies are saved first.
    task_moves.choose(world.db, world.user.id, LOCAL, move=True, delete_originals=True)
    world.choose(GOOGLE, move=True)
    world.sync()
    assert world.google.titles() == ["One", "Two"]
    assert world.open() == ["One", "Two"]


def test_nothing_changes_when_the_new_place_cannot_be_reached(world):
    """Nothing changes when the new place cannot be reached."""
    world.planner.create_task(world.user.id, {"title": "Local"})
    world.google.error = TaskListError("Google Tasks could not be reached.", stops_sync=True)
    with pytest.raises(TaskListError):
        world.choose(GOOGLE, move=True)
    world.db.rollback()
    assert task_backends.chosen(world.db, world.user.id) is None
    assert world.open() == ["Local"]


def test_a_read_only_sign_in_cannot_hold_the_tasks(world):
    """A read only sign in cannot hold the tasks."""
    connection = oauth_connection_service.get_connection(world.db, world.user.id, GOOGLE)
    connection.scopes = [task_backends.REMOTE[GOOGLE].read_scope]
    world.db.commit()
    access = {option.id.value: option.access for option in task_moves.overview(world.db, world.user.id).options}
    assert access == {LOCAL: "write", GOOGLE: "read", MICROSOFT: "write"}
    with pytest.raises(TaskListError, match="Allow it first"):
        world.choose(GOOGLE)


def test_disconnecting_keeps_the_tasks_in_janus(world, monkeypatch):
    """Disconnecting keeps the tasks in Janus."""
    world.google.add("One")
    world.choose(GOOGLE)
    oauth_connection_service.delete_connection(world.db, world.user.id, GOOGLE)
    world.db.expire_all()
    assert task_backends.chosen(world.db, world.user.id) == LOCAL
    assert world.open() == ["One"]
    assert world.row("One").remote_id is None


def test_a_finished_task_that_is_reopened_joins_the_current_place(world):
    """A finished task that is reopened joins the current place."""
    task_id = world.planner.create_task(world.user.id, {"title": "Old"})["id"]
    world.planner.complete_task(world.user.id, task_id)
    world.choose(GOOGLE)
    world.planner.update_task(world.user.id, task_id, {"status": TODO})
    world.send()
    assert world.open() == ["Old"]
    assert world.google.titles() == ["Old"]


def test_finishing_at_the_service_closes_the_thread_of_the_task(world, monkeypatch):
    """Finishing at the service closes the thread of the task."""
    remote = world.google.add("Plan the trip")
    world.choose(GOOGLE)
    followed = []
    monkeypatch.setattr(
        thread_todos, "follow_task", lambda db, task, *, was_done: followed.append((task.title, was_done))
    )
    world.google.change(remote.id, done=True)
    world.sync()
    assert followed == [("Plan the trip", False)]


def test_only_news_after_the_first_sync_start_automations(world, monkeypatch):
    """Only news after the first sync start automations."""
    events = []
    monkeypatch.setattr(
        trigger_definition_service, "emit_event", lambda db, user, name, key, data: events.append((name, data))
    )
    remote = world.google.add("Known")
    world.choose(GOOGLE)
    world.sync()
    assert events == []
    world.google.change(remote.id, title="Known better")
    world.google.add("New")
    world.sync()
    assert [(name, data["title"]) for name, data in events] == [
        (TriggerEvent.PLANNER_TASK_CREATED, "New"),
        (TriggerEvent.PLANNER_TASK_CHANGED, "Known better"),
    ]
    assert events[0][1]["external_id"] == "r2"


def test_a_saved_change_asks_for_sending_and_a_sync_does_not(world, monkeypatch, request):
    """A saved change asks for sending and a sync does not."""
    asked = []
    monkeypatch.setattr(task_sending._sender, "request", asked.append)
    listen = event.listen
    monkeypatch.setattr(
        event, "listen", lambda *args: (request.addfinalizer(lambda: event.remove(*args)), listen(*args))
    )
    task_sending.install()
    task_sending.install()
    world.google.add("One")
    world.choose(GOOGLE)
    assert asked == []
    world.planner.update_task(world.user.id, world.row("One").id, {"title": "One!"})
    assert asked == [{world.user.id}]


def test_deleting_a_task_on_its_move_spares_an_assignment(world):
    """The original of an ordinary task goes with it; one assigned in a document stays."""
    world.google.add("Mine")
    world.google.add("From a document", assigned=True)
    world.choose(GOOGLE)
    world.microsoft.refused_titles = {"Mine", "From a document"}
    world.choose(MICROSOFT, move=True, delete_originals=True)
    for title in ("Mine", "From a document"):
        assert task_sync.delete_task(world.db, world.user.id, world.row(title).id)
    assert world.google.titles() == ["From a document"]


def test_equal_titles_with_different_notes_stay_two_tasks(world):
    """A task that waits to be sent does not take over, and overwrite, another one of the same name."""
    world.choose(GOOGLE)
    world.google.error = TaskListError("Busy.")
    world.planner.create_task(world.user.id, {"title": "Call", "description": "Anna"})
    world.planner.create_task(world.user.id, {"title": "Pay rent", "description": "by transfer"})
    world.send()
    world.google.error = None
    world.google.add("Call", notes="Bert")
    world.google.add("Pay rent")
    world.sync()
    kept = sorted((task.title, task.notes) for task in world.google.tasks.values())
    assert kept == [("Call", "Anna"), ("Call", "Bert"), ("Pay rent", "by transfer")]


def test_equal_tasks_are_found_by_the_owners_day(world):
    """Midnight in Berlin is the day before in UTC; that must neither hide an equal task nor join two others."""
    world.google.add("Tax", due=date(2027, 1, 2))
    world.choose(GOOGLE)
    world.choose(LOCAL)
    for day in (1, 2):
        world.planner.create_task(world.user.id, {"title": "Tax", "due_at": datetime(2027, 1, day, 9)})
    world.choose(LOCAL, move=True)
    due = sorted(task["due_at"] for task in world.planner.list_tasks(world.user.id))
    assert due == [datetime(2027, 1, 1, 9), datetime(2027, 1, 1, 23)]


def test_an_equal_task_hands_over_what_belongs_to_it(world):
    """Subtasks, the thread, the topic and the source mail of the task in Janus survive when an equal one joins it."""
    db, user_id = world.db, world.user.id
    world.google.add("Move house")
    world.google.add("Book a van")
    world.choose(GOOGLE)
    world.choose(LOCAL)
    twin = world.planner.create_task(user_id, {"title": "Move house", "priority": "high"})["id"]
    world.planner.create_task(user_id, {"title": "Pack boxes", "parent_task_id": twin})
    world.planner.create_task(user_id, {"title": "Book a van", "parent_task_id": twin})
    thread = models.Conversation(user_id=user_id, title="Moving", planner_task_id=twin)
    link = models.PlannerLink(user_id=user_id, planner_task_id=twin, source_type=models.PlannerLinkSource.EMAIL)
    topic = models.TrackedTopic(user_id=user_id, slug="moving", title="Moving")
    db.add_all([thread, link, topic])
    db.flush()
    db.get(models.PlannerTask, twin).topic_id = topic.id
    db.commit()

    world.choose(LOCAL, move=True)

    kept = world.row("Move house")
    assert world.open() == ["Book a van", "Move house", "Pack boxes"]
    assert world.row("Book a van").parent_task_id == kept.id
    assert (world.row("Pack boxes").parent_task_id, kept.priority) == (kept.id, "high")
    assert (thread.planner_task_id, link.planner_task_id) == (kept.id, kept.id)
    assert kept.topic_id == topic.id


def test_equal_tasks_that_each_have_a_thread_stay_two(world):
    """A task has one thread, so joining them would cut one off."""
    db, user_id = world.db, world.user.id
    world.google.add("Move house")
    world.choose(GOOGLE)
    first = world.row("Move house").id
    world.choose(LOCAL)
    second = world.planner.create_task(user_id, {"title": "Move house"})["id"]
    db.add_all(
        [models.Conversation(user_id=user_id, title="T", planner_task_id=task_id) for task_id in (first, second)]
    )
    db.commit()
    world.choose(LOCAL, move=True)
    assert world.open() == ["Move house", "Move house"]


def test_a_failed_fetch_stays_shown_after_a_change_was_sent(world):
    """Sending a change says nothing about fetching, so its success must not hide why no tasks arrive."""
    world.google.add("One")
    world.choose(GOOGLE)
    world.google.error = TaskListError("The Google Tasks API is not enabled.", stops_sync=True)
    world.sync()
    world.google.error = None
    world.planner.update_task(world.user.id, world.row("One").id, {"title": "One!"})
    world.send()
    assert world.google.titles() == ["One!"]
    assert world.account().last_sync_error == "The Google Tasks API is not enabled."
    world.sync()
    assert world.account().last_sync_error is None


def test_a_task_the_service_will_not_show_does_not_hold_up_the_others(world, monkeypatch):
    """One listed task that Google refuses to look up stays as it is, and new tasks still arrive."""
    odd = world.google.add("Odd")
    world.choose(GOOGLE)
    world.google.change(odd.id, done=True)
    world.google.add("New")

    def refuse(list_id, task_id):
        raise TaskListError("Google refused the request (400).")

    monkeypatch.setattr(world.google, "get", refuse)
    world.sync()
    assert world.open() == ["New", "Odd"]
    assert world.account().last_sync_error is None


def test_choosing_a_service_counts_as_its_first_sync(world):
    """The choice fetches the tasks, so the card does not claim that nothing was synced yet."""
    world.google.add("One")
    world.choose(GOOGLE)
    overview = task_moves.overview(world.db, world.user.id)
    assert overview.last_sync_at is not None
    assert overview.error is None


def test_the_quick_sync_fetches_tasks_only_where_a_service_holds_them(world, monkeypatch):
    """Between the full syncs only the chosen to-do service is asked, and unchanged results are not logged."""
    logged = []
    monkeypatch.setattr(planner_service.event_logger, "log", lambda *args, **kwargs: logged.append(args))
    service = planner_service.PlannerService(world.db)
    monkeypatch.setattr(service, "get_connector", lambda account: pytest.fail("only the to-do service is asked"))
    world.google.add("Before the choice")
    service.sync_task_backends()
    assert world.open() == []
    world.choose(GOOGLE)
    world.google.add("Added on the phone")
    service.sync_task_backends()
    assert world.open() == ["Added on the phone", "Before the choice"]
    assert logged == []
    world.google.error = TaskListError("Google is busy right now.", stops_sync=True)
    service.sync_task_backends()
    service.sync_task_backends()
    assert len([entry for entry in logged if "Failed to sync" in entry[2]]) == 1


def test_opening_the_tasks_asks_the_service_once_in_a_while(world, monkeypatch):
    """Whoever looks at the tasks gets news soon, without asking the service on every refresh of the page."""
    fetched = []
    monkeypatch.setattr(task_refresh, "_asked", {})
    monkeypatch.setattr(task_refresh, "_run", fetched.append)
    monkeypatch.setattr(
        task_refresh.threading, "Thread", lambda target, args, **_: SimpleNamespace(start=lambda: target(*args))
    )
    assert task_refresh.request(world.db, world.user.id) is False
    world.choose(GOOGLE)
    assert [task_refresh.request(world.db, world.user.id) for _ in range(2)] == [True, False]
    assert fetched == [world.user.id]


def test_a_refresh_brings_new_tasks_and_survives_a_failure(world, monkeypatch):
    """The background fetch uses its own session and never raises."""
    monkeypatch.setattr(task_refresh.database, "SessionLocal", lambda: world.db)
    monkeypatch.setattr(world.db, "close", lambda: None)
    world.choose(GOOGLE)
    world.google.add("New")
    task_refresh._run(world.user.id)
    assert world.open() == ["New"]
    monkeypatch.setattr(planner_service.PlannerService, "sync_task_backends", lambda *args: 1 / 0)
    task_refresh._run(world.user.id)


def test_the_worker_syncs_tasks_and_changed_calendars_every_round_and_everything_every_thirtieth(monkeypatch):
    """The first round and every thirtieth sync everything; those in between the tasks and calendars that changed."""
    rounds = []
    service = SimpleNamespace(
        db=SimpleNamespace(close=lambda: None),
        sync_all=lambda: rounds.append("all"),
        sync_task_backends=lambda: rounds.append("tasks"),
        sync_changed_calendars=lambda: rounds.append("changed"),
    )
    monkeypatch.setattr(planner_worker.planner_service, "PlannerService", lambda: service)
    monkeypatch.setattr(planner_worker.task_sending, "install", lambda: None)
    pauses = []

    def pause(seconds):
        pauses.append(seconds)
        if rounds.count("all") == 2:
            raise KeyboardInterrupt

    monkeypatch.setattr(planner_worker.time, "sleep", pause)
    with pytest.raises(KeyboardInterrupt):
        planner_worker.planner_sync_loop()
    assert rounds == ["all", *["tasks", "changed"] * 29, "all"]
    assert set(pauses) == {60}


def test_a_failed_background_fetch_reaches_the_open_page(world, monkeypatch):
    """The page is told to look again when a fetch failed, although no task changed."""
    published = []
    domain_changes.install()
    monkeypatch.setattr(domain_changes.bus, "has_subscribers", lambda: True)
    monkeypatch.setattr(domain_changes.bus, "publish", lambda *args: published.append(args))
    world.choose(GOOGLE)
    published.clear()
    world.google.error = TaskListError("Google is busy right now.", stops_sync=True)
    planner_service.PlannerService(world.db).sync_task_backends(world.user.id)
    assert published
