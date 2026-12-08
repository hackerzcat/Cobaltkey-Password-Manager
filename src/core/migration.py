"""Secure legacy `passwords.db` detection and authorized migration utility.

Migration guarantees:
1. Detects legacy SQLite database (`passwords` and `master` tables).
2. Never runs without explicit user authorization.
3. Reads legacy database in read-only mode.
4. Verifies legacy master password using PBKDF2-HMAC-SHA256 + Fernet.
5. Transfers decrypted credentials directly into the encrypted SQLCipher vault
   without creating plaintext intermediate files.
6. Preserves the original legacy database untouched.
7. Validates migrated + skipped counts against total legacy records.
"""

from __future__ import annotations

import base64
import logging
import shutil
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from src.core.exceptions import AuthenticationError, MigrationError
from src.core.password_manager import PasswordManagerService
from src.utils.paths import get_legacy_db_path
from src.utils.security import ensure_secure_directory, restrict_path_permissions

logger = logging.getLogger("aegisvault.migration")


@dataclass(frozen=True)
class LegacyDatabaseInfo:
    """Summary of a detected legacy `passwords.db` file."""

    path: Path
    record_count: int
    has_master: bool


@dataclass
class MigrationReport:
    """Detailed outcome of a legacy database migration."""

    source_path: Path
    safety_backup_path: Path | None
    total_found: int
    migrated_count: int
    skipped_count: int
    failed_count: int
    errors: list[str] = field(default_factory=list)

    @property
    def success(self) -> bool:
        return self.failed_count == 0 and (self.migrated_count + self.skipped_count) == self.total_found


def _derive_legacy_fernet_key(master_password: str, salt: bytes) -> bytes:
    """Reproduce the legacy application's PBKDF2-HMAC-SHA256 key derivation."""
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=390000,
    )
    return base64.urlsafe_b64encode(kdf.derive(master_password.encode("utf-8")))


def detect_legacy_database(legacy_path: Path | None = None) -> LegacyDatabaseInfo | None:
    """Detect whether a valid legacy `passwords.db` exists without reading secrets."""
    candidate = Path(legacy_path) if legacy_path is not None else get_legacy_db_path()
    if not candidate.exists() or not candidate.is_file():
        return None

    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(f"file:{candidate}?mode=ro", uri=True)
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        if "passwords" not in tables or "master" not in tables:
            return None

        count_row = conn.execute("SELECT COUNT(*) FROM passwords").fetchone()
        master_row = conn.execute("SELECT COUNT(*) FROM master WHERE id = 1").fetchone()
        return LegacyDatabaseInfo(
            path=candidate,
            record_count=int(count_row[0]) if count_row else 0,
            has_master=bool(master_row and int(master_row[0]) > 0),
        )
    except sqlite3.Error:
        return None
    finally:
        if conn is not None:
            conn.close()


def migrate_legacy_database(
    *,
    legacy_db_path: Path,
    legacy_master_password: str,
    service: PasswordManagerService,
    authorized: bool,
    safety_backup_dir: Path | None = None,
) -> MigrationReport:
    """Migrate credentials from a legacy `passwords.db` into the active SQLCipher vault."""
    if not authorized:
        raise MigrationError("Explicit user authorization is required before migration.")

    src = Path(legacy_db_path)
    if not src.exists():
        raise MigrationError("Legacy database file does not exist.")
    if not legacy_master_password:
        raise AuthenticationError("Legacy master password is required.")

    safety_copy: Path | None = None
    if safety_backup_dir is not None:
        ensure_secure_directory(safety_backup_dir)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        safety_copy = safety_backup_dir / f"legacy_passwords_backup_{stamp}.db"
        shutil.copy2(src, safety_copy)
        restrict_path_permissions(safety_copy, is_dir=False)

    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
        master_row = conn.execute("SELECT password, salt FROM master WHERE id = 1").fetchone()
        if not master_row:
            raise MigrationError("Legacy database does not contain a master password record.")

        encrypted_master, salt = master_row[0], master_row[1]
        if isinstance(encrypted_master, memoryview):
            encrypted_master = encrypted_master.tobytes()
        if isinstance(salt, memoryview):
            salt = salt.tobytes()

        try:
            legacy_key = _derive_legacy_fernet_key(legacy_master_password, salt)
            fernet = Fernet(legacy_key)
            decrypted_master = fernet.decrypt(encrypted_master).decode("utf-8")
        except (InvalidToken, UnicodeDecodeError, ValueError) as exc:
            raise AuthenticationError("Incorrect legacy master password.") from exc

        if decrypted_master != legacy_master_password:
            raise AuthenticationError("Incorrect legacy master password.")

        rows = conn.execute("SELECT username, website, password FROM passwords").fetchall()
    except (AuthenticationError, MigrationError):
        raise
    except sqlite3.Error as exc:
        raise MigrationError(f"Failed to read legacy database: {exc}") from exc
    finally:
        if conn is not None:
            conn.close()

    # Ensure target category exists
    categories = {c.name.lower(): c.id for c in service.list_categories()}
    migrated_cat_id = categories.get("general")
    if "migrated" in categories:
        migrated_cat_id = categories["migrated"]
    else:
        try:
            migrated_cat = service.create_category("Migrated", color="#6366F1", icon="archive")
            migrated_cat_id = migrated_cat.id
        except Exception:
            pass

    existing_keys = {
        (acc.username.lower(), acc.website_name.lower(), acc.password)
        for acc in service.list_accounts()
    }

    migrated = 0
    skipped = 0
    failed = 0
    errors: list[str] = []

    for idx, (username, website, enc_pwd) in enumerate(rows, start=1):
        try:
            blob = enc_pwd.tobytes() if isinstance(enc_pwd, memoryview) else enc_pwd
            plaintext_pwd = fernet.decrypt(blob).decode("utf-8")
            uname = str(username)
            site = str(website)
            if (uname.lower(), site.lower(), plaintext_pwd) in existing_keys:
                skipped += 1
                continue

            website_url = site if site.startswith(("http://", "https://")) else ""
            service.add_account(
                title=site or f"Migrated Account #{idx}",
                website_name=site,
                website_url=website_url,
                username=uname,
                password=plaintext_pwd,
                notes="Migrated from legacy PasswordManagerApp database.",
                category_id=migrated_cat_id,
            )
            existing_keys.add((uname.lower(), site.lower(), plaintext_pwd))
            migrated += 1
        except Exception as exc:
            failed += 1
            errors.append(f"Row {idx} failed decryption or import: {type(exc).__name__}")

    logger.info(
        "Legacy migration complete: total=%d migrated=%d skipped=%d failed=%d",
        len(rows),
        migrated,
        skipped,
        failed,
    )
    return MigrationReport(
        source_path=src,
        safety_backup_path=safety_copy,
        total_found=len(rows),
        migrated_count=migrated,
        skipped_count=skipped,
        failed_count=failed,
        errors=errors,
    )
