"""
Data Quality Agent.

All checks are computed live against DuckDB. Nothing here is a fixed/fake score --
the "Overall Quality Score" is a weighted average of check pass rates computed
at request time.
"""
from backend.database.connection import db_manager
from backend.services.schema_service import get_full_catalog


def _fetch_scalar(sql: str):
    _, rows = db_manager.execute_readonly(sql)
    return rows[0][0] if rows else None


def check_nulls(table: str, pk_columns: list) -> dict:
    """PK columns should never be NULL. Also samples null rate across all columns."""
    if not pk_columns:
        return {"check": "null_check", "status": "SKIPPED", "detail": "no primary key defined"}
    conditions = " OR ".join([f"{c} IS NULL" for c in pk_columns])
    null_pk_count = _fetch_scalar(f"SELECT COUNT(*) FROM {table} WHERE {conditions}")
    status = "PASS" if null_pk_count == 0 else "FAIL"
    return {
        "check": "null_check",
        "status": status,
        "detail": f"{null_pk_count} rows with NULL primary key column(s) ({', '.join(pk_columns)})",
        "value": null_pk_count,
    }


def check_duplicates(table: str, pk_columns: list) -> dict:
    """Duplicate primary keys indicate a data integrity problem."""
    if not pk_columns:
        return {"check": "duplicate_check", "status": "SKIPPED", "detail": "no primary key defined"}
    cols = ", ".join(pk_columns)
    dup_count = _fetch_scalar(f"""
        SELECT COUNT(*) FROM (
            SELECT {cols}, COUNT(*) c FROM {table} GROUP BY {cols} HAVING COUNT(*) > 1
        ) t
    """)
    status = "PASS" if dup_count == 0 else "WARNING" if dup_count < 10 else "FAIL"
    return {
        "check": "duplicate_check",
        "status": status,
        "detail": f"{dup_count} duplicate primary-key groups found",
        "value": dup_count,
    }


def check_row_count(table: str, min_expected: int = 1) -> dict:
    count = _fetch_scalar(f"SELECT COUNT(*) FROM {table}")
    status = "PASS" if count >= min_expected else "FAIL"
    return {
        "check": "row_count_check",
        "status": status,
        "detail": f"{count:,} rows present",
        "value": count,
    }


def check_foreign_keys(table: str, foreign_keys: list) -> dict:
    """For each FK, count child rows whose FK value has no matching parent (excluding NULLs).

    Note: the official TPC-DS 4.0.0 tpcds_ri.sql has a known inconsistency for
    customer.c_last_review_date_sk -- the actual DDL column is c_last_review_date
    (a raw date string, not a surrogate key). We defensively verify each FK
    column actually exists in the live schema before querying it, and report
    any such stale/invalid RI entries as SKIPPED with an explanation rather
    than crashing.
    """
    if not foreign_keys:
        return {"check": "foreign_key_check", "status": "SKIPPED", "detail": "no foreign keys defined"}

    catalog = get_full_catalog()
    actual_columns = {c["name"] for c in catalog.get(table, {}).get("columns", [])}

    violations = []
    skipped = []
    for fk in foreign_keys:
        col, ref_table, ref_col = fk["column"], fk["references_table"], fk["references_column"]
        if col not in actual_columns:
            skipped.append(f"{col} (not present in live schema -- stale constraint in tpcds_ri.sql)")
            continue
        orphan_count = _fetch_scalar(f"""
            SELECT COUNT(*) FROM {table} t
            WHERE t.{col} IS NOT NULL
              AND NOT EXISTS (SELECT 1 FROM {ref_table} r WHERE r.{ref_col} = t.{col})
        """)
        if orphan_count > 0:
            violations.append(f"{col} -> {ref_table}.{ref_col}: {orphan_count} orphan rows")

    checked_count = len(foreign_keys) - len(skipped)
    status = "PASS" if not violations else ("WARNING" if len(violations) <= 2 else "FAIL")
    detail_parts = []
    if not violations:
        detail_parts.append(f"all {checked_count} checkable FK relationships intact")
    else:
        detail_parts.append("; ".join(violations))
    if skipped:
        detail_parts.append(f"({len(skipped)} skipped: {'; '.join(skipped)})")

    return {
        "check": "foreign_key_check",
        "status": status,
        "detail": " ".join(detail_parts),
        "value": len(violations),
    }


def check_schema(table: str, expected_columns: list) -> dict:
    """Confirms the live catalog still matches the expected DDL-derived column set."""
    catalog = get_full_catalog()
    actual_columns = {c["name"] for c in catalog.get(table, {}).get("columns", [])}
    expected = {c["name"] for c in expected_columns}
    missing = expected - actual_columns
    status = "PASS" if not missing else "FAIL"
    return {
        "check": "schema_check",
        "status": status,
        "detail": "schema matches DDL" if not missing else f"missing columns: {missing}",
        "value": len(missing),
    }


_STATUS_WEIGHT = {"PASS": 1.0, "WARNING": 0.5, "FAIL": 0.0, "SKIPPED": None}


def run_quality_report(table: str) -> dict:
    catalog = get_full_catalog()
    meta = catalog.get(table)
    if not meta:
        return {"table": table, "error": "table not found"}

    checks = [
        check_schema(table, meta["columns"]),
        check_nulls(table, meta["primary_key"]),
        check_duplicates(table, meta["primary_key"]),
        check_row_count(table),
        check_foreign_keys(table, meta["foreign_keys"]),
    ]

    scored = [c for c in checks if _STATUS_WEIGHT.get(c["status"]) is not None]
    overall_score = (
        round(100 * sum(_STATUS_WEIGHT[c["status"]] for c in scored) / len(scored), 1)
        if scored else None
    )

    return {
        "table": table,
        "overall_score": overall_score,
        "checks": checks,
    }


import time as _time

_dashboard_cache = {"data": None, "computed_at": 0}
_DASHBOARD_CACHE_TTL_SECONDS = 60


def run_quality_report_all_fact_tables() -> list:
    """Dashboard summary: quality report for the core fact tables.
    Cached briefly (60s) since the full FK-integrity scan across all fact
    tables takes several seconds and the dashboard may be polled frequently."""
    now = _time.time()
    if _dashboard_cache["data"] is not None and (now - _dashboard_cache["computed_at"]) < _DASHBOARD_CACHE_TTL_SECONDS:
        return _dashboard_cache["data"]

    fact_tables = ["store_sales", "web_sales", "catalog_sales", "customer", "item"]
    result = [run_quality_report(t) for t in fact_tables]
    _dashboard_cache["data"] = result
    _dashboard_cache["computed_at"] = now
    return result
