"""Background exporter: batches finished spans and POSTs them to the Probe server.

Zero dependencies (stdlib only) so installing the SDK never conflicts with the host app.
Export failures are logged and dropped: tracing must never break the traced application.
"""

from __future__ import annotations

import atexit
import json
import logging
import queue
import threading
import urllib.request
from typing import Any

log = logging.getLogger("probe")

MAX_BATCH = 100
FLUSH_INTERVAL_S = 1.0
MAX_QUEUE = 10_000


class HttpExporter:
    def __init__(self, endpoint: str, api_key: str, timeout_s: float = 5.0):
        self.url = endpoint.rstrip("/") + "/v1/spans"
        self.api_key = api_key
        self.timeout_s = timeout_s
        self._queue: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=MAX_QUEUE)
        self._flush_lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="probe-exporter", daemon=True)
        self._thread.start()
        atexit.register(self.shutdown)

    def export(self, span: dict[str, Any]) -> None:
        try:
            self._queue.put_nowait(span)
        except queue.Full:
            log.warning("probe: span queue full, dropping span %s", span.get("name"))

    def flush(self) -> None:
        with self._flush_lock:
            while True:
                batch = self._drain()
                if not batch:
                    return
                self._send(batch)

    def shutdown(self) -> None:
        self._stop.set()
        self.flush()

    def _run(self) -> None:
        while not self._stop.wait(FLUSH_INTERVAL_S):
            self.flush()

    def _drain(self) -> list[dict[str, Any]]:
        batch: list[dict[str, Any]] = []
        while len(batch) < MAX_BATCH:
            try:
                batch.append(self._queue.get_nowait())
            except queue.Empty:
                break
        return batch

    def _send(self, batch: list[dict[str, Any]]) -> None:
        body = json.dumps({"spans": batch}).encode()
        req = urllib.request.Request(
            self.url,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                resp.read()
        except Exception as exc:  # noqa: BLE001 - never raise into the host app
            log.warning("probe: failed to export %d spans: %s", len(batch), exc)
