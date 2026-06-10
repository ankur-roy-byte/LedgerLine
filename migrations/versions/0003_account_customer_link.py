"""link accounts to customers

Revision ID: 0003_account_customer_link
Revises: 0002_add_outbox
Create Date: 2026-06-10
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003_account_customer_link"
down_revision = "0002_add_outbox"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade():
    op.add_column("account_balances", sa.Column("customer_id", UUID, nullable=True))
    op.create_index("idx_account_balances_customer", "account_balances", ["customer_id"])


def downgrade():
    op.drop_index("idx_account_balances_customer", table_name="account_balances")
    op.drop_column("account_balances", "customer_id")
