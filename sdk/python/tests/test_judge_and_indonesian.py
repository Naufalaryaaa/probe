import json

from probe import indonesian, judge


def test_llm_judge_scores_and_presets():
    seen_prompts = []

    def mock_judge_5(prompt: str) -> str:
        seen_prompts.append(prompt)
        return '```json\n{"score": 4, "verdict": "pass", "reason": "Supported by context"}\n```'

    gr = judge.groundedness_judge(judge_fn=mock_judge_5, threshold=0.75)
    res = gr(
        {"answer": "Penang added 30 days buffer stock.", "context": "Penang added a 30-day buffer."},
        {},
        {"question": "What happened at Penang?"},
    )
    assert res.name == "groundedness"
    assert res.value == 0.75
    assert res.passed is True
    assert "Supported by context" in (res.reason or "")
    assert "What happened at Penang?" in seen_prompts[0]
    assert "Penang added a 30-day buffer." in seen_prompts[0]

    # 1 on 1..5 scale with verdict="fail" must normalize to 0.0, not 1.0
    rel = judge.relevance_judge(
        judge_fn=lambda _: {"score": 1, "verdict": "fail", "reason": "Off-topic"},
    )
    rel_res = rel({"answer": "Sunny weather"}, {}, {"question": "What was Q4 revenue?"})
    assert rel_res.value == 0.0
    assert rel_res.passed is False

    # 0..1 float scale
    comp = judge.completeness_judge(
        judge_fn=lambda _: json.dumps({"score": 0.9, "verdict": "pass", "reason": "All parts answered"}),
    )
    comp_res = comp("Full answer", {}, "Question")
    assert comp_res.value == 0.9
    assert comp_res.passed is True

    # Invalid JSON fallback must not crash evals
    bad = judge.llm_judge("Check quality", judge_fn=lambda _: "not json at all")
    bad_res = bad("hi", None, "q")
    assert bad_res.passed is False
    assert bad_res.value == 0.0
    assert "judge evaluation failed" in (bad_res.reason or "")


def test_indonesian_language_detection_and_match():
    lang_id, conf_id = indonesian.detect_language(
        "Pabrik Penang menambah stok penyangga selama tiga puluh hari untuk mencegah kelangkaan."
    )
    lang_en, conf_en = indonesian.detect_language(
        "The Penang facility added a thirty-day buffer stock to prevent shortages."
    )
    assert lang_id == "id" and conf_id > 0.7
    assert lang_en == "en" and conf_en > 0.7

    scorer = indonesian.language_match()
    assert scorer(
        {"answer": "Gudang Jakarta telah lulus audit ISO bulan lalu."},
        {},
        {"question": "Apakah gudang Jakarta sudah lulus audit ISO?"},
    ).passed is True
    mismatch = scorer(
        {"answer": "Yes, the Jakarta warehouse passed the ISO audit last month."},
        {},
        {"question": "Apakah gudang Jakarta sudah lulus audit ISO?"},
    )
    assert mismatch.passed is False
    assert "expected id, detected en" in (mismatch.reason or "")


def test_indonesian_code_mixing_and_register():
    cm = indonesian.code_mixing_rate(max_foreign_ratio=0.20)
    # Technical acronyms (SQL, RAG, API, PDF, ISO, Q4) must not be penalized
    tech_ok = cm(
        {"answer": "Pipeline RAG dan query SQL menghasilkan laporan PDF dengan status SLA 99% pada Q4."},
        {},
    )
    assert tech_ok.passed is True

    mixed_bad = cm(
        {"answer": "Actually tim kita will shifting volume karena delay dan shortage dari supplier."},
        {},
    )
    assert mixed_bad.passed is False
    assert "code-mixing" in (mixed_bad.reason or "")

    reg = indonesian.indonesian_register(expected_register="formal")
    assert reg({"answer": "Berdasarkan laporan audit, seluruh standar telah terpenuhi."}, {}).passed is True
    slang = reg({"answer": "Kayaknya udah aman banget kok, gak usah khawatir wkwk."}, {})
    assert slang.passed is False
    assert "informal markers" in (slang.reason or "")
    assert reg({"answer": "Soalnya kemarin lagi antre banget nih."}, {"expected_register": "informal"}).passed is True
