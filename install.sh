#!/usr/bin/env bash
set -euo pipefail
umask 022

REPO_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
SHARE="${XDG_DATA_HOME:-$HOME/.local/share}/deskawake"
BIN_DIR="$HOME/.local/bin"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
SERVICE_DIR="$DATA_HOME/dbus-1/services"
APPS_DIR="$DATA_HOME/applications"
METAINFO_DIR="$DATA_HOME/metainfo"
ICON_DIR="$DATA_HOME/icons/hicolor/scalable/apps"
PLASMOID_ID="br.com.manivasoftware.deskawake"
PLASMOID_DIR="$DATA_HOME/plasma/plasmoids/$PLASMOID_ID"
LEGACY_PLASMOID_DIR="$DATA_HOME/plasma/plasmoids/org.local.deskawake"
LEGACY_AUTOSTART_DIR="$HOME/.config/autostart"
KPKG_TOOL=${KPKG_TOOL:-kpackagetool6}

TARGET=""
INSTALL_DEPS=0
WANT_GTK=0
WANT_KDE=0
KPKG_AVAILABLE=1
STAGE=""
TEMP_FILES=()

usage() {
    cat <<'EOF'
Uso: ./install.sh [--all | --only-mate | --only-kde] [--install-deps] [--help]

Instala o DeskAwake no perfil do usuário, sem gravar fora do HOME.

  --all          instala todos os alvos disponíveis (daemon, GTK e Plasmoid)
  --only-mate    instala o daemon e a UI GTK do MATE
  --only-kde     instala o daemon e o Plasmoid do Plasma
  --install-deps mostra os comandos apt e verifica as dependências
  --help         mostra esta ajuda

Sem uma flag de alvo, o desktop é detectado por XDG_CURRENT_DESKTOP.

Exemplos:
  ./install.sh                  # detecta MATE ou KDE automaticamente
  ./install.sh --only-mate      # daemon + widget GTK
  ./install.sh --all            # instala tudo o que estiver disponível

Este instalador não requer privilégios administrativos.
EOF
}

log() {
    printf '%s\n' "$*"
}

warn() {
    printf 'aviso: %s\n' "$*"
}

die() {
    printf 'install.sh: %s\n' "$*" >&2
    exit 1
}

die_usage() {
    printf 'install.sh: %s\n' "$*" >&2
    exit 2
}

system_package_installed() {
    dpkg-query -W -f='${Status}' deskawake 2>/dev/null \
        | grep -q 'install ok installed' \
        || [[ -e /usr/lib/deskawake ]]
}

refuse_system_package() {
    if system_package_installed; then
        die "pacote deskawake instalado system-wide; remova com \"apt remove deskawake\" ou use /usr/bin/deskawake"
    fi
}

cleanup() {
    local file
    for file in "${TEMP_FILES[@]}"; do
        rm -rf -- "$file"
    done
    if [[ -n "$STAGE" && -d "$STAGE" ]]; then
        rm -rf -- "$STAGE"
    fi
}

trap cleanup EXIT

set_target() {
    if [[ -n "$TARGET" && "$TARGET" != "$1" ]]; then
        die_usage "flags de alvo mutuamente exclusivas"
    fi
    TARGET="$1"
}

while (($#)); do
    case "$1" in
        --all)
            set_target all
            ;;
        --only-mate)
            set_target mate
            ;;
        --only-kde)
            set_target kde
            ;;
        --install-deps)
            INSTALL_DEPS=1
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
    printf 'install.sh: HOME inválido; caminho absoluto obrigatório\n' >&2
    exit 2
fi

if [[ -n "${XDG_DATA_HOME:-}" && "$XDG_DATA_HOME" != /* ]]; then
    printf 'install.sh: XDG_DATA_HOME inválido; caminho absoluto obrigatório\n' >&2
    exit 2
fi

if [[ "$INSTALL_DEPS" -eq 0 ]]; then
    refuse_system_package
fi

if [[ -z "$TARGET" && "$INSTALL_DEPS" -eq 0 ]]; then
    desktop="${XDG_CURRENT_DESKTOP:-}"
    # O Plasma expõe "KDE" ou "PLASMA" em XDG_CURRENT_DESKTOP.
    shopt -s nocasematch
    if [[ "$desktop" == *"mate"* ]]; then
        TARGET="mate"
    elif [[ "$desktop" == *"kde"* || "$desktop" == *"plasma"* ]]; then
        TARGET="kde"
    else
        shopt -u nocasematch
        die_usage "não foi possível detectar o desktop (XDG_CURRENT_DESKTOP); use --only-mate, --only-kde ou --all"
    fi
    shopt -u nocasematch
fi

case "$TARGET" in
    all)
        WANT_GTK=1
        WANT_KDE=1
        ;;
    mate)
        WANT_GTK=1
        ;;
    kde)
        WANT_KDE=1
        ;;
esac

have_command() {
    command -v "$1" >/dev/null 2>&1
}

have_python_module() {
    python3 -c "import $1" >/dev/null 2>&1
}

have_gtk() {
    python3 -c 'import gi; gi.require_version("Gtk", "3.0"); from gi.repository import Gtk' >/dev/null 2>&1
}

have_kpackage_tool() {
    command -v "$KPKG_TOOL" >/dev/null 2>&1
}

kpackage_status() {
    if have_kpackage_tool; then
        printf 'ok'
    else
        printf 'ausente'
    fi
}

universal_deps_ok() {
    have_command python3 \
        && have_python_module gi \
        && have_python_module dbus \
        && have_command systemd-inhibit \
        && have_command gdbus
}

dep_status() {
    if have_command "$1"; then
        printf 'ok'
    else
        printf 'ausente'
    fi
}

module_status() {
    if have_python_module "$1"; then
        printf 'ok'
    else
        printf 'ausente'
    fi
}

print_deps() {
    printf '%s\n' "Dependências obrigatórias (runtime):"
    printf '%s\n' "  apt install python3-gi python3-dbus systemd libglib2.0-bin"
    printf '\n%s\n' "Build das traduções:"
    printf '%s\n' "  apt install gettext"
    printf '\n%s\n' "KDE (necessário apenas para o Plasmoid):"
    printf '%s\n' "  apt install kpackagetool6"
    printf '\n%s\n' "Opcional (fonte Inter):"
    printf '%s\n' "  apt install fonts-inter"
    printf '\n%s\n' "Verificação:"
    printf '  %-16s %s\n' "python3" "$(dep_status python3)"
    printf '  %-16s %s\n' "gi" "$(module_status gi)"
    printf '  %-16s %s\n' "dbus" "$(module_status dbus)"
    printf '  %-16s %s\n' "systemd-inhibit" "$(dep_status systemd-inhibit)"
    printf '  %-16s %s\n' "gdbus" "$(dep_status gdbus)"
    printf '  %-16s %s\n' "msgfmt" "$(dep_status msgfmt)"
    printf '  %-16s %s\n' "kpackagetool6" "$(kpackage_status)"
}

check_install_deps() {
    local missing=()
    local name

    have_command python3 || missing+=("python3")
    have_python_module gi || missing+=("gi")
    have_python_module dbus || missing+=("dbus")
    have_command systemd-inhibit || missing+=("systemd-inhibit")
    have_command gdbus || missing+=("gdbus")
    have_command msgfmt || missing+=("msgfmt (gettext)")

    if ((${#missing[@]})); then
        for name in "${missing[@]}"; do
            warn "dependência ausente: $name"
        done
        die "dependência obrigatória ausente; rode ./install.sh --install-deps"
    fi

    if ((WANT_GTK)) && ! have_gtk; then
        die "dependência ausente: Gtk 3.0; rode ./install.sh --install-deps"
    fi

    if ((WANT_KDE)) && ! have_kpackage_tool; then
        if [[ "$TARGET" == "kde" ]]; then
            printf '%s\n' "alvo KDE indisponível: kpackagetool6 ausente" >&2
            exit 1
        fi
        KPKG_AVAILABLE=0
        printf '%s\n' "KDE indisponível: kpackagetool6 ausente"
    fi
}

escape_sed() {
    local value="$1"
    value="${value//\\/\\\\}"
    value="${value//&/\\&}"
    value="${value//|/\\|}"
    printf '%s' "$value"
}

exec_value() {
    if [[ "$SHARE/bin/deskawake" == *" "* ]]; then
        printf '"%s"' "$SHARE/bin/deskawake"
    else
        printf '%s' "$SHARE/bin/deskawake"
    fi
}

launcher_value() {
    if [[ "$SHARE/bin/deskawake-launch" == *" "* ]]; then
        printf '"%s"' "$SHARE/bin/deskawake-launch"
    else
        printf '%s' "$SHARE/bin/deskawake-launch"
    fi
}

render_template() {
    local source_file="$1"
    local target_file="$2"
    local value
    local tmp

    value="$(escape_sed "$(exec_value)")"
    mkdir -p -- "$(dirname -- "$target_file")"
    tmp="$(mktemp "${target_file}.XXXXXX")"
    TEMP_FILES+=("$tmp")
    sed "s|@EXEC@|${value}|g" "$source_file" >"$tmp"
    if grep -q '@EXEC@' "$tmp"; then
        rm -f -- "$tmp"
        die "template não renderizado: $target_file"
    fi
    chmod 644 "$tmp"
    mv -- "$tmp" "$target_file"
}

write_wrapper() {
    local name="$1"
    local target="$BIN_DIR/$name"
    local tmp
    local launcher_path
    local escaped

    mkdir -p -- "$BIN_DIR"
    tmp="$(mktemp "${target}.XXXXXX")"
    TEMP_FILES+=("$tmp")
    launcher_path="$SHARE/bin/$name"
    escaped=${launcher_path//\'/\'\\\'\'}
    {
        printf '#!/bin/sh\n'
        printf "exec '%s' \"\$@\"\n" "$escaped"
    } >"$tmp"
    chmod 755 "$tmp"
    mv -- "$tmp" "$target"
}

write_launcher() {
    write_wrapper deskawake
    write_wrapper deskawake-launch
}

stage_share() {
    STAGE="$SHARE.new.$$"
    rm -rf -- "$STAGE"
    mkdir -p -- "$STAGE"

    cp -a -- "$REPO_DIR/core" "$STAGE/core"
    mkdir -p -- "$STAGE/bin"
    cp -a -- "$REPO_DIR/bin/deskawake" "$STAGE/bin/deskawake"
    cp -a -- "$REPO_DIR/bin/deskawake-launch" "$STAGE/bin/deskawake-launch"
    chmod 755 "$STAGE/bin/deskawake" "$STAGE/bin/deskawake-launch"
    cp -a -- "$REPO_DIR/assets" "$STAGE/assets"
    rm -rf -- "$STAGE/assets/screenshots"

    if ((WANT_GTK)); then
        cp -a -- "$REPO_DIR/ui_gtk" "$STAGE/ui_gtk"
    fi

    mkdir -p -- "$STAGE/locale/pt_BR/LC_MESSAGES"
    msgfmt --check -o "$STAGE/locale/pt_BR/LC_MESSAGES/deskawake.mo" \
        "$REPO_DIR/po/pt_BR.po" \
        || die "falha ao compilar po/pt_BR.po"

    find "$STAGE" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true
    find "$STAGE" \
        \( -name '*.pyc' -o -name '*.pyo' -o -name '*.pyd' \) \
        -delete 2>/dev/null || true

    rm -rf -- "$SHARE"
    mv -- "$STAGE" "$SHARE"
    STAGE=""
}

install_plasmoid() {
    local mode="-i"
    local stage
    local domain="plasma_applet_$PLASMOID_ID"

    if [[ -d "$PLASMOID_DIR" ]]; then
        mode="-u"
    fi

    stage="$(mktemp -d)"
    TEMP_FILES+=("$stage")
    cp -a -- "$REPO_DIR/plasmoid/metadata.json" "$stage/metadata.json"
    cp -a -- "$REPO_DIR/plasmoid/contents" "$stage/contents"
    cp -a -- "$REPO_DIR/LICENSE" "$stage/LICENSE"
    mkdir -p -- "$stage/contents/locale/pt_BR/LC_MESSAGES"
    msgfmt --check \
        -o "$stage/contents/locale/pt_BR/LC_MESSAGES/$domain.mo" \
        "$REPO_DIR/po/$domain.po" \
        || return 1

    if "$KPKG_TOOL" -t Plasma/Applet "$mode" "$stage"; then
        return 0
    fi

    if [[ "$mode" == "-u" ]]; then
        warn "atualização do Plasmoid falhou; tentando instalação limpa"
        "$KPKG_TOOL" -t Plasma/Applet -i "$stage" || return 1
        return 0
    fi

    return 1
}

install_desktop_files() {
    local exec_line
    exec_line="$(escape_sed "$(launcher_value)")"

    mkdir -p -- "$APPS_DIR" "$METAINFO_DIR" "$ICON_DIR"
    sed "s|^Exec=.*|Exec=${exec_line}|" \
        "$REPO_DIR/data/br.com.manivasoftware.DeskAwake.desktop" \
        >"$APPS_DIR/br.com.manivasoftware.DeskAwake.desktop"
    install -m 644 \
        "$REPO_DIR/data/br.com.manivasoftware.DeskAwake.metainfo.xml" \
        "$METAINFO_DIR/br.com.manivasoftware.DeskAwake.metainfo.xml"
    install -m 644 "$REPO_DIR/assets/br.com.manivasoftware.DeskAwake.svg" \
        "$ICON_DIR/br.com.manivasoftware.DeskAwake.svg"
}

cleanup_legacy() {
    # Remove apenas os caminhos da instalação per-user anterior.
    rm -f -- "$SERVICE_DIR/org.local.DeskAwake.service"
    rm -rf -- "$LEGACY_PLASMOID_DIR"

    # A 0.1.0 criava autostart incondicional; a 0.2.0 é opt-in. Remove só as
    # entradas antigas (Exec aponta para bin/deskawake), preservando as novas
    # (bin/deskawake-launch) que o usuário tenha ativado pelos toggles.
    local entry
    for entry in \
        "$LEGACY_AUTOSTART_DIR/deskawake-daemon.desktop" \
        "$LEGACY_AUTOSTART_DIR/deskawake-widget.desktop"; do
        [[ -f "$entry" ]] || continue
        if grep -Eq '^Exec=.*/bin/deskawake"?([[:space:]]|$)' "$entry"; then
            rm -f -- "$entry"
        fi
    done
}

if ((INSTALL_DEPS)); then
    print_deps
fi

if [[ -z "$TARGET" ]]; then
    if universal_deps_ok; then
        exit 0
    fi
    exit 1
fi

if ((INSTALL_DEPS)) && system_package_installed; then
    check_install_deps
    warn "pacote deskawake instalado system-wide; o perfil per-user não é instalado por este script (use /usr/bin/deskawake)"
    exit 0
fi

check_install_deps

stage_share

write_launcher
cleanup_legacy
render_template \
    "$REPO_DIR/data/br.com.manivasoftware.DeskAwake.service" \
    "$SERVICE_DIR/br.com.manivasoftware.DeskAwake.service"
install_desktop_files

if ((WANT_KDE && KPKG_AVAILABLE)); then
    if ! install_plasmoid; then
        die "falha ao instalar o Plasmoid: $KPKG_TOOL"
    fi
fi

if ((WANT_GTK)) && [[ "${XDG_SESSION_TYPE:-}" == "wayland" || -n "${WAYLAND_DISPLAY:-}" ]]; then
    warn "sessão Wayland detectada: o widget GTK exige X11; no KDE use o Plasmoid"
fi

log "instalação concluída (alvo: $TARGET)"
log "código: \"$SHARE\""
log "launcher: \"$BIN_DIR/deskawake\" e \"$BIN_DIR/deskawake-launch\""
log "serviço D-Bus: \"$SERVICE_DIR/br.com.manivasoftware.DeskAwake.service\""
log "entrada de menu: \"$APPS_DIR/br.com.manivasoftware.DeskAwake.desktop\""

if ((WANT_KDE && KPKG_AVAILABLE)); then
    log "Plasmoid: \"$PLASMOID_DIR\""
fi

if ((WANT_KDE && !KPKG_AVAILABLE)); then
    log "daemon+GTK instalados; o Plasmoid não foi instalado (KDE indisponível)"
fi

if ((WANT_GTK)); then
    log "próximo passo: abra \"DeskAwake\" no menu; o autostart é opcional e fica no menu do widget"
fi

if ((WANT_KDE && KPKG_AVAILABLE)); then
    log "próximo passo: adicione o DeskAwake em \"Adicionar widgets\" do Plasma"
    log "o autostart do daemon é opcional e fica no menu do Plasmoid"
fi

case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *)
        warn "\"$BIN_DIR\" não está no PATH; adicione ao seu shell para usar o comando deskawake"
        ;;
esac

log "se o daemon já estiver em execução, ele continua com a versão anterior até o próximo login ou reinício"
