"""
DuckDB connection management.
Read-only connections are used for all user-facing query execution.
A single read-write connection is used only by controlled internal
pipeline/repair operations (never directly by the LLM).
"""
import duckdb
import threading
from backend.core.config import settings


class DuckDBManager:
    """
    DuckDB doesn't allow concurrent read-write connections from multiple
    processes, but does allow multiple read-only connections. We keep a
    lock around write operations issued by our own controlled pipeline code.
    """

    def __init__(self, db_path: str):
        self.db_path = db_path
        self._write_lock = threading.Lock()

    def read_only_connection(self):
        return duckdb.connect(self.db_path, read_only=True)

    def write_connection(self):
        # Only used internally by pipeline/repair services, never exposed
        # directly to user input or the LLM.
        return duckdb.connect(self.db_path, read_only=False)

    def execute_readonly(self, sql: str, params: list | None = None):
        con = self.read_only_connection()
        try:
            if params:
                result = con.execute(sql, params)
            else:
                result = con.execute(sql)
            columns = [d[0] for d in result.description] if result.description else []
            rows = result.fetchall()
            return columns, rows
        finally:
            con.close()


db_manager = DuckDBManager(settings.DUCKDB_PATH)
