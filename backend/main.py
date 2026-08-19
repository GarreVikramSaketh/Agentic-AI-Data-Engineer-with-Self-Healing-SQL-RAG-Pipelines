"""
AIDE FastAPI backend entry point.

Run with:
    uvicorn backend.main:app --reload --port 8000
"""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from backend.core.config import settings
from backend.services import schema_service
from backend.services.claude_client import test_connection as claude_test_connection
from backend.agents.planner_agent import plan_request
from backend.agents.sql_agent import answer_sql_question
from backend.agents.rag_agent import answer_rag_question, answer_sql_rag_question
from backend.quality import quality_service
from backend.pipelines import pipeline_service
from backend.rag.retrieve import RAGIndexNotBuiltError

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("aide.main")

app = FastAPI(title="AIDE — Autonomous Intelligent Data Engineer", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------- schemas ---
class AskRequest(BaseModel):
    question: str


class QualityRequest(BaseModel):
    table: str


class PipelineRunRequest(BaseModel):
    simulate_failure: bool = False


# ------------------------------------------------------------------ health --
@app.get("/api/health")
def health():
    try:
        catalog = schema_service.get_full_catalog()
        db_ok = len(catalog) > 0
    except Exception as e:
        db_ok = False
        logger.error(f"DB health check failed: {e}")

    claude_status = claude_test_connection()

    return {
        "status": "ok" if db_ok else "degraded",
        "database": {"connected": db_ok, "tables": len(schema_service.get_full_catalog()) if db_ok else 0},
        "claude": claude_status,
        "environment": settings.APP_ENV,
    }


# ------------------------------------------------------------ schema pages --
@app.get("/api/schema")
def get_schema():
    return {"tables": list(schema_service.get_full_catalog().values())}


@app.get("/api/schema/{table_name}")
def get_table_schema(table_name: str):
    catalog = schema_service.get_full_catalog()
    if table_name not in catalog:
        raise HTTPException(status_code=404, detail=f"Table '{table_name}' not found")
    return catalog[table_name]


@app.get("/api/schema-summary/row-counts")
def row_counts():
    return schema_service.get_row_counts()


# ------------------------------------------------------------- AI analytics -
@app.post("/api/ask")
def ask(req: AskRequest):
    """
    Main entry point (spec section 28). Routes through the Planner Agent,
    then dispatches to the SQL Agent, RAG Agent, or SQL+RAG combined agent.
    """
    if not req.question or not req.question.strip():
        raise HTTPException(status_code=400, detail="question must not be empty")

    plan = plan_request(req.question)
    task_type = plan.get("task_type", "sql")

    if task_type == "rag":
        result = answer_rag_question(req.question)
    elif task_type == "sql_rag":
        result = answer_sql_rag_question(req.question)
    else:
        result = answer_sql_question(req.question)

    return {"plan": plan, "result": result}


@app.post("/api/sql/ask")
def sql_ask(req: AskRequest):
    """Direct SQL-agent-only endpoint (used by the SQL page)."""
    return answer_sql_question(req.question)


@app.post("/api/rag/ask")
def rag_ask(req: AskRequest):
    try:
        return answer_rag_question(req.question)
    except RAGIndexNotBuiltError as e:
        raise HTTPException(status_code=503, detail=str(e))


# ----------------------------------------------------------------- quality --
@app.get("/api/quality/{table_name}")
def quality_report(table_name: str):
    report = quality_service.run_quality_report(table_name)
    if "error" in report:
        raise HTTPException(status_code=404, detail=report["error"])
    return report


@app.get("/api/quality-dashboard")
def quality_dashboard():
    return {"reports": quality_service.run_quality_report_all_fact_tables()}


# ---------------------------------------------------------------- pipeline --
@app.post("/api/pipeline/run")
def run_pipeline(req: PipelineRunRequest):
    run = pipeline_service.create_and_run_sales_pipeline(simulate_failure=req.simulate_failure)
    return run


@app.get("/api/pipeline/runs")
def list_pipeline_runs():
    return {"runs": pipeline_service.list_runs()}


@app.get("/api/pipeline/runs/{run_id}")
def get_pipeline_run(run_id: str):
    run = pipeline_service.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


# ------------------------------------------------------------------- dash ---
@app.get("/api/dashboard")
def dashboard_summary():
    catalog = schema_service.get_full_catalog()
    runs = pipeline_service.list_runs()[:5]
    return {
        "tables": len(catalog),
        "recent_pipeline_runs": runs,
        "quality_summary": quality_service.run_quality_report_all_fact_tables(),
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=True)
