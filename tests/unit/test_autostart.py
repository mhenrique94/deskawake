from __future__ import annotations

import configparser
import os
from pathlib import Path

import pytest

import core.autostart as autostart
from core import identity


def _parse(path: Path) -> configparser.ConfigParser:
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    parser.read_string(path.read_text(encoding="utf-8"))
    return parser


def test_launcher_path_is_repo_bin():
    expected = Path(autostart.__file__).resolve().parent.parent / "bin/deskawake-launch"

    assert autostart.launcher_path() == expected


def test_native_dir_uses_xdg_config_home(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))

    assert autostart.autostart_dir(flatpak=False) == tmp_path / "cfg" / "autostart"


def test_native_dir_falls_back_to_home(monkeypatch, tmp_path):
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))

    assert autostart.autostart_dir(flatpak=False) == (
        tmp_path / "home" / ".config" / "autostart"
    )


def test_flatpak_dir_is_host_config(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "sandbox"))
    monkeypatch.setenv("HOME", str(tmp_path / "host"))

    assert autostart.autostart_dir(flatpak=True) == (
        tmp_path / "host" / ".config" / "autostart"
    )


def test_flatpak_none_resolves_at_call_time(monkeypatch):
    calls = []

    def fake_is_flatpak():
        calls.append(True)
        return True

    monkeypatch.setattr(autostart, "is_flatpak", fake_is_flatpak)

    autostart.autostart_dir()
    autostart.autostart_dir()

    assert calls == [True, True]


def test_native_exec_lines():
    launcher = str(autostart.launcher_path())

    assert autostart.daemon_exec(flatpak=False) == f"{launcher} --daemon-only"
    assert autostart.widget_exec(flatpak=False) == launcher


def test_flatpak_exec_lines():
    assert autostart.daemon_exec(flatpak=True) == (
        "flatpak run --command=deskawake-launch "
        "br.com.manivasoftware.DeskAwake --daemon-only"
    )
    assert autostart.widget_exec(flatpak=True) == (
        f"flatpak run {identity.APP_ID}"
    )


def test_exec_line_quotes_paths_with_spaces(monkeypatch, tmp_path):
    spaced = tmp_path / "with space" / "deskawake-launch"
    monkeypatch.setattr(autostart, "launcher_path", lambda: spaced)

    assert autostart.daemon_exec(flatpak=False) == f'"{spaced}" --daemon-only'
    assert autostart.widget_exec(flatpak=False) == f'"{spaced}"'


def test_set_daemon_autostart_writes_desktop_file(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))

    autostart.set_daemon_autostart(True, flatpak=False)

    path = tmp_path / "autostart" / identity.AUTOSTART_DAEMON
    assert path.is_file()
    entry = _parse(path)["Desktop Entry"]
    assert entry["Type"] == "Application"
    assert entry["Name"] == "DeskAwake Daemon"
    assert entry["Name[pt_BR]"] == "Daemon do DeskAwake"
    assert entry["Exec"] == autostart.daemon_exec(flatpak=False)
    assert entry["Terminal"] == "false"
    assert entry["NoDisplay"] == "true"
    assert entry["X-GNOME-Autostart-enabled"] == "true"
    assert autostart.get_daemon_autostart(flatpak=False) is True


def test_set_widget_autostart_writes_desktop_file(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))

    autostart.set_widget_autostart(True, flatpak=False)

    path = tmp_path / "autostart" / identity.AUTOSTART_WIDGET
    entry = _parse(path)["Desktop Entry"]
    assert entry["OnlyShowIn"] == "MATE;"
    assert entry["Exec"] == autostart.widget_exec(flatpak=False)
    assert autostart.get_widget_autostart(flatpak=False) is True


def test_disable_removes_file(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    autostart.set_daemon_autostart(True, flatpak=False)
    autostart.set_widget_autostart(True, flatpak=False)

    autostart.set_daemon_autostart(False, flatpak=False)
    autostart.set_widget_autostart(False, flatpak=False)

    assert not (tmp_path / "autostart" / identity.AUTOSTART_DAEMON).exists()
    assert not (tmp_path / "autostart" / identity.AUTOSTART_WIDGET).exists()
    assert autostart.get_daemon_autostart(flatpak=False) is False


def test_atomic_write_leaves_no_temporary(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))

    autostart.set_daemon_autostart(True, flatpak=False)

    directory = tmp_path / "autostart"
    assert list(directory.glob("*.tmp")) == []


def test_is_enabled_hidden_true(tmp_path):
    path = tmp_path / "entry.desktop"
    path.write_text(
        "[Desktop Entry]\nType=Application\nHidden=true\n",
        encoding="utf-8",
    )

    assert autostart.is_enabled(path) is False


def test_is_enabled_gnome_disabled(tmp_path):
    path = tmp_path / "entry.desktop"
    path.write_text(
        "[Desktop Entry]\nType=Application\nX-GNOME-Autostart-enabled=false\n",
        encoding="utf-8",
    )

    assert autostart.is_enabled(path) is False


def test_is_enabled_missing_file(tmp_path):
    assert autostart.is_enabled(tmp_path / "missing.desktop") is False


def test_is_enabled_plain_entry(tmp_path):
    path = tmp_path / "entry.desktop"
    path.write_text("[Desktop Entry]\nType=Application\n", encoding="utf-8")

    assert autostart.is_enabled(path) is True


def test_permission_error_becomes_autostart_error(monkeypatch, tmp_path):
    directory = tmp_path / "autostart"
    directory.mkdir()
    directory.chmod(0o500)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))

    try:
        with pytest.raises(autostart.AutostartError):
            autostart.set_daemon_autostart(True, flatpak=False)
    finally:
        directory.chmod(0o700)


def test_disable_permission_error_becomes_autostart_error(
    monkeypatch, tmp_path
):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    autostart.set_daemon_autostart(True, flatpak=False)
    path = tmp_path / "autostart" / identity.AUTOSTART_DAEMON
    path.parent.chmod(0o500)

    def failing_unlink(*args, **kwargs):
        raise PermissionError("somente leitura")

    try:
        monkeypatch.setattr(Path, "unlink", failing_unlink)
        with pytest.raises(autostart.AutostartError):
            autostart.set_daemon_autostart(False, flatpak=False)
    finally:
        path.parent.chmod(0o700)


def test_autostart_error_is_runtime_error():
    assert issubclass(autostart.AutostartError, RuntimeError)


def test_parent_creation_failure_becomes_autostart_error(monkeypatch, tmp_path):
    blocker = tmp_path / "not-a-directory"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(blocker))

    with pytest.raises(autostart.AutostartError):
        autostart.set_daemon_autostart(True, flatpak=False)
