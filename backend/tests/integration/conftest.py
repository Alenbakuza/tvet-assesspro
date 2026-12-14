"""Integration tests run the real API in-process against a fresh, seeded Postgres database
(assess_test by default). The seed drives the same API, so the database holds a realistic period:
released results, marking in progress, a live Maths session and a paper in moderation.

Set TEST_DATABASE_URL to use another database. Nothing touches the demo database.
"""
from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import AsyncIterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TEST_DB = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost:5432/assess_test")
os.environ["DATABASE_URL"] = TEST_DB
os.environ.pop("MIGRATION_DATABASE_URL", None)

import httpx  # noqa: E402
import psycopg  # noqa: E402

from assess.shared.auth import issue_dev_token  # noqa: E402
from assess.tools.seed import STAFF, sid  # noqa: E402


def _recreate_and_seed() -> None:
    base, name = TEST_DB.replace("+psycopg", "").rsplit("/", 1)
    with psycopg.connect(f"{base}/postgres", autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        c.execute(f'CREATE DATABASE "{name}"')
    env = {**os.environ, "DATABASE_URL": TEST_DB, "LOG_LEVEL": "WARNING"}
    for cmd in ([sys.executable, "-m", "alembic", "upgrade", "head"], [sys.executable, "-m", "assess.tools.seed", "--reset"]):
        r = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, timeout=300)
        if r.returncode:
            raise RuntimeError(f"{' '.join(cmd)} failed:\n{r.stdout[-2000:]}\n{r.stderr[-4000:]}")


@pytest.fixture(scope="session")
def seeded() -> None:
    if not os.environ.get("ASSESS_TEST_REUSE_DB"):
        _recreate_and_seed()


@pytest.fixture(scope="session")
async def client(seeded: None) -> AsyncIterator[httpx.AsyncClient]:
    from assess.main import build_app

    app = build_app("AssessPro (tests)", include_staff=True, include_exam=True, scheduler=False)
    async with app.router.lifespan_context(app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test/api/v1/assess", timeout=60) as c:
        yield c


def staff(key: str) -> dict[str, str]:
    roles = next(s[2] for s in STAFF if s[0] == key)
    return {"Authorization": f"Bearer {issue_dev_token(sid('staff:' + key), 'staff', roles, 30)}"}


def student(n: int) -> dict[str, str]:
    return {"Authorization": f"Bearer {issue_dev_token(sid(f'student:{n}'), 'student', ['student'], 30)}"}
