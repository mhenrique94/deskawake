#!/usr/bin/env python3
"""Portal falso com org.freedesktop.portal.Inhibit para testes de integração."""

from __future__ import annotations

import argparse
import os
import sys

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

from fake_common import JsonlLog

PORTAL_NAME = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"
INHIBIT_IFACE = "org.freedesktop.portal.Inhibit"
REQUEST_IFACE = "org.freedesktop.portal.Request"


class PortalObject(dbus.service.Object):
    def __init__(self, bus, log):
        super().__init__(bus, PORTAL_PATH)
        self.bus = bus
        self.log = log
        self._next = 1
        self._requests = {}

    @dbus.service.method(
        INHIBIT_IFACE, in_signature="sua{sv}", out_signature="o"
    )
    def Inhibit(self, window, flags, options):
        handle = dbus.ObjectPath(
            f"/org/freedesktop/portal/desktop/request/deskawake/{self._next}"
        )
        self._next += 1
        details = {
            "window": str(window),
            "flags": int(flags),
            "options": {str(key): str(value) for key, value in options.items()},
        }
        details["object"] = RequestObject(self.bus, handle, self.log, details)
        self._requests[handle] = details
        self.log.write(
            event="inhibit",
            window=str(window),
            flags=int(flags),
            options={str(key): str(value) for key, value in options.items()},
            handle=str(handle),
        )
        return handle

    @dbus.service.method(
        "org.deskawake.Test", in_signature="su", out_signature=""
    )
    def TestRespond(self, handle, code):
        request = self._requests[dbus.ObjectPath(str(handle))]
        request["object"].Response(dbus.UInt32(int(code)), {})
        self.log.write(event="response", handle=str(handle), code=int(code))


class RequestObject(dbus.service.Object):
    def __init__(self, bus, path, log, request):
        super().__init__(bus, path)
        self.path = str(path)
        self.log = log
        self.request = request

    @dbus.service.method(REQUEST_IFACE, in_signature="", out_signature="")
    def Close(self):
        self.log.write(event="close", handle=self.path)

    @dbus.service.signal(REQUEST_IFACE, signature="ua{sv}")
    def Response(self, response, results):
        return None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--log")
    args = parser.parse_args(argv)

    DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()
    bus.set_exit_on_disconnect(False)
    log = JsonlLog(args.log)
    log.write(event="started", pid=os.getpid())

    reply = bus.request_name(PORTAL_NAME, dbus.bus.NAME_FLAG_DO_NOT_QUEUE)
    if reply not in (
        dbus.bus.REQUEST_NAME_REPLY_PRIMARY_OWNER,
        dbus.bus.REQUEST_NAME_REPLY_ALREADY_OWNER,
    ):
        log.write(event="name_busy", name=PORTAL_NAME)
        return 2

    PortalObject(bus, log)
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
