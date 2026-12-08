"""Identidade do aplicativo, compartilhada por runtime, build e testes.

Sem dependências de D-Bus/GTK: importar este módulo deve continuar barato.
"""

from __future__ import annotations

APP_ID = "br.com.manivasoftware.DeskAwake"
DBUS_NAME = APP_ID
OBJECT_PATH = "/br/com/manivasoftware/DeskAwake"
INTERFACE = APP_ID
UI_NAME = APP_ID + ".Ui"
PLASMOID_ID = "br.com.manivasoftware.deskawake"
SERVICE_FILE = APP_ID + ".service"
DESKTOP_FILE = APP_ID + ".desktop"
METAINFO_FILE = APP_ID + ".metainfo.xml"
ICON_NAME = APP_ID
INSTALL_URL: str = "https://manivasoftware.com.br/deskawake"
AUTOSTART_DAEMON = "deskawake-daemon.desktop"
AUTOSTART_WIDGET = "deskawake-widget.desktop"
AUTOSTART_ERROR = APP_ID + ".Error.AutostartFailed"
