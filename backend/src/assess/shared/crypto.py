"""Field-level encryption, keyed hashes and the KMS envelope (sections 6.1, 8.4, 10.3)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from assess.settings import get_settings

_VERSION = b"\x01"


def _b64key(value: str, name: str) -> bytes:
    key = base64.b64decode(value)
    if len(key) != 32:
        raise RuntimeError(f"{name} must be 32 bytes (base64)")
    return key


def encrypt(plaintext: str | None, context: str = "") -> bytes | None:
    """AES-256-GCM with a random nonce. `context` is bound as associated data."""
    if plaintext is None:
        return None
    nonce = os.urandom(12)
    ct = AESGCM(_b64key(get_settings().field_encryption_key, "FIELD_ENCRYPTION_KEY")).encrypt(
        nonce, plaintext.encode("utf-8"), context.encode())
    return _VERSION + nonce + ct


def decrypt(blob: bytes | None, context: str = "") -> str | None:
    if blob is None:
        return None
    blob = bytes(blob)
    if blob[:1] != _VERSION:
        raise ValueError("unknown ciphertext version")
    nonce, ct = blob[1:13], blob[13:]
    return AESGCM(_b64key(get_settings().field_encryption_key, "FIELD_ENCRYPTION_KEY")).decrypt(
        nonce, ct, context.encode()).decode("utf-8")


def sha256_hex(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def sha256_bytes(data: bytes | str) -> bytes:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).digest()


def hmac_hex(key: str, data: str) -> str:
    return hmac.new(key.encode(), data.encode(), hashlib.sha256).hexdigest()


def token_hash(token: str) -> bytes:
    """Keyed hash of a one-time exam token; the token itself is never stored."""
    normalised = token.replace("-", "").replace(" ", "").upper()
    return hmac.new(get_settings().token_pepper.encode(), normalised.encode(), hashlib.sha256).digest()


def constant_time_equal(a: str | bytes, b: str | bytes) -> bool:
    if isinstance(a, str):
        a = a.encode()
    if isinstance(b, str):
        b = b.encode()
    return hmac.compare_digest(a, b)
