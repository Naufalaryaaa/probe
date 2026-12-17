export type SpanKind = "default" | "chain" | "llm" | "retrieval" | "tool" | "agent";
export type SpanStatus = "ok" | "error";

export interface SpanRecord {
  trace_id: string;
  span_id: string;
  parent_id: string | null;
  project: string;
  name: string;
  kind: SpanKind;
  status: SpanStatus;
  error: string | null;
  start_ms: number;
  end_ms: number;
  input: unknown;
  output: unknown;
  attributes: Record<string, unknown>;
}

export interface TraceSummary {
  trace_id: string;
  project: string;
  name: string;
  start_ms: number;
  duration_ms: number;
  status: SpanStatus;
  span_count: number;
  llm_calls: number;
  prompt_tokens: number;
  completion_tokens: number;
  cost_usd: number;
  model: string | null;
  route: string | null;
  error_message: string | null;
}

export interface TraceDetail {
  summary: TraceSummary;
  spans: SpanRecord[];
}

export interface OverviewTotals {
  traces: number;
  llm_calls: number;
  error_traces: number;
  error_rate: number;
  p50_latency_ms: number;
  p95_latency_ms: number;
  avg_latency_ms: number;
  total_prompt_tokens: number;
  total_completion_tokens: number;
  total_cost_usd: number;
}

export interface TimeseriesPoint {
  date: string;
  traces: number;
  errors: number;
  error_rate: number;
  p50_latency_ms: number;
  p95_latency_ms: number;
  cost_usd: number;
  tokens: number;
}

export interface ModelBreakdown {
  model: string;
  calls: number;
  tokens: number;
  cost_usd: number;
}

export interface OverviewResponse {
  projects: string[];
  totals: OverviewTotals;
  timeseries: TimeseriesPoint[];
  models: ModelBreakdown[];
}

export interface ServerConfig {
  public_demo: boolean;
  version: string;
}

export interface DatasetSummary {
  dataset_id: string;
  name: string;
  project: string;
  description: string | null;
  item_count: number;
  experiment_count: number;
  created_ms: number;
}

export interface DatasetItemRecord {
  item_id: string;
  dataset_id: string;
  external_id: string | null;
  input: unknown;
  expected: unknown;
  metadata: Record<string, unknown>;
  created_ms: number;
}

export interface DatasetDetail {
  dataset: DatasetSummary;
  items: DatasetItemRecord[];
}

export interface ScoreEntry {
  value: number;
  passed: boolean;
  reason: string | null;
}

export interface ExperimentSummary {
  experiment_id: string;
  dataset_id: string;
  dataset_name: string;
  project: string;
  name: string;
  description: string | null;
  model: string | null;
  prompt_version: string | null;
  metadata: Record<string, unknown>;
  created_ms: number;
  item_count: number;
  passed_count: number;
  error_count: number;
  pass_rate: number;
  avg_scores: Record<string, number>;
  overall_score: number;
  avg_latency_ms: number;
  total_cost_usd: number;
}

export interface ExperimentResultRecord {
  result_id: string;
  experiment_id: string;
  item_id: string;
  external_id: string | null;
  input: unknown;
  expected: unknown;
  trace_id: string | null;
  output: unknown;
  scores: Record<string, ScoreEntry>;
  overall_score: number;
  passed: boolean;
  latency_ms: number;
  cost_usd: number;
  status: SpanStatus;
  error: string | null;
  created_ms: number;
}

export interface ExperimentDetail {
  summary: ExperimentSummary;
  dataset: DatasetSummary | null;
  results: ExperimentResultRecord[];
}

export interface CompareItemRecord {
  item_id: string;
  external_id: string | null;
  input: unknown;
  expected: unknown;
  status: "improved" | "regressed" | "unchanged";
  delta: number;
  base: ExperimentResultRecord | null;
  candidate: ExperimentResultRecord | null;
}

export interface ExperimentCompareResponse {
  base: ExperimentSummary;
  candidate: ExperimentSummary;
  score_deltas: Record<string, number>;
  overall_delta: number;
  pass_rate_delta: number;
  avg_latency_delta_ms: number;
  cost_delta_usd: number;
  summary_counts: {
    improved: number;
    regressed: number;
    unchanged: number;
  };
  items: CompareItemRecord[];
}
