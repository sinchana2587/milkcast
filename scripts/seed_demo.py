"""Development-only synthetic demonstration data seeder.

Creates a clearly labelled DEMONSTRATION DATA organization ('DEMO_SAHYADRI') with:
- 1 Union Administrator + 1 Procurement Manager
- 2 Processing Plants + 3 Village Dairy Societies + 3 Collection Centres
- 3 Centre Operators
- 45 days of deterministic synthetic MORNING & EVENING collections with early-monsoon onset ramp
- Weather (OBSERVED + FORECAST), Fodder/Herd/Lactation observations
- Fleet Tankers, Inventory (including elevated milk-powder stock), and Supply Commitments
- 14-day backfilled forecasts + 14-day forward Seasonal Multi-Factor forecasts & deterministic alerts

NEVER runs when ENVIRONMENT=production and NEVER modifies non-demo organizations.
"""
from __future__ import annotations

import argparse
import math
import os
import sys
from datetime import timedelta
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import delete, select  # noqa: E402

from app.alerts.service import evaluate_capacity_and_forecast_alerts, evaluate_collection_anomalies  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.database.session import SessionLocal  # noqa: E402
from app.forecasting.engine import generate_forecasts  # noqa: E402
from app.models import (  # noqa: E402
    Alert,
    AlertStatus,
    AuditLog,
    CapacitySnapshot,
    CollectionCentre,
    EnvironmentalObservation,
    Forecast,
    ForecastRun,
    InventoryRecord,
    MilkCollection,
    Organization,
    OrganizationSettings,
    ProcessingPlant,
    Role,
    Shift,
    SupplyCommitment,
    TankerAssignment,
    TankerRecord,
    User,
    VillageSociety,
    WeatherObservation,
)
from app.security.crypto import hash_password  # noqa: E402
from app.utils.common import local_today, utcnow  # noqa: E402

DEMO_ORG_CODE = "DEMO_SAHYADRI"


def _delete_demo_org(db) -> None:
    org = db.scalar(select(Organization).where(Organization.code == DEMO_ORG_CODE))
    if not org:
        return
    if not org.is_demo:
        raise RuntimeError(f"Refusing to delete non-demo organization '{DEMO_ORG_CODE}'")

    for model in (
        Alert,
        TankerAssignment,
        TankerRecord,
        InventoryRecord,
        SupplyCommitment,
        EnvironmentalObservation,
        WeatherObservation,
        Forecast,
        ForecastRun,
        CapacitySnapshot,
        MilkCollection,
        AuditLog,
        User,
        CollectionCentre,
        VillageSociety,
        ProcessingPlant,
    ):
        db.execute(delete(model).where(model.organization_id == org.id))
    db.execute(delete(Organization).where(Organization.id == org.id))
    db.commit()


def seed_demo(*, reset: bool = False) -> None:
    cfg = get_settings()
    if cfg.ENVIRONMENT == "production":
        raise RuntimeError("Demo seeding is strictly disabled when ENVIRONMENT=production.")

    admin_pw = os.environ.get("DEMO_ADMIN_PASSWORD", "MilkcastAdmin!2026")
    manager_pw = os.environ.get("DEMO_MANAGER_PASSWORD", "MilkcastMgr!2026")
    operator_pw = os.environ.get("DEMO_OPERATOR_PASSWORD", "MilkcastOper!2026")

    with SessionLocal() as db:
        existing = db.scalar(select(Organization).where(Organization.code == DEMO_ORG_CODE))
        if existing:
            if not reset:
                print(f"Demo organization '{DEMO_ORG_CODE}' already exists (pass --reset to recreate).")
                return
            _delete_demo_org(db)
            print(f"Reset existing '{DEMO_ORG_CODE}' organization.")

        org = Organization(
            name="Sahyadri Dairy Cooperative (DEMONSTRATION DATA)",
            code=DEMO_ORG_CODE,
            contact_email="operations@demo.milkcast.org",
            contact_phone="+91-000-000-0100",
            address="Synthetic Demonstration Cooperative Union",
            is_demo=True,
        )
        db.add(org)
        db.flush()

        org_settings = OrganizationSettings(
            organization_id=org.id,
            timezone="Asia/Kolkata",
            date_format="DD-MM-YYYY",
            volume_unit="L",
            warning_threshold_pct=80.0,
            high_risk_threshold_pct=90.0,
            over_capacity_threshold_pct=100.0,
            capacity_basis="DAILY",
            capacity_snapshot_max_age_hours=24,
            default_forecast_method="SEASONAL_MULTI_FACTOR",
            comparable_weeks=4,
            rolling_window_days=7,
            min_observations=3,
            standard_tanker_capacity_l=4000.0,
            default_daily_commitment_l=6400.0,
            excess_powder_stock_tonnes=500.0,
            monsoon_rainfall_spike_mm=45.0,
            surplus_alert_threshold_l=500.0,
        )
        db.add(org_settings)
        db.flush()

        admin = User(
            organization_id=org.id,
            name="Ananya Rao (Demo Admin)",
            email="admin@demo.milkcast.org",
            phone="+91-90000-00001",
            password_hash=hash_password(admin_pw),
            role=Role.ADMIN.value,
            centre_id=None,
            is_active=True,
            must_change_password=False,
        )
        manager = User(
            organization_id=org.id,
            name="Vikram Kulkarni (Procurement Manager)",
            email="manager@demo.milkcast.org",
            phone="+91-90000-00002",
            password_hash=hash_password(manager_pw),
            role=Role.PROCUREMENT_MANAGER.value,
            centre_id=None,
            is_active=True,
            must_change_password=False,
        )
        db.add_all([admin, manager])
        db.flush()

        plant_central = ProcessingPlant(
            organization_id=org.id,
            plant_code="PLANT-CENTRAL",
            name="Sahyadri Central Dairy Plant [DEMO]",
            location="Sirsi Road",
            district="Uttara Kannada",
            daily_processing_capacity_l=8200.0,
            raw_milk_storage_capacity_l=12000.0,
            powder_conversion_ratio_pct=10.5,
            butter_conversion_ratio_pct=4.2,
            is_active=True,
        )
        plant_south = ProcessingPlant(
            organization_id=org.id,
            plant_code="PLANT-SOUTH",
            name="Coastal Chilling & Packing Plant [DEMO]",
            location="Kumta",
            district="Uttara Kannada",
            daily_processing_capacity_l=4500.0,
            raw_milk_storage_capacity_l=6000.0,
            is_active=True,
        )
        db.add_all([plant_central, plant_south])
        db.flush()

        soc_north = VillageSociety(
            organization_id=org.id,
            society_code="VS-SIDDAPUR",
            name="Siddapur Milk Producers Society [DEMO]",
            village="Siddapur",
            taluk="Siddapur",
            district="Uttara Kannada",
            state="Karnataka",
            active_farmer_count=420,
            daily_collection_limit_l=5000.0,
            route_name="Route-A (Ghat North)",
            processing_plant_id=plant_central.id,
        )
        soc_east = VillageSociety(
            organization_id=org.id,
            society_code="VS-YELLAPUR",
            name="Yellapur Ridge Society [DEMO]",
            village="Yellapur",
            taluk="Yellapur",
            district="Uttara Kannada",
            state="Karnataka",
            active_farmer_count=310,
            daily_collection_limit_l=4000.0,
            route_name="Route-B (East Plateau)",
            processing_plant_id=plant_central.id,
        )
        soc_south = VillageSociety(
            organization_id=org.id,
            society_code="VS-HONNAVAR",
            name="Honnavar Coastal Society [DEMO]",
            village="Honnavar",
            taluk="Honnavar",
            district="Uttara Kannada",
            state="Karnataka",
            active_farmer_count=265,
            daily_collection_limit_l=3200.0,
            route_name="Route-C (Coastal)",
            processing_plant_id=plant_south.id,
        )
        db.add_all([soc_north, soc_east, soc_south])
        db.flush()

        centres_spec = [
            {
                "code": "MC-NORTH",
                "name": "North Valley Chilling Unit [DEMO]",
                "society_id": soc_north.id,
                "plant_id": plant_central.id,
                "route": "Route-A (Ghat North)",
                "location": "Siddapur",
                "district": "Uttara Kannada",
                "state": "Karnataka",
                "capacity": 4500.0,
                "limit": 4400.0,
                "lat": 14.3442,
                "lon": 74.8921,
                "op_name": "Ramesh Gowda (Demo Operator)",
                "op_email": "operator.north@demo.milkcast.org",
                "base_m": 2050.0,
                "base_e": 1480.0,
                "occupied": 1350.0,
                "unavail": 250.0,
            },
            {
                "code": "MC-EAST",
                "name": "Eastern Ridge Collection Centre [DEMO]",
                "society_id": soc_east.id,
                "plant_id": plant_central.id,
                "route": "Route-B (East Plateau)",
                "location": "Yellapur",
                "district": "Uttara Kannada",
                "state": "Karnataka",
                "capacity": 3800.0,
                "limit": 3600.0,
                "lat": 14.9629,
                "lon": 74.7124,
                "op_name": "Kavita Hegde (Demo Operator)",
                "op_email": "operator.east@demo.milkcast.org",
                "base_m": 1220.0,
                "base_e": 860.0,
                "occupied": 620.0,
                "unavail": 0.0,
            },
            {
                "code": "MC-SOUTH",
                "name": "South Basin Dairy Point [DEMO]",
                "society_id": soc_south.id,
                "plant_id": plant_south.id,
                "route": "Route-C (Coastal)",
                "location": "Honnavar",
                "district": "Uttara Kannada",
                "state": "Karnataka",
                "capacity": 2800.0,
                "limit": 2600.0,
                "lat": 14.2798,
                "lon": 74.4439,
                "op_name": "Suresh Naik (Demo Operator)",
                "op_email": "operator.south@demo.milkcast.org",
                "base_m": 1020.0,
                "base_e": 740.0,
                "occupied": None,
                "unavail": None,
            },
        ]

        centres: list[CollectionCentre] = []
        operators: dict[int, User] = {}
        for spec in centres_spec:
            c = CollectionCentre(
                organization_id=org.id,
                society_id=spec["society_id"],
                processing_plant_id=spec["plant_id"],
                route_name=spec["route"],
                centre_code=spec["code"],
                name=spec["name"],
                location=spec["location"],
                district=spec["district"],
                state=spec["state"],
                installed_capacity_l=spec["capacity"],
                daily_collection_limit_l=spec["limit"],
                latitude=spec["lat"],
                longitude=spec["lon"],
                is_active=True,
            )
            db.add(c)
            db.flush()
            op = User(
                organization_id=org.id,
                name=spec["op_name"],
                email=spec["op_email"],
                password_hash=hash_password(operator_pw),
                role=Role.OPERATOR.value,
                centre_id=c.id,
                is_active=True,
                must_change_password=False,
            )
            db.add(op)
            db.flush()
            centres.append(c)
            operators[c.id] = op

        today = local_today(org_settings.timezone)
        start_hist = today - timedelta(days=45)
        weekday_mult = {0: 0.96, 1: 0.99, 2: 1.07, 3: 1.01, 4: 0.98, 5: 1.04, 6: 1.10}

        for idx, (c, spec) in enumerate(zip(centres, centres_spec)):
            op = operators[c.id]
            for d_off in range(45):
                d = start_hist + timedelta(days=d_off)
                wd = d.weekday()
                wave = 1.0 + 0.04 * math.sin((d_off + idx * 3) * 0.45)
                # Early monsoon transition ramp across trailing 10 days (+0% -> +18%)
                monsoon_ramp = 1.0 + max(0.0, (d_off - 34) * 0.018)
                mult = weekday_mult[wd] * wave * monsoon_ramp
                if spec["code"] == "MC-SOUTH" and d == today - timedelta(days=2):
                    mult *= 1.42
                m_qty = round(spec["base_m"] * mult, 1)
                e_qty = round(spec["base_e"] * mult, 1)

                db.add(
                    MilkCollection(
                        organization_id=org.id,
                        centre_id=c.id,
                        collection_date=d,
                        shift=Shift.MORNING.value,
                        quantity_l=m_qty,
                        farmer_count=int(m_qty / 14.5),
                        contributing_farmer_count=int(m_qty / 15.2),
                        fat_pct=4.3,
                        snf_pct=8.5,
                        notes="DEMONSTRATION DATA - synthetic historical entry",
                        recorded_by=op.id,
                    )
                )
                if not (spec["code"] == "MC-SOUTH" and d == today - timedelta(days=3)):
                    db.add(
                        MilkCollection(
                            organization_id=org.id,
                            centre_id=c.id,
                            collection_date=d,
                            shift=Shift.EVENING.value,
                            quantity_l=e_qty,
                            farmer_count=int(e_qty / 13.8),
                            contributing_farmer_count=int(e_qty / 14.5),
                            fat_pct=4.5,
                            snf_pct=8.6,
                            notes="DEMONSTRATION DATA - synthetic historical entry",
                            recorded_by=op.id,
                        )
                    )

            if spec["code"] in ("MC-NORTH", "MC-EAST"):
                m_today = round(spec["base_m"] * weekday_mult[today.weekday()] * 1.18, 1)
                db.add(
                    MilkCollection(
                        organization_id=org.id,
                        centre_id=c.id,
                        collection_date=today,
                        shift=Shift.MORNING.value,
                        quantity_l=m_today,
                        farmer_count=int(m_today / 14.5),
                        contributing_farmer_count=int(m_today / 15.2),
                        fat_pct=4.3,
                        snf_pct=8.5,
                        notes="DEMONSTRATION DATA - today morning intake",
                        recorded_by=op.id,
                    )
                )

        # Weather observations (30 days OBSERVED + 7 days FORECAST clearly tagged DEMO_SCENARIO)
        for offset in range(-29, 8):
            w_date = today + timedelta(days=offset)
            is_fc = offset > 0
            if offset < -10:
                rain = round(max(0.0, 2.0 + 1.5 * math.sin(offset)), 1)
                status_m = "PRE_MONSOON"
                cond = "Partly cloudy"
                t_max, t_min = 32.5, 22.8
                hum = 68.0
            else:
                rain = round(14.0 + (offset + 10) * 1.8 if offset <= 0 else 24.0 + 3.0 * math.sin(offset), 1)
                status_m = "ACTIVE_MONSOON" if offset >= -4 else "ONSET"
                cond = "Moderate to heavy monsoon rain"
                t_max, t_min = 27.4, 21.4
                hum = 86.0

            db.add(
                WeatherObservation(
                    organization_id=org.id,
                    centre_id=None,
                    obs_date=w_date,
                    record_kind="FORECAST" if is_fc else "OBSERVED",
                    source="DEMO_SCENARIO",
                    temp_min_c=t_min,
                    temp_max_c=t_max,
                    temp_avg_c=round((t_max + t_min) / 2.0, 1),
                    rainfall_mm=rain,
                    humidity_pct=hum,
                    condition=cond,
                    monsoon_status=status_m,
                    notes="DEMONSTRATION DATA - Early monsoon scenario rainfall trajectory",
                    recorded_by=admin.id,
                )
            )

        # Environmental observation: adequate green fodder & normal herd health as monsoon activates
        db.add(
            EnvironmentalObservation(
                organization_id=org.id,
                obs_date=today - timedelta(days=1),
                source="DEMO_SCENARIO",
                fodder_availability="ADEQUATE",
                fodder_quality="GOOD",
                green_fodder_status="Abundant fresh monsoon pasture",
                dry_fodder_status="Adequate union reserve",
                feed_price_index=104.0,
                herd_health_status="NORMAL",
                heat_stress_index=74.5,
                productive_animals_delta_pct=6.5,
                active_farmer_count=995,
                lactation_early_pct=34.0,
                lactation_mid_pct=38.0,
                lactation_late_pct=18.0,
                lactation_dry_pct=10.0,
                notes="DEMONSTRATION DATA - Monsoon green-fodder flush observation",
                recorded_by=manager.id,
            )
        )

        # Capacity snapshots
        now = utcnow()
        for c, spec in zip(centres, centres_spec):
            if spec["occupied"] is None:
                continue
            for days_back in (14, 7, 3, 1, 0):
                occ = round(spec["occupied"] * (0.92 + 0.02 * (4 - days_back)), 1)
                unav = spec["unavail"]
                avail = round(spec["capacity"] - occ - unav, 1)
                db.add(
                    CapacitySnapshot(
                        organization_id=org.id,
                        centre_id=c.id,
                        snapshot_time=now - timedelta(days=days_back, hours=2 if days_back == 0 else 6),
                        installed_capacity_l=spec["capacity"],
                        occupied_capacity_l=occ,
                        unavailable_capacity_l=unav,
                        available_capacity_l=avail,
                        notes="DEMONSTRATION DATA - synthetic tank snapshot",
                        recorded_by=operators[c.id].id,
                    )
                )

        # Tanker Fleet, Assignments, Plant Inventory & Supply Commitment
        tnk1 = TankerRecord(
            organization_id=org.id,
            tanker_code="TNK-SHY-01",
            registration_no="KA-31-M-4012",
            capacity_l=4000.0,
            status="AVAILABLE",
            home_location="Sirsi Central Plant",
            cost_per_trip=4500.0,
        )
        tnk2 = TankerRecord(
            organization_id=org.id,
            tanker_code="TNK-SHY-02",
            registration_no="KA-31-M-4088",
            capacity_l=3000.0,
            status="ASSIGNED",
            home_location="Siddapur Hub",
            cost_per_trip=3800.0,
        )
        db.add_all([tnk1, tnk2])
        db.flush()

        tomorrow = today + timedelta(days=1)
        db.add(
            TankerAssignment(
                organization_id=org.id,
                tanker_id=tnk2.id,
                centre_id=centres[0].id,
                processing_plant_id=plant_central.id,
                assignment_date=tomorrow,
                planned_litres=800.0,
                status="PLANNED",
                is_hired_estimate=False,
                estimated_cost=3800.0,
                notes="DEMONSTRATION DATA - Pre-scheduled North Valley evacuation load",
                created_by=manager.id,
            )
        )
        db.add(
            InventoryRecord(
                organization_id=org.id,
                processing_plant_id=plant_central.id,
                record_date=today,
                raw_milk_received_l=6800.0,
                raw_milk_processed_l=5900.0,
                raw_milk_pending_l=900.0,
                milk_powder_tonnes=620.0,  # Above 500 t threshold to trigger high-powder caution
                butter_tonnes=245.0,
                powder_sales_tonnes=14.0,
                butter_sales_tonnes=6.5,
                source="DEMO_SCENARIO",
                notes="DEMONSTRATION DATA - Elevated skim milk powder reserve",
                recorded_by=manager.id,
            )
        )
        db.add(
            SupplyCommitment(
                organization_id=org.id,
                target_date=tomorrow,
                commitment_type="LIQUID_SALES",
                committed_litres=6400.0,
                notes="DEMONSTRATION DATA - Daily liquid milk & institutional demand commitment",
                created_by=manager.id,
            )
        )
        db.flush()

        # Backfilled forecasts (last 14 days) + 14-day Seasonal Multi-Factor forecast
        for back in range(14, 0, -1):
            t_day = today - timedelta(days=back)
            generate_forecasts(
                db,
                organization_id=org.id,
                centres=centres,
                start_date=t_day,
                horizon_days=1,
                method="COMPARABLE_DAY_AVG",
                org_settings=org_settings,
                user_id=admin.id,
                cutoff_date=t_day,
                is_demo_backfill=True,
            )

        generate_forecasts(
            db,
            organization_id=org.id,
            centres=centres,
            start_date=tomorrow,
            horizon_days=14,
            method="SEASONAL_MULTI_FACTOR",
            org_settings=org_settings,
            user_id=manager.id,
            cutoff_date=today + timedelta(days=1),
            is_demo_backfill=False,
        )

        south_spike = db.scalar(
            select(MilkCollection).where(
                MilkCollection.centre_id == centres[2].id,
                MilkCollection.collection_date == today - timedelta(days=2),
                MilkCollection.shift == Shift.MORNING.value,
            )
        )
        if south_spike:
            evaluate_collection_anomalies(db, collection=south_spike, org_settings=org_settings)

        alerts, _, _ = evaluate_capacity_and_forecast_alerts(
            db,
            organization_id=org.id,
            centres=centres,
            target_date=tomorrow,
            org_settings=org_settings,
        )
        for al in alerts:
            if al.type == "HIGH_FORECAST_UNCERTAINTY":
                al.status = AlertStatus.ACKNOWLEDGED.value
                al.acknowledged_at = now
                al.acknowledged_by = manager.id
                al.resolution_note = "Noted during seasonal procurement review."
                break

        db.commit()
        print("Seeded DEMONSTRATION DATA organization:", org.name)
        print("  Admin login:   admin@demo.milkcast.org   / ", admin_pw)
        print("  Manager login: manager@demo.milkcast.org / ", manager_pw)
        print("  Operator logins:")
        for spec in centres_spec:
            print(f"    {spec['code']:10s}  {spec['op_email']}  /  {operator_pw}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed development-only MILKCAST demonstration data.")
    parser.add_argument("--reset", action="store_true", help="Delete and re-create DEMO_SAHYADRI before seeding.")
    args = parser.parse_args()
    seed_demo(reset=args.reset)
