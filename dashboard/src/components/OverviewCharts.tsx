"use client";

import React, { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatCost, formatDateLabel, formatDuration, formatNumber } from "@/lib/format";
import type { ModelBreakdown, TimeseriesPoint } from "@/lib/types";

interface OverviewChartsProps {
  timeseries: TimeseriesPoint[];
  models: ModelBreakdown[];
}

interface TooltipPayloadEntry {
  name?: string;
  value?: number;
  color?: string;
  dataKey?: string;
}

function CustomTooltip({
  active,
  payload,
  label,
  kind,
}: {
  active?: boolean;
  payload?: TooltipPayloadEntry[];
  label?: string;
  kind: "requests" | "latency" | "cost";
}) {
  if (!active || !payload || !payload.length) return null;
  return (
    <div className="rounded border border-[#DCE1EA] bg-white px-3 py-2 text-[12px] shadow-sm">
      <div className="mb-1 font-medium text-[#101828]">
        {label ? formatDateLabel(String(label)) : ""}
      </div>
      <div className="space-y-0.5">
        {payload.map((entry) => {
          const val = Number(entry.value ?? 0);
          let formatted = formatNumber(val);
          if (kind === "latency") formatted = formatDuration(val);
          if (kind === "cost") formatted = formatCost(val);
          return (
            <div
              key={String(entry.dataKey ?? entry.name)}
              className="flex items-center justify-between gap-4"
            >
              <span className="flex items-center gap-1.5 text-[#475467]">
                <span
                  className="h-2 w-2 rounded-sm"
                  style={{ backgroundColor: entry.color || "#1D4ED8" }}
                />
                {entry.name}
              </span>
              <span className="font-mono font-medium text-[#101828] tabular-nums">
                {formatted}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function OverviewCharts({ timeseries, models }: OverviewChartsProps) {
  const [rightTab, setRightTab] = useState<"latency" | "cost">("latency");
  const hasData = timeseries.length > 0;

  return (
    <section aria-label="Analytics charts" className="space-y-4">
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-md border border-[#DCE1EA] bg-white p-4">
          <div className="mb-3 flex items-center justify-between">
            <div>
              <h2 className="text-[13px] font-semibold text-[#101828]">
                Requests and errors per day
              </h2>
              <p className="text-[12px] text-[#667085]">
                Daily trace volume alongside failed executions
              </p>
            </div>
            <div className="flex items-center gap-3 text-[11px] text-[#475467]">
              <span className="flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-sm bg-[#1D4ED8]" />
                Traces
              </span>
              <span className="flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-sm bg-[#DC2626]" />
                Errors
              </span>
            </div>
          </div>

          {hasData ? (
            <div className="h-[220px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart
                  data={timeseries}
                  margin={{ top: 8, right: 8, left: -16, bottom: 0 }}
                >
                  <CartesianGrid stroke="#ECEFF4" vertical={false} />
                  <XAxis
                    dataKey="date"
                    tickFormatter={formatDateLabel}
                    tick={{ fontSize: 11, fill: "#667085" }}
                    axisLine={{ stroke: "#DCE1EA" }}
                    tickLine={false}
                  />
                  <YAxis
                    allowDecimals={false}
                    tick={{ fontSize: 11, fill: "#667085" }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip content={<CustomTooltip kind="requests" />} />
                  <Bar
                    dataKey="traces"
                    name="Traces"
                    fill="#1D4ED8"
                    radius={[3, 3, 0, 0]}
                    maxBarSize={28}
                  />
                  <Bar
                    dataKey="errors"
                    name="Errors"
                    fill="#DC2626"
                    radius={[3, 3, 0, 0]}
                    maxBarSize={28}
                  />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="flex h-[220px] items-center justify-center rounded border border-dashed border-[#DCE1EA] bg-[#F6F7F9] text-[12px] text-[#667085]">
              No traces recorded in this date window.
            </div>
          )}
        </div>

        <div className="rounded-md border border-[#DCE1EA] bg-white p-4">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-[13px] font-semibold text-[#101828]">
                {rightTab === "latency" ? "Latency distribution (p50 / p95)" : "Daily spend"}
              </h2>
              <p className="text-[12px] text-[#667085]">
                {rightTab === "latency"
                  ? "Median and tail response times per day"
                  : "Estimated USD cost across model calls"}
              </p>
            </div>

            <div className="flex items-center rounded border border-[#DCE1EA] bg-[#F6F7F9] p-0.5 text-[12px]">
              <button
                type="button"
                onClick={() => setRightTab("latency")}
                className={`rounded px-2.5 py-1 font-medium transition-colors ${
                  rightTab === "latency"
                    ? "bg-white text-[#101828] ring-1 ring-[#DCE1EA]"
                    : "text-[#475467] hover:text-[#101828]"
                }`}
              >
                Latency
              </button>
              <button
                type="button"
                onClick={() => setRightTab("cost")}
                className={`rounded px-2.5 py-1 font-medium transition-colors ${
                  rightTab === "cost"
                    ? "bg-white text-[#101828] ring-1 ring-[#DCE1EA]"
                    : "text-[#475467] hover:text-[#101828]"
                }`}
              >
                Cost
              </button>
            </div>
          </div>

          {hasData ? (
            <div className="h-[220px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                {rightTab === "latency" ? (
                  <LineChart
                    data={timeseries}
                    margin={{ top: 8, right: 8, left: -12, bottom: 0 }}
                  >
                    <CartesianGrid stroke="#ECEFF4" vertical={false} />
                    <XAxis
                      dataKey="date"
                      tickFormatter={formatDateLabel}
                      tick={{ fontSize: 11, fill: "#667085" }}
                      axisLine={{ stroke: "#DCE1EA" }}
                      tickLine={false}
                    />
                    <YAxis
                      tickFormatter={(v) => `${v}ms`}
                      tick={{ fontSize: 11, fill: "#667085" }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <Tooltip content={<CustomTooltip kind="latency" />} />
                    <Line
                      type="monotone"
                      dataKey="p50_latency_ms"
                      name="p50"
                      stroke="#1D4ED8"
                      strokeWidth={2}
                      dot={{ r: 3, fill: "#1D4ED8" }}
                    />
                    <Line
                      type="monotone"
                      dataKey="p95_latency_ms"
                      name="p95"
                      stroke="#6D28D9"
                      strokeWidth={2}
                      strokeDasharray="4 3"
                      dot={{ r: 3, fill: "#6D28D9" }}
                    />
                  </LineChart>
                ) : (
                  <BarChart
                    data={timeseries}
                    margin={{ top: 8, right: 8, left: -8, bottom: 0 }}
                  >
                    <CartesianGrid stroke="#ECEFF4" vertical={false} />
                    <XAxis
                      dataKey="date"
                      tickFormatter={formatDateLabel}
                      tick={{ fontSize: 11, fill: "#667085" }}
                      axisLine={{ stroke: "#DCE1EA" }}
                      tickLine={false}
                    />
                    <YAxis
                      tickFormatter={(v) => `$${Number(v).toFixed(3)}`}
                      tick={{ fontSize: 11, fill: "#667085" }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <Tooltip content={<CustomTooltip kind="cost" />} />
                    <Bar
                      dataKey="cost_usd"
                      name="Spend (USD)"
                      fill="#0D9488"
                      radius={[3, 3, 0, 0]}
                      maxBarSize={28}
                    />
                  </BarChart>
                )}
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="flex h-[220px] items-center justify-center rounded border border-dashed border-[#DCE1EA] bg-[#F6F7F9] text-[12px] text-[#667085]">
              No latency or spend metrics available yet.
            </div>
          )}
        </div>
      </div>

      {models.length > 0 && (
        <div className="rounded-md border border-[#DCE1EA] bg-white">
          <div className="border-b border-[#DCE1EA] px-4 py-2.5">
            <h2 className="text-[13px] font-semibold text-[#101828]">Model usage breakdown</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[13px]">
              <thead className="border-b border-[#DCE1EA] bg-[#F6F7F9] text-[12px] font-medium text-[#475467]">
                <tr>
                  <th className="px-4 py-2">Model</th>
                  <th className="px-4 py-2 text-right">Calls</th>
                  <th className="px-4 py-2 text-right">Tokens</th>
                  <th className="px-4 py-2 text-right">Cost</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#ECEFF4]">
                {models.map((m) => (
                  <tr key={m.model} className="hover:bg-[#F6F7F9]">
                    <td className="px-4 py-2 font-mono text-[12px] text-[#101828]">{m.model}</td>
                    <td className="px-4 py-2 text-right font-mono text-[12px] text-[#475467] tabular-nums">
                      {formatNumber(m.calls)}
                    </td>
                    <td className="px-4 py-2 text-right font-mono text-[12px] text-[#475467] tabular-nums">
                      {formatNumber(m.tokens)}
                    </td>
                    <td className="px-4 py-2 text-right font-mono text-[12px] text-[#101828] tabular-nums">
                      {formatCost(m.cost_usd)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </section>
  );
}
