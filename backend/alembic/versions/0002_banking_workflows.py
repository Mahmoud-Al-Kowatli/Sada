"""Version sessions, bound OTP attempts and typed support instructions."""

import sqlalchemy as sa
from alembic import op

revision = "0002_banking_workflows"
down_revision = "0001_initial"


def columns():
    return {
        "user": [
            sa.Column("contact_phone", sa.String(16)),
            sa.Column("session_version", sa.Integer(), nullable=False, server_default="0"),
        ],
        "otp_challenge": [sa.Column("failed_attempts", sa.Integer(), nullable=False, server_default="0")],
        "support_ticket": [
            sa.Column("requested_phone", sa.String(16)),
            sa.Column("requested_limit", sa.Numeric(18, 2)),
            sa.Column("consent_at", sa.DateTime(timezone=True)),
        ],
    }


def upgrade():
    # 0001 uses live metadata, so fresh installs already have these columns.
    inspector = sa.inspect(op.get_bind())
    for table, fields in columns().items():
        existing = {col["name"] for col in inspector.get_columns(table)}
        for field in fields:
            if field.name not in existing:
                op.add_column(table, field)


def downgrade():
    for table, fields in columns().items():
        for field in fields:
            op.drop_column(table, field.name)
