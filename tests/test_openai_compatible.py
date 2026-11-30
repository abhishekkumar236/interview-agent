import json
from collections.abc import AsyncIterator

import httpx2
import pytest
from openai import AsyncOpenAI

from ai_agent.llm.openai_compatible import OpenAICompatibleProvider
from ai_agent.llm.provider import (
    ChatMessage,
    LLMError,
    LLMRateLimitedError,
    LLMTimeoutError,
    LLMUnavailableError,
)

HI = [ChatMessage(role="user", content="hi")]


class FakeStreamBody(httpx2.AsyncByteStream):
    """A streamed reply: one SSE chunk per piece, then [DONE] (or `error` instead)."""

    def __init__(self, pieces: list[str], error: Exception | None) -> None:
        self.pieces = pieces
        self.error = error
        self.closed = False

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for text in self.pieces:
            chunk = {
                "id": "test",
                "object": "chat.completion.chunk",
                "created": 0,
                "model": "test-model",
                "choices": [
                    {"index": 0, "delta": {"content": text}, "finish_reason": None}
                ],
            }
            yield f"data: {json.dumps(chunk)}\n\n".encode()
        if self.error is not None:
            raise self.error
        yield b"data: [DONE]\n\n"

    async def aclose(self) -> None:
        self.closed = True


class FakeLLMServer:
    """Stands in for Gemini at the HTTP level: records what we send, returns a canned reply."""

    def __init__(
        self,
        reply: str | None = "hello",
        status: int = 200,
        error: Exception | None = None,
        pieces: list[str] | None = None,
        stream_error: Exception | None = None,
    ) -> None:
        self.reply = reply
        self.status = status
        self.error = error
        self.stream_body = FakeStreamBody(pieces or [], stream_error)
        self.requests: list[dict[str, object]] = []

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        if self.error is not None:
            raise self.error
        if self.status != 200:
            return httpx2.Response(
                self.status, json={"error": {"message": "fake failure"}}
            )
        if body.get("stream"):
            return httpx2.Response(
                200,
                headers={"content-type": "text/event-stream"},
                stream=self.stream_body,
            )
        return httpx2.Response(
            200,
            json={
                "id": "test",
                "object": "chat.completion",
                "created": 0,
                "model": "test-model",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": self.reply},
                    }
                ],
            },
        )

    def provider(self) -> OpenAICompatibleProvider:
        client = AsyncOpenAI(
            api_key="test-key",
            base_url="http://llm.test/v1",
            max_retries=0,
            http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(self.handle)),
        )
        return OpenAICompatibleProvider(client, "test-model")


@pytest.mark.asyncio
async def test_complete_sends_each_role_and_returns_text() -> None:
    server = FakeLLMServer(reply="hello")

    reply = await server.provider().complete(
        [
            ChatMessage(role="system", content="be brief"),
            ChatMessage(role="user", content="hi"),
            ChatMessage(role="assistant", content="hello"),
        ]
    )

    assert reply == "hello"
    assert server.requests[0]["model"] == "test-model"
    assert server.requests[0]["messages"] == [
        {"role": "system", "content": "be brief"},
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": "hello"},
    ]


@pytest.mark.asyncio
async def test_complete_raises_when_model_returns_no_text() -> None:
    server = FakeLLMServer(reply=None)

    with pytest.raises(LLMError):
        await server.provider().complete(HI)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("server", "expected"),
    [
        (FakeLLMServer(status=429), LLMRateLimitedError),
        (FakeLLMServer(status=500), LLMUnavailableError),
        (FakeLLMServer(status=503), LLMUnavailableError),
        (FakeLLMServer(status=401), LLMError),
        (FakeLLMServer(status=404), LLMError),
        (FakeLLMServer(error=httpx2.ReadTimeout("slow")), LLMTimeoutError),
        (FakeLLMServer(error=httpx2.ConnectError("down")), LLMUnavailableError),
    ],
)
async def test_complete_translates_provider_failures(
    server: FakeLLMServer, expected: type[LLMError]
) -> None:
    with pytest.raises(LLMError) as caught:
        await server.provider().complete(HI)

    # Exact type, not a subclass: a 404 must not be reported as "unavailable".
    assert type(caught.value) is expected


@pytest.mark.asyncio
async def test_stream_yields_pieces_in_order_and_closes_connection() -> None:
    server = FakeLLMServer(pieces=["Your ", "Moon ", "sign"])

    pieces = [piece async for piece in server.provider().stream(HI)]

    assert pieces == ["Your ", "Moon ", "sign"]
    assert server.requests[0]["stream"] is True
    assert server.stream_body.closed


@pytest.mark.asyncio
async def test_stream_translates_failure_before_first_piece() -> None:
    server = FakeLLMServer(status=429)

    with pytest.raises(LLMRateLimitedError):
        [piece async for piece in server.provider().stream(HI)]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("stream_error", "expected"),
    [
        (httpx2.ReadTimeout("slow"), LLMTimeoutError),
        (httpx2.RemoteProtocolError("connection dropped"), LLMUnavailableError),
    ],
)
async def test_stream_translates_failure_in_the_middle(
    stream_error: Exception, expected: type[LLMError]
) -> None:
    server = FakeLLMServer(pieces=["Your "], stream_error=stream_error)
    received: list[str] = []

    with pytest.raises(LLMError) as caught:
        async for piece in server.provider().stream(HI):
            received.append(piece)

    assert received == ["Your "]
    assert type(caught.value) is expected


@pytest.mark.asyncio
async def test_stream_closes_provider_connection_when_reader_stops_early() -> None:
    server = FakeLLMServer(pieces=["Your ", "Moon ", "sign"])
    stream = server.provider().stream(HI)

    first = await anext(stream)
    await stream.aclose()  # what happens when the customer disconnects

    assert first == "Your "
    assert server.stream_body.closed
