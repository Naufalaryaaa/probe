"""Zero-dependency rubric-based LLM-as-judge scorers for Probe."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from probe.scorers import ScoreResult, _as_text, _strip_code_fence


def _http_post_json(url: str, headers: dict[str, str], payload: dict[str, Any]) -> Any:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", **headers},
    )
    try:
        with urllib.request.urlopen(req, timeout=30.0) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")
        raise RuntimeError(f"Judge HTTP {exc.code}: {detail}") from exc


def gemini_judge_caller(
    api_key: str | None = None,
    model: str = "gemini-2.5-flash",
) -> Callable[[str], str]:
    """Return a judge callable backed by Gemini's REST generateContent API."""
    resolved_key = api_key or os.getenv("GEMINI_API_KEY")
    if not resolved_key:
        raise RuntimeError("GEMINI_API_KEY is required for gemini_judge_caller")

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent?key={resolved_key}"
    )

    def call(prompt: str) -> str:
        body = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.0,
                "responseMimeType": "application/json",
            },
        }
        data = _http_post_json(url, {}, body)
        candidates = data.get("candidates") or []
        if not candidates:
            raise RuntimeError(f"Gemini judge returned no candidates: {data}")
        parts = (candidates[0].get("content") or {}).get("parts") or []
        return "".join(str(p.get("text", "")) for p in parts)

    return call


def openai_judge_caller(
    api_key: str | None = None,
    model: str = "gpt-4o-mini",
    base_url: str = "https://api.openai.com/v1",
) -> Callable[[str], str]:
    """Return a judge callable backed by an OpenAI-compatible Chat Completions API."""
    resolved_key = api_key or os.getenv("OPENAI_API_KEY")
    if not resolved_key:
        raise RuntimeError("OPENAI_API_KEY is required for openai_judge_caller")

    url = f"{base_url.rstrip('/')}/chat/completions"

    def call(prompt: str) -> str:
        body = {
            "model": model,
            "temperature": 0.0,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "user", "content": prompt}],
        }
        data = _http_post_json(url, {"Authorization": f"Bearer {resolved_key}"}, body)
        choices = data.get("choices") or []
        if not choices:
            raise RuntimeError(f"OpenAI judge returned no choices: {data}")
        return str((choices[0].get("message") or {}).get("content", ""))

    return call


def _default_judge_caller() -> Callable[[str], str]:
    if os.getenv("GEMINI_API_KEY"):
        return gemini_judge_caller()
    if os.getenv("OPENAI_API_KEY"):
        return openai_judge_caller()
    raise RuntimeError(
        "No judge_fn provided and neither GEMINI_API_KEY nor OPENAI_API_KEY is set."
    )


def _pick_field(obj: Any, field: str | None) -> Any:
    if isinstance(obj, dict) and field and field in obj:
        return obj[field]
    return None


def _normalize_judge_score(raw_score: Any, verdict: str) -> float:
    if raw_score is None:
        return 1.0 if verdict == "pass" else 0.0
    val = float(raw_score)
    if val > 1.0:
        return max(0.0, min(1.0, (val - 1.0) / 4.0))
    if val == 1.0:
        if verdict == "fail":
            return 0.0
        if verdict == "pass":
            return 1.0
        if isinstance(raw_score, int):
            # Integer 1 without a pass verdict on a 1..5 scale corresponds to minimum score.
            return 0.0
        return 1.0
    return max(0.0, min(1.0, val))


def llm_judge(
    rubric: str,
    *,
    name: str = "llm_judge",
    judge_fn: Callable[[str], Any] | None = None,
    threshold: float = 0.75,
    output_field: str | None = "answer",
    context_field: str | None = "context",
    question_field: str | None = "question",
) -> Callable[[Any, Any, Any], ScoreResult]:
    """Create a rubric-based LLM-as-judge scorer returning a normalized ScoreResult."""

    def score(output: Any, expected: Any, item_input: Any = None) -> ScoreResult:
        answer_val = _pick_field(output, output_field)
        answer_txt = _as_text(answer_val if answer_val is not None else output)

        q_val = _pick_field(item_input, question_field)
        if q_val is None and isinstance(item_input, str):
            q_val = item_input
        if q_val is None:
            q_val = _pick_field(expected, question_field)
        question_txt = _as_text(q_val) if q_val is not None else "(not provided)"

        ctx_val = (
            _pick_field(output, context_field)
            or _pick_field(item_input, context_field)
            or _pick_field(expected, context_field)
            or _pick_field(output, "citations")
            or _pick_field(item_input, "retrieved_context")
        )
        context_txt = _as_text(ctx_val) if ctx_val is not None else "(none)"

        exp_txt = _as_text(expected) if expected is not None else "(none)"

        prompt = (
            "You are a strict, impartial evaluator scoring an AI assistant response.\n\n"
            f"=== RUBRIC ===\n{rubric}\n\n"
            f"=== QUESTION ===\n{question_txt}\n\n"
            f"=== RETRIEVED CONTEXT ===\n{context_txt}\n\n"
            f"=== EXPECTED REFERENCE ===\n{exp_txt}\n\n"
            f"=== MODEL ANSWER ===\n{answer_txt}\n\n"
            "Score from 1 (completely fails rubric) to 5 (fully satisfies rubric).\n"
            "Respond ONLY with valid JSON matching:\n"
            '{"score": <integer 1..5>, "verdict": "pass" | "fail", "reason": "<one concise sentence>"}'
        )

        caller = judge_fn if judge_fn is not None else _default_judge_caller()
        try:
            raw_resp = caller(prompt)
            if isinstance(raw_resp, dict):
                parsed = raw_resp
            else:
                parsed = json.loads(_strip_code_fence(str(raw_resp)))
            if not isinstance(parsed, dict):
                raise ValueError("judge response must be a JSON object")
        except Exception as exc:  # noqa: BLE001
            return ScoreResult(
                name=name,
                value=0.0,
                passed=False,
                reason=f"judge evaluation failed: {exc}",
            )

        verdict = str(parsed.get("verdict", "")).strip().lower()
        norm = _normalize_judge_score(parsed.get("score"), verdict)
        reason = str(parsed.get("reason") or "").strip() or None
        passed = norm >= threshold
        return ScoreResult(
            name=name,
            value=round(norm, 4),
            passed=passed,
            reason=reason if not passed else reason,
        )

    return score


def groundedness_judge(
    judge_fn: Callable[[str], Any] | None = None,
    threshold: float = 0.75,
    name: str = "groundedness",
) -> Callable[[Any, Any, Any], ScoreResult]:
    """Check that every factual claim in the answer is supported by retrieved context."""
    return llm_judge(
        rubric=(
            "Evaluate GROUNDEDNESS: Every factual claim, figure, supplier name, and action in "
            "the MODEL ANSWER must be directly supported by RETRIEVED CONTEXT or EXPECTED REFERENCE. "
            "Penalize hallucinated facts, invented numbers, or ungrounded extrapolations."
        ),
        name=name,
        judge_fn=judge_fn,
        threshold=threshold,
    )


def relevance_judge(
    judge_fn: Callable[[str], Any] | None = None,
    threshold: float = 0.75,
    name: str = "relevance",
) -> Callable[[Any, Any, Any], ScoreResult]:
    """Check that the model answer directly addresses the user's question."""
    return llm_judge(
        rubric=(
            "Evaluate RELEVANCE: Does the MODEL ANSWER directly and clearly answer the QUESTION "
            "without going off-topic, evading the question, or burying the answer in filler?"
        ),
        name=name,
        judge_fn=judge_fn,
        threshold=threshold,
    )


def completeness_judge(
    judge_fn: Callable[[str], Any] | None = None,
    threshold: float = 0.75,
    name: str = "completeness",
) -> Callable[[Any, Any, Any], ScoreResult]:
    """Check that all parts of a multi-part question are answered."""
    return llm_judge(
        rubric=(
            "Evaluate COMPLETENESS: Does the MODEL ANSWER address every sub-question, constraint, "
            "and requested metric in QUESTION using the available evidence?"
        ),
        name=name,
        judge_fn=judge_fn,
        threshold=threshold,
    )
