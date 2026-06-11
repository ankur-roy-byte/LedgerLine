"""scheduled commands store

Revision ID: 0007_scheduled_commands
Revises: 0006_cards
Create Date: 2026-06-11
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0007_scheduled_commands"
down_revision = "0006_cards"
branch_labels = None
depends_on = None

JSONB = postgresql.JSONB
TS = sa.DateTime(timezone=True)


def upgrade():
    op.create_table(
        "scheduled_commands",
        sa.Column("id", sa.BigInteger(), autoincrement=True, primary_key=True),
        sa.Column("command_type", sa.Text(), nullable=False),
        sa.Column("payload", JSONB, nullable=False),
        sa.Column("scheduled_for", TS, nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="PENDING"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("claimed_by", sa.String(length=100), nullable=True),
        sa.Column("claimed_at", TS, nullable=True),
        sa.Column("created_at", TS, server_default=sa.text("now()")),
    )
    op.create_index(
        "idx_scheduled_due",
        "scheduled_commands",
        ["scheduled_for"],
        postgresql_where=sa.text("status = 'PENDING'"),
    )


def downgrade():
    op.drop_index("idx_scheduled_due", table_name="scheduled_commands")
    op.drop_table("scheduled_commands")
