"""Capacity intelligence endpoints: overview, centre status, snapshots, history."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, joinedload

from app.alerts.service import evaluate_capacity_and_forecast_alerts
from app.capacity.service import evaluate_centre_capacity, snapshot_to_dict
from app.core.errors import validation_error
from app.database.session import get_db
from app.models import CapacitySnapshot, CollectionCentre, Forecast, MilkCollection, RiskLevel, User
from app.schemas.domain import SnapshotCreate, SnapshotOut
from app.security.deps import (
    allowed_centre_ids,
    get_authorized_centre,
    get_current_user,
    get_org_settings,
    resolve_operator_centre_id,
)
from app.services.audit import record_audit
from app.utils.common import local_today, resolve_range, round_or_none, utcnow

router = APIRouter(prefix="/capacity", tags=["Capacity Intelligence"])


def _evaluate_authorized_centres(db: Session, user: User, target_date: date | None) -> tuple[date, list[dict], object]:
    org_settings = get_org_settings(db, user.organization_id)
    t_date = target_date or (local_today(org_settings.timezone) + timedelta(days=1))
    cids = allowed_centre_ids(db, user, None, active_only=True)
    if not cids:
        return t_date, [], org_settings
    centres = list(db.scalars(select(CollectionCentre).where(CollectionCentre.id.in_(cids)).order_by(CollectionCentre.name)).all())
    now = utcnow()
    items = [evaluate_centre_capacity(db, c, t_date, org_settings, now=now) for c in centres]
    return t_date, items, org_settings


@router.get("/overview")
def capacity_overview(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    target_date: date | None = None,
):
    t_date, items, org_settings = _evaluate_authorized_centres(db, user, target_date)

    risk_counts = {r.value: 0 for r in RiskLevel}
    total_installed = 0.0
    total_available = 0.0
    total_occupied = 0.0
    total_unavailable = 0.0
    total_predicted = 0.0
    valid_cap = 0
    missing_cap = 0
    with_forecast = 0

    for it in items:
        total_installed += it["installed_capacity_l"]
        if it["snapshot_status"] == "VALID":
            valid_cap += 1
            total_available += it["available_capacity_l"] or 0.0
            total_occupied += it["occupied_capacity_l"] or 0.0
            total_unavailable += it["unavailable_capacity_l"] or 0.0
        else:
            missing_cap += 1
        if it["predicted_milk_l"] is not None:
            with_forecast += 1
            total_predicted += it["predicted_milk_l"]
        risk_counts[it["risk_level"]] = risk_counts.get(it["risk_level"], 0) + 1

    return {
        "target_date": t_date,
        "total_installed_l": round(total_installed, 2),
        "total_available_l": round(total_available, 2),
        "total_occupied_l": round(total_occupied, 2),
        "total_unavailable_l": round(total_unavailable, 2),
        "total_predicted_l": round(total_predicted, 2),
        "centres_total": len(items),
        "centres_with_capacity_data": valid_cap,
        "centres_missing_capacity": missing_cap,
        "centres_with_forecast": with_forecast,
        "risk_counts": risk_counts,
        "thresholds": {
            "warning_threshold_pct": float(org_settings.warning_threshold_pct),
            "high_risk_threshold_pct": float(org_settings.high_risk_threshold_pct),
            "over_capacity_threshold_pct": float(org_settings.over_capacity_threshold_pct),
            "capacity_basis": org_settings.capacity_basis,
            "capacity_snapshot_max_age_hours": int(org_settings.capacity_snapshot_max_age_hours),
        },
    }


@router.get("/centres")
def capacity_centres(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    target_date: date | None = None,
):
    t_date, items, _ = _evaluate_authorized_centres(db, user, target_date)
    return {"target_date": t_date, "items": items}


@router.post("/snapshot", response_model=SnapshotOut, status_code=status.HTTP_201_CREATED)
def record_capacity_snapshot(
    body: SnapshotCreate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
):
    target_centre_id = resolve_operator_centre_id(user, body.centre_id)
    centre = get_authorized_centre(db, user, target_centre_id)

    installed = float(body.installed_capacity_l if body.installed_capacity_l is not None else centre.installed_capacity_l)
    occupied = float(body.occupied_capacity_l)
    unavailable = float(body.unavailable_capacity_l)

    if occupied + unavailable > installed:
        raise validation_error(
            f"Occupied ({occupied:.0f} L) plus unavailable ({unavailable:.0f} L) cannot exceed installed capacity ({installed:.0f} L).",
            [{"field": "occupied_capacity_l", "message": "exceeds installed capacity"}],
        )

    available = round(installed - occupied - unavailable, 2)
    snap_time = body.snapshot_time or utcnow()
    snap = CapacitySnapshot(
        organization_id=user.organization_id,
        centre_id=centre.id,
        snapshot_time=snap_time,
        installed_capacity_l=installed,
        occupied_capacity_l=occupied,
        unavailable_capacity_l=unavailable,
        available_capacity_l=available,
        notes=body.notes,
        recorded_by=user.id,
    )
    db.add(snap)
    db.flush()

    org_settings = get_org_settings(db, user.organization_id)
    tomorrow = local_today(org_settings.timezone) + timedelta(days=1)
    evaluate_capacity_and_forecast_alerts(
        db,
        organization_id=user.organization_id,
        centres=[centre],
        target_date=tomorrow,
        org_settings=org_settings,
    )

    record_audit(
        db,
        action="CAPACITY_SNAPSHOT_RECORDED",
        organization_id=user.organization_id,
        user_id=user.id,
        entity_type="capacity_snapshot",
        entity_id=snap.id,
        metadata={
            "centre_id": centre.id,
            "installed_l": installed,
            "occupied_l": occupied,
            "unavailable_l": unavailable,
            "available_l": available,
        },
        request=request,
    )
    db.commit()
    db.refresh(snap)
    _ = snap.recorder
    return SnapshotOut(**snapshot_to_dict(snap))


@router.get("/history/{centre_id}")
def capacity_history(
    centre_id: int,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    start_date: date | None = None,
    end_date: date | None = None,
):
    centre = get_authorized_centre(db, user, centre_id)
    org_settings = get_org_settings(db, user.organization_id)
    today = local_today(org_settings.timezone)
    s_date, e_date = resolve_range(start_date, end_date, 30, today)

    snaps = list(
        db.scalars(
            select(CapacitySnapshot)
            .options(joinedload(CapacitySnapshot.recorder))
            .where(CapacitySnapshot.centre_id == centre.id)
            .order_by(desc(CapacitySnapshot.snapshot_time), desc(CapacitySnapshot.id))
            .limit(100)
        ).all()
    )

    # Trend across [s_date, e_date]: daily snapshot (latest up to day) + predicted + actual milk
    snaps_asc = sorted(snaps, key=lambda s: s.snapshot_time)
    forecasts = list(
        db.scalars(
            select(Forecast)
            .where(
                Forecast.centre_id == centre.id,
                Forecast.shift == "DAILY",
                Forecast.target_date >= s_date,
                Forecast.target_date <= e_date,
            )
            .order_by(Forecast.target_date.asc(), Forecast.generated_at.desc())
        ).all()
    )
    fc_by_day: dict[date, float] = {}
    for f in forecasts:
        fc_by_day.setdefault(f.target_date, float(f.predicted_litres))

    actual_rows = db.execute(
        select(MilkCollection.collection_date, MilkCollection.quantity_l).where(
            MilkCollection.centre_id == centre.id,
            MilkCollection.collection_date >= s_date,
            MilkCollection.collection_date <= e_date,
        )
    ).all()
    act_by_day: dict[date, float] = {}
    for d, q in actual_rows:
        act_by_day[d] = round(act_by_day.get(d, 0.0) + float(q), 2)

    snap_by_day: dict[date, CapacitySnapshot] = {}
    for s in snaps_asc:
        snap_by_day[s.snapshot_time.date()] = s

    trend = []
    cur = s_date
    last_snap: CapacitySnapshot | None = None
    for s in snaps_asc:
        if s.snapshot_time.date() < s_date:
            last_snap = s
    while cur <= e_date:
        if cur in snap_by_day:
            last_snap = snap_by_day[cur]
        pred = fc_by_day.get(cur)
        act = act_by_day.get(cur)
        avail = float(last_snap.available_capacity_l) if last_snap else None
        occ = float(last_snap.occupied_capacity_l) if last_snap else None
        load_ref = pred if pred is not None else act
        util = round((load_ref / avail) * 100.0, 2) if (avail and avail > 0 and load_ref is not None) else None
        trend.append(
            {
                "date": cur,
                "available_capacity_l": avail,
                "occupied_capacity_l": occ,
                "predicted_milk_l": round_or_none(pred, 2),
                "actual_milk_l": round_or_none(act, 2),
                "utilization_pct": util,
            }
        )
        cur += timedelta(days=1)

    return {
        "centre_id": centre.id,
        "items": [snapshot_to_dict(s) for s in snaps],
        "trend": trend,
    }
