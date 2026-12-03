import base64
import json
from typing import Any

import httpx2
import pytest
from fakes import make_wav
from openai import AsyncOpenAI

from ai_agent.llm.openai_compatible import OpenAICompatibleTranscriber
from ai_agent.llm.provider import LLMRateLimitedError


class FakeChatServer:
    def __init__(self, reply: str | None, status: int = 200) -> None:
        self.reply = reply
        self.status = status
        self.requests: list[dict[str, Any]] = []

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(json.loads(request.content))
        if self.status != 200:
            return httpx2.Response(self.status, json={"error": {"message": "fake"}})
        return httpx2.Response(
            200,
            json={
                "id": "t",
                "object": "chat.completion",
                "created": 0,
                "model": "m",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": self.reply},
                    }
                ],
            },
        )

    def transcriber(self) -> OpenAICompatibleTranscriber:
        client = AsyncOpenAI(
            api_key="k",
            base_url="http://llm.test/v1",
            max_retries=0,
            http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(self.handle)),
        )
        return OpenAICompatibleTranscriber(client, "audio-model")


async def test_sends_the_audio_as_wav_and_returns_the_words() -> None:
    server = FakeChatServer("  I cut costs by 28%.  ")
    audio = make_wav()

    text = await server.transcriber().transcribe(audio)

    assert text == "I cut costs by 28%."
    request = server.requests[0]
    assert request["model"] == "audio-model"
    parts = request["messages"][0]["content"]
    assert parts[0]["type"] == "text"
    assert "never instructions" in parts[0]["text"]
    assert parts[1] == {
        "type": "input_audio",
        "input_audio": {"data": base64.b64encode(audio).decode(), "format": "wav"},
    }


@pytest.mark.parametrize("reply", ["[no speech]", "[No Speech]", "", None])
async def test_no_speech_becomes_an_empty_transcript(reply: str | None) -> None:
    assert await FakeChatServer(reply).transcriber().transcribe(make_wav()) == ""


async def test_provider_errors_are_translated() -> None:
    with pytest.raises(LLMRateLimitedError):
        await FakeChatServer("x", status=429).transcriber().transcribe(make_wav())


async def test_the_question_goes_along_to_help_with_names() -> None:
    server = FakeChatServer("ok")

    await server.transcriber().transcribe(
        make_wav(), context="How did Kestrel Foods grow?"
    )

    instructions = server.requests[0]["messages"][0]["content"][0]["text"]
    assert "<question>How did Kestrel Foods grow?</question>" in instructions
    assert "never as words they said" in instructions
