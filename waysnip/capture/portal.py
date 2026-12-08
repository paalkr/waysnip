"""Full-screen capture backend.

Dispatches to `gnome-screenshot`, the `org.freedesktop.portal.Screenshot`
D-Bus portal, or `grim` based on the active desktop environment (read from
`XDG_CURRENT_DESKTOP`), with fall-through to the next backend if the
preferred one fails for any reason.

The portal backend exists because GNOME 49 removed `gnome-screenshot` from
Mutter's private screenshot API allow-list — on GNOME 49+ (Ubuntu 26.04)
`gnome-screenshot -f` fails with AccessDenied while the portal keeps working.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import unquote, urlparse

import logging

log = logging.getLogger("waysnip.capture")

_GNOME_TOKENS = frozenset({"gnome", "gnome-classic", "gnome-flashback", "unity"})
_WLROOTS_TOKENS = frozenset({"sway", "hyprland", "wlroots", "wayfire", "river", "miracle-wm"})

# How long to wait for the portal Response signal.  Generous because some
# portal implementations show a permission dialog the user has to answer.
_PORTAL_TIMEOUT_MS = 60_000


def _desktop_tokens() -> set[str]:
    raw = os.environ.get("XDG_CURRENT_DESKTOP", "")
    return {tok.strip().lower() for tok in raw.split(":") if tok.strip()}


def _gnome_shell_major() -> int | None:
    """Return GNOME Shell's major version, or None if it can't be read."""
    try:
        result = subprocess.run(
            ["gnome-shell", "--version"], capture_output=True, text=True, timeout=2
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    match = re.search(r"(\d+)(?:\.\d+)*\s*$", result.stdout.strip())
    return int(match.group(1)) if match else None


def _backend_order() -> list[str]:
    tokens = _desktop_tokens()
    if tokens & _WLROOTS_TOKENS:
        return ["grim", "portal", "gnome-screenshot"]
    if tokens & _GNOME_TOKENS:
        # GNOME 49 took gnome-screenshot off Mutter's screenshot allow-list.
        # Depending on the build it then fails with AccessDenied or falls
        # back to X11 and hangs until our timeout, so go to the portal first.
        major = _gnome_shell_major()
        if major is not None and major >= 49:
            return ["portal", "gnome-screenshot", "grim"]
        return ["gnome-screenshot", "portal", "grim"]
    return ["gnome-screenshot", "portal", "grim"]


def _capture_via_gnome_screenshot(path: Path, show_cursor: bool) -> bool:
    cmd = ["gnome-screenshot", "-f", str(path)]
    if show_cursor:
        cmd.append("--include-pointer")
    return _run_capture(cmd, path, "gnome-screenshot")


def _capture_via_grim(path: Path, show_cursor: bool) -> bool:
    cmd = ["grim"]
    if show_cursor:
        cmd.append("-c")
    cmd.append(str(path))
    return _run_capture(cmd, path, "grim")


def _run_capture(cmd: list[str], path: Path, name: str) -> bool:
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=10)
    except FileNotFoundError:
        log.warning(f"{name} not installed")
        return False
    except subprocess.TimeoutExpired:
        log.warning(f"{name} timed out")
        return False
    if result.returncode != 0:
        log.warning(f"{name} failed: {result.stderr.decode(errors='replace').strip()}")
        return False
    if not path.exists() or path.stat().st_size == 0:
        log.warning(f"{name} produced no output")
        return False
    return True


def _portal_screenshot_request(interactive: bool) -> tuple[int | None, str]:
    """Fire one org.freedesktop.portal.Screenshot request and wait for Response.

    Event-driven via QtDBus: subscribe to the Request's Response signal,
    fire the Screenshot call, then spin a local QEventLoop with a hard
    timeout.  Never blocks Qt event processing and cannot hang forever
    (unlike the old dbus-monitor subprocess approach).

    Returns (response_code, uri).  response_code is None on transport
    failure or timeout; 0 means success, 1 user-cancelled, 2 denied.
    """
    try:
        from PyQt6.QtCore import QCoreApplication, QEventLoop, QObject, QTimer, pyqtSlot
        from PyQt6.QtDBus import QDBusConnection, QDBusInterface, QDBusMessage
    except ImportError as exc:
        log.warning(f"portal: QtDBus unavailable ({exc})")
        return None, ""

    if QCoreApplication.instance() is None:
        log.warning("portal: no Qt application running")
        return None, ""

    bus = QDBusConnection.sessionBus()
    if not bus.isConnected():
        log.warning("portal: session bus not connected")
        return None, ""

    # Predict the Request object path so we can subscribe before calling
    # (avoids racing the Response signal).
    token = f"waysnip_{os.getpid()}_{time.monotonic_ns()}"
    sender = bus.baseService().lstrip(":").replace(".", "_")
    request_path = f"/org/freedesktop/portal/desktop/request/{sender}/{token}"

    result: dict = {}
    loop = QEventLoop()

    class _Listener(QObject):
        @pyqtSlot(QDBusMessage)
        def handle(self, msg) -> None:  # noqa: ANN001
            args = msg.arguments()
            result["response"] = args[0] if args else 1
            result["results"] = args[1] if len(args) > 1 else {}
            loop.quit()

    listener = _Listener()

    def _subscribe(p: str) -> bool:
        return bus.connect(
            "org.freedesktop.portal.Desktop",
            p,
            "org.freedesktop.portal.Request",
            "Response",
            listener.handle,
        )

    def _unsubscribe(p: str) -> None:
        bus.disconnect(
            "org.freedesktop.portal.Desktop",
            p,
            "org.freedesktop.portal.Request",
            "Response",
            listener.handle,
        )

    if not _subscribe(request_path):
        log.warning("portal: could not subscribe to Response signal")
        return None, ""

    iface = QDBusInterface(
        "org.freedesktop.portal.Desktop",
        "/org/freedesktop/portal/desktop",
        "org.freedesktop.portal.Screenshot",
        bus,
    )
    reply = iface.call(
        "Screenshot", "", {"handle_token": token, "interactive": interactive}
    )
    if reply.type() == QDBusMessage.MessageType.ErrorMessage:
        log.warning(f"portal: {reply.errorName()}: {reply.errorMessage()}")
        _unsubscribe(request_path)
        return None, ""

    # Older portals may return a handle that differs from the predicted
    # path — re-subscribe on the actual one.
    args = reply.arguments()
    handle = args[0] if args else None
    actual_path = handle.path() if hasattr(handle, "path") else str(handle or "")
    if actual_path and actual_path != request_path:
        _unsubscribe(request_path)
        if not _subscribe(actual_path):
            log.warning("portal: could not subscribe to Response signal (actual path)")
            return None, ""
        request_path = actual_path

    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    timer.start(_PORTAL_TIMEOUT_MS)
    loop.exec()
    timer.stop()
    _unsubscribe(request_path)

    if "response" not in result:
        log.warning("portal: timed out waiting for Response")
        return None, ""

    uri = ""
    results = result.get("results") or {}
    if isinstance(results, dict):
        uri = str(results.get("uri", ""))
    return result["response"], uri


def _capture_via_portal(path: Path, show_cursor: bool) -> bool:  # noqa: ARG001
    """Capture via the org.freedesktop.portal.Screenshot D-Bus portal.

    Tries a silent (non-interactive) request first — that works when the
    permission store has a grant for the app (``waysnip setup`` adds one).
    On denial, retries interactively, which shows the desktop's permission
    dialog, except on GNOME: there an interactive request opens GNOME's own
    screenshot tool, and the region selector then showed the returned image
    at the wrong scale (seen on GNOME 49.5).  The portal has no show_cursor
    option; the parameter is ignored.
    """
    response, uri = _portal_screenshot_request(interactive=False)
    if response is None:
        return False
    if response == 1:
        log.info("portal: cancelled by user")
        return False
    if response != 0:
        if _desktop_tokens() & _GNOME_TOKENS:
            log.warning(
                f"portal: silent capture denied (response={response}); "
                "not retrying interactively on GNOME, it opens GNOME's own screenshot tool"
            )
            return False
        log.info("portal: silent capture denied, retrying with permission dialog")
        response, uri = _portal_screenshot_request(interactive=True)
        if response != 0:
            log.warning(f"portal: request denied or cancelled (response={response})")
            return False

    if not uri.startswith("file://"):
        log.warning(f"portal: unusable screenshot uri {uri!r}")
        return False

    src = Path(unquote(urlparse(uri).path))
    if not src.exists() or src.stat().st_size == 0:
        log.warning(f"portal: screenshot file missing or empty: {src}")
        return False

    # Move into our temp path so the portal's copy (often dropped in the
    # user's screenshots dir) doesn't linger.
    shutil.move(str(src), str(path))
    return True


_BACKENDS = {
    "gnome-screenshot": _capture_via_gnome_screenshot,
    "portal": _capture_via_portal,
    "grim": _capture_via_grim,
}


def capture_fullscreen(show_cursor: bool = False) -> Path | None:
    """Take a full-screen screenshot silently.

    Returns the path to a temporary PNG, or None if every backend failed.
    """
    tmp = tempfile.NamedTemporaryFile(suffix=".png", prefix="waysnip_", delete=False)
    tmp.close()
    path = Path(tmp.name)

    order = _backend_order()
    log.info("capture: desktop %r, trying %s",
             os.environ.get("XDG_CURRENT_DESKTOP", ""), " -> ".join(order))
    for backend in order:
        started = time.monotonic()
        if _BACKENDS[backend](path, show_cursor):
            log.info("capture: %s succeeded in %.2fs", backend, time.monotonic() - started)
            return path
        log.warning("capture: %s failed after %.2fs", backend, time.monotonic() - started)

    log.error("capture: every backend failed")
    path.unlink(missing_ok=True)
    return None
