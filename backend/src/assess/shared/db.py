"""Database engine, sessions and per-transaction security context (sections 6.1, 8.1, 8.2)."""
from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from assess.settings import get_settings

if TYPE_CHECKING:
    from assess.shared.auth import Principal


class Base(DeclarativeBase):
    pass


_engine: AsyncEngine | None = None
_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    global _engine, _factory
    if _engine is None:
        s = get_settings()
        _engine = create_async_engine(
            s.database_url, pool_size=s.db_pool_size, max_overflow=5, pool_pre_ping=True, pool_timeout=5
        )

        @event.listens_for(_engine.sync_engine, "connect")
        def _on_connect(dbapi_conn: Any, _rec: Any) -> None:
            cur = dbapi_conn.cursor()
            cur.execute(f"SET statement_timeout = {int(s.db_statement_timeout_ms)}")
            cur.execute("SET idle_in_transaction_session_timeout = 30000")
            cur.execute("SET TIME ZONE 'UTC'")
            if s.db_set_role:
                cur.execute(f'SET ROLE "{s.db_set_role}"')
            cur.close()
            dbapi_conn.commit()

        _factory = async_sessionmaker(_engine, expire_on_commit=False, autoflush=True)
    return _engine


def session_factory() -> async_sessionmaker[AsyncSession]:
    get_engine()
    assert _factory is not None
    return _factory


async def dispose_engine() -> None:
    global _engine, _factory
    if _engine is not None:
        await _engine.dispose()
    _engine, _factory = None, None


async def apply_security_context(session: AsyncSession, principal: Principal | None) -> None:
    """Set the settings read by the row-level security policies, scoped to the transaction."""
    is_staff = principal is not None and (principal.is_staff or principal.kind == "system")
    values = {
        "app.user_id": str(principal.id) if principal else "",
        "app.roles": ",".join(sorted(principal.roles)) if principal else "",
        "app.is_staff": "true" if is_staff else "false",
        "app.student_id": str(principal.student_id or "") if principal else "",
    }
    await session.execute(
        text("SELECT set_config('app.user_id', :u, true), set_config('app.roles', :r, true), "
             "set_config('app.is_staff', :s, true), set_config('app.student_id', :st, true)"),
        {"u": values["app.user_id"], "r": values["app.roles"], "s": values["app.is_staff"], "st": values["app.student_id"]},
    )


@asynccontextmanager
async def unit_of_work(principal: Principal | None) -> AsyncIterator[AsyncSession]:
    """One transaction per command (8.1): state change, audit entry and outbox event commit together."""
    factory = session_factory()
    async with factory() as session, session.begin():
        await apply_security_context(session, principal)
        yield session
