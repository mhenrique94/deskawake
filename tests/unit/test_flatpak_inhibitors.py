from __future__ import annotations

import os
from pathlib import Path

import dbus
import pytest

from core.inhibitors import (
    FlatpakInhibit,
    InhibitError,
    Login1Inhibit,
    NullInhibit,
    PortalInhibit,
    ScreenSaverInhibit,
)
from dbus_contract import BACKEND_NAMES, BACKEND_PATHS

PORTAL_NAME = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"
REQUEST_IFACE = "org.freedesktop.portal.Request"
LOGIN1_NAME = "org.freedesktop.login1"
LOGIN1_PATH = "/org/freedesktop/login1"

FDO_NAME = BACKEND_NAMES["fdo"]
FDO_PATH = BACKEND_PATHS["fdo"]

HANDLE = dbus.ObjectPath("/org/freedesktop/portal/desktop/request/1/1")


def _calls(bus, name, member):
    return [call for call in bus.calls if call[0] == name and call[2] == member]


# --- PortalInhibit ------------------------------------------------------------


def _portal(fake_bus, **kwargs):
    bus = fake_bus(
        owners={PORTAL_NAME},
        methods={
            (PORTAL_NAME, PORTAL_PATH, "Inhibit"): HANDLE,
        },
    )
    return bus, PortalInhibit(bus, **kwargs)


def test_portal_acquire_calls_inhibit_with_idle_flag(fake_bus):
    bus, portal = _portal(fake_bus)

    portal.acquire()

    calls = _calls(bus, PORTAL_NAME, "Inhibit")
    assert len(calls) == 1
    window, flags, options = calls[0][3]
    assert window == ""
    assert int(flags) == 8
    assert flags != 4
    assert options["reason"] == "DeskAwake active"


def test_portal_stores_handle(fake_bus):
    _bus, portal = _portal(fake_bus)

    portal.acquire()

    assert portal.handle == HANDLE


def test_portal_release_closes_request(fake_bus):
    bus, portal = _portal(fake_bus)
    portal.acquire()

    portal.release()

    calls = _calls(bus, PORTAL_NAME, "Close")
    assert len(calls) == 1
    assert calls[0][1] == HANDLE
    assert portal.handle is None


def test_portal_release_is_idempotent(fake_bus):
    bus, portal = _portal(fake_bus)
    portal.acquire()
    portal.release()
    before = len(bus.calls)

    portal.release()

    assert len(bus.calls) == before


def test_portal_confirm_requires_handle_and_owner(fake_bus):
    bus, portal = _portal(fake_bus)

    assert portal.confirm() is False

    portal.acquire()
    assert portal.confirm() is True

    bus.set_owner(PORTAL_NAME, False)
    assert portal.confirm() is False


def test_portal_needs_verification(fake_bus):
    _bus, portal = _portal(fake_bus)

    assert portal.needs_verification is True


def test_portal_watch_names(fake_bus):
    _bus, portal = _portal(fake_bus)

    assert portal.watch_names() == frozenset({PORTAL_NAME})


def test_portal_relevant_names_only_when_held(fake_bus):
    _bus, portal = _portal(fake_bus)

    assert portal.relevant_names() == set()

    portal.acquire()

    assert portal.relevant_names() == {PORTAL_NAME}


def test_portal_acquire_failure_does_not_hold_handle(fake_bus):
    bus = fake_bus(
        owners={PORTAL_NAME},
        methods={
            (PORTAL_NAME, PORTAL_PATH, "Inhibit"): dbus.DBusException(
                "portal recusou"
            )
        },
    )
    portal = PortalInhibit(bus)

    with pytest.raises(Exception):
        portal.acquire()

    assert portal.handle is None


def test_portal_release_absorbs_dbus_error(fake_bus):
    bus, portal = _portal(fake_bus)
    portal.acquire()
    bus.add_method(
        (PORTAL_NAME, HANDLE, "Close"), dbus.DBusException("portal caiu")
    )

    portal.release()

    assert portal.handle is None


def test_portal_backend_identity(fake_bus):
    _bus, portal = _portal(fake_bus)

    assert portal.backend == "portal"
    assert portal.path == PORTAL_PATH
    assert portal.cookie is None


# --- NullInhibit --------------------------------------------------------------


def test_null_inhibit_contract():
    null = NullInhibit()

    assert null.alive is False
    assert null.pid is None
    null.start()
    null.stop()
    assert null.alive is False


# --- Login1Inhibit ------------------------------------------------------------


def _login1(fake_bus, *, result=None):
    bus = fake_bus(
        owners={LOGIN1_NAME},
        methods={
            (LOGIN1_NAME, LOGIN1_PATH, "Inhibit"): result,
        },
    )
    return bus, Login1Inhibit(bus)


def test_logind_inhibit_arguments(fake_bus):
    read_fd, write_fd = os.pipe()
    try:
        bus, inhibitor = _login1(fake_bus, result=dbus.types.UnixFd(read_fd))

        inhibitor.acquire()

        calls = _calls(bus, LOGIN1_NAME, "Inhibit")
        assert len(calls) == 1
        assert calls[0][3] == (
            "idle",
            "DeskAwake",
            "DeskAwake active",
            "block",
        )
        assert inhibitor.fd is not None
        assert inhibitor.confirm() is True
    finally:
        inhibitor.release()
        os.close(write_fd)


def test_logind_release_closes_fd(fake_bus):
    read_fd, write_fd = os.pipe()
    bus, inhibitor = _login1(fake_bus, result=dbus.types.UnixFd(read_fd))
    inhibitor.acquire()
    fd = inhibitor.fd

    os.close(write_fd)
    inhibitor.release()

    assert inhibitor.fd is None
    with pytest.raises(OSError):
        os.fstat(fd)


def test_logind_release_is_idempotent(fake_bus):
    read_fd, write_fd = os.pipe()
    bus, inhibitor = _login1(fake_bus, result=dbus.types.UnixFd(read_fd))
    inhibitor.acquire()
    os.close(write_fd)

    inhibitor.release()
    inhibitor.release()

    assert inhibitor.fd is None


def test_logind_confirm_false_before_acquire(fake_bus):
    _bus, inhibitor = _login1(fake_bus)

    assert inhibitor.confirm() is False
    assert inhibitor.needs_verification is True
    assert inhibitor.watch_names() == frozenset()
    assert inhibitor.relevant_names() == set()
    assert inhibitor.backend == "logind"


def test_logind_acquire_failure_keeps_no_fd(fake_bus):
    bus = fake_bus(
        owners={LOGIN1_NAME},
        methods={
            (LOGIN1_NAME, LOGIN1_PATH, "Inhibit"): dbus.DBusException(
                "logind recusou"
            )
        },
    )
    inhibitor = Login1Inhibit(bus)

    with pytest.raises(Exception):
        inhibitor.acquire()

    assert inhibitor.fd is None


# --- FlatpakInhibit -----------------------------------------------------------


def _wrapped(fake_bus, **kwargs):
    return ScreenSaverInhibit(fake_bus, debounce=0.0, verify_delay=0.0)


def test_facade_prefers_portal(fake_bus):
    bus = fake_bus(
        owners={PORTAL_NAME, LOGIN1_NAME},
        methods={(PORTAL_NAME, PORTAL_PATH, "Inhibit"): HANDLE},
    )
    facade = FlatpakInhibit(bus, system_bus=bus, screen=_wrapped(bus))

    facade.acquire()

    assert facade.backend == "portal"
    assert _calls(bus, LOGIN1_NAME, "Inhibit") == []


def test_facade_falls_back_to_logind_when_portal_missing(fake_bus, monkeypatch):
    read_fd, write_fd = os.pipe()
    bus = fake_bus(
        owners={LOGIN1_NAME},
        methods={
            (LOGIN1_NAME, LOGIN1_PATH, "Inhibit"): dbus.types.UnixFd(read_fd)
        },
    )
    facade = FlatpakInhibit(bus, system_bus=bus, screen=_wrapped(bus))
    try:
        facade.acquire()

        assert facade.backend == "logind"
        assert facade.confirm() is True
    finally:
        facade.release()
        os.close(write_fd)


def test_facade_falls_back_to_screen_chain(fake_bus):
    bus = fake_bus(
        owners={FDO_NAME},
        methods={(FDO_NAME, FDO_PATH, "Inhibit"): 9},
    )
    facade = FlatpakInhibit(bus, system_bus=bus, screen=_wrapped(bus))

    facade.acquire()

    assert facade.backend == "fdo"
    assert facade.cookie == 9
    facade.release()
    assert facade.cookie is None


def test_facade_raises_with_summary_when_all_fail(fake_bus, caplog):
    import logging

    bus = fake_bus()
    facade = FlatpakInhibit(bus, system_bus=bus, screen=_wrapped(bus))

    with caplog.at_level(logging.ERROR, logger="core.inhibitors"):
        with pytest.raises(InhibitError) as excinfo:
            facade.acquire()

    assert str(excinfo.value) == "no Flatpak inhibitor backend available"
    assert "portal" in caplog.text
    assert "logind" in caplog.text
    assert "fdo" in caplog.text


def test_facade_delegates_watch_and_relevant_names(fake_bus):
    bus = fake_bus(
        owners={PORTAL_NAME},
        methods={(PORTAL_NAME, PORTAL_PATH, "Inhibit"): HANDLE},
    )
    facade = FlatpakInhibit(bus, system_bus=bus, screen=_wrapped(bus))
    facade.acquire()

    assert facade.watch_names() == frozenset(
        {
            PORTAL_NAME,
            BACKEND_NAMES["fdo"],
            BACKEND_NAMES["mate"],
            BACKEND_NAMES["gsm"],
            "org.kde.Solid.PowerManagement",
        }
    )
    assert facade.relevant_names() == {PORTAL_NAME}


def test_facade_delegates_lost_callback_to_portal(fake_bus):
    bus = fake_bus(
        owners={PORTAL_NAME},
        methods={(PORTAL_NAME, PORTAL_PATH, "Inhibit"): HANDLE},
    )
    facade = FlatpakInhibit(bus, system_bus=bus, screen=_wrapped(bus))
    facade.acquire()
    received = []
    facade.set_lost_callback(received.append)

    facade._portal._lost_callback("portal desapareceu")

    assert received == ["portal desapareceu"]


def test_facade_needs_verification_and_confirm_delegate(fake_bus):
    bus = fake_bus(
        owners={PORTAL_NAME},
        methods={(PORTAL_NAME, PORTAL_PATH, "Inhibit"): HANDLE},
    )
    facade = FlatpakInhibit(bus, system_bus=bus, screen=_wrapped(bus))
    facade.acquire()

    assert facade.needs_verification is True
    assert facade.confirm() is True


def test_portal_watches_response_signal(fake_bus):
    bus, portal = _portal(fake_bus)
    portal.acquire()

    receivers = [
        (handler, options)
        for handler, options in bus.signal_receivers
        if options.get("signal_name") == "Response"
    ]
    assert len(receivers) == 1
    handler, options = receivers[0]
    assert options["path"] == HANDLE
    assert options["dbus_interface"] == REQUEST_IFACE

    lost = []
    portal.set_lost_callback(lost.append)
    handler(1, {"key": "value"})

    assert lost


def test_portal_release_removes_response_watcher(fake_bus):
    bus, portal = _portal(fake_bus)
    portal.acquire()

    portal.release()

    assert bus.removed_signal_receivers
