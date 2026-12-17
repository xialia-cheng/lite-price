"""Add reversible quote risk metadata and an isolated shadow-review ledger.

Previously overwritten raw titles cannot be restored. Rollback discards shadow
observations but preserves all pre-existing quote rows, constraints and indexes.
"""

from sqlalchemy import REAL, CheckConstraint, Column, Integer, Text

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # render_as_batch=True belongs to the Alembic context (see env.py).
    # Native SQLite ALTER avoids losing pre-existing unnamed CHECK constraints.
    with op.batch_alter_table("quotes", recreate="never") as batch_op:
        batch_op.add_column(
            Column(
                "risk_level",
                Text,
                CheckConstraint("risk_level IN ('green','yellow','orange','red')"),
                nullable=False,
                server_default="yellow",
            )
        )
        batch_op.add_column(
            Column(
                "tier",
                Text,
                CheckConstraint(
                    "tier IN ('tier1','tier2','tier3') AND (tier != 'tier3' OR source_url IS NULL)"
                ),
                nullable=False,
                server_default="tier2",
            )
        )
        batch_op.add_column(
            Column("risk_notices_json", Text, nullable=False, server_default="[]")
        )
        batch_op.add_column(Column("price_anomaly_pct", REAL))
        batch_op.add_column(
            Column(
                "price_anchor_source",
                Text,
                CheckConstraint(
                    "price_anchor_source IN ('official_t1','tier1_median_7d','official_fx_krw')"
                ),
            )
        )
        batch_op.add_column(
            Column(
                "ai_reviewed",
                Integer,
                CheckConstraint("ai_reviewed IN (0,1)"),
                nullable=False,
                server_default="0",
            )
        )
        batch_op.add_column(
            Column(
                "redaction_applied",
                Integer,
                CheckConstraint("redaction_applied IN (0,1)"),
                nullable=False,
                server_default="0",
            )
        )
        batch_op.add_column(Column("raw_currency", Text))
        batch_op.add_column(Column("fx_meta_json", Text))
    op.execute(
        """UPDATE quotes SET ai_reviewed = 1 WHERE EXISTS (
            SELECT 1 FROM json_each(CASE WHEN json_valid(risk_flags)
                THEN risk_flags ELSE '[]' END) WHERE value = 'ai_reviewed'
        )"""
    )
    op.create_table(
        "ai_shadow_reviews",
        Column("id", Integer, primary_key=True),
        Column("raw_id", Integer),
        Column("quote_id", Integer),
        Column("source_id", Integer, nullable=False),
        Column("input_scope", Text, nullable=False),
        CheckConstraint("input_scope IN ('unmatched','delivery_unknown')"),
        Column("redaction_applied", Integer, nullable=False, server_default="1"),
        CheckConstraint("redaction_applied = 1"),
        Column("rule_risk_level", Text, nullable=False),
        CheckConstraint("rule_risk_level IN ('green','yellow','orange','red')"),
        Column("rule_tier", Text, nullable=False),
        CheckConstraint("rule_tier IN ('tier1','tier2','tier3')"),
        Column("ai_suggested_risk_level", Text),
        CheckConstraint("ai_suggested_risk_level IN ('green','yellow','orange','red')"),
        Column("ai_suggested_tier", Text),
        CheckConstraint("ai_suggested_tier IN ('tier1','tier2','tier3')"),
        Column("ai_risk_notices_json", Text, nullable=False, server_default="[]"),
        Column("ai_delivery", Text),
        CheckConstraint("ai_delivery IN ('direct','cdk','unknown')"),
        Column("ai_confidence", REAL),
        CheckConstraint("ai_confidence BETWEEN 0 AND 1"),
        Column("ai_reasoning", Text),
        Column("rule_vetoed", Integer, nullable=False, server_default="0"),
        CheckConstraint("rule_vetoed IN (0,1)"),
        CheckConstraint(
            "rule_tier = CASE rule_risk_level WHEN 'green' THEN 'tier1' "
            "WHEN 'yellow' THEN 'tier2' ELSE 'tier3' END"
        ),
        CheckConstraint(
            "(ai_suggested_tier IS NULL AND ai_suggested_risk_level IS NULL) OR "
            "(ai_suggested_tier IS NOT NULL AND ai_suggested_risk_level IS NOT NULL AND "
            "ai_suggested_tier = CASE ai_suggested_risk_level WHEN 'green' THEN 'tier1' "
            "WHEN 'yellow' THEN 'tier2' ELSE 'tier3' END)"
        ),
        CheckConstraint(
            "rule_vetoed = 1 OR ai_suggested_tier IS NULL OR "
            "(ai_suggested_tier >= rule_tier AND (rule_risk_level != 'red' "
            "OR ai_suggested_risk_level = 'red'))"
        ),
        Column("veto_reason", Text),
        Column("raw_response_json", Text, nullable=False),
        Column("model_name", Text),
        Column("human_audit_label", Text),
        CheckConstraint(
            "human_audit_label IN ('agree','false_negative_high_risk','false_positive','uncertain')"
        ),
        Column("created_at", Text, nullable=False),
        sqlite_autoincrement=True,
    )
    op.create_index(
        "idx_ai_shadow_reviews_created_at", "ai_shadow_reviews", ["created_at"]
    )
    op.create_index(
        "idx_ai_shadow_reviews_scope_veto",
        "ai_shadow_reviews",
        ["input_scope", "rule_vetoed"],
    )
    op.create_index(
        "idx_ai_shadow_reviews_raw", "ai_shadow_reviews", ["raw_id", "created_at"]
    )
    op.create_index(
        "idx_ai_shadow_reviews_quote", "ai_shadow_reviews", ["quote_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_table("ai_shadow_reviews")
    with op.batch_alter_table("quotes", recreate="never") as batch_op:
        batch_op.drop_column("fx_meta_json")
        batch_op.drop_column("raw_currency")
        batch_op.drop_column("redaction_applied")
        batch_op.drop_column("ai_reviewed")
        batch_op.drop_column("price_anchor_source")
        batch_op.drop_column("price_anomaly_pct")
        batch_op.drop_column("risk_notices_json")
        batch_op.drop_column("tier")
        batch_op.drop_column("risk_level")
