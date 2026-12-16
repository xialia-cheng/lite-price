"""Cache advisory title reviews independently of official product bindings."""

import sqlalchemy as sa

from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade():
    op.create_table(
        "ai_review_cache",
        sa.Column("content_hash", sa.Text, primary_key=True),
        sa.Column("verdict", sa.Text, nullable=False),
        sa.CheckConstraint("verdict IN ('accept', 'reject', 'review')"),
        sa.Column("suggested_spu_key", sa.Text),
        sa.Column("category", sa.Text),
        sa.Column("reason", sa.Text, nullable=False),
        sa.Column("reviewed_at", sa.Integer, nullable=False),
    )


def downgrade():
    op.drop_table("ai_review_cache")
