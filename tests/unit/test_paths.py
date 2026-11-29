from __future__ import annotations

from pathlib import Path

import pytest

from core.paths import xdg_config_home, xdg_data_home, xdg_state_home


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
