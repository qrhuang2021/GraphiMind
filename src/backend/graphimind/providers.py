from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any

import httpx

from graphimind.settings import Settings

REQUEST_TIMEOUT_SECONDS = 90.0


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]
    raw_arguments: str


@dataclass(frozen=True)
class ChatCompletionResult:
    content: str
    endpoint: str
    payload: dict[str, Any]
    response_json: dict[str, Any]
    duration_ms: int
    tool_calls: list[ToolCall] | None = None


class JiekouChatError(RuntimeError):
    def __init__(
        self,
        message: str,
        endpoint: str,
        payload: dict[str, Any],
        duration_ms: int | None = None,
    ) -> None:
        super().__init__(message)
        self.endpoint = endpoint
        self.payload = payload
        self.duration_ms = duration_ms


@dataclass
class JiekouChatClient:
    settings: Settings

    @classmethod
    def from_env(cls) -> JiekouChatClient:
        return cls(Settings.from_env())

    def create_chat_completion(
        self,
        messages: list[dict[str, Any]],
        model: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        response_format: dict[str, Any] | None = None,
        max_tokens: int = 1024,
        temperature: float = 0.7,
    ) -> ChatCompletionResult:
        endpoint = _chat_completion_endpoint(self.settings)
        payload: dict[str, Any] = {
            "model": model or self.settings.default_generation_model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        _apply_tool_payload(self.settings, payload, tools, tool_choice)
        if response_format is not None:
            payload["response_format"] = response_format

        if not self.settings.jiekou_api_key:
            raise JiekouChatError(
                "JIEKOU_API_KEY is not configured",
                endpoint=endpoint,
                payload=payload,
                duration_ms=0,
            )

        headers = {
            "Authorization": f"Bearer {self.settings.jiekou_api_key}",
            "Content-Type": "application/json",
        }
        started = time.perf_counter()
        try:
            response = _post_with_retry(endpoint, payload, headers)
            duration_ms = _elapsed_ms(started)
            data = response.json()
            message = data["choices"][0]["message"]
            content = message.get("content") or ""
            if not isinstance(content, str):
                raise ValueError("Jiekou response content is not a string")
            return ChatCompletionResult(
                content=content,
                endpoint=endpoint,
                payload=payload,
                response_json=data,
                duration_ms=duration_ms,
                tool_calls=_parse_tool_calls(message),
            )
        except Exception as exc:  # noqa: BLE001 - normalized for API logging.
            if isinstance(exc, JiekouChatError):
                raise
            raise JiekouChatError(
                str(exc),
                endpoint=endpoint,
                payload=payload,
                duration_ms=_elapsed_ms(started),
            ) from exc


def _chat_completion_endpoint(settings: Settings) -> str:
    if settings.jiekou_chat_url:
        return settings.jiekou_chat_url.rstrip("/")

    base_url = settings.jiekou_base_url.rstrip("/")
    if base_url.endswith("/chat/completions"):
        return base_url
    if base_url.endswith("/v1"):
        return f"{base_url}/chat/completions"
    return f"{base_url}/v1/chat/completions"


def _apply_tool_payload(
    settings: Settings,
    payload: dict[str, Any],
    tools: list[dict[str, Any]] | None,
    tool_choice: str | dict[str, Any] | None,
) -> None:
    if not tools:
        return

    if settings.jiekou_tool_mode == "functions":
        payload["functions"] = [_legacy_function_spec(tool) for tool in tools]
        if tool_choice is not None:
            payload["function_call"] = _legacy_function_choice(tool_choice)
        return

    payload["tools"] = tools
    if tool_choice is not None:
        payload["tool_choice"] = tool_choice


def _legacy_function_spec(tool: dict[str, Any]) -> dict[str, Any]:
    if tool.get("type") == "function" and isinstance(tool.get("function"), dict):
        return tool["function"]
    return tool


def _legacy_function_choice(
    tool_choice: str | dict[str, Any],
) -> str | dict[str, str]:
    if isinstance(tool_choice, str):
        return tool_choice
    function = tool_choice.get("function")
    if isinstance(function, dict) and isinstance(function.get("name"), str):
        return {"name": function["name"]}
    return "auto"


def _parse_tool_calls(message: dict[str, Any]) -> list[ToolCall]:
    modern_calls = message.get("tool_calls")
    if isinstance(modern_calls, list):
        return [
            call
            for call in (_parse_modern_tool_call(raw_call) for raw_call in modern_calls)
            if call is not None
        ]

    legacy_call = message.get("function_call")
    if isinstance(legacy_call, dict):
        parsed = _parse_legacy_function_call(legacy_call)
        return [parsed] if parsed else []

    return []


def _parse_modern_tool_call(raw_call: dict[str, Any]) -> ToolCall | None:
    function = raw_call.get("function")
    if not isinstance(function, dict):
        return None
    name = function.get("name")
    if not isinstance(name, str) or not name:
        return None
    raw_arguments = function.get("arguments")
    if not isinstance(raw_arguments, str):
        raw_arguments = "{}"
    call_id = raw_call.get("id")
    if not isinstance(call_id, str) or not call_id:
        call_id = f"call_{name}"
    return ToolCall(
        id=call_id,
        name=name,
        arguments=_parse_arguments(raw_arguments),
        raw_arguments=raw_arguments,
    )


def _parse_legacy_function_call(raw_call: dict[str, Any]) -> ToolCall | None:
    name = raw_call.get("name")
    if not isinstance(name, str) or not name:
        return None
    raw_arguments = raw_call.get("arguments")
    if not isinstance(raw_arguments, str):
        raw_arguments = "{}"
    return ToolCall(
        id=f"legacy_{name}",
        name=name,
        arguments=_parse_arguments(raw_arguments),
        raw_arguments=raw_arguments,
    )


def _parse_arguments(raw_arguments: str) -> dict[str, Any]:
    try:
        parsed = json.loads(raw_arguments or "{}")
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _post_with_retry(
    endpoint: str, payload: dict[str, Any], headers: dict[str, str]
) -> httpx.Response:
    max_attempts = 3
    for attempt in range(max_attempts):
        try:
            with httpx.Client(timeout=REQUEST_TIMEOUT_SECONDS) as client:
                response = client.post(endpoint, json=payload, headers=headers)
            try:
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                if attempt < max_attempts - 1 and _is_retryable_status(
                    response.status_code
                ):
                    _sleep_before_retry(attempt)
                    continue
                detail = response.text[:1000]
                raise RuntimeError(
                    f"Jiekou request failed with HTTP {response.status_code}: {detail}"
                ) from exc
            return response
        except httpx.TransportError:
            if attempt >= max_attempts - 1:
                raise
            _sleep_before_retry(attempt)

    raise RuntimeError("Jiekou request failed after retries")


def _is_retryable_status(status_code: int) -> bool:
    return status_code == 429 or status_code >= 500


def _sleep_before_retry(attempt: int) -> None:
    time.sleep(0.4 * (attempt + 1))


def _elapsed_ms(started: float) -> int:
    return max(0, round((time.perf_counter() - started) * 1000))
