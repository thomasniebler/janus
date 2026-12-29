#!/usr/bin/env bash
# Tells whether this host can run headless Chromium for Janus, before anything is moved there.
#
# Run it as the user Janus will run as, on the host itself:
#   bash browser_host_check.sh
#
# It needs no root and touches nothing outside one temporary directory (about 500 MB free),
# which it removes at the end. It downloads Playwright from PyPI and Chromium from Playwright's
# download server, opens one page it generates itself, and prints a short report. The report
# holds no user name, host name or path, so it can be pasted into a chat or an issue.
#
# Exit code: 0 Chromium runs with its sandbox, 1 it runs only without, 2 it does not run.
set -uo pipefail

work="$(mktemp -d "${TMPDIR:-/tmp}/janus-browser-check.XXXXXX")" || exit 2
trap 'rm -rf "$work"' EXIT
export PLAYWRIGHT_BROWSERS_PATH="$work/browsers"
# Keep the installers' caches, and a Python uv may download, inside the directory removed at the end.
export UV_CACHE_DIR="$work/uv-cache" UV_PYTHON_INSTALL_DIR="$work/python" PIP_CACHE_DIR="$work/pip-cache"

# The memory limit of the innermost control group that sets one, in MiB.
memory_limit() {
  local dir value
  dir="/sys/fs/cgroup$(sed -n 's/^0:://p' /proc/self/cgroup 2>/dev/null)"
  while [ "$dir" != "/sys/fs" ] && [ "$dir" != "/" ] && [ "$dir" != "." ]; do
    value="$(cat "$dir/memory.max" 2>/dev/null)"
    if [ -n "$value" ] && [ "$value" != "max" ]; then
      echo "$((value / 1048576)) MiB"
      return
    fi
    dir="$(dirname "$dir")"
  done
  echo "none found"
}

echo "== Janus browser host check =="
echo "system:        $(. /etc/os-release 2>/dev/null && echo "${PRETTY_NAME:-unknown}")"
echo "glibc:         $(getconf GNU_LIBC_VERSION 2>/dev/null || echo unknown)"
echo "memory limit:  $(memory_limit)"
echo "uv:            $(command -v uv >/dev/null && uv --version || echo missing)"

if command -v uv >/dev/null; then
  uv venv -q "$work/venv" && uv pip install -q --python "$work/venv/bin/python" playwright
else
  python3 -m venv "$work/venv" && "$work/venv/bin/pip" install -q playwright
fi >"$work/install.log" 2>&1
if [ ! -x "$work/venv/bin/playwright" ]; then
  echo "result:        FAILED, Playwright could not be installed"
  tail -n 5 "$work/install.log" | sed "s|$work|<tmp>|g; s|$HOME|~|g"
  exit 2
fi
if ! "$work/venv/bin/playwright" install --only-shell chromium >"$work/install.log" 2>&1; then
  echo "result:        FAILED, Chromium could not be downloaded"
  tail -n 5 "$work/install.log" | sed "s|$work|<tmp>|g; s|$HOME|~|g"
  exit 2
fi

shell="$(find "$PLAYWRIGHT_BROWSERS_PATH" -type f -name '*headless*shell' -perm -u+x | head -n 1)"
missing="$(ldd "$shell" 2>/dev/null | awk '/not found/ {print $1}' | sort -u | tr '\n' ' ')"
echo "missing libs:  ${missing:-none}"

"$work/venv/bin/python" -I - "$shell" <<'PY'
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

PAGE = "<h1>Janus</h1><button onclick=\"this.textContent='clicked'\">go</button>" + "<p>row</p>" * 2000


def memory_mib(executable: str) -> int:
    """Proportional memory of every process started from the downloaded browser."""
    total = 0
    for process in Path("/proc").glob("[0-9]*"):
        try:
            if not (process / "cmdline").read_bytes().startswith(executable.encode()):
                continue
            rollup = (process / "smaps_rollup").read_text()
        except OSError:
            continue
        total += sum(int(line.split()[1]) for line in rollup.splitlines() if line.startswith("Pss:"))
    return total // 1024


def attempt(sandbox: bool) -> bool:
    label = "sandbox on: " if sandbox else "sandbox off:"
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(chromium_sandbox=sandbox)
            page = browser.new_page()
            page.set_content(PAGE)
            page.get_by_role("button").click()
            clicked = page.get_by_role("button").inner_text() == "clicked"
            picture = len(page.screenshot()) > 1000
            memory = memory_mib(sys.argv[1])
            version = browser.version
            browser.close()
    except Exception as exc:  # noqa: BLE001 - every failure is the finding
        text = str(exc)
        reasons = ("No usable sandbox", "Running as root without --no-sandbox", "error while loading shared libraries", "Operation not permitted", "GLIBC_")
        reason = next((known for known in reasons if known in text), type(exc).__name__)
        print(f"{label}  FAILED ({reason})")
        return False
    print(f"{label}  {'works' if clicked and picture else 'FAILED (page did not react)'}, "
          f"Chromium {version}, {memory} MiB")
    return clicked and picture


if attempt(True):
    print("result:        OK")
    sys.exit(0)
if attempt(False):
    print("result:        PARTLY, Chromium runs only without its sandbox")
    sys.exit(1)
print("result:        FAILED, Chromium does not start")
sys.exit(2)
PY
