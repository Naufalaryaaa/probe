"use client";

import React, { useCallback, useEffect, useState } from "react";
import { OverviewCharts } from "@/components/OverviewCharts";
import { useProbe } from "@/components/ProbeProvider";
import { TelemetryStrip } from "@/components/TelemetryStrip";
import { TopBar } from "@/components/TopBar";
import { TraceTable } from "@/components/TraceTable";
import { fetchOverview, fetchTraces } from "@/lib/api";
import { getDemoOverview, getDemoTraces } from "@/lib/demo-data";
import type { OverviewResponse, TraceSummary } from "@/lib/types";

const EMPTY_OVERVIEW: OverviewResponse = {
  projects: [],
  totals: {
    traces: 0,
    llm_calls: 0,
    error_traces: 0,
    error_rate: 0,
    p50_latency_ms: 0,
    p95_latency_ms: 0,
    avg_latency_ms: 0,
    total_prompt_tokens: 0,
    total_completion_tokens: 0,
    total_cost_usd: 0,
  },
  timeseries: [],
  models: [],
};

export default function DashboardPage() {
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

  const [project, setProject] = useState("");
  const [days, setDays] = useState<7 | 14 | 30>(14);
  const [status, setStatus] = useState<"all" | "ok" | "error">("all");
  const [search, setSearch] = useState("");

  const [overview, setOverview] = useState<OverviewResponse>(EMPTY_OVERVIEW);
  const [traces, setTraces] = useState<TraceSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!ready) return;
    setLoading(true);
    setError(null);

    if (mode === "demo") {
      setOverview(getDemoOverview(project || undefined, days));
      setTraces(
        getDemoTraces({
          project: project || undefined,
          status,
          q: search,
        }),
      );
      setLoading(false);
      return;
    }

    try {
      const [ov, tr] = await Promise.all([
        fetchOverview(endpoint, apiKey, { project: project || undefined, days }),
        fetchTraces(endpoint, apiKey, {
          project: project || undefined,
          status,
          q: search,
          limit: 50,
        }),
      ]);
      setOverview(ov);
      setTraces(tr);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load telemetry from Probe API.");
    } finally {
      setLoading(false);
    }
  }, [ready, mode, endpoint, apiKey, project, days, status, search]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  return (
    <div className="min-h-screen bg-[#F6F7F9]">
      <TopBar />

      <main className="mx-auto max-w-[1320px] space-y-5 px-4 py-6 sm:px-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-[20px] font-semibold tracking-tight text-[#101828]">
              Observability overview
            </h1>
            <p className="mt-0.5 text-[13px] text-[#475467]">
              Inspect request traces, latency percentiles, token spend, and pipeline failures.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <select
              value={project}
              onChange={(e) => setProject(e.target.value)}
              aria-label="Select project"
              className="h-8 rounded border border-[#DCE1EA] bg-white px-2.5 text-[12px] font-medium text-[#101828] focus:border-[#1D4ED8] focus:outline-none"
            >
              <option value="">All projects</option>
              {overview.projects.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>

            <div
              role="group"
              aria-label="Time window"
              className="flex items-center rounded border border-[#DCE1EA] bg-white p-0.5 text-[12px]"
            >
              {([7, 14, 30] as const).map((d) => (
                <button
                  key={d}
                  type="button"
                  onClick={() => setDays(d)}
                  className={`rounded px-2.5 py-1 font-mono font-medium transition-colors ${
                    days === d
                      ? "bg-[#101828] text-white"
                      : "text-[#475467] hover:text-[#101828]"
                  }`}
                >
                  {d}d
                </button>
              ))}
            </div>
          </div>
        </div>

        {mode === "demo" && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-[#BFDBFE] bg-[#EFF6FF] px-4 py-2.5 text-[12px] text-[#1E3A8A]">
            <div>
              <strong className="font-semibold">Guest demo mode:</strong> showing read-only
              sample traces from InsightDock AI and Quickstart.{" "}
              {connectionState === "offline"
                ? `Live server not detected at ${endpoint}.`
                : "Switch to Live at any time to inspect real ingested traces."}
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
            <div>
              {error || connectionMessage || `Unable to reach Probe API at ${endpoint}.`}
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => void loadData()}
                className="rounded border border-[#FCA5A5] bg-white px-2.5 py-1 font-medium text-[#DC2626] hover:bg-[#FEE2E2]"
              >
                Retry
              </button>
              <button
                type="button"
                onClick={switchToDemo}
                className="rounded bg-[#DC2626] px-2.5 py-1 font-medium text-white hover:bg-[#B91C1C]"
              >
                Open guest demo
              </button>
            </div>
          </div>
        )}

        <TelemetryStrip totals={overview.totals} loading={loading} />

        <OverviewCharts timeseries={overview.timeseries} models={overview.models} />

        <TraceTable
          traces={traces}
          projects={overview.projects}
          projectFilter={project}
          onProjectChange={setProject}
          statusFilter={status}
          onStatusChange={setStatus}
          searchQuery={search}
          onSearchChange={setSearch}
          onRefresh={() => void loadData()}
          loading={loading}
          onSwitchToDemo={switchToDemo}
          mode={mode}
        />
      </main>
    </div>
  );
}
