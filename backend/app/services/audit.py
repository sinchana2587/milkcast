"""Audit logging. Never record passwords, tokens or other secrets."""
from __future__ import annotations

import logging
from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app.models import AuditLog

logger = logging.getLogger("milkcast.audit")

_SENSITIVE_KEYS = {"password", "new_password", "current_password", "temporary_password", "token", "refresh_token",
                   "access_token", "password_hash", "secret", "reset_url"}


def _scrub(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: ("[REDACTED]" if k.lower() in _SENSITIVE_KEYS else _scrub(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [_scrub(v) for v in value]
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def record_audit(
    db: Session,
    *,
    action: str,
    organization_id: int | None,
    user_id: int | None,
    entity_type: str | None = None,
    entity_id: Any = None,
    metadata: dict | None = None,
    request: Request | None = None,
) -> AuditLog:
    """Adds an audit row to the current transaction (caller commits)."""
    entry = AuditLog(
        organization_id=organization_id,
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        meta=_scrub(metadata or {}),
        ip_address=(request.client.host if request and request.client else None),
        user_agent=(request.headers.get("user-agent", "")[:300] if request else None),
    )
    db.add(entry)
    logger.info("audit action=%s entity=%s:%s user=%s org=%s", action, entity_type, entity_id, user_id, organization_id)
    return entry
