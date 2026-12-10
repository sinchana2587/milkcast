"""Organization settings endpoints (read by any authenticated org member; updated by ADMIN)."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.errors import validation_error
from app.database.session import get_db
from app.models import Organization, OrganizationSettings, User
from app.schemas.domain import SettingsUpdate
from app.security.deps import get_current_user, get_org_settings, require_admin
from app.services.audit import record_audit
from app.utils.common import is_valid_timezone, local_today

router = APIRouter(prefix="/settings", tags=["Settings"])


def _settings_out(org: Organization, s: OrganizationSettings) -> dict:
    return {
        "organization": {
            "id": org.id,
            "name": org.name,
            "code": org.code,
            "contact_email": org.contact_email,
            "contact_phone": org.contact_phone,
            "address": org.address,
            "is_demo": org.is_demo,
        },
        "timezone": s.timezone,
        "date_format": s.date_format,
        "volume_unit": s.volume_unit,
        "warning_threshold_pct": float(s.warning_threshold_pct),
        "high_risk_threshold_pct": float(s.high_risk_threshold_pct),
        "over_capacity_threshold_pct": float(s.over_capacity_threshold_pct),
        "capacity_basis": s.capacity_basis,
        "capacity_snapshot_max_age_hours": int(s.capacity_snapshot_max_age_hours),
        "default_forecast_method": s.default_forecast_method,
        "comparable_weeks": int(s.comparable_weeks),
        "rolling_window_days": int(s.rolling_window_days),
        "min_observations": int(s.min_observations),
        "uncertainty_cv_pct": float(s.uncertainty_cv_pct),
        "anomaly_increase_pct": float(s.anomaly_increase_pct),
        "anomaly_decrease_pct": float(s.anomaly_decrease_pct),
        "trend_window_days": int(s.trend_window_days),
        "trend_change_pct": float(s.trend_change_pct),
        "morning_cutoff_hour": int(s.morning_cutoff_hour),
        "evening_cutoff_hour": int(s.evening_cutoff_hour),
        "operator_backdate_days": int(s.operator_backdate_days),
        "missing_lookback_days": int(s.missing_lookback_days),
        "standard_tanker_capacity_l": float(s.standard_tanker_capacity_l),
        "default_daily_commitment_l": float(s.default_daily_commitment_l),
        "excess_powder_stock_tonnes": float(s.excess_powder_stock_tonnes),
        "monsoon_rainfall_spike_mm": float(s.monsoon_rainfall_spike_mm),
        "surplus_alert_threshold_l": float(s.surplus_alert_threshold_l),
        "today": local_today(s.timezone).isoformat(),
    }


@router.get("")
def get_settings_endpoint(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
):
    org = db.get(Organization, user.organization_id)
    s = get_org_settings(db, user.organization_id)
    return _settings_out(org, s)


@router.put("")
def update_settings_endpoint(
    body: SettingsUpdate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_admin)],
):
    if not is_valid_timezone(body.timezone):
        raise validation_error("Invalid IANA timezone", [{"field": "timezone", "message": "unknown timezone"}])
    if not (body.warning_threshold_pct < body.high_risk_threshold_pct <= body.over_capacity_threshold_pct):
        raise validation_error(
            "Thresholds must satisfy: warning < high_risk <= over_capacity",
            [{"field": "warning_threshold_pct", "message": "invalid threshold ordering"}],
        )

    org = db.get(Organization, admin.organization_id)
    s = get_org_settings(db, admin.organization_id)

    org.name = body.organization_name
    org.contact_email = body.contact_email
    org.contact_phone = body.contact_phone
    org.address = body.address

    s.timezone = body.timezone
    s.date_format = body.date_format
    s.volume_unit = body.volume_unit
    s.warning_threshold_pct = body.warning_threshold_pct
    s.high_risk_threshold_pct = body.high_risk_threshold_pct
    s.over_capacity_threshold_pct = body.over_capacity_threshold_pct
    s.capacity_basis = body.capacity_basis
    s.capacity_snapshot_max_age_hours = body.capacity_snapshot_max_age_hours
    s.default_forecast_method = body.default_forecast_method
    s.comparable_weeks = body.comparable_weeks
    s.rolling_window_days = body.rolling_window_days
    s.min_observations = body.min_observations
    s.uncertainty_cv_pct = body.uncertainty_cv_pct
    s.anomaly_increase_pct = body.anomaly_increase_pct
    s.anomaly_decrease_pct = body.anomaly_decrease_pct
    s.trend_window_days = body.trend_window_days
    s.trend_change_pct = body.trend_change_pct
    s.morning_cutoff_hour = body.morning_cutoff_hour
    s.evening_cutoff_hour = body.evening_cutoff_hour
    s.operator_backdate_days = body.operator_backdate_days
    s.missing_lookback_days = body.missing_lookback_days
    s.standard_tanker_capacity_l = body.standard_tanker_capacity_l
    s.default_daily_commitment_l = body.default_daily_commitment_l
    s.excess_powder_stock_tonnes = body.excess_powder_stock_tonnes
    s.monsoon_rainfall_spike_mm = body.monsoon_rainfall_spike_mm
    s.surplus_alert_threshold_l = body.surplus_alert_threshold_l

    record_audit(
        db,
        action="SETTINGS_UPDATED",
        organization_id=admin.organization_id,
        user_id=admin.id,
        entity_type="organization_settings",
        entity_id=admin.organization_id,
        metadata={
            "warning_threshold_pct": body.warning_threshold_pct,
            "high_risk_threshold_pct": body.high_risk_threshold_pct,
            "over_capacity_threshold_pct": body.over_capacity_threshold_pct,
            "capacity_basis": body.capacity_basis,
            "default_forecast_method": body.default_forecast_method,
        },
        request=request,
    )
    db.commit()
    db.refresh(org)
    db.refresh(s)
    return _settings_out(org, s)
