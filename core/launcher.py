"""Launcher universal: decide entre UI GTK, daemon ou erro de ambiente."""

from __future__ import annotations

import argparse
import logging
import subprocess
import sys
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from pathlib import Path

import dbus
from dbus.mainloop.glib import DBusGMainLoop

from core.environment import Environment, detect_environment, is_flatpak, is_wayland
from core.i18n import _
from core.identity import DBUS_NAME, INSTALL_URL, PLASMOID_ID
from core.notify import (
    NotificationButton,
    notify_once,
    open_uri,
    remove_notification,
    send_notification,
)
from core.onboarding import (
    ACTION_NONE,
    BUTTON_DISMISS,
    BUTTON_OPEN_GALLERY,
    BUTTON_OPEN_INSTRUCTIONS,
    NotificationSpec,
    OnboardingPlan,
    is_kde_desktop,
    load_seen_notifications,
    plan_launch_onboarding,
)

ROOT = Path(__file__).resolve().parent.parent
DAEMON_TIMEOUT = 3.0

PLASMASHELL_NAME = "org.kde.plasmashell"
PLASMASHELL_PATH = "/PlasmaShell"
PLASMASHELL_IFACE = "org.kde.PlasmaShell"
EVAL_TIMEOUT = 2
GALLERY_TIMEOUT = 5

PLASMOID_SCRIPT = """
(function() {
    var target = "__PLASMOID_ID__";
    var containers = panels().concat(desktops());
    for (var i = 0; i < containers.length; i++) {
        var c = containers[i];
        if (typeof c.widgets === "function" && c.widgets(target).length > 0) {
            print("1");
            return;
        }
        var ids = c.widgetIds || [];
        for (var j = 0; j < ids.length; j++) {
            var w = c.widgetById(ids[j]);
            if (w && w.type === target) {
                print("1");
                return;
            }
        }
    }
    print("0");
})();
""".replace("__PLASMOID_ID__", PLASMOID_ID)

FALLBACK_GALLERY_ID = "plasmoid-gallery-fallback"
FALLBACK_URI_ID = "plasmoid-openuri-fallback"

logger = logging.getLogger(__name__)

MSG_WAYLAND = _(
    "deskawake-launch: the GTK UI requires X11; on Wayland use the KDE "
    "applet or the deskawake command line (on/off), or log in with an X11 "
    "session"
)
MSG_HELP = _(
    "Use: deskawake-launch [--daemon-only]\n\n"
    "Opens the DeskAwake interface on X11 desktops and starts only the\n"
    "daemon on KDE Plasma. On other Wayland desktops the GTK interface\n"
    "is not supported."
)
FALLBACK_GALLERY_TITLE = _("Open the widget gallery")
FALLBACK_GALLERY_BODY = _("Open Add Widgets and search for DeskAwake.")
FALLBACK_URI_TITLE = _("Open DeskAwake instructions")
FALLBACK_URI_BODY = _("Open this link in your browser: %s")


@dataclass(frozen=True)
class LaunchPlan:
    mode: str
    spawn_daemon: bool = False
    onboarding: OnboardingPlan = OnboardingPlan(action=ACTION_NONE)
    message: str = ""


def _is_wayland(environment: Environment) -> bool:
    return is_wayland(environment) or environment.wayland_display is not None


def plan(
    environment: Environment,
    *,
    flatpak: bool,
    daemon_only: bool = False,
    daemon_present: bool = False,
    applet_present: bool | None = None,
    seen_notifications: Collection[str] = (),
) -> LaunchPlan:
    onboarding = plan_launch_onboarding(
        desktop=environment.desktop,
        flatpak=flatpak,
        daemon_only=daemon_only,
        daemon_present=daemon_present,
        applet_present=applet_present,
        seen_notifications=seen_notifications,
    )
    if daemon_only or is_kde_desktop(environment.desktop):
        return LaunchPlan(mode="daemon", onboarding=onboarding)
    if _is_wayland(environment):
        return LaunchPlan(
            mode="error", onboarding=onboarding, message=MSG_WAYLAND
        )
    return LaunchPlan(
        mode="ui", spawn_daemon=flatpak, onboarding=onboarding
    )


def _session_bus(bus: "dbus.Connection | None") -> "dbus.Connection":
    return dbus.SessionBus() if bus is None else bus


def _plasmashell(connection: "dbus.Connection") -> "dbus.Interface":
    return dbus.Interface(
        connection.get_object(PLASMASHELL_NAME, PLASMASHELL_PATH),
        PLASMASHELL_IFACE,
    )


def is_daemon_present(bus: "dbus.Connection | None" = None) -> bool:
    try:
        connection = _session_bus(bus)
        return bool(connection.name_has_owner(DBUS_NAME))
    except Exception as exc:
        logger.warning("failed to check the daemon name: %s", exc)
        return False


def is_plasmoid_present(bus: "dbus.Connection | None" = None) -> bool | None:
    try:
        connection = _session_bus(bus)
        output = str(
            _plasmashell(connection).evaluateScript(
                PLASMOID_SCRIPT, timeout=EVAL_TIMEOUT
            )
        )
    except Exception as exc:
        logger.warning("failed to query plasmashell: %s", exc)
        return None

    output = output.strip()
    if output == "1":
        return True
    if output == "0":
        return False
    logger.warning("unexpected reply from plasmashell: %r", output)
    return None


def open_widget_gallery(bus: "dbus.Connection | None" = None) -> bool:
    try:
        connection = _session_bus(bus)
        _plasmashell(connection).toggleWidgetExplorer(timeout=GALLERY_TIMEOUT)
    except Exception as exc:
        logger.warning("failed to open the widget gallery: %s", exc)
        return False
    return True


def _execute_onboarding_action(
    action: str,
    notification_id: str,
    *,
    bus: "dbus.Connection | None" = None,
    flatpak: bool = False,
) -> None:
    if action == BUTTON_DISMISS:
        remove_notification(notification_id, bus=bus)
        return

    if action == BUTTON_OPEN_GALLERY:
        opened = open_widget_gallery(bus=bus)
        remove_notification(notification_id, bus=bus)
        if not opened:
            logger.warning(
                "failed to open the widget gallery; showing the manual hint"
            )
            send_notification(
                FALLBACK_GALLERY_ID,
                FALLBACK_GALLERY_TITLE,
                FALLBACK_GALLERY_BODY,
                bus=bus,
            )
        return

    if action == BUTTON_OPEN_INSTRUCTIONS:
        opened = open_uri(
            INSTALL_URL, bus=bus, allow_desktop_fallback=not flatpak
        )
        remove_notification(notification_id, bus=bus)
        if opened:
            return
        logger.warning(
            "failed to open the install instructions; showing the URL"
        )
        send_notification(
            FALLBACK_URI_ID,
            FALLBACK_URI_TITLE,
            FALLBACK_URI_BODY % INSTALL_URL,
            bus=bus,
        )


def _make_on_ready(
    spec: NotificationSpec, *, flatpak: bool
) -> Callable[["dbus.Connection"], None]:
    def on_ready(bus) -> None:
        def on_action(action: str) -> None:
            _execute_onboarding_action(
                action, spec.key, bus=bus, flatpak=flatpak
            )

        notify_once(
            spec.key,
            spec.title,
            spec.body,
            buttons=(
                NotificationButton(spec.primary_label, spec.primary_action),
                NotificationButton(spec.dismiss_label, spec.dismiss_action),
            ),
            default_action=spec.primary_action,
            on_action=on_action,
            bus=bus,
            allow_fdo_fallback=not flatpak,
        )

    return on_ready


def _run_cli(command: str) -> int:
    from core.cli import main as cli_main

    return cli_main([command])


def _run_daemon(
    on_ready: Callable[["dbus.Connection"], None] | None = None,
) -> int:
    from core.daemon import main as daemon_main

    return daemon_main(on_ready=on_ready)


def _spawn_daemon():
    return subprocess.Popen(
        [sys.executable, str(ROOT / "bin" / "deskawake"), "daemon"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _terminate(handle) -> None:
    if handle is None:
        return
    if handle.poll() is not None:
        return
    handle.terminate()
    try:
        handle.wait(timeout=DAEMON_TIMEOUT)
    except subprocess.TimeoutExpired:
        handle.kill()
        try:
            handle.wait(timeout=DAEMON_TIMEOUT)
        except subprocess.TimeoutExpired:
            pass


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="deskawake-launch",
        description=MSG_HELP,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--daemon-only", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    # detect_environment() cria a conexão D-Bus compartilhada; ela precisa do
    # main loop GLib desde já para que o widget possa fazer chamadas async.
    DBusGMainLoop(set_as_default=True)
    environment = detect_environment()
    flatpak = is_flatpak()
    daemon_only = bool(args.daemon_only)

    daemon_present = False
    applet_present: bool | None = None
    seen_notifications: Collection[str] = ()
    if not daemon_only and is_kde_desktop(environment.desktop):
        daemon_present = is_daemon_present()
        seen_notifications = load_seen_notifications()
        if not flatpak and not daemon_present:
            applet_present = is_plasmoid_present()

    result = plan(
        environment,
        flatpak=flatpak,
        daemon_only=daemon_only,
        daemon_present=daemon_present,
        applet_present=applet_present,
        seen_notifications=seen_notifications,
    )

    if result.mode == "error":
        print(result.message, file=sys.stderr)
        return 1

    if result.mode == "daemon":
        on_ready = None
        if result.onboarding.notification is not None:
            on_ready = _make_on_ready(
                result.onboarding.notification, flatpak=flatpak
            )
        return _run_daemon(on_ready=on_ready)

    child = _spawn_daemon() if result.spawn_daemon else None
    try:
        return _run_cli("ui")
    finally:
        _terminate(child)
