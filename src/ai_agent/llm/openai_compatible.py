from collections.abc import AsyncGenerator, Generator
from contextlib import contextmanager

import openai
from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionMessageParam

from ai_agent.llm.provider import (
    ChatMessage,
    LLMError,
    LLMProvider,
    LLMRateLimitedError,
    LLMTimeoutError,
    LLMUnavailableError,
)


class OpenAICompatibleProvider(LLMProvider):
    """Works with any OpenAI-compatible API: Gemini, Groq, OpenRouter, Ollama."""

    def __init__(self, client: AsyncOpenAI, model: str) -> None:
        self._client = client
        self._model = model

    async def complete(self, messages: list[ChatMessage]) -> str:
        with self._to_translate_error():
            response = await self._client.chat.completions.create(
                model=self._model, messages=[self._to_openai(m) for m in messages]
            )

        content = response.choices[0].message.content
        if content is None:
            raise LLMError("model returned no text")

        return content

    async def stream(self, messages: list[ChatMessage]) -> AsyncGenerator[str, None]:
        with self._to_translate_error():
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

    @contextmanager
    def _to_translate_error(self) -> Generator[None]:
        try:
            yield
        except openai.APITimeoutError as exc:
            raise LLMTimeoutError("model call timed out") from exc
        except openai.RateLimitError as exc:
            raise LLMRateLimitedError("provider rate limit hit") from exc
        except (openai.APIConnectionError, openai.InternalServerError) as exc:
            raise LLMUnavailableError("provider unreachable or failing") from exc
        except openai.APIStatusError as exc:
            raise LLMError(
                f"provider rejected the request with status {exc.status_code}"
            ) from exc
