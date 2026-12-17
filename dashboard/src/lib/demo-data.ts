import { getDemoEvalTraceDetail } from "./demo-evals";
import type {
  ModelBreakdown,
  OverviewResponse,
  SpanKind,
  SpanRecord,
  SpanStatus,
  TimeseriesPoint,
  TraceDetail,
  TraceSummary,
} from "./types";

const DAY_MS = 86_400_000;
const HOUR_MS = 3_600_000;
const FLASH = "gemini-2.5-flash";
const LITE = "gemini-3.5-flash-lite";

function calcCost(p: number, c: number, model: string): number {
  const rateIn = model.includes("lite") ? 0.1e-6 : 0.15e-6;
  const rateOut = model.includes("lite") ? 0.4e-6 : 0.6e-6;
  return Number((p * rateIn + c * rateOut).toFixed(6));
}

function makeSpan(
  traceId: string,
  spanId: string,
  parentId: string | null,
  project: string,
  name: string,
  kind: SpanKind,
  startMs: number,
  endMs: number,
  opts: {
    status?: SpanStatus;
    error?: string | null;
    input?: unknown;
    output?: unknown;
    attributes?: Record<string, unknown>;
  } = {},
): SpanRecord {
  return {
    trace_id: traceId,
    span_id: spanId,
    parent_id: parentId,
    project,
    name,
    kind,
    status: opts.status ?? "ok",
    error: opts.error ?? null,
    start_ms: startMs,
    end_ms: endMs,
    input: opts.input ?? null,
    output: opts.output ?? null,
    attributes: opts.attributes ?? {},
  };
}

function buildRagTrace(
  idx: number,
  t: number,
  question: string,
  answer: string,
  filename: string,
  page: number,
  pTok: number,
  cTok: number,
  model: string,
): SpanRecord[] {
  const tid = `demo-rag-${String(idx).padStart(2, "0")}-a9c4e1`;
  const rEnd = t + 175;
  const retStart = rEnd + 8;
  const retEnd = retStart + 168;
  const llmStart = retEnd + 10;
  const llmEnd = llmStart + 620 + idx * 30;
  const fuStart = llmEnd + 12;
  const fuEnd = fuStart + 190;
  const end = fuEnd + 10;

  return [
    makeSpan(tid, `${tid}-0`, null, "insightdock", "insightdock.stream_answer", "chain", t, end, {
      input: { question, force_route: "auto" },
      output: { route: "rag_only", answer, citations_count: 1 },
      attributes: {
        workspace_id: "ws-ops-2026",
        route: "rag_only",
        citations_count: 1,
        latency_ms: end - t,
        total_tokens: pTok + cTok + 268,
      },
    }),
    makeSpan(tid, `${tid}-1`, `${tid}-0`, "insightdock", "router.decide_route", "agent", t + 6, rEnd, {
      output: { route: "rag_only", reason: "Question targets policy or incident PDF documents." },
      attributes: { question, doc_count: 4, dataset_count: 2 },
    }),
    makeSpan(
      tid,
      `${tid}-2`,
      `${tid}-1`,
      "insightdock",
      "gemini.generate_structured",
      "llm",
      t + 14,
      rEnd - 6,
      {
        input: { prompt: question },
        output: { route: "rag_only" },
        attributes: {
          "llm.model": LITE,
          "llm.prompt_tokens": 235,
          "llm.completion_tokens": 26,
          "llm.cost_usd": calcCost(235, 26, LITE),
          response_schema: "RouteDecision",
        },
      },
    ),
    makeSpan(
      tid,
      `${tid}-3`,
      `${tid}-0`,
      "insightdock",
      "rag.hybrid_retrieve",
      "retrieval",
      retStart,
      retEnd,
      {
        output: [{ filename, page, score: 0.0324 }],
        attributes: { query: question, top_k: 5, vector_hits: 7, fts_hits: 4, returned_hits: 1 },
      },
    ),
    makeSpan(
      tid,
      `${tid}-4`,
      `${tid}-3`,
      "insightdock",
      "gemini.embed_texts",
      "llm",
      retStart + 8,
      retStart + 92,
      {
        attributes: { model: "gemini-embedding-001", text_count: 1, dimension: 768 },
      },
    ),
    makeSpan(
      tid,
      `${tid}-5`,
      `${tid}-0`,
      "insightdock",
      "gemini.stream_text",
      "llm",
      llmStart,
      llmEnd,
      {
        input: { prompt: `User question: ${question}` },
        output: answer,
        attributes: {
          "llm.model": model,
          "llm.prompt_tokens": pTok,
          "llm.completion_tokens": cTok,
          "llm.cost_usd": calcCost(pTok, cTok, model),
          temperature: 0.2,
        },
      },
    ),
    makeSpan(
      tid,
      `${tid}-6`,
      `${tid}-0`,
      "insightdock",
      "router.generate_followups",
      "chain",
      fuStart,
      fuEnd,
      {
        output: ["Apa rencana mitigasi untuk kuartal berikutnya?", "Bagaimana dampaknya ke SLA?"],
        attributes: { question },
      },
    ),
  ];
}

function buildSqlTrace(
  idx: number,
  t: number,
  question: string,
  sql: string,
  answer: string,
  retries: number,
  route: "sql_only" | "hybrid",
): SpanRecord[] {
  const tid = `demo-sql-${String(idx).padStart(2, "0")}-f2b8d0`;
  const rEnd = t + 160;
  const sStart = rEnd + 10;
  const sEnd = sStart + (retries > 0 ? 520 : 285);
  const llmStart = sEnd + 10;
  const llmEnd = llmStart + 470;
  const end = llmEnd + 18;

  const spans: SpanRecord[] = [
    makeSpan(tid, `${tid}-0`, null, "insightdock", "insightdock.stream_answer", "chain", t, end, {
      input: { question, force_route: "auto" },
      output: { route, answer, citations_count: 0 },
      attributes: {
        workspace_id: "ws-sales-2026",
        route,
        sql_succeeded: true,
        latency_ms: end - t,
      },
    }),
    makeSpan(tid, `${tid}-1`, `${tid}-0`, "insightdock", "router.decide_route", "agent", t + 6, rEnd, {
      output: { route, reason: "Structured numeric aggregation on sales tables." },
      attributes: { question, doc_count: 2, dataset_count: 3 },
    }),
    makeSpan(
      tid,
      `${tid}-2`,
      `${tid}-0`,
      "insightdock",
      "sql_agent.run_text_to_sql",
      "tool",
      sStart,
      sEnd,
      {
        output: { sql, row_count: 4, columns: ["segment", "value"] },
        attributes: { question, retries, row_count: 4, chart_type: "bar" },
      },
    ),
    makeSpan(
      tid,
      `${tid}-3`,
      `${tid}-2`,
      "insightdock",
      "gemini.generate_structured",
      "llm",
      sStart + 10,
      sStart + 215,
      {
        input: { prompt: question },
        output: { sql, chart_type: "bar" },
        attributes: {
          "llm.model": FLASH,
          "llm.prompt_tokens": 580,
          "llm.completion_tokens": 90,
          "llm.cost_usd": calcCost(580, 90, FLASH),
          response_schema: "SqlGenerationOutput",
        },
      },
    ),
    makeSpan(
      tid,
      `${tid}-4`,
      `${tid}-0`,
      "insightdock",
      "gemini.stream_text",
      "llm",
      llmStart,
      llmEnd,
      {
        input: { prompt: `User question: ${question}` },
        output: answer,
        attributes: {
          "llm.model": FLASH,
          "llm.prompt_tokens": 1090,
          "llm.completion_tokens": 152,
          "llm.cost_usd": calcCost(1090, 152, FLASH),
        },
      },
    ),
  ];

  if (retries > 0) {
    spans.push(
      makeSpan(
        tid,
        `${tid}-5`,
        `${tid}-2`,
        "insightdock",
        "gemini.generate_structured",
        "llm",
        sStart + 230,
        sEnd - 30,
        {
          input: { prompt: `Fix SQL column alias error: ${question}` },
          output: { sql, chart_type: "bar" },
          attributes: {
            "llm.model": FLASH,
            "llm.prompt_tokens": 640,
            "llm.completion_tokens": 96,
            "llm.cost_usd": calcCost(640, 96, FLASH),
            response_schema: "SqlGenerationOutput",
            retry_attempt: 1,
          },
        },
      ),
    );
  }

  return spans;
}

function buildDemoSpans(anchorMs: number): SpanRecord[] {
  const spans: SpanRecord[] = [
    ...buildRagTrace(
      1,
      anchorMs - 6 * DAY_MS + 2 * HOUR_MS,
      "Apa tindakan korektif setelah kelangkaan chipset di pabrik Penang?",
      "Pabrik Penang menambahkan stok penyangga 30 hari dan menambah pemasok sekunder di Malaysia [1].",
      "q4_supply_postmortem.pdf",
      4,
      940,
      132,
      FLASH,
    ),
    ...buildRagTrace(
      2,
      anchorMs - 5 * DAY_MS + 4 * HOUR_MS,
      "Which supplier caused the November customs clearance backlog?",
      "The November customs clearance delay came from incomplete HS-code filings by a Shenzhen supplier [1].",
      "customs_audit_nov.pdf",
      2,
      860,
      110,
      FLASH,
    ),
    ...buildRagTrace(
      3,
      anchorMs - 4 * DAY_MS + 3 * HOUR_MS,
      "Ringkas kebijakan retensi data pelanggan di dokumen kepatuhan 2026.",
      "Data transaksi disimpan terenkripsi selama 5 tahun dan log sesi anonim dipangkas tiap 90 hari [1].",
      "compliance_policy_2026.pdf",
      7,
      1240,
      184,
      FLASH,
    ),
    ...buildRagTrace(
      4,
      anchorMs - 3 * DAY_MS + 6 * HOUR_MS,
      "What SLA applies to Enterprise analytics workspace downtime?",
      "Enterprise accounts include a 15-minute P1 response SLA and 99.9% monthly availability [1].",
      "enterprise_sla.pdf",
      3,
      790,
      96,
      LITE,
    ),
    ...buildRagTrace(
      5,
      anchorMs - 2 * DAY_MS + 5 * HOUR_MS,
      "Mengapa margin kotor kategori Home Office turun pada bulan Desember?",
      "Margin turun akibat diskon akhir tahun 12% serta kenaikan tarif pengapalan rute Surabaya [1].",
      "q4_board_memo.pdf",
      11,
      1080,
      148,
      FLASH,
    ),
    ...buildRagTrace(
      6,
      anchorMs - 1 * DAY_MS + 7 * HOUR_MS,
      "Apakah gudang Jakarta sudah memenuhi standar audit ISO bulan lalu?",
      "Gudang Jakarta lulus audit ISO dengan satu catatan minor terkait label cold-storage yang sudah dituntaskan [1].",
      "warehouse_iso_audit.pdf",
      5,
      910,
      121,
      LITE,
    ),
    ...buildRagTrace(
      7,
      anchorMs - 3 * HOUR_MS,
      "Summarize the Q1 vendor diversification plan across Southeast Asia.",
      "Procurement is shifting 35% of connector volume to Batam and Penang facilities by March [1].",
      "procurement_roadmap_2027.pdf",
      2,
      980,
      138,
      FLASH,
    ),
    ...buildSqlTrace(
      1,
      anchorMs - 6 * DAY_MS + 7 * HOUR_MS,
      "Total revenue per category across Q4 2026",
      "SELECT category, SUM(revenue_usd) AS total_revenue FROM analytics.ds_sales_q4 GROUP BY category ORDER BY total_revenue DESC LIMIT 200",
      "Electronics led Q4 2026 revenue at $482,900, followed by Home Office at $291,400.",
      0,
      "sql_only",
    ),
    ...buildSqlTrace(
      2,
      anchorMs - 5 * DAY_MS + 1 * HOUR_MS,
      "Bandingkan rata-rata nilai pesanan per kota di Indonesia selama Q4",
      "SELECT city, ROUND(AVG(order_total_idr)) AS avg_order_idr FROM analytics.ds_orders_id GROUP BY city ORDER BY avg_order_idr DESC LIMIT 200",
      "Jakarta mencatat rata-rata pesanan tertinggi (Rp1.450.000), diikuti Surabaya (Rp1.120.000).",
      1,
      "sql_only",
    ),
    ...buildSqlTrace(
      3,
      anchorMs - 3 * DAY_MS + 1 * HOUR_MS,
      "Show monthly Electronics revenue trend from September to December 2026",
      "SELECT month, SUM(revenue_usd) AS revenue FROM analytics.ds_sales_q4 WHERE category = 'Electronics' GROUP BY month ORDER BY month LIMIT 200",
      "Electronics revenue rose from $164,200 in November to $191,800 in December 2026.",
      0,
      "hybrid",
    ),
    ...buildSqlTrace(
      4,
      anchorMs - 1 * DAY_MS + 2 * HOUR_MS,
      "Top 5 produk dengan tingkat pengembalian tertinggi bulan ini",
      "SELECT product_name, return_rate_pct FROM analytics.ds_returns ORDER BY return_rate_pct DESC LIMIT 5",
      "Produk dengan tingkat retur tertinggi adalah USB-C Dock Pro sebesar 6.4%.",
      0,
      "sql_only",
    ),
  ];

  // Error trace 1: SQL guardrail
  const e1 = anchorMs - 4 * DAY_MS + 8 * HOUR_MS;
  spans.push(
    makeSpan("demo-err-01-guardrail", "err1-0", null, "insightdock", "insightdock.stream_answer", "chain", e1, e1 + 740, {
      status: "error",
      error: "SqlGuardrailError: Table 'public.users' is not in allowed analytics tables",
      input: { question: "Tampilkan semua email user dari tabel public.users" },
      attributes: { route: "sql_only", sql_succeeded: false },
    }),
    makeSpan("demo-err-01-guardrail", "err1-1", "err1-0", "insightdock", "sql_agent.run_text_to_sql", "tool", e1 + 130, e1 + 710, {
      status: "error",
      error: "SqlGuardrailError: Table 'public.users' is not in allowed analytics tables",
      input: { question: "Tampilkan semua email user dari tabel public.users" },
      output: { error: "Blocked by read-only AST guardrail" },
      attributes: { retries: 2 },
    }),
  );

  // Error trace 2: Rate limit
  const e2 = anchorMs - 90 * 60_000;
  spans.push(
    makeSpan("demo-err-02-ratelimit", "err2-0", null, "insightdock", "insightdock.stream_answer", "chain", e2, e2 + 1480, {
      status: "error",
      error: "ResourceExhausted: 429 Gemini quota exceeded for project",
      input: { question: "Buat ringkasan eksekutif seluruh laporan tahunan 2026" },
      attributes: { route: "rag_only" },
    }),
    makeSpan("demo-err-02-ratelimit", "err2-1", "err2-0", "insightdock", "rag.hybrid_retrieve", "retrieval", e2 + 140, e2 + 320, {
      attributes: { query: "ringkasan eksekutif", top_k: 5, returned_hits: 5 },
    }),
    makeSpan("demo-err-02-ratelimit", "err2-2", "err2-0", "insightdock", "gemini.stream_text", "llm", e2 + 335, e2 + 1470, {
      status: "error",
      error: "google.genai.errors.ClientError: 429 RESOURCE_EXHAUSTED",
      attributes: { "llm.model": FLASH, "llm.prompt_tokens": 2150, "llm.completion_tokens": 0, "llm.cost_usd": 0.000323 },
    }),
  );

  // Quickstart trace
  const qs = anchorMs - 12 * HOUR_MS;
  spans.push(
    makeSpan("demo-qs-01-chipset", "qs-0", null, "quickstart", "answer_question", "chain", qs, qs + 440, {
      input: { question: "What happened with the chipset shortage?" },
      output: "Based on the documents: Penang plant added a 30-day buffer stock.",
    }),
    makeSpan("demo-qs-01-chipset", "qs-1", "qs-0", "quickstart", "retrieve", "retrieval", qs + 12, qs + 68, {
      input: { question: "What happened with the chipset shortage?" },
      output: ["Penang plant added a 30-day buffer stock after the chipset shortage."],
      attributes: { top_k: 2, hits: 1 },
    }),
    makeSpan("demo-qs-01-chipset", "qs-2", "qs-0", "quickstart", "llm.generate", "llm", qs + 76, qs + 430, {
      input: { question: "What happened with the chipset shortage?" },
      output: "Based on the documents: Penang plant added a 30-day buffer stock.",
      attributes: {
        "llm.model": FLASH,
        "llm.prompt_tokens": 390,
        "llm.completion_tokens": 74,
        "llm.cost_usd": calcCost(390, 74, FLASH),
      },
    }),
  );

  return spans;
}

function summarize(spans: SpanRecord[]): TraceSummary {
  const ordered = [...spans].sort((a, b) => a.start_ms - b.start_ms);
  const root = ordered.find((s) => s.parent_id === null) ?? ordered[0];
  const minStart = Math.min(...ordered.map((s) => s.start_ms));
  const maxEnd = Math.max(...ordered.map((s) => s.end_ms));

  let model: string | null = null;
  let route: string | null = null;
  let errorMessage: string | null = null;
  let promptTokens = 0;
  let completionTokens = 0;
  let costUsd = 0;
  let llmCalls = 0;
  let hasError = false;

  for (const s of ordered) {
    if (s.kind === "llm") llmCalls += 1;
    if (s.status === "error") {
      hasError = true;
      if (!errorMessage && s.error) errorMessage = s.error;
    }
    const attrs = s.attributes || {};
    if (!model && typeof attrs["llm.model"] === "string") model = attrs["llm.model"];
    if (!route && typeof attrs.route === "string") route = attrs.route;
    promptTokens += Number(attrs["llm.prompt_tokens"] ?? 0);
    completionTokens += Number(attrs["llm.completion_tokens"] ?? 0);
    costUsd += Number(attrs["llm.cost_usd"] ?? 0);
  }

  return {
    trace_id: root.trace_id,
    project: root.project,
    name: root.name,
    start_ms: root.start_ms,
    duration_ms: Math.max(0, maxEnd - minStart),
    status: hasError ? "error" : "ok",
    span_count: ordered.length,
    llm_calls: llmCalls,
    prompt_tokens: promptTokens,
    completion_tokens: completionTokens,
    cost_usd: Number(costUsd.toFixed(6)),
    model,
    route,
    error_message: errorMessage,
  };
}

function percentile(sortedVals: number[], pct: number): number {
  if (!sortedVals.length) return 0;
  if (sortedVals.length === 1) return Math.round(sortedVals[0]);
  const rank = (pct / 100) * (sortedVals.length - 1);
  const lo = Math.floor(rank);
  const hi = Math.ceil(rank);
  if (lo === hi) return Math.round(sortedVals[lo]);
  return Math.round(sortedVals[lo] + (rank - lo) * (sortedVals[hi] - sortedVals[lo]));
}

function groupByTrace(spans: SpanRecord[]): Map<string, SpanRecord[]> {
  const map = new Map<string, SpanRecord[]>();
  for (const sp of spans) {
    const arr = map.get(sp.trace_id) ?? [];
    arr.push(sp);
    map.set(sp.trace_id, arr);
  }
  return map;
}

export function getDemoOverview(project?: string, days = 14): OverviewResponse {
  const now = Date.now();
  const cutoff = now - days * DAY_MS;
  const allSpans = buildDemoSpans(now);
  const projects = Array.from(new Set(allSpans.map((s) => s.project))).sort();
  const grouped = groupByTrace(allSpans);

  const includedGroups: SpanRecord[][] = [];
  const summaries: TraceSummary[] = [];

  for (const group of grouped.values()) {
    const sum = summarize(group);
    if (sum.start_ms < cutoff) continue;
    if (project && sum.project !== project) continue;
    includedGroups.push(group);
    summaries.push(sum);
  }

  summaries.sort((a, b) => a.start_ms - b.start_ms);
  const latencies = summaries.map((s) => s.duration_ms).sort((a, b) => a - b);
  const errorTraces = summaries.filter((s) => s.status === "error").length;
  const count = summaries.length;

  const byDay = new Map<string, TraceSummary[]>();
  for (const s of summaries) {
    const day = new Date(s.start_ms).toISOString().slice(0, 10);
    const list = byDay.get(day) ?? [];
    list.push(s);
    byDay.set(day, list);
  }

  const timeseries: TimeseriesPoint[] = Array.from(byDay.keys())
    .sort()
    .map((date) => {
      const items = byDay.get(date) ?? [];
      const dayLat = items.map((i) => i.duration_ms).sort((a, b) => a - b);
      const dayErr = items.filter((i) => i.status === "error").length;
      return {
        date,
        traces: items.length,
        errors: dayErr,
        error_rate: Number((dayErr / items.length).toFixed(4)),
        p50_latency_ms: percentile(dayLat, 50),
        p95_latency_ms: percentile(dayLat, 95),
        cost_usd: Number(items.reduce((acc, i) => acc + i.cost_usd, 0).toFixed(6)),
        tokens: items.reduce((acc, i) => acc + i.prompt_tokens + i.completion_tokens, 0),
      };
    });

  const modelMap = new Map<string, ModelBreakdown>();
  for (const group of includedGroups) {
    for (const sp of group) {
      const attrs = sp.attributes || {};
      const modelName =
        (attrs["llm.model"] as string | undefined) ??
        (sp.kind === "llm" ? (attrs.model as string | undefined) : undefined);
      if (!modelName) continue;
      const entry = modelMap.get(modelName) ?? { model: modelName, calls: 0, tokens: 0, cost_usd: 0 };
      entry.calls += 1;
      entry.tokens += Number(attrs["llm.prompt_tokens"] ?? 0) + Number(attrs["llm.completion_tokens"] ?? 0);
      entry.cost_usd += Number(attrs["llm.cost_usd"] ?? 0);
      modelMap.set(modelName, entry);
    }
  }

  const models = Array.from(modelMap.values())
    .map((m) => ({ ...m, cost_usd: Number(m.cost_usd.toFixed(6)) }))
    .sort((a, b) => b.calls - a.calls || a.model.localeCompare(b.model));

  return {
    projects,
    totals: {
      traces: count,
      llm_calls: summaries.reduce((acc, s) => acc + s.llm_calls, 0),
      error_traces: errorTraces,
      error_rate: count ? Number((errorTraces / count).toFixed(4)) : 0,
      p50_latency_ms: percentile(latencies, 50),
      p95_latency_ms: percentile(latencies, 95),
      avg_latency_ms: count ? Math.round(latencies.reduce((a, b) => a + b, 0) / count) : 0,
      total_prompt_tokens: summaries.reduce((acc, s) => acc + s.prompt_tokens, 0),
      total_completion_tokens: summaries.reduce((acc, s) => acc + s.completion_tokens, 0),
      total_cost_usd: Number(summaries.reduce((acc, s) => acc + s.cost_usd, 0).toFixed(6)),
    },
    timeseries,
    models,
  };
}

export function getDemoTraces(filters: {
  project?: string;
  status?: string;
  q?: string;
}): TraceSummary[] {
  const allSpans = buildDemoSpans(Date.now());
  const grouped = groupByTrace(allSpans);
  const query = filters.q?.trim().toLowerCase() ?? "";

  const out: TraceSummary[] = [];
  for (const spans of grouped.values()) {
    const sum = summarize(spans);
    if (filters.project && sum.project !== filters.project) continue;
    if (filters.status && filters.status !== "all" && sum.status !== filters.status) continue;
    if (query) {
      const hit = spans.some(
        (s) =>
          s.name.toLowerCase().includes(query) ||
          s.trace_id.toLowerCase().includes(query),
      );
      if (!hit) continue;
    }
    out.push(sum);
  }
  return out.sort((a, b) => b.start_ms - a.start_ms);
}

export function getDemoTraceDetail(traceId: string): TraceDetail | null {
  const allSpans = buildDemoSpans(Date.now());
  const matched = allSpans
    .filter((s) => s.trace_id === traceId)
    .sort((a, b) => a.start_ms - b.start_ms);
  if (!matched.length) return getDemoEvalTraceDetail(traceId);
  return {
    summary: summarize(matched),
    spans: matched,
  };
}
