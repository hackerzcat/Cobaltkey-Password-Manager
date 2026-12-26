# Architecture Overview

CobaltKey follows a clear separation between core cryptography/accounts/persistence, local utilities, and the PySide6 desktop interface.

## Project Directory Structure

```text
├── .github/workflows/          # CI tests, dependency audits, and cross-platform builds
├── assets/icons/               # Application icons (.ico, .icns, .png)
├── build_scripts/
│   ├── linux/                  # Debian (.deb) builder, .desktop entry, and PyInstaller spec
│   ├── macos/                  # macOS .app / .dmg builder and PyInstaller spec
│   ├── windows/                # Windows production bundler, Inno Setup (.iss), and PyInstaller spec
│   ├── audit_dependencies.py   # Dependency vulnerability audit (`pip-audit`)
│   ├── prepare_prod_src.py     # Production AST source sanitization and staging
│   └── verify_binary_launch.py # Isolated compiled binary startup verification
├── docs/                       # Architecture, installation, and security documentation
├── releases/                   # Packaged release outputs (windows/, macos/, linux/)
├── src/
│   ├── __init__.py             # App name, tagline, and version (1.0.0)
│   ├── main.py                 # Desktop entry point, storage migration, and GUI launch
│   ├── core/
│   │   ├── exceptions.py       # Typed domain exceptions (no silent fallbacks)
│   │   ├── encryption.py       # Argon2id verifier & independent-salt 256-bit KDF
│   │   ├── accounts.py         # Local-first account registry, auth, rate limits & deletion
│   │   ├── authentication.py   # Per-vault Master Password lifecycle, lock & SQLCipher rekey
│   │   ├── database.py         # SQLCipher 4 connection, PRAGMA checks, schema & CRUD
│   │   ├── password_manager.py # Login/category validation, dashboard stats & preferences
│   │   ├── password_generator.py # `secrets`-backed CSPRNG password generator
│   │   ├── backup.py           # `sqlcipher_export` .ckbak/.pmbak encrypted backup & restore
│   │   └── migration.py        # Authorized read-only legacy passwords.db importer
│   ├── ui/
│   │   ├── main_window.py      # Session router, sidebar navigation, shortcuts & auto-lock
│   │   ├── login.py            # Welcome, Registration, Sign-In, Master Setup, Unlock & Restore
│   │   ├── account_view.py     # Account settings, password change & Delete Account wizard
│   │   ├── dashboard.py        # Personalized overview, strength health & empty state
│   │   ├── password_list.py    # Search, category/sort filters, empty states & detail panel
│   │   ├── password_form.py    # Add / Edit login screen with inline generator
│   │   ├── generator_view.py   # Standalone password generator screen
│   │   ├── categories_view.py  # Category management screen
│   │   ├── backup_view.py      # Encrypted backup export, verification & restore
│   │   ├── security_view.py    # Master Password rotation, protection status & activity log
│   │   ├── settings.py         # Auto-lock, clipboard timeout, theme & storage folder
│   │   ├── about_view.py       # Version, security model & honest limitations
│   │   ├── migration_dialog.py # Explicit-consent legacy passwords.db migration modal
│   │   ├── widgets.py          # SecretLineEdit, PasswordStrengthMeter, BannerBox, EmptyStateCard
│   │   ├── icons.py            # Programmatic SVG QIcon & CobaltKey geometric emblem
│   │   └── themes.py           # Dark & Light QSS design system
│   └── utils/
│       ├── paths.py            # OS-specific concealed local data directories
│       ├── security.py         # Input/password validation, strength scoring, ACLs & secure delete
│       ├── clipboard.py        # Timed auto-clearing clipboard manager
│       └── logging_config.py   # Rotating file logger with sensitive-pattern filter
└── tests/                      # Automated unit, integration, packaging, and E2E smoke tests
```

## Local Data Directory Layout

CobaltKey stores all user data locally inside a concealed `.ckdata` directory (overrideable via `COBALTKEY_DATA_DIR`):

- **Windows**: `%LOCALAPPDATA%\.ckdata\`
- **macOS**: `~/Library/Application Support/.ckdata/`
- **Linux**: `$XDG_DATA_HOME/.ckdata/` (fallback `~/.local/share/.ckdata/`)

Inside `.ckdata`:
- `.reg.dat`: Local account registry (`account_id`, `full_name`, `email`, salted `$argon2id$` Account Password verifier, lockout counters).
- `.stores/<account_id>/.s0.dat`: Full AES-256 SQLCipher encrypted vault database.
- `.stores/<account_id>/.s0.idx`: Non-secret Argon2id KDF parameters, `kdf_salt`, and independent `$argon2id$` Master Password verifier.
- `.stores/<account_id>/.arch/`: Default destination for `.ckbak` encrypted backups.
- `.diag/.sys.dat`: Rotating operational logs (1 MiB max, 3 backups; sanitized, zero secrets).

On startup, `src/main.py` automatically detects and safely migrates pre-concealment v1/v2 data directories (`CobaltKey`, `cobaltkey`, `PasswordManager`, `password-manager`) and legacy filenames (`accounts.json`, `vault.db`, `vault.meta.json`) into the current layout.
