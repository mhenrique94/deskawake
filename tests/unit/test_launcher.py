from __future__ import annotations

import logging

import dbus
import pytest

import core.launcher as launcher
from core.environment import Environment
from core.identity import DBUS_NAME, INSTALL_URL, PLASMOID_ID
from core.launcher import LaunchPlan, plan
from core.onboarding import (
    ACTION_NONE,
    ACTION_NOTIFY_GALLERY,
    ACTION_NOTIFY_INSTALL_APPLET,
    NOTIFY_KEY_APPLET,
    NOTIFY_KEY_GALLERY,
)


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
    assert result.onboarding.action == ACTION_NONE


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
        applet_present=True,
    )

    assert result == LaunchPlan(mode="daemon")
    assert result.onboarding.action == ACTION_NONE


def test_kde_native_x11_no_notification():
    result = plan(
        _environment(desktop="KDE", session_type="x11"),
        flatpak=False,
        applet_present=True,
    )

    assert result.mode == "daemon"
    assert result.onboarding.action == ACTION_NONE


@pytest.mark.parametrize(
    ("desktop", "session_type", "wayland_display"),
    [
        ("KDE", "wayland", "wayland-0"),
        ("plasma", "x11", None),
    ],
)
def test_kde_flatpak_notifies_install_applet(
    desktop, session_type, wayland_display
):
    result = plan(
        _environment(
            desktop=desktop,
            session_type=session_type,
            wayland_display=wayland_display,
        ),
        flatpak=True,
    )

    assert result.mode == "daemon"
    assert result.onboarding.action == ACTION_NOTIFY_INSTALL_APPLET
    assert result.onboarding.notification is not None
    assert result.onboarding.notification.key == NOTIFY_KEY_APPLET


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
    assert result.onboarding.action == ACTION_NONE


@pytest.mark.parametrize("applet_present", [False, None])
def test_kde_native_without_applet_notifies_gallery(applet_present):
    result = plan(
        _environment(desktop="KDE", session_type="x11"),
        flatpak=False,
        applet_present=applet_present,
    )

    assert result.mode == "daemon"
    assert result.onboarding.action == ACTION_NOTIFY_GALLERY
    assert result.onboarding.notification is not None
    assert result.onboarding.notification.key == NOTIFY_KEY_GALLERY


def test_kde_native_with_applet_present_skips_gallery():
    result = plan(
        _environment(desktop="KDE", session_type="x11"),
        flatpak=False,
        applet_present=True,
    )

    assert result.onboarding.action == ACTION_NONE


def test_kde_native_with_seen_gallery_flag_skips_notification():
    result = plan(
        _environment(desktop="KDE", session_type="x11"),
        flatpak=False,
        applet_present=False,
        seen_notifications={NOTIFY_KEY_GALLERY},
    )

    assert result.onboarding.action == ACTION_NONE


def test_kde_flatpak_with_seen_flag_skips_notification():
    result = plan(
        _environment(desktop="KDE", session_type="wayland"),
        flatpak=True,
        seen_notifications={NOTIFY_KEY_APPLET},
    )

    assert result.onboarding.action == ACTION_NONE


@pytest.mark.parametrize("flatpak", [True, False])
def test_kde_with_daemon_present_skips_onboarding(flatpak):
    result = plan(
        _environment(desktop="KDE", session_type="x11"),
        flatpak=flatpak,
        daemon_present=True,
        applet_present=False,
    )

    assert result.mode == "daemon"
    assert result.onboarding.action == ACTION_NONE


@pytest.mark.parametrize("desktop", ["MATE", "GNOME", "XFCE"])
@pytest.mark.parametrize("flatpak", [True, False])
def test_non_kde_desktops_never_notify(desktop, flatpak):
    result = plan(
        _environment(desktop=desktop, session_type="x11"),
        flatpak=flatpak,
        applet_present=False,
    )

    assert result.onboarding.action == ACTION_NONE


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


def _patch_environment(monkeypatch, environment, flatpak):
    monkeypatch.setattr(launcher, "detect_environment", lambda: environment)
    monkeypatch.setattr(launcher, "is_flatpak", lambda: flatpak)


def _patch_onboarding(
    monkeypatch, *, daemon_present=False, applet_present=None, seen=()
):
    probes = []

    def is_daemon_present(*args, **kwargs):
        probes.append("daemon")
        return daemon_present

    def is_plasmoid_present(*args, **kwargs):
        probes.append("applet")
        return applet_present

    def load_seen_notifications(*args, **kwargs):
        probes.append("seen")
        return frozenset(seen)

    monkeypatch.setattr(launcher, "is_daemon_present", is_daemon_present)
    monkeypatch.setattr(launcher, "is_plasmoid_present", is_plasmoid_present)
    monkeypatch.setattr(
        launcher, "load_seen_notifications", load_seen_notifications
    )
    return probes


def _patch_run_daemon(monkeypatch):
    runs = []

    def run(on_ready=None):
        runs.append(on_ready)
        return 0

    monkeypatch.setattr(launcher, "_run_daemon", run)
    return runs


def _patch_send_notification(monkeypatch):
    sent = []

    def send_notification(notification_id, title, body, **kwargs):
        sent.append((notification_id, title, body, kwargs))
        return True

    monkeypatch.setattr(launcher, "send_notification", send_notification)
    return sent


def _patch_notify(monkeypatch):
    notifications = []

    def notify_once(*args, **kwargs):
        notifications.append((args, kwargs))
        return True

    monkeypatch.setattr(launcher, "notify_once", notify_once)
    return notifications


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


def test_main_kde_flatpak_prepares_install_notification(monkeypatch):
    _patch_environment(
        monkeypatch, _environment(desktop="KDE", session_type="wayland"), True
    )
    probes = _patch_onboarding(monkeypatch, applet_present=False)
    runs = _patch_run_daemon(monkeypatch)
    notifications = _patch_notify(monkeypatch)

    assert launcher.main([]) == 0
    assert probes == ["daemon", "seen"]
    assert len(runs) == 1
    assert callable(runs[0])

    runs[0]("bus")
    key, _title, _body = notifications[0][0]
    kwargs = notifications[0][1]
    assert key == NOTIFY_KEY_APPLET
    assert kwargs["default_action"] == "open-instructions"
    assert [button.action for button in kwargs["buttons"]] == [
        "open-instructions",
        "not-now",
    ]
    assert kwargs["bus"] == "bus"
    assert kwargs["allow_fdo_fallback"] is False


def test_main_kde_flatpak_with_seen_flag_skips_notification(monkeypatch):
    _patch_environment(
        monkeypatch, _environment(desktop="KDE", session_type="wayland"), True
    )
    _patch_onboarding(monkeypatch, seen={NOTIFY_KEY_APPLET})
    runs = _patch_run_daemon(monkeypatch)
    notifications = _patch_notify(monkeypatch)

    assert launcher.main([]) == 0
    assert runs == [None]
    assert notifications == []


def test_main_kde_native_applet_missing_prepares_gallery_notification(monkeypatch):
    _patch_environment(
        monkeypatch, _environment(desktop="KDE", session_type="x11"), False
    )
    probes = _patch_onboarding(monkeypatch, applet_present=False)
    runs = _patch_run_daemon(monkeypatch)
    notifications = _patch_notify(monkeypatch)

    assert launcher.main([]) == 0
    assert probes == ["daemon", "seen", "applet"]
    assert callable(runs[0])

    runs[0]("bus")
    key, _title, _body = notifications[0][0]
    kwargs = notifications[0][1]
    assert key == NOTIFY_KEY_GALLERY
    assert kwargs["default_action"] == "open-gallery"
    assert [button.action for button in kwargs["buttons"]] == [
        "open-gallery",
        "not-now",
    ]
    assert kwargs["allow_fdo_fallback"] is True


def test_main_kde_native_applet_present_skips_notification(monkeypatch):
    _patch_environment(
        monkeypatch, _environment(desktop="KDE", session_type="x11"), False
    )
    probes = _patch_onboarding(monkeypatch, applet_present=True)
    runs = _patch_run_daemon(monkeypatch)
    notifications = _patch_notify(monkeypatch)

    assert launcher.main([]) == 0
    assert probes == ["daemon", "seen", "applet"]
    assert runs == [None]
    assert notifications == []


def test_main_kde_daemon_present_skips_probes_and_notification(monkeypatch):
    _patch_environment(
        monkeypatch, _environment(desktop="KDE", session_type="x11"), False
    )
    probes = _patch_onboarding(
        monkeypatch, daemon_present=True, applet_present=False
    )
    runs = _patch_run_daemon(monkeypatch)
    notifications = _patch_notify(monkeypatch)

    assert launcher.main([]) == 0
    assert probes == ["daemon", "seen"]
    assert runs == [None]
    assert notifications == []


def test_main_mate_skips_onboarding_probes(monkeypatch):
    _patch_environment(
        monkeypatch, _environment(desktop="MATE", session_type="x11"), False
    )
    probes = _patch_onboarding(monkeypatch, applet_present=False)
    monkeypatch.setattr(launcher, "_run_cli", lambda command: 0)

    assert launcher.main([]) == 0
    assert probes == []


def test_main_gallery_notification_action_opens_gallery(monkeypatch):
    _patch_environment(
        monkeypatch, _environment(desktop="KDE", session_type="x11"), False
    )
    _patch_onboarding(monkeypatch, applet_present=False)
    runs = _patch_run_daemon(monkeypatch)
    notifications = _patch_notify(monkeypatch)
    opened = []
    removed = []
    monkeypatch.setattr(
        launcher,
        "open_widget_gallery",
        lambda bus=None: opened.append(bus) or True,
    )
    monkeypatch.setattr(
        launcher,
        "remove_notification",
        lambda key, bus=None: removed.append((key, bus)) or True,
    )

    assert launcher.main([]) == 0
    runs[0]("bus")
    notifications[0][1]["on_action"]("open-gallery")

    assert opened == ["bus"]
    assert removed == [(NOTIFY_KEY_GALLERY, "bus")]


def test_main_daemon_only_skips_onboarding_probes(monkeypatch):
    _patch_environment(
        monkeypatch, _environment(desktop="KDE", session_type="wayland"), True
    )
    probes = _patch_onboarding(monkeypatch, applet_present=False)
    runs = _patch_run_daemon(monkeypatch)
    notifications = _patch_notify(monkeypatch)

    assert launcher.main(["--daemon-only"]) == 0
    assert probes == []
    assert runs == [None]
    assert notifications == []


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


# --- helpers D-Bus do onboarding ---------------------------------------------


def test_is_daemon_present_detects_the_owner(fake_bus):
    bus = fake_bus(owners={DBUS_NAME})

    assert launcher.is_daemon_present(bus) is True


def test_is_daemon_present_without_owner(fake_bus):
    bus = fake_bus()

    assert launcher.is_daemon_present(bus) is False


def test_is_daemon_present_survives_bus_failure(fake_bus, caplog):
    bus = fake_bus(fail_owners={DBUS_NAME})

    with caplog.at_level(logging.WARNING, logger="core.launcher"):
        assert launcher.is_daemon_present(bus) is False

    assert "failed to check the daemon" in caplog.text


def _plasma_bus(fake_bus, reply):
    return fake_bus(
        owners={launcher.PLASMASHELL_NAME},
        methods={
            (
                launcher.PLASMASHELL_NAME,
                launcher.PLASMASHELL_PATH,
                "evaluateScript",
            ): reply
        },
    )


def test_plasmoid_script_uses_identity_id():
    assert PLASMOID_ID in launcher.PLASMOID_SCRIPT


@pytest.mark.parametrize(
    ("reply", "expected"),
    [("1", True), ("1\n", True), ("0", False), ("0\n", False)],
)
def test_is_plasmoid_present_parses_script_output(fake_bus, reply, expected):
    bus = _plasma_bus(fake_bus, reply)

    assert launcher.is_plasmoid_present(bus) is expected

    calls = [call for call in bus.calls if call[2] == "evaluateScript"]
    assert len(calls) == 1
    assert calls[0][3] == (launcher.PLASMOID_SCRIPT,)


def test_is_plasmoid_present_reports_unknown_on_dbus_error(fake_bus, caplog):
    bus = _plasma_bus(fake_bus, dbus.DBusException("sem plasmashell"))

    with caplog.at_level(logging.WARNING, logger="core.launcher"):
        assert launcher.is_plasmoid_present(bus) is None

    assert "plasmashell" in caplog.text


def test_is_plasmoid_present_reports_unknown_on_timeout(fake_bus, caplog):
    bus = _plasma_bus(
        fake_bus,
        dbus.DBusException(
            "timed out", name="org.freedesktop.DBus.Error.NoReply"
        ),
    )

    with caplog.at_level(logging.WARNING, logger="core.launcher"):
        assert launcher.is_plasmoid_present(bus) is None

    assert "plasmashell" in caplog.text


def test_is_plasmoid_present_reports_unknown_on_unexpected_output(
    fake_bus, caplog
):
    bus = _plasma_bus(fake_bus, "talvez")

    with caplog.at_level(logging.WARNING, logger="core.launcher"):
        assert launcher.is_plasmoid_present(bus) is None

    assert "plasmashell" in caplog.text


def test_is_plasmoid_present_reports_unknown_without_service(fake_bus):
    bus = fake_bus()

    assert launcher.is_plasmoid_present(bus) is None


def test_open_widget_gallery_calls_plasmashell(fake_bus):
    bus = fake_bus(
        owners={launcher.PLASMASHELL_NAME},
        methods={
            (
                launcher.PLASMASHELL_NAME,
                launcher.PLASMASHELL_PATH,
                "toggleWidgetExplorer",
            ): None
        },
    )

    assert launcher.open_widget_gallery(bus) is True
    assert [call[2] for call in bus.calls] == ["toggleWidgetExplorer"]


def test_open_widget_gallery_failure_returns_false(fake_bus, caplog):
    bus = fake_bus(
        owners={launcher.PLASMASHELL_NAME},
        methods={
            (
                launcher.PLASMASHELL_NAME,
                launcher.PLASMASHELL_PATH,
                "toggleWidgetExplorer",
            ): dbus.DBusException("sem plasmashell")
        },
    )

    with caplog.at_level(logging.WARNING, logger="core.launcher"):
        assert launcher.open_widget_gallery(bus) is False

    assert "widget gallery" in caplog.text


def test_execute_open_gallery_success(monkeypatch):
    events = []
    monkeypatch.setattr(
        launcher,
        "open_widget_gallery",
        lambda bus=None: events.append(("gallery", bus)) or True,
    )
    monkeypatch.setattr(
        launcher,
        "remove_notification",
        lambda key, bus=None: events.append(("remove", key, bus)) or True,
    )
    monkeypatch.setattr(
        launcher,
        "send_notification",
        lambda *args, **kwargs: events.append("fallback"),
    )

    launcher._execute_onboarding_action(
        "open-gallery", NOTIFY_KEY_GALLERY, bus="bus"
    )

    assert events == [
        ("gallery", "bus"),
        ("remove", NOTIFY_KEY_GALLERY, "bus"),
    ]


def test_execute_open_gallery_failure_sends_manual_hint(monkeypatch):
    events = []
    monkeypatch.setattr(launcher, "open_widget_gallery", lambda bus=None: False)
    monkeypatch.setattr(
        launcher,
        "remove_notification",
        lambda key, bus=None: events.append(("remove", key, bus)) or True,
    )
    sent = _patch_send_notification(monkeypatch)

    launcher._execute_onboarding_action(
        "open-gallery", NOTIFY_KEY_GALLERY, bus="bus"
    )

    assert events == [("remove", NOTIFY_KEY_GALLERY, "bus")]
    assert len(sent) == 1
    notification_id, title, body, kwargs = sent[0]
    assert notification_id == launcher.FALLBACK_GALLERY_ID
    assert title == launcher.FALLBACK_GALLERY_TITLE
    assert body == launcher.FALLBACK_GALLERY_BODY
    assert kwargs == {"bus": "bus"}


def test_execute_open_instructions_uses_install_url(monkeypatch):
    events = []
    monkeypatch.setattr(
        launcher,
        "open_uri",
        lambda uri, **kwargs: events.append((uri, kwargs)) or True,
    )
    monkeypatch.setattr(
        launcher,
        "remove_notification",
        lambda key, bus=None: events.append(("remove", key)) or True,
    )

    launcher._execute_onboarding_action(
        "open-instructions", NOTIFY_KEY_APPLET, bus="bus", flatpak=True
    )

    assert events == [
        (INSTALL_URL, {"bus": "bus", "allow_desktop_fallback": False}),
        ("remove", NOTIFY_KEY_APPLET),
    ]


def test_execute_open_instructions_failure_sends_url(monkeypatch):
    events = []
    monkeypatch.setattr(launcher, "open_uri", lambda uri, **kwargs: False)
    monkeypatch.setattr(
        launcher, "remove_notification", lambda *args, **kwargs: events.append("remove")
    )
    sent = _patch_send_notification(monkeypatch)

    launcher._execute_onboarding_action(
        "open-instructions", NOTIFY_KEY_APPLET, bus="bus", flatpak=True
    )

    assert events == ["remove"]
    assert len(sent) == 1
    notification_id, title, body, kwargs = sent[0]
    assert notification_id == launcher.FALLBACK_URI_ID
    assert title == launcher.FALLBACK_URI_TITLE
    assert INSTALL_URL in body
    assert kwargs == {"bus": "bus"}


def test_execute_dismiss_removes_notification(monkeypatch):
    events = []
    monkeypatch.setattr(
        launcher,
        "remove_notification",
        lambda key, bus=None: events.append((key, bus)) or True,
    )

    launcher._execute_onboarding_action(
        "not-now", NOTIFY_KEY_GALLERY, bus="bus"
    )

    assert events == [(NOTIFY_KEY_GALLERY, "bus")]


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
