from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from core import identity

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_app_id_is_reverse_dns():
    assert identity.APP_ID == "br.com.manivasoftware.DeskAwake"
    assert identity.DBUS_NAME == identity.APP_ID
    assert identity.INTERFACE == identity.APP_ID
    assert identity.UI_NAME == "br.com.manivasoftware.DeskAwake.Ui"


def test_object_path_matches_app_id():
    assert identity.OBJECT_PATH == "/br/com/manivasoftware/DeskAwake"


def test_plasmoid_id_is_lowercase():
    assert identity.PLASMOID_ID == "br.com.manivasoftware.deskawake"


def test_plasmoid_id_is_not_duplicated_in_core():
    for path in sorted((REPO_ROOT / "core").glob("*.py")):
        if path.name == "identity.py":
            continue
        source = path.read_text(encoding="utf-8")
        assert identity.PLASMOID_ID not in source, path


def test_file_names():
    app_id = identity.APP_ID
    assert identity.SERVICE_FILE == f"{app_id}.service"
    assert identity.DESKTOP_FILE == f"{app_id}.desktop"
    assert identity.METAINFO_FILE == f"{app_id}.metainfo.xml"
    assert identity.ICON_NAME == app_id


def test_autostart_names():
    assert identity.AUTOSTART_DAEMON == "deskawake-daemon.desktop"
    assert identity.AUTOSTART_WIDGET == "deskawake-widget.desktop"
    assert identity.AUTOSTART_ERROR == f"{identity.APP_ID}.Error.AutostartFailed"


def test_install_url_is_the_stable_page():
    assert identity.INSTALL_URL == "https://manivasoftware.com.br/deskawake"


def test_identity_does_not_import_dbus_or_gi():
    code = (
        "import sys, core.identity; "
        "assert 'dbus' not in sys.modules, 'dbus importado'; "
        "assert 'gi' not in sys.modules, 'gi importado'"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
