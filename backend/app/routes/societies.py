"""Village Dairy Cooperative Society management endpoints."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.errors import conflict, not_found
from app.database.session import get_db
from app.models import CollectionCentre, ProcessingPlant, User, VillageSociety
from app.schemas.common import Page
from app.schemas.domain import VillageSocietyCreate, VillageSocietyOut, VillageSocietyUpdate
from app.security.deps import get_current_user, require_admin
from app.services.audit import record_audit
from app.utils.common import apply_sort, page_response, paginate

router = APIRouter(prefix="/societies", tags=["Village Societies"])


def _society_out(s: VillageSociety) -> VillageSocietyOut:
    return VillageSocietyOut(
        id=s.id,
        society_code=s.society_code,
        name=s.name,
        village=s.village,
        taluk=s.taluk,
        district=s.district,
        state=s.state,
        active_farmer_count=s.active_farmer_count,
        daily_collection_limit_l=s.daily_collection_limit_l,
        route_name=s.route_name,
        processing_plant_id=s.processing_plant_id,
        processing_plant_name=s.processing_plant.name if s.processing_plant else None,
        centre_count=len(s.centres),
        is_active=s.is_active,
        created_at=s.created_at,
        updated_at=s.updated_at,
    )


def _validate_plant(db: Session, org_id: int, plant_id: int | None) -> None:
    if plant_id is None:
        return
    plant = db.get(ProcessingPlant, plant_id)
    if not plant or plant.organization_id != org_id:
        raise not_found("Processing plant")


@router.get("", response_model=Page[VillageSocietyOut])
def list_societies(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    q: str | None = None,
    is_active: bool | None = None,
    district: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    stmt = (
        select(VillageSociety)
        .options(joinedload(VillageSociety.processing_plant), joinedload(VillageSociety.centres))
        .where(VillageSociety.organization_id == user.organization_id)
    )
    if q:
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                VillageSociety.name.ilike(pat),
                VillageSociety.society_code.ilike(pat),
                VillageSociety.village.ilike(pat),
                VillageSociety.district.ilike(pat),
            )
        )
    if is_active is not None:
        stmt = stmt.where(VillageSociety.is_active.is_(is_active))
    if district:
        stmt = stmt.where(VillageSociety.district.ilike(f"%{district.strip()}%"))

    stmt = apply_sort(stmt, "name", "asc", {"name": VillageSociety.name}, "name")
    total = db.scalar(select(func.count()).select_from(stmt.options().order_by(None).subquery())) or 0
    rows = list(db.scalars(stmt.limit(page_size).offset((page - 1) * page_size)).unique().all())
    import math

    pages = max(1, math.ceil(total / page_size))
    return page_response([_society_out(s) for s in rows], total, page, page_size, pages)


@router.post("", response_model=VillageSocietyOut, status_code=status.HTTP_201_CREATED)
def create_society(
    body: VillageSocietyCreate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_admin)],
):
    dup = db.scalar(
        select(VillageSociety.id).where(
            VillageSociety.organization_id == admin.organization_id,
            VillageSociety.society_code == body.society_code,
        )
    )
    if dup:
        raise conflict(f"A village society with code '{body.society_code}' already exists.")
    _validate_plant(db, admin.organization_id, body.processing_plant_id)

    soc = VillageSociety(
        organization_id=admin.organization_id,
        society_code=body.society_code,
        name=body.name,
        village=body.village,
        taluk=body.taluk,
        district=body.district,
        state=body.state,
        active_farmer_count=body.active_farmer_count,
        daily_collection_limit_l=body.daily_collection_limit_l,
        route_name=body.route_name,
        processing_plant_id=body.processing_plant_id,
        is_active=body.is_active,
    )
    db.add(soc)
    db.flush()
    record_audit(
        db,
        action="SOCIETY_CREATED",
        organization_id=admin.organization_id,
        user_id=admin.id,
        entity_type="village_society",
        entity_id=soc.id,
        metadata={"society_code": soc.society_code},
        request=request,
    )
    db.commit()
    db.refresh(soc)
    _ = soc.processing_plant
    _ = soc.centres
    return _society_out(soc)


@router.get("/{society_id}", response_model=VillageSocietyOut)
def get_society(
    society_id: int,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
):
    soc = db.scalar(
        select(VillageSociety)
        .options(joinedload(VillageSociety.processing_plant), joinedload(VillageSociety.centres))
        .where(VillageSociety.id == society_id, VillageSociety.organization_id == user.organization_id)
    )
    if not soc:
        raise not_found("Village society")
    return _society_out(soc)


@router.put("/{society_id}", response_model=VillageSocietyOut)
def update_society(
    society_id: int,
    body: VillageSocietyUpdate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_admin)],
):
    soc = db.scalar(
        select(VillageSociety)
        .options(joinedload(VillageSociety.processing_plant), joinedload(VillageSociety.centres))
        .where(VillageSociety.id == society_id, VillageSociety.organization_id == admin.organization_id)
    )
    if not soc:
        raise not_found("Village society")

    if body.society_code != soc.society_code:
        dup = db.scalar(
            select(VillageSociety.id).where(
                VillageSociety.organization_id == admin.organization_id,
                VillageSociety.society_code == body.society_code,
                VillageSociety.id != soc.id,
            )
        )
        if dup:
            raise conflict(f"A village society with code '{body.society_code}' already exists.")
    _validate_plant(db, admin.organization_id, body.processing_plant_id)

    soc.society_code = body.society_code
    soc.name = body.name
    soc.village = body.village
    soc.taluk = body.taluk
    soc.district = body.district
    soc.state = body.state
    soc.active_farmer_count = body.active_farmer_count
    soc.daily_collection_limit_l = body.daily_collection_limit_l
    soc.route_name = body.route_name
    soc.processing_plant_id = body.processing_plant_id
    soc.is_active = body.is_active

    record_audit(
        db,
        action="SOCIETY_UPDATED",
        organization_id=admin.organization_id,
        user_id=admin.id,
        entity_type="village_society",
        entity_id=soc.id,
        metadata={"society_code": soc.society_code},
        request=request,
    )
    db.commit()
    db.refresh(soc)
    return _society_out(soc)
