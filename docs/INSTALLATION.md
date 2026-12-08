# Installation & Build Guide

## Running Standalone Releases (No Python Required)

### Windows
1. Download `PasswordManager.exe` (single-file executable) or `AegisVault-1.0.0-win64-portable.zip` from GitHub Releases.
2. Run `PasswordManager.exe` directly (or extract the portable zip and launch `PasswordManager.exe`).
3. Your encrypted vault is stored separately in `%LOCALAPPDATA%\PasswordManager`, so upgrading the executable preserves your vault.

### macOS
1. Download `AegisVault-1.0.0-macOS.dmg` from GitHub Releases.
2. Open the DMG and drag `PasswordManager.app` into `/Applications`.
3. Note: Unsigned builds may require right-clicking `PasswordManager.app` and selecting **Open** on first launch (macOS Gatekeeper).
4. Vault data is stored in `~/Library/Application Support/PasswordManager`.

### Linux
1. Download `AegisVault-1.0.0-linux-x86_64.tar.gz` or `aegisvault_1.0.0_amd64.deb` from GitHub Releases.
2. For `.deb` (Debian/Ubuntu):
   ```bash
   sudo dpkg -i aegisvault_1.0.0_amd64.deb
   aegisvault
   ```
3. For tarball:
   ```bash
   tar -xzf AegisVault-1.0.0-linux-x86_64.tar.gz
   ./PasswordManager-Linux/PasswordManager
   ```
4. Linux prerequisite: standard X11/Wayland Qt runtime libraries (`libegl1`, `libgl1`, `libxkbcommon-x11-0`, `libxcb-cursor0`).
5. Vault data is stored in `$XDG_DATA_HOME/password-manager` or `~/.local/share/password-manager`.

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

### Packaging Executables Locally

- **Windows**:
  ```powershell
  $env:AEGISVAULT_BUILD_MODE = "onefile"
  pyinstaller --noconfirm --clean installer\windows\PasswordManager.spec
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
