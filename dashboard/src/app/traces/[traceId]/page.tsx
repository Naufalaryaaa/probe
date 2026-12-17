"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { useProbe } from "@/components/ProbeProvider";
import { SpanInspector } from "@/components/SpanInspector";
import { SpanWaterfall } from "@/components/SpanWaterfall";
import { TopBar } from "@/components/TopBar";
import { fetchTraceDetail } from "@/lib/api";
import { getDemoTraceDetail } from "@/lib/demo-data";
import { formatCost, formatDuration, formatNumber, formatTimeShort } from "@/lib/format";
import type { TraceDetail } from "@/lib/types";

export default function TraceDetailPage() {
  const params = useParams<{ traceId: string }>();
  const traceId = decodeURIComponent(params.traceId || "");
  const { ready, mode, endpoint, apiKey, switchToDemo } = useProbe();

  const [detail, setDetail] = useState<TraceDetail | null>(null);
  const [selectedSpanId, setSelectedSpanId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!ready || !traceId) return;
    let cancelled = false;
    setLoading(true);
    setError(null);

    async function run() {
      if (mode === "demo") {
        const demo = getDemoTraceDetail(traceId);
        if (!cancelled) {
          setDetail(demo);
          setSelectedSpanId(demo?.spans[0]?.span_id ?? null);
          if (!demo) setError("Trace not found in guest demo dataset.");
          setLoading(false);
        }
        return;
      }

      try {
        const res = await fetchTraceDetail(endpoint, apiKey, traceId);
        if (!cancelled) {
          setDetail(res);
          setSelectedSpanId(res.spans[0]?.span_id ?? null);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load trace detail.");
          setDetail(null);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    void run();
    return () => {
      cancelled = true;
    };
  }, [ready, mode, endpoint, apiKey, traceId]);

  const selectedSpan = useMemo(() => {
    if (!detail || !selectedSpanId) return null;
    return detail.spans.find((s) => s.span_id === selectedSpanId) ?? detail.spans[0] ?? null;
  }, [detail, selectedSpanId]);

  const traceStartMs = useMemo(() => {
    if (!detail?.spans.length) return 0;
    return Math.min(...detail.spans.map((s) => s.start_ms));
  }, [detail]);

  return (
    <div className="min-h-screen bg-[#F6F7F9]">
      <TopBar />

      <main className="mx-auto max-w-[1320px] space-y-5 px-4 py-6 sm:px-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 text-[13px] font-medium text-[#475467] hover:text-[#101828]"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to traces
          </Link>

          <span className="font-mono text-[12px] text-[#667085]">{traceId}</span>
        </div>

        {loading && (
          <div className="rounded-md border border-[#DCE1EA] bg-white p-8 text-center text-[13px] text-[#475467]">
            Loading span timeline...
          </div>
        )}

        {!loading && error && (
          <div className="rounded-md border border-[#FECACA] bg-[#FEF2F2] p-6 text-center">
            <p className="text-[14px] font-medium text-[#991B1B]">{error}</p>
            <div className="mt-3 flex justify-center gap-2">
              <Link
                href="/"
                className="rounded border border-[#DCE1EA] bg-white px-3 py-1.5 text-[12px] font-medium text-[#101828]"
              >
                Return to overview
              </Link>
              {mode === "live" && (
                <button
                  type="button"
                  onClick={switchToDemo}
                  className="rounded bg-[#1D4ED8] px-3 py-1.5 text-[12px] font-medium text-white"
                >
                  Open guest demo
                </button>
              )}
            </div>
          </div>
        )}

        {!loading && detail && (
          <>
            <section className="rounded-md border border-[#DCE1EA] bg-white p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-2.5">
                  <h1 className="text-[18px] font-semibold tracking-tight text-[#101828]">
                    {detail.summary.name}
                  </h1>
                  <span className="rounded border border-[#DCE1EA] bg-[#F6F7F9] px-2 py-0.5 font-mono text-[11px] text-[#475467]">
                    {detail.summary.project}
                  </span>
                  <span
                    className={`rounded px-2 py-0.5 font-mono text-[11px] font-medium ${
                      detail.summary.status === "error"
                        ? "bg-[#FEF2F2] text-[#DC2626] ring-1 ring-[#FECACA]"
                        : "bg-[#F0FDFA] text-[#0D9488] ring-1 ring-[#99F6E4]"
                    }`}
                  >
                    {detail.summary.status}
                  </span>
                </div>

                <div className="flex flex-wrap items-center gap-4 font-mono text-[12px] text-[#475467] tabular-nums">
                  <span>
                    Duration:{" "}
                    <strong className="font-semibold text-[#101828]">
                      {formatDuration(detail.summary.duration_ms)}
                    </strong>
                  </span>
                  <span>
                    Spans:{" "}
                    <strong className="font-semibold text-[#101828]">
                      {detail.summary.span_count}
                    </strong>
                  </span>
                  <span>
                    Tokens:{" "}
                    <strong className="font-semibold text-[#101828]">
                      {formatNumber(
                        detail.summary.prompt_tokens + detail.summary.completion_tokens,
                      )}
                    </strong>
                  </span>
                  <span>
                    Cost:{" "}
                    <strong className="font-semibold text-[#101828]">
                      {formatCost(detail.summary.cost_usd)}
                    </strong>
                  </span>
                  <span className="text-[#667085]">
                    {formatTimeShort(detail.summary.start_ms)}
                  </span>
                </div>
              </div>
            </section>

            <section className="grid grid-cols-1 items-start gap-4 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
              <SpanWaterfall
                spans={detail.spans}
                selectedSpanId={selectedSpan?.span_id ?? null}
                onSelectSpan={setSelectedSpanId}
              />
              <SpanInspector span={selectedSpan} traceStartMs={traceStartMs} />
            </section>
          </>
        )}
      </main>
    </div>
  );
}
