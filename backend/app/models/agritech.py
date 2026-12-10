"""Agritech seasonal, environmental, transportation, processing inventory and commitment models."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.base import Litres, TimestampMixin
from app.models.core import CollectionCentre, ProcessingPlant, User, VillageSociety


class WeatherObservation(Base):
    """Observed or forecast meteorological records with explicit source & record_kind provenance."""

    __tablename__ = "weather_observations"
    __table_args__ = (
        CheckConstraint("record_kind IN ('OBSERVED', 'FORECAST')", name="weather_record_kind_valid"),
        CheckConstraint("rainfall_mm IS NULL OR rainfall_mm >= 0", name="rainfall_non_negative"),
        CheckConstraint("humidity_pct IS NULL OR (humidity_pct >= 0 AND humidity_pct <= 100)", name="humidity_range"),
        CheckConstraint(
            "monsoon_status IS NULL OR monsoon_status IN ('DRY', 'PRE_MONSOON', 'ONSET', 'ACTIVE_MONSOON', 'POST_MONSOON')",
            name="monsoon_status_valid",
        ),
        Index("ix_weather_org_date", "organization_id", "obs_date", "record_kind"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    centre_id: Mapped[int | None] = mapped_column(ForeignKey("collection_centres.id", ondelete="SET NULL"), index=True)
    obs_date: Mapped[date] = mapped_column(Date, nullable=False)
    record_kind: Mapped[str] = mapped_column(String(20), nullable=False, server_default="OBSERVED")
    source: Mapped[str] = mapped_column(String(40), nullable=False, server_default="MANUAL")
    temp_min_c: Mapped[float | None] = mapped_column(Numeric(5, 2, asdecimal=False))
    temp_max_c: Mapped[float | None] = mapped_column(Numeric(5, 2, asdecimal=False))
    temp_avg_c: Mapped[float | None] = mapped_column(Numeric(5, 2, asdecimal=False))
    rainfall_mm: Mapped[float | None] = mapped_column(Numeric(8, 2, asdecimal=False))
    humidity_pct: Mapped[float | None] = mapped_column(Numeric(5, 2, asdecimal=False))
    condition: Mapped[str | None] = mapped_column(String(80))
    monsoon_status: Mapped[str | None] = mapped_column(String(30))
    notes: Mapped[str | None] = mapped_column(Text)
    recorded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    centre: Mapped[CollectionCentre | None] = relationship()
    recorder: Mapped[User | None] = relationship()


class EnvironmentalObservation(Base):
    """Fodder, herd-health, active farmer count & aggregated lactation stage observations."""

    __tablename__ = "environmental_observations"
    __table_args__ = (
        CheckConstraint(
            "fodder_availability IS NULL OR fodder_availability IN ('ADEQUATE', 'MODERATE', 'SHORTAGE', 'CRITICAL')",
            name="fodder_avail_valid",
        ),
        CheckConstraint(
            "fodder_quality IS NULL OR fodder_quality IN ('GOOD', 'AVERAGE', 'POOR')",
            name="fodder_quality_valid",
        ),
        CheckConstraint(
            "herd_health_status IS NULL OR herd_health_status IN ('NORMAL', 'HEAT_STRESS', 'MODERATE_ISSUE', 'DISEASE_OUTBREAK')",
            name="herd_health_valid",
        ),
        CheckConstraint("active_farmer_count IS NULL OR active_farmer_count >= 0", name="env_farmers_non_neg"),
        Index("ix_env_obs_org_date", "organization_id", "obs_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    society_id: Mapped[int | None] = mapped_column(ForeignKey("village_societies.id", ondelete="SET NULL"), index=True)
    centre_id: Mapped[int | None] = mapped_column(ForeignKey("collection_centres.id", ondelete="SET NULL"), index=True)
    obs_date: Mapped[date] = mapped_column(Date, nullable=False)
    source: Mapped[str] = mapped_column(String(40), nullable=False, server_default="OBSERVED_MANUAL")
    fodder_availability: Mapped[str | None] = mapped_column(String(20))
    fodder_quality: Mapped[str | None] = mapped_column(String(20))
    green_fodder_status: Mapped[str | None] = mapped_column(String(120))
    dry_fodder_status: Mapped[str | None] = mapped_column(String(120))
    feed_price_index: Mapped[float | None] = mapped_column(Numeric(8, 2, asdecimal=False))
    herd_health_status: Mapped[str | None] = mapped_column(String(30))
    heat_stress_index: Mapped[float | None] = mapped_column(Numeric(6, 2, asdecimal=False))
    productive_animals_delta_pct: Mapped[float | None] = mapped_column(Numeric(6, 2, asdecimal=False))
    active_farmer_count: Mapped[int | None] = mapped_column(Integer)
    # Aggregated lactation distribution (%) without storing sensitive per-farmer PII
    lactation_early_pct: Mapped[float | None] = mapped_column(Numeric(5, 2, asdecimal=False))
    lactation_mid_pct: Mapped[float | None] = mapped_column(Numeric(5, 2, asdecimal=False))
    lactation_late_pct: Mapped[float | None] = mapped_column(Numeric(5, 2, asdecimal=False))
    lactation_dry_pct: Mapped[float | None] = mapped_column(Numeric(5, 2, asdecimal=False))
    disease_notes: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    recorded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    society: Mapped[VillageSociety | None] = relationship()
    centre: Mapped[CollectionCentre | None] = relationship()
    recorder: Mapped[User | None] = relationship()


class TankerRecord(TimestampMixin, Base):
    """Milk tanker fleet inventory for emergency evacuation & dispatch planning."""

    __tablename__ = "tanker_records"
    __table_args__ = (
        UniqueConstraint("organization_id", "tanker_code", name="uq_tanker_org_code"),
        CheckConstraint("capacity_l > 0", name="tanker_capacity_positive"),
        CheckConstraint("status IN ('AVAILABLE', 'ASSIGNED', 'MAINTENANCE')", name="tanker_status_valid"),
        CheckConstraint("cost_per_trip IS NULL OR cost_per_trip >= 0", name="tanker_cost_non_neg"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    tanker_code: Mapped[str] = mapped_column(String(40), nullable=False)
    registration_no: Mapped[str | None] = mapped_column(String(40))
    capacity_l: Mapped[float] = mapped_column(Litres, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="AVAILABLE")
    home_location: Mapped[str | None] = mapped_column(String(160))
    cost_per_trip: Mapped[float | None] = mapped_column(Numeric(12, 2, asdecimal=False))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")


class TankerAssignment(TimestampMixin, Base):
    """Planned or dispatched milk tanker evacuation assignment (clearly distinct from automated dispatch)."""

    __tablename__ = "tanker_assignments"
    __table_args__ = (
        CheckConstraint("planned_litres > 0", name="assignment_litres_positive"),
        CheckConstraint("status IN ('PLANNED', 'DISPATCHED', 'COMPLETED', 'CANCELLED')", name="assignment_status_valid"),
        Index("ix_assignments_org_date", "organization_id", "assignment_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    tanker_id: Mapped[int | None] = mapped_column(ForeignKey("tanker_records.id", ondelete="SET NULL"), index=True)
    centre_id: Mapped[int] = mapped_column(ForeignKey("collection_centres.id", ondelete="CASCADE"), nullable=False)
    processing_plant_id: Mapped[int | None] = mapped_column(
        ForeignKey("processing_plants.id", ondelete="SET NULL"), index=True
    )
    assignment_date: Mapped[date] = mapped_column(Date, nullable=False)
    planned_litres: Mapped[float] = mapped_column(Litres, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="PLANNED")
    is_hired_estimate: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    estimated_cost: Mapped[float | None] = mapped_column(Numeric(12, 2, asdecimal=False))
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    tanker: Mapped[TankerRecord | None] = relationship()
    centre: Mapped[CollectionCentre] = relationship()
    processing_plant: Mapped[ProcessingPlant | None] = relationship()
    creator: Mapped[User | None] = relationship()


class InventoryRecord(Base):
    """Daily processing intake and finished product inventory (skim milk powder, butter)."""

    __tablename__ = "inventory_records"
    __table_args__ = (
        CheckConstraint("raw_milk_received_l >= 0", name="inv_raw_rec_non_neg"),
        CheckConstraint("raw_milk_processed_l >= 0", name="inv_raw_proc_non_neg"),
        CheckConstraint("raw_milk_pending_l >= 0", name="inv_raw_pend_non_neg"),
        CheckConstraint("milk_powder_tonnes >= 0", name="inv_powder_non_neg"),
        CheckConstraint("butter_tonnes >= 0", name="inv_butter_non_neg"),
        Index("ix_inventory_org_date", "organization_id", "record_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    processing_plant_id: Mapped[int | None] = mapped_column(
        ForeignKey("processing_plants.id", ondelete="SET NULL"), index=True
    )
    record_date: Mapped[date] = mapped_column(Date, nullable=False)
    raw_milk_received_l: Mapped[float] = mapped_column(Litres, nullable=False, server_default="0")
    raw_milk_processed_l: Mapped[float] = mapped_column(Litres, nullable=False, server_default="0")
    raw_milk_pending_l: Mapped[float] = mapped_column(Litres, nullable=False, server_default="0")
    milk_powder_tonnes: Mapped[float] = mapped_column(Numeric(10, 2, asdecimal=False), nullable=False, server_default="0")
    butter_tonnes: Mapped[float] = mapped_column(Numeric(10, 2, asdecimal=False), nullable=False, server_default="0")
    powder_sales_tonnes: Mapped[float | None] = mapped_column(Numeric(10, 2, asdecimal=False))
    butter_sales_tonnes: Mapped[float | None] = mapped_column(Numeric(10, 2, asdecimal=False))
    source: Mapped[str] = mapped_column(String(40), nullable=False, server_default="OBSERVED_MANUAL")
    notes: Mapped[str | None] = mapped_column(Text)
    recorded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    processing_plant: Mapped[ProcessingPlant | None] = relationship()
    recorder: Mapped[User | None] = relationship()


class SupplyCommitment(TimestampMixin, Base):
    """Union milk supply / plant throughput commitments used for surplus & shortfall checks."""

    __tablename__ = "supply_commitments"
    __table_args__ = (
        CheckConstraint("committed_litres >= 0", name="commitment_non_neg"),
        Index("ix_commitments_org_date", "organization_id", "target_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    target_date: Mapped[date] = mapped_column(Date, nullable=False)
    commitment_type: Mapped[str] = mapped_column(String(40), nullable=False, server_default="LIQUID_SALES")
    committed_litres: Mapped[float] = mapped_column(Litres, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
