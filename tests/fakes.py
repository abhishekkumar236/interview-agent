import asyncio
import hashlib
import io
import re
import wave
from collections.abc import AsyncGenerator
from dataclasses import dataclass

from pydantic import BaseModel

from ai_agent.llm.embeddings import Embedder
from ai_agent.llm.provider import (
    ChatMessage,
    LLMProvider,
    StreamEnd,
    StreamEvent,
    TextDelta,
    ToolCall,
    ToolSpec,
)
from ai_agent.llm.transcription import Transcriber
from ai_agent.modules.documents.models import EMBEDDING_DIMENSIONS


class FakeEmbedder(Embedder):
    """
    A deterministic stand-in for Gemini: each word adds 1 to one of 768 dimensions (chosen
    by hashing the word). Texts that share words point the same way, so search ranking can
    be tested without a network call.

    errors: raised one per call, in order, before calls start succeeding.
    """

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self.errors: list[Exception] = []

    async def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(texts)
        if self.errors:
            raise self.errors.pop(0)
        return [self.vector(text) for text in texts]

    @staticmethod
    def vector(text: str) -> list[float]:
        vector = [0.0] * EMBEDDING_DIMENSIONS
        for word in re.findall(r"[a-z]+", text.lower()):
            digest = int(hashlib.md5(word.encode()).hexdigest(), 16)
            index = digest % EMBEDDING_DIMENSIONS
            vector[index] += 1.0
        # Cosine distance is undefined for an all-zero vector.
        if not any(vector):
            vector[0] = 1.0
        return vector


@dataclass
class ModelCall:
    """One call the code under test made to the model."""

    messages: list[ChatMessage]
    tools: list[str]  # tool names offered
    output_type: type[BaseModel] | None
    streamed: bool


class ScriptedProvider(LLMProvider):
    """
    Plays back a script: one reply per model call, in order, whether the code calls
    complete() or stream(). A reply is a ChatMessage (text and/or tool calls) or an
    Exception to raise. Streamed text comes out word by word.

    gate: if set, every call waits for it, so a test can hold a request mid-step;
    `entered` is set as soon as a call starts waiting.
    """

    def __init__(self, replies: list[ChatMessage | Exception] | None = None) -> None:
        self.replies = list(replies or [])
        self.calls: list[ModelCall] = []
        self.gate: asyncio.Event | None = None
        self.entered = asyncio.Event()

    async def complete(
        self,
        messages: list[ChatMessage],
        tools: list[ToolSpec] | None = None,
        output_type: type[BaseModel] | None = None,
    ) -> ChatMessage:
        await self._wait_for_gate()
        return self._next(messages, tools, output_type, streamed=False)

    async def stream(
        self, messages: list[ChatMessage], tools: list[ToolSpec] | None = None
    ) -> AsyncGenerator[StreamEvent, None]:
        await self._wait_for_gate()
        reply = self._next(messages, tools, None, streamed=True)
        for word in re.findall(r"\S+\s*", reply.content):
            yield TextDelta(text=word)
        yield StreamEnd(message=reply)

    async def _wait_for_gate(self) -> None:
        self.entered.set()
        if self.gate is not None:
            await self.gate.wait()

    def _next(
        self,
        messages: list[ChatMessage],
        tools: list[ToolSpec] | None,
        output_type: type[BaseModel] | None,
        streamed: bool,
    ) -> ChatMessage:
        self.calls.append(
            ModelCall(
                list(messages), [t.name for t in tools or []], output_type, streamed
            )
        )
        if not self.replies:
            raise AssertionError("the model was called more times than scripted")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def text(content: str) -> ChatMessage:
    return ChatMessage(role="assistant", content=content)


def json_reply(model: BaseModel) -> ChatMessage:
    return ChatMessage(role="assistant", content=model.model_dump_json())


def tool_calls(*calls: tuple[str, str]) -> ChatMessage:
    """tool_calls(("search_resume", '{"query": "sales"}')) -> ids call-0, call-1, ..."""
    return ChatMessage(
        role="assistant",
        tool_calls=[
            ToolCall(id=f"call-{i}", name=name, arguments=arguments)
            for i, (name, arguments) in enumerate(calls)
        ],
    )


class FakeTranscriber(Transcriber):
    """Returns `text` for any audio (or raises `error`), and keeps what it was given."""

    def __init__(self, text: str = "I led a team of six and cut costs by 28%.") -> None:
        self.text = text
        self.error: Exception | None = None
        self.received: list[bytes] = []
        self.contexts: list[str] = []

    async def transcribe(self, wav_audio: bytes, context: str = "") -> str:
        self.received.append(wav_audio)
        self.contexts.append(context)
        if self.error is not None:
            raise self.error
        return self.text


def make_wav(seconds: float = 0.2, rate: int = 16_000) -> bytes:
    """A real (silent) WAV file: 16-bit mono PCM."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(
            bytes(2 * int(seconds * rate))
        )  # silence: 2 zero bytes per sample
    return buffer.getvalue()
