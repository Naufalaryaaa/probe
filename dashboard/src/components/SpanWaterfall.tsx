"use client";

import React, { useMemo, useState } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";
import { buildSpanTree, formatDuration, KIND_META } from "@/lib/format";
import type { SpanRecord } from "@/lib/types";

interface SpanWaterfallProps {
  spans: SpanRecord[];
  selectedSpanId: string | null;
  onSelectSpan: (spanId: string) => void;
}

export function SpanWaterfall({
  spans,
  selectedSpanId,
  onSelectSpan,
}: SpanWaterfallProps) {
  const [collapsedIds, setCollapsedIds] = useState<Set<string>>(new Set());

  const nodes = useMemo(() => buildSpanTree(spans), [spans]);
  const traceStart = useMemo(
    () => (spans.length ? Math.min(...spans.map((s) => s.start_ms)) : 0),
    [spans],
  );
  const totalMs = useMemo(() => {
    if (!spans.length) return 1;
    return Math.max(1, Math.max(...spans.map((s) => s.end_ms)) - traceStart);
  }, [spans, traceStart]);

  const byId = useMemo(() => {
    const map = new Map<string, SpanRecord>();
    for (const sp of spans) map.set(sp.span_id, sp);
    return map;
  }, [spans]);

  const visibleNodes = useMemo(() => {
    return nodes.filter((node) => {
      let curParent = node.span.parent_id;
      while (curParent) {
        if (collapsedIds.has(curParent)) return false;
        curParent = byId.get(curParent)?.parent_id ?? null;
      }
      return true;
    });
  }, [nodes, collapsedIds, byId]);

  function toggleCollapse(spanId: string) {
    setCollapsedIds((prev) => {
      const next = new Set(prev);
      if (next.has(spanId)) next.delete(spanId);
      else next.add(spanId);
      return next;
    });
  }

  function handleKeyDown(e: React.KeyboardEvent, index: number) {
    if (e.key === "ArrowDown" && index < visibleNodes.length - 1) {
      e.preventDefault();
      onSelectSpan(visibleNodes[index + 1].span.span_id);
    } else if (e.key === "ArrowUp" && index > 0) {
      e.preventDefault();
      onSelectSpan(visibleNodes[index - 1].span.span_id);
    }
  }

  const ticks = [0, 0.25, 0.5, 0.75, 1];

  return (
    <div className="overflow-hidden rounded-md border border-[#DCE1EA] bg-white">
      <div className="grid grid-cols-[minmax(200px,1.25fr)_minmax(180px,1fr)_72px] items-center border-b border-[#DCE1EA] bg-[#F6F7F9] px-3 py-2 text-[11px] font-medium text-[#475467]">
        <div>Span hierarchy ({spans.length})</div>
        <div className="flex items-center justify-between px-2 font-mono text-[10px] text-[#667085] tabular-nums">
          {ticks.map((pct) => (
            <span key={pct}>{formatDuration(Math.round(totalMs * pct))}</span>
          ))}
        </div>
        <div className="text-right">Duration</div>
      </div>

      <div role="listbox" aria-label="Span timeline" className="divide-y divide-[#ECEFF4]">
        {visibleNodes.map((node, index) => {
          const { span, depth, hasChildren, durationMs, offsetPct, widthPct } = node;
          const isSelected = span.span_id === selectedSpanId;
          const isError = span.status === "error";
          const meta = KIND_META[span.kind] || KIND_META.default;
          const barColor = isError ? "#DC2626" : meta.color;
          const isCollapsed = collapsedIds.has(span.span_id);

          return (
            <div
              key={span.span_id}
              role="option"
              tabIndex={0}
              aria-selected={isSelected}
              onClick={() => onSelectSpan(span.span_id)}
              onKeyDown={(e) => handleKeyDown(e, index)}
              className={`grid cursor-pointer grid-cols-[minmax(200px,1.25fr)_minmax(180px,1fr)_72px] items-center px-3 py-2 text-[12px] transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-inset focus-visible:outline-[#1D4ED8] ${
                isSelected ? "bg-[#EFF6FF]" : "hover:bg-[#F6F7F9]"
              }`}
            >
              <div
                className="flex min-w-0 items-center gap-1.5 pr-2"
                style={{ paddingLeft: `${depth * 16}px` }}
              >
                {depth > 0 && (
                  <span
                    aria-hidden="true"
                    className="h-3.5 w-px shrink-0 bg-[#DCE1EA]"
                  />
                )}
                {hasChildren ? (
                  <button
                    type="button"
                    aria-label={isCollapsed ? "Expand child spans" : "Collapse child spans"}
                    onClick={(e) => {
                      e.stopPropagation();
                      toggleCollapse(span.span_id);
                    }}
                    className="flex h-4 w-4 shrink-0 items-center justify-center rounded text-[#667085] hover:bg-[#ECEFF4] hover:text-[#101828]"
                  >
                    {isCollapsed ? (
                      <ChevronRight className="h-3 w-3" />
                    ) : (
                      <ChevronDown className="h-3 w-3" />
                    )}
                  </button>
                ) : (
                  <span className="h-4 w-4 shrink-0" />
                )}

                <span
                  className="shrink-0 rounded px-1.5 py-0.5 font-mono text-[10px] font-medium"
                  style={{
                    color: isError ? "#DC2626" : meta.color,
                    backgroundColor: isError ? "#FEF2F2" : meta.bg,
                    border: `1px solid ${isError ? "#FECACA" : meta.border}`,
                  }}
                >
                  {meta.label}
                </span>

                <span
                  title={span.name}
                  className={`truncate font-medium ${
                    isError ? "text-[#DC2626]" : "text-[#101828]"
                  }`}
                >
                  {span.name}
                </span>
              </div>

              <div className="px-2">
                <div className="relative h-4 w-full rounded-sm bg-[#ECEFF4]">
                  <div
                    className="absolute top-0.5 h-3 rounded-sm"
                    style={{
                      left: `${offsetPct}%`,
                      width: `${widthPct}%`,
                      backgroundColor: barColor,
                    }}
                  />
                </div>
              </div>

              <div className="text-right font-mono text-[11px] font-medium text-[#475467] tabular-nums">
                {formatDuration(durationMs)}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
