from __future__ import annotations

import dbus
import pytest

import core.notify as notify

PORTAL_NAME = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"


def test_notify_calls_portal_with_title_and_body(fake_bus, monkeypatch, tmp_path):
    bus = fake_bus(
        owners={PORTAL_NAME},
        methods={(PORTAL_NAME, PORTAL_PATH, "AddNotification"): None},
    )
    monkeypatch.setattr(notify.dbus, "SessionBus", lambda: bus)

    result = notify.notify_once(
        "plasmoid-hint", "Title", "Body", state_dir=tmp_path
    )

    assert result is True
    calls = [
        call
        for call in bus.calls
        if call[0] == PORTAL_NAME and call[2] == "AddNotification"
    ]
    assert len(calls) == 1
    notification_id, payload = calls[0][3]
    assert notification_id == "plasmoid-hint"
    assert payload["title"] == "Title"
    assert payload["body"] == "Body"


def test_notify_writes_flag_only_on_success(fake_bus, monkeypatch, tmp_path):
    bus = fake_bus(
        owners={PORTAL_NAME},
        methods={(PORTAL_NAME, PORTAL_PATH, "AddNotification"): None},
    )
    monkeypatch.setattr(notify.dbus, "SessionBus", lambda: bus)

    notify.notify_once("plasmoid-hint", "Title", "Body", state_dir=tmp_path)

    flag = tmp_path / "plasmoid-hint.notified"
    assert flag.is_file()


def test_notify_skips_when_flag_exists(fake_bus, monkeypatch, tmp_path):
    (tmp_path / "plasmoid-hint.notified").write_text("", encoding="utf-8")
    bus = fake_bus(
        owners={PORTAL_NAME},
        methods={(PORTAL_NAME, PORTAL_PATH, "AddNotification"): None},
    )
    monkeypatch.setattr(notify.dbus, "SessionBus", lambda: bus)

    result = notify.notify_once(
        "plasmoid-hint", "Title", "Body", state_dir=tmp_path
    )

    assert result is False
    assert bus.calls == []


def test_notify_portal_failure_does_not_raise_or_write_flag(
    fake_bus, monkeypatch, tmp_path
):
    bus = fake_bus(
        owners={PORTAL_NAME},
        methods={
            (PORTAL_NAME, PORTAL_PATH, "AddNotification"): dbus.DBusException(
                "portal indisponível"
            )
        },
    )
    monkeypatch.setattr(notify.dbus, "SessionBus", lambda: bus)

    result = notify.notify_once(
        "plasmoid-hint", "Title", "Body", state_dir=tmp_path
    )

    assert result is False
    assert not (tmp_path / "plasmoid-hint.notified").exists()


def test_notify_bus_failure_does_not_raise(monkeypatch, tmp_path):
    def failing_bus():
        raise dbus.DBusException("sem barramento")

    monkeypatch.setattr(notify.dbus, "SessionBus", failing_bus)

    assert (
        notify.notify_once("plasmoid-hint", "Title", "Body", state_dir=tmp_path)
        is False
    )
    assert not (tmp_path / "plasmoid-hint.notified").exists()


def test_notify_default_state_dir_uses_xdg_state_home(
    fake_bus, monkeypatch, tmp_path
):
    bus = fake_bus(
        owners={PORTAL_NAME},
        methods={(PORTAL_NAME, PORTAL_PATH, "AddNotification"): None},
    )
    monkeypatch.setattr(notify.dbus, "SessionBus", lambda: bus)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))

    notify.notify_once("plasmoid-hint", "Title", "Body")

    assert (tmp_path / "deskawake" / "plasmoid-hint.notified").is_file()
