"""Dashboard analytics service: overview KPIs, centre comparisons, forecast accuracy and outlook."""
from __future__ import annotations

from datetime import date, timedelta
from statistics import mean

from sqlalchemy import desc, select
from sqlalchemy.orm import Session, joinedload

from app.alerts.service import find_missing_entries
from app.capacity.service import evaluate_centre_capacity
from app.models import Alert, AlertStatus, CollectionCentre, Forecast, MilkCollection, RiskLevel, User
from app.security.deps import allowed_centre_ids, get_org_settings
from app.services.queries import fetch_actual_lookup, latest_forecasts_by_key
from app.services.serializers import serialize_alert, serialize_collection
from app.utils.common import daterange, local_today, utcnow

_RISK_ORDER = {
    RiskLevel.OVER_CAPACITY.value: 4,
    RiskLevel.HIGH_RISK.value: 3,
    RiskLevel.WARNING.value: 2,
    RiskLevel.UNKNOWN.value: 1,
    RiskLevel.NORMAL.value: 0,
}


def _load_centres_by_ids(db: Session, centre_ids: list[int]) -> list[CollectionCentre]:
    if not centre_ids:
        return []
    return list(
        db.scalars(
            select(CollectionCentre)
            .where(CollectionCentre.id.in_(centre_ids))
            .order_by(CollectionCentre.name)
        ).all()
    )


def get_dashboard_overview(db: Session, user: User) -> dict:
    """Computes top-level KPIs, capacity risk watchlist, recent alerts, and missing entries."""
    org_settings = get_org_settings(db, user.organization_id)
    today = local_today(org_settings.timezone)
    tomorrow = today + timedelta(days=1)
    now = utcnow()

    all_cids = allowed_centre_ids(db, user, None, active_only=False)
    active_cids = allowed_centre_ids(db, user, None, active_only=True)
    active_centres = _load_centres_by_ids(db, active_cids)

    today_rows = (
        db.execute(
            select(MilkCollection.shift, MilkCollection.quantity_l).where(
                MilkCollection.centre_id.in_(all_cids),
                MilkCollection.collection_date == today,
            )
        ).all()
        if all_cids
        else []
    )
    today_morning = round(sum(float(q) for s, q in today_rows if s == "MORNING"), 2)
    today_evening = round(sum(float(q) for s, q in today_rows if s == "EVENING"), 2)
    today_total = round(today_morning + today_evening, 2)

    cap_items = [evaluate_centre_capacity(db, c, tomorrow, org_settings, now=now) for c in active_centres]
    total_installed = round(sum(float(c.installed_capacity_l) for c in active_centres), 2)
    valid_caps = [it for it in cap_items if it["snapshot_status"] == "VALID"]
    total_available = round(sum(it["available_capacity_l"] or 0.0 for it in valid_caps), 2)
    centres_missing_cap = len(cap_items) - len(valid_caps)

    tomorrow_forecasts = (
        list(
            db.scalars(
                select(Forecast)
                .where(
                    Forecast.centre_id.in_(active_cids),
                    Forecast.target_date == tomorrow,
                    Forecast.shift == "DAILY",
                )
                .order_by(Forecast.generated_at.desc(), Forecast.id.desc())
            ).all()
        )
        if active_cids
        else []
    )
    latest_tomorrow: dict[int, Forecast] = {}
    for f in tomorrow_forecasts:
        latest_tomorrow.setdefault(f.centre_id, f)
    tomorrow_predicted = round(sum(float(f.predicted_litres) for f in latest_tomorrow.values()), 2)

    at_risk_cnt = sum(
        1
        for it in cap_items
        if it["risk_level"] in (RiskLevel.WARNING.value, RiskLevel.HIGH_RISK.value, RiskLevel.OVER_CAPACITY.value)
    )

    # Trailing 30-day accuracy metrics computed strictly from persisted DAILY forecasts paired with actuals.
    perf_start = today - timedelta(days=29)
    hist_f = (
        list(
            db.scalars(
                select(Forecast)
                .where(
                    Forecast.centre_id.in_(all_cids),
                    Forecast.shift == "DAILY",
                    Forecast.target_date >= perf_start,
                    Forecast.target_date <= today,
                )
                .order_by(Forecast.generated_at.desc(), Forecast.id.desc())
            ).all()
        )
        if all_cids
        else []
    )
    latest_hist = latest_forecasts_by_key(hist_f)
    actual_lookup = fetch_actual_lookup(db, all_cids, perf_start, today)

    abs_errs: list[float] = []
    act_vals: list[float] = []
    for (cid, d), f in latest_hist.items():
        actual = actual_lookup.get((cid, d, "DAILY"))
        if actual is not None:
            abs_errs.append(abs(actual - float(f.predicted_litres)))
            act_vals.append(actual)

    forecast_mae = round(sum(abs_errs) / len(abs_errs), 2) if abs_errs else None
    forecast_wape = round((sum(abs_errs) / sum(act_vals)) * 100.0, 2) if (abs_errs and sum(act_vals) > 0) else None

    latest_fc_ts = db.scalar(
        select(Forecast.generated_at)
        .where(Forecast.organization_id == user.organization_id)
        .order_by(desc(Forecast.generated_at))
        .limit(1)
    )

    highest_risk = sorted(
        cap_items,
        key=lambda x: (
            _RISK_ORDER.get(x["risk_level"], 0),
            x["utilization_pct"] if x["utilization_pct"] is not None else -1.0,
        ),
        reverse=True,
    )[:6]

    recent_alerts_rows = (
        list(
            db.scalars(
                select(Alert)
                .options(joinedload(Alert.centre), joinedload(Alert.acknowledger), joinedload(Alert.resolver))
                .where(Alert.organization_id == user.organization_id, Alert.centre_id.in_(all_cids))
                .order_by(Alert.created_at.desc())
                .limit(8)
            ).all()
        )
        if all_cids
        else []
    )
    open_alerts_cnt = (
        len(
            list(
                db.scalars(
                    select(Alert.id).where(
                        Alert.organization_id == user.organization_id,
                        Alert.centre_id.in_(all_cids),
                        Alert.status != AlertStatus.RESOLVED.value,
                    )
                ).all()
            )
        )
        if all_cids
        else 0
    )

    recent_col_rows = (
        list(
            db.scalars(
                select(MilkCollection)
                .options(joinedload(MilkCollection.centre), joinedload(MilkCollection.recorder))
                .where(MilkCollection.centre_id.in_(all_cids))
                .order_by(MilkCollection.collection_date.desc(), MilkCollection.created_at.desc())
                .limit(8)
            ).all()
        )
        if all_cids
        else []
    )

    missing_entries = find_missing_entries(db, centres=active_centres, org_settings=org_settings)

    return {
        "today": today,
        "tomorrow": tomorrow,
        "generated_at": now,
        "kpis": {
            "total_centres": len(all_cids),
            "active_centres": len(active_cids),
            "today_collection_l": today_total,
            "today_morning_l": today_morning,
            "today_evening_l": today_evening,
            "today_records": len(today_rows),
            "expected_records_today": len(active_cids) * 2,
            "tomorrow_predicted_l": tomorrow_predicted,
            "tomorrow_forecast_centres": len(latest_tomorrow),
            "total_installed_capacity_l": total_installed,
            "total_available_capacity_l": total_available,
            "centres_missing_capacity": centres_missing_cap,
            "at_risk_centres": at_risk_cnt,
            "forecast_wape_pct": forecast_wape,
            "forecast_mae_l": forecast_mae,
            "forecast_observations": len(abs_errs),
            "latest_forecast_generated_at": latest_fc_ts,
        },
        "highest_risk": highest_risk,
        "recent_alerts": [serialize_alert(a) for a in recent_alerts_rows],
        "recent_collections": [serialize_collection(c) for c in recent_col_rows],
        "missing_entries": missing_entries[:12],
        "open_alerts": open_alerts_cnt,
    }


def get_centre_comparison(
    db: Session,
    user: User,
    *,
    start_date: date,
    end_date: date,
) -> dict:
    """Aggregates procurement volume by shift and active days for authorized centres."""
    cids = allowed_centre_ids(db, user, None, active_only=False)
    centres = _load_centres_by_ids(db, cids)
    rows = (
        db.execute(
            select(
                MilkCollection.centre_id,
                MilkCollection.collection_date,
                MilkCollection.shift,
                MilkCollection.quantity_l,
            ).where(
                MilkCollection.centre_id.in_(cids),
                MilkCollection.collection_date >= start_date,
                MilkCollection.collection_date <= end_date,
            )
        ).all()
        if cids
        else []
    )
    agg: dict[int, dict] = {
        c.id: {
            "centre_id": c.id,
            "centre_name": c.name,
            "centre_code": c.centre_code,
            "total_l": 0.0,
            "morning_l": 0.0,
            "evening_l": 0.0,
            "days": set(),
            "installed_capacity_l": float(c.installed_capacity_l),
        }
        for c in centres
    }
    for cid, c_date, shift, qty in rows:
        q = float(qty)
        slot = agg[cid]
        slot["total_l"] += q
        if shift == "MORNING":
            slot["morning_l"] += q
        else:
            slot["evening_l"] += q
        slot["days"].add(c_date)

    items = [
        {
            "centre_id": v["centre_id"],
            "centre_name": v["centre_name"],
            "centre_code": v["centre_code"],
            "total_l": round(v["total_l"], 2),
            "morning_l": round(v["morning_l"], 2),
            "evening_l": round(v["evening_l"], 2),
            "average_daily_l": round(v["total_l"] / len(v["days"]), 2) if v["days"] else 0.0,
            "days_with_data": len(v["days"]),
            "installed_capacity_l": v["installed_capacity_l"],
        }
        for v in agg.values()
    ]
    items.sort(key=lambda x: x["total_l"], reverse=True)
    return {"start_date": start_date, "end_date": end_date, "items": items}


def get_dashboard_forecast_performance(
    db: Session,
    user: User,
    *,
    days: int,
    centre_id: int | None,
) -> dict:
    """Computes trailing daily actual-vs-predicted chart series and accuracy metrics."""
    org_settings = get_org_settings(db, user.organization_id)
    today = local_today(org_settings.timezone)
    s_date = today - timedelta(days=days - 1)
    cids = allowed_centre_ids(db, user, [centre_id] if centre_id is not None else None, active_only=False)
    if not cids:
        return {"series": [], "metrics": {"observation_count": 0, "mae": None, "wape": None, "bias_pct": None}}

    f_rows = list(
        db.scalars(
            select(Forecast)
            .where(
                Forecast.centre_id.in_(cids),
                Forecast.shift == "DAILY",
                Forecast.target_date >= s_date,
                Forecast.target_date <= today,
            )
            .order_by(Forecast.target_date.asc(), Forecast.generated_at.desc(), Forecast.id.desc())
        ).all()
    )
    latest_f = latest_forecasts_by_key(f_rows)
    actual_lookup = fetch_actual_lookup(db, cids, s_date, today)

    series = []
    abs_errs: list[float] = []
    signed_errs: list[float] = []
    tot_act = 0.0

    for d in daterange(s_date, today):
        day_pred = day_lo = day_hi = day_act = 0.0
        has_pred = has_act = False
        all_bounds = True

        for cid in cids:
            f = latest_f.get((cid, d))
            a = actual_lookup.get((cid, d, "DAILY"))
            if f:
                has_pred = True
                day_pred += float(f.predicted_litres)
                if f.lower_bound is not None and f.upper_bound is not None:
                    day_lo += float(f.lower_bound)
                    day_hi += float(f.upper_bound)
                else:
                    all_bounds = False
            if a is not None:
                has_act = True
                day_act += a
            if f and a is not None:
                abs_errs.append(abs(a - float(f.predicted_litres)))
                signed_errs.append(float(f.predicted_litres) - a)
                tot_act += a

        if has_pred or has_act:
            series.append(
                {
                    "date": d,
                    "actual_l": round(day_act, 2) if has_act else None,
                    "predicted_l": round(day_pred, 2) if has_pred else None,
                    "lower_l": round(day_lo, 2) if (has_pred and all_bounds) else None,
                    "upper_l": round(day_hi, 2) if (has_pred and all_bounds) else None,
                }
            )

    n = len(abs_errs)
    return {
        "series": series,
        "metrics": {
            "observation_count": n,
            "mae": round(sum(abs_errs) / n, 2) if n else None,
            "wape": round((sum(abs_errs) / tot_act) * 100.0, 2) if (n and tot_act > 0) else None,
            "bias_pct": round((sum(signed_errs) / tot_act) * 100.0, 2) if (n and tot_act > 0) else None,
        },
    }


def get_collection_trends(
    db: Session,
    user: User,
    *,
    start_date: date,
    end_date: date,
    centre_id: int | None,
) -> dict:
    """Computes daily shift breakdown and trailing 7-observation rolling average."""
    cids = allowed_centre_ids(db, user, [centre_id] if centre_id is not None else None, active_only=False)
    if not cids:
        return {"series": [], "rolling_7_day": []}

    rows = db.execute(
        select(MilkCollection.collection_date, MilkCollection.shift, MilkCollection.quantity_l).where(
            MilkCollection.centre_id.in_(cids),
            MilkCollection.collection_date >= start_date,
            MilkCollection.collection_date <= end_date,
        )
    ).all()

    by_day: dict[date, dict] = {}
    for d, shift, qty in rows:
        slot = by_day.setdefault(d, {"date": d, "morning_l": 0.0, "evening_l": 0.0, "total_l": 0.0})
        val = float(qty)
        if shift == "MORNING":
            slot["morning_l"] = round(slot["morning_l"] + val, 2)
        else:
            slot["evening_l"] = round(slot["evening_l"] + val, 2)
        slot["total_l"] = round(slot["total_l"] + val, 2)

    series = [by_day[d] for d in sorted(by_day)]
    rolling = [
        {"date": entry["date"], "value": round(mean(series[j]["total_l"] for j in range(max(0, i - 6), i + 1)), 2)}
        for i, entry in enumerate(series)
    ]
    return {"series": series, "rolling_7_day": rolling}


def get_forecast_outlook(
    db: Session,
    user: User,
    *,
    days: int,
    centre_id: int | None,
) -> dict:
    """Aggregates forward daily & shift forecast volumes across authorized active centres."""
    org_settings = get_org_settings(db, user.organization_id)
    tomorrow = local_today(org_settings.timezone) + timedelta(days=1)
    end_d = tomorrow + timedelta(days=days - 1)
    cids = allowed_centre_ids(db, user, [centre_id] if centre_id is not None else None, active_only=True)
    if not cids:
        return {"series": [], "generated_at": None}

    rows = list(
        db.scalars(
            select(Forecast)
            .where(
                Forecast.centre_id.in_(cids),
                Forecast.target_date >= tomorrow,
                Forecast.target_date <= end_d,
            )
            .order_by(Forecast.target_date.asc(), Forecast.generated_at.desc(), Forecast.id.desc())
        ).all()
    )
    latest = latest_forecasts_by_key(rows, include_shift=True)
    gen_at = max((f.generated_at for f in latest.values()), default=None)

    series = []
    for d in daterange(tomorrow, end_d):
        pred = m_sum = e_sum = lo_sum = hi_sum = 0.0
        all_bounds = True
        centres_covered = set()

        for cid in cids:
            fd = latest.get((cid, d, "DAILY"))
            fm = latest.get((cid, d, "MORNING"))
            fe = latest.get((cid, d, "EVENING"))
            if fd:
                centres_covered.add(cid)
                pred += float(fd.predicted_litres)
                if fd.lower_bound is not None and fd.upper_bound is not None:
                    lo_sum += float(fd.lower_bound)
                    hi_sum += float(fd.upper_bound)
                else:
                    all_bounds = False
            if fm:
                m_sum += float(fm.predicted_litres)
            if fe:
                e_sum += float(fe.predicted_litres)

        if centres_covered:
            series.append(
                {
                    "date": d,
                    "predicted_l": round(pred, 2),
                    "morning_l": round(m_sum, 2),
                    "evening_l": round(e_sum, 2),
                    "lower_l": round(lo_sum, 2) if all_bounds else None,
                    "upper_l": round(hi_sum, 2) if all_bounds else None,
                    "centres_covered": len(centres_covered),
                }
            )
    return {"series": series, "generated_at": gen_at}
