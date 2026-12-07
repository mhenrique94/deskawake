from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from conftest import REPO_ROOT, _start_fake, read_jsonl, wait_until

from core.identity import APP_ID

FAKE_PORTAL = REPO_ROOT / "tests/integration/fakes/fake_portal.py"
FAKE_LOGIND = REPO_ROOT / "tests/integration/fakes/fake_logind.py"
PORTAL_NAME = "org.freedesktop.portal.Desktop"
LOGIN1_NAME = "org.freedesktop.login1"
MISSING_SYSTEM_BUS = "unix:path=/nonexistent/deskawake-system-bus"


def _address() -> str:
    return os.environ["DBUS_SESSION_BUS_ADDRESS"]


def _start_portal(tmp_path: Path):
    return _start_fake(
        FAKE_PORTAL,
        [],
        tmp_path / "portal.jsonl",
        [PORTAL_NAME],
        label="fake_portal",
    )


def _start_logind(tmp_path: Path, handle_log: Path):
    command_address = _address()
    proc = subprocess.Popen(
        [
            sys.executable,
            str(FAKE_LOGIND),
            "--log",
            str(tmp_path / "logind.jsonl"),
            "--address",
            command_address,
        ],
        cwd=REPO_ROOT,
        env=os.environ.copy(),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    wait_until(
        lambda: _name_has_owner(LOGIN1_NAME, command_address), timeout=5
    )

    class Handle:
        pid = proc.pid

        def terminate(self):
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=3)

    handle = Handle()
    handle.log_path = tmp_path / "logind.jsonl"
    return handle


def _name_has_owner(name: str, address: str) -> bool:
    import dbus

    bus = dbus.bus.BusConnection(address)
    try:
        return bool(bus.name_has_owner(name))
    finally:
        bus.close()


def test_flatpak_uses_portal_backend(daemon_factory, tmp_path):
    portal = _start_portal(tmp_path)
    try:
        daemon = daemon_factory(
            confirm_delay=0,
            verify_delay=30,
            debounce=30,
            env_extra={
                "FLATPAK_ID": APP_ID,
                "DBUS_SYSTEM_BUS_ADDRESS": MISSING_SYSTEM_BUS,
            },
        )

        assert daemon.set_active(True) == "on"

        inhibit = [
            entry
            for entry in read_jsonl(portal.log_path)
            if entry.get("event") == "inhibit"
        ]
        assert len(inhibit) == 1
        assert inhibit[0]["flags"] == 8
        assert inhibit[0]["window"] == ""
        assert inhibit[0]["options"]["reason"] == "DeskAwake active"

        assert daemon.set_active(False) == "off"
        assert wait_until(
            lambda: any(
                entry.get("event") == "close"
                for entry in read_jsonl(portal.log_path)
            ),
            timeout=3,
        )
    finally:
        portal.terminate()


def test_flatpak_falls_back_to_logind(daemon_factory, tmp_path):
    logind = _start_logind(tmp_path, tmp_path / "logind.jsonl")
    try:
        daemon = daemon_factory(
            confirm_delay=0,
            verify_delay=30,
            debounce=30,
            env_extra={
                "FLATPAK_ID": APP_ID,
                "DBUS_SYSTEM_BUS_ADDRESS": _address(),
            },
        )

        assert daemon.set_active(True) == "on"

        entries = read_jsonl(logind.log_path)
        inhibit = [
            entry for entry in entries if entry.get("event") == "inhibit"
        ]
        assert len(inhibit) == 1
        assert inhibit[0]["what"] == "idle"
        assert inhibit[0]["mode"] == "block"

        assert daemon.set_active(False) == "off"
    finally:
        logind.terminate()


def test_flatpak_falls_back_to_screen_chain(
    daemon_factory, fake_screensaver_factory
):
    fake_screensaver_factory("--fdo")
    daemon = daemon_factory(
        confirm_delay=0,
        verify_delay=30,
        debounce=30,
        env_extra={
            "FLATPAK_ID": APP_ID,
            "DBUS_SYSTEM_BUS_ADDRESS": MISSING_SYSTEM_BUS,
        },
    )

    assert daemon.set_active(True) == "on"
    assert daemon.set_active(False) == "off"


def test_flatpak_portal_loss_moves_to_error(daemon_factory, tmp_path):
    portal = _start_portal(tmp_path)
    daemon = daemon_factory(
        confirm_delay=0,
        verify_delay=30,
        debounce=30,
        env_extra={
            "FLATPAK_ID": APP_ID,
            "DBUS_SYSTEM_BUS_ADDRESS": MISSING_SYSTEM_BUS,
        },
    )
    try:
        assert daemon.set_active(True) == "on"

        portal.proc.terminate()
        portal.proc.wait(timeout=5)

        assert wait_until(lambda: daemon.state() == "error", timeout=5)
        assert PORTAL_NAME in daemon.last_error()
    finally:
        portal.terminate()


def _respond(handle: str, code: int = 1) -> None:
    import dbus

    bus = dbus.SessionBus()
    try:
        interface = dbus.Interface(
            bus.get_object(PORTAL_NAME, "/org/freedesktop/portal/desktop"),
            "org.deskawake.Test",
        )
        interface.TestRespond(dbus.ObjectPath(handle), dbus.UInt32(code))
    finally:
        bus.close()


def _portal_handle(portal) -> str:
    entries = [
        entry
        for entry in read_jsonl(portal.log_path)
        if entry.get("event") == "inhibit"
    ]
    assert entries
    return entries[-1]["handle"]


def test_portal_response_moves_to_error(daemon_factory, tmp_path):
    portal = _start_portal(tmp_path)
    daemon = daemon_factory(
        confirm_delay=0,
        verify_delay=30,
        debounce=30,
        env_extra={
            "FLATPAK_ID": APP_ID,
            "DBUS_SYSTEM_BUS_ADDRESS": MISSING_SYSTEM_BUS,
        },
    )
    try:
        assert daemon.set_active(True) == "on"

        _respond(_portal_handle(portal), code=1)

        assert wait_until(lambda: daemon.state() == "error", timeout=5)
        assert "inhibition" in daemon.last_error()
    finally:
        portal.terminate()


def test_flatpak_recovers_when_portal_returns(daemon_factory, tmp_path):
    portal = _start_portal(tmp_path)
    daemon = daemon_factory(
        confirm_delay=0,
        verify_delay=30,
        debounce=30,
        env_extra={
            "FLATPAK_ID": APP_ID,
            "DBUS_SYSTEM_BUS_ADDRESS": MISSING_SYSTEM_BUS,
        },
    )
    second = None
    try:
        assert daemon.set_active(True) == "on"

        portal.proc.terminate()
        portal.proc.wait(timeout=5)
        assert wait_until(lambda: daemon.state() == "error", timeout=5)

        second = _start_fake(
            FAKE_PORTAL,
            [],
            tmp_path / "portal-2.jsonl",
            [PORTAL_NAME],
            label="fake_portal_2",
        )

        assert wait_until(lambda: daemon.state() == "on", timeout=5)
        assert any(
            entry.get("event") == "inhibit"
            for entry in read_jsonl(second.log_path)
        )
    finally:
        if second is not None:
            second.terminate()
        portal.terminate()
