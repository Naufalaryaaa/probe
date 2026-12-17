import os

os.environ["DATABASE_URL"] = "sqlite:///./test_probe.db"
os.environ["PROBE_API_KEY"] = "test-key"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from probe_server.db import Base, engine  # noqa: E402
from probe_server.main import app  # noqa: E402

AUTH = {"Authorization": "Bearer test-key"}


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:
        yield c
    engine.dispose()


def test_dataset_upsert_and_lookup(client):
    payload = {
        "name": "golden-qa",
        "project": "insightdock",
        "description": "Core QA test cases",
        "items": [
            {
                "external_id": "sql-01",
                "input": {"question": "Total revenue?"},
                "expected": {"expected_route": "sql_only", "expected_keywords": ["Electronics"]},
            },
            {
                "external_id": "rag-01",
                "input": {"question": "Chipset fix?"},
                "expected": {"expected_route": "rag_only", "expected_keywords": ["Penang"]},
            },
        ],
    }
    res = client.post("/v1/datasets", json=payload, headers=AUTH)
    assert res.status_code == 201
    ds_id = res.json()["dataset"]["dataset_id"]
    assert res.json()["dataset"]["item_count"] == 2

    # Idempotent upsert by name + external_id
    res2 = client.post("/v1/datasets", json=payload, headers=AUTH)
    assert res2.status_code == 201
    assert res2.json()["dataset"]["dataset_id"] == ds_id
    assert res2.json()["dataset"]["item_count"] == 2

    listed = client.get("/v1/datasets?project=insightdock", headers=AUTH).json()
    assert len(listed) == 1 and listed[0]["name"] == "golden-qa"

    by_name = client.get("/v1/datasets/golden-qa", headers=AUTH)
    by_id = client.get(f"/v1/datasets/{ds_id}", headers=AUTH)
    assert by_name.status_code == 200 and by_id.status_code == 200
    assert len(by_name.json()["items"]) == 2
    assert client.get("/v1/datasets/missing-ds", headers=AUTH).status_code == 404


def test_experiment_results_and_compare(client):
    ds_resp = client.post(
        "/v1/datasets",
        json={
            "name": "insightdock-golden",
            "project": "insightdock",
            "items": [
                {"item_id": "i1", "external_id": "sql-01", "input": {"question": "Q1"}, "expected": {"route": "sql_only"}},
                {"item_id": "i2", "external_id": "rag-01", "input": {"question": "Q2"}, "expected": {"route": "rag_only"}},
                {"item_id": "i3", "external_id": "hyb-01", "input": {"question": "Q3"}, "expected": {"route": "hybrid"}},
            ],
        },
        headers=AUTH,
    ).json()
    ds_id = ds_resp["dataset"]["dataset_id"]

    exp1 = client.post(
        "/v1/experiments",
        json={
            "experiment_id": "exp-v1",
            "dataset_id": ds_id,
            "name": "prompt-v1",
            "model": "gemini-3.5-flash-lite",
            "prompt_version": "v1",
        },
        headers=AUTH,
    )
    assert exp1.status_code == 201

    exp2 = client.post(
        "/v1/experiments",
        json={
            "experiment_id": "exp-v2",
            "dataset_name": "insightdock-golden",
            "name": "prompt-v2",
            "model": "gemini-2.5-flash",
            "prompt_version": "v2",
        },
        headers=AUTH,
    )
    assert exp2.status_code == 201

    r1 = client.post(
        "/v1/experiments/exp-v1/results",
        json={
            "results": [
                {
                    "item_id": "i1",
                    "trace_id": "t1",
                    "output": {"answer": "Electronics"},
                    "scores": {"keywords": {"value": 1.0, "passed": True}},
                    "latency_ms": 500,
                    "cost_usd": 0.0001,
                },
                {
                    "item_id": "i2",
                    "trace_id": "t2",
                    "output": {"answer": "Penang"},
                    "scores": {"keywords": {"value": 1.0, "passed": True}},
                    "latency_ms": 400,
                    "cost_usd": 0.0001,
                },
                {
                    "item_id": "i3",
                    "trace_id": "t3",
                    "output": {"answer": "Missing"},
                    "scores": {"keywords": {"value": 0.0, "passed": False, "reason": "missing 2725"}},
                    "latency_ms": 700,
                    "cost_usd": 0.0002,
                },
            ]
        },
        headers=AUTH,
    )
    assert r1.status_code == 202 and r1.json() == {"accepted": 3}

    r2 = client.post(
        "/v1/experiments/exp-v2/results",
        json={
            "results": [
                {
                    "item_id": "i1",
                    "trace_id": "t4",
                    "output": {"answer": "Electronics"},
                    "scores": {"keywords": {"value": 1.0, "passed": True}},
                    "latency_ms": 450,
                    "cost_usd": 0.0002,
                },
                {
                    "item_id": "i2",
                    "trace_id": "t5",
                    "output": {"answer": "Not found"},
                    "scores": {"keywords": {"value": 0.0, "passed": False}},
                    "latency_ms": 350,
                    "cost_usd": 0.0002,
                },
                {
                    "item_id": "i3",
                    "trace_id": "t6",
                    "output": {"answer": "Shenzhen 2725"},
                    "scores": {"keywords": {"value": 1.0, "passed": True}},
                    "latency_ms": 600,
                    "cost_usd": 0.0003,
                },
            ]
        },
        headers=AUTH,
    )
    assert r2.status_code == 202

    detail = client.get("/v1/experiments/exp-v1", headers=AUTH).json()
    assert detail["summary"]["passed_count"] == 2
    assert detail["summary"]["pass_rate"] == round(2 / 3, 4)
    assert len(detail["results"]) == 3
    assert detail["results"][0]["external_id"] == "sql-01"

    cmp_res = client.get("/v1/experiments/compare?base=exp-v1&candidate=exp-v2", headers=AUTH)
    assert cmp_res.status_code == 200
    cmp_data = cmp_res.json()
    assert cmp_data["summary_counts"] == {"improved": 1, "regressed": 1, "unchanged": 1}
    statuses = {row["external_id"]: row["status"] for row in cmp_data["items"]}
    assert statuses == {"sql-01": "unchanged", "rag-01": "regressed", "hyb-01": "improved"}


def test_evals_public_demo_and_auth(client, monkeypatch):
    client.post("/v1/datasets", json={"name": "d1", "items": []}, headers=AUTH)
    monkeypatch.setenv("PROBE_PUBLIC_DEMO", "false")
    assert client.get("/v1/datasets").status_code == 401
    assert client.get("/v1/experiments").status_code == 401

    monkeypatch.setenv("PROBE_PUBLIC_DEMO", "true")
    assert client.get("/v1/datasets").status_code == 200
    assert client.get("/v1/experiments").status_code == 200
    assert client.post("/v1/datasets", json={"name": "d2"}).status_code == 401
