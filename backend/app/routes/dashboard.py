"""Dashboard analytics endpoints (scoped to org for ADMIN, assigned centre for OPERATOR)."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.capacity.service import evaluate_centre_capacity
from app.database.session import get_db
from app.models import CollectionCentre, User
from app.security.deps import allowed_centre_ids, get_current_user, get_org_settings
from app.services.dashboard import (
    get_centre_comparison,
    get_collection_trends,
    get_dashboard_forecast_performance,
    get_dashboard_overview,
    get_forecast_outlook,
    get_society_contributions,
)
from app.utils.common import local_today, resolve_range, utcnow

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/overview")
def dashboard_overview(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
):
    return get_dashboard_overview(db, user)


@router.get("/centre-comparison")
def centre_comparison(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    start_date: date | None = None,
    end_date: date | None = None,
):
    org_settings = get_org_settings(db, user.organization_id)
    today = local_today(org_settings.timezone)
    s_date, e_date = resolve_range(start_date, end_date, 30, today)
    return get_centre_comparison(db, user, start_date=s_date, end_date=e_date)


@router.get("/forecast-performance")
def dashboard_forecast_performance(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    days: int = Query(14, ge=3, le=90),
    centre_id: int | None = None,
):
    return get_dashboard_forecast_performance(db, user, days=days, centre_id=centre_id)


@router.get("/collection-trends")
def collection_trends(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    start_date: date | None = None,
    end_date: date | None = None,
    centre_id: int | None = None,
):
    org_settings = get_org_settings(db, user.organization_id)
    today = local_today(org_settings.timezone)
    s_date, e_date = resolve_range(start_date, end_date, 30, today)
    return get_collection_trends(db, user, start_date=s_date, end_date=e_date, centre_id=centre_id)


@router.get("/capacity-risk")
def dashboard_capacity_risk(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    target_date: date | None = None,
):
    org_settings = get_org_settings(db, user.organization_id)
    t_date = target_date or (local_today(org_settings.timezone) + timedelta(days=1))
    cids = allowed_centre_ids(db, user, None, active_only=True)
    centres = (
        list(db.scalars(select(CollectionCentre).where(CollectionCentre.id.in_(cids)).order_by(CollectionCentre.name)).all())
        if cids
        else []
    )
    now = utcnow()
    items = [evaluate_centre_capacity(db, c, t_date, org_settings, now=now) for c in centres]
    return {"target_date": t_date, "items": items}


@router.get("/forecast-outlook")
def forecast_outlook(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    days: int = Query(7, ge=1, le=14),
    centre_id: int | None = None,
):
    return get_forecast_outlook(db, user, days=days, centre_id=centre_id)


@router.get("/society-contributions")
def society_contributions(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    start_date: date | None = None,
    end_date: date | None = None,
):
    org_settings = get_org_settings(db, user.organization_id)
    today = local_today(org_settings.timezone)
    s_date, e_date = resolve_range(start_date, end_date, 30, today)
    return get_society_contributions(db, user, start_date=s_date, end_date=e_date)
