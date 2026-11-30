import json
from collections.abc import AsyncGenerator

import pytest
from fastapi import FastAPI
from helpers import bearer, create_account
from httpx import AsyncClient

from ai_agent.api.dependencies import get_llm_provider
from ai_agent.assistant.prompts import SYSTEM_PROMPT
from ai_agent.llm.provider import (
    ChatMessage,
    LLMError,
    LLMProvider,
    LLMRateLimitedError,
    LLMTimeoutError,
)


class FakeProvider(LLMProvider):
    def __init__(
        self, error: Exception | None = None, pieces: list[str] | None = None
    ) -> None:
        self.error = error
        self.pieces = pieces or []
        self.received: list[ChatMessage] = []

    async def complete(self, messages: list[ChatMessage]) -> str:
        self.received = messages
        if self.error is not None:
            raise self.error
        return "fake reply"

    async def stream(self, messages: list[ChatMessage]) -> AsyncGenerator[str, None]:
        """Yields `pieces`, then raises `error` if one is set (a mid-stream failure)."""
        self.received = messages
        for piece in self.pieces:
            yield piece
        if self.error is not None:
            raise self.error


@pytest.fixture
async def headers(client: AsyncClient) -> dict[str, str]:
    return bearer(await create_account(client))


def use_provider(app: FastAPI, provider: LLMProvider) -> None:
    app.dependency_overrides[get_llm_provider] = lambda: provider


def parse_events(body: str) -> list[tuple[str, object]]:
    """'event: token\\ndata: {"text": "Hi"}\\n\\n' -> [("token", {"text": "Hi"})]"""
    events: list[tuple[str, object]] = []
    for block in body.strip().split("\n\n"):
        fields = dict(
            line.split(": ", 1) for line in block.splitlines() if ": " in line
        )
        if "event" in fields:  # skips keep-alive comments
            events.append((fields["event"], json.loads(fields["data"])))
    return events


async def test_chat_requires_sign_in(client: AsyncClient, app: FastAPI) -> None:
    use_provider(app, FakeProvider())

    chat = await client.post("/chat", json={"message": "hi"})
    stream = await client.post("/chat/stream", json={"message": "hi"})

    assert chat.status_code == stream.status_code == 401


async def test_chat_returns_model_reply(
    client: AsyncClient, app: FastAPI, headers: dict[str, str]
) -> None:
    fake = FakeProvider()
    use_provider(app, fake)

    response = await client.post("/chat", json={"message": "hi"}, headers=headers)

    assert response.status_code == 200
    assert response.json() == {"reply": "fake reply"}
    assert fake.received[-1] == ChatMessage(role="user", content="hi")


async def test_chat_sends_system_prompt_first(
    client: AsyncClient, app: FastAPI, headers: dict[str, str]
) -> None:
    fake = FakeProvider()
    use_provider(app, fake)

    await client.post("/chat", json={"message": "hi"}, headers=headers)

    assert fake.received[0] == ChatMessage(role="system", content=SYSTEM_PROMPT)


@pytest.mark.parametrize(("length", "status"), [(0, 422), (4000, 200), (4001, 422)])
async def test_chat_message_length_limits(
    client: AsyncClient, app: FastAPI, headers: dict[str, str], length: int, status: int
) -> None:
    use_provider(app, FakeProvider())

    response = await client.post(
        "/chat", json={"message": "a" * length}, headers=headers
    )

    assert response.status_code == status


async def test_chat_returns_problem_details_when_model_times_out(
    client: AsyncClient, app: FastAPI, headers: dict[str, str]
) -> None:
    use_provider(app, FakeProvider(error=LLMTimeoutError("slow")))

    response = await client.post("/chat", json={"message": "hi"}, headers=headers)

    assert response.status_code == 504
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json() == {
        "type": "about:blank",
        "title": "The assistant took too long to answer.",
        "status": 504,
        "code": "llm_timeout",
    }


async def test_chat_returns_503_when_provider_rate_limits(
    client: AsyncClient, app: FastAPI, headers: dict[str, str]
) -> None:
    use_provider(app, FakeProvider(error=LLMRateLimitedError("429")))

    response = await client.post("/chat", json={"message": "hi"}, headers=headers)

    assert response.status_code == 503
    assert response.json()["code"] == "llm_rate_limited"


async def test_chat_returns_502_for_other_model_errors(
    client: AsyncClient, app: FastAPI, headers: dict[str, str]
) -> None:
    use_provider(app, FakeProvider(error=LLMError("model returned no text")))

    response = await client.post("/chat", json={"message": "hi"}, headers=headers)

    assert response.status_code == 502
    assert response.json()["code"] == "llm_error"
    assert "no text" not in response.text  # internal details stay in the logs


async def test_chat_stream_sends_tokens_then_done(
    client: AsyncClient, app: FastAPI, headers: dict[str, str]
) -> None:
    fake = FakeProvider(pieces=["Tell ", "me ", "about"])
    use_provider(app, fake)

    response = await client.post(
        "/chat/stream", json={"message": "hi"}, headers=headers
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert parse_events(response.text) == [
        ("token", {"text": "Tell "}),
        ("token", {"text": "me "}),
        ("token", {"text": "about"}),
        ("done", {}),
    ]
    assert fake.received[0].role == "system"


async def test_chat_stream_sends_error_event_instead_of_done_when_model_fails_midway(
    client: AsyncClient, app: FastAPI, headers: dict[str, str]
) -> None:
    use_provider(app, FakeProvider(pieces=["Tell "], error=LLMTimeoutError("slow")))

    response = await client.post(
        "/chat/stream", json={"message": "hi"}, headers=headers
    )

    assert response.status_code == 200  # already sent before the failure
    assert parse_events(response.text) == [
        ("token", {"text": "Tell "}),
        (
            "error",
            {
                "type": "about:blank",
                "title": "The assistant took too long to answer.",
                "status": 504,
                "code": "llm_timeout",
            },
        ),
    ]


async def test_chat_stream_sends_error_event_when_model_fails_before_any_token(
    client: AsyncClient, app: FastAPI, headers: dict[str, str]
) -> None:
    use_provider(app, FakeProvider(error=LLMRateLimitedError("429")))

    response = await client.post(
        "/chat/stream", json={"message": "hi"}, headers=headers
    )

    events = parse_events(response.text)
    assert len(events) == 1
    assert events[0][0] == "error"
    assert "llm_rate_limited" in json.dumps(events[0][1])


async def test_chat_stream_rejects_empty_message_before_streaming(
    client: AsyncClient, app: FastAPI, headers: dict[str, str]
) -> None:
    use_provider(app, FakeProvider())

    response = await client.post("/chat/stream", json={"message": ""}, headers=headers)

    assert response.status_code == 422
