#!/usr/bin/env bash
# AIDE — full TPC-DS + RAG index setup.
# Rebuilds exactly what was verified during development: compiles the
# official TPC-DS dsdgen tool, generates scale-factor-1 data (~1.2GB,
# ~19.5M rows across 25 tables), loads it into a local DuckDB warehouse,
# and builds the local RAG index from the official spec + live schema.
#
# Usage: bash scripts/setup_tpcds.sh [scale_factor]
#   scale_factor defaults to 1 (roughly 1GB of source data, ~20M rows).
#   Use a smaller value like 0 (a few MB) for a very fast sanity-check setup,
#   or a larger value (e.g. 3) if your laptop has plenty of RAM/disk and you
#   want a bigger warehouse. Scale 1 is what this project was developed and
#   tested against.

set -e
SCALE=${1:-1}
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

echo "=== AIDE TPC-DS setup (scale factor $SCALE) ==="

echo "--- checking for bison/flex (required to build dsdgen) ---"
if ! command -v bison >/dev/null || ! command -v flex >/dev/null; then
  echo "bison/flex not found. Install them, e.g.:"
  echo "  Ubuntu/Debian: sudo apt-get install -y bison flex build-essential"
  echo "  macOS:         brew install bison flex"
  exit 1
fi

echo "--- building dsdgen from the official TPC-DS source (vendor/tpcds_tools) ---"
cd vendor/tpcds_tools
# Modern GCC defaults to -fno-common, which breaks this ~2001-era C source
# (multiple global tentative definitions across .c files). This patch is the
# standard, well-known fix and does not alter TPC-DS logic.
if ! grep -q "\-fcommon" Makefile.suite; then
  sed -i.bak 's/LINUX_CFLAGS\t= -g -Wall/LINUX_CFLAGS\t= -g -Wall -fcommon -Wno-implicit-function-declaration/' Makefile.suite
fi
make -f Makefile.suite clean >/dev/null 2>&1 || true
make -f Makefile.suite dsdgen
cd "$PROJECT_ROOT"

echo "--- generating TPC-DS data (scale $SCALE) into data/raw ---"
mkdir -p data/raw
./vendor/tpcds_tools/dsdgen -SCALE "$SCALE" -DIR data/raw -FORCE Y -QUIET Y -DISTRIBUTIONS vendor/tpcds_tools/tpcds.idx

echo "--- loading into local DuckDB warehouse (data/aide.duckdb) ---"
python3 scripts/load_tpcds_duckdb.py --raw-dir data/raw --db-path data/aide.duckdb --schema-sql backend/database/tpcds_schema.sql

echo "--- building local RAG index (TPC-DS spec + live schema docs) ---"
python3 backend/rag/ingest.py

echo ""
echo "=== Setup complete ==="
echo "Warehouse: data/aide.duckdb"
echo "RAG index: data/rag_index/"
echo "Next: configure .env with your ANTHROPIC_API_KEY, then run the backend and frontend (see README.md)"
