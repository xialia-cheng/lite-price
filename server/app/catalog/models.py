from typing import Literal

from pydantic import BaseModel, Field

from app.normalize.risk_tiers import Notice


# Old clients (and their ETags) receive precisely the previous field set
# while the whitelist is off. Unlike exclude_none, this does not omit any
# existing, nullable field.
def _incremental():
    return Field(default=None, exclude_if=lambda value: value is None)


Chip = Literal["official", "direct", "cdk", "verified_shop"]


class Category(BaseModel):
    key: str
    parent_key: str | None
    name: str
    price_basis: str
    spec_schema: dict
    enabled: bool


class Provenance(BaseModel):
    trust_tier: Literal["T1", "T2", "T3", "T4", "T5"] = "T2"
    price_type: Literal["official", "guest_display", "reference"] = "official"


class Source(Provenance):
    id: int
    key: str
    name: str
    health: Literal["healthy", "degraded", "down", "disabled"]
    attribution: str | None
    last_ok_at: int | None


class Quote(Provenance):
    "凭据类 source_url 必须为空，仅供风险观察。过期不参与统计，超过30天不下发。缺失信任信息时标记 degraded。"

    merchant_name: str
    delivery: str
    warranty_days: int | None
    price_cents: int
    fee_cents: int
    shipping_cents: int
    total_cents: int
    currency: Literal["CNY"]
    tax_note: str | None
    coupon_note: str | None
    usdt_price: str | None
    stock_status: Literal["in_stock", "out_of_stock", "unknown"]
    spec_match: Literal["exact", "variant", "nonstandard"]
    risk_flags: list[str]
    sponsored: bool
    self_operated: bool
    source_name: str
    source_url: str | None
    collected_at: int
    verified_at: int
    fresh: bool
    degraded: bool
    attribution: str | None
    my_label: str | None
    tier: Literal["tier1", "tier2", "tier3"] | None = _incremental()
    risk_level: Literal["green", "yellow", "orange", "red"] | None = _incremental()
    risk_notices: list[Notice] | None = _incremental()
    price_anomaly_pct: float | None = _incremental()
    price_anchor_source: (
        Literal["official_t1", "tier1_median_7d", "official_fx_krw"] | None
    ) = _incremental()
    front_chips: list[Chip] | None = _incremental()


class Point(BaseModel):
    date_label: str = Field(json_schema_extra={"example": "12-14"})
    min_cents: int
    avg_cents: int


class History(BaseModel):
    spu_id: int
    daily_ratio: float | None
    points: list[Point]


class Deal(BaseModel):
    id: int
    category_key: str
    name: str
    risk_level: Literal["normal", "high"]
    lowest_cents: int | None
    channel_count: int
    median_cents: int | None
    insufficient: bool
    usual_cents: int | None
    low_30d_cents: int | None
    historical_low_cents: int | None
    historical_low_at: int | None
    attribution: str | None
    currency: str
    verified_at: int | None = None
    warranty_days: int | None = None
    delivery_type: str | None = None
    quote_label: str | None = None
    reference_only: bool = False
    contains_observation: bool = False
    daily_ratio: float | None = None
    has_link_offer: bool = False
    front_chips: list[Chip] | None = _incremental()


class Detail(BaseModel):
    deal: Deal
    spec: dict
    quotes: list[Quote]
    history: History


class Result(BaseModel):
    type: Literal["spu", "model", "merchant"]
    key: str
    name: str


class Calc(BaseModel):
    recharge_price: float
    group_ratio: float
    model_key: str = None


class Rate(BaseModel):
    model_key: str
    group_name: str
    effective_ratio: float
    input_cny_per_m: float | None
    output_cny_per_m: float | None
    cache_cny_per_m: float | None
    official_discount: float | None


class Site(Provenance):
    id: int
    site_name: str
    recharge_verified: bool
    effective_ratio: float
    sponsored: bool
    self_operated: bool
    fresh: bool
    attribution: str | None


class SiteDetail(BaseModel):
    site: Site
    rates: list[Rate]


class Ranking(BaseModel):
    official_input_cents: int | None
    sites: list[Site]


class Calculation(BaseModel):
    effective_ratio: float
    rates: list[Rate]


class Perk(BaseModel):
    stale: bool
    key: str
    name: str
    category: str
    value_note: str
    entry_url: str
    entry_hint: str
    verify_method: Literal[
        "school_email", "student_id", "alipay", "jd_campus", "taobao", "other"
    ]
    required_credentials: list[str]
    expires_at: int | None
    reverify_cycle_days: int | None
    checked_at: int
    maintain_cycle_days: int
    status: Literal["active", "expired", "unverified"]
    note: str


class Library(BaseModel):
    version: str
    updated_at: int
    perks: list[Perk]


class FavoriteInput(BaseModel):
    target_type: Literal["spu", "source", "merchant"]
    target_id: str
    target_price_cents: int | None


class LedgerInput(BaseModel):
    spu_id: int | None
    title: str
    merchant: str
    paid_cents: int
    list_price_cents: int | None
    warranty_until: int | None
    expires_at: int | None
    order_no: str | None
    note: str | None
    status: Literal["active", "expired", "failed", "refunded"]


class NoteInput(BaseModel):
    merchant_key: str
    label: Literal["trusted", "backup", "blacklist"]
    note: str | None


class ChangeItem(BaseModel):
    id: int
    previous_cents: int | None
    current_cents: int | None


class Run(BaseModel):
    id: int
    source_id: int
    started_at: int
    finished_at: int | None
    status: Literal["ok", "partial", "failed"]
    fetched_count: int
    matched_count: int
    error_summary: str | None
    match_accuracy: float | None
    freshness: dict
    deviations: list[dict]


class Raw(BaseModel):
    id: int
    source_id: int
    raw_title: str
    raw_price_cents: int | None
    fetched_at: int


class Favorite(FavoriteInput):
    id: int


class Ledger(LedgerInput):
    id: int


class Note(NoteInput):
    id: int


class PageDeal(BaseModel):
    items: list[Deal]
    next_cursor: str | None


class PageResult(BaseModel):
    items: list[Result]
    next_cursor: str | None


class PageSite(BaseModel):
    items: list[Site]
    next_cursor: str | None


class PageFavorite(BaseModel):
    items: list[Favorite]
    next_cursor: str | None


class PageChangeItem(BaseModel):
    items: list[ChangeItem]
    next_cursor: str | None


class PageLedger(BaseModel):
    items: list[Ledger]
    next_cursor: str | None


class PageNote(BaseModel):
    items: list[Note]
    next_cursor: str | None


class PageRun(BaseModel):
    items: list[Run]
    next_cursor: str | None


class PageRaw(BaseModel):
    items: list[Raw]
    next_cursor: str | None


class Error(BaseModel):
    code: Literal[
        "invalid_invite",
        "email_taken",
        "invalid_credentials",
        "unauthorized",
        "forbidden",
        "not_found",
        "rate_limited",
        "invalid_register_code",
        "register_code_expired",
        "invalid_reset_code",
        "reset_code_expired",
        "invalid_request",
        "internal",
        "method_not_allowed",
        "source_disabled",
        "collector_busy",
        "invalid_cursor",
    ]
    message: str
    model_config = {
        "json_schema_extra": {
            "example": {"code": "invalid_reset_code", "message": "验证码无效"}
        }
    }


class LifeDeal(BaseModel):
    id: str
    title: str
    source: str
    source_url: str
    published_at: int


class LifeDeals(BaseModel):
    items: list[LifeDeal]
