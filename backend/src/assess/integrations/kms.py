"""Key management for paper packages (ADR-AP-02, section 8.4).

Each released session gets a fresh AES-256 data key. The data key is wrapped (encrypted) by the KMS
master key and only the wrapped form is stored. Unwrapping happens only in the exam API's key-release
transaction. In production `KmsClient` is backed by the provider KMS or Vault Transit (KMS_KEY_ID);
locally the master key comes from KMS_MASTER_KEY and wrapping is AES-256-GCM.
"""
from __future__ import annotations

import base64
import os
from typing import Protocol

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from assess.settings import get_settings


class KmsClient(Protocol):
    def generate_data_key(self) -> tuple[bytes, bytes]: ...  # (plaintext key, wrapped key)
    def unwrap(self, wrapped: bytes) -> bytes: ...


class LocalKms:
    """Stand-in for the provider KMS: envelope encryption with a local master key."""

    def __init__(self, master_key_b64: str, key_id: str) -> None:
        self.master = base64.b64decode(master_key_b64)
        if len(self.master) != 32:
            raise RuntimeError("KMS_MASTER_KEY must be 32 bytes (base64)")
        self.key_id = key_id.encode()

    def generate_data_key(self) -> tuple[bytes, bytes]:
        key = AESGCM.generate_key(bit_length=256)
        nonce = os.urandom(12)
        wrapped = nonce + AESGCM(self.master).encrypt(nonce, key, self.key_id)
        return key, wrapped

    def unwrap(self, wrapped: bytes) -> bytes:
        wrapped = bytes(wrapped)
        return AESGCM(self.master).decrypt(wrapped[:12], wrapped[12:], self.key_id)


def get_kms() -> KmsClient:
    s = get_settings()
    return LocalKms(s.kms_master_key, s.kms_key_id)


def encrypt_package(key: bytes, plaintext: bytes, session_id: str) -> tuple[bytes, bytes]:
    """AES-256-GCM. Returns (nonce, ciphertext+tag). The session id is bound as associated data."""
    nonce = os.urandom(12)
    return nonce, AESGCM(key).encrypt(nonce, plaintext, session_id.encode())
