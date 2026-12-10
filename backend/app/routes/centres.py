"""Collection Centre management endpoints + nested centre views."""
from __future__ import annotations

from datetime import date, timedelta
import math
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.capacity.service import evaluate_centre_capacity
from app.core.errors import conflict, not_found, validation_error
from app.database.session import get_db
from app.models import CollectionCentre, Forecast, MilkCollection, ProcessingPlant, Role, User, VillageSociety
from app.schemas.common import Page
from app.schemas.domain import (
    CentreCreate,
    CentreOut,
    CentreStatusUpdate,
    CentreUpdate,
    CollectionOut,
)
from app.security.deps import get_authorized_centre, get_current_user, get_org_settings, require_admin
from app.services.audit import record_audit
from app.services.queries import fetch_actual_lookup, latest_forecasts_by_key
from app.services.serializers import serialize_centre, serialize_collection, serialize_forecast
from app.utils.common import apply_sort, local_today, page_response, paginate

router = APIRouter(prefix="/centres", tags=["Collection Centres"])


@router.get("", response_model=Page[CentreOut])
def list_centres(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    q: str | None = None,
    is_active: bool | None = None,
    district: str | None = None,
    state: str | None = None,
    sort_by: str | None = "name",
    sort_dir: str = Query("asc", pattern="^(asc|desc)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    stmt = (
        select(CollectionCentre)
        .options(
            joinedload(CollectionCentre.operators),
            joinedload(CollectionCentre.society),
            joinedload(CollectionCentre.processing_plant),
        )
        .where(CollectionCentre.organization_id == user.organization_id)
    )
    if user.role == Role.OPERATOR.value:
        if user.centre_id is None:
            return page_response([], 0, page, page_size, 1)
        stmt = stmt.where(CollectionCentre.id == user.centre_id)
    if q:
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                CollectionCentre.name.ilike(pat),
                CollectionCentre.centre_code.ilike(pat),
                CollectionCentre.location.ilike(pat),
                CollectionCentre.district.ilike(pat),
            )
        )
    if is_active is not None:
        stmt = stmt.where(CollectionCentre.is_active.is_(is_active))
    if district:
        stmt = stmt.where(CollectionCentre.district.ilike(f"%{district.strip()}%"))
    if state:
        stmt = stmt.where(CollectionCentre.state.ilike(f"%{state.strip()}%"))

    stmt = apply_sort(
        stmt,
        sort_by,
        sort_dir,
        {
            "name": CollectionCentre.name,
            "centre_code": CollectionCentre.centre_code,
            "installed_capacity_l": CollectionCentre.installed_capacity_l,
            "created_at": CollectionCentre.created_at,
            "district": CollectionCentre.district,
        },
        "name",
    )

    total = db.scalar(select(func.count()).select_from(stmt.options().order_by(None).subquery())) or 0
    centres = list(db.scalars(stmt.limit(page_size).offset((page - 1) * page_size)).unique().all())
    pages = max(1, math.ceil(total / page_size))
    return page_response([serialize_centre(c) for c in centres], total, page, page_size, pages)


@router.post("", response_model=CentreOut, status_code=status.HTTP_201_CREATED)
def create_centre(
    body: CentreCreate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_admin)],
):
    existing = db.scalar(
        select(CollectionCentre).where(
            CollectionCentre.organization_id == admin.organization_id,
            CollectionCentre.centre_code == body.centre_code,
        )
    )
    if existing:
        raise conflict(f"A collection centre with code '{body.centre_code}' already exists in your organization.")

    if body.society_id is not None:
        soc = db.get(VillageSociety, body.society_id)
        if not soc or soc.organization_id != admin.organization_id:
            raise not_found("Village society")
    if body.processing_plant_id is not None:
        plant = db.get(ProcessingPlant, body.processing_plant_id)
        if not plant or plant.organization_id != admin.organization_id:
            raise not_found("Processing plant")

    centre = CollectionCentre(
        organization_id=admin.organization_id,
        society_id=body.society_id,
        processing_plant_id=body.processing_plant_id,
        centre_code=body.centre_code,
        name=body.name,
        location=body.location,
        district=body.district,
        state=body.state,
        route_name=body.route_name,
        installed_capacity_l=body.installed_capacity_l,
        daily_collection_limit_l=body.daily_collection_limit_l,
        latitude=body.latitude,
        longitude=body.longitude,
        is_active=body.is_active,
    )
    db.add(centre)
    db.flush()
    record_audit(
        db,
        action="CENTRE_CREATED",
        organization_id=admin.organization_id,
        user_id=admin.id,
        entity_type="collection_centre",
        entity_id=centre.id,
        metadata={"centre_code": centre.centre_code, "installed_capacity_l": centre.installed_capacity_l},
        request=request,
    )
    db.commit()
    db.refresh(centre)
    return serialize_centre(centre)


@router.get("/{centre_id}", response_model=CentreOut)
def get_centre(
    centre_id: int,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
):
    centre = get_authorized_centre(db, user, centre_id)
    _ = centre.operators
    _ = centre.society
    _ = centre.processing_plant
    return serialize_centre(centre)


@router.put("/{centre_id}", response_model=CentreOut)
def update_centre(
    centre_id: int,
    body: CentreUpdate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_admin)],
):
    centre = get_authorized_centre(db, admin, centre_id)
    if body.centre_code != centre.centre_code:
        dup = db.scalar(
            select(CollectionCentre).where(
                CollectionCentre.organization_id == admin.organization_id,
                CollectionCentre.centre_code == body.centre_code,
                CollectionCentre.id != centre.id,
            )
        )
        if dup:
            raise conflict(f"A collection centre with code '{body.centre_code}' already exists.")

    if body.society_id is not None:
        soc = db.get(VillageSociety, body.society_id)
        if not soc or soc.organization_id != admin.organization_id:
            raise not_found("Village society")
    if body.processing_plant_id is not None:
        plant = db.get(ProcessingPlant, body.processing_plant_id)
        if not plant or plant.organization_id != admin.organization_id:
            raise not_found("Processing plant")

    centre.society_id = body.society_id
    centre.processing_plant_id = body.processing_plant_id
    centre.centre_code = body.centre_code
    centre.name = body.name
    centre.location = body.location
    centre.district = body.district
    centre.state = body.state
    centre.route_name = body.route_name
    centre.installed_capacity_l = body.installed_capacity_l
    centre.daily_collection_limit_l = body.daily_collection_limit_l
    centre.latitude = body.latitude
    centre.longitude = body.longitude

    record_audit(
        db,
        action="CENTRE_UPDATED",
        organization_id=admin.organization_id,
        user_id=admin.id,
        entity_type="collection_centre",
        entity_id=centre.id,
        metadata={"centre_code": centre.centre_code, "installed_capacity_l": centre.installed_capacity_l},
        request=request,
    )
    db.commit()
    db.refresh(centre)
    return serialize_centre(centre)


@router.patch("/{centre_id}/status", response_model=CentreOut)
def update_centre_status(
    centre_id: int,
    body: CentreStatusUpdate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_admin)],
):
    centre = get_authorized_centre(db, admin, centre_id)
    centre.is_active = body.is_active
    record_audit(
        db,
        action="CENTRE_STATUS_UPDATED",
        organization_id=admin.organization_id,
        user_id=admin.id,
        entity_type="collection_centre",
        entity_id=centre.id,
        metadata={"is_active": body.is_active},
        request=request,
    )
    db.commit()
    db.refresh(centre)
    return serialize_centre(centre)


@router.get("/{centre_id}/collections", response_model=Page[CollectionOut])
def get_centre_collections(
    centre_id: int,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    start_date: date | None = None,
    end_date: date | None = None,
    shift: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    centre = get_authorized_centre(db, user, centre_id)
    stmt = (
        select(MilkCollection)
        .options(joinedload(MilkCollection.recorder))
        .where(MilkCollection.centre_id == centre.id)
    )
    if start_date:
        stmt = stmt.where(MilkCollection.collection_date >= start_date)
    if end_date:
        stmt = stmt.where(MilkCollection.collection_date <= end_date)
    if shift:
        if shift not in ("MORNING", "EVENING"):
            raise validation_error("shift must be MORNING or EVENING")
        stmt = stmt.where(MilkCollection.shift == shift)

    stmt = stmt.order_by(MilkCollection.collection_date.desc(), MilkCollection.shift.asc())
    rows, total, pages = paginate(db, stmt, page, page_size)
    items = [serialize_collection(r[0], centre=centre) for r in rows]
    return page_response(items, total, page, page_size, pages)


@router.get("/{centre_id}/forecast")
def get_centre_forecast(
    centre_id: int,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    start_date: date | None = None,
    end_date: date | None = None,
):
    centre = get_authorized_centre(db, user, centre_id)
    org_settings = get_org_settings(db, user.organization_id)
    today = local_today(org_settings.timezone)
    start_date = start_date or (today - timedelta(days=7))
    end_date = end_date or (today + timedelta(days=7))

    rows = list(
        db.scalars(
            select(Forecast)
            .where(
                Forecast.centre_id == centre.id,
                Forecast.target_date >= start_date,
                Forecast.target_date <= end_date,
            )
            .order_by(Forecast.target_date.asc(), Forecast.shift.asc(), Forecast.generated_at.desc(), Forecast.id.desc())
        ).all()
    )
    latest = latest_forecasts_by_key(rows, include_shift=True)
    actuals = fetch_actual_lookup(db, [centre.id], start_date, end_date)
    items = [
        serialize_forecast(f, actual_litres=actuals.get((centre.id, f.target_date, f.shift)), centre=centre)
        for f in latest.values()
    ]
    return {"centre_id": centre.id, "forecasts": items}


@router.get("/{centre_id}/capacity")
def get_centre_capacity(
    centre_id: int,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    target_date: date | None = None,
):
    centre = get_authorized_centre(db, user, centre_id)
    org_settings = get_org_settings(db, user.organization_id)
    t_date = target_date or (local_today(org_settings.timezone) + timedelta(days=1))
    return evaluate_centre_capacity(db, centre, t_date, org_settings)
