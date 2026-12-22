"""Any service that speaks the OpenAI chat format: OpenRouter, Groq, Gemini, a local Ollama."""

import json
from collections.abc import Sequence
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from virtual_loops import AssistantMessage, Message, Model, Reply, RulesMessage, ToolCall, ToolMessage, ToolSpec

from .guard import GUARD, clean_player_text, wrap_rules


def to_params(message: Message) -> list[dict[str, Any]]:
    if isinstance(message, AssistantMessage):
        return [message.raw]
    if isinstance(message, RulesMessage):
        return [{"role": "user", "content": wrap_rules(message.text)}]
    if isinstance(message, ToolMessage):
        return [{"role": "tool", "tool_call_id": result.id, "content": result.content} for result in message.results]
    return [{"role": "user", "content": clean_player_text(message.text)}]


def read_input(text: str) -> dict[str, Any]:
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        # Models do write broken JSON. An empty input is refused by the loop, and the model tries again.
        return {}
    return value if isinstance(value, dict) else {}


class NoRedirect(HTTPRedirectHandler):
    """urllib would carry the key along to another host."""

    def redirect_request(self, *_args: Any) -> None:
        return None


def assert_safe_url(base_url: str) -> None:
    url = urlsplit(base_url)
    if url.scheme != "https" and not (url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1")):
        raise ValueError("BASE_URL must start with https://, or the key would travel unencrypted.")


def create_openai_compatible(base_url: str, api_key: str, model: str) -> Model:
    assert_safe_url(base_url)
    opener = build_opener(NoRedirect)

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
            with opener.open(request, timeout=120) as response:
                choice = json.load(response)["choices"][0]
        except HTTPError as error:
            answer = error.read().decode(errors="replace")
            if api_key:
                answer = answer.replace(api_key, "***")
            raise RuntimeError(f"HTTP {error.code}: {answer[:500]!r}") from error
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
