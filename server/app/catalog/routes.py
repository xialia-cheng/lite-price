from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Header, Query, Request, Response
from fastapi.encoders import jsonable_encoder
from pydantic import BeforeValidator
from sqlalchemy import func, select

from app import life_deals
from app.auth.models import Ok
from app.auth.routes import audit, current, ip
from app.collectors.jobs import enqueue
from app.core.config import settings
from app.core.db import transaction
from app.core.schema import (
    categories,
    collector_runs,
    favorites,
    ledger,
    merchant_notes,
    quotes,
    raw_offers,
    sources,
    spu,
    spu_daily_stats,
)
from app.core.security import digest, error, now
from app.normalize.pipeline import ZONE, rankable
from app.normalize.pipeline import digest as checksum
from app.normalize.tier_history import qualified_history
from app.userdata import repository

from . import models as m
from . import query
from .benchmarks import (
    RegionalBenchmark,
    SubscriptionBenchmark,
    regional_subscriptions,
    subscriptions,
)
from .registry import endpoints, library

# Disabled clients used to have these unknown query parameters ignored entirely,
# including malformed values. Keep that behavior without inspecting client identity.
IncludeTier = Annotated[
    bool, BeforeValidator(lambda v: v if settings.enable_tier1_whitelist else False)
]

router = APIRouter(prefix="/v1")
cache_responses = {
    200: {"headers": {"ETag": {"schema": {"type": "string"}}}},
    304: {"description": "未变化"},
}


def cached(user, value, response, header):
    tag = '"' + checksum([user.id, jsonable_encoder(value)]) + '"'
    response.headers.update(
        {"ETag": tag, "Cache-Control": "private, no-cache", "Vary": "Authorization"}
    )
    if any(
        k.strip().removeprefix("W/") in (tag, "*") for k in (header or "").split(",")
    ):
        return Response(status_code=304, headers=dict(response.headers))
    return value


def page(rows, cursor, limit, key=lambda row: row.id):
    # Bind the cursor to a stable resource key rather than an offset.
    def marker(item):
        return digest("cursor", str(key(item)))[:24]

    if cursor:
        index = next((i for i, v in enumerate(rows) if marker(v) == cursor), None)
        if index is None:
            error("invalid_cursor")
        rows = rows[index + 1 :]
    return {
        "items": rows[:limit],
        "next_cursor": marker(rows[limit - 1]) if len(rows) > limit else None,
    }


def private(db, table, user, model):
    return [
        model.model_validate(r, from_attributes=True)
        for r in repository.records(db, table, user.id)
    ]


def changes(db, user):
    result = []
    t = now()
    today = datetime.fromtimestamp(t, ZONE).date().isoformat()
    f = favorites.c
    eligible_ids = (
        select(spu.c.id)
        .join(favorites, f.target_id == spu.c.id)
        .where(
            f.user_id == user.id,
            f.target_type == "spu",
            spu.c.status == "active",
            spu.c.risk_level == "normal",
        )
    )
    saved = db.execute(
        select(f.id, spu.c.id.label("spu_id"))
        .select_from(
            favorites.outerjoin(
                spu,
                (spu.c.id == f.target_id)
                & (spu.c.status == "active")
                & (spu.c.risk_level == "normal"),
            )
        )
        .where(f.user_id == user.id, f.target_type == "spu")
        .order_by(f.id)
    ).all()
    if not saved:
        return result
    groups = query.grouped(
        db, query.offers_stmt(t).where(quotes.c.spu_id.in_(eligible_ids))
    )
    if settings.enable_tier1_whitelist:
        history = qualified_history(
            db, {r.spu_id for r in saved if r.spu_id is not None}, before=today
        )
        for row in saved:
            current_cents = query.current_tier1_cents(groups.get(row.spu_id, ()), t)
            points = history.get(row.spu_id, ())
            # No eligible quote now means no actionable price change at all.
            result.append(
                m.ChangeItem(
                    id=row.id,
                    current_cents=current_cents,
                    previous_cents=points[-1].lowest_cents
                    if current_cents is not None and points
                    else None,
                )
            )
        return result
    c = spu_daily_stats.c
    previous_ranked = (
        select(
            c.spu_id,
            c.lowest_cents,
            func.row_number()
            .over(partition_by=c.spu_id, order_by=c.date.desc())
            .label("n"),
        )
        .where(c.spu_id.in_(eligible_ids), c.date < today, c.lowest_cents.is_not(None))
        .subquery()
    )
    previous = dict(
        db.execute(
            select(previous_ranked.c.spu_id, previous_ranked.c.lowest_cents).where(
                previous_ranked.c.n == 1
            )
        ).all()
    )
    for row in saved:
        active = rankable(groups.get(row.spu_id, ()), t)
        result.append(
            m.ChangeItem(
                id=row.id,
                current_cents=min((q.total_cents for q in active), default=None),
                previous_cents=previous.get(row.spu_id),
            )
        )
    return result


def runs(db):
    result = []
    for row in db.execute(select(collector_runs).order_by(collector_runs.c.id.desc())):
        quality = row.quality or {"freshness": {}, "deviations": []}
        result.append(
            m.Run(
                **row._mapping,
                **quality,
                match_accuracy=row.matched_count / row.fetched_count
                if row.fetched_count
                else None,
            )
        )
    return result


@router.post("/admin/collectors/{source_key}/run", response_description="成功")
def manual(request: Request, source_key: str) -> Ok:
    with transaction() as db:
        user = current(db, request, True)
        enqueue(db, source_key)
        audit(db, "admin_collect", user.id, ip(request), source_key)
        return Ok()


@router.post("/relay/calc", response_description="成功")
def calc(request: Request, body: m.Calc) -> m.Calculation:
    with transaction(False) as db:
        current(db, request)
        return query.calculate(db, body, now())


@router.get("/meta/categories", responses=cache_responses, response_description="成功")
def category_list(
    request: Request,
    response: Response,
    if_none_match: str = Header(default=None, alias="If-None-Match"),
) -> list[m.Category]:
    with transaction(False) as db:
        user = current(db, request, False)
        value = [
            m.Category.model_validate(r, from_attributes=True)
            for r in db.execute(select(categories).order_by(categories.c.key))
        ]
        return cached(user, value, response, if_none_match)


@router.get("/meta/sources", responses=cache_responses, response_description="成功")
def source_list(
    request: Request,
    response: Response,
    if_none_match: str = Header(default=None, alias="If-None-Match"),
) -> list[m.Source]:
    with transaction(False) as db:
        user = current(db, request, False)
        value = [
            m.Source.model_validate(r, from_attributes=True)
            for r in db.execute(
                select(sources)
                .where(sources.c.key.in_(endpoints()))
                .order_by(sources.c.id)
            )
        ]
        return cached(user, value, response, if_none_match)


@router.get("/life-deals", responses=cache_responses, response_description="成功")
def life_deal_list(
    request: Request,
    response: Response,
    if_none_match: str = Header(default=None, alias="If-None-Match"),
) -> m.LifeDeals:
    with transaction(False) as db:
        user = current(db, request, False)
        value = m.LifeDeals(items=life_deals.latest(db, now()))
        return cached(user, value, response, if_none_match)


@router.get("/student-perks", responses=cache_responses, response_description="成功")
def perks(
    request: Request,
    response: Response,
    if_none_match: str = Header(default=None, alias="If-None-Match"),
) -> m.Library:
    with transaction(False) as db:
        user = current(db, request, False)
        value = m.Library(**library(now()))
        return cached(user, value, response, if_none_match)


@router.get("/benchmarks", responses=cache_responses, response_description="成功")
def benchmarks(
    request: Request,
    response: Response,
    if_none_match: str = Header(default=None, alias="If-None-Match"),
) -> list[SubscriptionBenchmark]:
    with transaction(False) as db:
        user = current(db, request, False)
        return cached(user, subscriptions(), response, if_none_match)


@router.get(
    "/benchmarks/reference", responses=cache_responses, response_description="成功"
)
def benchmark_reference(
    request: Request,
    response: Response,
    if_none_match: str = Header(default=None, alias="If-None-Match"),
) -> list[RegionalBenchmark]:
    with transaction(False) as db:
        user = current(db, request, False)
        return cached(user, regional_subscriptions(db, now()), response, if_none_match)


@router.get("/deals", responses=cache_responses, response_description="成功")
def deals(
    request: Request,
    response: Response,
    category: str = None,  # noqa: RUF013 - preserve OpenAPI parameter schema
    q: str = None,  # noqa: RUF013 - preserve OpenAPI parameter schema
    sort: str = None,  # noqa: RUF013 - preserve OpenAPI parameter schema
    budget_max_cents: int = None,  # noqa: RUF013 - preserve OpenAPI parameter schema
    section: Literal["standard", "high_risk"] = None,  # noqa: RUF013 - preserve OpenAPI parameter schema
    cursor: str = None,  # noqa: RUF013 - preserve OpenAPI parameter schema
    limit: int = Query(50, ge=1, le=100),
    include_tier2: IncludeTier = False,
    include_tier3: IncludeTier = False,
    if_none_match: str = Header(default=None, alias="If-None-Match"),
) -> m.PageDeal:
    with transaction(False) as db:
        user = current(db, request, False)
        value = page(
            query.deals(
                db,
                now(),
                category,
                q,
                sort,
                budget_max_cents,
                section,
                include_tier2=include_tier2,
                include_tier3=include_tier3,
            ),
            cursor,
            limit,
        )
        return cached(user, value, response, if_none_match)


@router.get("/spu/{id}", responses=cache_responses, response_description="成功")
def detail(
    request: Request,
    response: Response,
    id: int,
    include_tier2: IncludeTier = False,
    include_tier3: IncludeTier = False,
    if_none_match: str = Header(default=None, alias="If-None-Match"),
) -> m.Detail:
    with transaction(False) as db:
        user = current(db, request, False)
        value = query.detail(
            db,
            query.product(db, id),
            now(),
            user.id,
            include_tier2=include_tier2,
            include_tier3=include_tier3,
        )
        return cached(user, value, response, if_none_match)


@router.get("/spu/{id}/history", responses=cache_responses, response_description="成功")
def history(
    request: Request,
    response: Response,
    id: int,
    days: int = None,  # noqa: RUF013 - preserve OpenAPI parameter schema
    if_none_match: str = Header(default=None, alias="If-None-Match"),
) -> m.History:
    with transaction(False) as db:
        user = current(db, request, False)
        value = query.history(
            db, query.product(db, id), now(), 90 if days is None else days
        )
        return cached(user, value, response, if_none_match)


@router.get("/search", responses=cache_responses, response_description="成功")
def search(
    request: Request,
    response: Response,
    q: str,
    cursor: str = None,  # noqa: RUF013 - preserve OpenAPI parameter schema
    limit: int = Query(50, ge=1, le=100),
    include_tier2: IncludeTier = False,
    include_tier3: IncludeTier = False,
    if_none_match: str = Header(default=None, alias="If-None-Match"),
) -> m.PageResult:
    with transaction(False) as db:
        user = current(db, request, False)
        value = page(
            query.search(
                db, q, now(), include_tier2=include_tier2, include_tier3=include_tier3
            ),
            cursor,
            limit,
            lambda r: (r.type, r.key, r.name),
        )
        return cached(user, value, response, if_none_match)


@router.get("/relay/sites", responses=cache_responses, response_description="成功")
def sites(
    request: Request,
    response: Response,
    sort: str = None,  # noqa: RUF013 - preserve OpenAPI parameter schema
    view: Literal["curated", "lowest"] = None,  # noqa: RUF013 - preserve OpenAPI parameter schema
    cursor: str = None,  # noqa: RUF013 - preserve OpenAPI parameter schema
    limit: int = Query(50, ge=1, le=100),
    if_none_match: str = Header(default=None, alias="If-None-Match"),
) -> m.PageSite:
    with transaction(False) as db:
        user = current(db, request, False)
        if sort not in (None, "effective_ratio"):
            error("invalid_request")
        value = page(query.sites(db, now(), view), cursor, limit)
        return cached(user, value, response, if_none_match)


@router.get("/relay/sites/{id}", responses=cache_responses, response_description="成功")
def site(
    request: Request,
    response: Response,
    id: int,
    if_none_match: str = Header(default=None, alias="If-None-Match"),
) -> m.SiteDetail:
    with transaction(False) as db:
        user = current(db, request, False)
        t = now()
        rows = query.relay_rows(db, t, source_id=id)
        if not rows:
            error("not_found", 404)
        prices = query.official_by_model(db, t)
        value = m.SiteDetail(
            site=query.site(
                next((r for r in rows if r.rankable and r.ttl_expires_at > t), rows[0]),
                t,
            ),
            rates=[query.rate(r, prices.get(r.model_key)) for r in rows],
        )
        return cached(user, value, response, if_none_match)


@router.get(
    "/relay/models/{model_key}", responses=cache_responses, response_description="成功"
)
def model(
    request: Request,
    response: Response,
    model_key: str,
    if_none_match: str = Header(default=None, alias="If-None-Match"),
) -> m.Ranking:
    with transaction(False) as db:
        user = current(db, request, False)
        t = now()
        value = m.Ranking(
            official_input_cents=query.official(db, model_key, t),
            sites=query.sites(db, t, "lowest", model_key),
        )
        return cached(user, value, response, if_none_match)


@router.get(
    "/favorites/changes", responses=cache_responses, response_description="成功"
)
def changes_list(
    request: Request,
    response: Response,
    cursor: str = None,  # noqa: RUF013 - preserve OpenAPI parameter schema
    limit: int = Query(50, ge=1, le=100),
    if_none_match: str = Header(default=None, alias="If-None-Match"),
) -> m.PageChangeItem:
    with transaction(False) as db:
        user = current(db, request, False)
        value = page(changes(db, user), cursor, limit)
        return cached(user, value, response, if_none_match)


@router.get("/ledger/expiring", responses=cache_responses, response_description="成功")
def expiring(
    request: Request,
    response: Response,
    days: int = None,  # noqa: RUF013 - preserve OpenAPI parameter schema
    cursor: str = None,  # noqa: RUF013 - preserve OpenAPI parameter schema
    limit: int = Query(50, ge=1, le=100),
    if_none_match: str = Header(default=None, alias="If-None-Match"),
) -> m.PageLedger:
    with transaction(False) as db:
        user = current(db, request, False)
        span = 30 if days is None else days
        if not 1 <= span <= 36500:
            error("invalid_request")
        t = now()
        value = page(
            [
                r
                for r in private(db, ledger, user, m.Ledger)
                if r.status == "active"
                and r.expires_at
                and t <= r.expires_at <= t + span * 86400
            ],
            cursor,
            limit,
        )
        return cached(user, value, response, if_none_match)


@router.get(
    "/admin/collector-runs", responses=cache_responses, response_description="成功"
)
def run_log(
    request: Request,
    response: Response,
    cursor: str = None,  # noqa: RUF013 - preserve OpenAPI parameter schema
    limit: int = Query(50, ge=1, le=100),
    if_none_match: str = Header(default=None, alias="If-None-Match"),
) -> m.PageRun:
    with transaction(False) as db:
        user = current(db, request, True)
        value = page(runs(db), cursor, limit)
        return cached(user, value, response, if_none_match)


@router.get("/admin/unmatched", responses=cache_responses, response_description="成功")
def unmatched(
    request: Request,
    response: Response,
    cursor: str = None,  # noqa: RUF013 - preserve OpenAPI parameter schema
    limit: int = Query(50, ge=1, le=100),
    if_none_match: str = Header(default=None, alias="If-None-Match"),
) -> m.PageRaw:
    with transaction(False) as db:
        user = current(db, request, True)
        value = page(
            [
                m.Raw.model_validate(r, from_attributes=True)
                for r in db.execute(
                    select(raw_offers)
                    .where(raw_offers.c.normalize_status == "unmatched")
                    .order_by(raw_offers.c.id.desc())
                )
            ],
            cursor,
            limit,
        )
        return cached(user, value, response, if_none_match)


@router.get("/favorites", responses=cache_responses, response_description="成功")
def list_favorites(
    request: Request,
    response: Response,
    cursor: str = None,  # noqa: RUF013 - preserve OpenAPI parameter schema
    limit: int = Query(50, ge=1, le=100),
    if_none_match: str = Header(default=None, alias="If-None-Match"),
) -> m.PageFavorite:
    with transaction(False) as db:
        user = current(db, request, False)
        value = page(private(db, favorites, user, m.Favorite), cursor, limit)
        return cached(user, value, response, if_none_match)


@router.post("/favorites", response_description="成功")
def post_favorites(request: Request, body: m.FavoriteInput) -> m.Favorite:
    with transaction() as db:
        user = current(db, request)
        row = repository.save(db, favorites, user.id, body, now(), False)
        return m.Favorite.model_validate(row, from_attributes=True)


@router.delete("/favorites", response_description="成功")
def delete_favorites(request: Request, id: int) -> Ok:
    with transaction() as db:
        user = current(db, request)
        repository.remove(db, favorites, user.id, id)
        return Ok()


@router.get("/ledger", responses=cache_responses, response_description="成功")
def list_ledger(
    request: Request,
    response: Response,
    cursor: str = None,  # noqa: RUF013 - preserve OpenAPI parameter schema
    limit: int = Query(50, ge=1, le=100),
    if_none_match: str = Header(default=None, alias="If-None-Match"),
) -> m.PageLedger:
    with transaction(False) as db:
        user = current(db, request, False)
        value = page(private(db, ledger, user, m.Ledger), cursor, limit)
        return cached(user, value, response, if_none_match)


@router.post("/ledger", response_description="成功")
def post_ledger(request: Request, body: m.LedgerInput) -> m.Ledger:
    with transaction() as db:
        user = current(db, request)
        row = repository.save(db, ledger, user.id, body, now(), False)
        return m.Ledger.model_validate(row, from_attributes=True)


@router.delete("/ledger", response_description="成功")
def delete_ledger(request: Request, id: int) -> Ok:
    with transaction() as db:
        user = current(db, request)
        repository.remove(db, ledger, user.id, id)
        return Ok()


@router.put("/ledger", response_description="成功")
def put_ledger(request: Request, body: m.Ledger) -> m.Ledger:
    with transaction() as db:
        user = current(db, request)
        row = repository.save(db, ledger, user.id, body, now(), True)
        return m.Ledger.model_validate(row, from_attributes=True)


@router.get("/merchant-notes", responses=cache_responses, response_description="成功")
def list_merchant_notes(
    request: Request,
    response: Response,
    cursor: str = None,  # noqa: RUF013 - preserve OpenAPI parameter schema
    limit: int = Query(50, ge=1, le=100),
    if_none_match: str = Header(default=None, alias="If-None-Match"),
) -> m.PageNote:
    with transaction(False) as db:
        user = current(db, request, False)
        value = page(private(db, merchant_notes, user, m.Note), cursor, limit)
        return cached(user, value, response, if_none_match)


@router.post("/merchant-notes", response_description="成功")
def post_merchant_notes(request: Request, body: m.NoteInput) -> m.Note:
    with transaction() as db:
        user = current(db, request)
        row = repository.save(db, merchant_notes, user.id, body, now(), False)
        return m.Note.model_validate(row, from_attributes=True)


@router.delete("/merchant-notes", response_description="成功")
def delete_merchant_notes(request: Request, id: int) -> Ok:
    with transaction() as db:
        user = current(db, request)
        repository.remove(db, merchant_notes, user.id, id)
        return Ok()
