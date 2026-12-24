"""Tests for encrypted database CRUD, search, filtering, SQLi resistance, and transactions."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.core.authentication import VaultAuthManager
from src.core.exceptions import AuthenticationError, RecordNotFoundError, ValidationError
from src.core.password_manager import PasswordManagerService
from tests.conftest import STRONG_MASTER_PWD


def test_account_crud_search_and_category_filtering(
    unlocked_vault: tuple[VaultAuthManager, PasswordManagerService]
) -> None:
    _, svc = unlocked_vault
    cats = {c.name: c.id for c in svc.list_categories()}
    work_cat = cats["Work"]
    dev_cat = cats["Developer"]

    a1 = svc.add_account(
        title="GitHub",
        website_name="GitHub",
        website_url="https://github.com",
        username="dev@example.com",
        password="Gh!Password123",
        notes="2FA enabled",
        category_id=dev_cat,
        is_favorite=True,
    )
    a2 = svc.add_account(
        title="Work Jira",
        website_name="Atlassian",
        website_url="https://jira.company.internal",
        username="alice.work",
        password="Jira!Password123",
        category_id=work_cat,
    )

    assert len(svc.list_accounts()) == 2
    assert len(svc.list_accounts(favorites_only=True)) == 1
    assert len(svc.list_accounts(category_id=work_cat)) == 1
    assert svc.list_accounts(query="github")[0].id == a1.id
    assert svc.list_accounts(query="2FA enabled")[0].id == a1.id

    updated = svc.update_account(
        a2.id,
        title="Work Jira Prod",
        website_name="Atlassian",
        website_url="https://jira.company.internal",
        username="alice.updated",
        password="NewJira!Password456",
        notes="Updated note",
        category_id=work_cat,
        is_favorite=True,
    )
    assert updated.title == "Work Jira Prod"
    assert updated.password == "NewJira!Password456"
    assert updated.is_favorite is True

    svc.delete_account(a1.id)
    with pytest.raises(RecordNotFoundError):
        svc.get_account(a1.id)


def test_duplicate_account_prevention(
    unlocked_vault: tuple[VaultAuthManager, PasswordManagerService]
) -> None:
    from src.core.exceptions import DuplicateRecordError

    _, svc = unlocked_vault
    a1 = svc.add_account(
        title="GitHub",
        website_name="GitHub",
        website_url="https://github.com",
        username="user@example.com",
        password="First!Password#1",
    )

    # Exact / whitespace / case-variant duplicate under same website must be rejected
    with pytest.raises(DuplicateRecordError):
        svc.add_account(
            title="GitHub",
            website_name="github",
            website_url="https://github.com/",
            username="  USER@example.com ",
            password="Second!Password#2",
        )
    assert len(svc.list_accounts()) == 1

    # Different username under same website is allowed
    a2 = svc.add_account(
        title="GitHub Work",
        website_name="GitHub",
        website_url="https://github.com",
        username="work@example.com",
        password="Work!Password#2",
    )
    assert len(svc.list_accounts()) == 2

    # Same username under different website is allowed
    a3 = svc.add_account(
        title="GitLab",
        website_name="GitLab",
        website_url="https://gitlab.com",
        username="user@example.com",
        password="GitLab!Password#3",
    )
    assert len(svc.list_accounts()) == 3

    # Editing account without changing identity succeeds
    updated = svc.update_account(
        a1.id,
        title="GitHub",
        website_name="GitHub",
        website_url="https://github.com",
        username="user@example.com",
        password="Updated!Password#1",
    )
    assert updated.password == "Updated!Password#1"

    # Editing account into an already existing identity on same website is rejected
    with pytest.raises(DuplicateRecordError):
        svc.update_account(
            a2.id,
            title="GitHub",
            website_name="GitHub",
            website_url="https://github.com",
            username="USER@example.com",
            password="Work!Password#2",
        )
    assert svc.get_account(a2.id).username == "work@example.com"


def test_duplicate_password_prevention(
    unlocked_vault: tuple[VaultAuthManager, PasswordManagerService]
) -> None:
    from src.core.exceptions import DuplicateRecordError

    _, svc = unlocked_vault
    a1 = svc.add_account(
        title="GitHub",
        website_name="GitHub",
        website_url="https://github.com",
        username="u1@example.com",
        password="Unique!Password#1",
    )

    # Exact same password under same website is rejected
    with pytest.raises(DuplicateRecordError):
        svc.add_account(
            title="GitHub Alt",
            website_name="GitHub",
            website_url="https://github.com",
            username="u2@example.com",
            password="Unique!Password#1",
        )

    # Exact same password under different website is rejected
    with pytest.raises(DuplicateRecordError):
        svc.add_account(
            title="GitLab",
            website_name="GitLab",
            website_url="https://gitlab.com",
            username="u1@example.com",
            password="Unique!Password#1",
        )

    # Case-different password is treated as distinct and accepted
    a2 = svc.add_account(
        title="GitLab",
        website_name="GitLab",
        website_url="https://gitlab.com",
        username="u1@example.com",
        password="unique!Password#1",
    )
    assert len(svc.list_accounts()) == 2

    # Editing an entry without changing its password succeeds
    updated = svc.update_account(
        a1.id,
        title="GitHub Main",
        website_name="GitHub",
        website_url="https://github.com",
        username="u1@example.com",
        password="Unique!Password#1",
    )
    assert updated.title == "GitHub Main"

    # Changing an entry's password to one already used by another entry is rejected
    with pytest.raises(DuplicateRecordError):
        svc.update_account(
            a2.id,
            title="GitLab",
            website_name="GitLab",
            website_url="https://gitlab.com",
            username="u1@example.com",
            password="Unique!Password#1",
        )
    assert svc.get_account(a2.id).password == "unique!Password#1"


def test_sql_injection_payload_stored_safely_via_parameterized_queries(
    unlocked_vault: tuple[VaultAuthManager, PasswordManagerService]
) -> None:
    _, svc = unlocked_vault
    sqli = "x'); DROP TABLE accounts; --"
    acc = svc.add_account(
        title=sqli,
        website_name=sqli,
        username=sqli,
        password="Safe!Password99",
        notes=sqli,
    )
    assert svc.get_account(acc.id).title == sqli
    assert len(svc.list_accounts(query=sqli)) == 1


def test_transaction_rollback_on_failure(
    unlocked_vault: tuple[VaultAuthManager, PasswordManagerService]
) -> None:
    auth, svc = unlocked_vault
    db = auth.get_database()
    before_count = db.count_accounts()

    with pytest.raises(RuntimeError):
        with db.transaction() as cur:
            cur.execute(
                """
                INSERT INTO accounts (title, username, password, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                ("Temp", "user", "pwd", "2026-01-01", "2026-01-01"),
            )
            raise RuntimeError("Simulated mid-transaction failure")

    assert db.count_accounts() == before_count
    assert svc.list_accounts(query="Temp") == []


def test_validation_rejects_empty_required_fields(
    unlocked_vault: tuple[VaultAuthManager, PasswordManagerService]
) -> None:
    _, svc = unlocked_vault
    with pytest.raises(ValidationError):
        svc.add_account(title="", website_name="", username="user", password="Password!123")
    with pytest.raises(ValidationError):
        svc.add_account(title="Site", website_name="   \t\n ", username="user", password="Password!123")
    with pytest.raises(ValidationError):
        svc.add_account(title="Site", website_name="Site", username="  ", password="Password!123")
    with pytest.raises(ValidationError):
        svc.add_account(title="Site", website_name="Site", username="user", password="")


def test_permission_error_handling_on_unwritable_directory(tmp_path: Path) -> None:
    # Passing a regular file path where a directory is expected triggers OSError cleanly
    blocker_file = tmp_path / "not_a_dir"
    blocker_file.write_text("file", encoding="utf-8")
    mgr = VaultAuthManager(blocker_file / "nested_vault")
    with pytest.raises(OSError):
        mgr.create_vault("Str0ng!Vault#Pass2026", "Str0ng!Vault#Pass2026")
