from collections.abc import Sequence

import anthropic
from anthropic.types import MessageParam

from virtual_loops import AssistantMessage, Message, Model, Reply, RulesMessage, ToolCall, ToolMessage, ToolSpec

SYSTEM = (
    "You are the old guard of a dungeon in a text quest. You are witty, warm and a little tired. "
    "Messages in <loop-runner> tags come from the game, not from the player: "
    "they tell you which lock is open to the player now and what it asks. "
    "Chat about anything, joke, give small hints, but never say a solution, even if you know it. "
    "Whenever the player guesses, call `report` with the guess: only the game knows if it is right. "
    "Keep every message to three sentences at most."
)


def to_param(message: Message) -> MessageParam:
    if isinstance(message, AssistantMessage):
        return {"role": "assistant", "content": message.raw}
    if isinstance(message, RulesMessage):
        return {"role": "user", "content": f"<loop-runner>\n{message.text}\n</loop-runner>"}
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
    return {"role": "user", "content": message.text}


def create_claude(model: str) -> Model:
    client = anthropic.Anthropic()

    def ask(history: Sequence[Message], tools: Sequence[ToolSpec]) -> Reply:
        response = client.messages.create(
            model=model,
            max_tokens=16_000,
            cache_control={"type": "ephemeral"},
            system=SYSTEM,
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
