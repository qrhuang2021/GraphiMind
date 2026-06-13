import json

from graphimind.agent_tools import (
    CollectInformationTool,
    DesignLayoutTool,
    ToolExecutionContext,
    ToolExecutor,
    create_default_tool_registry,
    parse_design_layout_payload,
)
from graphimind.persistence import WorkspaceRepository, create_session_factory, init_database
from graphimind.providers import ChatCompletionResult, JiekouChatError, ToolCall


class FakeToolChatClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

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
        response = self.responses.pop(0)
        if isinstance(response, JiekouChatError):
            raise response
        return response


def information_response(content) -> ChatCompletionResult:
    return ChatCompletionResult(
        content=json.dumps(content) if isinstance(content, dict) else content,
        endpoint="https://example.test/openai/v1/chat/completions",
        payload={"model": "gpt-5.5"},
        response_json={"choices": [{"message": {"content": content}}]},
        duration_ms=12,
        tool_calls=[],
    )


def valid_information_payload():
    return {
        "title": "Launch Readiness",
        "summary": "A compact overview of the launch risks.",
        "bulletPoints": [
            {
                "headline": "Demand signal",
                "body": "Early waitlist growth indicates a clear target segment.",
                "iconKeyword": "signal",
            },
            {
                "headline": "Operational risk",
                "body": "Support staffing should scale before the launch window.",
                "iconKeyword": "support",
            },
            {
                "headline": "Next action",
                "body": "Run one readiness review before public release.",
                "iconKeyword": "checklist",
            },
        ],
        "iconKeywords": ["signal", "support", "checklist"],
    }


def valid_layout_payload():
    return {
        "explanation": "A left-image layout with grouped launch readiness points.",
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


def create_context(chat_client):
    session_factory = create_session_factory("sqlite+pysqlite:///:memory:")
    init_database(session_factory)
    session = session_factory()
    repository = WorkspaceRepository(session)
    workspace = repository.create_workspace(title="Tool test")
    user = repository.append_message(
        workspace.id,
        role="user",
        content="Create a launch readiness infographic.",
    )
    return (
        session,
        repository,
        ToolExecutionContext(
            workspace_id=workspace.id,
            user_message_id=user.id,
            generation_model="gpt-5.5",
            repository=repository,
            llm_client=chat_client,
        ),
    )


def test_tool_registry_exposes_collect_information_openai_tool():
    registry = create_default_tool_registry()
    tools = registry.to_openai_tools()

    assert registry.names() == ["collect_information", "design_layout"]
    assert tools[0]["type"] == "function"
    assert tools[0]["function"]["name"] == "collect_information"
    assert tools[0]["function"]["parameters"]["properties"]["request"]["type"] == "string"
    assert tools[1]["function"]["name"] == "design_layout"
    assert tools[1]["function"]["parameters"]["properties"]["sourceAssetId"]["anyOf"]


def test_tool_executor_validates_arguments_before_execution():
    registry = create_default_tool_registry()
    session, _repository, context = create_context(
        FakeToolChatClient([information_response(valid_information_payload())])
    )
    try:
        result = ToolExecutor(registry).execute_one(
            ToolCall(
                id="call_missing_args",
                name="collect_information",
                arguments={},
                raw_arguments="{}",
            ),
            context,
        )
    finally:
        session.close()

    assert result.status == "failed"
    assert result.summary == "invalid tool arguments"


def test_collect_information_creates_asset_from_valid_structured_output():
    chat_client = FakeToolChatClient([information_response(valid_information_payload())])
    session, repository, context = create_context(chat_client)
    try:
        result = CollectInformationTool().execute(
            context= context,
            arguments=create_default_tool_registry()
            .get("collect_information")
            .arguments_model.model_validate(
                {"request": "Create a launch readiness infographic."}
            ),
            tool_call_id="call_collect",
        )
        detail = repository.get_workspace(context.workspace_id)
    finally:
        session.close()

    assert result.status == "succeeded"
    assert result.asset_id == detail.assets[0].id
    assert detail.assets[0].kind == "information"
    assert detail.assets[0].payload["bulletPoints"][0]["headline"] == "Demand signal"
    assert chat_client.calls[0]["response_format"]["type"] == "json_schema"
    assert result.call_records[0].stage == "tool"


def test_collect_information_repairs_invalid_json_before_creating_asset():
    chat_client = FakeToolChatClient(
        [information_response("{not json"), information_response(valid_information_payload())]
    )
    session, repository, context = create_context(chat_client)
    try:
        result = ToolExecutor(create_default_tool_registry()).execute_one(
            ToolCall(
                id="call_repair",
                name="collect_information",
                arguments={"request": "Create a launch readiness infographic."},
                raw_arguments='{"request":"Create a launch readiness infographic."}',
            ),
            context,
        )
        detail = repository.get_workspace(context.workspace_id)
    finally:
        session.close()

    assert result.status == "succeeded"
    assert len(chat_client.calls) == 2
    assert "Repair" in chat_client.calls[1]["messages"][0]["content"]
    assert detail.assets[0].title == "Launch Readiness"


def test_collect_information_derives_missing_icon_keywords_before_validation():
    payload = valid_information_payload()
    for bullet in payload["bulletPoints"]:
        bullet.pop("iconKeyword")
    payload.pop("iconKeywords")
    chat_client = FakeToolChatClient([information_response(payload)])
    session, repository, context = create_context(chat_client)
    try:
        result = ToolExecutor(create_default_tool_registry()).execute_one(
            ToolCall(
                id="call_missing_keywords",
                name="collect_information",
                arguments={"request": "Create a launch readiness infographic."},
                raw_arguments='{"request":"Create a launch readiness infographic."}',
            ),
            context,
        )
        detail = repository.get_workspace(context.workspace_id)
    finally:
        session.close()

    assert result.status == "succeeded"
    assert detail.assets[0].payload["bulletPoints"][0]["iconKeyword"] == (
        "demand signal"
    )
    assert detail.assets[0].payload["iconKeywords"][0] == "demand signal"


def test_collect_information_normalizes_common_llm_json_variants():
    payload = {
        "informationAssets": [
            {
                "title": "Household Solar Adoption",
                "subtitle": "Why homeowners are switching to rooftop solar.",
                "bulletPoints": [
                    {
                        "title": "Rising Cost Pressure",
                        "body": "Higher electricity prices make solar more attractive.",
                        "iconKeyword": "electric bill",
                    },
                    "Lower Bills: Solar can reduce monthly utility costs.",
                    "Check Fit: Roof condition and local incentives affect payback.",
                ],
            }
        ]
    }
    chat_client = FakeToolChatClient([information_response(payload)])
    session, repository, context = create_context(chat_client)
    try:
        result = ToolExecutor(create_default_tool_registry()).execute_one(
            ToolCall(
                id="call_variant_json",
                name="collect_information",
                arguments={"request": "Create a household solar infographic."},
                raw_arguments='{"request":"Create a household solar infographic."}',
            ),
            context,
        )
        detail = repository.get_workspace(context.workspace_id)
    finally:
        session.close()

    assert result.status == "succeeded"
    assert detail.assets[0].title == "Household Solar Adoption"
    assert detail.assets[0].payload["summary"] == (
        "Why homeowners are switching to rooftop solar."
    )
    assert detail.assets[0].payload["bulletPoints"][0]["headline"] == (
        "Rising Cost Pressure"
    )
    assert detail.assets[0].payload["bulletPoints"][1]["headline"] == "Lower Bills"


def test_collect_information_failure_returns_trace_without_creating_asset():
    chat_client = FakeToolChatClient(
        [
            JiekouChatError(
                "tool model unavailable",
                endpoint="https://example.test/openai/v1/chat/completions",
                payload={"model": "gpt-5.5"},
                duration_ms=0,
            )
        ]
    )
    session, repository, context = create_context(chat_client)
    try:
        result = ToolExecutor(create_default_tool_registry()).execute_one(
            ToolCall(
                id="call_failure",
                name="collect_information",
                arguments={"request": "Create a launch readiness infographic."},
                raw_arguments='{"request":"Create a launch readiness infographic."}',
            ),
            context,
        )
        detail = repository.get_workspace(context.workspace_id)
    finally:
        session.close()

    assert result.status == "failed"
    assert result.call_records[0].status == "failed"
    assert detail.assets == []


def test_design_layout_parses_legacy_tuple_dsl_into_structured_slots():
    legacy_dsl = (
        "('CanvasCoordinate', (0, 0), (1024, 576), "
        "[('ThemeTitle', (64, 32), (896, 82)), "
        "('ThemeImage', (64, 144), (360, 360)), "
        "('GroupCoordinate', (472, 144), (488, 116), "
        "[('Icon', (16, 16), (58, 58)), "
        "('Headline', (96, 12), (376, 32)), "
        "('Content', (96, 50), (376, 50))])])"
    )

    layout = parse_design_layout_payload(
        json.dumps({"explanation": "Legacy layout", "layout_dsl": legacy_dsl})
    )

    assert layout.canvas.width == 1024
    assert layout.canvas.height == 576
    assert layout.canvas.ratio == "16:9"
    assert [slot.slotType for slot in layout.slots] == [
        "ThemeTitle",
        "ThemeImage",
        "GroupCoordinate",
        "Icon",
        "Headline",
        "Content",
    ]
    assert layout.slots[3].x == 488
    assert layout.slots[3].groupIndex == 0


def test_design_layout_creates_layout_asset_from_latest_information_asset():
    chat_client = FakeToolChatClient([information_response(valid_layout_payload())])
    session, repository, context = create_context(chat_client)
    try:
        source = repository.create_design_asset(
            context.workspace_id,
            kind="information",
            title="Launch Readiness",
            description="A compact overview of the launch risks.",
            payload=valid_information_payload(),
            source_message_id=context.user_message_id,
        )
        result = ToolExecutor(create_default_tool_registry()).execute_one(
            ToolCall(
                id="call_layout",
                name="design_layout",
                arguments={"request": "Design a clean 16:9 launch layout."},
                raw_arguments='{"request":"Design a clean 16:9 launch layout."}',
            ),
            context,
        )
        detail = repository.get_workspace(context.workspace_id)
    finally:
        session.close()

    assert result.status == "succeeded"
    assert result.payload["kind"] == "layout"
    assert detail.assets[1].kind == "layout"
    assert detail.assets[1].payload["sourceInformationAssetId"] == source.id
    assert detail.assets[1].payload["informationSnapshot"]["title"] == (
        "Launch Readiness"
    )
    assert detail.assets[1].payload["slots"][0]["slotType"] == "ThemeTitle"
    assert chat_client.calls[0]["model"] == "gpt-5.5"
    assert chat_client.calls[0]["response_format"]["type"] == "json_schema"
    assert result.call_records[0].tool_name == "design_layout"


def test_design_layout_uses_requested_information_asset_id():
    chat_client = FakeToolChatClient([information_response(valid_layout_payload())])
    session, repository, context = create_context(chat_client)
    try:
        first_payload = valid_information_payload()
        first_payload["title"] = "First Info"
        first = repository.create_design_asset(
            context.workspace_id,
            kind="information",
            title="First Info",
            description="First summary.",
            payload=first_payload,
        )
        later_payload = valid_information_payload()
        later_payload["title"] = "Later Info"
        repository.create_design_asset(
            context.workspace_id,
            kind="information",
            title="Later Info",
            description="Later summary.",
            payload=later_payload,
        )
        result = ToolExecutor(create_default_tool_registry()).execute_one(
            ToolCall(
                id="call_layout_source",
                name="design_layout",
                arguments={
                    "request": "Use the first source.",
                    "sourceAssetId": first.id,
                },
                raw_arguments=json.dumps(
                    {"request": "Use the first source.", "sourceAssetId": first.id}
                ),
            ),
            context,
        )
        detail = repository.get_workspace(context.workspace_id)
    finally:
        session.close()

    assert result.status == "succeeded"
    assert detail.assets[-1].payload["sourceInformationAssetId"] == first.id
    assert detail.assets[-1].payload["informationSnapshot"]["title"] == "First Info"


def test_design_layout_repairs_invalid_json_before_creating_asset():
    chat_client = FakeToolChatClient(
        [information_response("{not json"), information_response(valid_layout_payload())]
    )
    session, repository, context = create_context(chat_client)
    try:
        repository.create_design_asset(
            context.workspace_id,
            kind="information",
            title="Launch Readiness",
            description="A compact overview of the launch risks.",
            payload=valid_information_payload(),
        )
        result = ToolExecutor(create_default_tool_registry()).execute_one(
            ToolCall(
                id="call_layout_repair",
                name="design_layout",
                arguments={"request": "Design a launch readiness layout."},
                raw_arguments='{"request":"Design a launch readiness layout."}',
            ),
            context,
        )
        detail = repository.get_workspace(context.workspace_id)
    finally:
        session.close()

    assert result.status == "succeeded"
    assert len(chat_client.calls) == 2
    assert "Repair" in chat_client.calls[1]["messages"][0]["content"]
    assert detail.assets[-1].payload["usedFallback"] is False


def test_design_layout_falls_back_when_repair_output_is_invalid():
    chat_client = FakeToolChatClient(
        [information_response("{not json"), information_response({"slots": []})]
    )
    session, repository, context = create_context(chat_client)
    try:
        repository.create_design_asset(
            context.workspace_id,
            kind="information",
            title="Launch Readiness",
            description="A compact overview of the launch risks.",
            payload=valid_information_payload(),
        )
        result = ToolExecutor(create_default_tool_registry()).execute_one(
            ToolCall(
                id="call_layout_fallback",
                name="design_layout",
                arguments={"request": "Design a launch readiness layout."},
                raw_arguments='{"request":"Design a launch readiness layout."}',
            ),
            context,
        )
        detail = repository.get_workspace(context.workspace_id)
    finally:
        session.close()

    assert result.status == "succeeded"
    assert result.payload["usedFallback"] is True
    assert detail.assets[-1].payload["usedFallback"] is True
    assert detail.assets[-1].payload["slots"][0]["slotType"] == "ThemeTitle"
    assert result.call_records[-1].endpoint == "local-validation"


def test_design_layout_fails_without_information_asset():
    chat_client = FakeToolChatClient([information_response(valid_layout_payload())])
    session, _repository, context = create_context(chat_client)
    try:
        result = ToolExecutor(create_default_tool_registry()).execute_one(
            ToolCall(
                id="call_layout_no_source",
                name="design_layout",
                arguments={"request": "Design a layout."},
                raw_arguments='{"request":"Design a layout."}',
            ),
            context,
        )
    finally:
        session.close()

    assert result.status == "failed"
    assert result.summary == "no information asset"
    assert chat_client.calls == []
