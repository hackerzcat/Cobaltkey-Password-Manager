# Architecture Overview

CobaltKey follows a clear separation between core cryptography/accounts/persistence, local utilities, and the PySide6 desktop interface.

## Module Layout

```text
src/
├── main.py                     # Desktop entry point, v1 dir migration, and GUI launch
├── core/
│   ├── exceptions.py           # Typed domain exceptions (no silent fallbacks)
│   ├── encryption.py           # Argon2id verifier & independent-salt 256-bit KDF
│   ├── accounts.py             # Local-first account registry, auth, brute-force limits & deletion
│   ├── authentication.py       # Per-vault Master Password lifecycle, lock & SQLCipher rekey
│   ├── database.py             # SQLCipher 4 connection, PRAGMA checks, schema & CRUD
│   ├── password_manager.py     # Login/category validation, dashboard stats & preferences
│   ├── password_generator.py   # `secrets`-backed CSPRNG password generator
│   ├── backup.py               # `sqlcipher_export` .ckbak/.pmbak encrypted backup & restore
│   └── migration.py            # Authorized read-only legacy passwords.db importer
├── ui/
│   ├── main_window.py          # Session router, sidebar navigation, shortcuts & auto-lock
│   ├── login.py                # Welcome, Registration, Sign-In, Master Setup, Unlock & Restore
│   ├── account_view.py         # Account settings, password change & Delete Account wizard
│   ├── dashboard.py            # Personalized overview, strength health & empty state
│   ├── password_list.py        # Search, category/sort filters, empty states & detail panel
│   ├── password_form.py        # Add / Edit login screen with inline generator
│   ├── generator_view.py       # Standalone password generator screen
│   ├── categories_view.py      # Category management screen
│   ├── backup_view.py          # Encrypted backup export, verification & restore
│   ├── security_view.py        # Master Password rotation, protection status & activity log
│   ├── settings.py             # Auto-lock, clipboard timeout, theme & storage folder
│   ├── about_view.py           # Version, security model & honest limitations
│   ├── migration_dialog.py     # Explicit-consent legacy migration modal
│   ├── widgets.py              # SecretLineEdit, PasswordStrengthMeter, BannerBox, EmptyStateCard
│   ├── icons.py                # Programmatic SVG QIcon & CobaltKey geometric emblem
│   └── themes.py               # Dark & Light QSS design system
└── utils/
    ├── paths.py                # OS-specific local data directories
    ├── security.py             # Input/password validation, strength scoring, ACLs & secure delete
    ├── clipboard.py            # Timed auto-clearing clipboard manager
    └── logging_config.py       # Rotating file logger with sensitive-pattern filter
```

## Local Data Directory Layout

- **Windows**: `%LOCALAPPDATA%\CobaltKey\`
- **macOS**: `~/Library/Application Support/CobaltKey/`
- **Linux**: `$XDG_DATA_HOME/cobaltkey/` (fallback `~/.local/share/cobaltkey/`)

Inside the data directory:
- `accounts.json`: Local account profiles (`account_id`, `full_name`, `email`, salted `$argon2id$` Account Password verifier, lockout counters).
- `vaults/<account_id>/vault.db`: Full AES-256 SQLCipher encrypted vault database.
- `vaults/<account_id>/vault.meta.json`: Non-secret Argon2id KDF parameters, `kdf_salt`, and independent `$argon2id$` Master Password verifier.
- `logs/app.log`: Rotating operational logs (sanitized, zero secrets).
- `vaults/<account_id>/backups/`: Default destination for `.ckbak` encrypted backups.
