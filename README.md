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

## Installation (No Technical Tools Required)

Everyday users do **not** need Python, Git, Node.js, or any developer software.

### Windows

1. Download **`CobaltKey-Setup-1.0.0-win64.exe`** from Releases (or `releases/windows/`).
2. Double-click the installer and follow the setup wizard.
3. Launch **CobaltKey** from your Desktop shortcut or the Windows Start Menu.

*(A portable archive, `CobaltKey-1.0.0-win64-portable.zip`, is also available if you prefer running without installing.)*

### macOS & Linux

Packaging recipes and GitHub Actions release workflows are included for macOS (`.dmg`) and Linux (`.deb`, `.tar.gz`, and optional `.AppImage`). See [docs/INSTALLATION.md](docs/INSTALLATION.md) for platform details and build status.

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

## Where Your Data Is Stored

User data is kept outside the program installation folder so updates never overwrite your logins:

- **Windows**: `%LOCALAPPDATA%\CobaltKey\`
- **macOS**: `~/Library/Application Support/CobaltKey/`
- **Linux**: `$XDG_DATA_HOME/cobaltkey/` or `~/.local/share/cobaltkey/`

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

Build scripts keep intermediate PyInstaller work files in temporary directories and place only the finished distributables into `releases/`:

```powershell
# Windows (produces CobaltKey-Setup-1.0.0-win64.exe and portable ZIP in releases\windows\)
.\.venv\Scripts\python.exe installer\build_release.py
```

---

## Contributing

1. Fork the repository and create a feature branch.
2. Keep cryptographic defaults strong and never log secrets or store plaintext passwords.
3. Add `pytest` tests for new behavior and confirm `pytest -v` passes.
4. Submit a pull request explaining your changes.

---

## License

Licensed under the [MIT License](LICENSE).
