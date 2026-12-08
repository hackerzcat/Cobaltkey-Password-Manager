# Installation & Packaging Guide

## End-User Installation (No Developer Tools Needed)

### Windows (Verified Locally)
1. Download **`CobaltKey-Setup-1.0.0-win64.exe`** from GitHub Releases or `releases/windows/`.
2. Run the setup wizard—no Python or external runtime is required.
3. Launch **CobaltKey** from the Desktop shortcut or Start Menu.
4. To uninstall, use **Windows Settings → Apps → CobaltKey → Uninstall** or the Start Menu Uninstall shortcut.

*(A standalone portable archive, `CobaltKey-1.0.0-win64-portable.zip`, is also generated alongside the installer.)*

### macOS (CI Build Recipe)
1. Build on macOS or download `CobaltKey-1.0.0-macOS.dmg` from GitHub Releases.
2. Open the DMG and drag `CobaltKey.app` into `/Applications`.
3. Unsigned builds may require right-clicking `CobaltKey.app` and choosing **Open** on first launch.

### Linux (CI Build Recipe)
1. Build on Linux or download `cobaltkey_1.0.0_amd64.deb` or `CobaltKey-1.0.0-linux-x86_64.tar.gz` (or `.AppImage` when `appimagetool` is installed).
2. Install `.deb` on Debian/Ubuntu:
   ```bash
   sudo dpkg -i cobaltkey_1.0.0_amd64.deb
   cobaltkey
   ```
3. Prerequisite system libraries for Qt 6 on Linux: `libegl1`, `libgl1`, `libxkbcommon-x11-0`, `libxcb-cursor0`.

> **Platform Testing Note:** The Windows standalone installer and portable bundle are built and verified directly on Windows. macOS and Linux packaging scripts are configured for their respective platforms and automated via GitHub Actions, and should be tested on native macOS/Linux hosts before distributing.

---

## Building from Source (Developers)

```bash
python -m venv .venv
# Windows: .\.venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -v
python -m src.main
```

### Clean Release Packaging

All intermediate PyInstaller build files are written to temporary directories and deleted automatically when packaging finishes. Finished installers are placed exclusively in `releases/`:

- **Windows** (requires Inno Setup 6 or 7 for the setup wizard):
  ```powershell
  .\.venv\Scripts\python.exe installer\build_release.py
  ```
- **macOS**:
  ```bash
  chmod +x installer/macos/build_dmg.sh
  ./installer/macos/build_dmg.sh
  ```
- **Linux**:
  ```bash
  chmod +x installer/linux/build_linux.sh
  ./installer/linux/build_linux.sh
  ```
