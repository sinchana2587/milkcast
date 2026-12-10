"""Transparent statistical & seasonal milk arrival forecasting engine.

No generative AI or external LLM services are used. Every prediction is derived from
deterministic calculations over persisted historical records strictly prior to the
history cutoff date, optionally enriched by real persisted seasonal indicators:

- **Comparable-Day Average (``COMPARABLE_DAY_AVG``):**
  Mean of the last ``comparable_weeks`` observations on the same weekday, centre and shift.
- **Rolling Window Average (``ROLLING_AVG``):**
  Unweighted mean of the last ``rolling_window_days`` recorded observations.
- **Weekday-Adjusted Rolling Average (``WEEKDAY_ADJUSTED_ROLLING``):**
  Recent rolling mean multiplied by seasonal weekday ratio clamped to ``[0.5, 2.0]``.
- **Seasonal Multi-Factor Model (``SEASONAL_MULTI_FACTOR``):**
  Starts from the weekday-aware baseline and applies transparent, bounded multipliers from
  persisted procurement momentum, monsoon/rainfall observations, fodder availability,
  herd-health / THI indicators, and productive animal changes—generating a readable
  explanation that explicitly discloses missing indicators without claiming causation.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta
from statistics import mean, median, stdev

import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models import (
    CollectionCentre,
    EnvironmentalObservation,
    Forecast,
    ForecastEvaluation,
    ForecastRun,
    ForecastShift,
    MilkCollection,
    OrganizationSettings,
    Shift,
    WeatherObservation,
)
from app.utils.common import daterange, round_or_none

MODEL_VERSION = "1.1"

METHOD_LABELS = {
    "COMPARABLE_DAY_AVG": "Comparable-Day Average",
    "ROLLING_AVG": "Rolling Window Average",
    "WEEKDAY_ADJUSTED_ROLLING": "Weekday-Adjusted Rolling Average",
    "SEASONAL_MULTI_FACTOR": "Seasonal Multi-Factor (Monsoon / Fodder / Herd)",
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
    explanation: str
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
        explanation = f"Forecast based on the mean of the last {len(vals)} comparable {target_date.strftime('%A')} entries ({avg:.1f} L)."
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
            explanation=explanation,
            details={
                "method_explanation": explanation,
                "observations": obs_list,
                "warnings": warnings,
            },
        )

    recent = history[-rolling_window_days:]
    vals = [q for _, q in recent]
    avg, sd, cv = _compute_stats(vals)
    is_limited = len(vals) >= min_observations
    warnings.append(
        f"Only {len(comp)} comparable {target_date.strftime('%A')} record(s) found (minimum {min_observations}); "
        f"fell back to recent {len(vals)}-observation average."
    )
    obs_list = [{"date": d.isoformat(), "quantity_l": round(q, 2), "weekday": d.strftime("%A")} for d, q in recent]
    explanation = f"Fallback estimate using the most recent {len(vals)} collection records because comparable {target_date.strftime('%A')} history is limited."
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
        explanation=explanation,
        details={
            "method_explanation": explanation,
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
    explanation = f"Rolling average over the last {len(vals)} recorded shift observations ({avg:.1f} L)."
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
        explanation=explanation,
        details={
            "method_explanation": explanation,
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
        explanation = (
            f"Recent {len(recent_slice)}-obs rolling mean ({recent_roll:.1f} L) "
            f"multiplied by {target_date.strftime('%A')} factor ({factor:.3f})."
        )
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
            explanation=explanation,
            details={
                "method_explanation": explanation,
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
    fb.explanation = fb.details["warnings"][-1]
    return fb


def _load_seasonal_drivers(
    db: Session,
    *,
    organization_id: int,
    centre_id: int,
    cutoff_date: date,
    org_settings: OrganizationSettings,
) -> dict:
    """Loads persisted weather (< cutoff or forecast >= cutoff) and latest env observation."""
    w_start = cutoff_date - timedelta(days=14)
    weather_rows = list(
        db.scalars(
            select(WeatherObservation)
            .where(
                WeatherObservation.organization_id == organization_id,
                (WeatherObservation.centre_id == centre_id) | (WeatherObservation.centre_id.is_(None)),
                WeatherObservation.obs_date >= w_start,
                WeatherObservation.obs_date < cutoff_date,
                WeatherObservation.record_kind == "OBSERVED",
            )
            .order_by(WeatherObservation.obs_date.desc())
        ).all()
    )
    rain_14d = round(sum(float(w.rainfall_mm or 0.0) for w in weather_rows), 2) if weather_rows else None
    rain_7d_rows = [w for w in weather_rows if w.obs_date >= cutoff_date - timedelta(days=7)]
    rain_7d = round(sum(float(w.rainfall_mm or 0.0) for w in rain_7d_rows), 2) if rain_7d_rows else None
    latest_w = weather_rows[0] if weather_rows else None

    env_row = db.scalar(
        select(EnvironmentalObservation)
        .where(
            EnvironmentalObservation.organization_id == organization_id,
            (EnvironmentalObservation.centre_id == centre_id) | (EnvironmentalObservation.centre_id.is_(None)),
            EnvironmentalObservation.obs_date < cutoff_date,
        )
        .order_by(desc(EnvironmentalObservation.obs_date), desc(EnvironmentalObservation.id))
        .limit(1)
    )

    return {
        "has_weather": bool(weather_rows),
        "rain_7d_mm": rain_7d,
        "rain_14d_mm": rain_14d,
        "monsoon_status": latest_w.monsoon_status if latest_w else None,
        "temp_max_c": float(latest_w.temp_max_c) if (latest_w and latest_w.temp_max_c is not None) else None,
        "humidity_pct": float(latest_w.humidity_pct) if (latest_w and latest_w.humidity_pct is not None) else None,
        "monsoon_spike_mm": float(org_settings.monsoon_rainfall_spike_mm),
        "fodder_availability": env_row.fodder_availability if env_row else None,
        "herd_health_status": env_row.herd_health_status if env_row else None,
        "productive_animals_delta_pct": env_row.productive_animals_delta_pct if env_row else None,
        "env_obs_date": env_row.obs_date.isoformat() if env_row else None,
    }


def _forecast_seasonal_multi_factor(
    history: list[tuple[date, float]],
    *,
    target_date: date,
    comparable_weeks: int,
    rolling_window_days: int,
    min_observations: int,
    seasonal_drivers: dict | None,
) -> ShiftForecastResult:
    """Transparent seasonal & indicator-adjusted forecast built atop the comparable-day baseline."""
    base = _forecast_comparable_day(
        history,
        target_date=target_date,
        comparable_weeks=comparable_weeks,
        rolling_window_days=rolling_window_days,
        min_observations=min_observations,
    )
    baseline_val = base.predicted
    factors: list[dict] = []
    missing_notes: list[str] = []
    adj_pct = 0.0

    # 1. Recent procurement momentum (last 7 observations vs trailing baseline)
    if len(history) >= 14:
        recent_7 = mean(q for _, q in history[-7:])
        prior_21 = mean(q for _, q in history[-28:-7])
        if prior_21 > 0:
            mom = ((recent_7 - prior_21) / prior_21) * 100.0
            # Dampen momentum to avoid runaway extrapolation
            capped_mom = max(-12.0, min(18.0, mom * 0.55))
            if abs(capped_mom) >= 1.5:
                adj_pct += capped_mom
                factors.append(
                    {
                        "factor": "Recent Procurement Momentum",
                        "adjustment_pct": round(capped_mom, 2),
                        "evidence": f"Last 7 records avg {recent_7:.1f} L vs prior avg {prior_21:.1f} L ({mom:+.1f}% raw shift).",
                    }
                )

    drivers = seasonal_drivers or {}
    if drivers.get("has_weather"):
        rain_7 = drivers.get("rain_7d_mm") or 0.0
        spike = drivers.get("monsoon_spike_mm") or 45.0
        m_status = drivers.get("monsoon_status")
        if m_status in ("ONSET", "ACTIVE_MONSOON") or rain_7 >= spike:
            rain_adj = 6.0 if rain_7 >= spike * 1.5 else 4.0
            adj_pct += rain_adj
            factors.append(
                {
                    "factor": "Monsoon & Rainfall Transition",
                    "adjustment_pct": rain_adj,
                    "evidence": f"7-day observed rainfall {rain_7:.1f} mm (phase: {m_status or 'Active'}). Co-movement only, not guaranteed causation.",
                }
            )
        t_max = drivers.get("temp_max_c")
        hum = drivers.get("humidity_pct")
        if t_max is not None and hum is not None:
            thi = (1.8 * t_max + 32.0) - (0.55 - 0.0055 * hum) * (1.8 * t_max - 26.0)
            if thi >= 80.0:
                adj_pct -= 5.0
                factors.append(
                    {
                        "factor": "Dairy Heat-Stress Index (THI)",
                        "adjustment_pct": -5.0,
                        "evidence": f"Estimated livestock THI is {thi:.1f} (>=80 threshold), historically linked to heat-stress yield dip.",
                    }
                )
    else:
        missing_notes.append("Weather / rainfall observations unavailable.")

    fodder = drivers.get("fodder_availability")
    if fodder:
        fodder_map = {"ADEQUATE": 2.0, "MODERATE": 0.0, "SHORTAGE": -6.0, "CRITICAL": -12.0}
        f_adj = fodder_map.get(fodder, 0.0)
        if f_adj != 0.0:
            adj_pct += f_adj
            factors.append(
                {
                    "factor": "Fodder Availability",
                    "adjustment_pct": f_adj,
                    "evidence": f"Reported fodder status: {fodder} (recorded {drivers.get('env_obs_date') or 'recently'}).",
                }
            )
    else:
        missing_notes.append("Fodder availability indicator incomplete.")

    herd = drivers.get("herd_health_status")
    if herd:
        herd_map = {"NORMAL": 0.0, "HEAT_STRESS": -5.0, "MODERATE_ISSUE": -4.0, "DISEASE_OUTBREAK": -12.0}
        h_adj = herd_map.get(herd, 0.0)
        if h_adj != 0.0:
            adj_pct += h_adj
            factors.append(
                {
                    "factor": "Herd Health Observation",
                    "adjustment_pct": h_adj,
                    "evidence": f"Reported herd health: {herd}.",
                }
            )
    else:
        missing_notes.append("Herd-health indicator incomplete.")

    prod_delta = drivers.get("productive_animals_delta_pct")
    if prod_delta is not None and abs(float(prod_delta)) >= 1.0:
        p_adj = max(-15.0, min(15.0, float(prod_delta) * 0.8))
        adj_pct += p_adj
        factors.append(
            {
                "factor": "Productive Herd Size Change",
                "adjustment_pct": round(p_adj, 2),
                "evidence": f"Active milking herd shift reported at {float(prod_delta):+.1f}%.",
            }
        )

    # Bound total multi-factor adjustment safely [-25%, +30%]
    net_adj_pct = max(-25.0, min(30.0, adj_pct))
    adjusted_pred = round(max(0.0, baseline_val * (1.0 + net_adj_pct / 100.0)), 2)

    direction_phrase = (
        f"increase by ~{net_adj_pct:.1f}%"
        if net_adj_pct >= 2.0
        else (f"decrease by ~{abs(net_adj_pct):.1f}%" if net_adj_pct <= -2.0 else "remain steady near")
    )
    factor_names = ", ".join(f["factor"] for f in factors) if factors else "historical weekday averages only"
    missing_clause = (
        f" Missing indicators ({'; '.join(missing_notes)}) mean this forecast should be reviewed by the procurement team."
        if missing_notes
        else ""
    )
    explanation = (
        f"Milk collection is expected to {direction_phrase} compared with the recent baseline ({baseline_val:.1f} L -> {adjusted_pred:.1f} L). "
        f"Contributing signals: {factor_names}.{missing_clause}"
    )

    lo = round(max(0.0, base.lower * (1.0 + net_adj_pct / 100.0)), 2) if base.lower is not None else None
    hi = round(base.upper * (1.0 + net_adj_pct / 100.0), 2) if base.upper is not None else None

    details = dict(base.details)
    details.update(
        {
            "method_explanation": explanation,
            "baseline_predicted_l": baseline_val,
            "net_adjustment_pct": round(net_adj_pct, 2),
            "factors": factors,
            "missing_indicators": missing_notes,
        }
    )

    return ShiftForecastResult(
        predicted=adjusted_pred,
        lower=lo,
        upper=hi,
        interval_level=base.interval_level,
        model_name="SEASONAL_MULTI_FACTOR",
        is_fallback=base.is_fallback,
        data_sufficiency=base.data_sufficiency if not missing_notes else ("LIMITED" if base.data_sufficiency == "SUFFICIENT" else base.data_sufficiency),
        observations_used=base.observations_used,
        historical_average=base.historical_average,
        std_dev=base.std_dev,
        cv=base.cv,
        explanation=explanation,
        details=details,
    )


def forecast_from_history(
    history: list[tuple[date, float]],
    *,
    target_date: date,
    method: str,
    comparable_weeks: int,
    rolling_window_days: int,
    min_observations: int,
    seasonal_drivers: dict | None = None,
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
    if method == "SEASONAL_MULTI_FACTOR":
        return (
            _forecast_seasonal_multi_factor(
                history,
                target_date=target_date,
                comparable_weeks=comparable_weeks,
                rolling_window_days=rolling_window_days,
                min_observations=min_observations,
                seasonal_drivers=seasonal_drivers,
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
        explanation=res.explanation,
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
        explanation = m.explanation if method == "SEASONAL_MULTI_FACTOR" else f"Daily total forecast ({daily_pred:.1f} L) combining Morning ({m.predicted:.1f} L) and Evening ({e.predicted:.1f} L) predictions."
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
            explanation=explanation,
            details={
                "method_explanation": explanation,
                "morning_predicted_l": m.predicted,
                "evening_predicted_l": e.predicted,
                "factors": m.details.get("factors", []),
                "missing_indicators": m.details.get("missing_indicators", []),
                "warnings": daily_warnings,
            },
        )

    only_shift_name, only = next(iter(shift_results.items()))
    explanation = f"Only {only_shift_name} shift has historical data; daily forecast reflects {only_shift_name} shift only."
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
        explanation=explanation,
        details={
            "method_explanation": explanation,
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
        drivers = (
            _load_seasonal_drivers(
                db,
                organization_id=organization_id,
                centre_id=centre.id,
                cutoff_date=cutoff,
                org_settings=org_settings,
            )
            if method == "SEASONAL_MULTI_FACTOR"
            else None
        )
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
                    seasonal_drivers=drivers,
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


def simulate_monsoon_scenario(
    db: Session,
    *,
    organization_id: int,
    centres: list[CollectionCentre],
    start_date: date,
    horizon_days: int,
    simulated_7d_rainfall_mm: float,
    simulated_fodder_status: str,
    simulated_herd_health: str,
    org_settings: OrganizationSettings,
) -> dict:
    """Runs a read-only what-if seasonal simulation without mutating historical records or persisted forecasts."""
    sim_drivers = {
        "has_weather": True,
        "rain_7d_mm": simulated_7d_rainfall_mm,
        "rain_14d_mm": simulated_7d_rainfall_mm * 1.4,
        "monsoon_status": "ACTIVE_MONSOON" if simulated_7d_rainfall_mm >= float(org_settings.monsoon_rainfall_spike_mm) else "PRE_MONSOON",
        "temp_max_c": None,
        "humidity_pct": None,
        "monsoon_spike_mm": float(org_settings.monsoon_rainfall_spike_mm),
        "fodder_availability": simulated_fodder_status,
        "herd_health_status": simulated_herd_health,
        "productive_animals_delta_pct": None,
        "env_obs_date": start_date.isoformat(),
    }
    daily_series = []
    hist_cache = {c.id: _load_centre_history(db, c.id, start_date) for c in centres}
    total_installed = sum(float(c.installed_capacity_l) for c in centres)

    for offset in range(horizon_days):
        t_date = start_date + timedelta(days=offset)
        baseline_sum = 0.0
        sim_sum = 0.0
        # Progressive ramp over 14 days for monsoon transition simulation
        ramp = min(1.0, (offset + 1) / 10.0) if simulated_7d_rainfall_mm >= float(org_settings.monsoon_rainfall_spike_mm) else 1.0
        for c in centres:
            for sh in (Shift.MORNING.value, Shift.EVENING.value):
                hist = hist_cache[c.id].get(sh, [])
                base_r, _ = forecast_from_history(
                    hist,
                    target_date=t_date,
                    method="COMPARABLE_DAY_AVG",
                    comparable_weeks=int(org_settings.comparable_weeks),
                    rolling_window_days=int(org_settings.rolling_window_days),
                    min_observations=int(org_settings.min_observations),
                )
                sim_r, _ = forecast_from_history(
                    hist,
                    target_date=t_date,
                    method="SEASONAL_MULTI_FACTOR",
                    comparable_weeks=int(org_settings.comparable_weeks),
                    rolling_window_days=int(org_settings.rolling_window_days),
                    min_observations=int(org_settings.min_observations),
                    seasonal_drivers=sim_drivers,
                )
                if base_r and sim_r:
                    baseline_sum += base_r.predicted
                    delta = (sim_r.predicted - base_r.predicted) * ramp
                    sim_sum += max(0.0, base_r.predicted + delta)

        excess_vs_installed = max(0.0, sim_sum - total_installed)
        daily_series.append(
            {
                "date": t_date.isoformat(),
                "baseline_l": round(baseline_sum, 2),
                "simulated_l": round(sim_sum, 2),
                "delta_l": round(sim_sum - baseline_sum, 2),
                "installed_chilling_l": round(total_installed, 2),
                "projected_over_installed_l": round(excess_vs_installed, 2),
            }
        )

    peak_day = max(daily_series, key=lambda x: x["simulated_l"], default=None)
    return {
        "scenario_label": "SCENARIO SIMULATION (Not live operational records)",
        "start_date": start_date.isoformat(),
        "horizon_days": horizon_days,
        "inputs": {
            "simulated_7d_rainfall_mm": simulated_7d_rainfall_mm,
            "simulated_fodder_status": simulated_fodder_status,
            "simulated_herd_health": simulated_herd_health,
        },
        "peak_day": peak_day,
        "series": daily_series,
    }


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
    """Walk-forward chronological backtest strictly before each target date."""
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
                        drivers = (
                            _load_seasonal_drivers(
                                db,
                                organization_id=organization_id,
                                centre_id=cid,
                                cutoff_date=target,
                                org_settings=org_settings,
                            )
                            if method == "SEASONAL_MULTI_FACTOR"
                            else None
                        )
                        res, _ = forecast_from_history(
                            prior,
                            target_date=target,
                            method=method,
                            comparable_weeks=int(org_settings.comparable_weeks),
                            rolling_window_days=int(org_settings.rolling_window_days),
                            min_observations=int(org_settings.min_observations),
                            seasonal_drivers=drivers,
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
