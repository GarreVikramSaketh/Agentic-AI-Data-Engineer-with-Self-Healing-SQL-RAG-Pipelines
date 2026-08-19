"""
RAG Agent — retrieval half.

Loads the local TF-IDF index (built by ingest.py) and retrieves the top-k
most relevant document chunks for a query using real cosine similarity.
No fabricated documents, no network calls.
"""
import json
import pickle
import re
import functools
from sklearn.metrics.pairwise import cosine_similarity
from backend.core.config import PROJECT_ROOT

INDEX_DIR = PROJECT_ROOT / "data" / "rag_index"


class RAGIndexNotBuiltError(Exception):
    pass


@functools.lru_cache(maxsize=1)
def _load_index():
    vec_path = INDEX_DIR / "vectorizer.pkl"
    mat_path = INDEX_DIR / "matrix.pkl"
    doc_path = INDEX_DIR / "documents.json"
    if not (vec_path.exists() and mat_path.exists() and doc_path.exists()):
        raise RAGIndexNotBuiltError(
            "RAG index not found. Run: python3 backend/rag/ingest.py"
        )
    with open(vec_path, "rb") as f:
        vectorizer = pickle.load(f)
    with open(mat_path, "rb") as f:
        matrix = pickle.load(f)
    with open(doc_path, "r") as f:
        documents = json.load(f)
    return vectorizer, matrix, documents


def retrieve(query: str, top_k: int = 5) -> list[dict]:
    vectorizer, matrix, documents = _load_index()
    query_vec = vectorizer.transform([query])
    similarities = cosine_similarity(query_vec, matrix).flatten()

    # Exact-match boost: if the question names a real table verbatim (e.g.
    # "store_sales"), guarantee that table's own schema-doc chunk is
    # surfaced, since a direct name match is a stronger signal than TF-IDF
    # cosine similarity alone can capture for short structured documents.
    mentioned_tables = set(re.findall(r"[a-z_]+", query.lower()))
    for idx, doc in enumerate(documents):
        if doc.get("source_type") == "schema_doc":
            table_name = doc["location"].replace("table:", "")
            if table_name in mentioned_tables:
                similarities[idx] = max(similarities[idx], 0.99)

    ranked_indices = similarities.argsort()[::-1][:top_k]

    results = []
    for idx in ranked_indices:
        score = float(similarities[idx])
        if score <= 0:
            continue
        doc = documents[idx]
        results.append({
            "text": doc["text"],
            "source": doc["source"],
            "location": doc["location"],
            "relevance_score": round(score, 4),
        })
    return results
