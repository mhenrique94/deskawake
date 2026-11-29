#!/usr/bin/env bash
set -euo pipefail
umask 022

REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
cd -- "$REPO_ROOT"

APP_ID="br.com.manivasoftware.DeskAwake"
MANIFEST="packaging/flatpak/$APP_ID.yml"
BUILD_DIR="build-dir"
BUILDER="org.flatpak.Builder"

usage() {
    cat <<'EOF'
Uso: packaging/flatpak/test-flatpak.sh [--build-dir DIR] [--help]

Valida o manifesto humano do Flatpak com org.flatpak.Builder e
flatpak-builder-lint. Sem manifesto, explica o que falta e sai com 0.
EOF
}

log() {
    printf '%s\n' "$*"
}

die_usage() {
    printf 'test-flatpak.sh: %s\n' "$*" >&2
    exit 2
}

while (($#)); do
    case "$1" in
        --build-dir)
            [[ $# -ge 2 ]] || die_usage "--build-dir exige um diretório"
            BUILD_DIR="$2"
            shift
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

if [[ ! -f "$MANIFEST" ]]; then
    log "test-flatpak.sh: manifesto ausente ($MANIFEST)."
    log "O manifesto é escrito pelo mantenedor, conforme a política de IA do Flathub."
    exit 0
fi

if ! command -v flatpak >/dev/null 2>&1; then
    log "test-flatpak.sh: flatpak ausente; instale flatpak e $BUILDER."
    exit 0
fi

flatpak run --command=flatpak-builder "$BUILDER" \
    --user --install --force-clean "$BUILD_DIR" "$MANIFEST"

flatpak run --command=flatpak-builder-lint "$BUILDER" \
    manifest "$MANIFEST"

if command -v flatpak-builder-lint >/dev/null 2>&1; then
    flatpak-builder-lint manifest "$MANIFEST"
fi

week_ok=1
if command -v flatpak >/dev/null 2>&1; then
    if ! flatpak run "$APP_ID" --help >/dev/null 2>&1; then
        week_ok=0
    fi
fi

if ((week_ok)); then
    log "test-flatpak.sh: build, lint e execução básica OK"
else
    log "test-flatpak.sh: build e lint OK; valide a execução no MATE e no KDE"
fi
