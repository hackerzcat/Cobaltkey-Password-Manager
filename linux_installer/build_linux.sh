#!/usr/bin/env bash
# Internal developer/CI script to build the native CobaltKey Debian (.deb) package.
# End users should install the distributed .deb package directly rather than running this script.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

REQUIRED_FILES=(
  "$ROOT_DIR/build_scripts/build_production.py"
  "$ROOT_DIR/build_scripts/prepare_prod_src.py"
  "$ROOT_DIR/src/__init__.py"
  "$ROOT_DIR/src/main.py"
  "$ROOT_DIR/linux_installer/CobaltKey.spec"
  "$ROOT_DIR/linux_installer/cobaltkey.desktop"
  "$ROOT_DIR/assets/icons/cobaltkey.png"
)

for req in "${REQUIRED_FILES[@]}"; do
  if [[ ! -f "$req" ]]; then
    echo "Error: Required repository file not found: $req" >&2
    echo "Run this script from within the CobaltKey repository." >&2
    exit 1
  fi
done

if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 is required to build the CobaltKey .deb package." >&2
  exit 1
fi

if ! command -v dpkg-deb >/dev/null 2>&1; then
  echo "Error: dpkg-deb is required to build the CobaltKey .deb package (install dpkg)." >&2
  exit 1
fi

APP_VERSION="$(
  python3 -c "import re, pathlib; text = pathlib.Path('$ROOT_DIR/src/__init__.py').read_text(encoding='utf-8'); m = re.search(r'^__version__\s*=\s*[\"\x27]([^\"\x27]+)[\"\x27]', text, re.M); print(m.group(1))"
)"

if [[ -z "$APP_VERSION" ]]; then
  echo "Error: Could not determine __version__ from $ROOT_DIR/src/__init__.py" >&2
  exit 1
fi

ARCH="amd64"
PKG_NAME="cobaltkey"
DEB_FILENAME="${PKG_NAME}_${APP_VERSION}_${ARCH}.deb"
RELEASE_DIR="$ROOT_DIR/releases/linux"
mkdir -p "$RELEASE_DIR"

STAGE_DIR="$(mktemp -d)"
trap 'rm -rf "$STAGE_DIR"' EXIT

# Build and verify the self-contained PyInstaller production bundle
python3 "$ROOT_DIR/build_scripts/build_production.py" --out "$STAGE_DIR/dist"

BUNDLE_DIR="$STAGE_DIR/dist/CobaltKey-Linux"
if [[ ! -x "$BUNDLE_DIR/CobaltKey" ]]; then
  echo "Error: Expected PyInstaller executable not found at $BUNDLE_DIR/CobaltKey" >&2
  exit 1
fi

# Assemble Debian package tree
DEB_ROOT="$STAGE_DIR/deb_pkg"
mkdir -p \
  "$DEB_ROOT/DEBIAN" \
  "$DEB_ROOT/opt/cobaltkey" \
  "$DEB_ROOT/usr/bin" \
  "$DEB_ROOT/usr/share/applications" \
  "$DEB_ROOT/usr/share/icons/hicolor/512x512/apps" \
  "$DEB_ROOT/usr/share/pixmaps"

cp -a "$BUNDLE_DIR/." "$DEB_ROOT/opt/cobaltkey/"
ln -s /opt/cobaltkey/CobaltKey "$DEB_ROOT/usr/bin/cobaltkey"

install -m 0644 "$ROOT_DIR/linux_installer/cobaltkey.desktop" \
  "$DEB_ROOT/usr/share/applications/cobaltkey.desktop"
install -m 0644 "$ROOT_DIR/assets/icons/cobaltkey.png" \
  "$DEB_ROOT/usr/share/icons/hicolor/512x512/apps/cobaltkey.png"
install -m 0644 "$ROOT_DIR/assets/icons/cobaltkey.png" \
  "$DEB_ROOT/usr/share/pixmaps/cobaltkey.png"

INSTALLED_SIZE="$(du -sk "$DEB_ROOT" | cut -f1)"

cat > "$DEB_ROOT/DEBIAN/control" <<EOF
Package: ${PKG_NAME}
Version: ${APP_VERSION}
Section: utils
Priority: optional
Architecture: ${ARCH}
Maintainer: CobaltKey Contributors <maintainers@cobaltkey.org>
Installed-Size: ${INSTALLED_SIZE}
Depends: libc6, libegl1, libgl1, libxkbcommon0, libxkbcommon-x11-0, libxcb-cursor0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-randr0, libxcb-render-util0, libxcb-shape0, libxcb-xinerama0, libxcb-xfixes0, libdbus-1-3, libfontconfig1, libfreetype6, libglib2.0-0 | libglib2.0-0t64, libx11-6, libx11-xcb1, libxi6, libxrender1, zlib1g
Description: Private offline desktop password manager
 CobaltKey is a private, offline-first desktop password manager powered by
 Argon2id key derivation and SQLCipher 4 (AES-256) encrypted vaults.
 All user accounts, vaults, and encrypted backups stay strictly local.
EOF

cat > "$DEB_ROOT/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications || true
fi

if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
fi
EOF
chmod 0755 "$DEB_ROOT/DEBIAN/postinst"

cat > "$DEB_ROOT/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e

# Never delete user vaults, account registries, or backups (~/.local/share/.ckdata)
# during package upgrade or removal.
if [ "$1" = "remove" ] || [ "$1" = "purge" ]; then
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database -q /usr/share/applications || true
    fi

    if command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
    fi
fi
EOF
chmod 0755 "$DEB_ROOT/DEBIAN/postrm"

DEB_OUT="$RELEASE_DIR/$DEB_FILENAME"
if dpkg-deb --help 2>&1 | grep -q -- '--root-owner-group'; then
  dpkg-deb --build --root-owner-group "$DEB_ROOT" "$DEB_OUT"
else
  dpkg-deb --build "$DEB_ROOT" "$DEB_OUT"
fi

if command -v desktop-file-validate >/dev/null 2>&1; then
  desktop-file-validate "$DEB_ROOT/usr/share/applications/cobaltkey.desktop"
fi

dpkg-deb --info "$DEB_OUT"
echo "Linux Debian package created at: $DEB_OUT"
