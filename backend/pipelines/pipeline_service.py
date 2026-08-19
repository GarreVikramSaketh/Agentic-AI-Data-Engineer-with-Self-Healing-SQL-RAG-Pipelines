"""
Pipeline Agent.

Runs a real, executing ETL-style pipeline against the DuckDB warehouse:

  TPC-DS (store_sales/store/item/date_dim) -> Extract -> Transform -> Validate -> Warehouse -> Analytics

Each stage actually runs SQL/pandas and produces a materialized result
(a real table: sales_analytics_mart) plus timing/row-count/status metadata.
No stage is a UI-only placeholder.

Self-healing failure simulation: pipelines can optionally be run against a
*controlled sandbox copy* of a table with an intentionally renamed column
(customer_id -> cust_id) to demonstrate real failure detection, diagnosis,
and repair -- the original TPC-DS warehouse is never touched.
"""
import time
import uuid
from datetime import datetime, timezone
from backend.database.connection import db_manager

# In-memory run store (fine for a local single-user app; would be a table in a
# multi-user deployment). Each run holds a full stage-by-stage trace.
_RUNS: dict[str, dict] = {}


def _now():
    return datetime.now(timezone.utc).isoformat()


def _new_stage(name):
    return {"name": name, "status": "PENDING", "start_time": None, "end_time": None,
            "duration_ms": None, "rows_processed": None, "error": None, "validation": None,
            "detail": None}


def _run_stage(run, stage, fn):
    stage["status"] = "RUNNING"
    stage["start_time"] = _now()
    t0 = time.time()
    try:
        result = fn()
        stage["rows_processed"] = result.get("rows_processed")
        stage["detail"] = result.get("detail")
        stage["validation"] = result.get("validation")
        stage["status"] = "SUCCESS"
    except Exception as e:
        stage["status"] = "FAILED"
        stage["error"] = str(e)
    stage["end_time"] = _now()
    stage["duration_ms"] = round((time.time() - t0) * 1000, 1)
    return stage["status"] == "SUCCESS"


def create_and_run_sales_pipeline(simulate_failure: bool = False) -> dict:
    """
    Real pipeline execution. If simulate_failure=True, the Transform stage
    is intentionally pointed at a broken sandbox column name so the
    Failure Analysis / Self-Healing agents have a genuine problem to solve.
    """
    run_id = str(uuid.uuid4())[:8]
    stages = [_new_stage(n) for n in
              ["extract", "transform", "validate", "warehouse", "analytics"]]
    run = {"run_id": run_id, "pipeline": "sales_analytics_pipeline",
           "started_at": _now(), "stages": stages, "status": "RUNNING",
           "simulate_failure": simulate_failure}
    _RUNS[run_id] = run

    con = db_manager.write_connection()
    try:
        # -------- EXTRACT --------
        def extract():
            con.execute("""
                CREATE OR REPLACE TEMP TABLE stg_sales_extract AS
                SELECT ss_item_sk, ss_store_sk, ss_customer_sk, ss_sold_date_sk,
                       ss_quantity, ss_net_paid, ss_net_profit
                FROM store_sales
                WHERE ss_net_paid IS NOT NULL
            """)
            n = con.execute("SELECT COUNT(*) FROM stg_sales_extract").fetchone()[0]
            return {"rows_processed": n, "detail": "Extracted store_sales fact rows into staging"}

        if not _run_stage(run, stages[0], extract):
            return _finish_failed(run)

        # -------- TRANSFORM --------
        # In "simulate_failure" mode, we intentionally reference a column that
        # doesn't exist in a *sandbox* copy of `customer`, to create a real,
        # naturally-occurring SQL error for the self-healing demo.
        if simulate_failure:
            con.execute("""
                CREATE OR REPLACE TEMP TABLE stg_customer_sandbox AS
                SELECT c_customer_sk AS cust_id, c_customer_id, c_first_name, c_last_name
                FROM customer
            """)

        def transform():
            if simulate_failure:
                # This column genuinely does not exist in stg_customer_sandbox
                # (it's named cust_id there) -- DuckDB will raise a real error.
                con.execute("""
                    CREATE OR REPLACE TEMP TABLE stg_sales_transform AS
                    SELECT e.*, c.customer_id, i.i_category, i.i_brand, d.d_year, d.d_moy
                    FROM stg_sales_extract e
                    JOIN stg_customer_sandbox c ON e.ss_customer_sk = c.customer_id
                    JOIN item i ON e.ss_item_sk = i.i_item_sk
                    JOIN date_dim d ON e.ss_sold_date_sk = d.d_date_sk
                """)
            else:
                con.execute("""
                    CREATE OR REPLACE TEMP TABLE stg_sales_transform AS
                    SELECT e.*, c.c_customer_id AS customer_id, i.i_category, i.i_brand, d.d_year, d.d_moy
                    FROM stg_sales_extract e
                    JOIN customer c ON e.ss_customer_sk = c.c_customer_sk
                    JOIN item i ON e.ss_item_sk = i.i_item_sk
                    JOIN date_dim d ON e.ss_sold_date_sk = d.d_date_sk
                """)
            n = con.execute("SELECT COUNT(*) FROM stg_sales_transform").fetchone()[0]
            return {"rows_processed": n, "detail": "Joined item/customer/date dimensions onto sales facts"}

        if not _run_stage(run, stages[1], transform):
            # Real failure occurred -- hand off to failure analysis / self-healing.
            healing_result = _attempt_self_heal(run, con)
            if not healing_result["recovered"]:
                return _finish_failed(run)
            # repair succeeded: update the stage with the real post-repair state
            stages[1]["status"] = "REPAIRED"
            stages[1]["rows_processed"] = healing_result.get("rows_after_repair")
            stages[1]["detail"] = f"Auto-repaired: {healing_result['repair']}"
            stages[1]["validation"] = healing_result.get("validation")

        # -------- VALIDATE --------
        def validate():
            null_customer = con.execute(
                "SELECT COUNT(*) FROM stg_sales_transform WHERE customer_id IS NULL"
            ).fetchone()[0]
            total = con.execute("SELECT COUNT(*) FROM stg_sales_transform").fetchone()[0]
            passed = null_customer == 0
            return {
                "rows_processed": total,
                "detail": f"Checked for NULL customer_id after join",
                "validation": {"null_customer_id_check": "PASS" if passed else "FAIL", "null_count": null_customer},
            }

        if not _run_stage(run, stages[2], validate):
            return _finish_failed(run)

        # -------- WAREHOUSE --------
        def warehouse():
            con.execute("DROP TABLE IF EXISTS sales_analytics_mart")
            con.execute("CREATE TABLE sales_analytics_mart AS SELECT * FROM stg_sales_transform")
            n = con.execute("SELECT COUNT(*) FROM sales_analytics_mart").fetchone()[0]
            return {"rows_processed": n, "detail": "Materialized sales_analytics_mart table in warehouse"}

        if not _run_stage(run, stages[3], warehouse):
            return _finish_failed(run)

        # -------- ANALYTICS --------
        def analytics():
            top = con.execute("""
                SELECT i_category, ROUND(SUM(ss_net_paid), 2) AS total_sales
                FROM sales_analytics_mart
                GROUP BY i_category ORDER BY total_sales DESC LIMIT 5
            """).fetchall()
            return {"rows_processed": len(top),
                    "detail": f"Computed top categories by sales: {top}"}

        if not _run_stage(run, stages[4], analytics):
            return _finish_failed(run)

        run["status"] = "SUCCESS"
        run["finished_at"] = _now()
        return run
    finally:
        con.close()


def _attempt_self_heal(run, con) -> dict:
    """
    Self-Healing Agent (real, deterministic diagnosis + repair for this class
    of error -- a renamed join column). This is a controlled, narrow repair:
    it only ever repairs by re-pointing a join column, and only after
    confirming the candidate column exists and the repaired query validates.
    """
    from backend.pipelines.self_healing import diagnose_and_repair
    healing = diagnose_and_repair(con, failed_stage=run["stages"][1], run=run)
    run["self_healing"] = healing
    return healing


def _finish_failed(run):
    run["status"] = "FAILED"
    run["finished_at"] = _now()
    return run


def get_run(run_id: str) -> dict | None:
    return _RUNS.get(run_id)


def list_runs() -> list:
    return sorted(_RUNS.values(), key=lambda r: r["started_at"], reverse=True)
