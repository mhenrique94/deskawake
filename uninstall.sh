#!/usr/bin/env bash
set -euo pipefail
umask 022

DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"
SHARE="$DATA_HOME/deskawake"
BIN_DIR="$HOME/.local/bin"
SERVICE="$DATA_HOME/dbus-1/services/br.com.manivasoftware.DeskAwake.service"
DESKTOP_FILE="$DATA_HOME/applications/br.com.manivasoftware.DeskAwake.desktop"
METAINFO_FILE="$DATA_HOME/metainfo/br.com.manivasoftware.DeskAwake.metainfo.xml"
ICON_FILE="$DATA_HOME/icons/hicolor/scalable/apps/br.com.manivasoftware.DeskAwake.svg"
AUTOSTART_DIR="$CONFIG_HOME/autostart"
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/deskawake"
CONFIG_DIR="$CONFIG_HOME/deskawake"
PLASMOID_ID="br.com.manivasoftware.deskawake"
LEGACY_PLASMOID_ID="org.local.deskawake"
PLASMOID_DIR="$DATA_HOME/plasma/plasmoids/$PLASMOID_ID"
LEGACY_PLASMOID_DIR="$DATA_HOME/plasma/plasmoids/$LEGACY_PLASMOID_ID"
KPKG_TOOL=${KPKG_TOOL:-kpackagetool6}

DAEMON_NAME="br.com.manivasoftware.DeskAwake"
UI_NAME="br.com.manivasoftware.DeskAwake.Ui"
DAEMON_OBJECT="/br/com/manivasoftware/DeskAwake"
PURGE=0
PLASMOID_FAILED=0
GDBUS_BIN="$(command -v gdbus 2>/dev/null || true)"

usage() {
    cat <<'EOF'
Uso: ./uninstall.sh [--purge] [--help]

Remove a instalação do DeskAwake no perfil do usuário.

  --purge   remove também ~/.config/deskawake/
  --help    mostra esta ajuda

Sem --purge, a configuração do usuário é preservada.
EOF
}

log() {
    printf '%s\n' "$*"
}

warn() {
    printf 'aviso: %s\n' "$*"
}

die_usage() {
    printf 'uninstall.sh: %s\n' "$*" >&2
    exit 2
}

system_package_installed() {
    dpkg-query -W -f='${Status}' deskawake 2>/dev/null \
        | grep -q 'install ok installed' \
        || [[ -e /usr/lib/deskawake ]]
}

while (($#)); do
    case "$1" in
        --purge)
            PURGE=1
            ;;
        --help)
            usage
            exit 0
            ;;
        *)
            die_usage "flag desconhecida: $1"
            ;;
    esac
    shift
done

if [[ -z "${HOME:-}" || "$HOME" != /* ]]; then
    printf 'uninstall.sh: HOME inválido; caminho absoluto obrigatório\n' >&2
    exit 2
fi

if [[ -n "${XDG_DATA_HOME:-}" && "$XDG_DATA_HOME" != /* ]]; then
    printf 'uninstall.sh: XDG_DATA_HOME inválido; caminho absoluto obrigatório\n' >&2
    exit 2
fi

if [[ -n "${XDG_CONFIG_HOME:-}" && "$XDG_CONFIG_HOME" != /* ]]; then
    printf 'uninstall.sh: XDG_CONFIG_HOME inválido; caminho absoluto obrigatório\n' >&2
    exit 2
fi

if [[ -n "${XDG_STATE_HOME:-}" && "$XDG_STATE_HOME" != /* ]]; then
    printf 'uninstall.sh: XDG_STATE_HOME inválido; caminho absoluto obrigatório\n' >&2
    exit 2
fi

if system_package_installed; then
    warn "pacote deskawake instalado system-wide; ele não é removido por este script (use \"apt remove deskawake\")"
fi

name_has_owner() {
    local name="$1"
    local output

    [[ -n "$GDBUS_BIN" ]] || return 1
    output=$(
        "$GDBUS_BIN" call --session \
            --dest org.freedesktop.DBus \
            --object-path /org/freedesktop/DBus \
            --method org.freedesktop.DBus.NameHasOwner "$name" \
            2>/dev/null
    ) || return 1
    [[ "$output" == *true* ]]
}

get_owner_pid() {
    local name="$1"
    local output
    local pid

    [[ -n "$GDBUS_BIN" ]] || return 1
    output=$(
        "$GDBUS_BIN" call --session \
            --dest org.freedesktop.DBus \
            --object-path /org/freedesktop/DBus \
            --method org.freedesktop.DBus.GetConnectionUnixProcessID "$name" \
            2>/dev/null
    ) || return 1
    pid="$(
        printf '%s' "$output" \
            | sed -n 's/.*uint32 \([0-9][0-9]*\).*/\1/p' \
            | head -n1
    )"
    [[ -n "$pid" ]] || return 1
    printf '%s' "$pid"
}

wait_name_gone() {
    local name="$1"
    local seconds="$2"
    local attempt

    for ((attempt = 0; attempt < seconds * 10; attempt++)); do
        name_has_owner "$name" || return 0
        sleep 0.1
    done
    return 1
}

terminate_name() {
    local name="$1"
    local use_quit="$2"
    local pid
    local attempt

    [[ -n "$GDBUS_BIN" ]] || return 0
    name_has_owner "$name" || return 0

    if [[ "$use_quit" == "yes" ]]; then
        "$GDBUS_BIN" call --session \
            --dest "$name" \
            --object-path "$DAEMON_OBJECT" \
            --method "$name.Quit" \
            >/dev/null 2>&1 || true
        wait_name_gone "$name" 3 || true
    fi

    if name_has_owner "$name"; then
        pid="$(get_owner_pid "$name" || true)"
        if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
            kill -TERM "$pid" 2>/dev/null || true
            for ((attempt = 0; attempt < 20; attempt++)); do
                kill -0 "$pid" 2>/dev/null || return 0
                sleep 0.1
            done
            kill -KILL "$pid" 2>/dev/null || true
        fi
    fi
}

remove_one_plasmoid() {
    local directory="$1"
    local plugin_id="$2"

    [[ -d "$directory" ]] || return 0
    if command -v "$KPKG_TOOL" >/dev/null 2>&1; then
        "$KPKG_TOOL" -t Plasma/Applet -r "$plugin_id" >/dev/null 2>&1 || true
    fi
    if [[ -d "$directory" ]]; then
        rm -rf -- "$directory" 2>/dev/null || true
    fi
    if [[ -d "$directory" ]]; then
        warn "não foi possível remover o Plasmoid em \"$directory\""
        PLASMOID_FAILED=1
    fi
}

remove_plasmoid() {
    remove_one_plasmoid "$PLASMOID_DIR" "$PLASMOID_ID"
    remove_one_plasmoid "$LEGACY_PLASMOID_DIR" "$LEGACY_PLASMOID_ID"
}

terminate_name "$DAEMON_NAME" yes
terminate_name "$UI_NAME" no
remove_plasmoid

rm -f -- "$SERVICE"
rm -f -- "$DATA_HOME/dbus-1/services/org.local.DeskAwake.service"
rm -f -- "$DESKTOP_FILE"
rm -f -- "$METAINFO_FILE"
rm -f -- "$ICON_FILE"
rm -f -- "$AUTOSTART_DIR/deskawake-daemon.desktop"
rm -f -- "$AUTOSTART_DIR/deskawake-widget.desktop"
rm -f -- "$BIN_DIR/deskawake"
rm -f -- "$BIN_DIR/deskawake-launch"
rm -rf -- "$SHARE"

if ((PURGE)); then
    rm -rf -- "$STATE_DIR"
    rm -rf -- "$CONFIG_DIR"
fi

if command -v systemd-inhibit >/dev/null 2>&1 \
    && systemd-inhibit --list 2>/dev/null | grep -qi 'DeskAwake'; then
    warn "ainda há inibição do DeskAwake; inspecione com: systemd-inhibit --list"
fi

if ((PURGE)); then
    log "configuração e estado removidos: \"$CONFIG_DIR\", \"$STATE_DIR\""
else
    log "configuração e estado preservados: \"$CONFIG_DIR\", \"$STATE_DIR\" (use --purge para remover)"
fi

if ((PLASMOID_FAILED)); then
    warn "remoção do Plasmoid falhou; os demais arquivos foram removidos"
    exit 1
fi

log "desinstalação concluída"
