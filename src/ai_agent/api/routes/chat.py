from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, Field

from ai_agent.api.dependencies import get_llm_provider
from ai_agent.api.errors import llm_problem
from ai_agent.assistant.prompts import SYSTEM_PROMPT
from ai_agent.llm.provider import ChatMessage, LLMError, LLMProvider
from ai_agent.modules.auth import CurrentUserId

# Step-2 playground; the mock interview (M3) replaces it.
router = APIRouter(tags=["chat"])


def build_messages(user_message: str) -> list[ChatMessage]:
    return [
        ChatMessage(role="system", content=SYSTEM_PROMPT),
        ChatMessage(role="user", content=user_message),
    ]


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class ChatResponse(BaseModel):
    reply: str


@router.post("/chat")
async def chat(
    body: ChatRequest,
    user_id: CurrentUserId,
    provider: Annotated[LLMProvider, Depends(get_llm_provider)],
) -> ChatResponse:
    reply = await provider.complete(build_messages(body.message))
    return ChatResponse(reply=reply)


@router.post("/chat/stream", response_class=EventSourceResponse)
async def chat_stream(
    body: ChatRequest,
    user_id: CurrentUserId,
    provider: Annotated[LLMProvider, Depends(get_llm_provider)],
) -> AsyncIterator[ServerSentEvent]:
    """
    Events, in order:
      event: token  data: {"text": "Your Moon"}   (many)
      event: done   data: {}                      (success)
      event: error  data: {Problem Details}       (failure, instead of done)
    """
    try:
        async for text in provider.stream(build_messages(body.message)):
            yield ServerSentEvent(event="token", data={"text": text})
    except LLMError as exc:
        # The 200 status line is already sent, so the failure travels as an event.
        problem = llm_problem(exc, "/chat/stream")
        yield ServerSentEvent(event="error", data=problem.model_dump(exclude_none=True))
        return
    yield ServerSentEvent(event="done", data={})
