"""Alert retrieval, summary, status workflow and manual evaluation."""
from __future__ import annotations

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import case, select
from sqlalchemy.orm import Session, joinedload

from app.alerts.service import evaluate_capacity_and_forecast_alerts
from app.core.errors import conflict, forbidden, not_found
from app.database.session import get_db
from app.models import Alert, AlertSeverity, AlertStatus, CollectionCentre, Role, User
from app.schemas.common import Page
from app.schemas.domain import AlertEvaluateRequest, AlertOut, AlertUpdate
from app.security.deps import allowed_centre_ids, get_authorized_centre, get_current_user, get_org_settings, require_manager_or_admin
from app.services.audit import record_audit
from app.services.queries import parse_utc_date_bounds
from app.services.serializers import serialize_alert
from app.utils.common import local_today, page_response, paginate, utcnow

router = APIRouter(prefix="/alerts", tags=["Alerts"])


@router.get("", response_model=Page[AlertOut])
def list_alerts(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    status_filter: str | None = Query(default=None, alias="status"),
    severity: str | None = None,
    type_filter: str | None = Query(default=None, alias="type"),
    centre_id: int | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    sort_by: str = Query("created_at", pattern="^(created_at|severity)$"),
    sort_dir: str = Query("desc", pattern="^(asc|desc)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    stmt = (
        select(Alert)
        .options(joinedload(Alert.centre), joinedload(Alert.acknowledger), joinedload(Alert.resolver))
        .where(Alert.organization_id == user.organization_id)
    )
    if user.role == Role.OPERATOR.value:
        if user.centre_id is None:
            return page_response([], 0, page, page_size, 1)
        if centre_id is not None and centre_id != user.centre_id:
            raise forbidden("You can only view alerts for your assigned collection centre.")
        stmt = stmt.where(Alert.centre_id == user.centre_id)
    elif centre_id is not None:
        get_authorized_centre(db, user, centre_id)
        stmt = stmt.where(Alert.centre_id == centre_id)

    if status_filter:
        stmt = stmt.where(Alert.status == status_filter)
    if severity:
        stmt = stmt.where(Alert.severity == severity)
    if type_filter:
        stmt = stmt.where(Alert.type == type_filter)
    start_dt, end_dt = parse_utc_date_bounds(start_date, end_date)
    if start_dt:
        stmt = stmt.where(Alert.created_at >= start_dt)
    if end_dt:
        stmt = stmt.where(Alert.created_at <= end_dt)

    if sort_by == "severity":
        rank = case(
            (Alert.severity == AlertSeverity.CRITICAL.value, 4),
            (Alert.severity == AlertSeverity.HIGH.value, 3),
            (Alert.severity == AlertSeverity.WARNING.value, 2),
            else_=1,
        )
        stmt = stmt.order_by(rank.desc() if sort_dir == "desc" else rank.asc(), Alert.created_at.desc())
    else:
        stmt = stmt.order_by(Alert.created_at.desc() if sort_dir == "desc" else Alert.created_at.asc())

    rows, total, pages = paginate(db, stmt, page, page_size)
    return page_response([serialize_alert(r[0]) for r in rows], total, page, page_size, pages)


@router.get("/summary")
def alerts_summary(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
):
    stmt = select(Alert).where(Alert.organization_id == user.organization_id)
    if user.role == Role.OPERATOR.value:
        if user.centre_id is None:
            return {"open": 0, "acknowledged": 0, "resolved_last_7_days": 0, "by_severity": {}, "by_type": {}}
        stmt = stmt.where(Alert.centre_id == user.centre_id)

    all_alerts = list(db.scalars(stmt).all())
    cutoff_7d = utcnow() - timedelta(days=7)

    open_cnt = 0
    ack_cnt = 0
    res_7d = 0
    by_sev: dict[str, int] = {}
    by_type: dict[str, int] = {}

    for a in all_alerts:
        if a.status == AlertStatus.OPEN.value:
            open_cnt += 1
        elif a.status == AlertStatus.ACKNOWLEDGED.value:
            ack_cnt += 1
        elif a.status == AlertStatus.RESOLVED.value and a.resolved_at and a.resolved_at >= cutoff_7d:
            res_7d += 1

        if a.status != AlertStatus.RESOLVED.value:
            by_sev[a.severity] = by_sev.get(a.severity, 0) + 1
            by_type[a.type] = by_type.get(a.type, 0) + 1

    return {
        "open": open_cnt,
        "acknowledged": ack_cnt,
        "resolved_last_7_days": res_7d,
        "by_severity": by_sev,
        "by_type": by_type,
    }


@router.get("/{alert_id}", response_model=AlertOut)
def get_alert(
    alert_id: int,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
):
    a = db.scalar(
        select(Alert)
        .options(joinedload(Alert.centre), joinedload(Alert.acknowledger), joinedload(Alert.resolver))
        .where(Alert.id == alert_id, Alert.organization_id == user.organization_id)
    )
    if not a:
        raise not_found("Alert")
    if user.role == Role.OPERATOR.value and a.centre_id != user.centre_id:
        raise forbidden("You can only view alerts for your assigned collection centre.")
    return serialize_alert(a)


@router.patch("/{alert_id}", response_model=AlertOut)
def update_alert_status(
    alert_id: int,
    body: AlertUpdate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_manager_or_admin)],
):
    a = db.scalar(
        select(Alert)
        .options(joinedload(Alert.centre), joinedload(Alert.acknowledger), joinedload(Alert.resolver))
        .where(Alert.id == alert_id, Alert.organization_id == admin.organization_id)
    )
    if not a:
        raise not_found("Alert")

    if a.status == AlertStatus.RESOLVED.value:
        raise conflict("Resolved alerts cannot be transitioned again.")
    if body.status == AlertStatus.ACKNOWLEDGED.value and a.status == AlertStatus.ACKNOWLEDGED.value:
        raise conflict("Alert is already acknowledged.")

    now = utcnow()
    if body.status == AlertStatus.ACKNOWLEDGED.value:
        a.status = AlertStatus.ACKNOWLEDGED.value
        a.acknowledged_at = now
        a.acknowledged_by = admin.id
        if body.note:
            a.resolution_note = body.note
        audit_action = "ALERT_ACKNOWLEDGED"
    else:
        a.status = AlertStatus.RESOLVED.value
        if a.acknowledged_at is None:
            a.acknowledged_at = now
            a.acknowledged_by = admin.id
        a.resolved_at = now
        a.resolved_by = admin.id
        if body.note:
            a.resolution_note = body.note
        audit_action = "ALERT_RESOLVED"

    record_audit(
        db,
        action=audit_action,
        organization_id=admin.organization_id,
        user_id=admin.id,
        entity_type="alert",
        entity_id=a.id,
        metadata={"type": a.type, "centre_id": a.centre_id, "note": body.note},
        request=request,
    )
    db.commit()
    db.refresh(a)
    _ = a.acknowledger
    _ = a.resolver
    return serialize_alert(a)


@router.post("/evaluate")
def evaluate_alerts(
    body: AlertEvaluateRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_manager_or_admin)],
):
    org_settings = get_org_settings(db, admin.organization_id)
    t_date = body.target_date or (local_today(org_settings.timezone) + timedelta(days=1))
    cids = allowed_centre_ids(db, admin, body.centre_ids, active_only=True)
    centres = (
        list(db.scalars(select(CollectionCentre).where(CollectionCentre.id.in_(cids)).order_by(CollectionCentre.name)).all())
        if cids
        else []
    )
    alerts, created, updated = evaluate_capacity_and_forecast_alerts(
        db,
        organization_id=admin.organization_id,
        centres=centres,
        target_date=t_date,
        org_settings=org_settings,
    )
    record_audit(
        db,
        action="ALERTS_EVALUATED",
        organization_id=admin.organization_id,
        user_id=admin.id,
        entity_type="alert",
        metadata={"target_date": t_date.isoformat(), "created": created, "updated": updated},
        request=request,
    )
    db.commit()
    centre_map = {c.id: c for c in centres}
    for a in alerts:
        a.centre = centre_map.get(a.centre_id) or a.centre
    return {
        "target_date": t_date,
        "created": created,
        "updated": updated,
        "alerts": [serialize_alert(a) for a in alerts],
    }
