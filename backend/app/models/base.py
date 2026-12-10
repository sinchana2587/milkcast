"""Shared model helpers and enumerations."""
from __future__ import annotations

import enum
from datetime import datetime, timezone

from sqlalchemy import DateTime, Numeric, func
from sqlalchemy.orm import Mapped, mapped_column


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# Litres are stored as exact NUMERIC(12,2) in PostgreSQL but surfaced as float in Python.
Litres = Numeric(12, 2, asdecimal=False)


class Role(str, enum.Enum):
    ADMIN = "ADMIN"
    PROCUREMENT_MANAGER = "PROCUREMENT_MANAGER"
    OPERATOR = "OPERATOR"


class Shift(str, enum.Enum):
    MORNING = "MORNING"
    EVENING = "EVENING"


class ForecastShift(str, enum.Enum):
    MORNING = "MORNING"
    EVENING = "EVENING"
    DAILY = "DAILY"


class AlertStatus(str, enum.Enum):
    OPEN = "OPEN"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    RESOLVED = "RESOLVED"


class AlertSeverity(str, enum.Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class AlertType(str, enum.Enum):
    CAPACITY_WARNING = "CAPACITY_WARNING"
    OVER_CAPACITY_RISK = "OVER_CAPACITY_RISK"
    UNUSUAL_INCREASE = "UNUSUAL_INCREASE"
    UNUSUAL_DECREASE = "UNUSUAL_DECREASE"
    UNUSUAL_TREND = "UNUSUAL_TREND"
    MISSING_COLLECTION = "MISSING_COLLECTION"
    HIGH_FORECAST_UNCERTAINTY = "HIGH_FORECAST_UNCERTAINTY"
    CAPACITY_DATA_UNAVAILABLE = "CAPACITY_DATA_UNAVAILABLE"
    POTENTIAL_SURPLUS = "POTENTIAL_SURPLUS"
    POTENTIAL_SHORTFALL = "POTENTIAL_SHORTFALL"
    MONSOON_TRANSITION = "MONSOON_TRANSITION"
    FODDER_SHORTAGE = "FODDER_SHORTAGE"
    HERD_HEALTH_CONCERN = "HERD_HEALTH_CONCERN"
    WEATHER_DATA_UNAVAILABLE = "WEATHER_DATA_UNAVAILABLE"


class RiskLevel(str, enum.Enum):
    NORMAL = "NORMAL"
    WARNING = "WARNING"
    HIGH_RISK = "HIGH_RISK"
    OVER_CAPACITY = "OVER_CAPACITY"
    UNKNOWN = "UNKNOWN"  # capacity or forecast data unavailable


def enum_values(e: type[enum.Enum]) -> str:
    return ", ".join(f"'{m.value}'" for m in e)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
