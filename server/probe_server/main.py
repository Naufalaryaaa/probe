"""Probe ingest + query API."""

from __future__ import annotations

import math
import os
import time
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from probe_server.auth import API_KEY, _is_public_demo, require_key, require_read_key
from probe_server.db import SessionLocal, SpanRow, create_schema
from probe_server.evals_api import router as evals_router

DEFAULT_CORS = "http://localhost:3000,http://localhost:3001,http://127.0.0.1:3000,http://127.0.0.1:3001"
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("PROBE_CORS_ORIGINS", DEFAULT_CORS).split(",")
    if origin.strip()
]


class SpanIn(BaseModel):
    trace_id: str = Field(max_length=64)
    span_id: str = Field(max_length=32)
    parent_id: str | None = Field(default=None, max_length=32)
    project: str = Field(default="default", max_length=128)
    name: str = Field(max_length=512)
    kind: Literal["default", "chain", "llm", "retrieval", "tool", "agent"] = "default"
    status: Literal["ok", "error"] = "ok"
    error: str | None = None
    start_ms: int
    end_ms: int
    input: Any = None
    output: Any = None
    attributes: dict[str, Any] = Field(default_factory=dict)


class SpanBatch(BaseModel):
    spans: list[SpanIn] = Field(max_length=1000)


@asynccontextmanager
async def lifespan(_: FastAPI):
    create_schema()
    yield


app = FastAPI(title="Probe", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(evals_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/v1/config")
def get_config() -> dict[str, Any]:
    return {"public_demo": _is_public_demo(), "version": "0.1.0"}


@app.post("/v1/spans", status_code=202, dependencies=[Depends(require_key)])
def ingest(batch: SpanBatch) -> dict[str, int]:
    if not batch.spans:
        return {"accepted": 0}

    # Deduplicate by span_id (last write wins) before single-statement bulk upsert.
    deduped = {s.span_id: s.model_dump() for s in batch.spans}
    rows = list(deduped.values())

    with SessionLocal.begin() as db:
        dialect = db.get_bind().dialect.name
        insert_fn = (
            pg_insert
            if dialect == "postgresql"
            else sqlite_insert
            if dialect == "sqlite"
            else None
        )
        if insert_fn is not None:
            stmt = insert_fn(SpanRow).values(rows)
            update_cols = {
                col.name: getattr(stmt.excluded, col.name)
                for col in SpanRow.__table__.columns
                if not col.primary_key
            }
            db.execute(stmt.on_conflict_do_update(index_elements=["span_id"], set_=update_cols))
        else:
            for r in rows:
                db.merge(SpanRow(**r))
    return {"accepted": len(batch.spans)}


def _percentile(sorted_vals: list[int], pct: float) -> int:
    if not sorted_vals:
        return 0
    if len(sorted_vals) == 1:
        return int(sorted_vals[0])
    rank = (pct / 100.0) * (len(sorted_vals) - 1)
    lo = math.floor(rank)
    hi = math.ceil(rank)
    if lo == hi:
        return int(sorted_vals[lo])
    return int(round(sorted_vals[lo] + (rank - lo) * (sorted_vals[hi] - sorted_vals[lo])))


def _summarize(spans: list[SpanRow]) -> dict[str, Any]:
    ordered = sorted(spans, key=lambda s: s.start_ms)
    root = next((s for s in ordered if s.parent_id is None), ordered[0])
    attrs = [s.attributes or {} for s in ordered]
    model = next((a.get("llm.model") for a in attrs if a.get("llm.model")), None)
    route = next((a.get("route") for a in attrs if a.get("route")), None)
    error_message = next(
        (s.error for s in ordered if s.status == "error" and s.error),
        None,
    )
    return {
        "trace_id": root.trace_id,
        "project": root.project,
        "name": root.name,
        "start_ms": root.start_ms,
        "duration_ms": max(s.end_ms for s in ordered) - min(s.start_ms for s in ordered),
        "status": "error" if any(s.status == "error" for s in ordered) else "ok",
        "span_count": len(ordered),
        "llm_calls": sum(1 for s in ordered if s.kind == "llm"),
        "prompt_tokens": sum(int(a.get("llm.prompt_tokens", 0)) for a in attrs),
        "completion_tokens": sum(int(a.get("llm.completion_tokens", 0)) for a in attrs),
        "cost_usd": round(sum(float(a.get("llm.cost_usd", 0.0)) for a in attrs), 6),
        "model": model,
        "route": route,
        "error_message": error_message,
    }


@app.get("/v1/traces", dependencies=[Depends(require_read_key)])
def list_traces(
    project: str | None = None,
    status: Literal["ok", "error"] | None = None,
    q: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[dict[str, Any]]:
    with SessionLocal() as db:
        roots = select(SpanRow.trace_id).where(SpanRow.parent_id.is_(None))
        if project:
            roots = roots.where(SpanRow.project == project)
        if q and q.strip():
            pattern = f"%{q.strip()}%"
            matching_ids = (
                select(SpanRow.trace_id)
                .where(or_(SpanRow.name.ilike(pattern), SpanRow.trace_id.ilike(pattern)))
                .distinct()
            )
            roots = roots.where(SpanRow.trace_id.in_(matching_ids))
        if status in ("ok", "error"):
            error_ids = select(SpanRow.trace_id).where(SpanRow.status == "error").distinct()
            if status == "error":
                roots = roots.where(SpanRow.trace_id.in_(error_ids))
            else:
                roots = roots.where(SpanRow.trace_id.not_in(error_ids))

        trace_ids = db.scalars(roots.order_by(SpanRow.start_ms.desc()).limit(limit)).all()
        if not trace_ids:
            return []
        grouped: dict[str, list[SpanRow]] = defaultdict(list)
        for row in db.scalars(select(SpanRow).where(SpanRow.trace_id.in_(trace_ids))):
            grouped[row.trace_id].append(row)
    return [_summarize(grouped[t]) for t in trace_ids]


@app.get("/v1/traces/{trace_id}", dependencies=[Depends(require_read_key)])
def get_trace(trace_id: str) -> dict[str, Any]:
    with SessionLocal() as db:
        rows = db.scalars(
            select(SpanRow).where(SpanRow.trace_id == trace_id).order_by(SpanRow.start_ms)
        ).all()
    if not rows:
        raise HTTPException(status_code=404, detail="trace not found")
    spans = [SpanIn.model_validate(r, from_attributes=True).model_dump() for r in rows]
    return {"summary": _summarize(list(rows)), "spans": spans}


@app.get("/v1/overview", dependencies=[Depends(require_read_key)])
def get_overview(
    project: str | None = None,
    days: int = Query(default=14, ge=1, le=90),
) -> dict[str, Any]:
    cutoff_ms = int(time.time() * 1000) - days * 86_400_000
    with SessionLocal() as db:
        projects = sorted(db.scalars(select(SpanRow.project).distinct()).all())
        roots = select(SpanRow.trace_id).where(
            SpanRow.parent_id.is_(None),
            SpanRow.start_ms >= cutoff_ms,
        )
        if project:
            roots = roots.where(SpanRow.project == project)
        trace_ids = db.scalars(roots.order_by(SpanRow.start_ms.asc())).all()
        grouped: dict[str, list[SpanRow]] = defaultdict(list)
        if trace_ids:
            for row in db.scalars(select(SpanRow).where(SpanRow.trace_id.in_(trace_ids))):
                grouped[row.trace_id].append(row)

    summaries = [_summarize(grouped[t]) for t in trace_ids]
    latencies = sorted(s["duration_ms"] for s in summaries)
    trace_count = len(summaries)
    error_traces = sum(1 for s in summaries if s["status"] == "error")

    totals = {
        "traces": trace_count,
        "llm_calls": sum(s["llm_calls"] for s in summaries),
        "error_traces": error_traces,
        "error_rate": round(error_traces / trace_count, 4) if trace_count else 0.0,
        "p50_latency_ms": _percentile(latencies, 50),
        "p95_latency_ms": _percentile(latencies, 95),
        "avg_latency_ms": round(sum(latencies) / trace_count) if trace_count else 0,
        "total_prompt_tokens": sum(s["prompt_tokens"] for s in summaries),
        "total_completion_tokens": sum(s["completion_tokens"] for s in summaries),
        "total_cost_usd": round(sum(s["cost_usd"] for s in summaries), 6),
    }

    by_day: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for summary in summaries:
        day_str = datetime.fromtimestamp(
            summary["start_ms"] / 1000.0, tz=timezone.utc
        ).strftime("%Y-%m-%d")
        by_day[day_str].append(summary)

    timeseries: list[dict[str, Any]] = []
    for day_str in sorted(by_day.keys()):
        day_items = by_day[day_str]
        day_latencies = sorted(s["duration_ms"] for s in day_items)
        day_errors = sum(1 for s in day_items if s["status"] == "error")
        timeseries.append(
            {
                "date": day_str,
                "traces": len(day_items),
                "errors": day_errors,
                "error_rate": round(day_errors / len(day_items), 4),
                "p50_latency_ms": _percentile(day_latencies, 50),
                "p95_latency_ms": _percentile(day_latencies, 95),
                "cost_usd": round(sum(s["cost_usd"] for s in day_items), 6),
                "tokens": sum(s["prompt_tokens"] + s["completion_tokens"] for s in day_items),
            }
        )

    model_stats: dict[str, dict[str, Any]] = {}
    for spans in grouped.values():
        for row in spans:
            attrs = row.attributes or {}
            model_name = attrs.get("llm.model") or (attrs.get("model") if row.kind == "llm" else None)
            if not model_name:
                continue
            bucket = model_stats.setdefault(
                str(model_name),
                {"model": str(model_name), "calls": 0, "tokens": 0, "cost_usd": 0.0},
            )
            bucket["calls"] += 1
            bucket["tokens"] += int(attrs.get("llm.prompt_tokens", 0)) + int(
                attrs.get("llm.completion_tokens", 0)
            )
            bucket["cost_usd"] += float(attrs.get("llm.cost_usd", 0.0))

    models = sorted(
        (
            {
                **m,
                "cost_usd": round(m["cost_usd"], 6),
            }
            for m in model_stats.values()
        ),
        key=lambda m: (-m["calls"], m["model"]),
    )

    return {
        "projects": projects,
        "totals": totals,
        "timeseries": timeseries,
        "models": models,
    }
