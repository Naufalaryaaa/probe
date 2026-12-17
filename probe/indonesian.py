"""Indonesian-specific evaluation scorers (language match, code-mixing, register)."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from typing import Any

from probe.scorers import ScoreResult, _as_text

_ID_FUNCTION_WORDS = {
    "yang", "dan", "di", "ke", "dari", "untuk", "dengan", "pada", "ini", "itu",
    "adalah", "merupakan", "tidak", "bukan", "sudah", "telah", "akan", "dapat",
    "bisa", "harus", "oleh", "karena", "sehingga", "jika", "apabila", "agar",
    "supaya", "dalam", "atas", "sebagai", "atau", "juga", "hanya", "serta",
    "bahwa", "masih", "belum", "ada", "terdapat", "lebih", "sangat", "paling",
    "banyak", "beberapa", "seluruh", "semua", "setiap", "berapa", "apa", "siapa",
    "bagaimana", "mengapa", "kenapa", "kapan", "mana", "apakah", "pabrik",
    "gudang", "stok", "pelanggan", "perusahaan", "laporan", "bulan", "tahun",
    "hari", "rata", "nilai", "pesanan", "tingkat", "pemasok", "pengiriman",
    "biaya", "harga", "penjualan", "pendapatan", "jumlah", "hasil", "dokumen",
    "ringkas", "jelaskan", "bandingkan", "tampilkan", "langkah", "rencana",
    "kuartal", "rupiah", "juta", "ribu", "persen", "sebesar", "sekitar",
    "hingga", "sampai", "antara", "sesuai", "terkait", "terhadap", "melalui",
    "secara", "namun", "tetapi", "sedangkan", "lalu", "kemudian", "maka",
    "yaitu", "yakni", "maupun", "penyangga", "kelangkaan", "keterlambatan",
    "penurunan", "kenaikan", "kebijakan", "penyimpanan", "layanan", "keamanan",
    "pengembalian", "retur", "audit", "lulus", "catatan", "masalah", "solusi",
    "tolong", "mengalami", "menambah", "mencatat", "menunjukkan", "memenuhi",
}

_EN_FUNCTION_WORDS = {
    "the", "is", "are", "was", "were", "be", "been", "being", "have", "has",
    "had", "do", "does", "did", "will", "would", "could", "should", "can",
    "may", "might", "must", "shall", "of", "to", "in", "for", "on", "with",
    "at", "by", "from", "about", "into", "through", "during", "before",
    "after", "above", "below", "between", "under", "over", "again", "then",
    "here", "there", "when", "where", "why", "how", "all", "any", "both",
    "each", "few", "more", "most", "other", "some", "such", "no", "nor",
    "not", "only", "own", "same", "so", "than", "too", "very", "and", "but",
    "or", "if", "because", "as", "until", "while", "what", "which", "who",
    "whom", "this", "that", "these", "those", "they", "them", "their", "we",
    "our", "you", "your", "it", "its", "an", "across", "per", "total",
    "average", "monthly", "revenue", "category", "supplier", "caused",
    "shortage", "prevent", "actions", "taken", "summarize", "show", "compare",
    "following", "due", "reached", "grew", "dropped", "recorded", "buffer",
    "stock", "plant", "customs", "clearance", "backlog", "delayed",
}

_ID_LOANWORDS_AND_SHARED = {
    "data", "total", "status", "audit", "stok", "produk", "model", "sistem",
    "format", "valid", "minimal", "maksimal", "normal", "standar", "kategori",
    "dokumen", "tabel", "grup", "margin", "promosi", "tarif", "evaluasi",
    "analisis", "risiko", "kualitas", "kapasitas", "periode", "volume",
    "konektor", "komponen", "elektronik", "enterprise", "anonim", "minor",
    "buffer", "cold", "storage", "report", "promo",
}

_ALLOWED_TECH_ACRONYMS = {
    "sql", "rag", "api", "pdf", "csv", "json", "llm", "usd", "idr", "kpi",
    "sla", "iso", "qris", "ai", "ml", "db", "ci", "pr", "q1", "q2", "q3",
    "q4", "id", "en", "ok", "p1", "p50", "p95", "p99", "hs", "rp", "pt",
    "cv", "tbk", "b2b", "b2c", "saas", "ops", "sku", "gtfs", "bmkg", "usb",
    "pro", "dock", "insightdock", "probe", "gemini", "postgres", "pgvector",
    "electronics", "home", "office", "jakarta", "surabaya", "batam",
    "penang", "shenzhen", "malaysia", "indonesia", "asia",
}

_ENGLISH_MIX_WORDS = {
    "the", "is", "are", "was", "were", "have", "has", "had", "will", "would",
    "should", "could", "can", "because", "actually", "basically", "already",
    "really", "very", "much", "many", "with", "from", "for", "need", "want",
    "make", "check", "update", "revenue", "growth", "increase", "decrease",
    "delay", "delays", "shortage", "supplier", "warehouse", "customer",
    "customers", "team", "issue", "issues", "problem", "solution", "summary",
    "result", "results", "performance", "process", "implementation", "strategy",
    "timeline", "inventory", "shipment", "backlog", "clearance", "discount",
    "order", "orders", "sales", "profit", "cost", "price", "feedback",
    "request", "response", "meeting", "review", "plan", "action", "actions",
    "step", "steps", "next", "please", "sorry", "thanks", "maybe", "probably",
    "definitely", "overall", "however", "therefore", "although", "while",
    "since", "during", "before", "after", "between", "across", "within",
    "without", "about", "under", "over", "into", "through", "based", "using",
    "showing", "following", "caused", "added", "reached", "dropped", "grew",
    "stored", "handled", "managed", "supported", "improved", "failed",
    "blocked", "missing", "invalid", "so", "soalnya", "which", "that", "this",
    "and", "but", "not", "or", "if", "when", "where", "why", "how", "more",
    "less", "high", "low", "better", "worse", "best", "worst", "new", "old",
    "just", "only", "still", "already", "also", "then", "now", "here",
    "there", "they", "their", "we", "our", "you", "your", "it", "its",
    "shifting", "cut", "dependency", "facility", "facilities", "vendor",
    "diversification", "compliance", "policy", "retention", "encrypted",
} - _ID_LOANWORDS_AND_SHARED

_UNAMBIGUOUS_INFORMAL_MARKERS = {
    "gue", "gw", "gua", "loe", "lu", "lo", "gak", "ga", "nggak", "gk", "gpp",
    "ngak", "gakpapa", "banget", "bgt", "dong", "nih", "sih", "kok", "aja",
    "ajah", "udah", "udh", "belom", "blm", "gimana", "gmn", "knp", "bikin",
    "emang", "emg", "gitu", "kayaknya", "wkwk", "wkwkwk", "haha", "btw",
    "fyi", "yaudah", "deh", "tuh", "ntar", "bentar", "guys", "bro", "sis",
    "cmiiw", "tbh", "asap", "lol", "sip", "mantap", "cuy", "ngab", "mager",
    "gabut", "baper", "kepo", "duit", "cuan", "ngerti", "ngomong", "nanya",
    "soalnya", "makanya", "pokoknya", "intinya", "biar", "nyambung",
}


def _tokenize_words(text: str) -> list[str]:
    return re.findall(r"[a-zA-ZÀ-ÿ]+", text.lower())


def _extract_text(obj: Any, field: str | None) -> str:
    if isinstance(obj, dict) and field and field in obj:
        return _as_text(obj[field])
    return _as_text(obj)


def detect_language(text: str) -> tuple[str, float]:
    """Detect whether `text` is Indonesian ('id'), English ('en'), or 'unknown'."""
    tokens = _tokenize_words(text)
    if not tokens:
        return "unknown", 0.0

    id_hits = 0.0
    en_hits = 0.0

    for tok in tokens:
        if tok in _ID_FUNCTION_WORDS:
            id_hits += 1.5
        elif tok in _EN_FUNCTION_WORDS:
            en_hits += 1.5
        elif len(tok) >= 6:
            if tok.startswith(("meng", "meny", "ter", "ber", "mem", "men")) and not tok.endswith(
                ("ing", "tion", "ment", "ness", "able", "ed")
            ):
                id_hits += 0.6
            elif tok.endswith(("nya", "kan")):
                id_hits += 0.6

    total_signal = id_hits + en_hits
    if total_signal < 1.0:
        return "unknown", 0.0

    if id_hits > en_hits:
        return "id", round(id_hits / total_signal, 3)
    if en_hits > id_hits:
        return "en", round(en_hits / total_signal, 3)
    return "unknown", 0.5


def _normalize_lang_tag(val: Any) -> str | None:
    if not val:
        return None
    s = str(val).strip().lower()
    if s in {"id", "ind", "indonesian", "bahasa", "bahasa indonesia"}:
        return "id"
    if s in {"en", "eng", "english"}:
        return "en"
    return None


def language_match(
    output_field: str | None = "answer",
    question_field: str | None = "question",
    expected_lang_field: str | None = "expected_language",
    name: str = "id_language_match",
) -> Callable[[Any, Any, Any], ScoreResult]:
    """Check that the answer language matches the question (or expected language)."""

    def score(output: Any, expected: Any, item_input: Any = None) -> ScoreResult:
        answer_txt = _extract_text(output, output_field)
        if not answer_txt.strip():
            return ScoreResult(name=name, value=0.0, passed=False, reason="empty answer")

        exp_lang = None
        if isinstance(expected, dict) and expected_lang_field:
            exp_lang = _normalize_lang_tag(expected.get(expected_lang_field))

        if exp_lang is None:
            q_txt = _extract_text(item_input, question_field)
            if not q_txt and isinstance(expected, dict) and question_field in expected:
                q_txt = _as_text(expected.get(question_field))
            exp_lang, _ = detect_language(q_txt)

        ans_lang, conf = detect_language(answer_txt)
        if exp_lang == "unknown" or ans_lang == "unknown":
            return ScoreResult(name=name, value=1.0, passed=True, reason=None)

        ok = ans_lang == exp_lang
        return ScoreResult(
            name=name,
            value=1.0 if ok else 0.0,
            passed=ok,
            reason=None if ok else f"expected {exp_lang}, detected {ans_lang} (conf {conf:.2f})",
        )

    return score


def code_mixing_rate(
    max_foreign_ratio: float = 0.20,
    target_lang: str = "auto",
    output_field: str | None = "answer",
    allowed_terms: Iterable[str] | None = None,
    name: str = "id_code_mixing",
) -> Callable[[Any, Any, Any], ScoreResult]:
    """Measure foreign/English code-mixing inside Indonesian text.

    When `target_lang="auto"` (default), questions clearly written in English are
    exempted; Indonesian questions and standalone checks enforce `max_foreign_ratio`.
    Standard tech/domain acronyms (`SQL`, `RAG`, `API`, `PDF`, `KPI`, `SLA`, etc.)
    and Indonesian loanwords are excluded.
    """
    extra_allowed = {t.strip().lower() for t in (allowed_terms or []) if t.strip()}

    def score(output: Any, expected: Any, item_input: Any = None) -> ScoreResult:
        resolved_target = target_lang
        if resolved_target == "auto":
            exp_lang = (
                _normalize_lang_tag(expected.get("expected_language"))
                if isinstance(expected, dict)
                else None
            )
            if exp_lang:
                resolved_target = exp_lang
            elif item_input is not None:
                q_txt = _extract_text(item_input, "question")
                q_lang, _ = detect_language(q_txt)
                resolved_target = "en" if q_lang == "en" else "id"
            else:
                resolved_target = "id"

        if resolved_target != "id":
            return ScoreResult(name=name, value=1.0, passed=True, reason=None)

        text = _extract_text(output, output_field)
        tokens = _tokenize_words(text)
        if not tokens:
            return ScoreResult(name=name, value=1.0, passed=True, reason=None)

        item_allowed = set(extra_allowed)
        if isinstance(expected, dict) and isinstance(expected.get("allowed_terms"), list):
            item_allowed.update(str(t).strip().lower() for t in expected["allowed_terms"])

        exempt = _ALLOWED_TECH_ACRONYMS | _ID_LOANWORDS_AND_SHARED | item_allowed
        eligible = [t for t in tokens if t not in exempt and len(t) >= 2]
        if not eligible:
            return ScoreResult(name=name, value=1.0, passed=True, reason=None)

        foreign_hits = [t for t in eligible if t in _ENGLISH_MIX_WORDS]
        ratio = len(foreign_hits) / len(eligible)
        value = round(max(0.0, 1.0 - ratio), 4)
        ok = ratio <= max_foreign_ratio

        sample_words = ", ".join(dict.fromkeys(foreign_hits[:6]))
        reason = (
            None
            if ok
            else f"code-mixing {ratio:.1%} ({sample_words}) exceeds {max_foreign_ratio:.0%}"
        )
        return ScoreResult(name=name, value=value, passed=ok, reason=reason)

    return score


def indonesian_register(
    expected_register: str = "formal",
    expected_field: str | None = "expected_register",
    output_field: str | None = "answer",
    name: str = "id_register",
) -> Callable[[Any, Any, Any], ScoreResult]:
    """Validate formal (baku) vs informal (santai/gaul) Indonesian register."""

    def score(output: Any, expected: Any, item_input: Any = None) -> ScoreResult:
        del item_input
        text = _extract_text(output, output_field)
        tokens = _tokenize_words(text)
        if not tokens:
            return ScoreResult(name=name, value=0.0, passed=False, reason="empty answer")

        target_reg = expected_register.strip().lower()
        if isinstance(expected, dict) and expected_field and expected.get(expected_field):
            target_reg = str(expected[expected_field]).strip().lower()

        informal_hits = list(
            dict.fromkeys(t for t in tokens if t in _UNAMBIGUOUS_INFORMAL_MARKERS)
        )

        if target_reg == "informal":
            ok = len(informal_hits) >= 1
            return ScoreResult(
                name=name,
                value=1.0 if ok else 0.0,
                passed=ok,
                reason=None if ok else "expected informal register markers, found formal phrasing",
            )

        ok = len(informal_hits) == 0
        val = 1.0 if ok else round(max(0.0, 1.0 - 0.35 * len(informal_hits)), 4)
        return ScoreResult(
            name=name,
            value=val,
            passed=ok,
            reason=(
                None
                if ok
                else f"informal markers in formal answer: {', '.join(informal_hits[:6])}"
            ),
        )

    return score
