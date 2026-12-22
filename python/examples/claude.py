from collections.abc import Sequence

import anthropic
from anthropic.types import MessageParam

from virtual_loops import AssistantMessage, Message, Model, Reply, RulesMessage, ToolCall, ToolMessage, ToolSpec

from .guard import GUARD, clean_player_text, wrap_rules


def to_param(message: Message) -> MessageParam:
    if isinstance(message, AssistantMessage):
        return {"role": "assistant", "content": message.raw}
    if isinstance(message, RulesMessage):
        return {"role": "user", "content": wrap_rules(message.text)}
    if isinstance(message, ToolMessage):
        return {
            "role": "user",
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": result.id,
                    "content": result.content,
                    "is_error": result.is_error,
                }
                for result in message.results
            ],
        }
    return {"role": "user", "content": clean_player_text(message.text)}


def create_claude(model: str) -> Model:
    client = anthropic.Anthropic()

    def ask(history: Sequence[Message], tools: Sequence[ToolSpec]) -> Reply:
        response = client.messages.create(
            model=model,
            max_tokens=16_000,
            cache_control={"type": "ephemeral"},
            system=GUARD,
            tools=[
                {"name": tool.name, "description": tool.description, "input_schema": tool.input_schema}
                for tool in tools
            ],
            messages=[to_param(message) for message in history],
        )
        if response.stop_reason not in ("end_turn", "tool_use"):
            raise RuntimeError(f"Claude stopped early: {response.stop_reason}")

        return Reply(
            text="\n".join(block.text for block in response.content if block.type == "text"),
            calls=[
                ToolCall(block.id, block.name, block.input) for block in response.content if block.type == "tool_use"
            ],
            raw=response.content,
        )

    return ask
