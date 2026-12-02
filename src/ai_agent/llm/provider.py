from abc import ABC, abstractmethod
from collections.abc import AsyncGenerator
from typing import Any, Literal

from pydantic import BaseModel


class ToolCall(BaseModel):
    """The model asking us to run a tool. `arguments` is raw JSON text written by the model."""

    id: str
    name: str
    arguments: str
    # Provider data we must send back unchanged, e.g. Gemini 3's thought signature.
    provider_extra: dict[str, Any] | None = None


class ToolSpec(BaseModel):
    """What the model is told about a tool: its name, when to use it, its arguments."""

    name: str
    description: str
    parameters: dict[str, Any]  # JSON Schema


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant", "tool"]
    content: str = ""
    tool_calls: list[ToolCall] = []  # assistant only: tools the model wants run
    tool_call_id: str | None = None  # tool only: which call this result answers


class TextDelta(BaseModel):
    """A piece of the reply text, as the model writes it."""

    text: str


class StreamEnd(BaseModel):
    """The last event of a stream: the whole assistant message, text and tool calls."""

    message: ChatMessage


StreamEvent = TextDelta | StreamEnd


class LLMError(Exception):
    """The model call failed or returned nothing usable."""


class LLMTimeoutError(LLMError):
    """The model took longer than LLM_TIMEOUT_SECONDS."""


class LLMRateLimitedError(LLMError):
    """The provider said we sent too many requests (HTTP 429)."""


class LLMUnavailableError(LLMError):
    """The provider could not be reached or had a server error (5xx)."""


class LLMProvider(ABC):
    @abstractmethod
    async def complete(
        self,
        messages: list[ChatMessage],
        tools: list[ToolSpec] | None = None,
        output_type: type[BaseModel] | None = None,
    ) -> ChatMessage:
        """
        The assistant's reply: text, tool calls, or both. With `output_type`, a text reply
        is JSON matching that model's schema (the caller validates it).
        """

    # No `async` here: implementations are `async def` + `yield` (async generators),
    # and calling one returns the generator straight away, without `await`.
    @abstractmethod
    def stream(
        self, messages: list[ChatMessage], tools: list[ToolSpec] | None = None
    ) -> AsyncGenerator[StreamEvent, None]:
        """
        TextDelta events as the model writes, then exactly one StreamEnd with the full
        message (including any tool calls, which only exist once the stream is complete).
        """
