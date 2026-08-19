#!/usr/bin/env python3
"""
RAG document ingestion.

Sources (both real, never fabricated):
  1. The official TPC-DS specification PDF (the user's own copy, extracted
     from the supplied TPC-DS zip) -- general benchmark/methodology docs.
  2. Table/column business documentation generated directly from the live
     DuckDB schema + the DDL-derived PK/FK metadata (schema_service) -- this
     is real metadata about the user's actual warehouse, not invented text.

Chunks are embedded with a local TF-IDF vectorizer (scikit-learn) so the
whole RAG pipeline runs offline with no external API/network dependency for
retrieval. Claude is only used downstream to compose the final answer from
retrieved chunks.
"""
import json
import pickle
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from sklearn.feature_extraction.text import TfidfVectorizer
from backend.core.config import settings, PROJECT_ROOT
from backend.services.schema_service import get_full_catalog

INDEX_DIR = PROJECT_ROOT / "data" / "rag_index"
DOCS_DIR = Path(settings.DOCUMENTS_DIR)

# Structural boilerplate that repeats identically across every generated
# schema doc ("Table X. Primary key: .. Columns: .. Foreign keys: ..").
# Left in the raw text (still readable/useful), but excluded from the TF-IDF
# vocabulary so it can't dominate similarity scores over the actually
# distinguishing content (table/column names).
STRUCTURAL_STOPWORDS = [
    "table", "primary", "key", "columns", "column", "foreign", "keys",
    "references", "none", "defined",
]


def chunk_text(text: str, chunk_size: int = 800, overlap: int = 150) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        start = end - overlap
    return [c for c in chunks if len(c.strip()) > 50]


def extract_spec_pdf(pdf_path: Path) -> list[dict]:
    import pypdf
    reader = pypdf.PdfReader(str(pdf_path))
    docs = []
    for page_num, page in enumerate(reader.pages):
        text = page.extract_text() or ""
        if len(text.strip()) < 100:
            continue
        for chunk in chunk_text(text):
            docs.append({
                "source": "TPC-DS Specification v4.0.0",
                "source_type": "official_spec",
                "location": f"page {page_num + 1}",
                "text": chunk,
            })
    return docs


def generate_schema_docs() -> list[dict]:
    """Real documentation generated from the live schema catalog (PK/FK/columns)."""
    catalog = get_full_catalog()
    docs = []
    for table_name, meta in catalog.items():
        col_lines = ", ".join(c["name"] for c in meta["columns"])
        fk_lines = "; ".join(
            f"{fk['column']} references {fk['references_table']}.{fk['references_column']}"
            for fk in meta["foreign_keys"]
        )
        text = (
            f"Table {table_name}. {meta['description']} "
            f"Primary key: {', '.join(meta['primary_key']) or 'none defined'}. "
            f"Columns: {col_lines}. "
            f"Foreign keys: {fk_lines or 'none'}."
        )
        docs.append({
            "source": "AIDE Schema Documentation (generated from live warehouse catalog)",
            "source_type": "schema_doc",
            "location": f"table:{table_name}",
            "text": text,
        })
    return docs


def build_index():
    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    all_docs = []

    local_spec_copy = DOCS_DIR / "tpcds_specification_4.0.0.pdf"
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    if local_spec_copy.exists():
        print(f"Extracting {local_spec_copy}...")
        all_docs += extract_spec_pdf(local_spec_copy)
    else:
        print(f"WARNING: {local_spec_copy} not found, skipping spec ingestion. "
              f"(It should already be in data/documents/ as part of this project.)")

    print("Generating schema documentation from live catalog...")
    all_docs += generate_schema_docs()

    print(f"Total chunks: {len(all_docs)}")

    texts = [d["text"] for d in all_docs]
    from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS
    custom_stop_words = list(ENGLISH_STOP_WORDS) + STRUCTURAL_STOPWORDS
    vectorizer = TfidfVectorizer(
        max_features=20000,
        stop_words=custom_stop_words,
        ngram_range=(1, 2),
        sublinear_tf=True,  # dampens the effect of a term repeated many times in one chunk
    )
    matrix = vectorizer.fit_transform(texts)

    with open(INDEX_DIR / "vectorizer.pkl", "wb") as f:
        pickle.dump(vectorizer, f)
    with open(INDEX_DIR / "matrix.pkl", "wb") as f:
        pickle.dump(matrix, f)
    with open(INDEX_DIR / "documents.json", "w") as f:
        json.dump(all_docs, f)

    print(f"Index built: {INDEX_DIR}")


if __name__ == "__main__":
    build_index()
