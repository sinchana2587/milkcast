"""Audit log browsing endpoints (ADMIN only)."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import cast, or_, select
from sqlalchemy.orm import Session, joinedload
from sqlalchemy.types import String

from app.database.session import get_db
from app.models import AuditLog, User
from app.security.deps import require_admin
from app.services.queries import parse_utc_date_bounds
from app.utils.common import page_response, paginate

router = APIRouter(prefix="/audit-logs", tags=["Audit Logs"])


@router.get("")
def list_audit_logs(
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_admin)],
    action: str | None = None,
    entity_type: str | None = None,
    user_id: int | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    q: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
):
    stmt = (
        select(AuditLog)
        .options(joinedload(AuditLog.user))
        .where(AuditLog.organization_id == admin.organization_id)
    )
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if user_id is not None:
        stmt = stmt.where(AuditLog.user_id == user_id)
    start_dt, end_dt = parse_utc_date_bounds(start_date, end_date)
    if start_dt:
        stmt = stmt.where(AuditLog.created_at >= start_dt)
    if end_dt:
        stmt = stmt.where(AuditLog.created_at <= end_dt)
    if q:
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                AuditLog.action.ilike(pat),
                AuditLog.entity_type.ilike(pat),
                AuditLog.entity_id.ilike(pat),
                cast(AuditLog.meta, String).ilike(pat),
            )
        )

    stmt = stmt.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    rows, total, pages = paginate(db, stmt, page, page_size)
    items = [
        {
            "id": r[0].id,
            "user_id": r[0].user_id,
            "user_name": r[0].user.name if r[0].user else None,
            "user_email": r[0].user.email if r[0].user else None,
            "action": r[0].action,
            "entity_type": r[0].entity_type,
            "entity_id": r[0].entity_id,
            "metadata": r[0].meta,
            "ip_address": r[0].ip_address,
            "created_at": r[0].created_at,
        }
        for r in rows
    ]
    return page_response(items, total, page, page_size, pages)


@router.get("/actions")
def list_audit_actions(
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_admin)],
):
    actions = db.scalars(
        select(AuditLog.action)
        .where(AuditLog.organization_id == admin.organization_id)
        .distinct()
        .order_by(AuditLog.action.asc())
    ).all()
    return list(actions)
