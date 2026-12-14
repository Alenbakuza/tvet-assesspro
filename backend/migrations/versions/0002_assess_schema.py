"""AssessPro schema exactly as specified in appendix 17.1.

Revision ID: 0002
Revises: 0001
"""

from alembic import op
from sqlfile import run_sql_file

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    run_sql_file("0002_assess_schema.sql")


def downgrade() -> None:
    op.execute("DROP SCHEMA IF EXISTS assess CASCADE")
