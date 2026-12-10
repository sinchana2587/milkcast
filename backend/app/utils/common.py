"""Small shared helpers: time zones, pagination, sorting."""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.errors import validation_error


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def get_zone(tz_name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(tz_name or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def is_valid_timezone(tz_name: str) -> bool:
    try:
        ZoneInfo(tz_name)
        return True
    except (ZoneInfoNotFoundError, ValueError):
        return False


def local_now(tz_name: str | None) -> datetime:
    return utcnow().astimezone(get_zone(tz_name))


def local_today(tz_name: str | None) -> date:
    return local_now(tz_name).date()


def daterange(start: date, end: date):
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


def resolve_range(start: date | None, end: date | None, default_days: int, today: date, max_days: int = 400) -> tuple[date, date]:
    end = end or today
    start = start or (end - timedelta(days=default_days - 1))
    if start > end:
        raise validation_error("start_date must be on or before end_date", [{"field": "start_date", "message": "after end_date"}])
    if (end - start).days > max_days:
        raise validation_error(f"Date range may not exceed {max_days} days")
    return start, end


def paginate(db: Session, stmt: Select, page: int, page_size: int) -> tuple[list[Any], int, int]:
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = db.execute(stmt.limit(page_size).offset((page - 1) * page_size)).all()
    pages = max(1, math.ceil(total / page_size)) if page_size else 1
    return rows, total, pages


def page_response(items: list, total: int, page: int, page_size: int, pages: int) -> dict:
    return {"items": items, "total": total, "page": page, "page_size": page_size, "pages": pages}


def apply_sort(stmt: Select, sort_by: str | None, sort_dir: str, allowed: dict[str, Any], default: str) -> Select:
    """Whitelisted sorting: unknown sort keys are rejected (never interpolated into SQL)."""
    key = sort_by or default
    if key not in allowed:
        raise validation_error(f"Unsupported sort_by '{key}'", [{"field": "sort_by", "message": f"allowed: {sorted(allowed)}"}])
    col = allowed[key]
    return stmt.order_by(col.desc() if sort_dir == "desc" else col.asc())


def round_or_none(value: float | None, digits: int = 2) -> float | None:
    if value is None:
        return None
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    return round(float(value), digits)
