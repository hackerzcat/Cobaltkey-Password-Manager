"""Shared pytest fixtures for CobaltKey test suite."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.core.accounts import AccountManager
from src.core.authentication import VaultAuthManager
from src.core.encryption import Argon2Params
from src.core.password_manager import PasswordManagerService

# Fast Argon2id parameters for test speed while still exercising real Argon2id Type.ID
TEST_ARGON2_PARAMS = Argon2Params(
    algorithm="argon2id",
    time_cost=1,
    memory_cost=8192,
    parallelism=1,
    hash_len=32,
    salt_len=16,
)

STRONG_ACCOUNT_PWD = "Acct!SignIn#Pass2026"
STRONG_ACCOUNT_PWD_2 = "Acct!Rotated#Pass2026"
STRONG_MASTER_PWD = "Str0ng!Vault#Pass2026"
STRONG_MASTER_PWD_2 = "R0tated!Master#Key2026"


@pytest.fixture()
def vault_dir(tmp_path: Path) -> Path:
    d = tmp_path / "vault_data"
    d.mkdir(parents=True, exist_ok=True)
    return d


@pytest.fixture()
def account_manager(tmp_path: Path) -> AccountManager:
    d = tmp_path / "cobaltkey_data"
    d.mkdir(parents=True, exist_ok=True)
    return AccountManager(d, kdf_params=TEST_ARGON2_PARAMS)


@pytest.fixture()
def auth_manager(vault_dir: Path) -> VaultAuthManager:
    mgr = VaultAuthManager(vault_dir, kdf_params=TEST_ARGON2_PARAMS)
    yield mgr
    mgr.lock(reason="test_teardown")


@pytest.fixture()
def unlocked_vault(auth_manager: VaultAuthManager) -> tuple[VaultAuthManager, PasswordManagerService]:
    auth_manager.create_vault(STRONG_MASTER_PWD, STRONG_MASTER_PWD)
    service = PasswordManagerService(auth_manager)
    return auth_manager, service
