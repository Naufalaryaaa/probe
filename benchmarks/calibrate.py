"""Calibrate Probe's Indonesian scorers and groundedness evaluator against 100 human labels.

Usage:
    python benchmarks/calibrate.py                # deterministic offline calibration
    python benchmarks/calibrate.py --live-gemini  # uses live Gemini judge for groundedness
"""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
from typing import Any

from probe import indonesian, judge, scorers

BENCHMARKS_DIR = Path(__file__).parent
DATASET_PATH = BENCHMARKS_DIR / "calibration_dataset.json"
REPORT_PATH = BENCHMARKS_DIR / "calibration_report.json"


def _groundedness_baseline(output: Any, expected: Any, item_input: Any) -> scorers.ScoreResult:
    """Deterministic lexical + numeric-entity groundedness check for offline calibration."""
    del expected
    ans = str((output or {}).get("answer", "") if isinstance(output, dict) else output or "")
    ctx = str((item_input or {}).get("context", "") if isinstance(item_input, dict) else "")
    ans_nums = set(re.findall(r"\d+(?:[.,]\d+)?", ans))
    ctx_nums = set(re.findall(r"\d+(?:[.,]\d+)?", ctx))

    # Any number asserted in the answer that does not appear in retrieved context is ungrounded.
    ungrounded_nums = ans_nums - ctx_nums
    if ungrounded_nums:
        return scorers.ScoreResult(
            name="groundedness",
            value=0.0,
            passed=False,
            reason=f"ungrounded figures: {', '.join(sorted(ungrounded_nums))}",
        )

    sim = scorers.embedding_similarity(threshold=0.35)(
        {"answer": ans},
        {"expected_answer": ctx},
    )
    return scorers.ScoreResult(
        name="groundedness",
        value=sim.value,
        passed=sim.passed,
        reason=sim.reason,
    )


def _compute_metrics(pairs: list[tuple[bool, bool]]) -> dict[str, Any]:
    tp = sum(1 for human, pred in pairs if human and pred)
    tn = sum(1 for human, pred in pairs if not human and not pred)
    fp = sum(1 for human, pred in pairs if not human and pred)
    fn = sum(1 for human, pred in pairs if human and not pred)
    total = len(pairs)
    accuracy = (tp + tn) / total if total else 0.0
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0

    # Cohen's Kappa
    p_yes = ((tp + fp) / total) * ((tp + fn) / total) if total else 0.0
    p_no = ((tn + fn) / total) * ((tn + fp) / total) if total else 0.0
    p_e = p_yes + p_no
    kappa = (accuracy - p_e) / (1.0 - p_e) if (1.0 - p_e) > 0 else 1.0

    return {
        "total": total,
        "tp": tp,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "accuracy": round(accuracy, 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "cohens_kappa": round(kappa, 4),
    }


def run_calibration(live_gemini: bool = False) -> dict[str, Any]:
    cases: list[dict[str, Any]] = json.loads(DATASET_PATH.read_text(encoding="utf-8"))

    if live_gemini:
        if not os.getenv("GEMINI_API_KEY"):
            raise RuntimeError("--live-gemini requires GEMINI_API_KEY to be set")
        gr_scorer = judge.groundedness_judge(judge_fn=judge.gemini_judge_caller())
        gr_mode = "live-gemini"
    else:
        gr_scorer = _groundedness_baseline
        gr_mode = "offline-lexical-baseline"

    scorer_map = {
        "groundedness": gr_scorer,
        "id_language_match": indonesian.language_match(),
        "id_code_mixing": indonesian.code_mixing_rate(max_foreign_ratio=0.20),
        "id_register": indonesian.indonesian_register(),
    }

    by_category: dict[str, list[tuple[bool, bool]]] = {k: [] for k in scorer_map}
    all_pairs: list[tuple[bool, bool]] = []
    disagreements: list[dict[str, Any]] = []

    for case in cases:
        cat = case["category"]
        fn = scorer_map[cat]
        res = fn(case["output"], case.get("expected", {}), case["input"])
        human_ok = bool(case["human_pass"])
        pred_ok = bool(res.passed)
        by_category[cat].append((human_ok, pred_ok))
        all_pairs.append((human_ok, pred_ok))
        if human_ok != pred_ok:
            disagreements.append(
                {
                    "id": case["id"],
                    "category": cat,
                    "human_pass": human_ok,
                    "pred_pass": pred_ok,
                    "score": res.value,
                    "reason": res.reason,
                }
            )

    report = {
        "dataset_size": len(cases),
        "groundedness_mode": gr_mode,
        "overall": _compute_metrics(all_pairs),
        "categories": {cat: _compute_metrics(pairs) for cat, pairs in by_category.items()},
        "disagreements": disagreements,
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run 100-label human agreement calibration.")
    parser.add_argument("--live-gemini", action="store_true", help="Use live Gemini judge")
    args = parser.parse_args()

    report = run_calibration(live_gemini=args.live_gemini)
    ov = report["overall"]
    print(f"Calibrated on {report['dataset_size']} human labels (groundedness={report['groundedness_mode']})")
    print(
        f"Overall: accuracy={ov['accuracy']*100:.1f}% precision={ov['precision']*100:.1f}% "
        f"recall={ov['recall']*100:.1f}% f1={ov['f1']*100:.1f}% kappa={ov['cohens_kappa']:.3f}\n"
    )
    print("| Category | N | Accuracy | Precision | Recall | F1 | Cohen's Kappa |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for cat, m in report["categories"].items():
        print(
            f"| {cat} | {m['total']} | {m['accuracy']*100:.1f}% | {m['precision']*100:.1f}% "
            f"| {m['recall']*100:.1f}% | {m['f1']*100:.1f}% | {m['cohens_kappa']:.3f} |"
        )
    print(f"\nWrote {REPORT_PATH}")


if __name__ == "__main__":
    main()
