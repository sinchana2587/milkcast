"""Seasonal & environmental intelligence: monsoon transition, fodder, herd-health & THI analysis.

Also provides strictly labelled competition reference context (Problem 7 — Agritech) so
illustrative union figures are transparent without ever masquerading as live operational data.
"""
from __future__ import annotations

from datetime import date, timedelta
from statistics import mean

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models import (
    EnvironmentalObservation,
    MilkCollection,
    OrganizationSettings,
    WeatherObservation,
)
from app.utils.common import round_or_none

VENUE_REFERENCE_CONTEXT = {
    "source_label": "ILLUSTRATIVE REFERENCE CONTEXT (Competition Problem 7 — Agritech, not live union operational data)",
    "kmf_reference": {
        "reported_peak_daily_l": 12_000_000,
        "reported_peak_note": "Approximately 1.2 crore litres/day in April 2026 (vs ~85–87 lakh litres/day a year earlier).",
        "reported_unsold_powder_tonnes": 2100,
        "reported_unsold_butter_tonnes": 800,
    },
    "mymul_manmul_reference": {
        "baseline_daily_l": 930_000,
        "post_monsoon_expected_range_l": "12,00,000 – 13,00,000 L/day",
        "producers_approx": 100_000,
        "village_societies_approx": 1090,
        "monsoon_surge_example": "Early monsoon rains can increase union daily intake by > 1 lakh litres within two weeks, overloading chilling tanks and triggering emergency tanker hires and surplus powder conversion.",
    },
    "key_observation": "Highest forecasting errors occur at seasonal turning points, particularly monsoon onset.",
}


def compute_heat_stress_thi(temp_c: float | None, humidity_pct: float | None) -> float | None:
    """Computes Livestock Temperature-Humidity Index (THI) using standard dairy formula."""
    if temp_c is None or humidity_pct is None:
        return None
    thi = (1.8 * temp_c + 32.0) - (0.55 - 0.0055 * humidity_pct) * (1.8 * temp_c - 26.0)
    return round(thi, 1)


def build_seasonal_summary(
    db: Session,
    *,
    organization_id: int,
    as_of_date: date,
    org_settings: OrganizationSettings,
    centre_id: int | None = None,
) -> dict:
    """Computes transparent monsoon, rainfall, fodder, herd-health and procurement-momentum signals."""
    w_start_30 = as_of_date - timedelta(days=29)
    w_start_7 = as_of_date - timedelta(days=6)
    f_end_14 = as_of_date + timedelta(days=14)

    weather_stmt = select(WeatherObservation).where(
        WeatherObservation.organization_id == organization_id,
        WeatherObservation.obs_date >= w_start_30,
        WeatherObservation.obs_date <= f_end_14,
    )
    if centre_id is not None:
        weather_stmt = weather_stmt.where(
            (WeatherObservation.centre_id == centre_id) | (WeatherObservation.centre_id.is_(None))
        )
    weather_rows = list(db.scalars(weather_stmt.order_by(WeatherObservation.obs_date.asc())).all())

    observed_30 = [w for w in weather_rows if w.record_kind == "OBSERVED" and w.obs_date <= as_of_date]
    observed_7 = [w for w in observed_30 if w.obs_date >= w_start_7]
    forecast_next = [w for w in weather_rows if w.record_kind == "FORECAST" and w.obs_date > as_of_date]

    rain_7d = round(sum(float(w.rainfall_mm or 0.0) for w in observed_7), 2) if observed_7 else None
    rain_30d = round(sum(float(w.rainfall_mm or 0.0) for w in observed_30), 2) if observed_30 else None
    forecast_rain_7d = (
        round(
            sum(float(w.rainfall_mm or 0.0) for w in forecast_next if w.obs_date <= as_of_date + timedelta(days=7)),
            2,
        )
        if forecast_next
        else None
    )

    latest_weather = observed_30[-1] if observed_30 else None
    latest_thi = (
        compute_heat_stress_thi(latest_weather.temp_max_c or latest_weather.temp_avg_c, latest_weather.humidity_pct)
        if latest_weather
        else None
    )

    env_stmt = select(EnvironmentalObservation).where(
        EnvironmentalObservation.organization_id == organization_id,
        EnvironmentalObservation.obs_date <= as_of_date,
    )
    if centre_id is not None:
        env_stmt = env_stmt.where(
            (EnvironmentalObservation.centre_id == centre_id) | (EnvironmentalObservation.centre_id.is_(None))
        )
    latest_env = db.scalar(env_stmt.order_by(desc(EnvironmentalObservation.obs_date), desc(EnvironmentalObservation.id)).limit(1))

    # Procurement momentum (last 7 days vs prior 21 days daily total)
    col_stmt = select(MilkCollection.collection_date, MilkCollection.quantity_l).where(
        MilkCollection.organization_id == organization_id,
        MilkCollection.collection_date >= w_start_30,
        MilkCollection.collection_date <= as_of_date,
    )
    if centre_id is not None:
        col_stmt = col_stmt.where(MilkCollection.centre_id == centre_id)
    daily_totals: dict[date, float] = {}
    for c_date, qty in db.execute(col_stmt).all():
        daily_totals[c_date] = round(daily_totals.get(c_date, 0.0) + float(qty), 2)

    recent_7_vals = [v for d, v in daily_totals.items() if d >= w_start_7]
    prior_vals = [v for d, v in daily_totals.items() if d < w_start_7]
    recent_avg = mean(recent_7_vals) if recent_7_vals else None
    prior_avg = mean(prior_vals) if prior_vals else None
    momentum_pct = (
        round(((recent_avg - prior_avg) / prior_avg) * 100.0, 2)
        if (recent_avg is not None and prior_avg is not None and prior_avg > 0)
        else None
    )

    # Turning-point / monsoon transition assessment
    spike_thresh = float(org_settings.monsoon_rainfall_spike_mm)
    monsoon_status = latest_weather.monsoon_status if (latest_weather and latest_weather.monsoon_status) else None
    turning_point_detected = False
    turning_reasons: list[str] = []

    if rain_7d is not None and rain_7d >= spike_thresh:
        turning_point_detected = True
        turning_reasons.append(f"Trailing 7-day observed rainfall ({rain_7d:.1f} mm) meets or exceeds monsoon spike threshold ({spike_thresh:.0f} mm).")
    if forecast_rain_7d is not None and forecast_rain_7d >= spike_thresh:
        turning_point_detected = True
        turning_reasons.append(f"Next 7-day forecast rainfall ({forecast_rain_7d:.1f} mm) indicates imminent heavy rain.")
    if monsoon_status in ("ONSET", "ACTIVE_MONSOON"):
        turning_point_detected = True
        turning_reasons.append(f"Observed monsoon phase is {monsoon_status.replace('_', ' ').title()}.")
    if momentum_pct is not None and abs(momentum_pct) >= float(org_settings.trend_change_pct):
        turning_point_detected = True
        direction = "surge" if momentum_pct > 0 else "decline"
        turning_reasons.append(f"7-day daily intake shows a {momentum_pct:+.1f}% {direction} versus trailing baseline.")

    missing_indicators: list[str] = []
    if not observed_7:
        missing_indicators.append("Recent 7-day observed weather records are missing or incomplete.")
    if latest_env is None or (as_of_date - latest_env.obs_date).days > 14:
        missing_indicators.append("Recent fodder, herd-health, or lactation observations (>14 days old or missing).")
    else:
        if not latest_env.fodder_availability:
            missing_indicators.append("Fodder availability indicator not reported.")
        if not latest_env.herd_health_status:
            missing_indicators.append("Herd-health indicator not reported.")

    return {
        "as_of_date": as_of_date,
        "monsoon_status": monsoon_status or "UNKNOWN",
        "turning_point_detected": turning_point_detected,
        "turning_point_reasons": turning_reasons,
        "observed_rainfall_7d_mm": rain_7d,
        "observed_rainfall_30d_mm": rain_30d,
        "forecast_rainfall_7d_mm": forecast_rain_7d,
        "latest_temp_avg_c": round_or_none(latest_weather.temp_avg_c, 1) if latest_weather else None,
        "latest_humidity_pct": round_or_none(latest_weather.humidity_pct, 1) if latest_weather else None,
        "heat_stress_thi": latest_thi,
        "procurement_momentum_pct": momentum_pct,
        "recent_7d_avg_l": round_or_none(recent_avg, 2),
        "baseline_prior_avg_l": round_or_none(prior_avg, 2),
        "latest_fodder_availability": latest_env.fodder_availability if latest_env else None,
        "latest_fodder_quality": latest_env.fodder_quality if latest_env else None,
        "latest_herd_health": latest_env.herd_health_status if latest_env else None,
        "latest_active_farmers": latest_env.active_farmer_count if latest_env else None,
        "lactation_distribution": (
            {
                "early_pct": latest_env.lactation_early_pct,
                "mid_pct": latest_env.lactation_mid_pct,
                "late_pct": latest_env.lactation_late_pct,
                "dry_pct": latest_env.lactation_dry_pct,
            }
            if latest_env
            and any(
                x is not None
                for x in (
                    latest_env.lactation_early_pct,
                    latest_env.lactation_mid_pct,
                    latest_env.lactation_late_pct,
                    latest_env.lactation_dry_pct,
                )
            )
            else None
        ),
        "latest_env_obs_date": latest_env.obs_date if latest_env else None,
        "weather_observed_count": len(observed_30),
        "weather_forecast_count": len(forecast_next),
        "missing_indicators": missing_indicators,
        "causation_disclaimer": (
            "Environmental and meteorological signals highlight historical co-movement and operational risk "
            "and do not prove direct causation."
        ),
    }
