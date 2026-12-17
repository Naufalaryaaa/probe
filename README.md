# probe-llm (Python SDK)

Zero-dependency tracing SDK for [Probe](../../README.md).

```bash
pip install -e sdk/python
```

```python
import probe

probe.init(api_key="dev-key", endpoint="http://localhost:8100", project="my-app")

@probe.trace(kind="retrieval")
def retrieve(question: str) -> list[str]:
    ...

@probe.trace(kind="llm")
def generate(prompt: str) -> str:
    text, prompt_tokens, completion_tokens = call_llm(prompt)
    probe.current_span().set_llm_usage("gemini-2.5-flash", prompt_tokens, completion_tokens)
    return text

@probe.trace(kind="chain")
def answer(question: str) -> str:
    return generate(build_prompt(question, retrieve(question)))
```

- `@probe.trace` works on sync functions, `async def` functions and async generators (streaming).
- `with probe.span("name"):` traces any block (also `async with`).
- Without an API key (or with `PROBE_ENABLED=false`) everything is a no-op.
- Export happens on a background thread in batches; failures are logged, never raised.

Environment variables: `PROBE_API_KEY`, `PROBE_ENDPOINT`, `PROBE_PROJECT`, `PROBE_ENABLED`.
