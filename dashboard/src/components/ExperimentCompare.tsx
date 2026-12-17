"use client";

import React from "react";
import Link from "next/link";
import { formatCost, formatDuration, formatPercent } from "@/lib/format";
import type { ExperimentCompareResponse, ExperimentResultRecord } from "@/lib/types";

interface ExperimentCompareProps {
  comparison: ExperimentCompareResponse;
}

function formatDeltaPct(delta: number): string {
  const pct = (delta * 100).toFixed(1);
  if (delta > 0) return `+${pct}%`;
  if (delta < 0) return `${pct}%`;
  return "0.0%";
}

function formatDeltaScore(delta: number): string {
  const val = delta.toFixed(2);
  if (delta > 0) return `+${val}`;
  return val;
}

function formatOutputText(output: unknown): string {
  if (output === null || output === undefined) return "—";
  if (typeof output === "string") return output;
  if (typeof output === "object" && "answer" in output) {
    const obj = output as { answer?: unknown; route?: unknown };
    const prefix = obj.route ? `[${String(obj.route)}] ` : "";
    return `${prefix}${String(obj.answer ?? "")}`;
  }
  try {
    return JSON.stringify(output);
  } catch {
    return String(output);
  }
}

function formatQuestion(input: unknown): string {
  if (input === null || input === undefined) return "—";
  if (typeof input === "string") return input;
  if (typeof input === "object" && "question" in input) {
    return String((input as { question?: unknown }).question ?? "");
  }
  try {
    return JSON.stringify(input);
  } catch {
    return String(input);
  }
}

function ResultPane({
  label,
  runName,
  result,
}: {
  label: string;
  runName: string;
  result: ExperimentResultRecord | null;
}) {
  if (!result) {
    return (
      <div className="rounded border border-dashed border-[#DCE1EA] bg-[#F6F7F9] p-3 text-[12px] text-[#667085]">
        Not evaluated in {runName}
      </div>
    );
  }

  return (
    <div className="rounded border border-[#DCE1EA] bg-[#F6F7F9] p-3">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <span className="text-[11px] font-medium text-[#475467]">
          {label}: <span className="font-mono text-[#101828]">{runName}</span>
        </span>
        <div className="flex items-center gap-2 font-mono text-[11px] text-[#667085] tabular-nums">
          <span>{formatDuration(result.latency_ms)}</span>
          {result.trace_id && (
            <Link
              href={`/traces/${encodeURIComponent(result.trace_id)}`}
              className="font-sans font-medium text-[#1D4ED8] hover:underline"
            >
              Inspect trace
            </Link>
          )}
        </div>
      </div>

      <p className="text-[12px] leading-relaxed text-[#101828]">
        {result.error ? result.error : formatOutputText(result.output)}
      </p>

      <div className="mt-2.5 flex flex-wrap gap-1.5">
        {Object.entries(result.scores).map(([sName, entry]) => (
          <span
            key={sName}
            title={entry.reason || undefined}
            className={`inline-flex items-center gap-1 rounded px-2 py-0.5 font-mono text-[11px] ${
              entry.passed
                ? "bg-[#F0FDFA] text-[#0D9488] ring-1 ring-[#99F6E4]"
                : "bg-[#FEF2F2] text-[#DC2626] ring-1 ring-[#FECACA]"
            }`}
          >
            <span>{sName}</span>
            <span className="font-semibold">{entry.value.toFixed(2)}</span>
          </span>
        ))}
      </div>

      {Object.values(result.scores).some((s) => !s.passed && s.reason) && (
        <p className="mt-2 font-mono text-[11px] text-[#DC2626]">
          {Object.entries(result.scores)
            .filter(([, s]) => !s.passed && s.reason)
            .map(([k, s]) => `${k}: ${s.reason}`)
            .join(" | ")}
        </p>
      )}
    </div>
  );
}

export function ExperimentCompare({ comparison }: ExperimentCompareProps) {
  const {
    base,
    candidate,
    score_deltas,
    overall_delta,
    pass_rate_delta,
    avg_latency_delta_ms,
    cost_delta_usd,
    summary_counts,
    items,
  } = comparison;

  const scorers = Object.keys(score_deltas);

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 divide-y divide-[#DCE1EA] rounded-md border border-[#DCE1EA] bg-white sm:grid-cols-2 sm:divide-x sm:divide-y-0 lg:grid-cols-4">
        <div className="px-4 py-3.5 sm:px-5">
          <div className="text-[12px] font-medium text-[#475467]">Overall score delta</div>
          <div className="mt-1 flex items-baseline justify-between gap-2">
            <span
              className={`font-mono text-[20px] font-semibold tabular-nums ${
                overall_delta > 0
                  ? "text-[#0D9488]"
                  : overall_delta < 0
                    ? "text-[#DC2626]"
                    : "text-[#101828]"
              }`}
            >
              {formatDeltaScore(overall_delta)}
            </span>
            <span className="font-mono text-[12px] text-[#667085] tabular-nums">
              {base.overall_score.toFixed(2)} to {candidate.overall_score.toFixed(2)}
            </span>
          </div>
        </div>

        <div className="px-4 py-3.5 sm:px-5">
          <div className="text-[12px] font-medium text-[#475467]">Pass rate delta</div>
          <div className="mt-1 flex items-baseline justify-between gap-2">
            <span
              className={`font-mono text-[20px] font-semibold tabular-nums ${
                pass_rate_delta > 0
                  ? "text-[#0D9488]"
                  : pass_rate_delta < 0
                    ? "text-[#DC2626]"
                    : "text-[#101828]"
              }`}
            >
              {formatDeltaPct(pass_rate_delta)}
            </span>
            <span className="font-mono text-[12px] text-[#667085] tabular-nums">
              {formatPercent(base.pass_rate)} to {formatPercent(candidate.pass_rate)}
            </span>
          </div>
        </div>

        <div className="px-4 py-3.5 sm:px-5">
          <div className="text-[12px] font-medium text-[#475467]">Latency & cost delta</div>
          <div className="mt-1 flex items-baseline justify-between gap-2">
            <span className="font-mono text-[20px] font-semibold text-[#101828] tabular-nums">
              {avg_latency_delta_ms > 0 ? `+${avg_latency_delta_ms}ms` : `${avg_latency_delta_ms}ms`}
            </span>
            <span className="font-mono text-[12px] text-[#667085] tabular-nums">
              {cost_delta_usd >= 0
                ? `+${formatCost(cost_delta_usd)}`
                : `-${formatCost(Math.abs(cost_delta_usd))}`}
            </span>
          </div>
        </div>

        <div className="px-4 py-3.5 sm:px-5">
          <div className="text-[12px] font-medium text-[#475467]">Case outcomes</div>
          <div className="mt-1.5 flex items-center gap-3 font-mono text-[12px] tabular-nums">
            <span className="text-[#0D9488]">+{summary_counts.improved} improved</span>
            <span className="text-[#DC2626]">-{summary_counts.regressed} regressed</span>
            <span className="text-[#667085]">{summary_counts.unchanged} same</span>
          </div>
        </div>
      </div>

      {scorers.length > 0 && (
        <div className="rounded-md border border-[#DCE1EA] bg-white">
          <div className="border-b border-[#DCE1EA] px-4 py-2.5">
            <h3 className="text-[13px] font-semibold text-[#101828]">Per-scorer breakdown</h3>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[13px]">
              <thead className="border-b border-[#DCE1EA] bg-[#F6F7F9] text-[12px] font-medium text-[#475467]">
                <tr>
                  <th className="px-4 py-2">Scorer</th>
                  <th className="px-4 py-2 text-right">Base ({base.name})</th>
                  <th className="px-4 py-2 text-right">Candidate ({candidate.name})</th>
                  <th className="px-4 py-2 text-right">Delta</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#ECEFF4]">
                {scorers.map((s) => {
                  const bVal = base.avg_scores[s] ?? 0;
                  const cVal = candidate.avg_scores[s] ?? 0;
                  const dVal = score_deltas[s] ?? 0;
                  return (
                    <tr key={s} className="hover:bg-[#F6F7F9]">
                      <td className="px-4 py-2 font-mono text-[12px] text-[#101828]">{s}</td>
                      <td className="px-4 py-2 text-right font-mono text-[12px] text-[#475467] tabular-nums">
                        {bVal.toFixed(3)}
                      </td>
                      <td className="px-4 py-2 text-right font-mono text-[12px] text-[#101828] tabular-nums">
                        {cVal.toFixed(3)}
                      </td>
                      <td
                        className={`px-4 py-2 text-right font-mono text-[12px] font-medium tabular-nums ${
                          dVal > 0
                            ? "text-[#0D9488]"
                            : dVal < 0
                              ? "text-[#DC2626]"
                              : "text-[#667085]"
                        }`}
                      >
                        {formatDeltaScore(dVal)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="space-y-3">
        {items.map((item) => (
          <div
            key={item.item_id}
            className="rounded-md border border-[#DCE1EA] bg-white p-4"
          >
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded border border-[#DCE1EA] bg-[#F6F7F9] px-2 py-0.5 font-mono text-[11px] font-medium text-[#101828]">
                  {item.external_id || item.item_id}
                </span>
                <span
                  className={`rounded px-2 py-0.5 font-mono text-[11px] font-medium ${
                    item.status === "improved"
                      ? "bg-[#F0FDFA] text-[#0D9488] ring-1 ring-[#99F6E4]"
                      : item.status === "regressed"
                        ? "bg-[#FEF2F2] text-[#DC2626] ring-1 ring-[#FECACA]"
                        : "bg-[#F6F7F9] text-[#475467] ring-1 ring-[#DCE1EA]"
                  }`}
                >
                  {item.status} ({formatDeltaScore(item.delta)})
                </span>
              </div>
            </div>

            <p className="mb-3 text-[13px] font-medium text-[#101828]">
              {formatQuestion(item.input)}
            </p>

            <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
              <ResultPane label="Base" runName={base.name} result={item.base} />
              <ResultPane label="Candidate" runName={candidate.name} result={item.candidate} />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
