"""Application singleton — single-instance IPC, orchestration, lifecycle."""

from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path

from PyQt6.QtCore import QByteArray
from PyQt6.QtGui import QPixmap
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon

from waysnip.config import AppConfig
from waysnip.constants import APP_DISPLAY_NAME, SOCKET_NAME_TEMPLATE
from waysnip.log import setup_logging

# ---------------------------------------------------------------------------
# Optional imports for modules built by other agents.  Stubs are used when
# the real modules are not yet available.
# ---------------------------------------------------------------------------
from waysnip.capture.portal import capture_fullscreen
from waysnip.capture.region_selector import RegionSelector
from waysnip.capture.clipboard import ClipboardManager
from waysnip.editor.editor_window import EditorWindow
from waysnip.save import save_screenshot

log = logging.getLogger("waysnip.app")


def _socket_name() -> str:
    return SOCKET_NAME_TEMPLATE.format(uid=os.getuid())


def _try_send_to_running_instance(command: str) -> bool:
    """Attempt to send *command* to an already-running WaySnip instance.

    Returns True if the message was sent (meaning we should exit), False if no
    running instance was found.
    """
    sock = QLocalSocket()
    sock.connectToServer(_socket_name())
    if not sock.waitForConnected(500):
        return False

    payload = json.dumps({"command": command}).encode()
    sock.write(QByteArray(payload))
    sock.waitForBytesWritten(1000)
    sock.disconnectFromServer()
    return True


class WaySnipApp:
    """Top-level application object that owns the Qt event loop."""

    def __init__(self, command: str) -> None:
        self._app = QApplication.instance() or QApplication(sys.argv)
        self._app.setApplicationName(APP_DISPLAY_NAME)
        self._app.setDesktopFileName("waysnip")
        self._app.setQuitOnLastWindowClosed(False)
        self._set_app_icon()

        self._config = AppConfig.load()
        self._server: QLocalServer | None = None
        self._tray = None
        self._region_selector: RegionSelector | None = None
        self._gallery_window = None
        self._settings_dialog = None
        self._pending_command = command

        self._load_stylesheet()

    # ---- Lifecycle ---------------------------------------------------------

    def start(self) -> int:
        """Set up the local server, tray icon, and execute the initial command."""
        self._start_server()

        if self._config.tray.enabled:
            from waysnip.tray import TrayIcon

            self._tray = TrayIcon(self)
            self._tray.show()

        # Keep app alive until we explicitly allow quitting.
        # Without tray, the app should quit when the last editor/gallery
        # window closes — but NOT when the region selector closes.
        self._app.setQuitOnLastWindowClosed(False)

        self._dispatch(self._pending_command)

        return self._app.exec()

    # ---- IPC Server --------------------------------------------------------

    def _start_server(self) -> None:
        self._server = QLocalServer(self._app)
        # Remove stale socket if present.
        QLocalServer.removeServer(_socket_name())
        if not self._server.listen(_socket_name()):
            log.warning("could not start IPC server: %s", self._server.errorString())
            return
        self._server.newConnection.connect(self._on_new_connection)

    def _on_new_connection(self) -> None:
        conn = self._server.nextPendingConnection()
        if conn is None:
            return
        conn.waitForReadyRead(1000)
        data = conn.readAll().data()
        conn.close()
        try:
            msg = json.loads(data.decode())
            self._dispatch(msg.get("command", "region"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            log.warning("IPC: unreadable message %r", data[:200])

    # ---- Command dispatch --------------------------------------------------

    def _dispatch(self, command: str) -> None:
        log.info("command: %s", command)
        if command == "tray":
            # Just stay in tray, no action
            return
        actions = {
            "region": self.do_capture_region,
            "fullscreen": self.do_capture_fullscreen,
            "gallery": self.do_open_gallery,
            "config": self.do_open_settings,
        }
        action = actions.get(command, self.do_capture_region)
        action()

    # ---- Capture orchestration ---------------------------------------------

    def _notify_capture_failed(self) -> None:
        """Tell the user a capture failed instead of failing silently."""
        log.error("capture failed, no screenshot taken")
        if self._tray is not None:
            self._tray.showMessage(
                APP_DISPLAY_NAME,
                "Screenshot failed. Details in ~/.local/state/waysnip/waysnip.log",
                QSystemTrayIcon.MessageIcon.Warning,
            )

    def do_capture_region(self) -> None:
        # Cancel any existing selector (retry/restart behavior).
        if self._region_selector is not None:
            self._region_selector.close()
            self._region_selector = None

        show_cursor = self._config.capture.show_cursor
        path = capture_fullscreen(show_cursor=show_cursor)
        if path is None:
            self._notify_capture_failed()
            return
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            return

        def _on_region_selected(cropped):
            self._region_selector = None
            if cropped is None or cropped.isNull():
                return
            self._copy_to_clipboard(cropped)
            self._post_capture(cropped)

        def _on_cancelled():
            self._region_selector = None
            if not self._config.tray.enabled:
                self._app.quit()

        self._region_selector = RegionSelector(pixmap)
        self._region_selector.region_selected.connect(_on_region_selected)
        self._region_selector.cancelled.connect(_on_cancelled)
        self._region_selector.show()

    def do_capture_fullscreen(self) -> None:
        show_cursor = self._config.capture.show_cursor
        path = capture_fullscreen(show_cursor=show_cursor)
        if path is None:
            self._notify_capture_failed()
            return
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            return
        self._copy_to_clipboard(pixmap)
        self._post_capture(pixmap)

    # ---- Gallery / Settings ------------------------------------------------

    def do_open_gallery(self) -> None:
        from waysnip.gallery.gallery_window import GalleryWindow

        if self._gallery_window is None:
            self._gallery_window = GalleryWindow(self._config)
        self._gallery_window.show()
        self._gallery_window.raise_()
        self._gallery_window.activateWindow()

    def do_open_settings(self) -> None:
        from waysnip.settings_dialog import SettingsDialog

        if self._settings_dialog is None or not self._settings_dialog.isVisible():
            self._settings_dialog = SettingsDialog(self._config)
            self._settings_dialog.config_saved.connect(self._on_config_saved)
        self._settings_dialog.show()
        self._settings_dialog.raise_()
        self._settings_dialog.activateWindow()

    # ---- Helpers -----------------------------------------------------------

    def _post_capture(self, pixmap) -> None:
        """Open editor or save, depending on config."""
        action = self._config.capture.after_capture

        # Auto-save: persist the fresh snip to the gallery immediately so the
        # user doesn't have to press Ctrl+S.  Modes that already save ("save",
        # "clipboard+save") reuse this file instead of writing a second one.
        saved_path = None
        if self._config.capture.auto_save:
            saved_path = self._save_to_gallery(pixmap)

        if action == "editor":
            self._open_editor(pixmap, autosaved_path=saved_path)
        elif action in ("save", "clipboard+save"):
            if saved_path is None:
                self._save_to_gallery(pixmap)
        # "clipboard" — already copied above, nothing more to do.

    def _save_to_gallery(self, pixmap):
        """Save a fresh (un-annotated) snip and refresh the gallery."""
        path = self._save_pixmap(pixmap, original_pixmap=pixmap)
        log.info("auto-saved snip to %s", path)
        if self._gallery_window is not None:
            self._gallery_window.refresh()
        return path

    def _open_editor(self, pixmap, autosaved_path=None) -> None:
        autosaved = str(autosaved_path) if autosaved_path else None
        win = EditorWindow(pixmap, self._config, autosaved_path=autosaved)
        win.gallery_requested.connect(self.do_open_gallery)
        # Keep a reference so the window isn't garbage collected
        if not hasattr(self, "_editor_windows"):
            self._editor_windows = []
        self._editor_windows.append(win)
        def _on_editor_destroyed():
            if win in self._editor_windows:
                self._editor_windows.remove(win)
            # If no tray and no more windows, quit
            if not self._config.tray.enabled and not self._editor_windows:
                self._app.quit()

        win.destroyed.connect(_on_editor_destroyed)
        win.image_saved.connect(self._on_image_saved)
        win.show()
        win.raise_()
        win.activateWindow()

    def _save_pixmap(self, pixmap, annotations=None, original_pixmap=None) -> None:
        path = save_screenshot(pixmap, annotations or [], original_pixmap, self._config)
        return path

    @staticmethod
    def _copy_to_clipboard(pixmap) -> None:
        ClipboardManager.copy_image_from_pixmap(pixmap)

    def _on_image_saved(self, path: str) -> None:
        """Refresh the gallery when an editor saves."""
        if self._gallery_window is not None:
            self._gallery_window.refresh()

    def _on_config_saved(self) -> None:
        self._config = AppConfig.load()
        if self._tray is not None:
            self._tray.reload_config(self._config)
        # Propagate to open editor windows
        if hasattr(self, "_editor_windows"):
            for win in self._editor_windows:
                if hasattr(win, "_config"):
                    win._config = self._config
        # Propagate to gallery
        if self._gallery_window is not None:
            self._gallery_window._config = self._config

    def _set_app_icon(self) -> None:
        from PyQt6.QtGui import QIcon
        icon_path = Path(__file__).parent / "resources" / "icons" / "waysnip.svg"
        if icon_path.exists():
            self._app.setWindowIcon(QIcon(str(icon_path)))

    def _load_stylesheet(self) -> None:
        qss_path = Path(__file__).parent / "resources" / "style.qss"
        if qss_path.exists():
            icons = (qss_path.parent / "icons").as_posix()
            self._app.setStyleSheet(qss_path.read_text().replace("@ICONS@", icons))



# ---------------------------------------------------------------------------
# Public entry point called from cli.py
# ---------------------------------------------------------------------------

def run(command: str) -> None:
    """Start WaySnip or talk to an existing instance."""
    setup_logging()
    # We need a QApplication for QLocalSocket even when just sending IPC.
    _temp_app = QApplication.instance() or QApplication(sys.argv)

    if _try_send_to_running_instance(command):
        log.info("sent %r to the running instance", command)
        sys.exit(0)

    from importlib.metadata import PackageNotFoundError, version

    try:
        app_version = version("waysnip")
    except PackageNotFoundError:
        app_version = "unknown"
    log.info("starting WaySnip %s (%s), command %r", app_version, sys.executable, command)

    app = WaySnipApp(command)
    sys.exit(app.start())
