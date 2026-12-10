"""Development-only synthetic demonstration data seeder.

Creates a clearly labelled DEMONSTRATION DATA organization ('DEMO_SAHYADRI') with:
- 1 Union Administrator
- 3 Collection Centres with different installed capacities
- 3 Centre Operators
- 45 days of deterministic synthetic MORNING & EVENING collections
- Capacity snapshots (including a missing snapshot on one centre for data-quality demo)
- Chronological historical forecasts + 7-day forward forecasts
- Deterministic capacity & anomaly alerts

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
    Forecast,
    ForecastRun,
    MilkCollection,
    Organization,
    OrganizationSettings,
    Role,
    Shift,
    User,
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

    # Delete child tables in safe FK order
    db.execute(delete(Alert).where(Alert.organization_id == org.id))
    db.execute(delete(Forecast).where(Forecast.organization_id == org.id))
    db.execute(delete(ForecastRun).where(ForecastRun.organization_id == org.id))
    db.execute(delete(CapacitySnapshot).where(CapacitySnapshot.organization_id == org.id))
    db.execute(delete(MilkCollection).where(MilkCollection.organization_id == org.id))
    db.execute(delete(AuditLog).where(AuditLog.organization_id == org.id))
    db.execute(delete(User).where(User.organization_id == org.id))
    db.execute(delete(CollectionCentre).where(CollectionCentre.organization_id == org.id))
    db.execute(delete(Organization).where(Organization.id == org.id))
    db.commit()


def seed_demo(*, reset: bool = False) -> None:
    cfg = get_settings()
    if cfg.ENVIRONMENT == "production":
        raise RuntimeError("Demo seeding is strictly disabled when ENVIRONMENT=production.")

    admin_pw = os.environ.get("DEMO_ADMIN_PASSWORD", "MilkcastAdmin!2026")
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
            default_forecast_method="COMPARABLE_DAY_AVG",
            comparable_weeks=4,
            rolling_window_days=7,
            min_observations=3,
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
        db.add(admin)
        db.flush()

        centres_spec = [
            {
                "code": "MC-NORTH",
                "name": "North Valley Chilling Unit [DEMO]",
                "location": "Siddapur",
                "district": "Uttara Kannada",
                "state": "Karnataka",
                "capacity": 4500.0,
                "lat": 14.3442,
                "lon": 74.8921,
                "op_name": "Ramesh Gowda (Demo Operator)",
                "op_email": "operator.north@demo.milkcast.org",
                "base_m": 2050.0,
                "base_e": 1480.0,
                "occupied": 1350.0,
                "unavail": 250.0,  # available = 2900 L vs ~3500 L arrival -> OVER_CAPACITY
            },
            {
                "code": "MC-EAST",
                "name": "Eastern Ridge Collection Centre [DEMO]",
                "location": "Yellapur",
                "district": "Uttara Kannada",
                "state": "Karnataka",
                "capacity": 3800.0,
                "lat": 14.9629,
                "lon": 74.7124,
                "op_name": "Kavita Hegde (Demo Operator)",
                "op_email": "operator.east@demo.milkcast.org",
                "base_m": 1220.0,
                "base_e": 860.0,
                "occupied": 620.0,
                "unavail": 0.0,  # available = 3180 L vs ~2100 L arrival -> NORMAL
            },
            {
                "code": "MC-SOUTH",
                "name": "South Basin Dairy Point [DEMO]",
                "location": "Honnavar",
                "district": "Uttara Kannada",
                "state": "Karnataka",
                "capacity": 2800.0,
                "lat": 14.2798,
                "lon": 74.4439,
                "op_name": "Suresh Naik (Demo Operator)",
                "op_email": "operator.south@demo.milkcast.org",
                "base_m": 1020.0,
                "base_e": 740.0,
                "occupied": None,  # intentionally omitted so capacity-unavailable warning is demonstrated
                "unavail": None,
            },
        ]

        centres: list[CollectionCentre] = []
        operators: dict[int, User] = {}
        for spec in centres_spec:
            c = CollectionCentre(
                organization_id=org.id,
                centre_code=spec["code"],
                name=spec["name"],
                location=spec["location"],
                district=spec["district"],
                state=spec["state"],
                installed_capacity_l=spec["capacity"],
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

        # 45 days of deterministic synthetic collections ending yesterday (plus today's morning shift)
        today = local_today(org_settings.timezone)
        start_hist = today - timedelta(days=45)
        weekday_mult = {0: 0.96, 1: 0.99, 2: 1.07, 3: 1.01, 4: 0.98, 5: 1.04, 6: 1.10}

        latest_records: list[MilkCollection] = []
        for idx, (c, spec) in enumerate(zip(centres, centres_spec)):
            op = operators[c.id]
            for d_off in range(45):
                d = start_hist + timedelta(days=d_off)
                wd = d.weekday()
                # Deterministic pseudo-seasonal variation
                wave = 1.0 + 0.04 * math.sin((d_off + idx * 3) * 0.45)
                mult = weekday_mult[wd] * wave
                # Inject a deliberate high anomaly on MC-SOUTH 2 days ago to demonstrate anomaly detection
                if spec["code"] == "MC-SOUTH" and d == today - timedelta(days=2):
                    mult *= 1.48
                # Leave one intentional gap on MC-SOUTH 3 days ago evening to show missing-data handling
                m_qty = round(spec["base_m"] * mult, 1)
                e_qty = round(spec["base_e"] * mult, 1)

                rec_m = MilkCollection(
                    organization_id=org.id,
                    centre_id=c.id,
                    collection_date=d,
                    shift=Shift.MORNING.value,
                    quantity_l=m_qty,
                    farmer_count=int(m_qty / 14.5),
                    notes="DEMONSTRATION DATA - synthetic historical entry",
                    recorded_by=op.id,
                )
                db.add(rec_m)
                if not (spec["code"] == "MC-SOUTH" and d == today - timedelta(days=3)):
                    rec_e = MilkCollection(
                        organization_id=org.id,
                        centre_id=c.id,
                        collection_date=d,
                        shift=Shift.EVENING.value,
                        quantity_l=e_qty,
                        farmer_count=int(e_qty / 13.8),
                        notes="DEMONSTRATION DATA - synthetic historical entry",
                        recorded_by=op.id,
                    )
                    db.add(rec_e)
                    latest_records.append(rec_e)
                latest_records.append(rec_m)

            # Record today's morning shift for North & East (leaving South morning pending/missing if past cutoff)
            if spec["code"] in ("MC-NORTH", "MC-EAST"):
                m_today = round(spec["base_m"] * weekday_mult[today.weekday()], 1)
                rec_today = MilkCollection(
                    organization_id=org.id,
                    centre_id=c.id,
                    collection_date=today,
                    shift=Shift.MORNING.value,
                    quantity_l=m_today,
                    farmer_count=int(m_today / 14.5),
                    notes="DEMONSTRATION DATA - today morning intake",
                    recorded_by=op.id,
                )
                db.add(rec_today)

        db.flush()

        # Capacity snapshots over past 14 days for North & East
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
        db.flush()

        # Historical chronological forecasts (last 14 days) so performance charts & WAPE are populated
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

        # Forward 7-day forecast starting tomorrow
        tomorrow = today + timedelta(days=1)
        generate_forecasts(
            db,
            organization_id=org.id,
            centres=centres,
            start_date=tomorrow,
            horizon_days=7,
            method="COMPARABLE_DAY_AVG",
            org_settings=org_settings,
            user_id=admin.id,
            cutoff_date=today + timedelta(days=1),
            is_demo_backfill=False,
        )

        # Run deterministic anomaly checks on the South spike + capacity alerts for tomorrow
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
        # Mark one non-critical alert as ACKNOWLEDGED so both OPEN and ACKNOWLEDGED states are demonstrated
        for al in alerts:
            if al.type == "HIGH_FORECAST_UNCERTAINTY":
                al.status = AlertStatus.ACKNOWLEDGED.value
                al.acknowledged_at = now
                al.acknowledged_by = admin.id
                al.resolution_note = "Noted during daily demonstration review."
                break

        db.commit()
        print("Seeded DEMONSTRATION DATA organization:", org.name)
        print("  Admin login:    admin@demo.milkcast.org  / ", admin_pw)
        print("  Operator logins:")
        for spec in centres_spec:
            print(f"    {spec['code']:10s}  {spec['op_email']}  /  {operator_pw}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed development-only MILKCAST demonstration data.")
    parser.add_argument("--reset", action="store_true", help="Delete and re-create DEMO_SAHYADRI before seeding.")
    args = parser.parse_args()
    seed_demo(reset=args.reset)
