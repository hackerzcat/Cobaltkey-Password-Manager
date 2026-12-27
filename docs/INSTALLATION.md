# Installation & Packaging Guide

This guide covers end-user installation for Windows, macOS, and Linux, as well as developer setup, building standalone installers, and CI/CD release workflows.

All CobaltKey installers are distributed as **unsigned builds** (no commercial code-signing certificates are used).

---

## End-User Installation

End users should download installers exclusively from the official [GitHub Releases](https://github.com/hackerzcat/Secure-Password-Manager/releases) page:

- **Windows**: Download the `.exe` installer (`CobaltKey-Setup-1.0.0-win64.exe`).
- **macOS**: Download the `.dmg` installer (`CobaltKey-1.0.0-macOS.dmg`).
- **Linux**: Download the `.deb` installer (`cobaltkey_1.0.0_amd64.deb`).

> **Note:** `.sh` and `.py` files in this repository are internal development and build scripts and are **not** intended for normal installation.

### Windows

1. **Download**: Get **`CobaltKey-Setup-1.0.0-win64.exe`** from [GitHub Releases](https://github.com/hackerzcat/Secure-Password-Manager/releases).
2. **Run the Installer**: Double-click `CobaltKey-Setup-1.0.0-win64.exe`.
3. **Windows SmartScreen Warning (Unsigned Build)**:
   - Because the installer is not signed with a commercial Authenticode certificate, Windows Defender SmartScreen may display *"Windows protected your PC"*.
   - Click **More info**, then click **Run anyway** to proceed.
4. **Setup Wizard**: Follow the prompts. The installer defaults to per-user installation (`PrivilegesRequired=lowest`) and optionally creates a Desktop shortcut. No Python installation is required.
5. **First Launch**: Open **CobaltKey** from the Start Menu or Desktop shortcut.
6. **Uninstallation**:
   - Open **Windows Settings → Apps → Installed apps → CobaltKey → Uninstall**, or run **Uninstall CobaltKey** from the Start Menu.
   - Uninstalling removes the application binaries and shortcuts while keeping your encrypted local data (`%LOCALAPPDATA%\.ckdata`) intact.

---

### macOS

1. **Download**: Get **`CobaltKey-1.0.0-macOS.dmg`** from [GitHub Releases](https://github.com/hackerzcat/Secure-Password-Manager/releases).
2. **Install**: Double-click `CobaltKey-1.0.0-macOS.dmg` and drag **`CobaltKey.app`** into the **Applications** folder.
3. **Gatekeeper Warning & Safe First Launch (Unsigned Build)**:
   - Because `CobaltKey.app` is unsigned and not notarized with an Apple Developer certificate, macOS Gatekeeper will block a normal double-click on first launch.
   - **Method 1 (Finder)**: Open **Applications**, **Control-click (or right-click)** `CobaltKey.app`, select **Open**, and click **Open** in the confirmation prompt.
   - **Method 2 (System Settings)**: If macOS blocks the app without an **Open** button, attempt to launch `CobaltKey.app` once, then open **System Settings → Privacy & Security**, scroll to the CobaltKey message, and click **Open Anyway**.
4. **Subsequent Launches**: Once approved, open **CobaltKey** normally from **Applications** or Spotlight.
5. **Uninstallation**:
   - Quit **CobaltKey** and move **`CobaltKey.app`** from **Applications** to the **Trash**.
   - Your encrypted local data (`~/Library/Application Support/.ckdata`) is preserved unless deleted manually.

---

### Linux (Debian / Ubuntu / Linux Mint)

**Supported Distributions (`amd64` / `x86_64`, GLIBC 2.35+):**
- **Ubuntu**: 22.04 LTS, 24.04 LTS, and newer
- **Debian**: 12 (Bookworm) and newer
- **Linux Mint**: 21 and newer

> **Compatibility Note:** Release `.deb` packages are built on Ubuntu 22.04 (GLIBC 2.35) and verified so bundled ELF binaries and shared libraries do not require GLIBC symbols newer than `GLIBC_2.35`.

1. **Download**: Get **`cobaltkey_1.0.0_amd64.deb`** from [GitHub Releases](https://github.com/hackerzcat/Secure-Password-Manager/releases).
2. **Install**:
   - **Graphical**: Double-click `cobaltkey_1.0.0_amd64.deb` and click **Install** in your Software/Package Manager.
   - **Terminal (Recommended)**: Install with `apt` so declared runtime dependencies are resolved automatically:
     ```bash
     sudo apt update
     sudo apt install ./cobaltkey_1.0.0_amd64.deb
     ```
3. **Declared Dependencies**: The `.deb` package depends on standard X11/Qt/GL/DBus libraries (`libc6`, `libegl1`, `libgl1`, `libxkbcommon0`, `libxkbcommon-x11-0`, `libxcb-cursor0`, `libxcb-icccm4`, `libxcb-image0`, `libxcb-keysyms1`, `libxcb-randr0`, `libxcb-render-util0`, `libxcb-shape0`, `libxcb-xinerama0`, `libxcb-xfixes0`, `libdbus-1-3`, `libfontconfig1`, `libfreetype6`, `libglib2.0-0 | libglib2.0-0t64`, `libx11-6`, `libx11-xcb1`, `libxi6`, `libxrender1`, `zlib1g`).
4. **First Launch**: Open **CobaltKey** from your desktop application menu or run `cobaltkey` in a terminal.
5. **Uninstallation**:
   - Remove via your Software Manager or run:
     ```bash
     sudo apt remove cobaltkey
     ```
   - Uninstalling removes `/opt/cobaltkey`, `/usr/bin/cobaltkey`, `/usr/share/applications/cobaltkey.desktop`, and icons, while preserving your encrypted vaults and backups in `~/.local/share/.ckdata`.

---

## Developer Setup

### 1. Python Environment & Dependencies

Requires **Python 3.11+** (CI tests Python 3.12 and 3.13).

```bash
python -m venv .venv
# Windows:
.\.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

pip install --upgrade pip
pip install -r requirements-dev.txt
```

On headless Linux environments, install the Qt/X11 libraries and `xvfb` listed in [`.github/workflows/tests.yml`](../.github/workflows/tests.yml).

### 2. Running Tests & Launching from Source

```bash
# Run the full test suite (63 tests)
pytest -v

# Run end-to-end smoke tests only
pytest tests/test_smoke_e2e.py -v

# Run dependency vulnerability audit
python build_scripts/audit_dependencies.py

# Launch CobaltKey from source
python -m src.main
```

---

## Building Production Bundles & Installers

All build scripts stage sanitized source files in temporary directories and clean up intermediate PyInstaller work files automatically.

### Windows

```powershell
# 1. Build verified production bundle (dist/production/CobaltKey/)
.\.venv\Scripts\python.exe build_scripts\windows\build_production.py

# 2. Verify compiled binary launches in isolation
.\.venv\Scripts\python.exe build_scripts\verify_binary_launch.py --binary dist\production\CobaltKey\CobaltKey.exe

# 3. Create portable ZIP
Compress-Archive -Path "dist\production\CobaltKey\*" -DestinationPath "releases\windows\CobaltKey-1.0.0-win64-portable.zip" -Force

# 4. Build Inno Setup 6 installer (outputs releases/windows/CobaltKey-Setup-1.0.0-win64.exe)
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" build_scripts\windows\CobaltKey.iss
```

### macOS

```bash
chmod +x build_scripts/macos/build_dmg.sh
./build_scripts/macos/build_dmg.sh
# Outputs releases/macos/CobaltKey-1.0.0-macOS.dmg
```

### Linux (`.deb`)

Requires `dpkg-deb` (and optionally `desktop-file-utils` for `.desktop` validation):

```bash
python3 build_scripts/linux/build_deb.py
# Outputs releases/linux/cobaltkey_1.0.0_amd64.deb
```

### Production Build Protection Details

- **AST Source Sanitization (`build_scripts/prepare_prod_src.py`)**: Stages a temporary copy of `src/`, strips docstrings, comments, `assert` statements, and `if __debug__:` blocks, and mangles module-private helper functions (`_ck_<hash>`) while preserving public APIs, Qt signals/slots, and `@dataclass` fields. Optional `--pyarmor` support is available if `pyarmor` is installed.
- **Bytecode-Only Optimization (`PYTHONOPTIMIZE=2`, `optimize=2`)**: PyInstaller compiles modules into optimized `.pyc` bytecode inside the `PYZ` archive with zero project `.py` files in the output.
- **Artifact & Symbol Exclusion**: `tests/`, `docs/`, `.git/`, `pytest`, `pytestqt`, `PyInstaller`, `unittest`, `pdb`, `doctest`, and `pydoc` are excluded; `strip=True` is enabled on macOS and Linux specs.
- **Automated Verification**: `build_scripts/windows/build_production.py` runs `verify_production_bundle()` to confirm no project `.py` files or dev/test directories exist in the output, and `build_scripts/verify_binary_launch.py` verifies isolated startup.
- **Note**: Obfuscation is **not** encryption and is never relied upon to protect user passwords or keys.

---

## GitHub Actions & Release Procedures

- **Tests & Native Launch (`.github/workflows/tests.yml`)**: Runs `pytest` and `verify_binary_launch.py` across Windows, macOS, and Ubuntu on pushes and pull requests to `main`/`master`.
- **Platform Installer Workflows**:
  - `.github/workflows/build-windows-installer.yml`
  - `.github/workflows/build-macos-dmg.yml`
  - `.github/workflows/build-linux-deb.yml`
- **Dependency Audit (`.github/workflows/dependency-audit.yml`)**: Runs `pip-audit` weekly and on pushes/PRs.
- **Unified Release Workflow (`.github/workflows/build.yml`)**: Triggered by pushing a `v*` tag (e.g., `v1.0.0`) or via `workflow_dispatch`. Builds and verifies Windows, macOS, and Linux artifacts and publishes them to GitHub Releases.

All installers remain unsigned; do not commit certificates, private keys, or signing passwords to the repository.
