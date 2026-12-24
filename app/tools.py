"""Analysis tools for HamadAgent.

Every number shown to the user comes from a function in this file.
The language model only chooses which tool to call.
"""

import csv
import io
from collections import Counter


def read_excel(raw: bytes) -> list[dict]:
    """Read the first sheet of an uploaded Excel file."""
    import io as _io
    from openpyxl import load_workbook

    workbook = load_workbook(_io.BytesIO(raw), read_only=True, data_only=True)
    sheet = workbook.active
    rows = list(sheet.iter_rows(values_only=True))
    if not rows:
        return []
    headers = [str(value).strip() if value is not None else "" for value in rows[0]]
    result = []
    for values in rows[1:]:
        result.append({
            header: "" if value is None else str(value)
            for header, value in zip(headers, values)
        })
    return result


def read_table(filename: str, raw: bytes) -> list[dict]:
    """Read an uploaded CSV or Excel file by its extension."""
    if filename.lower().endswith((".xlsx", ".xlsm")):
        return read_excel(raw)
    return read_csv(raw)


def read_csv(raw: bytes) -> list[dict]:
    """Decode an uploaded CSV, tolerating Arabic Excel encodings."""
    for encoding in ("utf-8-sig", "cp1256"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = raw.decode("utf-8", errors="replace")
    return list(csv.DictReader(io.StringIO(text)))


def profile(rows: list[dict]) -> dict:
    """Describe the dataset shape and quality."""
    columns = list(rows[0].keys()) if rows else []
    missing = sum(1 for row in rows for value in row.values() if not str(value).strip())
    numeric = []
    for column in columns:
        # A sample decides the type; scanning every row is slow on big files.
        sample = [
            row[column] for row in rows[:1000] if str(row[column]).strip()
        ]
        try:
            [float(value) for value in sample]
            if sample:
                numeric.append(column)
        except ValueError:
            pass
    warnings = []
    for column in numeric:
        strange = outliers(rows, column)
        if strange:
            shown = "، ".join(f"{v:,.0f}" for v in strange[:5])
            warnings.append(
                f"{len(strange)} قيمة شاذة في {column}، منها: {shown}"
            )
    def is_id(column: str) -> bool:
        name = column.lower()
        return name.endswith("id") or name.endswith("no") or "code" in name

    values = [c for c in numeric if not is_id(c)]
    categories = [
        c for c in columns
        if c not in numeric and not is_id(c) and "date" not in c.lower()
    ]
    # Prefer readable category columns with few distinct values.
    categories.sort(key=lambda c: len({str(r[c]) for r in rows[:5000]}))
    suggestions = []
    for value in values[:2]:
        for group in categories[:2]:
            suggestions.append(f"كم مجموع {value} حسب {group}؟")
        suggestions.append(f"وش أفضل ١٠ {categories[0]} حسب {value}؟" if categories else f"وش أفضل ١٠ حسب {value}؟")
        suggestions.append(f"كم مجموع {value} شهري؟")
        suggestions.append(f"وش أعلى {value}؟")
    return {
        "rows": len(rows),
        "columns": columns,
        "numeric_columns": numeric,
        "missing_values": missing,
        "warnings": warnings,
        "suggestions": suggestions[:6],
    }


def numeric_summary(rows: list[dict], column: str) -> dict:
    """Sum, average, and range of one numeric column."""
    values = [float(row[column]) for row in rows if str(row[column]).strip()]
    if not values:
        return {"column": column, "count": 0}
    return {
        "column": column,
        "count": len(values),
        "sum": round(sum(values), 2),
        "average": round(sum(values) / len(values), 2),
        "min": min(values),
        "max": max(values),
    }


def group_sum(rows: list[dict], group_column: str, value_column: str) -> dict:
    """Total of a numeric column grouped by a category column."""
    totals: Counter = Counter()
    for row in rows:
        raw = str(row[value_column]).strip()
        if raw:
            totals[str(row[group_column]).strip()] += float(raw)
    ranked = sorted(totals.items(), key=lambda item: item[1], reverse=True)
    return {
        "group_column": group_column,
        "value_column": value_column,
        "groups": [{"name": name, "total": round(total, 2)} for name, total in ranked],
    }


def clean(rows: list[dict]) -> dict:
    """Clean rows and report exactly what changed.

    Trims spaces, drops fully empty rows, and removes exact duplicates.
    Missing values are reported, never silently invented.
    """
    cleaned = []
    seen = set()
    removed_empty = 0
    removed_duplicates = 0
    trimmed = 0
    for row in rows:
        new_row = {}
        for key, value in row.items():
            text = str(value).strip()
            if text != str(value):
                trimmed += 1
            new_row[key] = text
        if not any(new_row.values()):
            removed_empty += 1
            continue
        marker = tuple(new_row.values())
        if marker in seen:
            removed_duplicates += 1
            continue
        seen.add(marker)
        cleaned.append(new_row)
    missing = sum(1 for row in cleaned for value in row.values() if not value)
    return {
        "rows_before": len(rows),
        "rows_after": len(cleaned),
        "removed_empty": removed_empty,
        "removed_duplicates": removed_duplicates,
        "trimmed_values": trimmed,
        "missing_values": missing,
        "rows": cleaned,
    }


def outliers(rows: list[dict], column: str) -> list[float]:
    """Values far from the rest, by the interquartile range rule."""
    values = sorted(
        float(row[column]) for row in rows if str(row[column]).strip()
    )
    if len(values) < 4:
        return []
    def quantile(p: float) -> float:
        index = (len(values) - 1) * p
        lower = int(index)
        upper = min(lower + 1, len(values) - 1)
        return values[lower] + (values[upper] - values[lower]) * (index - lower)
    q1, q3 = quantile(0.25), quantile(0.75)
    spread = q3 - q1
    low, high = q1 - 1.5 * spread, q3 + 1.5 * spread
    return [value for value in values if value < low or value > high]


def top_groups(rows: list[dict], group_column: str, value_column: str, limit: int = 10) -> dict:
    """Top categories by total, for best-10 questions."""
    result = group_sum(rows, group_column, value_column)
    result["groups"] = result["groups"][:limit]
    return result


def monthly_sum(rows: list[dict], date_column: str, value_column: str) -> dict:
    """Total per month from a date column like 2010-12-01 08:26:00."""
    totals: Counter = Counter()
    for row in rows:
        month = str(row[date_column]).strip()[:7]
        raw = str(row[value_column]).strip()
        if len(month) == 7 and raw:
            try:
                totals[month] += float(raw)
            except ValueError:
                pass
    return {
        "group_column": date_column,
        "value_column": value_column,
        "groups": [
            {"name": name, "total": round(total, 2)}
            for name, total in sorted(totals.items())
        ],
    }
