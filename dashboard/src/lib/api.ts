import type {
  DatasetDetail,
  DatasetSummary,
  ExperimentCompareResponse,
  ExperimentDetail,
  ExperimentSummary,
  OverviewResponse,
  ServerConfig,
  TraceDetail,
  TraceSummary,
} from "./types";

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function probeFetch<T>(
  endpoint: string,
  path: string,
  apiKey?: string,
): Promise<T> {
  const base = endpoint.replace(/\/+$/, "");
  const headers: Record<string, string> = {};
  const trimmedKey = apiKey?.trim();
  if (trimmedKey) {
    headers.Authorization = `Bearer ${trimmedKey}`;
  }

  const res = await fetch(`${base}${path}`, {
    method: "GET",
    headers,
    cache: "no-store",
  });

  if (!res.ok) {
    let detail = res.statusText || "Request failed";
    try {
      const body = (await res.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // ignore non-JSON error bodies
    }
    throw new ApiError(res.status, detail);
  }

  return (await res.json()) as T;
}

export async function fetchHealth(endpoint: string): Promise<boolean> {
  try {
    const data = await probeFetch<{ status?: string }>(endpoint, "/health");
    return data.status === "ok";
  } catch {
    return false;
  }
}

export async function fetchServerConfig(endpoint: string): Promise<ServerConfig> {
  return probeFetch<ServerConfig>(endpoint, "/v1/config");
}

export async function fetchOverview(
  endpoint: string,
  apiKey: string,
  params: { project?: string; days?: number } = {},
): Promise<OverviewResponse> {
  const qs = new URLSearchParams();
  if (params.project) qs.set("project", params.project);
  if (params.days) qs.set("days", String(params.days));
  const query = qs.toString();
  return probeFetch<OverviewResponse>(
    endpoint,
    `/v1/overview${query ? `?${query}` : ""}`,
    apiKey,
  );
}

export async function fetchTraces(
  endpoint: string,
  apiKey: string,
  params: { project?: string; status?: string; q?: string; limit?: number } = {},
): Promise<TraceSummary[]> {
  const qs = new URLSearchParams();
  if (params.project) qs.set("project", params.project);
  if (params.status && params.status !== "all") qs.set("status", params.status);
  if (params.q?.trim()) qs.set("q", params.q.trim());
  if (params.limit) qs.set("limit", String(params.limit));
  const query = qs.toString();
  return probeFetch<TraceSummary[]>(
    endpoint,
    `/v1/traces${query ? `?${query}` : ""}`,
    apiKey,
  );
}

export async function fetchTraceDetail(
  endpoint: string,
  apiKey: string,
  traceId: string,
): Promise<TraceDetail> {
  return probeFetch<TraceDetail>(
    endpoint,
    `/v1/traces/${encodeURIComponent(traceId)}`,
    apiKey,
  );
}

export async function fetchDatasets(
  endpoint: string,
  apiKey: string,
  project?: string,
): Promise<DatasetSummary[]> {
  const qs = new URLSearchParams();
  if (project) qs.set("project", project);
  const query = qs.toString();
  return probeFetch<DatasetSummary[]>(
    endpoint,
    `/v1/datasets${query ? `?${query}` : ""}`,
    apiKey,
  );
}

export async function fetchDatasetDetail(
  endpoint: string,
  apiKey: string,
  datasetRef: string,
): Promise<DatasetDetail> {
  return probeFetch<DatasetDetail>(
    endpoint,
    `/v1/datasets/${encodeURIComponent(datasetRef)}`,
    apiKey,
  );
}

export async function fetchExperiments(
  endpoint: string,
  apiKey: string,
  params: { datasetId?: string; project?: string; limit?: number } = {},
): Promise<ExperimentSummary[]> {
  const qs = new URLSearchParams();
  if (params.datasetId) qs.set("dataset_id", params.datasetId);
  if (params.project) qs.set("project", params.project);
  if (params.limit) qs.set("limit", String(params.limit));
  const query = qs.toString();
  return probeFetch<ExperimentSummary[]>(
    endpoint,
    `/v1/experiments${query ? `?${query}` : ""}`,
    apiKey,
  );
}

export async function fetchExperimentDetail(
  endpoint: string,
  apiKey: string,
  experimentId: string,
): Promise<ExperimentDetail> {
  return probeFetch<ExperimentDetail>(
    endpoint,
    `/v1/experiments/${encodeURIComponent(experimentId)}`,
    apiKey,
  );
}

export async function compareExperiments(
  endpoint: string,
  apiKey: string,
  baseId: string,
  candidateId: string,
): Promise<ExperimentCompareResponse> {
  const qs = new URLSearchParams({ base: baseId, candidate: candidateId });
  return probeFetch<ExperimentCompareResponse>(
    endpoint,
    `/v1/experiments/compare?${qs.toString()}`,
    apiKey,
  );
}
