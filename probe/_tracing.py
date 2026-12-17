"""Spans, the @trace decorator and the `span()` context manager."""

from __future__ import annotations

import contextvars
import functools
import inspect
import json
import secrets
import time
import traceback
from collections.abc import Callable
from typing import Any, Protocol, TypeVar

F = TypeVar("F", bound=Callable[..., Any])

MAX_FIELD_CHARS = 10_000
KINDS = {"default", "chain", "llm", "retrieval", "tool", "agent"}


class Exporter(Protocol):
    def export(self, span: dict[str, Any]) -> None: ...
    def flush(self) -> None: ...


_exporter: Exporter | None = None
_project = "default"
_current: contextvars.ContextVar[Span | None] = contextvars.ContextVar("probe_span", default=None)


def configure(exporter: Exporter | None, project: str = "default") -> None:
    global _exporter, _project
    _exporter = exporter
    _project = project


def _now_ms() -> int:
    return time.time_ns() // 1_000_000


def _safe(value: Any) -> Any:
    """Make a value JSON-serialisable and bounded in size."""
    try:
        text = json.dumps(value, default=repr, ensure_ascii=False)
    except Exception:  # noqa: BLE001
        text = json.dumps(repr(value))
    if len(text) > MAX_FIELD_CHARS:
        return {"truncated": True, "preview": text[:MAX_FIELD_CHARS]}
    return json.loads(text)


class Span:
    def __init__(self, name: str, kind: str = "default", input: Any = None):
        if kind not in KINDS:
            raise ValueError(f"kind must be one of {sorted(KINDS)}, got {kind!r}")
        parent = _current.get()
        self.trace_id = parent.trace_id if parent else secrets.token_hex(16)
        self.span_id = secrets.token_hex(8)
        self.parent_id = parent.span_id if parent else None
        self.name = name
        self.kind = kind
        self.input = _safe(input)
        self.output: Any = None
        self.attributes: dict[str, Any] = {}
        self.status = "ok"
        self.error: str | None = None
        self.start_ms = _now_ms()
        self.end_ms: int | None = None

    def set(self, **attributes: Any) -> Span:
        """Attach attributes, e.g. span.set(user_id="u1", route="rag_only")."""
        self.attributes.update(_safe(attributes))
        return self

    def set_output(self, output: Any) -> Span:
        self.output = _safe(output)
        return self

    def set_llm_usage(
        self,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        cost_usd: float | None = None,
    ) -> Span:
        """Standard LLM attributes the dashboard aggregates (tokens, cost)."""
        self.attributes.update(
            {
                "llm.model": model,
                "llm.prompt_tokens": int(prompt_tokens),
                "llm.completion_tokens": int(completion_tokens),
            }
        )
        if cost_usd is not None:
            self.attributes["llm.cost_usd"] = float(cost_usd)
        return self

    def fail(self, exc: BaseException) -> None:
        self.status = "error"
        self.error = "".join(traceback.format_exception_only(type(exc), exc)).strip()

    def end(self) -> None:
        if self.end_ms is not None:
            return
        self.end_ms = _now_ms()
        if _exporter is not None:
            _exporter.export(self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        return {
            "trace_id": self.trace_id,
            "span_id": self.span_id,
            "parent_id": self.parent_id,
            "project": _project,
            "name": self.name,
            "kind": self.kind,
            "status": self.status,
            "error": self.error,
            "start_ms": self.start_ms,
            "end_ms": self.end_ms,
            "input": self.input,
            "output": self.output,
            "attributes": self.attributes,
        }


class _NoopSpan(Span):
    """Returned by current_span() outside a trace so callers never need None checks."""

    def __init__(self) -> None:  # noqa: D107 - intentionally skips Span setup
        self.attributes = {}

    def set(self, **attributes: Any) -> Span:
        return self

    def set_output(self, output: Any) -> Span:
        return self

    def set_llm_usage(self, *args: Any, **kwargs: Any) -> Span:
        return self

    def fail(self, exc: BaseException) -> None:
        return None

    def end(self) -> None:
        return None


def current_span() -> Span:
    return _current.get() or _NoopSpan()


class span:  # noqa: N801 - used like a function: `with probe.span("retrieve"):`
    """Context manager for tracing a block of code (sync or async)."""

    def __init__(self, name: str, kind: str = "default", input: Any = None):
        self._args = (name, kind, input)

    def __enter__(self) -> Span:
        self._span = Span(*self._args)
        self._token = _current.set(self._span)
        return self._span

    def __exit__(self, exc_type, exc, tb) -> None:
        if exc is not None:
            self._span.fail(exc)
        _current.reset(self._token)
        self._span.end()

    async def __aenter__(self) -> Span:
        return self.__enter__()

    async def __aexit__(self, exc_type, exc, tb) -> None:
        self.__exit__(exc_type, exc, tb)


def _bound_input(fn: Callable[..., Any], args: tuple, kwargs: dict) -> dict[str, Any]:
    try:
        bound = inspect.signature(fn).bind_partial(*args, **kwargs)
    except TypeError:
        return {"args": args, "kwargs": kwargs}
    return {k: v for k, v in bound.arguments.items() if k not in ("self", "cls")}


def trace(
    fn: F | None = None,
    *,
    name: str | None = None,
    kind: str = "default",
    capture_input: bool = True,
    capture_output: bool = True,
) -> Any:
    """Trace a function. Works on sync functions, coroutines and async generators.

    @probe.trace
    def answer(question): ...

    @probe.trace(kind="llm", name="gemini.generate")
    async def generate(prompt): ...
    """

    def decorate(func: F) -> F:
        span_name = name or func.__qualname__

        def start(args: tuple, kwargs: dict) -> Span:
            return Span(span_name, kind, _bound_input(func, args, kwargs) if capture_input else None)

        if inspect.isgeneratorfunction(func):
            raise TypeError("probe.trace does not support sync generators yet; use probe.span inside")

        if inspect.isasyncgenfunction(func):

            @functools.wraps(func)
            async def agen_wrapper(*args: Any, **kwargs: Any) -> Any:
                s = start(args, kwargs)
                gen = func(*args, **kwargs)
                count = 0
                try:
                    while True:
                        # Only mark the span "current" while the generator body runs, so
                        # spans created by the consumer between items are not mis-parented.
                        token = _current.set(s)
                        try:
                            item = await gen.__anext__()
                        except StopAsyncIteration:
                            break
                        finally:
                            _current.reset(token)
                        count += 1
                        yield item
                except Exception as exc:
                    s.fail(exc)
                    raise
                finally:
                    await gen.aclose()
                    if capture_output and s.output is None:
                        s.set_output({"items_yielded": count})
                    s.end()

            return agen_wrapper  # type: ignore[return-value]

        if inspect.iscoroutinefunction(func):

            @functools.wraps(func)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                s = start(args, kwargs)
                token = _current.set(s)
                try:
                    result = await func(*args, **kwargs)
                    if capture_output and s.output is None:
                        s.set_output(result)
                    return result
                except Exception as exc:
                    s.fail(exc)
                    raise
                finally:
                    _current.reset(token)
                    s.end()

            return async_wrapper  # type: ignore[return-value]

        @functools.wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            s = start(args, kwargs)
            token = _current.set(s)
            try:
                result = func(*args, **kwargs)
                if capture_output and s.output is None:
                    s.set_output(result)
                return result
            except Exception as exc:
                s.fail(exc)
                raise
            finally:
                _current.reset(token)
                s.end()

        return sync_wrapper  # type: ignore[return-value]

    return decorate(fn) if fn is not None else decorate
