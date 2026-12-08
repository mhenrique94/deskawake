from __future__ import annotations

import ast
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
    "The daemon is already active. To control it from Plasma, install "
    "the DeskAwake applet from the KDE Store and add it to your panel. "
    "The applet also lets you enable start at login.",
    "How to install the applet",
    "Add DeskAwake to your panel",
    "The daemon and the applet are already installed. Open the widget "
    "gallery and add DeskAwake to control the screen awake state.",
    "Open gallery",
    "Not now",
    "Open the widget gallery",
    "Open Add Widgets and search for DeskAwake.",
    "Open DeskAwake instructions",
    "Open this link in your browser: %s",
    "Start DeskAwake with the system?",
    "This opens the DeskAwake widget when you log in. DeskAwake stays off "
    "until you turn it on. You can change this later in the menu.",
    "Yes, start",
    "no screen inhibitor backend available",
    "no Flatpak inhibitor backend available",
    "could not write the autostart file",
    "service %s disappeared",
)

PLASMOID_EXPECTED_STRINGS = (
    "DeskAwake",
    "Turn on",
    "Turn off",
    "Quit",
    "Options",
    "Start with the system",
    "DeskAwake needs one more piece",
    "This applet is only the control. The DeskAwake daemon is what keeps "
    "the screen awake. Install the daemon from Flathub or from your "
    "distribution package; it will then be recognized automatically.",
    "Open instructions",
    "Not now",
    "Start DeskAwake with the system?",
    "This starts only the daemon when you log in. DeskAwake stays off "
    "until you turn it on. You can change this later in the menu.",
    "Yes, start",
    "Could not open the browser automatically. Copy this address:",
)

EXPECTED_TRANSLATIONS = {
    "Turn on": "Ativar",
    "DeskAwake is running": "O DeskAwake está rodando",
    "The daemon is already active. To control it from Plasma, install "
    "the DeskAwake applet from the KDE Store and add it to your panel. "
    "The applet also lets you enable start at login.": (
        "O daemon já está ativo. Para controlar pelo Plasma, instale o applet "
        "DeskAwake na KDE Store e adicione-o ao painel. O applet também "
        "permite ativar o início automático."
    ),
    "How to install the applet": "Como instalar o applet",
    "Add DeskAwake to your panel": "Adicione o DeskAwake ao painel",
    "The daemon and the applet are already installed. Open the widget "
    "gallery and add DeskAwake to control the screen awake state.": (
        "O daemon e o applet já estão instalados. Abra a galeria de widgets e "
        "adicione o DeskAwake para controlar a tela acordada."
    ),
    "Open gallery": "Abrir galeria",
    "Not now": "Agora não",
    "Open the widget gallery": "Abra a galeria de widgets",
    "Open Add Widgets and search for DeskAwake.": (
        "Abra Adicionar widgets e procure DeskAwake."
    ),
    "Open DeskAwake instructions": "Abra as instruções do DeskAwake",
    "Open this link in your browser: %s": "Abra este link no navegador: %s",
    "Start DeskAwake with the system?": "Iniciar o DeskAwake com o sistema?",
    "This opens the DeskAwake widget when you log in. DeskAwake stays off "
    "until you turn it on. You can change this later in the menu.": (
        "Isso abre o widget do DeskAwake ao entrar na sessão. O DeskAwake "
        "continua desligado até você ativar. Você pode mudar isso depois no "
        "menu."
    ),
    "Yes, start": "Sim, iniciar",
}

PLASMOID_EXPECTED_TRANSLATIONS = {
    "DeskAwake": "DeskAwake",
    "Turn on": "Ativar",
    "Turn off": "Desativar",
    "Quit": "Sair",
    "Options": "Opções",
    "Start with the system": "Iniciar com o sistema",
    "DeskAwake needs one more piece": "O DeskAwake precisa de uma peça a mais",
    "This applet is only the control. The DeskAwake daemon is what keeps "
    "the screen awake. Install the daemon from Flathub or from your "
    "distribution package; it will then be recognized automatically.": (
        "Este applet é só o controle. Quem mantém a tela acordada é o daemon "
        "do DeskAwake. Instale o daemon pelo Flathub ou pelo pacote da sua "
        "distribuição; depois ele é reconhecido automaticamente."
    ),
    "Open instructions": "Abrir instruções",
    "Not now": "Agora não",
    "Could not open the browser automatically. Copy this address:": (
        "Não foi possível abrir o navegador automaticamente. "
        "Copie este endereço:"
    ),
    "Start DeskAwake with the system?": "Iniciar o DeskAwake com o sistema?",
    "This starts only the daemon when you log in. DeskAwake stays off "
    "until you turn it on. You can change this later in the menu.": (
        "Isso inicia apenas o daemon ao entrar na sessão. O DeskAwake "
        "continua desligado até você ativar. Você pode mudar isso depois no "
        "menu."
    ),
    "Yes, start": "Sim, iniciar",
}


def _po_msgids(path: Path) -> set[str]:
    """Lê os msgid efetivos, juntando continuações e ignorando obsoletos."""
    msgids: list[str] = []
    pending: list[str] | None = None
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line.startswith("#~"):
            continue
        if line.startswith("msgid "):
            if pending is not None:
                msgids.append("".join(pending))
            pending = [ast.literal_eval(line[len("msgid ") :])]
        elif line.startswith(("msgstr", "msgid_plural")):
            if pending is not None:
                msgids.append("".join(pending))
                pending = None
        elif pending is not None and line.startswith('"'):
            pending.append(ast.literal_eval(line))
    if pending is not None:
        msgids.append("".join(pending))
    return {message for message in msgids if message}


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
    msgids = _po_msgids(PO)

    for message in EXPECTED_STRINGS:
        assert message in msgids

    assert any(message.startswith("Exit codes:\n") for message in msgids)


def test_plasmoid_catalog_contains_visible_strings():
    msgids = _po_msgids(PLASMOID_PO)

    for message in PLASMOID_EXPECTED_STRINGS:
        assert message in msgids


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

    for message, expected in EXPECTED_TRANSLATIONS.items():
        assert translation.gettext(message) == expected


@pytest.mark.skipif(shutil.which("msgfmt") is None, reason="msgfmt ausente")
def test_plasmoid_catalog_translates(tmp_path):
    catalog = tmp_path / "pt_BR" / "LC_MESSAGES"
    catalog.mkdir(parents=True)
    domain = "plasma_applet_br.com.manivasoftware.deskawake"
    subprocess.run(
        ["msgfmt", "-o", str(catalog / f"{domain}.mo"), str(PLASMOID_PO)],
        check=True,
    )
    translation = gettext.translation(
        domain, localedir=str(tmp_path), languages=["pt_BR"]
    )

    for message, expected in PLASMOID_EXPECTED_TRANSLATIONS.items():
        assert translation.gettext(message) == expected


def test_missing_translation_falls_back_to_english(monkeypatch):
    import importlib

    import core.i18n

    monkeypatch.setenv("LANGUAGE", "pt_BR")
    monkeypatch.setenv("DESKAWAKE_LOCALEDIR", "/nonexistent")
    module = importlib.reload(core.i18n)

    assert module._("Turn on") == "Turn on"
    assert module._("Open gallery") == "Open gallery"
    assert (
        module._("Start DeskAwake with the system?")
        == "Start DeskAwake with the system?"
    )
