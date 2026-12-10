"""Collections, corrections, capacity snapshots, forecasts, evaluations and alerts."""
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
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.base import (
    AlertSeverity,
    AlertStatus,
    AlertType,
    ForecastShift,
    Litres,
    Shift,
    TimestampMixin,
    enum_values,
)
from app.models.core import CollectionCentre, User


class MilkCollection(TimestampMixin, Base):
    """One aggregated record per centre, per date, per shift (MVP data model)."""

    __tablename__ = "milk_collections"
    __table_args__ = (
        UniqueConstraint("centre_id", "collection_date", "shift", name="uq_collection_centre_date_shift"),
        CheckConstraint("quantity_l >= 0", name="quantity_non_negative"),
        CheckConstraint("farmer_count IS NULL OR farmer_count >= 0", name="farmer_count_non_negative"),
        CheckConstraint(
            "contributing_farmer_count IS NULL OR contributing_farmer_count >= 0",
            name="contributing_farmer_count_non_negative",
        ),
        CheckConstraint("fat_pct IS NULL OR (fat_pct >= 0 AND fat_pct <= 15)", name="fat_pct_range"),
        CheckConstraint("snf_pct IS NULL OR (snf_pct >= 0 AND snf_pct <= 15)", name="snf_pct_range"),
        CheckConstraint(f"shift IN ({enum_values(Shift)})", name="shift_valid"),
        Index("ix_collections_org_date", "organization_id", "collection_date"),
        Index("ix_collections_centre_date", "centre_id", "collection_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    centre_id: Mapped[int] = mapped_column(ForeignKey("collection_centres.id", ondelete="RESTRICT"), nullable=False)
    collection_date: Mapped[date] = mapped_column(Date, nullable=False)
    shift: Mapped[str] = mapped_column(String(10), nullable=False)
    quantity_l: Mapped[float] = mapped_column(Litres, nullable=False)
    farmer_count: Mapped[int | None] = mapped_column(Integer)
    contributing_farmer_count: Mapped[int | None] = mapped_column(Integer)
    fat_pct: Mapped[float | None] = mapped_column(Numeric(5, 2, asdecimal=False))
    snf_pct: Mapped[float | None] = mapped_column(Numeric(5, 2, asdecimal=False))
    notes: Mapped[str | None] = mapped_column(Text)
    recorded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    correction_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")

    centre: Mapped[CollectionCentre] = relationship()
    recorder: Mapped[User | None] = relationship(foreign_keys=[recorded_by])
    corrections: Mapped[list["CollectionCorrection"]] = relationship(
        back_populates="collection", order_by="CollectionCorrection.corrected_at.desc()"
    )


class CollectionCorrection(Base):
    """Immutable history of authorised corrections to a collection record."""

    __tablename__ = "collection_corrections"

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    collection_id: Mapped[int] = mapped_column(
        ForeignKey("milk_collections.id", ondelete="CASCADE"), nullable=False, index=True
    )
    previous_quantity_l: Mapped[float] = mapped_column(Litres, nullable=False)
    new_quantity_l: Mapped[float] = mapped_column(Litres, nullable=False)
    previous_farmer_count: Mapped[int | None] = mapped_column(Integer)
    new_farmer_count: Mapped[int | None] = mapped_column(Integer)
    previous_notes: Mapped[str | None] = mapped_column(Text)
    new_notes: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    corrected_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    corrected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    collection: Mapped[MilkCollection] = relationship(back_populates="corrections")
    corrector: Mapped[User | None] = relationship()


class CapacitySnapshot(Base):
    __tablename__ = "capacity_snapshots"
    __table_args__ = (
        CheckConstraint("installed_capacity_l > 0", name="installed_positive"),
        CheckConstraint("occupied_capacity_l >= 0", name="occupied_non_negative"),
        CheckConstraint("unavailable_capacity_l >= 0", name="unavailable_non_negative"),
        CheckConstraint(
            "occupied_capacity_l + unavailable_capacity_l <= installed_capacity_l", name="usage_within_installed"
        ),
        Index("ix_capacity_centre_time", "centre_id", "snapshot_time"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    centre_id: Mapped[int] = mapped_column(ForeignKey("collection_centres.id", ondelete="RESTRICT"), nullable=False)
    snapshot_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    installed_capacity_l: Mapped[float] = mapped_column(Litres, nullable=False)
    occupied_capacity_l: Mapped[float] = mapped_column(Litres, nullable=False)
    unavailable_capacity_l: Mapped[float] = mapped_column(Litres, nullable=False)
    available_capacity_l: Mapped[float] = mapped_column(Litres, nullable=False)  # computed server-side
    notes: Mapped[str | None] = mapped_column(Text)
    recorded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    centre: Mapped[CollectionCentre] = relationship()
    recorder: Mapped[User | None] = relationship()


class ForecastRun(Base):
    """One forecast generation request (traceability of who generated what, when, how)."""

    __tablename__ = "forecast_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    method: Mapped[str] = mapped_column(String(40), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False)
    centre_ids: Mapped[list] = mapped_column(JSONB, nullable=False)
    parameters: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    forecast_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    skipped_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    is_demo_backfill: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    generated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Forecast(Base):
    __tablename__ = "forecasts"
    __table_args__ = (
        CheckConstraint(f"shift IN ({enum_values(ForecastShift)})", name="shift_valid"),
        CheckConstraint("predicted_litres >= 0", name="predicted_non_negative"),
        CheckConstraint("lower_bound IS NULL OR lower_bound >= 0", name="lower_non_negative"),
        CheckConstraint(
            "lower_bound IS NULL OR upper_bound IS NULL OR lower_bound <= upper_bound", name="bounds_ordered"
        ),
        CheckConstraint(
            "data_sufficiency IN ('SUFFICIENT', 'LIMITED', 'INSUFFICIENT')", name="data_sufficiency_valid"
        ),
        Index("ix_forecasts_lookup", "centre_id", "target_date", "shift", "generated_at"),
        Index("ix_forecasts_org_target", "organization_id", "target_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    centre_id: Mapped[int] = mapped_column(ForeignKey("collection_centres.id", ondelete="RESTRICT"), nullable=False)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("forecast_runs.id", ondelete="SET NULL"), index=True)
    target_date: Mapped[date] = mapped_column(Date, nullable=False)
    shift: Mapped[str] = mapped_column(String(10), nullable=False)
    predicted_litres: Mapped[float] = mapped_column(Litres, nullable=False)
    lower_bound: Mapped[float | None] = mapped_column(Litres)
    upper_bound: Mapped[float | None] = mapped_column(Litres)
    interval_level: Mapped[float | None] = mapped_column(Numeric(4, 2, asdecimal=False))  # e.g. 0.80
    model_name: Mapped[str] = mapped_column(String(40), nullable=False)
    model_version: Mapped[str] = mapped_column(String(20), nullable=False)
    is_fallback: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    data_sufficiency: Mapped[str] = mapped_column(String(20), nullable=False)
    observations_used: Mapped[int] = mapped_column(Integer, nullable=False)
    historical_average: Mapped[float | None] = mapped_column(Litres)
    std_dev: Mapped[float | None] = mapped_column(Numeric(12, 2, asdecimal=False))
    coefficient_of_variation: Mapped[float | None] = mapped_column(Numeric(8, 4, asdecimal=False))
    history_cutoff_date: Mapped[date] = mapped_column(Date, nullable=False)  # only data strictly before this was used
    explanation: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    generated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    centre: Mapped[CollectionCentre] = relationship()


class ForecastEvaluation(Base):
    """Result of a chronological (walk-forward) back-test of a forecasting method."""

    __tablename__ = "forecast_evaluations"

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    centre_id: Mapped[int | None] = mapped_column(ForeignKey("collection_centres.id", ondelete="CASCADE"))
    model_name: Mapped[str] = mapped_column(String(40), nullable=False)
    model_version: Mapped[str] = mapped_column(String(20), nullable=False)
    evaluation_start: Mapped[date] = mapped_column(Date, nullable=False)
    evaluation_end: Mapped[date] = mapped_column(Date, nullable=False)
    observation_count: Mapped[int] = mapped_column(Integer, nullable=False)
    skipped_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    mae: Mapped[float | None] = mapped_column(Numeric(12, 3, asdecimal=False))
    wape: Mapped[float | None] = mapped_column(Numeric(8, 3, asdecimal=False))
    bias_pct: Mapped[float | None] = mapped_column(Numeric(8, 3, asdecimal=False))
    mean_error: Mapped[float | None] = mapped_column(Numeric(12, 3, asdecimal=False))
    details: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (
        CheckConstraint(f"type IN ({enum_values(AlertType)})", name="type_valid"),
        CheckConstraint(f"severity IN ({enum_values(AlertSeverity)})", name="severity_valid"),
        CheckConstraint(f"status IN ({enum_values(AlertStatus)})", name="status_valid"),
        # At most one active (non-resolved) alert per de-duplication key.
        Index(
            "uq_alerts_active_dedup",
            "organization_id",
            "dedup_key",
            unique=True,
            postgresql_where=text("status <> 'RESOLVED'"),
        ),
        Index("ix_alerts_org_status", "organization_id", "status", "created_at"),
        Index("ix_alerts_centre", "centre_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    centre_id: Mapped[int] = mapped_column(ForeignKey("collection_centres.id", ondelete="CASCADE"), nullable=False)
    forecast_id: Mapped[int | None] = mapped_column(ForeignKey("forecasts.id", ondelete="SET NULL"))
    capacity_snapshot_id: Mapped[int | None] = mapped_column(ForeignKey("capacity_snapshots.id", ondelete="SET NULL"))
    collection_id: Mapped[int | None] = mapped_column(ForeignKey("milk_collections.id", ondelete="SET NULL"))
    type: Mapped[str] = mapped_column(String(40), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    recommendation: Mapped[str | None] = mapped_column(Text)
    target_date: Mapped[date | None] = mapped_column(Date)
    shift: Mapped[str | None] = mapped_column(String(10))
    expected_milk_l: Mapped[float | None] = mapped_column(Litres)
    available_capacity_l: Mapped[float | None] = mapped_column(Litres)
    excess_l: Mapped[float | None] = mapped_column(Litres)
    utilization_pct: Mapped[float | None] = mapped_column(Numeric(10, 2, asdecimal=False))
    details: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    dedup_key: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="OPEN")
    occurrence_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    acknowledged_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    resolution_note: Mapped[str | None] = mapped_column(Text)

    centre: Mapped[CollectionCentre] = relationship()
    forecast: Mapped[Forecast | None] = relationship()
    capacity_snapshot: Mapped[CapacitySnapshot | None] = relationship()
    acknowledger: Mapped[User | None] = relationship(foreign_keys=[acknowledged_by])
    resolver: Mapped[User | None] = relationship(foreign_keys=[resolved_by])
