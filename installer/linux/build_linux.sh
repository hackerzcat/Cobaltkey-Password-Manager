#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

pyinstaller --noconfirm --clean installer/linux/PasswordManager.spec

# Standalone tar.gz archive
tar -C dist -czf "dist/AegisVault-1.0.0-linux-x86_64.tar.gz" PasswordManager-Linux

# Build .deb package
DEB_ROOT="dist/deb_pkg"
rm -rf "$DEB_ROOT"
mkdir -p "$DEB_ROOT/DEBIAN" \
         "$DEB_ROOT/opt/aegisvault" \
         "$DEB_ROOT/usr/bin" \
         "$DEB_ROOT/usr/share/applications" \
         "$DEB_ROOT/usr/share/icons/hicolor/256x256/apps"

cp -a dist/PasswordManager-Linux/. "$DEB_ROOT/opt/aegisvault/"
ln -s /opt/aegisvault/PasswordManager "$DEB_ROOT/usr/bin/aegisvault"
cp installer/linux/aegisvault.desktop "$DEB_ROOT/usr/share/applications/aegisvault.desktop"
cp assets/icons/aegisvault.png "$DEB_ROOT/usr/share/icons/hicolor/256x256/apps/aegisvault.png"

cat > "$DEB_ROOT/DEBIAN/control" <<EOF
Package: aegisvault
Version: 1.0.0
Section: utils
Priority: optional
Architecture: amd64
Maintainer: AegisVault Contributors
Description: Secure offline desktop password manager using Argon2id and SQLCipher.
EOF

dpkg-deb --build "$DEB_ROOT" "dist/aegisvault_1.0.0_amd64.deb"
rm -rf "$DEB_ROOT"
echo "Linux standalone tarball and .deb created in dist/"
