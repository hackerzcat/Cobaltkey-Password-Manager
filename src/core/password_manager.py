"""High-level password management service operating on an unlocked vault."""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass

from src.core.authentication import ReauthGrant, VaultAuthManager
from src.core.database import AccountRecord, CategoryRecord
from src.core.exceptions import ValidationError
from src.utils.security import analyze_password_strength

logger = logging.getLogger("cobaltkey.service")


@dataclass(frozen=True)
class VaultSettings:
    """User-configurable vault preferences stored inside the encrypted database."""

    auto_lock_seconds: int = 300
    clipboard_clear_seconds: int = 20
    theme: str = "dark"


@dataclass(frozen=True)
class StrengthOverview:
    """Aggregated password health statistics."""

    total_accounts: int
    strong_count: int
    fair_count: int
    weak_count: int
    reused_count: int
    favorites_count: int


@dataclass(frozen=True)
class DashboardSummary:
    """Data rendered on the main dashboard without exposing plaintext secrets."""

    overview: StrengthOverview
    recently_added: list[AccountRecord]
    recently_modified: list[AccountRecord]
    category_counts: dict[str, int]
    cipher_version: str


class PasswordManagerService:
    """Business logic and validation layer for vault accounts, categories, and settings."""

    def __init__(self, auth_manager: VaultAuthManager) -> None:
        self._auth = auth_manager

    # ---- Accounts ----

    def add_account(
        self,
        *,
        title: str,
        username: str,
        password: str,
        website_name: str = "",
        website_url: str = "",
        notes: str = "",
        category_id: int | None = None,
        is_favorite: bool = False,
    ) -> AccountRecord:
        db = self._auth.get_database()
        clean_title, clean_site_name, clean_url, clean_user, clean_notes = self._validate_account_fields(
            title=title,
            website_name=website_name,
            website_url=website_url,
            username=username,
            password=password,
            notes=notes,
        )
        account_id = db.add_account(
            title=clean_title,
            website_name=clean_site_name,
            website_url=clean_url,
            username=clean_user,
            password=password,
            notes=clean_notes,
            category_id=category_id,
            is_favorite=is_favorite,
        )
        db.record_audit_event("ACCOUNT_ADDED", f"Added account id={account_id}")
        logger.info("Account created (id=%d).", account_id)
        return db.get_account(account_id)

    def get_account(self, account_id: int) -> AccountRecord:
        db = self._auth.get_database()
        return db.get_account(account_id)

    def list_accounts(
        self,
        *,
        query: str = "",
        category_id: int | None = None,
        favorites_only: bool = False,
        order_by: str = "updated_at DESC",
    ) -> list[AccountRecord]:
        db = self._auth.get_database()
        return db.list_accounts(
            query=query,
            category_id=category_id,
            favorites_only=favorites_only,
            order_by=order_by,
        )

    def update_account(
        self,
        account_id: int,
        *,
        title: str,
        username: str,
        password: str,
        website_name: str = "",
        website_url: str = "",
        notes: str = "",
        category_id: int | None = None,
        is_favorite: bool = False,
        reauth_grant: ReauthGrant | None = None,
        master_password: str | None = None,
    ) -> AccountRecord:
        self._auth.require_reauth(reauth_grant=reauth_grant, master_password=master_password)
        db = self._auth.get_database()
        clean_title, clean_site_name, clean_url, clean_user, clean_notes = self._validate_account_fields(
            title=title,
            website_name=website_name,
            website_url=website_url,
            username=username,
            password=password,
            notes=notes,
        )
        db.update_account(
            account_id,
            title=clean_title,
            website_name=clean_site_name,
            website_url=clean_url,
            username=clean_user,
            password=password,
            notes=clean_notes,
            category_id=category_id,
            is_favorite=is_favorite,
        )
        db.record_audit_event("ACCOUNT_UPDATED", f"Updated account id={account_id}")
        logger.info("Account updated (id=%d).", account_id)
        return db.get_account(account_id)

    def toggle_favorite(self, account_id: int) -> AccountRecord:
        db = self._auth.get_database()
        acc = db.get_account(account_id)
        db.set_favorite(account_id, not acc.is_favorite)
        return db.get_account(account_id)

    def delete_account(
        self,
        account_id: int,
        *,
        reauth_grant: ReauthGrant | None = None,
        master_password: str | None = None,
    ) -> None:
        self._auth.require_reauth(reauth_grant=reauth_grant, master_password=master_password)
        db = self._auth.get_database()
        db.delete_account(account_id)
        db.record_audit_event("ACCOUNT_DELETED", f"Deleted account id={account_id}")
        logger.info("Account deleted (id=%d).", account_id)

    # ---- Categories ----

    def list_categories(self) -> list[CategoryRecord]:
        db = self._auth.get_database()
        return db.list_categories()

    def create_category(self, name: str, color: str = "#3B82F6", icon: str = "folder") -> CategoryRecord:
        db = self._auth.get_database()
        clean = name.strip()
        if not clean or len(clean) > 48:
            raise ValidationError("Category name must be between 1 and 48 characters.")
        cat = db.create_category(clean, color=color, icon=icon)
        db.record_audit_event("CATEGORY_CREATED", f"Created category id={cat.id}")
        return cat

    def rename_category(self, category_id: int, new_name: str, color: str | None = None) -> CategoryRecord:
        db = self._auth.get_database()
        clean = new_name.strip()
        if not clean or len(clean) > 48:
            raise ValidationError("Category name must be between 1 and 48 characters.")
        return db.rename_category(category_id, clean, color=color)

    def delete_category(self, category_id: int) -> None:
        db = self._auth.get_database()
        db.delete_category(category_id)
        db.record_audit_event("CATEGORY_DELETED", f"Deleted category id={category_id}")

    # ---- Dashboard & Health ----

    def get_dashboard_summary(self) -> DashboardSummary:
        db = self._auth.get_database()
        all_accounts = db.list_accounts(order_by="updated_at DESC")
        recently_added = db.list_accounts(order_by="created_at DESC")[:5]
        recently_modified = all_accounts[:5]

        strong = 0
        fair = 0
        weak = 0
        favorites = 0
        pwd_counter: Counter[str] = Counter()
        category_counts: dict[str, int] = {}

        for acc in all_accounts:
            if acc.is_favorite:
                favorites += 1
            pwd_counter[acc.password] += 1
            category_counts[acc.category_name] = category_counts.get(acc.category_name, 0) + 1
            report = analyze_password_strength(acc.password, min_length=8)
            if report.score >= 65:
                strong += 1
            elif report.score >= 45:
                fair += 1
            else:
                weak += 1

        reused = sum(count for count in pwd_counter.values() if count > 1)
        overview = StrengthOverview(
            total_accounts=len(all_accounts),
            strong_count=strong,
            fair_count=fair,
            weak_count=weak,
            reused_count=reused,
            favorites_count=favorites,
        )
        return DashboardSummary(
            overview=overview,
            recently_added=recently_added,
            recently_modified=recently_modified,
            category_counts=category_counts,
            cipher_version=db.cipher_version,
        )

    def list_audit_events(self, limit: int = 40) -> list[tuple[str, str, str]]:
        db = self._auth.get_database()
        return db.list_audit_events(limit=limit)

    # ---- Settings ----

    def get_settings(self) -> VaultSettings:
        db = self._auth.get_database()
        auto_lock = int(db.get_setting("auto_lock_seconds", "300") or 300)
        clip_clear = int(db.get_setting("clipboard_clear_seconds", "20") or 20)
        theme = db.get_setting("theme", "dark") or "dark"
        if theme not in ("dark", "light"):
            theme = "dark"
        return VaultSettings(
            auto_lock_seconds=auto_lock,
            clipboard_clear_seconds=clip_clear,
            theme=theme,
        )

    def update_settings(
        self,
        *,
        auto_lock_seconds: int | None = None,
        clipboard_clear_seconds: int | None = None,
        theme: str | None = None,
    ) -> VaultSettings:
        db = self._auth.get_database()
        if auto_lock_seconds is not None:
            val = max(0, min(3600, int(auto_lock_seconds)))
            db.set_setting("auto_lock_seconds", str(val))
            self._auth.auto_lock_seconds = val
        if clipboard_clear_seconds is not None:
            val = max(5, min(300, int(clipboard_clear_seconds)))
            db.set_setting("clipboard_clear_seconds", str(val))
        if theme is not None:
            if theme not in ("dark", "light"):
                raise ValidationError("Theme must be 'dark' or 'light'.")
            db.set_setting("theme", theme)
        return self.get_settings()

    @staticmethod
    def _validate_account_fields(
        *,
        title: str,
        website_name: str,
        website_url: str,
        username: str,
        password: str,
        notes: str,
    ) -> tuple[str, str, str, str, str]:
        clean_title = title.strip()
        clean_site = website_name.strip()
        clean_url = website_url.strip()
        clean_user = username.strip()
        clean_notes = notes.strip()

        if not clean_title and clean_site:
            clean_title = clean_site
        if not clean_title:
            raise ValidationError("Please enter a title or website name for this login.")
        if not clean_user:
            raise ValidationError("Please enter a username or email address.")
        if not password:
            raise ValidationError("Please enter a password.")
        if len(clean_title) > 120 or len(clean_site) > 120:
            raise ValidationError("Title and website name must be 120 characters or fewer.")
        if len(clean_url) > 512:
            raise ValidationError("Website URL must be 512 characters or fewer.")
        if len(clean_user) > 256:
            raise ValidationError("Username must be 256 characters or fewer.")
        if len(password) > 1024:
            raise ValidationError("Password exceeds maximum length of 1024 characters.")

        return clean_title, clean_site, clean_url, clean_user, clean_notes
