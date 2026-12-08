"""Tests for the fullscreen-capture backend dispatch in waysnip.capture.portal."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from waysnip.capture import portal


@pytest.fixture(autouse=True)
def _no_gnome_version(monkeypatch):
    """Keep tests independent of the GNOME Shell on the test machine."""
    monkeypatch.setattr(portal, "_gnome_shell_major", lambda: None)


class TestGnomeVersionOrder:
    @pytest.mark.parametrize(
        "major, expected",
        [
            (49, ["portal", "gnome-screenshot", "grim"]),
            (50, ["portal", "gnome-screenshot", "grim"]),
            (48, ["gnome-screenshot", "portal", "grim"]),
            (None, ["gnome-screenshot", "portal", "grim"]),
        ],
    )
    def test_gnome_order_by_version(self, monkeypatch, major, expected):
        monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
        monkeypatch.setattr(portal, "_gnome_shell_major", lambda: major)
        assert portal._backend_order() == expected

    def test_version_ignored_outside_gnome(self, monkeypatch):
        monkeypatch.setattr(portal, "_gnome_shell_major", lambda: 49)
        monkeypatch.setenv("XDG_CURRENT_DESKTOP", "sway")
        assert portal._backend_order()[0] == "grim"
        monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")
        assert portal._backend_order()[0] == "gnome-screenshot"


class TestGnomeShellMajor:
    @pytest.mark.parametrize(
        "stdout, expected",
        [
            ("GNOME Shell 49.5\n", 49),
            ("GNOME Shell 46.0\n", 46),
            ("GNOME Shell 50\n", 50),
            ("", None),
            ("garbage", None),
        ],
    )
    def test_parse(self, monkeypatch, stdout, expected):
        monkeypatch.undo()
        monkeypatch.setattr(
            portal.subprocess, "run",
            lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout=stdout, stderr=""),
        )
        assert portal._gnome_shell_major() == expected

    def test_missing_binary(self, monkeypatch):
        monkeypatch.undo()

        def _raise(*a, **k):
            raise FileNotFoundError

        monkeypatch.setattr(portal.subprocess, "run", _raise)
        assert portal._gnome_shell_major() is None


class TestBackendOrder:
    @pytest.mark.parametrize(
        "xdg, expected_first",
        [
            ("GNOME", "gnome-screenshot"),
            ("ubuntu:GNOME", "gnome-screenshot"),
            ("pop:GNOME", "gnome-screenshot"),
            ("GNOME-Classic:GNOME", "gnome-screenshot"),
            ("Unity", "gnome-screenshot"),
            ("sway", "grim"),
            ("Hyprland", "grim"),
            ("wlroots", "grim"),
            ("Wayfire", "grim"),
            ("river", "grim"),
            ("KDE", "gnome-screenshot"),
            ("", "gnome-screenshot"),
        ],
    )
    def test_first_backend_for_env(self, monkeypatch, xdg, expected_first):
        monkeypatch.setenv("XDG_CURRENT_DESKTOP", xdg)
        order = portal._backend_order()
        assert order[0] == expected_first
        assert len(order) == 3
        assert set(order) == {"gnome-screenshot", "portal", "grim"}

    def test_portal_is_second_choice_everywhere(self, monkeypatch):
        for xdg in ("GNOME", "sway", "KDE", ""):
            monkeypatch.setenv("XDG_CURRENT_DESKTOP", xdg)
            assert portal._backend_order()[1] == "portal"

    def test_no_xdg_var_falls_back_to_gnome_first(self, monkeypatch):
        monkeypatch.delenv("XDG_CURRENT_DESKTOP", raising=False)
        order = portal._backend_order()
        assert order[0] == "gnome-screenshot"


@pytest.fixture(autouse=True)
def _stub_portal_backend(monkeypatch):
    """Keep dispatch tests away from the real D-Bus portal.

    Tests that want portal behavior override _BACKENDS["portal"] themselves.
    """
    monkeypatch.setitem(portal._BACKENDS, "portal", lambda path, show_cursor: False)


def _fake_run(written: dict[str, bool]):
    """Build a subprocess.run side-effect that simulates per-binary outcomes.

    written maps binary name -> bool (True if the run should succeed and write
    a non-empty file).
    """

    def runner(cmd, capture_output=True, timeout=10):
        binary = cmd[0]
        outcome = written.get(binary, False)
        # find the path argument
        if binary == "gnome-screenshot":
            path = Path(cmd[cmd.index("-f") + 1])
        elif binary == "grim":
            path = Path(cmd[-1])
        else:
            raise FileNotFoundError(binary)

        if outcome is FileNotFoundError:
            raise FileNotFoundError(binary)
        if outcome is subprocess.TimeoutExpired:
            raise subprocess.TimeoutExpired(cmd, timeout)
        if outcome:
            path.write_bytes(b"fake-png")
            return MagicMock(returncode=0, stderr=b"")
        return MagicMock(returncode=1, stderr=b"simulated failure")

    return runner


class TestCaptureFullscreenDispatch:
    def test_gnome_env_uses_gnome_screenshot(self, monkeypatch):
        monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
        monkeypatch.setattr(
            portal.subprocess, "run",
            _fake_run({"gnome-screenshot": True, "grim": False}),
        )
        result = portal.capture_fullscreen()
        assert result is not None and result.exists()
        result.unlink()

    def test_sway_env_uses_grim(self, monkeypatch):
        monkeypatch.setenv("XDG_CURRENT_DESKTOP", "sway")
        monkeypatch.setattr(
            portal.subprocess, "run",
            _fake_run({"gnome-screenshot": False, "grim": True}),
        )
        result = portal.capture_fullscreen()
        assert result is not None and result.exists()
        result.unlink()

    def test_gnome_env_falls_through_to_grim_on_failure(self, monkeypatch):
        monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
        monkeypatch.setattr(
            portal.subprocess, "run",
            _fake_run({"gnome-screenshot": False, "grim": True}),
        )
        result = portal.capture_fullscreen()
        assert result is not None and result.exists()
        result.unlink()

    def test_sway_env_falls_through_to_gnome_screenshot(self, monkeypatch):
        monkeypatch.setenv("XDG_CURRENT_DESKTOP", "sway")
        monkeypatch.setattr(
            portal.subprocess, "run",
            _fake_run({"gnome-screenshot": True, "grim": False}),
        )
        result = portal.capture_fullscreen()
        assert result is not None and result.exists()
        result.unlink()

    def test_both_backends_fail_returns_none(self, monkeypatch):
        monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
        monkeypatch.setattr(
            portal.subprocess, "run",
            _fake_run({"gnome-screenshot": False, "grim": False}),
        )
        result = portal.capture_fullscreen()
        assert result is None

    def test_gnome_screenshot_missing_falls_through(self, monkeypatch):
        monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
        monkeypatch.setattr(
            portal.subprocess, "run",
            _fake_run({"gnome-screenshot": FileNotFoundError, "grim": True}),
        )
        result = portal.capture_fullscreen()
        assert result is not None and result.exists()
        result.unlink()

    def test_grim_missing_falls_through(self, monkeypatch):
        monkeypatch.setenv("XDG_CURRENT_DESKTOP", "sway")
        monkeypatch.setattr(
            portal.subprocess, "run",
            _fake_run({"gnome-screenshot": True, "grim": FileNotFoundError}),
        )
        result = portal.capture_fullscreen()
        assert result is not None and result.exists()
        result.unlink()

    def test_timeout_falls_through(self, monkeypatch):
        monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
        monkeypatch.setattr(
            portal.subprocess, "run",
            _fake_run({"gnome-screenshot": subprocess.TimeoutExpired, "grim": True}),
        )
        result = portal.capture_fullscreen()
        assert result is not None and result.exists()
        result.unlink()

    def test_show_cursor_passed_to_gnome_screenshot(self, monkeypatch):
        monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
        seen_cmd: list[list[str]] = []

        def runner(cmd, capture_output=True, timeout=10):
            seen_cmd.append(list(cmd))
            Path(cmd[cmd.index("-f") + 1]).write_bytes(b"fake-png")
            return MagicMock(returncode=0, stderr=b"")

        monkeypatch.setattr(portal.subprocess, "run", runner)
        result = portal.capture_fullscreen(show_cursor=True)
        assert result is not None and result.exists()
        result.unlink()
        assert "--include-pointer" in seen_cmd[0]

    def test_show_cursor_passed_to_grim(self, monkeypatch):
        monkeypatch.setenv("XDG_CURRENT_DESKTOP", "sway")
        seen_cmd: list[list[str]] = []

        def runner(cmd, capture_output=True, timeout=10):
            seen_cmd.append(list(cmd))
            Path(cmd[-1]).write_bytes(b"fake-png")
            return MagicMock(returncode=0, stderr=b"")

        monkeypatch.setattr(portal.subprocess, "run", runner)
        result = portal.capture_fullscreen(show_cursor=True)
        assert result is not None and result.exists()
        result.unlink()
        assert "-c" in seen_cmd[0]

    def test_gnome_falls_through_to_portal(self, monkeypatch):
        """GNOME 49+ scenario: gnome-screenshot AccessDenied → portal works."""
        monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
        monkeypatch.setattr(
            portal.subprocess, "run",
            _fake_run({"gnome-screenshot": False, "grim": False}),
        )

        def fake_portal(path: Path, show_cursor: bool) -> bool:
            path.write_bytes(b"fake-png")
            return True

        monkeypatch.setitem(portal._BACKENDS, "portal", fake_portal)
        result = portal.capture_fullscreen()
        assert result is not None and result.exists()
        result.unlink()

    def test_portal_failure_falls_through_to_grim(self, monkeypatch):
        monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
        monkeypatch.setattr(
            portal.subprocess, "run",
            _fake_run({"gnome-screenshot": False, "grim": True}),
        )
        # autouse fixture already stubs portal to fail
        result = portal.capture_fullscreen()
        assert result is not None and result.exists()
        result.unlink()

    def test_empty_output_file_treated_as_failure(self, monkeypatch):
        monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")

        def runner(cmd, capture_output=True, timeout=10):
            # Don't write any bytes — leaves the tempfile at size 0.
            if cmd[0] == "grim":
                Path(cmd[-1]).write_bytes(b"fake-png")
                return MagicMock(returncode=0, stderr=b"")
            return MagicMock(returncode=0, stderr=b"")

        monkeypatch.setattr(portal.subprocess, "run", runner)
        result = portal.capture_fullscreen()
        # gnome-screenshot returned 0 but produced empty file -> fall through to grim
        assert result is not None and result.exists()
        result.unlink()


class TestPortalInteractiveRetry:
    """A denied silent portal request is retried interactively, except on GNOME."""

    def _record_requests(self, monkeypatch):
        calls: list[bool] = []

        def fake_request(interactive: bool):
            calls.append(interactive)
            return 2, ""

        monkeypatch.setattr(portal, "_portal_screenshot_request", fake_request)
        return calls

    def test_gnome_does_not_retry_interactively(self, monkeypatch, tmp_path):
        monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
        calls = self._record_requests(monkeypatch)
        assert portal._capture_via_portal(tmp_path / "shot.png", False) is False
        assert calls == [False]

    def test_other_desktops_retry_interactively(self, monkeypatch, tmp_path):
        monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")
        calls = self._record_requests(monkeypatch)
        assert portal._capture_via_portal(tmp_path / "shot.png", False) is False
        assert calls == [False, True]
