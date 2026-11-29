#!/usr/bin/env bash
set -euo pipefail
umask 022

REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd -- "$REPO_ROOT"

usage() {
    cat <<'EOF'
Uso: packaging/check-version.sh

Imprime a versão do DeskAwake e falha se core/__init__.py, pyproject.toml,
plasmoid/metadata.json e packaging/debian/changelog divergirem.
EOF
}

die() {
    printf 'check-version.sh: %s\n' "$*" >&2
    exit 1
}

if [[ "${1:-}" == "--help" || "${1:-}" == "-h" ]]; then
    usage
    exit 0
fi

VERSION="$(python3 -c 'import core; print(core.__version__)')"
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] \
    || die "versão inválida em core.__version__: $VERSION"

PYPROJECT_VERSION="$(sed -n 's/^[[:space:]]*version[[:space:]]*=[[:space:]]*"\([^"]*\)".*/\1/p' pyproject.toml | head -n1)"
[[ "$PYPROJECT_VERSION" == "$VERSION" ]] \
    || die "versão divergente em pyproject.toml: $PYPROJECT_VERSION (core: $VERSION)"

METADATA_VERSION="$(python3 -c 'import json, pathlib; print(json.loads(pathlib.Path("plasmoid/metadata.json").read_text(encoding="utf-8"))["KPlugin"]["Version"])')"
[[ "$METADATA_VERSION" == "$VERSION" ]] \
    || die "versão divergente em plasmoid/metadata.json: $METADATA_VERSION (core: $VERSION)"

CHANGELOG_VERSION="$(sed -n '1s/^deskawake (\([^)]*\)).*/\1/p' packaging/debian/changelog)"
[[ "$CHANGELOG_VERSION" == "$VERSION" ]] \
    || die "versão divergente em packaging/debian/changelog: $CHANGELOG_VERSION (core: $VERSION)"

printf '%s\n' "$VERSION"
