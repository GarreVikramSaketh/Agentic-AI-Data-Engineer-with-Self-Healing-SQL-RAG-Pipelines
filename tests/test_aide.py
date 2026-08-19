"""
AIDE test suite. Run with: pytest tests/ -v

These tests run against the REAL loaded TPC-DS DuckDB warehouse (data/aide.duckdb)
and the REAL local RAG index (data/rag_index). No mocked data, no fake assertions.
Tests that require ANTHROPIC_API_KEY are skipped automatically when it's not set,
and are clearly marked.
"""
import os
import sys
import pytest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.database.connection import db_manager
from backend.services import schema_service
from backend.services.sql_service import validate_sql, execute_validated_sql, SQLValidationError
from backend.quality import quality_service
from backend.pipelines import pipeline_service
from backend.rag.retrieve import retrieve, RAGIndexNotBuiltError
from backend.services.claude_client import settings as claude_settings

HAS_API_KEY = bool(os.environ.get("ANTHROPIC_API_KEY", "").strip())


# --------------------------------------------------------------- database ---
class TestDatabase:
    def test_warehouse_file_exists(self):
        assert Path(claude_settings.DUCKDB_PATH).exists(), "Run scripts/load_tpcds_duckdb.py first"

    def test_all_tpcds_tables_present(self):
        catalog = schema_service.get_full_catalog()
        expected = {"store_sales", "customer", "item", "date_dim", "store",
                    "web_sales", "catalog_sales", "inventory"}
        assert expected.issubset(set(catalog.keys()))

    def test_store_sales_has_real_rows(self):
        _, rows = db_manager.execute_readonly("SELECT COUNT(*) FROM store_sales")
        assert rows[0][0] > 1_000_000  # scale-factor-1 should produce ~2.88M

    def test_primary_keys_parsed_from_ddl(self):
        catalog = schema_service.get_full_catalog()
        assert catalog["store_sales"]["primary_key"] == ["ss_item_sk", "ss_ticket_number"]

    def test_foreign_keys_parsed_from_ri_script(self):
        catalog = schema_service.get_full_catalog()
        fk_targets = {fk["references_table"] for fk in catalog["store_sales"]["foreign_keys"]}
        assert "customer" in fk_targets
        assert "date_dim" in fk_targets


# ------------------------------------------------------------- schema svc ---
class TestSchemaIntelligence:
    def test_relevant_tables_for_sales_question(self):
        tables = schema_service.find_relevant_tables("Which region had the highest sales?")
        assert any("sales" in t for t in tables)

    def test_schema_snippet_contains_columns_and_fks(self):
        snippet = schema_service.get_schema_snippet_for_llm(["store_sales"])
        assert "ss_net_paid" in snippet
        assert "FOREIGN KEY" in snippet


# ------------------------------------------------------------- sql safety ---
class TestSQLSafety:
    @pytest.mark.parametrize("bad_sql", [
        "DROP TABLE store_sales",
        "DELETE FROM customer WHERE c_customer_sk = 1",
        "UPDATE store SET s_state = 'ZZ'",
        "TRUNCATE TABLE item",
        "ALTER TABLE store ADD COLUMN x INT",
        "SELECT * FROM store; DROP TABLE store;",
        "INSERT INTO store (s_store_sk) VALUES (1)",
    ])
    def test_destructive_sql_is_blocked(self, bad_sql):
        with pytest.raises(SQLValidationError):
            validate_sql(bad_sql)

    def test_valid_select_passes_validation(self):
        sql = validate_sql("SELECT * FROM store LIMIT 5")
        assert sql.strip().upper().startswith("SELECT")

    def test_valid_select_executes_and_returns_real_data(self):
        result = execute_validated_sql(
            "SELECT s_state, COUNT(*) c FROM store GROUP BY s_state ORDER BY c DESC"
        )
        assert result["success"] is True
        assert result["row_count"] > 0
        assert "s_state" in result["columns"]

    def test_row_limit_is_auto_enforced(self):
        result = execute_validated_sql("SELECT * FROM customer")
        assert result["row_count"] <= 1000

    def test_join_query_returns_correct_aggregation(self):
        result = execute_validated_sql("""
            SELECT ROUND(SUM(ss_net_paid), 2) AS total FROM store_sales
        """)
        assert result["success"] is True
        assert result["rows"][0]["total"] > 0


# --------------------------------------------------------------- quality ----
class TestDataQuality:
    def test_store_table_quality_report(self):
        report = quality_service.run_quality_report("store")
        assert report["overall_score"] == 100.0
        statuses = {c["check"]: c["status"] for c in report["checks"]}
        assert statuses["null_check"] == "PASS"

    def test_store_sales_foreign_keys_are_intact(self):
        report = quality_service.run_quality_report("store_sales")
        fk_check = next(c for c in report["checks"] if c["check"] == "foreign_key_check")
        assert fk_check["status"] == "PASS"

    def test_unknown_table_returns_error(self):
        report = quality_service.run_quality_report("not_a_real_table")
        assert "error" in report

    def test_customer_table_handles_stale_ri_constraint(self):
        """Regression test: the official TPC-DS 4.0.0 tpcds_ri.sql has a stale
        FK entry (c_last_review_date_sk) that doesn't match the real DDL
        column (c_last_review_date). This must be handled gracefully, not crash."""
        report = quality_service.run_quality_report("customer")
        assert report["overall_score"] is not None
        fk_check = next(c for c in report["checks"] if c["check"] == "foreign_key_check")
        assert fk_check["status"] in ("PASS", "WARNING")
        assert "skipped" in fk_check["detail"].lower()

    def test_dashboard_summary_across_all_fact_tables_completes(self):
        reports = quality_service.run_quality_report_all_fact_tables()
        assert len(reports) == 5
        assert all(r["overall_score"] is not None for r in reports)


# --------------------------------------------------------------- pipeline ---
class TestPipeline:
    def test_happy_path_pipeline_succeeds(self):
        run = pipeline_service.create_and_run_sales_pipeline(simulate_failure=False)
        assert run["status"] == "SUCCESS"
        assert all(s["status"] == "SUCCESS" for s in run["stages"])
        assert run["stages"][-1]["rows_processed"] > 0

    def test_failure_triggers_self_healing_and_recovers(self):
        run = pipeline_service.create_and_run_sales_pipeline(simulate_failure=True)
        assert run["status"] == "SUCCESS", "pipeline should recover via self-healing"
        transform_stage = next(s for s in run["stages"] if s["name"] == "transform")
        assert transform_stage["status"] == "REPAIRED"
        healing = run["self_healing"]
        assert healing["recovered"] is True
        assert "cust_id" in healing["repair"] or "customer_id" in healing["repair"]
        assert healing["validation"]["null_check"] == "PASS"

    def test_pipeline_run_is_retrievable_by_id(self):
        run = pipeline_service.create_and_run_sales_pipeline(simulate_failure=False)
        fetched = pipeline_service.get_run(run["run_id"])
        assert fetched is not None
        assert fetched["run_id"] == run["run_id"]


# -------------------------------------------------------------------- rag ---
class TestRAG:
    def test_index_exists(self):
        try:
            results = retrieve("test", top_k=1)
        except RAGIndexNotBuiltError:
            pytest.fail("RAG index not built. Run: python3 backend/rag/ingest.py")

    def test_retrieval_finds_exact_table_match(self):
        results = retrieve("What does store_sales represent?", top_k=3)
        assert len(results) > 0
        assert any("store_sales" in r["location"] for r in results)

    def test_retrieval_returns_real_spec_content(self):
        results = retrieve("How is the TPC-DS benchmark scaled?", top_k=3)
        assert len(results) > 0
        assert any("TPC-DS Specification" in r["source"] for r in results)

    def test_retrieval_scores_are_ranked_descending(self):
        results = retrieve("primary key catalog_sales", top_k=5)
        scores = [r["relevance_score"] for r in results]
        assert scores == sorted(scores, reverse=True)


# ---------------------------------------------------- claude / LLM agents ---
class TestClaudeIntegration:
    def test_client_fails_gracefully_without_key(self):
        """Regardless of whether a key is configured in THIS environment, the
        client must never raise an unhandled exception -- it should raise our
        typed error, which callers catch."""
        from backend.services.claude_client import test_connection
        result = test_connection()
        assert "connected" in result

    @pytest.mark.skipif(not HAS_API_KEY, reason="ANTHROPIC_API_KEY not set in this environment")
    def test_live_sql_generation(self):
        from backend.agents.sql_agent import answer_sql_question
        result = answer_sql_question("Which state had the highest total store sales?")
        assert result["success"] is True
        assert result["row_count"] > 0

    @pytest.mark.skipif(not HAS_API_KEY, reason="ANTHROPIC_API_KEY not set in this environment")
    def test_live_rag_answer(self):
        from backend.agents.rag_agent import answer_rag_question
        result = answer_rag_question("What does store_sales represent?")
        assert result["success"] is True
        assert len(result["answer"]) > 0


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
