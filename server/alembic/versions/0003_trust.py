"""Snapshot source trust on each offer; preserve pre-existing SQLite rows."""

import sqlalchemy as sa

from alembic import op

revision = "0003"
down_revision = "0002"

TABLES = ("sources", "quotes", "relay_quotes")


def upgrade():
    # Keep CHECKs inline so SQLite can ADD/DROP without rebuilding referenced tables.
    for table in TABLES:
        op.add_column(
            table,
            sa.Column(
                "trust_tier",
                sa.Text,
                sa.CheckConstraint("trust_tier IN ('T1', 'T2', 'T3', 'T4', 'T5')"),
                nullable=False,
                server_default="T2",
            ),
        )
        op.add_column(
            table,
            sa.Column(
                "price_type",
                sa.Text,
                sa.CheckConstraint(
                    "price_type IN ('official', 'guest_display', 'reference')"
                ),
                nullable=False,
                server_default="official",
            ),
        )


def downgrade():
    for table in reversed(TABLES):
        op.drop_column(table, "price_type")
        op.drop_column(table, "trust_tier")
