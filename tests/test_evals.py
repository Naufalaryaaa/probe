import http.server
import json
import threading

import probe
from probe import _tracing, scorers


class MemoryExporter:
    def __init__(self):
        self.spans = []

    def export(self, span):
        self.spans.append(span)

    def flush(self):
        pass


def test_builtin_scorers():
    em = scorers.exact_match(field="route", expected_field="expected_route")
    assert em({"route": "RAG_ONLY"}, {"expected_route": "rag_only"}).passed is True
    assert em({"route": "sql_only"}, {"expected_route": "rag_only"}).passed is False

    kw = scorers.contains_keywords()
    r_ok = kw({"answer": "Penang added 30 days stock"}, {"expected_keywords": ["Penang", "30 days"]})
    r_half = kw({"answer": "Penang only"}, {"expected_keywords": ["Penang", "30 days"]})
    assert r_ok.passed is True and r_ok.value == 1.0
    assert r_half.passed is False and r_half.value == 0.5

    rx = scorers.regex_match(pattern=r"Rp\s?\d+")
    assert rx("Total Rp150000", None).passed is True
    assert rx("No amount", None).passed is False

    js = scorers.json_schema_valid(required_keys=["route", "confidence"], field_types={"confidence": "number"})
    assert js('```json\n{"route": "rag", "confidence": 0.9}\n```', None).passed is True
    assert js('{"route": "rag", "confidence": true}', None).passed is False
    assert js("not json", None).passed is False

    sim_fb = scorers.embedding_similarity(threshold=0.5)
    assert sim_fb({"answer": "Pabrik Penang menambah stok"}, {"expected_answer": "Pabrik Penang menambah stok"}).passed is True
    assert sim_fb({"answer": "Cuaca cerah"}, {"expected_answer": "Laporan keuangan Q4"}).passed is False

    sim_custom = scorers.embedding_similarity(
        embed_fn=lambda texts: [[1.0, 0.0], [1.0, 0.0]] if texts[0] == texts[1] else [[1.0, 0.0], [0.0, 1.0]],
        threshold=0.8,
    )
    assert sim_custom({"answer": "same"}, {"expected_answer": "same"}).value == 1.0
    assert sim_custom({"answer": "a"}, {"expected_answer": "b"}).passed is False


def test_sync_evaluate_and_exception_capture():
    exp = MemoryExporter()
    _tracing.configure(exp, project="eval-test")
    try:

        @probe.trace(kind="llm", name="inner_llm")
        def call_llm(q: str) -> str:
            return "Penang" if "chipset" in q else "Shenzhen"

        def target(inp):
            if inp["question"] == "explode":
                raise RuntimeError("boom")
            return {"answer": call_llm(inp["question"])}

        items = [
            {"external_id": "c1", "input": {"question": "chipset"}, "expected": {"expected_keywords": ["Penang"]}},
            {"external_id": "c2", "input": {"question": "explode"}, "expected": {"expected_keywords": ["anything"]}},
        ]
        summary = probe.evaluate(
            dataset=items,
            target=target,
            scorers=[scorers.contains_keywords()],
            name="local-sync",
            upload=False,
        )
        assert summary.item_count == 2
        assert summary.passed_count == 1
        assert summary.error_count == 1
        assert summary.pass_rate == 0.5
        assert summary.results[0]["trace_id"] is not None
        assert summary.results[1]["status"] == "error"

        # Nested inner_llm span shares trace_id with the eval root span for case c1.
        eval_spans = [s for s in exp.spans if s["name"] == "eval.local-sync"]
        inner_spans = [s for s in exp.spans if s["name"] == "inner_llm"]
        assert len(eval_spans) == 2 and len(inner_spans) == 1
        assert inner_spans[0]["trace_id"] == eval_spans[0]["trace_id"]
        assert inner_spans[0]["parent_id"] == eval_spans[0]["span_id"]
    finally:
        _tracing.configure(None)


async def test_async_aevaluate_and_http_upload():
    requests_seen = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            if self.path == "/v1/datasets/demo-ds":
                body = json.dumps(
                    {
                        "dataset": {"dataset_id": "ds_1", "name": "demo-ds"},
                        "items": [
                            {
                                "item_id": "item_1",
                                "external_id": "q1",
                                "input": {"question": "chipset?"},
                                "expected": {"expected_keywords": ["Penang"]},
                            }
                        ],
                    }
                ).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(404)
            self.end_headers()

        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode()
            requests_seen.append((self.path, self.headers.get("Authorization"), json.loads(raw)))
            if self.path == "/v1/experiments":
                resp = {"experiment_id": "exp_srv_1", "name": "async-run"}
                code = 201
            elif self.path == "/v1/experiments/exp_srv_1/results":
                resp = {"accepted": 1}
                code = 202
            else:
                resp = {"accepted": 1}
                code = 202
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(resp).encode())

        def log_message(self, *args):
            return None

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        async def async_target(inp):
            return {"answer": f"Penang buffer for {inp['question']}", "cost_usd": 0.0001}

        summary = await probe.aevaluate(
            dataset="demo-ds",
            target=async_target,
            scorers=[scorers.contains_keywords()],
            name="async-run",
            model="gemini-2.5-flash",
            prompt_version="v2",
            upload=True,
            endpoint=f"http://127.0.0.1:{port}",
            api_key="secret-k",
        )
        assert summary.experiment_id == "exp_srv_1"
        assert summary.passed_count == 1
        assert summary.total_cost_usd == 0.0001
        paths = [p for p, _, _ in requests_seen]
        assert "/v1/experiments" in paths
        assert "/v1/experiments/exp_srv_1/results" in paths
        assert all(auth == "Bearer secret-k" for _, auth, _ in requests_seen)
    finally:
        server.shutdown()
        server.server_close()
