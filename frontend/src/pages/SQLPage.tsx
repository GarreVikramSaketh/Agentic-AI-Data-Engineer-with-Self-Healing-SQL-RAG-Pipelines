import { useState } from "react";
import { api } from "../services/api";
import { Card, LoadingSpinner, ErrorBanner, PageHeader, StatusBadge } from "../components/ui";

export default function SQLPage() {
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const run = async () => {
    if (!question.trim()) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const res = await api.sqlAsk(question);
      setResult(res);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  };

  const copySQL = () => {
    if (result?.sql) {
      navigator.clipboard.writeText(result.sql);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    }
  };

  return (
    <div className="p-8">
      <PageHeader title="SQL" subtitle="Natural language → generated, validated, executed SQL." />

      <Card className="mb-6">
        <div className="flex gap-3">
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && run()}
            placeholder="Ask a data question..."
            className="flex-1 rounded-lg border border-slate-700 bg-slate-800 px-4 py-3 text-white placeholder-slate-500 outline-none focus:border-brand-500"
          />
          <button onClick={run} disabled={loading} className="rounded-lg bg-brand-500 px-6 py-3 font-medium text-white hover:bg-brand-400 disabled:opacity-50">
            Run
          </button>
        </div>
      </Card>

      {loading && <LoadingSpinner label="Generating and executing SQL..." />}
      {error && <ErrorBanner message={error} />}

      {result && !result.success && (
        <ErrorBanner message={`(${result.stage}) ${result.error}`} />
      )}

      {result?.success && (
        <div className="space-y-6">
          <Card>
            <div className="mb-2 flex items-center justify-between">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Generated SQL</p>
              <button onClick={copySQL} className="text-xs text-brand-400 hover:underline">
                {copied ? "Copied!" : "Copy"}
              </button>
            </div>
            <pre className="overflow-x-auto rounded-lg bg-slate-950 p-4 text-xs text-emerald-300">{result.sql}</pre>
          </Card>

          <Card>
            <div className="flex gap-6 text-sm text-slate-300">
              <span>Status: <StatusBadge status="SUCCESS" /></span>
              <span>Execution Time: {result.execution_time_ms}ms</span>
              <span>Rows Returned: {result.row_count}</span>
            </div>
          </Card>

          <Card>
            <p className="mb-3 text-xs font-semibold uppercase tracking-wide text-slate-500">Result Table</p>
            <div className="max-h-96 overflow-auto rounded-lg border border-slate-800">
              <table className="w-full text-sm">
                <thead className="bg-slate-800/50">
                  <tr>{result.columns.map((c: string) => <th key={c} className="px-3 py-2 text-left text-slate-400">{c}</th>)}</tr>
                </thead>
                <tbody>
                  {result.rows.map((r: any, i: number) => (
                    <tr key={i} className="border-t border-slate-800">
                      {result.columns.map((c: string) => <td key={c} className="px-3 py-1.5 text-slate-300">{String(r[c])}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
