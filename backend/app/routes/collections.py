"""Milk collection entry, history, summary, correction workflow and CSV export."""
from __future__ import annotations

import csv
from datetime import date, timedelta
import io
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.alerts.service import evaluate_collection_anomalies
from app.core.errors import conflict, forbidden, not_found, validation_error
from app.database.session import get_db
from app.models import CollectionCentre, CollectionCorrection, MilkCollection, Organization, Role, User
from app.schemas.common import Page
from app.schemas.domain import (
    CollectionCorrect,
    CollectionCreate,
    CollectionDetail,
    CollectionImportRequest,
    CollectionOut,
    CollectionSummary,
    DailyTotal,
)
from app.security.deps import (
    get_authorized_centre,
    get_current_user,
    get_org_settings,
    require_admin,
    require_manager_or_admin,
    resolve_operator_centre_id,
)
from app.services.audit import record_audit
from app.services.serializers import serialize_collection, serialize_correction
from app.utils.common import apply_sort, local_today, page_response, paginate, resolve_range
from app.utils.csv_export import render_csv

router = APIRouter(prefix="/collections", tags=["Milk Collections"])


def _base_filtered_stmt(
    db: Session,
    user: User,
    centre_id: int | None,
    shift: str | None,
    start_date: date | None,
    end_date: date | None,
    q: str | None,
):
    stmt = (
        select(MilkCollection)
        .join(CollectionCentre, MilkCollection.centre_id == CollectionCentre.id)
        .options(joinedload(MilkCollection.centre), joinedload(MilkCollection.recorder))
        .where(MilkCollection.organization_id == user.organization_id)
    )
    if user.role == Role.OPERATOR.value:
        if user.centre_id is None:
            return None
        if centre_id is not None and centre_id != user.centre_id:
            raise forbidden("You can only view collections for your assigned centre.")
        stmt = stmt.where(MilkCollection.centre_id == user.centre_id)
    elif centre_id is not None:
        get_authorized_centre(db, user, centre_id)
        stmt = stmt.where(MilkCollection.centre_id == centre_id)

    if shift:
        if shift not in ("MORNING", "EVENING"):
            raise validation_error("shift must be MORNING or EVENING")
        stmt = stmt.where(MilkCollection.shift == shift)
    if start_date:
        stmt = stmt.where(MilkCollection.collection_date >= start_date)
    if end_date:
        stmt = stmt.where(MilkCollection.collection_date <= end_date)
    if q:
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                CollectionCentre.name.ilike(pat),
                CollectionCentre.centre_code.ilike(pat),
                MilkCollection.notes.ilike(pat),
            )
        )
    return stmt


@router.get("", response_model=Page[CollectionOut])
def list_collections(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    centre_id: int | None = None,
    shift: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    q: str | None = None,
    sort_by: str | None = "collection_date",
    sort_dir: str = Query("desc", pattern="^(asc|desc)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    stmt = _base_filtered_stmt(db, user, centre_id, shift, start_date, end_date, q)
    if stmt is None:
        return page_response([], 0, page, page_size, 1)

    stmt = apply_sort(
        stmt,
        sort_by,
        sort_dir,
        {
            "collection_date": MilkCollection.collection_date,
            "quantity_l": MilkCollection.quantity_l,
            "shift": MilkCollection.shift,
            "centre_name": CollectionCentre.name,
            "created_at": MilkCollection.created_at,
        },
        "collection_date",
    )
    if sort_by in (None, "collection_date"):
        stmt = stmt.order_by(MilkCollection.shift.asc(), MilkCollection.id.desc())
    elif sort_by == "created_at":
        stmt = stmt.order_by(MilkCollection.collection_date.desc(), MilkCollection.id.desc())

    rows, total, pages = paginate(db, stmt, page, page_size)
    return page_response([serialize_collection(r[0]) for r in rows], total, page, page_size, pages)


@router.post("", response_model=CollectionOut, status_code=status.HTTP_201_CREATED)
def create_collection(
    body: CollectionCreate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
):
    target_centre_id = resolve_operator_centre_id(user, body.centre_id)
    centre = get_authorized_centre(db, user, target_centre_id)
    if not centre.is_active:
        raise conflict("Cannot record milk collection for an inactive collection centre.")

    org_settings = get_org_settings(db, user.organization_id)
    today = local_today(org_settings.timezone)
    if body.collection_date > today:
        raise validation_error(
            "Collection date cannot be in the future.",
            [{"field": "collection_date", "message": "cannot be in the future"}],
        )
    if user.role == Role.OPERATOR.value:
        earliest = today - timedelta(days=int(org_settings.operator_backdate_days))
        if body.collection_date < earliest:
            raise validation_error(
                f"Operators cannot back-date entries beyond {org_settings.operator_backdate_days} days. Contact an administrator.",
                [{"field": "collection_date", "message": "exceeds back-date limit"}],
            )

    existing = db.scalar(
        select(MilkCollection).where(
            MilkCollection.centre_id == centre.id,
            MilkCollection.collection_date == body.collection_date,
            MilkCollection.shift == body.shift,
        )
    )
    if existing:
        raise conflict(
            f"A {body.shift.lower()} collection record already exists for {centre.name} on {body.collection_date.isoformat()}. "
            "Use the authorized correction workflow to update an existing entry.",
            code="DUPLICATE_COLLECTION",
            details={"existing_id": existing.id},
        )

    rec = MilkCollection(
        organization_id=user.organization_id,
        centre_id=centre.id,
        collection_date=body.collection_date,
        shift=body.shift,
        quantity_l=body.quantity_l,
        farmer_count=body.farmer_count,
        contributing_farmer_count=body.contributing_farmer_count,
        fat_pct=body.fat_pct,
        snf_pct=body.snf_pct,
        notes=body.notes,
        recorded_by=user.id,
    )
    db.add(rec)
    db.flush()

    evaluate_collection_anomalies(db, collection=rec, org_settings=org_settings)
    record_audit(
        db,
        action="COLLECTION_CREATED",
        organization_id=user.organization_id,
        user_id=user.id,
        entity_type="milk_collection",
        entity_id=rec.id,
        metadata={
            "centre_id": centre.id,
            "date": body.collection_date.isoformat(),
            "shift": body.shift,
            "quantity_l": body.quantity_l,
        },
        request=request,
    )
    db.commit()
    db.refresh(rec)
    _ = rec.centre
    _ = rec.recorder
    return serialize_collection(rec)


@router.get("/summary", response_model=CollectionSummary)
def collection_summary(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    centre_id: int | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    shift: str | None = None,
):
    org_settings = get_org_settings(db, user.organization_id)
    today = local_today(org_settings.timezone)
    s_date, e_date = resolve_range(start_date, end_date, 30, today)

    stmt = _base_filtered_stmt(db, user, centre_id, shift, s_date, e_date, None)
    if stmt is None:
        return CollectionSummary(
            start_date=s_date,
            end_date=e_date,
            centre_id=None,
            total_l=0.0,
            morning_l=0.0,
            evening_l=0.0,
            record_count=0,
            days_with_data=0,
            average_daily_l=None,
            max_daily_l=None,
            max_daily_date=None,
            daily=[],
        )

    rows = list(db.scalars(stmt.order_by(MilkCollection.collection_date.asc())).all())
    by_day: dict[date, dict] = {}
    morning_sum = 0.0
    evening_sum = 0.0

    for r in rows:
        q = float(r.quantity_l)
        slot = by_day.setdefault(
            r.collection_date,
            {"date": r.collection_date, "morning_l": None, "evening_l": None, "total_l": 0.0, "record_count": 0},
        )
        if r.shift == "MORNING":
            slot["morning_l"] = round((slot["morning_l"] or 0.0) + q, 2)
            morning_sum += q
        else:
            slot["evening_l"] = round((slot["evening_l"] or 0.0) + q, 2)
            evening_sum += q
        slot["total_l"] = round(slot["total_l"] + q, 2)
        slot["record_count"] += 1

    daily_list = [DailyTotal(**v) for v in sorted(by_day.values(), key=lambda x: x["date"])]
    total_l = round(morning_sum + evening_sum, 2)
    days_with = len(daily_list)
    avg_daily = round(total_l / days_with, 2) if days_with > 0 else None
    max_day = max(daily_list, key=lambda d: d.total_l) if daily_list else None

    effective_centre = user.centre_id if user.role == Role.OPERATOR.value else centre_id
    return CollectionSummary(
        start_date=s_date,
        end_date=e_date,
        centre_id=effective_centre,
        total_l=total_l,
        morning_l=round(morning_sum, 2),
        evening_l=round(evening_sum, 2),
        record_count=len(rows),
        days_with_data=days_with,
        average_daily_l=avg_daily,
        max_daily_l=max_day.total_l if max_day else None,
        max_daily_date=max_day.date if max_day else None,
        daily=daily_list,
    )


@router.get("/export")
def export_collections_csv(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    centre_id: int | None = None,
    shift: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
):
    org_settings = get_org_settings(db, user.organization_id)
    today = local_today(org_settings.timezone)
    s_date, e_date = resolve_range(start_date, end_date, 30, today, max_days=366)

    stmt = _base_filtered_stmt(db, user, centre_id, shift, s_date, e_date, None)
    rows = [] if stmt is None else list(db.scalars(stmt.order_by(MilkCollection.collection_date.asc(), MilkCollection.shift.asc())).all())
    org = db.get(Organization, user.organization_id)

    total_qty = round(sum(float(r.quantity_l) for r in rows), 2)
    csv_text = render_csv(
        meta_lines=[
            ("Report", "Milk Collection History"),
            ("Organization", org.name if org else ""),
            ("Date Range", f"{s_date.isoformat()} to {e_date.isoformat()}"),
            ("Shift Filter", shift or "ALL"),
            ("Records", str(len(rows))),
        ],
        headers=[
            "Collection Date",
            "Centre Code",
            "Centre Name",
            "Shift",
            "Quantity (L)",
            "Farmer Count",
            "Corrections",
            "Recorded By",
            "Notes",
        ],
        rows=[
            [
                r.collection_date.isoformat(),
                r.centre.centre_code,
                r.centre.name,
                r.shift,
                f"{float(r.quantity_l):.2f}",
                r.farmer_count if r.farmer_count is not None else "",
                r.correction_count,
                r.recorder.name if r.recorder else "",
                r.notes or "",
            ]
            for r in rows
        ],
        totals_row=["TOTAL", "", "", "", f"{total_qty:.2f}", "", "", "", ""],
    )
    filename = f"milkcast_collections_{s_date.isoformat()}_{e_date.isoformat()}.csv"
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{collection_id}", response_model=CollectionDetail)
def get_collection(
    collection_id: int,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
):
    rec = db.scalar(
        select(MilkCollection)
        .options(
            joinedload(MilkCollection.centre),
            joinedload(MilkCollection.recorder),
            joinedload(MilkCollection.corrections).joinedload(CollectionCorrection.corrector),
        )
        .where(MilkCollection.id == collection_id, MilkCollection.organization_id == user.organization_id)
    )
    if not rec:
        raise not_found("Collection record")
    if user.role == Role.OPERATOR.value and rec.centre_id != user.centre_id:
        raise forbidden("You can only view collections for your assigned centre.")

    base = serialize_collection(rec).model_dump()
    base["corrections"] = [serialize_correction(c) for c in rec.corrections]
    return CollectionDetail(**base)


@router.put("/{collection_id}", response_model=CollectionDetail)
def correct_collection(
    collection_id: int,
    body: CollectionCorrect,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_admin)],
):
    rec = db.scalar(
        select(MilkCollection)
        .options(
            joinedload(MilkCollection.centre),
            joinedload(MilkCollection.recorder),
            joinedload(MilkCollection.corrections).joinedload(CollectionCorrection.corrector),
        )
        .where(MilkCollection.id == collection_id, MilkCollection.organization_id == admin.organization_id)
    )
    if not rec:
        raise not_found("Collection record")

    correction = CollectionCorrection(
        organization_id=admin.organization_id,
        collection_id=rec.id,
        previous_quantity_l=float(rec.quantity_l),
        new_quantity_l=body.quantity_l,
        previous_farmer_count=rec.farmer_count,
        new_farmer_count=body.farmer_count,
        previous_notes=rec.notes,
        new_notes=body.notes,
        reason=body.reason,
        corrected_by=admin.id,
    )
    db.add(correction)

    prev_qty = float(rec.quantity_l)
    rec.quantity_l = body.quantity_l
    rec.farmer_count = body.farmer_count
    rec.contributing_farmer_count = body.contributing_farmer_count
    rec.fat_pct = body.fat_pct
    rec.snf_pct = body.snf_pct
    rec.notes = body.notes
    rec.correction_count += 1

    org_settings = get_org_settings(db, admin.organization_id)
    evaluate_collection_anomalies(db, collection=rec, org_settings=org_settings)

    record_audit(
        db,
        action="COLLECTION_CORRECTED",
        organization_id=admin.organization_id,
        user_id=admin.id,
        entity_type="milk_collection",
        entity_id=rec.id,
        metadata={"previous_quantity_l": prev_qty, "new_quantity_l": body.quantity_l, "reason": body.reason},
        request=request,
    )
    db.commit()
    db.expire(rec)
    return get_collection(collection_id, db, admin)


@router.post("/import")
def import_collections_csv(
    body: CollectionImportRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_manager_or_admin)],
):
    """Imports historical shift collection rows from CSV text cleanly without overwriting duplicates."""
    lines = [ln for ln in body.csv_text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    if not lines:
        raise validation_error("CSV payload contains no data rows")

    reader = csv.DictReader(io.StringIO("\n".join(lines)))
    if not reader.fieldnames:
        raise validation_error("CSV header row is required")

    centres_by_code = {
        c.centre_code.upper(): c
        for c in db.scalars(
            select(CollectionCentre).where(CollectionCentre.organization_id == user.organization_id)
        ).all()
    }
    org_settings = get_org_settings(db, user.organization_id)
    today = local_today(org_settings.timezone)

    imported = 0
    skipped_duplicates = 0
    errors: list[dict] = []

    for row_num, raw in enumerate(reader, start=2):
        norm = {k.strip().lower(): (v.strip() if v is not None else "") for k, v in raw.items() if k}
        code = (norm.get("centre_code") or norm.get("centre") or "").upper()
        date_str = norm.get("collection_date") or norm.get("date") or ""
        shift = (norm.get("shift") or "").upper()
        qty_str = norm.get("quantity_l") or norm.get("quantity") or ""

        centre = centres_by_code.get(code)
        if not centre:
            errors.append({"row": row_num, "reason": f"Unknown centre_code '{code}'"})
            continue
        try:
            c_date = date.fromisoformat(date_str)
        except ValueError:
            errors.append({"row": row_num, "reason": f"Invalid ISO date '{date_str}'"})
            continue
        if c_date > today:
            errors.append({"row": row_num, "reason": "Collection date cannot be in the future"})
            continue
        if shift not in ("MORNING", "EVENING"):
            errors.append({"row": row_num, "reason": f"Invalid shift '{shift}'"})
            continue
        try:
            qty = float(qty_str)
            if qty < 0:
                raise ValueError("negative")
        except ValueError:
            errors.append({"row": row_num, "reason": f"Invalid quantity '{qty_str}'"})
            continue

        dup = db.scalar(
            select(MilkCollection.id).where(
                MilkCollection.centre_id == centre.id,
                MilkCollection.collection_date == c_date,
                MilkCollection.shift == shift,
            )
        )
        if dup:
            if body.skip_duplicates:
                skipped_duplicates += 1
                continue
            errors.append({"row": row_num, "reason": "Duplicate collection entry"})
            continue

        farmers_raw = norm.get("farmer_count") or norm.get("farmers") or ""
        farmer_cnt = int(farmers_raw) if farmers_raw.isdigit() else None

        db.add(
            MilkCollection(
                organization_id=user.organization_id,
                centre_id=centre.id,
                collection_date=c_date,
                shift=shift,
                quantity_l=round(qty, 2),
                farmer_count=farmer_cnt,
                notes=norm.get("notes") or None,
                recorded_by=user.id,
            )
        )
        imported += 1

    record_audit(
        db,
        action="COLLECTIONS_CSV_IMPORTED",
        organization_id=user.organization_id,
        user_id=user.id,
        entity_type="milk_collection",
        metadata={"imported": imported, "skipped_duplicates": skipped_duplicates, "errors": len(errors)},
        request=request,
    )
    db.commit()
    return {"imported": imported, "skipped_duplicates": skipped_duplicates, "errors": errors[:50]}
