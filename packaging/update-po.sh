#!/usr/bin/env bash
set -euo pipefail
umask 022

REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd -- "$REPO_ROOT"

usage() {
    cat <<'EOF'
Uso: packaging/update-po.sh

Regenera po/deskawake.pot a partir do código e atualiza os catálogos .po
com msgmerge. Uso exclusivo do mantenedor.
EOF
}

die() {
    printf 'update-po.sh: %s\n' "$*" >&2
    exit 1
}

if [[ "${1:-}" == "--help" || "${1:-}" == "-h" ]]; then
    usage
    exit 0
fi

for tool in xgettext msgmerge; do
    command -v "$tool" >/dev/null 2>&1 \
        || die "ferramenta ausente: $tool (instale gettext)"
done

mkdir -p po

xgettext \
    --language=Python \
    --keyword=_ \
    --from-code=UTF-8 \
    --package-name=DeskAwake \
    --package-version="$(.venv/bin/python -c 'import core; print(core.__version__)')" \
    --add-location=file \
    -o po/deskawake.pot \
    core/cli.py core/daemon.py core/launcher.py core/notify.py \
    core/onboarding.py \
    core/state.py core/autostart.py core/inhibitors.py \
    ui_gtk/widget.py ui_gtk/theme.py

msgmerge --update --backup=none --quiet po/pt_BR.po po/deskawake.pot

printf 'update-po.sh: catálogos atualizados\n'
