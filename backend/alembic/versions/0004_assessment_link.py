"""Store the AI assessment reference separately from the local key."""

import sqlalchemy as sa
from alembic import op

revision = "0004_assessment_link"
down_revision = "0003_delivery"


def upgrade():
    existing = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("audio_assessment")}
    if "external_id" not in existing:
        op.add_column("audio_assessment", sa.Column("external_id", sa.Uuid()))
    if "window_index" not in existing:
        op.add_column("audio_assessment", sa.Column("window_index", sa.Integer()))


def downgrade():
    op.drop_column("audio_assessment", "window_index")
    op.drop_column("audio_assessment", "external_id")
