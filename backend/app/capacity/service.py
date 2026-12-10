"""Capacity intelligence: snapshots, available capacity, utilization and risk classification."""
from __future__ import annotations

from datetime import date, datetime
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, joinedload

from app.models import (
    CapacitySnapshot,
    CollectionCentre,
    Forecast,
    ForecastShift,
    OrganizationSettings,
    RiskLevel,
)
from app.utils.common import round_or_none, utcnow


def latest_snapshot_for_centre(db: Session, centre_id: int) -> CapacitySnapshot | None:
    return db.scalar(
        select(CapacitySnapshot)
        .options(joinedload(CapacitySnapshot.recorder))
        .where(CapacitySnapshot.centre_id == centre_id)
        .order_by(desc(CapacitySnapshot.snapshot_time), desc(CapacitySnapshot.id))
        .limit(1)
    )


def snapshot_to_dict(snap: CapacitySnapshot | None) -> dict | None:
    if not snap:
        return None
    return {
        "id": snap.id,
        "centre_id": snap.centre_id,
        "snapshot_time": snap.snapshot_time,
        "installed_capacity_l": float(snap.installed_capacity_l),
        "occupied_capacity_l": float(snap.occupied_capacity_l),
        "unavailable_capacity_l": float(snap.unavailable_capacity_l),
        "available_capacity_l": float(snap.available_capacity_l),
        "notes": snap.notes,
        "recorded_by": snap.recorded_by,
        "recorded_by_name": snap.recorder.name if snap.recorder else None,
        "created_at": snap.created_at,
    }


def _select_forecast_for_basis(
    forecasts_for_date: list[Forecast], capacity_basis: str
) -> tuple[Forecast | None, float | None]:
    """Selects the forecast matching the configured capacity_basis ('DAILY' or 'PEAK_SHIFT')."""
    if not forecasts_for_date:
        return None, None

    by_shift: dict[str, Forecast] = {}
    for f in forecasts_for_date:
        # Assume list is ordered newest-first; keep the latest per shift.
        by_shift.setdefault(f.shift, f)

    if capacity_basis == "PEAK_SHIFT":
        shift_candidates = [by_shift[s] for s in (ForecastShift.MORNING.value, ForecastShift.EVENING.value) if s in by_shift]
        if shift_candidates:
            peak = max(shift_candidates, key=lambda x: float(x.predicted_litres))
            return peak, float(peak.predicted_litres)

    if ForecastShift.DAILY.value in by_shift:
        daily = by_shift[ForecastShift.DAILY.value]
        return daily, float(daily.predicted_litres)

    shift_candidates = [by_shift[s] for s in (ForecastShift.MORNING.value, ForecastShift.EVENING.value) if s in by_shift]
    if shift_candidates:
        total = sum(float(x.predicted_litres) for x in shift_candidates)
        return shift_candidates[0], total

    return None, None


def classify_utilization(
    *,
    available_l: float,
    predicted_l: float,
    org_settings: OrganizationSettings,
) -> tuple[float | None, float, str, str]:
    """Pure, deterministic risk classification from available capacity and predicted milk."""
    warn_pct = float(org_settings.warning_threshold_pct)
    high_pct = float(org_settings.high_risk_threshold_pct)
    over_pct = float(org_settings.over_capacity_threshold_pct)

    if available_l <= 0:
        excess = round(max(0.0, predicted_l - max(0.0, available_l)), 2)
        if predicted_l > 0:
            return (
                None,
                excess,
                RiskLevel.OVER_CAPACITY.value,
                f"Available capacity is {available_l:.0f} L while {predicted_l:.0f} L is predicted to arrive.",
            )
        return (
            None,
            0.0,
            RiskLevel.HIGH_RISK.value,
            "Latest capacity snapshot reports zero available capacity.",
        )

    utilization = round((predicted_l / available_l) * 100.0, 2)
    excess = round(max(0.0, predicted_l - available_l), 2)

    if utilization > over_pct:
        return (
            utilization,
            excess,
            RiskLevel.OVER_CAPACITY.value,
            f"Predicted milk ({predicted_l:.0f} L) exceeds available capacity ({available_l:.0f} L) at {utilization:.1f}% (> {over_pct:.0f}%).",
        )
    if utilization >= high_pct:
        return (
            utilization,
            excess,
            RiskLevel.HIGH_RISK.value,
            f"Expected utilization is {utilization:.1f}%, at or above the high-risk threshold ({high_pct:.0f}%).",
        )
    if utilization >= warn_pct:
        return (
            utilization,
            excess,
            RiskLevel.WARNING.value,
            f"Expected utilization is {utilization:.1f}%, at or above the warning threshold ({warn_pct:.0f}%).",
        )
    return (
        utilization,
        excess,
        RiskLevel.NORMAL.value,
        f"Expected utilization is {utilization:.1f}%, within normal limits (< {warn_pct:.0f}%).",
    )


def evaluate_centre_capacity(
    db: Session,
    centre: CollectionCentre,
    target_date: date,
    org_settings: OrganizationSettings,
    *,
    now: datetime | None = None,
) -> dict:
    """Computes full capacity intelligence status for a single centre on target_date."""
    now = now or utcnow()
    snap = latest_snapshot_for_centre(db, centre.id)

    forecasts_for_date = list(
        db.scalars(
            select(Forecast)
            .where(Forecast.centre_id == centre.id, Forecast.target_date == target_date)
            .order_by(desc(Forecast.generated_at), desc(Forecast.id))
        ).all()
    )
    forecast_obj, predicted_l = _select_forecast_for_basis(forecasts_for_date, org_settings.capacity_basis)

    max_age_h = int(org_settings.capacity_snapshot_max_age_hours)
    snapshot_status = "MISSING"
    age_hours: float | None = None
    occupied_l: float | None = None
    unavailable_l: float | None = None
    available_l: float | None = None

    if snap is not None:
        age_hours = round((now - snap.snapshot_time).total_seconds() / 3600.0, 2)
        if age_hours <= max_age_h:
            snapshot_status = "VALID"
            occupied_l = float(snap.occupied_capacity_l)
            unavailable_l = float(snap.unavailable_capacity_l)
            available_l = float(snap.available_capacity_l)
        else:
            snapshot_status = "STALE"

    utilization_pct: float | None = None
    excess_l: float | None = None
    risk_level = RiskLevel.UNKNOWN.value

    if snapshot_status == "MISSING":
        risk_reason = "No capacity snapshot has been recorded. Capacity cannot be assumed free."
    elif snapshot_status == "STALE":
        risk_reason = f"Latest capacity snapshot is {age_hours:.1f} hours old (exceeds {max_age_h}h freshness limit)."
    elif predicted_l is None:
        risk_reason = f"No forecast has been generated for {target_date.isoformat()}."
    else:
        utilization_pct, excess_l, risk_level, risk_reason = classify_utilization(
            available_l=available_l,  # type: ignore[arg-type]
            predicted_l=predicted_l,
            org_settings=org_settings,
        )

    return {
        "centre_id": centre.id,
        "centre_name": centre.name,
        "centre_code": centre.centre_code,
        "installed_capacity_l": float(centre.installed_capacity_l),
        "snapshot": snapshot_to_dict(snap),
        "snapshot_status": snapshot_status,
        "snapshot_age_hours": age_hours,
        "occupied_capacity_l": occupied_l,
        "unavailable_capacity_l": unavailable_l,
        "available_capacity_l": available_l,
        "target_date": target_date,
        "forecast_id": forecast_obj.id if forecast_obj else None,
        "predicted_milk_l": round_or_none(predicted_l, 2),
        "capacity_basis": org_settings.capacity_basis,
        "utilization_pct": utilization_pct,
        "excess_l": excess_l,
        "risk_level": risk_level,
        "risk_reason": risk_reason,
    }
