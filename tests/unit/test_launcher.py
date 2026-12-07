from __future__ import annotations

import pytest

from core.environment import Environment
from core.launcher import LaunchPlan, plan


def _environment(
    desktop: str = "", session_type: str = "", wayland_display=None
) -> Environment:
    return Environment(
        desktop=desktop,
        session_type=session_type,
        wayland_display=wayland_display,
        backends={},
        tools={},
    )


@pytest.mark.parametrize(
    "desktop", ["MATE", "ubuntu:MATE", "X-Cinnamon", "XFCE", "GNOME"]
)
def test_mate_x11_native_opens_ui(desktop):
    result = plan(
        _environment(desktop=desktop, session_type="x11"), flatpak=False
    )

    assert result == LaunchPlan(mode="ui")
    assert result.spawn_daemon is False
    assert result.notify_hint is False


@pytest.mark.parametrize(
    "desktop", ["MATE", "ubuntu:MATE", "X-Cinnamon", "XFCE", "GNOME"]
)
def test_mate_x11_flatpak_opens_ui_and_spawns_daemon(desktop):
    result = plan(
        _environment(desktop=desktop, session_type="x11"), flatpak=True
    )

    assert result == LaunchPlan(mode="ui", spawn_daemon=True)


@pytest.mark.parametrize(
    ("desktop", "session_type", "wayland_display"),
    [
        ("KDE", "x11", None),
        ("KDE", "wayland", "wayland-0"),
        ("plasma", "wayland", "wayland-0"),
        ("ubuntu:KDE", "wayland", None),
    ],
)
def test_kde_native_starts_only_daemon(desktop, session_type, wayland_display):
    result = plan(
        _environment(
            desktop=desktop,
            session_type=session_type,
            wayland_display=wayland_display,
        ),
        flatpak=False,
    )

    assert result == LaunchPlan(mode="daemon")
    assert result.notify_hint is False


def test_kde_native_x11_no_notification():
    result = plan(_environment(desktop="KDE", session_type="x11"), flatpak=False)

    assert result.mode == "daemon"
    assert result.notify_hint is False


@pytest.mark.parametrize(
    ("desktop", "session_type", "wayland_display"),
    [
        ("KDE", "wayland", "wayland-0"),
        ("plasma", "x11", None),
    ],
)
def test_kde_flatpak_notifies_hint(desktop, session_type, wayland_display):
    result = plan(
        _environment(
            desktop=desktop,
            session_type=session_type,
            wayland_display=wayland_display,
        ),
        flatpak=True,
    )

    assert result.mode == "daemon"
    assert result.notify_hint is True


@pytest.mark.parametrize(
    ("session_type", "wayland_display"),
    [("wayland", "wayland-0"), ("wayland", None), ("x11", "wayland-0")],
)
def test_other_wayland_is_an_error(session_type, wayland_display):
    result = plan(
        _environment(
            desktop="GNOME",
            session_type=session_type,
            wayland_display=wayland_display,
        ),
        flatpak=True,
    )

    assert result.mode == "error"
    assert result.message
    assert "X11" in result.message


@pytest.mark.parametrize("desktop", ["MATE", "KDE", "GNOME"])
@pytest.mark.parametrize("flatpak", [True, False])
def test_daemon_only_always_runs_daemon(desktop, flatpak):
    result = plan(
        _environment(desktop=desktop, session_type="wayland"),
        flatpak=flatpak,
        daemon_only=True,
    )

    assert result == LaunchPlan(mode="daemon")


def test_kde_detection_is_case_insensitive():
    assert plan(
        _environment(desktop="KDE", session_type="x11"), flatpak=False
    ).mode == "daemon"
    assert plan(
        _environment(desktop="kde", session_type="x11"), flatpak=False
    ).mode == "daemon"
    assert plan(
        _environment(desktop="Plasma", session_type="x11"), flatpak=False
    ).mode == "daemon"


def test_launch_plan_is_frozen():
    result = LaunchPlan(mode="ui")

    with pytest.raises(Exception):
        result.mode = "daemon"


import core.launcher as launcher


def _patch_environment(monkeypatch, environment, flatpak):
    monkeypatch.setattr(launcher, "detect_environment", lambda: environment)
    monkeypatch.setattr(launcher, "is_flatpak", lambda: flatpak)


def test_main_help_exits_zero(monkeypatch, capsys):
    monkeypatch.setattr(
        launcher, "detect_environment", lambda: pytest.fail("não detectar")
    )

    with pytest.raises(SystemExit) as excinfo:
        launcher.main(["--help"])

    assert excinfo.value.code == 0
    captured = capsys.readouterr()
    assert "deskawake-launch" in captured.out
    assert "--daemon-only" in captured.out


def test_main_rejects_unknown_flag(monkeypatch):
    with pytest.raises(SystemExit) as excinfo:
        launcher.main(["--bogus"])

    assert excinfo.value.code == 2


def test_main_wayland_error_returns_one(monkeypatch, capsys):
    _patch_environment(
        monkeypatch,
        _environment(desktop="GNOME", session_type="wayland"),
        flatpak=True,
    )
    calls = []
    monkeypatch.setattr(launcher, "_run_cli", lambda command: calls.append(command))

    code = launcher.main([])

    assert code == 1
    assert calls == []
    assert "X11" in capsys.readouterr().err


def test_main_mate_native_runs_ui(monkeypatch):
    _patch_environment(
        monkeypatch, _environment(desktop="MATE", session_type="x11"), False
    )
    calls = []
    monkeypatch.setattr(launcher, "_run_cli", lambda command: calls.append(command) or 0)

    assert launcher.main([]) == 0
    assert calls == ["ui"]


def test_main_initializes_dbus_main_loop_before_environment(monkeypatch):
    order = []
    monkeypatch.setattr(
        launcher, "DBusGMainLoop", lambda **kwargs: order.append("mainloop")
    )
    monkeypatch.setattr(
        launcher,
        "detect_environment",
        lambda: order.append("environment")
        or _environment(desktop="MATE", session_type="x11"),
    )
    monkeypatch.setattr(launcher, "is_flatpak", lambda: False)
    monkeypatch.setattr(launcher, "_run_cli", lambda command: 0)

    assert launcher.main([]) == 0
    assert order == ["mainloop", "environment"]


def test_main_mate_flatpak_spawns_and_terminates_child(monkeypatch):
    _patch_environment(
        monkeypatch, _environment(desktop="MATE", session_type="x11"), True
    )
    events = []
    child = object()
    monkeypatch.setattr(launcher, "_spawn_daemon", lambda: events.append("spawn") or child)
    monkeypatch.setattr(
        launcher, "_terminate", lambda handle: events.append(("terminate", handle))
    )
    monkeypatch.setattr(launcher, "_run_cli", lambda command: events.append(command) or 0)

    assert launcher.main([]) == 0
    assert events == ["spawn", "ui", ("terminate", child)]


def test_main_kde_flatpak_notifies_and_runs_daemon(monkeypatch):
    _patch_environment(
        monkeypatch, _environment(desktop="KDE", session_type="wayland"), True
    )
    events = []
    monkeypatch.setattr(
        launcher, "notify_once", lambda *args, **kwargs: events.append("notify") or True
    )
    monkeypatch.setattr(launcher, "_run_cli", lambda command: events.append(command) or 0)

    assert launcher.main([]) == 0
    assert events == ["notify", "daemon"]


def test_main_daemon_only_skips_notification(monkeypatch):
    _patch_environment(
        monkeypatch, _environment(desktop="KDE", session_type="wayland"), True
    )
    events = []
    monkeypatch.setattr(
        launcher, "notify_once", lambda *args, **kwargs: events.append("notify")
    )
    monkeypatch.setattr(launcher, "_run_cli", lambda command: events.append(command) or 0)

    assert launcher.main(["--daemon-only"]) == 0
    assert events == ["daemon"]


def test_main_terminates_child_even_on_ui_failure(monkeypatch):
    _patch_environment(
        monkeypatch, _environment(desktop="MATE", session_type="x11"), True
    )
    events = []
    monkeypatch.setattr(launcher, "_spawn_daemon", lambda: events.append("spawn") or None)
    monkeypatch.setattr(launcher, "_terminate", lambda handle: events.append("terminate"))
    monkeypatch.setattr(launcher, "_run_cli", lambda command: events.append(command) or 1)

    assert launcher.main([]) == 1
    assert events == ["spawn", "ui", "terminate"]


def test_wrapper_is_executable_and_help_works():
    import os
    import subprocess
    import sys
    from pathlib import Path

    repo_root = Path(__file__).resolve().parents[2]
    wrapper = repo_root / "bin" / "deskawake-launch"

    assert wrapper.is_file()
    assert os.access(wrapper, os.X_OK)

    result = subprocess.run(
        [sys.executable, str(wrapper), "--help"],
        cwd=repo_root,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "deskawake-launch" in result.stdout
    assert "--daemon-only" in result.stdout
