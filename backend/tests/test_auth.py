from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt

from app.core.config import get_settings
from app.models import PasswordResetToken, User
from app.security.crypto import sha256_hex
from tests.conftest import auth_headers, login_as


def test_admin_and_operator_login(client, seeded_org):
    adm = login_as(client, "admin@kaveri.org", "AdminPass123!")
    assert adm["user"]["role"] == "ADMIN"
    assert adm["user"]["centre"] is None

    me = client.get("/api/v1/auth/me", headers=auth_headers(adm["access_token"]))
    assert me.status_code == 200
    assert me.json()["email"] == "admin@kaveri.org"

    op = login_as(client, "op1@kaveri.org", "OperPass123!")
    assert op["user"]["role"] == "OPERATOR"
    assert op["user"]["centre"]["centre_code"] == "C1"


def test_invalid_credentials_and_lockout(client, seeded_org):
    for _ in range(5):
        r = client.post("/api/v1/auth/login", json={"email": "admin@kaveri.org", "password": "WrongPassword1!"})
        assert r.status_code == 401
        assert r.json()["error"]["code"] == "INVALID_CREDENTIALS"

    # 6th attempt should hit lockout (429 ACCOUNT_LOCKED)
    locked = client.post("/api/v1/auth/login", json={"email": "admin@kaveri.org", "password": "AdminPass123!"})
    assert locked.status_code == 429
    assert locked.json()["error"]["code"] == "ACCOUNT_LOCKED"


def test_expired_access_token_rejected(client, seeded_org):
    settings = get_settings()
    expired = jwt.encode(
        {
            "sub": str(seeded_org["admin"].id),
            "org": seeded_org["org"].id,
            "role": "ADMIN",
            "sid": "fake",
            "tv": 0,
            "iss": settings.JWT_ISSUER,
            "iat": int((datetime.now(timezone.utc) - timedelta(hours=2)).timestamp()),
            "exp": int((datetime.now(timezone.utc) - timedelta(hours=1)).timestamp()),
            "type": "access",
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    resp = client.get("/api/v1/auth/me", headers=auth_headers(expired))
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "TOKEN_EXPIRED"


def test_refresh_rotation_reuse_detection_and_logout(client, seeded_org):
    login_res = client.post("/api/v1/auth/login", json={"email": "admin@kaveri.org", "password": "AdminPass123!"})
    assert login_res.status_code == 200
    old_refresh = login_res.cookies.get("mc_refresh")
    csrf = login_res.cookies.get("mc_csrf")
    assert old_refresh and csrf

    # Valid refresh rotates cookie
    ref1 = client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf})
    assert ref1.status_code == 200
    new_csrf = ref1.cookies.get("mc_csrf") or csrf
    new_access = ref1.json()["access_token"]

    # Reusing the OLD refresh token revokes the entire session
    client.cookies.set("mc_refresh", old_refresh)
    replay = client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": new_csrf})
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "SESSION_REVOKED"

    # Existing access token from that revoked session is now rejected
    me = client.get("/api/v1/auth/me", headers=auth_headers(new_access))
    assert me.status_code == 401

    # Fresh login + logout revokes session
    login2 = client.post("/api/v1/auth/login", json={"email": "admin@kaveri.org", "password": "AdminPass123!"})
    tok2 = login2.json()["access_token"]
    csrf2 = login2.cookies.get("mc_csrf")
    out = client.post("/api/v1/auth/logout", headers={**auth_headers(tok2), "X-CSRF-Token": csrf2})
    assert out.status_code == 204
    assert client.get("/api/v1/auth/me", headers=auth_headers(tok2)).status_code == 401


def test_password_reset_flow_and_single_use(client, db, seeded_org):
    # Unknown email still returns 200 without leaking existence
    r_unk = client.post("/api/v1/auth/forgot-password", json={"email": "nobody@kaveri.org"})
    assert r_unk.status_code == 200

    r_ok = client.post("/api/v1/auth/forgot-password", json={"email": "op1@kaveri.org"})
    assert r_ok.status_code == 200

    # Read token written to dev outbox (in test env)
    outbox_file = Path(get_settings().DEV_OUTBOX_DIR) / "reset_op1_at_kaveri.org.txt"
    assert outbox_file.exists()
    text_body = outbox_file.read_text(encoding="utf-8")
    token = [line for line in text_body.splitlines() if "token=" in line][0].split("token=")[1].strip()

    # Verify DB stores only hash
    row = db.query(PasswordResetToken).filter(PasswordResetToken.user_id == seeded_org["op1"].id).first()
    assert row is not None
    assert row.token_hash == sha256_hex(token)

    reset_res = client.post("/api/v1/auth/reset-password", json={"token": token, "new_password": "NewOperPass99!"})
    assert reset_res.status_code == 200

    # Single-use: second attempt fails
    reuse = client.post("/api/v1/auth/reset-password", json={"token": token, "new_password": "AnotherPass99!"})
    assert reuse.status_code == 422

    # Old password fails, new password succeeds
    assert client.post("/api/v1/auth/login", json={"email": "op1@kaveri.org", "password": "OperPass123!"}).status_code == 401
    login_new = login_as(client, "op1@kaveri.org", "NewOperPass99!")
    assert login_new["user"]["email"] == "op1@kaveri.org"


def test_deactivated_account_and_role_restrictions(client, db, seeded_org):
    adm = login_as(client, "admin@kaveri.org", "AdminPass123!")
    op = login_as(client, "op1@kaveri.org", "OperPass123!")

    # Operator cannot hit admin endpoints
    assert client.post("/api/v1/users", json={
        "name": "Hack", "email": "h@k.org", "temporary_password": "Password123!"
    }, headers=auth_headers(op["access_token"])).status_code == 403

    # Deactivate op1
    deact = client.patch(
        f"/api/v1/users/{seeded_org['op1'].id}/status",
        json={"is_active": False},
        headers=auth_headers(adm["access_token"]),
    )
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False

    # Existing op1 token immediately fails, and login is blocked
    assert client.get("/api/v1/auth/me", headers=auth_headers(op["access_token"])).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "op1@kaveri.org", "password": "OperPass123!"}).status_code == 403
