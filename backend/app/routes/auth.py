"""Authentication endpoints: login, refresh rotation, logout, profile, password reset."""
from __future__ import annotations

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.errors import AppError, forbidden, unauthorized, validation_error
from app.database.session import get_db
from app.models import AuthSession, PasswordResetToken, RefreshToken, User
from app.schemas.auth import (
    CentreRef,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    OrgRef,
    ProfileUpdate,
    ResetPasswordRequest,
    TokenResponse,
    UserMe,
)
from app.schemas.common import Message
from app.security.crypto import (
    create_access_token,
    hash_password,
    needs_rehash,
    new_opaque_token,
    new_session_id,
    sha256_hex,
    verify_password,
)
from app.security.deps import get_current_user_allow_pw_change, verify_csrf
from app.security.ratelimit import client_ip, limiter
from app.services.audit import record_audit
from app.services.email import send_password_reset_email
from app.services.queries import revoke_user_sessions
from app.utils.common import utcnow

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _user_me(user: User) -> UserMe:
    return UserMe(
        id=user.id,
        name=user.name,
        email=user.email,
        phone=user.phone,
        role=user.role,
        organization=OrgRef.model_validate(user.organization),
        centre=CentreRef.model_validate(user.centre) if user.centre else None,
        must_change_password=user.must_change_password,
        last_login_at=user.last_login_at,
    )


def _set_auth_cookies(response: Response, refresh_token: str, max_age_seconds: int) -> None:
    settings = get_settings()
    csrf_token = new_opaque_token()[:32]
    cookie_path = f"{settings.API_PREFIX}/auth"
    response.set_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=max_age_seconds,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.COOKIE_SAMESITE,
        domain=settings.COOKIE_DOMAIN,
        path=cookie_path,
    )
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=csrf_token,
        max_age=max_age_seconds,
        httponly=False,  # readable by SPA for X-CSRF-Token double-submit header
        secure=settings.cookie_secure,
        samesite=settings.COOKIE_SAMESITE,
        domain=settings.COOKIE_DOMAIN,
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        path=f"{settings.API_PREFIX}/auth",
        domain=settings.COOKIE_DOMAIN,
    )
    response.delete_cookie(
        key=settings.CSRF_COOKIE_NAME,
        path="/",
        domain=settings.COOKIE_DOMAIN,
    )


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, request: Request, response: Response, db: Annotated[Session, Depends(get_db)]):
    settings = get_settings()
    email = body.email.lower()
    ip = client_ip(request)
    limiter.hit(f"login:ip:{ip}", settings.LOGIN_RATE_LIMIT_PER_MINUTE, 60)
    limiter.hit(f"login:email:{email}", settings.LOGIN_RATE_LIMIT_PER_MINUTE, 60)

    user = db.scalar(
        select(User).options(joinedload(User.organization), joinedload(User.centre)).where(User.email == email)
    )
    now = utcnow()

    if user and user.locked_until and user.locked_until > now:
        record_audit(
            db,
            action="LOGIN_FAILED",
            organization_id=user.organization_id,
            user_id=user.id,
            entity_type="user",
            entity_id=user.id,
            metadata={"reason": "account_locked"},
            request=request,
        )
        db.commit()
        raise AppError(429, "ACCOUNT_LOCKED", "Account temporarily locked due to repeated failed login attempts")

    password_ok = verify_password(body.password, user.password_hash if user else None)

    if not user or not password_ok:
        if user:
            user.failed_login_count += 1
            if user.failed_login_count >= settings.MAX_FAILED_LOGINS:
                user.locked_until = now + timedelta(minutes=settings.ACCOUNT_LOCK_MINUTES)
            record_audit(
                db,
                action="LOGIN_FAILED",
                organization_id=user.organization_id,
                user_id=user.id,
                entity_type="user",
                entity_id=user.id,
                metadata={"reason": "invalid_password", "failed_count": user.failed_login_count},
                request=request,
            )
            db.commit()
        else:
            record_audit(
                db,
                action="LOGIN_FAILED",
                organization_id=None,
                user_id=None,
                entity_type="auth",
                metadata={"reason": "unknown_email", "email": email},
                request=request,
            )
            db.commit()
        raise unauthorized("Invalid email or password", "INVALID_CREDENTIALS")

    if not user.is_active:
        record_audit(
            db,
            action="LOGIN_FAILED",
            organization_id=user.organization_id,
            user_id=user.id,
            entity_type="user",
            entity_id=user.id,
            metadata={"reason": "account_deactivated"},
            request=request,
        )
        db.commit()
        raise forbidden("This account has been deactivated. Contact your administrator.")

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now

    days = settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS if body.remember else 1
    session_expires = now + timedelta(days=days)
    session_id = new_session_id()
    db_session = AuthSession(
        id=session_id,
        user_id=user.id,
        last_used_at=now,
        expires_at=session_expires,
        ip_address=ip,
        user_agent=request.headers.get("user-agent", "")[:300],
    )
    db.add(db_session)
    db.flush()

    raw_refresh = new_opaque_token()
    db.add(
        RefreshToken(
            session_id=session_id,
            token_hash=sha256_hex(raw_refresh),
            expires_at=session_expires,
        )
    )

    access_token, expires_in = create_access_token(
        user_id=user.id,
        org_id=user.organization_id,
        role=user.role,
        session_id=session_id,
        token_version=user.token_version,
    )

    record_audit(
        db,
        action="LOGIN_SUCCESS",
        organization_id=user.organization_id,
        user_id=user.id,
        entity_type="user",
        entity_id=user.id,
        metadata={"role": user.role, "remember": body.remember},
        request=request,
    )
    db.commit()

    _set_auth_cookies(response, raw_refresh, days * 86400)
    return TokenResponse(access_token=access_token, expires_in=expires_in, user=_user_me(user))


@router.post("/refresh", response_model=TokenResponse)
def refresh(request: Request, response: Response, db: Annotated[Session, Depends(get_db)]):
    settings = get_settings()
    verify_csrf(request)
    raw_refresh = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    if not raw_refresh:
        _clear_auth_cookies(response)
        raise unauthorized("Refresh session missing", "UNAUTHENTICATED")

    token_row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == sha256_hex(raw_refresh)))
    now = utcnow()

    if not token_row:
        _clear_auth_cookies(response)
        raise unauthorized("Invalid refresh token", "INVALID_TOKEN")

    session = db.get(AuthSession, token_row.session_id)
    if not session:
        _clear_auth_cookies(response)
        raise unauthorized("Session not found", "SESSION_REVOKED")

    # Replay / reuse detection: if a rotated token is presented again, revoke the entire session.
    if token_row.used_at is not None or token_row.revoked_at is not None:
        session.revoked_at = now
        session.revoked_reason = "refresh_token_reuse_detected"
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.session_id == session.id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        user_for_audit = db.get(User, session.user_id)
        record_audit(
            db,
            action="REFRESH_TOKEN_REUSE",
            organization_id=user_for_audit.organization_id if user_for_audit else None,
            user_id=session.user_id,
            entity_type="auth_session",
            entity_id=session.id,
            request=request,
        )
        db.commit()
        _clear_auth_cookies(response)
        raise unauthorized("Refresh session compromised and revoked. Please sign in again.", "SESSION_REVOKED")

    if session.revoked_at is not None or session.expires_at <= now or token_row.expires_at <= now:
        _clear_auth_cookies(response)
        raise unauthorized("Refresh session expired", "SESSION_REVOKED")

    user = db.scalar(
        select(User).options(joinedload(User.organization), joinedload(User.centre)).where(User.id == session.user_id)
    )
    if not user or not user.is_active:
        session.revoked_at = now
        session.revoked_reason = "user_inactive"
        db.commit()
        _clear_auth_cookies(response)
        raise unauthorized("Account inactive", "UNAUTHENTICATED")

    # Rotate refresh token
    new_raw = new_opaque_token()
    new_row = RefreshToken(
        session_id=session.id,
        token_hash=sha256_hex(new_raw),
        expires_at=session.expires_at,
    )
    db.add(new_row)
    db.flush()

    token_row.used_at = now
    token_row.replaced_by_id = new_row.id
    session.last_used_at = now

    access_token, expires_in = create_access_token(
        user_id=user.id,
        org_id=user.organization_id,
        role=user.role,
        session_id=session.id,
        token_version=user.token_version,
    )
    db.commit()

    remaining = max(60, int((session.expires_at - now).total_seconds()))
    _set_auth_cookies(response, new_raw, remaining)
    return TokenResponse(access_token=access_token, expires_in=expires_in, user=_user_me(user))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user_allow_pw_change)],
):
    verify_csrf(request)
    now = utcnow()
    session_id = getattr(request.state, "session_id", None)
    if session_id:
        session = db.get(AuthSession, session_id)
        if session and session.revoked_at is None:
            session.revoked_at = now
            session.revoked_reason = "logout"
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.session_id == session_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
    record_audit(
        db,
        action="LOGOUT",
        organization_id=user.organization_id,
        user_id=user.id,
        entity_type="user",
        entity_id=user.id,
        request=request,
    )
    db.commit()
    _clear_auth_cookies(response)
    return None


@router.get("/me", response_model=UserMe)
def get_me(user: Annotated[User, Depends(get_current_user_allow_pw_change)]):
    return _user_me(user)


@router.put("/me", response_model=UserMe)
def update_me(
    body: ProfileUpdate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user_allow_pw_change)],
):
    user.name = body.name
    user.phone = body.phone
    record_audit(
        db,
        action="PROFILE_UPDATED",
        organization_id=user.organization_id,
        user_id=user.id,
        entity_type="user",
        entity_id=user.id,
        request=request,
    )
    db.commit()
    db.refresh(user)
    return _user_me(user)


@router.post("/change-password", response_model=TokenResponse)
def change_password(
    body: ChangePasswordRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user_allow_pw_change)],
):
    if not verify_password(body.current_password, user.password_hash):
        raise validation_error(
            "Current password is incorrect",
            [{"field": "current_password", "message": "Incorrect current password"}],
        )
    if body.current_password == body.new_password:
        raise validation_error(
            "New password must differ from current password",
            [{"field": "new_password", "message": "Must differ from current password"}],
        )

    now = utcnow()
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.password_changed_at = now
    user.token_version += 1

    # Revoke all other sessions
    current_sid = getattr(request.state, "session_id", None)
    revoke_user_sessions(
        db,
        user_id=user.id,
        reason="password_changed",
        now=now,
        exclude_session_id=current_sid,
    )

    access_token, expires_in = create_access_token(
        user_id=user.id,
        org_id=user.organization_id,
        role=user.role,
        session_id=current_sid,
        token_version=user.token_version,
    )
    record_audit(
        db,
        action="PASSWORD_CHANGED",
        organization_id=user.organization_id,
        user_id=user.id,
        entity_type="user",
        entity_id=user.id,
        request=request,
    )
    db.commit()
    return TokenResponse(access_token=access_token, expires_in=expires_in, user=_user_me(user))


@router.post("/forgot-password", response_model=Message)
def forgot_password(body: ForgotPasswordRequest, request: Request, db: Annotated[Session, Depends(get_db)]):
    settings = get_settings()
    email = body.email.lower()
    limiter.hit(f"forgot:ip:{client_ip(request)}", settings.SENSITIVE_RATE_LIMIT_PER_MINUTE, 60)
    limiter.hit(f"forgot:email:{email}", settings.SENSITIVE_RATE_LIMIT_PER_MINUTE, 60)

    user = db.scalar(select(User).where(User.email == email))
    if user and user.is_active:
        now = utcnow()
        # Invalidate any prior unused reset tokens for this user
        db.execute(
            update(PasswordResetToken)
            .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
            .values(used_at=now)
        )
        raw_token = new_opaque_token()
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=sha256_hex(raw_token),
                expires_at=now + timedelta(minutes=settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES),
                requested_ip=client_ip(request),
            )
        )
        record_audit(
            db,
            action="PASSWORD_RESET_REQUESTED",
            organization_id=user.organization_id,
            user_id=user.id,
            entity_type="user",
            entity_id=user.id,
            request=request,
        )
        db.commit()

        reset_url = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?token={raw_token}"
        send_password_reset_email(
            to_email=user.email,
            user_name=user.name,
            reset_url=reset_url,
            expires_minutes=settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES,
        )

    # Always return an identical message so callers cannot enumerate valid accounts.
    return Message(message="If an active account exists for that email address, reset instructions have been issued.")


@router.post("/reset-password", response_model=Message)
def reset_password(body: ResetPasswordRequest, request: Request, db: Annotated[Session, Depends(get_db)]):
    settings = get_settings()
    limiter.hit(f"reset:ip:{client_ip(request)}", settings.SENSITIVE_RATE_LIMIT_PER_MINUTE, 60)

    token_row = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == sha256_hex(body.token)))
    now = utcnow()
    if not token_row or token_row.used_at is not None or token_row.expires_at <= now:
        raise validation_error("Password reset token is invalid or has expired")

    user = db.get(User, token_row.user_id)
    if not user or not user.is_active:
        raise validation_error("Password reset token is invalid or has expired")

    token_row.used_at = now
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.password_changed_at = now
    user.failed_login_count = 0
    user.locked_until = None
    user.token_version += 1

    # Revoke all existing sessions for security
    revoke_user_sessions(db, user_id=user.id, reason="password_reset", now=now)

    record_audit(
        db,
        action="PASSWORD_RESET_COMPLETED",
        organization_id=user.organization_id,
        user_id=user.id,
        entity_type="user",
        entity_id=user.id,
        request=request,
    )
    db.commit()
    return Message(message="Your password has been reset. You may now sign in with your new password.")
