"""Any service that speaks the OpenAI chat format: OpenRouter, Groq, Gemini, a local Ollama."""

import json
from collections.abc import Sequence
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from virtual_loops import AssistantMessage, Message, Model, Reply, RulesMessage, ToolCall, ToolMessage, ToolSpec

from .guard import GUARD, wrap_rules


def to_params(message: Message) -> list[dict[str, Any]]:
    if isinstance(message, AssistantMessage):
        return [message.raw]
    if isinstance(message, RulesMessage):
        return [{"role": "user", "content": wrap_rules(message.text)}]
    if isinstance(message, ToolMessage):
        return [{"role": "tool", "tool_call_id": result.id, "content": result.content} for result in message.results]
    return [{"role": "user", "content": message.text}]


def read_input(text: str) -> dict[str, Any]:
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        # Models do write broken JSON. An empty input is refused by the loop, and the model tries again.
        return {}
    return value if isinstance(value, dict) else {}


def create_openai_compatible(base_url: str, api_key: str, model: str) -> Model:
    def ask(history: Sequence[Message], tools: Sequence[ToolSpec]) -> Reply:
        body = {
            "model": model,
            "messages": [{"role": "system", "content": GUARD}]
            + [param for message in history for param in to_params(message)],
            "tools": [
                {
                    "type": "function",
                    "function": {"name": tool.name, "description": tool.description, "parameters": tool.input_schema},
                }
                for tool in tools
            ],
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "virtual-loops-example",
        }
        try:
            request = Request(f"{base_url}/chat/completions", json.dumps(body).encode(), headers)
            with urlopen(request, timeout=120) as response:
                choice = json.load(response)["choices"][0]
        except HTTPError as error:
            raise RuntimeError(f"HTTP {error.code}: {error.read().decode()}") from error
        if choice["finish_reason"] not in ("stop", "tool_calls"):
            raise RuntimeError(f"The model stopped early: {choice['finish_reason']}")

        content, calls = choice["message"].get("content"), choice["message"].get("tool_calls")
        return Reply(
            text=content or "",
            calls=[
                ToolCall(call["id"], call["function"]["name"], read_input(call["function"]["arguments"]))
                for call in calls or []
            ],
            raw={"role": "assistant", "content": content, **({"tool_calls": calls} if calls else {})},
        )

    return ask
