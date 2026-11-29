"""Autostart do daemon e do widget, opt-in pelos toggles."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from core.environment import is_flatpak
from core.i18n import _
from core.identity import (
    APP_ID,
    AUTOSTART_DAEMON,
    AUTOSTART_WIDGET,
)
from core.paths import xdg_config_home


class AutostartError(RuntimeError):
    """Falha ao gravar ou remover uma entrada de autostart."""


def _flatpak_mode(flatpak: bool | None) -> bool:
    return is_flatpak() if flatpak is None else flatpak


def autostart_dir(*, flatpak: bool | None = None) -> Path:
    if _flatpak_mode(flatpak):
        return Path.home() / ".config" / "autostart"
    return xdg_config_home() / "autostart"


def launcher_path() -> Path:
    return Path(__file__).resolve().parent.parent / "bin" / "deskawake-launch"


def _quote(path: str) -> str:
    if any(character.isspace() for character in path):
        return f'"{path}"'
    return path


def daemon_exec(*, flatpak: bool | None = None) -> str:
    if _flatpak_mode(flatpak):
        return (
            f"flatpak run --command=deskawake-launch {APP_ID} --daemon-only"
        )
    return f"{_quote(str(launcher_path()))} --daemon-only"


def widget_exec(*, flatpak: bool | None = None) -> str:
    if _flatpak_mode(flatpak):
        return f"flatpak run {APP_ID}"
    return _quote(str(launcher_path()))


def _entry(
    name: str,
    name_pt: str,
    comment: str,
    comment_pt: str,
    exec_line: str,
    extra: str = "",
) -> str:
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={name}\n"
        f"Name[pt_BR]={name_pt}\n"
        f"Comment={comment}\n"
        f"Comment[pt_BR]={comment_pt}\n"
        f"Exec={exec_line}\n"
        "Terminal=false\n"
        "NoDisplay=true\n"
        f"{extra}"
        "X-GNOME-Autostart-enabled=true\n"
    )


def _daemon_content(*, flatpak: bool | None = None) -> str:
    return _entry(
        "DeskAwake Daemon",
        "Daemon do DeskAwake",
        "Keeps the screen and system awake while active",
        "Mantém a tela e o sistema acordados quando ativado",
        daemon_exec(flatpak=flatpak),
    )


def _widget_content(*, flatpak: bool | None = None) -> str:
    return _entry(
        "DeskAwake",
        "DeskAwake",
        "DeskAwake widget",
        "Widget do DeskAwake",
        widget_exec(flatpak=flatpak),
        "OnlyShowIn=MATE;\n",
    )


def is_enabled(path: Path) -> bool:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    for line in text.splitlines():
        normalized = line.strip().lower()
        if normalized in ("hidden=true", "x-gnome-autostart-enabled=false"):
            return False
    return True


def _atomic_write(path: Path, content: str) -> None:
    descriptor = -1
    temporary = ""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(
            prefix=".deskawake-", suffix=".tmp", dir=path.parent
        )
        os.fchmod(descriptor, 0o644)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            descriptor = -1
            handle.write(content)
        os.replace(temporary, path)
        temporary = ""
    except OSError as exc:
        raise AutostartError(
            f"{_('could not write the autostart file')} {path}: {exc}"
        ) from exc
    finally:
        if descriptor >= 0:
            try:
                os.close(descriptor)
            except OSError:
                pass
        if temporary:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def _set(
    path: Path, enabled: bool, content: str
) -> None:
    if enabled:
        _atomic_write(path, content)
        return
    try:
        path.unlink(missing_ok=True)
    except OSError as exc:
        raise AutostartError(
            f"{_('could not remove the autostart file')} {path}: {exc}"
        ) from exc


def _get(path: Path) -> bool:
    return is_enabled(path)


def _daemon_path(*, flatpak: bool | None = None) -> Path:
    return autostart_dir(flatpak=flatpak) / AUTOSTART_DAEMON


def _widget_path(*, flatpak: bool | None = None) -> Path:
    return autostart_dir(flatpak=flatpak) / AUTOSTART_WIDGET


def get_daemon_autostart(*, flatpak: bool | None = None) -> bool:
    return _get(_daemon_path(flatpak=flatpak))


def set_daemon_autostart(enabled: bool, *, flatpak: bool | None = None) -> None:
    _set(
        _daemon_path(flatpak=flatpak),
        enabled,
        _daemon_content(flatpak=flatpak),
    )


def get_widget_autostart(*, flatpak: bool | None = None) -> bool:
    return _get(_widget_path(flatpak=flatpak))


def set_widget_autostart(enabled: bool, *, flatpak: bool | None = None) -> None:
    _set(
        _widget_path(flatpak=flatpak),
        enabled,
        _widget_content(flatpak=flatpak),
    )
