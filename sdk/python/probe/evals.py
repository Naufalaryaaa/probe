"""Dataset management and evaluation runner (`probe.evaluate` / `probe.aevaluate`)."""

from __future__ import annotations

import asyncio
import inspect
import json
import os
import secrets
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from probe import _tracing
from probe._exporter import HttpExporter
from probe.scorers import ScoreResult


@dataclass
class EvalRunSummary:
    experiment_id: str | None
    name: str
    dataset: str
    item_count: int
    passed_count: int
    error_count: int
    pass_rate: float
    avg_scores: dict[str, float]
    overall_score: float
    avg_latency_ms: int
    total_cost_usd: float
    results: list[dict[str, Any]]


def _resolve_connection(
    endpoint: str | None,
    api_key: str | None,
) -> tuple[str, str | None]:
    exp = _tracing._exporter
    exp_endpoint = None
    exp_key = None
    if isinstance(exp, HttpExporter):
        exp_endpoint = exp.url.removesuffix("/v1/spans")
        exp_key = exp.api_key
    resolved_ep = (endpoint or exp_endpoint or os.getenv("PROBE_ENDPOINT", "http://localhost:8100")).rstrip("/")
    resolved_key = api_key or exp_key or os.getenv("PROBE_API_KEY")
    return resolved_ep, resolved_key


def _http_json(
    method: str,
    url: str,
    api_key: str | None,
    body: dict[str, Any] | None = None,
    timeout_s: float = 15.0,
) -> Any:
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    data = json.dumps(body, default=repr).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw = resp.read().decode()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")
        raise RuntimeError(f"Probe HTTP {exc.code} on {method} {url}: {detail}") from exc


def create_dataset(
    name: str,
    items: list[dict[str, Any]] | None = None,
    *,
    project: str | None = None,
    description: str | None = None,
    dataset_id: str | None = None,
    endpoint: str | None = None,
    api_key: str | None = None,
) -> dict[str, Any]:
    ep, key = _resolve_connection(endpoint, api_key)
    payload: dict[str, Any] = {
        "name": name,
        "project": project or _tracing._project or "default",
        "description": description,
        "items": items or [],
    }
    if dataset_id:
        payload["dataset_id"] = dataset_id
    return _http_json("POST", f"{ep}/v1/datasets", key, payload)


def get_dataset(
    name_or_id: str,
    *,
    endpoint: str | None = None,
    api_key: str | None = None,
) -> dict[str, Any]:
    ep, key = _resolve_connection(endpoint, api_key)
    return _http_json("GET", f"{ep}/v1/datasets/{name_or_id}", key)


def add_dataset_items(
    dataset_ref: str,
    items: list[dict[str, Any]],
    *,
    endpoint: str | None = None,
    api_key: str | None = None,
) -> dict[str, Any]:
    ep, key = _resolve_connection(endpoint, api_key)
    return _http_json("POST", f"{ep}/v1/datasets/{dataset_ref}/items", key, {"items": items})


def create_experiment(
    dataset: str,
    name: str,
    *,
    project: str | None = None,
    description: str | None = None,
    model: str | None = None,
    prompt_version: str | None = None,
    metadata: dict[str, Any] | None = None,
    experiment_id: str | None = None,
    endpoint: str | None = None,
    api_key: str | None = None,
) -> dict[str, Any]:
    ep, key = _resolve_connection(endpoint, api_key)
    payload: dict[str, Any] = {
        "dataset_name": dataset,
        "name": name,
        "description": description,
        "model": model,
        "prompt_version": prompt_version,
        "metadata": metadata or {},
    }
    if project:
        payload["project"] = project
    if experiment_id:
        payload["experiment_id"] = experiment_id
    return _http_json("POST", f"{ep}/v1/experiments", key, payload)


def record_experiment_results(
    experiment_id: str,
    results: list[dict[str, Any]],
    *,
    endpoint: str | None = None,
    api_key: str | None = None,
) -> dict[str, Any]:
    ep, key = _resolve_connection(endpoint, api_key)
    return _http_json(
        "POST",
        f"{ep}/v1/experiments/{experiment_id}/results",
        key,
        {"results": results},
    )


def _call_target_sync(target: Callable[..., Any], item_input: Any) -> Any:
    if isinstance(item_input, dict):
        sig = inspect.signature(target)
        params = list(sig.parameters.values())
        accepts_kwargs = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params)
        matching = {k: v for k, v in item_input.items() if k in sig.parameters}
        if len(params) > 1 and (matching or accepts_kwargs):
            return target(**(item_input if accepts_kwargs else matching))
    return target(item_input)


async def _call_target_async(target: Callable[..., Any], item_input: Any) -> Any:
    result = _call_target_sync(target, item_input)
    if inspect.isawaitable(result):
        return await result
    return result


def _run_scorer(
    scorer: Callable[..., Any],
    output: Any,
    expected: Any,
    item_input: Any,
    idx: int,
) -> tuple[str, dict[str, Any]]:
    sig = inspect.signature(scorer)
    positional = [
        p
        for p in sig.parameters.values()
        if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    ]
    has_varargs = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in sig.parameters.values())
    if has_varargs or len(positional) >= 3:
        raw = scorer(output, expected, item_input)
    else:
        raw = scorer(output, expected)

    if isinstance(raw, ScoreResult):
        return raw.name, raw.to_dict()
    if isinstance(raw, dict):
        s_name = str(raw.get("name") or getattr(scorer, "__name__", f"scorer_{idx}"))
        val = float(raw.get("value", 0.0))
        passed = bool(raw["passed"]) if "passed" in raw else val >= 0.5
        return s_name, {"value": round(val, 4), "passed": passed, "reason": raw.get("reason")}
    if isinstance(raw, bool):
        s_name = getattr(scorer, "__name__", f"scorer_{idx}")
        return s_name, {"value": 1.0 if raw else 0.0, "passed": raw, "reason": None}
    val = float(raw)
    s_name = getattr(scorer, "__name__", f"scorer_{idx}")
    return s_name, {"value": round(val, 4), "passed": val >= 0.5, "reason": None}


def _normalize_inline_items(items: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for idx, raw in enumerate(items):
        ext_id = raw.get("external_id") or raw.get("id") or f"case-{idx + 1}"
        item_id = raw.get("item_id") or f"item_{secrets.token_hex(6)}"
        normalized.append(
            {
                "item_id": item_id,
                "external_id": str(ext_id),
                "input": raw.get("input", raw),
                "expected": raw.get("expected"),
                "metadata": raw.get("metadata", {}),
            }
        )
    return normalized


def _summarize_results(
    experiment_id: str | None,
    name: str,
    dataset_name: str,
    results: list[dict[str, Any]],
) -> EvalRunSummary:
    item_count = len(results)
    error_count = sum(1 for r in results if r["status"] == "error")
    passed_count = 0
    buckets: dict[str, list[float]] = {}

    for r in results:
        scores = r.get("scores") or {}
        if r["status"] == "ok" and (not scores or all(bool(v["passed"]) for v in scores.values())):
            passed_count += 1
        for s_name, s_entry in scores.items():
            buckets.setdefault(s_name, []).append(float(s_entry["value"]))

    avg_scores = {
        k: round(sum(vals) / len(vals), 4)
        for k, vals in sorted(buckets.items())
    }
    pass_rate = round(passed_count / item_count, 4) if item_count else 0.0
    overall_score = (
        round(sum(avg_scores.values()) / len(avg_scores), 4)
        if avg_scores
        else pass_rate
    )
    avg_latency = round(sum(int(r["latency_ms"]) for r in results) / item_count) if item_count else 0
    total_cost = round(sum(float(r.get("cost_usd", 0.0)) for r in results), 6)

    return EvalRunSummary(
        experiment_id=experiment_id,
        name=name,
        dataset=dataset_name,
        item_count=item_count,
        passed_count=passed_count,
        error_count=error_count,
        pass_rate=pass_rate,
        avg_scores=avg_scores,
        overall_score=overall_score,
        avg_latency_ms=avg_latency,
        total_cost_usd=total_cost,
        results=results,
    )


async def aevaluate(
    *,
    dataset: str | Sequence[dict[str, Any]],
    target: Callable[..., Any],
    scorers: Sequence[Callable[..., Any]],
    name: str,
    project: str | None = None,
    description: str | None = None,
    model: str | None = None,
    prompt_version: str | None = None,
    metadata: dict[str, Any] | None = None,
    experiment_id: str | None = None,
    upload: bool = True,
    endpoint: str | None = None,
    api_key: str | None = None,
) -> EvalRunSummary:
    """Run an async/sync target across a Probe dataset, tracing and scoring each case."""
    ep, key = _resolve_connection(endpoint, api_key)
    can_upload = bool(upload and key)

    if isinstance(dataset, str):
        dataset_name = dataset
        ds_resp = get_dataset(dataset, endpoint=ep, api_key=key)
        items = list(ds_resp.get("items", []))
    else:
        dataset_name = f"{name}-dataset"
        items = _normalize_inline_items(dataset)
        if can_upload:
            ds_resp = create_dataset(
                dataset_name,
                items=items,
                project=project,
                description=description,
                endpoint=ep,
                api_key=key,
            )
            items = list(ds_resp.get("items", items))

    results: list[dict[str, Any]] = []
    for item in items:
        item_input = item.get("input")
        expected = item.get("expected")
        item_id = str(item.get("item_id") or "")
        ext_id = item.get("external_id")

        started = time.perf_counter()
        status = "ok"
        error_msg: str | None = None
        output: Any = None
        scores: dict[str, dict[str, Any]] = {}
        trace_id: str | None = None
        cost_usd = 0.0

        with _tracing.span(f"eval.{name}", kind="chain", input=item_input) as sp:
            trace_id = sp.trace_id
            sp.set(eval_experiment=name, eval_dataset=dataset_name)
            if ext_id:
                sp.set(eval_case=ext_id)
            try:
                output = await _call_target_async(target, item_input)
                sp.set_output(output)
                if isinstance(output, dict) and "cost_usd" in output:
                    cost_usd = float(output.get("cost_usd") or 0.0)
                for idx, scorer in enumerate(scorers):
                    s_name, s_entry = _run_scorer(scorer, output, expected, item_input, idx)
                    scores[s_name] = s_entry
                all_passed = not scores or all(bool(v["passed"]) for v in scores.values())
                sp.set(eval_passed=all_passed)
            except Exception as exc:  # noqa: BLE001
                sp.fail(exc)
                status = "error"
                error_msg = f"{type(exc).__name__}: {exc}"

        latency_ms = max(0, int((time.perf_counter() - started) * 1000))
        results.append(
            {
                "item_id": item_id,
                "external_id": ext_id,
                "trace_id": trace_id,
                "output": output,
                "scores": scores,
                "latency_ms": latency_ms,
                "cost_usd": cost_usd,
                "status": status,
                "error": error_msg,
            }
        )

    if _tracing._exporter is not None:
        _tracing._exporter.flush()

    created_exp_id: str | None = experiment_id
    if can_upload:
        exp_payload = create_experiment(
            dataset_name,
            name,
            project=project,
            description=description,
            model=model,
            prompt_version=prompt_version,
            metadata=metadata,
            experiment_id=experiment_id,
            endpoint=ep,
            api_key=key,
        )
        created_exp_id = exp_payload["experiment_id"]
        upload_rows = [
            {
                "item_id": r["item_id"],
                "trace_id": r["trace_id"],
                "output": r["output"],
                "scores": r["scores"],
                "latency_ms": r["latency_ms"],
                "cost_usd": r["cost_usd"],
                "status": r["status"],
                "error": r["error"],
            }
            for r in results
        ]
        if created_exp_id and upload_rows:
            record_experiment_results(created_exp_id, upload_rows, endpoint=ep, api_key=key)

    return _summarize_results(created_exp_id, name, dataset_name, results)


def evaluate(**kwargs: Any) -> EvalRunSummary:
    """Synchronous wrapper around `aevaluate`."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(aevaluate(**kwargs))
    raise RuntimeError("evaluate() cannot be called inside an active event loop; await aevaluate() instead.")
