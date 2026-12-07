from __future__ import annotations

import ctypes
import logging
import os
import signal
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass

import dbus

from core.environment import BACKEND_BUS_NAMES
from core.i18n import _

logger = logging.getLogger(__name__)

BACKENDS = ("fdo", "mate", "gsm")

PORTAL_NAME = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"
PORTAL_IFACE = "org.freedesktop.portal.Inhibit"
PORTAL_REQUEST_IFACE = "org.freedesktop.portal.Request"
PORTAL_IDLE_FLAG = 8

LOGIN1_NAME = "org.freedesktop.login1"
LOGIN1_PATH = "/org/freedesktop/login1"
LOGIN1_IFACE = "org.freedesktop.login1.Manager"

POLICYAGENT_NAME = BACKEND_BUS_NAMES["policyagent"]
POLICYAGENT_PATH = "/org/kde/Solid/PowerManagement/PolicyAgent"
POLICYAGENT_IFACE = "org.kde.Solid.PowerManagement.PolicyAgent"
GSM_IDLE_FLAG = 8
POLICYAGENT_CHANGE_SCREEN_SETTINGS = 4
POLICYAGENT_ACTIVE_MASK = 3


def _plain_inhibit_args(who: str, why: str) -> tuple[str, str]:
    return (who, why)


def _gsm_inhibit_args(who: str, why: str):
    return (who, dbus.UInt32(0), why, dbus.UInt32(GSM_IDLE_FLAG))


@dataclass(frozen=True)
class Backend:
    name: str
    bus_name: str
    path: str
    iface: str
    inhibit_args: Callable[[str, str], tuple]
    release_member: str


@dataclass(frozen=True)
class Inhibition:
    backend: Backend
    cookie: int


BACKEND_SPECS: dict[str, Backend] = {
    "fdo": Backend(
        "fdo",
        BACKEND_BUS_NAMES["fdo"],
        "/org/freedesktop/ScreenSaver",
        "org.freedesktop.ScreenSaver",
        _plain_inhibit_args,
        "UnInhibit",
    ),
    "mate": Backend(
        "mate",
        BACKEND_BUS_NAMES["mate"],
        "/org/mate/ScreenSaver",
        "org.mate.ScreenSaver",
        _plain_inhibit_args,
        "UnInhibit",
    ),
    "gsm": Backend(
        "gsm",
        BACKEND_BUS_NAMES["gsm"],
        "/org/gnome/SessionManager",
        "org.gnome.SessionManager",
        _gsm_inhibit_args,
        "Uninhibit",
    ),
}

# Erros que significam "o mecanismo não existe", não falha de transporte.
_UNKNOWN_ERRORS = frozenset(
    {
        "org.freedesktop.DBus.Error.UnknownMethod",
        "org.freedesktop.DBus.Error.UnknownInterface",
        "org.freedesktop.DBus.Error.UnknownProperty",
        "org.freedesktop.DBus.Error.InvalidArgs",
    }
)


class InhibitError(RuntimeError):
    """Falha ao iniciar ou manter um inibidor."""


def _pdeathsig() -> None:
    """Mata o filho quando o daemon morrer (executado antes do exec)."""
    try:
        libc = ctypes.CDLL(None, use_errno=True)
        libc.prctl(1, signal.SIGTERM)  # PR_SET_PDEATHSIG
    except Exception:
        pass
    if os.getppid() == 1:
        os._exit(1)


def _is_unknown_error(exc: BaseException) -> bool:
    get_name = getattr(exc, "get_dbus_name", None)
    if get_name is None:
        return False
    try:
        return get_name() in _UNKNOWN_ERRORS
    except Exception:
        return False


class NullInhibit:
    """Backstop inerte para o modo Flatpak (sem systemd-inhibit no sandbox)."""

    alive = False
    pid = None

    def start(self) -> None:
        return None

    def stop(self) -> None:
        return None


class PortalInhibit:
    """Inibição de ociosidade pelo portal ``org.freedesktop.portal.Inhibit``."""

    backend = "portal"
    path = PORTAL_PATH
    cookie = None
    needs_verification = True

    def __init__(
        self,
        bus,
        *,
        who: str = "DeskAwake",
        reason: str = "DeskAwake active",
    ) -> None:
        self._bus = bus
        self.who = who
        self.reason = reason
        self._handle = None
        self._lost_callback: Callable[[str], None] | None = None
        self._watching = False
        self._releasing = False
        self._ever_acquired = False

    @property
    def handle(self):
        return self._handle

    def _call(self, name: str, path: str, iface: str, member: str, *args):
        interface = dbus.Interface(self._bus.get_object(name, path), iface)
        return getattr(interface, member)(*args)

    def _has_owner(self) -> bool:
        try:
            return bool(self._bus.name_has_owner(PORTAL_NAME))
        except Exception:
            return False

    def acquire(self) -> None:
        if not self._has_owner():
            raise InhibitError(_("portal is not available"))
        self._handle = self._call(
            PORTAL_NAME,
            PORTAL_PATH,
            PORTAL_IFACE,
            "Inhibit",
            "",
            dbus.UInt32(PORTAL_IDLE_FLAG),
            {"reason": self.reason},
        )
        self._ever_acquired = True
        self._watch_response()
        logger.info("portal inhibitor acquired: %s", self._handle)

    def _watch_response(self) -> None:
        if self._watching or self._handle is None:
            return
        try:
            self._bus.add_signal_receiver(
                self._on_response,
                signal_name="Response",
                dbus_interface=PORTAL_REQUEST_IFACE,
                path=self._handle,
            )
            self._watching = True
        except Exception as exc:
            logger.warning("failed to watch the portal response: %s", exc)

    def _on_response(self, response, results) -> None:
        if self._releasing:
            return
        logger.warning(
            "portal request %s ended with response %s", self._handle, response
        )
        callback = self._lost_callback
        if callback is not None:
            callback(_("the desktop ended the inhibition"))

    def confirm(self) -> bool:
        return self._handle is not None and self._has_owner()

    def release(self) -> None:
        handle = self._handle
        if handle is None:
            return
        self._releasing = True
        try:
            self._call(
                PORTAL_NAME, handle, PORTAL_REQUEST_IFACE, "Close"
            )
        except (dbus.DBusException, OSError) as exc:
            logger.warning("failed to close portal request %s: %s", handle, exc)
        finally:
            self._unwatch_response()
            self._handle = None
            self._releasing = False

    def _unwatch_response(self) -> None:
        if not self._watching:
            return
        try:
            self._bus.remove_signal_receiver(
                self._on_response,
                signal_name="Response",
                dbus_interface=PORTAL_REQUEST_IFACE,
                path=self._handle,
            )
        except Exception as exc:
            logger.warning("failed to stop watching the portal response: %s", exc)
        finally:
            self._watching = False

    def relevant_names(self) -> set[str]:
        if self._handle is not None or self._ever_acquired:
            return {PORTAL_NAME}
        return set()

    def watch_names(self) -> frozenset[str]:
        return frozenset({PORTAL_NAME})

    def set_lost_callback(self, callback: Callable[[str], None]) -> None:
        self._lost_callback = callback


class SystemdInhibit:
    """Backstop de ociosidade via `systemd-inhibit --what=idle`."""

    def __init__(
        self,
        reason: str = "DeskAwake active",
        who: str = "DeskAwake",
        confirm_delay: float = 0.2,
    ) -> None:
        self.reason = reason
        self.who = who
        self.confirm_delay = confirm_delay
        self._proc: subprocess.Popen | None = None

    def _build_command(self) -> list[str]:
        return [
            "systemd-inhibit",
            "--what=idle",
            "--mode=block",
            f"--who={self.who}",
            f"--why={self.reason}",
            "sleep",
            "infinity",
        ]

    def start(self) -> None:
        if self.alive:
            return
        if self._proc is not None:
            self.stop()

        try:
            proc = subprocess.Popen(
                self._build_command(),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                start_new_session=True,
                preexec_fn=_pdeathsig,
            )
        except (FileNotFoundError, OSError) as exc:
            raise InhibitError(
                f"{_('could not start systemd-inhibit')}: {exc}"
            ) from exc

        if self.confirm_delay:
            time.sleep(self.confirm_delay)

        exit_code = proc.poll()
        if exit_code is not None:
            stderr = b""
            try:
                try:
                    _stdout, stderr = proc.communicate(timeout=1)
                except subprocess.TimeoutExpired:
                    pass
            finally:
                self._close_pipe(proc)
            detail = stderr.decode(errors="replace").strip() if stderr else ""
            if detail:
                logger.error("systemd-inhibit exited: %s", detail)
                raise InhibitError(f"{_('systemd-inhibit exited')}: {detail}")
            logger.error(
                "systemd-inhibit exited with code %s before inhibiting",
                exit_code,
            )
            raise InhibitError(
                _("systemd-inhibit exited with code %s before inhibiting")
                % exit_code
            )

        self._proc = proc

    def stop(self) -> None:
        proc = self._proc
        if proc is None:
            return

        try:
            if proc.poll() is None:
                self._killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    self._killpg(proc.pid, signal.SIGKILL)
                    try:
                        proc.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        pass
            else:
                self._log_dead_stderr(proc)
                try:
                    proc.wait(timeout=2)
                except (subprocess.TimeoutExpired, ChildProcessError):
                    pass
                # O filho `sleep` pode ter sobrevivido ao systemd-inhibit.
                self._killpg(proc.pid, signal.SIGTERM)
        finally:
            self._close_pipe(proc)
            self._proc = None

    @staticmethod
    def _log_dead_stderr(proc) -> None:
        try:
            _, stderr = proc.communicate(timeout=1)
        except (subprocess.TimeoutExpired, OSError, ValueError):
            return
        detail = stderr.decode(errors="replace").strip() if stderr else ""
        if detail:
            logger.error("systemd-inhibit exited: %s", detail)

    @staticmethod
    def _killpg(pid: int, sig: int) -> None:
        try:
            os.killpg(pid, sig)
        except (ProcessLookupError, PermissionError):
            pass

    @staticmethod
    def _close_pipe(proc) -> None:
        stream = getattr(proc, "stderr", None)
        if stream is None:
            return
        try:
            stream.close()
        except Exception:
            pass

    @property
    def alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    @property
    def pid(self) -> int | None:
        return self._proc.pid if self._proc is not None else None


WATCHED_NAMES = (
    BACKEND_BUS_NAMES["fdo"],
    BACKEND_BUS_NAMES["mate"],
    BACKEND_BUS_NAMES["gsm"],
    POLICYAGENT_NAME,
)


class Login1Inhibit:
    """Inibição de idle pelo ``org.freedesktop.login1.Manager.Inhibit``."""

    backend = "logind"
    path = LOGIN1_PATH
    cookie = None
    needs_verification = True

    def __init__(
        self,
        bus,
        *,
        who: str = "DeskAwake",
        reason: str = "DeskAwake active",
    ) -> None:
        self._bus = bus
        self.who = who
        self.reason = reason
        self._fd: int | None = None

    @property
    def fd(self) -> int | None:
        return self._fd

    def _call(self, member: str, *args):
        interface = dbus.Interface(
            self._bus.get_object(LOGIN1_NAME, LOGIN1_PATH), LOGIN1_IFACE
        )
        return getattr(interface, member)(*args)

    def _has_owner(self) -> bool:
        try:
            return bool(self._bus.name_has_owner(LOGIN1_NAME))
        except Exception:
            return False

    def acquire(self) -> None:
        if not self._has_owner():
            raise InhibitError(_("logind is not available"))
        result = self._call(
            "Inhibit", "idle", self.who, self.reason, "block"
        )
        take = getattr(result, "take", None)
        self._fd = int(take()) if callable(take) else int(result)
        logger.info("logind inhibitor acquired (fd=%s)", self._fd)

    def confirm(self) -> bool:
        if self._fd is None:
            return False
        try:
            os.fstat(self._fd)
        except OSError:
            return False
        return True

    def release(self) -> None:
        fd = self._fd
        self._fd = None
        if fd is None:
            return
        try:
            os.close(fd)
        except OSError:
            pass

    def relevant_names(self) -> set[str]:
        return set()

    def watch_names(self) -> frozenset[str]:
        return frozenset()

    def set_lost_callback(self, callback: Callable[[str], None]) -> None:
        return None


class FlatpakInhibit:
    """Facade portal -> logind -> telas usada dentro do sandbox Flatpak."""

    def __init__(
        self,
        bus,
        *,
        system_bus=None,
        screen=None,
        who: str = "DeskAwake",
        reason: str = "DeskAwake active",
        debounce: float = 5.0,
        verify_delay: float = 6.0,
    ) -> None:
        self._bus = bus
        self._portal = PortalInhibit(bus, who=who, reason=reason)
        self._logind = Login1Inhibit(
            system_bus if system_bus is not None else bus,
            who=who,
            reason=reason,
        )
        self._screen = (
            screen
            if screen is not None
            else ScreenSaverInhibit(
                bus, debounce=debounce, verify_delay=verify_delay
            )
        )
        self._active = None

    @property
    def backend(self) -> str | None:
        return self._active.backend if self._active is not None else None

    @property
    def path(self) -> str | None:
        return self._active.path if self._active is not None else None

    @property
    def cookie(self) -> int | None:
        if self._active is None:
            return None
        return self._active.cookie

    @property
    def needs_verification(self) -> bool:
        return (
            self._active.needs_verification
            if self._active is not None
            else False
        )

    def acquire(self) -> None:
        if self._active is not None:
            self.release()
        reasons: list[str] = []
        for candidate in (self._portal, self._logind, self._screen):
            try:
                candidate.acquire()
            except Exception as exc:
                logger.info(
                    "flatpak backend %s failed: %s",
                    candidate.backend,
                    exc,
                )
                reasons.append(f"{candidate.backend}={exc}")
                continue
            self._active = candidate
            logger.info("flatpak inhibitor backend: %s", candidate.backend)
            return
        logger.error(
            "no Flatpak inhibitor backend available: %s", "; ".join(reasons)
        )
        raise InhibitError(_("no Flatpak inhibitor backend available"))

    def confirm(self) -> bool:
        if self._active is None:
            return False
        return bool(self._active.confirm())

    def release(self) -> None:
        if self._active is None:
            return
        self._active.release()

    def relevant_names(self) -> set[str]:
        if self._active is None:
            return set()
        return self._active.relevant_names()

    def watch_names(self) -> frozenset[str]:
        return self._portal.watch_names() | self._screen.watch_names()

    def set_lost_callback(self, callback: Callable[[str], None]) -> None:
        self._portal.set_lost_callback(callback)


class ScreenSaverInhibit:
    """Inibidor de tela na cadeia FDO -> MATE -> GSM, na conexão recebida."""

    def __init__(
        self,
        bus,
        *,
        who: str = "deskawake",
        why: str = "DeskAwake active",
        debounce: float = 5.0,
        verify_delay: float = 6.0,
    ) -> None:
        self._bus = bus
        self.who = who
        self.why = why
        self.debounce = debounce
        self.verify_delay = verify_delay
        self._inhibition: Inhibition | None = None
        self._last_backend: Backend | None = None
        self._acquired_at: float = 0.0

    @property
    def backend(self) -> str | None:
        backend = self._current_backend()
        return backend.name if backend is not None else None

    @property
    def path(self) -> str | None:
        backend = self._current_backend()
        return backend.path if backend is not None else None

    @property
    def cookie(self) -> int | None:
        if self._inhibition is None:
            return None
        return self._inhibition.cookie

    def acquire(self) -> None:
        if self._inhibition is not None:
            self.release()
        self._inhibition = None
        self._last_backend = None
        self._acquired_at = 0.0
        reasons: list[str] = []

        for name in BACKENDS:
            backend = BACKEND_SPECS[name]
            if not self._has_owner(backend.bus_name):
                reasons.append(f"{backend.name}=sem dono")
                continue

            cookie = None
            try:
                cookie = self._inhibit(backend)
                if backend.name == "mate" and not self._confirm_mate():
                    self._try_release(Inhibition(backend, cookie))
                    reasons.append("mate=não confirmou o proxy GSM")
                    continue
                if backend.name == "gsm" and not self._confirm_gsm():
                    self._try_release(Inhibition(backend, cookie))
                    reasons.append("gsm=não confirmou IsInhibited(8)")
                    continue
            except Exception as exc:
                if cookie is not None:
                    self._try_release(Inhibition(backend, cookie))
                logger.info("backend %s failed to inhibit: %s", backend.name, exc)
                reasons.append(f"{backend.name}={exc}")
                continue

            self._inhibition = Inhibition(backend, cookie)
            self._last_backend = backend
            self._acquired_at = time.monotonic()
            logger.info("screen backend acquired: %s", backend.name)
            return

        logger.error("no screen inhibitor backend available: %s", "; ".join(reasons))
        raise InhibitError(_("no screen inhibitor backend available"))

    def confirm(self) -> bool:
        if self._inhibition is None:
            return False
        try:
            if self.backend == "mate":
                return self._confirm_mate()
            if self.backend == "gsm":
                return self._confirm_gsm()
            return self._confirm_fdo()
        except Exception as exc:
            logger.warning("failed to confirm backend %s: %s", self.backend, exc)
            return False

    def release(self) -> None:
        inhibition = self._inhibition
        if inhibition is None:
            return
        try:
            self._try_release(inhibition)
        finally:
            self._inhibition = None

    @property
    def needs_verification(self) -> bool:
        try:
            return self.backend == "fdo" and self._has_owner(POLICYAGENT_NAME)
        except Exception:
            return False

    def relevant_names(self) -> set[str]:
        if self.backend == "fdo":
            return {
                BACKEND_SPECS["fdo"].bus_name,
                POLICYAGENT_NAME,
            }
        if self.backend == "mate":
            return {
                BACKEND_SPECS["mate"].bus_name,
                BACKEND_SPECS["gsm"].bus_name,
            }
        if self.backend == "gsm":
            return {BACKEND_SPECS["gsm"].bus_name}
        return set()

    def watch_names(self) -> frozenset[str]:
        return frozenset(WATCHED_NAMES)

    def set_lost_callback(self, callback: Callable[[str], None]) -> None:
        return None

    # --- internos ---------------------------------------------------------

    def _current_backend(self) -> Backend | None:
        if self._inhibition is not None:
            return self._inhibition.backend
        return self._last_backend

    def _has_owner(self, name: str) -> bool:
        try:
            return bool(self._bus.name_has_owner(name))
        except Exception:
            return False

    def _call(self, name: str, path: str, iface: str, member: str, *args):
        interface = dbus.Interface(self._bus.get_object(name, path), iface)
        return getattr(interface, member)(*args)

    def _call_backend(self, backend: Backend, member: str, *args):
        return self._call(
            backend.bus_name, backend.path, backend.iface, member, *args
        )

    def _inhibit(self, backend: Backend) -> int:
        cookie = self._call_backend(
            backend, "Inhibit", *backend.inhibit_args(self.who, self.why)
        )
        return int(cookie)

    def _try_release(self, inhibition: Inhibition) -> None:
        try:
            self._call_backend(
                inhibition.backend,
                inhibition.backend.release_member,
                dbus.UInt32(inhibition.cookie),
            )
        except (dbus.DBusException, OSError) as exc:
            logger.warning(
                "failed to release cookie %s: %s", inhibition.cookie, exc
            )

    def _confirm_mate(self) -> bool:
        inhibitors = self._call_backend(
            BACKEND_SPECS["mate"], "GetInhibitors"
        )
        marker = f'Application="{self.who}"'
        if not any(marker in str(item) for item in inhibitors):
            return False
        if self._has_owner(BACKEND_SPECS["gsm"].bus_name):
            return bool(
                self._call_backend(
                    BACKEND_SPECS["gsm"],
                    "IsInhibited",
                    dbus.UInt32(GSM_IDLE_FLAG),
                )
            )
        return True

    def _confirm_gsm(self) -> bool:
        return bool(
            self._call_backend(
                BACKEND_SPECS["gsm"],
                "IsInhibited",
                dbus.UInt32(GSM_IDLE_FLAG),
            )
        )

    def _confirm_fdo(self) -> bool:
        if not self._has_owner(POLICYAGENT_NAME):
            return True
        if (
            self._acquired_at
            and time.monotonic() - self._acquired_at < self.debounce
        ):
            return True

        active_available = False
        try:
            props = dbus.Interface(
                self._bus.get_object(POLICYAGENT_NAME, POLICYAGENT_PATH),
                dbus.PROPERTIES_IFACE,
            )
            value = props.Get(POLICYAGENT_IFACE, "ActiveInhibitions")
        except dbus.DBusException as exc:
            if not _is_unknown_error(exc):
                logger.warning("PolicyAgent unavailable for confirmation: %s", exc)
                return False
        except Exception as exc:
            logger.warning("PolicyAgent unavailable for confirmation: %s", exc)
            return False
        else:
            active_available = True
            if self._active_inhibitions_has_us(value):
                return True

        try:
            inhibited = self._call(
                POLICYAGENT_NAME,
                POLICYAGENT_PATH,
                POLICYAGENT_IFACE,
                "HasInhibition",
                dbus.UInt32(POLICYAGENT_CHANGE_SCREEN_SETTINGS),
            )
        except dbus.DBusException as exc:
            if not _is_unknown_error(exc):
                logger.warning("PolicyAgent unavailable for confirmation: %s", exc)
                return False
            if active_available:
                return False
            logger.warning(
                "PowerDevil without ActiveInhibitions/HasInhibition; "
                "accepting the ScreenSaver cookie as confirmation"
            )
            return True
        except Exception as exc:
            logger.warning("PolicyAgent unavailable for confirmation: %s", exc)
            return False

        return bool(inhibited)

    def _active_inhibitions_has_us(self, value) -> bool:
        try:
            entries = list(value)
        except TypeError:
            return False
        for entry in entries:
            try:
                values = list(entry)
            except TypeError:
                continue
            if len(values) < 3:
                continue
            who = str(values[1])
            why = str(values[2])
            try:
                flags = int(values[-1])
            except (TypeError, ValueError):
                continue
            if (
                who == self.who
                and why == self.why
                and (flags & POLICYAGENT_ACTIVE_MASK) == POLICYAGENT_ACTIVE_MASK
            ):
                return True
        return False
