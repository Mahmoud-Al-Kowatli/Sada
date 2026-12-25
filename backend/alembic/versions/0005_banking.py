"""banking

Revision ID: 0005
Revises: 0004_assessment_link
Create Date: 2026-12-25 23:10:40.437974
"""

from alembic import op
import sqlalchemy as sa


revision = "0005"
down_revision = "0004_assessment_link"
branch_labels = None
depends_on = None


def upgrade() -> None:

    op.create_table(
        "reconciliation_run",
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("accounts_checked", sa.Integer(), nullable=False),
        sa.Column("postings_checked", sa.Integer(), nullable=False),
        sa.Column("issue_count", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["user.user_id"],
        ),
        sa.PrimaryKeyConstraint("run_id"),
        if_not_exists=True,
    )
    op.create_index(
        op.f("ix_reconciliation_run_created_at"),
        "reconciliation_run",
        ["created_at"],
        unique=False,
        if_not_exists=True,
    )
    op.create_table(
        "beneficiary",
        sa.Column("beneficiary_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("nickname", sa.String(length=80), nullable=False),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["bank_account.account_id"],
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["user.user_id"],
        ),
        sa.PrimaryKeyConstraint("beneficiary_id"),
        sa.UniqueConstraint("customer_id", "account_id", name="uq_saved_destination"),
        if_not_exists=True,
    )
    op.create_table(
        "opening_balance",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("total", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("frozen", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("origin", sa.String(length=20), nullable=False),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["bank_account.account_id"],
        ),
        sa.PrimaryKeyConstraint("account_id"),
        if_not_exists=True,
    )
    op.create_table(
        "reconciliation_issue",
        sa.Column("issue_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("expected", sa.String(length=100), nullable=False),
        sa.Column("actual", sa.String(length=100), nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["reconciliation_run.run_id"],
        ),
        sa.PrimaryKeyConstraint("issue_id"),
        if_not_exists=True,
    )
    op.create_index(
        op.f("ix_reconciliation_issue_run_id"),
        "reconciliation_issue",
        ["run_id"],
        unique=False,
        if_not_exists=True,
    )
    op.create_table(
        "idempotency_record",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(length=128), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("response", sa.Text(), nullable=True),
        sa.Column("transfer_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["transfer_id"],
            ["transfer.transfer_id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user.user_id"],
        ),
        sa.PrimaryKeyConstraint("user_id", "key"),
        sa.UniqueConstraint("transfer_id"),
        if_not_exists=True,
    )
    op.create_index(
        "ix_audit_subject_time", "audit_log", ["entity_id", "created_at"], unique=False, if_not_exists=True
    )
    op.create_index("ix_delivery_due", "delivery", ["state", "due_at"], unique=False, if_not_exists=True)
    op.create_index(
        "ix_ledger_history", "ledger_entry", ["account_id", "created_at"], unique=False, if_not_exists=True
    )
    op.create_index(
        "ix_ledger_posted",
        "ledger_transaction",
        ["posted_at", "ledger_tx_id"],
        unique=False,
        if_not_exists=True,
    )
    op.create_index(
        "uq_posted_transfer", "ledger_transaction", ["transfer_id"], unique=True, if_not_exists=True
    )
    op.create_index(
        "ix_case_queue", "review_case", ["status", "created_at"], unique=False, if_not_exists=True
    )
    op.create_index("uq_review_ticket", "review_case", ["ticket_id"], unique=True, if_not_exists=True)
    op.create_index("uq_review_transfer", "review_case", ["transfer_id"], unique=True, if_not_exists=True)
    op.create_index(
        "ix_ticket_owner_time",
        "support_ticket",
        ["customer_id", "created_at"],
        unique=False,
        if_not_exists=True,
    )
    op.create_index(
        "ix_transfer_actor_time", "transfer", ["initiated_by", "created_at"], unique=False, if_not_exists=True
    )
    op.create_index(
        "ix_transfer_dest_time",
        "transfer",
        ["destination_account_id", "created_at", "transfer_id"],
        unique=False,
        if_not_exists=True,
    )
    op.create_index(
        "ix_transfer_source_time",
        "transfer",
        ["source_account_id", "created_at", "transfer_id"],
        unique=False,
        if_not_exists=True,
    )
    # Revision 0001 uses current metadata on fresh installs. Only baseline existing accounts once.
    op.execute("""
        INSERT INTO opening_balance (account_id,total,frozen,origin)
        SELECT a.account_id, ROUND(a.available_balance+a.frozen_balance-COALESCE(m.change,0),2),
               ROUND(a.frozen_balance-COALESCE(h.held,0),2),'INFERRED'
        FROM bank_account a
        LEFT JOIN (
            SELECT e.account_id, SUM(CASE WHEN entry_type='DEBIT' THEN -amount ELSE amount END) AS change
            FROM ledger_entry e JOIN ledger_transaction t ON t.ledger_tx_id=e.ledger_tx_id
            WHERE t.status='POSTED' GROUP BY e.account_id
        ) m ON m.account_id=a.account_id
        LEFT JOIN (
            SELECT source_account_id,SUM(amount) AS held FROM transfer WHERE status='HELD' GROUP BY source_account_id
        ) h ON h.source_account_id=a.account_id
        WHERE NOT EXISTS (SELECT 1 FROM opening_balance ob WHERE ob.account_id=a.account_id)
    """)


def downgrade() -> None:

    op.drop_index("ix_transfer_source_time", table_name="transfer")
    op.drop_index("ix_transfer_dest_time", table_name="transfer")
    op.drop_index("ix_transfer_actor_time", table_name="transfer")
    op.drop_index("ix_ticket_owner_time", table_name="support_ticket")
    op.drop_index("uq_review_transfer", table_name="review_case")
    op.drop_index("uq_review_ticket", table_name="review_case")
    op.drop_index("ix_case_queue", table_name="review_case")
    op.drop_index("uq_posted_transfer", table_name="ledger_transaction")
    op.drop_index("ix_ledger_posted", table_name="ledger_transaction")
    op.drop_index("ix_ledger_history", table_name="ledger_entry")
    op.drop_index("ix_delivery_due", table_name="delivery")
    op.drop_index("ix_audit_subject_time", table_name="audit_log")
    op.drop_table("idempotency_record")
    op.drop_index(op.f("ix_reconciliation_issue_run_id"), table_name="reconciliation_issue")
    op.drop_table("reconciliation_issue")
    op.drop_table("opening_balance")
    op.drop_table("beneficiary")
    op.drop_index(op.f("ix_reconciliation_run_created_at"), table_name="reconciliation_run")
    op.drop_table("reconciliation_run")
