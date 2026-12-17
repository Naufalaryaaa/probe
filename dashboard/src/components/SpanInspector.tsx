"use client";

import React, { useMemo, useState } from "react";
import { AlertCircle, Check, Copy } from "lucide-react";
import { formatCost, formatDuration, formatNumber, KIND_META } from "@/lib/format";
import type { SpanRecord } from "@/lib/types";

interface SpanInspectorProps {
  span: SpanRecord | null;
  traceStartMs: number;
}

type InspectorTab = "input" | "output" | "attributes" | "raw";

function formatPayload(value: unknown): string {
  if (value === null || value === undefined) return "null";
  if (typeof value === "string") return value;
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

export function SpanInspector({ span, traceStartMs }: SpanInspectorProps) {
  const [tab, setTab] = useState<InspectorTab>("input");
  const [copied, setCopied] = useState(false);

  const tabContent = useMemo(() => {
    if (!span) return "";
    if (tab === "input") return formatPayload(span.input);
    if (tab === "output") return formatPayload(span.output);
    if (tab === "attributes") return formatPayload(span.attributes ?? {});
    return formatPayload(span);
  }, [span, tab]);

  if (!span) {
    return (
      <div className="flex h-64 items-center justify-center rounded-md border border-[#DCE1EA] bg-white p-6 text-[13px] text-[#667085]">
        Select a span in the waterfall to inspect inputs, outputs, and attributes.
      </div>
    );
  }

  const meta = KIND_META[span.kind] || KIND_META.default;
  const isError = span.status === "error";
  const attrs = span.attributes || {};
  const model = (attrs["llm.model"] ?? attrs.model) as string | undefined;
  const promptTokens = Number(attrs["llm.prompt_tokens"] ?? 0);
  const completionTokens = Number(attrs["llm.completion_tokens"] ?? 0);
  const costUsd = Number(attrs["llm.cost_usd"] ?? 0);
  const hasLlmUsage = Boolean(model || promptTokens || completionTokens || costUsd);
  const durationMs = Math.max(0, span.end_ms - span.start_ms);
  const startOffsetMs = Math.max(0, span.start_ms - traceStartMs);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(tabContent);
      setCopied(true);
      setTimeout(() => setCopied(false), 1200);
    } catch {
      // clipboard unavailable
    }
  }

  return (
    <div className="overflow-hidden rounded-md border border-[#DCE1EA] bg-white">
      <div className="border-b border-[#DCE1EA] p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-2">
            <span
              className="shrink-0 rounded px-1.5 py-0.5 font-mono text-[11px] font-medium"
              style={{
                color: isError ? "#DC2626" : meta.color,
                backgroundColor: isError ? "#FEF2F2" : meta.bg,
                border: `1px solid ${isError ? "#FECACA" : meta.border}`,
              }}
            >
              {meta.label}
            </span>
            <h3 className="truncate text-[14px] font-semibold text-[#101828]">{span.name}</h3>
          </div>

          <span
            className={`rounded px-2 py-0.5 font-mono text-[11px] font-medium ${
              isError
                ? "bg-[#FEF2F2] text-[#DC2626] ring-1 ring-[#FECACA]"
                : "bg-[#F0FDFA] text-[#0D9488] ring-1 ring-[#99F6E4]"
            }`}
          >
            {span.status}
          </span>
        </div>

        <dl className="mt-3 grid grid-cols-2 gap-2 font-mono text-[11px] text-[#475467]">
          <div>
            <dt className="text-[#667085]">Span ID</dt>
            <dd className="truncate text-[#101828]">{span.span_id}</dd>
          </div>
          <div>
            <dt className="text-[#667085]">Parent ID</dt>
            <dd className="truncate text-[#101828]">{span.parent_id || "root"}</dd>
          </div>
          <div>
            <dt className="text-[#667085]">Start offset</dt>
            <dd className="text-[#101828] tabular-nums">+{formatDuration(startOffsetMs)}</dd>
          </div>
          <div>
            <dt className="text-[#667085]">Duration</dt>
            <dd className="font-semibold text-[#101828] tabular-nums">
              {formatDuration(durationMs)}
            </dd>
          </div>
        </dl>

        {hasLlmUsage && (
          <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 rounded border border-[#DDD6FE] bg-[#F5F3FF] px-3 py-2 font-mono text-[11px] text-[#475467]">
            {model && (
              <span>
                Model: <strong className="font-medium text-[#6D28D9]">{model}</strong>
              </span>
            )}
            <span>
              In: <strong className="font-medium text-[#101828]">{formatNumber(promptTokens)}</strong>
            </span>
            <span>
              Out:{" "}
              <strong className="font-medium text-[#101828]">
                {formatNumber(completionTokens)}
              </strong>
            </span>
            <span>
              Cost: <strong className="font-medium text-[#101828]">{formatCost(costUsd)}</strong>
            </span>
          </div>
        )}

        {isError && span.error && (
          <div className="mt-3 flex items-start gap-2 rounded border border-[#FECACA] bg-[#FEF2F2] p-3 text-[12px] text-[#DC2626]">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <pre className="overflow-x-auto whitespace-pre-wrap font-mono text-[11px]">
              {span.error}
            </pre>
          </div>
        )}
      </div>

      <div className="flex items-center justify-between border-b border-[#DCE1EA] bg-[#F6F7F9] px-3 py-1.5">
        <div className="flex items-center gap-1 text-[12px]">
          {(["input", "output", "attributes", "raw"] as const).map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => setTab(t)}
              className={`rounded px-2.5 py-1 font-medium capitalize transition-colors ${
                tab === t
                  ? "bg-white text-[#101828] ring-1 ring-[#DCE1EA]"
                  : "text-[#475467] hover:text-[#101828]"
              }`}
            >
              {t}
            </button>
          ))}
        </div>

        <button
          type="button"
          onClick={handleCopy}
          className="inline-flex items-center gap-1 rounded border border-[#DCE1EA] bg-white px-2 py-1 text-[11px] font-medium text-[#475467] hover:text-[#101828]"
        >
          {copied ? (
            <>
              <Check className="h-3 w-3 text-[#0D9488]" />
              Copied
            </>
          ) : (
            <>
              <Copy className="h-3 w-3" />
              Copy JSON
            </>
          )}
        </button>
      </div>

      <div className="max-h-[460px] overflow-auto bg-[#F6F7F9] p-4">
        <pre className="whitespace-pre-wrap break-words font-mono text-[12px] leading-relaxed text-[#101828]">
          {tabContent}
        </pre>
      </div>
    </div>
  );
}
