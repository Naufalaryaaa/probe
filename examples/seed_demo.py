"""Seed realistic multi-day demo traces into a running Probe server.

Idempotent: deterministic span_ids mean running this script multiple times
updates existing demo traces without creating duplicates.

Usage:
    python examples/seed_demo.py
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.request
from typing import Any

ENDPOINT = os.getenv("PROBE_ENDPOINT", "http://localhost:8100").rstrip("/")
API_KEY = os.getenv("PROBE_API_KEY", "dev-key")

MODEL_FLASH = "gemini-2.5-flash"
MODEL_LITE = "gemini-3.5-flash-lite"


def _id(seed: str, length: int = 16) -> str:
    return hashlib.sha256(seed.encode()).hexdigest()[:length]


def _cost(prompt_tok: int, comp_tok: int, model: str = MODEL_FLASH) -> float:
    if "lite" in model:
        return round(prompt_tok * 0.10e-6 + comp_tok * 0.40e-6, 6)
    return round(prompt_tok * 0.15e-6 + comp_tok * 0.60e-6, 6)


def _span(
    trace_key: str,
    span_key: str,
    parent_key: str | None,
    project: str,
    name: str,
    kind: str,
    start_ms: int,
    end_ms: int,
    *,
    status: str = "ok",
    error: str | None = None,
    inp: Any = None,
    out: Any = None,
    attrs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "trace_id": _id(f"trace:{trace_key}", 32),
        "span_id": _id(f"span:{trace_key}:{span_key}", 16),
        "parent_id": _id(f"span:{trace_key}:{parent_key}", 16) if parent_key else None,
        "project": project,
        "name": name,
        "kind": kind,
        "status": status,
        "error": error,
        "start_ms": start_ms,
        "end_ms": end_ms,
        "input": inp,
        "output": out,
        "attributes": attrs or {},
    }


def _build_insightdock_rag(
    key: str,
    base_ms: int,
    question: str,
    answer: str,
    citations: list[dict[str, Any]],
    p_tok: int,
    c_tok: int,
    model: str = MODEL_FLASH,
) -> list[dict[str, Any]]:
    t = base_ms
    route_end = t + 185
    ret_start = route_end + 10
    emb_end = ret_start + 95
    ret_end = ret_start + 175
    llm_start = ret_end + 12
    llm_end = llm_start + 640
    fu_start = llm_end + 15
    fu_end = fu_start + 210
    total_end = fu_end + 12

    return [
        _span(
            key,
            "root",
            None,
            "insightdock",
            "insightdock.stream_answer",
            "chain",
            t,
            total_end,
            inp={"question": question, "force_route": "auto"},
            out={"route": "rag_only", "answer": answer, "citations_count": len(citations)},
            attrs={
                "workspace_id": "ws-ops-2026",
                "route": "rag_only",
                "citations_count": len(citations),
                "latency_ms": total_end - t,
                "total_tokens": p_tok + c_tok + 420,
            },
        ),
        _span(
            key,
            "route",
            "root",
            "insightdock",
            "router.decide_route",
            "agent",
            t + 8,
            route_end,
            out={"route": "rag_only", "reason": "Question targets supplier incident documents."},
            attrs={"question": question, "doc_count": 4, "dataset_count": 2},
        ),
        _span(
            key,
            "route_llm",
            "route",
            "insightdock",
            "gemini.generate_structured",
            "llm",
            t + 16,
            route_end - 6,
            inp={"prompt": question},
            out={"route": "rag_only"},
            attrs={
                "llm.model": MODEL_LITE,
                "llm.prompt_tokens": 240,
                "llm.completion_tokens": 28,
                "llm.cost_usd": _cost(240, 28, MODEL_LITE),
                "response_schema": "RouteDecision",
            },
        ),
        _span(
            key,
            "retrieve",
            "root",
            "insightdock",
            "rag.hybrid_retrieve",
            "retrieval",
            ret_start,
            ret_end,
            out=citations,
            attrs={"query": question, "top_k": 5, "vector_hits": 8, "fts_hits": 4, "returned_hits": len(citations)},
        ),
        _span(
            key,
            "embed",
            "retrieve",
            "insightdock",
            "gemini.embed_texts",
            "llm",
            ret_start + 8,
            emb_end,
            attrs={"model": "gemini-embedding-001", "text_count": 1, "dimension": 768},
        ),
        _span(
            key,
            "synth",
            "root",
            "insightdock",
            "gemini.stream_text",
            "llm",
            llm_start,
            llm_end,
            inp={"prompt": f"User question: {question}"},
            out=answer,
            attrs={
                "llm.model": model,
                "llm.prompt_tokens": p_tok,
                "llm.completion_tokens": c_tok,
                "llm.cost_usd": _cost(p_tok, c_tok, model),
                "temperature": 0.2,
            },
        ),
        _span(
            key,
            "followups",
            "root",
            "insightdock",
            "router.generate_followups",
            "chain",
            fu_start,
            fu_end,
            out=["Bandingkan dampak antar gudang di Q4", "Apa langkah mitigasi di Q1?"],
            attrs={"question": question},
        ),
    ]


def _build_insightdock_sql(
    key: str,
    base_ms: int,
    question: str,
    sql: str,
    rows: list[dict[str, Any]],
    answer: str,
    *,
    retries: int = 0,
    route: str = "sql_only",
    p_tok: int = 1120,
    c_tok: int = 165,
) -> list[dict[str, Any]]:
    t = base_ms
    route_end = t + 165
    sql_start = route_end + 12
    sql_gen_end = sql_start + (480 if retries else 255)
    sql_end = sql_gen_end + 55
    llm_start = sql_end + 10
    llm_end = llm_start + 490
    total_end = llm_end + 25

    spans = [
        _span(
            key,
            "root",
            None,
            "insightdock",
            "insightdock.stream_answer",
            "chain",
            t,
            total_end,
            inp={"question": question, "force_route": "auto"},
            out={"route": route, "answer": answer, "citations_count": 0},
            attrs={
                "workspace_id": "ws-sales-2026",
                "route": route,
                "sql_succeeded": True,
                "latency_ms": total_end - t,
                "total_tokens": p_tok + c_tok + 520,
            },
        ),
        _span(
            key,
            "route",
            "root",
            "insightdock",
            "router.decide_route",
            "agent",
            t + 6,
            route_end,
            out={"route": route, "reason": "Aggregating tabular dataset metrics."},
            attrs={"question": question, "doc_count": 2, "dataset_count": 3},
        ),
        _span(
            key,
            "sql_tool",
            "root",
            "insightdock",
            "sql_agent.run_text_to_sql",
            "tool",
            sql_start,
            sql_end,
            out={"sql": sql, "row_count": len(rows), "columns": list(rows[0].keys()) if rows else []},
            attrs={"question": question, "retries": retries, "row_count": len(rows), "chart_type": "bar"},
        ),
        _span(
            key,
            "sql_llm_1",
            "sql_tool",
            "insightdock",
            "gemini.generate_structured",
            "llm",
            sql_start + 10,
            sql_start + 230,
            inp={"prompt": f"User question: {question}"},
            out={"sql": sql, "chart_type": "bar"},
            attrs={
                "llm.model": MODEL_FLASH,
                "llm.prompt_tokens": 580,
                "llm.completion_tokens": 92,
                "llm.cost_usd": _cost(580, 92, MODEL_FLASH),
                "response_schema": "SqlGenerationOutput",
            },
        ),
        _span(
            key,
            "synth",
            "root",
            "insightdock",
            "gemini.stream_text",
            "llm",
            llm_start,
            llm_end,
            inp={"prompt": f"User question: {question}"},
            out=answer,
            attrs={
                "llm.model": MODEL_FLASH,
                "llm.prompt_tokens": p_tok,
                "llm.completion_tokens": c_tok,
                "llm.cost_usd": _cost(p_tok, c_tok, MODEL_FLASH),
            },
        ),
    ]
    if retries > 0:
        spans.append(
            _span(
                key,
                "sql_llm_retry",
                "sql_tool",
                "insightdock",
                "gemini.generate_structured",
                "llm",
                sql_start + 245,
                sql_gen_end,
                inp={"prompt": f"Fix SQL column alias error for: {question}"},
                out={"sql": sql, "chart_type": "bar"},
                attrs={
                    "llm.model": MODEL_FLASH,
                    "llm.prompt_tokens": 640,
                    "llm.completion_tokens": 98,
                    "llm.cost_usd": _cost(640, 98, MODEL_FLASH),
                    "response_schema": "SqlGenerationOutput",
                    "retry_attempt": 1,
                },
            )
        )
    return spans


def build_demo_spans() -> list[dict[str, Any]]:
    now = int(time.time() * 1000)
    day = 86_400_000
    hour = 3_600_000
    all_spans: list[dict[str, Any]] = []

    rag_specs = [
        (
            "rag-id-1",
            now - 6 * day + 2 * hour,
            "Apa tindakan korektif setelah kelangkaan chipset di pabrik Penang?",
            "Pabrik Penang menambahkan stok penyangga 30 hari serta menandatangani kontrak pasokan ganda dengan pemasok di Malaysia [1].",
            [{"filename": "q4_supply_postmortem.pdf", "page": 4, "score": 0.0324}],
            940,
            132,
            MODEL_FLASH,
        ),
        (
            "rag-en-1",
            now - 5 * day + 5 * hour,
            "Which supplier caused the November customs clearance backlog?",
            "The November customs clearance delay was traced to incomplete HS-code documentation from a Shenzhen component supplier [1].",
            [{"filename": "customs_audit_nov.pdf", "page": 2, "score": 0.0319}],
            860,
            110,
            MODEL_FLASH,
        ),
        (
            "rag-id-2",
            now - 4 * day + 3 * hour,
            "Ringkas kebijakan retensi data pelanggan di dokumen kepatuhan 2026.",
            "Data transaksi disimpan terenkripsi selama 5 tahun, sementara log sesi chat anonim dipangkas otomatis setiap 90 hari [1][2].",
            [
                {"filename": "compliance_policy_2026.pdf", "page": 7, "score": 0.0311},
                {"filename": "security_annex.md", "page": 1, "score": 0.0288},
            ],
            1240,
            184,
            MODEL_FLASH,
        ),
        (
            "rag-en-2",
            now - 3 * day + 7 * hour,
            "What SLA applies to Enterprise support tickets for analytics downtime?",
            "Enterprise workspaces carry a 15-minute P1 response SLA and 99.9% monthly uptime guarantee [1].",
            [{"filename": "enterprise_sla.pdf", "page": 3, "score": 0.0305}],
            790,
            96,
            MODEL_LITE,
        ),
        (
            "rag-id-3",
            now - 2 * day + 4 * hour,
            "Mengapa margin kotor kategori Home Office turun pada bulan Desember?",
            "Penurunan margin disebabkan oleh promosi akhir tahun sebesar 12% dan kenaikan tarif pengiriman laut rute Surabaya [1].",
            [{"filename": "q4_board_memo.pdf", "page": 11, "score": 0.0328}],
            1080,
            148,
            MODEL_FLASH,
        ),
        (
            "rag-id-4",
            now - 1 * day + 6 * hour,
            "Apakah gudang Jakarta sudah memenuhi standar audit ISO bulan lalu?",
            "Gudang Jakarta lulus audit dengan catatan minor terkait pelabelan rak cold-storage yang sudah diselesaikan 3 hari kemudian [1].",
            [{"filename": "warehouse_iso_audit.pdf", "page": 5, "score": 0.0317}],
            910,
            121,
            MODEL_LITE,
        ),
        (
            "rag-en-3",
            now - 4 * hour,
            "Summarize the Q1 vendor diversification plan across Southeast Asia.",
            "Procurement is shifting 35% of connector volume to Batam and Penang facilities by March to cut single-port dependency [1].",
            [{"filename": "procurement_roadmap_2027.pdf", "page": 2, "score": 0.0331}],
            980,
            138,
            MODEL_FLASH,
        ),
    ]
    for spec in rag_specs:
        all_spans.extend(_build_insightdock_rag(*spec))

    sql_specs = [
        (
            "sql-en-1",
            now - 6 * day + 6 * hour,
            "Total revenue per category across Q4 2026",
            "SELECT category, SUM(revenue_usd) AS total_revenue FROM analytics.ds_sales_q4 GROUP BY category ORDER BY total_revenue DESC LIMIT 200",
            [{"category": "Electronics", "total_revenue": 482900}, {"category": "Home Office", "total_revenue": 291400}],
            "Electronics led Q4 2026 revenue at $482,900, followed by Home Office at $291,400.",
            0,
            "sql_only",
        ),
        (
            "sql-id-1",
            now - 5 * day + 1 * hour,
            "Bandingkan rata-rata nilai pesanan per kota di Indonesia selama Q4",
            "SELECT city, ROUND(AVG(order_total_idr)) AS avg_order_idr FROM analytics.ds_orders_id GROUP BY city ORDER BY avg_order_idr DESC LIMIT 200",
            [{"city": "Jakarta", "avg_order_idr": 1450000}, {"city": "Surabaya", "avg_order_idr": 1120000}],
            "Rata-rata nilai pesanan tertinggi berasal dari Jakarta (Rp1.450.000), diikuti Surabaya (Rp1.120.000).",
            1,
            "sql_only",
        ),
        (
            "sql-en-2",
            now - 3 * day + 2 * hour,
            "Show monthly Electronics revenue trend from September to December 2026",
            "SELECT month, SUM(revenue_usd) AS revenue FROM analytics.ds_sales_q4 WHERE category = 'Electronics' GROUP BY month ORDER BY month LIMIT 200",
            [{"month": "2026-11", "revenue": 164200}, {"month": "2026-12", "revenue": 191800}],
            "Electronics revenue grew from $164,200 in November to $191,800 in December 2026.",
            0,
            "hybrid",
        ),
        (
            "sql-id-2",
            now - 1 * day + 2 * hour,
            "Top 5 produk dengan tingkat pengembalian tertinggi bulan ini",
            "SELECT product_name, return_rate_pct FROM analytics.ds_returns ORDER BY return_rate_pct DESC LIMIT 5",
            [{"product_name": "USB-C Dock Pro", "return_rate_pct": 6.4}],
            "Produk dengan tingkat retur tertinggi adalah USB-C Dock Pro sebesar 6.4%.",
            0,
            "sql_only",
        ),
    ]
    for key, ts, q, sql, rows, ans, retries, route in sql_specs:
        all_spans.extend(_build_insightdock_sql(key, ts, q, sql, rows, ans, retries=retries, route=route))

    # Two realistic error traces
    err1_start = now - 4 * day + 8 * hour
    all_spans.extend(
        [
            _span(
                "err-sql-1",
                "root",
                None,
                "insightdock",
                "insightdock.stream_answer",
                "chain",
                err1_start,
                err1_start + 740,
                status="error",
                error="SqlGuardrailError: Table 'public.users' is not in allowed analytics tables",
                inp={"question": "Tampilkan semua email user dari tabel public.users"},
                attrs={"route": "sql_only", "sql_succeeded": False},
            ),
            _span(
                "err-sql-1",
                "sql_guard",
                "root",
                "insightdock",
                "sql_agent.run_text_to_sql",
                "tool",
                err1_start + 130,
                err1_start + 710,
                status="error",
                error="SqlGuardrailError: Table 'public.users' is not in allowed analytics tables",
                inp={"question": "Tampilkan semua email user dari tabel public.users"},
                out={"error": "Blocked by read-only AST guardrail"},
                attrs={"retries": 2},
            ),
        ]
    )

    err2_start = now - 2 * hour
    all_spans.extend(
        [
            _span(
                "err-rate-1",
                "root",
                None,
                "insightdock",
                "insightdock.stream_answer",
                "chain",
                err2_start,
                err2_start + 1480,
                status="error",
                error="ResourceExhausted: 429 Gemini quota exceeded for project",
                inp={"question": "Buat ringkasan eksekutif seluruh laporan tahunan 2026"},
                attrs={"route": "rag_only"},
            ),
            _span(
                "err-rate-1",
                "ret",
                "root",
                "insightdock",
                "rag.hybrid_retrieve",
                "retrieval",
                err2_start + 140,
                err2_start + 320,
                attrs={"query": "ringkasan eksekutif", "top_k": 5, "returned_hits": 5},
            ),
            _span(
                "err-rate-1",
                "llm_fail",
                "root",
                "insightdock",
                "gemini.stream_text",
                "llm",
                err2_start + 335,
                err2_start + 1470,
                status="error",
                error="google.genai.errors.ClientError: 429 RESOURCE_EXHAUSTED",
                attrs={"llm.model": MODEL_FLASH, "llm.prompt_tokens": 2150, "llm.completion_tokens": 0, "llm.cost_usd": 0.000323},
            ),
        ]
    )

    # Three quickstart traces
    for idx, (q, delay_h) in enumerate(
        [
            ("What happened with the chipset shortage?", 30),
            ("Who caused the customs backlog?", 18),
            ("Apa penyebab keterlambatan pengiriman November?", 6),
        ],
        start=1,
    ):
        t0 = now - delay_h * hour
        key = f"qs-{idx}"
        all_spans.extend(
            [
                _span(
                    key,
                    "root",
                    None,
                    "quickstart",
                    "answer_question",
                    "chain",
                    t0,
                    t0 + 420 + idx * 35,
                    inp={"question": q},
                    out="Based on the documents: Penang plant added a 30-day buffer stock.",
                ),
                _span(
                    key,
                    "ret",
                    "root",
                    "quickstart",
                    "retrieve",
                    "retrieval",
                    t0 + 10,
                    t0 + 68,
                    inp={"question": q},
                    out=["Penang plant added a 30-day buffer stock after the chipset shortage."],
                    attrs={"top_k": 2, "hits": 1},
                ),
                _span(
                    key,
                    "gen",
                    "root",
                    "quickstart",
                    "llm.generate",
                    "llm",
                    t0 + 75,
                    t0 + 410 + idx * 35,
                    inp={"question": q},
                    out="Based on the documents: Penang plant added a 30-day buffer stock.",
                    attrs={
                        "llm.model": MODEL_FLASH,
                        "llm.prompt_tokens": 390,
                        "llm.completion_tokens": 52 + idx * 14,
                        "llm.cost_usd": _cost(390, 52 + idx * 14, MODEL_FLASH),
                    },
                ),
            ]
        )

    return all_spans


def main() -> None:
    spans = build_demo_spans()
    batch_size = 50
    total_accepted = 0
    for i in range(0, len(spans), batch_size):
        chunk = spans[i : i + batch_size]
        req = urllib.request.Request(
            f"{ENDPOINT}/v1/spans",
            data=json.dumps({"spans": chunk}).encode(),
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {API_KEY}",
            },
        )
        with urllib.request.urlopen(req, timeout=10.0) as resp:
            payload = json.loads(resp.read().decode())
            total_accepted += int(payload.get("accepted", 0))

    trace_count = len({s["trace_id"] for s in spans})
    print(f"Seeded {trace_count} traces ({total_accepted} spans) into {ENDPOINT}")


if __name__ == "__main__":
    main()
