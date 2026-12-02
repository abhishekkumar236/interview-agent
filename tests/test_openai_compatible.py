import json
from collections.abc import AsyncIterator
from typing import Any

import httpx2
import pytest
from openai import AsyncOpenAI
from pydantic import BaseModel

from ai_agent.llm.openai_compatible import OpenAICompatibleProvider
from ai_agent.llm.provider import (
    ChatMessage,
    LLMError,
    LLMRateLimitedError,
    LLMTimeoutError,
    LLMUnavailableError,
    StreamEnd,
    StreamEvent,
    TextDelta,
    ToolCall,
    ToolSpec,
)

HI = [ChatMessage(role="user", content="hi")]
SEARCH = ToolSpec(
    name="search_resume",
    description="Search the resume.",
    parameters={"type": "object", "properties": {"query": {"type": "string"}}},
)
SIGNATURE = {"google": {"thought_signature": "abc123"}}


class FakeStreamBody(httpx2.AsyncByteStream):
    """A streamed reply: one SSE chunk per delta, then [DONE] (or `error` instead)."""

    def __init__(self, deltas: list[dict[str, Any]], error: Exception | None) -> None:
        self.deltas = deltas
        self.error = error
        self.closed = False

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for delta in self.deltas:
            chunk = {
                "id": "test",
                "object": "chat.completion.chunk",
                "created": 0,
                "model": "test-model",
                "choices": [{"index": 0, "delta": delta, "finish_reason": None}],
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
        tool_calls: list[dict[str, Any]] | None = None,
        pieces: list[str] | None = None,
        deltas: list[dict[str, Any]] | None = None,
        stream_error: Exception | None = None,
    ) -> None:
        self.reply = reply
        self.status = status
        self.error = error
        self.tool_calls = tool_calls
        stream = (
            deltas if deltas is not None else [{"content": p} for p in pieces or []]
        )
        self.stream_body = FakeStreamBody(stream, stream_error)
        self.requests: list[dict[str, Any]] = []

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
        message: dict[str, Any] = {"role": "assistant", "content": self.reply}
        if self.tool_calls:
            message["tool_calls"] = self.tool_calls
        return httpx2.Response(
            200,
            json={
                "id": "test",
                "object": "chat.completion",
                "created": 0,
                "model": "test-model",
                "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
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


async def collect(
    provider: OpenAICompatibleProvider, tools: list[ToolSpec] | None = None
) -> list[StreamEvent]:
    return [event async for event in provider.stream(HI, tools)]


# --- complete ---


async def test_complete_sends_each_role_and_returns_the_message() -> None:
    server = FakeLLMServer(reply="hello")

    reply = await server.provider().complete(
        [
            ChatMessage(role="system", content="be brief"),
            ChatMessage(role="user", content="hi"),
            ChatMessage(role="assistant", content="hello"),
        ]
    )

    assert reply == ChatMessage(role="assistant", content="hello")
    assert server.requests[0]["model"] == "test-model"
    assert server.requests[0]["messages"] == [
        {"role": "system", "content": "be brief"},
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": "hello"},
    ]


async def test_complete_raises_when_model_returns_nothing() -> None:
    with pytest.raises(LLMError):
        await FakeLLMServer(reply=None).provider().complete(HI)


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


async def test_complete_leaves_out_tools_and_response_format_when_not_given() -> None:
    server = FakeLLMServer()

    await server.provider().complete(HI)

    assert "tools" not in server.requests[0]
    assert "response_format" not in server.requests[0]


async def test_complete_sends_tool_specs() -> None:
    server = FakeLLMServer()

    await server.provider().complete(HI, [SEARCH])

    assert server.requests[0]["tools"] == [
        {
            "type": "function",
            "function": {
                "name": "search_resume",
                "description": "Search the resume.",
                "parameters": {
                    "type": "object",
                    "properties": {"query": {"type": "string"}},
                },
            },
        }
    ]


class Score(BaseModel):
    score: int


async def test_complete_asks_for_json_matching_the_output_type() -> None:
    server = FakeLLMServer(reply='{"score": 4}')

    reply = await server.provider().complete(HI, output_type=Score)

    assert server.requests[0]["response_format"] == {
        "type": "json_schema",
        "json_schema": {
            "name": "Score",
            "schema": Score.model_json_schema(),
            "strict": True,
        },
    }
    assert reply.content == '{"score": 4}'


async def test_complete_returns_tool_calls_and_keeps_provider_extra() -> None:
    server = FakeLLMServer(
        reply=None,
        tool_calls=[
            {
                "id": "call-1",
                "type": "function",
                "function": {
                    "name": "search_resume",
                    "arguments": '{"query": "sales"}',
                },
                "extra_content": SIGNATURE,
            }
        ],
    )

    reply = await server.provider().complete(HI, [SEARCH])

    assert reply.tool_calls == [
        ToolCall(
            id="call-1",
            name="search_resume",
            arguments='{"query": "sales"}',
            provider_extra=SIGNATURE,
        )
    ]


async def test_tool_calls_and_results_go_back_in_openai_format() -> None:
    server = FakeLLMServer()
    call = ToolCall(
        id="call-1", name="search_resume", arguments="{}", provider_extra=SIGNATURE
    )

    await server.provider().complete(
        [
            ChatMessage(role="user", content="ask me"),
            ChatMessage(role="assistant", tool_calls=[call]),
            ChatMessage(role="tool", tool_call_id="call-1", content='{"results": []}'),
        ]
    )

    assert server.requests[0]["messages"] == [
        {"role": "user", "content": "ask me"},
        {
            "role": "assistant",
            "tool_calls": [
                {
                    "id": "call-1",
                    "type": "function",
                    "function": {"name": "search_resume", "arguments": "{}"},
                    # Gemini 3 rejects the next request without its thought signature.
                    "extra_content": SIGNATURE,
                }
            ],
        },
        {"role": "tool", "tool_call_id": "call-1", "content": '{"results": []}'},
    ]


# --- stream ---


async def test_stream_yields_text_then_the_whole_message_and_closes_connection() -> (
    None
):
    server = FakeLLMServer(pieces=["Tell ", "me ", "more"])

    events = await collect(server.provider())

    assert events == [
        TextDelta(text="Tell "),
        TextDelta(text="me "),
        TextDelta(text="more"),
        StreamEnd(message=ChatMessage(role="assistant", content="Tell me more")),
    ]
    assert server.requests[0]["stream"] is True
    assert server.stream_body.closed


async def test_stream_puts_openai_tool_call_fragments_back_together() -> None:
    """OpenAI sends id + name first, then the arguments in pieces, all with index 0."""
    server = FakeLLMServer(
        deltas=[
            {
                "tool_calls": [
                    {
                        "index": 0,
                        "id": "call-1",
                        "type": "function",
                        "function": {"name": "search_resume", "arguments": ""},
                    }
                ]
            },
            {"tool_calls": [{"index": 0, "function": {"arguments": '{"que'}}]},
            {"tool_calls": [{"index": 0, "function": {"arguments": 'ry": "sales"}'}}]},
        ]
    )

    events = await collect(server.provider(), [SEARCH])

    assert events == [
        StreamEnd(
            message=ChatMessage(
                role="assistant",
                tool_calls=[
                    ToolCall(
                        id="call-1",
                        name="search_resume",
                        arguments='{"query": "sales"}',
                    )
                ],
            )
        )
    ]
    assert server.requests[0]["tools"][0]["function"]["name"] == "search_resume"


async def test_stream_handles_geminis_whole_calls_with_null_index() -> None:
    """Gemini sends each call whole, index 0 as null, with its thought signature."""
    server = FakeLLMServer(
        deltas=[
            {
                "tool_calls": [
                    {
                        "index": None,
                        "id": "a",
                        "type": "function",
                        "function": {
                            "name": "search_resume",
                            "arguments": '{"query": "x"}',
                        },
                        "extra_content": SIGNATURE,
                    }
                ]
            },
            {
                "tool_calls": [
                    {
                        "index": 1,
                        "id": "b",
                        "type": "function",
                        "function": {
                            "name": "search_resume",
                            "arguments": '{"query": "y"}',
                        },
                    }
                ]
            },
        ]
    )

    events = await collect(server.provider(), [SEARCH])

    end = events[-1]
    assert isinstance(end, StreamEnd)
    assert [(c.id, c.arguments, c.provider_extra) for c in end.message.tool_calls] == [
        ("a", '{"query": "x"}', SIGNATURE),
        ("b", '{"query": "y"}', None),
    ]


async def test_stream_keeps_apart_two_calls_that_both_lack_an_index() -> None:
    server = FakeLLMServer(
        deltas=[
            {
                "tool_calls": [
                    {
                        "index": None,
                        "id": "a",
                        "type": "function",
                        "function": {"name": "search_resume", "arguments": "{}"},
                    }
                ]
            },
            {
                "tool_calls": [
                    {
                        "index": None,
                        "id": "b",
                        "type": "function",
                        "function": {"name": "search_resume", "arguments": "{}"},
                    }
                ]
            },
        ]
    )

    end = (await collect(server.provider(), [SEARCH]))[-1]

    assert isinstance(end, StreamEnd)
    assert [c.id for c in end.message.tool_calls] == ["a", "b"]


async def test_stream_raises_when_model_returns_nothing() -> None:
    with pytest.raises(LLMError):
        await collect(FakeLLMServer(deltas=[]).provider())


async def test_stream_translates_failure_before_first_piece() -> None:
    with pytest.raises(LLMRateLimitedError):
        await collect(FakeLLMServer(status=429).provider())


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
    server = FakeLLMServer(pieces=["Tell "], stream_error=stream_error)
    received: list[StreamEvent] = []

    with pytest.raises(LLMError) as caught:
        async for event in server.provider().stream(HI):
            received.append(event)

    assert received == [TextDelta(text="Tell ")]
    assert type(caught.value) is expected


async def test_stream_closes_provider_connection_when_reader_stops_early() -> None:
    server = FakeLLMServer(pieces=["Tell ", "me ", "more"])
    stream = server.provider().stream(HI)

    first = await anext(stream)
    await stream.aclose()  # what happens when the user disconnects

    assert first == TextDelta(text="Tell ")
    assert server.stream_body.closed
