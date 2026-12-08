"""Notificações com ações e abertura de URI via portais XDG."""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import dbus

try:
    from gi.repository import Gio
except (ImportError, ValueError):  # pragma: no cover - ambiente sem PyGObject
    Gio = None

from core.onboarding import notification_flag_path

logger = logging.getLogger(__name__)

PORTAL_NAME = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"
NOTIFICATION_IFACE = "org.freedesktop.portal.Notification"
OPEN_URI_IFACE = "org.freedesktop.portal.OpenURI"

DESKTOP_NOTIFICATIONS_NAME = "org.freedesktop.Notifications"
DESKTOP_NOTIFICATIONS_PATH = "/org/freedesktop/Notifications"
DESKTOP_NOTIFICATIONS_IFACE = "org.freedesktop.Notifications"

APP_NAME = "DeskAwake"

# IDs numéricos do servidor fdo por (conexão, chave) para poder fechar depois.
_desktop_notification_ids: dict[tuple[object, str], int] = {}

_DBUS_ERRORS = (dbus.DBusException, OSError, KeyError)


@dataclass(frozen=True)
class NotificationButton:
    label: str
    action: str


def _session_bus(bus: "dbus.Connection | None") -> "dbus.Connection":
    return dbus.SessionBus() if bus is None else bus


def _portal_interface(connection, interface_name: str):
    return dbus.Interface(
        connection.get_object(PORTAL_NAME, PORTAL_PATH), interface_name
    )


def _desktop_interface(connection):
    return dbus.Interface(
        connection.get_object(
            DESKTOP_NOTIFICATIONS_NAME, DESKTOP_NOTIFICATIONS_PATH
        ),
        DESKTOP_NOTIFICATIONS_IFACE,
    )


def _listen_portal_actions(
    connection, notification_id: str, on_action: Callable[[str], None]
) -> None:
    def handler(signalled_id, action, *_args):
        if str(signalled_id) != notification_id:
            return
        on_action(str(action))

    connection.add_signal_receiver(
        handler,
        signal_name="ActionInvoked",
        dbus_interface=NOTIFICATION_IFACE,
    )


def _portal_payload(
    title: str,
    body: str,
    buttons: Sequence[NotificationButton],
    default_action: str,
) -> "dbus.Dictionary":
    payload = dbus.Dictionary({"title": title, "body": body}, signature="sv")
    if buttons:
        payload["buttons"] = dbus.Array(
            [
                dbus.Dictionary(
                    {"label": button.label, "action": button.action},
                    signature="sv",
                )
                for button in buttons
            ],
            signature="a{sv}",
        )
        if default_action:
            payload["default-action"] = default_action
    return payload


def _try_desktop_notification(
    connection,
    notification_key: str,
    title: str,
    body: str,
    buttons: Sequence[NotificationButton],
    on_action: Callable[[str], None] | None,
) -> bool:
    try:
        if not connection.name_has_owner(DESKTOP_NOTIFICATIONS_NAME):
            return False
    except Exception as exc:
        logger.warning("failed to check the notification service: %s", exc)
        return False

    actions = []
    for button in buttons:
        actions.extend([button.action, button.label])

    notification_id = -1
    if on_action is not None:

        def handler(invoked_id, action_key, *_args):
            if int(invoked_id) != notification_id:
                return
            on_action(str(action_key))

        connection.add_signal_receiver(
            handler,
            signal_name="ActionInvoked",
            dbus_interface=DESKTOP_NOTIFICATIONS_IFACE,
        )

    previous = _desktop_notification_ids.get(
        (connection, notification_key), 0
    )
    try:
        result = _desktop_interface(connection).Notify(
            APP_NAME,
            dbus.UInt32(previous),
            "",
            title,
            body,
            dbus.Array(actions, signature="s"),
            dbus.Dictionary({}, signature="sv"),
            dbus.Int32(-1),
        )
    except _DBUS_ERRORS as exc:
        logger.warning("failed to send the desktop notification: %s", exc)
        return False

    notification_id = int(result)
    _desktop_notification_ids[(connection, notification_key)] = (
        notification_id
    )
    return True


def send_notification(
    notification_id: str,
    title: str,
    body: str,
    *,
    buttons: Sequence[NotificationButton] = (),
    default_action: str = "",
    on_action: Callable[[str], None] | None = None,
    bus: "dbus.Connection | None" = None,
    allow_fdo_fallback: bool = False,
) -> bool:
    try:
        connection = _session_bus(bus)
    except _DBUS_ERRORS as exc:
        logger.warning("failed to connect to the session bus: %s", exc)
        return False

    buttons = tuple(buttons)
    if on_action is not None:
        _listen_portal_actions(connection, notification_id, on_action)

    try:
        _portal_interface(connection, NOTIFICATION_IFACE).AddNotification(
            notification_id,
            _portal_payload(title, body, buttons, default_action),
        )
        return True
    except _DBUS_ERRORS as exc:
        logger.warning("failed to send the notification: %s", exc)

    if allow_fdo_fallback and _try_desktop_notification(
        connection, notification_id, title, body, buttons, on_action
    ):
        return True

    if buttons:
        logger.warning("sending the notification without action buttons")
        try:
            _portal_interface(connection, NOTIFICATION_IFACE).AddNotification(
                notification_id,
                _portal_payload(title, body, (), ""),
            )
            return True
        except _DBUS_ERRORS as exc:
            logger.warning("failed to send the simple notification: %s", exc)

    return False


def notify_once(
    key: str,
    title: str,
    body: str,
    *,
    buttons: Sequence[NotificationButton] = (),
    default_action: str = "",
    on_action: Callable[[str], None] | None = None,
    state_dir: Path | None = None,
    bus: "dbus.Connection | None" = None,
    allow_fdo_fallback: bool = False,
) -> bool:
    flag = notification_flag_path(key, state_dir=state_dir)
    if flag.exists():
        return False

    if not send_notification(
        key,
        title,
        body,
        buttons=buttons,
        default_action=default_action,
        on_action=on_action,
        bus=bus,
        allow_fdo_fallback=allow_fdo_fallback,
    ):
        return False

    try:
        flag.parent.mkdir(parents=True, exist_ok=True)
        flag.write_text("", encoding="utf-8")
    except OSError as exc:
        logger.warning("failed to record the notification flag: %s", exc)
    return True


def remove_notification(
    notification_id: str,
    *,
    bus: "dbus.Connection | None" = None,
) -> bool:
    try:
        connection = _session_bus(bus)
    except _DBUS_ERRORS as exc:
        logger.warning("failed to remove the notification: %s", exc)
        return False

    removed = False
    try:
        _portal_interface(connection, NOTIFICATION_IFACE).RemoveNotification(
            notification_id
        )
        removed = True
    except _DBUS_ERRORS as exc:
        logger.warning("failed to remove the notification: %s", exc)

    desktop_id = _desktop_notification_ids.pop(
        (connection, notification_id), None
    )
    if desktop_id is not None:
        try:
            _desktop_interface(connection).CloseNotification(
                dbus.UInt32(desktop_id)
            )
            removed = True
        except _DBUS_ERRORS as exc:
            logger.warning(
                "failed to close the desktop notification: %s", exc
            )
    return removed


def open_uri(
    uri: str,
    *,
    bus: "dbus.Connection | None" = None,
    allow_desktop_fallback: bool = True,
) -> bool:
    try:
        connection = _session_bus(bus)
        _portal_interface(connection, OPEN_URI_IFACE).OpenURI(
            "", uri, dbus.Dictionary({}, signature="sv")
        )
        return True
    except _DBUS_ERRORS as exc:
        logger.warning("failed to open the URI through the portal: %s", exc)

    if allow_desktop_fallback and Gio is not None:
        try:
            if Gio.AppInfo.launch_default_for_uri(uri, None):
                return True
        except Exception as exc:
            logger.warning("failed to open the URI on the desktop: %s", exc)

    return False
