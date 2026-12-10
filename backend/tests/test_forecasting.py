from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from app.forecasting.engine import forecast_from_history
from app.models import MilkCollection, Shift
from tests.conftest import auth_headers, login_as


def test_comparable_day_average_exact_math_and_missing_vs_zero():
    target = date(2026, 12, 9)  # Wednesday
    # 4 previous Wednesdays: 800, 850, 900, 850 -> mean = 850
    history = [
        (date(2026, 11, 11), 800.0),
        (date(2026, 11, 18), 850.0),
        (date(2026, 11, 25), 900.0),
        (date(2026, 12, 2), 850.0),
    ]
    res, err = forecast_from_history(
        history,
        target_date=target,
        method="COMPARABLE_DAY_AVG",
        comparable_weeks=4,
        rolling_window_days=7,
        min_observations=3,
    )
    assert err is None and res is not None
    assert res.predicted == 850.0
    assert res.is_fallback is False
    assert res.data_sufficiency == "SUFFICIENT"
    assert res.lower is not None and res.upper is not None

    # Genuine zero IS included (not ignored); missing dates are absent
    history_with_zero = [
        (date(2026, 11, 18), 800.0),
        (date(2026, 11, 25), 0.0),
        (date(2026, 12, 2), 1000.0),
    ]
    res_z, _ = forecast_from_history(
        history_with_zero,
        target_date=target,
        method="COMPARABLE_DAY_AVG",
        comparable_weeks=4,
        rolling_window_days=7,
        min_observations=3,
    )
    assert res_z is not None
    assert res_z.predicted == 600.0  # (800 + 0 + 1000) / 3
    assert res_z.observations_used == 3

    # Insufficient comparable weekdays falls back cleanly without fabricated interval bounds
    sparse = [(date(2026, 12, 2), 850.0), (date(2026, 12, 7), 750.0), (date(2026, 12, 8), 800.0)]
    res_fb, _ = forecast_from_history(
        sparse,
        target_date=target,
        method="COMPARABLE_DAY_AVG",
        comparable_weeks=4,
        rolling_window_days=7,
        min_observations=3,
    )
    assert res_fb is not None
    assert res_fb.is_fallback is True
    assert res_fb.lower is None and res_fb.upper is None


def test_forecast_generation_persistence_and_chronological_evaluation(client, db, seeded_org):
    adm = auth_headers(login_as(client, "admin@kaveri.org", "AdminPass123!")["access_token"])
    today = datetime.now(timezone.utc).date()

    # Seed 28 days of history for c1 only (leave c2 empty to verify insufficient-data skipping)
    for back in range(28, 0, -1):
        d = today - timedelta(days=back)
        db.add(
            MilkCollection(
                organization_id=seeded_org["org"].id,
                centre_id=seeded_org["c1"].id,
                collection_date=d,
                shift=Shift.MORNING.value,
                quantity_l=600.0 + (d.weekday() * 20),
                recorded_by=seeded_org["op1"].id,
            )
        )
        db.add(
            MilkCollection(
                organization_id=seeded_org["org"].id,
                centre_id=seeded_org["c1"].id,
                collection_date=d,
                shift=Shift.EVENING.value,
                quantity_l=400.0 + (d.weekday() * 10),
                recorded_by=seeded_org["op1"].id,
            )
        )
    db.commit()

    tomorrow = today + timedelta(days=1)
    gen = client.post(
        "/api/v1/forecasts/generate",
        json={"start_date": tomorrow.isoformat(), "horizon_days": 3, "method": "COMPARABLE_DAY_AVG"},
        headers=adm,
    )
    assert gen.status_code == 201, gen.text
    payload = gen.json()
    # c1 produces MORNING + EVENING + DAILY for 3 days = 9 forecasts; c2 skipped for 3*2=6 shift slots
    assert len(payload["forecasts"]) == 9
    assert len(payload["skipped"]) == 6

    # Persisted retrieval
    listed = client.get(f"/api/v1/forecasts?centre_id={seeded_org['c1'].id}&shift=DAILY", headers=adm)
    assert listed.status_code == 200
    assert listed.json()["total"] == 3

    # Chronological evaluation across last 7 days including Random Forest
    eval_res = client.post(
        "/api/v1/forecasts/evaluate",
        json={
            "start_date": (today - timedelta(days=7)).isoformat(),
            "end_date": (today - timedelta(days=1)).isoformat(),
            "centre_ids": [seeded_org["c1"].id],
            "methods": ["COMPARABLE_DAY_AVG", "ROLLING_AVG", "WEEKDAY_ADJUSTED_ROLLING", "RANDOM_FOREST"],
        },
        headers=adm,
    )
    assert eval_res.status_code == 200, eval_res.text
    models_evaluated = {r["model_name"]: r for r in eval_res.json()["results"]}
    assert "COMPARABLE_DAY_AVG" in models_evaluated
    assert "RANDOM_FOREST" in models_evaluated
    assert models_evaluated["COMPARABLE_DAY_AVG"]["mae"] >= 0
    assert models_evaluated["COMPARABLE_DAY_AVG"]["wape"] >= 0
