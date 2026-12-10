from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.models import MilkCollection, Shift
from tests.conftest import auth_headers, login_as


def test_settings_update_and_validation(client, seeded_org):
    adm = auth_headers(login_as(client, "admin@kaveri.org", "AdminPass123!")["access_token"])
    op1 = auth_headers(login_as(client, "op1@kaveri.org", "OperPass123!")["access_token"])

    cur = client.get("/api/v1/settings", headers=adm)
    assert cur.status_code == 200
    data = cur.json()

    # Operator can read settings but cannot update
    assert client.get("/api/v1/settings", headers=op1).status_code == 200
    payload = {
        "organization_name": "Kaveri Cooperative Union",
        "contact_email": "ops@kaveri.org",
        "contact_phone": "+91-80-22220000",
        "address": "Mandya, Karnataka",
        "timezone": "Asia/Kolkata",
        "date_format": "DD-MM-YYYY",
        "volume_unit": "L",
        "warning_threshold_pct": 75.0,
        "high_risk_threshold_pct": 88.0,
        "over_capacity_threshold_pct": 100.0,
        "capacity_basis": "DAILY",
        "capacity_snapshot_max_age_hours": 12,
        "default_forecast_method": "WEEKDAY_ADJUSTED_ROLLING",
        "comparable_weeks": 4,
        "rolling_window_days": 7,
        "min_observations": 3,
        "uncertainty_cv_pct": 20.0,
        "anomaly_increase_pct": 25.0,
        "anomaly_decrease_pct": 25.0,
        "trend_window_days": 7,
        "trend_change_pct": 15.0,
        "morning_cutoff_hour": 11,
        "evening_cutoff_hour": 21,
        "operator_backdate_days": 5,
        "missing_lookback_days": 2,
    }
    assert client.put("/api/v1/settings", json=payload, headers=op1).status_code == 403

    # Invalid ordering rejected (warning >= high_risk)
    bad = dict(payload, warning_threshold_pct=92.0)
    assert client.put("/api/v1/settings", json=bad, headers=adm).status_code == 422

    # Valid update persists and generates audit log
    upd = client.put("/api/v1/settings", json=payload, headers=adm)
    assert upd.status_code == 200
    assert upd.json()["warning_threshold_pct"] == 75.0
    assert upd.json()["organization"]["name"] == "Kaveri Cooperative Union"

    logs = client.get("/api/v1/audit-logs?action=SETTINGS_UPDATED", headers=adm)
    assert logs.status_code == 200
    assert logs.json()["total"] == 1


def test_collection_anomaly_detection_and_all_reports(client, db, seeded_org):
    adm = auth_headers(login_as(client, "admin@kaveri.org", "AdminPass123!")["access_token"])
    today = datetime.now(timezone.utc).date()

    # Seed 4 prior comparable weekdays at ~500 L
    for w in range(1, 5):
        d = today - timedelta(days=7 * w)
        db.add(
            MilkCollection(
                organization_id=seeded_org["org"].id,
                centre_id=seeded_org["c1"].id,
                collection_date=d,
                shift=Shift.MORNING.value,
                quantity_l=500.0,
                recorded_by=seeded_org["op1"].id,
            )
        )
    db.commit()

    # Submit today at 800 L (+60% spike) -> should generate UNUSUAL_INCREASE alert
    rec = client.post(
        "/api/v1/collections",
        json={"centre_id": seeded_org["c1"].id, "collection_date": today.isoformat(), "shift": "MORNING", "quantity_l": 800.0},
        headers=adm,
    )
    assert rec.status_code == 201
    alerts = client.get("/api/v1/alerts?type=UNUSUAL_INCREASE", headers=adm).json()["items"]
    assert len(alerts) == 1
    assert "not a confirmed incident" in alerts[0]["message"].lower()

    # All 13 catalog reports & CSV exports respond 200 for ADMIN
    catalog = client.get("/api/v1/reports", headers=adm).json()
    assert len(catalog) == 13
    for item in catalog:
        r = client.get(f"/api/v1/reports/{item['type']}", headers=adm)
        assert r.status_code == 200, item["type"]
        csv_r = client.get(f"/api/v1/reports/{item['type']}/export", headers=adm)
        assert csv_r.status_code == 200, item["type"]
        assert "text/csv" in csv_r.headers["content-type"]
