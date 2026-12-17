import json
from pathlib import Path

from probe import cli


def test_cli_eval_run_pass_and_fail_under(tmp_path: Path, monkeypatch):
    # Write a small module with passing and failing targets into tmp_path
    mod_file = tmp_path / "cli_sample_target.py"
    mod_file.write_text(
        "def good(inp):\n"
        "    q = inp['question'].lower()\n"
        "    if 'penang' in q:\n"
        "        return {'route': 'rag_only', 'answer': 'Pabrik Penang menambah stok penyangga 30 hari.'}\n"
        "    return {'route': 'sql_only', 'answer': 'Electronics dan Home Office tercatat di Q4.'}\n\n"
        "def bad(inp):\n"
        "    return {'route': 'rag_only', 'answer': 'Kayaknya udah aman banget kok wkwk.'}\n",
        encoding="utf-8",
    )

    # InsightDock golden_cases.json format
    ds_file = tmp_path / "golden_cases.json"
    ds_file.write_text(
        json.dumps(
            [
                {
                    "id": "rag-id-1",
                    "question": "Apa langkah pabrik Penang?",
                    "expected_route": "rag_only",
                    "expected_keywords": ["Penang", "30 hari"],
                },
                {
                    "id": "sql-1",
                    "question": "Berapa total pendapatan per kategori?",
                    "expected_route": "sql_only",
                    "expected_keywords": ["Electronics", "Home Office"],
                },
            ]
        ),
        encoding="utf-8",
    )

    monkeypatch.chdir(tmp_path)
    md_out = tmp_path / "report.md"
    json_out = tmp_path / "report.json"

    rc_pass = cli.main(
        [
            "eval",
            "run",
            "--dataset",
            str(ds_file),
            "--target",
            "cli_sample_target:good",
            "--scorers",
            "route_match,contains_keywords,id_language_match,id_register",
            "--fail-under",
            "0.85",
            "--name",
            "pr-pass-check",
            "--no-upload",
            "--markdown-out",
            str(md_out),
            "--json-out",
            str(json_out),
        ]
    )
    assert rc_pass == 0
    md_text = md_out.read_text(encoding="utf-8")
    assert "<!-- probe-eval-gate -->" in md_text
    assert "PASSED" in md_text
    parsed_json = json.loads(json_out.read_text(encoding="utf-8"))
    assert parsed_json["passed_gate"] is True
    assert parsed_json["summary"]["passed_count"] == 2

    md_fail = tmp_path / "fail_report.md"
    rc_fail = cli.main(
        [
            "eval",
            "run",
            "--dataset",
            str(ds_file),
            "--target",
            "cli_sample_target:bad",
            "--scorers",
            "route_match,contains_keywords,id_register",
            "--fail-under",
            "0.85",
            "--name",
            "pr-fail-check",
            "--no-upload",
            "--markdown-out",
            str(md_fail),
        ]
    )
    assert rc_fail == 1
    fail_text = md_fail.read_text(encoding="utf-8")
    assert "FAILED" in fail_text
    assert "Failed Cases" in fail_text
