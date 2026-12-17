import type {
  CompareItemRecord,
  DatasetDetail,
  DatasetItemRecord,
  DatasetSummary,
  ExperimentCompareResponse,
  ExperimentDetail,
  ExperimentResultRecord,
  ExperimentSummary,
  ScoreEntry,
  SpanRecord,
  TraceDetail,
} from "./types";

const HOUR = 3_600_000;

function makeEvalSpans(
  traceId: string,
  experimentName: string,
  question: string,
  answer: string,
  route: string,
  model: string,
  startMs: number,
  durationMs: number,
  costUsd: number,
  passed: boolean,
): SpanRecord[] {
  const routeEnd = startMs + Math.min(180, Math.round(durationMs * 0.25));
  const llmStart = routeEnd + 14;
  return [
    {
      trace_id: traceId,
      span_id: `${traceId}-root`,
      parent_id: null,
      project: "insightdock",
      name: `eval.${experimentName}`,
      kind: "chain",
      status: "ok",
      error: null,
      start_ms: startMs,
      end_ms: startMs + durationMs,
      input: { question },
      output: { route, answer },
      attributes: {
        eval_experiment: experimentName,
        eval_passed: passed,
        route,
      },
    },
    {
      trace_id: traceId,
      span_id: `${traceId}-route`,
      parent_id: `${traceId}-root`,
      project: "insightdock",
      name: "router.decide_route",
      kind: "agent",
      status: "ok",
      error: null,
      start_ms: startMs + 8,
      end_ms: routeEnd,
      input: { question },
      output: { route },
      attributes: { route },
    },
    {
      trace_id: traceId,
      span_id: `${traceId}-llm`,
      parent_id: `${traceId}-root`,
      project: "insightdock",
      name: "gemini.stream_text",
      kind: "llm",
      status: "ok",
      error: null,
      start_ms: llmStart,
      end_ms: startMs + durationMs - 8,
      input: { prompt: question },
      output: answer,
      attributes: {
        "llm.model": model,
        "llm.prompt_tokens": 720,
        "llm.completion_tokens": 110,
        "llm.cost_usd": costUsd,
      },
    },
  ];
}

function buildState(now: number) {
  const goldenItems: DatasetItemRecord[] = [
    {
      item_id: "item_id_sql_01",
      dataset_id: "ds_insightdock_golden",
      external_id: "sql-01",
      input: { question: "What is the total revenue per category across Q4 2026?" },
      expected: { expected_route: "sql_only", expected_keywords: ["Electronics", "Home Office"] },
      metadata: {},
      created_ms: now - 48 * HOUR,
    },
    {
      item_id: "item_id_sql_02",
      dataset_id: "ds_insightdock_golden",
      external_id: "sql-02",
      input: { question: "Show monthly Electronics revenue trend from September to December 2026." },
      expected: { expected_route: "sql_only", expected_keywords: ["2026-11", "2026-12"] },
      metadata: {},
      created_ms: now - 48 * HOUR + 1,
    },
    {
      item_id: "item_id_rag_01",
      dataset_id: "ds_insightdock_golden",
      external_id: "rag-01",
      input: { question: "What corrective actions were taken to prevent future chipset shortages?" },
      expected: { expected_route: "rag_only", expected_keywords: ["Penang", "30 days"] },
      metadata: {},
      created_ms: now - 48 * HOUR + 2,
    },
    {
      item_id: "item_id_rag_02",
      dataset_id: "ds_insightdock_golden",
      external_id: "rag-02",
      input: { question: "Which supplier caused the November customs clearance backlog?" },
      expected: { expected_route: "rag_only", expected_keywords: ["Shenzhen", "November"] },
      metadata: {},
      created_ms: now - 48 * HOUR + 3,
    },
    {
      item_id: "item_id_hybrid_01",
      dataset_id: "ds_insightdock_golden",
      external_id: "hybrid-01",
      input: {
        question: "Why did Electronics revenue drop in November 2026 and what was the exact revenue figure?",
      },
      expected: { expected_route: "hybrid", expected_keywords: ["Shenzhen", "2725"] },
      metadata: {},
      created_ms: now - 48 * HOUR + 4,
    },
    {
      item_id: "item_id_rag_id_01",
      dataset_id: "ds_insightdock_golden",
      external_id: "rag-id-01",
      input: { question: "Apa tindakan korektif pabrik Penang untuk mencegah kelangkaan chipset?" },
      expected: { expected_route: "rag_only", expected_keywords: ["Penang", "30 hari"] },
      metadata: {},
      created_ms: now - 48 * HOUR + 5,
    },
    {
      item_id: "item_id_sql_id_01",
      dataset_id: "ds_insightdock_golden",
      external_id: "sql-id-01",
      input: { question: "Berapa rata-rata nilai pesanan di Jakarta pada Q4 2026?" },
      expected: { expected_route: "sql_only", expected_keywords: ["Jakarta", "1450000"] },
      metadata: {},
      created_ms: now - 48 * HOUR + 6,
    },
  ];

  const formatItems: DatasetItemRecord[] = [
    {
      item_id: "item_fmt_01",
      dataset_id: "ds_indonesian_qa_format",
      external_id: "id-json-01",
      input: { question: "Kembalikan JSON ringkasan SLA Enterprise dengan field service dan minutes." },
      expected: {
        expected_schema: { required: ["service", "minutes"], properties: { minutes: { type: "integer" } } },
        expected_regex: "\\b15\\b",
      },
      metadata: {},
      created_ms: now - 24 * HOUR,
    },
    {
      item_id: "item_fmt_02",
      dataset_id: "ds_indonesian_qa_format",
      external_id: "id-json-02",
      input: { question: "Kembalikan JSON status audit gudang Jakarta dengan field city dan status." },
      expected: {
        expected_schema: { required: ["city", "status"], properties: { city: { type: "string" } } },
        expected_regex: "Jakarta",
      },
      metadata: {},
      created_ms: now - 24 * HOUR + 1,
    },
    {
      item_id: "item_fmt_03",
      dataset_id: "ds_indonesian_qa_format",
      external_id: "id-json-03",
      input: { question: "Kembalikan JSON target kapasitas Batam dengan field city dan share_pct." },
      expected: {
        expected_schema: { required: ["city", "share_pct"], properties: { share_pct: { type: "integer" } } },
        expected_regex: "35",
      },
      metadata: {},
      created_ms: now - 24 * HOUR + 2,
    },
  ];

  const idQualityItems: DatasetItemRecord[] = [
    {
      item_id: "item_idq_01",
      dataset_id: "ds_id_enterprise_qa",
      external_id: "id-qa-01",
      input: {
        question: "Apa mitigasi kelangkaan chipset di pabrik Penang?",
        context: "Pabrik Penang menambah stok penyangga 30 hari serta pemasok kedua di Malaysia.",
      },
      expected: { expected_register: "formal" },
      metadata: {},
      created_ms: now - 12 * HOUR,
    },
    {
      item_id: "item_idq_02",
      dataset_id: "ds_id_enterprise_qa",
      external_id: "id-qa-02",
      input: {
        question: "Bagaimana status audit ISO gudang Jakarta?",
        context: "Gudang Jakarta lulus audit ISO dengan satu catatan minor label cold-storage.",
      },
      expected: { expected_register: "formal" },
      metadata: {},
      created_ms: now - 12 * HOUR + 1,
    },
    {
      item_id: "item_idq_03",
      dataset_id: "ds_id_enterprise_qa",
      external_id: "id-qa-03",
      input: {
        question: "Berapa target pengalihan volume konektor ke Batam di Q1?",
        context: "Procurement menargetkan 35% volume konektor dialihkan ke Batam dan Penang sebelum Maret.",
      },
      expected: { expected_register: "formal" },
      metadata: {},
      created_ms: now - 12 * HOUR + 2,
    },
    {
      item_id: "item_idq_04",
      dataset_id: "ds_id_enterprise_qa",
      external_id: "id-qa-04",
      input: {
        question: "Berapa lama retensi data transaksi pelanggan?",
        context: "Data transaksi disimpan terenkripsi selama 5 tahun dan log sesi dihapus tiap 90 hari.",
      },
      expected: { expected_register: "formal" },
      metadata: {},
      created_ms: now - 12 * HOUR + 3,
    },
  ];

  const datasets: DatasetSummary[] = [
    {
      dataset_id: "ds_insightdock_golden",
      name: "insightdock-golden",
      project: "insightdock",
      description: "Migrated golden cases from insightdock-ai plus Indonesian RAG & SQL evaluations.",
      item_count: goldenItems.length,
      experiment_count: 2,
      created_ms: now - 48 * HOUR,
    },
    {
      dataset_id: "ds_id_enterprise_qa",
      name: "indonesian-enterprise-qa",
      project: "insightdock",
      description: "Indonesian groundedness, language consistency, code-mixing, and formal register evals.",
      item_count: idQualityItems.length,
      experiment_count: 2,
      created_ms: now - 12 * HOUR,
    },
    {
      dataset_id: "ds_indonesian_qa_format",
      name: "indonesian-qa-format",
      project: "insightdock",
      description: "Structured JSON schema, regex, and semantic similarity checks for Indonesian answers.",
      item_count: formatItems.length,
      experiment_count: 1,
      created_ms: now - 24 * HOUR,
    },
  ];

  const itemLookup = new Map<string, DatasetItemRecord>();
  for (const it of [...goldenItems, ...formatItems, ...idQualityItems]) {
    itemLookup.set(it.item_id, it);
  }

  const spansByTrace = new Map<string, SpanRecord[]>();

  function buildResult(
    expId: string,
    expName: string,
    model: string,
    itemId: string,
    traceId: string,
    output: unknown,
    scores: Record<string, ScoreEntry>,
    latencyMs: number,
    costUsd: number,
    ts: number,
  ): ExperimentResultRecord {
    const dsItem = itemLookup.get(itemId)!;
    const passed = Object.values(scores).every((s) => s.passed);
    const overall =
      Object.values(scores).reduce((acc, s) => acc + s.value, 0) /
      Math.max(1, Object.values(scores).length);

    const q = (dsItem.input as { question?: string })?.question ?? "";
    const ans =
      typeof output === "string"
        ? output
        : String((output as { answer?: string })?.answer ?? JSON.stringify(output));
    const route =
      typeof output === "object" && output && "route" in output
        ? String((output as { route?: string }).route)
        : "rag_only";

    spansByTrace.set(
      traceId,
      makeEvalSpans(traceId, expName, q, ans, route, model, ts, latencyMs, costUsd, passed),
    );

    return {
      result_id: `res_${expId}_${itemId}`,
      experiment_id: expId,
      item_id: itemId,
      external_id: dsItem.external_id,
      input: dsItem.input,
      expected: dsItem.expected,
      trace_id: traceId,
      output,
      scores,
      overall_score: Number(overall.toFixed(4)),
      passed,
      latency_ms: latencyMs,
      cost_usd: costUsd,
      status: "ok",
      error: null,
      created_ms: ts,
    };
  }

  const v1Results: ExperimentResultRecord[] = [
    buildResult(
      "exp-insightdock-v1",
      "prompt-v1-baseline",
      "gemini-3.5-flash-lite",
      "item_id_sql_01",
      "demo-eval-v1-sql01",
      { route: "sql_only", answer: "Q4 2026 revenue: Electronics $482,900 and Home Office $291,400.", sql_ok: true },
      {
        route_match: { value: 1, passed: true, reason: null },
        contains_keywords: { value: 1, passed: true, reason: null },
        sql_exec_ok: { value: 1, passed: true, reason: null },
      },
      620,
      0.00009,
      now - 5 * HOUR,
    ),
    buildResult(
      "exp-insightdock-v1",
      "prompt-v1-baseline",
      "gemini-3.5-flash-lite",
      "item_id_sql_02",
      "demo-eval-v1-sql02",
      { route: "sql_only", answer: "Electronics trend: 2026-11 recorded $164,200 and 2026-12 reached $191,800.", sql_ok: true },
      {
        route_match: { value: 1, passed: true, reason: null },
        contains_keywords: { value: 1, passed: true, reason: null },
        sql_exec_ok: { value: 1, passed: true, reason: null },
      },
      580,
      0.00009,
      now - 5 * HOUR + 10_000,
    ),
    buildResult(
      "exp-insightdock-v1",
      "prompt-v1-baseline",
      "gemini-3.5-flash-lite",
      "item_id_rag_01",
      "demo-eval-v1-rag01",
      { route: "rag_only", answer: "Penang plant established a 30 days buffer stock and dual-sourced chips.", sql_ok: true },
      {
        route_match: { value: 1, passed: true, reason: null },
        contains_keywords: { value: 1, passed: true, reason: null },
        sql_exec_ok: { value: 1, passed: true, reason: null },
      },
      510,
      0.00008,
      now - 5 * HOUR + 20_000,
    ),
    buildResult(
      "exp-insightdock-v1",
      "prompt-v1-baseline",
      "gemini-3.5-flash-lite",
      "item_id_rag_02",
      "demo-eval-v1-rag02",
      { route: "rag_only", answer: "The November customs backlog was caused by a Shenzhen supplier.", sql_ok: true },
      {
        route_match: { value: 1, passed: true, reason: null },
        contains_keywords: { value: 1, passed: true, reason: null },
        sql_exec_ok: { value: 1, passed: true, reason: null },
      },
      490,
      0.00007,
      now - 5 * HOUR + 30_000,
    ),
    buildResult(
      "exp-insightdock-v1",
      "prompt-v1-baseline",
      "gemini-3.5-flash-lite",
      "item_id_hybrid_01",
      "demo-eval-v1-hyb01",
      { route: "rag_only", answer: "Electronics slowed in November due to Shenzhen customs clearance delays.", sql_ok: false },
      {
        route_match: { value: 0, passed: false, reason: "got rag_only" },
        contains_keywords: { value: 0.5, passed: false, reason: "missing keywords: 2725" },
        sql_exec_ok: { value: 0, passed: false, reason: "SQL path skipped due to misroute" },
      },
      740,
      0.0001,
      now - 5 * HOUR + 40_000,
    ),
    buildResult(
      "exp-insightdock-v1",
      "prompt-v1-baseline",
      "gemini-3.5-flash-lite",
      "item_id_rag_id_01",
      "demo-eval-v1-ragid01",
      { route: "rag_only", answer: "Pabrik Penang menambah stok penyangga 30 hari untuk mencegah kelangkaan.", sql_ok: true },
      {
        route_match: { value: 1, passed: true, reason: null },
        contains_keywords: { value: 1, passed: true, reason: null },
        sql_exec_ok: { value: 1, passed: true, reason: null },
      },
      530,
      0.00008,
      now - 5 * HOUR + 50_000,
    ),
    buildResult(
      "exp-insightdock-v1",
      "prompt-v1-baseline",
      "gemini-3.5-flash-lite",
      "item_id_sql_id_01",
      "demo-eval-v1-sqlid01",
      { route: "sql_only", answer: "Rata-rata nilai pesanan di Jakarta pada Q4 adalah sekitar Rp1,45 juta.", sql_ok: true },
      {
        route_match: { value: 1, passed: true, reason: null },
        contains_keywords: { value: 0.5, passed: false, reason: "missing keywords: 1450000" },
        sql_exec_ok: { value: 1, passed: true, reason: null },
      },
      610,
      0.00009,
      now - 5 * HOUR + 60_000,
    ),
  ];

  const v2Results: ExperimentResultRecord[] = [
    buildResult(
      "exp-insightdock-v2",
      "prompt-v2-grounded-router",
      "gemini-2.5-flash",
      "item_id_sql_01",
      "demo-eval-v2-sql01",
      { route: "sql_only", answer: "Total Q4 2026 revenue by category: Electronics ($482,900) and Home Office ($291,400).", sql_ok: true },
      {
        route_match: { value: 1, passed: true, reason: null },
        contains_keywords: { value: 1, passed: true, reason: null },
        sql_exec_ok: { value: 1, passed: true, reason: null },
      },
      540,
      0.00018,
      now - HOUR,
    ),
    buildResult(
      "exp-insightdock-v2",
      "prompt-v2-grounded-router",
      "gemini-2.5-flash",
      "item_id_sql_02",
      "demo-eval-v2-sql02",
      { route: "sql_only", answer: "Monthly Electronics revenue: 2026-11 ($164,200) grew to 2026-12 ($191,800).", sql_ok: true },
      {
        route_match: { value: 1, passed: true, reason: null },
        contains_keywords: { value: 1, passed: true, reason: null },
        sql_exec_ok: { value: 1, passed: true, reason: null },
      },
      520,
      0.00017,
      now - HOUR + 10_000,
    ),
    buildResult(
      "exp-insightdock-v2",
      "prompt-v2-grounded-router",
      "gemini-2.5-flash",
      "item_id_rag_01",
      "demo-eval-v2-rag01",
      { route: "rag_only", answer: "Penang implemented a 30 days safety buffer stock and qualified a second wafer supplier.", sql_ok: true },
      {
        route_match: { value: 1, passed: true, reason: null },
        contains_keywords: { value: 1, passed: true, reason: null },
        sql_exec_ok: { value: 1, passed: true, reason: null },
      },
      460,
      0.00015,
      now - HOUR + 20_000,
    ),
    buildResult(
      "exp-insightdock-v2",
      "prompt-v2-grounded-router",
      "gemini-2.5-flash",
      "item_id_rag_02",
      "demo-eval-v2-rag02",
      { route: "rag_only", answer: "The November customs backlog originated from incomplete filings by a Shenzhen supplier.", sql_ok: true },
      {
        route_match: { value: 1, passed: true, reason: null },
        contains_keywords: { value: 1, passed: true, reason: null },
        sql_exec_ok: { value: 1, passed: true, reason: null },
      },
      440,
      0.00014,
      now - HOUR + 30_000,
    ),
    buildResult(
      "exp-insightdock-v2",
      "prompt-v2-grounded-router",
      "gemini-2.5-flash",
      "item_id_hybrid_01",
      "demo-eval-v2-hyb01",
      { route: "hybrid", answer: "November Electronics revenue dropped to $2725k following Shenzhen customs clearance delays.", sql_ok: true },
      {
        route_match: { value: 1, passed: true, reason: null },
        contains_keywords: { value: 1, passed: true, reason: null },
        sql_exec_ok: { value: 1, passed: true, reason: null },
      },
      810,
      0.00024,
      now - HOUR + 40_000,
    ),
    buildResult(
      "exp-insightdock-v2",
      "prompt-v2-grounded-router",
      "gemini-2.5-flash",
      "item_id_rag_id_01",
      "demo-eval-v2-ragid01",
      { route: "rag_only", answer: "Pabrik Penang menambahkan stok penyangga 30 hari serta pemasok cadangan.", sql_ok: true },
      {
        route_match: { value: 1, passed: true, reason: null },
        contains_keywords: { value: 1, passed: true, reason: null },
        sql_exec_ok: { value: 1, passed: true, reason: null },
      },
      480,
      0.00015,
      now - HOUR + 50_000,
    ),
    buildResult(
      "exp-insightdock-v2",
      "prompt-v2-grounded-router",
      "gemini-2.5-flash",
      "item_id_sql_id_01",
      "demo-eval-v2-sqlid01",
      { route: "sql_only", answer: "Rata-rata nilai pesanan Jakarta di Q4 2026 sebesar Rp1450000 (Rp 1.450.000).", sql_ok: true },
      {
        route_match: { value: 1, passed: true, reason: null },
        contains_keywords: { value: 1, passed: true, reason: null },
        sql_exec_ok: { value: 1, passed: true, reason: null },
      },
      550,
      0.00018,
      now - HOUR + 60_000,
    ),
  ];

  const fmtResults: ExperimentResultRecord[] = [
    buildResult(
      "exp-json-v1",
      "json-format-v1",
      "gemini-2.5-flash",
      "item_fmt_01",
      "demo-eval-fmt-01",
      '{"service": "Enterprise", "minutes": 15}',
      {
        json_schema_valid: { value: 1, passed: true, reason: null },
        regex_match: { value: 1, passed: true, reason: null },
        embedding_similarity: { value: 0.89, passed: true, reason: null },
      },
      410,
      0.00012,
      now - 2 * HOUR,
    ),
    buildResult(
      "exp-json-v1",
      "json-format-v1",
      "gemini-2.5-flash",
      "item_fmt_02",
      "demo-eval-fmt-02",
      '{"city": "Jakarta", "status": "passed"}',
      {
        json_schema_valid: { value: 1, passed: true, reason: null },
        regex_match: { value: 1, passed: true, reason: null },
        embedding_similarity: { value: 0.84, passed: true, reason: null },
      },
      390,
      0.00011,
      now - 2 * HOUR + 10_000,
    ),
    buildResult(
      "exp-json-v1",
      "json-format-v1",
      "gemini-2.5-flash",
      "item_fmt_03",
      "demo-eval-fmt-03",
      '{"city": "Batam", "share_pct": "35%"}',
      {
        json_schema_valid: { value: 0, passed: false, reason: "type mismatch: share_pct (expected integer)" },
        regex_match: { value: 1, passed: true, reason: null },
        embedding_similarity: { value: 0.78, passed: true, reason: null },
      },
      430,
      0.00012,
      now - 2 * HOUR + 20_000,
    ),
  ];

  const idqV1Results: ExperimentResultRecord[] = [
    buildResult(
      "exp-id-quality-v1",
      "id-quality-v1-baseline",
      "gemini-3.5-flash-lite",
      "item_idq_01",
      "demo-eval-idqv1-01",
      { answer: "The Penang plant added a 30-day buffer stock and qualified a second supplier in Malaysia." },
      {
        groundedness: { value: 1, passed: true, reason: null },
        id_language_match: { value: 0, passed: false, reason: "expected id, detected en" },
        id_code_mixing: { value: 0.25, passed: false, reason: "code-mixing 75.0%" },
        id_register: { value: 1, passed: true, reason: null },
      },
      480,
      0.00009,
      now - 3 * HOUR,
    ),
    buildResult(
      "exp-id-quality-v1",
      "id-quality-v1-baseline",
      "gemini-3.5-flash-lite",
      "item_idq_02",
      "demo-eval-idqv1-02",
      { answer: "Udah passed kok audit warehouse Jakarta, cuma ada minor issue yang udah beres sih." },
      {
        groundedness: { value: 0.75, passed: true, reason: null },
        id_language_match: { value: 1, passed: true, reason: null },
        id_code_mixing: { value: 0.67, passed: false, reason: "code-mixing 33.3% (passed, warehouse, issue)" },
        id_register: { value: 0.3, passed: false, reason: "informal markers in formal answer: udah, kok, sih" },
      },
      440,
      0.00008,
      now - 3 * HOUR + 10_000,
    ),
    buildResult(
      "exp-id-quality-v1",
      "id-quality-v1-baseline",
      "gemini-3.5-flash-lite",
      "item_idq_03",
      "demo-eval-idqv1-03",
      { answer: "Sebanyak 80% kapasitas produksi dipindahkan ke Vietnam pada kuartal keempat." },
      {
        groundedness: { value: 0.25, passed: false, reason: "ungrounded figure 80% and location Vietnam" },
        id_language_match: { value: 1, passed: true, reason: null },
        id_code_mixing: { value: 1, passed: true, reason: null },
        id_register: { value: 1, passed: true, reason: null },
      },
      460,
      0.00008,
      now - 3 * HOUR + 20_000,
    ),
    buildResult(
      "exp-id-quality-v1",
      "id-quality-v1-baseline",
      "gemini-3.5-flash-lite",
      "item_idq_04",
      "demo-eval-idqv1-04",
      { answer: "Data transaksi disimpan terenkripsi selama 5 tahun dan log sesi dihapus tiap 90 hari." },
      {
        groundedness: { value: 1, passed: true, reason: null },
        id_language_match: { value: 1, passed: true, reason: null },
        id_code_mixing: { value: 1, passed: true, reason: null },
        id_register: { value: 1, passed: true, reason: null },
      },
      420,
      0.00008,
      now - 3 * HOUR + 30_000,
    ),
  ];

  const idqV2Results: ExperimentResultRecord[] = [
    buildResult(
      "exp-id-quality-v2",
      "id-quality-v2-tuned",
      "gemini-2.5-flash",
      "item_idq_01",
      "demo-eval-idqv2-01",
      { answer: "Pabrik Penang menambah stok penyangga selama 30 hari serta bekerja sama dengan pemasok kedua di Malaysia." },
      {
        groundedness: { value: 1, passed: true, reason: null },
        id_language_match: { value: 1, passed: true, reason: null },
        id_code_mixing: { value: 1, passed: true, reason: null },
        id_register: { value: 1, passed: true, reason: null },
      },
      510,
      0.00016,
      now - 30 * 60_000,
    ),
    buildResult(
      "exp-id-quality-v2",
      "id-quality-v2-tuned",
      "gemini-2.5-flash",
      "item_idq_02",
      "demo-eval-idqv2-02",
      { answer: "Gudang Jakarta telah lulus audit ISO dengan satu catatan perbaikan minor pada label penyimpanan." },
      {
        groundedness: { value: 1, passed: true, reason: null },
        id_language_match: { value: 1, passed: true, reason: null },
        id_code_mixing: { value: 1, passed: true, reason: null },
        id_register: { value: 1, passed: true, reason: null },
      },
      470,
      0.00015,
      now - 30 * 60_000 + 10_000,
    ),
    buildResult(
      "exp-id-quality-v2",
      "id-quality-v2-tuned",
      "gemini-2.5-flash",
      "item_idq_03",
      "demo-eval-idqv2-03",
      { answer: "Tim pengadaan menargetkan 35% volume konektor dialihkan ke fasilitas Batam dan Penang sebelum Maret." },
      {
        groundedness: { value: 1, passed: true, reason: null },
        id_language_match: { value: 1, passed: true, reason: null },
        id_code_mixing: { value: 1, passed: true, reason: null },
        id_register: { value: 1, passed: true, reason: null },
      },
      490,
      0.00016,
      now - 30 * 60_000 + 20_000,
    ),
    buildResult(
      "exp-id-quality-v2",
      "id-quality-v2-tuned",
      "gemini-2.5-flash",
      "item_idq_04",
      "demo-eval-idqv2-04",
      { answer: "Data transaksi pelanggan disimpan terenkripsi selama 5 tahun dan log sesi dihapus setiap 90 hari." },
      {
        groundedness: { value: 1, passed: true, reason: null },
        id_language_match: { value: 1, passed: true, reason: null },
        id_code_mixing: { value: 1, passed: true, reason: null },
        id_register: { value: 1, passed: true, reason: null },
      },
      450,
      0.00014,
      now - 30 * 60_000 + 30_000,
    ),
  ];

  function summarizeExp(
    expId: string,
    dsId: string,
    dsName: string,
    name: string,
    desc: string,
    model: string,
    promptVer: string,
    createdMs: number,
    rows: ExperimentResultRecord[],
  ): ExperimentSummary {
    const count = rows.length;
    const passed = rows.filter((r) => r.passed).length;
    const buckets = new Map<string, number[]>();
    for (const r of rows) {
      for (const [k, v] of Object.entries(r.scores)) {
        const list = buckets.get(k) ?? [];
        list.push(v.value);
        buckets.set(k, list);
      }
    }
    const avgScores: Record<string, number> = {};
    for (const k of Array.from(buckets.keys()).sort()) {
      const vals = buckets.get(k)!;
      avgScores[k] = Number((vals.reduce((a, b) => a + b, 0) / vals.length).toFixed(4));
    }
    const overall =
      Object.values(avgScores).length > 0
        ? Number(
            (
              Object.values(avgScores).reduce((a, b) => a + b, 0) /
              Object.values(avgScores).length
            ).toFixed(4),
          )
        : 0;
    return {
      experiment_id: expId,
      dataset_id: dsId,
      dataset_name: dsName,
      project: "insightdock",
      name,
      description: desc,
      model,
      prompt_version: promptVer,
      metadata: {},
      created_ms: createdMs,
      item_count: count,
      passed_count: passed,
      error_count: 0,
      pass_rate: Number((passed / Math.max(1, count)).toFixed(4)),
      avg_scores: avgScores,
      overall_score: overall,
      avg_latency_ms: Math.round(rows.reduce((a, r) => a + r.latency_ms, 0) / Math.max(1, count)),
      total_cost_usd: Number(rows.reduce((a, r) => a + r.cost_usd, 0).toFixed(6)),
    };
  }

  const experiments: ExperimentSummary[] = [
    summarizeExp(
      "exp-id-quality-v2",
      "ds_id_enterprise_qa",
      "indonesian-enterprise-qa",
      "id-quality-v2-tuned",
      "Tuned Indonesian formal register, strict context grounding, and acronym-only policy.",
      "gemini-2.5-flash",
      "v2.2",
      now - 30 * 60_000,
      idqV2Results,
    ),
    summarizeExp(
      "exp-insightdock-v2",
      "ds_insightdock_golden",
      "insightdock-golden",
      "prompt-v2-grounded-router",
      "Updated router instructions with explicit hybrid trigger + unformatted integer currency rule.",
      "gemini-2.5-flash",
      "v2.1",
      now - HOUR,
      v2Results,
    ),
    summarizeExp(
      "exp-json-v1",
      "ds_indonesian_qa_format",
      "indonesian-qa-format",
      "json-format-v1",
      "Structured JSON response validation on Indonesian operational queries.",
      "gemini-2.5-flash",
      "v1.0",
      now - 2 * HOUR,
      fmtResults,
    ),
    summarizeExp(
      "exp-id-quality-v1",
      "ds_id_enterprise_qa",
      "indonesian-enterprise-qa",
      "id-quality-v1-baseline",
      "Baseline before Indonesian register & language-lock system instruction.",
      "gemini-3.5-flash-lite",
      "v1.0",
      now - 3 * HOUR,
      idqV1Results,
    ),
    summarizeExp(
      "exp-insightdock-v1",
      "ds_insightdock_golden",
      "insightdock-golden",
      "prompt-v1-baseline",
      "Initial single-pass router prompt before hybrid disambiguation and IDR numeric formatting.",
      "gemini-3.5-flash-lite",
      "v1.0",
      now - 5 * HOUR,
      v1Results,
    ),
  ];

  const resultsByExp = new Map<string, ExperimentResultRecord[]>([
    ["exp-insightdock-v1", v1Results],
    ["exp-insightdock-v2", v2Results],
    ["exp-json-v1", fmtResults],
    ["exp-id-quality-v1", idqV1Results],
    ["exp-id-quality-v2", idqV2Results],
  ]);

  const itemsByDataset = new Map<string, DatasetItemRecord[]>([
    ["ds_insightdock_golden", goldenItems],
    ["ds_indonesian_qa_format", formatItems],
    ["ds_id_enterprise_qa", idQualityItems],
  ]);

  return { datasets, experiments, resultsByExp, itemsByDataset, spansByTrace };
}

export function getDemoDatasets(): DatasetSummary[] {
  return buildState(Date.now()).datasets;
}

export function getDemoDatasetDetail(datasetRef: string): DatasetDetail | null {
  const { datasets, itemsByDataset } = buildState(Date.now());
  const ds = datasets.find((d) => d.dataset_id === datasetRef || d.name === datasetRef);
  if (!ds) return null;
  return { dataset: ds, items: itemsByDataset.get(ds.dataset_id) ?? [] };
}

export function getDemoExperiments(datasetId?: string): ExperimentSummary[] {
  const exps = buildState(Date.now()).experiments;
  return datasetId ? exps.filter((e) => e.dataset_id === datasetId) : exps;
}

export function getDemoExperimentDetail(experimentId: string): ExperimentDetail | null {
  const { datasets, experiments, resultsByExp } = buildState(Date.now());
  const exp = experiments.find((e) => e.experiment_id === experimentId);
  if (!exp) return null;
  const ds = datasets.find((d) => d.dataset_id === exp.dataset_id) ?? null;
  return { summary: exp, dataset: ds, results: resultsByExp.get(exp.experiment_id) ?? [] };
}

export function getDemoCompareExperiments(
  baseId: string,
  candidateId: string,
): ExperimentCompareResponse | null {
  const { experiments, resultsByExp } = buildState(Date.now());
  const base = experiments.find((e) => e.experiment_id === baseId);
  const candidate = experiments.find((e) => e.experiment_id === candidateId);
  if (!base || !candidate) return null;

  const baseRows = resultsByExp.get(base.experiment_id) ?? [];
  const candRows = resultsByExp.get(candidate.experiment_id) ?? [];
  const baseMap = new Map(baseRows.map((r) => [r.item_id, r]));
  const candMap = new Map(candRows.map((r) => [r.item_id, r]));

  const scorers = Array.from(
    new Set([...Object.keys(base.avg_scores), ...Object.keys(candidate.avg_scores)]),
  ).sort();
  const scoreDeltas: Record<string, number> = {};
  for (const s of scorers) {
    scoreDeltas[s] = Number(
      ((candidate.avg_scores[s] ?? 0) - (base.avg_scores[s] ?? 0)).toFixed(4),
    );
  }

  const orderedIds = Array.from(new Set([...baseRows.map((r) => r.item_id), ...candRows.map((r) => r.item_id)]));
  const counts = { improved: 0, regressed: 0, unchanged: 0 };

  const items: CompareItemRecord[] = orderedIds.map((itemId) => {
    const b = baseMap.get(itemId) ?? null;
    const c = candMap.get(itemId) ?? null;
    const delta = Number(((c?.overall_score ?? 0) - (b?.overall_score ?? 0)).toFixed(4));
    let status: "improved" | "regressed" | "unchanged" = "unchanged";
    if (b && c) {
      if (delta > 0.001 || (!b.passed && c.passed)) status = "improved";
      else if (delta < -0.001 || (b.passed && !c.passed)) status = "regressed";
    }
    counts[status] += 1;
    const ref = c ?? b;
    return {
      item_id: itemId,
      external_id: ref?.external_id ?? null,
      input: ref?.input ?? null,
      expected: ref?.expected ?? null,
      status,
      delta,
      base: b,
      candidate: c,
    };
  });

  return {
    base,
    candidate,
    score_deltas: scoreDeltas,
    overall_delta: Number((candidate.overall_score - base.overall_score).toFixed(4)),
    pass_rate_delta: Number((candidate.pass_rate - base.pass_rate).toFixed(4)),
    avg_latency_delta_ms: candidate.avg_latency_ms - base.avg_latency_ms,
    cost_delta_usd: Number((candidate.total_cost_usd - base.total_cost_usd).toFixed(6)),
    summary_counts: counts,
    items,
  };
}

export function getDemoEvalTraceDetail(traceId: string): TraceDetail | null {
  const { spansByTrace } = buildState(Date.now());
  const spans = spansByTrace.get(traceId);
  if (!spans || !spans.length) return null;

  const ordered = [...spans].sort((a, b) => a.start_ms - b.start_ms);
  const root = ordered.find((s) => s.parent_id === null) ?? ordered[0];
  let promptTokens = 0;
  let completionTokens = 0;
  let costUsd = 0;
  let model: string | null = null;
  let route: string | null = null;

  for (const s of ordered) {
    const attrs = s.attributes || {};
    if (!model && typeof attrs["llm.model"] === "string") model = attrs["llm.model"];
    if (!route && typeof attrs.route === "string") route = attrs.route;
    promptTokens += Number(attrs["llm.prompt_tokens"] ?? 0);
    completionTokens += Number(attrs["llm.completion_tokens"] ?? 0);
    costUsd += Number(attrs["llm.cost_usd"] ?? 0);
  }

  return {
    summary: {
      trace_id: root.trace_id,
      project: root.project,
      name: root.name,
      start_ms: root.start_ms,
      duration_ms: Math.max(...ordered.map((s) => s.end_ms)) - Math.min(...ordered.map((s) => s.start_ms)),
      status: "ok",
      span_count: ordered.length,
      llm_calls: ordered.filter((s) => s.kind === "llm").length,
      prompt_tokens: promptTokens,
      completion_tokens: completionTokens,
      cost_usd: Number(costUsd.toFixed(6)),
      model,
      route,
      error_message: null,
    },
    spans: ordered,
  };
}
