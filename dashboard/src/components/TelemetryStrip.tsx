"use client";

import React from "react";
import {
  formatCost,
  formatDuration,
  formatNumber,
  formatPercent,
} from "@/lib/format";
import type { OverviewTotals } from "@/lib/types";

interface TelemetryStripProps {
  totals: OverviewTotals;
  loading?: boolean;
}

export function TelemetryStrip({ totals, loading }: TelemetryStripProps) {
  const totalTokens = totals.total_prompt_tokens + totals.total_completion_tokens;

  const cells = [
    {
      label: "Traces recorded",
      primary: formatNumber(totals.traces),
      secondary: `${formatNumber(totals.llm_calls)} LLM calls`,
    },
    {
      label: "Latency p50 / p95",
      primary: `${formatDuration(totals.p50_latency_ms)} / ${formatDuration(totals.p95_latency_ms)}`,
      secondary: `avg ${formatDuration(totals.avg_latency_ms)}`,
    },
    {
      label: "Token spend",
      primary: formatCost(totals.total_cost_usd),
      secondary: `${formatNumber(totalTokens)} tokens`,
    },
    {
      label: "Error rate",
      primary: formatPercent(totals.error_rate),
      secondary: `${formatNumber(totals.error_traces)} failed`,
      isAlert: totals.error_traces > 0,
    },
  ];

  return (
    <section
      aria-label="Telemetry summary"
      className="grid grid-cols-1 divide-y divide-[#DCE1EA] rounded-md border border-[#DCE1EA] bg-white sm:grid-cols-2 sm:divide-x sm:divide-y-0 lg:grid-cols-4"
    >
      {cells.map((cell) => (
        <div key={cell.label} className="px-4 py-3.5 sm:px-5">
          <div className="text-[12px] font-medium text-[#475467]">{cell.label}</div>
          <div className="mt-1 flex items-baseline justify-between gap-3">
            <span
              className={`font-mono text-[20px] font-semibold tracking-tight tabular-nums ${
                loading
                  ? "text-[#98A2B3]"
                  : cell.isAlert
                    ? "text-[#DC2626]"
                    : "text-[#101828]"
              }`}
            >
              {cell.primary}
            </span>
            <span className="font-mono text-[12px] text-[#667085] tabular-nums">
              {cell.secondary}
            </span>
          </div>
        </div>
      ))}
    </section>
  );
}
