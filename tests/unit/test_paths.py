from __future__ import annotations

from pathlib import Path

import pytest

from core.paths import app_state_dir, xdg_config_home, xdg_data_home, xdg_state_home


@pytest.mark.parametrize(
    ("function", "variable", "fallback"),
    [
        (xdg_config_home, "XDG_CONFIG_HOME", ".config"),
        (xdg_state_home, "XDG_STATE_HOME", ".local/state"),
        (xdg_data_home, "XDG_DATA_HOME", ".local/share"),
    ],
)
def test_absolute_xdg_path_wins(function, variable, fallback, tmp_path):
    home = tmp_path / "home"
    custom = tmp_path / "custom"

    result = function({"HOME": str(home), variable: str(custom)})

    assert result == custom


@pytest.mark.parametrize(
    ("function", "variable", "fallback"),
    [
        (xdg_config_home, "XDG_CONFIG_HOME", ".config"),
        (xdg_state_home, "XDG_STATE_HOME", ".local/state"),
        (xdg_data_home, "XDG_DATA_HOME", ".local/share"),
    ],
)
def test_missing_variable_uses_home_fallback(
    function, variable, fallback, tmp_path
):
    home = tmp_path / "home"

    result = function({"HOME": str(home)})

    assert result == home / fallback


@pytest.mark.parametrize(
    ("function", "variable", "fallback"),
    [
        (xdg_config_home, "XDG_CONFIG_HOME", ".config"),
        (xdg_state_home, "XDG_STATE_HOME", ".local/state"),
        (xdg_data_home, "XDG_DATA_HOME", ".local/share"),
    ],
)
@pytest.mark.parametrize("value", ["", "relative/path", "./relative"])
def test_empty_or_relative_value_is_ignored(
    function, variable, fallback, value, tmp_path
):
    home = tmp_path / "home"

    result = function({"HOME": str(home), variable: value})

    assert result == home / fallback


def test_returns_path_objects(tmp_path):
    env = {"HOME": str(tmp_path)}

    for function in (xdg_config_home, xdg_state_home, xdg_data_home):
        assert isinstance(function(env), Path)


def test_none_env_uses_os_environ(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))

    assert xdg_config_home() == tmp_path / "cfg"


def test_app_state_dir_uses_absolute_xdg_state_home(tmp_path):
    state = tmp_path / "state"

    result = app_state_dir({"HOME": str(tmp_path / "home"), "XDG_STATE_HOME": str(state)})

    assert result == state / "deskawake"


def test_app_state_dir_falls_back_to_home(tmp_path):
    home = tmp_path / "home"

    result = app_state_dir({"HOME": str(home)})

    assert result == home / ".local" / "state" / "deskawake"


@pytest.mark.parametrize("value", ["", "relative/path", "./relative"])
def test_app_state_dir_ignores_empty_or_relative_value(value, tmp_path):
    home = tmp_path / "home"

    result = app_state_dir({"HOME": str(home), "XDG_STATE_HOME": value})

    assert result == home / ".local" / "state" / "deskawake"


def test_app_state_dir_returns_path(tmp_path):
    result = app_state_dir({"HOME": str(tmp_path)})

    assert isinstance(result, Path)


def test_app_state_dir_none_env_uses_os_environ(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))

    assert app_state_dir() == tmp_path / "state" / "deskawake"
