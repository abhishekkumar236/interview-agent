import json
from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, ValidationError

from ai_agent.llm.provider import ToolCall, ToolSpec


class Tool[ArgsT: BaseModel](ABC):
    """A function the model may ask us to run. Subclasses set the three fields below."""

    name: str
    description: str  # the model reads this to decide when to call the tool
    args_model: type[ArgsT]  # validates the model's arguments; its JSON Schema is sent

    @abstractmethod
    async def run(self, args: ArgsT) -> BaseModel: ...

    def spec(self) -> ToolSpec:
        return ToolSpec(
            name=self.name,
            description=self.description,
            parameters=self.args_model.model_json_schema(),
        )


class ToolError(BaseModel):
    """A result that tells the model what went wrong, so it can adjust."""

    error: str


class Toolbox:
    """The tools one agent may use, looked up by name."""

    def __init__(self, tools: list[Tool[Any]]) -> None:
        self._tools = {tool.name: tool for tool in tools}

    def specs(self) -> list[ToolSpec]:
        return [tool.spec() for tool in self._tools.values()]

    async def execute(self, call: ToolCall) -> str:
        """
        Runs one tool call and returns the result as JSON text for the model.
        Mistakes the model can fix go back to it instead of failing the request:
        unknown tool -> '{"error": "unknown tool 'foo'"}'
        """
        tool = self._tools.get(call.name)
        if tool is None:
            return self._error(f"unknown tool '{call.name}'")

        try:
            args = tool.args_model.model_validate_json(call.arguments or "{}")
        except ValidationError as exc:
            problems = "; ".join(
                f"{'.'.join(str(part) for part in error['loc']) or 'arguments'}: {error['msg']}"
                for error in exc.errors()
            )
            return self._error(f"invalid arguments: {problems}")

        result = await tool.run(args)
        return result.model_dump_json()

    def _error(self, message: str) -> str:
        return json.dumps({"error": message})
