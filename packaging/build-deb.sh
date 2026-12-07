#!/usr/bin/env bash
set -euo pipefail
umask 022

REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd -- "$REPO_ROOT"

PKG_NAME="deskawake"
ARCH="all"
APP_ID="br.com.manivasoftware.DeskAwake"
PLASMOID_ID="br.com.manivasoftware.deskawake"
PLASMOID_DOMAIN="plasma_applet_${PLASMOID_ID}"
EXEC_PATH="/usr/bin/deskawake"
LAUNCH_PATH="/usr/bin/deskawake-launch"

OUTPUT_DIR="dist"
ALLOW_DIRTY=0
STAGE=""

usage() {
    cat <<'EOF'
Uso: packaging/build-deb.sh [--output DIR] [--allow-dirty]

Gera o pacote .deb system-wide, o tarball do código-fonte e o SHA256SUMS.

  --output DIR   diretório de saída (padrão: dist/)
  --allow-dirty  permite árvore com alterações não commitadas; o tarball
                 continua sendo do commit HEAD
  --help         mostra esta ajuda

A versão vem de core.__version__ e não pode ser sobrescrita.
EOF
}

log() {
    printf '%s\n' "$*"
}

warn() {
    printf 'aviso: %s\n' "$*" >&2
}

die() {
    printf 'build-deb.sh: %s\n' "$*" >&2
    exit 1
}

die_usage() {
    printf 'build-deb.sh: %s\n' "$*" >&2
    exit 2
}

cleanup() {
    if [[ -n "$STAGE" && -d "$STAGE" ]]; then
        rm -rf -- "$STAGE"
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
        --allow-dirty)
            ALLOW_DIRTY=1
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

for tool in dpkg-deb git gzip sha256sum md5sum python3 msgfmt; do
    command -v "$tool" >/dev/null 2>&1 \
        || die "ferramenta ausente: $tool (instale gettext para msgfmt)"
done

VERSION="$(packaging/check-version.sh)" \
    || die "versão inconsistente entre os arquivos do projeto"

if [[ -n "$(git status --porcelain)" ]]; then
    if ((ALLOW_DIRTY)); then
        warn "árvore suja: o .deb usa a árvore atual e o tarball usa o commit HEAD"
    else
        die "árvore de trabalho com alterações; faça commit ou use --allow-dirty"
    fi
fi

mkdir -p -- "$OUTPUT_DIR"
OUTPUT_DIR="$(cd -- "$OUTPUT_DIR" && pwd -P)"
DEB_FILE="$OUTPUT_DIR/deskawake_${VERSION}_all.deb"
TARBALL="$OUTPUT_DIR/deskawake-${VERSION}.tar.gz"
SUMS="$OUTPUT_DIR/SHA256SUMS"

STAGE="$(mktemp -d)"
LIB_DIR="$STAGE/usr/lib/deskawake"
PLASMOID_DIR="$STAGE/usr/share/plasma/plasmoids/$PLASMOID_ID"
mkdir -p -- \
    "$STAGE/DEBIAN" \
    "$STAGE/usr/bin" \
    "$LIB_DIR/bin" \
    "$LIB_DIR/core" \
    "$LIB_DIR/ui_gtk" \
    "$LIB_DIR/assets" \
    "$STAGE/usr/share/dbus-1/services" \
    "$STAGE/usr/share/applications" \
    "$STAGE/usr/share/metainfo" \
    "$STAGE/usr/share/icons/hicolor/scalable/apps" \
    "$STAGE/usr/share/locale/pt_BR/LC_MESSAGES" \
    "$PLASMOID_DIR/contents/locale/pt_BR/LC_MESSAGES" \
    "$STAGE/usr/share/doc/$PKG_NAME"

cp -a -- core/. "$LIB_DIR/core/"
cp -a -- ui_gtk/. "$LIB_DIR/ui_gtk/"
cp -a -- assets/. "$LIB_DIR/assets/"
rm -rf -- "$LIB_DIR/assets/screenshots"
cp -a -- bin/deskawake "$LIB_DIR/bin/deskawake"
cp -a -- bin/deskawake-launch "$LIB_DIR/bin/deskawake-launch"
cp -a -- data/br.com.manivasoftware.DeskAwake.desktop \
    "$STAGE/usr/share/applications/$APP_ID.desktop"
cp -a -- data/br.com.manivasoftware.DeskAwake.metainfo.xml \
    "$STAGE/usr/share/metainfo/$APP_ID.metainfo.xml"
cp -a -- "assets/$APP_ID.svg" \
    "$STAGE/usr/share/icons/hicolor/scalable/apps/$APP_ID.svg"
cp -a -- plasmoid/metadata.json "$PLASMOID_DIR/metadata.json"
cp -a -- plasmoid/preview.png "$PLASMOID_DIR/preview.png"
cp -a -- plasmoid/contents/. "$PLASMOID_DIR/contents/"
cp -a -- LICENSE "$PLASMOID_DIR/LICENSE"

msgfmt --check -o "$STAGE/usr/share/locale/pt_BR/LC_MESSAGES/deskawake.mo" \
    po/pt_BR.po \
    || die "falha ao compilar po/pt_BR.po"
msgfmt --check \
    -o "$PLASMOID_DIR/contents/locale/pt_BR/LC_MESSAGES/$PLASMOID_DOMAIN.mo" \
    "po/$PLASMOID_DOMAIN.po" \
    || die "falha ao compilar o catálogo do Plasmoid"

find "$STAGE" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true
find "$STAGE" \
    \( -name '*.pyc' -o -name '*.pyo' -o -name '*.pyd' \) \
    -delete 2>/dev/null || true

find "$STAGE" -type d -exec chmod 755 {} +
find "$STAGE" -type f -exec chmod 644 {} +
chmod 755 "$LIB_DIR/bin/deskawake" "$LIB_DIR/bin/deskawake-launch"

ln -sfn ../lib/deskawake/bin/deskawake "$STAGE/usr/bin/deskawake"
ln -sfn ../lib/deskawake/bin/deskawake-launch \
    "$STAGE/usr/bin/deskawake-launch"

render_template() {
    local source_file="$1"
    local target_file="$2"

    sed "s|@EXEC@|${EXEC_PATH}|g" "$source_file" >"$target_file"
    if grep -q '@EXEC@' "$target_file"; then
        die "template não renderizado: $source_file"
    fi
    chmod 644 "$target_file"
}

render_template \
    data/br.com.manivasoftware.DeskAwake.service \
    "$STAGE/usr/share/dbus-1/services/$APP_ID.service"

install -m 644 packaging/debian/copyright \
    "$STAGE/usr/share/doc/$PKG_NAME/copyright"
gzip -9n -c packaging/debian/changelog \
    >"$STAGE/usr/share/doc/$PKG_NAME/changelog.Debian.gz"
chmod 644 "$STAGE/usr/share/doc/$PKG_NAME/changelog.Debian.gz"

INSTALLED_SIZE="$(du -sk --exclude=DEBIAN "$STAGE" | cut -f1)"
sed \
    -e "s|@VERSION@|${VERSION}|g" \
    -e "s|@INSTALLED_SIZE@|${INSTALLED_SIZE}|g" \
    packaging/debian/control.in >"$STAGE/DEBIAN/control"
chmod 644 "$STAGE/DEBIAN/control"
if grep -Eq '@[A-Z_]+@' "$STAGE/DEBIAN/control"; then
    die "placeholder não substituído em DEBIAN/control"
fi

(
    cd -- "$STAGE"
    find . -type f ! -path './DEBIAN/*' -printf '%P\n' \
        | LC_ALL=C sort \
        | while IFS= read -r file; do
            md5sum -- "$file"
        done >DEBIAN/md5sums
)
chmod 644 "$STAGE/DEBIAN/md5sums"

if [[ -z "${SOURCE_DATE_EPOCH:-}" ]]; then
    SOURCE_DATE_EPOCH="$(git log -1 --format=%ct)"
fi
if [[ ! "$SOURCE_DATE_EPOCH" =~ ^[0-9]+$ ]]; then
    die "SOURCE_DATE_EPOCH inválido: $SOURCE_DATE_EPOCH"
fi
export SOURCE_DATE_EPOCH

find "$STAGE" -exec touch -h -d "@$SOURCE_DATE_EPOCH" {} +

dpkg-deb --build --root-owner-group -Zxz "$STAGE" "$DEB_FILE" >/dev/null
dpkg-deb --info "$DEB_FILE" >/dev/null

git archive HEAD --prefix="deskawake-${VERSION}/" | gzip -9n >"$TARBALL"

(
    cd -- "$OUTPUT_DIR"
    sha256sum "deskawake_${VERSION}_all.deb" "deskawake-${VERSION}.tar.gz" \
        >SHA256SUMS
    sha256sum -c SHA256SUMS
)

for field in Package Version Architecture Maintainer Depends Suggests; do
    field_value="$(dpkg-deb --field "$DEB_FILE" "$field")"
    [[ -n "$field_value" ]] || die "campo ausente no .deb: $field"
done

[[ "$(dpkg-deb --field "$DEB_FILE" Package)" == "$PKG_NAME" ]] \
    || die "Package inesperado no .deb"
[[ "$(dpkg-deb --field "$DEB_FILE" Version)" == "$VERSION" ]] \
    || die "Version inesperada no .deb"
[[ "$(dpkg-deb --field "$DEB_FILE" Architecture)" == "$ARCH" ]] \
    || die "Architecture inesperada no .deb"

CONTENTS="$(dpkg-deb --contents "$DEB_FILE")"
if printf '%s\n' "$CONTENTS" | grep -Eq '__pycache__|\.py[co]|tests/|docs'; then
    die "artefato contém arquivos indevidos"
fi
if printf '%s\n' "$CONTENTS" | grep -Eq 'etc/xdg/autostart|org\.local|screenshots'; then
    die "artefato contém caminhos proibidos (autostart/legado/screenshots)"
fi
printf '%s\n' "$CONTENTS" \
    | grep -q 'usr/bin/deskawake -> ../lib/deskawake/bin/deskawake' \
    || die "symlink /usr/bin/deskawake ausente"
printf '%s\n' "$CONTENTS" \
    | grep -q 'usr/bin/deskawake-launch -> ../lib/deskawake/bin/deskawake-launch' \
    || die "symlink /usr/bin/deskawake-launch ausente"

for path in \
    "usr/lib/deskawake/bin/deskawake" \
    "usr/lib/deskawake/bin/deskawake-launch" \
    "usr/lib/deskawake/core/__init__.py" \
    "usr/lib/deskawake/core/identity.py" \
    "usr/lib/deskawake/core/onboarding.py" \
    "usr/lib/deskawake/ui_gtk/widget.py" \
    "usr/lib/deskawake/assets/$APP_ID.svg" \
    "usr/share/dbus-1/services/$APP_ID.service" \
    "usr/share/applications/$APP_ID.desktop" \
    "usr/share/metainfo/$APP_ID.metainfo.xml" \
    "usr/share/icons/hicolor/scalable/apps/$APP_ID.svg" \
    "usr/share/locale/pt_BR/LC_MESSAGES/deskawake.mo" \
    "usr/share/plasma/plasmoids/$PLASMOID_ID/metadata.json" \
    "usr/share/plasma/plasmoids/$PLASMOID_ID/preview.png" \
    "usr/share/plasma/plasmoids/$PLASMOID_ID/LICENSE" \
    "usr/share/plasma/plasmoids/$PLASMOID_ID/contents/ui/main.qml" \
    "usr/share/plasma/plasmoids/$PLASMOID_ID/contents/config/main.xml" \
    "usr/share/plasma/plasmoids/$PLASMOID_ID/contents/locale/pt_BR/LC_MESSAGES/$PLASMOID_DOMAIN.mo" \
    "usr/share/doc/$PKG_NAME/copyright" \
    "usr/share/doc/$PKG_NAME/changelog.Debian.gz"; do
    printf '%s\n' "$CONTENTS" | grep -q "$path" \
        || die "caminho ausente no .deb: $path"
done

log "artefatos gerados em \"$OUTPUT_DIR\":"
for file in "$DEB_FILE" "$TARBALL" "$SUMS"; do
    log "  $(basename -- "$file") ($(du -h -- "$file" | cut -f1))"
done
