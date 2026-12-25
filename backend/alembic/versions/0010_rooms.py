"""Shared live support membership. No SDP or audio storage."""

from alembic import op
import sqlalchemy as sa

revision = "0010"
down_revision = "0009"


def upgrade():
    if sa.inspect(op.get_bind()).has_table("support_room"):
        return
    op.create_table(
        "support_room",
        sa.Column("room_id", sa.Uuid(), primary_key=True),
        sa.Column("customer", sa.Uuid(), sa.ForeignKey("user.user_id"), nullable=False, index=True),
        sa.Column("agent", sa.Uuid(), sa.ForeignKey("user.user_id"), index=True),
        sa.Column("customer_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("agent_until", sa.DateTime(timezone=True)),
        sa.Column("ended", sa.Boolean(), nullable=False),
        sa.Column("monitor", sa.Uuid()),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("scored_at", sa.DateTime(timezone=True)),
        sa.Column("score", sa.JSON()),
    )


def downgrade():
    op.drop_table("support_room")
