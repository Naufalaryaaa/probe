"""Demo eval targets for testing `probe eval run --fail-under 0.85` locally or in CI."""

from __future__ import annotations

from typing import Any


def good_target(item_input: dict[str, Any]) -> dict[str, Any]:
    """High-quality Indonesian/English answers matching route, keywords, and formal register."""
    q = str(item_input.get("question", "")).lower()
    if "revenue per category" in q:
        return {
            "route": "sql_only",
            "answer": "Q4 2026 revenue by category: Electronics ($482,900) and Home Office ($291,400).",
        }
    if "monthly electronics" in q:
        return {
            "route": "sql_only",
            "answer": "Electronics revenue trend grew from 2026-11 ($164,200) to 2026-12 ($191,800).",
        }
    if "chipset" in q and ("what" in q or "corrective" in q):
        return {
            "route": "rag_only",
            "answer": "The Penang facility added a 30 days buffer stock and qualified a backup supplier.",
        }
    if "penang" in q or "kelangkaan" in q:
        return {
            "route": "rag_only",
            "answer": "Pabrik Penang menambah stok penyangga selama 30 hari serta bekerja sama dengan pemasok cadangan.",
        }
    if "customs" in q or "shenzhen" in q:
        return {
            "route": "rag_only",
            "answer": "The November customs clearance backlog was caused by a Shenzhen supplier.",
        }
    if "2026" in q and "exact revenue" in q:
        return {
            "route": "hybrid",
            "answer": "Electronics revenue dipped to 2725 in November due to Shenzhen customs clearance delays.",
        }
    if "jakarta" in q:
        return {
            "route": "sql_only",
            "answer": "Rata-rata nilai pesanan di Jakarta pada Q4 2026 tercatat sebesar Rp1450000.",
        }
    return {
        "route": "rag_only",
        "answer": "Berdasarkan dokumen perusahaan, seluruh standar operasional telah terpenuhi.",
    }


def degraded_target(item_input: dict[str, Any]) -> dict[str, Any]:
    """Simulated prompt regression: wrong routes, English reply to Indonesian query, and casual slang."""
    q = str(item_input.get("question", "")).lower()
    if "kelangkaan" in q or "jakarta" in q:
        return {
            "route": "rag_only",
            "answer": "Kayaknya udah aman banget kok, gak usah khawatir soal stok atau ordernya wkwk.",
        }
    if "exact revenue" in q:
        return {
            "route": "rag_only",
            "answer": "Actually revenue dropped because shipment delay dari supplier.",
        }
    return {
        "route": "rag_only",
        "answer": "Sorry, I do not have the exact details right now.",
    }
