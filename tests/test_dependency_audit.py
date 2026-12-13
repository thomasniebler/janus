"""Tests for the dependency vulnerability audit in scripts/dependency_audit.py (JAN-268)."""

import datetime
import importlib.util
import sys
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "dependency_audit.py"
_spec = importlib.util.spec_from_file_location("dependency_audit", _SCRIPT)
audit = importlib.util.module_from_spec(_spec)
# Registered before execution: dataclasses look their module up in sys.modules.
sys.modules[_spec.name] = audit
_spec.loader.exec_module(audit)

TODAY = datetime.date(2026, 10, 4)

PIP_REPORT = {
    "dependencies": [
        {"name": "fastapi", "version": "1.0.0", "vulns": []},
        {
            "name": "click",
            "version": "8.3.1",
            "vulns": [{"id": "PYSEC-2026-2132", "aliases": ["GHSA-47fr-3ffg-hgmw"], "fix_versions": ["8.3.3"]}],
        },
    ]
}


def _npm_report(severity: str) -> dict:
    return {
        "vulnerabilities": {
            "vite": {
                "severity": severity,
                "range": "<7.1.5",
                "fixAvailable": {"name": "vite", "version": "7.1.5", "isSemVerMajor": False},
                "via": [
                    {
                        "source": 1108,
                        "url": "https://github.com/advisories/GHSA-aaaa-bbbb-cccc",
                        "severity": severity,
                        "range": "<7.1.5",
                    }
                ],
            },
            # A package that is only vulnerable through another one names it as a string.
            "@vitejs/plugin-react": {"severity": severity, "range": "*", "fixAvailable": True, "via": ["vite"]},
        }
    }


def _click_findings():
    return audit.parse_pip_audit(PIP_REPORT, "production") + audit.parse_pip_audit(PIP_REPORT, "dev")


def test_python_findings_block_and_merge_across_scopes():
    """Every Python finding blocks; one advisory seen in two scopes is reported once with both."""
    exit_code, report, findings = audit.evaluate(_click_findings(), [], TODAY)

    assert exit_code == 1
    assert [(f.package, f.advisory, f.fix, f.scopes) for f in findings] == [
        ("click", "PYSEC-2026-2132", "8.3.3", ["production", "dev"])
    ]
    assert "**blocking**" in report


def test_npm_blocks_only_from_high_severity():
    """Findings from npm audit block at high/critical, moderate is reported; --omit=dev separates production."""
    moderate = audit.parse_npm_audit(_npm_report("moderate"), {}, "frontend")
    high = audit.parse_npm_audit(_npm_report("high"), _npm_report("high"), "frontend")

    assert [(f.package, f.advisory, f.blocking, f.scopes) for f in moderate] == [
        ("vite", "GHSA-aaaa-bbbb-cccc", False, ["frontend (dev)"])
    ]
    assert audit.evaluate(moderate, [], TODAY)[0] == 0
    assert [(f.fix, f.scopes) for f in high] == [("vite@7.1.5", ["frontend (production)"])]
    assert audit.evaluate(high, [], TODAY)[0] == 1


def test_an_exception_can_name_an_alias_and_unblocks_its_finding():
    """An unexpired exception matching the package and any advisory alias lets the run pass."""
    exception = audit.AuditException("GHSA-47fr-3ffg-hgmw", "click", "click.edit() is unused", TODAY)

    exit_code, report, findings = audit.evaluate(_click_findings(), [exception], TODAY)

    assert exit_code == 0
    assert findings[0].excepted
    assert "excepted" in report


def test_expired_and_stale_exceptions_fail_the_run():
    """An exception past its date, or one that matches nothing, fails even with no blocking finding."""
    expired = audit.AuditException("PYSEC-2026-2132", "click", "accepted", TODAY - datetime.timedelta(days=1))
    stale = audit.AuditException("GHSA-zzzz-zzzz-zzzz", "requests", "fixed upstream", TODAY)

    exit_code, report, findings = audit.evaluate(_click_findings(), [expired, stale], TODAY)

    assert exit_code == 1
    assert not findings[0].excepted
    assert "expired on 2026-10-03" in report
    assert "matches no finding" in report
    assert audit.evaluate([], [stale], TODAY)[0] == 1


def test_no_findings_passes():
    """A clean audit exits 0 and says so."""
    exit_code, report, _ = audit.evaluate([], [], TODAY)

    assert exit_code == 0
    assert "No known vulnerabilities" in report


def test_load_exceptions_validates_entries(tmp_path):
    """Exceptions need id, package, reason, and a TOML date for expires."""
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        '[[tool.janus.dependency_audit.exceptions]]\nid = "X"\npackage = "p"\nreason = "r"\nexpires = 2026-12-31\n'
    )
    assert audit.load_exceptions(pyproject) == [audit.AuditException("X", "p", "r", datetime.date(2026, 12, 31))]

    pyproject.write_text('[[tool.janus.dependency_audit.exceptions]]\nid = "X"\npackage = "p"\nexpires = "soon"\n')
    try:
        audit.load_exceptions(pyproject)
    except ValueError as error:
        assert "reason" in str(error)
    else:
        raise AssertionError("an exception without a reason must be rejected")


def test_the_repository_exception_list_is_valid():
    """The checked-in exception list parses."""
    audit.load_exceptions()


OSV_RECORD = {
    "id": "RUSTSEC-2026-0592",
    "aliases": ["CVE-2026-1"],
    "summary": "Stack overflow in `Url::origin()` on nested `blob:` URLs",
    "affected": [
        {
            "package": {"name": "url", "ecosystem": "crates.io"},
            "ranges": [{"events": [{"introduced": "0"}, {"fixed": "2.5.9"}]}],
        },
        {"package": {"name": "other", "ecosystem": "crates.io"}, "ranges": [{"events": [{"fixed": "9.9.9"}]}]},
    ],
}


def test_registry_crates_skips_path_and_git_packages(tmp_path):
    """Only crates.io packages are looked up; the workspace crate itself has no source."""
    lock = tmp_path / "Cargo.lock"
    lock.write_text(
        '[[package]]\nname = "app"\nversion = "0.1.0"\n\n'
        '[[package]]\nname = "url"\nversion = "2.5.8"\nsource = "registry+https://github.com/rust-lang/crates.io-index"\n\n'
        '[[package]]\nname = "g"\nversion = "1.0.0"\nsource = "git+https://example.org/g"\n'
    )

    assert audit.registry_crates(lock) == [("url", "2.5.8")]


def test_rust_vulnerabilities_block_and_unmaintained_notices_do_not():
    """A real advisory blocks with its fix version; an "is unmaintained" notice is only reported."""
    vulnerable = audit.parse_osv_vulnerability(OSV_RECORD, "url", "2.5.8", "todo-chat")
    unmaintained = audit.parse_osv_vulnerability(
        {"id": "RUSTSEC-2025-0075", "summary": "`unic-char-range` is unmaintained"},
        "unic-char-range",
        "0.9.0",
        "todo-chat",
    )

    assert (vulnerable.ecosystem, vulnerable.fix, vulnerable.blocking, vulnerable.aliases) == (
        "rust",
        "2.5.9",
        True,
        ["CVE-2026-1"],
    )
    assert (unmaintained.blocking, unmaintained.fix, unmaintained.severity) == (False, "none available", "unmaintained")
    assert audit.evaluate([vulnerable], [], TODAY)[0] == 1
    assert audit.evaluate([unmaintained], [], TODAY)[0] == 0


def test_cargo_audit_queries_osv_per_lockfile_and_reports_findings(monkeypatch, tmp_path):
    """The lockfile's crates go to OSV in batches and each hit becomes a finding."""
    lock = tmp_path / "Cargo.lock"
    lock.write_text(
        '[[package]]\nname = "url"\nversion = "2.5.8"\nsource = "registry+https://github.com/rust-lang/crates.io-index"\n\n'
        '[[package]]\nname = "serde"\nversion = "1.0.0"\nsource = "registry+https://github.com/rust-lang/crates.io-index"\n'
    )
    monkeypatch.setattr(audit, "ROOT", tmp_path)
    monkeypatch.setattr(audit, "CARGO_LOCKFILES", {"Cargo.lock": "demo"})
    sent = []

    def fake_post(path, body):
        sent.append((path, [q["package"]["name"] for q in body["queries"]]))
        return {"results": [{"vulns": [{"id": "RUSTSEC-2026-0592"}]}, {}]}

    monkeypatch.setattr(audit, "_osv_post", fake_post)
    monkeypatch.setattr(audit, "_osv_vulnerability", lambda vuln_id: OSV_RECORD)

    findings = audit.audit_cargo()

    assert sent == [("querybatch", ["url", "serde"])]
    assert len(findings) == 1
    assert [(f.package, f.version, f.advisory, f.scopes) for f in findings] == [
        ("url", "2.5.8", "RUSTSEC-2026-0592", ["demo"])
    ]


def test_cargo_audit_reports_an_advisory_once_when_osv_lists_it_under_two_ids(monkeypatch, tmp_path):
    """The same advisory under its RUSTSEC and GHSA ids is one finding."""
    lock = tmp_path / "Cargo.lock"
    lock.write_text(
        '[[package]]\nname = "url"\nversion = "2.5.8"\nsource = "registry+https://github.com/rust-lang/crates.io-index"\n'
    )
    monkeypatch.setattr(audit, "ROOT", tmp_path)
    monkeypatch.setattr(audit, "CARGO_LOCKFILES", {"Cargo.lock": "demo"})
    twin = {**OSV_RECORD, "id": "GHSA-aaaa-bbbb-cccc", "aliases": ["RUSTSEC-2026-0592"]}
    monkeypatch.setattr(
        audit,
        "_osv_post",
        lambda path, body: {"results": [{"vulns": [{"id": "RUSTSEC-2026-0592"}, {"id": "GHSA-aaaa-bbbb-cccc"}]}]},
    )
    monkeypatch.setattr(
        audit, "_osv_vulnerability", lambda vuln_id: OSV_RECORD if vuln_id.startswith("RUSTSEC") else twin
    )

    (finding,) = audit.audit_cargo()
    assert finding.advisory == "RUSTSEC-2026-0592"
    assert {"CVE-2026-1", "GHSA-aaaa-bbbb-cccc"} <= finding.ids  # an exception may name either id
