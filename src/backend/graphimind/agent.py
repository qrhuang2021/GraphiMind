from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from graphimind.agent_tools import (
    LlmCallRecord,
    ToolChatClient,
    ToolExecutionContext,
    ToolExecutor,
    ToolRegistry,
    ToolResult,
)
from graphimind.providers import ChatCompletionResult, JiekouChatError, ToolCall
from graphimind.schemas import Message

MAIN_AGENT_SYSTEM_PROMPT = (
    "You are GraphiMind's main design agent inside a compact infographic workbench. "
    "The user sends natural-language design requests and does not choose tools. "
    "Decide whether a tool is needed. Use collect_information when the user asks "
    "for an infographic, facts, key points, structured content, or source material "
    "that should become an editable information asset. Use design_layout when the "
    "user asks for a layout, composition, arrangement, or a complete infographic "
    "draft that should become an editable layout asset. You may call multiple "
    "tools over multiple rounds when the later tool needs the result of an earlier "
    "tool. After tool results are returned, either call another useful tool or "
    "reply briefly. Never claim that a layout was applied to the canvas; the user "
    "must explicitly apply layout assets from Chat."
)


class AgentLoopError(RuntimeError):
    def __init__(self, message: str, records: list[LlmCallRecord]) -> None:
        super().__init__(message)
        self.records = records


@dataclass(frozen=True)
class AgentLoopOutcome:
    content: str
    tool_results: list[ToolResult] = field(default_factory=list)
    call_records: list[LlmCallRecord] = field(default_factory=list)


class AgentToolLoop:
    def __init__(
        self,
        llm_client: ToolChatClient,
        registry: ToolRegistry,
        executor: ToolExecutor,
        max_tool_rounds: int = 4,
    ) -> None:
        self.llm_client = llm_client
        self.registry = registry
        self.executor = executor
        self.max_tool_rounds = max_tool_rounds

    def run(
        self,
        history: list[Message],
        generation_model: str,
        context: ToolExecutionContext,
    ) -> AgentLoopOutcome:
        conversation = _conversation_messages(history)
        records: list[LlmCallRecord] = []
        tool_results: list[ToolResult] = []
        saw_tool_result = False

        for _round_index in range(self.max_tool_rounds):
            planned_stage = "final" if saw_tool_result else "planner"
            result = self._create_completion(
                conversation,
                generation_model,
                planned_stage,
                records,
                tools_enabled=True,
            )
            tool_calls = result.tool_calls or []
            actual_stage = (
                "planner" if tool_calls else "final" if saw_tool_result else "planner"
            )
            records[-1] = LlmCallRecord.from_result(
                actual_stage,
                generation_model,
                result,
            )

            if not tool_calls:
                return AgentLoopOutcome(
                    content=_final_content(result.content, tool_results),
                    tool_results=tool_results,
                    call_records=records,
                )

            conversation.append(_assistant_tool_call_message(result, tool_calls))
            round_results = self.executor.execute(tool_calls, context)
            tool_results.extend(round_results)
            for tool_result in round_results:
                records.extend(tool_result.call_records)
                conversation.append(_tool_message(tool_result))
            saw_tool_result = True

        final_result = self._create_completion(
            [
                *conversation,
                {
                    "role": "system",
                    "content": (
                        "Stop calling tools and produce a concise final response "
                        "based on the tool results already provided."
                    ),
                },
            ],
            generation_model,
            "final",
            records,
            tools_enabled=False,
        )
        records[-1] = LlmCallRecord.from_result("final", generation_model, final_result)
        return AgentLoopOutcome(
            content=_final_content(final_result.content, tool_results),
            tool_results=tool_results,
            call_records=records,
        )

    def _create_completion(
        self,
        messages: list[dict[str, Any]],
        generation_model: str,
        stage: str,
        records: list[LlmCallRecord],
        tools_enabled: bool = True,
    ) -> ChatCompletionResult:
        try:
            result = self.llm_client.create_chat_completion(
                messages,
                model=generation_model,
                tools=self.registry.to_openai_tools() if tools_enabled else None,
                tool_choice="auto" if tools_enabled else None,
                max_tokens=900,
                temperature=0.45,
            )
            records.append(
                LlmCallRecord.from_result(
                    "planner" if stage == "planner" else "final",
                    generation_model,
                    result,
                )
            )
            return result
        except JiekouChatError as exc:
            record = LlmCallRecord.from_error(
                "planner" if stage == "planner" else "final",
                generation_model,
                exc,
            )
            records.append(record)
            raise AgentLoopError(str(exc), records) from exc


def _conversation_messages(history: list[Message]) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": MAIN_AGENT_SYSTEM_PROMPT}
    ]
    for message in history:
        messages.append({"role": message.role, "content": message.content})
    return messages


def _assistant_tool_call_message(
    result: ChatCompletionResult,
    tool_calls: list[ToolCall],
) -> dict[str, Any]:
    return {
        "role": "assistant",
        "content": result.content or "",
        "tool_calls": [
            {
                "id": tool_call.id,
                "type": "function",
                "function": {
                    "name": tool_call.name,
                    "arguments": tool_call.raw_arguments
                    or json.dumps(tool_call.arguments, ensure_ascii=True),
                },
            }
            for tool_call in tool_calls
        ],
    }


def _tool_message(result: ToolResult) -> dict[str, Any]:
    return {
        "role": "tool",
        "tool_call_id": result.tool_call_id,
        "name": result.name,
        "content": result.to_tool_message_content(),
    }


def _final_content(content: str, tool_results: list[ToolResult]) -> str:
    trimmed = content.strip()
    if trimmed:
        return trimmed
    succeeded_assets = [
        result for result in tool_results if result.status == "succeeded" and result.asset_id
    ]
    if succeeded_assets:
        asset_kinds = {str(result.payload.get("kind")) for result in succeeded_assets if result.payload}
        if "layout" in asset_kinds:
            return "Created a layout asset in Chat. Use Apply Layout when you want to place it on the canvas."
        return "Created an information block in Chat. You can insert it into the canvas."
    if tool_results:
        return "I could not create the requested asset yet. Check the tool trace for details."
    return "I am ready to help with the infographic workspace."
