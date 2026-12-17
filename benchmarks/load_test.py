"""Concurrent HTTP ingest benchmark for Probe (`POST /v1/spans`).

Usage:
    python benchmarks/load_test.py --endpoint http://127.0.0.1:8199 --requests 200 --batch-size 25 --concurrency 16
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import secrets
import time
from pathlib import Path
from typing import Any

import httpx


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    rank = (pct / 100.0) * (len(sorted_vals) - 1)
    lo = math.floor(rank)
    hi = math.ceil(rank)
    if lo == hi:
        return float(sorted_vals[lo])
    return float(sorted_vals[lo] + (rank - lo) * (sorted_vals[hi] - sorted_vals[lo]))


def _make_batch(batch_size: int) -> dict[str, Any]:
    now = int(time.time() * 1000)
    trace_id = secrets.token_hex(16)
    root_id = secrets.token_hex(8)
    spans = [
        {
            "trace_id": trace_id,
            "span_id": root_id,
            "parent_id": None,
            "project": "load-test",
            "name": "insightdock.stream_answer",
            "kind": "chain",
            "status": "ok",
            "start_ms": now,
            "end_ms": now + 350,
            "attributes": {"route": "rag_only"},
        }
    ]
    for i in range(1, batch_size):
        spans.append(
            {
                "trace_id": trace_id,
                "span_id": secrets.token_hex(8),
                "parent_id": root_id,
                "project": "load-test",
                "name": "gemini.stream_text",
                "kind": "llm",
                "status": "ok",
                "start_ms": now + i * 5,
                "end_ms": now + i * 5 + 120,
                "attributes": {
                    "llm.model": "gemini-2.5-flash",
                    "llm.prompt_tokens": 350,
                    "llm.completion_tokens": 75,
                    "llm.cost_usd": 0.000098,
                },
            }
        )
    return {"spans": spans}


async def run_load_test(
    *,
    endpoint: str,
    api_key: str,
    requests: int,
    batch_size: int,
    concurrency: int,
) -> dict[str, Any]:
    url = f"{endpoint.rstrip('/')}/v1/spans"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    sem = asyncio.Semaphore(concurrency)
    latencies_ms: list[float] = []
    errors = 0
    accepted_spans = 0

    async with httpx.AsyncClient(timeout=30.0) as client:
        # Warm up connection & FastAPI lifespan
        await client.get(f"{endpoint.rstrip('/')}/health")

        async def one_request() -> None:
            nonlocal errors, accepted_spans
            payload = _make_batch(batch_size)
            async with sem:
                t0 = time.perf_counter()
                try:
                    resp = await client.post(url, json=payload, headers=headers)
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    if resp.status_code == 202:
                        latencies_ms.append(elapsed_ms)
                        accepted_spans += int(resp.json().get("accepted", batch_size))
                    else:
                        errors += 1
                except Exception:  # noqa: BLE001
                    errors += 1

        started = time.perf_counter()
        await asyncio.gather(*(one_request() for _ in range(requests)))
        total_s = max(0.001, time.perf_counter() - started)

    sorted_lat = sorted(latencies_ms)
    return {
        "endpoint": endpoint,
        "requests": requests,
        "batch_size": batch_size,
        "concurrency": concurrency,
        "total_spans": accepted_spans,
        "errors": errors,
        "elapsed_s": round(total_s, 3),
        "requests_per_sec": round(len(latencies_ms) / total_s, 1),
        "spans_per_sec": round(accepted_spans / total_s, 1),
        "p50_ms": round(_percentile(sorted_lat, 50), 2),
        "p95_ms": round(_percentile(sorted_lat, 95), 2),
        "p99_ms": round(_percentile(sorted_lat, 99), 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark Probe /v1/spans ingest throughput.")
    parser.add_argument("--endpoint", default=os.getenv("PROBE_ENDPOINT", "http://127.0.0.1:8100"))
    parser.add_argument("--api-key", default=os.getenv("PROBE_API_KEY", "dev-key"))
    parser.add_argument("--requests", type=int, default=200)
    parser.add_argument("--batch-size", type=int, default=25)
    parser.add_argument("--concurrency", type=int, default=16)
    parser.add_argument("--out", default=str(Path(__file__).parent / "load_test_report.json"))
    args = parser.parse_args()

    report = asyncio.run(
        run_load_test(
            endpoint=args.endpoint,
            api_key=args.api_key,
            requests=args.requests,
            batch_size=args.batch_size,
            concurrency=args.concurrency,
        )
    )

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("| Metric | Value |")
    print("|---|---|")
    print(f"| Total spans ingested | {report['total_spans']} ({report['requests']} batches x {report['batch_size']}) |")
    print(f"| Concurrency | {report['concurrency']} workers |")
    print(f"| Elapsed time | {report['elapsed_s']}s |")
    print(f"| Throughput | {report['spans_per_sec']} spans/s ({report['requests_per_sec']} req/s) |")
    print(f"| Latency p50 / p95 / p99 | {report['p50_ms']}ms / {report['p95_ms']}ms / {report['p99_ms']}ms |")
    print(f"| Errors | {report['errors']} |")
    print(f"\nWrote {out_path}")


if __name__ == "__main__":
    main()
