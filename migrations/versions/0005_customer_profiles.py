"""customer profile read model with email uniqueness

Revision ID: 0005_customer_profiles
Revises: 0004_customer_accounts
Create Date: 2026-06-10
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0005_customer_profiles"
down_revision = "0004_customer_accounts"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
JSONB = postgresql.JSONB
TS = sa.DateTime(timezone=True)


def upgrade():
    op.create_table(
        "customer_profiles",
        sa.Column("customer_id", UUID, primary_key=True),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("kyc_status", sa.String(length=20), nullable=False, server_default="UNVERIFIED"),
        sa.Column("phones", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("addresses", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("registered_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.Column("last_event_seq", sa.BigInteger(), nullable=False, server_default="0"),
        sa.UniqueConstraint("email", name="uq_customer_profiles_email"),
    )


def downgrade():
    op.drop_table("customer_profiles")
