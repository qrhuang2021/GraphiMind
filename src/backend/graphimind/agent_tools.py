from __future__ import annotations

import ast
import json
from dataclasses import dataclass, field
from typing import Any, Callable, Literal, Protocol

from pydantic import BaseModel, Field, ValidationError

from graphimind.persistence import WorkspaceRepository
from graphimind.providers import ChatCompletionResult, JiekouChatError, ToolCall
from graphimind.schemas import (
    DesignAsset,
    DesignLayoutAssetPayload,
    InformationAssetPayload,
    LayoutCanvas,
    LayoutGenerationPayload,
    LayoutSlot,
)

ToolStatus = Literal["succeeded", "failed"]
GenerationStage = Literal["planner", "tool", "final"]


class ToolChatClient(Protocol):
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
        ...


@dataclass(frozen=True)
class LlmCallRecord:
    stage: GenerationStage
    model: str
    endpoint: str
    status: Literal["succeeded", "failed"]
    request_json: dict[str, Any]
    response_json: dict[str, Any] | None = None
    error_message: str | None = None
    duration_ms: int | None = None
    provider: str = "jiekou"
    tool_name: str | None = None
    tool_call_id: str | None = None

    @classmethod
    def from_result(
        cls,
        stage: GenerationStage,
        model: str,
        result: ChatCompletionResult,
        tool_name: str | None = None,
        tool_call_id: str | None = None,
    ) -> LlmCallRecord:
        return cls(
            stage=stage,
            model=model,
            endpoint=result.endpoint,
            status="succeeded",
            request_json=result.payload,
            response_json=result.response_json,
            duration_ms=result.duration_ms,
            tool_name=tool_name,
            tool_call_id=tool_call_id,
        )

    @classmethod
    def from_error(
        cls,
        stage: GenerationStage,
        model: str,
        error: JiekouChatError,
        tool_name: str | None = None,
        tool_call_id: str | None = None,
    ) -> LlmCallRecord:
        return cls(
            stage=stage,
            model=model,
            endpoint=error.endpoint,
            status="failed",
            request_json=error.payload,
            error_message=str(error),
            duration_ms=error.duration_ms,
            tool_name=tool_name,
            tool_call_id=tool_call_id,
        )

    def request_with_trace(self) -> dict[str, Any]:
        payload = dict(self.request_json)
        payload["graphimind"] = {
            "stage": self.stage,
            "toolName": self.tool_name,
            "toolCallId": self.tool_call_id,
        }
        return payload


@dataclass(frozen=True)
class ToolExecutionContext:
    workspace_id: int
    user_message_id: int
    generation_model: str
    repository: WorkspaceRepository
    llm_client: ToolChatClient


@dataclass(frozen=True)
class ToolResult:
    name: str
    status: ToolStatus
    tool_call_id: str
    summary: str
    asset_id: int | None = None
    payload: dict[str, Any] | None = None
    error: str | None = None
    call_records: list[LlmCallRecord] = field(default_factory=list)

    def to_trace(self) -> dict[str, Any]:
        trace: dict[str, Any] = {
            "name": self.name,
            "status": self.status,
            "summary": self.summary,
        }
        if self.asset_id is not None:
            trace["assetId"] = self.asset_id
        if self.error:
            trace["error"] = self.error
        return trace

    def to_tool_message_content(self) -> str:
        return json.dumps(
            {
                "name": self.name,
                "status": self.status,
                "summary": self.summary,
                "assetId": self.asset_id,
                "payload": self.payload or {},
                "error": self.error,
            },
            ensure_ascii=True,
        )


class CollectInformationArguments(BaseModel):
    request: str = Field(
        min_length=1,
        max_length=4000,
        description="The user's natural-language information need.",
    )
    audience: str | None = Field(
        default=None,
        max_length=200,
        description="Optional intended audience for the infographic.",
    )
    language: str | None = Field(
        default=None,
        max_length=40,
        description="Optional language for the returned information asset.",
    )


class DesignLayoutArguments(BaseModel):
    request: str = Field(
        min_length=1,
        max_length=4000,
        description="The user's natural-language layout or composition request.",
    )
    sourceAssetId: int | None = Field(
        default=None,
        ge=1,
        description=(
            "Optional information asset id to lay out. When omitted, GraphiMind "
            "uses the newest or most relevant information asset in the workspace."
        ),
    )
    canvasRatio: str | None = Field(
        default=None,
        max_length=32,
        description=(
            "Optional target canvas ratio, such as 16:9, 4:3, 1:1, "
            "A4-vertical, or A4-horizontal."
        ),
    )


ToolHandler = Callable[
    [BaseModel, ToolExecutionContext, str],
    ToolResult,
]


@dataclass(frozen=True)
class ToolRegistration:
    name: str
    description: str
    arguments_model: type[BaseModel]
    handler: ToolHandler

    def to_openai_tool(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.arguments_model.model_json_schema(),
            },
        }


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolRegistration] = {}

    def register(self, registration: ToolRegistration) -> None:
        if registration.name in self._tools:
            raise ValueError(f"Tool '{registration.name}' is already registered")
        self._tools[registration.name] = registration

    def get(self, name: str) -> ToolRegistration | None:
        return self._tools.get(name)

    def to_openai_tools(self) -> list[dict[str, Any]]:
        return [tool.to_openai_tool() for tool in self._tools.values()]

    def names(self) -> list[str]:
        return list(self._tools)


class ToolExecutor:
    def __init__(self, registry: ToolRegistry) -> None:
        self.registry = registry

    def execute(
        self,
        tool_calls: list[ToolCall],
        context: ToolExecutionContext,
    ) -> list[ToolResult]:
        return [self.execute_one(tool_call, context) for tool_call in tool_calls]

    def execute_one(
        self,
        tool_call: ToolCall,
        context: ToolExecutionContext,
    ) -> ToolResult:
        registration = self.registry.get(tool_call.name)
        if registration is None:
            return ToolResult(
                name=tool_call.name,
                status="failed",
                tool_call_id=tool_call.id,
                summary="unknown tool",
                error=f"Tool '{tool_call.name}' is not registered",
            )
        try:
            arguments = registration.arguments_model.model_validate(
                tool_call.arguments
            )
        except ValidationError as exc:
            return ToolResult(
                name=tool_call.name,
                status="failed",
                tool_call_id=tool_call.id,
                summary="invalid tool arguments",
                error=str(exc),
            )
        try:
            return registration.handler(arguments, context, tool_call.id)
        except Exception as exc:  # noqa: BLE001 - normalized into tool trace.
            return ToolResult(
                name=tool_call.name,
                status="failed",
                tool_call_id=tool_call.id,
                summary="tool execution failed",
                error=str(exc),
            )


class CollectInformationTool:
    name = "collect_information"
    description = (
        "Collect structured information for an infographic request. Use this when "
        "the user asks for content, facts, talking points, or an information asset "
        "that can later be inserted into the canvas."
    )

    def registration(self) -> ToolRegistration:
        return ToolRegistration(
            name=self.name,
            description=self.description,
            arguments_model=CollectInformationArguments,
            handler=self.execute,
        )

    def execute(
        self,
        arguments: BaseModel,
        context: ToolExecutionContext,
        tool_call_id: str,
    ) -> ToolResult:
        args = CollectInformationArguments.model_validate(arguments.model_dump())
        information, records = self._generate_information(args, context, tool_call_id)
        if information is None:
            error = records[-1].error_message if records else "information generation failed"
            return ToolResult(
                name=self.name,
                status="failed",
                tool_call_id=tool_call_id,
                summary="failed",
                error=error,
                call_records=records,
            )

        asset = context.repository.create_design_asset(
            workspace_id=context.workspace_id,
            kind="information",
            title=information.title,
            description=information.summary,
            payload=information.model_dump(mode="json"),
            source_message_id=context.user_message_id,
        )
        return ToolResult(
            name=self.name,
            status="succeeded",
            tool_call_id=tool_call_id,
            summary="created 1 asset",
            asset_id=asset.id,
            payload=_tool_payload_summary(asset, information),
            call_records=records,
        )

    def _generate_information(
        self,
        arguments: CollectInformationArguments,
        context: ToolExecutionContext,
        tool_call_id: str,
    ) -> tuple[InformationAssetPayload | None, list[LlmCallRecord]]:
        records: list[LlmCallRecord] = []
        messages = _information_messages(arguments)
        response_format = _information_response_format()
        structured_output_supported = True

        try:
            result = context.llm_client.create_chat_completion(
                messages,
                model=context.generation_model,
                response_format=response_format,
                max_tokens=1400,
                temperature=0.35,
            )
            records.append(
                LlmCallRecord.from_result(
                    "tool",
                    context.generation_model,
                    result,
                    tool_name=self.name,
                    tool_call_id=tool_call_id,
                )
            )
        except JiekouChatError as exc:
            records.append(
                LlmCallRecord.from_error(
                    "tool",
                    context.generation_model,
                    exc,
                    tool_name=self.name,
                    tool_call_id=tool_call_id,
                )
            )
            if not _looks_like_structured_output_error(str(exc)):
                return None, records
            structured_output_supported = False
            try:
                result = context.llm_client.create_chat_completion(
                    messages,
                    model=context.generation_model,
                    max_tokens=1400,
                    temperature=0.35,
                )
                records.append(
                    LlmCallRecord.from_result(
                        "tool",
                        context.generation_model,
                        result,
                        tool_name=self.name,
                        tool_call_id=tool_call_id,
                    )
                )
            except JiekouChatError as retry_error:
                records.append(
                    LlmCallRecord.from_error(
                        "tool",
                        context.generation_model,
                        retry_error,
                        tool_name=self.name,
                        tool_call_id=tool_call_id,
                    )
                )
                return None, records

        try:
            return _parse_information_payload(result.content), records
        except (json.JSONDecodeError, ValidationError, ValueError) as first_error:
            repaired = self._repair_information(
                arguments,
                context,
                tool_call_id,
                result.content,
                first_error,
                structured_output_supported,
                records,
            )
            return repaired, records

    def _repair_information(
        self,
        arguments: CollectInformationArguments,
        context: ToolExecutionContext,
        tool_call_id: str,
        invalid_output: str,
        first_error: Exception,
        structured_output_supported: bool,
        records: list[LlmCallRecord],
    ) -> InformationAssetPayload | None:
        try:
            repair_result = context.llm_client.create_chat_completion(
                _repair_messages(arguments, invalid_output, str(first_error)),
                model=context.generation_model,
                response_format=(
                    _information_response_format()
                    if structured_output_supported
                    else {"type": "json_object"}
                ),
                max_tokens=1400,
                temperature=0.2,
            )
            records.append(
                LlmCallRecord.from_result(
                    "tool",
                    context.generation_model,
                    repair_result,
                    tool_name=self.name,
                    tool_call_id=tool_call_id,
                )
            )
            return _parse_information_payload(repair_result.content)
        except JiekouChatError as exc:
            records.append(
                LlmCallRecord.from_error(
                    "tool",
                    context.generation_model,
                    exc,
                    tool_name=self.name,
                    tool_call_id=tool_call_id,
                )
            )
            return None
        except (json.JSONDecodeError, ValidationError, ValueError) as exc:
            records.append(
                LlmCallRecord(
                    stage="tool",
                    model=context.generation_model,
                    endpoint="local-validation",
                    status="failed",
                    request_json={"tool": self.name, "repair": True},
                    error_message=str(exc),
                    tool_name=self.name,
                    tool_call_id=tool_call_id,
                )
            )
            return None


class DesignLayoutTool:
    name = "design_layout"
    description = (
        "Design an editable infographic layout asset from an existing information "
        "asset. Use this when the user asks for layout, composition, arrangement, "
        "slots, or a complete infographic draft. The tool does not apply anything "
        "to the canvas; it only creates a layout asset for explicit user apply."
    )

    def registration(self) -> ToolRegistration:
        return ToolRegistration(
            name=self.name,
            description=self.description,
            arguments_model=DesignLayoutArguments,
            handler=self.execute,
        )

    def execute(
        self,
        arguments: BaseModel,
        context: ToolExecutionContext,
        tool_call_id: str,
    ) -> ToolResult:
        args = DesignLayoutArguments.model_validate(arguments.model_dump())
        selected = _select_information_asset(args, context)
        if selected is None:
            return ToolResult(
                name=self.name,
                status="failed",
                tool_call_id=tool_call_id,
                summary="no information asset",
                error=(
                    "design_layout needs an information asset. Create one with "
                    "collect_information or pass sourceAssetId."
                ),
            )
        source_asset, information = selected
        layout, records = self._generate_layout(
            args,
            context,
            tool_call_id,
            source_asset,
            information,
        )
        if layout is None:
            error = records[-1].error_message if records else "layout generation failed"
            return ToolResult(
                name=self.name,
                status="failed",
                tool_call_id=tool_call_id,
                summary="failed",
                error=error,
                call_records=records,
            )

        asset = context.repository.create_design_asset(
            workspace_id=context.workspace_id,
            kind="layout",
            title=_layout_asset_title(information),
            description=layout.explanation,
            payload=layout.model_dump(mode="json"),
            source_message_id=context.user_message_id,
        )
        return ToolResult(
            name=self.name,
            status="succeeded",
            tool_call_id=tool_call_id,
            summary="created 1 asset",
            asset_id=asset.id,
            payload=_layout_tool_payload_summary(asset, layout),
            call_records=records,
        )

    def _generate_layout(
        self,
        arguments: DesignLayoutArguments,
        context: ToolExecutionContext,
        tool_call_id: str,
        source_asset: DesignAsset,
        information: InformationAssetPayload,
    ) -> tuple[DesignLayoutAssetPayload | None, list[LlmCallRecord]]:
        records: list[LlmCallRecord] = []
        canvas = _target_layout_canvas(arguments, context)
        messages = _layout_messages(arguments, information, canvas)
        response_format = _layout_response_format()
        structured_output_supported = True

        try:
            result = context.llm_client.create_chat_completion(
                messages,
                model=context.generation_model,
                response_format=response_format,
                max_tokens=1800,
                temperature=0.35,
            )
            records.append(
                LlmCallRecord.from_result(
                    "tool",
                    context.generation_model,
                    result,
                    tool_name=self.name,
                    tool_call_id=tool_call_id,
                )
            )
        except JiekouChatError as exc:
            records.append(
                LlmCallRecord.from_error(
                    "tool",
                    context.generation_model,
                    exc,
                    tool_name=self.name,
                    tool_call_id=tool_call_id,
                )
            )
            if not _looks_like_structured_output_error(str(exc)):
                return None, records
            structured_output_supported = False
            try:
                result = context.llm_client.create_chat_completion(
                    messages,
                    model=context.generation_model,
                    max_tokens=1800,
                    temperature=0.35,
                )
                records.append(
                    LlmCallRecord.from_result(
                        "tool",
                        context.generation_model,
                        result,
                        tool_name=self.name,
                        tool_call_id=tool_call_id,
                    )
                )
            except JiekouChatError as retry_error:
                records.append(
                    LlmCallRecord.from_error(
                        "tool",
                        context.generation_model,
                        retry_error,
                        tool_name=self.name,
                        tool_call_id=tool_call_id,
                    )
                )
                return None, records

        try:
            generation = parse_design_layout_payload(result.content)
            return (
                _compose_layout_payload(
                    generation,
                    source_asset,
                    information,
                    used_fallback=False,
                ),
                records,
            )
        except (json.JSONDecodeError, ValidationError, ValueError, SyntaxError) as first_error:
            repaired = self._repair_layout(
                arguments,
                context,
                tool_call_id,
                result.content,
                first_error,
                structured_output_supported,
                records,
            )
            if repaired is not None:
                return (
                    _compose_layout_payload(
                        repaired,
                        source_asset,
                        information,
                        used_fallback=False,
                    ),
                    records,
                )
            fallback = _fallback_layout(arguments, information, canvas)
            return (
                _compose_layout_payload(
                    fallback,
                    source_asset,
                    information,
                    used_fallback=True,
                ),
                records,
            )

    def _repair_layout(
        self,
        arguments: DesignLayoutArguments,
        context: ToolExecutionContext,
        tool_call_id: str,
        invalid_output: str,
        first_error: Exception,
        structured_output_supported: bool,
        records: list[LlmCallRecord],
    ) -> LayoutGenerationPayload | None:
        try:
            repair_result = context.llm_client.create_chat_completion(
                _repair_layout_messages(arguments, invalid_output, str(first_error)),
                model=context.generation_model,
                response_format=(
                    _layout_response_format()
                    if structured_output_supported
                    else {"type": "json_object"}
                ),
                max_tokens=1800,
                temperature=0.2,
            )
            records.append(
                LlmCallRecord.from_result(
                    "tool",
                    context.generation_model,
                    repair_result,
                    tool_name=self.name,
                    tool_call_id=tool_call_id,
                )
            )
            return parse_design_layout_payload(repair_result.content)
        except JiekouChatError as exc:
            records.append(
                LlmCallRecord.from_error(
                    "tool",
                    context.generation_model,
                    exc,
                    tool_name=self.name,
                    tool_call_id=tool_call_id,
                )
            )
            return None
        except (json.JSONDecodeError, ValidationError, ValueError, SyntaxError) as exc:
            records.append(
                LlmCallRecord(
                    stage="tool",
                    model=context.generation_model,
                    endpoint="local-validation",
                    status="failed",
                    request_json={"tool": self.name, "repair": True},
                    error_message=str(exc),
                    tool_name=self.name,
                    tool_call_id=tool_call_id,
                )
            )
            return None


def create_default_tool_registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(CollectInformationTool().registration())
    registry.register(DesignLayoutTool().registration())
    return registry


CANVAS_RATIO_SIZES: dict[str, tuple[int, int]] = {
    "1:1": (1024, 1024),
    "4:3": (1024, 768),
    "16:9": (1024, 576),
    "A4-vertical": (724, 1024),
    "A4-horizontal": (1024, 724),
}

LAYOUT_SLOT_TYPES = {
    "themetitle": "ThemeTitle",
    "theme_title": "ThemeTitle",
    "themeTitle": "ThemeTitle",
    "themeimage": "ThemeImage",
    "theme_image": "ThemeImage",
    "themeImage": "ThemeImage",
    "groupcoordinate": "GroupCoordinate",
    "group_coordinate": "GroupCoordinate",
    "group": "GroupCoordinate",
    "icon": "Icon",
    "headline": "Headline",
    "content": "Content",
}


def parse_design_layout_payload(content: str) -> LayoutGenerationPayload:
    payload = json.loads(_extract_json(content))
    return _normalize_layout_generation_payload(payload)


def parse_legacy_layout_dsl(
    layout_dsl: str,
    explanation: str = "Generated layout.",
) -> LayoutGenerationPayload:
    layout_tuple = ast.literal_eval(layout_dsl)
    if not isinstance(layout_tuple, tuple) or len(layout_tuple) < 4:
        raise ValueError("Legacy layout DSL must be a CanvasCoordinate tuple")
    node_type = layout_tuple[0]
    if node_type != "CanvasCoordinate":
        raise ValueError("Legacy layout DSL root must be CanvasCoordinate")
    canvas_size = _pair(layout_tuple[2], "CanvasCoordinate size")
    canvas = LayoutCanvas(
        width=round(canvas_size[0]),
        height=round(canvas_size[1]),
        ratio=_ratio_label(canvas_size[0], canvas_size[1]),
    )
    slots: list[LayoutSlot] = []
    counters = {
        "ThemeTitle": 0,
        "ThemeImage": 0,
        "GroupCoordinate": 0,
        "Icon": 0,
        "Headline": 0,
        "Content": 0,
    }

    def append_slot(
        slot_type: str,
        position: tuple[float, float],
        size: tuple[float, float],
        group_index: int | None,
    ) -> int:
        slot_index = group_index if slot_type in {"Icon", "Headline", "Content"} else counters[slot_type]
        counters[slot_type] += 1
        slots.append(
            LayoutSlot(
                slotType=slot_type,  # type: ignore[arg-type]
                slotIndex=slot_index or 0,
                groupIndex=group_index,
                x=_round(position[0]),
                y=_round(position[1]),
                width=_round(size[0]),
                height=_round(size[1]),
                label=slot_type,
            )
        )
        return slot_index or 0

    def walk(
        node: Any,
        parent_position: tuple[float, float],
        current_group_index: int | None = None,
    ) -> None:
        if not isinstance(node, tuple) or len(node) < 3:
            raise ValueError("Legacy layout nodes must be tuples")
        raw_type = node[0]
        if not isinstance(raw_type, str):
            raise ValueError("Legacy layout node type must be a string")
        slot_type = _canonical_slot_type(raw_type)
        position = _pair(node[1], f"{raw_type} position")
        size = _pair(node[2], f"{raw_type} size")
        absolute = (
            parent_position[0] + position[0],
            parent_position[1] + position[1],
        )
        children = _legacy_children(node)

        if slot_type == "CanvasCoordinate":
            for child in children:
                walk(child, absolute, current_group_index)
            return

        if slot_type == "GroupCoordinate":
            group_index = counters["GroupCoordinate"]
            append_slot(slot_type, absolute, size, group_index)
            for child in children:
                walk(child, absolute, group_index)
            return

        append_slot(slot_type, absolute, size, current_group_index)

    walk(layout_tuple, (0, 0))
    return LayoutGenerationPayload(
        explanation=explanation,
        canvas=canvas,
        slots=slots,
    )


def _normalize_layout_generation_payload(payload: Any) -> LayoutGenerationPayload:
    if not isinstance(payload, dict):
        raise ValueError("Layout payload must be a JSON object")
    if "layout_dsl" in payload:
        return parse_legacy_layout_dsl(
            str(payload["layout_dsl"]),
            explanation=str(payload.get("explanation") or "Generated layout."),
        )
    layout = payload.get("layout")
    if isinstance(layout, dict) and "canvas_size" in layout:
        return _layout_generation_from_legacy_dict(
            layout,
            explanation=str(payload.get("explanation") or "Generated layout."),
        )

    normalized = dict(payload)
    if "canvas" not in normalized and "canvasSize" in normalized:
        normalized["canvas"] = normalized["canvasSize"]
    if "slots" not in normalized and "layoutSlots" in normalized:
        normalized["slots"] = normalized["layoutSlots"]

    canvas = _normalize_layout_canvas(normalized.get("canvas"))
    slots = _normalize_layout_slots(normalized.get("slots"))
    return LayoutGenerationPayload(
        explanation=str(normalized.get("explanation") or "Generated layout."),
        canvas=canvas,
        slots=slots,
    )


def _layout_generation_from_legacy_dict(
    layout: dict[str, Any],
    explanation: str,
) -> LayoutGenerationPayload:
    canvas_size = _pair(layout.get("canvas_size"), "canvas_size")
    canvas = LayoutCanvas(
        width=round(canvas_size[0]),
        height=round(canvas_size[1]),
        ratio=_ratio_label(canvas_size[0], canvas_size[1]),
    )
    slots: list[LayoutSlot] = []

    for index, item in enumerate(layout.get("theme_title_list") or []):
        slots.append(_slot_from_legacy_item("ThemeTitle", item, index, None))
    for index, item in enumerate(layout.get("theme_image_list") or []):
        slots.append(_slot_from_legacy_item("ThemeImage", item, index, None))
    for group_index, bullet in enumerate(layout.get("bullet_list") or []):
        if not isinstance(bullet, dict):
            continue
        child_slots: list[LayoutSlot] = []
        for slot_type, key in [("Icon", "icon"), ("Headline", "headline"), ("Content", "content")]:
            if key in bullet:
                child_slots.append(
                    _slot_from_legacy_item(slot_type, bullet[key], group_index, group_index)
                )
        if child_slots:
            x1 = min(slot.x for slot in child_slots)
            y1 = min(slot.y for slot in child_slots)
            x2 = max(slot.x + slot.width for slot in child_slots)
            y2 = max(slot.y + slot.height for slot in child_slots)
            slots.append(
                LayoutSlot(
                    slotType="GroupCoordinate",
                    slotIndex=group_index,
                    groupIndex=group_index,
                    x=_round(x1),
                    y=_round(y1),
                    width=_round(x2 - x1),
                    height=_round(y2 - y1),
                    label="GroupCoordinate",
                )
            )
            slots.extend(child_slots)
    return LayoutGenerationPayload(explanation=explanation, canvas=canvas, slots=slots)


def _slot_from_legacy_item(
    slot_type: str,
    item: Any,
    slot_index: int,
    group_index: int | None,
) -> LayoutSlot:
    if not isinstance(item, dict):
        raise ValueError(f"{slot_type} legacy item must be an object")
    position = _pair(item.get("position"), f"{slot_type} position")
    size = _pair(item.get("size"), f"{slot_type} size")
    return LayoutSlot(
        slotType=slot_type,  # type: ignore[arg-type]
        slotIndex=slot_index,
        groupIndex=group_index,
        x=_round(position[0]),
        y=_round(position[1]),
        width=_round(size[0]),
        height=_round(size[1]),
        label=slot_type,
    )


def _normalize_layout_canvas(value: Any) -> LayoutCanvas:
    if isinstance(value, dict):
        if "width" in value and "height" in value:
            width = int(value["width"])
            height = int(value["height"])
            ratio = str(value.get("ratio") or _ratio_label(width, height))
            return LayoutCanvas(width=width, height=height, ratio=ratio)
        if "size" in value:
            width, height = _pair(value["size"], "canvas.size")
            return LayoutCanvas(
                width=round(width),
                height=round(height),
                ratio=str(value.get("ratio") or _ratio_label(width, height)),
            )
    if isinstance(value, (list, tuple)):
        width, height = _pair(value, "canvas")
        return LayoutCanvas(
            width=round(width),
            height=round(height),
            ratio=_ratio_label(width, height),
        )
    raise ValueError("Layout canvas must include width and height")


def _normalize_layout_slots(value: Any) -> list[LayoutSlot]:
    if not isinstance(value, list):
        raise ValueError("Layout slots must be a list")
    slots: list[LayoutSlot] = []
    counters: dict[str, int] = {}
    for raw_slot in value:
        if not isinstance(raw_slot, dict):
            continue
        slot = dict(raw_slot)
        raw_type = (
            slot.get("slotType")
            or slot.get("slot_type")
            or slot.get("type")
            or slot.get("kind")
        )
        slot_type = _canonical_slot_type(str(raw_type or ""))
        position = slot.get("position")
        size = slot.get("size")
        x = slot.get("x")
        y = slot.get("y")
        width = slot.get("width")
        height = slot.get("height")
        if position is not None:
            x, y = _pair(position, f"{slot_type} position")
        if size is not None:
            width, height = _pair(size, f"{slot_type} size")
        if x is None or y is None or width is None or height is None:
            raise ValueError(f"{slot_type} slot must include x, y, width, and height")
        slot_index = slot.get("slotIndex", slot.get("slot_index"))
        if slot_index is None:
            slot_index = counters.get(slot_type, 0)
        counters[slot_type] = counters.get(slot_type, 0) + 1
        group_index = slot.get("groupIndex", slot.get("group_index"))
        slots.append(
            LayoutSlot(
                slotType=slot_type,  # type: ignore[arg-type]
                slotIndex=int(slot_index),
                groupIndex=int(group_index) if group_index is not None else None,
                x=_round(float(x)),
                y=_round(float(y)),
                width=_round(float(width)),
                height=_round(float(height)),
                label=str(slot.get("label") or slot_type),
            )
        )
    return slots


def _select_information_asset(
    arguments: DesignLayoutArguments,
    context: ToolExecutionContext,
) -> tuple[DesignAsset, InformationAssetPayload] | None:
    candidates: list[tuple[DesignAsset, InformationAssetPayload]] = []
    for asset in context.repository.list_assets(context.workspace_id):
        if asset.kind != "information":
            continue
        information = _asset_information_payload(asset)
        if information is not None:
            candidates.append((asset, information))

    if arguments.sourceAssetId is not None:
        return next(
            (
                candidate
                for candidate in candidates
                if candidate[0].id == arguments.sourceAssetId
            ),
            None,
        )
    if not candidates:
        return None

    request_tokens = _tokens(arguments.request)
    if not request_tokens:
        return candidates[-1]

    def score(candidate: tuple[DesignAsset, InformationAssetPayload]) -> tuple[int, str]:
        asset, information = candidate
        text = " ".join(
            [
                asset.title,
                asset.description or "",
                information.title,
                information.summary,
                *[
                    f"{bullet.headline} {bullet.body} {bullet.iconKeyword}"
                    for bullet in information.bulletPoints
                ],
            ]
        )
        return (len(request_tokens & _tokens(text)), asset.createdAt.isoformat())

    return max(candidates, key=score)


def _asset_information_payload(asset: DesignAsset) -> InformationAssetPayload | None:
    try:
        payload = dict(asset.payload or {})
        payload.setdefault("title", asset.title)
        if asset.description and "summary" not in payload:
            payload["summary"] = asset.description
        return InformationAssetPayload.model_validate(_normalize_information_payload(payload))
    except (ValidationError, ValueError):
        return None


def _target_layout_canvas(
    arguments: DesignLayoutArguments,
    context: ToolExecutionContext,
) -> LayoutCanvas:
    normalized_ratio = _normalize_canvas_ratio(arguments.canvasRatio)
    if normalized_ratio:
        width, height = CANVAS_RATIO_SIZES[normalized_ratio]
        return LayoutCanvas(width=width, height=height, ratio=normalized_ratio)

    document = context.repository.get_canvas_document(context.workspace_id)
    if document is not None:
        return LayoutCanvas(
            width=document.width,
            height=document.height,
            ratio=_ratio_label(document.width, document.height),
        )

    width, height = CANVAS_RATIO_SIZES["16:9"]
    return LayoutCanvas(width=width, height=height, ratio="16:9")


def _layout_messages(
    arguments: DesignLayoutArguments,
    information: InformationAssetPayload,
    canvas: LayoutCanvas,
) -> list[dict[str, str]]:
    return [
        {
            "role": "system",
            "content": (
                "You are GraphiMind's design_layout tool. Return only valid JSON "
                "matching the requested schema. Produce flat editable slots for "
                "ThemeTitle, ThemeImage, GroupCoordinate, Icon, Headline, and "
                "Content. GroupCoordinate slots define containers; Icon, Headline, "
                "and Content slots inside the same bullet must share groupIndex. "
                "All x, y, width, and height values are canvas coordinates."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Layout request: {arguments.request}\n"
                f"Canvas: {canvas.width}x{canvas.height} ({canvas.ratio})\n"
                f"Information asset JSON:\n{information.model_dump_json()}\n"
                "Create one layout. Include one ThemeTitle, at least one "
                "ThemeImage, and one GroupCoordinate for each bullet when possible."
            ),
        },
    ]


def _repair_layout_messages(
    arguments: DesignLayoutArguments,
    invalid_output: str,
    validation_error: str,
) -> list[dict[str, str]]:
    return [
        {
            "role": "system",
            "content": (
                "Repair the design_layout output. Return only valid JSON matching "
                "the structured layout schema."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Original layout request:\n{arguments.request}\n\n"
                f"Invalid output:\n{invalid_output}\n\n"
                f"Validation error:\n{validation_error}"
            ),
        },
    ]


def _layout_response_format() -> dict[str, Any]:
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "graphimind_design_layout_asset",
            "strict": True,
            "schema": LayoutGenerationPayload.model_json_schema(),
        },
    }


def _compose_layout_payload(
    generation: LayoutGenerationPayload,
    source_asset: DesignAsset,
    information: InformationAssetPayload,
    used_fallback: bool,
) -> DesignLayoutAssetPayload:
    return DesignLayoutAssetPayload.model_validate(
        {
            "schemaVersion": 1,
            "sourceInformationAssetId": source_asset.id,
            "informationSnapshot": information.model_dump(mode="json"),
            "explanation": generation.explanation,
            "canvas": generation.canvas.model_dump(mode="json"),
            "slots": [slot.model_dump(mode="json") for slot in generation.slots],
            "usedFallback": used_fallback,
        }
    )


def _fallback_layout(
    arguments: DesignLayoutArguments,
    information: InformationAssetPayload,
    canvas: LayoutCanvas,
) -> LayoutGenerationPayload:
    width = float(canvas.width)
    height = float(canvas.height)
    margin = max(32.0, min(width, height) * 0.06)
    gap = max(16.0, min(width, height) * 0.025)
    title_height = max(72.0, height * 0.14)
    slots: list[LayoutSlot] = [
        LayoutSlot(
            slotType="ThemeTitle",
            slotIndex=0,
            x=_round(margin),
            y=_round(margin * 0.8),
            width=_round(width - margin * 2),
            height=_round(title_height),
            label="ThemeTitle",
        )
    ]

    bullet_count = max(1, len(information.bulletPoints))
    if width >= height:
        image_x = margin
        image_y = margin * 0.8 + title_height + gap
        image_w = (width - margin * 2 - gap) * 0.42
        image_h = height - image_y - margin
        group_x = image_x + image_w + gap
        group_y = image_y
        group_w = width - group_x - margin
        group_h = max(80.0, (height - group_y - margin - gap * (bullet_count - 1)) / bullet_count)
    else:
        image_x = margin
        image_y = margin * 0.8 + title_height + gap
        image_w = width - margin * 2
        image_h = max(140.0, (height - image_y - margin) * 0.34)
        group_x = margin
        group_y = image_y + image_h + gap
        group_w = width - margin * 2
        group_h = max(80.0, (height - group_y - margin - gap * (bullet_count - 1)) / bullet_count)

    slots.append(
        LayoutSlot(
            slotType="ThemeImage",
            slotIndex=0,
            x=_round(image_x),
            y=_round(image_y),
            width=_round(image_w),
            height=_round(image_h),
            label="ThemeImage",
        )
    )

    icon_size = max(40.0, min(group_h * 0.48, group_w * 0.18))
    for index in range(bullet_count):
        y = group_y + index * (group_h + gap)
        slots.append(
            LayoutSlot(
                slotType="GroupCoordinate",
                slotIndex=index,
                groupIndex=index,
                x=_round(group_x),
                y=_round(y),
                width=_round(group_w),
                height=_round(group_h),
                label="GroupCoordinate",
            )
        )
        slots.append(
            LayoutSlot(
                slotType="Icon",
                slotIndex=index,
                groupIndex=index,
                x=_round(group_x + gap),
                y=_round(y + gap),
                width=_round(icon_size),
                height=_round(icon_size),
                label="Icon",
            )
        )
        text_x = group_x + gap * 2 + icon_size
        text_w = max(80.0, group_w - (text_x - group_x) - gap)
        slots.append(
            LayoutSlot(
                slotType="Headline",
                slotIndex=index,
                groupIndex=index,
                x=_round(text_x),
                y=_round(y + gap * 0.9),
                width=_round(text_w),
                height=_round(max(28.0, group_h * 0.28)),
                label="Headline",
            )
        )
        slots.append(
            LayoutSlot(
                slotType="Content",
                slotIndex=index,
                groupIndex=index,
                x=_round(text_x),
                y=_round(y + gap + max(30.0, group_h * 0.3)),
                width=_round(text_w),
                height=_round(max(32.0, group_h * 0.48)),
                label="Content",
            )
        )

    return LayoutGenerationPayload(
        explanation=(
            "Fallback layout generated locally after the model output could not "
            "be repaired. It keeps the title, theme image, and bullet groups in "
            "editable slots."
        ),
        canvas=canvas,
        slots=slots,
    )


def _layout_asset_title(information: InformationAssetPayload) -> str:
    title = f"Layout: {information.title}"
    return title[:140]


def _layout_tool_payload_summary(
    asset: DesignAsset,
    layout: DesignLayoutAssetPayload,
) -> dict[str, Any]:
    group_count = len([slot for slot in layout.slots if slot.slotType == "GroupCoordinate"])
    return {
        "kind": "layout",
        "assetId": asset.id,
        "title": asset.title,
        "sourceInformationAssetId": layout.sourceInformationAssetId,
        "slotCount": len(layout.slots),
        "groupCount": group_count,
        "canvas": layout.canvas.model_dump(mode="json"),
        "usedFallback": layout.usedFallback,
    }


def _legacy_children(node: tuple[Any, ...]) -> list[Any]:
    if len(node) < 4:
        return []
    children = node[3]
    if isinstance(children, list):
        return children
    if isinstance(children, tuple):
        return list(children)
    return []


def _canonical_slot_type(raw_type: str) -> str:
    normalized = raw_type.strip()
    key = normalized.replace("-", "_").replace(" ", "_")
    return LAYOUT_SLOT_TYPES.get(key, LAYOUT_SLOT_TYPES.get(key.lower(), normalized))


def _normalize_canvas_ratio(value: str | None) -> str | None:
    if not value:
        return None
    normalized = value.strip()
    aliases = {
        "1x1": "1:1",
        "4x3": "4:3",
        "16x9": "16:9",
        "a4 vertical": "A4-vertical",
        "a4-vertical": "A4-vertical",
        "a4 portrait": "A4-vertical",
        "a4 horizontal": "A4-horizontal",
        "a4-horizontal": "A4-horizontal",
        "a4 landscape": "A4-horizontal",
    }
    key = normalized.lower().replace("/", ":")
    return aliases.get(key, normalized if normalized in CANVAS_RATIO_SIZES else None)


def _ratio_label(width: float, height: float) -> str:
    if height <= 0:
        return "custom"
    ratio = width / height
    known = {
        "1:1": 1.0,
        "4:3": 4 / 3,
        "16:9": 16 / 9,
        "A4-vertical": 724 / 1024,
        "A4-horizontal": 1024 / 724,
    }
    return min(known, key=lambda label: abs(known[label] - ratio))


def _pair(value: Any, label: str) -> tuple[float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(f"{label} must be a two-item coordinate pair")
    return (float(value[0]), float(value[1]))


def _round(value: float) -> float:
    return round(float(value), 3)


def _tokens(value: str) -> set[str]:
    return {
        token
        for token in "".join(
            character.lower() if character.isalnum() else " " for character in value
        ).split()
        if len(token) > 2
    }


def _information_messages(
    arguments: CollectInformationArguments,
) -> list[dict[str, str]]:
    audience = f"\nAudience: {arguments.audience}" if arguments.audience else ""
    language = f"\nLanguage: {arguments.language}" if arguments.language else ""
    return [
        {
            "role": "system",
            "content": (
                "You are GraphiMind's collect_information tool. Generate concise, "
                "editable information assets for infographic design. Return only "
                "valid JSON matching the requested schema. Keep bullet bodies "
                "specific and compact. iconKeyword values should be simple nouns "
                "or two-word phrases suitable for icon search."
            ),
        },
        {
            "role": "user",
            "content": (
                f"User request: {arguments.request}{audience}{language}\n"
                "Create one information asset with 3 to 6 bulletPoints."
            ),
        },
    ]


def _repair_messages(
    arguments: CollectInformationArguments,
    invalid_output: str,
    validation_error: str,
) -> list[dict[str, str]]:
    return [
        {
            "role": "system",
            "content": (
                "Repair the collect_information output. Return only valid JSON "
                "matching the information asset schema."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Original user request:\n{arguments.request}\n\n"
                f"Invalid output:\n{invalid_output}\n\n"
                f"Validation error:\n{validation_error}"
            ),
        },
    ]


def _information_response_format() -> dict[str, Any]:
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "graphimind_information_asset",
            "strict": True,
            "schema": InformationAssetPayload.model_json_schema(),
        },
    }


def _parse_information_payload(content: str) -> InformationAssetPayload:
    payload = json.loads(_extract_json(content))
    return InformationAssetPayload.model_validate(_normalize_information_payload(payload))


def _normalize_information_payload(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Information payload must be a JSON object")
    if isinstance(payload.get("informationAssets"), list) and payload["informationAssets"]:
        first_asset = payload["informationAssets"][0]
        if isinstance(first_asset, dict):
            payload = first_asset
    normalized = dict(payload)
    if "summary" not in normalized and "subtitle" in normalized:
        normalized["summary"] = normalized["subtitle"]
    if "bulletPoints" not in normalized and "bullet_points" in normalized:
        normalized["bulletPoints"] = normalized["bullet_points"]
    if "iconKeywords" not in normalized and "icon_keywords" in normalized:
        normalized["iconKeywords"] = normalized["icon_keywords"]

    bullets: list[dict[str, Any]] = []
    raw_bullets = normalized.get("bulletPoints")
    if isinstance(raw_bullets, list):
        for raw_bullet in raw_bullets:
            if isinstance(raw_bullet, str):
                headline, body = _split_bullet_string(raw_bullet)
                raw_bullet = {
                    "headline": headline,
                    "body": body,
                    "iconKeyword": _derive_icon_keyword(headline),
                }
            if not isinstance(raw_bullet, dict):
                continue
            bullet = dict(raw_bullet)
            if "iconKeyword" not in bullet and "icon_keyword" in bullet:
                bullet["iconKeyword"] = bullet["icon_keyword"]
            if "headline" not in bullet and "title" in bullet:
                bullet["headline"] = bullet["title"]
            if not bullet.get("iconKeyword"):
                bullet["iconKeyword"] = _derive_icon_keyword(
                    str(bullet.get("headline") or bullet.get("heading") or "idea")
                )
            if "headline" not in bullet and "heading" in bullet:
                bullet["headline"] = bullet["heading"]
            bullets.append(
                {
                    "headline": bullet.get("headline"),
                    "body": bullet.get("body"),
                    "iconKeyword": bullet.get("iconKeyword"),
                }
            )
    normalized["bulletPoints"] = bullets

    raw_keywords = normalized.get("iconKeywords")
    if not isinstance(raw_keywords, list) or not raw_keywords:
        normalized["iconKeywords"] = [
            bullet["iconKeyword"]
            for bullet in bullets
            if isinstance(bullet.get("iconKeyword"), str)
        ]
    return {
        "title": normalized.get("title"),
        "summary": normalized.get("summary"),
        "bulletPoints": normalized.get("bulletPoints"),
        "iconKeywords": normalized.get("iconKeywords"),
    }


def _split_bullet_string(value: str) -> tuple[str, str]:
    cleaned = " ".join(value.strip().split())
    if not cleaned:
        return "Key point", "Add details for this point."
    for separator in (":", " - ", " — ", " -- "):
        if separator in cleaned:
            headline, body = cleaned.split(separator, 1)
            return headline.strip()[:120] or "Key point", body.strip() or cleaned
    words = cleaned.split()
    headline = " ".join(words[:3])
    return headline[:120] or "Key point", cleaned


def _derive_icon_keyword(headline: str) -> str:
    words = [
        word.strip(".,:;!?()[]{}").lower()
        for word in headline.split()
        if word.strip(".,:;!?()[]{}")
    ]
    if not words:
        return "idea"
    return " ".join(words[:2])[:40]


def _extract_json(content: str) -> str:
    cleaned = content.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.removeprefix("```json").removeprefix("```").strip()
        cleaned = cleaned.removesuffix("```").strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError("No JSON object found in tool output")
    return cleaned[start : end + 1]


def _looks_like_structured_output_error(message: str) -> bool:
    lowered = message.lower()
    return "response_format" in lowered or "json_schema" in lowered


def _tool_payload_summary(
    asset: DesignAsset,
    information: InformationAssetPayload,
) -> dict[str, Any]:
    return {
        "kind": "information",
        "assetId": asset.id,
        "title": information.title,
        "summary": information.summary,
        "bulletCount": len(information.bulletPoints),
        "iconKeywords": information.iconKeywords,
    }
