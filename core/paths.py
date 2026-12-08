"""Resolução de diretórios XDG com fallback e validação de caminho absoluto."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path


def _source(env: Mapping[str, str] | None) -> Mapping[str, str]:
    return os.environ if env is None else env


def _home(env: Mapping[str, str]) -> Path:
    value = env.get("HOME", "")
    if value and Path(value).is_absolute():
        return Path(value)
    return Path.home()


def _xdg(env: Mapping[str, str], variable: str, fallback: str) -> Path:
    value = env.get(variable, "")
    if value and Path(value).is_absolute():
        return Path(value)
    return _home(env) / fallback


def xdg_config_home(env: Mapping[str, str] | None = None) -> Path:
    return _xdg(_source(env), "XDG_CONFIG_HOME", ".config")


def xdg_state_home(env: Mapping[str, str] | None = None) -> Path:
    return _xdg(_source(env), "XDG_STATE_HOME", ".local/state")


def app_state_dir(env: Mapping[str, str] | None = None) -> Path:
    return xdg_state_home(env) / "deskawake"


def xdg_data_home(env: Mapping[str, str] | None = None) -> Path:
    return _xdg(_source(env), "XDG_DATA_HOME", ".local/share")
