"""identity

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-25 23:15:01.026339
"""

from alembic import op
import sqlalchemy as sa


revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:

    op.create_table(
        "permission",
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("name"),
        if_not_exists=True,
    )
    op.create_table(
        "credentials",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("verified", sa.Boolean(), nullable=False),
        sa.Column("totp_secret", sa.Text(), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("last_step", sa.Integer(), nullable=True),
        sa.Column("enrollment_expires", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user.user_id"],
        ),
        sa.PrimaryKeyConstraint("user_id"),
        if_not_exists=True,
    )
    op.create_table(
        "email_challenge",
        sa.Column("digest", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("purpose", sa.String(length=16), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user.user_id"],
        ),
        sa.PrimaryKeyConstraint("digest"),
        if_not_exists=True,
    )
    op.create_index(
        op.f("ix_email_challenge_user_id"), "email_challenge", ["user_id"], unique=False, if_not_exists=True
    )
    op.create_table(
        "role_permission",
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("permission", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["permission"],
            ["permission.name"],
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["role.role_id"],
        ),
        sa.PrimaryKeyConstraint("role_id", "permission"),
        if_not_exists=True,
    )
    op.create_table(
        "security_event",
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("event", sa.String(length=60), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user.user_id"],
        ),
        sa.PrimaryKeyConstraint("event_id"),
        if_not_exists=True,
    )
    op.create_index(
        op.f("ix_security_event_created_at"),
        "security_event",
        ["created_at"],
        unique=False,
        if_not_exists=True,
    )
    op.create_index(
        "ix_security_events", "security_event", ["user_id", "created_at"], unique=False, if_not_exists=True
    )
    op.create_table(
        "user_session",
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("device", sa.String(length=160), nullable=False),
        sa.Column("csrf_hash", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("authenticated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user.user_id"],
        ),
        sa.PrimaryKeyConstraint("session_id"),
        if_not_exists=True,
    )
    op.create_index(
        op.f("ix_user_session_user_id"), "user_session", ["user_id"], unique=False, if_not_exists=True
    )
    op.create_table(
        "refresh_token",
        sa.Column("digest", sa.String(length=64), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["user_session.session_id"],
        ),
        sa.PrimaryKeyConstraint("digest"),
        if_not_exists=True,
    )
    op.create_index(
        op.f("ix_refresh_token_session_id"), "refresh_token", ["session_id"], unique=False, if_not_exists=True
    )
    grants = {
        "CUSTOMER": (
            "accounts.view",
            "transfers.create",
            "transfers.view_own",
            "beneficiaries.manage",
            "tickets.manage",
            "calls.start",
        ),
        "REVIEW_EMPLOYEE": (
            "cases.view",
            "cases.claim",
            "cases.decide",
            "evidence.read",
            "calls.answer",
            "ledger.view",
            "audit.view",
            "settings.view",
        ),
        "SYSTEM_ADMIN": (
            "cases.view",
            "cases.claim",
            "cases.decide",
            "evidence.read",
            "calls.answer",
            "ledger.view",
            "audit.view",
            "settings.view",
            "users.manage",
            "settings.update",
            "ledger.reverse",
            "accounts.freeze",
            "ledger.reconcile",
            "reports.export",
            "security.view",
        ),
    }
    for role, permissions in grants.items():
        for name in permissions:
            op.get_bind().execute(
                sa.text("INSERT INTO permission(name) VALUES(:name) ON CONFLICT DO NOTHING"), {"name": name}
            )
            op.get_bind().execute(
                sa.text(
                    "INSERT INTO role_permission(role_id,permission) SELECT role_id,:name FROM role WHERE role_name=:role ON CONFLICT DO NOTHING"
                ),
                {"name": name, "role": role},
            )


def downgrade() -> None:

    op.drop_index(op.f("ix_refresh_token_session_id"), table_name="refresh_token")
    op.drop_table("refresh_token")
    op.drop_index(op.f("ix_user_session_user_id"), table_name="user_session")
    op.drop_table("user_session")
    op.drop_index("ix_security_events", table_name="security_event")
    op.drop_index(op.f("ix_security_event_created_at"), table_name="security_event")
    op.drop_table("security_event")
    op.drop_table("role_permission")
    op.drop_index(op.f("ix_email_challenge_user_id"), table_name="email_challenge")
    op.drop_table("email_challenge")
    op.drop_table("credentials")
    op.drop_table("permission")
