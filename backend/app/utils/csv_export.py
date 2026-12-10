"""Safe CSV serialization helper with metadata banner and formula-injection protection."""
from __future__ import annotations

import csv
import io
from typing import Iterable


def sanitize_cell(value: object) -> str:
    if value is None:
        return ""
    s = str(value)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def render_csv(
    *,
    meta_lines: list[tuple[str, str]],
    headers: list[str],
    rows: Iterable[list[object]],
    totals_row: list[object] | None = None,
) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    for k, v in meta_lines:
        writer.writerow([f"# {k}", sanitize_cell(v)])
    writer.writerow(headers)
    for r in rows:
        writer.writerow([sanitize_cell(c) for c in r])
    if totals_row is not None:
        writer.writerow([sanitize_cell(c) for c in totals_row])
    return buf.getvalue()
