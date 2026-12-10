"""Operational planning services: Surplus & Shortfall, Tanker Evacuation & Processing/Inventory.

All calculations are transparent, use persisted union records, never fabricate
conversion rates or confirmed bookings, and flag excess finished-product stock
before recommending powder or butter conversion.
"""
from __future__ import annotations

from datetime import date
import math

from sqlalchemy import desc, select
from sqlalchemy.orm import Session, joinedload

from app.capacity.service import evaluate_centre_capacity
from app.models import (
    CollectionCentre,
    InventoryRecord,
    OrganizationSettings,
    ProcessingPlant,
    SupplyCommitment,
    TankerAssignment,
    TankerRecord,
    VillageSociety,
)
from app.utils.common import round_or_none, utcnow


def compute_processing_inventory_overview(
    db: Session,
    *,
    organization_id: int,
    target_date: date,
    org_settings: OrganizationSettings,
    predicted_union_l: float | None = None,
) -> dict:
    """Evaluates processing plant capacity, pending raw milk and powder/butter inventory."""
    plants = list(
        db.scalars(
            select(ProcessingPlant)
            .where(ProcessingPlant.organization_id == organization_id, ProcessingPlant.is_active.is_(True))
            .order_by(ProcessingPlant.name)
        ).all()
    )
    inv_rows = list(
        db.scalars(
            select(InventoryRecord)
            .options(joinedload(InventoryRecord.processing_plant))
            .where(InventoryRecord.organization_id == organization_id)
            .order_by(desc(InventoryRecord.record_date), desc(InventoryRecord.id))
            .limit(50)
        ).all()
    )

    latest_by_plant: dict[int | None, InventoryRecord] = {}
    for row in inv_rows:
        latest_by_plant.setdefault(row.processing_plant_id, row)

    total_processing_cap_l = round(sum(float(p.daily_processing_capacity_l) for p in plants), 2)
    total_raw_storage_l = round(sum(float(p.raw_milk_storage_capacity_l) for p in plants), 2)
    total_powder_t = round(sum(float(r.milk_powder_tonnes) for r in latest_by_plant.values()), 2)
    total_butter_t = round(sum(float(r.butter_tonnes) for r in latest_by_plant.values()), 2)
    total_pending_l = round(sum(float(r.raw_milk_pending_l) for r in latest_by_plant.values()), 2)

    powder_stock_high = total_powder_t >= float(org_settings.excess_powder_stock_tonnes)

    plant_items = []
    for p in plants:
        inv = latest_by_plant.get(p.id)
        pending = float(inv.raw_milk_pending_l) if inv else 0.0
        powder_t = float(inv.milk_powder_tonnes) if inv else 0.0
        butter_t = float(inv.butter_tonnes) if inv else 0.0
        plant_items.append(
            {
                "id": p.id,
                "plant_code": p.plant_code,
                "name": p.name,
                "location": p.location,
                "district": p.district,
                "daily_processing_capacity_l": float(p.daily_processing_capacity_l),
                "raw_milk_storage_capacity_l": float(p.raw_milk_storage_capacity_l),
                "powder_conversion_ratio_pct": p.powder_conversion_ratio_pct,
                "butter_conversion_ratio_pct": p.butter_conversion_ratio_pct,
                "latest_inventory_date": inv.record_date if inv else None,
                "raw_milk_received_l": inv.raw_milk_received_l if inv else None,
                "raw_milk_processed_l": inv.raw_milk_processed_l if inv else None,
                "raw_milk_pending_l": pending if inv else None,
                "milk_powder_tonnes": powder_t if inv else None,
                "butter_tonnes": butter_t if inv else None,
            }
        )

    return {
        "target_date": target_date,
        "plant_count": len(plants),
        "total_daily_processing_capacity_l": total_processing_cap_l,
        "total_raw_storage_capacity_l": total_raw_storage_l,
        "total_pending_raw_milk_l": total_pending_l,
        "total_milk_powder_tonnes": total_powder_t,
        "total_butter_tonnes": total_butter_t,
        "excess_powder_threshold_tonnes": float(org_settings.excess_powder_stock_tonnes),
        "powder_inventory_high": powder_stock_high,
        "predicted_union_load_l": round_or_none(predicted_union_l, 2),
        "processing_headroom_l": (
            round(total_processing_cap_l - (predicted_union_l or 0.0) - total_pending_l, 2)
            if total_processing_cap_l > 0 and predicted_union_l is not None
            else None
        ),
        "plants": plant_items,
        "recent_inventory": [
            {
                "id": r.id,
                "processing_plant_id": r.processing_plant_id,
                "processing_plant_name": r.processing_plant.name if r.processing_plant else "Union Pool",
                "record_date": r.record_date,
                "raw_milk_received_l": r.raw_milk_received_l,
                "raw_milk_processed_l": r.raw_milk_processed_l,
                "raw_milk_pending_l": r.raw_milk_pending_l,
                "milk_powder_tonnes": r.milk_powder_tonnes,
                "butter_tonnes": r.butter_tonnes,
                "powder_sales_tonnes": r.powder_sales_tonnes,
                "butter_sales_tonnes": r.butter_sales_tonnes,
                "source": r.source,
                "notes": r.notes,
            }
            for r in inv_rows[:20]
        ],
    }


def compute_tanker_requirements(
    db: Session,
    *,
    organization_id: int,
    target_date: date,
    org_settings: OrganizationSettings,
    centres: list[CollectionCentre] | None = None,
) -> dict:
    """Computes centre-wise chilling overflow requiring tanker evacuation and additional loads needed."""
    now = utcnow()
    if centres is None:
        centres = list(
            db.scalars(
                select(CollectionCentre)
                .where(CollectionCentre.organization_id == organization_id, CollectionCentre.is_active.is_(True))
                .order_by(CollectionCentre.name)
            ).all()
        )

    fleet = list(
        db.scalars(
            select(TankerRecord)
            .where(TankerRecord.organization_id == organization_id, TankerRecord.is_active.is_(True))
            .order_by(TankerRecord.tanker_code)
        ).all()
    )
    assignments = list(
        db.scalars(
            select(TankerAssignment)
            .options(
                joinedload(TankerAssignment.tanker),
                joinedload(TankerAssignment.centre),
                joinedload(TankerAssignment.processing_plant),
            )
            .where(
                TankerAssignment.organization_id == organization_id,
                TankerAssignment.assignment_date == target_date,
                TankerAssignment.status != "CANCELLED",
            )
            .order_by(TankerAssignment.id.desc())
        ).all()
    )

    assigned_by_centre: dict[int, float] = {}
    for a in assignments:
        assigned_by_centre[a.centre_id] = round(assigned_by_centre.get(a.centre_id, 0.0) + float(a.planned_litres), 2)

    std_cap = float(org_settings.standard_tanker_capacity_l)
    centre_needs = []
    total_excess_l = 0.0
    total_covered_l = 0.0
    total_uncovered_l = 0.0

    for c in centres:
        cap = evaluate_centre_capacity(db, c, target_date, org_settings, now=now)
        pred = cap["predicted_milk_l"]
        avail = cap["available_capacity_l"]
        excess = float(cap["excess_l"] or 0.0) if (pred is not None and avail is not None) else 0.0
        covered = assigned_by_centre.get(c.id, 0.0)
        uncovered = round(max(0.0, excess - covered), 2)
        loads_needed = math.ceil(uncovered / std_cap) if (uncovered > 0 and std_cap > 0) else 0

        if excess > 0 or covered > 0:
            total_excess_l = round(total_excess_l + excess, 2)
            total_covered_l = round(total_covered_l + min(excess, covered), 2)
            total_uncovered_l = round(total_uncovered_l + uncovered, 2)
            centre_needs.append(
                {
                    "centre_id": c.id,
                    "centre_code": c.centre_code,
                    "centre_name": c.name,
                    "route_name": c.route_name,
                    "predicted_milk_l": pred,
                    "available_capacity_l": avail,
                    "excess_requiring_evacuation_l": round(excess, 2),
                    "planned_evacuation_l": covered,
                    "uncovered_excess_l": uncovered,
                    "estimated_additional_loads": loads_needed,
                }
            )

    available_fleet = [t for t in fleet if t.status == "AVAILABLE"]
    available_fleet_cap_l = round(sum(float(t.capacity_l) for t in available_fleet), 2)
    hired_gap_l = round(max(0.0, total_uncovered_l - available_fleet_cap_l), 2)
    hired_loads_needed = math.ceil(hired_gap_l / std_cap) if (hired_gap_l > 0 and std_cap > 0) else 0

    return {
        "target_date": target_date,
        "standard_tanker_capacity_l": std_cap,
        "total_excess_requiring_evacuation_l": total_excess_l,
        "total_planned_evacuation_l": total_covered_l,
        "total_uncovered_excess_l": total_uncovered_l,
        "estimated_total_additional_loads": math.ceil(total_uncovered_l / std_cap) if (total_uncovered_l > 0 and std_cap > 0) else 0,
        "available_fleet_count": len(available_fleet),
        "available_fleet_capacity_l": available_fleet_cap_l,
        "estimated_external_hire_gap_l": hired_gap_l,
        "estimated_external_tankers_needed": hired_loads_needed,
        "capacity_estimate_only": True,
        "disclaimer": "Capacity estimate only based on forecasted arrivals and available chilling headroom — not a confirmed tanker dispatch or booking.",
        "centre_requirements": sorted(centre_needs, key=lambda x: x["uncovered_excess_l"], reverse=True),
        "assignments": [
            {
                "id": a.id,
                "tanker_id": a.tanker_id,
                "tanker_code": a.tanker.tanker_code if a.tanker else "HIRED-ESTIMATE",
                "centre_id": a.centre_id,
                "centre_name": a.centre.name,
                "processing_plant_id": a.processing_plant_id,
                "processing_plant_name": a.processing_plant.name if a.processing_plant else None,
                "assignment_date": a.assignment_date,
                "planned_litres": float(a.planned_litres),
                "status": a.status,
                "is_hired_estimate": a.is_hired_estimate,
                "estimated_cost": a.estimated_cost,
                "notes": a.notes,
                "created_at": a.created_at,
            }
            for a in assignments
        ],
    }


def compute_surplus_and_shortfall(
    db: Session,
    *,
    organization_id: int,
    target_date: date,
    org_settings: OrganizationSettings,
    centres: list[CollectionCentre] | None = None,
) -> dict:
    """Computes union & centre-level potential surplus, potential shortfall and grounded recommendations."""
    now = utcnow()
    if centres is None:
        centres = list(
            db.scalars(
                select(CollectionCentre)
                .options(joinedload(CollectionCentre.society))
                .where(CollectionCentre.organization_id == organization_id, CollectionCentre.is_active.is_(True))
                .order_by(CollectionCentre.name)
            ).all()
        )

    centre_evals = [evaluate_centre_capacity(db, c, target_date, org_settings, now=now) for c in centres]
    predicted_list = [e["predicted_milk_l"] for e in centre_evals if e["predicted_milk_l"] is not None]
    total_predicted_l = round(sum(predicted_list), 2) if predicted_list else None

    valid_caps = [e for e in centre_evals if e["snapshot_status"] == "VALID"]
    total_available_chilling_l = round(sum(float(e["available_capacity_l"] or 0.0) for e in valid_caps), 2)
    total_chilling_excess_l = round(sum(float(e["excess_l"] or 0.0) for e in centre_evals), 2)

    commitments = list(
        db.scalars(
            select(SupplyCommitment).where(
                SupplyCommitment.organization_id == organization_id,
                SupplyCommitment.target_date == target_date,
            )
        ).all()
    )
    committed_l = round(sum(float(c.committed_litres) for c in commitments), 2)
    if committed_l == 0.0 and float(org_settings.default_daily_commitment_l) > 0:
        committed_l = float(org_settings.default_daily_commitment_l)

    proc = compute_processing_inventory_overview(
        db,
        organization_id=organization_id,
        target_date=target_date,
        org_settings=org_settings,
        predicted_union_l=total_predicted_l,
    )
    proc_cap_l = proc["total_daily_processing_capacity_l"]

    # Planned handling requirement considers active handling limits (chilling/processing or supply commitment)
    handling_candidates = [x for x in (total_available_chilling_l if valid_caps else None, proc_cap_l if proc_cap_l > 0 else None, committed_l if committed_l > 0 else None) if x is not None and x > 0]
    planned_handling_l = round(max(handling_candidates), 2) if handling_candidates else None

    potential_surplus_l = 0.0
    if total_predicted_l is not None:
        if total_chilling_excess_l > 0:
            potential_surplus_l = max(potential_surplus_l, total_chilling_excess_l)
        if planned_handling_l is not None:
            potential_surplus_l = max(potential_surplus_l, round(max(0.0, total_predicted_l - planned_handling_l), 2))
        if proc_cap_l > 0:
            potential_surplus_l = max(potential_surplus_l, round(max(0.0, (total_predicted_l + proc["total_pending_raw_milk_l"]) - proc_cap_l), 2))

    potential_shortfall_l = (
        round(max(0.0, committed_l - total_predicted_l), 2)
        if (total_predicted_l is not None and committed_l > 0)
        else 0.0
    )

    tanker_plan = compute_tanker_requirements(
        db,
        organization_id=organization_id,
        target_date=target_date,
        org_settings=org_settings,
        centres=centres,
    )

    # Configurable powder/butter conversion estimate ONLY when an active plant configures rates
    configured_plants = [p for p in proc["plants"] if p["powder_conversion_ratio_pct"] or p["butter_conversion_ratio_pct"]]
    conversion_estimate = None
    if potential_surplus_l > 0 and configured_plants:
        ref_plant = configured_plants[0]
        powder_ratio = ref_plant["powder_conversion_ratio_pct"]
        butter_ratio = ref_plant["butter_conversion_ratio_pct"]
        conversion_estimate = {
            "plant_name": ref_plant["name"],
            "surplus_considered_l": potential_surplus_l,
            "powder_ratio_pct": powder_ratio,
            "butter_ratio_pct": butter_ratio,
            "estimated_powder_tonnes": round((potential_surplus_l * (powder_ratio / 100.0)) / 1000.0, 2) if powder_ratio else None,
            "estimated_butter_tonnes": round((potential_surplus_l * (butter_ratio / 100.0)) / 1000.0, 2) if butter_ratio else None,
            "caution": (
                f"Existing powder inventory ({proc['total_milk_powder_tonnes']:.1f} t) already meets/exceeds threshold "
                f"({proc['excess_powder_threshold_tonnes']:.1f} t). Review liquid sales & dispatch plans before manufacturing more powder."
                if proc["powder_inventory_high"]
                else None
            ),
        }

    recommendations: list[dict] = []
    if total_predicted_l is None:
        recommendations.append(
            {
                "category": "DATA_READINESS",
                "priority": "MEDIUM",
                "title": "Generate arrival forecasts for target date",
                "detail": f"No persisted daily forecasts found for {target_date.isoformat()}; surplus and shortfall figures await forecast generation.",
            }
        )
    if total_chilling_excess_l > 0:
        recommendations.append(
            {
                "category": "CHILLING_AND_TANKERS",
                "priority": "HIGH",
                "title": f"Plan evacuation for {total_chilling_excess_l:,.0f} L chilling overflow",
                "detail": (
                    f"Estimated {tanker_plan['estimated_total_additional_loads']} tanker load(s) (@ {tanker_plan['standard_tanker_capacity_l']:,.0f} L/tanker) "
                    f"needed across constrained centres ({tanker_plan['estimated_external_tankers_needed']} potentially requiring hired tankers)."
                ),
            }
        )
    if potential_surplus_l > 0 and proc["powder_inventory_high"]:
        recommendations.append(
            {
                "category": "INVENTORY_CAUTION",
                "priority": "HIGH",
                "title": "Avoid premature milk-powder conversion while stock is elevated",
                "detail": (
                    f"Current skim milk powder inventory is {proc['total_milk_powder_tonnes']:,.1f} tonnes "
                    f"(above {proc['excess_powder_threshold_tonnes']:,.0f} t threshold). Prioritize liquid redistribution, external union sales, "
                    "or dispatch scheduling before increasing powder output."
                ),
            }
        )
    elif potential_surplus_l > 0 and proc_cap_l > 0 and (total_predicted_l or 0) + proc["total_pending_raw_milk_l"] > proc_cap_l:
        recommendations.append(
            {
                "category": "PROCESSING",
                "priority": "HIGH",
                "title": "Processing plant throughput constraint detected",
                "detail": "Predicted intake plus pending raw milk exceeds daily plant processing capacity. Stagger collection dispatch or arrange third-party conversion.",
            }
        )
    if potential_shortfall_l > 0:
        recommendations.append(
            {
                "category": "SHORTFALL",
                "priority": "HIGH",
                "title": f"Anticipated {potential_shortfall_l:,.0f} L supply shortfall against commitments",
                "detail": (
                    f"Predicted intake ({total_predicted_l:,.0f} L) falls below configured commitments ({committed_l:,.0f} L). "
                    "Coordinate early with high-output village societies, verify procurement routes, and review usable storage stocks."
                ),
            }
        )

    return {
        "target_date": target_date,
        "centres_forecasted": len(predicted_list),
        "centres_total": len(centres),
        "predicted_procurement_l": total_predicted_l,
        "available_chilling_capacity_l": total_available_chilling_l if valid_caps else None,
        "chilling_overflow_l": total_chilling_excess_l,
        "committed_requirement_l": committed_l if committed_l > 0 else None,
        "processing_capacity_l": proc_cap_l if proc_cap_l > 0 else None,
        "pending_raw_milk_l": proc["total_pending_raw_milk_l"],
        "planned_handling_limit_l": planned_handling_l,
        "potential_surplus_l": round(potential_surplus_l, 2),
        "potential_shortfall_l": potential_shortfall_l,
        "milk_powder_inventory_tonnes": proc["total_milk_powder_tonnes"],
        "butter_inventory_tonnes": proc["total_butter_tonnes"],
        "powder_inventory_high": proc["powder_inventory_high"],
        "conversion_estimate": conversion_estimate,
        "tanker_summary": {
            "uncovered_excess_l": tanker_plan["total_uncovered_excess_l"],
            "estimated_additional_loads": tanker_plan["estimated_total_additional_loads"],
            "estimated_external_tankers_needed": tanker_plan["estimated_external_tankers_needed"],
        },
        "recommendations": recommendations,
        "centre_breakdown": centre_evals,
    }
