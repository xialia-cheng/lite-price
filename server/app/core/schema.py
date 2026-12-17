from sqlalchemy import (
    JSON,
    REAL,
    CheckConstraint,
    Column,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    Table,
    Text,
    UniqueConstraint,
)

metadata = MetaData()
invite_codes = Table(
    "invite_codes",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("code_hash", Text, nullable=False),
    Column("max_uses", Integer, nullable=False, server_default="1"),
    Column("used_count", Integer, nullable=False, server_default="0"),
    Column("expires_at", Integer, nullable=False),
    Column("created_by", Text, nullable=False),
    Column("revoked", Integer, nullable=False, server_default="0"),
    CheckConstraint("revoked IN (0,1)"),
    Column("created_at", Integer, nullable=False),
    UniqueConstraint(*["code_hash"]),
    CheckConstraint("used_count BETWEEN 0 AND max_uses AND max_uses > 0"),
)
users = Table(
    "users",
    metadata,
    Column("id", Text, primary_key=True),
    Column("email", Text, nullable=False),
    Column("password_hash", Text, nullable=False),
    Column("role", Text, nullable=False),
    CheckConstraint("role IN ('admin', 'user')"),
    Column("status", Text, nullable=False, server_default="active"),
    CheckConstraint("status IN ('active', 'disabled', 'deleted')"),
    Column("invite_code_id", Integer, ForeignKey("invite_codes.id")),
    Column("token_version", Integer, nullable=False, server_default="0"),
    Column("created_at", Integer, nullable=False),
    Column(
        "last_login_at",
        Integer,
    ),
    Column("failures", Integer, nullable=False, server_default="0"),
    Column("locked_until", Integer, nullable=False, server_default="0"),
    UniqueConstraint(*["email"]),
)
reset_codes = Table(
    "reset_codes",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("email", Text, nullable=False),
    Column("code_hash", Text, nullable=False),
    Column("expires_at", Integer, nullable=False),
    Column("attempts", Integer, nullable=False, server_default="0"),
    Column("used", Integer, nullable=False, server_default="0"),
    CheckConstraint("used IN (0,1)"),
    Column("created_at", Integer, nullable=False),
    Column("ip", Text, nullable=False),
    Index("ix_reset_codes_email_created_at", *["email", "created_at"]),
    Index("ix_reset_codes_ip_created_at", *["ip", "created_at"]),
)
register_codes = Table(
    "register_codes",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("email", Text, nullable=False),
    Column("code_hash", Text, nullable=False),
    Column("expires_at", Integer, nullable=False),
    Column("attempts", Integer, nullable=False, server_default="0"),
    Column("used", Integer, nullable=False, server_default="0"),
    CheckConstraint("used IN (0,1)"),
    Column("created_at", Integer, nullable=False),
    Column("ip", Text, nullable=False),
    Index("ix_register_codes_email_created_at", *["email", "created_at"]),
    Index("ix_register_codes_ip_created_at", *["ip", "created_at"]),
)
login_attempts = Table(
    "login_attempts",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("email_hash", Text, nullable=False),
    Column("ip", Text, nullable=False),
    Column("success", Integer, nullable=False),
    CheckConstraint("success IN (0,1)"),
    Column("created_at", Integer, nullable=False),
    Index("ix_login_attempts_ip_created_at", *["ip", "created_at"]),
)
profiles = Table(
    "profiles",
    metadata,
    Column("user_id", Text, ForeignKey("users.id"), primary_key=True),
    Column("is_student", Integer, nullable=False),
    CheckConstraint("is_student IN (0,1)"),
    Column("credentials", JSON, nullable=False),
    Column("payment_methods", JSON, nullable=False),
    Column(
        "monthly_budget_cents", Integer, CheckConstraint("monthly_budget_cents >= 0")
    ),
    Column("region", Text, nullable=False),
    Column("has_passport", Integer, nullable=False),
    CheckConstraint("has_passport IN (0,1)"),
    Column("updated_at", Integer, nullable=False),
)
favorites = Table(
    "favorites",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("user_id", Text, ForeignKey("users.id"), nullable=False),
    Column("target_type", Text, nullable=False),
    CheckConstraint("target_type IN ('spu', 'source', 'merchant')"),
    Column("target_id", Text, nullable=False),
    Column("target_price_cents", Integer, CheckConstraint("target_price_cents >= 0")),
    Column("created_at", Integer, nullable=False),
    UniqueConstraint(*["user_id", "target_type", "target_id"]),
)
categories = Table(
    "categories",
    metadata,
    Column("key", Text, primary_key=True),
    Column("parent_key", Text, ForeignKey("categories.key")),
    Column("name", Text, nullable=False),
    Column("price_basis", Text, nullable=False),
    Column("spec_schema", JSON, nullable=False),
    Column("enabled", Integer, nullable=False),
    CheckConstraint("enabled IN (0,1)"),
)
spu = Table(
    "spu",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("category_key", Text, ForeignKey("categories.key"), nullable=False),
    Column("name", Text, nullable=False),
    Column("spec", JSON, nullable=False),
    Column("risk_level", Text, nullable=False),
    CheckConstraint("risk_level IN ('normal', 'high')"),
    Column("is_standard", Integer, nullable=False),
    CheckConstraint("is_standard IN (0,1)"),
    Column("status", Text, nullable=False),
    CheckConstraint("status IN ('active', 'archived')"),
    Column("created_at", Integer, nullable=False),
    Column("updated_at", Integer, nullable=False),
)
ledger = Table(
    "ledger",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("user_id", Text, ForeignKey("users.id"), nullable=False),
    Column("spu_id", Integer, ForeignKey("spu.id")),
    Column("title", Text, nullable=False),
    Column("merchant", Text, nullable=False),
    Column("paid_cents", Integer, nullable=False),
    CheckConstraint("paid_cents >= 0"),
    Column("list_price_cents", Integer, CheckConstraint("list_price_cents >= 0")),
    Column(
        "warranty_until",
        Integer,
    ),
    Column(
        "expires_at",
        Integer,
    ),
    Column(
        "order_no",
        Text,
    ),
    Column(
        "note",
        Text,
    ),
    Column("status", Text, nullable=False),
    CheckConstraint("status IN ('active', 'expired', 'failed', 'refunded')"),
    Column("created_at", Integer, nullable=False),
    Index("ix_ledger_user_id_expires_at", *["user_id", "expires_at"]),
)
merchant_notes = Table(
    "merchant_notes",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("user_id", Text, ForeignKey("users.id"), nullable=False),
    Column("merchant_key", Text, nullable=False),
    Column("label", Text, nullable=False),
    CheckConstraint("label IN ('trusted', 'backup', 'blacklist')"),
    Column(
        "note",
        Text,
    ),
    Column("updated_at", Integer, nullable=False),
    UniqueConstraint(*["user_id", "merchant_key"]),
)
sources = Table(
    "sources",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("key", Text, nullable=False),
    Column("type", Text, nullable=False),
    CheckConstraint(
        "type IN ('open_data', 'new_api', 'sub2api', 'kawang', 'affiliate', 'manual')"
    ),
    Column("name", Text, nullable=False),
    Column("base_url", Text, nullable=False),
    Column("health", Text, nullable=False),
    CheckConstraint("health IN ('healthy', 'degraded', 'down', 'disabled')"),
    Column("consecutive_failures", Integer, nullable=False, server_default="0"),
    Column(
        "last_ok_at",
        Integer,
    ),
    Column(
        "last_error",
        Text,
    ),
    Column(
        "license_note",
        Text,
    ),
    Column(
        "attribution",
        Text,
    ),
    Column("schedule_tier", Text, nullable=False),
    Column("enabled", Integer, nullable=False),
    CheckConstraint("enabled IN (0,1)"),
)
sources.append_constraint(UniqueConstraint("key"))
raw_offers = Table(
    "raw_offers",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("source_id", Integer, ForeignKey("sources.id"), nullable=False),
    Column(
        "raw_id",
        Text,
    ),
    Column("raw_title", Text, nullable=False),
    Column("raw_price_cents", Integer, CheckConstraint("raw_price_cents >= 0")),
    Column("raw_payload", JSON, nullable=False),
    Column("truncated", Integer, nullable=False, server_default="0"),
    CheckConstraint("truncated IN (0,1)"),
    Column("payload_hash", Text, nullable=False),
    Column("fetched_at", Integer, nullable=False),
    Column("normalize_status", Text, nullable=False),
    CheckConstraint(
        "normalize_status IN ('pending', 'matched', 'unmatched', 'rejected')"
    ),
    Column("spu_id", Integer, ForeignKey("spu.id")),
    Index("ix_raw_offers_source_id_fetched_at", *["source_id", "fetched_at"]),
    Index("ix_raw_offers_normalize_status", *["normalize_status"]),
    Index("ix_raw_offers_payload_hash", *["payload_hash"]),
    CheckConstraint("length(CAST(raw_payload AS BLOB)) <= 16384"),
)
quotes = Table(
    "quotes",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("spu_id", Integer, ForeignKey("spu.id"), nullable=False),
    Column("source_id", Integer, ForeignKey("sources.id"), nullable=False),
    Column("merchant_key", Text, nullable=False),
    Column("merchant_name", Text, nullable=False),
    Column("spec_fingerprint", Text, nullable=False),
    Column("delivery", Text, nullable=False),
    Column(
        "warranty_days",
        Integer,
    ),
    Column("price_cents", Integer, nullable=False),
    CheckConstraint("price_cents >= 0"),
    Column("fee_cents", Integer, nullable=False, server_default="0"),
    CheckConstraint("fee_cents >= 0"),
    Column("shipping_cents", Integer, nullable=False, server_default="0"),
    CheckConstraint("shipping_cents >= 0"),
    Column(
        "tax_note",
        Text,
    ),
    Column(
        "coupon_note",
        Text,
    ),
    Column(
        "usdt_price",
        Text,
    ),
    Column("total_cents", Integer, nullable=False),
    CheckConstraint("total_cents >= 0"),
    Column("unit_price_cents", Integer, CheckConstraint("unit_price_cents >= 0")),
    Column(
        "unit_basis",
        Text,
    ),
    Column("stock_status", Text, nullable=False),
    CheckConstraint("stock_status IN ('in_stock', 'out_of_stock', 'unknown')"),
    Column("spec_match", Text, nullable=False),
    CheckConstraint("spec_match IN ('exact', 'variant', 'nonstandard')"),
    Column("risk_flags", JSON, nullable=False),
    Column("sponsored", Integer, nullable=False, server_default="0"),
    CheckConstraint("sponsored IN (0,1)"),
    Column("self_operated", Integer, nullable=False, server_default="0"),
    CheckConstraint("self_operated IN (0,1)"),
    Column(
        "source_url",
        Text,
    ),
    Column("collected_at", Integer, nullable=False),
    Column("verified_at", Integer, nullable=False),
    Column("ttl_expires_at", Integer, nullable=False),
    Column("is_outlier", Integer, nullable=False, server_default="0"),
    CheckConstraint("is_outlier IN (0,1)"),
    Column("updated_at", Integer, nullable=False),
    UniqueConstraint(*["spu_id", "source_id", "merchant_key", "spec_fingerprint"]),
    Column(
        "risk_level",
        Text,
        CheckConstraint("risk_level IN ('green','yellow','orange','red')"),
        nullable=False,
        server_default="yellow",
    ),
    Column(
        "tier",
        Text,
        CheckConstraint(
            "tier IN ('tier1','tier2','tier3') AND (tier != 'tier3' OR source_url IS NULL)"
        ),
        nullable=False,
        server_default="tier2",
    ),
    Column("risk_notices_json", Text, nullable=False, server_default="[]"),
    Column("price_anomaly_pct", REAL),
    Column(
        "price_anchor_source",
        Text,
        CheckConstraint(
            "price_anchor_source IN ('official_t1','tier1_median_7d','official_fx_krw')"
        ),
    ),
    Column(
        "ai_reviewed",
        Integer,
        CheckConstraint("ai_reviewed IN (0,1)"),
        nullable=False,
        server_default="0",
    ),
    Column(
        "redaction_applied",
        Integer,
        CheckConstraint("redaction_applied IN (0,1)"),
        nullable=False,
        server_default="0",
    ),
    Column("raw_currency", Text),
    Column("fx_meta_json", Text),
    Index("ix_quotes_spu_id_total_cents", *["spu_id", "total_cents"]),
    Index(
        "ix_quotes_spu_id_stock_status_ttl_expires_at",
        *["spu_id", "stock_status", "ttl_expires_at"],
    ),
    Index("ix_quotes_source_id", *["source_id"]),
)
relay_quotes = Table(
    "relay_quotes",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("source_id", Integer, ForeignKey("sources.id"), nullable=False),
    Column("site_name", Text, nullable=False),
    Column("recharge_price", Numeric(20, 8), nullable=False),
    Column("recharge_verified", Integer, nullable=False),
    CheckConstraint("recharge_verified IN (0,1)"),
    Column("group_name", Text, nullable=False),
    Column("group_ratio", Numeric(20, 8), nullable=False),
    Column("model_key", Text, nullable=False),
    Column("model_ratio", Numeric(20, 8), nullable=False),
    Column("completion_ratio", Numeric(20, 8), nullable=False),
    Column(
        "cache_ratio",
        Numeric(20, 8),
    ),
    Column(
        "input_cny_per_m",
        Numeric(20, 8),
    ),
    Column(
        "output_cny_per_m",
        Numeric(20, 8),
    ),
    Column(
        "cache_cny_per_m",
        Numeric(20, 8),
    ),
    Column("effective_ratio", Numeric(20, 8), nullable=False),
    Column(
        "availability",
        Numeric(20, 8),
    ),
    Column("collected_at", Integer, nullable=False),
    Column("ttl_expires_at", Integer, nullable=False),
    Column("sponsored", Integer, nullable=False, server_default="0"),
    CheckConstraint("sponsored IN (0,1)"),
    Column("self_operated", Integer, nullable=False, server_default="0"),
    CheckConstraint("self_operated IN (0,1)"),
    Index(
        "ix_relay_quotes_model_key_effective_ratio", *["model_key", "effective_ratio"]
    ),
    Index("ix_relay_quotes_source_id", *["source_id"]),
)
official_prices = Table(
    "official_prices",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("product_key", Text, nullable=False),
    Column("channel", Text, nullable=False),
    CheckConstraint("channel IN ('official', 'app_store', 'api')"),
    Column("region", Text, nullable=False),
    Column("currency", Text, nullable=False),
    Column("price_minor", Integer, nullable=False),
    Column("price_cny_cents", Integer, CheckConstraint("price_cny_cents >= 0")),
    Column(
        "fx_rate",
        Numeric(20, 8),
    ),
    Column(
        "fx_date",
        Integer,
    ),
    Column("tax_included", Integer, CheckConstraint("tax_included IN (0,1)")),
    Column("is_estimated", Integer, nullable=False),
    CheckConstraint("is_estimated IN (0,1)"),
    Column("source_id", Integer, ForeignKey("sources.id"), nullable=False),
    Column("checked_at", Integer, nullable=False),
)
price_history = Table(
    "price_history",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("spu_id", Integer, ForeignKey("spu.id"), nullable=False),
    Column("source_id", Integer, ForeignKey("sources.id"), nullable=False),
    Column("merchant_key", Text, nullable=False),
    Column("total_cents", Integer, nullable=False),
    CheckConstraint("total_cents >= 0"),
    Column("stock_status", Text, nullable=False),
    CheckConstraint("stock_status IN ('in_stock', 'out_of_stock', 'unknown')"),
    Column("recorded_at", Integer, nullable=False),
    Index("ix_price_history_spu_id_recorded_at", *["spu_id", "recorded_at"]),
)
spu_daily_stats = Table(
    "spu_daily_stats",
    metadata,
    Column("spu_id", Integer, ForeignKey("spu.id"), primary_key=True),
    Column("date", Text, primary_key=True),
    Column("lowest_cents", Integer, CheckConstraint("lowest_cents >= 0")),
    Column("median_cents", Integer, CheckConstraint("median_cents >= 0")),
    Column("avg_cents", Integer, CheckConstraint("avg_cents >= 0")),
    Column("channel_count", Integer, nullable=False),
)
collector_runs = Table(
    "collector_runs",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("source_id", Integer, ForeignKey("sources.id"), nullable=False),
    Column("started_at", Integer, nullable=False),
    Column(
        "finished_at",
        Integer,
    ),
    Column("status", Text, nullable=False),
    CheckConstraint("status IN ('ok', 'partial', 'failed')"),
    Column("fetched_count", Integer, nullable=False),
    Column("matched_count", Integer, nullable=False),
    Column(
        "error_summary",
        Text,
    ),
    Index("ix_collector_runs_started_at", *["started_at"]),
)
audit_log = Table(
    "audit_log",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("user_id", Text, ForeignKey("users.id")),
    Column("action", Text, nullable=False),
    Column(
        "detail",
        Text,
    ),
    Column("ip", Text, nullable=False),
    Column("created_at", Integer, nullable=False),
    Index("ix_audit_log_created_at", *["created_at"]),
)
app_meta = Table(
    "app_meta",
    metadata,
    Column("key", Text, primary_key=True),
    Column("value", Text, nullable=False),
)

quotes.append_column(Column("baseline_cents", Integer))
relay_quotes.append_column(
    Column("rankable", Integer, nullable=False, server_default="0")
)
official_prices.append_column(Column("input_per_m", Numeric(20, 8)))
collector_runs.append_column(Column("quality", JSON))

for table in (sources, quotes, relay_quotes):
    table.append_column(
        Column(
            "trust_tier",
            Text,
            CheckConstraint("trust_tier IN ('T1', 'T2', 'T3', 'T4', 'T5')"),
            nullable=False,
            server_default="T2",
        )
    )
    table.append_column(
        Column(
            "price_type",
            Text,
            CheckConstraint("price_type IN ('official', 'guest_display', 'reference')"),
            nullable=False,
            server_default="official",
        )
    )

life_deals = Table(
    "life_deals",
    metadata,
    Column("id", Text, primary_key=True),
    Column("source_id", Integer, ForeignKey("sources.id"), nullable=False),
    Column("title", Text, nullable=False),
    Column("source_url", Text, nullable=False),
    Column("published_at", Integer, nullable=False),
    Column("expires_at", Integer, nullable=False),
)

ai_review_cache = Table(
    "ai_review_cache",
    metadata,
    Column("content_hash", Text, primary_key=True),
    Column("verdict", Text, nullable=False),
    CheckConstraint("verdict IN ('accept', 'reject', 'review')"),
    Column("suggested_spu_key", Text),
    Column("category", Text),
    Column("reason", Text, nullable=False),
    Column("reviewed_at", Integer, nullable=False),
)

# Evidence outlives the daily raw/quote cleanup; IDs here are not cascading FKs.
ai_shadow_reviews = Table(
    "ai_shadow_reviews",
    metadata,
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
    Index("idx_ai_shadow_reviews_created_at", *["created_at"]),
    Index("idx_ai_shadow_reviews_scope_veto", *["input_scope", "rule_vetoed"]),
    Index("idx_ai_shadow_reviews_raw", *["raw_id", "created_at"]),
    Index("idx_ai_shadow_reviews_quote", *["quote_id", "created_at"]),
    sqlite_autoincrement=True,
)
