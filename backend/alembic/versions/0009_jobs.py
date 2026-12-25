"""Delivery recovery and worker liveness."""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"


def upgrade():
    inspector = sa.inspect(op.get_bind())
    columns = {c["name"] for c in inspector.get_columns("delivery")}
    for col in [
        sa.Column("retries", sa.Integer(), server_default="0", nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True)),
        sa.Column("failure", sa.String(40)),
    ]:
        if col.name not in columns:
            op.add_column("delivery", col)
    if not inspector.has_table("worker_heartbeat"):
        op.create_table(
            "worker_heartbeat",
            sa.Column("worker_id", sa.Uuid(), primary_key=True),
            sa.Column("seen_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("mode", sa.String(16), nullable=False),
        )
    op.execute("INSERT INTO permission (name) VALUES ('jobs.manage') ON CONFLICT DO NOTHING")
    op.execute(
        "INSERT INTO role_permission(role_id,permission) SELECT role_id,'jobs.manage' FROM role WHERE role_name='SYSTEM_ADMIN' ON CONFLICT DO NOTHING"
    )


def downgrade():
    op.execute("DELETE FROM role_permission WHERE permission='jobs.manage'")
    op.execute("DELETE FROM permission WHERE name='jobs.manage'")
    op.drop_table("worker_heartbeat")
    for col in ("retries", "updated_at", "failure"):
        op.drop_column("delivery", col)
