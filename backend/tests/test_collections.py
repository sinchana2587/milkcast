from __future__ import annotations

from datetime import datetime, timedelta, timezone

from tests.conftest import auth_headers, login_as


def test_collection_entry_duplicate_validation_and_correction(client, seeded_org):
    adm = auth_headers(login_as(client, "admin@kaveri.org", "AdminPass123!")["access_token"])
    op1 = auth_headers(login_as(client, "op1@kaveri.org", "OperPass123!")["access_token"])
    today = datetime.now(timezone.utc).date()
    yesterday = today - timedelta(days=1)

    # Valid morning & evening collections by operator (centre_id derived from assignment)
    m = client.post(
        "/api/v1/collections",
        json={"collection_date": yesterday.isoformat(), "shift": "MORNING", "quantity_l": 850.5, "farmer_count": 62},
        headers=op1,
    )
    assert m.status_code == 201
    cid_rec = m.json()["id"]

    # Genuine zero collection is permitted
    e = client.post(
        "/api/v1/collections",
        json={"collection_date": yesterday.isoformat(), "shift": "EVENING", "quantity_l": 0, "notes": "Holiday closure"},
        headers=op1,
    )
    assert e.status_code == 201
    assert e.json()["quantity_l"] == 0.0

    # Duplicate rejected with 409 DUPLICATE_COLLECTION
    dup = client.post(
        "/api/v1/collections",
        json={"collection_date": yesterday.isoformat(), "shift": "MORNING", "quantity_l": 900},
        headers=op1,
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "DUPLICATE_COLLECTION"

    # Negative quantity rejected
    neg = client.post(
        "/api/v1/collections",
        json={"collection_date": today.isoformat(), "shift": "MORNING", "quantity_l": -5},
        headers=op1,
    )
    assert neg.status_code == 422

    # Invalid shift rejected
    bad_shift = client.post(
        "/api/v1/collections",
        json={"collection_date": today.isoformat(), "shift": "NIGHT", "quantity_l": 100},
        headers=op1,
    )
    assert bad_shift.status_code == 422

    # Future date rejected
    fut = client.post(
        "/api/v1/collections",
        json={"collection_date": (today + timedelta(days=2)).isoformat(), "shift": "MORNING", "quantity_l": 100},
        headers=op1,
    )
    assert fut.status_code == 422

    # Operator cannot submit for another centre
    cross = client.post(
        "/api/v1/collections",
        json={
            "centre_id": seeded_org["c2"].id,
            "collection_date": yesterday.isoformat(),
            "shift": "MORNING",
            "quantity_l": 400,
        },
        headers=op1,
    )
    assert cross.status_code == 403

    # Operator cannot directly overwrite via correction endpoint
    assert client.put(
        f"/api/v1/collections/{cid_rec}",
        json={"quantity_l": 910, "reason": "Typo fix"},
        headers=op1,
    ).status_code == 403

    # Admin corrects with audit reason and correction history is stored
    corr = client.put(
        f"/api/v1/collections/{cid_rec}",
        json={"quantity_l": 910.0, "farmer_count": 64, "notes": "Recounted cans", "reason": "Scale calibration adjustment"},
        headers=adm,
    )
    assert corr.status_code == 200
    detail = corr.json()
    assert detail["quantity_l"] == 910.0
    assert detail["correction_count"] == 1
    assert len(detail["corrections"]) == 1
    assert detail["corrections"][0]["previous_quantity_l"] == 850.5
    assert detail["corrections"][0]["new_quantity_l"] == 910.0

    # CSV export works
    csv_resp = client.get("/api/v1/collections/export", headers=adm)
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "Quantity (L)" in csv_resp.text
    assert "910.00" in csv_resp.text
