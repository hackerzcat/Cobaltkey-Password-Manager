"""Platform-appropriate, concealed local-only storage paths for CobaltKey."""

from __future__ import annotations

import os
import platform
from pathlib import Path

APP_DIR_NAME_WINDOWS = ".ckdata"
APP_DIR_NAME_MACOS = ".ckdata"
APP_DIR_NAME_LINUX = ".ckdata"

LEGACY_V2_DIR_WINDOWS = "CobaltKey"
LEGACY_V2_DIR_MACOS = "CobaltKey"
LEGACY_V2_DIR_LINUX = "cobaltkey"

LEGACY_V1_DIR_WINDOWS = "PasswordManager"
LEGACY_V1_DIR_MACOS = "PasswordManager"
LEGACY_V1_DIR_LINUX = "password-manager"

# Opaque internal filenames (concealment layer; real security comes from Argon2id + SQLCipher)
ACCOUNTS_REGISTRY_FILENAME = ".reg.dat"
VAULTS_SUBDIR_NAME = ".stores"
VAULT_DB_FILENAME = ".s0.dat"
VAULT_META_FILENAME = ".s0.idx"
LOG_DIR_NAME = ".diag"
LOG_FILENAME = ".sys.dat"
BACKUP_DIR_NAME = ".arch"

# Legacy filenames preserved for safe automatic migration
LEGACY_ACCOUNTS_REGISTRY_FILENAME = "accounts.json"
LEGACY_VAULTS_SUBDIR_NAME = "vaults"
LEGACY_VAULT_DB_FILENAME = "vault.db"
LEGACY_VAULT_META_FILENAME = "vault.meta.json"
LEGACY_LOG_DIR_NAME = "logs"
LEGACY_BACKUP_DIR_NAME = "backups"


def _resolve_platform_dir(win_name: str, mac_name: str, linux_name: str) -> Path:
    system = platform.system()
    if system == "Windows":
        base = os.environ.get("LOCALAPPDATA")
        if base:
            return Path(base) / win_name
        return Path.home() / "AppData" / "Local" / win_name
    if system == "Darwin":
        return Path.home() / "Library" / "Application Support" / mac_name

    xdg_data = os.environ.get("XDG_DATA_HOME")
    base_path = Path(xdg_data).expanduser() if xdg_data else Path.home() / ".local" / "share"
    return base_path / linux_name


def get_app_data_dir(custom_dir: str | Path | None = None) -> Path:
    """Return the platform-appropriate concealed local application data directory.

    Windows: %LOCALAPPDATA%\\.ckdata
    macOS:   ~/Library/Application Support/.ckdata
    Linux:   $XDG_DATA_HOME/.ckdata or ~/.local/share/.ckdata
    """
    if custom_dir is not None:
        return Path(custom_dir).expanduser().resolve()

    env_override = os.environ.get("COBALTKEY_DATA_DIR") or os.environ.get("AEGISVAULT_DATA_DIR")
    if env_override:
        return Path(env_override).expanduser().resolve()

    return _resolve_platform_dir(
        APP_DIR_NAME_WINDOWS, APP_DIR_NAME_MACOS, APP_DIR_NAME_LINUX
    )


def get_legacy_v2_app_data_dir() -> Path:
    """Return the previous v2 data directory for detecting pre-concealment CobaltKey data."""
    return _resolve_platform_dir(
        LEGACY_V2_DIR_WINDOWS, LEGACY_V2_DIR_MACOS, LEGACY_V2_DIR_LINUX
    )


def get_legacy_v1_app_data_dir() -> Path:
    """Return the previous v1 data directory for detecting pre-rebrand vaults."""
    return _resolve_platform_dir(
        LEGACY_V1_DIR_WINDOWS, LEGACY_V1_DIR_MACOS, LEGACY_V1_DIR_LINUX
    )


def get_accounts_registry_path(data_dir: Path) -> Path:
    """Return path to the local account registry file."""
    return data_dir / ACCOUNTS_REGISTRY_FILENAME


def get_account_vault_dir(data_dir: Path, account_id: str) -> Path:
    """Return isolated per-account vault directory, rejecting path traversal."""
    clean_id = account_id.strip()
    if (
        not clean_id
        or clean_id in (".", "..")
        or "/" in clean_id
        or "\\" in clean_id
        or ".." in clean_id
    ):
        raise ValueError("Invalid account identifier for vault directory.")
    base = (data_dir / VAULTS_SUBDIR_NAME).resolve()
    target = (base / clean_id).resolve()
    if target.parent != base:
        raise ValueError("Account vault path escapes vault storage root.")
    return data_dir / VAULTS_SUBDIR_NAME / clean_id


def get_vault_db_path(data_dir: Path) -> Path:
    """Return path to the encrypted SQLCipher vault database."""
    return data_dir / VAULT_DB_FILENAME


def get_vault_meta_path(data_dir: Path) -> Path:
    """Return path to the vault metadata file (salts/verifier/version, no secrets)."""
    return data_dir / VAULT_META_FILENAME


def get_log_dir(data_dir: Path) -> Path:
    """Return path to the local application log directory."""
    return data_dir / LOG_DIR_NAME


def get_log_file_path(data_dir: Path) -> Path:
    """Return path to the rotating log file."""
    return get_log_dir(data_dir) / LOG_FILENAME


def get_default_backup_dir(data_dir: Path) -> Path:
    """Return the default directory for encrypted vault backups."""
    return data_dir / BACKUP_DIR_NAME


def get_user_backup_dialog_dir() -> Path:
    """Return a generic, user-friendly directory for backup save/restore dialogs.

    Prefers Downloads, then Documents, then the user's home directory.
    Uses Qt's QStandardPaths when available for native Windows/macOS/Linux resolution.
    """
    candidates: list[Path] = []
    try:
        from PySide6.QtCore import QStandardPaths

        for loc in (
            QStandardPaths.StandardLocation.DownloadLocation,
            QStandardPaths.StandardLocation.DocumentsLocation,
            QStandardPaths.StandardLocation.HomeLocation,
        ):
            raw = QStandardPaths.writableLocation(loc)
            if raw:
                candidates.append(Path(raw))
    except ImportError:
        pass

    home = Path.home()
    candidates.extend([home / "Downloads", home / "Documents", home])

    for candidate in candidates:
        try:
            if candidate.exists() and candidate.is_dir():
                return candidate
        except OSError:
            continue
    return home


def get_legacy_db_path() -> Path:
    """Return the legacy passwords.db path used by the original Tkinter script."""
    system = platform.system()
    if system == "Windows":
        base = os.environ.get("APPDATA")
        base_path = Path(base) if base else Path.home()
    else:
        base_path = Path.home()
    return base_path / ".PasswordManagerApp" / "passwords.db"
