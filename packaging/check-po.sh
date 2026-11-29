#!/usr/bin/env bash
set -euo pipefail
umask 022

usage() {
    cat <<'EOF'
Uso: packaging/check-po.sh ARQUIVO.po

Valida sintaxe, entradas fuzzy e mensagens não traduzidas do catálogo.
EOF
}

die() {
    printf 'check-po.sh: %s\n' "$*" >&2
    exit 1
}

if [[ $# -eq 1 && ( "$1" == "--help" || "$1" == "-h" ) ]]; then
    usage
    exit 0
fi

if [[ $# -ne 1 ]]; then
    usage >&2
    exit 2
fi

PO="$1"
[[ -f "$PO" ]] || die "catálogo não encontrado: $PO"

for tool in msgfmt msgattrib; do
    command -v "$tool" >/dev/null 2>&1 \
        || die "ferramenta ausente: $tool (instale gettext)"
done

msgfmt --check -o /dev/null -- "$PO" \
    || die "catálogo inválido: $PO"

if msgattrib --only-fuzzy --no-obsolete -- "$PO" | grep -q '^msgid '; then
    msgattrib --only-fuzzy --no-obsolete -- "$PO" >&2
    die "entradas fuzzy em $PO"
fi

if msgattrib --untranslated --no-obsolete -- "$PO" | grep -q '^msgid '; then
    msgattrib --untranslated --no-obsolete -- "$PO" >&2
    die "mensagens não traduzidas em $PO"
fi

printf 'check-po.sh: %s OK\n' "$PO"
