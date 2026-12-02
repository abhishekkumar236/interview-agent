from collections.abc import AsyncGenerator

from openai import AsyncOpenAI
from openai.types import Embedding
from openai.types.chat import ChatCompletionMessageParam

from ai_agent.llm.embeddings import Embedder
from ai_agent.llm.openai_errors import translated_openai_errors
from ai_agent.llm.provider import ChatMessage, LLMError, LLMProvider


class OpenAICompatibleProvider(LLMProvider):
    """Works with any OpenAI-compatible API: Gemini, Groq, OpenRouter, Ollama."""

    def __init__(self, client: AsyncOpenAI, model: str) -> None:
        self._client = client
        self._model = model

    async def complete(self, messages: list[ChatMessage]) -> str:
        with translated_openai_errors():
            response = await self._client.chat.completions.create(
                model=self._model, messages=[self._to_openai(m) for m in messages]
            )

        content = response.choices[0].message.content
        if content is None:
            raise LLMError("model returned no text")

        return content

    async def stream(self, messages: list[ChatMessage]) -> AsyncGenerator[str, None]:
        with translated_openai_errors():
            chunks = await self._client.chat.completions.create(
                model=self._model,
                messages=[self._to_openai(m) for m in messages],
                stream=True,
            )
            # `async with` closes the connection to the provider when we stop early,
            # e.g. the customer disconnected, so we stop paying for unread tokens.
            async with chunks:
                async for chunk in chunks:
                    if chunk.choices and chunk.choices[0].delta.content:
                        yield chunk.choices[0].delta.content

    def _to_openai(self, message: ChatMessage) -> ChatCompletionMessageParam:
        if message.role == "system":
            return {"role": "system", "content": message.content}
        elif message.role == "assistant":
            return {"role": "assistant", "content": message.content}
        else:
            return {"role": "user", "content": message.content}


class OpenAICompatibleEmbedder(Embedder):
    """Embeddings through the OpenAI-compatible API (Gemini: gemini-embedding-2)."""

    _BATCH_SIZE = 50  # texts per API call; a resume is usually one call

    def __init__(self, client: AsyncOpenAI, model: str, dimensions: int) -> None:
        self._client = client
        self._model = model
        self._dimensions = dimensions

    async def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self._BATCH_SIZE):
            batch = texts[start : start + self._BATCH_SIZE]
            with translated_openai_errors():
                response = await self._client.embeddings.create(
                    model=self._model, input=batch, dimensions=self._dimensions
                )
            vectors.extend(self._in_input_order(response.data, len(batch)))
        return vectors

    def _in_input_order(
        self, items: list[Embedding], expected: int
    ) -> list[list[float]]:
        """
        `index` says which input each item belongs to; the API may return them in any order.
        Gemini sends index 0 as null (its wire format leaves out zero values), so a missing
        index means 0: [null, 1, 2] -> [0, 1, 2]. The SDK types it as int, so `or 0` it is.
        """
        by_index = {(item.index or 0): item.embedding for item in items}
        if sorted(by_index) != list(range(expected)):
            raise LLMError("embedding response indexes don't match the inputs")
        if any(len(vector) != self._dimensions for vector in by_index.values()):
            raise LLMError("embedding response has vectors of the wrong size")
        return [by_index[i] for i in range(expected)]
