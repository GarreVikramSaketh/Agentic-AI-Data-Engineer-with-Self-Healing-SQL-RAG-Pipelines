const BASE = "/api";

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`${res.status} ${res.statusText}: ${body}`);
  }
  return res.json();
}

export interface HealthResponse {
  status: string;
  database: { connected: boolean; tables: number };
  claude: { connected: boolean; error?: string; configured?: boolean; model?: string };
  environment: string;
}

export interface TableSchema {
  table_name: string;
  description: string;
  columns: { name: string; type: string }[];
  primary_key: string[];
  foreign_keys: { column: string; references_table: string; references_column: string }[];
}

export interface AskResult {
  plan: {
    task_type: string;
    requires_sql: boolean;
    requires_rag: boolean;
    visualization: string | null;
    reasoning: string;
    degraded_mode?: boolean;
  };
  result: any;
}

export interface QualityCheck {
  check: string;
  status: "PASS" | "WARNING" | "FAIL" | "SKIPPED";
  detail: string;
  value: number;
}

export interface QualityReport {
  table: string;
  overall_score: number | null;
  checks: QualityCheck[];
}

export interface PipelineStage {
  name: string;
  status: string;
  start_time: string | null;
  end_time: string | null;
  duration_ms: number | null;
  rows_processed: number | null;
  error: string | null;
  validation: any;
  detail: string | null;
}

export interface PipelineRun {
  run_id: string;
  pipeline: string;
  started_at: string;
  finished_at?: string;
  status: string;
  stages: PipelineStage[];
  self_healing?: {
    recovered: boolean;
    problem: string;
    diagnosis: string;
    repair: string | null;
    validation: any;
  };
}

export const api = {
  health: () => request<HealthResponse>("/health"),
  schema: () => request<{ tables: TableSchema[] }>("/schema"),
  tableSchema: (name: string) => request<TableSchema>(`/schema/${name}`),
  ask: (question: string) =>
    request<AskResult>("/ask", { method: "POST", body: JSON.stringify({ question }) }),
  sqlAsk: (question: string) =>
    request<any>("/sql/ask", { method: "POST", body: JSON.stringify({ question }) }),
  ragAsk: (question: string) =>
    request<any>("/rag/ask", { method: "POST", body: JSON.stringify({ question }) }),
  qualityReport: (table: string) => request<QualityReport>(`/quality/${table}`),
  qualityDashboard: () => request<{ reports: QualityReport[] }>("/quality-dashboard"),
  runPipeline: (simulateFailure: boolean) =>
    request<PipelineRun>("/pipeline/run", {
      method: "POST",
      body: JSON.stringify({ simulate_failure: simulateFailure }),
    }),
  listPipelineRuns: () => request<{ runs: PipelineRun[] }>("/pipeline/runs"),
  dashboard: () => request<any>("/dashboard"),
};
