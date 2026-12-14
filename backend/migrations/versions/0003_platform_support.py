"""Platform support: outbox, approvals, delivery state, append-only guards, roles and RLS.

Revision ID: 0003
Revises: 0002
"""


from sqlfile import run_sql_file

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    run_sql_file("0003_platform_support.sql")


def downgrade() -> None:
    raise NotImplementedError("Restore plan: drop schema assess and re-run 0002 and 0003 (see docs/operations.md).")
