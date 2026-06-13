from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def utc_now() -> datetime:
    return datetime.now(UTC)


class InformationBlock(BaseModel):
    heading: str = Field(min_length=1, max_length=120)
    body: str = Field(min_length=1, max_length=600)


class InformationBullet(BaseModel):
    headline: str = Field(min_length=1, max_length=120)
    body: str = Field(min_length=1, max_length=600)
    iconKeyword: str = Field(min_length=1, max_length=40)

    model_config = ConfigDict(extra="forbid")


class InformationAssetPayload(BaseModel):
    title: str = Field(min_length=1, max_length=140)
    summary: str = Field(min_length=1, max_length=700)
    bulletPoints: list[InformationBullet] = Field(min_length=3, max_length=6)
    iconKeywords: list[str] = Field(min_length=1, max_length=12)

    @field_validator("iconKeywords")
    @classmethod
    def normalize_icon_keywords(cls, value: list[str]) -> list[str]:
        unique: list[str] = []
        for keyword in value:
            cleaned = " ".join(keyword.strip().split())
            if cleaned and cleaned not in unique:
                unique.append(cleaned)
        if not unique:
            raise ValueError("iconKeywords must include at least one keyword")
        return unique

    model_config = ConfigDict(extra="forbid")


LayoutSlotType = Literal[
    "ThemeTitle",
    "ThemeImage",
    "GroupCoordinate",
    "Icon",
    "Headline",
    "Content",
]


class LayoutCanvas(BaseModel):
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    ratio: str = Field(min_length=1, max_length=32)

    model_config = ConfigDict(extra="forbid")


class LayoutSlot(BaseModel):
    slotType: LayoutSlotType
    slotIndex: int = Field(ge=0)
    groupIndex: int | None = Field(default=None, ge=0)
    x: float = Field(ge=0)
    y: float = Field(ge=0)
    width: float = Field(gt=0)
    height: float = Field(gt=0)
    label: str | None = Field(default=None, max_length=120)

    model_config = ConfigDict(extra="forbid")


class LayoutGenerationPayload(BaseModel):
    explanation: str = Field(min_length=1, max_length=1200)
    canvas: LayoutCanvas
    slots: list[LayoutSlot] = Field(min_length=3, max_length=80)

    @model_validator(mode="after")
    def validate_layout_semantics(self) -> LayoutGenerationPayload:
        slot_types = [slot.slotType for slot in self.slots]
        if "ThemeTitle" not in slot_types:
            raise ValueError("layout must include at least one ThemeTitle slot")
        if "ThemeImage" not in slot_types:
            raise ValueError("layout must include at least one ThemeImage slot")
        if "GroupCoordinate" not in slot_types:
            raise ValueError("layout must include at least one GroupCoordinate slot")
        for slot in self.slots:
            if slot.x + slot.width > self.canvas.width:
                raise ValueError(f"{slot.slotType} slot exceeds canvas width")
            if slot.y + slot.height > self.canvas.height:
                raise ValueError(f"{slot.slotType} slot exceeds canvas height")
            if slot.slotType in {"Icon", "Headline", "Content"} and slot.groupIndex is None:
                raise ValueError(f"{slot.slotType} slot requires groupIndex")
        return self

    model_config = ConfigDict(extra="forbid")


class DesignLayoutAssetPayload(LayoutGenerationPayload):
    schemaVersion: Literal[1] = 1
    sourceInformationAssetId: int | None = None
    informationSnapshot: InformationAssetPayload
    usedFallback: bool = False

    model_config = ConfigDict(extra="forbid")


class TextDraft(BaseModel):
    title: str = Field(min_length=1, max_length=140)
    summary: str = Field(min_length=1, max_length=500)
    blocks: list[InformationBlock] = Field(min_length=3, max_length=5)


class CanvasElement(BaseModel):
    id: str = Field(min_length=1, max_length=80)
    kind: Literal["text", "rect"]
    x: float = Field(ge=0)
    y: float = Field(ge=0)
    width: float = Field(gt=0)
    height: float = Field(gt=0)
    rotation: float = 0
    text: str | None = Field(default=None, max_length=1200)
    fill: str = Field(default="#111827", min_length=1, max_length=32)
    fontSize: int | None = Field(default=None, ge=8, le=96)

    @field_validator("text")
    @classmethod
    def text_elements_need_text(cls, value: str | None, info: Any) -> str | None:
        if info.data.get("kind") == "text" and not value:
            raise ValueError("text Canvas Elements must include text")
        return value


class LayoutDraft(BaseModel):
    elements: list[CanvasElement] = Field(min_length=1)


class InfographicDraft(BaseModel):
    title: str
    summary: str
    blocks: list[InformationBlock] = Field(min_length=3, max_length=5)
    elements: list[CanvasElement] = Field(min_length=1)
    width: int = Field(default=1600, gt=0)
    height: int = Field(default=900, gt=0)
    background: str = "#f8fafc"


class Message(BaseModel):
    id: int | None = None
    workspaceId: int | None = None
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1)
    createdAt: datetime = Field(default_factory=utc_now)
    metadata: dict[str, Any] = Field(default_factory=dict)

    model_config = ConfigDict(from_attributes=True)


class GenerationModel(BaseModel):
    id: str
    label: str
    isDefault: bool = False


class DesignAsset(BaseModel):
    id: int | None = None
    workspaceId: int | None = None
    sourceMessageId: int | None = None
    kind: Literal["information", "text", "icon", "image", "background", "layout"]
    title: str = Field(min_length=1, max_length=140)
    description: str | None = Field(default=None, max_length=1000)
    payload: dict[str, Any] = Field(default_factory=dict)
    createdAt: datetime = Field(default_factory=utc_now)

    model_config = ConfigDict(from_attributes=True)


class CanvasDocument(BaseModel):
    id: int | None = None
    workspaceId: int | None = None
    fabricJson: dict[str, Any] = Field(default_factory=lambda: {"objects": []})
    width: int = Field(default=1600, gt=0)
    height: int = Field(default=900, gt=0)
    background: str = "#f8fafc"
    version: int = Field(default=1, ge=1)
    createdAt: datetime = Field(default_factory=utc_now)
    updatedAt: datetime = Field(default_factory=utc_now)

    model_config = ConfigDict(from_attributes=True)


class GenerationRequest(BaseModel):
    id: int | None = None
    workspaceId: int | None = None
    userMessageId: int | None = None
    assistantMessageId: int | None = None
    provider: str = "jiekou"
    model: str
    endpoint: str
    status: Literal["succeeded", "failed"]
    requestJson: dict[str, Any] = Field(default_factory=dict)
    responseJson: dict[str, Any] | None = None
    errorMessage: str | None = None
    durationMs: int | None = None
    createdAt: datetime = Field(default_factory=utc_now)

    model_config = ConfigDict(from_attributes=True)


class WorkspaceSummary(BaseModel):
    id: int
    title: str
    summary: str | None = None
    generationModel: str
    createdAt: datetime
    updatedAt: datetime

    model_config = ConfigDict(from_attributes=True)


class WorkspaceDetail(WorkspaceSummary):
    messages: list[Message] = Field(default_factory=list)
    assets: list[DesignAsset] = Field(default_factory=list)
    canvasDocument: CanvasDocument | None = None


class DraftOutcome(BaseModel):
    draft: InfographicDraft
    assistant_message: Message
    used_fallback: bool = False
    failure_reason: str | None = None
