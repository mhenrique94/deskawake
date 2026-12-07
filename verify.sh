#!/usr/bin/env bash
set -euo pipefail
umask 022
export LC_ALL=C

APP_ID="br.com.manivasoftware.DeskAwake"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
SHARE="$DATA_HOME/deskawake"
LAUNCHER="$HOME/.local/bin/deskawake"
LAUNCH_BIN="$HOME/.local/bin/deskawake-launch"
SERVICE="$DATA_HOME/dbus-1/services/$APP_ID.service"
DESKTOP="${XDG_CURRENT_DESKTOP:-}"
KDE_POLL_SECONDS=8
MATE_POLL_SECONDS=3
SYSTEMD_POLL_SECONDS=3

FAILURES=0
LAST_OUTPUT=""
LAST_RC=0

usage() {
    cat <<'EOF'
Uso: ./verify.sh [--help]

Liga o DeskAwake, confere o estado D-Bus, o systemd-inhibit e o backend do
desktop, e desliga no final. O script sempre termina com o DeskAwake OFF.

  --help    mostra esta ajuda
EOF
}

log() {
    printf '%s\n' "$*"
}

warn() {
    printf 'aviso: %s\n' "$*"
}

fail() {
    printf 'verify.sh: %s\n' "$*" >&2
    exit 1
}

die_usage() {
    printf 'verify.sh: %s\n' "$*" >&2
    exit 2
}

check_ok() {
    printf '[ok] %s\n' "$*"
}

check_fail() {
    printf '[falha] %s\n' "$*"
    FAILURES=$((FAILURES + 1))
}

while (($#)); do
    case "$1" in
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
    printf 'verify.sh: HOME inválido; caminho absoluto obrigatório\n' >&2
    exit 2
fi

if [[ -n "${XDG_DATA_HOME:-}" && "$XDG_DATA_HOME" != /* ]]; then
    printf 'verify.sh: XDG_DATA_HOME inválido; caminho absoluto obrigatório\n' >&2
    exit 2
fi

resolve_binary() {
    local candidate

    for candidate in "$LAUNCHER" "$SHARE/bin/deskawake" "/usr/bin/deskawake"; do
        if [[ -x "$candidate" ]]; then
            printf '%s' "$candidate"
            return 0
        fi
    done
    return 1
}

resolve_launcher() {
    local candidate

    for candidate in "$LAUNCH_BIN" "$SHARE/bin/deskawake-launch" "/usr/bin/deskawake-launch"; do
        if [[ -x "$candidate" ]]; then
            printf '%s' "$candidate"
            return 0
        fi
    done
    return 1
}

resolve_service() {
    local candidate

    for candidate in "$SERVICE" "/usr/share/dbus-1/services/$APP_ID.service"; do
        if [[ -f "$candidate" ]]; then
            printf '%s' "$candidate"
            return 0
        fi
    done
    return 1
}

warn_duplicate_installations() {
    local has_user=0
    local has_system=0

    if [[ -x "$LAUNCHER" || -x "$SHARE/bin/deskawake" ]]; then
        has_user=1
    fi
    if [[ -x "/usr/bin/deskawake" ]]; then
        has_system=1
    fi
    if ((has_user && has_system)); then
        warn "instalações per-user e system-wide detectadas; a per-user tem precedência no PATH"
    fi

    if command -v flatpak >/dev/null 2>&1 \
        && flatpak list --app --columns=application 2>/dev/null | grep -qx "$APP_ID"; then
        warn "Flatpak instalado em ~/.var/app/$APP_ID; ele é independente desta instalação"
    fi
}

DESKAWAKE="$(resolve_binary || true)"
LAUNCHER_BIN="$(resolve_launcher || true)"
if [[ -z "$DESKAWAKE" ]] || [[ -z "$LAUNCHER_BIN" ]] \
    || [[ ! -f "$(resolve_service || true)" ]]; then
    fail "DeskAwake não instalado; rode ./install.sh ou instale o .deb de um release"
fi

warn_duplicate_installations

for tool in gdbus systemd-inhibit; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        fail "dependência de diagnóstico ausente: $tool"
    fi
done

cleanup() {
    "$DESKAWAKE" off >/dev/null 2>&1 || true
}

trap 'cleanup' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

capture_action() {
    local action="$1"
    local output
    local rc

    set +e
    output=$("$DESKAWAKE" "$action" 2>/dev/null)
    rc=$?
    set -e
    LAST_OUTPUT="$output"
    LAST_RC="$rc"
}

systemd_has_deskawake() {
    local output

    output="$(systemd-inhibit --list 2>/dev/null)" || return 1
    grep -qi 'DeskAwake' <<<"$output" || return 1
}

check_systemd_on() {
    local attempt

    for ((attempt = 0; attempt < SYSTEMD_POLL_SECONDS * 10; attempt++)); do
        if systemd_has_deskawake; then
            check_ok "systemd-inhibit contém DeskAwake"
            return
        fi
        sleep 0.1
    done

    check_fail "systemd-inhibit contém DeskAwake"
}

mate_get_inhibitors() {
    gdbus call --session \
        --dest org.mate.ScreenSaver \
        --object-path /org/mate/ScreenSaver \
        --method org.mate.ScreenSaver.GetInhibitors \
        2>/dev/null
}

kde_active_inhibitions() {
    gdbus call --session \
        --dest org.kde.Solid.PowerManagement \
        --object-path /org/kde/Solid/PowerManagement/PolicyAgent \
        --method org.freedesktop.DBus.Properties.Get \
        org.kde.Solid.PowerManagement.PolicyAgent \
        ActiveInhibitions \
        2>/dev/null
}

kde_has_inhibition() {
    gdbus call --session \
        --dest org.kde.Solid.PowerManagement \
        --object-path /org/kde/Solid/PowerManagement/PolicyAgent \
        --method org.kde.Solid.PowerManagement.PolicyAgent.HasInhibition 4 \
        2>/dev/null || true
}

check_mate_on() {
    local output=""
    local attempt
    local found=0

    for ((attempt = 0; attempt < MATE_POLL_SECONDS * 10; attempt++)); do
        if output="$(mate_get_inhibitors)"; then
            if printf '%s' "$output" | grep -qi 'deskawake'; then
                found=1
                break
            fi
        fi
        sleep 0.1
    done

    if ((found)); then
        check_ok "GetInhibitors contém deskawake"
    else
        check_fail "GetInhibitors contém deskawake"
    fi

    if command -v mate-screensaver-command >/dev/null 2>&1; then
        if output="$(mate-screensaver-command -q 2>/dev/null)"; then
            if printf '%s' "$output" | grep -qiE 'deskawake|inibida'; then
                check_ok "mate-screensaver-command -q lista o DeskAwake"
            else
                check_fail "mate-screensaver-command -q lista o DeskAwake"
            fi
        else
            check_fail "mate-screensaver-command -q lista o DeskAwake"
        fi
    fi
}

check_mate_off() {
    local output=""
    local attempt
    local queried=0
    local released=0

    for ((attempt = 0; attempt < MATE_POLL_SECONDS * 10; attempt++)); do
        if output="$(mate_get_inhibitors)"; then
            queried=1
            if ! printf '%s' "$output" | grep -qi 'deskawake'; then
                released=1
                break
            fi
        fi
        sleep 0.1
    done

    if ((released)); then
        check_ok "GetInhibitors liberou deskawake"
    elif ((queried)); then
        check_fail "GetInhibitors liberou deskawake"
    else
        check_fail "GetInhibitors inacessível após o OFF"
    fi

    if command -v mate-screensaver-command >/dev/null 2>&1; then
        if output="$(mate-screensaver-command -q 2>/dev/null)"; then
            if printf '%s' "$output" | grep -qi 'deskawake'; then
                check_fail "mate-screensaver-command -q sem deskawake"
            else
                check_ok "mate-screensaver-command -q sem deskawake"
            fi
        else
            check_fail "mate-screensaver-command -q acessível após o OFF"
        fi
    fi
}

check_kde_on() {
    local output=""
    local attempt
    local found=0

    for ((attempt = 0; attempt < KDE_POLL_SECONDS * 10; attempt++)); do
        if output="$(kde_active_inhibitions)"; then
            if printf '%s' "$output" | grep -qi 'deskawake' \
                && printf '%s' "$output" | grep -qi 'DeskAwake active'; then
                found=1
                break
            fi
        fi
        sleep 0.1
    done

    if ((found)); then
        check_ok "ActiveInhibitions contém deskawake / DeskAwake active"
    else
        check_fail "ActiveInhibitions contém deskawake / DeskAwake active"
    fi

    output="$(kde_has_inhibition)"
    if printf '%s' "$output" | grep -qi 'true'; then
        check_ok "HasInhibition(4) = true"
    else
        check_fail "HasInhibition(4) = true"
    fi
}

check_kde_off() {
    local output=""
    local attempt
    local queried=0
    local released=0

    for ((attempt = 0; attempt < KDE_POLL_SECONDS * 10; attempt++)); do
        if output="$(kde_active_inhibitions)"; then
            queried=1
            if ! printf '%s' "$output" | grep -qi 'deskawake'; then
                released=1
                break
            fi
        fi
        sleep 0.1
    done

    if ((released)); then
        check_ok "ActiveInhibitions liberou deskawake"
    elif ((queried)); then
        check_fail "ActiveInhibitions liberou deskawake"
    else
        check_fail "ActiveInhibitions inacessível após o OFF"
    fi

    output="$(kde_has_inhibition)"
    log "informativo: HasInhibition(4) = $output"
}

capture_action off

capture_action on
if [[ "$LAST_RC" -eq 0 && "$LAST_OUTPUT" == "on" ]]; then
    check_ok "daemon respondeu on"
else
    check_fail "daemon respondeu on"
fi

check_systemd_on

capture_action status
if [[ "$LAST_RC" -eq 0 && "$LAST_OUTPUT" == "on" ]]; then
    check_ok "status = on"
else
    check_fail "status = on"
fi

shopt -s nocasematch
if [[ "$DESKTOP" == *"mate"* ]]; then
    check_mate_on
elif [[ "$DESKTOP" == *"kde"* || "$DESKTOP" == *"plasma"* ]]; then
    check_kde_on
else
    warn "desktop desconhecido: executando apenas as checagens genéricas"
fi
shopt -u nocasematch

capture_action off
if [[ "$LAST_RC" -eq 0 && "$LAST_OUTPUT" == "off" ]]; then
    check_ok "daemon respondeu off"
else
    check_fail "daemon respondeu off"
fi

for ((attempt = 0; attempt < SYSTEMD_POLL_SECONDS * 10; attempt++)); do
    systemd_has_deskawake || break
    sleep 0.1
done

if systemd_has_deskawake; then
    check_fail "sem systemd-inhibit órfão"
else
    check_ok "sem systemd-inhibit órfão"
fi

capture_action status
if [[ "$LAST_RC" -eq 1 && "$LAST_OUTPUT" == "off" ]]; then
    check_ok "status = off"
else
    check_fail "status = off"
fi

shopt -s nocasematch
if [[ "$DESKTOP" == *"mate"* ]]; then
    check_mate_off
elif [[ "$DESKTOP" == *"kde"* || "$DESKTOP" == *"plasma"* ]]; then
    check_kde_off
fi
shopt -u nocasematch

if ((FAILURES == 0)); then
    log "verify: OK"
    exit 0
fi

log "verify: FALHOU"
exit 1
