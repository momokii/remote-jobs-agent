"""Vault-specific errors."""

from __future__ import annotations

from remote_jobs_agent.errors import AppError


class VaultError(AppError):
    code = "vault_error"


class VaultConfigError(VaultError):
    code = "vault_config_error"


class VaultDecryptError(VaultError):
    code = "vault_decrypt_error"


class VaultSecretError(VaultError):
    code = "vault_secret_error"
