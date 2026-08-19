import { useState } from "react";
import { api, PipelineRun, PipelineStage } from "../services/api";
import { Card, StatusBadge, LoadingSpinner, ErrorBanner, PageHeader } from "../components/ui";

const STAGE_LABELS: Record<string, string> = {
  extract: "Extract",
  transform: "Transform",
  validate: "Validate",
  warehouse: "Warehouse",
  analytics: "Analytics",
};

export default function PipelinesPage() {
  const [run, setRun] = useState<PipelineRun | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedStage, setSelectedStage] = useState<PipelineStage | null>(null);

  const runPipeline = async (simulateFailure: boolean) => {
    setLoading(true);
    setError(null);
    setSelectedStage(null);
    try {
      const result = await api.runPipeline(simulateFailure);
      setRun(result);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="p-8">
      <PageHeader
        title="Pipelines"
        subtitle="TPC-DS → Extract → Transform → Validate → Warehouse → Analytics — a real pipeline that actually executes."
      />

      <div className="mb-6 flex gap-3">
        <button
          onClick={() => runPipeline(false)}
          disabled={loading}
          className="rounded-lg bg-brand-500 px-4 py-2 text-sm font-medium text-white hover:bg-brand-400 disabled:opacity-50"
        >
          Run Sales Pipeline
        </button>
        <button
          onClick={() => runPipeline(true)}
          disabled={loading}
          className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-4 py-2 text-sm font-medium text-amber-400 hover:bg-amber-500/20 disabled:opacity-50"
        >
          Run With Simulated Failure (Self-Healing Demo)
        </button>
      </div>

      {loading && <LoadingSpinner label="Running pipeline against the live warehouse..." />}
      {error && <ErrorBanner message={error} />}

      {run && (
        <>
          <Card className="mb-6">
            <div className="mb-4 flex items-center justify-between">
              <div>
                <p className="text-sm text-slate-400">Run {run.run_id}</p>
                <p className="text-xs text-slate-500">{run.pipeline}</p>
              </div>
              <StatusBadge status={run.status} />
            </div>

            <div className="flex items-center gap-2 overflow-x-auto pb-2">
              {run.stages.map((stage, i) => (
                <div key={stage.name} className="flex items-center gap-2">
                  <button
                    onClick={() => setSelectedStage(stage)}
                    className={`flex min-w-[140px] flex-col items-center gap-1 rounded-lg border px-4 py-3 text-center transition ${
                      selectedStage?.name === stage.name
                        ? "border-brand-500 bg-brand-500/10"
                        : "border-slate-800 bg-slate-900 hover:border-slate-700"
                    }`}
                  >
                    <span className="text-sm font-medium text-white">{STAGE_LABELS[stage.name]}</span>
                    <StatusBadge status={stage.status} />
                    {stage.rows_processed !== null && (
                      <span className="text-xs text-slate-500">{stage.rows_processed.toLocaleString()} rows</span>
                    )}
                  </button>
                  {i < run.stages.length - 1 && <span className="text-slate-700">→</span>}
                </div>
              ))}
            </div>
          </Card>

          {selectedStage && (
            <Card className="mb-6">
              <h3 className="mb-3 font-semibold text-white">{STAGE_LABELS[selectedStage.name]} Stage Detail</h3>
              <div className="grid grid-cols-2 gap-4 text-sm md:grid-cols-4">
                <div><p className="text-slate-500">Status</p><StatusBadge status={selectedStage.status} /></div>
                <div><p className="text-slate-500">Rows Processed</p><p className="text-slate-200">{selectedStage.rows_processed?.toLocaleString() ?? "—"}</p></div>
                <div><p className="text-slate-500">Duration</p><p className="text-slate-200">{selectedStage.duration_ms} ms</p></div>
                <div><p className="text-slate-500">Started</p><p className="text-slate-200 text-xs">{selectedStage.start_time}</p></div>
              </div>
              {selectedStage.detail && <p className="mt-3 text-sm text-slate-400">{selectedStage.detail}</p>}
              {selectedStage.error && (
                <div className="mt-3 rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-300">
                  {selectedStage.error}
                </div>
              )}
              {selectedStage.validation && (
                <pre className="mt-3 overflow-x-auto rounded-lg bg-slate-950 p-3 text-xs text-slate-400">
                  {JSON.stringify(selectedStage.validation, null, 2)}
                </pre>
              )}
            </Card>
          )}

          {run.self_healing && (
            <Card className={run.self_healing.recovered ? "border-emerald-500/30" : "border-red-500/30"}>
              <h3 className="mb-4 font-semibold text-white">
                {run.self_healing.recovered ? "✓ Pipeline Recovered (Self-Healing)" : "✗ Self-Healing Failed"}
              </h3>
              <div className="space-y-3 text-sm">
                <div>
                  <p className="mb-1 text-xs font-semibold uppercase text-slate-500">Problem</p>
                  <p className="text-slate-300">{run.self_healing.problem}</p>
                </div>
                <div>
                  <p className="mb-1 text-xs font-semibold uppercase text-slate-500">Diagnosis</p>
                  <p className="text-slate-300">{run.self_healing.diagnosis}</p>
                </div>
                {run.self_healing.repair && (
                  <div>
                    <p className="mb-1 text-xs font-semibold uppercase text-slate-500">Repair</p>
                    <p className="text-slate-300">{run.self_healing.repair}</p>
                  </div>
                )}
                {run.self_healing.validation && (
                  <div>
                    <p className="mb-1 text-xs font-semibold uppercase text-slate-500">Validation</p>
                    <pre className="overflow-x-auto rounded-lg bg-slate-950 p-3 text-xs text-slate-400">
                      {JSON.stringify(run.self_healing.validation, null, 2)}
                    </pre>
                  </div>
                )}
              </div>
            </Card>
          )}
        </>
      )}
    </div>
  );
}
