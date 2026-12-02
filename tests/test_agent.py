import json

import pytest
from fakes import ScriptedProvider, json_reply, text, tool_calls
from pydantic import BaseModel, Field

from ai_agent.agent.loop import (
    Agent,
    AgentEvent,
    AgentFinished,
    AgentStepLimitError,
    InvalidStructuredOutputError,
    ToolStarted,
)
from ai_agent.agent.tools import Tool, Toolbox
from ai_agent.llm.provider import ChatMessage, TextDelta

HI = [ChatMessage(role="user", content="hello")]


class LookupArgs(BaseModel):
    key: str = Field(min_length=1)


class LookupResult(BaseModel):
    value: str


class LookupTool(Tool[LookupArgs]):
    name = "lookup"
    description = "Look a key up."
    args_model = LookupArgs

    def __init__(self) -> None:
        self.seen: list[str] = []

    async def run(self, args: LookupArgs) -> BaseModel:
        self.seen.append(args.key)
        return LookupResult(value=f"value of {args.key}")


class Verdict(BaseModel):
    score: int = Field(ge=1, le=5)


def make(provider: ScriptedProvider, max_steps: int = 4) -> tuple[Agent, LookupTool]:
    tool = LookupTool()
    return Agent(provider, Toolbox([tool]), max_steps), tool


async def events_of(agent: Agent) -> list[AgentEvent]:
    return [event async for event in agent.stream_text(HI)]


# --- streaming ---


async def test_streams_text_then_finishes_when_no_tool_is_needed() -> None:
    agent, _ = make(ScriptedProvider([text("Tell me more")]))

    events = await events_of(agent)

    assert events == [
        TextDelta(text="Tell "),
        TextDelta(text="me "),
        TextDelta(text="more"),
        AgentFinished(text="Tell me more"),
    ]


async def test_runs_the_tool_and_sends_the_result_back_before_answering() -> None:
    provider = ScriptedProvider(
        [tool_calls(("lookup", '{"key": "team"}')), text("Done")]
    )
    agent, tool = make(provider)

    events = await events_of(agent)

    assert ToolStarted(name="lookup") in events
    assert events[-1] == AgentFinished(text="Done")
    assert tool.seen == ["team"]
    second_call = provider.calls[1].messages
    assert second_call[1].tool_calls[0].name == "lookup"  # the model's request ...
    assert second_call[2].role == "tool"  # ... and our answer to it
    assert second_call[2].tool_call_id == "call-0"
    assert json.loads(second_call[2].content) == {"value": "value of team"}


async def test_offers_its_tools_on_every_call() -> None:
    provider = ScriptedProvider([tool_calls(("lookup", '{"key": "a"}')), text("ok")])
    agent, _ = make(provider)

    await events_of(agent)

    assert [call.tools for call in provider.calls] == [["lookup"], ["lookup"]]


async def test_bad_arguments_go_back_to_the_model_so_it_can_fix_them() -> None:
    provider = ScriptedProvider(
        [
            tool_calls(("lookup", '{"key": ""}')),
            tool_calls(("lookup", '{"key": "team"}')),
            text("fixed"),
        ]
    )
    agent, tool = make(provider)

    events = await events_of(agent)

    assert events[-1] == AgentFinished(text="fixed")
    assert "key" in json.loads(provider.calls[1].messages[-1].content)["error"]
    assert tool.seen == ["team"]


async def test_unknown_tool_goes_back_to_the_model_as_an_error() -> None:
    provider = ScriptedProvider([tool_calls(("delete_everything", "{}")), text("ok")])
    agent, _ = make(provider)

    await events_of(agent)

    error = json.loads(provider.calls[1].messages[-1].content)["error"]
    assert error == "unknown tool 'delete_everything'"


async def test_stops_when_the_model_never_answers() -> None:
    looping: list[ChatMessage | Exception] = [
        tool_calls(("lookup", '{"key": "a"}')) for _ in range(10)
    ]
    provider = ScriptedProvider(looping)
    agent, _ = make(provider, max_steps=3)

    with pytest.raises(AgentStepLimitError):
        await events_of(agent)

    assert len(provider.calls) == 3


async def test_does_not_change_the_callers_messages() -> None:
    provider = ScriptedProvider([tool_calls(("lookup", '{"key": "a"}')), text("ok")])
    agent, _ = make(provider)
    messages = list(HI)

    [event async for event in agent.stream_text(messages)]

    assert messages == HI


# --- structured output ---


async def test_run_structured_returns_validated_output() -> None:
    provider = ScriptedProvider(
        [tool_calls(("lookup", '{"key": "a"}')), json_reply(Verdict(score=4))]
    )
    agent, _ = make(provider)

    verdict = await agent.run_structured(HI, Verdict)

    assert verdict == Verdict(score=4)
    assert [call.output_type for call in provider.calls] == [Verdict, Verdict]
    assert not any(call.streamed for call in provider.calls)


@pytest.mark.parametrize("content", ['{"score": 9}', "not json", '{"grade": 4}'])
async def test_run_structured_rejects_output_that_breaks_the_schema(
    content: str,
) -> None:
    agent, _ = make(ScriptedProvider([text(content)]))

    with pytest.raises(InvalidStructuredOutputError):
        await agent.run_structured(HI, Verdict)


async def test_run_structured_also_stops_at_the_step_limit() -> None:
    looping: list[ChatMessage | Exception] = [
        tool_calls(("lookup", '{"key": "a"}')) for _ in range(10)
    ]
    agent, _ = make(ScriptedProvider(looping), max_steps=2)

    with pytest.raises(AgentStepLimitError):
        await agent.run_structured(HI, Verdict)
