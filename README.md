# CobaltKey

**CobaltKey** is a private, offline desktop password manager that keeps your logins, notes, and backups encrypted on your own device—with no cloud servers, no accounts on remote servers, and no telemetry.

Built with **Argon2id**, **SQLCipher 4 (AES-256)**, and **PySide6**, CobaltKey v1.0.0 runs natively on **Windows**, **macOS**, and **Linux**.

---

## Overview

CobaltKey is designed around a local-first, zero-cloud model:

- **Two-Layer Credential Separation**: Uses a dedicated **Account Password** to sign in locally and encrypt portable backups, and a separate **Master Password** exclusively to encrypt and unlock your password vault.
- **100% Offline & Private**: All accounts, encrypted vaults, and backups stay on your computer. CobaltKey makes no network requests.
- **Full-Database Encryption**: Every saved title, website, URL, username, password, note, category, and preference is stored inside an encrypted **SQLCipher 4 (AES-256)** database with per-page HMAC-SHA512 integrity checks.
- **Safe Account Deletion**: Deleting an account walks you through exporting and verifying an encrypted `.ckbak` backup before any local data is erased.

---

## Main Features

- **Local Multi-Account Support**: Create and switch between isolated local accounts on the same device, each with its own encrypted vault directory.
- **Strong Password Policy & Strength Meter**: Real-time password strength analysis and rule checks (minimum 8 characters for Account Passwords, minimum 10 characters for Master Passwords, mixed character classes, and common-password filtering).
- **Cryptographically Secure Password Generator**: Uses Python's `secrets` CSPRNG to generate passwords from 4 to 128 characters (default 16) with toggles for uppercase, lowercase, digits, special characters, and ambiguous-character exclusion (`0Ool1I|S5B8Z2`).
- **Fast Search, Favorites & Categories**: Filter by category, favorites, or sort order; jump to search anytime with `Ctrl+K`.
- **Auto-Lock & Timed Clipboard Clearing**: Automatically locks your vault after configurable inactivity (1–60 minutes) and clears copied passwords from the clipboard automatically (5–120 seconds, default 20s).
- **Encrypted Backup & Verified Restore**: Export `.ckbak` archives encrypted with `sqlcipher_export`, verified with SHA-256 checksums, Argon2id verifiers, and SQLCipher integrity checks. Legacy `.pmbak` backups are also supported on restore.
- **Dark & Light Themes**: Clean desktop interface with switchable Dark and Light themes in **Preferences**.
- **Brute-Force Rate Limiting**: Persistent exponential cooldowns after 5 consecutive failed sign-in or vault unlock attempts (up to 120 seconds).

---

## Supported Operating Systems

| Platform | Architecture | Distribution Format | Notes |
| :--- | :--- | :--- | :--- |
| **Windows** | 64-bit (`x64`) | `CobaltKey-Setup-1.0.0-win64.exe` | Unsigned build; no Python required |
| **macOS** | Apple Silicon / Intel (host-built) | `CobaltKey-1.0.0-macOS.dmg` | Unsigned `.app` bundle; no Python required |
| **Linux** | `amd64` (Debian / Ubuntu / Mint) | `cobaltkey_1.0.0_amd64.deb` | Unsigned `.deb` package; no Python required |

Running from source requires **Python 3.11 or newer** (tested on Python 3.12 and 3.13 in CI).

---

## Installation

End users should download and install CobaltKey exclusively from the official [GitHub Releases](https://github.com/hackerzcat/Secure-Password-Manager/releases) page:

- **Windows**: Download the `.exe` installer (`CobaltKey-Setup-1.0.0-win64.exe`).
- **macOS**: Download the `.dmg` installer (`CobaltKey-1.0.0-macOS.dmg`).
- **Linux**: Download the `.deb` installer (`cobaltkey_1.0.0_amd64.deb`).

> **Note:** `.sh` and `.py` files in this repository (such as those under `build_scripts/`) are internal development and build scripts. They are **not** intended for normal end-user installation.

CobaltKey installers are currently distributed as **unsigned builds**. Because they are not signed with a paid commercial certificate, your operating system may show a security prompt on first launch.

### Windows

1. Download **`CobaltKey-Setup-1.0.0-win64.exe`** from [GitHub Releases](https://github.com/hackerzcat/Secure-Password-Manager/releases).
2. Double-click `CobaltKey-Setup-1.0.0-win64.exe`.
3. **Windows SmartScreen Warning (Unsigned Build)**:
   - If Windows shows *"Windows protected your PC"*, click **More info**, then click **Run anyway** to start the setup wizard.
4. Follow the installation wizard (installs per-user by default without requiring administrator privileges) and optionally create a Desktop shortcut.
5. Launch **CobaltKey** from the Start Menu or Desktop shortcut.

**Uninstalling on Windows:**
- Open **Settings → Apps → Installed apps**, select **CobaltKey**, and click **Uninstall** (or use **Uninstall CobaltKey** in the Start Menu).
- Uninstalling removes the application files and shortcuts while preserving your encrypted local data folder (`%LOCALAPPDATA%\.ckdata`).

### macOS

1. Download **`CobaltKey-1.0.0-macOS.dmg`** from [GitHub Releases](https://github.com/hackerzcat/Secure-Password-Manager/releases).
2. Double-click the `.dmg` file and drag **`CobaltKey.app`** into the **Applications** folder.
3. **Gatekeeper Warning (Unsigned Build)**:
   - Because `CobaltKey.app` is unsigned, macOS Gatekeeper may block double-clicking it on first launch.
   - To launch safely: open **Applications** in Finder, **Control-click (or right-click)** `CobaltKey.app`, choose **Open**, and confirm **Open** in the dialog.
   - On newer macOS versions where **Open** is not offered directly, attempt to open `CobaltKey.app`, then go to **System Settings → Privacy & Security**, scroll down to the CobaltKey notice, and click **Open Anyway**.
4. After the first launch is allowed, you can open CobaltKey normally from **Applications** or Spotlight.

**Uninstalling on macOS:**
- Quit **CobaltKey**, drag **`CobaltKey.app`** from **Applications** to the **Trash**, and empty the Trash.
- Your encrypted local data folder (`~/Library/Application Support/.ckdata`) is preserved unless you delete it manually.

### Linux (Debian / Ubuntu / Linux Mint)

1. Download **`cobaltkey_1.0.0_amd64.deb`** from [GitHub Releases](https://github.com/hackerzcat/Secure-Password-Manager/releases).
2. Install using your graphical Software/Package Manager (double-click the `.deb` file and click **Install**), or install via terminal so `apt` resolves any required system libraries automatically:
   ```bash
   sudo apt update
   sudo apt install ./cobaltkey_1.0.0_amd64.deb
   ```
3. Launch **CobaltKey** from your desktop application menu or run `cobaltkey` in a terminal.

**Uninstalling on Linux:**
- Remove the package via your Software Manager or run:
  ```bash
  sudo apt remove cobaltkey
  ```
- Uninstalling removes `/opt/cobaltkey`, `/usr/bin/cobaltkey`, the desktop entry, and icons while preserving your encrypted local vaults and backups in `~/.local/share/.ckdata` during upgrades, `remove`, and `purge`.

For detailed packaging and troubleshooting steps, see [Installation & Packaging Guide](docs/INSTALLATION.md).

---

## First-Time Setup

1. **Create Your Account**: Launch CobaltKey and click **Create Your Account**. Enter your **Full Name**, **Email Address**, and a strong **Account Password** (at least 8 characters, including uppercase, lowercase, digit, and special character).
2. **Set Your Master Password**: On Step 2, choose a separate **Master Password** (at least 10 characters, meeting complexity rules) to encrypt and unlock your vault.
   - CobaltKey requires your **Account Password** and **Master Password** to be different.
3. **Add Your First Login**: Click **+ Add Login** (or press `Ctrl+N`), enter the service details, and either type a password or use **Generate Strong**.

> **Important:** Because CobaltKey has no cloud server, there is no "Forgot Password" email reset. If you lose your Master Password, your vault cannot be decrypted. Always keep verified `.ckbak` backups in a safe offline location.

---

## Application Usage Guide

### Navigation

CobaltKey organizes its workspace into three sidebar sections:

- **Vault**: **Overview** (dashboard summary & strength health), **All Passwords**, **Favorites**, and **Categories**
- **Tools**: **Generator**, **Backup & Restore**, and **Security** (Master Password rotation, protection status, and recent vault activity)
- **System**: **Account** (profile, Account Password change, and Delete Account wizard), **Preferences** (auto-lock, clipboard clear timeout, Dark/Light theme, vault folder), and **About**

### Keyboard Shortcuts

| Shortcut | Action |
| :--- | :--- |
| `Ctrl+N` | Add a new login |
| `Ctrl+K` | Focus the password search bar |
| `Ctrl+L` | Lock the vault immediately |

### Encrypted Backups & Restoration

- **Export Backup**: Open **Backup & Restore** from the sidebar, enter your **Account Password** (or enable a one-time custom backup password), and click **Save & Verify Backup...** to create a `.ckbak` file.
- **Restore Backup**: Click **Restore from Backup...** on the Welcome / Sign In screen or inside **Backup & Restore**. Select a `.ckbak` (or legacy `.pmbak`) file, enter the backup's password, and set a separate Master Password for the restored vault.

### Deleting Your Account Safely

1. Open **Account** from the sidebar (or click **Delete This Account...** on the Unlock screen).
2. Click **Delete Account...** in the Danger Zone.
3. Choose **Download an encrypted backup (.ckbak) before deleting (Recommended)**, enter your **Account Password**, and save/verify the backup.
4. Type `DELETE` to confirm permanent removal of the local account and its encrypted vault directory.

---

## Security & Encryption Overview

| Component | Implementation |
| :--- | :--- |
| **Password Verification** | Salted Argon2id (`argon2-cffi`, `Type.ID`, `t=3`, `m=65536` KiB, `p=4`, 128-bit salt) |
| **Key Derivation** | Argon2id (`hash_secret_raw`, `Type.ID`, `t=3`, `m=65536` KiB, `p=4`, 256-bit key, independent 128-bit salt) |
| **Vault Database** | SQLCipher 4 (`sqlcipher3-wheels`), AES-256-CBC with per-page HMAC-SHA512 (`cipher_use_hmac = 1`, `cipher_page_size = 4096`) |
| **Credential Separation** | Account Password (`$argon2id$` in `.reg.dat`) and Master Password (`$argon2id$` in `.s0.idx`) are verified distinct |
| **Password Generator** | Python `secrets` CSPRNG backed by OS cryptographic entropy |
| **Local Storage** | Concealed local directory (`.ckdata`) with restrictive file permissions and sanitized rotating logs |

For the full threat model, storage layout, and security guarantees, see [Security Architecture & Threat Model](docs/SECURITY.md) and [Architecture Overview](docs/ARCHITECTURE.md).

---

## Developer Setup & Building from Source

### Prerequisites

- **Python**: 3.11+ (3.12 or 3.13 recommended)
- **Linux runtime/test libraries** (Ubuntu/Debian): `libegl1`, `libgl1`, `libxkbcommon0`, `libxkbcommon-x11-0`, `libxcb-cursor0`, `libxcb-icccm4`, `libxcb-image0`, `libxcb-keysyms1`, `libxcb-randr0`, `libxcb-render-util0`, `libxcb-shape0`, `libxcb-xinerama0`, `libxcb-xfixes0`, `libdbus-1-3`, `libfontconfig1`, `xvfb` (for headless tests)

### Running from Source & Testing

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
# Windows: .\.venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate

# 2. Install runtime and development dependencies
pip install -r requirements-dev.txt

# 3. Run the automated test suite (63 tests)
pytest -v

# 4. Launch CobaltKey from source
python -m src.main
```

### Dependencies

**Runtime (`requirements.txt`):**
- `sqlcipher3-wheels==0.5.7`
- `argon2-cffi==25.1.0`
- `PySide6==6.12.1`
- `cryptography==51.0.1`

**Development & Packaging (`requirements-dev.txt`):**
- `pytest==9.2.0`, `pytest-qt==4.5.0`, `pyinstaller==6.22.3`, `pip-audit==2.10.1`

### Building Standalone Installers (Developers Only)

- **Windows** (production bundle + Inno Setup 6 installer):
  ```powershell
  .\.venv\Scripts\python.exe build_scripts\build_production.py
  & "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" build_scripts\windows\CobaltKey.iss
  ```
- **macOS** (outputs `releases/macos/CobaltKey-1.0.0-macOS.dmg`):
  ```bash
  chmod +x build_scripts/macos/build_dmg.sh
  ./build_scripts/macos/build_dmg.sh
  ```
- **Linux** (outputs `releases/linux/cobaltkey_1.0.0_amd64.deb`):
  ```bash
  python3 build_scripts/linux/build_deb.py
  ```

---

## Troubleshooting

- **"Your Master Password must be different from your Account Password"**: CobaltKey enforces strict separation between your login/backup credential and your vault encryption key. Choose two distinct passwords.
- **Locked out after multiple wrong attempts**: After 5 consecutive failed attempts, CobaltKey enforces an increasing cooldown (up to 120 seconds) persisted across restarts. Wait for the countdown to finish and try again.
- **Backup restore fails with authentication error**: Make sure you enter the **Account Password** (or custom backup password) used when the `.ckbak` file was created—not your vault's Master Password.
- **Windows SmartScreen / macOS Gatekeeper warning**: Current releases are unsigned. Follow the platform-specific first-launch steps in the [Installation](#installation) section above.
- **Upgrading from older versions**: CobaltKey automatically migrates pre-concealment `CobaltKey` / `PasswordManager` data directories on startup, supports restoring legacy `.pmbak` backups, and prompts to import an older `passwords.db` file if detected.

---

## Known Limitations

- **No Cloud Sync or Remote Recovery**: All data is local-only; forgetting your Master Password means your vault cannot be recovered without a valid `.ckbak` backup and its backup password.
- **Unsigned Binaries**: Installers are not code-signed with commercial certificates, which triggers SmartScreen (Windows) or Gatekeeper (macOS) prompts on first run.
- **Host OS Trust Boundary**: Like any desktop password manager, CobaltKey cannot protect credentials against active malware, keyloggers, or screen scrapers running with user/admin privileges on the host OS.
- **Python Memory Lifetime**: Mutable `bytearray` key buffers are zeroed after use, but immutable Python `str`/`bytes` objects cannot be deterministically wiped from RAM.

---

## Contributing & License

- **Repository**: [github.com/hackerzcat/Secure-Password-Manager](https://github.com/hackerzcat/Secure-Password-Manager)
- **Releases**: [github.com/hackerzcat/Secure-Password-Manager/releases](https://github.com/hackerzcat/Secure-Password-Manager/releases)
- **License**: Licensed under the [MIT License](LICENSE).

Contributions are welcome via pull requests. Before submitting changes, run `pytest -v` and `python build_scripts/audit_dependencies.py` to verify all tests and dependency checks pass. Never commit secrets, private keys, or signing credentials.
