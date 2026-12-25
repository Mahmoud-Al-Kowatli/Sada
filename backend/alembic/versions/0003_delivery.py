"""Durable background work and local institution receipts."""

import sqlalchemy as sa
from alembic import op

revision = "0003_delivery"
down_revision = "0002_banking_workflows"


def fields():
    return [
        sa.Column("event_id", sa.Uuid(), primary_key=True),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=False),
    ]


def upgrade():
    existing = sa.inspect(op.get_bind()).get_table_names()
    if "delivery" not in existing:
        op.create_table(
            "delivery",
            *fields(),
            sa.Column("state", sa.String(12), nullable=False, index=True),
            sa.Column("attempts", sa.Integer(), nullable=False),
            sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        )
    if "webhook_receipt" not in existing:
        op.create_table(
            "webhook_receipt", *fields(), sa.Column("received_at", sa.DateTime(timezone=True), nullable=False)
        )


def downgrade():
    op.drop_table("webhook_receipt")
    op.drop_table("delivery")
