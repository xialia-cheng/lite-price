"""Persist trusted comparison prices and relay eligibility."""

import sqlalchemy as sa

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade():
    op.add_column("quotes", sa.Column("baseline_cents", sa.Integer))
    op.add_column(
        "relay_quotes",
        sa.Column("rankable", sa.Integer, nullable=False, server_default="0"),
    )
    op.add_column("official_prices", sa.Column("input_per_m", sa.Numeric(20, 8)))
    op.add_column("collector_runs", sa.Column("quality", sa.JSON))


def downgrade():
    for table, name in [
        ("collector_runs", "quality"),
        ("official_prices", "input_per_m"),
        ("relay_quotes", "rankable"),
        ("quotes", "baseline_cents"),
    ]:
        op.drop_column(table, name)
