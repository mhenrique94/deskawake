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


# --- envio com botões, remoção e fallbacks -----------------------------------

FDO_NAME = "org.freedesktop.Notifications"
FDO_PATH = "/org/freedesktop/Notifications"


def _add_notification_calls(bus):
    return [
        call
        for call in bus.calls
        if call[0] == PORTAL_NAME and call[2] == "AddNotification"
    ]


def test_send_notification_without_buttons_keeps_minimal_payload(
    fake_bus, monkeypatch
):
    bus = fake_bus(
        owners={PORTAL_NAME},
        methods={(PORTAL_NAME, PORTAL_PATH, "AddNotification"): None},
    )
    monkeypatch.setattr(notify.dbus, "SessionBus", lambda: bus)

    assert notify.send_notification("plasmoid-hint", "Title", "Body") is True

    calls = _add_notification_calls(bus)
    assert len(calls) == 1
    notification_id, payload = calls[0][3]
    assert notification_id == "plasmoid-hint"
    assert set(payload.keys()) == {"title", "body"}
    assert payload["title"] == "Title"
    assert payload["body"] == "Body"


def test_send_notification_with_buttons_uses_portal_payload(
    fake_bus, monkeypatch
):
    bus = fake_bus(
        owners={PORTAL_NAME},
        methods={(PORTAL_NAME, PORTAL_PATH, "AddNotification"): None},
    )
    monkeypatch.setattr(notify.dbus, "SessionBus", lambda: bus)
    buttons = [
        notify.NotificationButton("Open gallery", "open-gallery"),
        notify.NotificationButton("Not now", "not-now"),
    ]

    assert (
        notify.send_notification(
            "plasmoid-gallery",
            "Title",
            "Body",
            buttons=buttons,
            default_action="open-gallery",
        )
        is True
    )

    _id, payload = _add_notification_calls(bus)[0][3]
    assert payload["default-action"] == "open-gallery"
    assert payload["buttons"].signature == dbus.Signature("a{sv}")
    assert [(button["label"], button["action"]) for button in payload["buttons"]] == [
        ("Open gallery", "open-gallery"),
        ("Not now", "not-now"),
    ]


def test_send_notification_registers_receiver_before_add(
    fake_bus, monkeypatch
):
    events = []
    bus = fake_bus(owners={PORTAL_NAME})
    real_add_signal_receiver = bus.add_signal_receiver

    def recording_add_signal_receiver(handler, **kwargs):
        events.append("receiver")
        real_add_signal_receiver(handler, **kwargs)

    def add_notification(*args):
        events.append("notification")

    bus.add_signal_receiver = recording_add_signal_receiver
    bus.add_method((PORTAL_NAME, PORTAL_PATH, "AddNotification"), add_notification)
    monkeypatch.setattr(notify.dbus, "SessionBus", lambda: bus)
    received = []

    assert (
        notify.send_notification(
            "plasmoid-gallery",
            "Title",
            "Body",
            default_action="open-gallery",
            on_action=received.append,
        )
        is True
    )

    assert events == ["receiver", "notification"]
    handler, kwargs = bus.signal_receivers[0]
    assert kwargs["signal_name"] == "ActionInvoked"
    assert kwargs["dbus_interface"] == PORTAL_NAME.replace(".Desktop", ".Notification")
    handler("outro-id", "open-gallery", [])
    assert received == []
    handler("plasmoid-gallery", "open-gallery", [])
    assert received == ["open-gallery"]


def test_send_notification_without_callback_registers_no_receiver(
    fake_bus, monkeypatch
):
    bus = fake_bus(
        owners={PORTAL_NAME},
        methods={(PORTAL_NAME, PORTAL_PATH, "AddNotification"): None},
    )
    monkeypatch.setattr(notify.dbus, "SessionBus", lambda: bus)

    notify.send_notification("plasmoid-gallery", "Title", "Body")

    assert bus.signal_receivers == []


def test_send_notification_falls_back_to_simple_portal(
    fake_bus, fake_method, monkeypatch
):
    add_notification = fake_method(
        side_effect=[dbus.DBusException("botões indisponíveis"), None]
    )
    bus = fake_bus(
        owners={PORTAL_NAME},
        methods={(PORTAL_NAME, PORTAL_PATH, "AddNotification"): add_notification},
    )
    monkeypatch.setattr(notify.dbus, "SessionBus", lambda: bus)
    buttons = [notify.NotificationButton("Open gallery", "open-gallery")]

    result = notify.send_notification(
        "plasmoid-gallery", "Title", "Body", buttons=buttons
    )

    assert result is True
    assert len(add_notification.calls) == 2
    first_payload = add_notification.calls[0][0][1]
    second_payload = add_notification.calls[1][0][1]
    assert "buttons" in first_payload
    assert set(second_payload.keys()) == {"title", "body"}


def test_send_notification_falls_back_to_fdo(
    fake_bus, fake_method, monkeypatch
):
    bus = fake_bus(
        owners={PORTAL_NAME, FDO_NAME},
        methods={
            (PORTAL_NAME, PORTAL_PATH, "AddNotification"): dbus.DBusException(
                "sem botões"
            ),
            (FDO_NAME, FDO_PATH, "Notify"): dbus.UInt32(7),
        },
    )
    monkeypatch.setattr(notify.dbus, "SessionBus", lambda: bus)
    received = []
    buttons = [notify.NotificationButton("Open gallery", "open-gallery")]

    result = notify.send_notification(
        "plasmoid-gallery",
        "Title",
        "Body",
        buttons=buttons,
        on_action=received.append,
        allow_fdo_fallback=True,
    )

    assert result is True
    fdo_calls = [
        call
        for call in bus.calls
        if call[0] == FDO_NAME and call[2] == "Notify"
    ]
    assert len(fdo_calls) == 1
    _app_name, _replaces, _icon, summary, body, actions, _hints, _timeout = (
        fdo_calls[0][3]
    )
    assert summary == "Title"
    assert body == "Body"
    assert list(actions) == ["open-gallery", "Open gallery"]

    fdo_handler, kwargs = bus.signal_receivers[-1]
    assert kwargs["signal_name"] == "ActionInvoked"
    assert kwargs["dbus_interface"] == FDO_NAME
    fdo_handler(dbus.UInt32(8), "open-gallery")
    assert received == []
    fdo_handler(dbus.UInt32(7), "open-gallery")
    assert received == ["open-gallery"]


def test_remove_notification_closes_fdo_fallback(
    fake_bus, monkeypatch
):
    bus = fake_bus(
        owners={PORTAL_NAME, FDO_NAME},
        methods={
            (PORTAL_NAME, PORTAL_PATH, "AddNotification"): dbus.DBusException(
                "sem botões"
            ),
            (PORTAL_NAME, PORTAL_PATH, "RemoveNotification"): dbus.DBusException(
                "portal indisponível"
            ),
            (FDO_NAME, FDO_PATH, "Notify"): dbus.UInt32(7),
            (FDO_NAME, FDO_PATH, "CloseNotification"): None,
        },
    )
    monkeypatch.setattr(notify.dbus, "SessionBus", lambda: bus)
    buttons = [notify.NotificationButton("Open gallery", "open-gallery")]

    assert (
        notify.send_notification(
            "plasmoid-gallery",
            "Title",
            "Body",
            buttons=buttons,
            allow_fdo_fallback=True,
        )
        is True
    )
    assert notify.remove_notification("plasmoid-gallery") is True

    close_calls = [
        call
        for call in bus.calls
        if call[0] == FDO_NAME and call[2] == "CloseNotification"
    ]
    assert len(close_calls) == 1
    assert int(close_calls[0][3][0]) == 7


def test_fdo_fallback_replaces_previous_notification(
    fake_bus, fake_method, monkeypatch
):
    notify_method = fake_method(side_effect=[dbus.UInt32(7), dbus.UInt32(8)])
    bus = fake_bus(
        owners={PORTAL_NAME, FDO_NAME},
        methods={
            (PORTAL_NAME, PORTAL_PATH, "AddNotification"): dbus.DBusException(
                "sem botões"
            ),
            (FDO_NAME, FDO_PATH, "Notify"): notify_method,
        },
    )
    monkeypatch.setattr(notify.dbus, "SessionBus", lambda: bus)
    buttons = [notify.NotificationButton("Open gallery", "open-gallery")]

    for _ in range(2):
        assert (
            notify.send_notification(
                "plasmoid-gallery",
                "Title",
                "Body",
                buttons=buttons,
                allow_fdo_fallback=True,
            )
            is True
        )

    assert [int(call[0][1]) for call in notify_method.calls] == [0, 7]


def test_send_notification_skips_fdo_fallback_when_disabled(
    fake_bus, fake_method, monkeypatch
):
    bus = fake_bus(
        owners={PORTAL_NAME, FDO_NAME},
        methods={
            (PORTAL_NAME, PORTAL_PATH, "AddNotification"): fake_method(
                side_effect=[dbus.DBusException("sem botões"), None]
            ),
            (FDO_NAME, FDO_PATH, "Notify"): dbus.UInt32(7),
        },
    )
    monkeypatch.setattr(notify.dbus, "SessionBus", lambda: bus)

    result = notify.send_notification(
        "plasmoid-gallery",
        "Title",
        "Body",
        buttons=[notify.NotificationButton("Open gallery", "open-gallery")],
        allow_fdo_fallback=False,
    )

    assert result is True
    assert not [
        call for call in bus.calls if call[0] == FDO_NAME
    ]
    assert bus.name_has_owner_calls == []


def test_send_notification_skips_fdo_fallback_without_owner(
    fake_bus, fake_method, monkeypatch
):
    bus = fake_bus(
        owners={PORTAL_NAME},
        methods={
            (PORTAL_NAME, PORTAL_PATH, "AddNotification"): fake_method(
                side_effect=[dbus.DBusException("sem botões"), None]
            ),
        },
    )
    monkeypatch.setattr(notify.dbus, "SessionBus", lambda: bus)

    result = notify.send_notification(
        "plasmoid-gallery",
        "Title",
        "Body",
        buttons=[notify.NotificationButton("Open gallery", "open-gallery")],
        allow_fdo_fallback=True,
    )

    assert result is True
    assert not [call for call in bus.calls if call[0] == FDO_NAME]
    assert bus.name_has_owner_calls == [FDO_NAME]


def test_send_notification_total_failure_returns_false(
    fake_bus, monkeypatch
):
    bus = fake_bus(
        owners={PORTAL_NAME},
        methods={
            (PORTAL_NAME, PORTAL_PATH, "AddNotification"): dbus.DBusException(
                "portal indisponível"
            ),
        },
    )
    monkeypatch.setattr(notify.dbus, "SessionBus", lambda: bus)

    result = notify.send_notification(
        "plasmoid-gallery",
        "Title",
        "Body",
        buttons=[notify.NotificationButton("Open gallery", "open-gallery")],
    )

    assert result is False


def test_send_notification_bus_failure_returns_false(monkeypatch):
    def failing_bus():
        raise dbus.DBusException("sem barramento")

    monkeypatch.setattr(notify.dbus, "SessionBus", failing_bus)

    assert notify.send_notification("plasmoid-gallery", "Title", "Body") is False


def test_notify_once_forwards_buttons_and_marks_flag(monkeypatch, tmp_path):
    calls = []

    def fake_send(notification_id, title, body, **kwargs):
        calls.append((notification_id, title, body, kwargs))
        return True

    monkeypatch.setattr(notify, "send_notification", fake_send)
    buttons = [notify.NotificationButton("Open gallery", "open-gallery")]

    def callback(action):
        return None

    result = notify.notify_once(
        "plasmoid-gallery",
        "Title",
        "Body",
        buttons=buttons,
        default_action="open-gallery",
        on_action=callback,
        state_dir=tmp_path,
        allow_fdo_fallback=True,
    )

    assert result is True
    assert calls == [
        (
            "plasmoid-gallery",
            "Title",
            "Body",
            {
                "buttons": buttons,
                "default_action": "open-gallery",
                "on_action": callback,
                "bus": None,
                "allow_fdo_fallback": True,
            },
        )
    ]
    assert (tmp_path / "plasmoid-gallery.notified").is_file()


def test_notify_once_failure_does_not_write_flag(monkeypatch, tmp_path):
    monkeypatch.setattr(notify, "send_notification", lambda *args, **kwargs: False)

    result = notify.notify_once(
        "plasmoid-gallery", "Title", "Body", state_dir=tmp_path
    )

    assert result is False
    assert not (tmp_path / "plasmoid-gallery.notified").exists()


def test_remove_notification_calls_portal(fake_bus, monkeypatch):
    bus = fake_bus(
        owners={PORTAL_NAME},
        methods={(PORTAL_NAME, PORTAL_PATH, "RemoveNotification"): None},
    )
    monkeypatch.setattr(notify.dbus, "SessionBus", lambda: bus)

    assert notify.remove_notification("plasmoid-gallery") is True

    calls = [
        call
        for call in bus.calls
        if call[0] == PORTAL_NAME and call[2] == "RemoveNotification"
    ]
    assert calls[0][3] == ("plasmoid-gallery",)


def test_remove_notification_failure_returns_false(fake_bus, monkeypatch):
    bus = fake_bus(
        owners={PORTAL_NAME},
        methods={
            (PORTAL_NAME, PORTAL_PATH, "RemoveNotification"): dbus.DBusException(
                "portal indisponível"
            )
        },
    )
    monkeypatch.setattr(notify.dbus, "SessionBus", lambda: bus)

    assert notify.remove_notification("plasmoid-gallery") is False


def test_remove_notification_bus_failure_returns_false(monkeypatch):
    def failing_bus():
        raise dbus.DBusException("sem barramento")

    monkeypatch.setattr(notify.dbus, "SessionBus", failing_bus)

    assert notify.remove_notification("plasmoid-gallery") is False


# --- abertura de URI ----------------------------------------------------------


def test_open_uri_uses_portal(fake_bus, monkeypatch):
    bus = fake_bus(
        owners={PORTAL_NAME},
        methods={(PORTAL_NAME, PORTAL_PATH, "OpenURI"): dbus.ObjectPath("/ok")},
    )
    monkeypatch.setattr(notify.dbus, "SessionBus", lambda: bus)
    calls = []
    monkeypatch.setattr(
        notify,
        "Gio",
        type(
            "Gio",
            (),
            {
                "AppInfo": type(
                    "AppInfo",
                    (),
                    {"launch_default_for_uri": staticmethod(lambda *a: calls.append(a))},
                )
            },
        )(),
    )

    result = notify.open_uri("https://manivasoftware.com.br/deskawake")

    assert result is True
    assert calls == []
    portal_calls = [
        call
        for call in bus.calls
        if call[0] == PORTAL_NAME and call[2] == "OpenURI"
    ]
    assert len(portal_calls) == 1
    parent_window, uri, options = portal_calls[0][3]
    assert parent_window == ""
    assert uri == "https://manivasoftware.com.br/deskawake"
    assert options.signature == dbus.Signature("sv")
    assert dict(options) == {}


def test_open_uri_falls_back_to_desktop(fake_bus, monkeypatch):
    bus = fake_bus(
        owners={PORTAL_NAME},
        methods={
            (PORTAL_NAME, PORTAL_PATH, "OpenURI"): dbus.DBusException("sem portal")
        },
    )
    monkeypatch.setattr(notify.dbus, "SessionBus", lambda: bus)
    calls = []
    monkeypatch.setattr(
        notify,
        "Gio",
        type(
            "Gio",
            (),
            {
                "AppInfo": type(
                    "AppInfo",
                    (),
                    {
                        "launch_default_for_uri": staticmethod(
                            lambda uri, context: calls.append((uri, context)) or True
                        )
                    },
                )
            },
        )(),
    )

    result = notify.open_uri("https://manivasoftware.com.br/deskawake")

    assert result is True
    assert calls == [("https://manivasoftware.com.br/deskawake", None)]


def test_open_uri_skips_desktop_fallback_when_disabled(fake_bus, monkeypatch):
    bus = fake_bus(
        owners={PORTAL_NAME},
        methods={
            (PORTAL_NAME, PORTAL_PATH, "OpenURI"): dbus.DBusException("sem portal")
        },
    )
    monkeypatch.setattr(notify.dbus, "SessionBus", lambda: bus)
    calls = []
    monkeypatch.setattr(
        notify,
        "Gio",
        type(
            "Gio",
            (),
            {
                "AppInfo": type(
                    "AppInfo",
                    (),
                    {"launch_default_for_uri": staticmethod(lambda *a: calls.append(a))},
                )
            },
        )(),
    )

    result = notify.open_uri(
        "https://manivasoftware.com.br/deskawake", allow_desktop_fallback=False
    )

    assert result is False
    assert calls == []


def test_open_uri_total_failure_returns_false(fake_bus, monkeypatch):
    bus = fake_bus(
        owners={PORTAL_NAME},
        methods={
            (PORTAL_NAME, PORTAL_PATH, "OpenURI"): dbus.DBusException("sem portal")
        },
    )
    monkeypatch.setattr(notify.dbus, "SessionBus", lambda: bus)

    def failing_launch(*args):
        raise RuntimeError("sem navegador")

    monkeypatch.setattr(
        notify,
        "Gio",
        type(
            "Gio",
            (),
            {
                "AppInfo": type(
                    "AppInfo",
                    (),
                    {"launch_default_for_uri": staticmethod(failing_launch)},
                )
            },
        )(),
    )

    assert notify.open_uri("https://manivasoftware.com.br/deskawake") is False


def test_open_uri_bus_failure_returns_false(monkeypatch):
    def failing_bus():
        raise dbus.DBusException("sem barramento")

    monkeypatch.setattr(notify.dbus, "SessionBus", failing_bus)
    monkeypatch.setattr(
        notify,
        "Gio",
        type(
            "Gio",
            (),
            {
                "AppInfo": type(
                    "AppInfo",
                    (),
                    {
                        "launch_default_for_uri": staticmethod(
                            lambda uri, context: False
                        )
                    },
                )
            },
        )(),
    )

    assert notify.open_uri("https://manivasoftware.com.br/deskawake") is False
