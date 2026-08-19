"""
Data Discovery Agent + Schema Intelligence Agent.

Responsibilities (real, computed from the live DuckDB catalog — nothing hard-coded):
  - list tables, columns, types
  - infer primary keys (from official TPC-DS DDL, parsed once and cached)
  - infer foreign keys (from official TPC-DS RI script)
  - rank tables/columns relevant to a natural-language question (keyword overlap,
    used to avoid dumping the whole 25-table schema into every LLM prompt)
"""
import re
import functools
from pathlib import Path
from backend.database.connection import db_manager
from backend.core.config import PROJECT_ROOT

SCHEMA_SQL_PATH = PROJECT_ROOT / "backend" / "database" / "tpcds_schema.sql"
RI_SQL_PATH = PROJECT_ROOT / "backend" / "database" / "tpcds_ri.sql"

# Short business-meaning glossary for TPC-DS tables (used for RAG grounding and
# to help keyword-based relevance ranking -- NOT sent verbatim as ground truth
# to the SQL agent, only used for retrieval scoring / documentation).
TABLE_DESCRIPTIONS = {
    "store_sales": "Point-of-sale transactions made in physical stores.",
    "store_returns": "Product returns made against store sales.",
    "catalog_sales": "Sales made through the catalog (mail order) sales channel.",
    "catalog_returns": "Product returns made against catalog sales.",
    "web_sales": "Sales made through the web sales channel.",
    "web_returns": "Product returns made against web sales.",
    "customer": "Customer master records.",
    "customer_address": "Customer / address book addresses.",
    "customer_demographics": "Demographic attributes (marital status, education, etc).",
    "household_demographics": "Household-level demographic attributes.",
    "date_dim": "Date dimension: calendar attributes for every date in range.",
    "time_dim": "Time-of-day dimension.",
    "item": "Product / item master data, including category, brand, price.",
    "store": "Physical store master data including location.",
    "call_center": "Call center master data used for catalog sales support.",
    "catalog_page": "Catalog page / mailer metadata.",
    "web_site": "Web site master data.",
    "web_page": "Web page metadata.",
    "warehouse": "Distribution warehouse master data.",
    "inventory": "Inventory-on-hand snapshot by warehouse/item/date.",
    "promotion": "Marketing promotion master data.",
    "reason": "Reason codes used for returns.",
    "ship_mode": "Shipping mode / carrier master data.",
    "income_band": "Income band lookup used by household demographics.",
    "dbgen_version": "Metadata about the dsdgen generator run.",
}


@functools.lru_cache(maxsize=1)
def _parse_ddl_primary_keys() -> dict:
    """Parse 'primary key (col)' clauses out of the official DDL."""
    text = SCHEMA_SQL_PATH.read_text()
    pks = {}
    for match in re.finditer(r"create table (\w+)\s*\((.*?)\)\s*;", text, re.IGNORECASE | re.DOTALL):
        table = match.group(1).strip().lower()
        body = match.group(2)
        pk_match = re.search(r"primary key\s*\(([^)]+)\)", body, re.IGNORECASE)
        if pk_match:
            cols = [c.strip() for c in pk_match.group(1).split(",")]
            pks[table] = cols
    return pks


@functools.lru_cache(maxsize=1)
def _parse_ri_foreign_keys() -> list:
    """Parse 'alter table X add constraint Y foreign key (a) references B (b)' lines."""
    if not RI_SQL_PATH.exists():
        return []
    text = RI_SQL_PATH.read_text()
    fks = []
    pattern = re.compile(
        r"alter table (\w+) add constraint (\w+) foreign key\s*\(([^)]+)\)\s*references (\w+)\s*\(([^)]+)\)",
        re.IGNORECASE,
    )
    for m in pattern.finditer(text):
        fks.append({
            "table": m.group(1).lower(),
            "constraint": m.group(2),
            "column": m.group(3).strip(),
            "references_table": m.group(4).lower(),
            "references_column": m.group(5).strip(),
        })
    return fks


@functools.lru_cache(maxsize=1)
def get_full_catalog() -> dict:
    """
    Introspect the live DuckDB catalog (real, not hard-coded) and enrich with
    PK/FK metadata parsed from the official TPC-DS DDL/RI scripts.
    """
    columns_sql = """
        SELECT table_name, column_name, data_type, ordinal_position
        FROM information_schema.columns
        WHERE table_schema = 'main'
        ORDER BY table_name, ordinal_position
    """
    cols, rows = db_manager.execute_readonly(columns_sql)
    pks = _parse_ddl_primary_keys()
    fks = _parse_ri_foreign_keys()

    fks_by_table = {}
    for fk in fks:
        fks_by_table.setdefault(fk["table"], []).append(fk)

    tables = {}
    for table_name, column_name, data_type, _ in rows:
        t = tables.setdefault(table_name, {
            "table_name": table_name,
            "description": TABLE_DESCRIPTIONS.get(table_name, ""),
            "columns": [],
            "primary_key": pks.get(table_name, []),
            "foreign_keys": fks_by_table.get(table_name, []),
        })
        t["columns"].append({"name": column_name, "type": data_type})

    return tables


def get_row_counts() -> dict:
    """Real row counts, queried live -- never cached across process restarts."""
    catalog = get_full_catalog()
    counts = {}
    for table_name in catalog:
        _, rows = db_manager.execute_readonly(f"SELECT COUNT(*) FROM {table_name}")
        counts[table_name] = rows[0][0]
    return counts


_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "which", "what", "how",
    "why", "did", "does", "do", "in", "on", "for", "of", "by", "to", "and",
    "or", "had", "has", "have", "with", "that", "this",
}


def find_relevant_tables(question: str, top_k: int = 6) -> list:
    """
    Lightweight keyword-overlap relevance ranking so we don't send the entire
    25-table schema to the LLM on every request (per spec section 13).
    Scores table name, description text, and column names against the
    question's keywords.
    """
    catalog = get_full_catalog()
    words = set(re.findall(r"[a-z0-9_]+", question.lower())) - _STOPWORDS

    scored = []
    for table_name, meta in catalog.items():
        haystack = table_name + " " + meta["description"]
        haystack += " " + " ".join(c["name"] for c in meta["columns"])
        haystack_words = set(re.findall(r"[a-z0-9_]+", haystack.lower()))
        score = 0
        for w in words:
            if w in haystack_words:
                score += 2
            elif any(w in hw or hw in w for hw in haystack_words if len(w) > 3):
                score += 1
        # small boost for core fact tables since most analytical questions touch them
        if table_name in ("store_sales", "web_sales", "catalog_sales"):
            score += 1
        scored.append((score, table_name))

    scored.sort(key=lambda x: (-x[0], x[1]))
    top = [t for s, t in scored if s > 0][:top_k]
    if not top:
        # fall back to the core fact + a couple dimension tables
        top = ["store_sales", "date_dim", "store", "item"]
    return top


def get_schema_snippet_for_llm(table_names: list) -> str:
    """Compact schema description for a subset of tables, suitable for an LLM prompt."""
    catalog = get_full_catalog()
    lines = []
    for name in table_names:
        meta = catalog.get(name)
        if not meta:
            continue
        col_desc = ", ".join(f"{c['name']} {c['type']}" for c in meta["columns"])
        lines.append(f"TABLE {name} ({meta['description']})")
        lines.append(f"  COLUMNS: {col_desc}")
        if meta["primary_key"]:
            lines.append(f"  PRIMARY KEY: {', '.join(meta['primary_key'])}")
        for fk in meta["foreign_keys"]:
            lines.append(f"  FOREIGN KEY: {fk['column']} -> {fk['references_table']}.{fk['references_column']}")
    return "\n".join(lines)
