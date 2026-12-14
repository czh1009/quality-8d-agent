"""OpenAI-compatible LLM client (Zhipu GLM default) and offline scripted test client."""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

import openai

from ..config import Settings


@dataclass
class ToolCallRequest:
    """Normalized tool-call request parsed from an LLM assistant message."""

    id: str
    name: str
    arguments: dict[str, Any]
    raw_arguments: str = ""
    parse_error: str | None = None


@dataclass
class LLMResponse:
    """Normalized response returned by any LLMClientProtocol implementation."""

    content: str
    tool_calls: list[ToolCallRequest] = field(default_factory=list)
    model: str = ""
    usage: dict[str, int] = field(default_factory=dict)
    raw_message: dict[str, Any] = field(default_factory=dict)


class LLMClientProtocol(Protocol):
    """Protocol implemented by live and scripted LLM clients."""

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        response_format: dict[str, Any] | None = None,
        temperature: float = 0.1,
    ) -> LLMResponse: ...


def _build_raw_assistant_message(content: str, tool_calls: list[ToolCallRequest]) -> dict[str, Any]:
    raw_message: dict[str, Any] = {"role": "assistant", "content": content}
    if tool_calls:
        raw_message["tool_calls"] = [
            {
                "id": tc.id,
                "type": "function",
                "function": {
                    "name": tc.name,
                    "arguments": tc.raw_arguments
                    if tc.raw_arguments
                    else json.dumps(tc.arguments, ensure_ascii=False),
                },
            }
            for tc in tool_calls
        ]
    return raw_message


class OpenAICompatibleClient:
    """OpenAI-compatible chat completions client (Zhipu glm-4-flash default)."""

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://open.bigmodel.cn/api/paas/v4/",
        model: str = "glm-4-flash",
        timeout: float = 60.0,
    ) -> None:
        if not api_key or not api_key.strip():
            raise ValueError("API key is required for OpenAICompatibleClient")
        self._api_key = api_key.strip()
        self.base_url = base_url
        self.model = model
        self.timeout = timeout
        self._client = openai.OpenAI(
            api_key=self._api_key,
            base_url=self.base_url,
            timeout=self.timeout,
        )

    def __repr__(self) -> str:
        return (
            f"OpenAICompatibleClient(base_url={self.base_url!r}, "
            f"model={self.model!r}, timeout={self.timeout!r})"
        )

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        response_format: dict[str, Any] | None = None,
        temperature: float = 0.1,
    ) -> LLMResponse:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
        }
        if tools:
            kwargs["tools"] = tools
            if tool_choice is not None:
                kwargs["tool_choice"] = tool_choice
        if response_format is not None:
            kwargs["response_format"] = response_format

        try:
            response = self._client.chat.completions.create(**kwargs)
        except Exception as exc:
            err_msg = str(exc)
            if self._api_key and self._api_key in err_msg:
                err_msg = err_msg.replace(self._api_key, "[REDACTED]")
                raise RuntimeError(f"LLM API request failed: {err_msg}") from None
            raise

        choice = response.choices[0]
        msg = choice.message
        content = msg.content or ""

        parsed_tool_calls: list[ToolCallRequest] = []
        raw_tc_payloads: list[dict[str, Any]] = []
        if getattr(msg, "tool_calls", None):
            for idx, tc in enumerate(msg.tool_calls):
                tc_id = getattr(tc, "id", None) or f"call_{idx}"
                fn = tc.function
                fn_name = getattr(fn, "name", "") or ""
                raw_args = getattr(fn, "arguments", None) or ""
                parsed_args: dict[str, Any] = {}
                parse_error: str | None = None
                if raw_args.strip():
                    try:
                        loaded = json.loads(raw_args)
                        if isinstance(loaded, dict):
                            parsed_args = loaded
                        else:
                            parse_error = (
                                f"Tool arguments must be a JSON object, got {type(loaded).__name__}"
                            )
                    except json.JSONDecodeError as exc:
                        parse_error = str(exc)
                parsed_tool_calls.append(
                    ToolCallRequest(
                        id=tc_id,
                        name=fn_name,
                        arguments=parsed_args,
                        raw_arguments=raw_args,
                        parse_error=parse_error,
                    )
                )
                raw_tc_payloads.append(
                    {
                        "id": tc_id,
                        "type": "function",
                        "function": {
                            "name": fn_name,
                            "arguments": raw_args if raw_args else "{}",
                        },
                    }
                )

        raw_message: dict[str, Any] = {"role": "assistant", "content": content}
        if raw_tc_payloads:
            raw_message["tool_calls"] = raw_tc_payloads

        usage_dict: dict[str, int] = {}
        if getattr(response, "usage", None) is not None:
            usage_dict = {
                "prompt_tokens": int(getattr(response.usage, "prompt_tokens", 0) or 0),
                "completion_tokens": int(getattr(response.usage, "completion_tokens", 0) or 0),
                "total_tokens": int(getattr(response.usage, "total_tokens", 0) or 0),
            }

        return LLMResponse(
            content=content,
            tool_calls=parsed_tool_calls,
            model=getattr(response, "model", None) or self.model,
            usage=usage_dict,
            raw_message=raw_message,
        )


ScriptItem = LLMResponse | Callable[[list[dict[str, Any]], list[dict[str, Any]] | None], LLMResponse]


class ScriptedLLMClient:
    """Deterministic offline LLM client for tests and scripted evaluations."""

    def __init__(
        self,
        script: list[ScriptItem] | None = None,
        handler: Callable[[list[dict[str, Any]], list[dict[str, Any]] | None], LLMResponse] | None = None,
    ) -> None:
        self._script: list[ScriptItem] = list(script) if script is not None else []
        self._handler = handler
        self.calls: list[dict[str, Any]] = []

    def __repr__(self) -> str:
        return f"ScriptedLLMClient(remaining={len(self._script)}, has_handler={self._handler is not None})"

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        response_format: dict[str, Any] | None = None,
        temperature: float = 0.1,
    ) -> LLMResponse:
        self.calls.append(
            {
                "messages": copy.deepcopy(messages),
                "tools": copy.deepcopy(tools),
                "tool_choice": copy.deepcopy(tool_choice),
                "response_format": copy.deepcopy(response_format),
                "temperature": temperature,
            }
        )
        if self._script:
            item = self._script.pop(0)
            resp = item(messages, tools) if callable(item) else item
        elif self._handler is not None:
            resp = self._handler(messages, tools)
        else:
            raise RuntimeError("ScriptedLLMClient exhausted scripted responses and no handler is provided.")

        if not resp.raw_message:
            resp = LLMResponse(
                content=resp.content,
                tool_calls=list(resp.tool_calls),
                model=resp.model or "scripted",
                usage=dict(resp.usage),
                raw_message=_build_raw_assistant_message(resp.content, resp.tool_calls),
            )
        return resp


def create_llm_client(settings: Settings) -> LLMClientProtocol:
    """Instantiate live OpenAI-compatible client from Settings without exposing API keys."""
    api_key = settings.resolve_api_key()
    if not api_key:
        raise RuntimeError(
            "Missing LLM API key. Set ZHIPU_API_KEY, GLM_API_KEY, or LLM_API_KEY in backend/.env "
            "or environment variables before running in live mode."
        )
    return OpenAICompatibleClient(
        api_key=api_key,
        base_url=settings.llm_base_url,
        model=settings.llm_model,
        timeout=settings.request_timeout_seconds,
    )
