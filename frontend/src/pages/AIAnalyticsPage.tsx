import { useState } from "react";
import { BarChart, Bar, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from "recharts";
import { api } from "../services/api";
import { Card, LoadingSpinner, ErrorBanner, PageHeader, StatusBadge } from "../components/ui";

const EXAMPLES = [
  "Which state had the highest store sales?",
  "What does store_sales represent?",
  "Why did sales decrease according to the data and documentation?",
  "What is the primary key of catalog_sales?",
];

function ResultChart({ plan, result }: { plan: any; result: any }) {
  if (!result?.rows?.length || !result?.columns?.length) return null;
  const [labelCol, ...rest] = result.columns;
  const valueCol = rest.find((c: string) => typeof result.rows[0][c] === "number") || rest[0];
  if (!valueCol) return null;

  const data = result.rows.slice(0, 15).map((r: any) => ({ name: String(r[labelCol]), value: r[valueCol] }));

  if (plan.visualization === "line_chart") {
    return (
      <ResponsiveContainer width="100%" height={280}>
        <LineChart data={data}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey="name" stroke="#64748b" fontSize={12} />
          <YAxis stroke="#64748b" fontSize={12} />
          <Tooltip contentStyle={{ background: "#0f172a", border: "1px solid #334155" }} />
          <Line type="monotone" dataKey="value" stroke="#60a5fa" strokeWidth={2} />
        </LineChart>
      </ResponsiveContainer>
    );
  }
  return (
    <ResponsiveContainer width="100%" height={280}>
      <BarChart data={data}>
        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
        <XAxis dataKey="name" stroke="#64748b" fontSize={12} />
        <YAxis stroke="#64748b" fontSize={12} />
        <Tooltip contentStyle={{ background: "#0f172a", border: "1px solid #334155" }} />
        <Bar dataKey="value" fill="#3b82f6" radius={[4, 4, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export default function AIAnalyticsPage() {
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [response, setResponse] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const [showSQL, setShowSQL] = useState(false);
  const [showEvidence, setShowEvidence] = useState(false);

  const ask = async (q: string) => {
    if (!q.trim()) return;
    setLoading(true);
    setError(null);
    setResponse(null);
    try {
      const res = await api.ask(q);
      setResponse(res);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  };

  const result = response?.result;
  const plan = response?.plan;

  return (
    <div className="p-8">
      <PageHeader title="AI Analytics" subtitle="Ask your data anything." />

      <Card className="mb-6">
        <div className="flex gap-3">
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && ask(question)}
            placeholder="Ask your data anything..."
            className="flex-1 rounded-lg border border-slate-700 bg-slate-800 px-4 py-3 text-white placeholder-slate-500 outline-none focus:border-brand-500"
          />
          <button
            onClick={() => ask(question)}
            disabled={loading}
            className="rounded-lg bg-brand-500 px-6 py-3 font-medium text-white hover:bg-brand-400 disabled:opacity-50"
          >
            Ask
          </button>
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          {EXAMPLES.map((ex) => (
            <button
              key={ex}
              onClick={() => { setQuestion(ex); ask(ex); }}
              className="rounded-full border border-slate-700 px-3 py-1 text-xs text-slate-400 hover:border-brand-500 hover:text-brand-400"
            >
              {ex}
            </button>
          ))}
        </div>
      </Card>

      {loading && <LoadingSpinner label="Planning → generating SQL/retrieving docs → executing → explaining..." />}
      {error && <ErrorBanner message={error} />}

      {plan?.degraded_mode && (
        <div className="mb-4 rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-2 text-sm text-amber-300">
          Running in degraded mode: ANTHROPIC_API_KEY is not configured, so natural-language SQL/RAG synthesis
          is unavailable. Add your key to .env to enable full functionality.
        </div>
      )}

      {result && (
        <div className="space-y-6">
          {plan && (
            <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
              <span className="rounded-full border border-slate-700 px-2 py-0.5">task: {plan.task_type}</span>
              {plan.visualization && <span className="rounded-full border border-slate-700 px-2 py-0.5">chart: {plan.visualization}</span>}
            </div>
          )}

          {/* SQL-only or SQL+RAG combined answer */}
          {(result.explanation || result.combined_answer) && (
            <Card>
              <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Answer</p>
              <p className="text-lg text-white">{result.explanation || result.combined_answer}</p>
            </Card>
          )}

          {/* Pure RAG answer */}
          {result.answer && !result.combined_answer && (
            <Card>
              <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Answer</p>
              <p className="text-lg text-white">{result.answer}</p>
              {result.sources?.length > 0 && (
                <div className="mt-3 space-y-1">
                  <p className="text-xs font-semibold uppercase text-slate-500">Sources</p>
                  {result.sources.map((s: any, i: number) => (
                    <p key={i} className="text-xs text-slate-500">{s.source} — {s.location} (relevance {s.relevance_score})</p>
                  ))}
                </div>
              )}
            </Card>
          )}

          {/* SQL+RAG: data finding + document finding */}
          {result.data_finding && (
            <Card>
              <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-emerald-500">Data Finding</p>
              <p className="text-slate-200">{result.data_finding.explanation}</p>
            </Card>
          )}
          {result.document_finding && (
            <Card>
              <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-blue-400">Document Finding</p>
              <p className="text-slate-200">{result.document_finding.answer}</p>
            </Card>
          )}

          {/* Chart + table for SQL results */}
          {result.rows && result.columns && (
            <Card>
              <p className="mb-3 text-xs font-semibold uppercase tracking-wide text-slate-500">Visualization</p>
              <ResultChart plan={plan} result={result} />
              <div className="mt-4 max-h-64 overflow-auto rounded-lg border border-slate-800">
                <table className="w-full text-sm">
                  <thead className="bg-slate-800/50">
                    <tr>{result.columns.map((c: string) => <th key={c} className="px-3 py-2 text-left text-slate-400">{c}</th>)}</tr>
                  </thead>
                  <tbody>
                    {result.rows.slice(0, 50).map((r: any, i: number) => (
                      <tr key={i} className="border-t border-slate-800">
                        {result.columns.map((c: string) => <td key={c} className="px-3 py-1.5 text-slate-300">{String(r[c])}</td>)}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}

          {/* SQL used */}
          {(result.sql || result.data_finding?.sql) && (
            <Card>
              <button onClick={() => setShowSQL(!showSQL)} className="text-sm font-semibold text-slate-300">
                {showSQL ? "▼" : "▶"} SQL Used
              </button>
              {showSQL && (
                <pre className="mt-3 overflow-x-auto rounded-lg bg-slate-950 p-4 text-xs text-emerald-300">
                  {result.sql || result.data_finding?.sql}
                </pre>
              )}
            </Card>
          )}

          {/* Evidence / relevant tables */}
          {result.relevant_tables && (
            <Card>
              <button onClick={() => setShowEvidence(!showEvidence)} className="text-sm font-semibold text-slate-300">
                {showEvidence ? "▼" : "▶"} Evidence (Tables Used)
              </button>
              {showEvidence && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {result.relevant_tables.map((t: string) => (
                    <span key={t} className="rounded-full bg-slate-800 px-3 py-1 text-xs text-slate-300">{t}</span>
                  ))}
                </div>
              )}
            </Card>
          )}

          {/* Execution + trace */}
          <Card>
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Execution</p>
            <div className="flex gap-6 text-sm text-slate-300">
              <span>Status: <StatusBadge status={result.success ? "SUCCESS" : "FAILED"} /></span>
              {result.execution_time_ms !== undefined && <span>Time: {result.execution_time_ms}ms</span>}
              {result.row_count !== undefined && <span>Rows: {result.row_count}</span>}
            </div>
            {(result.trace || result.sql_agent_trace) && (
              <div className="mt-3 space-y-1">
                {(result.trace || result.sql_agent_trace).map((t: string, i: number) => (
                  <p key={i} className="text-xs text-slate-500">✓ {t}</p>
                ))}
              </div>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}
