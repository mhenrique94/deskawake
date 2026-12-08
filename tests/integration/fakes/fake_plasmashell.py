#!/usr/bin/env python3
"""PlasmaShell falso para os testes de detecção do Plasmoid."""

from __future__ import annotations

import argparse
import os
import sys

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

from fake_common import JsonlLog

SHELL_NAME = "org.kde.plasmashell"
SHELL_PATH = "/PlasmaShell"
SHELL_IFACE = "org.kde.PlasmaShell"


class PlasmaShell(dbus.service.Object):
    def __init__(
        self,
        bus,
        log,
        *,
        present=False,
        fail_eval=False,
        fail_gallery=False,
    ):
        super().__init__(bus, SHELL_PATH)
        self.log = log
        self.present = bool(present)
        self.fail_eval = bool(fail_eval)
        self.fail_gallery = bool(fail_gallery)

    @dbus.service.method(SHELL_IFACE, in_signature="s", out_signature="s")
    def evaluateScript(self, script):
        self.log.write(
            event="evaluate_script",
            present=self.present,
            fail=self.fail_eval,
        )
        if self.fail_eval:
            raise dbus.DBusException(
                "evaluateScript is disabled in this test",
                name="org.kde.plasmashell.Error",
            )
        return "1" if self.present else "0"

    @dbus.service.method(SHELL_IFACE, in_signature="", out_signature="")
    def toggleWidgetExplorer(self):
        self.log.write(event="toggle_widget_explorer", fail=self.fail_gallery)
        if self.fail_gallery:
            raise dbus.DBusException(
                "toggleWidgetExplorer is disabled in this test",
                name="org.kde.plasmashell.Error",
            )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--log")
    state = parser.add_mutually_exclusive_group(required=True)
    state.add_argument(
        "--present",
        action="store_true",
        help="evaluateScript responde que o Plasmoid está em painel/desktop",
    )
    state.add_argument(
        "--absent",
        action="store_true",
        help="evaluateScript responde que o Plasmoid não está presente",
    )
    parser.add_argument(
        "--fail-eval",
        action="store_true",
        help="faz evaluateScript falhar com erro D-Bus",
    )
    parser.add_argument(
        "--fail-gallery",
        action="store_true",
        help="faz toggleWidgetExplorer falhar com erro D-Bus",
    )
    args = parser.parse_args(argv)

    DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()
    bus.set_exit_on_disconnect(False)
    log = JsonlLog(args.log)
    log.write(event="started", pid=os.getpid())

    reply = bus.request_name(SHELL_NAME, dbus.bus.NAME_FLAG_DO_NOT_QUEUE)
    if reply not in (
        dbus.bus.REQUEST_NAME_REPLY_PRIMARY_OWNER,
        dbus.bus.REQUEST_NAME_REPLY_ALREADY_OWNER,
    ):
        log.write(event="name_busy", name=SHELL_NAME)
        return 2

    PlasmaShell(
        bus,
        log,
        present=args.present,
        fail_eval=args.fail_eval,
        fail_gallery=args.fail_gallery,
    )
    loop = GLib.MainLoop()

    def on_disconnected(*_args):
        log.write(event="bus_disconnected")
        GLib.idle_add(loop.quit)

    bus.add_signal_receiver(
        on_disconnected,
        signal_name="Disconnected",
        dbus_interface=dbus.LOCAL_IFACE,
        path=dbus.LOCAL_PATH,
    )

    try:
        loop.run()
    finally:
        log.write(event="stopped", pid=os.getpid())
        log.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
