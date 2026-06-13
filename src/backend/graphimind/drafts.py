from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Protocol

from pydantic import ValidationError

from graphimind.schemas import (
    CanvasElement,
    DraftOutcome,
    InfographicDraft,
    LayoutDraft,
    Message,
    TextDraft,
)


@dataclass(frozen=True)
class ProviderResponse:
    content: str


class LlmProvider(Protocol):
    def generate_text(
        self,
        user_request: str,
        generation_model: str | None = None,
        generation_effort: str | None = None,
    ) -> ProviderResponse:
        ...

    def generate_layout(
        self,
        user_request: str,
        text_draft: TextDraft,
        generation_model: str | None = None,
        generation_effort: str | None = None,
    ) -> ProviderResponse:
        ...

    def repair_json(
        self,
        stage: str,
        invalid_output: str,
        validation_error: str,
        generation_model: str | None = None,
        generation_effort: str | None = None,
    ) -> ProviderResponse:
        ...


@dataclass
class FakeProvider:
    text_responses: list[ProviderResponse] = field(default_factory=list)
    layout_responses: list[ProviderResponse] = field(default_factory=list)
    repair_responses: list[ProviderResponse] = field(default_factory=list)

    def generate_text(
        self,
        user_request: str,
        generation_model: str | None = None,
        generation_effort: str | None = None,
    ) -> ProviderResponse:
        return self._pop(self.text_responses, "text")

    def generate_layout(
        self,
        user_request: str,
        text_draft: TextDraft,
        generation_model: str | None = None,
        generation_effort: str | None = None,
    ) -> ProviderResponse:
        return self._pop(self.layout_responses, "layout")

    def repair_json(
        self,
        stage: str,
        invalid_output: str,
        validation_error: str,
        generation_model: str | None = None,
        generation_effort: str | None = None,
    ) -> ProviderResponse:
        return self._pop(self.repair_responses, "repair")

    @staticmethod
    def _pop(queue: list[ProviderResponse], stage: str) -> ProviderResponse:
        if not queue:
            raise RuntimeError(f"fake provider has no {stage} response")
        return queue.pop(0)


class DraftPipeline:
    def __init__(self, provider: LlmProvider) -> None:
        self.provider = provider

    def generate(
        self,
        user_request: str,
        generation_model: str | None = None,
        generation_effort: str | None = None,
    ) -> DraftOutcome:
        try:
            text_response = self.provider.generate_text(
                user_request, generation_model, generation_effort
            )
            text_draft = self._parse_with_repair(
                "text",
                text_response.content,
                TextDraft,
                generation_model,
                generation_effort,
            )

            layout_response = self.provider.generate_layout(
                user_request, text_draft, generation_model, generation_effort
            )
            layout_draft = self._parse_with_repair(
                "layout",
                layout_response.content,
                LayoutDraft,
                generation_model,
                generation_effort,
            )

            draft = InfographicDraft(
                title=text_draft.title,
                summary=text_draft.summary,
                blocks=text_draft.blocks,
                elements=layout_draft.elements,
            )
            return DraftOutcome(
                draft=draft,
                assistant_message=Message(
                    role="assistant",
                    content=(
                        f"Generated an infographic draft titled '{draft.title}' "
                        f"with {len(draft.blocks)} information blocks."
                    ),
                ),
            )
        except Exception as exc:  # noqa: BLE001 - provider and validation failures share fallback behavior.
            draft = build_fallback_draft(user_request)
            return DraftOutcome(
                draft=draft,
                assistant_message=Message(
                    role="assistant",
                    content=(
                        "Generated a deterministic fallback draft because the LLM "
                        f"pipeline failed: {type(exc).__name__}: {exc}"
                    ),
                    metadata={"fallback": True, "failure": str(exc)},
                ),
                used_fallback=True,
                failure_reason=str(exc),
            )

    def _parse_with_repair(
        self,
        stage: str,
        content: str,
        model: type[TextDraft | LayoutDraft],
        generation_model: str | None,
        generation_effort: str | None,
    ):
        try:
            return self._parse_json(content, model)
        except (json.JSONDecodeError, ValidationError, ValueError) as first_error:
            repaired = self.provider.repair_json(
                stage, content, str(first_error), generation_model, generation_effort
            )
            return self._parse_json(repaired.content, model)

    @staticmethod
    def _parse_json(content: str, model: type[TextDraft | LayoutDraft]):
        payload = json.loads(content)
        return model.model_validate(payload)


def build_fallback_draft(user_request: str) -> InfographicDraft:
    topic = _fallback_title(user_request)
    blocks = [
        {
            "heading": "Key Context",
            "body": f"Start with the core request: {topic}.",
        },
        {
            "heading": "Main Signal",
            "body": "Highlight the most important comparison, trend, or decision.",
        },
        {
            "heading": "Next Step",
            "body": "Leave space for editing the final recommendation on the Canvas.",
        },
    ]
    elements = [
        CanvasElement(
            id="fallback-title",
            kind="text",
            x=72,
            y=64,
            width=720,
            height=80,
            text=topic,
            fontSize=42,
            fill="#111827",
        ),
        CanvasElement(
            id="fallback-summary",
            kind="text",
            x=76,
            y=142,
            width=680,
            height=74,
            text="Fallback draft generated locally so the Workbench stays usable.",
            fontSize=22,
            fill="#475569",
        ),
        CanvasElement(
            id="fallback-accent",
            kind="rect",
            x=72,
            y=240,
            width=960,
            height=18,
            fill="#bfdbfe",
        ),
    ]
    for index, block in enumerate(blocks):
        elements.append(
            CanvasElement(
                id=f"fallback-block-{index + 1}",
                kind="text",
                x=96 + index * 330,
                y=300,
                width=280,
                height=190,
                text=f"{block['heading']}\n{block['body']}",
                fontSize=24,
                fill="#1f2937",
            )
        )
    return InfographicDraft(
        title=topic,
        summary="Fallback draft generated locally so the Workbench stays usable.",
        blocks=blocks,
        elements=elements,
    )


def _fallback_title(user_request: str) -> str:
    cleaned = " ".join(user_request.strip().split())
    if not cleaned:
        return "Untitled Infographic Draft"
    return cleaned[:90]
