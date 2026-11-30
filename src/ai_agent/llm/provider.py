from abc import ABC, abstractmethod
from collections.abc import AsyncGenerator
from typing import Literal

from pydantic import BaseModel


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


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
    async def complete(self, messages: list[ChatMessage]) -> str: ...

    @abstractmethod
    def stream(self, messages: list[ChatMessage]) -> AsyncGenerator[str, None]: ...
