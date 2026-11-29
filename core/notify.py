"""Notificação única de primeira execução via portal do Flatpak."""

from __future__ import annotations

import logging
from pathlib import Path

import dbus

from core.paths import xdg_state_home

logger = logging.getLogger(__name__)

PORTAL_NAME = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"
NOTIFICATION_IFACE = "org.freedesktop.portal.Notification"


def _default_state_dir() -> Path:
    return xdg_state_home() / "deskawake"


def notify_once(
    key: str,
    title: str,
    body: str,
    *,
    state_dir: Path | None = None,
) -> bool:
    directory = Path(state_dir) if state_dir is not None else _default_state_dir()
    flag = directory / f"{key}.notified"
    if flag.exists():
        return False

    try:
        bus = dbus.SessionBus()
        interface = dbus.Interface(
            bus.get_object(PORTAL_NAME, PORTAL_PATH), NOTIFICATION_IFACE
        )
        interface.AddNotification(key, {"title": title, "body": body})
    except (dbus.DBusException, OSError, KeyError) as exc:
        logger.warning("failed to send the notification: %s", exc)
        return False

    try:
        directory.mkdir(parents=True, exist_ok=True)
        flag.write_text("", encoding="utf-8")
    except OSError as exc:
        logger.warning("failed to record the notification flag: %s", exc)
    return True
