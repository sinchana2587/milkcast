"""Seasonal, meteorological, fodder, herd-health and reference-context endpoints."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.errors import not_found, validation_error
from app.database.session import get_db
from app.models import CollectionCentre, EnvironmentalObservation, Role, User, VillageSociety, WeatherObservation
from app.schemas.domain import (
    EnvironmentalObservationCreate,
    EnvironmentalObservationOut,
    WeatherObservationCreate,
    WeatherObservationOut,
    WeatherSyncRequest,
)
from app.security.deps import get_authorized_centre, get_current_user, get_org_settings, require_manager_or_admin
from app.services.audit import record_audit
from app.services.seasonal import VENUE_REFERENCE_CONTEXT, build_seasonal_summary
from app.services.weather import _upsert_weather_row, sync_open_meteo_weather
from app.utils.common import local_today

router = APIRouter(prefix="/environment", tags=["Seasonal & Environmental Intelligence"])


def _weather_out(w: WeatherObservation) -> WeatherObservationOut:
    return WeatherObservationOut(
        id=w.id,
        centre_id=w.centre_id,
        centre_name=w.centre.name if w.centre else "Union-wide",
        obs_date=w.obs_date,
        record_kind=w.record_kind,
        source=w.source,
        temp_min_c=w.temp_min_c,
        temp_max_c=w.temp_max_c,
        temp_avg_c=w.temp_avg_c,
        rainfall_mm=w.rainfall_mm,
        humidity_pct=w.humidity_pct,
        condition=w.condition,
        monsoon_status=w.monsoon_status,
        notes=w.notes,
        recorded_by_name=w.recorder.name if w.recorder else None,
        created_at=w.created_at,
    )


def _env_out(e: EnvironmentalObservation) -> EnvironmentalObservationOut:
    return EnvironmentalObservationOut(
        id=e.id,
        society_id=e.society_id,
        society_name=e.society.name if e.society else None,
        centre_id=e.centre_id,
        centre_name=e.centre.name if e.centre else "Union-wide",
        obs_date=e.obs_date,
        source=e.source,
        fodder_availability=e.fodder_availability,
        fodder_quality=e.fodder_quality,
        green_fodder_status=e.green_fodder_status,
        dry_fodder_status=e.dry_fodder_status,
        feed_price_index=e.feed_price_index,
        herd_health_status=e.herd_health_status,
        heat_stress_index=e.heat_stress_index,
        productive_animals_delta_pct=e.productive_animals_delta_pct,
        active_farmer_count=e.active_farmer_count,
        lactation_early_pct=e.lactation_early_pct,
        lactation_mid_pct=e.lactation_mid_pct,
        lactation_late_pct=e.lactation_late_pct,
        lactation_dry_pct=e.lactation_dry_pct,
        disease_notes=e.disease_notes,
        notes=e.notes,
        recorded_by_name=e.recorder.name if e.recorder else None,
        created_at=e.created_at,
    )


@router.get("")
def get_environment_overview(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    centre_id: int | None = None,
    days: int = Query(30, ge=7, le=120),
):
    org_settings = get_org_settings(db, user.organization_id)
    today = local_today(org_settings.timezone)
    target_centre_id = user.centre_id if user.role == Role.OPERATOR.value else centre_id
    if target_centre_id is not None:
        get_authorized_centre(db, user, target_centre_id)

    summary = build_seasonal_summary(
        db,
        organization_id=user.organization_id,
        as_of_date=today,
        org_settings=org_settings,
        centre_id=target_centre_id,
    )
    start_d = today - timedelta(days=days - 1)
    end_d = today + timedelta(days=14)

    w_stmt = (
        select(WeatherObservation)
        .options(joinedload(WeatherObservation.centre), joinedload(WeatherObservation.recorder))
        .where(
            WeatherObservation.organization_id == user.organization_id,
            WeatherObservation.obs_date >= start_d,
            WeatherObservation.obs_date <= end_d,
        )
    )
    if target_centre_id is not None:
        w_stmt = w_stmt.where(
            (WeatherObservation.centre_id == target_centre_id) | (WeatherObservation.centre_id.is_(None))
        )
    weather_rows = list(db.scalars(w_stmt.order_by(WeatherObservation.obs_date.desc(), WeatherObservation.id.desc())).all())

    e_stmt = (
        select(EnvironmentalObservation)
        .options(
            joinedload(EnvironmentalObservation.centre),
            joinedload(EnvironmentalObservation.society),
            joinedload(EnvironmentalObservation.recorder),
        )
        .where(EnvironmentalObservation.organization_id == user.organization_id)
    )
    if target_centre_id is not None:
        e_stmt = e_stmt.where(
            (EnvironmentalObservation.centre_id == target_centre_id) | (EnvironmentalObservation.centre_id.is_(None))
        )
    env_rows = list(db.scalars(e_stmt.order_by(EnvironmentalObservation.obs_date.desc(), EnvironmentalObservation.id.desc()).limit(30)).all())

    return {
        "summary": summary,
        "weather": [_weather_out(w) for w in weather_rows],
        "observations": [_env_out(e) for e in env_rows],
    }


@router.get("/seasonal-trends")
def get_seasonal_trends(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    centre_id: int | None = None,
    days: int = Query(30, ge=7, le=120),
):
    return get_environment_overview(db, user, centre_id=centre_id, days=days)


@router.post("/weather", response_model=WeatherObservationOut, status_code=status.HTTP_201_CREATED)
def record_weather_observation(
    body: WeatherObservationCreate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
):
    target_centre_id = body.centre_id
    if user.role == Role.OPERATOR.value:
        if user.centre_id is None:
            raise validation_error("Assign a collection centre before logging local weather.")
        if target_centre_id is not None and target_centre_id != user.centre_id:
            get_authorized_centre(db, user, target_centre_id)
        target_centre_id = user.centre_id
    elif target_centre_id is not None:
        get_authorized_centre(db, user, target_centre_id)

    row = _upsert_weather_row(
        db,
        organization_id=user.organization_id,
        centre_id=target_centre_id,
        obs_date=body.obs_date,
        record_kind=body.record_kind,
        source="MANUAL",
        temp_min_c=body.temp_min_c,
        temp_max_c=body.temp_max_c,
        temp_avg_c=body.temp_avg_c,
        rainfall_mm=body.rainfall_mm,
        humidity_pct=body.humidity_pct,
        condition=body.condition,
        monsoon_status=body.monsoon_status,
        recorded_by=user.id,
    )
    row.notes = body.notes
    db.flush()
    record_audit(
        db,
        action="WEATHER_RECORDED",
        organization_id=user.organization_id,
        user_id=user.id,
        entity_type="weather_observation",
        entity_id=row.id,
        metadata={"obs_date": body.obs_date.isoformat(), "record_kind": body.record_kind, "rainfall_mm": body.rainfall_mm},
        request=request,
    )
    db.commit()
    db.refresh(row)
    _ = row.centre
    _ = row.recorder
    return _weather_out(row)


@router.post("/weather/sync")
def sync_weather_from_api(
    body: WeatherSyncRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    manager: Annotated[User, Depends(require_manager_or_admin)],
):
    org_settings = get_org_settings(db, manager.organization_id)
    today = local_today(org_settings.timezone)

    centre = get_authorized_centre(db, manager, body.centre_id) if body.centre_id is not None else None
    lat = body.latitude if body.latitude is not None else (centre.latitude if centre else None)
    lon = body.longitude if body.longitude is not None else (centre.longitude if centre else None)
    if lat is None or lon is None:
        # Fallback to first centre with coordinates in org
        c_with_coords = db.scalar(
            select(CollectionCentre).where(
                CollectionCentre.organization_id == manager.organization_id,
                CollectionCentre.latitude.is_not(None),
                CollectionCentre.longitude.is_not(None),
            )
        )
        if c_with_coords:
            centre = centre or c_with_coords
            lat = float(c_with_coords.latitude)
            lon = float(c_with_coords.longitude)

    if lat is None or lon is None:
        raise validation_error("Provide latitude/longitude or configure coordinates on a collection centre first.")

    result = sync_open_meteo_weather(
        db,
        organization_id=manager.organization_id,
        centre=centre,
        latitude=float(lat),
        longitude=float(lon),
        today=today,
        days_forecast=body.days_forecast,
        monsoon_spike_mm=float(org_settings.monsoon_rainfall_spike_mm),
        user_id=manager.id,
    )
    if result["status"] == "OK":
        record_audit(
            db,
            action="WEATHER_API_SYNCED",
            organization_id=manager.organization_id,
            user_id=manager.id,
            entity_type="weather_observation",
            metadata={"observed": result["synced_observed"], "forecast": result["synced_forecast"]},
            request=request,
        )
        db.commit()
    return result


@router.post("/observations", response_model=EnvironmentalObservationOut, status_code=status.HTTP_201_CREATED)
def record_environmental_observation(
    body: EnvironmentalObservationCreate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
):
    centre_id = body.centre_id
    if user.role == Role.OPERATOR.value:
        if user.centre_id is None:
            raise validation_error("Assign a collection centre before logging operational observations.")
        if centre_id is not None and centre_id != user.centre_id:
            get_authorized_centre(db, user, centre_id)
        centre_id = user.centre_id
    elif centre_id is not None:
        get_authorized_centre(db, user, centre_id)

    if body.society_id is not None:
        soc = db.get(VillageSociety, body.society_id)
        if not soc or soc.organization_id != user.organization_id:
            raise not_found("Village society")

    obs = EnvironmentalObservation(
        organization_id=user.organization_id,
        society_id=body.society_id,
        centre_id=centre_id,
        obs_date=body.obs_date,
        source="OBSERVED_MANUAL",
        fodder_availability=body.fodder_availability,
        fodder_quality=body.fodder_quality,
        green_fodder_status=body.green_fodder_status,
        dry_fodder_status=body.dry_fodder_status,
        feed_price_index=body.feed_price_index,
        herd_health_status=body.herd_health_status,
        heat_stress_index=body.heat_stress_index,
        productive_animals_delta_pct=body.productive_animals_delta_pct,
        active_farmer_count=body.active_farmer_count,
        lactation_early_pct=body.lactation_early_pct,
        lactation_mid_pct=body.lactation_mid_pct,
        lactation_late_pct=body.lactation_late_pct,
        lactation_dry_pct=body.lactation_dry_pct,
        disease_notes=body.disease_notes,
        notes=body.notes,
        recorded_by=user.id,
    )
    db.add(obs)
    db.flush()
    record_audit(
        db,
        action="ENVIRONMENTAL_OBS_RECORDED",
        organization_id=user.organization_id,
        user_id=user.id,
        entity_type="environmental_observation",
        entity_id=obs.id,
        metadata={"obs_date": body.obs_date.isoformat(), "fodder": body.fodder_availability, "herd": body.herd_health_status},
        request=request,
    )
    db.commit()
    db.refresh(obs)
    _ = obs.centre
    _ = obs.society
    _ = obs.recorder
    return _env_out(obs)


@router.get("/reference-context")
def get_reference_context(_: Annotated[User, Depends(get_current_user)]):
    """Returns clearly labelled competition problem context (not live union records)."""
    return VENUE_REFERENCE_CONTEXT
