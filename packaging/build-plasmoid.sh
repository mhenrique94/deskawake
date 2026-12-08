#!/usr/bin/env bash
set -euo pipefail
umask 022

REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd -- "$REPO_ROOT"

PLASMOID_ID="br.com.manivasoftware.deskawake"
PLASMOID_DOMAIN="plasma_applet_${PLASMOID_ID}"
OUTPUT_DIR="dist"
STAGE=""
PACKAGEROOT=""

usage() {
    cat <<'EOF'
Uso: packaging/build-plasmoid.sh [--output DIR]

Empacota o Plasmoid para a KDE Store em
br.com.manivasoftware.deskawake-<versão>.tar.gz.
EOF
}

die() {
    printf 'build-plasmoid.sh: %s\n' "$*" >&2
    exit 1
}

die_usage() {
    printf 'build-plasmoid.sh: %s\n' "$*" >&2
    exit 2
}

cleanup() {
    if [[ -n "$STAGE" && -d "$STAGE" ]]; then
        rm -rf -- "$STAGE"
    fi
    if [[ -n "$PACKAGEROOT" && -d "$PACKAGEROOT" ]]; then
        rm -rf -- "$PACKAGEROOT"
    fi
}

trap cleanup EXIT

while (($#)); do
    case "$1" in
        --output)
            [[ $# -ge 2 ]] || die_usage "--output exige um diretório"
            OUTPUT_DIR="$2"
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

for tool in tar gzip python3 msgfmt; do
    command -v "$tool" >/dev/null 2>&1 \
        || die "ferramenta ausente: $tool (instale gettext para msgfmt)"
done

VERSION="$(packaging/check-version.sh)" \
    || die "versão inconsistente entre os arquivos do projeto"

METADATA_ID="$(python3 -c 'import json, pathlib; print(json.loads(pathlib.Path("plasmoid/metadata.json").read_text(encoding="utf-8"))["KPlugin"]["Id"])')"
[[ "$METADATA_ID" == "$PLASMOID_ID" ]] \
    || die "ID inesperado em plasmoid/metadata.json: $METADATA_ID"

CATALOG="po/$PLASMOID_DOMAIN.po"
[[ -f "$CATALOG" ]] || die "catálogo ausente: $CATALOG"

mkdir -p -- "$OUTPUT_DIR"
OUTPUT_DIR="$(cd -- "$OUTPUT_DIR" && pwd -P)"
TARBALL="$OUTPUT_DIR/${PLASMOID_ID}-${VERSION}.tar.gz"

STAGE="$(mktemp -d)/$PLASMOID_ID"
mkdir -p -- "$STAGE/contents/locale/pt_BR/LC_MESSAGES"
cp -a -- plasmoid/metadata.json "$STAGE/metadata.json"
cp -a -- plasmoid/contents/. "$STAGE/contents/"
cp -a -- LICENSE "$STAGE/LICENSE"

msgfmt --check \
    -o "$STAGE/contents/locale/pt_BR/LC_MESSAGES/$PLASMOID_DOMAIN.mo" \
    "$CATALOG" \
    || die "falha ao compilar $CATALOG"

for path in \
    metadata.json \
    contents/ui/main.qml \
    contents/config/main.xml \
    "contents/locale/pt_BR/LC_MESSAGES/$PLASMOID_DOMAIN.mo" \
    LICENSE; do
    [[ -e "$STAGE/$path" ]] || die "arquivo ausente no pacote: $path"
done

if command -v kpackagetool6 >/dev/null 2>&1; then
    PACKAGEROOT="$(mktemp -d)"
    kpackagetool6 -t Plasma/Applet -i "$STAGE" --packageroot "$PACKAGEROOT" \
        || die "kpackagetool6 rejeitou o pacote do Plasmoid"
fi

tar --sort=name --mtime="@$(git log -1 --format=%ct)" \
    --owner=0 --group=0 --numeric-owner \
    -czf "$TARBALL" -C "$STAGE" .

printf 'artefato gerado em "%s":\n  %s\n' \
    "$OUTPUT_DIR" "$(basename -- "$TARBALL")"
