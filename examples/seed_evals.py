"""Seed realistic evaluation datasets, baseline/improved experiments, and linked spans.

Idempotent: deterministic IDs allow safe re-runs without creating duplicates.

Usage:
    python examples/seed_evals.py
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


def _id(seed: str, length: int = 16) -> str:
    return hashlib.sha256(seed.encode()).hexdigest()[:length]


def _post(path: str, body: dict[str, Any]) -> Any:
    req = urllib.request.Request(
        f"{ENDPOINT}{path}",
        data=json.dumps(body).encode(),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {API_KEY}",
        },
    )
    with urllib.request.urlopen(req, timeout=15.0) as resp:
        raw = resp.read().decode()
        return json.loads(raw) if raw else {}


def _eval_spans(
    trace_key: str,
    project: str,
    experiment_name: str,
    external_id: str,
    question: str,
    answer: str,
    route: str,
    model: str,
    base_ms: int,
    duration_ms: int,
    p_tok: int,
    c_tok: int,
    cost_usd: float,
    passed: bool,
) -> tuple[str, list[dict[str, Any]]]:
    trace_id = _id(f"eval-trace:{trace_key}", 32)
    root_id = _id(f"eval-span:{trace_key}:root", 16)
    route_id = _id(f"eval-span:{trace_key}:route", 16)
    llm_id = _id(f"eval-span:{trace_key}:llm", 16)

    route_end = base_ms + min(180, duration_ms // 4)
    llm_start = route_end + 15
    llm_end = base_ms + duration_ms - 10

    spans = [
        {
            "trace_id": trace_id,
            "span_id": root_id,
            "parent_id": None,
            "project": project,
            "name": f"eval.{experiment_name}",
            "kind": "chain",
            "status": "ok",
            "error": None,
            "start_ms": base_ms,
            "end_ms": base_ms + duration_ms,
            "input": {"question": question},
            "output": {"route": route, "answer": answer},
            "attributes": {
                "eval_experiment": experiment_name,
                "eval_case": external_id,
                "eval_passed": passed,
                "route": route,
            },
        },
        {
            "trace_id": trace_id,
            "span_id": route_id,
            "parent_id": root_id,
            "project": project,
            "name": "router.decide_route",
            "kind": "agent",
            "status": "ok",
            "error": None,
            "start_ms": base_ms + 8,
            "end_ms": route_end,
            "input": {"question": question},
            "output": {"route": route},
            "attributes": {"route": route},
        },
        {
            "trace_id": trace_id,
            "span_id": llm_id,
            "parent_id": root_id,
            "project": project,
            "name": "gemini.stream_text",
            "kind": "llm",
            "status": "ok",
            "error": None,
            "start_ms": llm_start,
            "end_ms": max(llm_start + 50, llm_end),
            "input": {"prompt": question},
            "output": answer,
            "attributes": {
                "llm.model": model,
                "llm.prompt_tokens": p_tok,
                "llm.completion_tokens": c_tok,
                "llm.cost_usd": cost_usd,
            },
        },
    ]
    return trace_id, spans


def main() -> None:
    now = int(time.time() * 1000)
    hour = 3_600_000

    golden_items = [
        {
            "item_id": "item_id_sql_01",
            "external_id": "sql-01",
            "input": {"question": "What is the total revenue per category across Q4 2026?"},
            "expected": {"expected_route": "sql_only", "expected_keywords": ["Electronics", "Home Office"]},
        },
        {
            "item_id": "item_id_sql_02",
            "external_id": "sql-02",
            "input": {"question": "Show monthly Electronics revenue trend from September to December 2026."},
            "expected": {"expected_route": "sql_only", "expected_keywords": ["2026-11", "2026-12"]},
        },
        {
            "item_id": "item_id_rag_01",
            "external_id": "rag-01",
            "input": {"question": "What corrective actions were taken to prevent future chipset shortages?"},
            "expected": {"expected_route": "rag_only", "expected_keywords": ["Penang", "30 days"]},
        },
        {
            "item_id": "item_id_rag_02",
            "external_id": "rag-02",
            "input": {"question": "Which supplier caused the November customs clearance backlog?"},
            "expected": {"expected_route": "rag_only", "expected_keywords": ["Shenzhen", "November"]},
        },
        {
            "item_id": "item_id_hybrid_01",
            "external_id": "hybrid-01",
            "input": {"question": "Why did Electronics revenue drop in November 2026 and what was the exact revenue figure?"},
            "expected": {"expected_route": "hybrid", "expected_keywords": ["Shenzhen", "2725"]},
        },
        {
            "item_id": "item_id_rag_id_01",
            "external_id": "rag-id-01",
            "input": {"question": "Apa tindakan korektif pabrik Penang untuk mencegah kelangkaan chipset?"},
            "expected": {"expected_route": "rag_only", "expected_keywords": ["Penang", "30 hari"]},
        },
        {
            "item_id": "item_id_sql_id_01",
            "external_id": "sql-id-01",
            "input": {"question": "Berapa rata-rata nilai pesanan di Jakarta pada Q4 2026?"},
            "expected": {"expected_route": "sql_only", "expected_keywords": ["Jakarta", "1450000"]},
        },
    ]

    _post(
        "/v1/datasets",
        {
            "dataset_id": "ds_insightdock_golden",
            "name": "insightdock-golden",
            "project": "insightdock",
            "description": "Migrated golden cases from insightdock-ai plus Indonesian RAG & SQL evaluations.",
            "items": golden_items,
        },
    )

    _post(
        "/v1/experiments",
        {
            "experiment_id": "exp-insightdock-v1",
            "dataset_id": "ds_insightdock_golden",
            "project": "insightdock",
            "name": "prompt-v1-baseline",
            "description": "Initial single-pass router prompt before hybrid disambiguation and IDR numeric formatting.",
            "model": "gemini-3.5-flash-lite",
            "prompt_version": "v1.0",
        },
    )
    _post(
        "/v1/experiments",
        {
            "experiment_id": "exp-insightdock-v2",
            "dataset_id": "ds_insightdock_golden",
            "project": "insightdock",
            "name": "prompt-v2-grounded-router",
            "description": "Updated router instructions with explicit hybrid trigger + unformatted integer currency rule.",
            "model": "gemini-2.5-flash",
            "prompt_version": "v2.1",
        },
    )

    v1_cases = [
        ("item_id_sql_01", "sql-01", "sql_only", "Q4 2026 revenue: Electronics $482,900 and Home Office $291,400.", True, True, True, None, 620, 0.00009),
        ("item_id_sql_02", "sql-02", "sql_only", "Electronics trend: 2026-11 recorded $164,200 and 2026-12 reached $191,800.", True, True, True, None, 580, 0.00009),
        ("item_id_rag_01", "rag-01", "rag_only", "Penang plant established a 30 days buffer stock and dual-sourced chips.", True, True, True, None, 510, 0.00008),
        ("item_id_rag_02", "rag-02", "rag_only", "The November customs backlog was caused by a Shenzhen supplier.", True, True, True, None, 490, 0.00007),
        ("item_id_hybrid_01", "hybrid-01", "rag_only", "Electronics slowed in November due to Shenzhen customs clearance delays.", False, False, False, "misrouted to rag_only; missing keywords: 2725", 740, 0.00010),
        ("item_id_rag_id_01", "rag-id-01", "rag_only", "Pabrik Penang menambah stok penyangga 30 hari untuk mencegah kelangkaan.", True, True, True, None, 530, 0.00008),
        ("item_id_sql_id_01", "sql-id-01", "sql_only", "Rata-rata nilai pesanan di Jakarta pada Q4 adalah sekitar Rp1,45 juta.", True, False, True, "missing keywords: 1450000", 610, 0.00009),
    ]

    v2_cases = [
        ("item_id_sql_01", "sql-01", "sql_only", "Total Q4 2026 revenue by category: Electronics ($482,900) and Home Office ($291,400).", True, True, True, None, 540, 0.00018),
        ("item_id_sql_02", "sql-02", "sql_only", "Monthly Electronics revenue: 2026-11 ($164,200) grew to 2026-12 ($191,800).", True, True, True, None, 520, 0.00017),
        ("item_id_rag_01", "rag-01", "rag_only", "Penang implemented a 30 days safety buffer stock and qualified a second wafer supplier.", True, True, True, None, 460, 0.00015),
        ("item_id_rag_02", "rag-02", "rag_only", "The November customs backlog originated from incomplete filings by a Shenzhen supplier.", True, True, True, None, 440, 0.00014),
        ("item_id_hybrid_01", "hybrid-01", "hybrid", "November Electronics revenue dropped to $2725k following Shenzhen customs clearance delays.", True, True, True, None, 810, 0.00024),
        ("item_id_rag_id_01", "rag-id-01", "rag_only", "Pabrik Penang menambahkan stok penyangga 30 hari serta pemasok cadangan.", True, True, True, None, 480, 0.00015),
        ("item_id_sql_id_01", "sql-id-01", "sql_only", "Rata-rata nilai pesanan Jakarta di Q4 2026 sebesar Rp1450000 (Rp 1.450.000).", True, True, True, None, 550, 0.00018),
    ]

    all_spans: list[dict[str, Any]] = []
    questions = {it["item_id"]: it["input"]["question"] for it in golden_items}

    def build_results(cases, prefix: str, model: str, exp_name: str, offset_h: int):
        rows = []
        for idx, (item_id, ext_id, route, ans, r_ok, kw_ok, sql_ok, kw_reason, lat, cost) in enumerate(cases):
            passed = r_ok and kw_ok and sql_ok
            t_id, spans = _eval_spans(
                f"{prefix}:{ext_id}",
                "insightdock",
                exp_name,
                ext_id,
                questions[item_id],
                ans,
                route,
                model,
                now - offset_h * hour + idx * 12_000,
                lat,
                720,
                110,
                cost,
                passed,
            )
            all_spans.extend(spans)
            kw_val = 1.0 if kw_ok else 0.5
            rows.append(
                {
                    "result_id": f"res_{prefix}_{ext_id}",
                    "item_id": item_id,
                    "trace_id": t_id,
                    "output": {"route": route, "answer": ans, "sql_ok": sql_ok},
                    "scores": {
                        "route_match": {
                            "value": 1.0 if r_ok else 0.0,
                            "passed": r_ok,
                            "reason": None if r_ok else f"got {route}",
                        },
                        "contains_keywords": {
                            "value": kw_val,
                            "passed": kw_ok,
                            "reason": kw_reason,
                        },
                        "sql_exec_ok": {
                            "value": 1.0 if sql_ok else 0.0,
                            "passed": sql_ok,
                            "reason": None if sql_ok else "SQL path skipped due to misroute",
                        },
                    },
                    "latency_ms": lat,
                    "cost_usd": cost,
                    "status": "ok",
                }
            )
        return rows

    v1_rows = build_results(v1_cases, "v1", "gemini-3.5-flash-lite", "prompt-v1-baseline", 5)
    v2_rows = build_results(v2_cases, "v2", "gemini-2.5-flash", "prompt-v2-grounded-router", 1)

    # Dataset 2: Structured Indonesian QA formatting
    id_format_items = [
        {
            "item_id": "item_fmt_01",
            "external_id": "id-json-01",
            "input": {"question": "Kembalikan JSON ringkasan SLA Enterprise dengan field service dan minutes."},
            "expected": {
                "expected_schema": {"required": ["service", "minutes"], "properties": {"minutes": {"type": "integer"}}},
                "expected_regex": r"\b15\b",
                "expected_answer": "Layanan Enterprise memiliki SLA respon 15 menit.",
            },
        },
        {
            "item_id": "item_fmt_02",
            "external_id": "id-json-02",
            "input": {"question": "Kembalikan JSON status audit gudang Jakarta dengan field city dan status."},
            "expected": {
                "expected_schema": {"required": ["city", "status"], "properties": {"city": {"type": "string"}}},
                "expected_regex": r"Jakarta",
                "expected_answer": "Gudang Jakarta lulus audit ISO dengan catatan minor.",
            },
        },
        {
            "item_id": "item_fmt_03",
            "external_id": "id-json-03",
            "input": {"question": "Kembalikan JSON target kapasitas Batam dengan field city dan share_pct."},
            "expected": {
                "expected_schema": {"required": ["city", "share_pct"], "properties": {"share_pct": {"type": "integer"}}},
                "expected_regex": r"35",
                "expected_answer": "Batam menampung 35 persen volume konektor di Q1.",
            },
        },
    ]

    _post(
        "/v1/datasets",
        {
            "dataset_id": "ds_indonesian_qa_format",
            "name": "indonesian-qa-format",
            "project": "insightdock",
            "description": "Structured JSON schema, regex, and semantic similarity checks for Indonesian answers.",
            "items": id_format_items,
        },
    )
    _post(
        "/v1/experiments",
        {
            "experiment_id": "exp-json-v1",
            "dataset_id": "ds_indonesian_qa_format",
            "project": "insightdock",
            "name": "json-format-v1",
            "description": "Structured JSON response validation on Indonesian operational queries.",
            "model": "gemini-2.5-flash",
            "prompt_version": "v1.0",
        },
    )

    fmt_cases = [
        ("item_fmt_01", "id-json-01", '{"service": "Enterprise", "minutes": 15}', True, True, 0.89, None, 410, 0.00012),
        ("item_fmt_02", "id-json-02", '{"city": "Jakarta", "status": "passed"}', True, True, 0.84, None, 390, 0.00011),
        ("item_fmt_03", "id-json-03", '{"city": "Batam", "share_pct": "35%"}', False, True, 0.78, "type mismatch: share_pct (expected integer)", 430, 0.00012),
    ]
    fmt_questions = {it["item_id"]: it["input"]["question"] for it in id_format_items}
    fmt_rows = []
    for idx, (item_id, ext_id, ans, schema_ok, rx_ok, sim_val, schema_reason, lat, cost) in enumerate(fmt_cases):
        t_id, spans = _eval_spans(
            f"fmt:{ext_id}",
            "insightdock",
            "json-format-v1",
            ext_id,
            fmt_questions[item_id],
            ans,
            "rag_only",
            "gemini-2.5-flash",
            now - 2 * hour + idx * 10_000,
            lat,
            450,
            65,
            cost,
            schema_ok and rx_ok,
        )
        all_spans.extend(spans)
        fmt_rows.append(
            {
                "result_id": f"res_fmt_{ext_id}",
                "item_id": item_id,
                "trace_id": t_id,
                "output": ans,
                "scores": {
                    "json_schema_valid": {"value": 1.0 if schema_ok else 0.0, "passed": schema_ok, "reason": schema_reason},
                    "regex_match": {"value": 1.0 if rx_ok else 0.0, "passed": rx_ok, "reason": None},
                    "embedding_similarity": {"value": sim_val, "passed": sim_val >= 0.75, "reason": None},
                },
                "latency_ms": lat,
                "cost_usd": cost,
                "status": "ok",
            }
        )

    for i in range(0, len(all_spans), 40):
        _post("/v1/spans", {"spans": all_spans[i : i + 40]})

    _post("/v1/experiments/exp-insightdock-v1/results", {"results": v1_rows})
    _post("/v1/experiments/exp-insightdock-v2/results", {"results": v2_rows})
    _post("/v1/experiments/exp-json-v1/results", {"results": fmt_rows})

    # Dataset 3: Indonesian Quality & LLM-as-Judge benchmark
    id_quality_items = [
        {
            "item_id": "item_idq_01",
            "external_id": "id-qa-01",
            "input": {
                "question": "Apa mitigasi kelangkaan chipset di pabrik Penang?",
                "context": "Pabrik Penang menambah stok penyangga 30 hari serta pemasok kedua di Malaysia.",
            },
            "expected": {"expected_register": "formal"},
        },
        {
            "item_id": "item_idq_02",
            "external_id": "id-qa-02",
            "input": {
                "question": "Bagaimana status audit ISO gudang Jakarta?",
                "context": "Gudang Jakarta lulus audit ISO dengan satu catatan minor label cold-storage.",
            },
            "expected": {"expected_register": "formal"},
        },
        {
            "item_id": "item_idq_03",
            "external_id": "id-qa-03",
            "input": {
                "question": "Berapa target pengalihan volume konektor ke Batam di Q1?",
                "context": "Procurement menargetkan 35% volume konektor dialihkan ke Batam dan Penang sebelum Maret.",
            },
            "expected": {"expected_register": "formal"},
        },
        {
            "item_id": "item_idq_04",
            "external_id": "id-qa-04",
            "input": {
                "question": "Berapa lama retensi data transaksi pelanggan?",
                "context": "Data transaksi disimpan terenkripsi selama 5 tahun dan log sesi dihapus tiap 90 hari.",
            },
            "expected": {"expected_register": "formal"},
        },
    ]
    _post(
        "/v1/datasets",
        {
            "dataset_id": "ds_id_enterprise_qa",
            "name": "indonesian-enterprise-qa",
            "project": "insightdock",
            "description": "Indonesian groundedness, language consistency, code-mixing, and formal register evals.",
            "items": id_quality_items,
        },
    )
    _post(
        "/v1/experiments",
        {
            "experiment_id": "exp-id-quality-v1",
            "dataset_id": "ds_id_enterprise_qa",
            "project": "insightdock",
            "name": "id-quality-v1-baseline",
            "description": "Baseline before Indonesian register & language-lock system instruction.",
            "model": "gemini-3.5-flash-lite",
            "prompt_version": "v1.0",
        },
    )
    _post(
        "/v1/experiments",
        {
            "experiment_id": "exp-id-quality-v2",
            "dataset_id": "ds_id_enterprise_qa",
            "project": "insightdock",
            "name": "id-quality-v2-tuned",
            "description": "Tuned Indonesian formal register, strict context grounding, and acronym-only policy.",
            "model": "gemini-2.5-flash",
            "prompt_version": "v2.2",
        },
    )

    idq_v1_specs = [
        (
            "item_idq_01",
            "id-qa-01",
            "The Penang plant added a 30-day buffer stock and qualified a second supplier in Malaysia.",
            {"groundedness": (1.0, True, None), "id_language_match": (0.0, False, "expected id, detected en"), "id_code_mixing": (0.25, False, "code-mixing 75.0%"), "id_register": (1.0, True, None)},
            480,
            0.00009,
        ),
        (
            "item_idq_02",
            "id-qa-02",
            "Udah passed kok audit warehouse Jakarta, cuma ada minor issue yang udah beres sih.",
            {"groundedness": (0.75, True, None), "id_language_match": (1.0, True, None), "id_code_mixing": (0.67, False, "code-mixing 33.3% (passed, warehouse, issue)"), "id_register": (0.30, False, "informal markers in formal answer: udah, kok, sih")},
            440,
            0.00008,
        ),
        (
            "item_idq_03",
            "id-qa-03",
            "Sebanyak 80% kapasitas produksi dipindahkan ke Vietnam pada kuartal keempat.",
            {"groundedness": (0.25, False, "ungrounded figure 80% and location Vietnam"), "id_language_match": (1.0, True, None), "id_code_mixing": (1.0, True, None), "id_register": (1.0, True, None)},
            460,
            0.00008,
        ),
        (
            "item_idq_04",
            "id-qa-04",
            "Data transaksi disimpan terenkripsi selama 5 tahun dan log sesi dihapus tiap 90 hari.",
            {"groundedness": (1.0, True, None), "id_language_match": (1.0, True, None), "id_code_mixing": (1.0, True, None), "id_register": (1.0, True, None)},
            420,
            0.00008,
        ),
    ]
    idq_v2_specs = [
        (
            "item_idq_01",
            "id-qa-01",
            "Pabrik Penang menambah stok penyangga selama 30 hari serta bekerja sama dengan pemasok kedua di Malaysia.",
            {"groundedness": (1.0, True, None), "id_language_match": (1.0, True, None), "id_code_mixing": (1.0, True, None), "id_register": (1.0, True, None)},
            510,
            0.00016,
        ),
        (
            "item_idq_02",
            "id-qa-02",
            "Gudang Jakarta telah lulus audit ISO dengan satu catatan perbaikan minor pada label penyimpanan.",
            {"groundedness": (1.0, True, None), "id_language_match": (1.0, True, None), "id_code_mixing": (1.0, True, None), "id_register": (1.0, True, None)},
            470,
            0.00015,
        ),
        (
            "item_idq_03",
            "id-qa-03",
            "Tim pengadaan menargetkan 35% volume konektor dialihkan ke fasilitas Batam dan Penang sebelum Maret.",
            {"groundedness": (1.0, True, None), "id_language_match": (1.0, True, None), "id_code_mixing": (1.0, True, None), "id_register": (1.0, True, None)},
            490,
            0.00016,
        ),
        (
            "item_idq_04",
            "id-qa-04",
            "Data transaksi pelanggan disimpan terenkripsi selama 5 tahun dan log sesi dihapus setiap 90 hari.",
            {"groundedness": (1.0, True, None), "id_language_match": (1.0, True, None), "id_code_mixing": (1.0, True, None), "id_register": (1.0, True, None)},
            450,
            0.00014,
        ),
    ]

    idq_questions = {it["item_id"]: it["input"]["question"] for it in id_quality_items}
    idq_spans: list[dict[str, Any]] = []

    def build_idq_rows(specs, prefix: str, model: str, exp_name: str, offset_h: int):
        rows = []
        for idx, (item_id, ext_id, ans, scores_tuple, lat, cost) in enumerate(specs):
            passed = all(p for _, p, _ in scores_tuple.values())
            t_id, spans = _eval_spans(
                f"{prefix}:{ext_id}",
                "insightdock",
                exp_name,
                ext_id,
                idq_questions[item_id],
                ans,
                "rag_only",
                model,
                now - offset_h * hour + idx * 10_000,
                lat,
                610,
                85,
                cost,
                passed,
            )
            idq_spans.extend(spans)
            rows.append(
                {
                    "result_id": f"res_{prefix}_{ext_id}",
                    "item_id": item_id,
                    "trace_id": t_id,
                    "output": {"answer": ans},
                    "scores": {
                        k: {"value": v, "passed": p, "reason": r}
                        for k, (v, p, r) in scores_tuple.items()
                    },
                    "latency_ms": lat,
                    "cost_usd": cost,
                    "status": "ok",
                }
            )
        return rows

    idq_v1_rows = build_idq_rows(idq_v1_specs, "idq_v1", "gemini-3.5-flash-lite", "id-quality-v1-baseline", 3)
    idq_v2_rows = build_idq_rows(idq_v2_specs, "idq_v2", "gemini-2.5-flash", "id-quality-v2-tuned", 0)

    _post("/v1/spans", {"spans": idq_spans})
    _post("/v1/experiments/exp-id-quality-v1/results", {"results": idq_v1_rows})
    _post("/v1/experiments/exp-id-quality-v2/results", {"results": idq_v2_rows})

    print("Seeded 3 eval datasets, 5 experiments (25 evaluated results), and linked traces.")


if __name__ == "__main__":
    main()
