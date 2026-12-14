"""UUIDv7 generation (6.1: the application generates time-ordered UUIDv7 keys)."""
from __future__ import annotations

import os
import secrets
import time
import uuid


def uuid7() -> uuid.UUID:
    ms = time.time_ns() // 1_000_000
    rand = int.from_bytes(os.urandom(10), "big")
    value = (ms & ((1 << 48) - 1)) << 80
    value |= 0x7 << 76
    value |= ((rand >> 62) & 0xFFF) << 64
    value |= 0b10 << 62
    value |= rand & ((1 << 62) - 1)
    return uuid.UUID(int=value)


new_id = uuid7

# Unambiguous alphabet for codes people read aloud or type (no 0/O, 1/I/L).
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def random_code(length: int) -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(length))


def reference(prefix: str) -> str:
    """Human-readable reference such as AP-7K3M-QX2D."""
    return f"{prefix}-{random_code(4)}-{random_code(4)}"
