"""Deterministic anomaly detection and capacity/forecast alert engine.

All alerts are transparent decision-support signals derived from statistical
comparisons and configured business thresholds. Never framed as confirmed incidents.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from statistics import mean

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.capacity.service import evaluate_centre_capacity
from app.models import (
    Alert,
    AlertSeverity,
    AlertStatus,
    AlertType,
    CollectionCentre,
    Forecast,
    ForecastShift,
    MilkCollection,
    OrganizationSettings,
    RiskLevel,
    Shift,
)
from app.services.planning import compute_surplus_and_shortfall
from app.services.seasonal import build_seasonal_summary
from app.utils.common import daterange, local_now, utcnow


def _upsert_alert(
    db: Session,
    *,
    organization_id: int,
    centre_id: int,
    dedup_key: str,
    alert_type: str,
    severity: str,
    title: str,
    message: str,
    recommendation: str | None,
    forecast_id: int | None = None,
    capacity_snapshot_id: int | None = None,
    collection_id: int | None = None,
    target_date: date | None = None,
    shift: str | None = None,
    expected_milk_l: float | None = None,
    available_capacity_l: float | None = None,
    excess_l: float | None = None,
    utilization_pct: float | None = None,
    details: dict | None = None,
) -> tuple[Alert, bool, bool]:
    """Creates a new alert or updates the existing unresolved alert for the same dedup_key.

    Returns (alert, created, updated).
    """
    existing = db.scalar(
        select(Alert).where(
            Alert.organization_id == organization_id,
            Alert.dedup_key == dedup_key,
            Alert.status != AlertStatus.RESOLVED.value,
        )
    )
    if existing is not None:
        existing.severity = severity
        existing.title = title
        existing.message = message
        existing.recommendation = recommendation
        existing.forecast_id = forecast_id or existing.forecast_id
        existing.capacity_snapshot_id = capacity_snapshot_id or existing.capacity_snapshot_id
        existing.collection_id = collection_id or existing.collection_id
        existing.expected_milk_l = expected_milk_l
        existing.available_capacity_l = available_capacity_l
        existing.excess_l = excess_l
        existing.utilization_pct = utilization_pct
        existing.details = details or existing.details
        existing.occurrence_count += 1
        existing.updated_at = utcnow()
        return existing, False, True

    alert = Alert(
        organization_id=organization_id,
        centre_id=centre_id,
        forecast_id=forecast_id,
        capacity_snapshot_id=capacity_snapshot_id,
        collection_id=collection_id,
        type=alert_type,
        severity=severity,
        title=title,
        message=message,
        recommendation=recommendation,
        target_date=target_date,
        shift=shift,
        expected_milk_l=expected_milk_l,
        available_capacity_l=available_capacity_l,
        excess_l=excess_l,
        utilization_pct=utilization_pct,
        details=details or {},
        dedup_key=dedup_key,
        status=AlertStatus.OPEN.value,
    )
    db.add(alert)
    db.flush()
    return alert, True, False


def find_missing_entries(
    db: Session,
    *,
    centres: list[CollectionCentre],
    org_settings: OrganizationSettings,
    now_utc: datetime | None = None,
) -> list[dict]:
    """Identifies missing shift entries within missing_lookback_days for active centres with prior history."""
    if not centres:
        return []
    now_local = local_now(org_settings.timezone) if now_utc is None else now_utc
    today = now_local.date()
    lookback = int(org_settings.missing_lookback_days)
    start_d = today - timedelta(days=lookback)

    centre_ids = [c.id for c in centres]
    centres_with_history = set(
        db.scalars(
            select(MilkCollection.centre_id)
            .where(MilkCollection.centre_id.in_(centre_ids), MilkCollection.collection_date < today)
            .distinct()
        ).all()
    )
    if not centres_with_history:
        return []

    existing_keys = set(
        db.execute(
            select(MilkCollection.centre_id, MilkCollection.collection_date, MilkCollection.shift).where(
                MilkCollection.centre_id.in_(centres_with_history),
                MilkCollection.collection_date >= start_d,
                MilkCollection.collection_date <= today,
            )
        ).all()
    )

    missing: list[dict] = []
    for c in centres:
        if c.id not in centres_with_history:
            continue
        for d in daterange(start_d, today):
            for shift_name, cutoff_h in (
                (Shift.MORNING.value, int(org_settings.morning_cutoff_hour)),
                (Shift.EVENING.value, int(org_settings.evening_cutoff_hour)),
            ):
                if d == today and now_local.hour < cutoff_h:
                    continue
                if (c.id, d, shift_name) not in existing_keys:
                    missing.append(
                        {
                            "centre_id": c.id,
                            "centre_name": c.name,
                            "centre_code": c.centre_code,
                            "date": d,
                            "shift": shift_name,
                        }
                    )
    missing.sort(key=lambda m: (m["date"], m["centre_code"], m["shift"]), reverse=True)
    return missing


def evaluate_capacity_and_forecast_alerts(
    db: Session,
    *,
    organization_id: int,
    centres: list[CollectionCentre],
    target_date: date,
    org_settings: OrganizationSettings,
) -> tuple[list[Alert], int, int]:
    """Evaluates capacity risks, capacity data quality, forecast uncertainty and missing entries."""
    alerts: list[Alert] = []
    created_cnt = 0
    updated_cnt = 0

    for centre in centres:
        cap = evaluate_centre_capacity(db, centre, target_date, org_settings)
        snap_id = cap["snapshot"]["id"] if cap["snapshot"] else None

        if cap["snapshot_status"] in ("MISSING", "STALE"):
            al, cr, up = _upsert_alert(
                db,
                organization_id=organization_id,
                centre_id=centre.id,
                dedup_key=f"cap-unavail:{centre.id}",
                alert_type=AlertType.CAPACITY_DATA_UNAVAILABLE.value,
                severity=AlertSeverity.WARNING.value,
                title=f"Capacity data {cap['snapshot_status'].lower()} — {centre.name}",
                message=cap["risk_reason"],
                recommendation="Record a current storage/chilling tank occupancy snapshot before relying on utilization metrics.",
                capacity_snapshot_id=snap_id,
                target_date=target_date,
                details={"snapshot_status": cap["snapshot_status"], "snapshot_age_hours": cap["snapshot_age_hours"]},
            )
            alerts.append(al)
            created_cnt += int(cr)
            updated_cnt += int(up)
        elif cap["predicted_milk_l"] is not None:
            risk = cap["risk_level"]
            if risk == RiskLevel.OVER_CAPACITY.value:
                al, cr, up = _upsert_alert(
                    db,
                    organization_id=organization_id,
                    centre_id=centre.id,
                    dedup_key=f"cap-over:{centre.id}:{target_date.isoformat()}",
                    alert_type=AlertType.OVER_CAPACITY_RISK.value,
                    severity=AlertSeverity.CRITICAL.value,
                    title=f"Over-capacity risk at {centre.name} ({target_date.isoformat()})",
                    message=cap["risk_reason"],
                    recommendation="Review tank dispatch schedule, chilling readiness, or manual tanker diversion options with union operations.",
                    forecast_id=cap["forecast_id"],
                    capacity_snapshot_id=snap_id,
                    target_date=target_date,
                    shift=org_settings.capacity_basis,
                    expected_milk_l=cap["predicted_milk_l"],
                    available_capacity_l=cap["available_capacity_l"],
                    excess_l=cap["excess_l"],
                    utilization_pct=cap["utilization_pct"],
                    details={"risk_level": risk, "capacity_basis": org_settings.capacity_basis},
                )
                alerts.append(al)
                created_cnt += int(cr)
                updated_cnt += int(up)
            elif risk in (RiskLevel.HIGH_RISK.value, RiskLevel.WARNING.value):
                sev = AlertSeverity.HIGH.value if risk == RiskLevel.HIGH_RISK.value else AlertSeverity.WARNING.value
                al, cr, up = _upsert_alert(
                    db,
                    organization_id=organization_id,
                    centre_id=centre.id,
                    dedup_key=f"cap-warn:{centre.id}:{target_date.isoformat()}",
                    alert_type=AlertType.CAPACITY_WARNING.value,
                    severity=sev,
                    title=f"{'High-risk' if risk == RiskLevel.HIGH_RISK.value else 'Near-capacity'} utilization at {centre.name}",
                    message=cap["risk_reason"],
                    recommendation="Verify scheduled milk dispatch before next intake window to maintain safe chilling headroom.",
                    forecast_id=cap["forecast_id"],
                    capacity_snapshot_id=snap_id,
                    target_date=target_date,
                    shift=org_settings.capacity_basis,
                    expected_milk_l=cap["predicted_milk_l"],
                    available_capacity_l=cap["available_capacity_l"],
                    excess_l=cap["excess_l"],
                    utilization_pct=cap["utilization_pct"],
                    details={"risk_level": risk, "capacity_basis": org_settings.capacity_basis},
                )
                alerts.append(al)
                created_cnt += int(cr)
                updated_cnt += int(up)

        # Forecast uncertainty check
        latest_daily = db.scalar(
            select(Forecast)
            .where(
                Forecast.centre_id == centre.id,
                Forecast.target_date == target_date,
                Forecast.shift == ForecastShift.DAILY.value,
            )
            .order_by(desc(Forecast.generated_at), desc(Forecast.id))
            .limit(1)
        )
        if latest_daily is not None:
            cv_thresh = float(org_settings.uncertainty_cv_pct) / 100.0
            high_cv = latest_daily.coefficient_of_variation is not None and float(latest_daily.coefficient_of_variation) >= cv_thresh
            weak_data = latest_daily.data_sufficiency in ("LIMITED", "INSUFFICIENT") or latest_daily.is_fallback
            if high_cv or weak_data:
                reasons = []
                if weak_data:
                    reasons.append(f"data sufficiency is {latest_daily.data_sufficiency}")
                if high_cv:
                    reasons.append(
                        f"historical variability (CV {float(latest_daily.coefficient_of_variation) * 100:.1f}%) exceeds {float(org_settings.uncertainty_cv_pct):.0f}%"
                    )
                al, cr, up = _upsert_alert(
                    db,
                    organization_id=organization_id,
                    centre_id=centre.id,
                    dedup_key=f"fc-uncert:{centre.id}:{target_date.isoformat()}",
                    alert_type=AlertType.HIGH_FORECAST_UNCERTAINTY.value,
                    severity=AlertSeverity.WARNING.value if high_cv else AlertSeverity.INFO.value,
                    title=f"High forecast uncertainty — {centre.name} ({target_date.isoformat()})",
                    message=f"Statistical forecast uncertainty is elevated because {' and '.join(reasons)}.",
                    recommendation="Review recent shift logs and keep additional chilling buffer when planning operations.",
                    forecast_id=latest_daily.id,
                    target_date=target_date,
                    expected_milk_l=float(latest_daily.predicted_litres),
                    details={
                        "data_sufficiency": latest_daily.data_sufficiency,
                        "is_fallback": latest_daily.is_fallback,
                        "coefficient_of_variation": latest_daily.coefficient_of_variation,
                    },
                )
                alerts.append(al)
                created_cnt += int(cr)
                updated_cnt += int(up)

    # Missing entries
    for m in find_missing_entries(db, centres=centres, org_settings=org_settings):
        al, cr, up = _upsert_alert(
            db,
            organization_id=organization_id,
            centre_id=m["centre_id"],
            dedup_key=f"missing:{m['centre_id']}:{m['date'].isoformat()}:{m['shift']}",
            alert_type=AlertType.MISSING_COLLECTION.value,
            severity=AlertSeverity.WARNING.value,
            title=f"Missing {m['shift'].lower()} collection entry — {m['centre_name']}",
            message=f"No {m['shift'].lower()} milk collection record was found for {m['date'].isoformat()} after the configured cutoff.",
            recommendation="Confirm with the centre operator whether collection occurred or was recorded late.",
            target_date=m["date"],
            shift=m["shift"],
            details={"date": m["date"].isoformat(), "shift": m["shift"]},
        )
        alerts.append(al)
        created_cnt += int(cr)
        updated_cnt += int(up)

    # Agritech seasonal, environmental, weather-availability & union surplus/shortfall checks
    if centres:
        anchor_centre = centres[0]
        as_of = local_now(org_settings.timezone).date()
        seasonal = build_seasonal_summary(
            db,
            organization_id=organization_id,
            as_of_date=as_of,
            org_settings=org_settings,
        )
        if seasonal["turning_point_detected"]:
            al, cr, up = _upsert_alert(
                db,
                organization_id=organization_id,
                centre_id=anchor_centre.id,
                dedup_key=f"monsoon:{organization_id}:{as_of.strftime('%Y-%m')}",
                alert_type=AlertType.MONSOON_TRANSITION.value,
                severity=AlertSeverity.WARNING.value,
                title=f"Seasonal / monsoon transition detected ({seasonal['monsoon_status']})",
                message=" ".join(seasonal["turning_point_reasons"]),
                recommendation="Switch forecasting runs to Seasonal Multi-Factor mode and verify standby tanker & chilling headroom.",
                target_date=target_date,
                details={"monsoon_status": seasonal["monsoon_status"], "observed_rainfall_7d_mm": seasonal["observed_rainfall_7d_mm"]},
            )
            alerts.append(al)
            created_cnt += int(cr)
            updated_cnt += int(up)

        if seasonal["weather_observed_count"] == 0:
            al, cr, up = _upsert_alert(
                db,
                organization_id=organization_id,
                centre_id=anchor_centre.id,
                dedup_key=f"weather-unavail:{organization_id}",
                alert_type=AlertType.WEATHER_DATA_UNAVAILABLE.value,
                severity=AlertSeverity.INFO.value,
                title="Weather observations unavailable",
                message="No observed weather records exist for the past 30 days. Seasonal forecasting will rely on local intake history alone.",
                recommendation="Sync weather via Open-Meteo or enter manual district rainfall & temperature observations.",
                target_date=target_date,
            )
            alerts.append(al)
            created_cnt += int(cr)
            updated_cnt += int(up)

        fodder = seasonal.get("latest_fodder_availability")
        if fodder in ("SHORTAGE", "CRITICAL"):
            al, cr, up = _upsert_alert(
                db,
                organization_id=organization_id,
                centre_id=anchor_centre.id,
                dedup_key=f"fodder:{organization_id}:{fodder}",
                alert_type=AlertType.FODDER_SHORTAGE.value,
                severity=AlertSeverity.HIGH.value if fodder == "CRITICAL" else AlertSeverity.WARNING.value,
                title=f"Fodder {fodder.lower()} reported",
                message=f"Latest union environmental observation reports fodder availability as {fodder}. Supply yields may soften if shortages persist.",
                recommendation="Coordinate dry/green fodder supply support through village societies and monitor shortfall exposure.",
                target_date=target_date,
            )
            alerts.append(al)
            created_cnt += int(cr)
            updated_cnt += int(up)

        herd = seasonal.get("latest_herd_health")
        thi = seasonal.get("heat_stress_thi")
        if herd in ("HEAT_STRESS", "MODERATE_ISSUE", "DISEASE_OUTBREAK") or (thi is not None and thi >= 80.0):
            al, cr, up = _upsert_alert(
                db,
                organization_id=organization_id,
                centre_id=anchor_centre.id,
                dedup_key=f"herd:{organization_id}:{herd or 'THI'}",
                alert_type=AlertType.HERD_HEALTH_CONCERN.value,
                severity=AlertSeverity.HIGH.value if herd == "DISEASE_OUTBREAK" else AlertSeverity.WARNING.value,
                title="Herd health / heat-stress indicator flagged",
                message=(
                    f"Latest herd health status: {herd or 'Normal'} (THI: {thi if thi is not None else 'N/A'}). "
                    "Statistical signal for veterinary & procurement review."
                ),
                recommendation="Engage animal husbandry teams at affected village societies and verify intake trends.",
                target_date=target_date,
            )
            alerts.append(al)
            created_cnt += int(cr)
            updated_cnt += int(up)

        plan = compute_surplus_and_shortfall(
            db,
            organization_id=organization_id,
            target_date=target_date,
            org_settings=org_settings,
            centres=centres,
        )
        if plan["potential_surplus_l"] >= float(org_settings.surplus_alert_threshold_l):
            caution = (
                f" Existing milk powder inventory ({plan['milk_powder_inventory_tonnes']:.1f} t) is already elevated; prioritise liquid evacuation or external sales first."
                if plan["powder_inventory_high"]
                else " Coordinate pre-booked tanker dispatch and plant throughput."
            )
            al, cr, up = _upsert_alert(
                db,
                organization_id=organization_id,
                centre_id=anchor_centre.id,
                dedup_key=f"surplus:{organization_id}:{target_date.isoformat()}",
                alert_type=AlertType.POTENTIAL_SURPLUS.value,
                severity=AlertSeverity.HIGH.value,
                title=f"Potential union milk surplus ({plan['potential_surplus_l']:,.0f} L) on {target_date.isoformat()}",
                message=(
                    f"Predicted procurement ({plan['predicted_procurement_l']:,.0f} L) exceeds current chilling/handling limits "
                    f"with estimated {plan['tanker_summary']['estimated_additional_loads']} tanker load(s) needed.{caution}"
                ),
                recommendation="Review Tanker Planning and Processing & Inventory before milk arrives.",
                target_date=target_date,
                expected_milk_l=plan["predicted_procurement_l"],
                available_capacity_l=plan["available_chilling_capacity_l"],
                excess_l=plan["potential_surplus_l"],
            )
            alerts.append(al)
            created_cnt += int(cr)
            updated_cnt += int(up)

        if plan["potential_shortfall_l"] > 0:
            al, cr, up = _upsert_alert(
                db,
                organization_id=organization_id,
                centre_id=anchor_centre.id,
                dedup_key=f"shortfall:{organization_id}:{target_date.isoformat()}",
                alert_type=AlertType.POTENTIAL_SHORTFALL.value,
                severity=AlertSeverity.HIGH.value,
                title=f"Potential milk shortfall ({plan['potential_shortfall_l']:,.0f} L) on {target_date.isoformat()}",
                message=(
                    f"Predicted procurement ({plan['predicted_procurement_l']:,.0f} L) is below committed requirement "
                    f"({plan['committed_requirement_l']:,.0f} L)."
                ),
                recommendation="Alert procurement managers early, inspect high-yield societies, and review usable stock.",
                target_date=target_date,
                expected_milk_l=plan["predicted_procurement_l"],
                excess_l=plan["potential_shortfall_l"],
            )
            alerts.append(al)
            created_cnt += int(cr)
            updated_cnt += int(up)

    db.flush()
    return alerts, created_cnt, updated_cnt


def evaluate_collection_anomalies(
    db: Session,
    *,
    collection: MilkCollection,
    org_settings: OrganizationSettings,
) -> list[Alert]:
    """Deterministic anomaly checks run when a collection is recorded or corrected."""
    created_or_updated: list[Alert] = []
    min_obs = int(org_settings.min_observations)
    comp_weeks = int(org_settings.comparable_weeks)

    prior_rows = db.execute(
        select(MilkCollection.collection_date, MilkCollection.quantity_l)
        .where(
            MilkCollection.centre_id == collection.centre_id,
            MilkCollection.shift == collection.shift,
            MilkCollection.collection_date < collection.collection_date,
        )
        .order_by(MilkCollection.collection_date.asc())
    ).all()

    target_wd = collection.collection_date.weekday()
    comp_vals = [float(q) for d, q in prior_rows if d.weekday() == target_wd][-comp_weeks:]
    qty = float(collection.quantity_l)

    if len(comp_vals) >= min_obs:
        baseline = mean(comp_vals)
        if baseline > 0:
            pct_diff = ((qty - baseline) / baseline) * 100.0
            inc_thresh = float(org_settings.anomaly_increase_pct)
            dec_thresh = float(org_settings.anomaly_decrease_pct)
            if pct_diff >= inc_thresh:
                sev = AlertSeverity.HIGH.value if pct_diff >= inc_thresh * 2 else AlertSeverity.WARNING.value
                al, _, _ = _upsert_alert(
                    db,
                    organization_id=collection.organization_id,
                    centre_id=collection.centre_id,
                    dedup_key=f"anom-inc:{collection.centre_id}:{collection.collection_date.isoformat()}:{collection.shift}",
                    alert_type=AlertType.UNUSUAL_INCREASE.value,
                    severity=sev,
                    title=f"Unusual {collection.shift.lower()} intake increase ({pct_diff:+.1f}%)",
                    message=(
                        f"Statistical observation: {qty:.1f} L is {pct_diff:.1f}% above the recent comparable-weekday "
                        f"average ({baseline:.1f} L across {len(comp_vals)} observations). This is not a confirmed incident."
                    ),
                    recommendation="Verify entry accuracy and check downstream chilling headroom for the next shift.",
                    collection_id=collection.id,
                    target_date=collection.collection_date,
                    shift=collection.shift,
                    expected_milk_l=round(baseline, 2),
                    details={"observed_l": qty, "baseline_l": round(baseline, 2), "pct_change": round(pct_diff, 2)},
                )
                created_or_updated.append(al)
            elif pct_diff <= -dec_thresh:
                sev = AlertSeverity.HIGH.value if abs(pct_diff) >= dec_thresh * 1.5 else AlertSeverity.WARNING.value
                al, _, _ = _upsert_alert(
                    db,
                    organization_id=collection.organization_id,
                    centre_id=collection.centre_id,
                    dedup_key=f"anom-dec:{collection.centre_id}:{collection.collection_date.isoformat()}:{collection.shift}",
                    alert_type=AlertType.UNUSUAL_DECREASE.value,
                    severity=sev,
                    title=f"Unusual {collection.shift.lower()} intake decrease ({pct_diff:.1f}%)",
                    message=(
                        f"Statistical observation: {qty:.1f} L is {abs(pct_diff):.1f}% below the recent comparable-weekday "
                        f"average ({baseline:.1f} L across {len(comp_vals)} observations). This is not a confirmed incident."
                    ),
                    recommendation="Verify whether entry is partial/incorrect or reflects local supply change before updating plans.",
                    collection_id=collection.id,
                    target_date=collection.collection_date,
                    shift=collection.shift,
                    expected_milk_l=round(baseline, 2),
                    details={"observed_l": qty, "baseline_l": round(baseline, 2), "pct_change": round(pct_diff, 2)},
                )
                created_or_updated.append(al)

    # Sustained trend check across two consecutive windows
    tw = int(org_settings.trend_window_days)
    all_vals = [float(q) for _, q in prior_rows] + [qty]
    if len(all_vals) >= tw * 2:
        recent_win = all_vals[-tw:]
        prev_win = all_vals[-tw * 2 : -tw]
        prev_avg = mean(prev_win)
        recent_avg = mean(recent_win)
        if prev_avg > 0:
            trend_pct = ((recent_avg - prev_avg) / prev_avg) * 100.0
            if abs(trend_pct) >= float(org_settings.trend_change_pct):
                direction = "upward" if trend_pct > 0 else "downward"
                al, _, _ = _upsert_alert(
                    db,
                    organization_id=collection.organization_id,
                    centre_id=collection.centre_id,
                    dedup_key=f"anom-trend:{collection.centre_id}:{collection.shift}:{direction}",
                    alert_type=AlertType.UNUSUAL_TREND.value,
                    severity=AlertSeverity.INFO.value,
                    title=f"Sustained {direction} {collection.shift.lower()} trend ({trend_pct:+.1f}%)",
                    message=(
                        f"Statistical signal: {tw}-observation rolling mean ({recent_avg:.1f} L) shifted {trend_pct:+.1f}% "
                        f"versus the prior {tw} observations ({prev_avg:.1f} L)."
                    ),
                    recommendation="Review updated forecasts and adjust capacity planning if the shift persists.",
                    collection_id=collection.id,
                    target_date=collection.collection_date,
                    shift=collection.shift,
                    details={
                        "recent_avg_l": round(recent_avg, 2),
                        "previous_avg_l": round(prev_avg, 2),
                        "trend_pct": round(trend_pct, 2),
                        "window": tw,
                    },
                )
                created_or_updated.append(al)

    db.flush()
    return created_or_updated
