"""Probe: lightweight LLM tracing and evaluation SDK.

    import probe
    probe.init(api_key="...", endpoint="http://localhost:8100", project="insightdock")

    @probe.trace(kind="llm")
    def generate(prompt): ...
"""

from __future__ import annotations

import os

from probe import _tracing, indonesian, judge, scorers
from probe._exporter import HttpExporter
from probe._tracing import Span, configure, current_span, span, trace
from probe.evals import (
    EvalRunSummary,
    add_dataset_items,
    aevaluate,
    create_dataset,
    create_experiment,
    evaluate,
    get_dataset,
)

__all__ = [
    "EvalRunSummary",
    "Span",
    "add_dataset_items",
    "aevaluate",
    "create_dataset",
    "create_experiment",
    "current_span",
    "evaluate",
    "flush",
    "get_dataset",
    "indonesian",
    "init",
    "judge",
    "scorers",
    "span",
    "trace",
]
__version__ = "0.1.0"


def init(
    api_key: str | None = None,
    endpoint: str | None = None,
    project: str | None = None,
    enabled: bool | None = None,
) -> None:
    """Start exporting spans. Arguments fall back to PROBE_* environment variables.

    If no API key is configured (or PROBE_ENABLED=false), tracing stays a cheap no-op,
    so the host app runs unchanged in environments without Probe.
    """
    api_key = api_key or os.getenv("PROBE_API_KEY")
    endpoint = endpoint or os.getenv("PROBE_ENDPOINT", "http://localhost:8100")
    project = project or os.getenv("PROBE_PROJECT", "default")
    if enabled is None:
        enabled = os.getenv("PROBE_ENABLED", "true").lower() not in ("0", "false", "no")

    if not enabled or not api_key:
        configure(None, project)
        return
    configure(HttpExporter(endpoint, api_key), project)


def flush() -> None:
    """Send all pending spans now (e.g. at the end of a script or test)."""
    if _tracing._exporter is not None:
        _tracing._exporter.flush()
