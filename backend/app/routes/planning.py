"""Surplus/shortfall, tanker planning, processing plants, product inventory & commitments endpoints."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import conflict, not_found
from app.database.session import get_db
from app.models import (
    InventoryRecord,
    ProcessingPlant,
    SupplyCommitment,
    TankerAssignment,
    TankerRecord,
    User,
)
from app.schemas.domain import (
    InventoryCreate,
    InventoryOut,
    ProcessingPlantCreate,
    ProcessingPlantOut,
    ProcessingPlantUpdate,
    SupplyCommitmentCreate,
    SupplyCommitmentOut,
    TankerAssignmentCreate,
    TankerAssignmentOut,
    TankerAssignmentStatusUpdate,
    TankerCreate,
    TankerOut,
)
from app.security.deps import (
    get_authorized_centre,
    get_org_settings,
    require_admin,
    require_manager_or_admin,
)
from app.services.audit import record_audit
from app.services.planning import (
    compute_processing_inventory_overview,
    compute_surplus_and_shortfall,
    compute_tanker_requirements,
)
from app.utils.common import local_today

router = APIRouter(tags=["Operations Planning"])


# --- Surplus & Shortfall Planning -----------------------------------------------------


@router.get("/planning/surplus")
def get_surplus_overview(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_manager_or_admin)],
    target_date: date | None = None,
):
    org_settings = get_org_settings(db, user.organization_id)
    t_date = target_date or (local_today(org_settings.timezone) + timedelta(days=1))
    return compute_surplus_and_shortfall(db, organization_id=user.organization_id, target_date=t_date, org_settings=org_settings)


@router.get("/planning/shortfall")
def get_shortfall_overview(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_manager_or_admin)],
    target_date: date | None = None,
):
    return get_surplus_overview(db, user, target_date=target_date)


@router.get("/planning/commitments", response_model=list[SupplyCommitmentOut])
def list_commitments(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_manager_or_admin)],
):
    rows = db.scalars(
        select(SupplyCommitment)
        .where(SupplyCommitment.organization_id == user.organization_id)
        .order_by(SupplyCommitment.target_date.desc(), SupplyCommitment.id.desc())
        .limit(50)
    ).all()
    return [SupplyCommitmentOut.model_validate(r) for r in rows]


@router.post("/planning/commitments", response_model=SupplyCommitmentOut, status_code=status.HTTP_201_CREATED)
def create_commitment(
    body: SupplyCommitmentCreate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_manager_or_admin)],
):
    row = SupplyCommitment(
        organization_id=user.organization_id,
        target_date=body.target_date,
        commitment_type=body.commitment_type,
        committed_litres=body.committed_litres,
        notes=body.notes,
        created_by=user.id,
    )
    db.add(row)
    db.flush()
    record_audit(
        db,
        action="COMMITMENT_CREATED",
        organization_id=user.organization_id,
        user_id=user.id,
        entity_type="supply_commitment",
        entity_id=row.id,
        metadata={"target_date": body.target_date.isoformat(), "committed_litres": body.committed_litres},
        request=request,
    )
    db.commit()
    db.refresh(row)
    return SupplyCommitmentOut.model_validate(row)


# --- Tanker & Transportation Planning -------------------------------------------------


@router.get("/transport/tankers", response_model=list[TankerOut])
def list_tankers(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_manager_or_admin)],
):
    rows = db.scalars(
        select(TankerRecord)
        .where(TankerRecord.organization_id == user.organization_id)
        .order_by(TankerRecord.tanker_code)
    ).all()
    return [TankerOut.model_validate(r) for r in rows]


@router.post("/transport/tankers", response_model=TankerOut, status_code=status.HTTP_201_CREATED)
def create_tanker(
    body: TankerCreate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_admin)],
):
    dup = db.scalar(
        select(TankerRecord.id).where(
            TankerRecord.organization_id == admin.organization_id,
            TankerRecord.tanker_code == body.tanker_code,
        )
    )
    if dup:
        raise conflict(f"Tanker code '{body.tanker_code}' already exists.")
    row = TankerRecord(
        organization_id=admin.organization_id,
        tanker_code=body.tanker_code,
        registration_no=body.registration_no,
        capacity_l=body.capacity_l,
        status=body.status,
        home_location=body.home_location,
        cost_per_trip=body.cost_per_trip,
        is_active=body.is_active,
    )
    db.add(row)
    db.flush()
    record_audit(
        db,
        action="TANKER_CREATED",
        organization_id=admin.organization_id,
        user_id=admin.id,
        entity_type="tanker_record",
        entity_id=row.id,
        metadata={"tanker_code": row.tanker_code, "capacity_l": row.capacity_l},
        request=request,
    )
    db.commit()
    db.refresh(row)
    return TankerOut.model_validate(row)


@router.get("/transport/requirements")
def get_tanker_requirements_endpoint(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_manager_or_admin)],
    target_date: date | None = None,
):
    org_settings = get_org_settings(db, user.organization_id)
    t_date = target_date or (local_today(org_settings.timezone) + timedelta(days=1))
    return compute_tanker_requirements(db, organization_id=user.organization_id, target_date=t_date, org_settings=org_settings)


@router.post("/transport/assignments", response_model=TankerAssignmentOut, status_code=status.HTTP_201_CREATED)
def create_tanker_assignment(
    body: TankerAssignmentCreate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_manager_or_admin)],
):
    centre = get_authorized_centre(db, user, body.centre_id)
    tanker = None
    if body.tanker_id is not None:
        tanker = db.get(TankerRecord, body.tanker_id)
        if not tanker or tanker.organization_id != user.organization_id:
            raise not_found("Tanker")
    plant = None
    if body.processing_plant_id is not None:
        plant = db.get(ProcessingPlant, body.processing_plant_id)
        if not plant or plant.organization_id != user.organization_id:
            raise not_found("Processing plant")

    row = TankerAssignment(
        organization_id=user.organization_id,
        tanker_id=tanker.id if tanker else None,
        centre_id=centre.id,
        processing_plant_id=plant.id if plant else None,
        assignment_date=body.assignment_date,
        planned_litres=body.planned_litres,
        status="PLANNED",
        is_hired_estimate=body.is_hired_estimate,
        estimated_cost=body.estimated_cost,
        notes=body.notes,
        created_by=user.id,
    )
    db.add(row)
    db.flush()
    record_audit(
        db,
        action="TANKER_ASSIGNMENT_CREATED",
        organization_id=user.organization_id,
        user_id=user.id,
        entity_type="tanker_assignment",
        entity_id=row.id,
        metadata={"centre_id": centre.id, "planned_litres": body.planned_litres, "date": body.assignment_date.isoformat()},
        request=request,
    )
    db.commit()
    db.refresh(row)
    return TankerAssignmentOut(
        id=row.id,
        tanker_id=row.tanker_id,
        tanker_code=tanker.tanker_code if tanker else "HIRED-ESTIMATE",
        centre_id=centre.id,
        centre_name=centre.name,
        processing_plant_id=row.processing_plant_id,
        processing_plant_name=plant.name if plant else None,
        assignment_date=row.assignment_date,
        planned_litres=float(row.planned_litres),
        status=row.status,
        is_hired_estimate=row.is_hired_estimate,
        estimated_cost=row.estimated_cost,
        notes=row.notes,
        created_at=row.created_at,
    )


@router.patch("/transport/assignments/{assignment_id}", response_model=TankerAssignmentOut)
def update_tanker_assignment_status(
    assignment_id: int,
    body: TankerAssignmentStatusUpdate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_manager_or_admin)],
):
    row = db.get(TankerAssignment, assignment_id)
    if not row or row.organization_id != user.organization_id:
        raise not_found("Tanker assignment")
    row.status = body.status
    record_audit(
        db,
        action="TANKER_ASSIGNMENT_UPDATED",
        organization_id=user.organization_id,
        user_id=user.id,
        entity_type="tanker_assignment",
        entity_id=row.id,
        metadata={"status": body.status},
        request=request,
    )
    db.commit()
    db.refresh(row)
    return TankerAssignmentOut(
        id=row.id,
        tanker_id=row.tanker_id,
        tanker_code=row.tanker.tanker_code if row.tanker else "HIRED-ESTIMATE",
        centre_id=row.centre_id,
        centre_name=row.centre.name,
        processing_plant_id=row.processing_plant_id,
        processing_plant_name=row.processing_plant.name if row.processing_plant else None,
        assignment_date=row.assignment_date,
        planned_litres=float(row.planned_litres),
        status=row.status,
        is_hired_estimate=row.is_hired_estimate,
        estimated_cost=row.estimated_cost,
        notes=row.notes,
        created_at=row.created_at,
    )


# --- Processing Plants & Product Inventory --------------------------------------------


@router.get("/processing/plants", response_model=list[ProcessingPlantOut])
def list_processing_plants(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_manager_or_admin)],
):
    rows = db.scalars(
        select(ProcessingPlant)
        .where(ProcessingPlant.organization_id == user.organization_id)
        .order_by(ProcessingPlant.name)
    ).all()
    return [ProcessingPlantOut.model_validate(r) for r in rows]


@router.post("/processing/plants", response_model=ProcessingPlantOut, status_code=status.HTTP_201_CREATED)
def create_processing_plant(
    body: ProcessingPlantCreate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_admin)],
):
    dup = db.scalar(
        select(ProcessingPlant.id).where(
            ProcessingPlant.organization_id == admin.organization_id,
            ProcessingPlant.plant_code == body.plant_code,
        )
    )
    if dup:
        raise conflict(f"Processing plant '{body.plant_code}' already exists.")
    plant = ProcessingPlant(organization_id=admin.organization_id, **body.model_dump())
    db.add(plant)
    db.flush()
    record_audit(
        db,
        action="PLANT_CREATED",
        organization_id=admin.organization_id,
        user_id=admin.id,
        entity_type="processing_plant",
        entity_id=plant.id,
        metadata={"plant_code": plant.plant_code, "daily_processing_capacity_l": plant.daily_processing_capacity_l},
        request=request,
    )
    db.commit()
    db.refresh(plant)
    return ProcessingPlantOut.model_validate(plant)


@router.put("/processing/plants/{plant_id}", response_model=ProcessingPlantOut)
def update_processing_plant(
    plant_id: int,
    body: ProcessingPlantUpdate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_admin)],
):
    plant = db.get(ProcessingPlant, plant_id)
    if not plant or plant.organization_id != admin.organization_id:
        raise not_found("Processing plant")
    if body.plant_code != plant.plant_code:
        dup = db.scalar(
            select(ProcessingPlant.id).where(
                ProcessingPlant.organization_id == admin.organization_id,
                ProcessingPlant.plant_code == body.plant_code,
                ProcessingPlant.id != plant.id,
            )
        )
        if dup:
            raise conflict(f"Processing plant '{body.plant_code}' already exists.")
    for k, v in body.model_dump().items():
        setattr(plant, k, v)
    record_audit(
        db,
        action="PLANT_UPDATED",
        organization_id=admin.organization_id,
        user_id=admin.id,
        entity_type="processing_plant",
        entity_id=plant.id,
        metadata={"plant_code": plant.plant_code},
        request=request,
    )
    db.commit()
    db.refresh(plant)
    return ProcessingPlantOut.model_validate(plant)


@router.get("/processing/overview")
def get_processing_overview_endpoint(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_manager_or_admin)],
    target_date: date | None = None,
):
    org_settings = get_org_settings(db, user.organization_id)
    t_date = target_date or (local_today(org_settings.timezone) + timedelta(days=1))
    plan = compute_surplus_and_shortfall(db, organization_id=user.organization_id, target_date=t_date, org_settings=org_settings)
    return compute_processing_inventory_overview(
        db,
        organization_id=user.organization_id,
        target_date=t_date,
        org_settings=org_settings,
        predicted_union_l=plan["predicted_procurement_l"],
    )


@router.post("/inventory", response_model=InventoryOut, status_code=status.HTTP_201_CREATED)
def record_inventory(
    body: InventoryCreate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_manager_or_admin)],
):
    plant = None
    if body.processing_plant_id is not None:
        plant = db.get(ProcessingPlant, body.processing_plant_id)
        if not plant or plant.organization_id != user.organization_id:
            raise not_found("Processing plant")

    rec = InventoryRecord(
        organization_id=user.organization_id,
        processing_plant_id=plant.id if plant else None,
        record_date=body.record_date,
        raw_milk_received_l=body.raw_milk_received_l,
        raw_milk_processed_l=body.raw_milk_processed_l,
        raw_milk_pending_l=body.raw_milk_pending_l,
        milk_powder_tonnes=body.milk_powder_tonnes,
        butter_tonnes=body.butter_tonnes,
        powder_sales_tonnes=body.powder_sales_tonnes,
        butter_sales_tonnes=body.butter_sales_tonnes,
        source="OBSERVED_MANUAL",
        notes=body.notes,
        recorded_by=user.id,
    )
    db.add(rec)
    db.flush()
    record_audit(
        db,
        action="INVENTORY_RECORDED",
        organization_id=user.organization_id,
        user_id=user.id,
        entity_type="inventory_record",
        entity_id=rec.id,
        metadata={"record_date": body.record_date.isoformat(), "powder_t": body.milk_powder_tonnes, "butter_t": body.butter_tonnes},
        request=request,
    )
    db.commit()
    db.refresh(rec)
    return InventoryOut(
        id=rec.id,
        processing_plant_id=rec.processing_plant_id,
        processing_plant_name=plant.name if plant else "Union Pool",
        record_date=rec.record_date,
        raw_milk_received_l=rec.raw_milk_received_l,
        raw_milk_processed_l=rec.raw_milk_processed_l,
        raw_milk_pending_l=rec.raw_milk_pending_l,
        milk_powder_tonnes=rec.milk_powder_tonnes,
        butter_tonnes=rec.butter_tonnes,
        powder_sales_tonnes=rec.powder_sales_tonnes,
        butter_sales_tonnes=rec.butter_sales_tonnes,
        source=rec.source,
        notes=rec.notes,
        recorded_by_name=user.name,
        created_at=rec.created_at,
    )
