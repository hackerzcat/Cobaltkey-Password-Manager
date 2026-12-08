# CobaltKey

**CobaltKey** is a private, offline desktop password manager that keeps your logins, notes, and backups encrypted on your own device—with no cloud servers, no subscriptions, and no tracking.

Built with **Argon2id**, **SQLCipher 4 (AES-256)**, and **PySide6**.

---

## Why CobaltKey?

- **Two-Layer Credential Separation**: Uses a dedicated **Account Password** to sign in and encrypt portable backups, and a separate **Master Password** exclusively to encrypt and unlock your password vault.
- **100% Local & Private**: All accounts and vaults live directly on your computer. CobaltKey never phones home or sends credentials over the network.
- **Strong End-to-End Vault Encryption**: Every saved website, username, password, note, and category is encrypted inside a SQLCipher 4 (AES-256) database with per-page HMAC-SHA512 integrity checks.
- **Safe Account Deletion with Verified Backup**: When deleting an account, CobaltKey guides you through saving and verifying an encrypted backup (`.ckbak`) before any local data is erased.
- **Clean Dark & Light Interface**: Beginner-friendly navigation, instant search (`Ctrl+K`), quick copy with automatic clipboard clearing, password health overview, and a built-in password generator.

---

## Account Password vs. Master Password

CobaltKey separates your login and backup credentials from your vault encryption key:

| Credential | Created When | Used For | Stored How |
| :--- | :--- | :--- | :--- |
| **Account Password** | During account registration (Full Name, Email, Password) | Signing into your CobaltKey account, managing account settings, and encrypting/restoring `.ckbak` backups | Salted Argon2id hash in `accounts.json` (never plaintext) |
| **Master Password** | Right after registration (Step 2) | Exclusively locking, unlocking, and encrypting/decrypting your password vault (`vault.db`) | Never stored; verified via salted Argon2id and used to derive the 256-bit SQLCipher key |

CobaltKey enforces that your **Account Password** and **Master Password** are never the same.

> **Important Local-Only Limitation:** Because CobaltKey has no cloud server, there is no "Forgot Password" email reset. If you lose your Master Password, your vault cannot be decrypted. Always keep verified `.ckbak` backups in a safe place.

---

## Installation

CobaltKey is distributed as source code and built locally into a native installer or app bundle for your operating system.

> **Important:** Download or clone the **entire repository** rather than a single `installer/` subfolder. The platform build scripts bundle application source files (`src/`), icons (`assets/`), and `LICENSE` from the repository root.

Quick links to the repository and platform build folders on GitHub:
- **Repository:** https://github.com/hackerzcat/Secure-Password-Manager
- **Direct ZIP Download:** https://github.com/hackerzcat/Secure-Password-Manager/archive/refs/heads/main.zip
- **Windows Build Folder:** [`installer/windows/`](https://github.com/hackerzcat/Secure-Password-Manager/tree/main/installer/windows)
- **macOS Build Folder:** [`installer/macos/`](https://github.com/hackerzcat/Secure-Password-Manager/tree/main/installer/macos)
- **Linux Build Folder:** [`installer/linux/`](https://github.com/hackerzcat/Secure-Password-Manager/tree/main/installer/linux)

---

### Windows Installation

#### Prerequisites
- **Python 3.10+** (with **Add Python to PATH** enabled during installation)
- **Inno Setup 6 or 7** (download from [jrsoftware.org](https://jrsoftware.org/isinfo.php)) to compile the `.exe` setup wizard

#### Steps
1. Visit the [CobaltKey GitHub repository](https://github.com/hackerzcat/Secure-Password-Manager).
2. Click **Code → Download ZIP** (or download the [main branch ZIP](https://github.com/hackerzcat/Secure-Password-Manager/archive/refs/heads/main.zip)) and extract the archive, or clone it with Git:
   ```powershell
   git clone https://github.com/hackerzcat/Secure-Password-Manager.git
   ```
3. Open **Command Prompt** or **PowerShell** inside the extracted/cloned repository folder (`Secure-Password-Manager`).
4. Create a virtual environment and install the required Python packages:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\activate
   pip install -r requirements.txt pyinstaller
   ```
5. Run the Windows build script from the repository root:
   ```powershell
   python installer/windows/build_release.py
   ```
6. Wait for the build to complete. The script automatically:
   - Packages CobaltKey using PyInstaller in a temporary directory.
   - Compiles the Windows setup wizard with Inno Setup.
   - Moves the verified installer directly into the `installer/` folder.
   - Deletes the `installer/windows/` folder and temporary build files once the `.exe` is verified.

   After the script finishes, your `installer/` folder will contain:
   ```text
   installer/
   └── CobaltKey-Setup-1.0.0-win64.exe
   ```
   *(Your [`installer/windows/`](https://github.com/hackerzcat/Secure-Password-Manager/tree/main/installer/windows) folder is removed automatically on success so only the ready-to-run installer remains.)*
7. Open the `installer/` folder and double-click **`CobaltKey-Setup-1.0.0-win64.exe`**.
8. Follow the setup wizard instructions to complete installation (you can optionally enable **Create a desktop shortcut** during setup).
9. Launch **CobaltKey** from your **Desktop shortcut** or the **Windows Start Menu**.

---

### macOS Installation

#### Prerequisites
- **macOS 12.0 or later**
- **Python 3.10+** (Xcode Command Line Tools / `hdiutil` are included with macOS)

#### Steps
1. Visit the [CobaltKey GitHub repository](https://github.com/hackerzcat/Secure-Password-Manager) (macOS build recipe is in [`installer/macos/`](https://github.com/hackerzcat/Secure-Password-Manager/tree/main/installer/macos)).
2. Click **Code → Download ZIP** and extract it, or clone the repository in **Terminal**:
   ```bash
   git clone https://github.com/hackerzcat/Secure-Password-Manager.git
   cd Secure-Password-Manager
   ```
3. Create a virtual environment and install the required Python packages:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt pyinstaller
   ```
4. Make the macOS build script executable and run it:
   ```bash
   chmod +x installer/macos/build_dmg.sh
   ./installer/macos/build_dmg.sh
   ```
   This builds `CobaltKey.app` and packages it into `releases/macos/CobaltKey-1.0.0-macOS.dmg`.
5. Open **`releases/macos/CobaltKey-1.0.0-macOS.dmg`** in Finder and drag **`CobaltKey.app`** into the **Applications** folder.
6. Launch **CobaltKey** from **Applications** or **Spotlight**.
   *(On the first launch of a locally built unsigned app, macOS Gatekeeper may ask you to right-click `CobaltKey.app` and choose **Open**.)*

---

### Linux Installation

#### Prerequisites
- **Python 3.10+**
- Qt 6 / X11 system libraries and packaging tools (`dpkg-dev` for `.deb` packages; optional `appimagetool` if you also want an `.AppImage`)

#### Steps
1. Visit the [CobaltKey GitHub repository](https://github.com/hackerzcat/Secure-Password-Manager) (Linux build recipe is in [`installer/linux/`](https://github.com/hackerzcat/Secure-Password-Manager/tree/main/installer/linux)).
2. Click **Code → Download ZIP** and extract it, or clone the repository in a terminal:
   ```bash
   git clone https://github.com/hackerzcat/Secure-Password-Manager.git
   cd Secure-Password-Manager
   ```
3. Install the required system libraries (Debian/Ubuntu example):
   ```bash
   sudo apt-get update
   sudo apt-get install -y libegl1 libgl1 libxkbcommon-x11-0 libxcb-cursor0 dpkg-dev
   ```
4. Create a virtual environment and install the required Python packages:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt pyinstaller
   ```
5. Make the Linux build script executable and run it:
   ```bash
   chmod +x installer/linux/build_linux.sh
   ./installer/linux/build_linux.sh
   ```
   This creates the following packages in `releases/linux/`:
   - `cobaltkey_1.0.0_amd64.deb` (Debian/Ubuntu package)
   - `CobaltKey-1.0.0-linux-x86_64.tar.gz` (Standalone archive for any Linux distribution)
   - `CobaltKey-1.0.0-x86_64.AppImage` (Created automatically only if `appimagetool` is installed)
6. Install and launch CobaltKey using your preferred format:
   - **Debian / Ubuntu (`.deb`):**
     ```bash
     sudo dpkg -i releases/linux/cobaltkey_1.0.0_amd64.deb
     cobaltkey
     ```
     You can also launch **CobaltKey** from your desktop application menu.
   - **Standalone Archive (`.tar.gz`):**
     ```bash
     tar -xzf releases/linux/CobaltKey-1.0.0-linux-x86_64.tar.gz
     ./CobaltKey-Linux/CobaltKey
     ```
   - **AppImage (`.AppImage`, if generated):**
     ```bash
     chmod +x releases/linux/CobaltKey-1.0.0-x86_64.AppImage
     ./releases/linux/CobaltKey-1.0.0-x86_64.AppImage
     ```

---

## Getting Started

1. **Create Your Account**: Launch CobaltKey and click **Create Your Account**. Enter your **Full Name**, **Email Address**, and a strong **Account Password**.
2. **Set Your Master Password**: On Step 2, choose a separate **Master Password** to protect your password vault.
3. **Add Your First Login**: Click **+ Add Login** (or press `Ctrl+N`), fill in your site and username, and either enter a password or click **Generate Strong**.
4. **Lock or Sign Out Anytime**: Press `Ctrl+L` (or wait for inactivity auto-lock) to lock your vault while staying signed in, or click **Sign Out** to switch accounts.

---

## Backup & Restoration

### Downloading an Encrypted Backup

You can export a backup anytime from **Backup & Restore**:

1. Open **Backup & Restore** from the sidebar.
2. Enter your **Account Password** (or check the option to use a one-time custom backup password).
3. Click **Save & Verify Backup...** and choose where to store your `.ckbak` file.

CobaltKey exports an encrypted SQLCipher snapshot (never plaintext) and verifies the file's SHA-256 checksum, Argon2id verifier, and database integrity before confirming success.

### Restoring a Backup

- **Before signing in**: Click **Restore from Backup...** on the Welcome or Sign In screen.
- **While signed in**: Open **Backup & Restore** and click **Restore from Backup...**.
- Select your `.ckbak` (or legacy `.pmbak`) file, enter the **Account / Backup Password** used when creating it, and choose a **Master Password** to protect the restored vault.

---

## Deleting Your Account Safely

1. Open **Account** from the sidebar (or click **Delete This Account...** on the Unlock screen).
2. Click **Delete Account...** in the Danger Zone.
3. Review the permanent deletion warning and choose **Download an encrypted backup (.ckbak) before deleting (Recommended)**.
4. Enter your **Account Password** and click **Download & Verify Encrypted Backup...** to save your backup to your chosen location.
   - If the backup fails or you cancel saving, deletion cannot proceed unless you explicitly switch to deleting without a backup.
5. Continue to final confirmation, type `DELETE`, and click **Permanently Delete Account**.

---

## Uninstallation

- **Windows**: Open **Settings → Apps → Installed apps**, find **CobaltKey**, and click **Uninstall** (or run Uninstall from the CobaltKey Start Menu folder).
  - Uninstalling removes the application binaries and shortcuts while leaving your encrypted local data folder intact unless you remove it manually or delete your account inside the app first.

---

## Troubleshooting

- **"Your Master Password must be different from your Account Password"**: CobaltKey blocks using the same password for both roles. Pick two distinct strong passwords.
- **Locked out after multiple wrong attempts**: CobaltKey enforces an increasing cooldown after 5 consecutive incorrect passwords to protect against brute-force guessing. Wait for the timer shown in the error message and try again.
- **Cannot restore a backup**: Confirm you are entering the **Account Password** (or custom backup password) that was used when the `.ckbak` file was exported, rather than your vault's Master Password.
- **Upgrading from an older version**: CobaltKey automatically detects pre-rebrand local vaults and legacy `.pmbak` backups, as well as older `passwords.db` files via **Security → Import Legacy Database...**.

---

## Security & Architecture Docs

- [Security Architecture & Threat Model](docs/SECURITY.md)
- [Architecture Overview](docs/ARCHITECTURE.md)
- [Installation & Packaging Guide](docs/INSTALLATION.md)

---

## Development, Testing & Building

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
# Windows: .\.venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate

# 2. Install runtime and development dependencies
pip install -r requirements-dev.txt

# 3. Run the automated test suite
pytest -v

# 4. Run CobaltKey from source
python -m src.main
```

### Building Standalone Installers

All build scripts keep intermediate PyInstaller work files in temporary directories:

```powershell
# Windows (outputs CobaltKey-Setup-1.0.0-win64.exe to installer/ and deletes installer/windows/)
.\.venv\Scripts\python.exe installer\windows\build_release.py
```

```bash
# macOS (outputs CobaltKey-1.0.0-macOS.dmg to releases/macos/)
./installer/macos/build_dmg.sh

# Linux (outputs .deb, .tar.gz, and optional .AppImage to releases/linux/)
./installer/linux/build_linux.sh
```

---

## License

Licensed under the [MIT License](LICENSE).
