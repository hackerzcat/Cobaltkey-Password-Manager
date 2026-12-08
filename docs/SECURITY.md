# Security Architecture & Threat Model

AegisVault Password Manager is designed around a local-only, zero-knowledge offline architecture using standard, peer-reviewed cryptographic libraries (`argon2-cffi` and `sqlcipher3`).

## 1. Cryptographic Primitives

| Component | Algorithm / Mechanism | Configuration |
| :--- | :--- | :--- |
| Master Password Verification | Argon2id (`argon2.PasswordHasher`, `Type.ID`) | `t=3`, `m=65536` KiB (64 MiB), `p=4`, 128-bit random salt |
| Database Key Derivation | Argon2id (`argon2.low_level.hash_secret_raw`, `Type.ID`) | `t=3`, `m=65536` KiB, `p=4`, 256-bit output (`hash_len=32`), independent 128-bit random salt |
| Full Database Encryption | SQLCipher 4 (`sqlcipher3-wheels` 4.12.0) | AES-256-CBC with per-page HMAC-SHA512 (`cipher_use_hmac = 1`, `cipher_page_size = 4096`) |
| Password Generator | Python `secrets` CSPRNG (`secrets.choice`, `secrets.SystemRandom`) | OS cryptographic entropy (`BCryptGenRandom` / `getrandom` / `/dev/urandom`) |

### Independent Salts

Master password verification and database key derivation **never** share a salt:
- `vault.meta.json` stores `kdf_salt` (for deriving the 256-bit SQLCipher key) and a PHC `$argon2id$` `verifier` string containing its own independently generated 16-byte random salt.
- Neither the master password nor the derived 256-bit key is ever written to disk.

## 2. Database Security Controls

- **Strict SQLCipher Enforcement**: At connection open, `VaultDatabase._verify_sqlcipher_active()` runs `PRAGMA cipher_version` and `PRAGMA cipher_use_hmac`. If an ordinary SQLite driver is detected or HMAC is disabled, `CryptoDriverError` is raised and the connection closes immediately without falling back to plaintext SQLite.
- **Full-File Encryption**: Account titles, usernames, URLs, passwords, notes, categories, timestamps, settings, and the SQLite schema itself are encrypted inside `vault.db`.
- **Integrity & Tamper Detection**: Every open validates `PRAGMA cipher_integrity_check` (SQLCipher HMAC-SHA512 page authentication) and `SELECT count(*) FROM sqlite_master`.
- **Secure Deletion & Memory Temp Store**: Enables `PRAGMA secure_delete = ON` and `PRAGMA temp_store = MEMORY`.
- **Parameterized Queries**: All SQL queries use `?` parameter placeholders to prevent SQL injection.
- **Safe Key Rotation**: Changing the master password creates a pre-rekey snapshot, executes `PRAGMA rekey` with a newly derived 256-bit key and fresh independent salts, atomically replaces `vault.meta.json`, and rolls back if any step fails.

## 3. Session, Clipboard & Logging Protections

- **Auto-Lock**: Vault locks automatically after 5 minutes (300s, user-configurable) of inactivity, closing the SQLCipher connection and clearing session state.
- **Clipboard Auto-Clear**: Copied passwords are automatically cleared after a configurable timeout (default 20s) using a SHA-256 digest check so newer unrelated clipboard contents are not overwritten.
- **Log Redaction**: Rotating logs (`logs/app.log`) never record passwords, usernames, URLs, notes, or keys, and apply `SensitiveDataFilter` as defense-in-depth.
- **Restrictive File Permissions**: Owner-only permissions are applied (`0700`/`0600` on POSIX; user-restricted ACLs via `icacls` on Windows).

## 4. Encrypted Backups & Legacy Migration

- **Encrypted Backups (`.pmbak`)**: Generated via SQLCipher's native `sqlcipher_export` using a freshly generated random backup KDF salt. Plaintext exports are not offered. Restores verify archive structure, SHA-256 checksum, Argon2id verifier, and `PRAGMA cipher_integrity_check` before touching the target vault directory, and refuse to overwrite an existing vault without explicit confirmation.
- **Legacy Migration**: Reads legacy `passwords.db` in read-only mode only after explicit user authorization, creates a safety copy, transfers decrypted records directly into SQLCipher without plaintext temp files, and leaves the original file untouched.

## 5. Security Assumptions & Honest Limitations

- **Compromised OS / Malware**: No desktop password manager can defend against active keyloggers, screen scrapers, memory dumpers with user privileges, or a compromised operating system.
- **Python Memory Lifetime**: In CPython, immutable `str` and `bytes` objects cannot be deterministically zeroed in RAM. Mutable `bytearray` key buffers are zeroed immediately after use (`zero_bytearray`), and sensitive references are dropped on lock to minimize exposure windows, but complete memory erasure cannot be guaranteed.
- **No Master Password Recovery**: There is no cloud escrow or recovery backdoor. Forgetting your master password permanently locks access to the vault and its encrypted backups.
- **Hidden Directories**: Storage paths are isolated per OS, not relied upon for security—cryptographic encryption is the security boundary.
