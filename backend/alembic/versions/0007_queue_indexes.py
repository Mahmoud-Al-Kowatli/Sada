"""Index paginated review and manual submission queues."""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_case_all_time", "review_case", ["created_at", "case_id"], if_not_exists=True)
    op.create_index(
        "ix_ticket_submission", "support_ticket", ["status", "created_at", "ticket_id"], if_not_exists=True
    )


def downgrade() -> None:
    op.drop_index("ix_ticket_submission", table_name="support_ticket")
    op.drop_index("ix_case_all_time", table_name="review_case")
