import { useState } from "react";
import { api } from "../services/api";
import { Card, LoadingSpinner, ErrorBanner, PageHeader } from "../components/ui";

export default function KnowledgePage() {
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  const ask = async () => {
    if (!question.trim()) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const res = await api.ragAsk(question);
      setResult(res);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="p-8">
      <PageHeader
        title="Knowledge / RAG"
        subtitle="Ask about the TPC-DS specification or the warehouse schema — answers are grounded in retrieved documents, never invented."
      />

      <Card className="mb-6">
        <div className="flex gap-3">
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && ask()}
            placeholder="What does store_sales represent?"
            className="flex-1 rounded-lg border border-slate-700 bg-slate-800 px-4 py-3 text-white placeholder-slate-500 outline-none focus:border-brand-500"
          />
          <button onClick={ask} disabled={loading} className="rounded-lg bg-brand-500 px-6 py-3 font-medium text-white hover:bg-brand-400 disabled:opacity-50">
            Ask
          </button>
        </div>
      </Card>

      {loading && <LoadingSpinner label="Retrieving relevant documents..." />}
      {error && <ErrorBanner message={error} />}

      {result?.success && (
        <div className="space-y-6">
          <Card>
            <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Answer</p>
            <p className="text-lg text-white">{result.answer}</p>
          </Card>

          <Card>
            <p className="mb-3 text-xs font-semibold uppercase tracking-wide text-slate-500">
              Retrieved Sources ({result.sources?.length ?? 0})
            </p>
            <div className="space-y-2">
              {result.sources?.map((s: any, i: number) => (
                <div key={i} className="flex items-center justify-between rounded-lg border border-slate-800 px-3 py-2 text-sm">
                  <div>
                    <p className="text-slate-300">{s.source}</p>
                    <p className="text-xs text-slate-500">{s.location}</p>
                  </div>
                  <span className="text-xs text-slate-500">score {s.relevance_score}</span>
                </div>
              ))}
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
