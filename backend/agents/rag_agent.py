"""
RAG Agent (answer synthesis half -- retrieval lives in backend/rag/retrieve.py)
and the SQL+RAG combined agent (spec section 23/31).
"""
from backend.rag.retrieve import retrieve, RAGIndexNotBuiltError
from backend.services.claude_client import call_claude, ClaudeAPIError, ClaudeNotConfiguredError
from backend.agents.sql_agent import answer_sql_question

RAG_ANSWER_SYSTEM_PROMPT = """You are the RAG Agent. Answer the user's question using ONLY the provided
document excerpts. Do not use outside knowledge. If the excerpts don't contain the answer, say so plainly.
Cite which excerpt(s) you used by their source name. Keep the answer to 2-4 sentences. No markdown headers."""

SQL_RAG_COMBINE_SYSTEM_PROMPT = """You are combining a real SQL query result (DATA FINDING) with retrieved
documentation (DOCUMENT FINDING) to answer the user's question. Write a short COMBINED ANSWER (2-4 sentences)
that connects the two. Do not invent numbers not present in the data finding. If the documentation doesn't
actually relate to the data finding, say so honestly rather than forcing a connection."""


def answer_rag_question(question: str, top_k: int = 5) -> dict:
    try:
        chunks = retrieve(question, top_k=top_k)
    except RAGIndexNotBuiltError as e:
        return {"success": False, "error": str(e)}

    if not chunks:
        return {
            "success": True, "question": question, "answer": "No relevant documentation was found for this question.",
            "sources": [], "degraded_mode": False,
        }

    context = "\n\n".join(f"[{c['source']}, {c['location']}]: {c['text']}" for c in chunks)
    prompt = f"QUESTION: {question}\n\nDOCUMENT EXCERPTS:\n{context}"

    try:
        answer = call_claude(RAG_ANSWER_SYSTEM_PROMPT, prompt, max_tokens=400)
        degraded = False
    except (ClaudeAPIError, ClaudeNotConfiguredError):
        # Degraded mode: surface the raw top excerpt instead of a synthesized answer.
        top = chunks[0]
        answer = (f"(Answer synthesis unavailable -- Claude API not configured.) "
                  f"Most relevant excerpt from {top['source']} ({top['location']}): {top['text'][:300]}")
        degraded = True

    return {
        "success": True,
        "question": question,
        "answer": answer,
        "sources": [{"source": c["source"], "location": c["location"], "relevance_score": c["relevance_score"]} for c in chunks],
        "degraded_mode": degraded,
    }


def answer_sql_rag_question(question: str) -> dict:
    """Spec section 23/31: combine a real SQL finding with a real document finding."""
    sql_result = answer_sql_question(question)
    rag_result = answer_rag_question(question, top_k=3)

    data_finding = None
    if sql_result.get("success"):
        data_finding = {
            "sql": sql_result["sql"],
            "rows": sql_result["rows"],
            "row_count": sql_result["row_count"],
            "explanation": sql_result["explanation"],
        }

    document_finding = None
    if rag_result.get("success") and rag_result.get("sources"):
        document_finding = {
            "answer": rag_result["answer"],
            "sources": rag_result["sources"],
        }

    combined_answer = None
    if data_finding and document_finding:
        prompt = (
            f"QUESTION: {question}\n\n"
            f"DATA FINDING (from SQL execution): {data_finding['explanation']}\n\n"
            f"DOCUMENT FINDING (from retrieved documentation): {document_finding['answer']}"
        )
        try:
            combined_answer = call_claude(SQL_RAG_COMBINE_SYSTEM_PROMPT, prompt, max_tokens=350)
        except (ClaudeAPIError, ClaudeNotConfiguredError):
            combined_answer = (
                "(Combined synthesis unavailable -- Claude API not configured.) "
                "See the separate DATA FINDING and DOCUMENT FINDING below."
            )
    elif data_finding and not document_finding:
        combined_answer = data_finding["explanation"] + " (No related documentation was found.)"
    elif document_finding and not data_finding:
        combined_answer = document_finding["answer"] + " (No SQL data was available for this question.)"
    else:
        combined_answer = "Neither a data finding nor a document finding could be produced for this question."

    return {
        "success": bool(data_finding or document_finding),
        "question": question,
        "data_finding": data_finding,
        "document_finding": document_finding,
        "combined_answer": combined_answer,
        "sql_agent_trace": sql_result.get("trace", []),
    }
