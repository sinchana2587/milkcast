from __future__ import annotations

from tests.conftest import auth_headers, login_as


def test_centre_crud_validation_and_role_guard(client, seeded_org):
    adm = auth_headers(login_as(client, "admin@kaveri.org", "AdminPass123!")["access_token"])
    op1 = auth_headers(login_as(client, "op1@kaveri.org", "OperPass123!")["access_token"])

    # Create valid centre
    c = client.post(
        "/api/v1/centres",
        json={
            "centre_code": "C3",
            "name": "Centre Three",
            "location": "Maddur",
            "district": "Mandya",
            "state": "Karnataka",
            "installed_capacity_l": 3200,
        },
        headers=adm,
    )
    assert c.status_code == 201
    cid = c.json()["id"]

    # Reject invalid capacity
    bad_cap = client.post(
        "/api/v1/centres",
        json={"centre_code": "C4", "name": "Bad Cap", "installed_capacity_l": -100},
        headers=adm,
    )
    assert bad_cap.status_code == 422

    # Reject duplicate centre code
    dup = client.post(
        "/api/v1/centres",
        json={"centre_code": "C3", "name": "Dup", "installed_capacity_l": 1000},
        headers=adm,
    )
    assert dup.status_code == 409

    # Update centre
    upd = client.put(
        f"/api/v1/centres/{cid}",
        json={"centre_code": "C3", "name": "Centre Three Updated", "installed_capacity_l": 3500},
        headers=adm,
    )
    assert upd.status_code == 200
    assert upd.json()["name"] == "Centre Three Updated"

    # Operator cannot create/update/deactivate centres
    assert client.post("/api/v1/centres", json={"centre_code": "C9", "name": "X", "installed_capacity_l": 500}, headers=op1).status_code == 403
    assert client.put(f"/api/v1/centres/{cid}", json={"centre_code": "C3", "name": "X", "installed_capacity_l": 500}, headers=op1).status_code == 403
    assert client.patch(f"/api/v1/centres/{cid}/status", json={"is_active": False}, headers=op1).status_code == 403


def test_operator_creation_must_change_password_and_assignment(client, seeded_org):
    adm = auth_headers(login_as(client, "admin@kaveri.org", "AdminPass123!")["access_token"])

    u = client.post(
        "/api/v1/users",
        json={
            "name": "New Operator",
            "email": "newop@kaveri.org",
            "temporary_password": "TempPassword123",
            "centre_id": seeded_org["c1"].id,
        },
        headers=adm,
    )
    assert u.status_code == 201
    uid = u.json()["id"]
    assert u.json()["must_change_password"] is True

    # Must change temporary password before accessing operational routes
    op_login = login_as(client, "newop@kaveri.org", "TempPassword123")
    op_hdrs = auth_headers(op_login["access_token"])
    blocked = client.get("/api/v1/dashboard/overview", headers=op_hdrs)
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "PASSWORD_CHANGE_REQUIRED"

    changed = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "TempPassword123", "new_password": "StrongFinalPass99!"},
        headers=op_hdrs,
    )
    assert changed.status_code == 200
    new_hdrs = auth_headers(changed.json()["access_token"])
    assert client.get("/api/v1/dashboard/overview", headers=new_hdrs).status_code == 200

    # Admin reassigns centre
    reassigned = client.post(
        f"/api/v1/users/{uid}/assign-centre",
        json={"centre_id": seeded_org["c2"].id},
        headers=adm,
    )
    assert reassigned.status_code == 200
    assert reassigned.json()["centre_id"] == seeded_org["c2"].id
