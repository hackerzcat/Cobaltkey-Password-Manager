# Architecture Overview

AegisVault follows a strict separation between core cryptography/persistence, utility services, and the PySide6 desktop interface.

## Module Layout

```text
src/
├── main.py                     # Desktop entry point and local data dir bootstrap
├── core/
│   ├── exceptions.py           # Typed domain exceptions (no silent fallbacks)
│   ├── encryption.py           # Argon2id verifier & independent-salt 256-bit KDF
│   ├── database.py             # SQLCipher 4 connection, PRAGMA checks, schema & CRUD
│   ├── authentication.py       # Vault creation, login, cooldown, lock & rekey
│   ├── password_manager.py     # Account/category validation, dashboard stats & settings
│   ├── password_generator.py   # `secrets`-backed CSPRNG password generator
│   ├── backup.py               # `sqlcipher_export` .pmbak encrypted backup & restore
│   └── migration.py            # Authorized read-only legacy passwords.db importer
├── ui/
│   ├── main_window.py          # Navigation shell, shortcuts & inactivity monitor
│   ├── login.py                # Welcome, Create Master Password & Login screens
│   ├── dashboard.py            # Metrics, strength health & recent activity previews
│   ├── password_list.py        # Search, category filter, masked details & copy actions
│   ├── password_form.py        # Add / Edit account screen with inline generator
│   ├── generator_view.py       # Standalone password generator screen
│   ├── categories_view.py      # Category management screen
│   ├── security_view.py        # Master password rotation, crypto status & audit log
│   ├── backup_view.py          # Encrypted backup creation, verification & restore
│   ├── settings.py             # Auto-lock, clipboard timeout, theme & storage info
│   ├── about_view.py           # Version & cryptographic guarantees
│   ├── migration_dialog.py     # Explicit-consent legacy migration modal
│   ├── widgets.py              # SecretLineEdit, PasswordStrengthMeter, StatCard
│   ├── icons.py                # Programmatic SVG QIcon & shield emblem renderer
│   └── themes.py               # Dark & Light QSS design system
└── utils/
    ├── paths.py                # OS-specific local data directories
    ├── security.py             # Password policy, strength scoring & ACL permissions
    ├── clipboard.py            # Timed auto-clearing clipboard manager
    └── logging_config.py       # Rotating file logger with sensitive-pattern filter
```

## Local Data Directory Layout

- **Windows**: `%LOCALAPPDATA%\PasswordManager\`
- **macOS**: `~/Library/Application Support/PasswordManager/`
- **Linux**: `$XDG_DATA_HOME/password-manager/` (fallback `~/.local/share/password-manager/`)

Inside the data directory:
- `vault.db`: Full AES-256 SQLCipher encrypted vault database.
- `vault.meta.json`: Non-secret Argon2id KDF parameters, `kdf_salt`, and independent `$argon2id$` verifier.
- `logs/app.log`: Rotating operational logs (no secrets or credentials).
- `backups/`: Default destination for `.pmbak` encrypted backups.
