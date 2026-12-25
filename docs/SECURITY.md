# Security Architecture & Threat Model

CobaltKey is designed around a local-only, zero-cloud architecture using standard cryptographic libraries (`argon2-cffi` and `sqlcipher3`).

## 1. Credential Separation

CobaltKey enforces a strict separation between two user credentials:

1. **Account Password**:
   - Created during registration (`Full Name`, `Email Address`, `Account Password`).
   - Used solely for local account sign-in, account profile/deletion authorization, and encrypting/restoring `.ckbak` backups.
   - Stored as a salted Argon2id PHC hash (`$argon2id$`) inside `accounts.json`—never in plaintext and never used as the vault database encryption key.
2. **Master Password**:
   - Created after registration to protect the user's password vault.
   - Verified via an independent salted Argon2id verifier (`vault.meta.json`) and used with a separate 128-bit `kdf_salt` to derive the 256-bit SQLCipher AES-256 key (`bytearray`, zeroed immediately after opening).
   - CobaltKey verifies via Argon2id comparison that the Master Password and Account Password (as well as Backup Passwords) are strictly distinct.

## 2. Cryptographic Primitives

| Component | Algorithm / Mechanism | Configuration |
| :--- | :--- | :--- |
| Account & Master Password Hashing | Argon2id (`argon2.PasswordHasher`, `Type.ID`) | `t=3`, `m=65536` KiB (64 MiB), `p=4`, 128-bit random salt |
| Vault & Backup Key Derivation | Argon2id (`argon2.low_level.hash_secret_raw`, `Type.ID`) | `t=3`, `m=65536` KiB, `p=4`, 256-bit output (`hash_len=32`), independent 128-bit salt |
| Full Vault Encryption | SQLCipher 4 (`sqlcipher3-wheels`) | AES-256-CBC with per-page HMAC-SHA512 (`cipher_use_hmac = 1`, `cipher_page_size = 4096`) |
| Password Generator | Python `secrets` CSPRNG | OS cryptographic entropy (`BCryptGenRandom` / `getrandom` / `/dev/urandom`) |

## 3. Database & Brute-Force Controls

- **Strict SQLCipher Enforcement**: At connection open, `VaultDatabase._verify_sqlcipher_active()` checks `PRAGMA cipher_version` and `PRAGMA cipher_use_hmac`. Plain SQLite drivers are refused (`CryptoDriverError`).
- **Full-File Encryption**: Account titles, usernames, URLs, passwords, notes, categories, timestamps, settings, and schema are encrypted inside `vault.db`.
- **Integrity & Tamper Detection**: Every open validates `PRAGMA cipher_integrity_check` and `SELECT count(*) FROM sqlite_master`.
- **Persistent Rate Limiting**: Both `AccountManager` and `VaultAuthManager` track failed attempts and persist exponential cooldowns across restarts after 5 consecutive failures.
- **Secure Deletion & Parameterized SQL**: Enables `PRAGMA secure_delete = ON`, `PRAGMA temp_store = MEMORY`, and `?` parameterized SQL everywhere.

## 4. Encrypted Backups (`.ckbak`) & Account Deletion

- **Account-Protected Backups (`.ckbak`)**: Exported via SQLCipher's native `sqlcipher_export` using a freshly generated random backup KDF salt and a key derived from the **Account Password** (or a separate custom backup password—never plaintext, and never the Master Password).
- **Mandatory Integrity Verification**: Before reporting export success (or allowing account deletion when backup export is chosen), CobaltKey verifies the exported SQLCipher database (`ensure_schema_valid`, `verify_integrity`), archive ZIP layout, SHA-256 checksum, and Argon2id verifier.
- **Verified Restore**: Restores verify archive integrity and decrypt with the Backup/Account Password, then rekey the restored `vault.db` to a separate Master Password before installing it. Legacy v1 `.pmbak` archives remain supported for backward compatibility.
- **Account Deletion**: Requires Account Password verification, optional verified backup export, and typing `DELETE` before locking the vault, securely removing the account's isolated vault directory, and updating `accounts.json`.

## 5. Dependency Vulnerability Scanning

CobaltKey uses `pip-audit` (declared in `requirements-dev.txt` and `pyproject.toml`) to audit runtime dependencies (`requirements.txt`), development/build dependencies (`requirements-dev.txt`), and the installed Python environment against known vulnerability advisories.

- **Local scan**: `python build_scripts/audit_dependencies.py`
- **CI workflow**: `.github/workflows/dependency-audit.yml` runs on pushes and pull requests to `main`/`master`, on a weekly schedule, and on manual dispatch, publishing structured JSON and Markdown reports as workflow artifacts with minimal (`contents: read`) permissions.

## 6. Honest Limitations

- **Local-First Account Scope**: Accounts are stored locally on the device (`accounts.json`). There is no remote server, multi-device cloud sync, or email password reset.
- **Compromised OS / Malware**: No desktop application can defend against active keyloggers, screen scrapers, or administrative malware running on the host system.
- **Python Memory Lifetime**: In CPython, immutable `str` and `bytes` objects cannot be deterministically erased from RAM. Mutable `bytearray` key buffers are zeroed via `zero_bytearray` and references are cleared on lock/sign-out, but complete RAM erasure cannot be guaranteed.
- **SSD Wear-Leveling**: `secure_delete_file` performs best-effort zero-overwriting before unlinking deleted vault files, though SSD controllers or copy-on-write filesystems may retain prior encrypted blocks—full SQLCipher encryption remains the primary confidentiality boundary.
