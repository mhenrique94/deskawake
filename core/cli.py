from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Sequence

import dbus
from dbus.mainloop.glib import DBusGMainLoop

from core import daemon
from core.environment import Environment, detect_environment, is_wayland
from core.i18n import _
from core.identity import DBUS_NAME, INTERFACE, OBJECT_PATH, UI_NAME

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_UNREACHABLE = 3

PUBLIC_STATES = frozenset({"on", "off", "error"})
FORCE_UI_ENV = "DESKAWAKE_FORCE_UI"

BUS_ERRORS = (dbus.DBusException, OSError, KeyError)
CALL_ERRORS = (dbus.DBusException, OSError)

MSG_DAEMON_UNREACHABLE = _("deskawake: daemon unreachable")
MSG_SESSION_BUS = _("deskawake: session bus unavailable")
MSG_UI_FAILED = _("deskawake: failed to start the UI")
MSG_INVALID_STATE = _("deskawake: invalid response from the daemon")
MSG_WAYLAND = _(
    "deskawake: the GTK UI is not supported on Wayland; "
    "use the KDE applet or repeat with --force (or DESKAWAKE_FORCE_UI=1) "
    "for debugging"
)

EPILOG = _(
    "Exit codes:\n"
    "  status         0 = on, 1 = off or error, 3 = daemon unreachable\n"
    "  on|off|toggle  0 = success (on/off), 1 = error result, 3 = daemon unreachable\n"
    "  ui             0 = ran or an instance already existed, 1 = refused or failed\n"
    "  daemon         daemon exit code (0 = clean exit)"
)


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.command == "status":
        return _run_status()
    if args.command in ("on", "off", "toggle"):
        return _run_action(args.command)
    if args.command == "daemon":
        return _daemon_main()
    if args.command == "ui":
        DBusGMainLoop(set_as_default=True)
        environment = _detect_environment()
        force = args.force or os.environ.get(FORCE_UI_ENV) == "1"
        if _wayland_blocked(environment) and not force:
            print(MSG_WAYLAND, file=sys.stderr)
            return EXIT_ERROR
        return _run_ui(ui_loader=_load_ui_main)
    raise RuntimeError(f"unknown subcommand: {args.command}")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="deskawake",
        description=_("Controls the DeskAwake daemon."),
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    helps = {
        "on": _("turns the inhibition on"),
        "off": _("turns the inhibition off"),
        "toggle": _("toggles the inhibition"),
        "status": _("prints the current state"),
        "daemon": _("runs the daemon"),
        "ui": _("opens the GTK widget"),
    }
    for name in ("on", "off", "toggle", "status", "daemon"):
        subparsers.add_parser(name, help=helps[name])
    ui_parser = subparsers.add_parser("ui", help=helps["ui"])
    ui_parser.add_argument(
        "--force", action="store_true", help=_("opens the UI even on Wayland")
    )
    return parser


def _session_bus() -> "dbus.Connection":
    return dbus.SessionBus()


def _detect_environment() -> Environment:
    return detect_environment()


def _wayland_blocked(environment: Environment) -> bool:
    return is_wayland(environment) or environment.wayland_display is not None


def _load_ui_main() -> Callable[[], object]:
    from ui_gtk.widget import main as ui_main

    return ui_main


def _daemon_main() -> int:
    return daemon.main()


def _run_status() -> int:
    try:
        bus = _session_bus()
        has_owner = bus.name_has_owner(DBUS_NAME)
    except BUS_ERRORS:
        return _status_unreachable()

    if not has_owner:
        return _status_unreachable()

    try:
        proxy = bus.get_object(DBUS_NAME, OBJECT_PATH)
        state = str(proxy.get_dbus_method("GetState", INTERFACE)())
    except CALL_ERRORS:
        return _status_unreachable()

    if state not in PUBLIC_STATES:
        print(MSG_INVALID_STATE, file=sys.stderr)
        print("off")
        return EXIT_UNREACHABLE

    print(state)
    return EXIT_OK if state == "on" else EXIT_ERROR


def _status_unreachable() -> int:
    print("off")
    print(MSG_DAEMON_UNREACHABLE, file=sys.stderr)
    return EXIT_UNREACHABLE


def _action_unreachable() -> int:
    print(MSG_DAEMON_UNREACHABLE, file=sys.stderr)
    return EXIT_UNREACHABLE


def _run_action(action: str) -> int:
    try:
        bus = _session_bus()
    except BUS_ERRORS:
        return _action_unreachable()

    try:
        proxy = bus.get_object(DBUS_NAME, OBJECT_PATH)
        if action == "toggle":
            state = str(proxy.get_dbus_method("Toggle", INTERFACE)())
        else:
            state = str(
                proxy.get_dbus_method("SetActive", INTERFACE)(
                    dbus.Boolean(action == "on")
                )
            )
    except CALL_ERRORS:
        return _action_unreachable()

    if state not in PUBLIC_STATES:
        print(MSG_INVALID_STATE, file=sys.stderr)
        return EXIT_ERROR

    print(state)
    return EXIT_ERROR if state == "error" else EXIT_OK


def _run_ui(*, ui_loader: Callable[[], Callable[[], object]]) -> int:
    try:
        bus = _session_bus()
    except BUS_ERRORS:
        print(MSG_SESSION_BUS, file=sys.stderr)
        return EXIT_ERROR

    try:
        reply = bus.request_name(UI_NAME, dbus.bus.NAME_FLAG_DO_NOT_QUEUE)
    except BUS_ERRORS as exc:
        print(f"{MSG_UI_FAILED}: {exc}", file=sys.stderr)
        return EXIT_ERROR

    if reply in (
        dbus.bus.REQUEST_NAME_REPLY_EXISTS,
        dbus.bus.REQUEST_NAME_REPLY_IN_QUEUE,
    ):
        return EXIT_OK

    if reply not in (
        dbus.bus.REQUEST_NAME_REPLY_PRIMARY_OWNER,
        dbus.bus.REQUEST_NAME_REPLY_ALREADY_OWNER,
    ):
        print(MSG_UI_FAILED, file=sys.stderr)
        return EXIT_ERROR

    try:
        ui_main = ui_loader()
        ui_main()
    except Exception as exc:
        print(f"{MSG_UI_FAILED}: {exc}", file=sys.stderr)
        return EXIT_ERROR

    return EXIT_OK
