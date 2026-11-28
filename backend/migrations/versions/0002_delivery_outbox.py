"""Add durable delivery publication obligations."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "delivery_outbox",
        sa.Column(
            "delivery_id", sa.Uuid(), sa.ForeignKey("deliveries.id"), primary_key=True
        ),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("first_sequence", sa.Integer(), nullable=False),
        sa.Column(
            "available_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("sequence > 0", name="ck_delivery_outbox_sequence"),
    )
    op.create_index(
        "ix_delivery_outbox_pending",
        "delivery_outbox",
        ["available_at", "delivery_id"],
        postgresql_where=sa.text("published_at IS NULL"),
    )


def downgrade():
    op.drop_table("delivery_outbox")
