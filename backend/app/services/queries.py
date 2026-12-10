"""Shared database query, forecast-deduplication and session revocation helpers."""
from __future__ import annotations

from datetime import date, datetime, time, timezone
from typing import Iterable

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.errors import validation_error
from app.models import AuthSession, Forecast, MilkCollection, RefreshToken


def parse_utc_date_bounds(
    start_date: str | None,
    end_date: str | None,
) -> tuple[datetime | None, datetime | None]:
    """Parses optional YYYY-MM-DD strings into inclusive UTC datetime bounds."""
    start_dt: datetime | None = None
    end_dt: datetime | None = None
    if start_date:
        try:
            d1 = datetime.fromisoformat(start_date).date()
        except ValueError as exc:
            raise validation_error("Invalid start_date") from exc
        start_dt = datetime.combine(d1, time.min, tzinfo=timezone.utc)
    if end_date:
        try:
            d2 = datetime.fromisoformat(end_date).date()
        except ValueError as exc:
            raise validation_error("Invalid end_date") from exc
        end_dt = datetime.combine(d2, time.max, tzinfo=timezone.utc)
    return start_dt, end_dt


def fetch_actual_lookup(
    db: Session,
    centre_ids: list[int],
    min_date: date,
    max_date: date,
) -> dict[tuple[int, date, str], float]:
    """Returns actual quantities keyed by ``(centre_id, collection_date, shift_or_DAILY)``.

    Missing shifts/days remain absent from the dictionary rather than being defaulted to 0.
    """
    if not centre_ids:
        return {}
    rows = db.execute(
        select(
            MilkCollection.centre_id,
            MilkCollection.collection_date,
            MilkCollection.shift,
            MilkCollection.quantity_l,
        ).where(
            MilkCollection.centre_id.in_(centre_ids),
            MilkCollection.collection_date >= min_date,
            MilkCollection.collection_date <= max_date,
        )
    ).all()
    lookup: dict[tuple[int, date, str], float] = {}
    for cid, c_date, shift, qty in rows:
        val = float(qty)
        lookup[(cid, c_date, shift)] = val
        lookup[(cid, c_date, "DAILY")] = round(lookup.get((cid, c_date, "DAILY"), 0.0) + val, 2)
    return lookup


def latest_forecasts_by_key(
    forecasts: Iterable[Forecast],
    *,
    include_shift: bool = False,
) -> dict[tuple, Forecast]:
    """Keeps only the first (newest) forecast per key from an already newest-first ordered iterable."""
    latest: dict[tuple, Forecast] = {}
    for f in forecasts:
        key = (f.centre_id, f.target_date, f.shift) if include_shift else (f.centre_id, f.target_date)
        latest.setdefault(key, f)
    return latest


def revoke_user_sessions(
    db: Session,
    *,
    user_id: int,
    reason: str,
    now: datetime,
    exclude_session_id: str | None = None,
) -> None:
    """Revokes all active sessions and refresh tokens for a user (optionally keeping current session)."""
    session_filter = [AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None)]
    if exclude_session_id is not None:
        session_filter.append(AuthSession.id != exclude_session_id)

    target_sessions = select(AuthSession.id).where(*session_filter)
    db.execute(
        update(AuthSession)
        .where(AuthSession.id.in_(target_sessions))
        .values(revoked_at=now, revoked_reason=reason)
    )
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.session_id.in_(target_sessions), RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
