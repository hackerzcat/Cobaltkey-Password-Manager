# AegisVault: Password Manager

A secure, 100% offline, cross-platform desktop password manager built with **Argon2id**, **SQLCipher (AES-256)**, and **PySide6**.

AegisVault stores all credentials, URLs, notes, categories, and vault metadata locally in a fully encrypted SQLCipher database—with zero cloud accounts, zero telemetry, and zero external network calls.

---

## Features

- **100% Offline & Local-Only**: Works without an internet connection; no cloud dependencies or subscriptions.
- **Argon2id Authentication & Key Derivation**: Uses independent 128-bit random salts for master password verification and 256-bit database key derivation.
- **Full SQLCipher 4 Database Encryption**: Encrypts the entire database (credentials, usernames, URLs, notes, categories, and schema) using AES-256 with HMAC-SHA512 per-page integrity protection. Fails safely if ordinary SQLite is detected.
- **Modern Dark & Light UI**: Built in PySide6 with a security dashboard, password health overview, search, category filtering, favorites, masked secret previews, and keyboard shortcuts (`Ctrl+K` search, `Ctrl+N` add, `Ctrl+L` lock).
- **CSPRNG Password Generator**: Uses Python's `secrets` module with configurable length, character classes, and ambiguous-character exclusion.
- **Auto-Lock & Clipboard Auto-Clear**: Locks automatically after 5 minutes of inactivity (configurable) and clears copied passwords from the clipboard automatically.
- **Encrypted Backup & Restore (`.pmbak`)**: Uses SQLCipher's native `sqlcipher_export` with SHA-256 checksum and HMAC verification before restoring.
- **Legacy `passwords.db` Migration**: Detects older `passwords.db` files, requests explicit authorization, reads in read-only mode without deleting the original, and imports encrypted records directly.

---

## Screenshots

### Unlock Screen (Dark Mode)
![Unlock Screen](assets/images/login_dark.png)

### Security Dashboard (Dark Mode)
![Dashboard Dark](assets/images/dashboard_dark.png)

### Security Dashboard (Light Mode)
![Dashboard Light](assets/images/dashboard_light.png)

### Vault & Credential Inspector
![Passwords View](assets/images/passwords_dark.png)

### Password Generator
![Password Generator](assets/images/generator_dark.png)

---

## Security Architecture & Encryption Details

1. **Master Password Verification**: Salted Argon2id (`$argon2id$`, `t=3`, `m=65536` KiB, `p=4`) stored in `vault.meta.json`. The master password is never stored in plaintext or reversible encrypted form.
2. **Encryption Key Derivation**: Separate Argon2id derivation using an independent 128-bit `kdf_salt` produces a 256-bit key (`bytearray`) passed to SQLCipher (`PRAGMA key = "x'...'"`) and zeroed immediately afterward.
3. **Database Engine**: `sqlcipher3-wheels` (SQLCipher 4.12.0) with `PRAGMA cipher_use_hmac = 1`, `PRAGMA cipher_integrity_check`, `PRAGMA secure_delete = ON`, `PRAGMA temp_store = MEMORY`, and parameterized SQL queries.

See [docs/SECURITY.md](docs/SECURITY.md) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the complete security architecture and threat model.

---

## Technology Stack

- **Language**: Python 3.11+
- **Cryptography**: `argon2-cffi`, `sqlcipher3-wheels`, Python `secrets`, `cryptography` (legacy migration only)
- **Desktop GUI**: `PySide6` (Qt 6)
- **Testing**: `pytest`, `pytest-qt`
- **Packaging**: `PyInstaller`, GitHub Actions (`windows-latest`, `macos-latest`, `ubuntu-latest`)

---

## Download & Installation

Standalone executables require **no Python installation** and **no manual dependency setup**.

- **Windows**: Download `PasswordManager.exe` (standalone) or `AegisVault-1.0.0-win64-portable.zip` from GitHub Releases. Run `PasswordManager.exe` directly. (An Inno Setup script is also provided in `installer/windows/setup.iss`.)
- **macOS**: Download `AegisVault-1.0.0-macOS.dmg` from GitHub Releases, mount it, and drag `PasswordManager.app` to Applications.
- **Linux**: Download `aegisvault_1.0.0_amd64.deb` (`sudo dpkg -i aegisvault_1.0.0_amd64.deb`) or `AegisVault-1.0.0-linux-x86_64.tar.gz` from GitHub Releases. Requires standard X11/Wayland Qt runtime libraries (`libegl1`, `libgl1`, `libxkbcommon-x11-0`, `libxcb-cursor0`).

Full platform instructions are available in [docs/INSTALLATION.md](docs/INSTALLATION.md).

---

## Database Storage Location

User vault files are stored outside the installation directory so application updates never overwrite your vault:

- **Windows**: `%LOCALAPPDATA%\PasswordManager\`
- **macOS**: `~/Library/Application Support/PasswordManager/`
- **Linux**: `$XDG_DATA_HOME/password-manager/` or `~/.local/share/password-manager/`

---

## Backup, Restore & Master Password Limitations

- **Creating Backups**: Open **Backup & Restore**, enter your master password, and save a `.pmbak` file. Backups remain AES-256 SQLCipher encrypted—plaintext exports are never generated.
- **Restoring Backups**: Click **Restore Backup...** (either from the login screen or inside **Backup & Restore**). Backups are verified for archive integrity, SHA-256 checksum, Argon2id verifier, and SQLCipher HMAC page integrity before replacing an existing vault.
- **Master Password Recovery**: There is **no password reset or recovery backdoor**. If you forget your master password, your vault and backups cannot be decrypted. Always remember your master password and keep `.pmbak` backups in a safe offline location.

---

## Development, Testing & Building

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
# Windows: .\.venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate

# 2. Install runtime + development dependencies
pip install -r requirements-dev.txt

# 3. Run automated unit, security, and UI integration tests
pytest -v

# 4. Run the application from source
python -m src.main
```

### Building Standalone Binaries

```powershell
# Windows standalone EXE
$env:AEGISVAULT_BUILD_MODE = "onefile"
pyinstaller --noconfirm --clean installer\windows\PasswordManager.spec
```

Cross-platform builds for Windows, macOS, and Linux are automated via `.github/workflows/build.yml` and `.github/workflows/tests.yml`.

---

## Contributing

1. Fork the repository and create a feature branch.
2. Follow PEP 8, add type hints, and never weaken cryptographic defaults or log sensitive values.
3. Add `pytest` tests for new functionality and ensure `pytest -v` passes.
4. Open a pull request describing your changes.

---

## License

Licensed under the [MIT License](LICENSE).
