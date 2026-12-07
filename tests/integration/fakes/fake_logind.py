#!/usr/bin/env python3
"""logind falso para o backend de inibição dentro do Flatpak."""

from __future__ import annotations

import argparse
import os
import sys

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

from fake_common import JsonlLog

LOGIN1_NAME = "org.freedesktop.login1"
LOGIN1_PATH = "/org/freedesktop/login1"
LOGIN1_IFACE = "org.freedesktop.login1.Manager"


class ManagerObject(dbus.service.Object):
    def __init__(self, bus, log):
        super().__init__(bus, LOGIN1_PATH)
        self.log = log
        self._pipes = []

    @dbus.service.method(
        LOGIN1_IFACE, in_signature="ssss", out_signature="h"
    )
    def Inhibit(self, what, who, why, mode):
        read_fd, write_fd = os.pipe()
        self._pipes.append((read_fd, write_fd))
        self.log.write(
            event="inhibit",
            what=str(what),
            who=str(who),
            why=str(why),
            mode=str(mode),
        )
        return dbus.types.UnixFd(read_fd)

    def close(self):
        for read_fd, write_fd in self._pipes:
            for fd in (read_fd, write_fd):
                try:
                    os.close(fd)
                except OSError:
                    pass
        self._pipes.clear()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--log")
    parser.add_argument("--address")
    args = parser.parse_args(argv)

    address = args.address or os.environ.get("DBUS_SYSTEM_BUS_ADDRESS")
    if not address:
        parser.error("endereço do barramento de sistema ausente")

    DBusGMainLoop(set_as_default=True)
    bus = dbus.bus.BusConnection(address)
    bus.set_exit_on_disconnect(False)
    log = JsonlLog(args.log)
    log.write(event="started", pid=os.getpid())

    reply = bus.request_name(LOGIN1_NAME, dbus.bus.NAME_FLAG_DO_NOT_QUEUE)
    if reply not in (
        dbus.bus.REQUEST_NAME_REPLY_PRIMARY_OWNER,
        dbus.bus.REQUEST_NAME_REPLY_ALREADY_OWNER,
    ):
        log.write(event="name_busy", name=LOGIN1_NAME)
        return 2

    manager = ManagerObject(bus, log)
    loop = GLib.MainLoop()

    try:
        loop.run()
    finally:
        manager.close()
        log.write(event="stopped", pid=os.getpid())
        log.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
