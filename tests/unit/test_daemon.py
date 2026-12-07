from __future__ import annotations

import logging
from pathlib import Path
from types import SimpleNamespace

import dbus

import core.daemon
from core.identity import DBUS_NAME
from core.inhibitors import NullInhibit


def test_systemd_health_check_ignores_flatpak_null_inhibitor(caplog):
    machine = SimpleNamespace(public_state="on")

    with caplog.at_level(logging.WARNING, logger="deskawake.daemon"):
        result = core.daemon._ensure_systemd_inhibit(NullInhibit(), machine)

    assert result == core.daemon.GLib.SOURCE_CONTINUE
    assert caplog.text == ""


class _FakeLoop:
    def __init__(self, events):
        self.events = events
        self.ran = False

    def run(self):
        self.ran = True
        self.events.append("run")

    def quit(self):
        self.events.append("quit")


class _FakeScreen:
    def watch_names(self):
        return ()

    def set_lost_callback(self, callback):
        return None


def _environment():
    from core.environment import Environment

    return Environment(
        desktop="MATE",
        session_type="x11",
        wayland_display=None,
        backends={},
        tools={},
    )


def _install_stubs(
    monkeypatch,
    bus,
    events,
    *,
    request_reply=dbus.bus.REQUEST_NAME_REPLY_PRIMARY_OWNER,
):
    loop = _FakeLoop(events)
    monkeypatch.setattr(
        core.daemon,
        "_setup_logging",
        lambda path: events.append(("logging", Path(path))),
    )
    monkeypatch.setattr(core.daemon, "_Service", lambda *args: SimpleNamespace())
    monkeypatch.setattr(
        core.daemon, "_install_signal_handlers", lambda handler: None
    )
    monkeypatch.setattr(
        core.daemon, "SystemdInhibit", lambda **kwargs: NullInhibit()
    )
    monkeypatch.setattr(
        core.daemon, "ScreenSaverInhibit", lambda *args, **kwargs: _FakeScreen()
    )
    monkeypatch.setattr(
        core.daemon, "detect_environment", lambda **kwargs: _environment()
    )
    monkeypatch.setattr(core.daemon, "is_flatpak", lambda: False)
    monkeypatch.setattr(core.daemon.dbus, "SessionBus", lambda: bus)
    monkeypatch.setattr(
        core.daemon,
        "GLib",
        SimpleNamespace(
            MainLoop=lambda: loop,
            timeout_add=lambda *args, **kwargs: 0,
            idle_add=lambda callback: 0,
        ),
    )

    def request_name(name, flags=0):
        events.append(("request_name", str(name)))
        return request_reply

    bus.set_exit_on_disconnect = lambda value: None
    bus.request_name = request_name
    return loop


def test_main_calls_on_ready_after_logging_and_name(
    monkeypatch, fake_bus, tmp_path
):
    events = []
    bus = fake_bus()
    loop = _install_stubs(monkeypatch, bus, events)
    received = []

    def on_ready(connection):
        received.append(connection)
        events.append("on_ready")

    code = core.daemon.main(log_path=tmp_path / "daemon.log", on_ready=on_ready)

    assert code == 0
    assert received == [bus]
    assert events == [
        ("logging", tmp_path / "daemon.log"),
        ("request_name", DBUS_NAME),
        "on_ready",
        "run",
    ]
    assert loop.ran is True


def test_main_skips_on_ready_when_name_is_already_owned(
    monkeypatch, fake_bus, tmp_path
):
    events = []
    bus = fake_bus()
    loop = _install_stubs(
        monkeypatch,
        bus,
        events,
        request_reply=dbus.bus.REQUEST_NAME_REPLY_EXISTS,
    )
    received = []

    code = core.daemon.main(
        log_path=tmp_path / "daemon.log", on_ready=received.append
    )

    assert code == 0
    assert received == []
    assert "on_ready" not in events
    assert loop.ran is False


def test_main_isolates_on_ready_failure(monkeypatch, fake_bus, tmp_path, caplog):
    events = []
    bus = fake_bus()
    loop = _install_stubs(monkeypatch, bus, events)

    def on_ready(connection):
        raise RuntimeError("boom")

    with caplog.at_level(logging.WARNING, logger="deskawake.daemon"):
        code = core.daemon.main(
            log_path=tmp_path / "daemon.log", on_ready=on_ready
        )

    assert code == 0
    assert loop.ran is True
    assert "onboarding callback failed: boom" in caplog.text


def test_main_without_on_ready_still_runs(monkeypatch, fake_bus, tmp_path):
    events = []
    bus = fake_bus()
    loop = _install_stubs(monkeypatch, bus, events)

    assert core.daemon.main(log_path=tmp_path / "daemon.log") == 0
    assert loop.ran is True
    assert events[-1] == "run"


def test_default_log_path_uses_app_state_dir(monkeypatch, tmp_path):
    monkeypatch.setattr(
        core.daemon, "app_state_dir", lambda: tmp_path / "state"
    )

    assert core.daemon._default_log_path() == tmp_path / "state" / "daemon.log"
