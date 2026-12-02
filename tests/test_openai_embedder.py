import json

import httpx2
import pytest
from openai import AsyncOpenAI

from ai_agent.llm.openai_compatible import OpenAICompatibleEmbedder
from ai_agent.llm.provider import LLMError, LLMRateLimitedError

DIMENSIONS = 4


class FakeEmbeddingServer:
    """Stands in for the provider's /embeddings endpoint. Returns items in reverse order,
    as the API is allowed to, to prove we sort them by `index`."""

    def __init__(
        self,
        status: int = 200,
        dimensions: int = DIMENSIONS,
        like_gemini: bool = False,
        indexes: list[int] | None = None,
    ) -> None:
        self.status = status
        self.dimensions = dimensions
        # Gemini: items in input order, and index 0 sent as null (protobuf leaves out zeros).
        self.like_gemini = like_gemini
        self.indexes = indexes  # force these index values (to test a broken response)
        self.requests: list[dict[str, object]] = []

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        if self.status != 200:
            return httpx2.Response(self.status, json={"error": {"message": "fake"}})
        count = len(body["input"])
        indexes: list[int | None] = list(self.indexes or range(count))
        if self.like_gemini:
            indexes = [None if i == 0 else i for i in indexes]
        items = [
            {
                "object": "embedding",
                "index": index,
                "embedding": [float(i)] * self.dimensions,
            }
            for i, index in enumerate(indexes)
        ]
        return httpx2.Response(
            200,
            json={
                "object": "list",
                "model": body["model"],
                "data": items if self.like_gemini else list(reversed(items)),
                "usage": {"prompt_tokens": 1, "total_tokens": 1},
            },
        )

    def embedder(self) -> OpenAICompatibleEmbedder:
        client = AsyncOpenAI(
            api_key="test-key",
            base_url="http://llm.test/v1",
            max_retries=0,
            http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(self.handle)),
        )
        return OpenAICompatibleEmbedder(client, "test-embedding", DIMENSIONS)


async def test_embed_sends_model_and_dimensions_and_keeps_input_order() -> None:
    server = FakeEmbeddingServer()

    vectors = await server.embedder().embed(["a", "b", "c"])

    assert vectors == [[0.0] * 4, [1.0] * 4, [2.0] * 4]
    assert server.requests[0]["model"] == "test-embedding"
    assert server.requests[0]["dimensions"] == DIMENSIONS
    assert server.requests[0]["input"] == ["a", "b", "c"]


async def test_embed_splits_large_inputs_into_batches() -> None:
    server = FakeEmbeddingServer()

    vectors = await server.embedder().embed([f"text {i}" for i in range(120)])

    assert [len(r["input"]) for r in server.requests] == [50, 50, 20]  # type: ignore[arg-type]
    assert len(vectors) == 120


async def test_embed_rejects_vectors_of_the_wrong_size() -> None:
    with pytest.raises(LLMError):
        await FakeEmbeddingServer(dimensions=3).embedder().embed(["a"])


async def test_embed_translates_provider_errors() -> None:
    with pytest.raises(LLMRateLimitedError):
        await FakeEmbeddingServer(status=429).embedder().embed(["a"])


async def test_embed_handles_geminis_missing_index_zero() -> None:
    """Regression: Gemini sends index 0 as null. Sorting by index crashed with TypeError."""
    server = FakeEmbeddingServer(like_gemini=True)

    vectors = await server.embedder().embed(["a", "b", "c"])

    assert vectors == [[0.0] * 4, [1.0] * 4, [2.0] * 4]


async def test_embed_rejects_duplicate_or_missing_indexes() -> None:
    with pytest.raises(LLMError):
        await FakeEmbeddingServer(indexes=[0, 0, 2]).embedder().embed(["a", "b", "c"])
