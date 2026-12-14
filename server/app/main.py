import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

from app.auth.models import Health
from app.auth.routes import router
from app.catalog.models import Error
from app.catalog.registry import sync
from app.catalog.routes import router as business
from app.core.config import settings
from app.core.db import engine
from app.core.schema import app_meta, sources


@asynccontextmanager
async def lifespan(app):
    with engine.begin() as db:
        sync(db)
    yield


app = FastAPI(
    lifespan=lifespan,
    responses={"default": {"model": Error}},
    openapi_url=None,
    docs_url=None,
    redoc_url=None,
    redirect_slashes=False,
)
app.include_router(router)
app.include_router(business)
messages = dict(
    source_disabled="数据源未启用",
    collector_busy="采集任务等待中",
    invalid_cursor="分页游标无效",
    invalid_invite="邀请码无效",
    email_taken="邮箱已注册",
    invalid_credentials="邮箱或密码错误",
    unauthorized="请重新登录",
    forbidden="没有权限",
    not_found="资源不存在",
    rate_limited="请求过于频繁",
    invalid_reset_code="验证码无效",
    reset_code_expired="验证码已过期",
    invalid_request="请求参数错误",
    internal="服务暂时不可用",
    method_not_allowed="请求方法不支持",
)
logging.basicConfig(level=settings.log_level, format="%(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)


def failure(code, status, headers=None):
    return JSONResponse(
        dict(code=code, message=messages[code]), status_code=status, headers=headers
    )


@app.exception_handler(HTTPException)
async def http_error(request, exc):
    code = (
        exc.detail
        if exc.detail in messages
        else {404: "not_found", 405: "method_not_allowed"}.get(
            exc.status_code, "invalid_request"
        )
    )
    return failure(code, exc.status_code, exc.headers)


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return failure("invalid_request", 400)


@app.middleware("http")
async def safe_log(request: Request, call_next):
    try:
        response = await call_next(request)
    except Exception:
        response = failure("internal", 500)
    logging.info(
        json.dumps(
            dict(
                route=getattr(request.scope.get("route"), "path", "unknown"),
                method=request.method,
                status=response.status_code,
            )
        )
    )
    response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.get("/health", response_description="成功")
def health() -> Health:
    counts = {"healthy": 0, "degraded": 0, "down": 0}
    try:
        with engine.connect() as db:
            counts.update(
                dict(
                    db.execute(
                        select(sources.c.health, func.count()).group_by(
                            sources.c.health
                        )
                    ).all()
                )
            )
            version = db.scalar(
                select(app_meta.c.value).where(app_meta.c.key == "manual_version")
            )
    except SQLAlchemyError:
        return failure("internal", 503)
    return Health(version="1.0.0", db=True, sources=counts, manual_version=version)
