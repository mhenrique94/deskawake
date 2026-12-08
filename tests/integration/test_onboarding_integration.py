"""Integração dos fluxos de onboarding no barramento privado de testes."""

from __future__ import annotations

import itertools
import os
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

import dbus
import pytest

import conftest
from conftest import REPO_ROOT, _start_fake, read_jsonl, session_bus, wait_until
from dbus_contract import DAEMON_IFACE, DAEMON_NAME, DAEMON_PATH

from core.identity import APP_ID, INSTALL_URL
from core.launcher import (
    FALLBACK_GALLERY_ID,
    FALLBACK_URI_ID,
    PLASMASHELL_NAME,
)
from core.notify import PORTAL_NAME, PORTAL_PATH
from core.onboarding import NOTIFY_KEY_APPLET, NOTIFY_KEY_GALLERY

FAKE_PORTAL = REPO_ROOT / "tests/integration/fakes/fake_portal.py"
FAKE_PLASMASHELL = REPO_ROOT / "tests/integration/fakes/fake_plasmashell.py"

TEST_IFACE = "org.deskawake.Test"

LAUNCHER = REPO_ROOT / "bin" / "deskawake-launch"
CLI = REPO_ROOT / "bin" / "deskawake"
MISSING_SYSTEM_BUS = "unix:path=/nonexistent/deskawake-test-system-bus"

GALLERY_ID = NOTIFY_KEY_GALLERY
GALLERY_FALLBACK_ID = FALLBACK_GALLERY_ID
APPLET_ID = NOTIFY_KEY_APPLET
URI_FALLBACK_ID = FALLBACK_URI_ID


@pytest.fixture(autouse=True)
def _require_private_bus():
    if conftest._use_real_bus:
        pytest.skip("teste de onboarding exige o barramento privado de teste")


@pytest.fixture
def private_bus_address():
    """Garante o barramento privado do conftest e devolve o endereço dele."""
    session_bus().close()
    return os.environ["DBUS_SESSION_BUS_ADDRESS"]


def _name_owned(address: str, name: str) -> bool:
    bus = dbus.bus.BusConnection(address)
    try:
        return bool(bus.name_has_owner(name))
    finally:
        bus.close()


def _terminate(proc) -> None:
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=3)


def _launch_env(
    home: Path,
    address: str,
    *,
    desktop: str = "KDE",
    flatpak: bool = False,
) -> dict[str, str]:
    env = os.environ.copy()
    env["HOME"] = str(home)
    env["XDG_CONFIG_HOME"] = str(home / ".config")
    env["XDG_STATE_HOME"] = str(home / ".local" / "state")
    env["XDG_CURRENT_DESKTOP"] = desktop
    env["XDG_SESSION_TYPE"] = "x11"
    env["DBUS_SESSION_BUS_ADDRESS"] = address
    env.pop("WAYLAND_DISPLAY", None)
    env.pop("FLATPAK_ID", None)
    env.pop("DESKWAKE_FORCE_UI", None)
    if flatpak:
        env["FLATPAK_ID"] = APP_ID
        env["DBUS_SYSTEM_BUS_ADDRESS"] = MISSING_SYSTEM_BUS
    return env


class LauncherProcess:
    def __init__(self, proc, home: Path, address: str):
        self.proc = proc
        self.home = home
        self.address = address

    @property
    def state_dir(self) -> Path:
        return self.home / ".local" / "state" / "deskawake"

    def wait_ready(self, timeout: float = 10.0) -> None:
        try:
            wait_until(
                lambda: _name_owned(self.address, DAEMON_NAME), timeout=timeout
            )
        except Exception:
            if self.proc.poll() is None:
                self.proc.kill()
                self.proc.wait(timeout=3)
            assert False, self.stderr_text()

    def call(self, method: str, *args):
        bus = dbus.bus.BusConnection(self.address)
        try:
            interface = dbus.Interface(
                bus.get_object(DAEMON_NAME, DAEMON_PATH), DAEMON_IFACE
            )
            return getattr(interface, method)(*args)
        finally:
            bus.close()

    def quit(self, timeout: float = 10.0) -> int:
        if self.proc.poll() is None:
            try:
                self.call("Quit")
            except dbus.DBusException:
                pass
        return self.proc.wait(timeout=timeout)

    def stderr_text(self) -> str:
        if self.proc.poll() is None:
            return ""
        if self.proc.stderr is None:
            return ""
        try:
            return self.proc.stderr.read()
        except (OSError, ValueError):
            return ""

    def terminate(self) -> None:
        _terminate(self.proc)
        for stream in (self.proc.stdout, self.proc.stderr):
            if stream is not None:
                stream.close()


@pytest.fixture
def launcher_factory(tmp_path, private_bus_address):
    handles: list[LauncherProcess] = []
    counter = itertools.count(1)

    def start(
        *,
        args=(),
        desktop: str = "KDE",
        flatpak: bool = False,
        home: Path | None = None,
    ) -> LauncherProcess:
        if home is None:
            home = tmp_path / f"home-{next(counter)}"
        home.mkdir(parents=True, exist_ok=True)
        env = _launch_env(
            home, private_bus_address, desktop=desktop, flatpak=flatpak
        )
        proc = subprocess.Popen(
            [sys.executable, str(LAUNCHER), *args],
            cwd=REPO_ROOT,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        handle = LauncherProcess(proc, home, private_bus_address)
        handles.append(handle)
        return handle

    yield start
    for handle in reversed(handles):
        handle.terminate()


@pytest.fixture
def fake_factory(tmp_path):
    handles = []
    counter = itertools.count(1)

    def start(script: Path, name: str, label: str, prefix: str, *flags: str):
        log_path = tmp_path / f"{prefix}-{next(counter)}.jsonl"
        handle = _start_fake(
            script, list(flags), log_path, [name], label=label, timeout=10.0
        )
        handles.append(handle)
        return handle

    yield start
    for handle in reversed(handles):
        handle.terminate()


@pytest.fixture
def portal_factory(fake_factory):
    def start(*flags: str):
        return fake_factory(
            FAKE_PORTAL, PORTAL_NAME, "fake_portal", "portal", *flags
        )

    return start


@pytest.fixture
def plasmashell_factory(fake_factory):
    def start(*flags: str):
        return fake_factory(
            FAKE_PLASMASHELL,
            PLASMASHELL_NAME,
            "fake_plasmashell",
            "plasmashell",
            *flags,
        )

    return start


def _notifications(portal) -> list[dict]:
    return [
        entry
        for entry in read_jsonl(portal.log_path)
        if entry.get("event") == "add_notification"
    ]


def _wait_entry(log_path, event: str, timeout: float = 10.0, **fields):
    def match():
        for entry in read_jsonl(log_path):
            if entry.get("event") != event:
                continue
            if all(entry.get(key) == value for key, value in fields.items()):
                return entry
        return None

    return wait_until(match, timeout=timeout)


def _wait_notification(portal, notification_id: str, timeout: float = 10.0):
    return _wait_entry(
        portal.log_path, "add_notification", timeout, id=notification_id
    )


def _test_call(address: str, method: str, *args):
    bus = dbus.bus.BusConnection(address)
    try:
        interface = dbus.Interface(
            bus.get_object(PORTAL_NAME, PORTAL_PATH), TEST_IFACE
        )
        return getattr(interface, method)(*args)
    finally:
        bus.close()


def _emit_action(address: str, notification_id: str, action: str) -> None:
    _test_call(address, "TestEmitAction", notification_id, action)


def _set_open_uri_failure(address: str, fail: bool = True) -> None:
    _test_call(address, "TestSetOpenUriFailure", dbus.Boolean(fail))


def _actions(notification: dict) -> set[str]:
    return {button["action"] for button in notification.get("buttons", [])}


def _labels(notification: dict) -> set[str]:
    return {button["label"] for button in notification.get("buttons", [])}


def test_kde_native_gallery_action_opens_widget_explorer(
    launcher_factory, portal_factory, plasmashell_factory, private_bus_address
):
    portal = portal_factory()
    shell = plasmashell_factory("--absent")
    launcher = launcher_factory()

    launcher.wait_ready()
    notification = _wait_notification(portal, GALLERY_ID)

    assert _actions(notification) == {"open-gallery", "not-now"}
    assert notification["default_action"] == "open-gallery"
    assert "Open gallery" in _labels(notification)
    assert "Not now" in _labels(notification)

    _emit_action(private_bus_address, GALLERY_ID, "open-gallery")

    _wait_entry(shell.log_path, "toggle_widget_explorer")
    _wait_entry(portal.log_path, "remove_notification", id=GALLERY_ID)
    assert not (launcher.home / ".config" / "autostart").exists()
    assert launcher.quit() == 0


def test_kde_native_notification_is_sent_only_once(
    launcher_factory, portal_factory, plasmashell_factory
):
    portal = portal_factory()
    plasmashell_factory("--absent")
    first = launcher_factory()

    first.wait_ready()
    _wait_notification(portal, GALLERY_ID)
    assert first.quit() == 0
    wait_until(
        lambda: not _name_owned(first.address, DAEMON_NAME), timeout=10.0
    )

    second = launcher_factory(home=first.home)
    second.wait_ready()
    time.sleep(0.5)

    assert len(_notifications(portal)) == 1
    assert second.quit() == 0


def test_kde_native_applet_present_shows_no_notification(
    launcher_factory, portal_factory, plasmashell_factory
):
    portal = portal_factory()
    shell = plasmashell_factory("--present")
    launcher = launcher_factory()

    launcher.wait_ready()
    _wait_entry(shell.log_path, "evaluate_script")
    time.sleep(0.5)

    assert not _notifications(portal)
    assert launcher.quit() == 0


def test_gallery_failure_shows_manual_hint(
    launcher_factory, portal_factory, plasmashell_factory, private_bus_address
):
    portal = portal_factory()
    plasmashell_factory("--absent", "--fail-gallery")
    launcher = launcher_factory()

    launcher.wait_ready()
    _wait_notification(portal, GALLERY_ID)
    _emit_action(private_bus_address, GALLERY_ID, "open-gallery")

    fallback = _wait_notification(portal, GALLERY_FALLBACK_ID)
    assert fallback["body"] == "Open Add Widgets and search for DeskAwake."
    assert fallback["buttons"] == []
    assert launcher.quit() == 0


def test_flatpak_kde_notification_opens_install_url(
    launcher_factory, portal_factory, private_bus_address
):
    portal = portal_factory()
    launcher = launcher_factory(flatpak=True)

    launcher.wait_ready()
    notification = _wait_notification(portal, APPLET_ID)

    assert _actions(notification) == {"open-instructions", "not-now"}
    assert "How to install the applet" in _labels(notification)

    _emit_action(private_bus_address, APPLET_ID, "open-instructions")

    open_uri = _wait_entry(portal.log_path, "open_uri")
    assert open_uri["uri"] == INSTALL_URL
    assert launcher.quit() == 0


def test_flatpak_kde_open_uri_failure_shows_url(
    launcher_factory, portal_factory, private_bus_address
):
    portal = portal_factory()
    launcher = launcher_factory(flatpak=True)

    launcher.wait_ready()
    _wait_notification(portal, APPLET_ID)
    _set_open_uri_failure(private_bus_address)
    _emit_action(private_bus_address, APPLET_ID, "open-instructions")

    _wait_entry(portal.log_path, "remove_notification", id=APPLET_ID)
    fallback = _wait_notification(portal, URI_FALLBACK_ID)
    assert INSTALL_URL in fallback["body"]
    assert launcher.quit() == 0


def test_flatpak_kde_notification_is_sent_only_once(
    launcher_factory, portal_factory
):
    portal = portal_factory()
    first = launcher_factory(flatpak=True)

    first.wait_ready()
    _wait_notification(portal, APPLET_ID)
    assert first.quit() == 0
    wait_until(
        lambda: not _name_owned(first.address, DAEMON_NAME), timeout=10.0
    )

    second = launcher_factory(flatpak=True, home=first.home)
    second.wait_ready()
    time.sleep(0.5)

    assert len(_notifications(portal)) == 1
    assert second.quit() == 0


@pytest.mark.parametrize("flatpak", [False, True])
def test_daemon_only_skips_onboarding(
    launcher_factory, portal_factory, plasmashell_factory, flatpak
):
    portal = portal_factory()
    shell = plasmashell_factory("--absent")
    launcher = launcher_factory(
        args=("--daemon-only",), flatpak=flatpak
    )

    launcher.wait_ready()
    time.sleep(0.5)

    assert not _notifications(portal)
    assert not any(
        entry.get("event") == "evaluate_script"
        for entry in read_jsonl(shell.log_path)
    )
    assert launcher.quit() == 0


def test_second_launch_with_running_daemon_exits_cleanly(
    daemon_factory, launcher_factory, portal_factory, plasmashell_factory
):
    portal = portal_factory()
    shell = plasmashell_factory("--absent")
    daemon = daemon_factory(verify_delay=30, debounce=30, confirm_delay=0)

    launcher = launcher_factory()
    assert launcher.proc.wait(timeout=10.0) == 0

    assert not _notifications(portal)
    assert not any(
        entry.get("event") == "evaluate_script"
        for entry in read_jsonl(shell.log_path)
    )
    assert daemon.state() == "off"


def test_action_after_process_exit_is_ignored(
    launcher_factory, portal_factory, plasmashell_factory, private_bus_address
):
    portal = portal_factory()
    shell = plasmashell_factory("--absent")
    launcher = launcher_factory()

    launcher.wait_ready()
    _wait_notification(portal, GALLERY_ID)
    assert launcher.quit() == 0

    _emit_action(private_bus_address, GALLERY_ID, "open-gallery")
    _wait_entry(portal.log_path, "emit_action", id=GALLERY_ID)
    time.sleep(0.3)

    assert not any(
        entry.get("event") == "toggle_widget_explorer"
        for entry in read_jsonl(shell.log_path)
    )


def test_session_without_portal_keeps_running(
    launcher_factory, plasmashell_factory
):
    plasmashell_factory("--absent")
    launcher = launcher_factory()

    launcher.wait_ready()
    log_path = launcher.state_dir / "daemon.log"
    wait_until(
        lambda: log_path.is_file()
        and "failed to send the notification" in log_path.read_text(
            encoding="utf-8"
        ),
        timeout=10.0,
    )

    assert launcher.call("GetState") == "off"
    assert launcher.quit() == 0


# --- Ativação D-Bus a partir do arquivo .service ------------------------------


class _ActivationBus:
    def __init__(self, proc, address, stderr_file=None):
        self.proc = proc
        self.address = address
        self.stderr_file = stderr_file

    def terminate(self) -> None:
        _terminate(self.proc)
        if self.proc.stdout is not None:
            self.proc.stdout.close()
        if self.stderr_file is not None and not self.stderr_file.closed:
            self.stderr_file.close()


def _start_activation_bus(
    tmp_path, home: Path, *, with_service: bool
) -> _ActivationBus:
    tmp_path.mkdir(parents=True, exist_ok=True)
    services = tmp_path / "services"
    services.mkdir(parents=True, exist_ok=True)
    os.chmod(services, 0o755)
    if with_service:
        _write_service_file(services)
    config = tmp_path / "activation-bus.conf"
    config.write_text(
        "<!DOCTYPE busconfig PUBLIC "
        '"-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN"\n'
        ' "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">\n'
        "<busconfig>\n"
        "  <type>session</type>\n"
        "  <listen>unix:tmpdir=/tmp</listen>\n"
        "  <auth>EXTERNAL</auth>\n"
        f"  <servicedir>{services}</servicedir>\n"
        '  <policy context="default">\n'
        '    <allow send_destination="*" eavesdrop="true"/>\n'
        '    <allow eavesdrop="true"/>\n'
        '    <allow own="*"/>\n'
        "  </policy>\n"
        "</busconfig>\n",
        encoding="utf-8",
    )
    env = _launch_env(home, address="", desktop="KDE")
    env.pop("DBUS_SESSION_BUS_ADDRESS", None)
    stderr_path = tmp_path / "activation-bus.stderr"
    stderr_file = open(stderr_path, "w", encoding="utf-8")
    proc = subprocess.Popen(
        [
            "dbus-daemon",
            "--nofork",
            f"--config-file={config}",
            "--print-address",
        ],
        stdout=subprocess.PIPE,
        stderr=stderr_file,
        text=True,
        env=env,
    )
    address = (proc.stdout.readline() or "").strip()
    assert address, "dbus-daemon de ativação não informou o endereço"
    return _ActivationBus(proc, address, stderr_file)


def _write_service_file(services: Path) -> None:
    command = " ".join(
        shlex.quote(part) for part in (sys.executable, str(CLI), "daemon")
    )
    service = services / f"{DAEMON_NAME}.service"
    service.write_text(
        "[D-BUS Service]\n"
        f"Name={DAEMON_NAME}\n"
        f"Exec={command}\n",
        encoding="utf-8",
    )
    os.chmod(service, 0o644)


def test_service_activation_starts_daemon_and_reports_state(tmp_path):
    if shutil.which("dbus-daemon") is None:
        pytest.skip("teste de ativação requer dbus-daemon")
    home = tmp_path / "home"
    home.mkdir()

    bus = _start_activation_bus(
        tmp_path / "with-service", home, with_service=True
    )
    try:
        connection = dbus.bus.BusConnection(bus.address)
        try:
            interface = dbus.Interface(
                connection.get_object(
                    DAEMON_NAME, DAEMON_PATH, introspect=False
                ),
                DAEMON_IFACE,
            )
            assert str(interface.GetState()) == "off"
            wait_until(
                lambda: _name_owned(bus.address, DAEMON_NAME), timeout=10.0
            )
            interface.Quit()
        finally:
            connection.close()

        wait_until(
            lambda: not _name_owned(bus.address, DAEMON_NAME), timeout=10.0
        )
    finally:
        bus.terminate()

    without = _start_activation_bus(
        tmp_path / "without-service", home, with_service=False
    )
    try:
        connection = dbus.bus.BusConnection(without.address)
        try:
            with pytest.raises(dbus.DBusException) as excinfo:
                interface = dbus.Interface(
                    connection.get_object(
                        DAEMON_NAME, DAEMON_PATH, introspect=False
                    ),
                    DAEMON_IFACE,
                )
                interface.GetState()
        finally:
            connection.close()

        assert "ServiceUnknown" in str(excinfo.value)
    finally:
        without.terminate()
