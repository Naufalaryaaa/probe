"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { RefreshCw } from "lucide-react";
import { ExperimentCompare } from "@/components/ExperimentCompare";
import { useProbe } from "@/components/ProbeProvider";
import { TopBar } from "@/components/TopBar";
import {
  compareExperiments,
  fetchDatasetDetail,
  fetchDatasets,
  fetchExperimentDetail,
  fetchExperiments,
} from "@/lib/api";
import {
  getDemoCompareExperiments,
  getDemoDatasetDetail,
  getDemoDatasets,
  getDemoExperimentDetail,
  getDemoExperiments,
} from "@/lib/demo-evals";
import { formatCost, formatDuration, formatPercent, formatTimeShort } from "@/lib/format";
import type {
  DatasetDetail,
  DatasetSummary,
  ExperimentCompareResponse,
  ExperimentDetail,
  ExperimentSummary,
} from "@/lib/types";

type EvalTab = "experiments" | "compare" | "datasets";

function formatShortJson(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "string") return value;
  if (typeof value === "object" && "question" in value) {
    return String((value as { question?: unknown }).question ?? "");
  }
  if (typeof value === "object" && "answer" in value) {
    const obj = value as { route?: unknown; answer?: unknown };
    return obj.route ? `[${String(obj.route)}] ${String(obj.answer ?? "")}` : String(obj.answer ?? "");
  }
  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}

export default function EvalsPage() {
  const {
    ready,
    mode,
    endpoint,
    apiKey,
    connectionState,
    connectionMessage,
    connectToLive,
    switchToDemo,
  } = useProbe();

  const [tab, setTab] = useState<EvalTab>("experiments");
  const [datasetFilter, setDatasetFilter] = useState("");
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [experiments, setExperiments] = useState<ExperimentSummary[]>([]);

  const [selectedExpId, setSelectedExpId] = useState<string>("");
  const [expDetail, setExpDetail] = useState<ExperimentDetail | null>(null);

  const [baseExpId, setBaseExpId] = useState<string>("");
  const [candExpId, setCandExpId] = useState<string>("");
  const [comparison, setComparison] = useState<ExperimentCompareResponse | null>(null);

  const [selectedDatasetRef, setSelectedDatasetRef] = useState<string>("");
  const [datasetDetail, setDatasetDetail] = useState<DatasetDetail | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadList = useCallback(async () => {
    if (!ready) return;
    setLoading(true);
    setError(null);

    if (mode === "demo") {
      const ds = getDemoDatasets();
      const exps = getDemoExperiments(datasetFilter || undefined);
      setDatasets(ds);
      setExperiments(exps);
      setLoading(false);
      return;
    }

    try {
      const [ds, exps] = await Promise.all([
        fetchDatasets(endpoint, apiKey),
        fetchExperiments(endpoint, apiKey, { datasetId: datasetFilter || undefined }),
      ]);
      setDatasets(ds);
      setExperiments(exps);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load evaluation runs.");
    } finally {
      setLoading(false);
    }
  }, [ready, mode, endpoint, apiKey, datasetFilter]);

  useEffect(() => {
    void loadList();
  }, [loadList]);

  useEffect(() => {
    if (!experiments.length) {
      setSelectedExpId("");
      setBaseExpId("");
      setCandExpId("");
      return;
    }
    if (!selectedExpId || !experiments.some((e) => e.experiment_id === selectedExpId)) {
      setSelectedExpId(experiments[0].experiment_id);
    }
    if (!baseExpId || !candExpId || !experiments.some((e) => e.experiment_id === baseExpId)) {
      const v1 = experiments.find((e) => e.experiment_id === "exp-insightdock-v1");
      const v2 = experiments.find((e) => e.experiment_id === "exp-insightdock-v2");
      if (v1 && v2) {
        setBaseExpId(v1.experiment_id);
        setCandExpId(v2.experiment_id);
      } else if (experiments.length >= 2) {
        setBaseExpId(experiments[1].experiment_id);
        setCandExpId(experiments[0].experiment_id);
      } else {
        setBaseExpId(experiments[0].experiment_id);
        setCandExpId(experiments[0].experiment_id);
      }
    }
  }, [experiments, selectedExpId, baseExpId, candExpId]);

  useEffect(() => {
    if (!datasets.length) {
      setSelectedDatasetRef("");
      return;
    }
    if (!selectedDatasetRef || !datasets.some((d) => d.dataset_id === selectedDatasetRef)) {
      setSelectedDatasetRef(datasets[0].dataset_id);
    }
  }, [datasets, selectedDatasetRef]);

  useEffect(() => {
    if (!ready || !selectedExpId) {
      setExpDetail(null);
      return;
    }
    let cancelled = false;
    if (mode === "demo") {
      setExpDetail(getDemoExperimentDetail(selectedExpId));
      return;
    }
    void fetchExperimentDetail(endpoint, apiKey, selectedExpId)
      .then((d) => {
        if (!cancelled) setExpDetail(d);
      })
      .catch(() => {
        if (!cancelled) setExpDetail(null);
      });
    return () => {
      cancelled = true;
    };
  }, [ready, mode, endpoint, apiKey, selectedExpId]);

  useEffect(() => {
    if (!ready || !baseExpId || !candExpId) {
      setComparison(null);
      return;
    }
    let cancelled = false;
    if (mode === "demo") {
      setComparison(getDemoCompareExperiments(baseExpId, candExpId));
      return;
    }
    void compareExperiments(endpoint, apiKey, baseExpId, candExpId)
      .then((c) => {
        if (!cancelled) setComparison(c);
      })
      .catch(() => {
        if (!cancelled) setComparison(null);
      });
    return () => {
      cancelled = true;
    };
  }, [ready, mode, endpoint, apiKey, baseExpId, candExpId]);

  useEffect(() => {
    if (!ready || !selectedDatasetRef) {
      setDatasetDetail(null);
      return;
    }
    let cancelled = false;
    if (mode === "demo") {
      setDatasetDetail(getDemoDatasetDetail(selectedDatasetRef));
      return;
    }
    void fetchDatasetDetail(endpoint, apiKey, selectedDatasetRef)
      .then((d) => {
        if (!cancelled) setDatasetDetail(d);
      })
      .catch(() => {
        if (!cancelled) setDatasetDetail(null);
      });
    return () => {
      cancelled = true;
    };
  }, [ready, mode, endpoint, apiKey, selectedDatasetRef]);

  const stripMetrics = useMemo(() => {
    const expCount = experiments.length;
    const avgPass = expCount
      ? experiments.reduce((acc, e) => acc + e.pass_rate, 0) / expCount
      : 0;
    const bestOverall = expCount
      ? Math.max(...experiments.map((e) => e.overall_score))
      : 0;
    const totalCases = datasets.reduce((acc, d) => acc + d.item_count, 0);
    return { expCount, avgPass, bestOverall, totalCases };
  }, [datasets, experiments]);

  function openCompareFor(expId: string) {
    const target = experiments.find((e) => e.experiment_id === expId);
    const sameDs = experiments.filter(
      (e) => target && e.dataset_id === target.dataset_id && e.experiment_id !== expId,
    );
    if (sameDs.length > 0) {
      setBaseExpId(sameDs[0].experiment_id);
      setCandExpId(expId);
    } else {
      setCandExpId(expId);
    }
    setTab("compare");
  }

  return (
    <div className="min-h-screen bg-[#F6F7F9]">
      <TopBar />

      <main className="mx-auto max-w-[1320px] space-y-5 px-4 py-6 sm:px-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-[20px] font-semibold tracking-tight text-[#101828]">
              Evaluations
            </h1>
            <p className="mt-0.5 text-[13px] text-[#475467]">
              Benchmark prompts and models across golden datasets and inspect regressions side by side.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <select
              value={datasetFilter}
              onChange={(e) => setDatasetFilter(e.target.value)}
              aria-label="Filter by dataset"
              className="h-8 rounded border border-[#DCE1EA] bg-white px-2.5 text-[12px] font-medium text-[#101828] focus:border-[#1D4ED8] focus:outline-none"
            >
              <option value="">All datasets</option>
              {datasets.map((d) => (
                <option key={d.dataset_id} value={d.dataset_id}>
                  {d.name}
                </option>
              ))}
            </select>

            <div
              role="tablist"
              aria-label="Evaluation views"
              className="flex items-center rounded border border-[#DCE1EA] bg-white p-0.5 text-[12px]"
            >
              {(
                [
                  ["experiments", "Experiments"],
                  ["compare", "Compare runs"],
                  ["datasets", "Datasets"],
                ] as const
              ).map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  role="tab"
                  aria-selected={tab === id}
                  onClick={() => setTab(id)}
                  className={`rounded px-2.5 py-1 font-medium transition-colors ${
                    tab === id
                      ? "bg-[#101828] text-white"
                      : "text-[#475467] hover:text-[#101828]"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            <button
              type="button"
              onClick={() => void loadList()}
              className="inline-flex h-8 items-center gap-1.5 rounded border border-[#DCE1EA] bg-white px-2.5 text-[12px] font-medium text-[#101828] hover:bg-[#F6F7F9]"
            >
              <RefreshCw className={`h-3.5 w-3.5 text-[#475467] ${loading ? "animate-spin" : ""}`} />
              Refresh
            </button>
          </div>
        </div>

        {mode === "demo" && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-[#BFDBFE] bg-[#EFF6FF] px-4 py-2.5 text-[12px] text-[#1E3A8A]">
            <div>
              <strong className="font-semibold">Guest demo mode:</strong> showing read-only
              InsightDock golden benchmarks and prompt v1 vs v2 comparison.
            </div>
            <button
              type="button"
              onClick={() => void connectToLive(endpoint, apiKey)}
              className="rounded border border-[#93C5FD] bg-white px-2.5 py-1 font-medium text-[#1D4ED8] hover:bg-[#DBEAFE]"
            >
              Connect live API
            </button>
          </div>
        )}

        {mode === "live" && (error || connectionState !== "connected") && ready && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-[#FECACA] bg-[#FEF2F2] px-4 py-2.5 text-[12px] text-[#991B1B]">
            <div>{error || connectionMessage || `Unable to reach Probe API at ${endpoint}.`}</div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => void loadList()}
                className="rounded border border-[#FCA5A5] bg-white px-2.5 py-1 font-medium text-[#DC2626]"
              >
                Retry
              </button>
              <button
                type="button"
                onClick={switchToDemo}
                className="rounded bg-[#DC2626] px-2.5 py-1 font-medium text-white"
              >
                Open guest demo
              </button>
            </div>
          </div>
        )}

        <section
          aria-label="Evaluation summary"
          className="grid grid-cols-1 divide-y divide-[#DCE1EA] rounded-md border border-[#DCE1EA] bg-white sm:grid-cols-2 sm:divide-x sm:divide-y-0 lg:grid-cols-4"
        >
          <div className="px-4 py-3.5 sm:px-5">
            <div className="text-[12px] font-medium text-[#475467]">Datasets</div>
            <div className="mt-1 flex items-baseline justify-between">
              <span className="font-mono text-[20px] font-semibold text-[#101828] tabular-nums">
                {datasets.length}
              </span>
              <span className="font-mono text-[12px] text-[#667085] tabular-nums">
                {stripMetrics.totalCases} golden cases
              </span>
            </div>
          </div>

          <div className="px-4 py-3.5 sm:px-5">
            <div className="text-[12px] font-medium text-[#475467]">Experiments</div>
            <div className="mt-1 flex items-baseline justify-between">
              <span className="font-mono text-[20px] font-semibold text-[#101828] tabular-nums">
                {stripMetrics.expCount}
              </span>
              <span className="font-mono text-[12px] text-[#667085]">recorded runs</span>
            </div>
          </div>

          <div className="px-4 py-3.5 sm:px-5">
            <div className="text-[12px] font-medium text-[#475467]">Mean pass rate</div>
            <div className="mt-1 flex items-baseline justify-between">
              <span className="font-mono text-[20px] font-semibold text-[#101828] tabular-nums">
                {formatPercent(stripMetrics.avgPass)}
              </span>
              <span className="font-mono text-[12px] text-[#667085]">across runs</span>
            </div>
          </div>

          <div className="px-4 py-3.5 sm:px-5">
            <div className="text-[12px] font-medium text-[#475467]">Best overall score</div>
            <div className="mt-1 flex items-baseline justify-between">
              <span className="font-mono text-[20px] font-semibold text-[#0D9488] tabular-nums">
                {stripMetrics.bestOverall.toFixed(2)}
              </span>
              <span className="font-mono text-[12px] text-[#667085]">scale 0.00–1.00</span>
            </div>
          </div>
        </section>

        {tab === "experiments" && (
          <div className="space-y-4">
            <section className="rounded-md border border-[#DCE1EA] bg-white">
              <div className="border-b border-[#DCE1EA] px-4 py-2.5">
                <h2 className="text-[13px] font-semibold text-[#101828]">Experiment runs</h2>
              </div>

              {experiments.length === 0 ? (
                <div className="px-6 py-10 text-center">
                  <p className="text-[14px] font-medium text-[#101828]">
                    {loading ? "Loading experiments..." : "No evaluation experiments recorded yet"}
                  </p>
                  <p className="mx-auto mt-1 max-w-md text-[12px] text-[#475467]">
                    Run <code className="font-mono">python examples/seed_evals.py</code> to seed
                    InsightDock prompt v1 vs v2 benchmarks, or open guest demo.
                  </p>
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-[13px]">
                    <thead className="border-b border-[#DCE1EA] bg-[#F6F7F9] text-[12px] font-medium text-[#475467]">
                      <tr>
                        <th className="px-4 py-2.5">Experiment</th>
                        <th className="px-4 py-2.5">Dataset</th>
                        <th className="px-4 py-2.5">Model / Prompt</th>
                        <th className="px-4 py-2.5 text-right">Pass rate</th>
                        <th className="px-4 py-2.5 text-right">Overall</th>
                        <th className="px-4 py-2.5 text-right">Avg latency</th>
                        <th className="px-4 py-2.5 text-right">Cost</th>
                        <th className="px-4 py-2.5 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#ECEFF4]">
                      {experiments.map((exp) => {
                        const active = exp.experiment_id === selectedExpId;
                        return (
                          <tr
                            key={exp.experiment_id}
                            onClick={() => setSelectedExpId(exp.experiment_id)}
                            className={`cursor-pointer ${
                              active ? "bg-[#EFF6FF]" : "hover:bg-[#F6F7F9]"
                            }`}
                          >
                            <td className="px-4 py-2.5">
                              <div className="font-medium text-[#101828]">{exp.name}</div>
                              <div className="font-mono text-[11px] text-[#667085]">
                                {exp.experiment_id}
                              </div>
                            </td>
                            <td className="px-4 py-2.5">
                              <span className="rounded border border-[#DCE1EA] bg-[#F6F7F9] px-2 py-0.5 font-mono text-[11px] text-[#475467]">
                                {exp.dataset_name}
                              </span>
                            </td>
                            <td className="px-4 py-2.5 font-mono text-[11px] text-[#475467]">
                              <div>{exp.model || "—"}</div>
                              {exp.prompt_version && (
                                <div className="text-[#667085]">{exp.prompt_version}</div>
                              )}
                            </td>
                            <td className="px-4 py-2.5 text-right font-mono text-[12px] tabular-nums">
                              <span
                                className={
                                  exp.pass_rate >= 0.9
                                    ? "font-semibold text-[#0D9488]"
                                    : "font-medium text-[#101828]"
                                }
                              >
                                {formatPercent(exp.pass_rate)}
                              </span>
                              <div className="text-[11px] text-[#667085]">
                                {exp.passed_count}/{exp.item_count}
                              </div>
                            </td>
                            <td className="px-4 py-2.5 text-right font-mono text-[12px] font-semibold text-[#101828] tabular-nums">
                              {exp.overall_score.toFixed(3)}
                            </td>
                            <td className="px-4 py-2.5 text-right font-mono text-[12px] text-[#475467] tabular-nums">
                              {formatDuration(exp.avg_latency_ms)}
                            </td>
                            <td className="px-4 py-2.5 text-right font-mono text-[12px] text-[#101828] tabular-nums">
                              {formatCost(exp.total_cost_usd)}
                            </td>
                            <td className="px-4 py-2.5 text-right">
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  openCompareFor(exp.experiment_id);
                                }}
                                className="rounded border border-[#DCE1EA] bg-white px-2.5 py-1 text-[11px] font-medium text-[#1D4ED8] hover:bg-[#EFF6FF]"
                              >
                                Compare
                              </button>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            {expDetail && (
              <section className="rounded-md border border-[#DCE1EA] bg-white">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#DCE1EA] px-4 py-3">
                  <div>
                    <h3 className="text-[14px] font-semibold text-[#101828]">
                      {expDetail.summary.name} — case results ({expDetail.results.length})
                    </h3>
                    {expDetail.summary.description && (
                      <p className="text-[12px] text-[#475467]">{expDetail.summary.description}</p>
                    )}
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {Object.entries(expDetail.summary.avg_scores).map(([sName, val]) => (
                      <span
                        key={sName}
                        className="rounded border border-[#DCE1EA] bg-[#F6F7F9] px-2 py-0.5 font-mono text-[11px] text-[#101828]"
                      >
                        {sName}: {val.toFixed(3)}
                      </span>
                    ))}
                  </div>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-left text-[13px]">
                    <thead className="border-b border-[#DCE1EA] bg-[#F6F7F9] text-[12px] font-medium text-[#475467]">
                      <tr>
                        <th className="px-4 py-2">Case</th>
                        <th className="px-4 py-2">Input / Question</th>
                        <th className="px-4 py-2">Output</th>
                        <th className="px-4 py-2">Scores</th>
                        <th className="px-4 py-2 text-right">Latency</th>
                        <th className="px-4 py-2 text-right">Trace</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#ECEFF4]">
                      {expDetail.results.map((r) => (
                        <tr key={r.result_id} className="align-top hover:bg-[#F6F7F9]">
                          <td className="px-4 py-2.5 font-mono text-[11px] text-[#101828]">
                            <div>{r.external_id || r.item_id}</div>
                            <span
                              className={`mt-1 inline-block rounded px-1.5 py-0.5 text-[10px] ${
                                r.passed
                                  ? "bg-[#F0FDFA] text-[#0D9488]"
                                  : "bg-[#FEF2F2] text-[#DC2626]"
                              }`}
                            >
                              {r.passed ? "pass" : "fail"}
                            </span>
                          </td>
                          <td className="max-w-[260px] px-4 py-2.5 text-[12px] text-[#101828]">
                            {formatShortJson(r.input)}
                          </td>
                          <td className="max-w-[300px] px-4 py-2.5 text-[12px] text-[#475467]">
                            {r.error ? (
                              <span className="text-[#DC2626]">{r.error}</span>
                            ) : (
                              formatShortJson(r.output)
                            )}
                          </td>
                          <td className="px-4 py-2.5">
                            <div className="flex flex-wrap gap-1">
                              {Object.entries(r.scores).map(([sName, entry]) => (
                                <span
                                  key={sName}
                                  title={entry.reason || undefined}
                                  className={`rounded px-1.5 py-0.5 font-mono text-[10px] ${
                                    entry.passed
                                      ? "bg-[#F0FDFA] text-[#0D9488] ring-1 ring-[#99F6E4]"
                                      : "bg-[#FEF2F2] text-[#DC2626] ring-1 ring-[#FECACA]"
                                  }`}
                                >
                                  {sName}: {entry.value.toFixed(2)}
                                </span>
                              ))}
                            </div>
                            {Object.values(r.scores).some((s) => !s.passed && s.reason) && (
                              <div className="mt-1 font-mono text-[10px] text-[#DC2626]">
                                {Object.values(r.scores)
                                  .filter((s) => !s.passed && s.reason)
                                  .map((s) => s.reason)
                                  .join("; ")}
                              </div>
                            )}
                          </td>
                          <td className="px-4 py-2.5 text-right font-mono text-[12px] text-[#475467] tabular-nums">
                            {formatDuration(r.latency_ms)}
                          </td>
                          <td className="px-4 py-2.5 text-right text-[12px]">
                            {r.trace_id ? (
                              <Link
                                href={`/traces/${encodeURIComponent(r.trace_id)}`}
                                className="font-medium text-[#1D4ED8] hover:underline"
                              >
                                Inspect trace
                              </Link>
                            ) : (
                              <span className="text-[#667085]">—</span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            )}
          </div>
        )}

        {tab === "compare" && (
          <section className="space-y-4">
            <div className="flex flex-wrap items-center gap-3 rounded-md border border-[#DCE1EA] bg-white px-4 py-3">
              <div className="flex items-center gap-2">
                <label
                  htmlFor="base-exp"
                  className="text-[12px] font-medium text-[#475467]"
                >
                  Base run
                </label>
                <select
                  id="base-exp"
                  value={baseExpId}
                  onChange={(e) => setBaseExpId(e.target.value)}
                  className="h-8 rounded border border-[#DCE1EA] bg-[#F6F7F9] px-2.5 text-[12px] font-medium text-[#101828] focus:border-[#1D4ED8] focus:bg-white focus:outline-none"
                >
                  {experiments.map((e) => (
                    <option key={e.experiment_id} value={e.experiment_id}>
                      {e.name} ({e.prompt_version || e.experiment_id})
                    </option>
                  ))}
                </select>
              </div>

              <span className="text-[12px] text-[#667085]">vs</span>

              <div className="flex items-center gap-2">
                <label
                  htmlFor="cand-exp"
                  className="text-[12px] font-medium text-[#475467]"
                >
                  Candidate run
                </label>
                <select
                  id="cand-exp"
                  value={candExpId}
                  onChange={(e) => setCandExpId(e.target.value)}
                  className="h-8 rounded border border-[#DCE1EA] bg-[#F6F7F9] px-2.5 text-[12px] font-medium text-[#101828] focus:border-[#1D4ED8] focus:bg-white focus:outline-none"
                >
                  {experiments.map((e) => (
                    <option key={e.experiment_id} value={e.experiment_id}>
                      {e.name} ({e.prompt_version || e.experiment_id})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {comparison ? (
              <ExperimentCompare comparison={comparison} />
            ) : (
              <div className="rounded-md border border-[#DCE1EA] bg-white p-8 text-center text-[13px] text-[#667085]">
                Select two experiments to compare scores and outputs side by side.
              </div>
            )}
          </section>
        )}

        {tab === "datasets" && (
          <section className="grid grid-cols-1 items-start gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)]">
            <div className="overflow-hidden rounded-md border border-[#DCE1EA] bg-white">
              <div className="border-b border-[#DCE1EA] px-4 py-2.5">
                <h2 className="text-[13px] font-semibold text-[#101828]">Registered datasets</h2>
              </div>
              <div className="divide-y divide-[#ECEFF4]">
                {datasets.map((ds) => {
                  const active = ds.dataset_id === selectedDatasetRef;
                  return (
                    <button
                      key={ds.dataset_id}
                      type="button"
                      onClick={() => setSelectedDatasetRef(ds.dataset_id)}
                      className={`block w-full px-4 py-3 text-left transition-colors ${
                        active ? "bg-[#EFF6FF]" : "hover:bg-[#F6F7F9]"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[13px] font-semibold text-[#101828]">{ds.name}</span>
                        <span className="rounded border border-[#DCE1EA] bg-white px-2 py-0.5 font-mono text-[10px] text-[#475467]">
                          {ds.project}
                        </span>
                      </div>
                      {ds.description && (
                        <p className="mt-1 text-[12px] text-[#475467]">{ds.description}</p>
                      )}
                      <div className="mt-2 flex items-center gap-4 font-mono text-[11px] text-[#667085]">
                        <span>{ds.item_count} items</span>
                        <span>{ds.experiment_count} runs</span>
                        <span>{formatTimeShort(ds.created_ms)}</span>
                      </div>
                    </button>
                  );
                })}
                {datasets.length === 0 && (
                  <div className="p-6 text-center text-[12px] text-[#667085]">
                    No datasets available yet.
                  </div>
                )}
              </div>
            </div>

            <div className="overflow-hidden rounded-md border border-[#DCE1EA] bg-white">
              <div className="border-b border-[#DCE1EA] px-4 py-2.5">
                <h2 className="text-[13px] font-semibold text-[#101828]">
                  {datasetDetail ? `${datasetDetail.dataset.name} items` : "Dataset items"}
                </h2>
              </div>
              {datasetDetail ? (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-[12px]">
                    <thead className="border-b border-[#DCE1EA] bg-[#F6F7F9] font-medium text-[#475467]">
                      <tr>
                        <th className="px-4 py-2">ID</th>
                        <th className="px-4 py-2">Input</th>
                        <th className="px-4 py-2">Expected</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#ECEFF4]">
                      {datasetDetail.items.map((it) => (
                        <tr key={it.item_id} className="align-top hover:bg-[#F6F7F9]">
                          <td className="px-4 py-2.5 font-mono text-[11px] text-[#101828]">
                            {it.external_id || it.item_id}
                          </td>
                          <td className="max-w-[300px] px-4 py-2.5 font-mono text-[11px] text-[#101828]">
                            {JSON.stringify(it.input)}
                          </td>
                          <td className="max-w-[320px] px-4 py-2.5 font-mono text-[11px] text-[#475467]">
                            {JSON.stringify(it.expected)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <div className="p-8 text-center text-[12px] text-[#667085]">
                  Select a dataset to view its golden cases.
                </div>
              )}
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
