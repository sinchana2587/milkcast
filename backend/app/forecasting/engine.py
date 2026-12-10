"""Transparent statistical milk arrival forecasting & chronological evaluation engine.

No generative AI or external LLM services are used. Every prediction is derived from
deterministic statistical calculations over persisted historical records strictly prior
to the history cutoff date:

- **Comparable-Day Average (``COMPARABLE_DAY_AVG``):**
  Mean of the last ``comparable_weeks`` observations on the same weekday, centre and shift.
  Falls back to a rolling mean (explicitly labelled ``is_fallback=True`` without
  fabricated confidence intervals) when comparable weekday observations are scarce.
- **Rolling Window Average (``ROLLING_AVG``):**
  Unweighted mean of the last ``rolling_window_days`` recorded observations.
- **Weekday-Adjusted Rolling Average (``WEEKDAY_ADJUSTED_ROLLING``):**
  Recent rolling mean multiplied by a seasonal weekday ratio ``(weekday_avg / overall_avg)``,
  clamped to ``[0.5, 2.0]`` to avoid amplification from sparse outliers.
- **Prediction Intervals:**
  Two-sided 80% Student-t intervals ``predicted +- t_0.90,df * s * sqrt(1 + 1/n)``, emitted
  only when data sufficiency requirements are met and ``n >= 2`` with positive variance.
- **Data Quality:**
  Missing days are absent from history tuples and are never imputed as ``0.0``; genuine
  ``0.0`` collection records remain included.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta
from statistics import mean, median, stdev

import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    CollectionCentre,
    Forecast,
    ForecastEvaluation,
    ForecastRun,
    ForecastShift,
    MilkCollection,
    OrganizationSettings,
    Shift,
)
from app.utils.common import daterange, round_or_none

MODEL_VERSION = "1.0"

METHOD_LABELS = {
    "COMPARABLE_DAY_AVG": "Comparable-Day Average",
    "ROLLING_AVG": "Rolling Window Average",
    "WEEKDAY_ADJUSTED_ROLLING": "Weekday-Adjusted Rolling Average",
    "RANDOM_FOREST": "Random Forest Regressor (Experimental Evaluation)",
}

# Two-sided 80% Student-t critical values by degrees of freedom (df = n - 1).
_T80 = {1: 3.078, 2: 1.886, 3: 1.638, 4: 1.533, 5: 1.476, 6: 1.440, 7: 1.415, 8: 1.397, 9: 1.383, 10: 1.372}


def _t_critical_80(n: int) -> float:
    return _T80.get(max(1, n - 1), 1.31)


@dataclass
class ShiftForecastResult:
    predicted: float
    lower: float | None
    upper: float | None
    interval_level: float | None
    model_name: str
    is_fallback: bool
    data_sufficiency: str
    observations_used: int
    historical_average: float | None
    std_dev: float | None
    cv: float | None
    details: dict


def _detect_outliers(values: list[float]) -> list[int]:
    """Returns indices of strong outliers using Modified Z-score (MAD > 3.5) when n >= 4."""
    if len(values) < 4:
        return []
    med = median(values)
    abs_devs = [abs(v - med) for v in values]
    mad = median(abs_devs)
    if mad == 0:
        return []
    return [i for i, d in enumerate(abs_devs) if d / (1.4826 * mad) > 3.5]


def _compute_stats(values: list[float]) -> tuple[float, float | None, float | None]:
    avg = mean(values)
    sd = stdev(values) if len(values) >= 2 else None
    cv = (sd / avg) if (sd is not None and avg > 0) else None
    return avg, sd, cv


def _prediction_interval(
    predicted: float,
    values: list[float],
    sd: float | None,
    *,
    sufficient: bool,
) -> tuple[float | None, float | None, float | None]:
    if not sufficient or sd is None or sd <= 0 or len(values) < 2:
        return None, None, None
    n = len(values)
    margin = _t_critical_80(n) * sd * math.sqrt(1.0 + 1.0 / n)
    return round(max(0.0, predicted - margin), 2), round(predicted + margin, 2), 0.80


def _forecast_comparable_day(
    history: list[tuple[date, float]],
    *,
    target_date: date,
    comparable_weeks: int,
    rolling_window_days: int,
    min_observations: int,
) -> ShiftForecastResult:
    target_wd = target_date.weekday()
    comp = [(d, q) for d, q in history if d.weekday() == target_wd][-comparable_weeks:]
    warnings: list[str] = []

    if len(comp) >= min_observations:
        vals = [q for _, q in comp]
        avg, sd, cv = _compute_stats(vals)
        outliers = _detect_outliers(vals)
        if outliers:
            warnings.append(f"{len(outliers)} historical comparable-day observation(s) differ markedly from the median.")
        lo, hi, lvl = _prediction_interval(avg, vals, sd, sufficient=True)
        obs_list = [
            {"date": d.isoformat(), "quantity_l": round(q, 2), "weekday": d.strftime("%A"), "outlier": i in outliers}
            for i, (d, q) in enumerate(comp)
        ]
        return ShiftForecastResult(
            predicted=round(avg, 2),
            lower=lo,
            upper=hi,
            interval_level=lvl,
            model_name="COMPARABLE_DAY_AVG",
            is_fallback=False,
            data_sufficiency="SUFFICIENT",
            observations_used=len(vals),
            historical_average=round(avg, 2),
            std_dev=round_or_none(sd, 2),
            cv=round_or_none(cv, 4),
            details={
                "method_explanation": f"Mean of the last {len(vals)} comparable {target_date.strftime('%A')} observations.",
                "observations": obs_list,
                "warnings": warnings,
            },
        )

    # Fallback: insufficient comparable weekdays -> use recent rolling window, clearly labelled without interval.
    recent = history[-rolling_window_days:]
    vals = [q for _, q in recent]
    avg, sd, cv = _compute_stats(vals)
    is_limited = len(vals) >= min_observations
    warnings.append(
        f"Only {len(comp)} comparable {target_date.strftime('%A')} record(s) found (minimum {min_observations}); "
        f"fell back to recent {len(vals)}-observation average."
    )
    obs_list = [{"date": d.isoformat(), "quantity_l": round(q, 2), "weekday": d.strftime("%A")} for d, q in recent]
    return ShiftForecastResult(
        predicted=round(avg, 2),
        lower=None,
        upper=None,
        interval_level=None,
        model_name="COMPARABLE_DAY_AVG",
        is_fallback=True,
        data_sufficiency="LIMITED" if is_limited else "INSUFFICIENT",
        observations_used=len(vals),
        historical_average=round(avg, 2),
        std_dev=round_or_none(sd, 2),
        cv=round_or_none(cv, 4),
        details={
            "method_explanation": f"Fallback mean of the {len(vals)} most recent observations (comparable weekday history incomplete).",
            "comparable_observations_found": len(comp),
            "observations": obs_list,
            "warnings": warnings,
        },
    )


def _forecast_rolling(
    history: list[tuple[date, float]],
    *,
    rolling_window_days: int,
    min_observations: int,
) -> ShiftForecastResult:
    recent = history[-rolling_window_days:]
    vals = [q for _, q in recent]
    avg, sd, cv = _compute_stats(vals)
    warnings: list[str] = []
    sufficient = len(vals) >= min_observations
    if not sufficient:
        warnings.append(f"Only {len(vals)} recent observation(s) available (minimum {min_observations} recommended).")
    outliers = _detect_outliers(vals)
    if outliers:
        warnings.append(f"{len(outliers)} observation(s) in the rolling window are statistical outliers.")
    lo, hi, lvl = _prediction_interval(avg, vals, sd, sufficient=sufficient)
    obs_list = [{"date": d.isoformat(), "quantity_l": round(q, 2), "outlier": i in outliers} for i, (d, q) in enumerate(recent)]
    return ShiftForecastResult(
        predicted=round(avg, 2),
        lower=lo,
        upper=hi,
        interval_level=lvl,
        model_name="ROLLING_AVG",
        is_fallback=False,
        data_sufficiency="SUFFICIENT" if sufficient else "INSUFFICIENT",
        observations_used=len(vals),
        historical_average=round(avg, 2),
        std_dev=round_or_none(sd, 2),
        cv=round_or_none(cv, 4),
        details={
            "method_explanation": f"Rolling mean of the last {len(vals)} recorded observations.",
            "observations": obs_list,
            "warnings": warnings,
        },
    )


def _forecast_weekday_adjusted(
    history: list[tuple[date, float]],
    *,
    target_date: date,
    comparable_weeks: int,
    rolling_window_days: int,
    min_observations: int,
) -> ShiftForecastResult:
    target_wd = target_date.weekday()
    base_window = history[-max(rolling_window_days, 14) :]
    base_vals = [q for _, q in base_window]
    overall_avg, sd, cv = _compute_stats(base_vals)
    comp = [(d, q) for d, q in history if d.weekday() == target_wd][-comparable_weeks:]

    if len(comp) >= 2 and overall_avg > 0 and len(base_vals) >= min_observations:
        wd_avg = mean(q for _, q in comp)
        all_hist_avg = mean(q for _, q in history[-max(rolling_window_days * 4, 28) :])
        raw_factor = (wd_avg / all_hist_avg) if all_hist_avg > 0 else 1.0
        factor = max(0.5, min(2.0, raw_factor))
        recent_slice = history[-rolling_window_days:]
        recent_roll = mean(q for _, q in recent_slice)
        pred = recent_roll * factor
        lo, hi, lvl = _prediction_interval(pred, base_vals, sd, sufficient=True)
        obs_list = [{"date": d.isoformat(), "quantity_l": round(q, 2), "weekday": d.strftime("%A")} for d, q in comp]
        return ShiftForecastResult(
            predicted=round(pred, 2),
            lower=lo,
            upper=hi,
            interval_level=lvl,
            model_name="WEEKDAY_ADJUSTED_ROLLING",
            is_fallback=False,
            data_sufficiency="SUFFICIENT",
            observations_used=len(recent_slice),
            historical_average=round(overall_avg, 2),
            std_dev=round_or_none(sd, 2),
            cv=round_or_none(cv, 4),
            details={
                "method_explanation": (
                    f"Recent {len(recent_slice)}-obs rolling mean ({recent_roll:.1f} L) "
                    f"multiplied by {target_date.strftime('%A')} factor ({factor:.3f})."
                ),
                "weekday_factor": round(factor, 4),
                "comparable_observations": obs_list,
                "observations": [{"date": d.isoformat(), "quantity_l": round(q, 2)} for d, q in recent_slice],
                "warnings": [],
            },
        )

    fb = _forecast_rolling(
        history,
        rolling_window_days=rolling_window_days,
        min_observations=min_observations,
    )
    fb.model_name = "WEEKDAY_ADJUSTED_ROLLING"
    fb.is_fallback = True
    fb.lower = None
    fb.upper = None
    fb.interval_level = None
    fb.data_sufficiency = "LIMITED" if len(history) >= min_observations else "INSUFFICIENT"
    fb.details["warnings"].append("Insufficient weekday observations for weekday adjustment; fell back to rolling average.")
    return fb


def forecast_from_history(
    history: list[tuple[date, float]],
    *,
    target_date: date,
    method: str,
    comparable_weeks: int,
    rolling_window_days: int,
    min_observations: int,
) -> tuple[ShiftForecastResult | None, str | None]:
    """Computes a single shift forecast from sorted (date ascending) historical tuples.

    ``history`` MUST contain only records strictly before the cutoff date.
    Missing days are absent from ``history`` and are never treated as zero;
    genuine ``0.0`` collection records present in ``history`` ARE included.
    """
    if not history:
        return None, "No historical collection observations exist for this centre and shift."

    if method == "COMPARABLE_DAY_AVG":
        return (
            _forecast_comparable_day(
                history,
                target_date=target_date,
                comparable_weeks=comparable_weeks,
                rolling_window_days=rolling_window_days,
                min_observations=min_observations,
            ),
            None,
        )
    if method == "ROLLING_AVG":
        return (
            _forecast_rolling(
                history,
                rolling_window_days=rolling_window_days,
                min_observations=min_observations,
            ),
            None,
        )
    if method == "WEEKDAY_ADJUSTED_ROLLING":
        return (
            _forecast_weekday_adjusted(
                history,
                target_date=target_date,
                comparable_weeks=comparable_weeks,
                rolling_window_days=rolling_window_days,
                min_observations=min_observations,
            ),
            None,
        )
    return None, f"Unsupported forecasting method: {method}"


def _load_centre_history(db: Session, centre_id: int, cutoff_date: date) -> dict[str, list[tuple[date, float]]]:
    rows = db.execute(
        select(MilkCollection.collection_date, MilkCollection.shift, MilkCollection.quantity_l)
        .where(MilkCollection.centre_id == centre_id, MilkCollection.collection_date < cutoff_date)
        .order_by(MilkCollection.collection_date.asc())
    ).all()
    grouped: dict[str, list[tuple[date, float]]] = {Shift.MORNING.value: [], Shift.EVENING.value: []}
    for c_date, shift, qty in rows:
        grouped.setdefault(shift, []).append((c_date, float(qty)))
    return grouped


def _make_forecast_row(
    *,
    organization_id: int,
    centre_id: int,
    run_id: int,
    target_date: date,
    shift: str,
    cutoff_date: date,
    user_id: int | None,
    res: ShiftForecastResult,
) -> Forecast:
    return Forecast(
        organization_id=organization_id,
        centre_id=centre_id,
        run_id=run_id,
        target_date=target_date,
        shift=shift,
        predicted_litres=res.predicted,
        lower_bound=res.lower,
        upper_bound=res.upper,
        interval_level=res.interval_level,
        model_name=res.model_name,
        model_version=MODEL_VERSION,
        is_fallback=res.is_fallback,
        data_sufficiency=res.data_sufficiency,
        observations_used=res.observations_used,
        historical_average=res.historical_average,
        std_dev=res.std_dev,
        coefficient_of_variation=res.cv,
        history_cutoff_date=cutoff_date,
        details=res.details,
        generated_by=user_id,
    )


def _combine_daily_result(
    shift_results: dict[str, ShiftForecastResult],
    *,
    method: str,
) -> ShiftForecastResult:
    """Combines MORNING + EVENING forecasts into a DAILY total (or degrades cleanly if 1 shift exists)."""
    m = shift_results.get(Shift.MORNING.value)
    e = shift_results.get(Shift.EVENING.value)
    if m and e:
        daily_pred = round(m.predicted + e.predicted, 2)
        if m.lower is not None and m.upper is not None and e.lower is not None and e.upper is not None:
            se_m = m.upper - m.predicted
            se_e = e.upper - e.predicted
            daily_margin = math.sqrt(se_m * se_m + se_e * se_e)
            daily_lo = round(max(0.0, daily_pred - daily_margin), 2)
            daily_hi = round(daily_pred + daily_margin, 2)
            daily_lvl: float | None = 0.80
        else:
            daily_lo = daily_hi = daily_lvl = None

        sufficiencies = {m.data_sufficiency, e.data_sufficiency}
        if "INSUFFICIENT" in sufficiencies:
            daily_suff = "INSUFFICIENT"
        elif "LIMITED" in sufficiencies:
            daily_suff = "LIMITED"
        else:
            daily_suff = "SUFFICIENT"

        daily_warnings = list(dict.fromkeys(m.details.get("warnings", []) + e.details.get("warnings", [])))
        daily_cv = max([x for x in (m.cv, e.cv) if x is not None], default=None)
        daily_sd = round_or_none(
            math.sqrt((m.std_dev or 0) ** 2 + (e.std_dev or 0) ** 2)
            if (m.std_dev is not None and e.std_dev is not None)
            else None,
            2,
        )
        return ShiftForecastResult(
            predicted=daily_pred,
            lower=daily_lo,
            upper=daily_hi,
            interval_level=daily_lvl,
            model_name=method,
            is_fallback=m.is_fallback or e.is_fallback,
            data_sufficiency=daily_suff,
            observations_used=m.observations_used + e.observations_used,
            historical_average=round((m.historical_average or 0) + (e.historical_average or 0), 2),
            std_dev=daily_sd,
            cv=daily_cv,
            details={
                "method_explanation": "Sum of shift-wise MORNING and EVENING forecasts.",
                "morning_predicted_l": m.predicted,
                "evening_predicted_l": e.predicted,
                "warnings": daily_warnings,
            },
        )

    only_shift_name, only = next(iter(shift_results.items()))
    return ShiftForecastResult(
        predicted=only.predicted,
        lower=None,
        upper=None,
        interval_level=None,
        model_name=method,
        is_fallback=True,
        data_sufficiency="LIMITED" if only.data_sufficiency == "SUFFICIENT" else only.data_sufficiency,
        observations_used=only.observations_used,
        historical_average=only.historical_average,
        std_dev=only.std_dev,
        cv=only.cv,
        details={
            "method_explanation": f"Only {only_shift_name} shift has historical data; daily forecast reflects {only_shift_name} shift only.",
            "warnings": only.details.get("warnings", []) + ["Missing historical records for the other shift."],
        },
    )


def generate_forecasts(
    db: Session,
    *,
    organization_id: int,
    centres: list[CollectionCentre],
    start_date: date,
    horizon_days: int,
    method: str,
    org_settings: OrganizationSettings,
    user_id: int | None,
    cutoff_date: date | None = None,
    is_demo_backfill: bool = False,
) -> tuple[ForecastRun, list[Forecast], list[dict]]:
    """Generates and persists shift-wise + daily forecasts for the requested centres and horizon."""
    cutoff = cutoff_date or start_date
    run = ForecastRun(
        organization_id=organization_id,
        method=method,
        start_date=start_date,
        horizon_days=horizon_days,
        centre_ids=[c.id for c in centres],
        parameters={
            "comparable_weeks": int(org_settings.comparable_weeks),
            "rolling_window_days": int(org_settings.rolling_window_days),
            "min_observations": int(org_settings.min_observations),
            "cutoff_date": cutoff.isoformat(),
        },
        is_demo_backfill=is_demo_backfill,
        generated_by=user_id,
    )
    db.add(run)
    db.flush()

    created: list[Forecast] = []
    skipped: list[dict] = []

    for centre in centres:
        hist_by_shift = _load_centre_history(db, centre.id, cutoff)
        for day_offset in range(horizon_days):
            target = start_date + timedelta(days=day_offset)
            shift_results: dict[str, ShiftForecastResult] = {}

            for shift_name in (Shift.MORNING.value, Shift.EVENING.value):
                res, err = forecast_from_history(
                    hist_by_shift.get(shift_name, []),
                    target_date=target,
                    method=method,
                    comparable_weeks=int(org_settings.comparable_weeks),
                    rolling_window_days=int(org_settings.rolling_window_days),
                    min_observations=int(org_settings.min_observations),
                )
                if res is None:
                    skipped.append(
                        {
                            "centre_id": centre.id,
                            "centre_name": centre.name,
                            "target_date": target,
                            "shift": shift_name,
                            "reason": err or "Insufficient data",
                        }
                    )
                    continue

                shift_results[shift_name] = res
                f_row = _make_forecast_row(
                    organization_id=organization_id,
                    centre_id=centre.id,
                    run_id=run.id,
                    target_date=target,
                    shift=shift_name,
                    cutoff_date=cutoff,
                    user_id=user_id,
                    res=res,
                )
                db.add(f_row)
                created.append(f_row)

            if shift_results:
                daily_res = _combine_daily_result(shift_results, method=method)
                daily_row = _make_forecast_row(
                    organization_id=organization_id,
                    centre_id=centre.id,
                    run_id=run.id,
                    target_date=target,
                    shift=ForecastShift.DAILY.value,
                    cutoff_date=cutoff,
                    user_id=user_id,
                    res=daily_res,
                )
                db.add(daily_row)
                created.append(daily_row)

    run.forecast_count = len(created)
    run.skipped_count = len(skipped)
    db.flush()
    return run, created, skipped


def _extract_rf_features(
    dates: list[date],
    vals: list[float],
    by_date: dict[date, float],
    *,
    idx: int,
    target_date: date,
) -> list[float]:
    """Builds the 6 chronological lag/calendar features using only indices ``< idx``."""
    recent_7 = vals[max(0, idx - 7) : idx]
    recent_14 = vals[max(0, idx - 14) : idx]
    wd_vals = [vals[j] for j in range(idx) if dates[j].weekday() == target_date.weekday()][-4:]
    lag_1 = vals[idx - 1]
    fallback_lag7 = mean(wd_vals) if wd_vals else mean(recent_7)
    lag_7 = by_date.get(target_date - timedelta(days=7), fallback_lag7)
    return [
        float(target_date.weekday()),
        lag_1,
        lag_7,
        mean(recent_7),
        mean(recent_14),
        mean(wd_vals) if wd_vals else mean(recent_7),
    ]


def _rf_predict_chronological(history: list[tuple[date, float]], target_date: date) -> float | None:
    """Walk-forward Random Forest using strictly chronological lag/calendar features."""
    if len(history) < 20:
        return None
    dates = [d for d, _ in history]
    vals = [q for _, q in history]
    by_date = {d: q for d, q in history}

    X_train = [
        _extract_rf_features(dates, vals, by_date, idx=idx, target_date=dates[idx])
        for idx in range(14, len(history))
    ]
    y_train = [vals[idx] for idx in range(14, len(history))]

    if len(X_train) < 10:
        return None

    x_pred = [_extract_rf_features(dates, vals, by_date, idx=len(history), target_date=target_date)]
    rf = RandomForestRegressor(n_estimators=60, max_depth=6, random_state=42)
    rf.fit(np.array(X_train), np.array(y_train))
    pred = float(rf.predict(np.array(x_pred))[0])
    return max(0.0, round(pred, 2))


def evaluate_methods_chronological(
    db: Session,
    *,
    organization_id: int,
    centres: list[CollectionCentre],
    start_date: date,
    end_date: date,
    methods: list[str],
    org_settings: OrganizationSettings,
    user_id: int | None,
) -> tuple[list[ForecastEvaluation], list[dict]]:
    """Walk-forward chronological backtest: for each date t in [start_date, end_date],
    only collections strictly before t are visible to the model.

    Computes:
    - ``MAE = sum(|actual - predicted|) / n``
    - ``WAPE = (sum(|actual - predicted|) / sum(actual)) * 100``
    - ``bias_pct = (sum(predicted - actual) / sum(actual)) * 100``
    """
    centre_ids = [c.id for c in centres]
    all_rows = db.execute(
        select(MilkCollection.centre_id, MilkCollection.collection_date, MilkCollection.shift, MilkCollection.quantity_l)
        .where(MilkCollection.centre_id.in_(centre_ids), MilkCollection.collection_date <= end_date)
        .order_by(MilkCollection.collection_date.asc())
    ).all()

    by_centre_shift: dict[tuple[int, str], list[tuple[date, float]]] = {}
    for cid, cdate, shift, qty in all_rows:
        by_centre_shift.setdefault((cid, shift), []).append((cdate, float(qty)))

    results: list[ForecastEvaluation] = []
    skipped: list[dict] = []

    for method in methods:
        abs_errors: list[float] = []
        signed_errors: list[float] = []
        actuals: list[float] = []
        skip_cnt = 0

        for cid in centre_ids:
            for shift_name in (Shift.MORNING.value, Shift.EVENING.value):
                series = by_centre_shift.get((cid, shift_name), [])
                actual_map = {d: q for d, q in series if start_date <= d <= end_date}
                for target in daterange(start_date, end_date):
                    if target not in actual_map:
                        continue
                    actual = actual_map[target]
                    prior = [(d, q) for d, q in series if d < target]
                    if method == "RANDOM_FOREST":
                        pred = _rf_predict_chronological(prior, target)
                    else:
                        res, _ = forecast_from_history(
                            prior,
                            target_date=target,
                            method=method,
                            comparable_weeks=int(org_settings.comparable_weeks),
                            rolling_window_days=int(org_settings.rolling_window_days),
                            min_observations=int(org_settings.min_observations),
                        )
                        pred = res.predicted if res else None

                    if pred is None:
                        skip_cnt += 1
                        continue
                    abs_errors.append(abs(actual - pred))
                    signed_errors.append(pred - actual)
                    actuals.append(actual)

        if not actuals:
            skipped.append(
                {
                    "model_name": method,
                    "reason": (
                        "Insufficient historical data before evaluation window (Random Forest requires >= 20 prior records per shift)."
                        if method == "RANDOM_FOREST"
                        else "No actual records in the evaluation window had sufficient prior history."
                    ),
                }
            )
            continue

        total_actual = sum(actuals)
        mae = round(sum(abs_errors) / len(actuals), 3)
        mean_err = round(sum(signed_errors) / len(actuals), 3)
        wape = round((sum(abs_errors) / total_actual) * 100.0, 3) if total_actual > 0 else None
        bias_pct = round((sum(signed_errors) / total_actual) * 100.0, 3) if total_actual > 0 else None

        ev = ForecastEvaluation(
            organization_id=organization_id,
            centre_id=centres[0].id if len(centres) == 1 else None,
            model_name=method,
            model_version="1.0-experimental" if method == "RANDOM_FOREST" else MODEL_VERSION,
            evaluation_start=start_date,
            evaluation_end=end_date,
            observation_count=len(actuals),
            skipped_count=skip_cnt,
            mae=mae,
            wape=wape,
            bias_pct=bias_pct,
            mean_error=mean_err,
            details={
                "centre_count": len(centres),
                "split": "chronological_walk_forward",
                "experimental": method == "RANDOM_FOREST",
            },
            created_by=user_id,
        )
        db.add(ev)
        results.append(ev)

    db.flush()
    return results, skipped
