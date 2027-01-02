"""The WhatsApp connector in a process of its own: its protocol, how it ends, and what the server does then."""

import builtins
import io
import json
import os
import signal
import sys
import textwrap
import threading
import time
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from janus import database, models, time_utils, whatsapp_child, whatsapp_neonize, whatsapp_process
from janus import worker_manager as worker_manager_module
from janus.whatsapp_child import ConnectorLost, ConnectorProcess, ConnectorUnavailable, NotConnected
from janus.workers import whatsapp as whatsapp_worker

FAKE_NEONIZE = Path(__file__).resolve().parents[1] / "frontend" / "e2e" / "fake-neonize"


def _wait_for(check, seconds=20.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        found = check()
        if found:
            return found
        time.sleep(0.05)
    raise AssertionError("timed out waiting")


# --- inside the connector process -------------------------------------------------------------------------------


class _Client:
    def __init__(self, fail=None):
        self.sent = []
        self.fail = fail

    def send_message(self, chat, text):
        if self.fail:
            raise self.fail
        self.sent.append((chat, text))
        return SimpleNamespace(ID="ABC", Timestamp=1_800_000_000)


class _Connector:
    def __init__(self, client=None):
        self.client = client
        self.stopped = threading.Event()

    def stop(self):
        self.stopped.set()


def _served(connector, lines):
    out = io.StringIO()
    ended = []
    whatsapp_process.serve(connector, whatsapp_process.Channel(out), io.StringIO(lines), end=ended.append)
    return [json.loads(line) for line in out.getvalue().splitlines()]


def test_a_send_request_is_answered_with_the_id_and_time_whatsapp_gave():
    """The answer carries the request's id, so the server can match it."""
    client = _Client()

    replies = _served(_Connector(client), '{"op": "send", "id": 7, "chat": "49@s.whatsapp.net", "text": "Hi"}\n')

    assert client.sent == [("49@s.whatsapp.net", "Hi")]
    assert replies == [{"reply": 7, "ok": True, "message_id": "ABC", "timestamp": 1_800_000_000}]


def test_a_send_without_a_connection_or_with_an_error_says_which():
    """Not connected is told apart from a refusal, as the server queues the one and reports the other."""
    offline = _served(_Connector(None), '{"op": "send", "id": 1, "chat": "c", "text": "t"}\n')
    refused = _served(
        _Connector(_Client(ValueError("no such chat"))), '{"op": "send", "id": 2, "chat": "c", "text": "t"}\n'
    )

    assert offline == [{"reply": 1, "ok": False, "connected": False, "error": "not connected"}]
    assert refused == [{"reply": 2, "ok": False, "connected": True, "error": "ValueError: no such chat"}]


@pytest.mark.parametrize("lines", ['{"op": "stop"}\n{"op": "send", "id": 1}\n', "", "not json\n[1]\n"])
def test_stop_and_a_server_that_went_away_both_end_the_connection(lines):
    """The end of the input means the server is gone: the process must not live on as an orphan."""
    connector = _Connector(_Client())

    replies = _served(connector, lines)

    assert connector.stopped.is_set()
    assert replies == []


def test_the_reason_neonize_does_not_load_is_worded_for_the_owner(monkeypatch):
    """Not installed and not loadable need different things from the owner."""
    real_import = builtins.__import__

    def failing(error):
        def importer(name, *args, **kwargs):
            if name == "neonize":
                raise error
            return real_import(name, *args, **kwargs)

        return importer

    monkeypatch.setattr(builtins, "__import__", failing(ModuleNotFoundError("No module named 'neonize'")))
    assert "Install the optional 'whatsapp' extra" in whatsapp_process.load_error()
    monkeypatch.setattr(builtins, "__import__", failing(OSError("GLIBC_2.34 not found")))
    assert "not supported on this host" in whatsapp_process.load_error()
    assert "GLIBC_2.34 not found" in whatsapp_process.load_error()


def test_what_a_commit_changed_is_handed_to_the_server_per_owner():
    """Open pages are told by the server; this process only says whose data changed."""
    out = io.StringIO()
    forwarded = whatsapp_process.ForwardedChanges(whatsapp_process.Channel(out))

    assert forwarded.has_subscribers() is True
    forwarded.publish({3: {"whatsapp", "trigger_runs"}, object(): {"skills"}, 4: set()})

    lines = [json.loads(line) for line in out.getvalue().splitlines()]
    assert lines == [{"event": "changed", "owner": 3, "domains": ["trigger_runs", "whatsapp"]}]


def _arguments(**more):
    values = {"session_database": "/tmp/s.db", "client_uuid": "u", "account_id": 1, "setup_session_id": None}
    return SimpleNamespace(**{**values, **more})


def _ran(monkeypatch, connector_class, load_error=None):
    """Run the process body in this test, with a stand-in for the connector; returns exit code and messages."""
    out = io.StringIO()
    monkeypatch.setattr(whatsapp_process, "load_error", lambda: load_error)
    monkeypatch.setattr(whatsapp_neonize, "NeonizeConnector", connector_class)
    monkeypatch.setattr(whatsapp_neonize, "_neonize_probe_result", "not asked yet")
    monkeypatch.setattr(whatsapp_process.threading, "Thread", lambda **kwargs: SimpleNamespace(start=lambda: None))
    from janus import domain_changes

    monkeypatch.setattr(domain_changes, "bus", domain_changes.bus)  # put back after the test
    code = whatsapp_process.run(_arguments(), whatsapp_process.Channel(out), io.StringIO(""))
    return code, [json.loads(line) for line in out.getvalue().splitlines()], domain_changes.bus


def test_the_process_holds_the_connection_until_it_ends_and_hands_changes_on(monkeypatch):
    """A plain end is exit code 0; from the start on, commits in this process are forwarded."""
    built = []

    class _Held:
        def __init__(self, **kwargs):
            built.append(kwargs)

        def connect_and_run(self):
            return None

    code, messages, bus = _ran(monkeypatch, _Held)

    assert code == whatsapp_process.EXIT_ENDED
    assert built == [
        {"session_database_path": "/tmp/s.db", "client_uuid": "u", "account_id": 1, "setup_session_id": None}
    ]
    assert messages == [{"event": "started", "pid": os.getpid()}]
    assert isinstance(bus, whatsapp_process.ForwardedChanges)
    assert whatsapp_neonize.neonize_import_error() is None  # loaded here, so nothing probes again


def test_the_process_says_why_before_it_ends_with_a_failure(monkeypatch):
    """The server reads the reason from the last message; the exit code tells permanent from lost."""

    class _Broken:
        def __init__(self, **kwargs):
            pass

        def connect_and_run(self):
            raise RuntimeError("websocket closed")

    code, messages, _bus = _ran(monkeypatch, _Broken)
    assert code == whatsapp_process.EXIT_FAILED
    assert messages[-1] == {"event": "failed", "message": "RuntimeError: websocket closed"}

    code, messages, _bus = _ran(monkeypatch, _Broken, load_error="glibc is too old")
    assert code == whatsapp_process.EXIT_UNAVAILABLE
    assert messages == [{"event": "unavailable", "message": "glibc is too old"}]


def test_the_probe_mode_only_answers_whether_neonize_loads(monkeypatch):
    """No connection is opened for the question the server asks once."""
    out = io.StringIO()
    channel = whatsapp_process.Channel(out)
    monkeypatch.setattr(whatsapp_process, "Channel", lambda: channel)
    monkeypatch.setattr(whatsapp_process, "run", lambda *args: pytest.fail("a probe must not connect"))

    monkeypatch.setattr(whatsapp_process, "load_error", lambda: None)
    assert whatsapp_process.main(["--probe"]) == whatsapp_process.EXIT_ENDED
    monkeypatch.setattr(whatsapp_process, "load_error", lambda: "not installed")
    assert whatsapp_process.main(["--probe"]) == whatsapp_process.EXIT_UNAVAILABLE

    assert json.loads(out.getvalue()) == {"event": "unavailable", "message": "not installed"}


def test_the_process_needs_to_know_whose_connection_it_holds():
    """Wrong arguments end it at once instead of opening some connection."""
    with pytest.raises(SystemExit):
        whatsapp_process._arguments(["--session-database", "/tmp/a.db", "--client-uuid", "a"])
    with pytest.raises(SystemExit):
        whatsapp_process._arguments(["--account-id", "1"])
    assert whatsapp_process._arguments(["--probe"]).probe is True


# --- the server's side, against a stand-in process --------------------------------------------------------------

_STAND_IN = """
import json, os, signal, sys, time
mode = sys.argv[1]
def say(**message):
    print(json.dumps(message), flush=True)
if mode == "unavailable":
    say(event="unavailable", message="no Neonize here")
    os._exit(3)
if mode == "fails":
    say(event="started")
    say(event="failed", message="RuntimeError: boom")
    os._exit(1)
if mode == "ends":
    os._exit(0)
if mode == "deaf":
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    say(event="started")
    time.sleep(60)
say(event="started")
print("a line the native library printed", flush=True)
for line in sys.stdin:
    request = json.loads(line)
    if request["op"] == "stop":
        break
    if request["text"] == "offline":
        say(reply=request["id"], ok=False, connected=False, error="not connected")
    elif request["text"] == "refused":
        say(reply=request["id"], ok=False, connected=True, error="ValueError: no such chat")
    elif request["text"] == "silent":
        pass
    else:
        say(reply=request["id"], ok=True, message_id="id-" + request["text"], timestamp=12)
"""


@pytest.fixture
def stand_in(tmp_path):
    """Start a ConnectorProcess on a script that speaks the protocol; yields a starter."""
    script = tmp_path / "stand_in.py"
    script.write_text(textwrap.dedent(_STAND_IN))
    started = []

    def start(mode="serves"):
        process = ConnectorProcess(
            session_database_path="/tmp/s.db",
            client_uuid="u",
            account_id=1,
            command=[sys.executable, str(script), mode],
        )
        outcome = {}

        def run():
            try:
                process.connect_and_run()
                outcome["ended"] = True
            except Exception as error:  # noqa: BLE001 - the test looks at whatever it was
                outcome["error"] = error

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        started.append(process)
        return process, thread, outcome

    yield start
    for process in started:
        process.stop(timeout=2)


def test_requests_get_their_own_answers_and_other_output_is_ignored(stand_in):
    """Two sends at once are not mixed up, and a line that is no message does no harm."""
    process, _thread, _outcome = stand_in()
    _wait_for(lambda: process.pid)
    answers = {}

    def send(text):
        answers[text] = process.send_text("49@s.whatsapp.net", text)

    threads = [threading.Thread(target=send, args=(text,)) for text in ("one", "two", "three")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    assert answers == {"one": ("id-one", 12), "two": ("id-two", 12), "three": ("id-three", 12)}


def test_changes_the_process_reports_reach_the_servers_change_bus(monkeypatch):
    """A commit in the child invalidates open pages like a commit in the server; junk is dropped."""
    published = []
    monkeypatch.setattr(whatsapp_child.domain_changes.bus, "publish", published.append)
    process = ConnectorProcess(session_database_path="/tmp/s.db", client_uuid="u", account_id=1)

    process._take({"event": "changed", "owner": 3, "domains": ["whatsapp"]})
    process._take({"event": "changed", "owner": "3", "domains": ["whatsapp"]})
    process._take({"event": "changed", "owner": 3})

    assert published == [{3: {"whatsapp"}}]
    assert process._last_event == {}


def test_a_send_says_whether_whatsapp_is_offline_refused_or_silent(stand_in):
    """Each failure reaches the caller as what it is."""
    process, _thread, _outcome = stand_in()
    _wait_for(lambda: process.pid)

    with pytest.raises(NotConnected):
        process.send_text("c", "offline")
    with pytest.raises(RuntimeError, match="no such chat"):
        process.send_text("c", "refused")
    with pytest.raises(TimeoutError, match="may or may not have been sent"):
        process.send_text("c", "silent", timeout=0.3)


def test_a_killed_process_is_reported_as_lost_with_its_signal_and_the_caller_lives(stand_in):
    """The point of the separate process: its death is an exception here, nothing more."""
    process, thread, outcome = stand_in()
    pid = _wait_for(lambda: process.pid)

    os.kill(pid, signal.SIGKILL)
    thread.join(timeout=10)

    assert isinstance(outcome["error"], ConnectorLost)
    assert "killed by SIGKILL" in str(outcome["error"])
    with pytest.raises(NotConnected):
        process.send_text("c", "after")


def test_a_send_that_was_waiting_when_the_process_died_does_not_hang(stand_in):
    """Whoever waits for an answer is released when the process ends."""
    process, thread, _outcome = stand_in()
    pid = _wait_for(lambda: process.pid)
    failure = []

    def send():
        try:
            process.send_text("c", "silent", timeout=30)
        except Exception as error:  # noqa: BLE001
            failure.append(error)

    sender = threading.Thread(target=send)
    sender.start()
    time.sleep(0.3)
    os.kill(pid, signal.SIGKILL)
    sender.join(timeout=10)
    thread.join(timeout=10)

    assert not sender.is_alive()
    assert isinstance(failure[0], NotConnected)


def test_the_ways_a_process_ends_are_told_apart(stand_in):
    """Unavailable is permanent, a failure carries its reason, a plain end is no error."""
    _process, thread, outcome = stand_in("unavailable")
    thread.join(timeout=10)
    assert isinstance(outcome["error"], ConnectorUnavailable) and "no Neonize here" in str(outcome["error"])

    _process, thread, outcome = stand_in("fails")
    thread.join(timeout=10)
    assert isinstance(outcome["error"], ConnectorLost)
    assert "exit code 1: RuntimeError: boom" in str(outcome["error"])

    _process, thread, outcome = stand_in("ends")
    thread.join(timeout=10)
    assert outcome == {"ended": True}


def test_stop_asks_first_and_ends_a_process_that_does_not_listen(stand_in):
    """A stop is never reported as a lost connection, even when it takes force."""
    process, thread, outcome = stand_in()
    _wait_for(lambda: process.pid)
    process.stop(timeout=5)
    thread.join(timeout=10)
    assert outcome == {"ended": True}

    deaf, thread, outcome = stand_in("deaf")
    _wait_for(lambda: deaf.pid)
    deaf.stop(timeout=0.5)
    thread.join(timeout=10)
    assert outcome == {"ended": True}
    assert deaf.pid is None


def test_a_connector_stopped_before_it_started_never_starts(stand_in):
    """A stop that wins the race with the worker thread must not leave a process behind."""
    process = ConnectorProcess(
        session_database_path="/tmp/s.db", client_uuid="u", account_id=1, command=["/nonexistent"]
    )
    process.stop()

    process.connect_and_run()

    assert process.pid is None


def test_the_probe_reads_the_childs_verdict(tmp_path):
    """Loaded, refused with a reason, and crashed while loading are three answers."""
    script = tmp_path / "probe.py"
    script.write_text(
        textwrap.dedent(
            """
            import json, os, signal, sys
            mode = sys.argv[1]
            if mode == "refuses":
                print(json.dumps({"event": "unavailable", "message": "glibc is too old"}), flush=True)
                os._exit(3)
            if mode == "crashes":
                os.kill(os.getpid(), signal.SIGSEGV)
            """
        )
    )

    assert whatsapp_child.probe([sys.executable, str(script), "loads"]) is None
    assert whatsapp_child.probe([sys.executable, str(script), "refuses"]) == "glibc is too old"
    crashed = whatsapp_child.probe([sys.executable, str(script), "crashes"])
    assert "crashed while loading (killed by SIGSEGV)" in crashed
    text = whatsapp_child.probe(["/nonexistent/python"])
    assert "could not be started (FileNotFoundError)" in text
    assert "/nonexistent" not in text


def test_a_pairing_process_that_dies_fails_the_setup_session(db, monkeypatch, testing_session_local):
    """The wizard must not wait for a QR code from a process that is gone; a finished pairing stays as it is."""
    monkeypatch.setattr(database, "SessionLocal", testing_session_local)
    user = models.User(username="owner", hashed_password="x", is_admin=True)
    db.add(user)
    db.commit()
    soon = time_utils.utcnow() + timedelta(minutes=5)
    waiting = models.WhatsAppSetupSession(
        user_id=user.id, display_name="A", pairing_state=models.WhatsAppPairingState.STARTING, expires_at=soon
    )
    paired = models.WhatsAppSetupSession(
        user_id=user.id, display_name="B", pairing_state=models.WhatsAppPairingState.PAIRED, expires_at=soon
    )
    db.add_all([waiting, paired])
    db.commit()

    whatsapp_neonize._pairing_process_lost(waiting.id, "its connector process stopped unexpectedly (killed by SIGSEGV)")
    whatsapp_neonize._pairing_process_lost(paired.id, "its connector process stopped unexpectedly (exit code 1)")

    db.expire_all()
    assert waiting.pairing_state == models.WhatsAppPairingState.FAILED
    assert "killed by SIGSEGV" in waiting.pairing_message and "Start again" in waiting.pairing_message
    assert paired.pairing_state == models.WhatsAppPairingState.PAIRED


def test_pairing_processes_tell_when_one_is_lost_and_forget_it():
    """The registry reports a lost process once and a stopped one never."""
    lost = []
    release = threading.Event()

    class _Process:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            self.stopped = False

        def connect_and_run(self):
            release.wait(5)
            if not self.stopped:
                raise ConnectorLost("its connector process stopped unexpectedly (killed by SIGKILL)")

        def stop(self):
            self.stopped = True
            release.set()

    registry = whatsapp_child.PairingProcesses(lambda session_id, reason: lost.append((session_id, reason)), _Process)
    registry.start(4, "/tmp/setup-4.db")
    process = registry._processes[4]
    assert process.kwargs == {
        "session_database_path": "/tmp/setup-4.db",
        "client_uuid": "setup-4",
        "setup_session_id": 4,
    }
    release.set()
    _wait_for(lambda: 4 not in registry._processes)
    assert lost == [(4, "its connector process stopped unexpectedly (killed by SIGKILL)")]

    release.clear()
    registry.start(5, "/tmp/setup-5.db")
    registry.stop(5)
    time.sleep(0.2)
    assert len(lost) == 1


# --- the whole thing: a real connector process, killed ----------------------------------------------------------


@pytest.fixture
def file_database(tmp_path, monkeypatch):
    """A database file the server side and the connector process both open, and the scripted Neonize."""
    url = f"sqlite:///{tmp_path / 'janus.db'}"
    engine = create_engine(url, connect_args={"check_same_thread": False})
    database.ensure_schema_up_to_date(url)  # as the server does before it starts a connector
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=engine, autoflush=False))
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("JANUS_E2E_FAKE_NEONIZE_DIR", str(tmp_path / "fake"))
    monkeypatch.setenv(
        "PYTHONPATH", os.pathsep.join([str(FAKE_NEONIZE), os.environ.get("PYTHONPATH", "")]).rstrip(os.pathsep)
    )
    yield tmp_path
    engine.dispose()


def _log(directory, uuid):
    path = directory / "fake" / f"{uuid}.log.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def test_killing_the_connector_leaves_the_server_up_says_so_and_starts_it_again(file_database, monkeypatch):
    """The acceptance test of the separate process, with a real child and the scripted Neonize."""
    monkeypatch.setattr(worker_manager_module, "_BACKOFF", [0])
    monkeypatch.setattr(whatsapp_neonize, "_probe", lambda: None)
    store = file_database / "paired.db"
    store.write_text("{}")  # the scripted client connects by itself on a paired store
    db = database.SessionLocal()
    user = models.User(username="owner", hashed_password="x", is_admin=True)
    db.add(user)
    db.commit()
    account = models.WhatsAppAccount(
        user_id=user.id, display_name="Phone", provider="whatsapp_neonize", is_enabled=True,
        session_database_path=str(store), client_uuid="kill-me",
    )  # fmt: skip
    db.add(account)
    db.commit()
    account_id, user_id = account.id, user.id
    label = f"whatsapp:{account_id}"
    manager = worker_manager_module.WorkerManager(start_supervisor=False)
    monkeypatch.setattr(whatsapp_worker, "worker_manager", manager)
    published = []
    monkeypatch.setattr(whatsapp_child.domain_changes.bus, "publish", published.append)

    def events():
        return [entry["event"] for entry in _log(file_database, "kill-me")]

    def status():
        db.expire_all()
        row = db.get(models.WhatsAppAccount, account_id)
        return row.connection_status, row.last_sync_error

    try:
        manager.start(label, whatsapp_worker.whatsapp_connector_worker, args=(account_id,))
        _wait_for(lambda: "connected" in events())
        _wait_for(lambda: status()[0] == models.WhatsAppConnectionStatus.CONNECTED)
        assert {user_id: {"whatsapp"}} in published  # the page learns of the child's commit
        first = whatsapp_worker._live_connectors[account_id]
        assert first.pid not in (None, os.getpid())

        message_id, _sent_at = whatsapp_worker.send_text_message(account_id, "49@s.whatsapp.net", "Still there?")
        assert message_id.startswith("fake-")
        assert _log(file_database, "kill-me")[-1]["text"] == "Still there?"

        os.kill(first.pid, signal.SIGKILL)

        _wait_for(lambda: status()[0] == models.WhatsAppConnectionStatus.DEGRADED)
        assert "The connection to WhatsApp was lost" in status()[1]
        assert "killed by SIGKILL" in status()[1]
        with pytest.raises(whatsapp_worker.WhatsAppNotConnectedError):
            whatsapp_worker.send_text_message(account_id, "49@s.whatsapp.net", "Anyone?")

        state = manager._workers[label]
        state.thread.join(timeout=10)
        manager._handle_dead_worker(state)  # what the supervisor loop does on its next round

        _wait_for(lambda: events().count("connected") == 2)
        _wait_for(lambda: status() == (models.WhatsAppConnectionStatus.CONNECTED, None))
        second = whatsapp_worker._live_connectors[account_id]
        assert second is not first and second.pid not in (None, first.pid)
    finally:
        whatsapp_worker.stop_account_connector(account_id)
        db.close()

    assert account_id not in whatsapp_worker._live_connectors
    assert _wait_for(lambda: events()[-1] == "closed")
