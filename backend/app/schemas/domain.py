"""Pydantic request and response schemas for MILKCAST domain operations."""
from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import EmailStr, Field, field_validator, model_validator

from app.schemas.auth import _check_password
from app.schemas.common import InputModel, OutputModel

ShiftLiteral = Literal["MORNING", "EVENING"]
ManageableRoleLiteral = Literal["OPERATOR", "PROCUREMENT_MANAGER"]
MethodLiteral = Literal[
    "COMPARABLE_DAY_AVG",
    "ROLLING_AVG",
    "WEEKDAY_ADJUSTED_ROLLING",
    "SEASONAL_MULTI_FACTOR",
]


# --- Processing Plants ----------------------------------------------------------------


class ProcessingPlantBase(InputModel):
    plant_code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9][A-Za-z0-9_\-]*$")
    name: str = Field(min_length=2, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    district: str | None = Field(default=None, max_length=120)
    daily_processing_capacity_l: float = Field(gt=0, le=50_000_000)
    raw_milk_storage_capacity_l: float = Field(default=0, ge=0, le=50_000_000)
    powder_conversion_ratio_pct: float | None = Field(default=None, gt=0, le=50)
    butter_conversion_ratio_pct: float | None = Field(default=None, gt=0, le=50)
    is_active: bool = True

    @field_validator("plant_code")
    @classmethod
    def _upper_code(cls, v: str) -> str:
        return v.upper()


class ProcessingPlantCreate(ProcessingPlantBase):
    pass


class ProcessingPlantUpdate(ProcessingPlantBase):
    pass


class ProcessingPlantOut(OutputModel):
    id: int
    plant_code: str
    name: str
    location: str | None
    district: str | None
    daily_processing_capacity_l: float
    raw_milk_storage_capacity_l: float
    powder_conversion_ratio_pct: float | None
    butter_conversion_ratio_pct: float | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


# --- Village Societies ----------------------------------------------------------------


class VillageSocietyBase(InputModel):
    society_code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9][A-Za-z0-9_\-]*$")
    name: str = Field(min_length=2, max_length=200)
    village: str | None = Field(default=None, max_length=160)
    taluk: str | None = Field(default=None, max_length=120)
    district: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=120)
    active_farmer_count: int | None = Field(default=None, ge=0, le=500_000)
    daily_collection_limit_l: float | None = Field(default=None, gt=0, le=10_000_000)
    route_name: str | None = Field(default=None, max_length=120)
    processing_plant_id: int | None = None
    is_active: bool = True

    @field_validator("society_code")
    @classmethod
    def _upper_code(cls, v: str) -> str:
        return v.upper()


class VillageSocietyCreate(VillageSocietyBase):
    pass


class VillageSocietyUpdate(VillageSocietyBase):
    pass


class VillageSocietyOut(OutputModel):
    id: int
    society_code: str
    name: str
    village: str | None
    taluk: str | None
    district: str | None
    state: str | None
    active_farmer_count: int | None
    daily_collection_limit_l: float | None
    route_name: str | None
    processing_plant_id: int | None
    processing_plant_name: str | None = None
    centre_count: int = 0
    is_active: bool
    created_at: datetime
    updated_at: datetime


# --- Centres --------------------------------------------------------------------------


class CentreBase(InputModel):
    centre_code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9][A-Za-z0-9_\-]*$")
    name: str = Field(min_length=2, max_length=200)
    society_id: int | None = None
    processing_plant_id: int | None = None
    location: str | None = Field(default=None, max_length=200)
    district: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=120)
    route_name: str | None = Field(default=None, max_length=120)
    installed_capacity_l: float = Field(gt=0, le=10_000_000)
    daily_collection_limit_l: float | None = Field(default=None, gt=0, le=10_000_000)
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
    society_id: int | None = None
    society_name: str | None = None
    processing_plant_id: int | None = None
    processing_plant_name: str | None = None
    location: str | None
    district: str | None
    state: str | None
    route_name: str | None = None
    installed_capacity_l: float
    daily_collection_limit_l: float | None = None
    latitude: float | None
    longitude: float | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    operators: list[OperatorRef] = []


# --- Users ----------------------------------------------------------------------------


class UserCreate(InputModel):
    name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=40)
    temporary_password: str
    role: ManageableRoleLiteral = "OPERATOR"
    centre_id: int | None = None

    _v = field_validator("temporary_password")(_check_password)

    @model_validator(mode="after")
    def _validate_role_centre(self):
        if self.role != "OPERATOR" and self.centre_id is not None:
            raise ValueError("Procurement managers cannot be restricted to a single collection centre")
        return self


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


# --- Collections ----------------------------------------------------------------------


class CollectionCreate(InputModel):
    centre_id: int | None = Field(default=None, description="Required for admins/managers; restricted for operators")
    collection_date: date
    shift: ShiftLiteral
    quantity_l: float = Field(ge=0, le=1_000_000)
    farmer_count: int | None = Field(default=None, ge=0, le=100_000)
    contributing_farmer_count: int | None = Field(default=None, ge=0, le=100_000)
    fat_pct: float | None = Field(default=None, ge=0, le=15)
    snf_pct: float | None = Field(default=None, ge=0, le=15)
    notes: str | None = Field(default=None, max_length=500)


class CollectionCorrect(InputModel):
    quantity_l: float = Field(ge=0, le=1_000_000)
    farmer_count: int | None = Field(default=None, ge=0, le=100_000)
    contributing_farmer_count: int | None = Field(default=None, ge=0, le=100_000)
    fat_pct: float | None = Field(default=None, ge=0, le=15)
    snf_pct: float | None = Field(default=None, ge=0, le=15)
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
    contributing_farmer_count: int | None = None
    fat_pct: float | None = None
    snf_pct: float | None = None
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


class CollectionImportRequest(InputModel):
    csv_text: str = Field(min_length=5, max_length=2_000_000)
    skip_duplicates: bool = True


# --- Capacity -------------------------------------------------------------------------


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


# --- Seasonal & Environmental Intelligence --------------------------------------------


class WeatherObservationCreate(InputModel):
    centre_id: int | None = None
    obs_date: date
    record_kind: Literal["OBSERVED", "FORECAST"] = "OBSERVED"
    temp_min_c: float | None = Field(default=None, ge=-20, le=60)
    temp_max_c: float | None = Field(default=None, ge=-20, le=60)
    temp_avg_c: float | None = Field(default=None, ge=-20, le=60)
    rainfall_mm: float | None = Field(default=None, ge=0, le=1500)
    humidity_pct: float | None = Field(default=None, ge=0, le=100)
    condition: str | None = Field(default=None, max_length=80)
    monsoon_status: Literal["DRY", "PRE_MONSOON", "ONSET", "ACTIVE_MONSOON", "POST_MONSOON"] | None = None
    notes: str | None = Field(default=None, max_length=500)


class WeatherSyncRequest(InputModel):
    centre_id: int | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    days_forecast: int = Field(default=7, ge=1, le=14)


class WeatherObservationOut(OutputModel):
    id: int
    centre_id: int | None
    centre_name: str | None = None
    obs_date: date
    record_kind: str
    source: str
    temp_min_c: float | None
    temp_max_c: float | None
    temp_avg_c: float | None
    rainfall_mm: float | None
    humidity_pct: float | None
    condition: str | None
    monsoon_status: str | None
    notes: str | None
    recorded_by_name: str | None = None
    created_at: datetime


class EnvironmentalObservationCreate(InputModel):
    society_id: int | None = None
    centre_id: int | None = None
    obs_date: date
    fodder_availability: Literal["ADEQUATE", "MODERATE", "SHORTAGE", "CRITICAL"] | None = None
    fodder_quality: Literal["GOOD", "AVERAGE", "POOR"] | None = None
    green_fodder_status: str | None = Field(default=None, max_length=120)
    dry_fodder_status: str | None = Field(default=None, max_length=120)
    feed_price_index: float | None = Field(default=None, ge=0, le=10000)
    herd_health_status: Literal["NORMAL", "HEAT_STRESS", "MODERATE_ISSUE", "DISEASE_OUTBREAK"] | None = None
    heat_stress_index: float | None = Field(default=None, ge=0, le=150)
    productive_animals_delta_pct: float | None = Field(default=None, ge=-100, le=200)
    active_farmer_count: int | None = Field(default=None, ge=0, le=500_000)
    lactation_early_pct: float | None = Field(default=None, ge=0, le=100)
    lactation_mid_pct: float | None = Field(default=None, ge=0, le=100)
    lactation_late_pct: float | None = Field(default=None, ge=0, le=100)
    lactation_dry_pct: float | None = Field(default=None, ge=0, le=100)
    disease_notes: str | None = Field(default=None, max_length=500)
    notes: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _check_lactation_sum(self):
        vals = [
            v
            for v in (
                self.lactation_early_pct,
                self.lactation_mid_pct,
                self.lactation_late_pct,
                self.lactation_dry_pct,
            )
            if v is not None
        ]
        if vals and sum(vals) > 100.5:
            raise ValueError("Combined lactation stage percentages cannot exceed 100%")
        return self


class EnvironmentalObservationOut(OutputModel):
    id: int
    society_id: int | None
    society_name: str | None = None
    centre_id: int | None
    centre_name: str | None = None
    obs_date: date
    source: str
    fodder_availability: str | None
    fodder_quality: str | None
    green_fodder_status: str | None
    dry_fodder_status: str | None
    feed_price_index: float | None
    herd_health_status: str | None
    heat_stress_index: float | None
    productive_animals_delta_pct: float | None
    active_farmer_count: int | None
    lactation_early_pct: float | None
    lactation_mid_pct: float | None
    lactation_late_pct: float | None
    lactation_dry_pct: float | None
    disease_notes: str | None
    notes: str | None
    recorded_by_name: str | None = None
    created_at: datetime


# --- Tankers, Processing, Inventory & Commitments -------------------------------------


class TankerCreate(InputModel):
    tanker_code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9][A-Za-z0-9_\-]*$")
    registration_no: str | None = Field(default=None, max_length=40)
    capacity_l: float = Field(gt=0, le=100_000)
    status: Literal["AVAILABLE", "ASSIGNED", "MAINTENANCE"] = "AVAILABLE"
    home_location: str | None = Field(default=None, max_length=160)
    cost_per_trip: float | None = Field(default=None, ge=0, le=1_000_000)
    is_active: bool = True

    @field_validator("tanker_code")
    @classmethod
    def _upper_code(cls, v: str) -> str:
        return v.upper()


class TankerOut(OutputModel):
    id: int
    tanker_code: str
    registration_no: str | None
    capacity_l: float
    status: str
    home_location: str | None
    cost_per_trip: float | None
    is_active: bool
    created_at: datetime


class TankerAssignmentCreate(InputModel):
    tanker_id: int | None = None
    centre_id: int
    processing_plant_id: int | None = None
    assignment_date: date
    planned_litres: float = Field(gt=0, le=1_000_000)
    is_hired_estimate: bool = False
    estimated_cost: float | None = Field(default=None, ge=0, le=1_000_000)
    notes: str | None = Field(default=None, max_length=500)


class TankerAssignmentStatusUpdate(InputModel):
    status: Literal["PLANNED", "DISPATCHED", "COMPLETED", "CANCELLED"]


class TankerAssignmentOut(OutputModel):
    id: int
    tanker_id: int | None
    tanker_code: str | None = None
    centre_id: int
    centre_name: str | None = None
    processing_plant_id: int | None
    processing_plant_name: str | None = None
    assignment_date: date
    planned_litres: float
    status: str
    is_hired_estimate: bool
    estimated_cost: float | None
    notes: str | None
    created_at: datetime


class InventoryCreate(InputModel):
    processing_plant_id: int | None = None
    record_date: date
    raw_milk_received_l: float = Field(default=0, ge=0, le=100_000_000)
    raw_milk_processed_l: float = Field(default=0, ge=0, le=100_000_000)
    raw_milk_pending_l: float = Field(default=0, ge=0, le=100_000_000)
    milk_powder_tonnes: float = Field(default=0, ge=0, le=500_000)
    butter_tonnes: float = Field(default=0, ge=0, le=500_000)
    powder_sales_tonnes: float | None = Field(default=None, ge=0, le=500_000)
    butter_sales_tonnes: float | None = Field(default=None, ge=0, le=500_000)
    notes: str | None = Field(default=None, max_length=500)


class InventoryOut(OutputModel):
    id: int
    processing_plant_id: int | None
    processing_plant_name: str | None = None
    record_date: date
    raw_milk_received_l: float
    raw_milk_processed_l: float
    raw_milk_pending_l: float
    milk_powder_tonnes: float
    butter_tonnes: float
    powder_sales_tonnes: float | None
    butter_sales_tonnes: float | None
    source: str
    notes: str | None
    recorded_by_name: str | None = None
    created_at: datetime


class SupplyCommitmentCreate(InputModel):
    target_date: date
    commitment_type: Literal["LIQUID_SALES", "CONTRACT_SUPPLY", "PLANT_DEMAND"] = "LIQUID_SALES"
    committed_litres: float = Field(ge=0, le=50_000_000)
    notes: str | None = Field(default=None, max_length=500)


class SupplyCommitmentOut(OutputModel):
    id: int
    target_date: date
    commitment_type: str
    committed_litres: float
    notes: str | None
    created_at: datetime


# --- Alerts ---------------------------------------------------------------------------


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


# --- Forecasts ------------------------------------------------------------------------


class ForecastGenerateRequest(InputModel):
    centre_ids: list[int] | None = None
    start_date: date | None = None
    horizon_days: int = Field(default=7, ge=1, le=30)
    method: MethodLiteral | None = None


class ForecastEvaluateRequest(InputModel):
    start_date: date
    end_date: date
    centre_ids: list[int] | None = None
    methods: list[
        Literal[
            "COMPARABLE_DAY_AVG",
            "ROLLING_AVG",
            "WEEKDAY_ADJUSTED_ROLLING",
            "SEASONAL_MULTI_FACTOR",
            "RANDOM_FOREST",
        ]
    ] = Field(default_factory=lambda: ["COMPARABLE_DAY_AVG", "ROLLING_AVG", "WEEKDAY_ADJUSTED_ROLLING", "SEASONAL_MULTI_FACTOR"])


class MonsoonScenarioRequest(InputModel):
    """Non-destructive what-if seasonal simulation using configurable rainfall & fodder shocks."""
    horizon_days: int = Field(default=14, ge=7, le=30)
    simulated_7d_rainfall_mm: float = Field(default=95.0, ge=0, le=1000)
    simulated_fodder_status: Literal["ADEQUATE", "MODERATE", "SHORTAGE", "CRITICAL"] = "ADEQUATE"
    simulated_herd_health: Literal["NORMAL", "HEAT_STRESS", "MODERATE_ISSUE", "DISEASE_OUTBREAK"] = "NORMAL"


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
    explanation: str | None = None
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


# --- Settings -------------------------------------------------------------------------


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
    standard_tanker_capacity_l: float = Field(default=10000, gt=0, le=100_000)
    default_daily_commitment_l: float = Field(default=0, ge=0, le=50_000_000)
    excess_powder_stock_tonnes: float = Field(default=500, ge=0, le=500_000)
    monsoon_rainfall_spike_mm: float = Field(default=45, ge=0, le=1000)
    surplus_alert_threshold_l: float = Field(default=500, ge=0, le=5_000_000)
