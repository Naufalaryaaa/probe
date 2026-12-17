import asyncio

import pytest

import probe
from probe import _tracing


class MemoryExporter:
    def __init__(self):
        self.spans = []

    def export(self, span):
        self.spans.append(span)

    def flush(self):
        pass

    def by_name(self, name):
        return next(s for s in self.spans if s["name"] == name)


@pytest.fixture
def exp():
    e = MemoryExporter()
    _tracing.configure(e, project="test")
    yield e
    _tracing.configure(None)


def test_nested_sync_spans_share_trace_and_parent(exp):
    @probe.trace(kind="llm")
    def generate(prompt):
        probe.current_span().set_llm_usage("m", 10, 5, cost_usd=0.001)
        return prompt.upper()

    @probe.trace(kind="chain", name="answer")
    def answer(question):
        return generate(question)

    assert answer("hi") == "HI"
    root = exp.by_name("answer")
    child = exp.by_name("test_nested_sync_spans_share_trace_and_parent.<locals>.generate")
    assert child["trace_id"] == root["trace_id"]
    assert child["parent_id"] == root["span_id"]
    assert root["parent_id"] is None
    assert child["input"] == {"prompt": "hi"}
    assert child["output"] == "HI"
    assert child["attributes"]["llm.prompt_tokens"] == 10
    assert root["project"] == "test"
    assert root["end_ms"] >= root["start_ms"]


def test_error_is_recorded_and_reraised(exp):
    @probe.trace(name="boom")
    def boom():
        raise ValueError("nope")

    with pytest.raises(ValueError):
        boom()
    s = exp.by_name("boom")
    assert s["status"] == "error"
    assert "ValueError: nope" in s["error"]


async def test_async_and_concurrent_traces_do_not_mix(exp):
    @probe.trace(name="leaf")
    async def leaf(i):
        await asyncio.sleep(0.01)
        return i

    @probe.trace(name="root")
    async def root(i):
        return await leaf(i)

    await asyncio.gather(root(1), root(2))
    roots = {s["input"]["i"]: s for s in exp.spans if s["name"] == "root"}
    for leaf_span in (s for s in exp.spans if s["name"] == "leaf"):
        parent = roots[leaf_span["input"]["i"]]
        assert leaf_span["parent_id"] == parent["span_id"]
        assert leaf_span["trace_id"] == parent["trace_id"]


async def test_async_generator_span_covers_stream(exp):
    @probe.trace(name="inner")
    async def inner():
        return 1

    @probe.trace(name="stream")
    async def stream():
        yield await inner()
        yield 2

    items = [x async for x in stream()]
    assert items == [1, 2]
    s, i = exp.by_name("stream"), exp.by_name("inner")
    assert s["output"] == {"items_yielded": 2}
    assert i["parent_id"] == s["span_id"]
    # Outside the generator the stream span is no longer current.
    assert probe.current_span().attributes == {}


def test_span_context_manager_and_noop_without_trace(exp):
    probe.current_span().set(ignored=True)  # no active span: must not raise
    with probe.span("block", kind="retrieval") as s:
        s.set(top_k=3)
    assert exp.by_name("block")["attributes"] == {"top_k": 3}


def test_large_values_are_truncated(exp):
    @probe.trace(name="big")
    def big(text):
        return text

    big("x" * 50_000)
    assert exp.by_name("big")["output"]["truncated"] is True


def test_init_without_key_is_noop(monkeypatch):
    monkeypatch.delenv("PROBE_API_KEY", raising=False)
    probe.init()
    assert _tracing._exporter is None

    @probe.trace
    def f():
        return 1

    assert f() == 1
