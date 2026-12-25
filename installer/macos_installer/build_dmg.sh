#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

RELEASE_DIR="$ROOT_DIR/releases/macos"
mkdir -p "$RELEASE_DIR"

STAGE_DIR="$(mktemp -d)"
KEYCHAIN_PATH=""

cleanup() {
  if [[ -n "$KEYCHAIN_PATH" && -f "$KEYCHAIN_PATH" ]]; then
    security delete-keychain "$KEYCHAIN_PATH" >/dev/null 2>&1 || true
  fi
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
ENTITLEMENTS_FILE="$ROOT_DIR/installer/macos_installer/entitlements.plist"
DMG_PATH="$RELEASE_DIR/CobaltKey-1.0.0-macOS.dmg"

setup_signing_keychain() {
  if [[ -z "${MACOS_CERT_P12_BASE64:-}" ]]; then
    return 0
  fi
  if [[ -z "${MACOS_CERT_PASSWORD:-}" ]]; then
    echo "Error: MACOS_CERT_PASSWORD must be set when MACOS_CERT_P12_BASE64 is provided." >&2
    exit 1
  fi

  local p12_path="$STAGE_DIR/dev_id.p12"
  local keychain_pass
  keychain_pass="$(openssl rand -hex 24)"
  KEYCHAIN_PATH="$STAGE_DIR/signing.keychain-db"

  printf '%s' "$MACOS_CERT_P12_BASE64" | base64 --decode > "$p12_path"

  security create-keychain -p "$keychain_pass" "$KEYCHAIN_PATH"
  security set-keychain-settings -lut 21600 "$KEYCHAIN_PATH"
  security unlock-keychain -p "$keychain_pass" "$KEYCHAIN_PATH"
  security import "$p12_path" -k "$KEYCHAIN_PATH" -P "$MACOS_CERT_PASSWORD" -T /usr/bin/codesign -T /usr/bin/security
  security set-key-partition-list -S apple-tool:,apple:,codesign: -s -k "$keychain_pass" "$KEYCHAIN_PATH"
  security list-keychains -d user -s "$KEYCHAIN_PATH" $(security list-keychains -d user | tr -d '"')
  rm -f "$p12_path"
}

sign_app_bundle() {
  local identity="$1"
  echo "Signing CobaltKey.app with Developer ID identity..."

  # Sign nested Mach-O binaries and libraries before signing the outer bundle
  find "$APP_BUNDLE/Contents" -type f \( -perm -111 -o -name "*.dylib" -o -name "*.so" \) -print0 | \
    while IFS= read -r -d '' bin; do
      if file "$bin" | grep -q "Mach-O"; then
        codesign --force --timestamp --options runtime \
          --entitlements "$ENTITLEMENTS_FILE" \
          --sign "$identity" "$bin"
      fi
    done

  codesign --deep --force --timestamp --options runtime \
    --entitlements "$ENTITLEMENTS_FILE" \
    --sign "$identity" "$APP_BUNDLE"

  codesign --verify --deep --strict --verbose=2 "$APP_BUNDLE"
}

notarize_dmg() {
  local dmg="$1"
  if [[ -n "${APPLE_NOTARY_KEY_BASE64:-}" && -n "${APPLE_NOTARY_KEY_ID:-}" && -n "${APPLE_NOTARY_ISSUER_ID:-}" ]]; then
    local key_path="$STAGE_DIR/AuthKey.p8"
    printf '%s' "$APPLE_NOTARY_KEY_BASE64" | base64 --decode > "$key_path"
    echo "Submitting DMG for Apple notarization (App Store Connect API key)..."
    xcrun notarytool submit "$dmg" \
      --key "$key_path" \
      --key-id "$APPLE_NOTARY_KEY_ID" \
      --issuer "$APPLE_NOTARY_ISSUER_ID" \
      --wait
    rm -f "$key_path"
  elif [[ -n "${APPLE_ID:-}" && -n "${APPLE_APP_SPECIFIC_PASSWORD:-}" && -n "${APPLE_TEAM_ID:-}" ]]; then
    echo "Submitting DMG for Apple notarization (Apple ID)..."
    xcrun notarytool submit "$dmg" \
      --apple-id "$APPLE_ID" \
      --password "$APPLE_APP_SPECIFIC_PASSWORD" \
      --team-id "$APPLE_TEAM_ID" \
      --wait
  else
    echo "Apple notarization skipped: notarization credentials not configured."
    return 0
  fi

  echo "Stapling notarization ticket to $dmg..."
  xcrun stapler staple "$dmg"
  xcrun stapler validate "$dmg"
}

if [[ -n "${MACOS_SIGN_IDENTITY:-}" ]]; then
  setup_signing_keychain
  sign_app_bundle "$MACOS_SIGN_IDENTITY"
else
  echo "macOS Developer ID signing skipped: MACOS_SIGN_IDENTITY not set (unsigned build)."
fi

DMG_STAGING="$STAGE_DIR/dmg_staging"
mkdir -p "$DMG_STAGING"
cp -R "$APP_BUNDLE" "$DMG_STAGING/"
ln -s /Applications "$DMG_STAGING/Applications"

hdiutil create \
  -volname "CobaltKey" \
  -srcfolder "$DMG_STAGING" \
  -ov -format UDZO \
  "$DMG_PATH"

if [[ -n "${MACOS_SIGN_IDENTITY:-}" ]]; then
  echo "Signing DMG image..."
  codesign --force --timestamp --sign "$MACOS_SIGN_IDENTITY" "$DMG_PATH"
  codesign --verify --verbose=2 "$DMG_PATH"
  notarize_dmg "$DMG_PATH"
fi

echo "Created $DMG_PATH"
