#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

RELEASE_DIR="$ROOT_DIR/releases/macos"
mkdir -p "$RELEASE_DIR"

STAGE_DIR="$(mktemp -d)"

cleanup() {
  rm -rf "$STAGE_DIR"
}
trap cleanup EXIT

python3 build_scripts/prepare_prod_src.py --src src --out "$STAGE_DIR/prod_src"
export COBALTKEY_PROD_SRC="$STAGE_DIR/prod_src"
export PYTHONOPTIMIZE=2

pyinstaller --noconfirm --clean \
  --workpath "$STAGE_DIR/work" \
  --distpath "$STAGE_DIR/dist" \
  installer/macos_installer/CobaltKey.spec

APP_BUNDLE="$STAGE_DIR/dist/CobaltKey.app"
DMG_PATH="$RELEASE_DIR/CobaltKey-1.0.0-macOS.dmg"

DMG_STAGING="$STAGE_DIR/dmg_staging"
mkdir -p "$DMG_STAGING"
cp -R "$APP_BUNDLE" "$DMG_STAGING/"
ln -s /Applications "$DMG_STAGING/Applications"

hdiutil create \
  -volname "CobaltKey" \
  -srcfolder "$DMG_STAGING" \
  -ov -format UDZO \
  "$DMG_PATH"

echo "Created $DMG_PATH"
