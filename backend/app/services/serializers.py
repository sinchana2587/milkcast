"""Shared ORM-to-schema serialization helpers.

Keeping response mapping in one module avoids cross-router imports of private
helpers and guarantees identical payloads across endpoints (e.g. ``/centres/{id}/forecast``
vs ``/forecasts``).
"""
from __future__ import annotations

from app.forecasting.engine import METHOD_LABELS
from app.models import (
    Alert,
    CollectionCentre,
    CollectionCorrection,
    Forecast,
    MilkCollection,
    User,
)
from app.schemas.domain import (
    AlertOut,
    CentreOut,
    CollectionOut,
    CorrectionOut,
    ForecastOut,
    OperatorRef,
    UserOut,
)


def serialize_centre(centre: CollectionCentre) -> CentreOut:
    """Maps a CollectionCentre ORM instance and its operators to CentreOut."""
    return CentreOut(
        id=centre.id,
        centre_code=centre.centre_code,
        name=centre.name,
        society_id=centre.society_id,
        society_name=centre.society.name if centre.society else None,
        processing_plant_id=centre.processing_plant_id,
        processing_plant_name=centre.processing_plant.name if centre.processing_plant else None,
        location=centre.location,
        district=centre.district,
        state=centre.state,
        route_name=centre.route_name,
        installed_capacity_l=float(centre.installed_capacity_l),
        daily_collection_limit_l=centre.daily_collection_limit_l,
        latitude=centre.latitude,
        longitude=centre.longitude,
        is_active=centre.is_active,
        created_at=centre.created_at,
        updated_at=centre.updated_at,
        operators=[OperatorRef.model_validate(op) for op in centre.operators],
    )


def serialize_user(user: User) -> UserOut:
    """Maps a User ORM instance (without exposing secrets) to UserOut."""
    return UserOut(
        id=user.id,
        name=user.name,
        email=user.email,
        phone=user.phone,
        role=user.role,
        centre_id=user.centre_id,
        centre_name=user.centre.name if user.centre else None,
        centre_code=user.centre.centre_code if user.centre else None,
        is_active=user.is_active,
        must_change_password=user.must_change_password,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


def serialize_collection(collection: MilkCollection, centre: CollectionCentre | None = None) -> CollectionOut:
    """Maps a MilkCollection ORM row to CollectionOut."""
    target_centre = centre or collection.centre
    return CollectionOut(
        id=collection.id,
        centre_id=collection.centre_id,
        centre_name=target_centre.name,
        centre_code=target_centre.centre_code,
        collection_date=collection.collection_date,
        shift=collection.shift,
        quantity_l=float(collection.quantity_l),
        farmer_count=collection.farmer_count,
        contributing_farmer_count=collection.contributing_farmer_count,
        fat_pct=collection.fat_pct,
        snf_pct=collection.snf_pct,
        notes=collection.notes,
        recorded_by=collection.recorded_by,
        recorded_by_name=collection.recorder.name if collection.recorder else None,
        correction_count=collection.correction_count,
        created_at=collection.created_at,
        updated_at=collection.updated_at,
    )


def serialize_correction(correction: CollectionCorrection) -> CorrectionOut:
    """Maps an immutable CollectionCorrection record to CorrectionOut."""
    return CorrectionOut(
        id=correction.id,
        previous_quantity_l=float(correction.previous_quantity_l),
        new_quantity_l=float(correction.new_quantity_l),
        previous_farmer_count=correction.previous_farmer_count,
        new_farmer_count=correction.new_farmer_count,
        previous_notes=correction.previous_notes,
        new_notes=correction.new_notes,
        reason=correction.reason,
        corrected_by=correction.corrected_by,
        corrected_by_name=correction.corrector.name if correction.corrector else None,
        corrected_at=correction.corrected_at,
    )


def serialize_forecast(
    forecast: Forecast,
    actual_litres: float | None = None,
    centre: CollectionCentre | None = None,
) -> ForecastOut:
    """Maps a persisted Forecast record and optional matched actual intake to ForecastOut."""
    target_centre = centre or forecast.centre
    return ForecastOut(
        id=forecast.id,
        run_id=forecast.run_id,
        centre_id=forecast.centre_id,
        centre_name=target_centre.name,
        centre_code=target_centre.centre_code,
        target_date=forecast.target_date,
        shift=forecast.shift,
        predicted_litres=float(forecast.predicted_litres),
        lower_bound=forecast.lower_bound,
        upper_bound=forecast.upper_bound,
        interval_level=forecast.interval_level,
        model_name=forecast.model_name,
        model_version=forecast.model_version,
        method_label=METHOD_LABELS.get(forecast.model_name, forecast.model_name),
        is_fallback=forecast.is_fallback,
        data_sufficiency=forecast.data_sufficiency,
        observations_used=forecast.observations_used,
        historical_average=forecast.historical_average,
        std_dev=forecast.std_dev,
        coefficient_of_variation=forecast.coefficient_of_variation,
        history_cutoff_date=forecast.history_cutoff_date,
        explanation=forecast.explanation,
        details=forecast.details,
        generated_at=forecast.generated_at,
        actual_litres=actual_litres,
    )


def serialize_alert(alert: Alert) -> AlertOut:
    """Maps an Alert ORM instance to AlertOut."""
    return AlertOut(
        id=alert.id,
        centre_id=alert.centre_id,
        centre_name=alert.centre.name,
        centre_code=alert.centre.centre_code,
        forecast_id=alert.forecast_id,
        capacity_snapshot_id=alert.capacity_snapshot_id,
        collection_id=alert.collection_id,
        type=alert.type,
        severity=alert.severity,
        title=alert.title,
        message=alert.message,
        recommendation=alert.recommendation,
        target_date=alert.target_date,
        shift=alert.shift,
        expected_milk_l=alert.expected_milk_l,
        available_capacity_l=alert.available_capacity_l,
        excess_l=alert.excess_l,
        utilization_pct=alert.utilization_pct,
        details=alert.details,
        status=alert.status,
        occurrence_count=alert.occurrence_count,
        created_at=alert.created_at,
        updated_at=alert.updated_at,
        acknowledged_at=alert.acknowledged_at,
        acknowledged_by_name=alert.acknowledger.name if alert.acknowledger else None,
        resolved_at=alert.resolved_at,
        resolved_by_name=alert.resolver.name if alert.resolver else None,
        resolution_note=alert.resolution_note,
    )
