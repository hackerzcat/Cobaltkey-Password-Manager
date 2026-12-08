#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

pyinstaller --noconfirm --clean installer/macos/PasswordManager.spec

DMG_STAGING="dist/dmg_staging"
rm -rf "$DMG_STAGING"
mkdir -p "$DMG_STAGING"
cp -R "dist/PasswordManager.app" "$DMG_STAGING/"
ln -s /Applications "$DMG_STAGING/Applications"

hdiutil create \
  -volname "AegisVault Password Manager" \
  -srcfolder "$DMG_STAGING" \
  -ov -format UDZO \
  "dist/AegisVault-1.0.0-macOS.dmg"

rm -rf "$DMG_STAGING"
echo "Created dist/PasswordManager.app and dist/AegisVault-1.0.0-macOS.dmg"
