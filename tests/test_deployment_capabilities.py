"""Tests for the deployment capability probe in scripts/deployment_capabilities.py."""

import importlib.util
import json
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "deployment_capabilities.py"
_spec = importlib.util.spec_from_file_location("deployment_capabilities", _SCRIPT)
capabilities = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(capabilities)


def test_every_check_reports_a_result():
    """Each registered check runs in the test environment and returns a status and detail."""
    results = capabilities.run_checks()

    assert [result.name for result in results] == [name for name, _, _ in capabilities.CHECKS]
    assert all(result.detail for result in results)
    by_name = {result.name: result for result in results}
    assert by_name["python-version"].ok
    assert by_name["sqlite-fts5"].ok


def test_main_fails_only_on_required_checks(capsys):
    """A failing informational check warns; a failing required check fails the run."""

    def failing():
        return False, "missing"

    assert capabilities.main([("optional", False, failing)]) == 0
    assert "WARN  optional" in capsys.readouterr().out

    assert capabilities.main([("needed", True, failing)]) == 1
    assert "1 required check(s) failed: needed" in capsys.readouterr().out


def test_crashing_check_counts_as_failed():
    """An exception inside a probe is reported as a failure instead of aborting the run."""

    def crashing():
        raise RuntimeError("boom")

    (result,) = capabilities.run_checks([("crashing", True, crashing)])

    assert not result.ok
    assert result.detail == "RuntimeError: boom"


def test_glibc_check_needs_what_the_deployed_extras_need(monkeypatch):
    """The deploy installs Neonize, which cannot load on glibc older than 2.34."""
    for version, expected in (("2.17", False), ("2.33", False), ("2.34", True), ("2.42", True)):
        monkeypatch.setattr(capabilities.platform, "libc_ver", lambda version=version: ("glibc", version))
        assert capabilities.check_glibc() == (expected, f"glibc {version}")
    monkeypatch.setattr(capabilities.platform, "libc_ver", lambda: ("", ""))
    assert capabilities.check_glibc() == (False, "unknown libc")


def test_missing_libraries_names_only_what_cannot_be_loaded():
    """Loadable libraries are left out of the report."""
    assert capabilities.missing_libraries(("libc.so.6", "libjanus-missing.so.1")) == ["libjanus-missing.so.1"]


def test_memory_limit_comes_from_the_closest_limited_group(tmp_path):
    """The service's own group often sets no limit; the account's group above it does."""
    account = tmp_path / "user.slice" / "account"
    session = account / "session.scope"
    session.mkdir(parents=True)
    (session / "memory.max").write_text("max\n")
    (session / "memory.current").write_text("1\n")
    assert capabilities.memory_limit(tmp_path, "/user.slice/account/session.scope") is None

    (account / "memory.max").write_text("1572864000\n")
    (account / "memory.current").write_text("400\n")
    assert capabilities.memory_limit(tmp_path, "/user.slice/account/session.scope") == (1572864000, 400)


def test_process_ends_report_why_the_service_died_and_nothing_janus_printed():
    """The workflow log can be public, so of each journal line only the known text is shown."""
    messages = [
        "janus.service: Main process exited, code=killed, status=9/KILL",
        "janus.service: Failed with result 'oom-kill'.",
        "janus.service: A process of this unit has been killed by the OOM killer.",
        "mail from someone@example.org: private",
        "panic: lookup of someone@example.org",
        "Fatal Python error: Segmentation fault",
        [1, 2, 3],
    ]
    journal = "\n".join(
        json.dumps({"MESSAGE": message, "__REALTIME_TIMESTAMP": "1798806851000000"}) for message in messages
    )
    found = capabilities.process_ends(journal)
    assert [entry.split(" ", 3)[3] for entry in found] == [
        "Main process exited, code=killed, status=9/KILL",
        "Failed with result 'oom-kill'",
        "killed by the OOM killer",
        "panic:",
        "Fatal Python error: Segmentation fault",
    ]
    assert "example.org" not in "".join(found)


def test_crashed_thread_names_functions_and_libraries_only():
    """``coredumpctl info`` lists the crashed thread first; paths and the command line stay out."""
    report = """
  Command Line: /home/someone/janus/.venv/bin/janus start
       Message: Process 1 (janus) of user 1000 dumped core.
                Stack trace of thread 7:
                #0  0x00007f01 sqlite3_step (/home/someone/lib/libsqlite3.so.0 + 0x10)
                #1  0x00007f02 n/a (n/a + 0x0)
                Stack trace of thread 8:
                #0  0x00007f03 poll (libc.so.6 + 0x20)
"""
    assert capabilities.crashed_thread(report) == ["sqlite3_step (libsqlite3.so.0)", "n/a (n/a)"]
