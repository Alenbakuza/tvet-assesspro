"""Stand-in for the platform core schema (student record, documents, audit, settings, notifications).

Revision ID: 0001
Revises: None
"""

from alembic import op
from sqlfile import run_sql_file

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    run_sql_file("0001_core_standin.sql")


def downgrade() -> None:
    op.execute("DROP SCHEMA IF EXISTS core CASCADE")
