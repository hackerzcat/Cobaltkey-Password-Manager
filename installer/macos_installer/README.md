# macOS Installer (`installer/macos_installer/`)

This directory contains the PyInstaller specification (`CobaltKey.spec`) and DMG packaging script (`build_dmg.sh`) used to build the **unsigned** macOS distribution of CobaltKey v1.0.0.

## Build Process (Unsigned)

Run on a macOS host with the project's `.venv` activated:

```bash
chmod +x installer/macos_installer/build_dmg.sh
./installer/macos_installer/build_dmg.sh
```

The script:
1. Stages sanitized source files in a temporary directory using `build_scripts/prepare_prod_src.py`.
2. Compiles `CobaltKey.app` via PyInstaller (`PYTHONOPTIMIZE=2`, `CobaltKey.spec`).
3. Packages `CobaltKey.app` and an `/Applications` symlink into `releases/macos/CobaltKey-1.0.0-macOS.dmg` via `hdiutil`.

## Notes

- **Unsigned Distribution**: No Apple Developer ID signing or notarization is performed. On first launch, users should **Control-click (right-click) → Open** `CobaltKey.app` in `/Applications` (or allow it in **System Settings → Privacy & Security → Open Anyway**).
- **Data Preservation**: Replacing or removing `CobaltKey.app` preserves user vaults in `~/Library/Application Support/.ckdata`.
