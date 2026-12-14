"""Desktop tray integration for Janus."""

import logging
import os
from pathlib import Path

from janus.config import settings

logger = logging.getLogger("janus")

_tray_dashboard_url = settings.base_url

#: The Classic shell's owl, rendered from frontend/public/assets/janus-v1.svg by
#: `npm run render:tray-icon` (Pillow cannot read SVG).
TRAY_ICON_PATH = Path(__file__).with_name("janus-tray.png")

#: What a failed tray import needs, per session type (docs/docs/desktop.md, "Tray icon").
_DESKTOP_EXTRA_HINT = (
    'install the desktop extra (uv tool install "janus-assistant[desktop]" or uv sync --extra desktop)'
)
_WAYLAND_TRAY_HINT = (
    "on Wayland the tray also needs PyGObject importable from Janus's Python environment and the GTK 3 and "
    "Ayatana AppIndicator libraries: install python-gobject gtk3 libayatana-appindicator (Arch) or python3-gi "
    "gir1.2-gtk-3.0 gir1.2-ayatanaappindicator3-0.1 (Debian/Ubuntu), then add PyGObject to the environment "
    '(uv tool install --force "janus-assistant[desktop]" --with PyGObject); '
    'see the Desktop docs, "Tray icon on Wayland"'
)


def set_tray_dashboard_url(url: str) -> None:
    """Set the dashboard URL opened by the tray menu."""
    global _tray_dashboard_url
    _tray_dashboard_url = url


def create_tray_icon():
    """Create and run a system tray icon for Janus."""
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        logger.info("Skipping Janus tray icon because no graphical session is available.")
        return

    wayland = bool(os.environ.get("WAYLAND_DISPLAY"))
    if wayland:
        os.environ["PYSTRAY_BACKEND"] = "appindicator"

    try:
        import pystray
        from PIL import Image
    except Exception as exc:
        hint = _WAYLAND_TRAY_HINT if wayland else _DESKTOP_EXTRA_HINT
        logger.warning("Skipping Janus tray icon because desktop dependencies are unavailable (%s); %s", exc, hint)
        return

    image = Image.open(TRAY_ICON_PATH)

    def on_open_dashboard(icon, item):
        import webbrowser

        webbrowser.open(_tray_dashboard_url)

    def on_quit(icon, item):
        icon.stop()
        os._exit(0)

    menu = pystray.Menu(pystray.MenuItem("Open Dashboard", on_open_dashboard), pystray.MenuItem("Quit", on_quit))
    icon = pystray.Icon("Janus", image, "Janus AI Assistant", menu)
    icon.run()
