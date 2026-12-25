# Security Architecture & Threat Model

CobaltKey is designed around a local-only, zero-cloud architecture using standard cryptographic libraries (`argon2-cffi` and `sqlcipher3-wheels`).

## 1. Credential Separation

CobaltKey enforces strict separation between two distinct user credentials:

1. **Account Password**:
   - Created during registration (`Full Name`, `Email Address`, `Account Password`, minimum 8 characters with uppercase, lowercase, digit, and special character).
   - Used solely for local account sign-in, account profile/deletion authorization, and encrypting/restoring `.ckbak` backups.
   - Stored as a salted Argon2id PHC hash (`$argon2id$`) inside the local account registry (`.reg.dat`)—never in plaintext and never used as the vault database encryption key.
2. **Master Password**:
   - Created after registration to protect the user's password vault (minimum 10 characters with uppercase, lowercase, digit, and special character).
   - Verified via an independent salted Argon2id verifier (`.s0.idx`) and used with a separate 128-bit `kdf_salt` to derive the 256-bit SQLCipher AES-256 key (`bytearray`, zeroed immediately after opening).
   - CobaltKey verifies via Argon2id comparison that the Master Password and Account Password (as well as Backup Passwords) are strictly distinct.

## 2. Cryptographic Primitives

| Component | Algorithm / Mechanism | Configuration |
| :--- | :--- | :--- |
| Account & Master Password Hashing | Argon2id (`argon2.PasswordHasher`, `Type.ID`) | `t=3`, `m=65536` KiB (64 MiB), `p=4`, 128-bit random salt |
| Vault & Backup Key Derivation | Argon2id (`argon2.low_level.hash_secret_raw`, `Type.ID`) | `t=3`, `m=65536` KiB, `p=4`, 256-bit output (`hash_len=32`), independent 128-bit salt |
| Full Vault Encryption | SQLCipher 4 (`sqlcipher3-wheels`) | AES-256-CBC with per-page HMAC-SHA512 (`cipher_use_hmac = 1`, `cipher_page_size = 4096`, `PBKDF2_HMAC_SHA512`) |
| Password Generator | Python `secrets` CSPRNG | OS cryptographic entropy (`BCryptGenRandom` / `getrandom` / `/dev/urandom`) |

## 3. Key Management & Memory Handling

- Derived 256-bit database keys are returned as mutable `bytearray` objects and formatted as raw hex literals (`x'<64 hex>'`) for `PRAGMA key`.
- Immediately after SQLCipher opens or rekeys the database, `zero_bytearray()` overwrites the key buffer with zero bytes.
- Neither the Master Password nor the derived 256-bit database key is ever written to disk.
- Locking the vault (`Ctrl+L`, inactivity auto-lock, or window close) closes the SQLCipher connection and clears active service/session references.

## 4. Database & Brute-Force Controls

- **Strict SQLCipher Enforcement**: At connection open, `VaultDatabase._verify_sqlcipher_active()` checks `PRAGMA cipher_version` and `PRAGMA cipher_use_hmac`. Plain SQLite drivers are refused (`CryptoDriverError`).
- **Full-File Encryption**: Account titles, website names, URLs, usernames, passwords, notes, categories, timestamps, audit logs, and preferences are encrypted inside `.s0.dat`.
- **Integrity & Tamper Detection**: Every open validates `PRAGMA cipher_integrity_check` and `SELECT count(*) FROM sqlite_master`.
- **Persistent Rate Limiting**: Both `AccountManager` and `VaultAuthManager` track consecutive failed attempts and persist exponential cooldowns across restarts after 5 consecutive failures (capped at 120 seconds).
- **Secure Deletion & Parameterized SQL**: Enables `PRAGMA secure_delete = ON`, `PRAGMA temp_store = MEMORY`, `PRAGMA foreign_keys = ON`, and `?` parameterized SQL everywhere.

## 5. Local Data Storage & Permissions

CobaltKey stores user data locally inside a concealed directory (`.ckdata`):

- **Windows**: `%LOCALAPPDATA%\.ckdata\`
- **macOS**: `~/Library/Application Support/.ckdata/`
- **Linux**: `$XDG_DATA_HOME/.ckdata/` (fallback `~/.local/share/.ckdata/`)
- **Override**: `COBALTKEY_DATA_DIR` environment variable

Inside `.ckdata`:
- `.reg.dat`: Local account registry (`account_id`, `full_name`, `email`, salted `$argon2id$` Account Password verifier, lockout state).
- `.stores/<account_id>/.s0.dat`: SQLCipher-encrypted vault database.
- `.stores/<account_id>/.s0.idx`: Non-secret Argon2id KDF parameters, `kdf_salt`, and independent `$argon2id$` Master Password verifier.
- `.stores/<account_id>/.arch/`: Default backup directory.
- `.diag/.sys.dat`: Rotating operational log (1 MiB max, 3 backups), filtered by `SensitiveDataFilter` to redact accidental secret-like patterns.

Opaque filenames are a concealment layer only; real confidentiality and integrity rely on Argon2id and SQLCipher 4. Directories and files are created with restrictive OS permissions (`0o700` / `0o600` on POSIX; user-scoped ACLs via `icacls` on Windows). Pre-concealment `CobaltKey` / `PasswordManager` directories and legacy filenames (`accounts.json`, `vault.db`, `vault.meta.json`) are migrated automatically on startup.

## 6. Encrypted Backups (`.ckbak`) & Recovery

- **Account-Protected Backups (`.ckbak`)**: Exported via SQLCipher's native `sqlcipher_export` using a freshly generated random backup KDF salt and a key derived from the **Account Password** (or a separate custom backup password—never plaintext, and never the Master Password).
- **Mandatory Integrity Verification**: Before reporting export success (or allowing account deletion when backup export is chosen), CobaltKey verifies the exported SQLCipher database (`ensure_schema_valid`, `verify_integrity`), archive ZIP layout, SHA-256 checksum (`db_sha256`), and Argon2id verifier.
- **Verified Restore**: Restores verify archive integrity and decrypt with the Backup/Account Password, then rekey the restored vault to a separate Master Password before installing it. Legacy v1 `.pmbak` archives remain supported for backward compatibility.
- **Account Deletion**: Requires Account Password verification, optional verified backup export, and typing `DELETE` before locking the vault, securely removing the account's isolated `.stores/<account_id>/` directory, and updating `.reg.dat`.
- **No Cloud Recovery**: Because CobaltKey has no remote server, there is no email reset. Recovery depends entirely on knowing your Master Password or having a valid `.ckbak` backup and its backup password.

## 7. Dependency Vulnerability Scanning

CobaltKey uses `pip-audit` (declared in `requirements-dev.txt` and `pyproject.toml`) to audit runtime dependencies (`requirements.txt`), development/build dependencies (`requirements-dev.txt`), and the installed Python environment against known vulnerability advisories.

- **Local scan**: `python build_scripts/audit_dependencies.py`
- **CI workflow**: [`.github/workflows/dependency-audit.yml`](../.github/workflows/dependency-audit.yml) runs on pushes and pull requests to `main`/`master`, on a weekly schedule, and on manual dispatch, publishing structured JSON and Markdown reports as workflow artifacts with minimal (`contents: read`) permissions.

## 8. Security Limitations

- **Local-First Account Scope**: Accounts are stored locally on the device. There is no remote server, multi-device cloud sync, or email password reset.
- **Unsigned Distribution**: Standalone installers for Windows, macOS, and Linux are currently unsigned. Users should verify downloads come from official [GitHub Releases](https://github.com/hackerzcat/Secure-Password-Manager/releases).
- **Compromised OS / Malware**: No desktop application can defend against active keyloggers, screen scrapers, or administrative malware running on the host system.
- **Python Memory Lifetime**: In CPython, immutable `str` and `bytes` objects cannot be deterministically erased from RAM. Mutable `bytearray` key buffers are zeroed via `zero_bytearray` and references are cleared on lock/sign-out, but complete RAM erasure cannot be guaranteed.
- **SSD Wear-Leveling**: `secure_delete_file` performs best-effort zero-overwriting before unlinking deleted vault files, though SSD controllers or copy-on-write filesystems may retain prior encrypted blocks—full SQLCipher encryption remains the primary confidentiality boundary.
- **Build Obfuscation**: Production builds strip docstrings/comments and compile bytecode (`PYTHONOPTIMIZE=2`), which raises the effort for casual inspection but is **not** encryption and is never relied upon to protect secrets.

## 9. Reporting a Vulnerability

If you discover a security vulnerability in CobaltKey:

1. **Do not open a public GitHub issue** with exploit details or unpatched vulnerability information.
2. Report it privately using GitHub Security Advisories on [github.com/hackerzcat/Secure-Password-Manager/security](https://github.com/hackerzcat/Secure-Password-Manager/security) (or contact the repository maintainers directly via GitHub).
3. Include a clear description, affected version/platform, steps to reproduce, and potential impact so the issue can be verified and patched before public disclosure.
