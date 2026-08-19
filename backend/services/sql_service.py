"""
SQL Agent support: safety validation (AST-based, via sqlglot) and controlled
execution against the read-only DuckDB connection.

Hard rule: only a single read-only SELECT (or EXPLAIN of a SELECT) statement
is ever allowed to execute. Nothing from an LLM ever reaches the database
without passing through `validate_sql` first.
"""
import time
import sqlglot
from sqlglot import exp
from backend.database.connection import db_manager
from backend.core.config import settings

FORBIDDEN_EXPRESSIONS = (
    exp.Drop, exp.Delete, exp.Update, exp.Insert, exp.Alter,
    exp.Create, exp.TruncateTable, exp.Attach, exp.Copy, exp.Merge,
)


class SQLValidationError(Exception):
    pass


def validate_sql(sql: str) -> str:
    """
    Parses the SQL with sqlglot, rejects anything that isn't a pure read
    statement, rejects multiple statements, and returns the (single,
    normalized) statement to execute. Raises SQLValidationError otherwise.
    """
    sql = sql.strip().rstrip(";")
    if not sql:
        raise SQLValidationError("Empty SQL statement.")

    try:
        parsed_statements = sqlglot.parse(sql, read="duckdb")
    except Exception as e:
        raise SQLValidationError(f"SQL failed to parse: {e}")

    parsed_statements = [s for s in parsed_statements if s is not None]
    if len(parsed_statements) != 1:
        raise SQLValidationError(
            f"Only a single SQL statement is allowed (found {len(parsed_statements)})."
        )

    stmt = parsed_statements[0]

    if isinstance(stmt, FORBIDDEN_EXPRESSIONS):
        raise SQLValidationError(
            f"Statement type '{type(stmt).__name__}' is not permitted. Only SELECT/EXPLAIN is allowed."
        )

    root_is_select = isinstance(stmt, (exp.Select, exp.Union))
    if not root_is_select:
        raise SQLValidationError(
            f"Only SELECT statements are permitted. Got: {type(stmt).__name__}"
        )

    # Walk the full tree to catch any nested forbidden node (e.g. a CTE containing DML,
    # which some dialects technically permit inside subqueries).
    for node in stmt.walk():
        node_obj = node[0] if isinstance(node, tuple) else node
        if isinstance(node_obj, FORBIDDEN_EXPRESSIONS):
            raise SQLValidationError(
                f"Nested forbidden statement type detected: {type(node_obj).__name__}"
            )

    return stmt.sql(dialect="duckdb")


def enforce_row_limit(sql: str, max_rows: int) -> str:
    """Add a LIMIT clause if the query doesn't already have one, to protect the app."""
    try:
        parsed = sqlglot.parse_one(sql, read="duckdb")
    except Exception:
        return sql
    if isinstance(parsed, exp.Select) and parsed.args.get("limit") is None:
        parsed.set("limit", exp.Limit(expression=exp.Literal.number(max_rows)))
    return parsed.sql(dialect="duckdb")


def execute_validated_sql(sql: str) -> dict:
    """
    Full controlled pipeline: validate -> enforce limit -> execute read-only -> return result.
    Never called with unvalidated input.
    """
    validated = validate_sql(sql)
    limited = enforce_row_limit(validated, settings.MAX_ROWS_RETURNED)

    start = time.time()
    try:
        columns, rows = db_manager.execute_readonly(limited)
        elapsed_ms = round((time.time() - start) * 1000, 1)
    except Exception as e:
        elapsed_ms = round((time.time() - start) * 1000, 1)
        return {
            "success": False,
            "sql": limited,
            "error": str(e),
            "execution_time_ms": elapsed_ms,
        }

    # Convert DuckDB/decimal/date types to JSON-safe values
    def to_jsonable(v):
        if hasattr(v, "isoformat"):
            return v.isoformat()
        try:
            import decimal
            if isinstance(v, decimal.Decimal):
                return float(v)
        except ImportError:
            pass
        return v

    result_rows = [
        {col: to_jsonable(val) for col, val in zip(columns, row)} for row in rows
    ]

    return {
        "success": True,
        "sql": limited,
        "columns": columns,
        "rows": result_rows,
        "row_count": len(result_rows),
        "execution_time_ms": elapsed_ms,
    }
