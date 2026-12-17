import type { SpanKind, SpanRecord } from "./types";

export const KIND_META: Record<
  SpanKind,
  { label: string; color: string; bg: string; border: string }
> = {
  chain: {
    label: "Chain",
    color: "#2563EB",
    bg: "#EFF6FF",
    border: "#BFDBFE",
  },
  agent: {
    label: "Agent",
    color: "#2563EB",
    bg: "#EFF6FF",
    border: "#BFDBFE",
  },
  llm: {
    label: "LLM",
    color: "#6D28D9",
    bg: "#F5F3FF",
    border: "#DDD6FE",
  },
  retrieval: {
    label: "Retrieval",
    color: "#0D9488",
    bg: "#F0FDFA",
    border: "#99F6E4",
  },
  tool: {
    label: "Tool",
    color: "#B45309",
    bg: "#FFFBEB",
    border: "#FDE68A",
  },
  default: {
    label: "Span",
    color: "#475467",
    bg: "#F8FAFC",
    border: "#E2E8F0",
  },
};

export function formatDuration(ms: number): string {
  if (!Number.isFinite(ms) || ms < 0) return "0ms";
  if (ms < 1000) return `${Math.round(ms)}ms`;
  return `${(ms / 1000).toFixed(2)}s`;
}

export function formatCost(usd: number): string {
  if (!Number.isFinite(usd) || usd <= 0) return "$0.00";
  if (usd < 0.01) return `$${usd.toFixed(4)}`;
  return `$${usd.toFixed(3)}`;
}

export function formatNumber(n: number): string {
  if (!Number.isFinite(n)) return "0";
  return new Intl.NumberFormat("en-US").format(Math.round(n));
}

export function formatPercent(rate: number): string {
  if (!Number.isFinite(rate)) return "0.0%";
  return `${(rate * 100).toFixed(1)}%`;
}

export function formatTimeShort(ms: number): string {
  const d = new Date(ms);
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(d);
}

export function formatDateLabel(isoDate: string): string {
  const parsed = new Date(`${isoDate}T00:00:00Z`);
  if (Number.isNaN(parsed.getTime())) return isoDate;
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  }).format(parsed);
}

export interface SpanTreeNode {
  span: SpanRecord;
  depth: number;
  hasChildren: boolean;
  durationMs: number;
  offsetPct: number;
  widthPct: number;
}

export function buildSpanTree(spans: SpanRecord[]): SpanTreeNode[] {
  if (!spans.length) return [];

  const traceStart = Math.min(...spans.map((s) => s.start_ms));
  const traceEnd = Math.max(...spans.map((s) => s.end_ms));
  const totalMs = Math.max(1, traceEnd - traceStart);

  const byId = new Map<string, SpanRecord>();
  const childrenMap = new Map<string | null, SpanRecord[]>();

  for (const sp of spans) {
    byId.set(sp.span_id, sp);
  }

  for (const sp of spans) {
    const parentKey = sp.parent_id && byId.has(sp.parent_id) ? sp.parent_id : null;
    const list = childrenMap.get(parentKey) ?? [];
    list.push(sp);
    childrenMap.set(parentKey, list);
  }

  for (const list of childrenMap.values()) {
    list.sort((a, b) => a.start_ms - b.start_ms);
  }

  const ordered: SpanTreeNode[] = [];
  const visited = new Set<string>();

  function walk(node: SpanRecord, depth: number) {
    if (visited.has(node.span_id)) return;
    visited.add(node.span_id);

    const children = childrenMap.get(node.span_id) ?? [];
    const durationMs = Math.max(0, node.end_ms - node.start_ms);
    const rawOffset = ((node.start_ms - traceStart) / totalMs) * 100;
    const offsetPct = Math.max(0, Math.min(99, rawOffset));
    const rawWidth = (durationMs / totalMs) * 100;
    const widthPct = Math.max(1.2, Math.min(100 - offsetPct, rawWidth));

    ordered.push({
      span: node,
      depth,
      hasChildren: children.length > 0,
      durationMs,
      offsetPct,
      widthPct,
    });

    for (const child of children) {
      walk(child, depth + 1);
    }
  }

  for (const root of childrenMap.get(null) ?? []) {
    walk(root, 0);
  }

  for (const sp of spans) {
    if (!visited.has(sp.span_id)) {
      walk(sp, 0);
    }
  }

  return ordered;
}
