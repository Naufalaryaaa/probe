"""Zero-dependency evaluation scorers for Probe."""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass
class ScoreResult:
    name: str
    value: float
    passed: bool
    reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "value": round(float(self.value), 4),
            "passed": bool(self.passed),
            "reason": self.reason,
        }


def _extract(obj: Any, field: str | None) -> Any:
    if field is None:
        return obj
    cur = obj
    for part in field.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        else:
            cur = getattr(cur, part, None)
    return cur


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def exact_match(
    field: str | None = None,
    expected_field: str | None = None,
    case_sensitive: bool = False,
    name: str = "exact_match",
) -> Callable[[Any, Any], ScoreResult]:
    """Check whether output (or a field of it) matches expected text."""

    def score(output: Any, expected: Any) -> ScoreResult:
        actual = _extract(output, field)
        if expected_field is not None:
            exp = _extract(expected, expected_field)
        elif field is not None and isinstance(expected, dict) and field in expected:
            exp = _extract(expected, field)
        else:
            exp = expected

        actual_txt = _as_text(actual).strip()
        exp_txt = _as_text(exp).strip()
        if not case_sensitive:
            ok = actual_txt.lower() == exp_txt.lower()
        else:
            ok = actual_txt == exp_txt

        return ScoreResult(
            name=name,
            value=1.0 if ok else 0.0,
            passed=ok,
            reason=None if ok else f"expected {exp_txt!r}, got {actual_txt!r}",
        )

    return score


def contains_keywords(
    output_field: str | None = "answer",
    expected_field: str | None = "expected_keywords",
    name: str = "contains_keywords",
) -> Callable[[Any, Any], ScoreResult]:
    """Score fractional keyword coverage (case-insensitive); passes when all match."""

    def score(output: Any, expected: Any) -> ScoreResult:
        if isinstance(output, dict) and output_field and output_field in output:
            text = _as_text(output[output_field])
        else:
            text = _as_text(output)
        lowered = text.lower()

        if isinstance(expected, dict) and expected_field:
            raw_kw = expected.get(expected_field, [])
        elif isinstance(expected, list):
            raw_kw = expected
        elif isinstance(expected, str):
            raw_kw = [expected]
        else:
            raw_kw = []

        keywords = [str(k) for k in raw_kw if str(k).strip()]
        if not keywords:
            return ScoreResult(name=name, value=1.0, passed=True, reason=None)

        missing = [kw for kw in keywords if kw.lower() not in lowered]
        hits = len(keywords) - len(missing)
        ratio = hits / len(keywords)
        return ScoreResult(
            name=name,
            value=round(ratio, 4),
            passed=len(missing) == 0,
            reason=f"missing keywords: {', '.join(missing)}" if missing else None,
        )

    return score


def regex_match(
    pattern: str | None = None,
    expected_field: str | None = "expected_regex",
    output_field: str | None = None,
    flags: int = re.IGNORECASE,
    name: str = "regex_match",
) -> Callable[[Any, Any], ScoreResult]:
    """Check whether output matches a regex pattern (explicit or from expected)."""

    def score(output: Any, expected: Any) -> ScoreResult:
        pat = pattern
        if pat is None:
            if isinstance(expected, dict) and expected_field:
                pat = expected.get(expected_field)
            elif isinstance(expected, str):
                pat = expected
        if not pat:
            return ScoreResult(name=name, value=1.0, passed=True, reason=None)

        if isinstance(output, dict) and output_field and output_field in output:
            text = _as_text(output[output_field])
        else:
            text = _as_text(output)

        ok = re.search(str(pat), text, flags) is not None
        return ScoreResult(
            name=name,
            value=1.0 if ok else 0.0,
            passed=ok,
            reason=None if ok else f"pattern {pat!r} not matched",
        )

    return score


_JSON_TYPE_MAP: dict[str, Any] = {
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
    "array": list,
    "object": dict,
}


def _strip_code_fence(text: str) -> str:
    stripped = text.strip()
    m = re.match(r"^```(?:json)?\s*(.*?)\s*```$", stripped, re.DOTALL | re.IGNORECASE)
    return m.group(1) if m else stripped


def _matches_type(val: Any, expected_type: Any) -> bool:
    if isinstance(expected_type, str):
        if expected_type == "integer":
            return isinstance(val, int) and not isinstance(val, bool)
        if expected_type == "number":
            return isinstance(val, (int, float)) and not isinstance(val, bool)
        py_type = _JSON_TYPE_MAP.get(expected_type)
        return isinstance(val, py_type) if py_type else True
    if expected_type is int:
        return isinstance(val, int) and not isinstance(val, bool)
    return isinstance(val, expected_type)


def json_schema_valid(
    required_keys: list[str] | None = None,
    field_types: dict[str, Any] | None = None,
    expected_schema_field: str | None = "expected_schema",
    name: str = "json_schema_valid",
) -> Callable[[Any, Any], ScoreResult]:
    """Validate that output parses as JSON and meets required keys and field types."""

    def score(output: Any, expected: Any) -> ScoreResult:
        parsed: Any = output
        if isinstance(output, str):
            try:
                parsed = json.loads(_strip_code_fence(output))
            except Exception as exc:  # noqa: BLE001
                return ScoreResult(name=name, value=0.0, passed=False, reason=f"invalid JSON: {exc}")

        if not isinstance(parsed, dict):
            return ScoreResult(name=name, value=0.0, passed=False, reason="output is not a JSON object")

        schema: dict[str, Any] = {}
        if isinstance(expected, dict):
            if expected_schema_field and isinstance(expected.get(expected_schema_field), dict):
                schema = expected[expected_schema_field]
            elif "required" in expected or "properties" in expected:
                schema = expected

        req = list(required_keys or schema.get("required", []))
        missing = [k for k in req if k not in parsed]
        if missing:
            return ScoreResult(
                name=name,
                value=0.0,
                passed=False,
                reason=f"missing required keys: {', '.join(missing)}",
            )

        type_checks: dict[str, Any] = {}
        for prop_name, prop_spec in (schema.get("properties") or {}).items():
            if isinstance(prop_spec, dict) and "type" in prop_spec:
                type_checks[prop_name] = prop_spec["type"]
        if field_types:
            type_checks.update(field_types)

        bad_types: list[str] = []
        for k, exp_t in type_checks.items():
            if k in parsed and not _matches_type(parsed[k], exp_t):
                bad_types.append(f"{k} (expected {exp_t})")
        if bad_types:
            return ScoreResult(
                name=name,
                value=0.0,
                passed=False,
                reason=f"type mismatch: {', '.join(bad_types)}",
            )

        return ScoreResult(name=name, value=1.0, passed=True, reason=None)

    return score


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / (na * nb)))


def _lexical_features(text: str) -> Counter[str]:
    clean = re.sub(r"[^\w\s]", " ", text.lower())
    words = clean.split()
    feats: Counter[str] = Counter(f"w:{w}" for w in words)
    joined = f" { ' '.join(words) } "
    for i in range(max(0, len(joined) - 2)):
        feats[f"g:{joined[i : i + 3]}"] += 1
    return feats


def _lexical_cosine(a: str, b: str) -> float:
    fa = _lexical_features(a)
    fb = _lexical_features(b)
    if not fa or not fb:
        return 0.0
    dot = sum(fa[k] * fb[k] for k in fa.keys() & fb.keys())
    na = math.sqrt(sum(v * v for v in fa.values()))
    nb = math.sqrt(sum(v * v for v in fb.values()))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / (na * nb)))


def embedding_similarity(
    embed_fn: Callable[[list[str]], list[list[float]]] | None = None,
    threshold: float = 0.75,
    output_field: str | None = "answer",
    expected_field: str | None = "expected_answer",
    name: str = "embedding_similarity",
) -> Callable[[Any, Any], ScoreResult]:
    """Cosine similarity using `embed_fn`, or deterministic lexical/trigram fallback."""

    def score(output: Any, expected: Any) -> ScoreResult:
        if isinstance(output, dict) and output_field and output_field in output:
            actual_txt = _as_text(output[output_field])
        else:
            actual_txt = _as_text(output)

        if isinstance(expected, dict) and expected_field and expected_field in expected:
            exp_txt = _as_text(expected[expected_field])
        else:
            exp_txt = _as_text(expected)

        if not exp_txt.strip():
            return ScoreResult(name=name, value=1.0, passed=True, reason=None)

        if embed_fn is not None:
            vectors = embed_fn([actual_txt, exp_txt])
            sim = _cosine(vectors[0], vectors[1])
        else:
            sim = _lexical_cosine(actual_txt, exp_txt)

        ok = sim >= threshold
        return ScoreResult(
            name=name,
            value=round(sim, 4),
            passed=ok,
            reason=None if ok else f"similarity {sim:.3f} < {threshold:.2f}",
        )

    return score
