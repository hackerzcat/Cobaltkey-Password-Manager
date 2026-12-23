#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

RELEASE_DIR="$ROOT_DIR/releases/linux"
mkdir -p "$RELEASE_DIR"

STAGE_DIR="$(mktemp -d)"
trap 'rm -rf "$STAGE_DIR"' EXIT

python3 build_scripts/prepare_prod_src.py --src src --out "$STAGE_DIR/prod_src"
export COBALTKEY_PROD_SRC="$STAGE_DIR/prod_src"
export PYTHONOPTIMIZE=2

pyinstaller --noconfirm --clean \
  --workpath "$STAGE_DIR/work" \
  --distpath "$STAGE_DIR/dist" \
  linux_installer/CobaltKey.spec

# Standalone tar.gz archive
tar -C "$STAGE_DIR/dist" -czf "$RELEASE_DIR/CobaltKey-1.0.0-linux-x86_64.tar.gz" CobaltKey-Linux

# Build .deb package
DEB_ROOT="$STAGE_DIR/deb_pkg"
mkdir -p "$DEB_ROOT/DEBIAN" \
         "$DEB_ROOT/opt/cobaltkey" \
         "$DEB_ROOT/usr/bin" \
         "$DEB_ROOT/usr/share/applications" \
         "$DEB_ROOT/usr/share/icons/hicolor/256x256/apps"

cp -a "$STAGE_DIR/dist/CobaltKey-Linux/." "$DEB_ROOT/opt/cobaltkey/"
ln -s /opt/cobaltkey/CobaltKey "$DEB_ROOT/usr/bin/cobaltkey"
cp linux_installer/cobaltkey.desktop "$DEB_ROOT/usr/share/applications/cobaltkey.desktop"
cp assets/icons/cobaltkey.png "$DEB_ROOT/usr/share/icons/hicolor/256x256/apps/cobaltkey.png"

cat > "$DEB_ROOT/DEBIAN/control" <<EOF
Package: cobaltkey
Version: 1.0.0
Section: utils
Priority: optional
Architecture: amd64
Maintainer: CobaltKey Contributors
Description: Private offline desktop password manager powered by Argon2id and SQLCipher.
EOF

dpkg-deb --build "$DEB_ROOT" "$RELEASE_DIR/cobaltkey_1.0.0_amd64.deb"

# Build AppImage if appimagetool is available
if command -v appimagetool >/dev/null 2>&1; then
  APPDIR="$STAGE_DIR/CobaltKey.AppDir"
  mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/applications" "$APPDIR/usr/share/icons/hicolor/256x256/apps"
  cp -a "$STAGE_DIR/dist/CobaltKey-Linux/." "$APPDIR/usr/bin/"
  cp linux_installer/cobaltkey.desktop "$APPDIR/cobaltkey.desktop"
  cp assets/icons/cobaltkey.png "$APPDIR/cobaltkey.png"
  cat > "$APPDIR/AppRun" <<'APPRUN'
#!/usr/bin/env sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/bin/CobaltKey" "$@"
APPRUN
  chmod +x "$APPDIR/AppRun"
  ARCH=x86_64 appimagetool "$APPDIR" "$RELEASE_DIR/CobaltKey-1.0.0-x86_64.AppImage"
fi

echo "Linux release artifacts created in $RELEASE_DIR/"
