"""MILKCAST FastAPI application entry point."""
from __future__ import annotations

import logging

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.database.session import SessionLocal
from app.routes import (
    alerts,
    audit,
    auth,
    capacity,
    centres,
    collections,
    dashboard,
    environment,
    forecasts,
    planning,
    reports,
    settings as settings_route,
    societies,
    users,
)

cfg = get_settings()

logging.basicConfig(
    level=getattr(logging, cfg.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)

app = FastAPI(
    title="MILKCAST API",
    description="Multi-Centre Milk Arrival Forecasting and Capacity Intelligence Platform",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cfg.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
)

register_exception_handlers(app)

api = APIRouter(prefix=cfg.API_PREFIX)
api.include_router(auth.router)
api.include_router(societies.router)
api.include_router(centres.router)
api.include_router(collections.router)
api.include_router(environment.router)
api.include_router(forecasts.router)
api.include_router(capacity.router)
api.include_router(planning.router)
api.include_router(alerts.router)
api.include_router(dashboard.router)
api.include_router(reports.router)
api.include_router(users.router)
api.include_router(audit.router)
api.include_router(settings_route.router)

app.include_router(api)


@app.get("/health", tags=["Health"])
def healthcheck():
    db_status = "ok"
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
    except Exception:
        db_status = "unavailable"
    return {
        "status": "ok" if db_status == "ok" else "degraded",
        "database": db_status,
        "environment": cfg.ENVIRONMENT,
    }
