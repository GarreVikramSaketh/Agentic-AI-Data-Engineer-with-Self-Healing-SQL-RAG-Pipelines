"""
Planner Agent + SQL/RAG Router (combined -- the router IS the planner's
classification output, per spec section 24).

Returns a structured plan:
{
  "task_type": "sql" | "rag" | "sql_rag" | "pipeline" | "data_quality",
  "requires_sql": bool,
  "requires_rag": bool,
  "visualization": "bar_chart" | "line_chart" | "histogram" | "scatter_plot" | "table" | null
}
"""
import json
import re
from backend.services.claude_client import call_claude, ClaudeAPIError, ClaudeNotConfiguredError

PLANNER_SYSTEM_PROMPT = """You are the Planner Agent in a data engineering assistant for a TPC-DS retail data warehouse.

Classify the user's question and return ONLY a JSON object (no markdown, no prose) with this exact shape:
{
  "task_type": "sql" | "rag" | "sql_rag" | "pipeline" | "data_quality",
  "requires_sql": true|false,
  "requires_rag": true|false,
  "visualization": "bar_chart" | "line_chart" | "histogram" | "scatter_plot" | "table" | null,
  "reasoning": "one short sentence"
}

Rules:
- "sql": question asks about actual data/metrics/numbers (e.g. "which region had the highest sales?", "how many sales in July?")
- "rag": question asks what a term/table/column MEANS or about documentation/methodology (e.g. "what does store_sales represent?")
- "sql_rag": question needs both real data AND documentation context (e.g. "why did sales decrease according to the data and documentation?")
- "pipeline": question asks to create/run/check a data pipeline
- "data_quality": question asks about data quality, validation, or checks
- visualization: pick "bar_chart" for comparisons across categories, "line_chart" for time trends,
  "histogram" for distributions, "scatter_plot" for relationships between two numeric variables,
  "table" if a chart doesn't clearly apply, null if the question isn't about SQL results at all.
"""

_FALLBACK_SQL_KEYWORDS = ("sales", "revenue", "how many", "how much", "highest", "lowest",
                           "total", "average", "count", "top", "compare", "trend")
_FALLBACK_RAG_KEYWORDS = ("what does", "what is", "represent", "mean", "definition", "documentation")


def _heuristic_fallback(question: str) -> dict:
    """Used only if the Claude call itself fails (network/API down) -- keeps the
    app usable in a degraded mode rather than crashing, per spec section 44."""
    q = question.lower()
    has_sql = any(k in q for k in _FALLBACK_SQL_KEYWORDS)
    has_rag = any(k in q for k in _FALLBACK_RAG_KEYWORDS)
    if has_sql and has_rag:
        task_type = "sql_rag"
    elif has_rag:
        task_type = "rag"
    else:
        task_type = "sql"
        has_sql = True
    return {
        "task_type": task_type,
        "requires_sql": has_sql,
        "requires_rag": has_rag,
        "visualization": "bar_chart" if has_sql else None,
        "reasoning": "Fallback heuristic classification (Claude API unavailable).",
        "degraded_mode": True,
    }


def plan_request(question: str) -> dict:
    try:
        raw = call_claude(PLANNER_SYSTEM_PROMPT, question, max_tokens=300)
        json_match = re.search(r"\{.*\}", raw, re.DOTALL)
        if not json_match:
            raise ValueError(f"Planner did not return JSON: {raw[:200]}")
        plan = json.loads(json_match.group(0))
        plan.setdefault("degraded_mode", False)
        return plan
    except (ClaudeAPIError, ClaudeNotConfiguredError):
        return _heuristic_fallback(question)
    except (ValueError, json.JSONDecodeError):
        return _heuristic_fallback(question)
