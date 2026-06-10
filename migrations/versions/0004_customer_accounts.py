"""account type/nickname + customer_accounts read model

Revision ID: 0004_customer_accounts
Revises: 0003_account_customer_link
Create Date: 2026-06-10
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0004_customer_accounts"
down_revision = "0003_account_customer_link"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
TS = sa.DateTime(timezone=True)


def upgrade():
    op.add_column(
        "account_balances",
        sa.Column("account_type", sa.String(length=20), nullable=False, server_default="SAVINGS"),
    )
    op.add_column("account_balances", sa.Column("nickname", sa.String(length=100), nullable=True))

    op.create_table(
        "customer_accounts",
        sa.Column("customer_id", UUID, primary_key=True),
        sa.Column("account_id", UUID, primary_key=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("account_type", sa.String(length=20), nullable=False),
        sa.Column("nickname", sa.String(length=100), nullable=True),
        sa.Column("opened_at", TS, nullable=False),
    )


def downgrade():
    op.drop_table("customer_accounts")
    op.drop_column("account_balances", "nickname")
    op.drop_column("account_balances", "account_type")
