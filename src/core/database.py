"""SQLCipher encrypted database layer.

Security guarantees:
- Strictly uses `sqlcipher3` and refuses to run if ordinary SQLite is detected.
- Verifies `PRAGMA cipher_version` and `PRAGMA cipher_use_hmac` on every connection.
- Uses SQLCipher 4 AES-256 encryption with HMAC-SHA512 authenticated pages.
- Enables `PRAGMA secure_delete = ON` and `PRAGMA temp_store = MEMORY`.
- Uses parameterized SQL queries everywhere.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

try:
    import sqlcipher3.dbapi2 as sqlcipher
except ImportError as exc:  # pragma: no cover - fatal safety guard
    sqlcipher = None  # type: ignore[assignment]
    _IMPORT_ERROR: Exception | None = exc
else:
    _IMPORT_ERROR = None

from src.core.encryption import format_sqlcipher_hex_key
from src.core.exceptions import (
    AuthenticationError,
    CryptoDriverError,
    DuplicateRecordError,
    RecordNotFoundError,
    VaultCorruptedError,
    VaultError,
)
from src.utils.security import restrict_path_permissions, zero_bytearray

logger = logging.getLogger("cobaltkey.database")

SCHEMA_VERSION = 1

DEFAULT_CATEGORIES: tuple[tuple[str, str, str], ...] = (
    ("General", "#64748B", "folder"),
    ("Email", "#3B82F6", "mail"),
    ("Social", "#8B5CF6", "users"),
    ("Banking & Finance", "#10B981", "credit-card"),
    ("Work", "#F59E0B", "briefcase"),
    ("Shopping", "#EC4899", "shopping-bag"),
    ("Developer", "#06B6D4", "code"),
    ("Entertainment", "#EF4444", "film"),
)


def utc_now_iso() -> str:
    """Return current UTC ISO-8601 timestamp."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass(frozen=True)
class CategoryRecord:
    """Represents a vault category."""

    id: int
    name: str
    color: str
    icon: str
    created_at: str


@dataclass(frozen=True)
class AccountRecord:
    """Represents a stored credential entry."""

    id: int
    title: str
    website_name: str
    website_url: str
    username: str
    password: str
    notes: str
    category_id: int | None
    category_name: str
    is_favorite: bool
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class AccountSummary:
    """Account representation without the plaintext password for list previews."""

    id: int
    title: str
    website_name: str
    website_url: str
    username: str
    category_id: int | None
    category_name: str
    is_favorite: bool
    created_at: str
    updated_at: str


class VaultDatabase:
    """Manages an encrypted SQLCipher connection and vault schema."""

    def __init__(self, db_path: Path) -> None:
        if sqlcipher is None:
            raise CryptoDriverError(
                f"SQLCipher driver (sqlcipher3) is unavailable: {_IMPORT_ERROR}"
            )
        self.db_path = db_path
        self._conn: Any = None
        self.cipher_version: str = ""

    @property
    def is_open(self) -> bool:
        return self._conn is not None

    def open(self, raw_key: bytearray | bytes, create_if_missing: bool = False) -> None:
        """Open and authenticate the SQLCipher database."""
        if self._conn is not None:
            return
        if not create_if_missing and not self.db_path.exists():
            raise VaultCorruptedError("Encrypted vault database file is missing.")

        key_copy = bytearray(raw_key)
        conn = None
        try:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlcipher.connect(str(self.db_path), check_same_thread=False)
            conn.row_factory = sqlcipher.Row

            hex_literal = format_sqlcipher_hex_key(key_copy)
            conn.execute(f'PRAGMA key = "{hex_literal}"')
            self._verify_sqlcipher_active(conn)

            # Enforce SQLCipher 4 authenticated AES-256 settings and secure behavior
            try:
                conn.execute("PRAGMA cipher_compatibility = 4")
                conn.execute("PRAGMA cipher_hmac_algorithm = HMAC_SHA512")
                conn.execute("PRAGMA cipher_kdf_algorithm = PBKDF2_HMAC_SHA512")
                conn.execute("PRAGMA secure_delete = ON")
                conn.execute("PRAGMA temp_store = MEMORY")
                conn.execute("PRAGMA foreign_keys = ON")

                # Force page decryption check right now
                conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
                conn.execute("PRAGMA journal_mode = DELETE")
            except Exception as exc:
                msg = str(exc).lower()
                if "file is not a database" in msg or "hmac" in msg or "malformed" in msg:
                    raise AuthenticationError(
                        "We couldn't unlock your vault. The Master Password may be incorrect, or the vault file may have been damaged."
                    ) from exc
                raise VaultCorruptedError(f"Failed to read vault database: {exc}") from exc

            # Verify page-level HMAC integrity if database already has tables
            integrity_rows = conn.execute("PRAGMA cipher_integrity_check").fetchall()
            if integrity_rows:
                details = "; ".join(str(row[0]) for row in integrity_rows)
                raise VaultCorruptedError(f"Database integrity check failed: {details}")

            self._conn = conn
            if create_if_missing:
                self._initialize_schema()

            if self.db_path.exists():
                restrict_path_permissions(self.db_path, is_dir=False)
        except Exception:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
            self._conn = None
            raise
        finally:
            zero_bytearray(key_copy)

    def _verify_sqlcipher_active(self, conn: Any) -> None:
        """Ensure SQLCipher is genuinely active and fail safely on plain SQLite."""
        try:
            version_row = conn.execute("PRAGMA cipher_version").fetchone()
        except Exception as exc:
            raise CryptoDriverError("Database driver does not support SQLCipher.") from exc

        if not version_row or not version_row[0]:
            raise CryptoDriverError(
                "Plain SQLite driver detected instead of SQLCipher; refusing to open."
            )
        self.cipher_version = str(version_row[0])

        hmac_row = conn.execute("PRAGMA cipher_use_hmac").fetchone()
        if not hmac_row or str(hmac_row[0]) not in ("1", "ON", "true"):
            raise CryptoDriverError("SQLCipher HMAC page authentication is disabled.")

    def _initialize_schema(self) -> None:
        """Create schema tables and default categories idempotently."""
        with self.transaction() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS vault_metadata (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS categories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    color TEXT NOT NULL DEFAULT '#3B82F6',
                    icon TEXT NOT NULL DEFAULT 'folder',
                    created_at TEXT NOT NULL
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS accounts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    website_name TEXT NOT NULL DEFAULT '',
                    website_url TEXT NOT NULL DEFAULT '',
                    username TEXT NOT NULL,
                    password TEXT NOT NULL,
                    notes TEXT NOT NULL DEFAULT '',
                    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
                    is_favorite INTEGER NOT NULL DEFAULT 0 CHECK (is_favorite IN (0, 1)),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_accounts_title ON accounts(title)"
            )
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_accounts_website ON accounts(website_name)"
            )
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_accounts_category ON accounts(category_id)"
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )

            now = utc_now_iso()
            cur.execute(
                "INSERT OR IGNORE INTO vault_metadata (key, value) VALUES (?, ?)",
                ("schema_version", str(SCHEMA_VERSION)),
            )
            cur.execute(
                "INSERT OR IGNORE INTO vault_metadata (key, value) VALUES (?, ?)",
                ("created_at", now),
            )
            cur.execute(
                "INSERT OR IGNORE INTO vault_metadata (key, value) VALUES (?, ?)",
                ("auto_lock_seconds", "300"),
            )
            cur.execute(
                "INSERT OR IGNORE INTO vault_metadata (key, value) VALUES (?, ?)",
                ("clipboard_clear_seconds", "20"),
            )
            cur.execute(
                "INSERT OR IGNORE INTO vault_metadata (key, value) VALUES (?, ?)",
                ("theme", "dark"),
            )

            for name, color, icon in DEFAULT_CATEGORIES:
                cur.execute(
                    """
                    INSERT OR IGNORE INTO categories (name, color, icon, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (name, color, icon, now),
                )

    def ensure_schema_valid(self) -> None:
        """Verify expected vault tables exist (detects non-vault or corrupted files)."""
        conn = self._require_conn()
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
        table_names = {row["name"] for row in rows}
        required = {"vault_metadata", "categories", "accounts"}
        if not required.issubset(table_names):
            raise VaultCorruptedError("Database is missing required vault tables.")

    def verify_integrity(self) -> None:
        """Run SQLCipher HMAC and SQLite structural integrity checks."""
        conn = self._require_conn()
        cipher_issues = conn.execute("PRAGMA cipher_integrity_check").fetchall()
        if cipher_issues:
            raise VaultCorruptedError(
                "; ".join(str(r[0]) for r in cipher_issues)
            )
        sqlite_check = conn.execute("PRAGMA integrity_check").fetchone()
        if not sqlite_check or str(sqlite_check[0]).lower() != "ok":
            raise VaultCorruptedError(f"SQLite integrity check failed: {sqlite_check}")

    def close(self) -> None:
        """Close the database connection safely."""
        if self._conn is not None:
            try:
                self._conn.close()
            finally:
                self._conn = None

    def _require_conn(self) -> Any:
        if self._conn is None:
            raise VaultError("Vault database is closed.")
        return self._conn

    @contextmanager
    def transaction(self) -> Iterator[Any]:
        """Provide an explicit ACID transaction with automatic rollback on failure."""
        conn = self._require_conn()
        cursor = conn.cursor()
        try:
            cursor.execute("BEGIN")
            yield cursor
            conn.commit()
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            raise
        finally:
            cursor.close()

    def rekey(self, new_raw_key: bytearray | bytes) -> None:
        """Re-encrypt the entire SQLCipher database with a new 256-bit key."""
        conn = self._require_conn()
        key_copy = bytearray(new_raw_key)
        try:
            hex_literal = format_sqlcipher_hex_key(key_copy)
            conn.execute(f'PRAGMA rekey = "{hex_literal}"')
            conn.commit()
            self.verify_integrity()
        finally:
            zero_bytearray(key_copy)

    def export_encrypted_copy(self, destination_db: Path, backup_raw_key: bytearray | bytes) -> None:
        """Export an encrypted snapshot via SQLCipher's native `sqlcipher_export`."""
        conn = self._require_conn()
        key_copy = bytearray(backup_raw_key)
        attached = False
        try:
            hex_literal = format_sqlcipher_hex_key(key_copy)
            conn.execute(
                f'ATTACH DATABASE ? AS backup KEY "{hex_literal}"',
                (str(destination_db),),
            )
            attached = True
            conn.execute("SELECT sqlcipher_export('backup')")
            conn.commit()
        finally:
            if attached:
                try:
                    conn.execute("DETACH DATABASE backup")
                except Exception:
                    pass
            zero_bytearray(key_copy)

    # ---- Metadata & settings ----

    def get_setting(self, key: str, default: str | None = None) -> str | None:
        conn = self._require_conn()
        row = conn.execute(
            "SELECT value FROM vault_metadata WHERE key = ?", (key,)
        ).fetchone()
        return str(row["value"]) if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self.transaction() as cur:
            cur.execute(
                """
                INSERT INTO vault_metadata (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )

    # ---- Categories ----

    def list_categories(self) -> list[CategoryRecord]:
        conn = self._require_conn()
        rows = conn.execute(
            "SELECT id, name, color, icon, created_at FROM categories ORDER BY name COLLATE NOCASE"
        ).fetchall()
        return [
            CategoryRecord(
                id=int(r["id"]),
                name=str(r["name"]),
                color=str(r["color"]),
                icon=str(r["icon"]),
                created_at=str(r["created_at"]),
            )
            for r in rows
        ]

    def create_category(self, name: str, color: str = "#3B82F6", icon: str = "folder") -> CategoryRecord:
        clean_name = name.strip()
        if not clean_name:
            raise VaultError("Category name cannot be empty.")
        now = utc_now_iso()
        try:
            with self.transaction() as cur:
                cur.execute(
                    "INSERT INTO categories (name, color, icon, created_at) VALUES (?, ?, ?, ?)",
                    (clean_name, color, icon, now),
                )
                cat_id = int(cur.lastrowid)
        except sqlcipher.IntegrityError as exc:
            raise DuplicateRecordError(f"Category '{clean_name}' already exists.") from exc
        return CategoryRecord(id=cat_id, name=clean_name, color=color, icon=icon, created_at=now)

    def rename_category(self, category_id: int, new_name: str, color: str | None = None) -> CategoryRecord:
        clean_name = new_name.strip()
        if not clean_name:
            raise VaultError("Category name cannot be empty.")
        try:
            with self.transaction() as cur:
                if color is not None:
                    cur.execute(
                        "UPDATE categories SET name = ?, color = ? WHERE id = ?",
                        (clean_name, color, category_id),
                    )
                else:
                    cur.execute(
                        "UPDATE categories SET name = ? WHERE id = ?",
                        (clean_name, category_id),
                    )
                if cur.rowcount == 0:
                    raise RecordNotFoundError(f"Category {category_id} not found.")
        except sqlcipher.IntegrityError as exc:
            raise DuplicateRecordError(f"Category '{clean_name}' already exists.") from exc
        conn = self._require_conn()
        row = conn.execute(
            "SELECT id, name, color, icon, created_at FROM categories WHERE id = ?",
            (category_id,),
        ).fetchone()
        return CategoryRecord(
            id=int(row["id"]),
            name=str(row["name"]),
            color=str(row["color"]),
            icon=str(row["icon"]),
            created_at=str(row["created_at"]),
        )

    def delete_category(self, category_id: int) -> None:
        with self.transaction() as cur:
            cur.execute("DELETE FROM categories WHERE id = ?", (category_id,))
            if cur.rowcount == 0:
                raise RecordNotFoundError(f"Category {category_id} not found.")

    # ---- Accounts ----

    def add_account(
        self,
        *,
        title: str,
        website_name: str,
        website_url: str,
        username: str,
        password: str,
        notes: str = "",
        category_id: int | None = None,
        is_favorite: bool = False,
    ) -> int:
        now = utc_now_iso()
        with self.transaction() as cur:
            cur.execute(
                """
                INSERT INTO accounts (
                    title, website_name, website_url, username, password,
                    notes, category_id, is_favorite, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    title,
                    website_name,
                    website_url,
                    username,
                    password,
                    notes,
                    category_id,
                    1 if is_favorite else 0,
                    now,
                    now,
                ),
            )
            return int(cur.lastrowid)

    def get_account(self, account_id: int) -> AccountRecord:
        conn = self._require_conn()
        row = conn.execute(
            """
            SELECT a.*, COALESCE(c.name, 'Uncategorized') AS category_name
            FROM accounts a
            LEFT JOIN categories c ON a.category_id = c.id
            WHERE a.id = ?
            """,
            (account_id,),
        ).fetchone()
        if not row:
            raise RecordNotFoundError(f"Account {account_id} not found.")
        return self._row_to_account(row)

    def list_accounts(
        self,
        *,
        query: str = "",
        category_id: int | None = None,
        favorites_only: bool = False,
        order_by: str = "updated_at DESC",
    ) -> list[AccountRecord]:
        conn = self._require_conn()
        allowed_orders = {
            "updated_at DESC": "a.updated_at DESC, a.id DESC",
            "updated_at ASC": "a.updated_at ASC, a.id ASC",
            "created_at DESC": "a.created_at DESC, a.id DESC",
            "title ASC": "a.title COLLATE NOCASE ASC, a.id ASC",
            "title DESC": "a.title COLLATE NOCASE DESC, a.id DESC",
        }
        order_clause = allowed_orders.get(order_by, "a.updated_at DESC, a.id DESC")

        clauses: list[str] = []
        params: list[Any] = []

        clean_query = query.strip()
        if clean_query:
            like = f"%{clean_query}%"
            clauses.append(
                "(a.title LIKE ? OR a.website_name LIKE ? OR a.website_url LIKE ? "
                "OR a.username LIKE ? OR a.notes LIKE ?)"
            )
            params.extend([like, like, like, like, like])

        if category_id is not None:
            clauses.append("a.category_id = ?")
            params.append(category_id)

        if favorites_only:
            clauses.append("a.is_favorite = 1")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT a.*, COALESCE(c.name, 'Uncategorized') AS category_name
            FROM accounts a
            LEFT JOIN categories c ON a.category_id = c.id
            {where_sql}
            ORDER BY {order_clause}
        """
        rows = conn.execute(sql, tuple(params)).fetchall()
        return [self._row_to_account(r) for r in rows]

    def update_account(
        self,
        account_id: int,
        *,
        title: str,
        website_name: str,
        website_url: str,
        username: str,
        password: str,
        notes: str,
        category_id: int | None,
        is_favorite: bool,
    ) -> None:
        now = utc_now_iso()
        with self.transaction() as cur:
            cur.execute(
                """
                UPDATE accounts
                SET title = ?, website_name = ?, website_url = ?, username = ?,
                    password = ?, notes = ?, category_id = ?, is_favorite = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    title,
                    website_name,
                    website_url,
                    username,
                    password,
                    notes,
                    category_id,
                    1 if is_favorite else 0,
                    now,
                    account_id,
                ),
            )
            if cur.rowcount == 0:
                raise RecordNotFoundError(f"Account {account_id} not found.")

    def set_favorite(self, account_id: int, is_favorite: bool) -> None:
        now = utc_now_iso()
        with self.transaction() as cur:
            cur.execute(
                "UPDATE accounts SET is_favorite = ?, updated_at = ? WHERE id = ?",
                (1 if is_favorite else 0, now, account_id),
            )
            if cur.rowcount == 0:
                raise RecordNotFoundError(f"Account {account_id} not found.")

    def delete_account(self, account_id: int) -> None:
        with self.transaction() as cur:
            cur.execute("DELETE FROM accounts WHERE id = ?", (account_id,))
            if cur.rowcount == 0:
                raise RecordNotFoundError(f"Account {account_id} not found.")

    def count_accounts(self) -> int:
        conn = self._require_conn()
        row = conn.execute("SELECT COUNT(*) AS cnt FROM accounts").fetchone()
        return int(row["cnt"]) if row else 0

    def record_audit_event(self, event_type: str, summary: str) -> None:
        """Store a non-sensitive event inside the encrypted vault."""
        with self.transaction() as cur:
            cur.execute(
                "INSERT INTO audit_events (event_type, summary, created_at) VALUES (?, ?, ?)",
                (event_type, summary, utc_now_iso()),
            )

    def list_audit_events(self, limit: int = 50) -> list[tuple[str, str, str]]:
        conn = self._require_conn()
        rows = conn.execute(
            "SELECT event_type, summary, created_at FROM audit_events ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [(str(r["event_type"]), str(r["summary"]), str(r["created_at"])) for r in rows]

    @staticmethod
    def _row_to_account(row: Any) -> AccountRecord:
        return AccountRecord(
            id=int(row["id"]),
            title=str(row["title"]),
            website_name=str(row["website_name"]),
            website_url=str(row["website_url"]),
            username=str(row["username"]),
            password=str(row["password"]),
            notes=str(row["notes"]),
            category_id=int(row["category_id"]) if row["category_id"] is not None else None,
            category_name=str(row["category_name"]),
            is_favorite=bool(row["is_favorite"]),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )
