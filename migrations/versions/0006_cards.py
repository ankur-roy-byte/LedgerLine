"""card authorization index and card state read model

Revision ID: 0006_cards
Revises: 0005_customer_profiles
Create Date: 2026-06-10
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0006_cards"
down_revision = "0005_customer_profiles"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
TS = sa.DateTime(timezone=True)


def upgrade():
    op.create_table(
        "card_authorizations",
        sa.Column("auth_id", UUID, primary_key=True),
        sa.Column("card_id", UUID, nullable=False),
        sa.Column("account_id", UUID, nullable=False),
        sa.Column("merchant", sa.String(length=200), nullable=False),
        sa.Column("amount", sa.Numeric(20, 4), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="REQUESTED"),
        sa.Column("settled_amount", sa.Numeric(20, 4), nullable=True),
        sa.Column("requested_at", TS, nullable=False, server_default=sa.text("now()")),
        sa.Column("settled_at", TS, nullable=True),
        sa.Column("expires_at", TS, nullable=False),
    )
    op.create_index("idx_card_auth_card", "card_authorizations", ["card_id", "requested_at"])

    op.create_table(
        "card_state",
        sa.Column("card_id", UUID, primary_key=True),
        sa.Column("account_id", UUID, nullable=False),
        sa.Column("last_four", sa.String(length=4), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="INACTIVE"),
        sa.Column("expires_at", TS, nullable=False),
        sa.Column("last_event_seq", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("updated_at", TS, nullable=False),
    )


def downgrade():
    op.drop_table("card_state")
    op.drop_index("idx_card_auth_card", table_name="card_authorizations")
    op.drop_table("card_authorizations")
