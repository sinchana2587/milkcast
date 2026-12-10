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

    organization: Mapped[Organization] = relationship(back_populates="settings")


class CollectionCentre(TimestampMixin, Base):
    __tablename__ = "collection_centres"
    __table_args__ = (
        UniqueConstraint("organization_id", "centre_code", name="uq_centre_org_code"),
        CheckConstraint("installed_capacity_l > 0", name="installed_capacity_positive"),
        CheckConstraint("latitude IS NULL OR (latitude >= -90 AND latitude <= 90)", name="latitude_range"),
        CheckConstraint("longitude IS NULL OR (longitude >= -180 AND longitude <= 180)", name="longitude_range"),
        Index("ix_centres_org_active", "organization_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    centre_code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    location: Mapped[str | None] = mapped_column(String(200))
    district: Mapped[str | None] = mapped_column(String(120))
    state: Mapped[str | None] = mapped_column(String(120))
    installed_capacity_l: Mapped[float] = mapped_column(Litres, nullable=False)
    latitude: Mapped[float | None] = mapped_column(Numeric(9, 6, asdecimal=False))
    longitude: Mapped[float | None] = mapped_column(Numeric(9, 6, asdecimal=False))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")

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
