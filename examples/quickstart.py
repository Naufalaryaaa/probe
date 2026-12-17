"""Quickstart: traces a fake RAG pipeline (no LLM API key needed).

    # terminal 1
    uvicorn probe_server.main:app --port 8100 --app-dir server
    # terminal 2
    python examples/quickstart.py
"""

import asyncio
import random

import probe

probe.init(api_key="dev-key", endpoint="http://localhost:8100", project="quickstart")

DOCS = {
    "chipset": "Penang plant added a 30-day buffer stock after the chipset shortage.",
    "customs": "The November customs backlog was caused by a Shenzhen supplier.",
}


@probe.trace(kind="retrieval")
async def retrieve(question: str, top_k: int = 2) -> list[str]:
    await asyncio.sleep(random.uniform(0.02, 0.08))
    hits = [text for key, text in DOCS.items() if key in question.lower()] or list(DOCS.values())
    probe.current_span().set(top_k=top_k, hits=len(hits))
    return hits[:top_k]


@probe.trace(kind="llm", name="llm.generate")
async def generate(question: str, context: list[str]) -> str:
    await asyncio.sleep(random.uniform(0.2, 0.5))
    prompt_tokens, completion_tokens = 350 + 40 * len(context), random.randint(40, 120)
    probe.current_span().set_llm_usage(
        "gemini-2.5-flash",
        prompt_tokens,
        completion_tokens,
        cost_usd=prompt_tokens * 0.15e-6 + completion_tokens * 0.60e-6,
    )
    return f"Based on the documents: {context[0]}"


@probe.trace(kind="chain", name="answer_question")
async def answer(question: str) -> str:
    context = await retrieve(question)
    return await generate(question, context)


async def main() -> None:
    for q in ["What happened with the chipset shortage?", "Who caused the customs backlog?"]:
        print(await answer(q))
    probe.flush()
    print("\nSent. List traces with:")
    print('  curl -H "Authorization: Bearer dev-key" http://localhost:8100/v1/traces')


if __name__ == "__main__":
    asyncio.run(main())
