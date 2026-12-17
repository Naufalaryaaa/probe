"""Probe CLI (`probe eval run --dataset ... --fail-under 0.85`)."""

from __future__ import annotations

import argparse
import importlib
import json
import os
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

import probe
from probe import indonesian, judge, scorers
from probe.evals import EvalRunSummary, _http_json, _resolve_connection


def _ensure_cwd_on_path() -> None:
    cwd = os.getcwd()
    if cwd not in sys.path:
        sys.path.insert(0, cwd)


def _load_callable(spec: str) -> Callable[..., Any]:
    if ":" not in spec:
        raise ValueError(f"Callable spec must be 'module:attribute', got {spec!r}")
    mod_name, attr_path = spec.split(":", 1)
    _ensure_cwd_on_path()
    obj: Any = importlib.import_module(mod_name)
    for part in attr_path.split("."):
        obj = getattr(obj, part)
    if not callable(obj):
        raise TypeError(f"{spec!r} is not callable")
    return obj


def _builtin_scorers() -> dict[str, Callable[[], Callable[..., Any]]]:
    return {
        "contains_keywords": lambda: scorers.contains_keywords(),
        "exact_match": lambda: scorers.exact_match(),
        "route_match": lambda: scorers.exact_match(
            field="route", expected_field="expected_route", name="route_match"
        ),
        "regex_match": lambda: scorers.regex_match(),
        "json_schema_valid": lambda: scorers.json_schema_valid(),
        "embedding_similarity": lambda: scorers.embedding_similarity(),
        "id_language_match": lambda: indonesian.language_match(),
        "id_code_mixing": lambda: indonesian.code_mixing_rate(),
        "id_register": lambda: indonesian.indonesian_register(),
        "groundedness": lambda: judge.groundedness_judge(),
        "relevance": lambda: judge.relevance_judge(),
        "completeness": lambda: judge.completeness_judge(),
    }


def _resolve_scorers(spec_list: str) -> list[Callable[..., Any]]:
    builtins = _builtin_scorers()
    resolved: list[Callable[..., Any]] = []
    for raw in spec_list.split(","):
        name = raw.strip()
        if not name:
            continue
        if name in builtins:
            resolved.append(builtins[name]())
        elif ":" in name:
            resolved.append(_load_callable(name))
        else:
            valid = ", ".join(sorted(builtins))
            raise ValueError(f"Unknown scorer {name!r}. Valid built-ins: {valid}")
    if not resolved:
        raise ValueError("At least one scorer must be specified.")
    return resolved


def _normalize_dataset_file(path: Path) -> list[dict[str, Any]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and "items" in raw:
        raw = raw["items"]
    if not isinstance(raw, list):
        raise ValueError(f"Dataset file {path} must contain a JSON list or {{\"items\": [...]}}")

    items: list[dict[str, Any]] = []
    for idx, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise ValueError(f"Dataset item #{idx} in {path} must be an object")
        if "input" in entry:
            items.append(
                {
                    "external_id": str(entry.get("external_id") or entry.get("id") or f"case-{idx + 1}"),
                    "input": entry["input"],
                    "expected": entry.get("expected"),
                    "metadata": entry.get("metadata", {}),
                }
            )
        elif "question" in entry:
            inp: dict[str, Any] = {"question": entry["question"]}
            if "context" in entry:
                inp["context"] = entry["context"]
            expected = {
                k: v
                for k, v in entry.items()
                if k not in {"id", "external_id", "question", "context", "metadata"}
            }
            items.append(
                {
                    "external_id": str(entry.get("id") or entry.get("external_id") or f"case-{idx + 1}"),
                    "input": inp,
                    "expected": expected,
                    "metadata": entry.get("metadata", {}),
                }
            )
        else:
            items.append(
                {
                    "external_id": str(entry.get("id") or f"case-{idx + 1}"),
                    "input": entry,
                    "expected": None,
                }
            )
    return items


def _render_markdown(
    summary: EvalRunSummary,
    *,
    metric: str,
    actual_metric: float,
    fail_under: float,
    passed_gate: bool,
    model: str | None,
    prompt_version: str | None,
    comparison: dict[str, Any] | None = None,
) -> str:
    badge = "PASSED" if passed_gate else "FAILED"
    icon = "PASS" if passed_gate else "FAIL"
    lines = [
        "<!-- probe-eval-gate -->",
        f"## Probe Eval Quality Gate: [{icon}] {badge}",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Experiment | `{summary.name}` (`{summary.experiment_id or 'local'}`) |",
        f"| Dataset | `{summary.dataset}` ({summary.item_count} cases) |",
        f"| Model / Prompt | `{model or '-'}` / `{prompt_version or '-'}` |",
        f"| Pass rate | **{summary.passed_count}/{summary.item_count} ({summary.pass_rate * 100:.1f}%)** |",
        f"| Overall score | **{summary.overall_score:.4f}** |",
        f"| Gate ({metric} >= {fail_under:.2f}) | `{actual_metric:.4f}` ({badge}) |",
        f"| Avg latency / Total cost | `{summary.avg_latency_ms}ms` / `${summary.total_cost_usd:.6f}` |",
        "",
        "### Scorer Breakdown",
        "",
    ]

    score_deltas = (comparison or {}).get("score_deltas") or {}
    if comparison:
        lines.append("| Scorer | Score | Delta vs Baseline |")
        lines.append("|---|---:|---:|")
        for s_name, val in summary.avg_scores.items():
            d = score_deltas.get(s_name)
            delta_str = f"{d:+.4f}" if isinstance(d, (int, float)) else "-"
            lines.append(f"| `{s_name}` | {val:.4f} | {delta_str} |")
    else:
        lines.append("| Scorer | Score |")
        lines.append("|---|---:|")
        for s_name, val in summary.avg_scores.items():
            lines.append(f"| `{s_name}` | {val:.4f} |")

    failed_rows = [
        r
        for r in summary.results
        if r["status"] == "error"
        or any(not bool(v.get("passed")) for v in (r.get("scores") or {}).values())
    ]
    if failed_rows:
        lines.extend(
            [
                "",
                "### Failed Cases",
                "",
                "| Case | Issue |",
                "|---|---|",
            ]
        )
        for row in failed_rows:
            cid = row.get("external_id") or row.get("item_id") or "-"
            if row["status"] == "error":
                detail = str(row.get("error") or "execution error")
            else:
                parts = [
                    f"`{k}` ({v['value']:.2f}: {v.get('reason') or 'failed'})"
                    for k, v in (row.get("scores") or {}).items()
                    if not v.get("passed")
                ]
                detail = "; ".join(parts)
            lines.append(f"| `{cid}` | {detail} |")

    lines.append("")
    return "\n".join(lines)


def run_eval_command(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="probe eval run",
        description="Run evaluation suite and enforce CI quality threshold.",
    )
    parser.add_argument("--dataset", required=True, help="Path to JSON dataset or Probe dataset name")
    parser.add_argument("--target", required=True, help="Python target callable as module:func")
    parser.add_argument(
        "--scorers",
        default="contains_keywords",
        help="Comma-separated scorer names or module:func paths",
    )
    parser.add_argument("--fail-under", type=float, default=0.0, help="Minimum passing score threshold")
    parser.add_argument(
        "--metric",
        choices=["overall_score", "pass_rate"],
        default="overall_score",
        help="Summary metric checked against --fail-under",
    )
    parser.add_argument("--name", default="ci-eval", help="Experiment name")
    parser.add_argument("--project", default=os.getenv("PROBE_PROJECT", "default"))
    parser.add_argument("--model", default=None)
    parser.add_argument("--prompt-version", default=None)
    parser.add_argument("--baseline", default=None, help="Optional baseline experiment_id for diff")
    parser.add_argument("--endpoint", default=None)
    parser.add_argument("--api-key", default=None)
    parser.add_argument("--no-upload", action="store_true", help="Do not upload results to Probe server")
    parser.add_argument("--markdown-out", default=None, help="Write PR comment Markdown report to file")
    parser.add_argument("--json-out", default=None, help="Write JSON summary to file")

    args = parser.parse_args(list(argv) if argv is not None else None)

    target_fn = _load_callable(args.target)
    scorer_fns = _resolve_scorers(args.scorers)

    ds_path = Path(args.dataset)
    dataset_arg: str | list[dict[str, Any]] = (
        _normalize_dataset_file(ds_path) if ds_path.is_file() else args.dataset
    )

    upload = not args.no_upload
    resolved_key = args.api_key or os.getenv("PROBE_API_KEY")
    resolved_ep = args.endpoint or os.getenv("PROBE_ENDPOINT", "http://localhost:8100")
    if upload and resolved_key:
        probe.init(api_key=resolved_key, endpoint=resolved_ep, project=args.project)

    summary = probe.evaluate(
        dataset=dataset_arg,
        target=target_fn,
        scorers=scorer_fns,
        name=args.name,
        project=args.project,
        model=args.model,
        prompt_version=args.prompt_version,
        upload=upload,
        endpoint=resolved_ep,
        api_key=resolved_key,
    )

    comparison: dict[str, Any] | None = None
    if args.baseline and summary.experiment_id and upload:
        ep, key = _resolve_connection(resolved_ep, resolved_key)
        try:
            comparison = _http_json(
                "GET",
                f"{ep}/v1/experiments/compare?base={args.baseline}&candidate={summary.experiment_id}",
                key,
            )
        except Exception as exc:  # noqa: BLE001
            print(f"Warning: could not fetch baseline comparison: {exc}", file=sys.stderr)

    actual_metric = (
        summary.overall_score if args.metric == "overall_score" else summary.pass_rate
    )
    passed_gate = actual_metric >= args.fail_under

    md = _render_markdown(
        summary,
        metric=args.metric,
        actual_metric=actual_metric,
        fail_under=args.fail_under,
        passed_gate=passed_gate,
        model=args.model,
        prompt_version=args.prompt_version,
        comparison=comparison,
    )

    if args.markdown_out:
        out_p = Path(args.markdown_out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(md, encoding="utf-8")

    if args.json_out:
        json_p = Path(args.json_out)
        json_p.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "passed_gate": passed_gate,
            "metric": args.metric,
            "actual_metric": actual_metric,
            "fail_under": args.fail_under,
            "summary": asdict(summary),
            "comparison": comparison,
        }
        json_p.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")

    print(md)
    return 0 if passed_gate else 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="probe", description="Probe CLI")
    sub = parser.add_subparsers(dest="group")

    eval_parser = sub.add_parser("eval", help="Evaluation commands")
    eval_sub = eval_parser.add_subparsers(dest="action")
    eval_sub.add_parser("run", help="Run an eval suite and enforce --fail-under")

    args_list = list(argv) if argv is not None else sys.argv[1:]
    if len(args_list) >= 2 and args_list[0] == "eval" and args_list[1] == "run":
        return run_eval_command(args_list[2:])

    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
