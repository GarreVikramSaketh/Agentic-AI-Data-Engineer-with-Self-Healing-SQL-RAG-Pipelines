"""
SQL Agent.

Workflow (per spec section 15):
  question -> find relevant tables (schema_service) -> build scoped schema
  snippet -> Claude generates SQL -> validate_sql (AST-based safety) ->
  execute_validated_sql (real DuckDB execution) -> Claude explains the result.

Claude NEVER executes SQL directly. It only returns a SQL string, which then
goes through the exact same validation/execution path regardless of source.
"""
import re
from backend.services.claude_client import call_claude, ClaudeAPIError, ClaudeNotConfiguredError
from backend.services.schema_service import find_relevant_tables, get_schema_snippet_for_llm
from backend.services.sql_service import validate_sql, execute_validated_sql, SQLValidationError

SQL_GEN_SYSTEM_PROMPT = """You are the SQL Agent for a TPC-DS retail data warehouse running on DuckDB.

You will be given a natural-language question and a scoped schema (only the relevant tables).
Generate a single valid DuckDB SELECT statement that answers the question.

Rules:
- Output ONLY the SQL statement, no markdown fences, no prose, no explanation.
- Only use SELECT. Never write DROP/DELETE/UPDATE/INSERT/ALTER/TRUNCATE.
- Only use tables/columns that appear in the provided schema.
- Use explicit JOINs with the foreign keys shown in the schema.
- Round decimal money columns to 2 places with ROUND(..., 2).
- Add a sensible ORDER BY and LIMIT for "highest/lowest/top" style questions.
- date_dim.d_year, d_moy (month of year), d_qoy (quarter) are useful for time-based questions;
  join fact tables to date_dim via the *_sold_date_sk / *_date_sk foreign key.
"""

EXPLAIN_SYSTEM_PROMPT = """You are the Analytics Agent. You will be given a user's question, the SQL that was
run, and the actual result rows (already computed -- these are real numbers, never invent your own).
Write a short (2-4 sentence) plain-English answer to the question, citing the actual numbers from the
result. If the result is empty, say so plainly. Do not repeat the SQL. Do not use markdown headers."""


class SQLAgentError(Exception):
    pass


def _strip_sql_fences(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```(sql)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def generate_sql(question: str) -> dict:
    """Returns {sql, relevant_tables, schema_used, degraded_mode}."""
    relevant_tables = find_relevant_tables(question)
    schema_snippet = get_schema_snippet_for_llm(relevant_tables)

    prompt = f"SCHEMA:\n{schema_snippet}\n\nQUESTION: {question}\n\nSQL:"
    try:
        raw_sql = call_claude(SQL_GEN_SYSTEM_PROMPT, prompt, max_tokens=600)
        sql = _strip_sql_fences(raw_sql)
        return {"sql": sql, "relevant_tables": relevant_tables, "degraded_mode": False}
    except (ClaudeAPIError, ClaudeNotConfiguredError) as e:
        raise SQLAgentError(
            f"Could not generate SQL: Claude API is unavailable ({e}). "
            f"Configure ANTHROPIC_API_KEY in .env to enable natural-language SQL generation."
        )


def explain_result(question: str, sql: str, result: dict) -> str:
    if not result.get("success"):
        return f"The query failed to execute: {result.get('error', 'unknown error')}"
    if result["row_count"] == 0:
        return "The query executed successfully but returned no rows."

    sample_rows = result["rows"][:20]
    prompt = (
        f"QUESTION: {question}\n\nSQL:\n{sql}\n\n"
        f"RESULT ({result['row_count']} rows, showing up to 20):\n{sample_rows}"
    )
    try:
        return call_claude(EXPLAIN_SYSTEM_PROMPT, prompt, max_tokens=300)
    except (ClaudeAPIError, ClaudeNotConfiguredError):
        # Degraded mode: return a plain, still-real (non-fabricated) summary.
        cols = ", ".join(result["columns"])
        return (f"(Explanation unavailable -- Claude API not configured.) "
                f"Query returned {result['row_count']} row(s) with columns: {cols}. "
                f"First row: {sample_rows[0] if sample_rows else 'n/a'}")


def answer_sql_question(question: str) -> dict:
    """Full SQL Agent pipeline. Never raises for expected failure modes --
    always returns a structured result the API layer can serve to the frontend."""
    trace = []

    try:
        gen = generate_sql(question)
    except SQLAgentError as e:
        return {"success": False, "stage": "sql_generation", "error": str(e), "trace": trace}
    trace.append("Question classified")
    trace.append(f"Relevant tables identified: {', '.join(gen['relevant_tables'])}")
    trace.append("SQL generated")

    try:
        validated_sql = validate_sql(gen["sql"])
    except SQLValidationError as e:
        return {
            "success": False, "stage": "sql_validation", "error": str(e),
            "generated_sql": gen["sql"], "trace": trace,
        }
    trace.append("SQL validated (read-only, single statement)")

    result = execute_validated_sql(validated_sql)
    if not result["success"]:
        trace.append(f"SQL execution FAILED: {result['error']}")
        return {
            "success": False, "stage": "sql_execution", "error": result["error"],
            "generated_sql": validated_sql, "trace": trace,
        }
    trace.append(f"Query executed ({result['row_count']} rows, {result['execution_time_ms']}ms)")

    explanation = explain_result(question, validated_sql, result)
    trace.append("Explanation generated")

    return {
        "success": True,
        "question": question,
        "sql": result["sql"],
        "columns": result["columns"],
        "rows": result["rows"],
        "row_count": result["row_count"],
        "execution_time_ms": result["execution_time_ms"],
        "explanation": explanation,
        "relevant_tables": gen["relevant_tables"],
        "trace": trace,
    }
