"""Document service client (section 8.3): storage, scanning, signed links and PDF generation.

Locally files are written under FILE_STORAGE_DIR with metadata in core.file; in the programme this is the
core document service backed by S3-compatible storage and ClamAV. PDF generation uses WeasyPrint with
versioned Jinja templates in assess/templates; every generated document carries a reference and, where it
is confidential, a watermark naming the user and time (FR-AP-BP-08).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import io
import time
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Any

import segno
from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from assess.settings import get_settings
from assess.shared import errors
from assess.shared.ids import uuid7

TEMPLATE_DIR = Path(__file__).resolve().parents[1] / "templates"
ALLOWED_TYPES = {
    "application/pdf": [b"%PDF"],
    "image/png": [b"\x89PNG"],
    "image/jpeg": [b"\xff\xd8\xff"],
    "text/plain": [],
    "application/json": [],
}
EICAR = b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE"


def _root() -> Path:
    root = Path(get_settings().file_storage_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def scan(content: bytes, content_type: str) -> str | None:
    """Malware and content-type check (ClamAV stand-in). Returns a rejection reason or None."""
    if EICAR in content:
        return "The file failed the malware scan."
    magics = ALLOWED_TYPES.get(content_type)
    if magics is None:
        return "This file type is not allowed. Use PDF, JPG or PNG."
    if magics and not any(content.startswith(m) for m in magics):
        return "The file content does not match its type."
    if len(content) > get_settings().max_upload_bytes:
        return "The file is larger than the 25 MB limit."
    return None


async def store(
    session: AsyncSession, *, content: bytes, filename: str, content_type: str, owner_id: uuid.UUID | None,
    classification: str = "confidential", retention_class: str = "operational", check: bool = True,
) -> uuid.UUID:
    if check:
        reason = scan(content, content_type)
        if reason:
            raise errors.field_error("file", "FILE_REJECTED", reason)
    file_id = uuid7()
    key = f"{file_id.hex[:2]}/{file_id}"
    path = _root() / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    await session.execute(text(
        "INSERT INTO core.file (id, owner_id, filename, content_type, size_bytes, sha256, storage_key, classification, "
        "retention_class) VALUES (:id, :o, :f, :ct, :sz, :sha, :k, :c, :r)"),
        {"id": file_id, "o": owner_id, "f": filename[:200], "ct": content_type, "sz": len(content),
         "sha": hashlib.sha256(content).hexdigest(), "k": key, "c": classification, "r": retention_class})
    return file_id


async def read(session: AsyncSession, file_id: uuid.UUID) -> tuple[dict[str, Any], bytes]:
    row = (await session.execute(text("SELECT * FROM core.file WHERE id = :id"), {"id": file_id})).mappings().first()
    if row is None:
        raise errors.not_found("We could not find that file.")
    data = (_root() / row["storage_key"]).read_bytes()
    if hashlib.sha256(data).hexdigest() != row["sha256"]:
        raise errors.conflict("The stored file failed its integrity check.")
    return dict(row), data


def signed_link(file_id: uuid.UUID, seconds: int = 300) -> str:
    """Download link valid for five minutes (section 8.3)."""
    exp = int(time.time()) + seconds
    sig = hmac.new(get_settings().file_link_secret.encode(), f"{file_id}.{exp}".encode(), hashlib.sha256).digest()
    return f"/api/v1/assess/files/{file_id}?exp={exp}&sig={base64.urlsafe_b64encode(sig).decode().rstrip('=')}"


def verify_link(file_id: uuid.UUID, exp: int, sig: str) -> bool:
    if exp < time.time():
        return False
    good = hmac.new(get_settings().file_link_secret.encode(), f"{file_id}.{exp}".encode(), hashlib.sha256).digest()
    return hmac.compare_digest(base64.urlsafe_b64encode(good).decode().rstrip("="), sig)


@lru_cache
def _env() -> Environment:
    return Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)), autoescape=select_autoescape(["html"]))


def qr_svg(data: str, scale: int = 4) -> str:
    buf = io.BytesIO()
    segno.make(data, error="m").save(buf, kind="svg", scale=scale, border=1, xmldecl=False, svgns=True)
    return buf.getvalue().decode()


def qr_data_uri(data: str) -> str:
    return segno.make(data, error="m").svg_data_uri(scale=4, border=1)


def render_html(template: str, **ctx: Any) -> str:
    s = get_settings()
    ctx.setdefault("college_name", s.college_name)
    return _env().get_template(template).render(**ctx)


def render_pdf(template: str, **ctx: Any) -> bytes:
    from weasyprint import HTML  # heavy import, loaded on first use

    html = render_html(template, **ctx)
    return HTML(string=html, base_url=str(TEMPLATE_DIR)).write_pdf(pdf_variant="pdf/ua-1")  # type: ignore[no-any-return]
