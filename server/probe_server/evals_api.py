"""Evaluation datasets, experiments, results, and side-by-side comparison endpoints."""

from __future__ import annotations

import secrets
import time
from collections import defaultdict
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from probe_server.auth import require_key, require_read_key
from probe_server.db import (
    DatasetItemRow,
    DatasetRow,
    ExperimentResultRow,
    ExperimentRow,
    SessionLocal,
)

router = APIRouter(tags=["evals"])


def _now_ms() -> int:
    return time.time_ns() // 1_000_000


class DatasetItemIn(BaseModel):
    item_id: str | None = Field(default=None, max_length=64)
    external_id: str | None = Field(default=None, max_length=128)
    input: Any
    expected: Any = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class DatasetCreateIn(BaseModel):
    dataset_id: str | None = Field(default=None, max_length=64)
    name: str = Field(max_length=128)
    project: str = Field(default="default", max_length=128)
    description: str | None = None
    items: list[DatasetItemIn] = Field(default_factory=list)


class DatasetItemsBatchIn(BaseModel):
    items: list[DatasetItemIn] = Field(max_length=1000)


class ExperimentCreateIn(BaseModel):
    experiment_id: str | None = Field(default=None, max_length=64)
    dataset_id: str | None = Field(default=None, max_length=64)
    dataset_name: str | None = Field(default=None, max_length=128)
    project: str | None = Field(default=None, max_length=128)
    name: str = Field(max_length=128)
    description: str | None = None
    model: str | None = Field(default=None, max_length=128)
    prompt_version: str | None = Field(default=None, max_length=64)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ExperimentResultIn(BaseModel):
    result_id: str | None = Field(default=None, max_length=64)
    item_id: str = Field(max_length=64)
    trace_id: str | None = Field(default=None, max_length=64)
    output: Any = None
    scores: dict[str, Any] = Field(default_factory=dict)
    latency_ms: int = 0
    cost_usd: float = 0.0
    status: Literal["ok", "error"] = "ok"
    error: str | None = None


class ExperimentResultsBatchIn(BaseModel):
    results: list[ExperimentResultIn] = Field(max_length=1000)


def _normalize_scores(raw: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    normalized: dict[str, dict[str, Any]] = {}
    for name, entry in (raw or {}).items():
        if isinstance(entry, dict):
            val = float(entry.get("value", 0.0))
            passed = bool(entry["passed"]) if "passed" in entry else val >= 0.5
            normalized[name] = {
                "value": round(val, 4),
                "passed": passed,
                "reason": entry.get("reason"),
            }
        elif isinstance(entry, bool):
            normalized[name] = {"value": 1.0 if entry else 0.0, "passed": entry, "reason": None}
        elif isinstance(entry, (int, float)):
            val = float(entry)
            normalized[name] = {"value": round(val, 4), "passed": val >= 0.5, "reason": None}
    return normalized


def _resolve_dataset(db: Session, ref: str) -> DatasetRow:
    row = db.scalar(
        select(DatasetRow).where(or_(DatasetRow.dataset_id == ref, DatasetRow.name == ref))
    )
    if not row:
        raise HTTPException(status_code=404, detail="dataset not found")
    return row


def _serialize_item(row: DatasetItemRow) -> dict[str, Any]:
    return {
        "item_id": row.item_id,
        "dataset_id": row.dataset_id,
        "external_id": row.external_id,
        "input": row.input,
        "expected": row.expected,
        "metadata": row.item_metadata or {},
        "created_ms": row.created_ms,
    }


def _upsert_items(
    db: Session, dataset_id: str, items: list[DatasetItemIn], now_ms: int
) -> list[DatasetItemRow]:
    existing_by_ext: dict[str, DatasetItemRow] = {}
    for existing in db.scalars(
        select(DatasetItemRow).where(
            DatasetItemRow.dataset_id == dataset_id,
            DatasetItemRow.external_id.is_not(None),
        )
    ):
        if existing.external_id:
            existing_by_ext[existing.external_id] = existing

    saved: list[DatasetItemRow] = []
    for idx, item in enumerate(items):
        row = None
        if item.item_id:
            row = db.get(DatasetItemRow, item.item_id)
        if row is None and item.external_id and item.external_id in existing_by_ext:
            row = existing_by_ext[item.external_id]

        if row is None:
            row = DatasetItemRow(
                item_id=item.item_id or f"item_{secrets.token_hex(8)}",
                dataset_id=dataset_id,
                external_id=item.external_id,
                input=item.input,
                expected=item.expected,
                item_metadata=item.metadata,
                created_ms=now_ms + idx,
            )
            db.add(row)
        else:
            row.dataset_id = dataset_id
            if item.external_id is not None:
                row.external_id = item.external_id
            row.input = item.input
            row.expected = item.expected
            row.item_metadata = item.metadata
        if row.external_id:
            existing_by_ext[row.external_id] = row
        saved.append(row)
    return saved


def _dataset_summary(db: Session, ds: DatasetRow) -> dict[str, Any]:
    item_count = db.scalar(
        select(func.count()).select_from(DatasetItemRow).where(DatasetItemRow.dataset_id == ds.dataset_id)
    ) or 0
    exp_count = db.scalar(
        select(func.count()).select_from(ExperimentRow).where(ExperimentRow.dataset_id == ds.dataset_id)
    ) or 0
    return {
        "dataset_id": ds.dataset_id,
        "name": ds.name,
        "project": ds.project,
        "description": ds.description,
        "item_count": int(item_count),
        "experiment_count": int(exp_count),
        "created_ms": ds.created_ms,
    }


def _result_passed(res: ExperimentResultRow) -> bool:
    if res.status == "error":
        return False
    scores = _normalize_scores(res.scores)
    if not scores:
        return True
    return all(bool(entry["passed"]) for entry in scores.values())


def _result_overall(res: ExperimentResultRow) -> float:
    if res.status == "error":
        return 0.0
    scores = _normalize_scores(res.scores)
    if not scores:
        return 1.0
    return round(sum(float(v["value"]) for v in scores.values()) / len(scores), 4)


def _summarize_experiment(
    exp: ExperimentRow,
    dataset_name: str,
    results: list[ExperimentResultRow],
) -> dict[str, Any]:
    item_count = len(results)
    error_count = sum(1 for r in results if r.status == "error")
    passed_count = sum(1 for r in results if _result_passed(r))

    scorer_buckets: dict[str, list[float]] = defaultdict(list)
    for r in results:
        for s_name, s_val in _normalize_scores(r.scores).items():
            scorer_buckets[s_name].append(float(s_val["value"]))

    avg_scores = {
        s_name: round(sum(vals) / len(vals), 4)
        for s_name, vals in sorted(scorer_buckets.items())
    }
    pass_rate = round(passed_count / item_count, 4) if item_count else 0.0
    overall_score = (
        round(sum(avg_scores.values()) / len(avg_scores), 4)
        if avg_scores
        else pass_rate
    )

    return {
        "experiment_id": exp.experiment_id,
        "dataset_id": exp.dataset_id,
        "dataset_name": dataset_name,
        "project": exp.project,
        "name": exp.name,
        "description": exp.description,
        "model": exp.model,
        "prompt_version": exp.prompt_version,
        "metadata": exp.experiment_metadata or {},
        "created_ms": exp.created_ms,
        "item_count": item_count,
        "passed_count": passed_count,
        "error_count": error_count,
        "pass_rate": pass_rate,
        "avg_scores": avg_scores,
        "overall_score": overall_score,
        "avg_latency_ms": round(sum(r.latency_ms for r in results) / item_count) if item_count else 0,
        "total_cost_usd": round(sum(float(r.cost_usd or 0.0) for r in results), 6),
    }


def _serialize_result(
    res: ExperimentResultRow,
    item: DatasetItemRow | None,
) -> dict[str, Any]:
    return {
        "result_id": res.result_id,
        "experiment_id": res.experiment_id,
        "item_id": res.item_id,
        "external_id": item.external_id if item else None,
        "input": item.input if item else None,
        "expected": item.expected if item else None,
        "trace_id": res.trace_id,
        "output": res.output,
        "scores": _normalize_scores(res.scores),
        "overall_score": _result_overall(res),
        "passed": _result_passed(res),
        "latency_ms": res.latency_ms,
        "cost_usd": round(float(res.cost_usd or 0.0), 6),
        "status": res.status,
        "error": res.error,
        "created_ms": res.created_ms,
    }


@router.post("/v1/datasets", status_code=201, dependencies=[Depends(require_key)])
def create_or_upsert_dataset(body: DatasetCreateIn) -> dict[str, Any]:
    now_ms = _now_ms()
    with SessionLocal.begin() as db:
        row: DatasetRow | None = None
        if body.dataset_id:
            row = db.get(DatasetRow, body.dataset_id)
        if row is None:
            row = db.scalar(select(DatasetRow).where(DatasetRow.name == body.name))

        if row is None:
            row = DatasetRow(
                dataset_id=body.dataset_id or f"ds_{secrets.token_hex(8)}",
                name=body.name,
                project=body.project,
                description=body.description,
                created_ms=now_ms,
            )
            db.add(row)
            db.flush()
        else:
            row.name = body.name
            row.project = body.project
            if body.description is not None:
                row.description = body.description

        saved_items = _upsert_items(db, row.dataset_id, body.items, now_ms)
        db.flush()
        summary = _dataset_summary(db, row)
        items_out = [_serialize_item(it) for it in saved_items]
    return {"dataset": summary, "items": items_out}


@router.get("/v1/datasets", dependencies=[Depends(require_read_key)])
def list_datasets(project: str | None = None) -> list[dict[str, Any]]:
    with SessionLocal() as db:
        stmt = select(DatasetRow).order_by(DatasetRow.created_ms.desc())
        if project:
            stmt = stmt.where(DatasetRow.project == project)
        rows = db.scalars(stmt).all()
        return [_dataset_summary(db, r) for r in rows]


@router.get("/v1/datasets/{dataset_ref}", dependencies=[Depends(require_read_key)])
def get_dataset(dataset_ref: str) -> dict[str, Any]:
    with SessionLocal() as db:
        ds = _resolve_dataset(db, dataset_ref)
        items = db.scalars(
            select(DatasetItemRow)
            .where(DatasetItemRow.dataset_id == ds.dataset_id)
            .order_by(DatasetItemRow.created_ms.asc(), DatasetItemRow.item_id.asc())
        ).all()
        return {
            "dataset": _dataset_summary(db, ds),
            "items": [_serialize_item(it) for it in items],
        }


@router.post("/v1/datasets/{dataset_ref}/items", status_code=201, dependencies=[Depends(require_key)])
def add_dataset_items(dataset_ref: str, body: DatasetItemsBatchIn) -> dict[str, Any]:
    now_ms = _now_ms()
    with SessionLocal.begin() as db:
        ds = _resolve_dataset(db, dataset_ref)
        saved = _upsert_items(db, ds.dataset_id, body.items, now_ms)
        db.flush()
        return {
            "dataset_id": ds.dataset_id,
            "accepted": len(saved),
            "items": [_serialize_item(it) for it in saved],
        }


@router.post("/v1/experiments", status_code=201, dependencies=[Depends(require_key)])
def create_or_upsert_experiment(body: ExperimentCreateIn) -> dict[str, Any]:
    now_ms = _now_ms()
    with SessionLocal.begin() as db:
        ref = body.dataset_id or body.dataset_name
        if not ref:
            raise HTTPException(status_code=422, detail="dataset_id or dataset_name is required")
        ds = _resolve_dataset(db, ref)

        exp: ExperimentRow | None = None
        if body.experiment_id:
            exp = db.get(ExperimentRow, body.experiment_id)

        if exp is None:
            exp = ExperimentRow(
                experiment_id=body.experiment_id or f"exp_{secrets.token_hex(8)}",
                dataset_id=ds.dataset_id,
                project=body.project or ds.project,
                name=body.name,
                description=body.description,
                model=body.model,
                prompt_version=body.prompt_version,
                experiment_metadata=body.metadata,
                created_ms=now_ms,
            )
            db.add(exp)
        else:
            exp.dataset_id = ds.dataset_id
            exp.project = body.project or ds.project
            exp.name = body.name
            exp.description = body.description
            exp.model = body.model
            exp.prompt_version = body.prompt_version
            exp.experiment_metadata = body.metadata

        db.flush()
        results = db.scalars(
            select(ExperimentResultRow).where(
                ExperimentResultRow.experiment_id == exp.experiment_id
            )
        ).all()
        return _summarize_experiment(exp, ds.name, list(results))


@router.post("/v1/experiments/{experiment_id}/results", status_code=202, dependencies=[Depends(require_key)])
def ingest_experiment_results(
    experiment_id: str,
    body: ExperimentResultsBatchIn,
) -> dict[str, int]:
    now_ms = _now_ms()
    with SessionLocal.begin() as db:
        exp = db.get(ExperimentRow, experiment_id)
        if not exp:
            raise HTTPException(status_code=404, detail="experiment not found")

        existing_by_item = {
            r.item_id: r
            for r in db.scalars(
                select(ExperimentResultRow).where(
                    ExperimentResultRow.experiment_id == experiment_id
                )
            )
        }

        for idx, item in enumerate(body.results):
            norm_scores = _normalize_scores(item.scores)
            row = db.get(ExperimentResultRow, item.result_id) if item.result_id else None
            if row is None:
                row = existing_by_item.get(item.item_id)

            if row is None:
                row = ExperimentResultRow(
                    result_id=item.result_id or f"res_{secrets.token_hex(8)}",
                    experiment_id=experiment_id,
                    item_id=item.item_id,
                    trace_id=item.trace_id,
                    output=item.output,
                    scores=norm_scores,
                    latency_ms=item.latency_ms,
                    cost_usd=item.cost_usd,
                    status=item.status,
                    error=item.error,
                    created_ms=now_ms + idx,
                )
                db.add(row)
            else:
                row.item_id = item.item_id
                row.trace_id = item.trace_id
                row.output = item.output
                row.scores = norm_scores
                row.latency_ms = item.latency_ms
                row.cost_usd = item.cost_usd
                row.status = item.status
                row.error = item.error
            existing_by_item[row.item_id] = row

    return {"accepted": len(body.results)}


@router.get("/v1/experiments", dependencies=[Depends(require_read_key)])
def list_experiments(
    dataset_id: str | None = None,
    project: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[dict[str, Any]]:
    with SessionLocal() as db:
        stmt = select(ExperimentRow).order_by(ExperimentRow.created_ms.desc()).limit(limit)
        if dataset_id:
            stmt = stmt.where(ExperimentRow.dataset_id == dataset_id)
        if project:
            stmt = stmt.where(ExperimentRow.project == project)
        exps = db.scalars(stmt).all()
        if not exps:
            return []

        ds_ids = {e.dataset_id for e in exps}
        ds_names = {
            d.dataset_id: d.name
            for d in db.scalars(select(DatasetRow).where(DatasetRow.dataset_id.in_(ds_ids)))
        }
        exp_ids = [e.experiment_id for e in exps]
        results_by_exp: dict[str, list[ExperimentResultRow]] = defaultdict(list)
        for res in db.scalars(
            select(ExperimentResultRow).where(ExperimentResultRow.experiment_id.in_(exp_ids))
        ):
            results_by_exp[res.experiment_id].append(res)

        return [
            _summarize_experiment(
                e,
                ds_names.get(e.dataset_id, e.dataset_id),
                results_by_exp.get(e.experiment_id, []),
            )
            for e in exps
        ]


@router.get("/v1/experiments/compare", dependencies=[Depends(require_read_key)])
def compare_experiments(base: str, candidate: str) -> dict[str, Any]:
    with SessionLocal() as db:
        base_exp = db.get(ExperimentRow, base)
        cand_exp = db.get(ExperimentRow, candidate)
        if not base_exp or not cand_exp:
            raise HTTPException(status_code=404, detail="experiment not found")

        base_ds = db.get(DatasetRow, base_exp.dataset_id)
        cand_ds = db.get(DatasetRow, cand_exp.dataset_id)
        base_results = list(
            db.scalars(
                select(ExperimentResultRow).where(
                    ExperimentResultRow.experiment_id == base_exp.experiment_id
                )
            ).all()
        )
        cand_results = list(
            db.scalars(
                select(ExperimentResultRow).where(
                    ExperimentResultRow.experiment_id == cand_exp.experiment_id
                )
            ).all()
        )

        base_summary = _summarize_experiment(
            base_exp, base_ds.name if base_ds else base_exp.dataset_id, base_results
        )
        cand_summary = _summarize_experiment(
            cand_exp, cand_ds.name if cand_ds else cand_exp.dataset_id, cand_results
        )

        all_scorers = sorted(
            set(base_summary["avg_scores"].keys()) | set(cand_summary["avg_scores"].keys())
        )
        score_deltas = {
            s: round(
                cand_summary["avg_scores"].get(s, 0.0) - base_summary["avg_scores"].get(s, 0.0),
                4,
            )
            for s in all_scorers
        }

        ds_items = list(
            db.scalars(
                select(DatasetItemRow)
                .where(
                    DatasetItemRow.dataset_id.in_(
                        list({base_exp.dataset_id, cand_exp.dataset_id})
                    )
                )
                .order_by(DatasetItemRow.created_ms.asc(), DatasetItemRow.item_id.asc())
            ).all()
        )
        items_by_id = {it.item_id: it for it in ds_items}

        base_by_item = {r.item_id: r for r in base_results}
        cand_by_item = {r.item_id: r for r in cand_results}

        ordered_ids: list[str] = []
        seen: set[str] = set()
        for it in ds_items:
            if (it.item_id in base_by_item or it.item_id in cand_by_item) and it.item_id not in seen:
                ordered_ids.append(it.item_id)
                seen.add(it.item_id)
        for r in base_results + cand_results:
            if r.item_id not in seen:
                ordered_ids.append(r.item_id)
                seen.add(r.item_id)

        compared_items: list[dict[str, Any]] = []
        counts = {"improved": 0, "regressed": 0, "unchanged": 0}

        for item_id in ordered_ids:
            b_res = base_by_item.get(item_id)
            c_res = cand_by_item.get(item_id)
            ds_item = items_by_id.get(item_id)

            b_score = _result_overall(b_res) if b_res else 0.0
            c_score = _result_overall(c_res) if c_res else 0.0
            delta = round(c_score - b_score, 4)

            if b_res and c_res:
                b_pass = _result_passed(b_res)
                c_pass = _result_passed(c_res)
                if delta > 0.001 or (not b_pass and c_pass):
                    diff_status = "improved"
                elif delta < -0.001 or (b_pass and not c_pass):
                    diff_status = "regressed"
                else:
                    diff_status = "unchanged"
            else:
                diff_status = "unchanged"

            counts[diff_status] += 1
            compared_items.append(
                {
                    "item_id": item_id,
                    "external_id": ds_item.external_id if ds_item else None,
                    "input": ds_item.input if ds_item else None,
                    "expected": ds_item.expected if ds_item else None,
                    "status": diff_status,
                    "delta": delta,
                    "base": _serialize_result(b_res, ds_item) if b_res else None,
                    "candidate": _serialize_result(c_res, ds_item) if c_res else None,
                }
            )

    return {
        "base": base_summary,
        "candidate": cand_summary,
        "score_deltas": score_deltas,
        "overall_delta": round(cand_summary["overall_score"] - base_summary["overall_score"], 4),
        "pass_rate_delta": round(cand_summary["pass_rate"] - base_summary["pass_rate"], 4),
        "avg_latency_delta_ms": cand_summary["avg_latency_ms"] - base_summary["avg_latency_ms"],
        "cost_delta_usd": round(
            cand_summary["total_cost_usd"] - base_summary["total_cost_usd"], 6
        ),
        "summary_counts": counts,
        "items": compared_items,
    }


@router.get("/v1/experiments/{experiment_id}", dependencies=[Depends(require_read_key)])
def get_experiment(experiment_id: str) -> dict[str, Any]:
    with SessionLocal() as db:
        exp = db.get(ExperimentRow, experiment_id)
        if not exp:
            raise HTTPException(status_code=404, detail="experiment not found")
        ds = db.get(DatasetRow, exp.dataset_id)
        results = list(
            db.scalars(
                select(ExperimentResultRow)
                .where(ExperimentResultRow.experiment_id == experiment_id)
                .order_by(ExperimentResultRow.created_ms.asc())
            ).all()
        )
        items_by_id = {
            it.item_id: it
            for it in db.scalars(
                select(DatasetItemRow).where(DatasetItemRow.dataset_id == exp.dataset_id)
            )
        }
        return {
            "summary": _summarize_experiment(exp, ds.name if ds else exp.dataset_id, results),
            "dataset": _dataset_summary(db, ds) if ds else None,
            "results": [_serialize_result(r, items_by_id.get(r.item_id)) for r in results],
        }
