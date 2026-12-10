from __future__ import annotations

from datetime import datetime, timedelta, timezone

from tests.conftest import auth_headers, login_as


def test_procurement_manager_role_societies_and_csv_import(client, seeded_org):
    adm = auth_headers(login_as(client, "admin@kaveri.org", "AdminPass123!")["access_token"])
    op1 = auth_headers(login_as(client, "op1@kaveri.org", "OperPass123!")["access_token"])

    # Admin creates a Processing Plant and Village Society, and links Centre 1
    plant = client.post(
        "/api/v1/processing/plants",
        json={
            "plant_code": "KAV-PLANT-1",
            "name": "Kaveri Main Dairy",
            "daily_processing_capacity_l": 3000.0,
            "raw_milk_storage_capacity_l": 5000.0,
            "powder_conversion_ratio_pct": 10.0,
            "butter_conversion_ratio_pct": 4.0,
        },
        headers=adm,
    )
    assert plant.status_code == 201, plant.text
    plant_id = plant.json()["id"]

    soc = client.post(
        "/api/v1/societies",
        json={
            "society_code": "SOC-KAV-01",
            "name": "Mandya Producers Society",
            "district": "Mandya",
            "active_farmer_count": 250,
            "processing_plant_id": plant_id,
        },
        headers=adm,
    )
    assert soc.status_code == 201, soc.text
    soc_id = soc.json()["id"]

    # Operator cannot create societies or processing plants
    assert client.post(
        "/api/v1/societies",
        json={"society_code": "SOC-HACK", "name": "Unauth"},
        headers=op1,
    ).status_code == 403

    # Link C1 to society & plant
    upd = client.put(
        f"/api/v1/centres/{seeded_org['c1'].id}",
        json={
            "centre_code": "C1",
            "name": "Centre One",
            "society_id": soc_id,
            "processing_plant_id": plant_id,
            "installed_capacity_l": 2000.0,
        },
        headers=adm,
    )
    assert upd.status_code == 200
    assert upd.json()["society_id"] == soc_id

    # Admin creates a PROCUREMENT_MANAGER user
    mgr_create = client.post(
        "/api/v1/users",
        json={
            "name": "Union Manager",
            "email": "manager@kaveri.org",
            "temporary_password": "ManagerPass123!",
            "role": "PROCUREMENT_MANAGER",
        },
        headers=adm,
    )
    assert mgr_create.status_code == 201, mgr_create.text
    mgr_login = login_as(client, "manager@kaveri.org", "ManagerPass123!")
    assert mgr_login["user"]["must_change_password"] is True
    ch_pwd = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "ManagerPass123!", "new_password": "ManagerPass999!"},
        headers=auth_headers(mgr_login["access_token"]),
    )
    assert ch_pwd.status_code == 200
    mgr = auth_headers(ch_pwd.json()["access_token"])

    # Manager cannot create users or alter system settings, CAN access planning/reports
    assert client.post(
        "/api/v1/users",
        json={"name": "X", "email": "x@kaveri.org", "temporary_password": "Password123!"},
        headers=mgr,
    ).status_code == 403
    assert client.get("/api/v1/reports", headers=mgr).status_code == 200
    assert client.get("/api/v1/planning/surplus", headers=mgr).status_code == 200

    # Bulk CSV import by manager: 2 valid rows, 1 bad quantity, then duplicate skip test
    today = datetime.now(timezone.utc).date()
    d1 = (today - timedelta(days=2)).isoformat()
    csv_payload = (
        "centre_code,collection_date,shift,quantity_l,farmer_count,notes\n"
        f"C1,{d1},MORNING,720.5,48,Morning import\n"
        f"C1,{d1},EVENING,510.0,42,Evening import\n"
        f"C1,{d1},MORNING,-15,10,Negative invalid\n"
    )
    imp = client.post(
        "/api/v1/collections/import",
        json={"csv_text": csv_payload, "skip_duplicates": True},
        headers=mgr,
    )
    assert imp.status_code == 200, imp.text
    assert imp.json()["imported"] == 2
    assert len(imp.json()["errors"]) == 1

    # Re-importing skips existing records rather than overwriting
    imp2 = client.post(
        "/api/v1/collections/import",
        json={"csv_text": csv_payload, "skip_duplicates": True},
        headers=mgr,
    )
    assert imp2.status_code == 200
    assert imp2.json()["imported"] == 0
    assert imp2.json()["skipped_duplicates"] == 2


def test_seasonal_forecast_surplus_shortfall_tankers_and_inventory(client, db, seeded_org):
    adm = auth_headers(login_as(client, "admin@kaveri.org", "AdminPass123!")["access_token"])
    today = datetime.now(timezone.utc).date()
    tomorrow = today + timedelta(days=1)

    # Create 14 days of historical collections for C1 (~1500 L/day) + snapshot leaving 1000L headroom
    for d_back in range(14, 0, -1):
        c_date = (today - timedelta(days=d_back)).isoformat()
        client.post(
            "/api/v1/collections",
            json={"centre_id": seeded_org["c1"].id, "collection_date": c_date, "shift": "MORNING", "quantity_l": 900.0},
            headers=adm,
        )
        client.post(
            "/api/v1/collections",
            json={"centre_id": seeded_org["c1"].id, "collection_date": c_date, "shift": "EVENING", "quantity_l": 600.0},
            headers=adm,
        )

    client.post(
        "/api/v1/capacity/snapshot",
        json={"centre_id": seeded_org["c1"].id, "occupied_capacity_l": 1000.0, "unavailable_capacity_l": 0.0},
        headers=adm,
    )

    # Record monsoon rainfall spike & environmental fodder/lactation observation
    w = client.post(
        "/api/v1/environment/weather",
        json={
            "obs_date": (today - timedelta(days=1)).isoformat(),
            "record_kind": "OBSERVED",
            "temp_min_c": 22.0,
            "temp_max_c": 28.0,
            "temp_avg_c": 25.0,
            "rainfall_mm": 62.5,
            "humidity_pct": 85.0,
            "condition": "Heavy monsoon rain",
            "monsoon_status": "ACTIVE_MONSOON",
        },
        headers=adm,
    )
    assert w.status_code == 201

    # Invalid lactation > 100% must fail validation
    bad_env = client.post(
        "/api/v1/environment/observations",
        json={
            "obs_date": (today - timedelta(days=1)).isoformat(),
            "lactation_early_pct": 60.0,
            "lactation_mid_pct": 50.0,
        },
        headers=adm,
    )
    assert bad_env.status_code == 422

    env = client.post(
        "/api/v1/environment/observations",
        json={
            "obs_date": (today - timedelta(days=1)).isoformat(),
            "fodder_availability": "ADEQUATE",
            "fodder_quality": "GOOD",
            "herd_health_status": "NORMAL",
            "active_farmer_count": 120,
            "lactation_early_pct": 35.0,
            "lactation_mid_pct": 40.0,
            "lactation_late_pct": 15.0,
            "lactation_dry_pct": 10.0,
        },
        headers=adm,
    )
    assert env.status_code == 201

    env_overview = client.get("/api/v1/environment", headers=adm)
    assert env_overview.status_code == 200
    assert env_overview.json()["summary"]["turning_point_detected"] is True
    assert env_overview.json()["summary"]["observed_rainfall_7d_mm"] >= 62.5

    # Generate 7-day SEASONAL_MULTI_FACTOR forecasts
    gen = client.post(
        "/api/v1/forecasts/generate",
        json={
            "centre_ids": [seeded_org["c1"].id],
            "start_date": tomorrow.isoformat(),
            "horizon_days": 7,
            "method": "SEASONAL_MULTI_FACTOR",
        },
        headers=adm,
    )
    assert gen.status_code == 201, gen.text
    daily_fcs = [f for f in gen.json()["forecasts"] if f["shift"] == "DAILY"]
    assert len(daily_fcs) == 7
    assert daily_fcs[0]["predicted_litres"] > 1500.0  # monsoon + adequate fodder seasonal uplift
    assert "Milk collection is expected to" in daily_fcs[0]["explanation"]

    # Non-destructive monsoon simulation
    sim = client.post(
        "/api/v1/forecasts/simulate-monsoon",
        json={"horizon_days": 14, "simulated_7d_rainfall_mm": 110.0, "simulated_fodder_status": "ADEQUATE"},
        headers=adm,
    )
    assert sim.status_code == 200
    assert len(sim.json()["series"]) == 14

    # High powder stock + tanker fleet & assignment reduces uncovered overflow
    inv = client.post(
        "/api/v1/inventory",
        json={
            "record_date": today.isoformat(),
            "raw_milk_received_l": 1400.0,
            "raw_milk_processed_l": 1200.0,
            "raw_milk_pending_l": 200.0,
            "milk_powder_tonnes": 650.0,
            "butter_tonnes": 180.0,
        },
        headers=adm,
    )
    assert inv.status_code == 201

    surplus = client.get(f"/api/v1/planning/surplus?target_date={tomorrow.isoformat()}", headers=adm)
    assert surplus.status_code == 200
    s_data = surplus.json()
    assert s_data["powder_inventory_high"] is True
    assert s_data["chilling_overflow_l"] > 500.0
    assert any(r["category"] == "INVENTORY_CAUTION" for r in s_data["recommendations"])

    # Assign a tanker and verify uncovered excess drops
    tanker = client.post(
        "/api/v1/transport/tankers",
        json={"tanker_code": "T-01", "capacity_l": 1000.0},
        headers=adm,
    )
    assert tanker.status_code == 201
    req_before = client.get(f"/api/v1/transport/requirements?target_date={tomorrow.isoformat()}", headers=adm).json()
    assign = client.post(
        "/api/v1/transport/assignments",
        json={
            "tanker_id": tanker.json()["id"],
            "centre_id": seeded_org["c1"].id,
            "assignment_date": tomorrow.isoformat(),
            "planned_litres": 400.0,
        },
        headers=adm,
    )
    assert assign.status_code == 201
    req_after = client.get(f"/api/v1/transport/requirements?target_date={tomorrow.isoformat()}", headers=adm).json()
    assert req_after["total_uncovered_excess_l"] < req_before["total_uncovered_excess_l"]
    assert req_after["capacity_estimate_only"] is True

    # Supply commitment > predicted triggers shortfall detection
    client.post(
        "/api/v1/planning/commitments",
        json={"target_date": tomorrow.isoformat(), "committed_litres": 5000.0},
        headers=adm,
    )
    shortfall = client.get(f"/api/v1/planning/shortfall?target_date={tomorrow.isoformat()}", headers=adm).json()
    assert shortfall["potential_shortfall_l"] > 0

    # Competition reference context stays strictly labelled non-live
    ref = client.get("/api/v1/environment/reference-context", headers=adm)
    assert ref.status_code == 200
    assert "not live" in ref.json()["source_label"].lower()
