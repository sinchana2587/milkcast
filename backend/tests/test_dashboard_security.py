from __future__ import annotations

from datetime import datetime, timezone

from app.models import CollectionCentre, Organization, OrganizationSettings, Role, User
from app.security.crypto import hash_password
from tests.conftest import auth_headers, login_as


def test_dashboard_empty_and_populated_aggregates(client, seeded_org):
    adm = auth_headers(login_as(client, "admin@kaveri.org", "AdminPass123!")["access_token"])

    # Empty collections state
    empty_ov = client.get("/api/v1/dashboard/overview", headers=adm)
    assert empty_ov.status_code == 200
    kpis = empty_ov.json()["kpis"]
    assert kpis["total_centres"] == 2
    assert kpis["today_collection_l"] == 0.0
    assert kpis["forecast_wape_pct"] is None
    assert kpis["centres_missing_capacity"] == 2

    # Add today's collection on c1 & c2 and verify aggregates
    today = datetime.now(timezone.utc).date().isoformat()
    client.post(
        "/api/v1/collections",
        json={"centre_id": seeded_org["c1"].id, "collection_date": today, "shift": "MORNING", "quantity_l": 450},
        headers=adm,
    )
    client.post(
        "/api/v1/collections",
        json={"centre_id": seeded_org["c2"].id, "collection_date": today, "shift": "EVENING", "quantity_l": 350},
        headers=adm,
    )

    ov = client.get("/api/v1/dashboard/overview", headers=adm).json()
    assert ov["kpis"]["today_collection_l"] == 800.0
    assert ov["kpis"]["today_morning_l"] == 450.0
    assert ov["kpis"]["today_evening_l"] == 350.0

    # Reports + CSV export
    rep = client.get("/api/v1/reports/daily-procurement", headers=adm)
    assert rep.status_code == 200
    assert rep.json()["totals"]["total_l"] == 800.0

    rep_csv = client.get("/api/v1/reports/daily-procurement/export", headers=adm)
    assert rep_csv.status_code == 200
    assert "800.00" in rep_csv.text


def test_multi_tenant_and_cross_centre_isolation(client, db, seeded_org):
    # Create a second independent organization
    org2 = Organization(name="Nandini Other Union", code="NANDINI2", is_demo=False)
    db.add(org2)
    db.flush()
    db.add(OrganizationSettings(organization_id=org2.id, timezone="UTC"))
    c_other = CollectionCentre(
        organization_id=org2.id, centre_code="O1", name="Other Org Centre", installed_capacity_l=1000
    )
    db.add(c_other)
    db.flush()
    admin2 = User(
        organization_id=org2.id,
        name="Other Admin",
        email="admin@nandini2.org",
        password_hash=hash_password("OtherAdmin123!"),
        role=Role.ADMIN.value,
        is_active=True,
    )
    db.add(admin2)
    db.commit()

    adm1 = auth_headers(login_as(client, "admin@kaveri.org", "AdminPass123!")["access_token"])
    op1 = auth_headers(login_as(client, "op1@kaveri.org", "OperPass123!")["access_token"])
    adm2 = auth_headers(login_as(client, "admin@nandini2.org", "OtherAdmin123!")["access_token"])

    # Create collection in org1 c2
    col_c2 = client.post(
        "/api/v1/collections",
        json={"centre_id": seeded_org["c2"].id, "collection_date": datetime.now(timezone.utc).date().isoformat(), "shift": "MORNING", "quantity_l": 333},
        headers=adm1,
    ).json()

    # Operator 1 (assigned to c1) cannot read c2 centre, c2 collection, c2 forecast, c2 capacity, or org reports
    assert client.get(f"/api/v1/centres/{seeded_org['c2'].id}", headers=op1).status_code == 403
    assert client.get(f"/api/v1/collections/{col_c2['id']}", headers=op1).status_code == 403
    assert client.get(f"/api/v1/collections?centre_id={seeded_org['c2'].id}", headers=op1).status_code == 403
    assert client.get(f"/api/v1/centres/{seeded_org['c2'].id}/capacity", headers=op1).status_code == 403
    assert client.get("/api/v1/reports/daily-procurement", headers=op1).status_code == 403
    assert client.get("/api/v1/reports/daily-procurement/export", headers=op1).status_code == 403
    assert client.get("/api/v1/audit-logs", headers=op1).status_code == 403

    # Operator CSV export only contains c1 (must NOT include c2's 333L)
    op_csv = client.get("/api/v1/collections/export", headers=op1)
    assert op_csv.status_code == 200
    assert "333.00" not in op_csv.text

    # Organization 2 admin cannot see Organization 1 centres, collections, or users
    assert client.get(f"/api/v1/centres/{seeded_org['c1'].id}", headers=adm2).status_code == 404
    assert client.get(f"/api/v1/collections/{col_c2['id']}", headers=adm2).status_code == 404
    assert client.get(f"/api/v1/users/{seeded_org['op1'].id}", headers=adm2).status_code == 404
    assert client.get("/api/v1/centres", headers=adm2).json()["total"] == 1
