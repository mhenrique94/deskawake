from __future__ import annotations

import os

from conftest import DBUS_NAME, wait_until


def test_daemon_starts_off_and_registers_name(daemon_factory, control_bus):
    daemon = daemon_factory(confirm_delay=0)

    assert control_bus.name_has_owner(DBUS_NAME) is True
    assert daemon.state() == "off"
    assert daemon.last_error() == ""


def test_daemon_writes_log_at_configured_path(daemon_factory):
    daemon = daemon_factory(confirm_delay=0)

    def log_has_start():
        if not daemon.log_path.exists():
            return False
        return f"pid={daemon.pid}" in daemon.log_path.read_text(encoding="utf-8")

    assert wait_until(log_has_start, timeout=3)


def test_daemon_creates_missing_log_directory(daemon_factory, tmp_path):
    log_path = tmp_path / "estado" / "deskawake" / "daemon.log"
    daemon = daemon_factory(confirm_delay=0, log_path=log_path)

    def log_has_start():
        if not log_path.exists():
            return False
        return f"pid={daemon.pid}" in log_path.read_text(encoding="utf-8")

    assert wait_until(log_has_start, timeout=3)


def test_log_records_error_reason(daemon_factory, fake_screensaver_factory):
    fake = fake_screensaver_factory("--fdo")
    daemon = daemon_factory(confirm_delay=0, verify_delay=30, debounce=30)
    assert daemon.set_active(True) == "on"

    fake.proc.terminate()
    fake.proc.wait(timeout=5)

    assert wait_until(lambda: daemon.state() == "error", timeout=5)
    reason = daemon.last_error()
    assert reason
    assert wait_until(
        lambda: reason in daemon.log_path.read_text(encoding="utf-8"),
        timeout=3,
    )


def test_log_records_repeated_error_reason(daemon_factory):
    daemon = daemon_factory(confirm_delay=0, verify_delay=30, debounce=30)

    assert daemon.set_active(True) == "error"
    reason = daemon.last_error()
    assert reason

    def reason_count():
        return daemon.log_path.read_text(encoding="utf-8").count(reason)

    assert wait_until(lambda: reason_count() >= 1, timeout=3)

    assert daemon.set_active(True) == "error"
    assert wait_until(lambda: reason_count() >= 2, timeout=3)


def test_log_records_systemd_stderr_and_repeated_error(
    daemon_factory, fake_screensaver_factory, tmp_path
):
    fake_screensaver_factory("--fdo")
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    script = fake_bin / "systemd-inhibit"
    script.write_text(
        "#!/bin/sh\necho 'falha forçada do logind' >&2\nexit 1\n",
        encoding="utf-8",
    )
    script.chmod(0o755)
    daemon = daemon_factory(
        confirm_delay=0.2,
        env_extra={"PATH": f"{fake_bin}:{os.environ['PATH']}"},
    )

    assert daemon.set_active(True) == "error"
    assert wait_until(
        lambda: "falha forçada do logind"
        in daemon.log_path.read_text(encoding="utf-8"),
        timeout=3,
    )

    script.write_text(
        "#!/bin/sh\necho 'segunda falha do logind' >&2\nexit 1\n",
        encoding="utf-8",
    )
    assert daemon.set_active(True) == "error"
    assert wait_until(
        lambda: "segunda falha do logind"
        in daemon.log_path.read_text(encoding="utf-8"),
        timeout=3,
    )


def test_log_rotation_creates_backup(daemon_factory):
    daemon = daemon_factory(confirm_delay=0)
    daemon.log_path.write_text("x" * (300 * 1024), encoding="utf-8")
    daemon.quit()
    daemon.wait_exit(timeout=5)

    rotated = daemon.log_path.with_name(daemon.log_path.name + ".1")
    daemon2 = daemon_factory(
        confirm_delay=0,
        log_path=daemon.log_path,
        home=daemon.home,
    )

    assert wait_until(lambda: rotated.exists(), timeout=3)
    assert rotated.stat().st_size > 256 * 1024
    assert daemon2.state() == "off"

    def log_restarted_below_limit():
        if not daemon2.log_path.exists():
            return False
        text = daemon2.log_path.read_text(encoding="utf-8")
        return (
            daemon2.log_path.stat().st_size < 256 * 1024
            and f"pid={daemon2.pid}" in text
        )

    assert wait_until(log_restarted_below_limit, timeout=3)


def test_daemon_survives_unwritable_log_path(daemon_factory, tmp_path):
    directory = tmp_path / "log-como-diretorio"
    directory.mkdir()

    daemon = daemon_factory(confirm_delay=0, log_path=directory)

    assert daemon.state() == "off"
    stderr = daemon.stderr_path.read_text(encoding="utf-8", errors="replace")
    assert stderr != ""


def test_set_active_true_reports_on_and_creates_lock(
    daemon_factory, fake_screensaver_factory, helpers
):
    fake_screensaver_factory("--fdo")
    daemon = daemon_factory(confirm_delay=0, verify_delay=30, debounce=30)

    assert daemon.set_active(True) == "on"
    assert daemon.state() == "on"
    children = helpers.child_pids(daemon.pid)
    assert len(children) == 1
    assert wait_until(
        lambda: children[0] in helpers.inhibit_pids(), timeout=3
    )


def test_set_active_false_reports_off_and_removes_lock(
    daemon_factory, fake_screensaver_factory, helpers
):
    fake_screensaver_factory("--fdo")
    daemon = daemon_factory(confirm_delay=0, verify_delay=30, debounce=30)
    daemon.set_active(True)
    child = helpers.child_pids(daemon.pid)[0]

    assert daemon.set_active(False) == "off"

    assert daemon.state() == "off"
    assert wait_until(lambda: not helpers.pid_exists(child), timeout=3)
    assert child not in helpers.inhibit_pids()


def test_set_active_true_is_idempotent(
    daemon_factory, fake_screensaver_factory, helpers
):
    fake_screensaver_factory("--fdo")
    daemon = daemon_factory(confirm_delay=0, verify_delay=30, debounce=30)
    daemon.set_active(True)
    child = helpers.child_pids(daemon.pid)[0]

    assert daemon.set_active(True) == "on"

    assert helpers.child_pids(daemon.pid) == [child]
    assert daemon.state() == "on"


def test_toggle_matches_set_active_inverse(
    daemon_factory, fake_screensaver_factory
):
    fake_screensaver_factory("--fdo")
    daemon = daemon_factory(confirm_delay=0, verify_delay=30, debounce=30)

    assert daemon.toggle() == "on"
    assert daemon.state() == "on"
    assert daemon.toggle() == "off"
    assert daemon.state() == "off"


def test_state_changed_only_public_states(
    daemon_factory, fake_screensaver_factory, helpers
):
    fake_screensaver_factory("--fdo")
    daemon = daemon_factory(confirm_delay=0, verify_delay=30, debounce=30)

    daemon.set_active(True)
    daemon.set_active(False)

    assert wait_until(lambda: daemon.signals == ["on", "off"], timeout=5)
    assert "activating" not in daemon.signals
    assert "deactivating" not in daemon.signals


def test_get_last_error_empty_when_healthy(
    daemon_factory, fake_screensaver_factory, helpers
):
    fake_screensaver_factory("--fdo")
    daemon = daemon_factory(confirm_delay=0, verify_delay=30, debounce=30)
    daemon.set_active(True)
    daemon.set_active(False)

    assert daemon.last_error() == ""


def test_second_instance_exits_zero(daemon_factory):
    first = daemon_factory(confirm_delay=0)
    second = daemon_factory(
        confirm_delay=0,
        home=first.home,
        wait_ready=False,
    )

    assert second.wait_exit(timeout=5) == 0
    assert first.state() == "off"


def test_name_visible_implies_object_ready(daemon_factory, control_bus):
    daemon = daemon_factory(confirm_delay=0)

    assert control_bus.name_has_owner(DBUS_NAME) is True
    assert daemon.state() == "off"


def test_default_log_path_uses_xdg_state_home(monkeypatch, tmp_path):
    import core.daemon

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))

    assert core.daemon._default_log_path() == (
        tmp_path / "deskawake" / "daemon.log"
    )


def test_daemon_log_lines_are_english(daemon_factory):
    daemon = daemon_factory(confirm_delay=0)

    assert wait_until(
        lambda: "DeskAwake daemon started"
        in daemon.log_path.read_text(encoding="utf-8"),
        timeout=3,
    )

    daemon.quit()
    daemon.wait_exit(timeout=5)

    text = daemon.log_path.read_text(encoding="utf-8")
    assert "DeskAwake daemon stopped" in text
    for portuguese in ("iniciado", "encerrado", "solicitado", "estado público"):
        assert portuguese not in text


def test_daemon_autostart_defaults_to_false(daemon_factory):
    daemon = daemon_factory(confirm_delay=0)

    assert daemon.get_daemon_autostart() is False


def test_set_daemon_autostart_writes_and_removes(daemon_factory):
    daemon = daemon_factory(confirm_delay=0)
    autostart_file = (
        daemon.home / ".config" / "autostart" / "deskawake-daemon.desktop"
    )

    assert daemon.set_daemon_autostart(True) is True
    assert daemon.get_daemon_autostart() is True
    assert autostart_file.is_file()
    assert "--daemon-only" in autostart_file.read_text(encoding="utf-8")

    assert daemon.set_daemon_autostart(False) is False
    assert daemon.get_daemon_autostart() is False
    assert not autostart_file.exists()


def test_autostart_failure_raises_contract_error(daemon_factory):
    import dbus
    import pytest
    from core import identity

    daemon = daemon_factory(confirm_delay=0)
    directory = daemon.home / ".config" / "autostart"
    directory.mkdir(parents=True)
    directory.chmod(0o500)
    try:
        with pytest.raises(dbus.DBusException) as excinfo:
            daemon.set_daemon_autostart(True)
        assert excinfo.value.get_dbus_name() == identity.AUTOSTART_ERROR
    finally:
        directory.chmod(0o700)

    assert daemon.state() == "off"
    assert daemon.get_daemon_autostart() is False


def test_autostart_directory_creation_failure_uses_contract_error(
    daemon_factory, tmp_path
):
    import dbus
    import pytest
    from core import identity

    blocker = tmp_path / "config-file"
    blocker.write_text("x", encoding="utf-8")
    daemon = daemon_factory(
        confirm_delay=0,
        env_extra={"XDG_CONFIG_HOME": str(blocker)},
    )

    with pytest.raises(dbus.DBusException) as excinfo:
        daemon.set_daemon_autostart(True)
    assert excinfo.value.get_dbus_name() == identity.AUTOSTART_ERROR
    assert daemon.state() == "off"
