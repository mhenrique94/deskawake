#!/usr/bin/env bash
set -euo pipefail
umask 022

REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd -- "$REPO_ROOT"

OUTPUT_DIR="dist"
DEB_ARGS=()

usage() {
    cat <<'EOF'
Uso: packaging/build-all.sh [--output DIR] [--allow-dirty]

Gera o .deb, o tarball do código e o pacote da KDE Store, e regenera o
SHA256SUMS com os três artefatos.
EOF
}

die() {
    printf 'build-all.sh: %s\n' "$*" >&2
    exit 1
}

die_usage() {
    printf 'build-all.sh: %s\n' "$*" >&2
    exit 2
}

while (($#)); do
    case "$1" in
        --output)
            [[ $# -ge 2 ]] || die_usage "--output exige um diretório"
            OUTPUT_DIR="$2"
            shift
            ;;
        --allow-dirty)
            DEB_ARGS+=(--allow-dirty)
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

VERSION="$(packaging/check-version.sh)" \
    || die "versão inconsistente entre os arquivos do projeto"

packaging/build-deb.sh --output "$OUTPUT_DIR" "${DEB_ARGS[@]}"
packaging/build-plasmoid.sh --output "$OUTPUT_DIR"

OUTPUT_DIR="$(cd -- "$OUTPUT_DIR" && pwd -P)"
(
    cd -- "$OUTPUT_DIR"
    sha256sum \
        "deskawake_${VERSION}_all.deb" \
        "deskawake-${VERSION}.tar.gz" \
        "br.com.manivasoftware.deskawake-${VERSION}.tar.gz" \
        >SHA256SUMS
    sha256sum -c SHA256SUMS
)

printf 'build-all.sh: artefatos em "%s"\n' "$OUTPUT_DIR"
