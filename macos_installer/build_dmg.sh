#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

RELEASE_DIR="$ROOT_DIR/releases/macos"
mkdir -p "$RELEASE_DIR"

STAGE_DIR="$(mktemp -d)"
trap 'rm -rf "$STAGE_DIR"' EXIT

pyinstaller --noconfirm --clean \
  --workpath "$STAGE_DIR/work" \
  --distpath "$STAGE_DIR/dist" \
  installer/macos/CobaltKey.spec

DMG_STAGING="$STAGE_DIR/dmg_staging"
mkdir -p "$DMG_STAGING"
cp -R "$STAGE_DIR/dist/CobaltKey.app" "$DMG_STAGING/"
ln -s /Applications "$DMG_STAGING/Applications"

hdiutil create \
  -volname "CobaltKey" \
  -srcfolder "$DMG_STAGING" \
  -ov -format UDZO \
  "$RELEASE_DIR/CobaltKey-1.0.0-macOS.dmg"

echo "Created $RELEASE_DIR/CobaltKey-1.0.0-macOS.dmg"
