from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.models import Forecast, ForecastShift
from tests.conftest import auth_headers, login_as


def _insert_tomorrow_forecast(db, seeded_org, centre_key: str, predicted_l: float):
    tomorrow = datetime.now(timezone.utc).date() + timedelta(days=1)
    f = Forecast(
        organization_id=seeded_org["org"].id,
        centre_id=seeded_org[centre_key].id,
        target_date=tomorrow,
        shift=ForecastShift.DAILY.value,
        predicted_litres=predicted_l,
        model_name="COMPARABLE_DAY_AVG",
        model_version="1.0",
        is_fallback=False,
        data_sufficiency="SUFFICIENT",
        observations_used=4,
        history_cutoff_date=tomorrow,
    )
    db.add(f)
    db.commit()
    return tomorrow


def test_capacity_classifications_and_missing_zero_handling(client, db, seeded_org):
    adm = auth_headers(login_as(client, "admin@kaveri.org", "AdminPass123!")["access_token"])
    tomorrow = _insert_tomorrow_forecast(db, seeded_org, "c1", 900.0)
    _insert_tomorrow_forecast(db, seeded_org, "c2", 1200.0)

    # Without snapshot -> MISSING / UNKNOWN (never treated as zero occupied)
    cap_missing = client.get(f"/api/v1/centres/{seeded_org['c1'].id}/capacity?target_date={tomorrow.isoformat()}", headers=adm)
    assert cap_missing.status_code == 200
    assert cap_missing.json()["snapshot_status"] == "MISSING"
    assert cap_missing.json()["risk_level"] == "UNKNOWN"
    assert cap_missing.json()["available_capacity_l"] is None

    # Negative capacity rejected
    bad = client.post(
        "/api/v1/capacity/snapshot",
        json={"centre_id": seeded_org["c1"].id, "occupied_capacity_l": -10, "unavailable_capacity_l": 0},
        headers=adm,
    )
    assert bad.status_code == 422

    # Occupied + unavailable > installed rejected
    over = client.post(
        "/api/v1/capacity/snapshot",
        json={"centre_id": seeded_org["c1"].id, "occupied_capacity_l": 1900, "unavailable_capacity_l": 200},
        headers=adm,
    )
    assert over.status_code == 422

    # 1. NORMAL (< 80%): installed 2000, occupied 500, unavailable 0 -> avail 1500, pred 900 -> 60%
    s1 = client.post(
        "/api/v1/capacity/snapshot",
        json={"centre_id": seeded_org["c1"].id, "occupied_capacity_l": 500, "unavailable_capacity_l": 0},
        headers=adm,
    )
    assert s1.status_code == 201
    assert s1.json()["available_capacity_l"] == 1500.0
    assert client.get(f"/api/v1/centres/{seeded_org['c1'].id}/capacity", headers=adm).json()["risk_level"] == "NORMAL"

    # 2. WARNING (80% to < 90%): avail 1100 -> 900/1100 = 81.82%
    client.post(
        "/api/v1/capacity/snapshot",
        json={"centre_id": seeded_org["c1"].id, "occupied_capacity_l": 900, "unavailable_capacity_l": 0},
        headers=adm,
    )
    assert client.get(f"/api/v1/centres/{seeded_org['c1'].id}/capacity", headers=adm).json()["risk_level"] == "WARNING"

    # 3. HIGH_RISK (90% to 100%): avail 950 -> 900/950 = 94.74%
    client.post(
        "/api/v1/capacity/snapshot",
        json={"centre_id": seeded_org["c1"].id, "occupied_capacity_l": 1050, "unavailable_capacity_l": 0},
        headers=adm,
    )
    assert client.get(f"/api/v1/centres/{seeded_org['c1'].id}/capacity", headers=adm).json()["risk_level"] == "HIGH_RISK"

    # 4. OVER_CAPACITY (> 100%): avail 700 -> 900/700 = 128.57%, excess = 200
    client.post(
        "/api/v1/capacity/snapshot",
        json={"centre_id": seeded_org["c1"].id, "occupied_capacity_l": 1300, "unavailable_capacity_l": 0},
        headers=adm,
    )
    c_over = client.get(f"/api/v1/centres/{seeded_org['c1'].id}/capacity", headers=adm).json()
    assert c_over["risk_level"] == "OVER_CAPACITY"
    assert c_over["excess_l"] == 200.0

    # 5. Zero available capacity handled without ZeroDivisionError
    client.post(
        "/api/v1/capacity/snapshot",
        json={"centre_id": seeded_org["c1"].id, "occupied_capacity_l": 2000, "unavailable_capacity_l": 0},
        headers=adm,
    )
    c_zero = client.get(f"/api/v1/centres/{seeded_org['c1'].id}/capacity", headers=adm).json()
    assert c_zero["available_capacity_l"] == 0.0
    assert c_zero["utilization_pct"] is None
    assert c_zero["risk_level"] == "OVER_CAPACITY"
    assert c_zero["excess_l"] == 900.0


def test_alert_generation_deduplication_and_workflow(client, db, seeded_org):
    adm = auth_headers(login_as(client, "admin@kaveri.org", "AdminPass123!")["access_token"])
    op1 = auth_headers(login_as(client, "op1@kaveri.org", "OperPass123!")["access_token"])
    tomorrow = _insert_tomorrow_forecast(db, seeded_org, "c1", 1200.0)

    # Snapshot leaving 1000L available -> OVER_CAPACITY (120%)
    client.post(
        "/api/v1/capacity/snapshot",
        json={"centre_id": seeded_org["c1"].id, "occupied_capacity_l": 1000, "unavailable_capacity_l": 0},
        headers=adm,
    )
    ev1 = client.post("/api/v1/alerts/evaluate", json={"target_date": tomorrow.isoformat()}, headers=adm)
    assert ev1.status_code == 200
    over_alerts = [a for a in client.get("/api/v1/alerts?type=OVER_CAPACITY_RISK", headers=adm).json()["items"]]
    assert len(over_alerts) == 1
    alert_id = over_alerts[0]["id"]

    # Re-evaluating must NOT create a duplicate active alert; occurrence_count increments instead
    ev2 = client.post("/api/v1/alerts/evaluate", json={"target_date": tomorrow.isoformat()}, headers=adm)
    assert ev2.status_code == 200
    over_alerts_2 = client.get("/api/v1/alerts?type=OVER_CAPACITY_RISK", headers=adm).json()["items"]
    assert len(over_alerts_2) == 1
    assert over_alerts_2[0]["occurrence_count"] >= 2

    # Operator cannot acknowledge or resolve alerts
    assert client.patch(f"/api/v1/alerts/{alert_id}", json={"status": "ACKNOWLEDGED"}, headers=op1).status_code == 403

    # Admin acknowledges then resolves
    ack = client.patch(f"/api/v1/alerts/{alert_id}", json={"status": "ACKNOWLEDGED", "note": "Tanker standby"}, headers=adm)
    assert ack.status_code == 200
    assert ack.json()["status"] == "ACKNOWLEDGED"

    res = client.patch(f"/api/v1/alerts/{alert_id}", json={"status": "RESOLVED", "note": "Diverted 300L"}, headers=adm)
    assert res.status_code == 200
    assert res.json()["status"] == "RESOLVED"
