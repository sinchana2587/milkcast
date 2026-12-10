"""Reporting & analytics builders for procurement, forecast error and capacity reports."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.capacity.service import evaluate_centre_capacity
from app.core.errors import not_found, validation_error
from app.models import (
    CollectionCentre,
    Forecast,
    MilkCollection,
    Organization,
    OrganizationSettings,
    RiskLevel,
    User,
    WeatherObservation,
)
from app.security.deps import get_authorized_centre, get_org_settings
from app.services.planning import (
    compute_processing_inventory_overview,
    compute_surplus_and_shortfall,
    compute_tanker_requirements,
)
from app.services.queries import fetch_actual_lookup, latest_forecasts_by_key
from app.utils.common import local_today, resolve_range, utcnow

REPORT_CATALOG = [
    {"type": "daily-procurement", "title": "Daily Procurement Report", "description": "Day-by-day morning, evening and total milk procurement across centres."},
    {"type": "weekly-procurement", "title": "Weekly Procurement Report", "description": "ISO weekly milk intake totals and daily averages."},
    {"type": "monthly-procurement", "title": "Monthly Procurement Report", "description": "Monthly procurement volume totals by centre and shift."},
    {"type": "centre-comparison", "title": "Centre Comparison Report", "description": "Side-by-side procurement totals, share of union intake and installed capacity."},
    {"type": "society-collection", "title": "Society-Wise Collection Report", "description": "Village dairy society milk procurement, farmer coverage and plant routing."},
    {"type": "actual-vs-forecast", "title": "Actual vs Forecast Report", "description": "Persisted daily forecasts compared directly against actual recorded intake."},
    {"type": "forecast-error", "title": "Forecast Error Report", "description": "Centre-wise MAE, WAPE and bias percentage over matching forecast/actual pairs."},
    {"type": "seasonal-trends", "title": "Seasonal & Weather Trend Report", "description": "Observed rainfall, temperature, monsoon phase and procurement co-movement."},
    {"type": "capacity-utilization", "title": "Capacity Utilization Report", "description": "Installed, occupied, unavailable and available capacity vs predicted arrival."},
    {"type": "at-risk-centres", "title": "At-Risk Centres Report", "description": "Centres classified WARNING, HIGH_RISK, OVER_CAPACITY or UNKNOWN capacity."},
    {"type": "surplus-shortfall", "title": "Surplus & Shortfall Report", "description": "Union-wide expected surplus, shortfall against commitments, and conversion risks."},
    {"type": "tanker-planning", "title": "Tanker Planning Report", "description": "Centre evacuation overflow, planned tanker dispatches and hired load estimates."},
    {"type": "processing-inventory", "title": "Processing & Inventory Report", "description": "Plant throughput, pending raw milk, milk powder and butter stock."},
]


@dataclass
class _ReportContext:
    db: Session
    org_settings: OrganizationSettings
    today: date
    tomorrow: date
    start_date: date
    end_date: date
    centres: list[CollectionCentre]
    centre_ids: list[int]
    centre_map: dict[int, CollectionCentre]
    shift: str | None
    meta: dict

    def query_collections(self) -> list[MilkCollection]:
        if not self.centre_ids:
            return []
        stmt = select(MilkCollection).where(
            MilkCollection.centre_id.in_(self.centre_ids),
            MilkCollection.collection_date >= self.start_date,
            MilkCollection.collection_date <= self.end_date,
        )
        if self.shift:
            stmt = stmt.where(MilkCollection.shift == self.shift)
        return list(self.db.scalars(stmt.order_by(MilkCollection.collection_date.asc())).all())


def _build_daily_procurement(ctx: _ReportContext) -> tuple[list[dict], list[dict], dict]:
    columns = [
        {"key": "date", "label": "Date", "unit": ""},
        {"key": "morning_l", "label": "Morning", "unit": "L"},
        {"key": "evening_l", "label": "Evening", "unit": "L"},
        {"key": "total_l", "label": "Total Intake", "unit": "L"},
        {"key": "records", "label": "Entries", "unit": ""},
    ]
    by_day: dict[date, dict] = {}
    for rec in ctx.query_collections():
        slot = by_day.setdefault(
            rec.collection_date,
            {"date": rec.collection_date.isoformat(), "morning_l": 0.0, "evening_l": 0.0, "total_l": 0.0, "records": 0},
        )
        qty = float(rec.quantity_l)
        key = "morning_l" if rec.shift == "MORNING" else "evening_l"
        slot[key] = round(slot[key] + qty, 2)
        slot["total_l"] = round(slot["total_l"] + qty, 2)
        slot["records"] += 1

    rows = [by_day[k] for k in sorted(by_day)]
    totals = {
        "date": "TOTAL",
        "morning_l": round(sum(r["morning_l"] for r in rows), 2),
        "evening_l": round(sum(r["evening_l"] for r in rows), 2),
        "total_l": round(sum(r["total_l"] for r in rows), 2),
        "records": sum(r["records"] for r in rows),
    }
    return columns, rows, totals


def _build_period_procurement(ctx: _ReportContext, *, is_week: bool) -> tuple[list[dict], list[dict], dict]:
    columns = [
        {"key": "period", "label": "ISO Week" if is_week else "Month", "unit": ""},
        {"key": "morning_l", "label": "Morning", "unit": "L"},
        {"key": "evening_l", "label": "Evening", "unit": "L"},
        {"key": "total_l", "label": "Total Intake", "unit": "L"},
        {"key": "days_with_data", "label": "Active Days", "unit": ""},
        {"key": "avg_daily_l", "label": "Avg Daily", "unit": "L"},
    ]
    buckets: dict[str, dict] = {}
    for rec in ctx.query_collections():
        if is_week:
            iso = rec.collection_date.isocalendar()
            key = f"{iso.year}-W{iso.week:02d}"
        else:
            key = rec.collection_date.strftime("%Y-%m")
        slot = buckets.setdefault(key, {"period": key, "morning_l": 0.0, "evening_l": 0.0, "total_l": 0.0, "_days": set()})
        qty = float(rec.quantity_l)
        slot["morning_l" if rec.shift == "MORNING" else "evening_l"] += qty
        slot["total_l"] += qty
        slot["_days"].add(rec.collection_date)

    rows = []
    for k in sorted(buckets):
        v = buckets[k]
        days_n = len(v["_days"])
        rows.append(
            {
                "period": k,
                "morning_l": round(v["morning_l"], 2),
                "evening_l": round(v["evening_l"], 2),
                "total_l": round(v["total_l"], 2),
                "days_with_data": days_n,
                "avg_daily_l": round(v["total_l"] / days_n, 2) if days_n else 0.0,
            }
        )
    totals = {
        "period": "TOTAL",
        "morning_l": round(sum(r["morning_l"] for r in rows), 2),
        "evening_l": round(sum(r["evening_l"] for r in rows), 2),
        "total_l": round(sum(r["total_l"] for r in rows), 2),
        "days_with_data": sum(r["days_with_data"] for r in rows),
        "avg_daily_l": "",
    }
    return columns, rows, totals


def _build_centre_comparison(ctx: _ReportContext) -> tuple[list[dict], list[dict], dict]:
    columns = [
        {"key": "centre_code", "label": "Code", "unit": ""},
        {"key": "centre_name", "label": "Centre Name", "unit": ""},
        {"key": "morning_l", "label": "Morning", "unit": "L"},
        {"key": "evening_l", "label": "Evening", "unit": "L"},
        {"key": "total_l", "label": "Total Intake", "unit": "L"},
        {"key": "avg_daily_l", "label": "Avg Daily", "unit": "L"},
        {"key": "installed_capacity_l", "label": "Installed Capacity", "unit": "L"},
    ]
    acc = {
        c.id: {
            "centre_code": c.centre_code,
            "centre_name": c.name,
            "morning_l": 0.0,
            "evening_l": 0.0,
            "total_l": 0.0,
            "_days": set(),
            "installed_capacity_l": float(c.installed_capacity_l),
        }
        for c in ctx.centres
    }
    for rec in ctx.query_collections():
        slot = acc[rec.centre_id]
        qty = float(rec.quantity_l)
        slot["morning_l" if rec.shift == "MORNING" else "evening_l"] += qty
        slot["total_l"] += qty
        slot["_days"].add(rec.collection_date)

    rows = []
    for v in sorted(acc.values(), key=lambda x: x["total_l"], reverse=True):
        days_n = len(v["_days"])
        rows.append(
            {
                "centre_code": v["centre_code"],
                "centre_name": v["centre_name"],
                "morning_l": round(v["morning_l"], 2),
                "evening_l": round(v["evening_l"], 2),
                "total_l": round(v["total_l"], 2),
                "avg_daily_l": round(v["total_l"] / days_n, 2) if days_n else 0.0,
                "installed_capacity_l": v["installed_capacity_l"],
            }
        )
    totals = {
        "centre_code": "TOTAL",
        "centre_name": "",
        "morning_l": round(sum(r["morning_l"] for r in rows), 2),
        "evening_l": round(sum(r["evening_l"] for r in rows), 2),
        "total_l": round(sum(r["total_l"] for r in rows), 2),
        "avg_daily_l": "",
        "installed_capacity_l": round(sum(r["installed_capacity_l"] for r in rows), 2),
    }
    return columns, rows, totals


def _load_forecast_actual_pairs(ctx: _ReportContext) -> tuple[str, dict[tuple[int, date], Forecast], dict[tuple[int, date, str], float]]:
    fc_shift = ctx.shift or "DAILY"
    f_rows = (
        list(
            ctx.db.scalars(
                select(Forecast)
                .options(joinedload(Forecast.centre))
                .where(
                    Forecast.centre_id.in_(ctx.centre_ids),
                    Forecast.shift == fc_shift,
                    Forecast.target_date >= ctx.start_date,
                    Forecast.target_date <= ctx.end_date,
                )
                .order_by(Forecast.target_date.asc(), Forecast.generated_at.desc(), Forecast.id.desc())
            ).all()
        )
        if ctx.centre_ids
        else []
    )
    latest_f = latest_forecasts_by_key(f_rows)
    act_lookup = fetch_actual_lookup(ctx.db, ctx.centre_ids, ctx.start_date, ctx.end_date)
    return fc_shift, latest_f, act_lookup


def _build_actual_vs_forecast(ctx: _ReportContext) -> tuple[list[dict], list[dict], dict]:
    fc_shift, latest_f, act_lookup = _load_forecast_actual_pairs(ctx)
    columns = [
        {"key": "date", "label": "Date", "unit": ""},
        {"key": "centre_code", "label": "Code", "unit": ""},
        {"key": "centre_name", "label": "Centre Name", "unit": ""},
        {"key": "shift", "label": "Shift", "unit": ""},
        {"key": "predicted_l", "label": "Predicted", "unit": "L"},
        {"key": "actual_l", "label": "Actual", "unit": "L"},
        {"key": "error_l", "label": "Error (Pred - Act)", "unit": "L"},
        {"key": "abs_error_pct", "label": "Abs Error", "unit": "%"},
    ]
    rows = []
    for (cid, d), f in sorted(latest_f.items(), key=lambda item: (item[0][1], item[0][0])):
        act = act_lookup.get((cid, d, fc_shift))
        pred = float(f.predicted_litres)
        err = round(pred - act, 2) if act is not None else None
        pct = round((abs(act - pred) / act) * 100.0, 2) if (act is not None and act > 0) else None
        rows.append(
            {
                "date": d.isoformat(),
                "centre_code": f.centre.centre_code,
                "centre_name": f.centre.name,
                "shift": fc_shift,
                "predicted_l": pred,
                "actual_l": act,
                "error_l": err,
                "abs_error_pct": pct,
            }
        )
    matched = [r for r in rows if r["actual_l"] is not None]
    totals = {
        "date": "TOTAL",
        "centre_code": "",
        "centre_name": f"{len(matched)} matched pairs",
        "shift": "",
        "predicted_l": round(sum(r["predicted_l"] for r in matched), 2),
        "actual_l": round(sum(r["actual_l"] for r in matched), 2),
        "error_l": round(sum(r["error_l"] for r in matched), 2),
        "abs_error_pct": "",
    }
    return columns, rows, totals


def _build_forecast_error(ctx: _ReportContext) -> tuple[list[dict], list[dict], dict]:
    fc_shift, latest_f, act_lookup = _load_forecast_actual_pairs(ctx)
    columns = [
        {"key": "centre_code", "label": "Code", "unit": ""},
        {"key": "centre_name", "label": "Centre Name", "unit": ""},
        {"key": "observations", "label": "Matched Pairs", "unit": ""},
        {"key": "mae_l", "label": "MAE", "unit": "L"},
        {"key": "wape_pct", "label": "WAPE", "unit": "%"},
        {"key": "bias_pct", "label": "Bias", "unit": "%"},
    ]
    by_centre: dict[int, dict] = {}
    for (cid, d), f in latest_f.items():
        act = act_lookup.get((cid, d, fc_shift))
        if act is None:
            continue
        pred = float(f.predicted_litres)
        slot = by_centre.setdefault(cid, {"abs": 0.0, "signed": 0.0, "act": 0.0, "n": 0})
        slot["abs"] += abs(act - pred)
        slot["signed"] += pred - act
        slot["act"] += act
        slot["n"] += 1

    rows = []
    for cid, slot in by_centre.items():
        c = ctx.centre_map[cid]
        rows.append(
            {
                "centre_code": c.centre_code,
                "centre_name": c.name,
                "observations": slot["n"],
                "mae_l": round(slot["abs"] / slot["n"], 2),
                "wape_pct": round((slot["abs"] / slot["act"]) * 100.0, 2) if slot["act"] > 0 else None,
                "bias_pct": round((slot["signed"] / slot["act"]) * 100.0, 2) if slot["act"] > 0 else None,
            }
        )
    tot_n = sum(r["observations"] for r in rows)
    tot_abs = sum(v["abs"] for v in by_centre.values())
    tot_act = sum(v["act"] for v in by_centre.values())
    tot_sig = sum(v["signed"] for v in by_centre.values())
    totals = {
        "centre_code": "TOTAL",
        "centre_name": "",
        "observations": tot_n,
        "mae_l": round(tot_abs / tot_n, 2) if tot_n else None,
        "wape_pct": round((tot_abs / tot_act) * 100.0, 2) if tot_act > 0 else None,
        "bias_pct": round((tot_sig / tot_act) * 100.0, 2) if tot_act > 0 else None,
    }
    return columns, rows, totals


def _build_capacity_report(ctx: _ReportContext, *, raw_end_date: date | None, at_risk_only: bool) -> tuple[list[dict], list[dict], dict]:
    target_d = raw_end_date if raw_end_date and raw_end_date >= ctx.today else ctx.tomorrow
    ctx.meta["target_date"] = target_d.isoformat()
    columns = [
        {"key": "centre_code", "label": "Code", "unit": ""},
        {"key": "centre_name", "label": "Centre Name", "unit": ""},
        {"key": "snapshot_status", "label": "Snapshot", "unit": ""},
        {"key": "installed_capacity_l", "label": "Installed", "unit": "L"},
        {"key": "occupied_capacity_l", "label": "Occupied", "unit": "L"},
        {"key": "available_capacity_l", "label": "Available", "unit": "L"},
        {"key": "predicted_milk_l", "label": "Predicted Arrival", "unit": "L"},
        {"key": "utilization_pct", "label": "Utilization", "unit": "%"},
        {"key": "excess_l", "label": "Excess", "unit": "L"},
        {"key": "risk_level", "label": "Risk Level", "unit": ""},
    ]
    now = utcnow()
    evaluated = [evaluate_centre_capacity(ctx.db, c, target_d, ctx.org_settings, now=now) for c in ctx.centres]
    if at_risk_only:
        evaluated = [e for e in evaluated if e["risk_level"] != RiskLevel.NORMAL.value]

    rows = [
        {k: e[k] for k in ("centre_code", "centre_name", "snapshot_status", "installed_capacity_l", "occupied_capacity_l", "available_capacity_l", "predicted_milk_l", "utilization_pct", "excess_l", "risk_level")}
        for e in evaluated
    ]
    totals = {
        "centre_code": "TOTAL",
        "centre_name": f"{len(rows)} centres",
        "snapshot_status": "",
        "installed_capacity_l": round(sum(r["installed_capacity_l"] for r in rows), 2),
        "occupied_capacity_l": round(sum(r["occupied_capacity_l"] or 0.0 for r in rows), 2),
        "available_capacity_l": round(sum(r["available_capacity_l"] or 0.0 for r in rows), 2),
        "predicted_milk_l": round(sum(r["predicted_milk_l"] or 0.0 for r in rows), 2),
        "utilization_pct": "",
        "excess_l": round(sum(r["excess_l"] or 0.0 for r in rows), 2),
        "risk_level": "",
    }
    return columns, rows, totals


def _build_society_collection(ctx: _ReportContext) -> tuple[list[dict], list[dict], dict]:
    columns = [
        {"key": "society_code", "label": "Society Code", "unit": ""},
        {"key": "society_name", "label": "Village Society", "unit": ""},
        {"key": "morning_l", "label": "Morning", "unit": "L"},
        {"key": "evening_l", "label": "Evening", "unit": "L"},
        {"key": "total_l", "label": "Total Intake", "unit": "L"},
        {"key": "active_farmers", "label": "Active Farmers", "unit": ""},
    ]
    acc: dict[str, dict] = {}
    for rec in ctx.query_collections():
        c = ctx.centre_map[rec.centre_id]
        soc = c.society
        key = f"soc:{soc.id}" if soc else "direct"
        slot = acc.setdefault(
            key,
            {
                "society_code": soc.society_code if soc else "DIRECT",
                "society_name": soc.name if soc else "Direct Union Centres",
                "morning_l": 0.0,
                "evening_l": 0.0,
                "total_l": 0.0,
                "active_farmers": soc.active_farmer_count if soc else None,
            },
        )
        qty = float(rec.quantity_l)
        slot["morning_l" if rec.shift == "MORNING" else "evening_l"] += qty
        slot["total_l"] += qty

    rows = [
        {
            "society_code": v["society_code"],
            "society_name": v["society_name"],
            "morning_l": round(v["morning_l"], 2),
            "evening_l": round(v["evening_l"], 2),
            "total_l": round(v["total_l"], 2),
            "active_farmers": v["active_farmers"] if v["active_farmers"] is not None else "",
        }
        for v in sorted(acc.values(), key=lambda x: x["total_l"], reverse=True)
    ]
    totals = {
        "society_code": "TOTAL",
        "society_name": "",
        "morning_l": round(sum(r["morning_l"] for r in rows), 2),
        "evening_l": round(sum(r["evening_l"] for r in rows), 2),
        "total_l": round(sum(r["total_l"] for r in rows), 2),
        "active_farmers": "",
    }
    return columns, rows, totals


def _build_seasonal_trends(ctx: _ReportContext) -> tuple[list[dict], list[dict], dict]:
    columns = [
        {"key": "date", "label": "Date", "unit": ""},
        {"key": "total_l", "label": "Procurement", "unit": "L"},
        {"key": "rainfall_mm", "label": "Rainfall", "unit": "mm"},
        {"key": "temp_avg_c", "label": "Avg Temp", "unit": "C"},
        {"key": "monsoon_status", "label": "Monsoon Status", "unit": ""},
    ]
    by_day: dict[date, float] = {}
    for rec in ctx.query_collections():
        by_day[rec.collection_date] = round(by_day.get(rec.collection_date, 0.0) + float(rec.quantity_l), 2)

    org_id = ctx.centres[0].organization_id if ctx.centres else None
    w_rows = (
        list(
            ctx.db.scalars(
                select(WeatherObservation).where(
                    WeatherObservation.organization_id == org_id,
                    WeatherObservation.record_kind == "OBSERVED",
                    WeatherObservation.obs_date >= ctx.start_date,
                    WeatherObservation.obs_date <= ctx.end_date,
                )
            ).all()
        )
        if org_id is not None
        else []
    )
    w_by_day = {w.obs_date: w for w in w_rows}
    all_dates = sorted(set(by_day) | set(w_by_day))
    rows = []
    for d in all_dates:
        w = w_by_day.get(d)
        rows.append(
            {
                "date": d.isoformat(),
                "total_l": by_day.get(d),
                "rainfall_mm": w.rainfall_mm if w else None,
                "temp_avg_c": w.temp_avg_c if w else None,
                "monsoon_status": (w.monsoon_status or "") if w else "",
            }
        )
    totals = {
        "date": "TOTAL",
        "total_l": round(sum(r["total_l"] or 0.0 for r in rows), 2),
        "rainfall_mm": round(sum(r["rainfall_mm"] or 0.0 for r in rows), 2),
        "temp_avg_c": "",
        "monsoon_status": "",
    }
    return columns, rows, totals


def _build_surplus_shortfall_report(ctx: _ReportContext, *, raw_end_date: date | None) -> tuple[list[dict], list[dict], dict]:
    target_d = raw_end_date if raw_end_date and raw_end_date >= ctx.today else ctx.tomorrow
    ctx.meta["target_date"] = target_d.isoformat()
    org_id = ctx.centres[0].organization_id if ctx.centres else ctx.org_settings.organization_id
    plan = compute_surplus_and_shortfall(
        ctx.db,
        organization_id=org_id,
        target_date=target_d,
        org_settings=ctx.org_settings,
        centres=ctx.centres,
    )
    columns = [
        {"key": "centre_code", "label": "Code", "unit": ""},
        {"key": "centre_name", "label": "Centre Name", "unit": ""},
        {"key": "predicted_milk_l", "label": "Predicted", "unit": "L"},
        {"key": "available_capacity_l", "label": "Available Chilling", "unit": "L"},
        {"key": "excess_l", "label": "Chilling Overflow", "unit": "L"},
        {"key": "risk_level", "label": "Risk", "unit": ""},
    ]
    rows = [
        {k: e[k] for k in ("centre_code", "centre_name", "predicted_milk_l", "available_capacity_l", "excess_l", "risk_level")}
        for e in plan["centre_breakdown"]
    ]
    totals = {
        "centre_code": "UNION",
        "centre_name": f"Surplus {plan['potential_surplus_l']} L / Shortfall {plan['potential_shortfall_l']} L",
        "predicted_milk_l": plan["predicted_procurement_l"],
        "available_capacity_l": plan["available_chilling_capacity_l"],
        "excess_l": plan["chilling_overflow_l"],
        "risk_level": "POWDER_HIGH" if plan["powder_inventory_high"] else "",
    }
    return columns, rows, totals


def _build_tanker_planning_report(ctx: _ReportContext, *, raw_end_date: date | None) -> tuple[list[dict], list[dict], dict]:
    target_d = raw_end_date if raw_end_date and raw_end_date >= ctx.today else ctx.tomorrow
    ctx.meta["target_date"] = target_d.isoformat()
    org_id = ctx.centres[0].organization_id if ctx.centres else ctx.org_settings.organization_id
    tp = compute_tanker_requirements(
        ctx.db,
        organization_id=org_id,
        target_date=target_d,
        org_settings=ctx.org_settings,
        centres=ctx.centres,
    )
    columns = [
        {"key": "centre_code", "label": "Code", "unit": ""},
        {"key": "centre_name", "label": "Centre Name", "unit": ""},
        {"key": "excess_requiring_evacuation_l", "label": "Overflow", "unit": "L"},
        {"key": "planned_evacuation_l", "label": "Planned Dispatch", "unit": "L"},
        {"key": "uncovered_excess_l", "label": "Uncovered", "unit": "L"},
        {"key": "estimated_additional_loads", "label": "Est. Additional Loads", "unit": ""},
    ]
    rows = tp["centre_requirements"]
    totals = {
        "centre_code": "TOTAL",
        "centre_name": f"Fleet avail: {tp['available_fleet_count']} tankers",
        "excess_requiring_evacuation_l": tp["total_excess_requiring_evacuation_l"],
        "planned_evacuation_l": tp["total_planned_evacuation_l"],
        "uncovered_excess_l": tp["total_uncovered_excess_l"],
        "estimated_additional_loads": tp["estimated_total_additional_loads"],
    }
    return columns, rows, totals


def _build_processing_inventory_report(ctx: _ReportContext, *, raw_end_date: date | None) -> tuple[list[dict], list[dict], dict]:
    target_d = raw_end_date if raw_end_date and raw_end_date >= ctx.today else ctx.tomorrow
    org_id = ctx.centres[0].organization_id if ctx.centres else ctx.org_settings.organization_id
    proc = compute_processing_inventory_overview(
        ctx.db,
        organization_id=org_id,
        target_date=target_d,
        org_settings=ctx.org_settings,
    )
    columns = [
        {"key": "plant_code", "label": "Plant Code", "unit": ""},
        {"key": "name", "label": "Processing Plant", "unit": ""},
        {"key": "daily_processing_capacity_l", "label": "Daily Processing Cap.", "unit": "L"},
        {"key": "raw_milk_pending_l", "label": "Pending Raw Milk", "unit": "L"},
        {"key": "milk_powder_tonnes", "label": "Powder Stock", "unit": "t"},
        {"key": "butter_tonnes", "label": "Butter Stock", "unit": "t"},
    ]
    rows = [
        {k: p[k] for k in ("plant_code", "name", "daily_processing_capacity_l", "raw_milk_pending_l", "milk_powder_tonnes", "butter_tonnes")}
        for p in proc["plants"]
    ]
    totals = {
        "plant_code": "TOTAL",
        "name": f"{proc['plant_count']} plants",
        "daily_processing_capacity_l": proc["total_daily_processing_capacity_l"],
        "raw_milk_pending_l": proc["total_pending_raw_milk_l"],
        "milk_powder_tonnes": proc["total_milk_powder_tonnes"],
        "butter_tonnes": proc["total_butter_tonnes"],
    }
    return columns, rows, totals


def build_report(
    db: Session,
    *,
    report_type: str,
    admin: User,
    start_date: date | None,
    end_date: date | None,
    centre_id: int | None,
    shift: str | None,
) -> dict:
    """Validates filters and builds structured rows, column definitions, and totals for a report type."""
    valid_types = {r["type"]: r for r in REPORT_CATALOG}
    if report_type not in valid_types:
        raise not_found("Report type")
    if shift and shift not in ("MORNING", "EVENING"):
        raise validation_error("shift must be MORNING or EVENING")

    org = db.get(Organization, admin.organization_id)
    org_settings = get_org_settings(db, admin.organization_id)
    today = local_today(org_settings.timezone)
    tomorrow = today + timedelta(days=1)

    centre_obj = get_authorized_centre(db, admin, centre_id) if centre_id is not None else None
    s_date, e_date = resolve_range(start_date, end_date, 30, today, max_days=366)

    centres = (
        [centre_obj]
        if centre_obj
        else list(
            db.scalars(
                select(CollectionCentre)
                .options(joinedload(CollectionCentre.society))
                .where(CollectionCentre.organization_id == admin.organization_id)
                .order_by(CollectionCentre.name)
            ).all()
        )
    )
    meta = {
        "start_date": s_date.isoformat(),
        "end_date": e_date.isoformat(),
        "centre": f"{centre_obj.centre_code} - {centre_obj.name}" if centre_obj else "All Centres",
        "shift": shift or "ALL",
        "generated_at": utcnow().isoformat(),
        "organization": org.name if org else "",
    }
    ctx = _ReportContext(
        db=db,
        org_settings=org_settings,
        today=today,
        tomorrow=tomorrow,
        start_date=s_date,
        end_date=e_date,
        centres=centres,
        centre_ids=[c.id for c in centres],
        centre_map={c.id: c for c in centres},
        shift=shift,
        meta=meta,
    )

    builders: dict[str, Callable[[], tuple[list[dict], list[dict], dict]]] = {
        "daily-procurement": lambda: _build_daily_procurement(ctx),
        "weekly-procurement": lambda: _build_period_procurement(ctx, is_week=True),
        "monthly-procurement": lambda: _build_period_procurement(ctx, is_week=False),
        "centre-comparison": lambda: _build_centre_comparison(ctx),
        "society-collection": lambda: _build_society_collection(ctx),
        "actual-vs-forecast": lambda: _build_actual_vs_forecast(ctx),
        "forecast-error": lambda: _build_forecast_error(ctx),
        "seasonal-trends": lambda: _build_seasonal_trends(ctx),
        "capacity-utilization": lambda: _build_capacity_report(ctx, raw_end_date=end_date, at_risk_only=False),
        "at-risk-centres": lambda: _build_capacity_report(ctx, raw_end_date=end_date, at_risk_only=True),
        "surplus-shortfall": lambda: _build_surplus_shortfall_report(ctx, raw_end_date=end_date),
        "tanker-planning": lambda: _build_tanker_planning_report(ctx, raw_end_date=end_date),
        "processing-inventory": lambda: _build_processing_inventory_report(ctx, raw_end_date=end_date),
    }
    columns, rows, totals = builders[report_type]()

    return {
        "report_type": report_type,
        "title": valid_types[report_type]["title"],
        "columns": columns,
        "rows": rows,
        "totals": totals,
        "meta": meta,
    }
