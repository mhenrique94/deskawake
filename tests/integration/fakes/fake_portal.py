#!/usr/bin/env python3
"""Portal falso dos testes: Inhibit, Notification e OpenURI."""

from __future__ import annotations

import argparse
import os
import sys

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

from fake_common import JsonlLog, plain

PORTAL_NAME = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"
INHIBIT_IFACE = "org.freedesktop.portal.Inhibit"
REQUEST_IFACE = "org.freedesktop.portal.Request"
NOTIFICATION_IFACE = "org.freedesktop.portal.Notification"
OPEN_URI_IFACE = "org.freedesktop.portal.OpenURI"
TEST_IFACE = "org.deskawake.Test"


class PortalObject(dbus.service.Object):
    def __init__(self, bus, log, *, fail_openuri=False):
        super().__init__(bus, PORTAL_PATH)
        self.bus = bus
        self.log = log
        self.fail_openuri = bool(fail_openuri)
        self._next = 1
        self._requests = {}

    def _request_handle(self, kind: str = "") -> dbus.ObjectPath:
        suffix = f"/{kind}" if kind else ""
        handle = dbus.ObjectPath(
            f"/org/freedesktop/portal/desktop/request/deskawake"
            f"{suffix}/{self._next}"
        )
        self._next += 1
        return handle

    @dbus.service.method(
        INHIBIT_IFACE, in_signature="sua{sv}", out_signature="o"
    )
    def Inhibit(self, window, flags, options):
        handle = self._request_handle()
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

    @dbus.service.method(TEST_IFACE, in_signature="su", out_signature="")
    def TestRespond(self, handle, code):
        request = self._requests[dbus.ObjectPath(str(handle))]
        request["object"].Response(dbus.UInt32(int(code)), {})
        self.log.write(event="response", handle=str(handle), code=int(code))

    @dbus.service.method(
        NOTIFICATION_IFACE, in_signature="sa{sv}", out_signature=""
    )
    def AddNotification(self, notification_id, notification):
        details = plain(notification)
        self.log.write(
            event="add_notification",
            id=str(notification_id),
            title=details.get("title", ""),
            body=details.get("body", ""),
            default_action=details.get("default-action", ""),
            buttons=details.get("buttons", []),
        )

    @dbus.service.method(
        NOTIFICATION_IFACE, in_signature="s", out_signature=""
    )
    def RemoveNotification(self, notification_id):
        self.log.write(event="remove_notification", id=str(notification_id))

    @dbus.service.signal(NOTIFICATION_IFACE, signature="ssav")
    def ActionInvoked(self, notification_id, action, parameter):
        return None

    @dbus.service.method(
        OPEN_URI_IFACE, in_signature="ssa{sv}", out_signature="o"
    )
    def OpenURI(self, parent_window, uri, options):
        self.log.write(
            event="open_uri",
            parent_window=str(parent_window),
            uri=str(uri),
            options=plain(options),
            failed=self.fail_openuri,
        )
        if self.fail_openuri:
            raise dbus.DBusException(
                "OpenURI is disabled in this test",
                name="org.freedesktop.portal.Error.Failed",
            )
        handle = self._request_handle("openuri")
        return handle

    @dbus.service.method(TEST_IFACE, in_signature="ss", out_signature="")
    def TestEmitAction(self, notification_id, action):
        self.log.write(
            event="emit_action",
            id=str(notification_id),
            action=str(action),
        )
        self.ActionInvoked(
            str(notification_id),
            str(action),
            dbus.Array([], signature="v"),
        )

    @dbus.service.method(TEST_IFACE, in_signature="b", out_signature="")
    def TestSetOpenUriFailure(self, fail):
        self.fail_openuri = bool(fail)
        self.log.write(event="set_openuri_failure", fail=self.fail_openuri)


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
