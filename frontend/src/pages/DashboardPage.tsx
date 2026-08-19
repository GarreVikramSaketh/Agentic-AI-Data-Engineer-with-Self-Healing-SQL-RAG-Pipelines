import { useEffect, useState } from "react";
import { api, HealthResponse } from "../services/api";
import { Card, StatusBadge, LoadingSpinner, ErrorBanner, PageHeader } from "../components/ui";

export default function DashboardPage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [dashboard, setDashboard] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.health(), api.dashboard()])
      .then(([h, d]) => {
        setHealth(h);
        setDashboard(d);
      })
      .catch((e) => setError(String(e)));
  }, []);

  if (error) return <div className="p-8"><ErrorBanner message={error} /></div>;
  if (!health || !dashboard) return <div className="p-8"><LoadingSpinner label="Loading dashboard..." /></div>;

  return (
    <div className="p-8">
      <PageHeader title="Dashboard" subtitle="Live system status — every number here is computed from the real warehouse, not hard-coded." />

      <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
        <Card>
          <p className="text-xs uppercase tracking-wide text-slate-500">Database</p>
          <p className="mt-2 text-2xl font-bold text-white">
            {health.database.connected ? "Connected" : "Disconnected"}
          </p>
          <p className="text-sm text-slate-400">{health.database.tables} tables</p>
        </Card>
        <Card>
          <p className="text-xs uppercase tracking-wide text-slate-500">Claude API</p>
          <p className="mt-2 text-2xl font-bold text-white">
            {health.claude.connected ? "Connected" : "Not Configured"}
          </p>
          <p className="truncate text-sm text-slate-400">{health.claude.model || health.claude.error}</p>
        </Card>
        <Card>
          <p className="text-xs uppercase tracking-wide text-slate-500">Recent Pipeline Runs</p>
          <p className="mt-2 text-2xl font-bold text-white">{dashboard.recent_pipeline_runs?.length ?? 0}</p>
          <p className="text-sm text-slate-400">this session</p>
        </Card>
        <Card>
          <p className="text-xs uppercase tracking-wide text-slate-500">Environment</p>
          <p className="mt-2 text-2xl font-bold text-white capitalize">{health.environment}</p>
          <p className="text-sm text-slate-400">no Docker, no cloud</p>
        </Card>
      </div>

      <div className="mt-8 grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <h3 className="mb-4 font-semibold text-white">Recent Pipeline Runs</h3>
          {dashboard.recent_pipeline_runs?.length ? (
            <div className="space-y-3">
              {dashboard.recent_pipeline_runs.map((run: any) => (
                <div key={run.run_id} className="flex items-center justify-between border-b border-slate-800 pb-2 text-sm">
                  <span className="text-slate-300">{run.run_id}</span>
                  <StatusBadge status={run.status} />
                </div>
              ))}
            </div>
          ) : (
            <p className="text-sm text-slate-500">No pipelines run yet. Go to the Pipelines page to run one.</p>
          )}
        </Card>

        <Card>
          <h3 className="mb-4 font-semibold text-white">Data Quality Summary</h3>
          <div className="space-y-3">
            {dashboard.quality_summary?.map((r: any) => (
              <div key={r.table} className="flex items-center justify-between border-b border-slate-800 pb-2 text-sm">
                <span className="text-slate-300">{r.table}</span>
                <span className="font-medium text-emerald-400">{r.overall_score}%</span>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
