from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import EmailStr, Field, field_validator

from app.schemas.auth import _check_password
from app.schemas.common import InputModel, OutputModel

ShiftLiteral = Literal["MORNING", "EVENING"]


# --- Centres -------------------------------------------------------------------------


class CentreBase(InputModel):
    centre_code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9][A-Za-z0-9_\-]*$")
    name: str = Field(min_length=2, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    district: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=120)
    installed_capacity_l: float = Field(gt=0, le=10_000_000)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @field_validator("centre_code")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.upper()


class CentreCreate(CentreBase):
    is_active: bool = True


class CentreUpdate(CentreBase):
    pass


class CentreStatusUpdate(InputModel):
    is_active: bool


class OperatorRef(OutputModel):
    id: int
    name: str
    email: str
    is_active: bool


class CentreOut(OutputModel):
    id: int
    centre_code: str
    name: str
    location: str | None
    district: str | None
    state: str | None
    installed_capacity_l: float
    latitude: float | None
    longitude: float | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    operators: list[OperatorRef] = []


# --- Users ------------------------------------------------------------------------------


class UserCreate(InputModel):
    name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=40)
    temporary_password: str
    centre_id: int | None = None

    _v = field_validator("temporary_password")(_check_password)


class UserUpdate(InputModel):
    name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=40)


class UserStatusUpdate(InputModel):
    is_active: bool


class AssignCentreRequest(InputModel):
    centre_id: int | None


class UserOut(OutputModel):
    id: int
    name: str
    email: str
    phone: str | None
    role: str
    centre_id: int | None
    centre_name: str | None = None
    centre_code: str | None = None
    is_active: bool
    must_change_password: bool
    last_login_at: datetime | None
    created_at: datetime


class ResetLinkOut(OutputModel):
    reset_url: str | None
    expires_at: datetime
    email_sent: bool
    message: str


# --- Collections ------------------------------------------------------------------------


class CollectionCreate(InputModel):
    centre_id: int | None = Field(default=None, description="Required for administrators; ignored-forbidden mismatch for operators")
    collection_date: date
    shift: ShiftLiteral
    quantity_l: float = Field(ge=0, le=1_000_000)
    farmer_count: int | None = Field(default=None, ge=0, le=100_000)
    notes: str | None = Field(default=None, max_length=500)


class CollectionCorrect(InputModel):
    quantity_l: float = Field(ge=0, le=1_000_000)
    farmer_count: int | None = Field(default=None, ge=0, le=100_000)
    notes: str | None = Field(default=None, max_length=500)
    reason: str = Field(min_length=5, max_length=500)


class CollectionOut(OutputModel):
    id: int
    centre_id: int
    centre_name: str
    centre_code: str
    collection_date: date
    shift: str
    quantity_l: float
    farmer_count: int | None
    notes: str | None
    recorded_by: int | None
    recorded_by_name: str | None
    correction_count: int
    created_at: datetime
    updated_at: datetime


class CorrectionOut(OutputModel):
    id: int
    previous_quantity_l: float
    new_quantity_l: float
    previous_farmer_count: int | None
    new_farmer_count: int | None
    previous_notes: str | None
    new_notes: str | None
    reason: str
    corrected_by: int | None
    corrected_by_name: str | None
    corrected_at: datetime


class CollectionDetail(CollectionOut):
    corrections: list[CorrectionOut] = []


class DailyTotal(OutputModel):
    date: date
    morning_l: float | None
    evening_l: float | None
    total_l: float
    record_count: int


class CollectionSummary(OutputModel):
    start_date: date
    end_date: date
    centre_id: int | None
    total_l: float
    morning_l: float
    evening_l: float
    record_count: int
    days_with_data: int
    average_daily_l: float | None
    max_daily_l: float | None
    max_daily_date: date | None
    daily: list[DailyTotal]


# --- Capacity -----------------------------------------------------------------------


class SnapshotCreate(InputModel):
    centre_id: int | None = None
    occupied_capacity_l: float = Field(ge=0, le=10_000_000)
    unavailable_capacity_l: float = Field(default=0, ge=0, le=10_000_000)
    installed_capacity_l: float | None = Field(default=None, gt=0, le=10_000_000)
    snapshot_time: datetime | None = None
    notes: str | None = Field(default=None, max_length=500)


class SnapshotOut(OutputModel):
    id: int
    centre_id: int
    snapshot_time: datetime
    installed_capacity_l: float
    occupied_capacity_l: float
    unavailable_capacity_l: float
    available_capacity_l: float
    notes: str | None
    recorded_by: int | None
    recorded_by_name: str | None = None
    created_at: datetime


# --- Alerts -----------------------------------------------------------------------------


class AlertUpdate(InputModel):
    status: Literal["ACKNOWLEDGED", "RESOLVED"]
    note: str | None = Field(default=None, max_length=1000)


class AlertEvaluateRequest(InputModel):
    target_date: date | None = None
    centre_ids: list[int] | None = None


class AlertOut(OutputModel):
    id: int
    centre_id: int
    centre_name: str
    centre_code: str
    forecast_id: int | None
    capacity_snapshot_id: int | None
    collection_id: int | None
    type: str
    severity: str
    title: str
    message: str
    recommendation: str | None
    target_date: date | None
    shift: str | None
    expected_milk_l: float | None
    available_capacity_l: float | None
    excess_l: float | None
    utilization_pct: float | None
    details: dict
    status: str
    occurrence_count: int
    created_at: datetime
    updated_at: datetime
    acknowledged_at: datetime | None
    acknowledged_by_name: str | None
    resolved_at: datetime | None
    resolved_by_name: str | None
    resolution_note: str | None


# --- Forecasts ---------------------------------------------------------------------------

MethodLiteral = Literal["COMPARABLE_DAY_AVG", "ROLLING_AVG", "WEEKDAY_ADJUSTED_ROLLING"]


class ForecastGenerateRequest(InputModel):
    centre_ids: list[int] | None = None  # None => all active authorised centres
    start_date: date | None = None  # default: tomorrow (organization time zone)
    horizon_days: int = Field(default=7, ge=1, le=14)
    method: MethodLiteral | None = None  # default: organization setting


class ForecastEvaluateRequest(InputModel):
    start_date: date
    end_date: date
    centre_ids: list[int] | None = None
    methods: list[Literal["COMPARABLE_DAY_AVG", "ROLLING_AVG", "WEEKDAY_ADJUSTED_ROLLING", "RANDOM_FOREST"]] = Field(
        default_factory=lambda: ["COMPARABLE_DAY_AVG", "ROLLING_AVG", "WEEKDAY_ADJUSTED_ROLLING"]
    )


class ForecastOut(OutputModel):
    id: int
    run_id: int | None
    centre_id: int
    centre_name: str
    centre_code: str
    target_date: date
    shift: str
    predicted_litres: float
    lower_bound: float | None
    upper_bound: float | None
    interval_level: float | None
    model_name: str
    model_version: str
    method_label: str
    is_fallback: bool
    data_sufficiency: str
    observations_used: int
    historical_average: float | None
    std_dev: float | None
    coefficient_of_variation: float | None
    history_cutoff_date: date
    details: dict
    generated_at: datetime
    actual_litres: float | None = None


class SkippedForecast(OutputModel):
    centre_id: int
    centre_name: str
    target_date: date
    shift: str
    reason: str


class ForecastGenerateResponse(OutputModel):
    run_id: int
    generated_at: datetime
    method: str
    start_date: date
    horizon_days: int
    forecasts: list[ForecastOut]
    skipped: list[SkippedForecast]
    alerts_created: int
    alerts_updated: int


class EvaluationOut(OutputModel):
    id: int
    centre_id: int | None
    model_name: str
    model_version: str
    evaluation_start: date
    evaluation_end: date
    observation_count: int
    skipped_count: int
    mae: float | None
    wape: float | None
    bias_pct: float | None
    mean_error: float | None
    details: dict
    created_at: datetime


# --- Settings ---------------------------------------------------------------------------


class SettingsUpdate(InputModel):
    organization_name: str = Field(min_length=2, max_length=200)
    contact_email: EmailStr | None = None
    contact_phone: str | None = Field(default=None, max_length=40)
    address: str | None = Field(default=None, max_length=500)
    timezone: str = Field(min_length=3, max_length=64)
    date_format: Literal["DD-MM-YYYY", "YYYY-MM-DD", "MM/DD/YYYY", "DD MMM YYYY"]
    volume_unit: Literal["L"] = "L"
    warning_threshold_pct: float = Field(gt=0, le=500)
    high_risk_threshold_pct: float = Field(gt=0, le=500)
    over_capacity_threshold_pct: float = Field(gt=0, le=500)
    capacity_basis: Literal["DAILY", "PEAK_SHIFT"]
    capacity_snapshot_max_age_hours: int = Field(ge=1, le=168)
    default_forecast_method: MethodLiteral
    comparable_weeks: int = Field(ge=2, le=12)
    rolling_window_days: int = Field(ge=3, le=28)
    min_observations: int = Field(ge=2, le=12)
    uncertainty_cv_pct: float = Field(gt=0, le=200)
    anomaly_increase_pct: float = Field(gt=0, le=500)
    anomaly_decrease_pct: float = Field(gt=0, le=100)
    trend_window_days: int = Field(ge=3, le=28)
    trend_change_pct: float = Field(gt=0, le=200)
    morning_cutoff_hour: int = Field(ge=0, le=23)
    evening_cutoff_hour: int = Field(ge=0, le=23)
    operator_backdate_days: int = Field(ge=0, le=60)
    missing_lookback_days: int = Field(ge=1, le=14)
