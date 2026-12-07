from __future__ import annotations

import logging
import logging.handlers
import os
import signal
import sys
from collections.abc import Callable
from pathlib import Path

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop

try:
    import gi

    gi.require_version("GLibUnix", "2.0")
    from gi.repository import GLib, GLibUnix
except (ImportError, ValueError):  # pragma: no cover - ambiente sem PyGObject
    from gi.repository import GLib

    GLibUnix = None

from core import autostart
from core.environment import (
    BACKEND_BUS_NAMES,
    detect_environment,
    is_flatpak,
)
from core.i18n import _
from core.identity import AUTOSTART_ERROR, DBUS_NAME, INTERFACE, OBJECT_PATH
from core.inhibitors import (
    POLICYAGENT_NAME,
    FlatpakInhibit,
    NullInhibit,
    ScreenSaverInhibit,
    SystemdInhibit,
)
from core.paths import app_state_dir
from core.state import StateMachine


def _default_log_path() -> Path:
    return app_state_dir() / "daemon.log"


LOG_MAX_BYTES = 256 * 1024
LOG_BACKUP_COUNT = 1
VERIFY_DELAY = 6.0
DEBOUNCE = 5.0
CONFIRM_DELAY = 0.2
SYSTEMD_CHECK_INTERVAL = 2.0

WATCHED_NAMES = (
    BACKEND_BUS_NAMES["fdo"],
    BACKEND_BUS_NAMES["mate"],
    BACKEND_BUS_NAMES["gsm"],
    POLICYAGENT_NAME,
)

LOG_FORMAT = "%(asctime)s %(levelname)s %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

logger = logging.getLogger("deskawake.daemon")


def _setup_logging(log_path: str | Path) -> None:
    formatter = logging.Formatter(LOG_FORMAT, LOG_DATE_FORMAT)
    try:
        path = Path(log_path).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = logging.handlers.RotatingFileHandler(
            path,
            maxBytes=LOG_MAX_BYTES,
            backupCount=LOG_BACKUP_COUNT,
            encoding="utf-8",
        )
    except OSError as exc:
        logging.basicConfig(
            level=logging.INFO,
            format=LOG_FORMAT,
            datefmt=LOG_DATE_FORMAT,
            stream=sys.stderr,
            force=True,
        )
        logger.warning(
            "could not open the log at %s; using stderr: %s", log_path, exc
        )
        return
    handler.setFormatter(formatter)
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)


class _Service(dbus.service.Object):
    def __init__(self, bus, path, machine, quit_callback) -> None:
        super().__init__(bus, path)
        self._machine = machine
        self._quit_callback = quit_callback

    def _log_repeated_error(self, operation, previous_public, result):
        if result == "error" and previous_public == "error":
            logger.error(
                "%s remained in error: %s",
                operation,
                self._machine.last_error,
            )

    @dbus.service.method(INTERFACE, in_signature="b", out_signature="s")
    def SetActive(self, active):
        active = bool(active)
        logger.info("SetActive(%s) requested", active)
        previous_public = self._machine.public_state
        if active:
            result = self._machine.activate()
        else:
            result = self._machine.deactivate()
        self._log_repeated_error(
            f"SetActive({active})", previous_public, result
        )
        logger.info("SetActive(%s) returned %s", active, result)
        return result

    @dbus.service.method(INTERFACE, in_signature="", out_signature="s")
    def Toggle(self):
        previous_public = self._machine.public_state
        result = self._machine.toggle()
        self._log_repeated_error("Toggle()", previous_public, result)
        logger.info("Toggle() returned %s", result)
        return result

    @dbus.service.method(INTERFACE, in_signature="", out_signature="s")
    def GetState(self):
        return self._machine.public_state

    @dbus.service.method(INTERFACE, in_signature="", out_signature="s")
    def GetLastError(self):
        return self._machine.last_error

    @dbus.service.method(INTERFACE, in_signature="", out_signature="b")
    def GetDaemonAutostart(self):
        return autostart.get_daemon_autostart()

    @dbus.service.method(INTERFACE, in_signature="b", out_signature="b")
    def SetDaemonAutostart(self, enabled):
        enabled = bool(enabled)
        try:
            autostart.set_daemon_autostart(enabled)
        except autostart.AutostartError as exc:
            logger.error("failed to change daemon autostart: %s", exc)
            raise dbus.DBusException(str(exc), name=AUTOSTART_ERROR) from exc
        logger.info("daemon autostart set to %s", enabled)
        return autostart.get_daemon_autostart()

    @dbus.service.method(INTERFACE, in_signature="", out_signature="")
    def Quit(self):
        logger.info("Quit() requested")
        self._quit_callback()

    @dbus.service.signal(INTERFACE, signature="s")
    def StateChanged(self, state):
        return None


def _install_signal_handlers(handler) -> None:
    def install(signum):
        def on_signal():
            return handler(signum)

        if GLibUnix is not None:
            try:
                GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, signum, on_signal)
                return
            except (AttributeError, TypeError):
                pass
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signum, on_signal)

    install(signal.SIGTERM)
    install(signal.SIGINT)


def _ensure_systemd_inhibit(systemd, machine) -> bool:
    if not isinstance(systemd, SystemdInhibit):
        return GLib.SOURCE_CONTINUE
    if machine.public_state != "on" or systemd.alive:
        return GLib.SOURCE_CONTINUE
    logger.warning("systemd-inhibit is not active; restarting")
    try:
        systemd.start()
    except Exception as exc:
        logger.error("failed to restart systemd-inhibit: %s", exc)
    return GLib.SOURCE_CONTINUE


def main(
    *,
    verify_delay: float = VERIFY_DELAY,
    debounce: float = DEBOUNCE,
    confirm_delay: float = CONFIRM_DELAY,
    log_path: str | Path | None = None,
    on_ready: Callable[["dbus.Connection"], None] | None = None,
) -> int:
    _setup_logging(_default_log_path() if log_path is None else log_path)
    logger.info("DeskAwake daemon started (pid=%s, home=%s)", os.getpid(), Path.home())

    DBusGMainLoop(set_as_default=True)
    try:
        bus = dbus.SessionBus()
    except (dbus.DBusException, OSError) as exc:
        logger.error("could not connect to the session bus: %s", exc)
        return 1
    bus.set_exit_on_disconnect(False)

    loop = GLib.MainLoop()
    flatpak_mode = is_flatpak()
    if flatpak_mode:
        systemd = NullInhibit()
        try:
            system_bus = dbus.SystemBus()
        except (dbus.DBusException, OSError, KeyError) as exc:
            logger.info("system bus unavailable for logind: %s", exc)
            system_bus = None
        screen = FlatpakInhibit(
            bus,
            system_bus=system_bus,
            debounce=debounce,
            verify_delay=verify_delay,
        )
        logger.info("Flatpak mode: portal/logind/screen inhibitor chain")
    else:
        systemd = SystemdInhibit(confirm_delay=confirm_delay)
        screen = ScreenSaverInhibit(
            bus, debounce=debounce, verify_delay=verify_delay
        )
    missing_services: set[str] = set()
    bus_dead = False
    service = None

    def on_state_changed(new_state: str) -> None:
        if new_state in ("on", "off"):
            missing_services.clear()
        logger.info("public state: %s", new_state)
        if new_state == "error":
            logger.error("error reason: %s", machine.last_error)
        if service is None:
            return
        try:
            service.StateChanged(new_state)
        except Exception as exc:
            logger.warning("failed to emit StateChanged(%s): %s", new_state, exc)

    machine = StateMachine(
        on_state_changed,
        verify_delay,
        systemd=systemd,
        screen=screen,
    )

    def on_dependency_lost(reason: str) -> None:
        logger.info("dependency lost: %s", reason)
        machine.handle_dependency_lost(reason)

    try:
        screen.set_lost_callback(on_dependency_lost)
    except AttributeError:
        pass

    def finish_without_bus(reason: str) -> None:
        logger.info("%s; shutting down without D-Bus calls", reason)
        machine.handle_session_end()
        GLib.idle_add(loop.quit)

    def request_quit() -> None:
        if bus_dead:
            finish_without_bus("session bus already closed")
            return
        try:
            machine.deactivate()
        except Exception as exc:
            logger.warning("failed to deactivate during shutdown: %s", exc)
        GLib.idle_add(loop.quit)

    service = _Service(bus, OBJECT_PATH, machine, request_quit)

    result = bus.request_name(DBUS_NAME, dbus.bus.NAME_FLAG_DO_NOT_QUEUE)
    if result not in (
        dbus.bus.REQUEST_NAME_REPLY_PRIMARY_OWNER,
        dbus.bus.REQUEST_NAME_REPLY_ALREADY_OWNER,
    ):
        logger.info("instance already active on the bus; exiting this instance")
        return 0

    watched_names = screen.watch_names()

    def on_name_owner_changed(name, old_owner, new_owner):
        if name not in watched_names:
            return
        relevant = screen.relevant_names()
        if new_owner == "" and old_owner != "":
            if name not in relevant:
                logger.info("irrelevant service disappeared: %s", name)
                return
            missing_services.add(name)
            logger.info("relevant service disappeared: %s", name)
            if (
                screen.backend == "gsm"
                and name == BACKEND_BUS_NAMES["gsm"]
                and machine.public_state == "on"
            ):
                finish_without_bus(f"session ended ({name} disappeared)")
                return
            machine.handle_dependency_lost(_("service %s disappeared") % name)
        elif old_owner == "" and new_owner != "":
            if name not in relevant:
                logger.info("irrelevant service returned: %s", name)
                return
            missing_services.discard(name)
            logger.info("relevant service returned: %s", name)
            if not missing_services:
                machine.handle_dependency_returned()

    for name in watched_names:
        bus.add_signal_receiver(
            on_name_owner_changed,
            signal_name="NameOwnerChanged",
            dbus_interface="org.freedesktop.DBus",
            bus_name="org.freedesktop.DBus",
            path="/org/freedesktop/DBus",
            arg0=name,
        )

    def on_disconnected(*_args):
        nonlocal bus_dead
        if bus_dead:
            return
        bus_dead = True
        finish_without_bus("session bus disconnected")

    bus.add_signal_receiver(
        on_disconnected,
        signal_name="Disconnected",
        dbus_interface=dbus.LOCAL_IFACE,
        path=dbus.LOCAL_PATH,
    )

    def on_signal(signum):
        logger.info("shutting down on signal %s", signum)
        if bus_dead:
            finish_without_bus(f"signal {signum}")
            return GLib.SOURCE_REMOVE
        try:
            machine.deactivate()
        finally:
            loop.quit()
        return GLib.SOURCE_REMOVE

    _install_signal_handlers(on_signal)

    GLib.timeout_add(
        int(SYSTEMD_CHECK_INTERVAL * 1000),
        _ensure_systemd_inhibit,
        systemd,
        machine,
    )

    try:
        environment = detect_environment(bus=bus)
        logger.info(
            "environment: desktop=%s session=%s backends=%s",
            environment.desktop,
            environment.session_type,
            environment.backends,
        )
    except Exception as exc:
        logger.warning("failed to detect the environment: %s", exc)

    if on_ready is not None:
        try:
            on_ready(bus)
        except Exception as exc:
            logger.warning("onboarding callback failed: %s", exc)

    try:
        loop.run()
    finally:
        if bus_dead:
            machine.handle_session_end()
        elif machine.public_state != "off":
            try:
                machine.deactivate()
            except Exception as exc:
                logger.warning("failed in the final deactivation: %s", exc)
        logger.info("DeskAwake daemon stopped (pid=%s)", os.getpid())

    return 0
