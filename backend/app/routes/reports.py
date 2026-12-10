"""Reports & Analytics endpoints with backend CSV export (ADMIN only)."""
from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import User
from app.security.deps import require_manager_or_admin
from app.services.reports import REPORT_CATALOG, build_report
from app.utils.csv_export import render_csv

router = APIRouter(prefix="/reports", tags=["Reports & Analytics"])


@router.get("")
def list_reports(_: Annotated[User, Depends(require_manager_or_admin)]):
    return REPORT_CATALOG


@router.get("/{report_type}")
def get_report(
    report_type: str,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_manager_or_admin)],
    start_date: date | None = None,
    end_date: date | None = None,
    centre_id: int | None = None,
    shift: str | None = None,
):
    return build_report(
        db,
        report_type=report_type,
        admin=admin,
        start_date=start_date,
        end_date=end_date,
        centre_id=centre_id,
        shift=shift,
    )


@router.get("/{report_type}/export")
def export_report_csv(
    report_type: str,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_manager_or_admin)],
    start_date: date | None = None,
    end_date: date | None = None,
    centre_id: int | None = None,
    shift: str | None = None,
):
    rep = build_report(
        db,
        report_type=report_type,
        admin=admin,
        start_date=start_date,
        end_date=end_date,
        centre_id=centre_id,
        shift=shift,
    )

    def _fmt(val: object) -> object:
        return f"{val:.2f}" if isinstance(val, float) else val

    cols = rep["columns"]
    headers = [f"{c['label']} ({c['unit']})" if c["unit"] else c["label"] for c in cols]
    data_rows = [[_fmt(r.get(c["key"], "")) for c in cols] for r in rep["rows"]]
    totals_row = [_fmt(rep["totals"].get(c["key"], "")) for c in cols] if rep["totals"] else None

    csv_text = render_csv(
        meta_lines=[
            ("Report", rep["title"]),
            ("Organization", rep["meta"]["organization"]),
            ("Date Range", f"{rep['meta']['start_date']} to {rep['meta']['end_date']}"),
            ("Centre Filter", rep["meta"]["centre"]),
            ("Shift Filter", rep["meta"]["shift"]),
            ("Generated At (UTC)", rep["meta"]["generated_at"]),
        ],
        headers=headers,
        rows=data_rows,
        totals_row=totals_row,
    )
    filename = f"milkcast_{report_type}_{rep['meta']['start_date']}_{rep['meta']['end_date']}.csv"
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
