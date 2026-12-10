"""Organization, settings, users and collection centres."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.base import Litres, Role, TimestampMixin, enum_values


class Organization(TimestampMixin, Base):
    __tablename__ = "organizations"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    contact_email: Mapped[str | None] = mapped_column(String(255))
    contact_phone: Mapped[str | None] = mapped_column(String(40))
    address: Mapped[str | None] = mapped_column(Text)
    # Marks organizations created by the development seed script. Demo records are never
    # mixed into non-demo organizations.
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")

    settings: Mapped["OrganizationSettings"] = relationship(back_populates="organization", uselist=False)


class OrganizationSettings(TimestampMixin, Base):
    """Configurable business thresholds. Defaults are illustrative, NOT industry standards."""

    __tablename__ = "organization_settings"
    __table_args__ = (
        CheckConstraint(
            "warning_threshold_pct > 0 AND warning_threshold_pct < high_risk_threshold_pct "
            "AND high_risk_threshold_pct <= over_capacity_threshold_pct",
            name="risk_threshold_order",
        ),
        CheckConstraint("capacity_basis IN ('DAILY', 'PEAK_SHIFT')", name="capacity_basis_valid"),
    )

    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, server_default="Asia/Kolkata")
    date_format: Mapped[str] = mapped_column(String(20), nullable=False, server_default="DD-MM-YYYY")
    volume_unit: Mapped[str] = mapped_column(String(10), nullable=False, server_default="L")

    # Capacity risk thresholds (percent of available capacity)
    warning_threshold_pct: Mapped[float] = mapped_column(Numeric(6, 2, asdecimal=False), nullable=False, server_default="80")
    high_risk_threshold_pct: Mapped[float] = mapped_column(Numeric(6, 2, asdecimal=False), nullable=False, server_default="90")
    over_capacity_threshold_pct: Mapped[float] = mapped_column(Numeric(6, 2, asdecimal=False), nullable=False, server_default="100")
    capacity_basis: Mapped[str] = mapped_column(String(20), nullable=False, server_default="DAILY")
    capacity_snapshot_max_age_hours: Mapped[int] = mapped_column(Integer, nullable=False, server_default="24")

    # Forecasting parameters
    default_forecast_method: Mapped[str] = mapped_column(String(40), nullable=False, server_default="COMPARABLE_DAY_AVG")
    comparable_weeks: Mapped[int] = mapped_column(Integer, nullable=False, server_default="4")
    rolling_window_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default="7")
    min_observations: Mapped[int] = mapped_column(Integer, nullable=False, server_default="3")
    uncertainty_cv_pct: Mapped[float] = mapped_column(Numeric(6, 2, asdecimal=False), nullable=False, server_default="25")

    # Anomaly detection thresholds
    anomaly_increase_pct: Mapped[float] = mapped_column(Numeric(6, 2, asdecimal=False), nullable=False, server_default="30")
    anomaly_decrease_pct: Mapped[float] = mapped_column(Numeric(6, 2, asdecimal=False), nullable=False, server_default="30")
    trend_window_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default="7")
    trend_change_pct: Mapped[float] = mapped_column(Numeric(6, 2, asdecimal=False), nullable=False, server_default="15")

    # Collection entry rules
    morning_cutoff_hour: Mapped[int] = mapped_column(Integer, nullable=False, server_default="11")
    evening_cutoff_hour: Mapped[int] = mapped_column(Integer, nullable=False, server_default="21")
    operator_backdate_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default="7")
    missing_lookback_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default="2")

    # Agritech seasonal, tanker, surplus & shortfall planning defaults (configurable per union)
    standard_tanker_capacity_l: Mapped[float] = mapped_column(Litres, nullable=False, server_default="10000")
    default_daily_commitment_l: Mapped[float] = mapped_column(Litres, nullable=False, server_default="0")
    excess_powder_stock_tonnes: Mapped[float] = mapped_column(
        Numeric(10, 2, asdecimal=False), nullable=False, server_default="500"
    )
    monsoon_rainfall_spike_mm: Mapped[float] = mapped_column(
        Numeric(8, 2, asdecimal=False), nullable=False, server_default="45"
    )
    surplus_alert_threshold_l: Mapped[float] = mapped_column(Litres, nullable=False, server_default="500")

    organization: Mapped[Organization] = relationship(back_populates="settings")


class ProcessingPlant(TimestampMixin, Base):
    """Dairy processing plant associated with centres, societies and product conversion."""

    __tablename__ = "processing_plants"
    __table_args__ = (
        UniqueConstraint("organization_id", "plant_code", name="uq_plant_org_code"),
        CheckConstraint("daily_processing_capacity_l > 0", name="plant_processing_positive"),
        CheckConstraint("raw_milk_storage_capacity_l >= 0", name="plant_storage_non_negative"),
        CheckConstraint(
            "powder_conversion_ratio_pct IS NULL OR (powder_conversion_ratio_pct > 0 AND powder_conversion_ratio_pct <= 50)",
            name="powder_ratio_range",
        ),
        CheckConstraint(
            "butter_conversion_ratio_pct IS NULL OR (butter_conversion_ratio_pct > 0 AND butter_conversion_ratio_pct <= 50)",
            name="butter_ratio_range",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    plant_code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    location: Mapped[str | None] = mapped_column(String(200))
    district: Mapped[str | None] = mapped_column(String(120))
    daily_processing_capacity_l: Mapped[float] = mapped_column(Litres, nullable=False)
    raw_milk_storage_capacity_l: Mapped[float] = mapped_column(Litres, nullable=False, server_default="0")
    powder_conversion_ratio_pct: Mapped[float | None] = mapped_column(Numeric(6, 3, asdecimal=False))
    butter_conversion_ratio_pct: Mapped[float | None] = mapped_column(Numeric(6, 3, asdecimal=False))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")


class VillageSociety(TimestampMixin, Base):
    """Village Dairy Cooperative Society grouping one or more collection centres."""

    __tablename__ = "village_societies"
    __table_args__ = (
        UniqueConstraint("organization_id", "society_code", name="uq_society_org_code"),
        CheckConstraint("active_farmer_count IS NULL OR active_farmer_count >= 0", name="society_farmers_non_neg"),
        CheckConstraint("daily_collection_limit_l IS NULL OR daily_collection_limit_l > 0", name="society_limit_positive"),
        Index("ix_societies_org_active", "organization_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    society_code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    village: Mapped[str | None] = mapped_column(String(160))
    taluk: Mapped[str | None] = mapped_column(String(120))
    district: Mapped[str | None] = mapped_column(String(120))
    state: Mapped[str | None] = mapped_column(String(120))
    active_farmer_count: Mapped[int | None] = mapped_column(Integer)
    daily_collection_limit_l: Mapped[float | None] = mapped_column(Litres)
    route_name: Mapped[str | None] = mapped_column(String(120))
    processing_plant_id: Mapped[int | None] = mapped_column(
        ForeignKey("processing_plants.id", ondelete="SET NULL"), index=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")

    processing_plant: Mapped[ProcessingPlant | None] = relationship()
    centres: Mapped[list["CollectionCentre"]] = relationship(back_populates="society")


class CollectionCentre(TimestampMixin, Base):
    __tablename__ = "collection_centres"
    __table_args__ = (
        UniqueConstraint("organization_id", "centre_code", name="uq_centre_org_code"),
        CheckConstraint("installed_capacity_l > 0", name="installed_capacity_positive"),
        CheckConstraint("daily_collection_limit_l IS NULL OR daily_collection_limit_l > 0", name="centre_limit_positive"),
        CheckConstraint("latitude IS NULL OR (latitude >= -90 AND latitude <= 90)", name="latitude_range"),
        CheckConstraint("longitude IS NULL OR (longitude >= -180 AND longitude <= 180)", name="longitude_range"),
        Index("ix_centres_org_active", "organization_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    society_id: Mapped[int | None] = mapped_column(ForeignKey("village_societies.id", ondelete="SET NULL"), index=True)
    processing_plant_id: Mapped[int | None] = mapped_column(
        ForeignKey("processing_plants.id", ondelete="SET NULL"), index=True
    )
    centre_code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    location: Mapped[str | None] = mapped_column(String(200))
    district: Mapped[str | None] = mapped_column(String(120))
    state: Mapped[str | None] = mapped_column(String(120))
    route_name: Mapped[str | None] = mapped_column(String(120))
    installed_capacity_l: Mapped[float] = mapped_column(Litres, nullable=False)
    daily_collection_limit_l: Mapped[float | None] = mapped_column(Litres)
    latitude: Mapped[float | None] = mapped_column(Numeric(9, 6, asdecimal=False))
    longitude: Mapped[float | None] = mapped_column(Numeric(9, 6, asdecimal=False))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")

    society: Mapped[VillageSociety | None] = relationship(back_populates="centres")
    processing_plant: Mapped[ProcessingPlant | None] = relationship()
    operators: Mapped[list["User"]] = relationship(back_populates="centre")


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(f"role IN ({enum_values(Role)})", name="role_valid"),
        CheckConstraint("role = 'OPERATOR' OR centre_id IS NULL", name="admin_has_no_centre"),
        Index("ix_users_org_role", "organization_id", "role"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)  # stored lower-cased
    phone: Mapped[str | None] = mapped_column(String(40))
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    centre_id: Mapped[int | None] = mapped_column(ForeignKey("collection_centres.id", ondelete="SET NULL"), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    # Incremented on password change / deactivation to invalidate every outstanding access token.
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    failed_login_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    organization: Mapped[Organization] = relationship()
    centre: Mapped[CollectionCentre | None] = relationship(back_populates="operators")
