"""Regras puras de onboarding e estado local do primeiro uso.

Este módulo não importa ``gi``, não instancia GTK e não realiza chamadas
D-Bus: apenas decide planos, elegibilidade e flags em ``$XDG_STATE_HOME``.
"""

from __future__ import annotations

import logging
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path

from core.i18n import _
from core.paths import app_state_dir

KIND_GALLERY = "gallery"
KIND_INSTALL_APPLET = "install-applet"

ACTION_NONE = "none"
ACTION_NOTIFY_GALLERY = "notify_gallery"
ACTION_NOTIFY_INSTALL_APPLET = "notify_install_applet"

BUTTON_OPEN_GALLERY = "open-gallery"
BUTTON_OPEN_INSTRUCTIONS = "open-instructions"
BUTTON_DISMISS = "not-now"

NOTIFY_KEY_GALLERY = "plasmoid-gallery"
NOTIFY_KEY_APPLET = "plasmoid-hint"
PROMPT_KEY_WIDGET_AUTOSTART = "widget-autostart"

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class NotificationSpec:
    key: str
    title: str
    body: str
    primary_label: str
    primary_action: str
    dismiss_label: str
    dismiss_action: str = BUTTON_DISMISS


@dataclass(frozen=True)
class OnboardingPlan:
    action: str
    notification: NotificationSpec | None = None


def is_kde_desktop(desktop: str) -> bool:
    value = desktop.lower()
    return "kde" in value or "plasma" in value


def is_mate_desktop(desktop: str) -> bool:
    return "mate" in desktop.lower()


def _gallery_notification() -> NotificationSpec:
    return NotificationSpec(
        key=NOTIFY_KEY_GALLERY,
        title=_("Add DeskAwake to your panel"),
        body=_(
            "The daemon and the applet are already installed. Open the widget "
            "gallery and add DeskAwake to control the screen awake state."
        ),
        primary_label=_("Open gallery"),
        primary_action=BUTTON_OPEN_GALLERY,
        dismiss_label=_("Not now"),
        dismiss_action=BUTTON_DISMISS,
    )


def _applet_notification() -> NotificationSpec:
    return NotificationSpec(
        key=NOTIFY_KEY_APPLET,
        title=_("DeskAwake is running"),
        body=_(
            "The daemon is already active. To control it from Plasma, install "
            "the DeskAwake applet from the KDE Store and add it to your panel. "
            "The applet also lets you enable start at login."
        ),
        primary_label=_("How to install the applet"),
        primary_action=BUTTON_OPEN_INSTRUCTIONS,
        dismiss_label=_("Not now"),
        dismiss_action=BUTTON_DISMISS,
    )


def plan_launch_onboarding(
    *,
    desktop: str,
    flatpak: bool,
    daemon_only: bool,
    daemon_present: bool,
    applet_present: bool | None,
    seen_notifications: Collection[str] = (),
) -> OnboardingPlan:
    if daemon_only or daemon_present:
        return OnboardingPlan(action=ACTION_NONE)

    if not is_kde_desktop(desktop):
        return OnboardingPlan(action=ACTION_NONE)

    seen = set(seen_notifications)

    if flatpak:
        if NOTIFY_KEY_APPLET in seen:
            return OnboardingPlan(action=ACTION_NONE)
        return OnboardingPlan(
            action=ACTION_NOTIFY_INSTALL_APPLET,
            notification=_applet_notification(),
        )

    if applet_present is True:
        return OnboardingPlan(action=ACTION_NONE)

    if NOTIFY_KEY_GALLERY in seen:
        return OnboardingPlan(action=ACTION_NONE)

    return OnboardingPlan(
        action=ACTION_NOTIFY_GALLERY,
        notification=_gallery_notification(),
    )


def should_prompt_autostart(
    *,
    desktop: str,
    daemon_present: bool,
    autostart_enabled: bool,
    already_prompted: bool,
) -> bool:
    return (
        is_mate_desktop(desktop)
        and daemon_present
        and not autostart_enabled
        and not already_prompted
    )


def _state_dir(state_dir: Path | None) -> Path:
    return Path(state_dir) if state_dir is not None else app_state_dir()


def _flag_path(key: str, suffix: str, state_dir: Path | None) -> Path:
    return _state_dir(state_dir) / f"{key}{suffix}"


def notification_flag_path(key: str, *, state_dir: Path | None = None) -> Path:
    return _flag_path(key, ".notified", state_dir)


def prompt_flag_path(key: str, *, state_dir: Path | None = None) -> Path:
    return _flag_path(key, ".prompted", state_dir)


def is_notification_seen(key: str, *, state_dir: Path | None = None) -> bool:
    return notification_flag_path(key, state_dir=state_dir).is_file()


def load_seen_notifications(*, state_dir: Path | None = None) -> frozenset[str]:
    try:
        flags = list(_state_dir(state_dir).glob("*.notified"))
    except OSError as exc:
        logger.warning("failed to read onboarding flags: %s", exc)
        return frozenset()
    return frozenset(flag.stem for flag in flags if flag.is_file())


def is_prompted(key: str, *, state_dir: Path | None = None) -> bool:
    return prompt_flag_path(key, state_dir=state_dir).is_file()


def mark_prompted(key: str, *, state_dir: Path | None = None) -> bool:
    flag = prompt_flag_path(key, state_dir=state_dir)
    try:
        flag.parent.mkdir(parents=True, exist_ok=True)
        flag.write_text("", encoding="utf-8")
    except OSError as exc:
        logger.warning("failed to record the onboarding flag: %s", exc)
        return False
    return True
