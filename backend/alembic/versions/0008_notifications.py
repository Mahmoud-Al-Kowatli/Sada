"""Durable recipient inbox. Existing banking tables are unchanged."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 0001 creates live metadata on a fresh installation.
    if sa.inspect(op.get_bind()).has_table("notification"):
        return
    op.create_table(
        "notification",
        sa.Column("notification_id", sa.Uuid(), primary_key=True),
        sa.Column("recipient_id", sa.Uuid(), sa.ForeignKey("user.user_id"), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(40), nullable=False),
        sa.Column("category", sa.String(16), nullable=False),
        sa.Column("priority", sa.String(16), nullable=False),
        sa.Column("resource_type", sa.String(16), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("permission", sa.String(64)),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("recipient_id", "event_id", name="uq_notice_event"),
        sa.CheckConstraint(
            "category IN ('financial','support','security','system')", name="ck_notice_category"
        ),
        sa.CheckConstraint("priority IN ('normal','important','urgent')", name="ck_notice_priority"),
        sa.CheckConstraint(
            "resource_type IN ('transfer','account','ticket','profile','case','calls','reconciliation','delivery','assessment')",
            name="ck_notice_resource",
        ),
    )
    columns = ["recipient_id", "created_at", "notification_id"]
    op.create_index("ix_notice_time", "notification", columns)
    unread = sa.text("read_at IS NULL")
    op.create_index("ix_notice_unread", "notification", columns, postgresql_where=unread, sqlite_where=unread)


def downgrade() -> None:
    op.drop_table("notification")
