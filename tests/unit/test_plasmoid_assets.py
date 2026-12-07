"""Testes estáticos do Plasmoid do Plasma 6.

A suíte é headless: lê ``metadata.json``, ``main.qml``, ``preview.png`` e os
SVGs como texto/bytes. Nenhum teste executa QML, abre display ou fala com o
barramento D-Bus; o comportamento real é validado na checklist manual no Plasma.
"""

import hashlib
import json
import re
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[2]
PLASMOID = REPO_ROOT / "plasmoid"
METADATA = PLASMOID / "metadata.json"
MAIN_QML = PLASMOID / "contents/ui/main.qml"
ASSETS = PLASMOID / "contents/ui/assets"
PREVIEW = PLASMOID / "preview.png"

DESKAWAKE_SHA256 = "2c35dd2469253e0ebac24ff25f5bdd08fb0d17508c10ac98c80a09ee09fbc7d1"
SPINNER_SHA256 = "fc7746a98c78983b17cace66a975428b4febc08986168516cc6d592d53b8eb64"


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _json(path: Path) -> dict:
    return json.loads(_text(path))


def test_metadata_is_valid_json():
    assert METADATA.is_file()
    assert isinstance(_json(METADATA), dict)


def test_metadata_structure():
    metadata = _json(METADATA)

    assert metadata["KPackageStructure"] == "Plasma/Applet"
    assert metadata["KPlugin"]["Id"] == "br.com.manivasoftware.deskawake"

    minimum = tuple(
        int(part) for part in metadata["X-Plasma-API-Minimum-Version"].split(".")
    )
    assert minimum >= (6, 4)

    assert "X-Plasma-API" not in metadata
    assert not (PLASMOID / "package").exists()


def test_metadata_required_fields():
    plugin = _json(METADATA)["KPlugin"]

    assert plugin["Name"] == "DeskAwake"
    assert plugin["License"] == "MIT"
    for field in ("Description", "Icon", "Category", "License", "Version"):
        assert plugin[field].strip()


def _qml() -> str:
    return _text(MAIN_QML)


def _normalized() -> str:
    return re.sub(r"\s+", " ", _qml())


def test_main_qml_has_no_forbidden_dependencies():
    source = _qml()

    for forbidden in (
        "Plasma5Support",
        "gdbus",
        "DataSource",
        "callBlocking",
        "setInterval",
        "config.json",
        "StartServiceByName",
        "startServiceByName",
        "Gtk",
        "GTK",
    ):
        assert forbidden not in source


def test_main_qml_uses_native_transport():
    source = _qml()

    assert "import org.kde.plasma.workspace.dbus as DBus" in source
    assert "SessionBus.asyncCall" in source
    assert "SignalWatcher {" in source
    assert "DBusServiceWatcher {" in source
    assert source.count("busType: DBus.BusType.Session") >= 2
    assert re.search(r"busType:\s*Session\b", source) is None


def test_main_qml_exposes_resizable_geometry():
    source = _qml()

    for prop, values in (("Width", (168, 184, 300)), ("Height", (44, 48, 84))):
        minimum, preferred, maximum = values
        for mode, value in (
            ("minimum", minimum),
            ("preferred", preferred),
            ("maximum", maximum),
        ):
            pattern = rf"Layout\.{mode}{prop}:\s*{value}\b"
            assert re.search(pattern, source), pattern

    assert "Plasmoid.backgroundHints: PlasmaCore.Types.NoBackground" in source
    assert re.search(r"switchWidth:\s*184\b", source)
    assert re.search(r"switchHeight:\s*48\b", source)
    assert re.search(r"(?m)^\s*width:\s*124\b", source) is None
    assert re.search(r"(?m)^\s*height:\s*42\b", source) is None
    assert "pillWidth: 124" not in source
    assert "pillHeight: 42" not in source


def test_main_qml_uses_continuous_scale():
    normalized = _normalized()

    assert "function clamp(" in _qml()
    assert "Math.max(minimum, Math.min(maximum, value))" in normalized
    assert "clamp(Math.min((width - 168) / 132, (height - 44) / 40), 0, 1)" in normalized


def test_main_qml_exposes_scaled_tokens():
    normalized = _normalized()

    for token in (
        "logoSize: 22 + 12 * s",
        "namePixelSize: 10 + 4 * s",
        "toggleWidth: 32 + 8 * s",
        "toggleHeight: 18 + 4 * s",
        "knobSize: 14 + 4 * s",
        "hamburgerWidth: 14 + 2 * s",
        "hamburgerHeight: 10 + 2 * s",
        "pillPadding: 6 + 6 * s",
        "logoGap: 6 + 22 * s",
        "menuGap: 6 + 4 * s",
        "pillRadius: 12 + 6 * s",
    ):
        assert token in normalized, token


def test_main_qml_corner_mode():
    source = _qml()
    normalized = _normalized()

    for token in (
        "cornerMode: height > cornerModeHeight",
        "cornerModeHeight: 74",
        "cornerLineOffset: 10",
        "cornerMenuTopInset: 2",
        "cornerMenuRightInset: 4",
        "hitTargetSize: 24",
        "activeHamburgerWidth: cornerMode ? 16 : hamburgerWidth",
        "activeHamburgerHeight: cornerMode ? 12 : hamburgerHeight",
    ):
        assert token in normalized, token

    assert "y: root.cornerMode ? root.cornerLineOffset : 0" in normalized
    assert (
        "x: root.cornerMode ? pill.width - root.pillPadding - root.cornerMenuRightInset"
        in normalized
    )
    assert (
        "y: root.cornerMode ? root.pillPadding + root.cornerMenuTopInset" in normalized
    )
    assert "Behavior on x" in source
    assert "Behavior on y" in source


def test_main_qml_tooltip_wraps_the_pill():
    source = _qml()

    tooltip = re.search(
        r"PlasmaCore\.ToolTipArea \{\s*id: pillToolTip(.*?)\n    \}",
        source,
        re.DOTALL,
    )

    assert tooltip is not None
    body = tooltip.group(1)
    assert "anchors.fill: parent" in body
    assert "id: pill" in body
    assert "pillToolTip.containsMouse" in _qml()


def test_main_qml_tooltip_contract():
    source = _qml()

    for token in (
        "PlasmaCore.ToolTipArea",
        'mainText: i18n("DeskAwake")',
        "subText:",
        "textFormat: Text.PlainText",
        "active: !daemonWatcher.registered || root.state === \"error\"",
        "pillToolTip.containsMouse",
    ):
        assert token in source

    assert re.search(r"Plasmoid\.toolTip", source) is None


def test_main_qml_uses_theme_font():
    source = _qml()

    for token in (
        "Kirigami.Theme.defaultFont",
        "font.pixelSize: root.namePixelSize",
        "Font.DemiBold",
        "elide: Text.ElideRight",
        "color: root.inkColor",
    ):
        assert token in source

    assert re.search(r"Layout\.(?:minimum|preferred|maximum)Width:\s*58\b", source) is None


def test_main_qml_state_colors():
    found = set(re.findall(r"#[0-9A-Fa-f]{6}\b", _qml()))

    assert found == {"#80D9A4", "#929DA5", "#E47F7F", "#20252B", "#F0F3F5"}


def test_main_qml_toggle_contract():
    source = _qml()

    for token in (
        "acceptedButtons: Qt.LeftButton",
        "enabled: !root.callPending",
        "cursorShape: Qt.PointingHandCursor",
        'requestActive(root.state !== "on")',
        "root.knobSize",
        "root.toggleWidth",
        "root.toggleHeight",
        "opacity: root.callPending ? 0.6 : 1",
    ):
        assert token in source


def test_main_qml_spinner_contract():
    source = _qml()

    for token in (
        "spinner.svg",
        "RotationAnimator",
        "duration: 960",
        "easing.type: Easing.Linear",
        "loops: Animation.Infinite",
        "running: root.callPending || root.verifying",
        "visible: root.callPending || root.verifying",
    ):
        assert token in source


def test_main_qml_hamburger_contract():
    source = _qml()

    for token in (
        "preventStealing: true",
        "hoverEnabled: true",
        "PlasmaComponents.ToolTip.text:",
        "root.autostartError",
        "PlasmaComponents.ToolTip.visible:",
        "activeHamburgerWidth",
        "activeHamburgerHeight",
        "radius: 1",
    ):
        assert token in source

    assert source.count("height: 2") >= 3


def test_main_qml_menu_contract():
    normalized = _normalized()
    source = _qml()

    for token in (
        "PlasmaComponents.Menu",
        "PlasmaComponents.MenuItem",
        "PlasmaComponents.MenuSeparator",
        "PlasmaCore.Action",
        'Plasmoid.internalAction("configure")',
        'Plasmoid.internalAction("remove")',
        "optionsMenu.popup()",
        "text: toggleAction.text",
        "onTriggered: toggleAction.trigger()",
        "text: quitAction.text",
        "onTriggered: quitAction.trigger()",
        "enabled: !root.callPending",
    ):
        assert token in source, token

    assert "Plasmoid.contextualActions: [ toggleAction, quitAction ]" in normalized
    assert 'text: root.state === "on" ? i18n("Turn off") : i18n("Turn on")' in source
    assert 'i18n("Turn on")' in source
    assert 'i18n("Turn off")' in source
    assert "removeInternalAction" not in source
    assert 'i18n("Theme")' not in source


def test_main_qml_opens_dialog_windows_with_show():
    source = _qml()

    # Window não expõe open(); usar open() falha em runtime e o diálogo
    # nunca aparece. Regressão encontrada na matriz manual do Plasma 6.
    for dialog in ("installDialog", "autostartDialog"):
        assert f"{dialog}.open()" not in source
        assert f"{dialog}.show()" in source


def test_main_qml_has_no_static_toggle_label():
    source = _qml()

    assert "Turn on/Turn off" not in source


def test_main_qml_adaptive_chip_samples_wallpaper():
    source = _qml()

    for token in (
        "wallpaperGraphicsObject",
        "onWallpaperGraphicsObjectChanged",
        "sampleToken",
        "grabToImage",
        "grabSnapshot.source = result.url",
        "relativeLuminance",
        "0.2126",
        "0.7152",
        "0.0722",
        "0.42",
        "0.58",
        "Kirigami.Theme.backgroundColor",
        "Kirigami.Theme.textColor",
        "PlasmaCore.Types.Panel",
        "context.getImageData",
        "interval: 200",
    ):
        assert token in source, token

    assert "pill.mapToItem(wallpaperItem, 0, 0)" in source
    assert "grabSnapshot.wallpaperWidth" in source
    assert "const margin = 8" in source
    assert re.search(r"wallpaperGraphicsObjectChanged", source, re.IGNORECASE)


def test_main_qml_chip_contrast_guarantee():
    normalized = _normalized()

    for token in (
        "0.88",
        "0.97",
        "0.03",
        "4.5",
        "contrastRatio",
        "adjustedOpacity",
        "resolveChip",
        'candidate = candidate === "dark" ? "light" : "dark"',
        "if (luminance < 0.42)",
        "else if (luminance > 0.58)",
        "themeChipVariant",
    ):
        assert token in normalized, token


def test_main_qml_has_no_polling():
    source = _qml()

    assert "setInterval" not in source
    assert "repeat: true" not in source
    assert "Timer {" in source


def _function_body(source: str, name: str) -> str:
    start = source.index(f"function {name}")
    following = re.search(r"\n    function ", source[start + 1 :])
    end = start + 1 + following.start() if following else len(source)
    return source[start:end]


def test_main_qml_dbus_contract():
    source = _qml()

    for token in (
        'serviceName: "br.com.manivasoftware.DeskAwake"',
        'objectPath: "/br/com/manivasoftware/DeskAwake"',
        'ifaceName: "br.com.manivasoftware.DeskAwake"',
    ):
        assert token in source

    for token in (
        'member: "GetState"',
        'member: "GetLastError"',
        "verifyWindowMs: 6000",
    ):
        assert token in source

    for forbidden in ('member: "Toggle"', "Toggle()", "StartServiceByName"):
        assert forbidden not in source


def test_main_qml_set_active_contract():
    source = _qml()

    for token in ('member: "SetActive"', 'signature: "(b)"', "new DBus.bool("):
        assert token in source


def test_main_qml_verification_lifecycle():
    source = _qml()

    for token in (
        "function startVerification",
        "function stopVerification",
        "function invalidateCalls",
        "verifyTimer.restart()",
        "verifyTimer.stop()",
        "running: root.verifying",
        "interval: root.verifyWindowMs",
    ):
        assert token in source


def test_main_qml_quit_contract():
    body = _function_body(_qml(), "quitDaemon")

    assert "daemonWatcher.registered" in body
    assert "!daemonWatcher.registered || root.callPending" in body
    assert "const newState = String(reply.value)" in body
    assert "applyState(newState)" in body
    assert 'if (newState === "error")' in body
    assert "requestLastError()" in body
    assert body.index("applyState(newState)") < body.index("requestLastError()")
    assert body.index("requestLastError()") < body.index("sendQuit()")
    assert body.index("stopVerification()") < body.index('member: "Quit"')
    assert body.index('member: "SetActive"') < body.index('member: "Quit"')
    assert body.index("new DBus.bool(false)") < body.index('member: "Quit"')


def test_main_qml_state_model_contract():
    source = _qml()

    for token in (
        'property string state: "off"',
        "property string lastError",
        "property bool callPending",
        "property bool verifying",
        "property int callToken",
    ):
        assert token in source

    for name in (
        "syncFromDaemon",
        "applyState",
        "requestLastError",
        "requestActive",
        "quitDaemon",
        "startVerification",
        "stopVerification",
        "invalidateCalls",
        "scheduleWallpaperSample",
        "sampleWallpaper",
        "applySample",
    ):
        assert f"function {name}" in source

    assert "Component.onCompleted" in source


def test_main_qml_error_state_refreshes_last_error():
    """Heurística textual: exige o motivo ao receber StateChanged("error")."""
    handler = re.search(
        r"function dbusStateChanged\(state\) \{(.*?)\n        \}",
        _qml(),
        re.DOTALL,
    )

    assert handler is not None
    body = handler.group(1)
    assert "String(state)" in body
    assert "applyState(value)" in body
    assert 'value === "error"' in body
    assert "requestLastError()" in body


def test_main_qml_normalizes_signal_payload():
    body = _function_body(_qml(), "applyState")

    assert "String(newState)" in body
    assert 'value !== "on"' in body
    assert "root.state = value" in body


def test_main_qml_watchers_precede_getstate():
    """Heurística textual: verifica a ordem dos tokens, não a execução do QML."""
    source = _qml()

    assert source.index("SignalWatcher") < source.index("GetState")
    assert source.index("DBusServiceWatcher") < source.index("GetState")
    assert source.index("Component.onCompleted") > source.index(
        "function syncFromDaemon"
    )


def test_main_qml_sync_does_not_cancel_pending_call():
    """A ativação D-Bus registra o serviço antes da resposta do SetActive.

    O sync disparado por ``registeredChanged`` não pode invalidar a chamada em
    voo: incrementar ``callToken`` faria o callback do SetActive ser descartado
    e ``callPending`` ficaria preso no spinner do primeiro toggle.
    """
    body = _function_body(_qml(), "syncFromDaemon")

    assert "root.callPending" in body
    assert "callToken += 1" not in body


def test_preview_png_is_valid():
    data = PREVIEW.read_bytes()

    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    assert data[12:16] == b"IHDR"
    width, height = struct.unpack(">II", data[16:24])
    assert (width, height) == (1800, 2400)

    bit_depth = data[24]
    color_type = data[25]
    assert bit_depth == 8
    assert color_type in (2, 6)


def test_assets_are_valid_xml():
    for name in ("deskawake.svg", "spinner.svg"):
        path = ASSETS / name
        assert path.is_file()

        svg = ET.parse(path).getroot()
        assert svg.get("width") == "22"
        assert svg.get("height") == "22"
        assert svg.get("viewBox") == "0 0 22 22"


def test_assets_sha256():
    expected = {
        "deskawake.svg": DESKAWAKE_SHA256,
        "spinner.svg": SPINNER_SHA256,
    }

    for name, digest in expected.items():
        assert hashlib.sha256((ASSETS / name).read_bytes()).hexdigest() == digest


def test_package_excludes_config_and_translations():
    schema = PLASMOID / "contents/config/main.xml"
    assert schema.is_file()
    assert not list(PLASMOID.rglob("config.qml"))
    assert not (PLASMOID / "Messages.sh").exists()
    assert not (PLASMOID / "po").exists()

    files = {
        path.relative_to(PLASMOID).as_posix()
        for path in PLASMOID.rglob("*")
        if path.is_file()
    }
    assert files == {
        "metadata.json",
        "preview.png",
        "contents/config/main.xml",
        "contents/ui/main.qml",
        "contents/ui/assets/deskawake.svg",
        "contents/ui/assets/spinner.svg",
    }


def test_kconfig_schema_defines_autostart_prompted():
    namespace = {"kcfg": "http://www.kde.org/standards/kcfg/1.0"}
    root = ET.parse(PLASMOID / "contents/config/main.xml").getroot()

    groups = root.findall("kcfg:group", namespace)
    assert [group.get("name") for group in groups] == ["Onboarding"]

    entries = groups[0].findall("kcfg:entry", namespace)
    assert len(entries) == 1
    entry = entries[0]
    assert entry.get("name") == "autostartPrompted"
    assert entry.get("type") == "Bool"
    assert entry.find("kcfg:default", namespace).text == "false"


def test_main_qml_autostart_menu_contract():
    source = _qml()

    for token in (
        "checkable: true",
        "checked: root.daemonAutostart",
        'member: "GetDaemonAutostart"',
        'member: "SetDaemonAutostart"',
        "function requestDaemonAutostart",
        "function syncDaemonAutostart",
        "property bool daemonAutostart",
        "autostartError",
        "autostartErrorTimer",
    ):
        assert token in source, token


def test_main_qml_autostart_guards_absent_daemon():
    source = _qml()
    sync = _function_body(source, "syncDaemonAutostart")
    request = _function_body(source, "requestDaemonAutostart")

    assert "daemonWatcher.registered" in sync
    assert "return" in sync
    assert "daemonWatcher.registered" in request
    assert "return" in request


def test_main_qml_autostart_reverts_on_error():
    body = _function_body(_qml(), "requestDaemonAutostart")

    assert "daemonAutostart = !enabled" in body
    assert "autostartError = " in body
    assert "requestDaemonAutostart" in body


def test_main_qml_autostart_syncs_on_registration():
    source = _qml()
    watcher = re.search(
        r"DBusServiceWatcher \{(.*?)\n    \}", source, re.DOTALL
    )

    assert watcher is not None
    body = watcher.group(1)
    assert "root.syncDaemonAutostart()" in body
    assert "root.daemonAutostart = false" in body


def test_main_qml_uses_i18n_for_visible_strings():
    source = _qml()

    for token in (
        'i18n("DeskAwake")',
        'i18n("Turn on")',
        'i18n("Turn off")',
        'i18n("Quit")',
        'i18n("Options")',
        'i18n("Start with the system")',
    ):
        assert token in source, token

    assert source.count("i18n(") >= 6


def test_main_qml_daemon_absent_state():
    source = _qml()

    assert "property string daemonHint" in source
    assert "daemonHint" in source
    assert "!daemonWatcher.registered" in source
    assert "enabled: !root.callPending && daemonWatcher.registered" in source


def test_main_qml_request_active_requires_daemon():
    body = _function_body(_qml(), "requestActive")

    assert "!daemonWatcher.registered" in body


def test_main_qml_install_url_matches_identity():
    from core.identity import INSTALL_URL

    match = re.search(r'readonly property string installUrl:\s*"([^"]+)"', _qml())

    assert match is not None
    assert match.group(1) == INSTALL_URL


def test_main_qml_probes_daemon_activation_once():
    source = _qml()
    body = _function_body(source, "probeDaemonActivation")
    completed = re.search(
        r"Component\.onCompleted:\s*\{(.*?)\n    \}", source, re.DOTALL
    )

    assert "property bool daemonActivating" in source
    assert "root.probeDaemonActivation()" in completed.group(1)
    assert "daemonWatcher.registered" in body
    assert "root.daemonActivating = true" in body
    assert 'member: "GetState"' in body
    assert "root.daemonMissing = true" in body
    assert "StartServiceByName" not in body
    assert "Timer {" not in body
    assert source.index("DBusServiceWatcher") < source.index(
        "function probeDaemonActivation"
    )


def test_main_qml_daemon_missing_dialog_contract():
    source = _qml()
    watcher = re.search(r"DBusServiceWatcher \{(.*?)\n    \}", source, re.DOTALL)
    dialog = re.search(r"Window \{\s*id: installDialog(.*?)\n    \}", source, re.DOTALL)

    assert "property bool daemonMissing" in source
    assert "property bool openUrlFailed" in source
    assert watcher is not None
    assert "installDialog.close()" in watcher.group(1)
    assert dialog is not None
    body = dialog.group(1)
    assert "flags: Qt.Dialog" in body
    assert 'i18n("DeskAwake needs one more piece")' in body
    assert (
        'i18n("This applet is only the control. The DeskAwake daemon is what '
        "keeps the screen awake. Install the daemon from Flathub or from your "
        'distribution package; it will then be recognized automatically.")'
        in body
    )
    assert 'i18n("Open instructions")' in body
    assert 'i18n("Not now")' in body
    assert "PlasmaComponents.TextField" in body
    assert 'i18n("Could not open the browser automatically. Copy this address:")' in body
    assert "readOnly: true" in body
    assert "selectByMouse: true" in body
    assert "text: root.installUrl" in body
    assert "visible: root.openUrlFailed" in body
    assert "Qt.openUrlExternally(root.installUrl)" in source
    assert "root.openInstallDialog()" in source
    assert "visible: root.daemonMissing" in source
    assert "enabled: root.daemonMissing" in source


def test_main_qml_daemon_missing_icon_and_hint():
    source = _qml()

    assert 'source: "dialog-warning"' in source
    assert "visible: root.daemonMissing && !(root.callPending || root.verifying)" in source
    assert 'i18n("DeskAwake needs one more piece")' in source
    assert "root.daemonHint" in source


def test_main_qml_new_strings_are_not_bilingual():
    source = _qml()

    for translated in (
        "O DeskAwake precisa de uma peça a mais",
        "Abrir instruções",
        "Agora não",
        "Adicionar widgets",
    ):
        assert translated not in source


def test_main_qml_autostart_prompt_contract():
    source = _qml()
    dialog = re.search(
        r"Window \{\s*id: autostartDialog(.*?)\n    \}", source, re.DOTALL
    )

    for token in (
        "property int autostartToken",
        "property bool autostartDialogBusy",
        "property string autostartDialogError",
        "property bool autostartPromptShownInSession",
        "function maybePromptAutostart",
        "function acceptAutostartPrompt",
        "function dismissAutostartPrompt",
        "Plasmoid.configuration.autostartPrompted",
    ):
        assert token in source, token

    assert dialog is not None
    body = dialog.group(1)
    assert "flags: Qt.Dialog" in body
    assert 'i18n("Start DeskAwake with the system?")' in body
    assert (
        'i18n("This starts only the daemon when you log in. DeskAwake stays '
        'off until you turn it on. You can change this later in the menu.")'
        in body
    )
    assert 'i18n("Yes, start")' in body
    assert 'i18n("Not now")' in body
    assert "root.autostartDialogError" in body
    assert "enabled: !root.autostartDialogBusy" in body
    assert "root.acceptAutostartPrompt()" in body
    assert "root.dismissAutostartPrompt()" in body


def test_main_qml_autostart_token_is_separate_from_call_token():
    source = _qml()
    sync = _function_body(source, "syncDaemonAutostart")
    accept = _function_body(source, "acceptAutostartPrompt")

    assert "const token = root.autostartToken" in sync
    assert "const token = root.autostartToken" in accept
    assert "callToken" not in sync
    assert "callToken" not in accept


def test_main_qml_autostart_sync_marks_when_enabled():
    body = _function_body(_qml(), "syncDaemonAutostart")

    assert "root.daemonAutostartSynced = true" in body
    assert "if (!Plasmoid.configuration.autostartPrompted)" in body
    assert "Plasmoid.configuration.autostartPrompted = true" in body
    assert "root.maybePromptAutostart()" in body


def test_main_qml_autostart_prompt_guards():
    body = _function_body(_qml(), "maybePromptAutostart")

    for token in (
        "daemonWatcher.registered",
        "root.daemonAutostartSynced",
        "root.daemonAutostart",
        "Plasmoid.configuration.autostartPrompted",
        "root.autostartPromptShownInSession",
    ):
        assert token in body, token
    assert "root.autostartPromptShownInSession = true" in body
    assert "autostartDialog.show()" in body
    assert "autostartDialog.requestActivate()" in body


def test_main_qml_autostart_accept_keeps_dialog_on_error():
    body = _function_body(_qml(), "acceptAutostartPrompt")

    assert "root.autostartDialogBusy = true" in body
    assert "root.autostartDialogBusy = false" in body
    assert "root.autostartDialogError = String(error.message)" in body
    assert "root.autostartDialogError = \"\"" in body
    assert "root.daemonAutostart = Boolean(reply.value)" in body
    assert "Plasmoid.configuration.autostartPrompted = true" in body
    assert "autostartDialog.close()" in body
    flag_position = body.index("Plasmoid.configuration.autostartPrompted = true")
    error_position = body.index("function (error)")
    assert flag_position < error_position
    assert "autostartDialog.close()" not in body[error_position:]


def test_main_qml_autostart_dismiss_marks_prompted():
    body = _function_body(_qml(), "dismissAutostartPrompt")

    assert "Plasmoid.configuration.autostartPrompted = true" in body
    assert "root.autostartDialogError = \"\"" in body
    assert "autostartDialog.close()" in body


def test_main_qml_menu_autostart_marks_prompted():
    body = _function_body(_qml(), "requestDaemonAutostart")
    error_position = body.index("function (error)")

    assert "Plasmoid.configuration.autostartPrompted = true" in body[:error_position]


def test_main_qml_daemon_loss_resets_autostart_prompt():
    source = _qml()
    watcher = re.search(r"DBusServiceWatcher \{(.*?)\n    \}", source, re.DOTALL)

    assert watcher is not None
    body = watcher.group(1)
    for token in (
        "root.autostartToken += 1",
        "root.daemonAutostartSynced = false",
        "root.autostartDialogBusy = false",
        'root.autostartDialogError = ""',
        "autostartDialog.close()",
        "root.autostartPromptShownInSession = false",
    ):
        assert token in body, token
