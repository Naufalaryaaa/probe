import http from "k6/http";
import { check } from "k6";

export const options = {
  vus: 16,
  iterations: 200,
  thresholds: {
    http_req_failed: ["rate<0.01"],
    http_req_duration: ["p(99)<250"],
  },
};

const ENDPOINT = (__ENV.PROBE_ENDPOINT || "http://localhost:8100").replace(/\/+$/, "");
const API_KEY = __ENV.PROBE_API_KEY || "dev-key";
const BATCH_SIZE = Number(__ENV.PROBE_BATCH_SIZE || 25);

function buildBatch(iterId) {
  const now = Date.now();
  const traceId = `k6_${iterId}_${now}`.slice(0, 64);
  const spans = [];
  for (let i = 0; i < BATCH_SIZE; i++) {
    spans.push({
      trace_id: traceId,
      span_id: `sp_${iterId}_${i}`.slice(0, 32),
      parent_id: i === 0 ? null : `sp_${iterId}_0`.slice(0, 32),
      project: "load-test",
      name: i === 0 ? "insightdock.stream_answer" : "gemini.stream_text",
      kind: i === 0 ? "chain" : "llm",
      status: "ok",
      start_ms: now + i * 10,
      end_ms: now + i * 10 + 180,
      attributes:
        i === 0
          ? { route: "rag_only" }
          : {
              "llm.model": "gemini-2.5-flash",
              "llm.prompt_tokens": 350,
              "llm.completion_tokens": 75,
              "llm.cost_usd": 0.000098,
            },
    });
  }
  return { spans };
}

export default function () {
  const payload = JSON.stringify(buildBatch(__ITER + __VU * 10000));
  const res = http.post(`${ENDPOINT}/v1/spans`, payload, {
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${API_KEY}`,
    },
  });
  check(res, {
    "status is 202": (r) => r.status === 202,
  });
}
