"""Administrator user management for collection centre operators."""
from __future__ import annotations

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.errors import conflict, forbidden, not_found, validation_error
from app.database.session import get_db
from app.models import CollectionCentre, PasswordResetToken, Role, User
from app.schemas.common import Page
from app.schemas.domain import (
    AssignCentreRequest,
    ResetLinkOut,
    UserCreate,
    UserOut,
    UserStatusUpdate,
    UserUpdate,
)
from app.security.crypto import hash_password, new_opaque_token, sha256_hex
from app.security.deps import require_admin
from app.services.audit import record_audit
from app.services.email import send_password_reset_email
from app.services.queries import revoke_user_sessions
from app.services.serializers import serialize_user
from app.utils.common import apply_sort, page_response, paginate, utcnow

router = APIRouter(prefix="/users", tags=["User Management"])


def _get_org_user(db: Session, org_id: int, user_id: int) -> User:
    u = db.scalar(
        select(User).options(joinedload(User.centre)).where(User.id == user_id, User.organization_id == org_id)
    )
    if not u:
        raise not_found("User")
    return u


@router.get("", response_model=Page[UserOut])
def list_users(
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_admin)],
    q: str | None = None,
    role: str | None = None,
    is_active: bool | None = None,
    centre_id: int | None = None,
    sort_by: str | None = "name",
    sort_dir: str = Query("asc", pattern="^(asc|desc)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    stmt = select(User).options(joinedload(User.centre)).where(User.organization_id == admin.organization_id)
    if q:
        pat = f"%{q.strip()}%"
        stmt = stmt.where(or_(User.name.ilike(pat), User.email.ilike(pat)))
    if role:
        stmt = stmt.where(User.role == role)
    if is_active is not None:
        stmt = stmt.where(User.is_active.is_(is_active))
    if centre_id is not None:
        stmt = stmt.where(User.centre_id == centre_id)

    stmt = apply_sort(
        stmt,
        sort_by,
        sort_dir,
        {
            "name": User.name,
            "email": User.email,
            "created_at": User.created_at,
            "last_login_at": User.last_login_at,
        },
        "name",
    )
    rows, total, pages = paginate(db, stmt, page, page_size)
    return page_response([serialize_user(r[0]) for r in rows], total, page, page_size, pages)


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_operator(
    body: UserCreate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_admin)],
):
    email = body.email.lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise conflict("A user account with that email address already exists.")

    centre = None
    if body.centre_id is not None:
        centre = db.get(CollectionCentre, body.centre_id)
        if not centre or centre.organization_id != admin.organization_id:
            raise not_found("Collection centre")

    op = User(
        organization_id=admin.organization_id,
        name=body.name,
        email=email,
        phone=body.phone,
        password_hash=hash_password(body.temporary_password),
        role=body.role,
        centre_id=centre.id if (centre and body.role == Role.OPERATOR.value) else None,
        is_active=True,
        must_change_password=True,
    )
    db.add(op)
    db.flush()
    record_audit(
        db,
        action="USER_CREATED",
        organization_id=admin.organization_id,
        user_id=admin.id,
        entity_type="user",
        entity_id=op.id,
        metadata={"role": op.role, "centre_id": op.centre_id},
        request=request,
    )
    db.commit()
    db.refresh(op)
    _ = op.centre
    return serialize_user(op)


@router.get("/{user_id}", response_model=UserOut)
def get_user(
    user_id: int,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_admin)],
):
    return serialize_user(_get_org_user(db, admin.organization_id, user_id))


@router.put("/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    body: UserUpdate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_admin)],
):
    target = _get_org_user(db, admin.organization_id, user_id)
    email = body.email.lower()
    if email != target.email:
        if db.scalar(select(User.id).where(User.email == email, User.id != target.id)):
            raise conflict("That email address is already in use.")
    target.name = body.name
    target.email = email
    target.phone = body.phone
    record_audit(
        db,
        action="USER_UPDATED",
        organization_id=admin.organization_id,
        user_id=admin.id,
        entity_type="user",
        entity_id=target.id,
        metadata={"email": email},
        request=request,
    )
    db.commit()
    db.refresh(target)
    return serialize_user(target)


@router.patch("/{user_id}/status", response_model=UserOut)
def update_user_status(
    user_id: int,
    body: UserStatusUpdate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_admin)],
):
    target = _get_org_user(db, admin.organization_id, user_id)
    if target.id == admin.id and not body.is_active:
        raise forbidden("You cannot deactivate your own administrator account.")

    target.is_active = body.is_active
    if not body.is_active:
        target.token_version += 1
        revoke_user_sessions(db, user_id=target.id, reason="account_deactivated", now=utcnow())

    record_audit(
        db,
        action="USER_STATUS_UPDATED",
        organization_id=admin.organization_id,
        user_id=admin.id,
        entity_type="user",
        entity_id=target.id,
        metadata={"is_active": body.is_active},
        request=request,
    )
    db.commit()
    db.refresh(target)
    return serialize_user(target)


@router.post("/{user_id}/assign-centre", response_model=UserOut)
def assign_centre(
    user_id: int,
    body: AssignCentreRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_admin)],
):
    target = _get_org_user(db, admin.organization_id, user_id)
    if target.role != Role.OPERATOR.value:
        raise validation_error("Only operator accounts can be assigned to a collection centre.")

    if body.centre_id is not None:
        centre = db.get(CollectionCentre, body.centre_id)
        if not centre or centre.organization_id != admin.organization_id:
            raise not_found("Collection centre")
    target.centre_id = body.centre_id

    record_audit(
        db,
        action="OPERATOR_CENTRE_ASSIGNED",
        organization_id=admin.organization_id,
        user_id=admin.id,
        entity_type="user",
        entity_id=target.id,
        metadata={"centre_id": body.centre_id},
        request=request,
    )
    db.commit()
    db.refresh(target)
    _ = target.centre
    return serialize_user(target)


@router.post("/{user_id}/reset-password", response_model=ResetLinkOut)
def admin_issue_reset_link(
    user_id: int,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_admin)],
):
    settings = get_settings()
    target = _get_org_user(db, admin.organization_id, user_id)
    if not target.is_active:
        raise validation_error("Activate the account before issuing a password reset link.")

    now = utcnow()
    db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == target.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=now)
    )
    raw_token = new_opaque_token()
    expires_at = now + timedelta(minutes=settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES)
    db.add(
        PasswordResetToken(
            user_id=target.id,
            token_hash=sha256_hex(raw_token),
            expires_at=expires_at,
            created_by=admin.id,
        )
    )
    record_audit(
        db,
        action="ADMIN_PASSWORD_RESET_ISSUED",
        organization_id=admin.organization_id,
        user_id=admin.id,
        entity_type="user",
        entity_id=target.id,
        request=request,
    )
    db.commit()

    reset_url = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?token={raw_token}"
    email_sent = send_password_reset_email(
        to_email=target.email,
        user_name=target.name,
        reset_url=reset_url,
        expires_minutes=settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES,
    )
    return ResetLinkOut(
        reset_url=None if email_sent else reset_url,
        expires_at=expires_at,
        email_sent=email_sent,
        message=(
            "Password reset link sent to the user's email address."
            if email_sent
            else "SMTP is not configured. Share this single-use reset link securely with the user (shown once)."
        ),
    )
