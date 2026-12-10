"""Weather API integration (Open-Meteo) with graceful offline fallback.

Never fabricates meteorological values when external APIs or coordinates are unavailable.
Clearly separates ``OBSERVED`` historical weather from ``FORECAST`` weather predictions.
"""
from __future__ import annotations

from datetime import date, timedelta
import logging

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CollectionCentre, WeatherObservation

logger = logging.getLogger("milkcast.weather")

_WMO_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    80: "Rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    95: "Thunderstorm",
}


def _infer_monsoon_status(rainfall_mm: float | None, spike_threshold_mm: float) -> str:
    if rainfall_mm is None:
        return "DRY"
    if rainfall_mm >= spike_threshold_mm:
        return "ACTIVE_MONSOON"
    if rainfall_mm >= 10.0:
        return "ONSET"
    if rainfall_mm >= 2.0:
        return "PRE_MONSOON"
    return "DRY"


def _upsert_weather_row(
    db: Session,
    *,
    organization_id: int,
    centre_id: int | None,
    obs_date: date,
    record_kind: str,
    source: str,
    temp_min_c: float | None,
    temp_max_c: float | None,
    temp_avg_c: float | None,
    rainfall_mm: float | None,
    humidity_pct: float | None,
    condition: str | None,
    monsoon_status: str | None,
    recorded_by: int | None,
) -> WeatherObservation:
    stmt = select(WeatherObservation).where(
        WeatherObservation.organization_id == organization_id,
        WeatherObservation.obs_date == obs_date,
        WeatherObservation.record_kind == record_kind,
    )
    if centre_id is None:
        stmt = stmt.where(WeatherObservation.centre_id.is_(None))
    else:
        stmt = stmt.where(WeatherObservation.centre_id == centre_id)

    row = db.scalar(stmt)
    if row is None:
        row = WeatherObservation(
            organization_id=organization_id,
            centre_id=centre_id,
            obs_date=obs_date,
            record_kind=record_kind,
        )
        db.add(row)

    row.source = source
    row.temp_min_c = temp_min_c
    row.temp_max_c = temp_max_c
    row.temp_avg_c = temp_avg_c
    row.rainfall_mm = rainfall_mm
    row.humidity_pct = humidity_pct
    row.condition = condition
    row.monsoon_status = monsoon_status
    row.recorded_by = recorded_by
    return row


def sync_open_meteo_weather(
    db: Session,
    *,
    organization_id: int,
    centre: CollectionCentre | None,
    latitude: float,
    longitude: float,
    today: date,
    days_forecast: int,
    monsoon_spike_mm: float,
    user_id: int | None,
) -> dict:
    """Fetches daily weather from Open-Meteo and persists OBSERVED vs FORECAST records.

    If Open-Meteo is unreachable or returns an error, returns ``status='API_UNAVAILABLE'``
    without altering existing database records.
    """
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,relative_humidity_2m_mean,weather_code",
        "past_days": 7,
        "forecast_days": days_forecast,
        "timezone": "auto",
    }
    try:
        resp = httpx.get("https://api.open-meteo.com/v1/forecast", params=params, timeout=6.0)
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        logger.warning("Open-Meteo weather sync unavailable: %s", exc.__class__.__name__)
        return {
            "status": "API_UNAVAILABLE",
            "synced_observed": 0,
            "synced_forecast": 0,
            "message": "External weather API is currently unavailable. Continue using local observations or manual weather entry.",
        }

    daily = payload.get("daily") or {}
    dates = daily.get("time") or []
    t_maxs = daily.get("temperature_2m_max") or []
    t_mins = daily.get("temperature_2m_min") or []
    rains = daily.get("precipitation_sum") or []
    hums = daily.get("relative_humidity_2m_mean") or []
    codes = daily.get("weather_code") or []

    observed_cnt = 0
    forecast_cnt = 0
    for idx, d_str in enumerate(dates):
        try:
            obs_date = date.fromisoformat(d_str)
        except ValueError:
            continue

        t_max = t_maxs[idx] if idx < len(t_maxs) else None
        t_min = t_mins[idx] if idx < len(t_mins) else None
        t_avg = round((float(t_max) + float(t_min)) / 2.0, 2) if (t_max is not None and t_min is not None) else None
        rain = rains[idx] if idx < len(rains) else None
        hum = hums[idx] if idx < len(hums) else None
        wcode = codes[idx] if idx < len(codes) else None
        condition = _WMO_CODES.get(int(wcode), "Measured weather") if wcode is not None else None
        kind = "OBSERVED" if obs_date <= today else "FORECAST"

        _upsert_weather_row(
            db,
            organization_id=organization_id,
            centre_id=centre.id if centre else None,
            obs_date=obs_date,
            record_kind=kind,
            source="OPEN_METEO",
            temp_min_c=round(float(t_min), 2) if t_min is not None else None,
            temp_max_c=round(float(t_max), 2) if t_max is not None else None,
            temp_avg_c=t_avg,
            rainfall_mm=round(float(rain), 2) if rain is not None else None,
            humidity_pct=round(float(hum), 2) if hum is not None else None,
            condition=condition,
            monsoon_status=_infer_monsoon_status(float(rain) if rain is not None else None, monsoon_spike_mm),
            recorded_by=user_id,
        )
        if kind == "OBSERVED":
            observed_cnt += 1
        else:
            forecast_cnt += 1

    db.flush()
    return {
        "status": "OK",
        "synced_observed": observed_cnt,
        "synced_forecast": forecast_cnt,
        "message": f"Synchronised {observed_cnt} observed and {forecast_cnt} forecast daily weather records from Open-Meteo.",
    }
