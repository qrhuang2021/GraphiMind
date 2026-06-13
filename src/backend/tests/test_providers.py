import httpx
import pytest

from graphimind.providers import JiekouChatClient, JiekouChatError
from graphimind.settings import Settings


def test_jiekou_chat_client_retries_transient_transport_errors(monkeypatch):
    attempts = {"count": 0}

    class FlakyClient:
        def __init__(self, timeout):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return None

        def post(self, endpoint, json, headers):
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise httpx.ConnectError("temporary network failure")
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "hello"}}]},
                request=httpx.Request("POST", endpoint),
            )

    monkeypatch.setattr("graphimind.providers.httpx.Client", FlakyClient)
    monkeypatch.setattr("graphimind.providers.time.sleep", lambda delay: None)

    client = JiekouChatClient(
        Settings(
            jiekou_api_key="local-key",
            jiekou_base_url="https://example.test/openai/v1",
        )
    )

    response = client.create_chat_completion(
        [{"role": "user", "content": "hello"}], model="gpt-5.4-mini"
    )

    assert response.content == "hello"
    assert response.endpoint == "https://example.test/openai/v1/chat/completions"
    assert response.payload["model"] == "gpt-5.4-mini"
    assert attempts["count"] == 2


def test_jiekou_chat_client_reports_non_retryable_response_body(monkeypatch):
    class BadRequestClient:
        def __init__(self, timeout):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return None

        def post(self, endpoint, json, headers):
            return httpx.Response(
                400,
                json={"error": {"message": "model not register: gpt-5.4"}},
                request=httpx.Request("POST", endpoint),
            )

    monkeypatch.setattr("graphimind.providers.httpx.Client", BadRequestClient)

    client = JiekouChatClient(
        Settings(
            jiekou_api_key="local-key",
            jiekou_base_url="https://example.test/openai/v1",
        )
    )

    with pytest.raises(JiekouChatError, match="model not register: gpt-5.4"):
        client.create_chat_completion(
            [{"role": "user", "content": "hello"}], model="gpt-5.4"
        )


def test_jiekou_chat_client_sends_plain_chat_payload_without_reasoning(monkeypatch):
    requests = []

    class RecordingClient:
        def __init__(self, timeout):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return None

        def post(self, endpoint, json, headers):
            requests.append({"endpoint": endpoint, "json": json, "headers": headers})
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "reply"}}]},
                request=httpx.Request("POST", endpoint),
            )

    monkeypatch.setattr("graphimind.providers.httpx.Client", RecordingClient)

    client = JiekouChatClient(
        Settings(
            jiekou_api_key="local-key",
            jiekou_chat_url="https://example.test/exact-chat",
        )
    )

    result = client.create_chat_completion(
        [{"role": "user", "content": "hello"}], model="gpt-5.5"
    )

    assert result.content == "reply"
    assert requests[0]["endpoint"] == "https://example.test/exact-chat"
    assert requests[0]["json"] == {
        "model": "gpt-5.5",
        "messages": [{"role": "user", "content": "hello"}],
        "max_tokens": 1024,
        "temperature": 0.7,
    }
    assert requests[0]["headers"]["Authorization"] == "Bearer local-key"
    assert "reasoning_effort" not in requests[0]["json"]


def test_jiekou_chat_client_records_payload_when_api_key_is_missing():
    client = JiekouChatClient(
        Settings(
            jiekou_api_key=None,
            jiekou_base_url="https://example.test/openai",
        )
    )

    with pytest.raises(JiekouChatError) as exc_info:
        client.create_chat_completion(
            [{"role": "user", "content": "hello"}], model="gpt-5.5"
        )

    assert exc_info.value.endpoint == "https://example.test/openai/v1/chat/completions"
    assert exc_info.value.payload["model"] == "gpt-5.5"


def test_jiekou_chat_client_sends_modern_tools_and_parses_tool_calls(monkeypatch):
    requests = []

    class RecordingClient:
        def __init__(self, timeout):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return None

        def post(self, endpoint, json, headers):
            requests.append(json)
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": "",
                                "tool_calls": [
                                    {
                                        "id": "call_1",
                                        "type": "function",
                                        "function": {
                                            "name": "collect_information",
                                            "arguments": '{"request":"solar"}',
                                        },
                                    }
                                ],
                            }
                        }
                    ]
                },
                request=httpx.Request("POST", endpoint),
            )

    monkeypatch.setattr("graphimind.providers.httpx.Client", RecordingClient)

    client = JiekouChatClient(
        Settings(
            jiekou_api_key="local-key",
            jiekou_base_url="https://example.test/openai/v1",
        )
    )
    result = client.create_chat_completion(
        [{"role": "user", "content": "hello"}],
        model="gpt-5.5",
        tools=[
            {
                "type": "function",
                "function": {
                    "name": "collect_information",
                    "description": "Collect info",
                    "parameters": {"type": "object", "properties": {}},
                },
            }
        ],
        tool_choice="auto",
    )

    assert requests[0]["tools"][0]["function"]["name"] == "collect_information"
    assert requests[0]["tool_choice"] == "auto"
    assert result.tool_calls[0].name == "collect_information"
    assert result.tool_calls[0].arguments == {"request": "solar"}


def test_jiekou_chat_client_adapts_tools_to_legacy_functions(monkeypatch):
    requests = []

    class RecordingClient:
        def __init__(self, timeout):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return None

        def post(self, endpoint, json, headers):
            requests.append(json)
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": None,
                                "function_call": {
                                    "name": "collect_information",
                                    "arguments": '{"request":"solar"}',
                                },
                            }
                        }
                    ]
                },
                request=httpx.Request("POST", endpoint),
            )

    monkeypatch.setattr("graphimind.providers.httpx.Client", RecordingClient)

    client = JiekouChatClient(
        Settings(
            jiekou_api_key="local-key",
            jiekou_base_url="https://example.test/openai/v1",
            jiekou_tool_mode="functions",
        )
    )
    result = client.create_chat_completion(
        [{"role": "user", "content": "hello"}],
        model="gpt-5.5",
        tools=[
            {
                "type": "function",
                "function": {
                    "name": "collect_information",
                    "description": "Collect info",
                    "parameters": {"type": "object", "properties": {}},
                },
            }
        ],
        tool_choice={
            "type": "function",
            "function": {"name": "collect_information"},
        },
    )

    assert "tools" not in requests[0]
    assert requests[0]["functions"][0]["name"] == "collect_information"
    assert requests[0]["function_call"] == {"name": "collect_information"}
    assert result.tool_calls[0].id == "legacy_collect_information"
    assert result.tool_calls[0].arguments == {"request": "solar"}
