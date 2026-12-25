from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.v1 import (
    accounts,
    admin,
    auth,
    banking,
    beneficiaries,
    calls,
    cases,
    jobs,
    media,
    monitoring,
    notifications,
    statements,
    tickets,
    transfers,
    webhooks,
)
from app.core import db
from app.core.config import get_settings
from app.core.exceptions import install_handlers
from app.core.middleware import log_event, request_log
from app.modules.identity.infrastructure.limits import client


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    log_event("startup", service=app.title)
    try:
        yield
    finally:
        db.engine.dispose()
        log_event("shutdown", service=app.title)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.middleware("http")(request_log)
    install_handlers(app)
    for module in (
        auth,
        accounts,
        transfers,
        tickets,
        cases,
        admin,
        webhooks,
        calls,
        banking,
        beneficiaries,
        jobs,
        media,
        monitoring,
        notifications,
        statements,
    ):
        app.include_router(module.router, prefix="/api/v1")

    @app.get("/health", response_model=dict[str, str])
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "sada-platform", "env": settings.environment}

    @app.get("/ready", include_in_schema=False)
    def ready(session: Session = Depends(db.get_db)) -> JSONResponse:
        try:
            session.execute(text("SELECT 1"))
        except SQLAlchemyError:
            log_event("database_unavailable")
            return JSONResponse({"status": "unavailable"}, status_code=503)
        if settings.redis_limits:
            try:
                client(settings.redis_url).ping()
            except RedisError:
                log_event("redis_unavailable")
                return JSONResponse({"status": "unavailable"}, status_code=503)
        return JSONResponse({"status": "ready"})

    return app
