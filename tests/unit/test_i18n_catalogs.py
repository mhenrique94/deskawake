from __future__ import annotations

import gettext
import shutil
import subprocess
from pathlib import Path

import pytest

from core.i18n import _

REPO_ROOT = Path(__file__).resolve().parents[2]
PO = REPO_ROOT / "po" / "pt_BR.po"
PLASMOID_PO = (
    REPO_ROOT / "po" / "plasma_applet_br.com.manivasoftware.deskawake.po"
)

EXPECTED_STRINGS = (
    "Turn on",
    "Turn off",
    "Start with the system",
    "About DeskAwake…",
    "Quit",
    "Theme",
    "Auto",
    "Light",
    "Dark",
    "deskawake: daemon unreachable",
    "DeskAwake is running",
    "no screen inhibitor backend available",
    "no Flatpak inhibitor backend available",
    "could not write the autostart file",
    "service %s disappeared",
)


def test_catalog_files_exist():
    assert PO.is_file()
    assert PLASMOID_PO.is_file()


@pytest.mark.skipif(shutil.which("msgfmt") is None, reason="msgfmt ausente")
@pytest.mark.parametrize("path", [PO, PLASMOID_PO])
def test_catalog_compiles(path):
    result = subprocess.run(
        ["msgfmt", "--check", "-o", "/dev/null", str(path)],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(shutil.which("msgattrib") is None, reason="msgattrib ausente")
@pytest.mark.parametrize("path", [PO, PLASMOID_PO])
def test_catalog_has_no_fuzzy_or_untranslated(path):
    fuzzy = subprocess.run(
        ["msgattrib", "--only-fuzzy", "--no-obsolete", str(path)],
        capture_output=True,
        text=True,
    )
    untranslated = subprocess.run(
        ["msgattrib", "--untranslated", "--no-obsolete", str(path)],
        capture_output=True,
        text=True,
    )

    assert "msgid" not in fuzzy.stdout
    assert "msgid" not in untranslated.stdout


def test_pt_br_catalog_contains_visible_strings():
    source = PO.read_text(encoding="utf-8")

    for message in EXPECTED_STRINGS:
        assert f'msgid "{message}"' in source

    assert 'Exit codes:\\n' in source


def test_plasmoid_catalog_contains_visible_strings():
    source = PLASMOID_PO.read_text(encoding="utf-8")

    for message in (
        "DeskAwake",
        "Turn on",
        "Turn off",
        "Quit",
        "Options",
        "Start with the system",
    ):
        assert f'msgid "{message}"' in source


@pytest.mark.skipif(shutil.which("msgfmt") is None, reason="msgfmt ausente")
def test_catalog_translates(tmp_path):
    catalog = tmp_path / "pt_BR" / "LC_MESSAGES"
    catalog.mkdir(parents=True)
    subprocess.run(
        ["msgfmt", "-o", str(catalog / "deskawake.mo"), str(PO)],
        check=True,
    )
    translation = gettext.translation(
        "deskawake", localedir=str(tmp_path), languages=["pt_BR"]
    )

    assert translation.gettext("Turn on") == "Ativar"
    assert translation.gettext("Daemon") == "Daemon"
    assert translation.gettext(
        "no screen inhibitor backend available"
    ) == "nenhum backend de inibição de tela disponível"
    assert translation.gettext(
        "could not write the autostart file"
    ) == "não foi possível gravar o arquivo de autostart"
    assert (
        translation.gettext("service %s disappeared")
        % "x"
        == "o serviço x desapareceu"
    )


def test_missing_translation_falls_back_to_english(monkeypatch):
    import importlib

    import core.i18n

    monkeypatch.setenv("LANGUAGE", "pt_BR")
    monkeypatch.setenv("DESKAWAKE_LOCALEDIR", "/nonexistent")
    module = importlib.reload(core.i18n)

    assert module._("Turn on") == "Turn on"
