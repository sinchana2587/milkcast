"""Authentication, RBAC, CSRF and tenant/centre scoping dependencies."""
from __future__ import annotations

import secrets
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.errors import AppError, forbidden, not_found, unauthorized
from app.database.session import get_db
from app.models import AuthSession, CollectionCentre, OrganizationSettings, Role, User
from app.security.crypto import TokenError, decode_access_token
from app.utils.common import utcnow

_bearer = HTTPBearer(auto_error=False)


def _authenticate(
    request: Request,
    creds: HTTPAuthorizationCredentials | None,
    db: Session,
    *,
    allow_must_change: bool,
) -> User:
    if not creds or creds.scheme.lower() != "bearer" or not creds.credentials:
        raise unauthorized("Authentication required", "UNAUTHENTICATED")

    try:
        payload = decode_access_token(creds.credentials)
    except TokenError as exc:
        raise unauthorized(exc.message, exc.code) from exc

    try:
        user_id = int(payload["sub"])
    except (KeyError, ValueError, TypeError) as exc:
        raise unauthorized("Invalid token subject", "INVALID_TOKEN") from exc

    session_id = payload.get("sid")
    token_version = payload.get("tv")

    user = db.scalar(
        select(User)
        .options(joinedload(User.organization), joinedload(User.centre))
        .where(User.id == user_id)
    )
    if not user or not user.is_active:
        raise unauthorized("Account is inactive or no longer exists", "UNAUTHENTICATED")
    if token_version != user.token_version:
        raise unauthorized("Session is no longer valid", "SESSION_REVOKED")

    session = db.get(AuthSession, session_id)
    now = utcnow()
    if not session or session.user_id != user.id or session.revoked_at is not None or session.expires_at <= now:
        raise unauthorized("Session has expired or been revoked", "SESSION_REVOKED")

    if user.must_change_password and not allow_must_change:
        raise AppError(
            403,
            "PASSWORD_CHANGE_REQUIRED",
            "You must change your temporary password before accessing this resource",
        )

    request.state.session_id = session.id
    return user


def get_current_user(
    request: Request,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    return _authenticate(request, creds, db, allow_must_change=False)


def get_current_user_allow_pw_change(
    request: Request,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    return _authenticate(request, creds, db, allow_must_change=True)


def require_admin(user: Annotated[User, Depends(get_current_user)]) -> User:
    if user.role != Role.ADMIN.value:
        raise forbidden("Administrator access is required for this operation")
    return user


def require_manager_or_admin(user: Annotated[User, Depends(get_current_user)]) -> User:
    if user.role not in (Role.ADMIN.value, Role.PROCUREMENT_MANAGER.value):
        raise forbidden("Administrator or Procurement Manager access is required for this operation")
    return user


def verify_csrf(request: Request) -> None:
    """Double-submit cookie check for cookie-authenticated endpoints (refresh & logout)."""
    settings = get_settings()
    cookie_val = request.cookies.get(settings.CSRF_COOKIE_NAME)
    header_val = request.headers.get("X-CSRF-Token")
    if not cookie_val or not header_val or not secrets.compare_digest(cookie_val, header_val):
        raise AppError(403, "CSRF_FAILED", "CSRF verification failed")


def get_org_settings(db: Session, organization_id: int) -> OrganizationSettings:
    org_settings = db.get(OrganizationSettings, organization_id)
    if not org_settings:
        org_settings = OrganizationSettings(organization_id=organization_id)
        db.add(org_settings)
        db.flush()
    return org_settings


def get_authorized_centre(db: Session, user: User, centre_id: int) -> CollectionCentre:
    """Fetches a centre enforcing organization isolation and operator centre assignment."""
    centre = db.get(CollectionCentre, centre_id)
    if not centre or centre.organization_id != user.organization_id:
        raise not_found("Collection centre")
    if user.role == Role.OPERATOR.value and user.centre_id != centre.id:
        raise forbidden("You are not assigned to this collection centre")
    return centre


def resolve_operator_centre_id(user: User, requested_centre_id: int | None) -> int:
    """Resolves target centre_id without trusting client-submitted scope for operators."""
    if user.role == Role.OPERATOR.value:
        if user.centre_id is None:
            raise forbidden("No collection centre is assigned to your account. Contact your administrator.")
        if requested_centre_id is not None and requested_centre_id != user.centre_id:
            raise forbidden("You can only access your assigned collection centre")
        return user.centre_id
    if requested_centre_id is None:
        raise AppError(422, "VALIDATION_ERROR", "centre_id is required", [{"field": "centre_id", "message": "required"}])
    return requested_centre_id


def allowed_centre_ids(db: Session, user: User, requested_centre_ids: list[int] | None = None, *, active_only: bool = True) -> list[int]:
    """Returns authorized centre IDs within the user's organization."""
    if user.role == Role.OPERATOR.value:
        if user.centre_id is None:
            return []
        if requested_centre_ids and any(cid != user.centre_id for cid in requested_centre_ids):
            raise forbidden("You can only access your assigned collection centre")
        centre = db.get(CollectionCentre, user.centre_id)
        if not centre or centre.organization_id != user.organization_id:
            return []
        if active_only and not centre.is_active:
            return []
        return [centre.id]

    stmt = select(CollectionCentre.id).where(CollectionCentre.organization_id == user.organization_id)
    if active_only:
        stmt = stmt.where(CollectionCentre.is_active.is_(True))
    org_ids = list(db.scalars(stmt.order_by(CollectionCentre.name)).all())
    if requested_centre_ids is None:
        return org_ids
    org_set = set(org_ids)
    # Check whether requested IDs belong to the organization (even if inactive when active_only=True)
    all_org_set = set(
        db.scalars(select(CollectionCentre.id).where(CollectionCentre.organization_id == user.organization_id)).all()
    )
    for cid in requested_centre_ids:
        if cid not in all_org_set:
            raise not_found(f"Collection centre {cid}")
    return [cid for cid in requested_centre_ids if cid in org_set]
