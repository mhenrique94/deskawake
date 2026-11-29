from __future__ import annotations

import importlib
import shutil
import subprocess
from pathlib import Path

import pytest

import core.i18n

REPO_ROOT = Path(__file__).resolve().parents[2]


def _reload(monkeypatch, localedir: Path | None = None, language: str = "C"):
    if localedir is None:
        monkeypatch.delenv("DESKAWAKE_LOCALEDIR", raising=False)
    else:
        monkeypatch.setenv("DESKAWAKE_LOCALEDIR", str(localedir))
    monkeypatch.setenv("LANGUAGE", language)
    return importlib.reload(core.i18n)


def test_default_localedir_is_system(monkeypatch):
    module = _reload(monkeypatch)

    assert module.DOMAIN == "deskawake"
    assert module._localedir() == "/usr/share/locale"


def test_env_localedir_has_priority(monkeypatch, tmp_path):
    custom = tmp_path / "locale"
    custom.mkdir()

    module = _reload(monkeypatch, custom)

    assert module._localedir() == str(custom)


def test_repo_locale_has_priority_over_system(monkeypatch):
    monkeypatch.delenv("DESKAWAKE_LOCALEDIR", raising=False)
    locale_dir = REPO_ROOT / "locale"
    locale_dir.mkdir(exist_ok=True)
    try:
        module = importlib.reload(core.i18n)
        assert module._localedir() == str(locale_dir)
    finally:
        locale_dir.rmdir()
        importlib.reload(core.i18n)


def test_identity_of_translation_without_catalog(monkeypatch):
    module = _reload(monkeypatch, language="pt_BR")

    assert module._("Turn on") == "Turn on"


@pytest.mark.skipif(shutil.which("msgfmt") is None, reason="msgfmt ausente")
def test_translates_with_temporary_catalog(monkeypatch, tmp_path):
    locale = tmp_path / "locale"
    messages = locale / "pt_BR" / "LC_MESSAGES"
    messages.mkdir(parents=True)
    po = tmp_path / "pt_BR.po"
    po.write_text(
        'msgid ""\n'
        'msgstr ""\n'
        '"Content-Type: text/plain; charset=UTF-8\\n"\n'
        '"Language: pt_BR\\n"\n'
        "\n"
        "msgid \"Turn on\"\n"
        "msgstr \"Ligar\"\n",
        encoding="utf-8",
    )
    subprocess.run(
        ["msgfmt", "--check", "-o", str(messages / "deskawake.mo"), str(po)],
        check=True,
    )

    module = _reload(monkeypatch, locale, language="pt_BR")

    assert module._("Turn on") == "Ligar"
    assert module._("Unknown") == "Unknown"
