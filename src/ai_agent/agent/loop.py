from collections.abc import AsyncGenerator
from dataclasses import dataclass

from pydantic import BaseModel, ValidationError

from ai_agent.agent.tools import Toolbox
from ai_agent.llm.provider import (
    ChatMessage,
    LLMError,
    LLMProvider,
    StreamEnd,
    TextDelta,
    ToolCall,
)


class AgentStepLimitError(LLMError):
    """The model kept calling tools without giving an answer."""


class InvalidStructuredOutputError(LLMError):
    """The model's JSON didn't match the schema it was given."""


@dataclass(frozen=True)
class ToolStarted:
    """The agent is about to run a tool (shown to the user as "searching your resume...")."""

    name: str


@dataclass(frozen=True)
class AgentFinished:
    """The final answer text (the TextDeltas before it, put together)."""

    text: str


AgentEvent = TextDelta | ToolStarted | AgentFinished


class Agent:
    """
    The tool loop: ask the model, run the tools it asks for, send the results back,
    repeat until it answers. At most `max_steps` model calls, so a confused model
    can't loop forever and burn the quota.
    """

    def __init__(self, provider: LLMProvider, toolbox: Toolbox, max_steps: int) -> None:
        self._provider = provider
        self._toolbox = toolbox
        self._max_steps = max_steps

    async def stream_text(
        self, messages: list[ChatMessage]
    ) -> AsyncGenerator[AgentEvent, None]:
        """
        Streams the answer as it's written. Tool rounds happen in between:
        TextDelta... (rare: text before a tool call), ToolStarted, ..., TextDelta..., AgentFinished
        """
        history = list(messages)  # a copy, so the caller's list is not changed
        for _ in range(self._max_steps):
            reply: ChatMessage | None = None
            async for event in self._provider.stream(history, self._toolbox.specs()):
                if isinstance(event, StreamEnd):
                    reply = event.message
                else:
                    yield event
            if reply is None:
                raise LLMError("stream ended without a final message")

            history.append(reply)
            if not reply.tool_calls:
                yield AgentFinished(text=reply.content)
                return
            for call in reply.tool_calls:
                yield ToolStarted(name=call.name)
                history.append(await self._tool_message(call))
        raise AgentStepLimitError(f"no answer after {self._max_steps} model calls")

    async def run_structured[OutputT: BaseModel](
        self, messages: list[ChatMessage], output_type: type[OutputT]
    ) -> OutputT:
        """The same loop without streaming; the final answer is JSON validated as `output_type`."""
        history = list(messages)
        for _ in range(self._max_steps):
            reply = await self._provider.complete(
                history, self._toolbox.specs(), output_type
            )
            history.append(reply)
            if not reply.tool_calls:
                try:
                    return output_type.model_validate_json(reply.content)
                except ValidationError as exc:
                    raise InvalidStructuredOutputError(
                        f"{output_type.__name__}: {exc.error_count()} errors"
                    ) from exc
            for call in reply.tool_calls:
                history.append(await self._tool_message(call))
        raise AgentStepLimitError(f"no answer after {self._max_steps} model calls")

    async def _tool_message(self, call: ToolCall) -> ChatMessage:
        result = await self._toolbox.execute(call)
        return ChatMessage(role="tool", tool_call_id=call.id, content=result)
