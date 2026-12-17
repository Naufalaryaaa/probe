import os
import time

os.environ["DATABASE_URL"] = "sqlite:///./test_probe.db"
os.environ["PROBE_API_KEY"] = "test-key"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from probe_server.db import Base, engine, normalize_database_url  # noqa: E402
from probe_server.main import app  # noqa: E402

AUTH = {"Authorization": "Bearer test-key"}


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:
        yield c
    engine.dispose()


def span(span_id, parent_id=None, trace_id="t1", **kw):
    base = {
        "trace_id": trace_id,
        "span_id": span_id,
        "parent_id": parent_id,
        "project": "demo",
        "name": span_id,
        "start_ms": 1000,
        "end_ms": 1500,
    }
    return base | kw


def test_rejects_bad_key(client):
    assert client.post("/v1/spans", json={"spans": []}).status_code == 401
    assert client.get("/v1/traces", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_ingest_list_and_detail(client):
    batch = [
        span("root", kind="chain", end_ms=2000),
        span(
            "llm",
            parent_id="root",
            kind="llm",
            start_ms=1200,
            attributes={"llm.prompt_tokens": 100, "llm.completion_tokens": 20, "llm.cost_usd": 0.002},
        ),
        span("tool", parent_id="root", kind="tool", start_ms=1100, status="error", error="boom"),
    ]
    r = client.post("/v1/spans", json={"spans": batch}, headers=AUTH)
    assert r.status_code == 202 and r.json() == {"accepted": 3}

    traces = client.get("/v1/traces?project=demo", headers=AUTH).json()
    assert len(traces) == 1
    t = traces[0]
    assert t["name"] == "root"
    assert t["duration_ms"] == 1000
    assert t["status"] == "error"
    assert t["error_message"] == "boom"
    assert (t["span_count"], t["llm_calls"], t["prompt_tokens"], t["cost_usd"]) == (3, 1, 100, 0.002)

    detail = client.get("/v1/traces/t1", headers=AUTH).json()
    assert [s["span_id"] for s in detail["spans"]] == ["root", "tool", "llm"]
    assert client.get("/v1/traces/missing", headers=AUTH).status_code == 404


def test_ingest_is_idempotent(client):
    payload = {"spans": [span("root")]}
    client.post("/v1/spans", json=payload, headers=AUTH)
    client.post("/v1/spans", json=payload, headers=AUTH)
    assert client.get("/v1/traces/t1", headers=AUTH).json()["summary"]["span_count"] == 1


def test_ingest_batch_dedup_and_update(client):
    dup_batch = {
        "spans": [
            span("root", name="first-name", status="ok"),
            span("root", name="updated-name", status="error", error="later-wins"),
        ]
    }
    r1 = client.post("/v1/spans", json=dup_batch, headers=AUTH)
    assert r1.status_code == 202 and r1.json() == {"accepted": 2}
    detail = client.get("/v1/traces/t1", headers=AUTH).json()
    assert detail["summary"]["span_count"] == 1
    assert detail["spans"][0]["name"] == "updated-name"
    assert detail["spans"][0]["status"] == "error"

    r2 = client.post(
        "/v1/spans",
        json={"spans": [span("root", name="second-request-name", status="ok", error=None)]},
        headers=AUTH,
    )
    assert r2.status_code == 202
    detail2 = client.get("/v1/traces/t1", headers=AUTH).json()
    assert detail2["summary"]["span_count"] == 1
    assert detail2["spans"][0]["name"] == "second-request-name"
    assert detail2["spans"][0]["status"] == "ok"


def test_validation_rejects_unknown_kind(client):
    r = client.post("/v1/spans", json={"spans": [span("x", kind="weird")]}, headers=AUTH)
    assert r.status_code == 422


def test_trace_filters_status_and_search(client):
    now = int(time.time() * 1000)
    batch = [
        span("ok_root", trace_id="t_ok", project="insightdock", name="insightdock.stream_answer", start_ms=now - 2000, end_ms=now - 1500),
        span("ok_llm", parent_id="ok_root", trace_id="t_ok", project="insightdock", name="gemini.stream_text", kind="llm", start_ms=now - 1900, end_ms=now - 1600),
        span("err_root", trace_id="t_err", project="insightdock", name="insightdock.stream_answer", start_ms=now - 1000, end_ms=now - 200),
        span("err_tool", parent_id="err_root", trace_id="t_err", project="insightdock", name="sql_agent.run_text_to_sql", kind="tool", status="error", error="SQL guardrail blocked", start_ms=now - 900, end_ms=now - 300),
    ]
    client.post("/v1/spans", json={"spans": batch}, headers=AUTH)

    err_traces = client.get("/v1/traces?status=error", headers=AUTH).json()
    assert [t["trace_id"] for t in err_traces] == ["t_err"]

    ok_traces = client.get("/v1/traces?status=ok", headers=AUTH).json()
    assert [t["trace_id"] for t in ok_traces] == ["t_ok"]

    sql_search = client.get("/v1/traces?q=run_text_to_sql", headers=AUTH).json()
    assert [t["trace_id"] for t in sql_search] == ["t_err"]

    id_search = client.get("/v1/traces?q=t_ok", headers=AUTH).json()
    assert [t["trace_id"] for t in id_search] == ["t_ok"]


def test_overview_aggregations(client):
    now = int(time.time() * 1000)
    day_ms = 86_400_000
    batch = [
        span(
            "s1",
            trace_id="tr1",
            project="insightdock",
            name="insightdock.stream_answer",
            kind="chain",
            start_ms=now - day_ms,
            end_ms=now - day_ms + 400,
            attributes={"route": "rag_only"},
        ),
        span(
            "s1_llm",
            parent_id="s1",
            trace_id="tr1",
            project="insightdock",
            name="gemini.stream_text",
            kind="llm",
            start_ms=now - day_ms + 50,
            end_ms=now - day_ms + 380,
            attributes={
                "llm.model": "gemini-2.5-flash",
                "llm.prompt_tokens": 500,
                "llm.completion_tokens": 100,
                "llm.cost_usd": 0.000135,
            },
        ),
        span(
            "s2",
            trace_id="tr2",
            project="insightdock",
            name="insightdock.stream_answer",
            kind="chain",
            start_ms=now - 5000,
            end_ms=now - 4000,
            status="error",
            error="Rate limit",
        ),
        span(
            "s3",
            trace_id="tr3",
            project="quickstart",
            name="answer_question",
            kind="chain",
            start_ms=now - 3000,
            end_ms=now - 2800,
        ),
    ]
    client.post("/v1/spans", json={"spans": batch}, headers=AUTH)

    all_overview = client.get("/v1/overview?days=14", headers=AUTH).json()
    assert all_overview["projects"] == ["insightdock", "quickstart"]
    assert all_overview["totals"]["traces"] == 3
    assert all_overview["totals"]["error_traces"] == 1
    assert all_overview["totals"]["llm_calls"] == 1
    assert all_overview["totals"]["p50_latency_ms"] == 400
    assert all_overview["totals"]["p95_latency_ms"] >= 400
    assert all_overview["models"] == [
        {"model": "gemini-2.5-flash", "calls": 1, "tokens": 600, "cost_usd": 0.000135}
    ]
    assert len(all_overview["timeseries"]) >= 1

    filtered = client.get("/v1/overview?project=insightdock&days=14", headers=AUTH).json()
    assert filtered["totals"]["traces"] == 2
    assert filtered["projects"] == ["insightdock", "quickstart"]


def test_public_demo_mode(client, monkeypatch):
    monkeypatch.setenv("PROBE_PUBLIC_DEMO", "false")
    assert client.get("/v1/config").json()["public_demo"] is False
    assert client.get("/v1/traces").status_code == 401
    assert client.get("/v1/overview").status_code == 401

    client.post("/v1/spans", json={"spans": [span("root")]}, headers=AUTH)

    monkeypatch.setenv("PROBE_PUBLIC_DEMO", "true")
    assert client.get("/v1/config").json()["public_demo"] is True
    assert client.get("/v1/traces").status_code == 200
    assert client.get("/v1/traces/t1").status_code == 200
    assert client.get("/v1/overview").status_code == 200
    # Bad credentials must still fail, and write endpoints always require auth.
    assert client.get("/v1/traces", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.post("/v1/spans", json={"spans": []}).status_code == 401


def test_normalize_database_url():
    assert normalize_database_url("postgres://u:p@host:5432/db") == "postgresql+psycopg://u:p@host:5432/db"
    assert normalize_database_url("postgresql://u:p@host/db?sslmode=require") == "postgresql+psycopg://u:p@host/db?sslmode=require"
    assert normalize_database_url("postgresql+psycopg://u:p@host/db") == "postgresql+psycopg://u:p@host/db"
    assert normalize_database_url("sqlite:///./probe.db") == "sqlite:///./probe.db"
