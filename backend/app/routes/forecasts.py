"""Statistical forecasting generation, retrieval and chronological evaluation endpoints."""
from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, joinedload

from app.alerts.service import evaluate_capacity_and_forecast_alerts
from app.core.errors import forbidden, not_found, validation_error
from app.database.session import get_db
from app.forecasting.engine import (
    evaluate_methods_chronological,
    generate_forecasts,
    simulate_monsoon_scenario,
)
from app.models import CollectionCentre, Forecast, ForecastEvaluation, Role, User
from app.schemas.common import Page
from app.schemas.domain import (
    EvaluationOut,
    ForecastEvaluateRequest,
    ForecastGenerateRequest,
    ForecastGenerateResponse,
    ForecastOut,
    MonsoonScenarioRequest,
    SkippedForecast,
)
from app.security.deps import (
    allowed_centre_ids,
    get_authorized_centre,
    get_current_user,
    get_org_settings,
    require_manager_or_admin,
)
from app.services.audit import record_audit
from app.services.queries import fetch_actual_lookup, latest_forecasts_by_key
from app.services.serializers import serialize_forecast
from app.utils.common import local_today, page_response, paginate

router = APIRouter(prefix="/forecasts", tags=["Forecasting"])


@router.post("/generate", response_model=ForecastGenerateResponse, status_code=status.HTTP_201_CREATED)
def generate_org_forecasts(
    body: ForecastGenerateRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_manager_or_admin)],
):
    org_settings = get_org_settings(db, admin.organization_id)
    today = local_today(org_settings.timezone)
    start_date = body.start_date or (today + timedelta(days=1))
    method = body.method or org_settings.default_forecast_method

    cids = allowed_centre_ids(db, admin, body.centre_ids, active_only=True)
    if not cids:
        raise validation_error("No active collection centres are available for forecast generation.")
    centres = list(db.scalars(select(CollectionCentre).where(CollectionCentre.id.in_(cids)).order_by(CollectionCentre.name)).all())

    # Cutoff is min(start_date, today + 1) so historical data up through today is available for future horizons.
    cutoff = min(start_date, today + timedelta(days=1))
    run, created, skipped = generate_forecasts(
        db,
        organization_id=admin.organization_id,
        centres=centres,
        start_date=start_date,
        horizon_days=body.horizon_days,
        method=method,
        org_settings=org_settings,
        user_id=admin.id,
        cutoff_date=cutoff,
    )

    # Evaluate alerts for the immediate arrival date (start_date) so capacity & uncertainty risks surface immediately.
    _, alerts_created, alerts_updated = evaluate_capacity_and_forecast_alerts(
        db,
        organization_id=admin.organization_id,
        centres=centres,
        target_date=start_date,
        org_settings=org_settings,
    )

    record_audit(
        db,
        action="FORECASTS_GENERATED",
        organization_id=admin.organization_id,
        user_id=admin.id,
        entity_type="forecast_run",
        entity_id=run.id,
        metadata={
            "method": method,
            "start_date": start_date.isoformat(),
            "horizon_days": body.horizon_days,
            "forecast_count": len(created),
            "skipped_count": len(skipped),
        },
        request=request,
    )
    db.commit()

    # Load centres for serialization
    centre_map = {c.id: c for c in centres}
    for f in created:
        f.centre = centre_map[f.centre_id]

    actuals = fetch_actual_lookup(db, cids, start_date, start_date + timedelta(days=body.horizon_days - 1))
    return ForecastGenerateResponse(
        run_id=run.id,
        generated_at=run.generated_at,
        method=method,
        start_date=start_date,
        horizon_days=body.horizon_days,
        forecasts=[serialize_forecast(f, actuals.get((f.centre_id, f.target_date, f.shift))) for f in created],
        skipped=[SkippedForecast(**s) for s in skipped],
        alerts_created=alerts_created,
        alerts_updated=alerts_updated,
    )


@router.get("", response_model=Page[ForecastOut])
def list_forecasts(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    centre_id: int | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    shift: str | None = None,
    latest_only: bool = True,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    stmt = (
        select(Forecast)
        .options(joinedload(Forecast.centre))
        .where(Forecast.organization_id == user.organization_id)
    )
    if user.role == Role.OPERATOR.value:
        if user.centre_id is None:
            return page_response([], 0, page, page_size, 1)
        if centre_id is not None and centre_id != user.centre_id:
            raise forbidden("You can only view forecasts for your assigned collection centre.")
        stmt = stmt.where(Forecast.centre_id == user.centre_id)
    elif centre_id is not None:
        get_authorized_centre(db, user, centre_id)
        stmt = stmt.where(Forecast.centre_id == centre_id)

    if start_date:
        stmt = stmt.where(Forecast.target_date >= start_date)
    if end_date:
        stmt = stmt.where(Forecast.target_date <= end_date)
    if shift:
        if shift not in ("MORNING", "EVENING", "DAILY"):
            raise validation_error("shift must be MORNING, EVENING or DAILY")
        stmt = stmt.where(Forecast.shift == shift)

    stmt = stmt.order_by(Forecast.target_date.desc(), Forecast.centre_id.asc(), Forecast.shift.asc(), Forecast.generated_at.desc(), Forecast.id.desc())

    if not latest_only:
        rows, total, pages = paginate(db, stmt, page, page_size)
        items_raw = [r[0] for r in rows]
    else:
        all_rows = list(db.scalars(stmt).all())
        deduped = list(latest_forecasts_by_key(all_rows, include_shift=True).values())
        total = len(deduped)
        pages = max(1, math.ceil(total / page_size))
        start_idx = (page - 1) * page_size
        items_raw = deduped[start_idx : start_idx + page_size]

    if items_raw:
        cids = list({f.centre_id for f in items_raw})
        min_d = min(f.target_date for f in items_raw)
        max_d = max(f.target_date for f in items_raw)
        actuals = fetch_actual_lookup(db, cids, min_d, max_d)
    else:
        actuals = {}

    return page_response(
        [serialize_forecast(f, actuals.get((f.centre_id, f.target_date, f.shift))) for f in items_raw],
        total,
        page,
        page_size,
        pages,
    )


@router.get("/performance")
def forecast_performance(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    days: int = Query(30, ge=7, le=180),
    centre_id: int | None = None,
):
    org_settings = get_org_settings(db, user.organization_id)
    today = local_today(org_settings.timezone)
    period_start = today - timedelta(days=days - 1)
    period_end = today

    cids = allowed_centre_ids(db, user, [centre_id] if centre_id is not None else None, active_only=False)
    if not cids:
        return {
            "period_start": period_start,
            "period_end": period_end,
            "observation_count": 0,
            "mae": None,
            "wape": None,
            "bias_pct": None,
            "mean_error": None,
            "by_centre": [],
            "series": [],
            "latest_evaluations": [],
            "note": "No authorized centres available.",
        }

    # Compare latest DAILY forecast for each (centre_id, target_date) against actual DAILY sum
    f_rows = list(
        db.scalars(
            select(Forecast)
            .options(joinedload(Forecast.centre))
            .where(
                Forecast.organization_id == user.organization_id,
                Forecast.centre_id.in_(cids),
                Forecast.shift == "DAILY",
                Forecast.target_date >= period_start,
                Forecast.target_date <= period_end,
            )
            .order_by(Forecast.target_date.asc(), Forecast.generated_at.desc(), Forecast.id.desc())
        ).all()
    )
    latest_daily = latest_forecasts_by_key(f_rows)
    actuals = fetch_actual_lookup(db, cids, period_start, period_end)

    pairs: list[tuple[Forecast, float]] = []
    for (cid, d), f in latest_daily.items():
        act = actuals.get((cid, d, "DAILY"))
        if act is not None:
            pairs.append((f, act))

    eval_stmt = select(ForecastEvaluation).where(ForecastEvaluation.organization_id == user.organization_id)
    if centre_id is not None or user.role == Role.OPERATOR.value:
        eval_stmt = eval_stmt.where(ForecastEvaluation.centre_id.in_(cids))
    latest_evals = [
        EvaluationOut.model_validate(ev)
        for ev in db.scalars(eval_stmt.order_by(desc(ForecastEvaluation.created_at)).limit(6)).all()
    ]

    if not pairs:
        return {
            "period_start": period_start,
            "period_end": period_end,
            "observation_count": 0,
            "mae": None,
            "wape": None,
            "bias_pct": None,
            "mean_error": None,
            "by_centre": [],
            "series": [],
            "latest_evaluations": latest_evals,
            "note": "No persisted forecasts have matching actual collections in this period yet.",
        }

    abs_err = [abs(act - float(f.predicted_litres)) for f, act in pairs]
    signed_err = [float(f.predicted_litres) - act for f, act in pairs]
    total_act = sum(act for _, act in pairs)

    by_centre_acc: dict[int, dict] = {}
    by_day_acc: dict[date, dict] = {}
    for f, act in pairs:
        pred = float(f.predicted_litres)
        c_slot = by_centre_acc.setdefault(
            f.centre_id,
            {"centre_id": f.centre_id, "centre_name": f.centre.name, "abs": 0.0, "signed": 0.0, "act": 0.0, "n": 0},
        )
        c_slot["abs"] += abs(act - pred)
        c_slot["signed"] += pred - act
        c_slot["act"] += act
        c_slot["n"] += 1

        d_slot = by_day_acc.setdefault(f.target_date, {"date": f.target_date, "actual_l": 0.0, "predicted_l": 0.0})
        d_slot["actual_l"] = round(d_slot["actual_l"] + act, 2)
        d_slot["predicted_l"] = round(d_slot["predicted_l"] + pred, 2)

    by_centre = [
        {
            "centre_id": v["centre_id"],
            "centre_name": v["centre_name"],
            "observation_count": v["n"],
            "mae": round(v["abs"] / v["n"], 2),
            "wape": round((v["abs"] / v["act"]) * 100.0, 2) if v["act"] > 0 else None,
            "bias_pct": round((v["signed"] / v["act"]) * 100.0, 2) if v["act"] > 0 else None,
        }
        for v in by_centre_acc.values()
    ]
    series = sorted(by_day_acc.values(), key=lambda x: x["date"])

    return {
        "period_start": period_start,
        "period_end": period_end,
        "observation_count": len(pairs),
        "mae": round(sum(abs_err) / len(pairs), 2),
        "wape": round((sum(abs_err) / total_act) * 100.0, 2) if total_act > 0 else None,
        "bias_pct": round((sum(signed_err) / total_act) * 100.0, 2) if total_act > 0 else None,
        "mean_error": round(sum(signed_err) / len(pairs), 2),
        "by_centre": by_centre,
        "series": series,
        "latest_evaluations": latest_evals,
        "note": f"Computed strictly from {len(pairs)} persisted forecast-vs-actual daily pairs.",
    }


@router.get("/evaluations", response_model=Page[EvaluationOut])
def list_evaluations(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    stmt = select(ForecastEvaluation).where(ForecastEvaluation.organization_id == user.organization_id)
    if user.role == Role.OPERATOR.value:
        if user.centre_id is None:
            return page_response([], 0, page, page_size, 1)
        stmt = stmt.where(ForecastEvaluation.centre_id == user.centre_id)
    stmt = stmt.order_by(ForecastEvaluation.created_at.desc())
    rows, total, pages = paginate(db, stmt, page, page_size)
    return page_response([EvaluationOut.model_validate(r[0]) for r in rows], total, page, page_size, pages)


@router.post("/evaluate")
def evaluate_forecasts(
    body: ForecastEvaluateRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_manager_or_admin)],
):
    if body.start_date > body.end_date:
        raise validation_error("start_date must be on or before end_date")
    if (body.end_date - body.start_date).days > 180:
        raise validation_error("Evaluation window may not exceed 180 days")

    org_settings = get_org_settings(db, admin.organization_id)
    cids = allowed_centre_ids(db, admin, body.centre_ids, active_only=False)
    if not cids:
        raise validation_error("No collection centres selected for evaluation")
    centres = list(db.scalars(select(CollectionCentre).where(CollectionCentre.id.in_(cids))).all())

    results, skipped = evaluate_methods_chronological(
        db,
        organization_id=admin.organization_id,
        centres=centres,
        start_date=body.start_date,
        end_date=body.end_date,
        methods=body.methods,
        org_settings=org_settings,
        user_id=admin.id,
    )
    record_audit(
        db,
        action="FORECASTS_EVALUATED",
        organization_id=admin.organization_id,
        user_id=admin.id,
        entity_type="forecast_evaluation",
        metadata={
            "start_date": body.start_date.isoformat(),
            "end_date": body.end_date.isoformat(),
            "methods": body.methods,
            "result_count": len(results),
        },
        request=request,
    )
    db.commit()
    return {"results": [EvaluationOut.model_validate(r) for r in results], "skipped": skipped}


@router.get("/hierarchy")
def forecast_hierarchy(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    days: int = Query(7, ge=1, le=30),
):
    """Returns persisted DAILY & shift forecasts aggregated at Union, Village Society, and Centre levels."""
    org_settings = get_org_settings(db, user.organization_id)
    tomorrow = local_today(org_settings.timezone) + timedelta(days=1)
    end_d = tomorrow + timedelta(days=days - 1)
    cids = allowed_centre_ids(db, user, None, active_only=True)
    if not cids:
        return {"start_date": tomorrow, "end_date": end_d, "union_daily": [], "by_society": []}

    centres = {
        c.id: c
        for c in db.scalars(
            select(CollectionCentre).options(joinedload(CollectionCentre.society)).where(CollectionCentre.id.in_(cids))
        ).all()
    }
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

    union_by_day: dict[date, dict] = {}
    soc_acc: dict[str, dict] = {}

    for (cid, d, sh), f in latest.items():
        if sh != "DAILY":
            continue
        c = centres[cid]
        pred = float(f.predicted_litres)
        u_slot = union_by_day.setdefault(d, {"date": d, "predicted_l": 0.0, "morning_l": 0.0, "evening_l": 0.0, "centres": 0})
        u_slot["predicted_l"] = round(u_slot["predicted_l"] + pred, 2)
        u_slot["centres"] += 1
        fm = latest.get((cid, d, "MORNING"))
        fe = latest.get((cid, d, "EVENING"))
        if fm:
            u_slot["morning_l"] = round(u_slot["morning_l"] + float(fm.predicted_litres), 2)
        if fe:
            u_slot["evening_l"] = round(u_slot["evening_l"] + float(fe.predicted_litres), 2)

        soc_key = f"soc:{c.society.id}" if c.society else "unassigned"
        s_slot = soc_acc.setdefault(
            soc_key,
            {
                "society_id": c.society.id if c.society else None,
                "society_name": c.society.name if c.society else "Direct Union Centres (No Society)",
                "society_code": c.society.society_code if c.society else "DIRECT",
                "total_horizon_predicted_l": 0.0,
                "centre_ids": set(),
                "days": set(),
            },
        )
        s_slot["total_horizon_predicted_l"] = round(s_slot["total_horizon_predicted_l"] + pred, 2)
        s_slot["centre_ids"].add(cid)
        s_slot["days"].add(d)

    by_society = [
        {
            "society_id": v["society_id"],
            "society_name": v["society_name"],
            "society_code": v["society_code"],
            "centre_count": len(v["centre_ids"]),
            "total_horizon_predicted_l": v["total_horizon_predicted_l"],
            "avg_daily_predicted_l": round(v["total_horizon_predicted_l"] / len(v["days"]), 2) if v["days"] else 0.0,
        }
        for v in sorted(soc_acc.values(), key=lambda x: x["total_horizon_predicted_l"], reverse=True)
    ]
    return {
        "start_date": tomorrow,
        "end_date": end_d,
        "union_daily": [union_by_day[k] for k in sorted(union_by_day)],
        "by_society": by_society,
    }


@router.post("/simulate-monsoon")
def simulate_monsoon(
    body: MonsoonScenarioRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_manager_or_admin)],
):
    org_settings = get_org_settings(db, user.organization_id)
    tomorrow = local_today(org_settings.timezone) + timedelta(days=1)
    cids = allowed_centre_ids(db, user, None, active_only=True)
    if not cids:
        raise validation_error("No active collection centres available for simulation.")
    centres = list(db.scalars(select(CollectionCentre).where(CollectionCentre.id.in_(cids)).order_by(CollectionCentre.name)).all())
    return simulate_monsoon_scenario(
        db,
        organization_id=user.organization_id,
        centres=centres,
        start_date=tomorrow,
        horizon_days=body.horizon_days,
        simulated_7d_rainfall_mm=body.simulated_7d_rainfall_mm,
        simulated_fodder_status=body.simulated_fodder_status,
        simulated_herd_health=body.simulated_herd_health,
        org_settings=org_settings,
    )


@router.get("/{forecast_id}", response_model=ForecastOut)
def get_forecast(
    forecast_id: int,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
):
    f = db.scalar(
        select(Forecast)
        .options(joinedload(Forecast.centre))
        .where(Forecast.id == forecast_id, Forecast.organization_id == user.organization_id)
    )
    if not f:
        raise not_found("Forecast")
    if user.role == Role.OPERATOR.value and f.centre_id != user.centre_id:
        raise forbidden("You can only view forecasts for your assigned collection centre.")
    actuals = fetch_actual_lookup(db, [f.centre_id], f.target_date, f.target_date)
    return serialize_forecast(f, actuals.get((f.centre_id, f.target_date, f.shift)))
