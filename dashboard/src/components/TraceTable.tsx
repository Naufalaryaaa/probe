"use client";

import React from "react";
import Link from "next/link";
import { RefreshCw, Search } from "lucide-react";
import { formatCost, formatDuration, formatNumber, formatTimeShort } from "@/lib/format";
import type { TraceSummary } from "@/lib/types";

interface TraceTableProps {
  traces: TraceSummary[];
  projects: string[];
  projectFilter: string;
  onProjectChange: (project: string) => void;
  statusFilter: "all" | "ok" | "error";
  onStatusChange: (status: "all" | "ok" | "error") => void;
  searchQuery: string;
  onSearchChange: (q: string) => void;
  onRefresh: () => void;
  loading?: boolean;
  onSwitchToDemo?: () => void;
  mode: "live" | "demo";
}

export function TraceTable({
  traces,
  projects,
  projectFilter,
  onProjectChange,
  statusFilter,
  onStatusChange,
  searchQuery,
  onSearchChange,
  onRefresh,
  loading,
  onSwitchToDemo,
  mode,
}: TraceTableProps) {
  return (
    <section
      aria-label="Trace explorer"
      className="rounded-md border border-[#DCE1EA] bg-white"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#DCE1EA] px-4 py-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-[#667085]" />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder="Search span name or trace ID"
              aria-label="Search traces"
              className="h-8 w-56 rounded border border-[#DCE1EA] bg-[#F6F7F9] pl-8 pr-2.5 text-[12px] text-[#101828] placeholder:text-[#667085] focus:border-[#1D4ED8] focus:bg-white focus:outline-none sm:w-64"
            />
          </div>

          <select
            value={projectFilter}
            onChange={(e) => onProjectChange(e.target.value)}
            aria-label="Filter by project"
            className="h-8 rounded border border-[#DCE1EA] bg-white px-2.5 text-[12px] font-medium text-[#101828] focus:border-[#1D4ED8] focus:outline-none"
          >
            <option value="">All projects</option>
            {projects.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>

          <div
            role="group"
            aria-label="Filter by status"
            className="flex items-center rounded border border-[#DCE1EA] bg-[#F6F7F9] p-0.5 text-[12px]"
          >
            {(["all", "ok", "error"] as const).map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => onStatusChange(s)}
                className={`rounded px-2.5 py-1 font-medium capitalize transition-colors ${
                  statusFilter === s
                    ? "bg-white text-[#101828] ring-1 ring-[#DCE1EA]"
                    : "text-[#475467] hover:text-[#101828]"
                }`}
              >
                {s === "all" ? "All" : s === "ok" ? "Ok" : "Error"}
              </button>
            ))}
          </div>
        </div>

        <button
          type="button"
          onClick={onRefresh}
          className="inline-flex h-8 items-center gap-1.5 rounded border border-[#DCE1EA] bg-white px-2.5 text-[12px] font-medium text-[#101828] hover:bg-[#F6F7F9] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#1D4ED8]"
        >
          <RefreshCw className={`h-3.5 w-3.5 text-[#475467] ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {traces.length === 0 ? (
        <div className="px-6 py-10 text-center">
          <p className="text-[14px] font-medium text-[#101828]">
            {loading ? "Loading traces..." : "No traces match the current filters"}
          </p>
          <p className="mx-auto mt-1 max-w-md text-[12px] text-[#475467]">
            {mode === "live"
              ? "Run `python examples/seed_demo.py` or `python examples/quickstart.py` to populate this server, or explore the built-in guest demo dataset."
              : "Clear your search query or switch filters to inspect the sample traces."}
          </p>
          {mode === "live" && onSwitchToDemo && (
            <button
              type="button"
              onClick={onSwitchToDemo}
              className="mt-4 inline-flex items-center rounded bg-[#1D4ED8] px-3 py-1.5 text-[12px] font-medium text-white hover:bg-[#1E40AF]"
            >
              Open guest demo
            </button>
          )}
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[13px]">
            <thead className="border-b border-[#DCE1EA] bg-[#F6F7F9] text-[12px] font-medium text-[#475467]">
              <tr>
                <th className="px-4 py-2.5">Trace</th>
                <th className="px-4 py-2.5">Project</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5">Model / Route</th>
                <th className="px-4 py-2.5 text-right">Spans</th>
                <th className="px-4 py-2.5 text-right">Latency</th>
                <th className="px-4 py-2.5 text-right">Tokens</th>
                <th className="px-4 py-2.5 text-right">Cost</th>
                <th className="px-4 py-2.5 text-right">Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#ECEFF4]">
              {traces.map((t) => {
                const totalTok = t.prompt_tokens + t.completion_tokens;
                const isErr = t.status === "error";
                return (
                  <tr key={t.trace_id} className="group hover:bg-[#F6F7F9]">
                    <td className="px-4 py-2.5">
                      <Link
                        href={`/traces/${encodeURIComponent(t.trace_id)}`}
                        className="block focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#1D4ED8]"
                      >
                        <div className="font-medium text-[#101828] group-hover:text-[#1D4ED8]">
                          {t.name}
                        </div>
                        <div className="mt-0.5 flex items-center gap-2 font-mono text-[11px] text-[#667085]">
                          <span>{t.trace_id.slice(0, 12)}</span>
                          {t.error_message && (
                            <span className="max-w-[260px] truncate text-[#DC2626]">
                              {t.error_message}
                            </span>
                          )}
                        </div>
                      </Link>
                    </td>
                    <td className="px-4 py-2.5">
                      <span className="inline-flex rounded border border-[#DCE1EA] bg-[#F6F7F9] px-2 py-0.5 font-mono text-[11px] text-[#475467]">
                        {t.project}
                      </span>
                    </td>
                    <td className="px-4 py-2.5">
                      <span
                        className={`inline-flex items-center gap-1.5 rounded px-2 py-0.5 font-mono text-[11px] font-medium ${
                          isErr
                            ? "bg-[#FEF2F2] text-[#DC2626] ring-1 ring-[#FECACA]"
                            : "bg-[#F0FDFA] text-[#0D9488] ring-1 ring-[#99F6E4]"
                        }`}
                      >
                        <span
                          className={`h-1.5 w-1.5 rounded-full ${
                            isErr ? "bg-[#DC2626]" : "bg-[#0D9488]"
                          }`}
                        />
                        {t.status}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-[11px] text-[#475467]">
                      <div>{t.model || "—"}</div>
                      {t.route && <div className="text-[#667085]">{t.route}</div>}
                    </td>
                    <td className="px-4 py-2.5 text-right font-mono text-[12px] text-[#475467] tabular-nums">
                      {t.span_count}
                    </td>
                    <td className="px-4 py-2.5 text-right font-mono text-[12px] font-medium text-[#101828] tabular-nums">
                      {formatDuration(t.duration_ms)}
                    </td>
                    <td className="px-4 py-2.5 text-right font-mono text-[12px] text-[#475467] tabular-nums">
                      {formatNumber(totalTok)}
                    </td>
                    <td className="px-4 py-2.5 text-right font-mono text-[12px] text-[#101828] tabular-nums">
                      {formatCost(t.cost_usd)}
                    </td>
                    <td className="px-4 py-2.5 text-right font-mono text-[11px] text-[#667085] tabular-nums">
                      {formatTimeShort(t.start_ms)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
