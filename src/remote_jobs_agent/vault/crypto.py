"""Authenticated encryption primitives (AES-256-GCM) for vault."""

from __future__ import annotations

import base64
import secrets

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from remote_jobs_agent.vault.errors import VaultConfigError, VaultDecryptError

KEY_BYTES = 32
NONCE_BYTES = 12
MAX_FILE_BYTES = 10 * 1024 * 1024
FILE_MAGIC = b"RJA1"
FIELD_PREFIX = "v1:"


def validate_key_bytes(key: bytes) -> bytes:
    if not isinstance(key, (bytes, bytearray)) or len(key) != KEY_BYTES:
        raise VaultConfigError("vault key must be exactly 32 bytes")
    return bytes(key)


def parse_key_b64(value: str) -> bytes:
    try:
        decoded = base64.b64decode(value.strip(), validate=True)
    except Exception as exc:
        raise VaultConfigError("vault key must be valid base64") from exc
    return validate_key_bytes(decoded)


def encode_key_b64(key: bytes) -> str:
    return base64.b64encode(validate_key_bytes(key)).decode("ascii")


def encrypt_raw(key: bytes, plaintext: bytes, aad: bytes) -> bytes:
    nonce = secrets.token_bytes(NONCE_BYTES)
    ciphertext = AESGCM(validate_key_bytes(key)).encrypt(nonce, plaintext, aad)
    return nonce + ciphertext


def decrypt_raw(key: bytes, blob: bytes, aad: bytes) -> bytes:
    if not isinstance(blob, (bytes, bytearray)) or len(blob) <= NONCE_BYTES:
        raise VaultDecryptError("vault data cannot be decrypted")
    nonce = bytes(blob[:NONCE_BYTES])
    ciphertext = bytes(blob[NONCE_BYTES:])
    try:
        return AESGCM(validate_key_bytes(key)).decrypt(nonce, ciphertext, aad)
    except InvalidTag as exc:
        raise VaultDecryptError("vault data cannot be decrypted") from exc


def encrypt_field_token(key: bytes, plaintext: bytes, aad: bytes) -> str:
    blob = encrypt_raw(key, plaintext, aad)
    return FIELD_PREFIX + base64.b64encode(blob).decode("ascii")


def decrypt_field_token(key: bytes, token: str, aad: bytes) -> bytes:
    if not isinstance(token, str) or not token.startswith(FIELD_PREFIX):
        raise VaultDecryptError("vault data cannot be decrypted")
    try:
        blob = base64.b64decode(token[len(FIELD_PREFIX) :], validate=True)
    except Exception as exc:
        raise VaultDecryptError("vault data cannot be decrypted") from exc
    return decrypt_raw(key, blob, aad)


def seal_file_bytes(key: bytes, data: bytes, aad: bytes) -> bytes:
    if len(data) > MAX_FILE_BYTES:
        raise VaultConfigError("file exceeds vault size limit")
    return FILE_MAGIC + encrypt_raw(key, data, aad)


def open_file_bytes(key: bytes, blob: bytes, aad: bytes) -> bytes:
    if not isinstance(blob, (bytes, bytearray)) or not bytes(blob).startswith(FILE_MAGIC):
        raise VaultDecryptError("vault data cannot be decrypted")
    return decrypt_raw(key, bytes(blob)[len(FILE_MAGIC) :], aad)
