"""Launcher universal: decide entre UI GTK, daemon ou erro de ambiente."""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from dbus.mainloop.glib import DBusGMainLoop

from core.environment import Environment, detect_environment, is_flatpak, is_wayland
from core.i18n import _

ROOT = Path(__file__).resolve().parent.parent
DAEMON_TIMEOUT = 3.0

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
NOTIFICATION_TITLE = _("DeskAwake is running")
NOTIFICATION_BODY = _(
    "Install the DeskAwake applet from the KDE Store to control it."
)


@dataclass(frozen=True)
class LaunchPlan:
    mode: str
    spawn_daemon: bool = False
    notify_hint: bool = False
    message: str = ""


def _is_kde(environment: Environment) -> bool:
    desktop = environment.desktop.lower()
    return "kde" in desktop or "plasma" in desktop


def _is_wayland(environment: Environment) -> bool:
    return is_wayland(environment) or environment.wayland_display is not None


def plan(
    environment: Environment,
    *,
    flatpak: bool,
    daemon_only: bool = False,
) -> LaunchPlan:
    if daemon_only:
        return LaunchPlan(mode="daemon")
    if _is_kde(environment):
        return LaunchPlan(mode="daemon", notify_hint=flatpak)
    if _is_wayland(environment):
        return LaunchPlan(mode="error", message=MSG_WAYLAND)
    return LaunchPlan(mode="ui", spawn_daemon=flatpak)


def _run_cli(command: str) -> int:
    from core.cli import main as cli_main

    return cli_main([command])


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


def notify_once(*args, **kwargs) -> bool:
    from core.notify import notify_once as _notify_once

    return _notify_once(*args, **kwargs)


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
    result = plan(
        detect_environment(),
        flatpak=is_flatpak(),
        daemon_only=args.daemon_only,
    )

    if result.mode == "error":
        print(result.message, file=sys.stderr)
        return 1

    if result.notify_hint:
        notify_once("plasmoid-hint", NOTIFICATION_TITLE, NOTIFICATION_BODY)

    if result.mode == "daemon":
        return _run_cli("daemon")

    child = _spawn_daemon() if result.spawn_daemon else None
    try:
        return _run_cli("ui")
    finally:
        _terminate(child)

    return 0
