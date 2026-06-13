import json

from fastapi.testclient import TestClient

from graphimind.app import create_app
from graphimind.persistence import create_session_factory
from graphimind.providers import ChatCompletionResult, JiekouChatError, ToolCall


class FakeChatClient:
    def __init__(
        self,
        content: str = "Plain assistant reply.",
        error: JiekouChatError | None = None,
        responses: list[ChatCompletionResult | JiekouChatError] | None = None,
    ) -> None:
        self.content = content
        self.error = error
        self.responses = responses or []
        self.calls: list[dict[str, object]] = []

    def create_chat_completion(
        self,
        messages,
        model=None,
        tools=None,
        tool_choice=None,
        response_format=None,
        max_tokens=1024,
        temperature=0.7,
    ):
        self.calls.append(
            {
                "messages": messages,
                "model": model,
                "tools": tools,
                "tool_choice": tool_choice,
                "response_format": response_format,
                "max_tokens": max_tokens,
                "temperature": temperature,
            }
        )
        if self.responses:
            response = self.responses.pop(0)
            if isinstance(response, JiekouChatError):
                raise response
            return response
        if self.error:
            raise self.error
        return ChatCompletionResult(
            content=self.content,
            endpoint="https://example.test/openai/v1/chat/completions",
            payload={
                "model": model,
                "messages": messages,
                "max_tokens": 1024,
                "temperature": 0.7,
            },
            response_json={"choices": [{"message": {"content": self.content}}]},
            duration_ms=25,
            tool_calls=[],
        )


def create_test_client(chat_client: FakeChatClient | None = None) -> TestClient:
    app = create_app(
        session_factory=create_session_factory("sqlite+pysqlite:///:memory:"),
        chat_client=chat_client or FakeChatClient(),
    )
    return TestClient(app)


def information_payload():
    return {
        "title": "Solar Adoption Snapshot",
        "summary": "A compact overview of household solar growth.",
        "bulletPoints": [
            {
                "headline": "Costs dropped",
                "body": "Panel costs fell enough to unlock mainstream adoption.",
                "iconKeyword": "price tag",
            },
            {
                "headline": "Storage improved",
                "body": "Battery packages make evening usage more practical.",
                "iconKeyword": "battery",
            },
            {
                "headline": "Policy helped",
                "body": "Local incentives shortened payback windows.",
                "iconKeyword": "policy",
            },
        ],
        "iconKeywords": ["price tag", "battery", "policy"],
    }


def layout_payload():
    return {
        "explanation": "A title, left image, and right-hand grouped bullet layout.",
        "canvas": {"width": 1024, "height": 576, "ratio": "16:9"},
        "slots": [
            {
                "slotType": "ThemeTitle",
                "slotIndex": 0,
                "x": 64,
                "y": 32,
                "width": 896,
                "height": 82,
            },
            {
                "slotType": "ThemeImage",
                "slotIndex": 0,
                "x": 64,
                "y": 144,
                "width": 360,
                "height": 360,
            },
            {
                "slotType": "GroupCoordinate",
                "slotIndex": 0,
                "groupIndex": 0,
                "x": 472,
                "y": 144,
                "width": 488,
                "height": 116,
            },
            {
                "slotType": "Icon",
                "slotIndex": 0,
                "groupIndex": 0,
                "x": 488,
                "y": 160,
                "width": 58,
                "height": 58,
            },
            {
                "slotType": "Headline",
                "slotIndex": 0,
                "groupIndex": 0,
                "x": 568,
                "y": 156,
                "width": 376,
                "height": 32,
            },
            {
                "slotType": "Content",
                "slotIndex": 0,
                "groupIndex": 0,
                "x": 568,
                "y": 194,
                "width": 376,
                "height": 50,
            },
        ],
    }


def chat_result(content, tool_calls=None, stage="planner"):
    return ChatCompletionResult(
        content=json.dumps(content) if isinstance(content, dict) else content,
        endpoint="https://example.test/openai/v1/chat/completions",
        payload={"stage": stage},
        response_json={
            "choices": [
                {
                    "message": {
                        "content": json.dumps(content)
                        if isinstance(content, dict)
                        else content
                    }
                }
            ]
        },
        duration_ms=15,
        tool_calls=tool_calls or [],
    )


def test_rest_flow_creates_workspace_and_submits_plain_chat_message():
    chat_client = FakeChatClient(content="Here is a plain chat response.")
    client = create_test_client(chat_client)

    created = client.post("/api/workspaces", json={"title": "Market workspace"})
    assert created.status_code == 201
    workspace_id = created.json()["id"]

    response = client.post(
        f"/api/workspaces/{workspace_id}/messages",
        json={"content": "Hello, can you help?"},
    )

    assert response.status_code == 200
    detail = response.json()
    assert [message["role"] for message in detail["messages"]] == ["user", "assistant"]
    assert detail["messages"][1]["content"] == "Here is a plain chat response."
    assert detail["canvasDocument"] is None
    assert detail["assets"] == []
    assert chat_client.calls[0]["model"] == "gpt-5.5"
    assert chat_client.calls[0]["messages"][0]["role"] == "system"
    tool_names = [
        tool["function"]["name"] for tool in chat_client.calls[0]["tools"]
    ]
    assert tool_names == ["collect_information", "design_layout"]

    requests = client.get(f"/api/workspaces/{workspace_id}/generation-requests")
    assert requests.status_code == 200
    assert requests.json()[0]["status"] == "succeeded"
    assert requests.json()[0]["requestJson"]["graphimind"]["stage"] == "planner"
    assert requests.json()[0]["assistantMessageId"] == detail["messages"][1]["id"]
    assert "Authorization" not in requests.json()[0]["requestJson"]


def test_rest_does_not_auto_route_when_planner_skips_tool_call():
    chat_client = FakeChatClient(content="I can outline that in chat.")
    client = create_test_client(chat_client)
    workspace_id = client.post("/api/workspaces", json={"title": "Solar"}).json()["id"]

    response = client.post(
        f"/api/workspaces/{workspace_id}/messages",
        json={"content": "Create a solar infographic with three bullets."},
    )

    assert response.status_code == 200
    detail = response.json()
    assert detail["assets"] == []
    assert "toolTraces" not in detail["messages"][1].get("metadata", {})
    assert len(chat_client.calls) == 1


def test_rest_tool_loop_creates_information_asset_and_trace_metadata():
    chat_client = FakeChatClient(
        responses=[
            chat_result(
                "",
                tool_calls=[
                    ToolCall(
                        id="call_collect_1",
                        name="collect_information",
                        arguments={"request": "Create a solar adoption infographic."},
                        raw_arguments=json.dumps(
                            {"request": "Create a solar adoption infographic."}
                        ),
                    )
                ],
            ),
            chat_result(information_payload(), stage="tool"),
            chat_result(
                "Created an information asset for the solar infographic.",
                stage="final",
            ),
        ]
    )
    client = create_test_client(chat_client)
    workspace_id = client.post("/api/workspaces", json={"title": "Solar"}).json()["id"]

    response = client.post(
        f"/api/workspaces/{workspace_id}/messages",
        json={"content": "Create a solar adoption infographic."},
    )

    assert response.status_code == 200
    detail = response.json()
    assert detail["messages"][1]["content"] == (
        "Created an information asset for the solar infographic."
    )
    trace = detail["messages"][1]["metadata"]["toolTraces"][0]
    assert trace["name"] == "collect_information"
    assert trace["status"] == "succeeded"
    assert trace["assetId"] == detail["assets"][0]["id"]
    assert detail["assets"][0]["kind"] == "information"
    assert detail["assets"][0]["title"] == "Solar Adoption Snapshot"
    assert chat_client.calls[1]["response_format"]["type"] == "json_schema"
    assert any(message["role"] == "tool" for message in chat_client.calls[2]["messages"])

    requests = client.get(f"/api/workspaces/{workspace_id}/generation-requests").json()
    assert [item["requestJson"]["graphimind"]["stage"] for item in requests] == [
        "planner",
        "tool",
        "final",
    ]


def test_rest_tool_loop_can_continue_from_information_to_layout():
    chat_client = FakeChatClient(
        responses=[
            chat_result(
                "",
                tool_calls=[
                    ToolCall(
                        id="call_collect_1",
                        name="collect_information",
                        arguments={"request": "Create a solar adoption infographic."},
                        raw_arguments=json.dumps(
                            {"request": "Create a solar adoption infographic."}
                        ),
                    )
                ],
            ),
            chat_result(information_payload(), stage="tool"),
            chat_result(
                "",
                tool_calls=[
                    ToolCall(
                        id="call_layout_1",
                        name="design_layout",
                        arguments={"request": "Arrange it as a clean 16:9 layout."},
                        raw_arguments=json.dumps(
                            {"request": "Arrange it as a clean 16:9 layout."}
                        ),
                    )
                ],
                stage="planner",
            ),
            chat_result(layout_payload(), stage="tool"),
            chat_result(
                "Created information and layout assets. Apply the layout when ready.",
                stage="final",
            ),
        ]
    )
    client = create_test_client(chat_client)
    workspace_id = client.post("/api/workspaces", json={"title": "Solar"}).json()["id"]

    response = client.post(
        f"/api/workspaces/{workspace_id}/messages",
        json={"content": "Create a complete solar infographic with layout."},
    )

    assert response.status_code == 200
    detail = response.json()
    assert [asset["kind"] for asset in detail["assets"]] == ["information", "layout"]
    information_asset, layout_asset = detail["assets"]
    assert layout_asset["payload"]["sourceInformationAssetId"] == information_asset["id"]
    assert layout_asset["payload"]["informationSnapshot"]["title"] == (
        "Solar Adoption Snapshot"
    )
    assert layout_asset["payload"]["slots"][0]["slotType"] == "ThemeTitle"
    assert [trace["name"] for trace in detail["messages"][1]["metadata"]["toolTraces"]] == [
        "collect_information",
        "design_layout",
    ]
    assert chat_client.calls[2]["tools"][1]["function"]["name"] == "design_layout"
    assert chat_client.calls[3]["response_format"]["json_schema"]["name"] == (
        "graphimind_design_layout_asset"
    )

    requests = client.get(f"/api/workspaces/{workspace_id}/generation-requests").json()
    assert [item["requestJson"]["graphimind"]["stage"] for item in requests] == [
        "planner",
        "tool",
        "planner",
        "tool",
        "final",
    ]
    assert requests[3]["requestJson"]["graphimind"]["toolName"] == "design_layout"


def test_rest_records_failed_chat_request_without_assistant_message():
    error = JiekouChatError(
        "JIEKOU_API_KEY is not configured",
        endpoint="https://example.test/openai/v1/chat/completions",
        payload={"model": "gpt-5.5", "messages": []},
        duration_ms=0,
    )
    client = create_test_client(FakeChatClient(error=error))
    workspace_id = client.post("/api/workspaces", json={"title": "Failure"}).json()["id"]

    response = client.post(
        f"/api/workspaces/{workspace_id}/messages",
        json={"content": "Hello"},
    )

    assert response.status_code == 502
    detail = client.get(f"/api/workspaces/{workspace_id}").json()
    assert [message["role"] for message in detail["messages"]] == ["user"]

    requests = client.get(f"/api/workspaces/{workspace_id}/generation-requests").json()
    assert requests[0]["status"] == "failed"
    assert requests[0]["assistantMessageId"] is None
    assert requests[0]["errorMessage"] == "JIEKOU_API_KEY is not configured"


def test_rest_rejects_blank_chat_message():
    client = create_test_client()
    workspace_id = client.post("/api/workspaces", json={"title": "Empty"}).json()["id"]

    response = client.post(
        f"/api/workspaces/{workspace_id}/messages",
        json={"content": ""},
    )

    assert response.status_code == 422


def test_rest_exposes_openai_model_catalog_and_creates_workspace_with_selected_model():
    client = create_test_client()

    catalog = client.get("/api/models")
    created = client.post(
        "/api/workspaces",
        json={
            "title": "Quality workspace",
            "generationModel": "gpt-5.4-mini",
        },
    )

    assert catalog.status_code == 200
    assert catalog.json()["generationModels"] == [
        {"id": "gpt-5.5", "label": "GPT-5.5", "isDefault": True},
        {"id": "gpt-5.5-pro", "label": "GPT-5.5 Pro", "isDefault": False},
        {"id": "gpt-5.4", "label": "GPT-5.4", "isDefault": False},
        {"id": "gpt-5.4-mini", "label": "GPT-5.4 Mini", "isDefault": False},
        {"id": "gpt-5.4-nano", "label": "GPT-5.4 Nano", "isDefault": False},
    ]
    assert "generationEfforts" not in catalog.json()
    assert created.status_code == 201
    assert created.json()["generationModel"] == "gpt-5.4-mini"
    assert "generationEffort" not in created.json()
    assert "generationModelLocked" not in created.json()


def test_rest_allows_generation_model_changes_after_messages_exist():
    client = create_test_client()
    workspace_id = client.post("/api/workspaces", json={"title": "Mutable"}).json()["id"]

    submitted = client.post(
        f"/api/workspaces/{workspace_id}/messages",
        json={"content": "Hello"},
    )
    changed = client.patch(
        f"/api/workspaces/{workspace_id}",
        json={"generationModel": "gpt-5.4-nano"},
    )

    assert submitted.status_code == 200
    assert changed.status_code == 200
    assert changed.json()["generationModel"] == "gpt-5.4-nano"


def test_rest_deletes_workspace_and_returns_404_afterward():
    client = create_test_client()
    workspace_id = client.post("/api/workspaces", json={"title": "Delete me"}).json()["id"]

    deleted = client.delete(f"/api/workspaces/{workspace_id}")
    loaded = client.get(f"/api/workspaces/{workspace_id}")

    assert deleted.status_code == 204
    assert loaded.status_code == 404


def test_rest_saves_and_loads_canvas_document():
    client = create_test_client()
    workspace_id = client.post("/api/workspaces", json={"title": "Canvas"}).json()["id"]

    saved = client.put(
        f"/api/workspaces/{workspace_id}/canvas",
        json={
            "fabricJson": {"objects": [{"type": "textbox", "text": "Hello"}]},
            "width": 1200,
            "height": 800,
            "background": "#ffffff",
        },
    )
    loaded = client.get(f"/api/workspaces/{workspace_id}/canvas")

    assert saved.status_code == 200
    assert saved.json()["canvasDocument"]["version"] == 1
    assert loaded.status_code == 200
    assert loaded.json()["fabricJson"]["objects"][0]["text"] == "Hello"


def test_rest_exposes_empty_assets_list():
    client = create_test_client()
    workspace_id = client.post("/api/workspaces", json={"title": "Assets"}).json()["id"]

    response = client.get(f"/api/workspaces/{workspace_id}/assets")

    assert response.status_code == 200
    assert response.json() == []
