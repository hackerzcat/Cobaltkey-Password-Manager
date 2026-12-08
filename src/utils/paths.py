"""Platform-appropriate local-only storage paths for CobaltKey."""

from __future__ import annotations

import os
import platform
from pathlib import Path

APP_DIR_NAME_WINDOWS = "CobaltKey"
APP_DIR_NAME_MACOS = "CobaltKey"
APP_DIR_NAME_LINUX = "cobaltkey"

LEGACY_V1_DIR_WINDOWS = "PasswordManager"
LEGACY_V1_DIR_MACOS = "PasswordManager"
LEGACY_V1_DIR_LINUX = "password-manager"

ACCOUNTS_REGISTRY_FILENAME = "accounts.json"
VAULTS_SUBDIR_NAME = "vaults"
VAULT_DB_FILENAME = "vault.db"
VAULT_META_FILENAME = "vault.meta.json"
LOG_DIR_NAME = "logs"
LOG_FILENAME = "app.log"
BACKUP_DIR_NAME = "backups"


def get_app_data_dir(custom_dir: str | Path | None = None) -> Path:
    """Return the platform-appropriate local application data directory.

    Windows: %LOCALAPPDATA%\\CobaltKey
    macOS:   ~/Library/Application Support/CobaltKey
    Linux:   $XDG_DATA_HOME/cobaltkey or ~/.local/share/cobaltkey
    """
    if custom_dir is not None:
        return Path(custom_dir).expanduser().resolve()

    env_override = os.environ.get("COBALTKEY_DATA_DIR") or os.environ.get("AEGISVAULT_DATA_DIR")
    if env_override:
        return Path(env_override).expanduser().resolve()

    system = platform.system()
    if system == "Windows":
        base = os.environ.get("LOCALAPPDATA")
        if base:
            return Path(base) / APP_DIR_NAME_WINDOWS
        return Path.home() / "AppData" / "Local" / APP_DIR_NAME_WINDOWS
    if system == "Darwin":
        return Path.home() / "Library" / "Application Support" / APP_DIR_NAME_MACOS

    xdg_data = os.environ.get("XDG_DATA_HOME")
    base_path = Path(xdg_data).expanduser() if xdg_data else Path.home() / ".local" / "share"
    return base_path / APP_DIR_NAME_LINUX


def get_legacy_v1_app_data_dir() -> Path:
    """Return the previous v1 data directory for detecting pre-rebrand vaults."""
    system = platform.system()
    if system == "Windows":
        base = os.environ.get("LOCALAPPDATA")
        if base:
            return Path(base) / LEGACY_V1_DIR_WINDOWS
        return Path.home() / "AppData" / "Local" / LEGACY_V1_DIR_WINDOWS
    if system == "Darwin":
        return Path.home() / "Library" / "Application Support" / LEGACY_V1_DIR_MACOS

    xdg_data = os.environ.get("XDG_DATA_HOME")
    base_path = Path(xdg_data).expanduser() if xdg_data else Path.home() / ".local" / "share"
    return base_path / LEGACY_V1_DIR_LINUX


def get_accounts_registry_path(data_dir: Path) -> Path:
    """Return path to the local account registry JSON file."""
    return data_dir / ACCOUNTS_REGISTRY_FILENAME


def get_account_vault_dir(data_dir: Path, account_id: str) -> Path:
    """Return isolated per-account vault directory."""
    return data_dir / VAULTS_SUBDIR_NAME / account_id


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


def get_legacy_db_path() -> Path:
    """Return the legacy passwords.db path used by the original Tkinter script."""
    system = platform.system()
    if system == "Windows":
        base = os.environ.get("APPDATA")
        base_path = Path(base) if base else Path.home()
    else:
        base_path = Path.home()
    return base_path / ".PasswordManagerApp" / "passwords.db"
