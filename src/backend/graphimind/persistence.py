from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint, create_engine, select
from sqlalchemy.dialects.sqlite import JSON
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    relationship,
    sessionmaker,
)
from sqlalchemy.pool import StaticPool

from graphimind.schemas import (
    CanvasDocument,
    DesignAsset,
    GenerationRequest,
    Message,
    WorkspaceDetail,
    WorkspaceSummary,
)


class Base(DeclarativeBase):
    pass


class WorkspaceModel(Base):
    __tablename__ = "workspaces"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(140), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    generation_model: Mapped[str] = mapped_column(
        String(80), nullable=False, default="gpt-5.5"
    )
    legacy_generation_effort: Mapped[str] = mapped_column(
        "generation_effort", String(20), nullable=False, default="medium"
    )
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC))
    updated_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC))

    messages: Mapped[list[MessageModel]] = relationship(
        back_populates="workspace",
        cascade="all, delete-orphan",
        order_by="MessageModel.created_at",
    )
    assets: Mapped[list[DesignAssetModel]] = relationship(
        back_populates="workspace",
        cascade="all, delete-orphan",
        order_by="DesignAssetModel.created_at",
    )
    canvas_documents: Mapped[list[CanvasDocumentModel]] = relationship(
        back_populates="workspace",
        cascade="all, delete-orphan",
        order_by="CanvasDocumentModel.updated_at",
    )
    generation_requests: Mapped[list[GenerationRequestModel]] = relationship(
        back_populates="workspace",
        cascade="all, delete-orphan",
        order_by="GenerationRequestModel.created_at",
    )


class MessageModel(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id"), index=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC))

    workspace: Mapped[WorkspaceModel] = relationship(back_populates="messages")


class DesignAssetModel(Base):
    __tablename__ = "design_assets"

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id"), index=True)
    source_message_id: Mapped[int | None] = mapped_column(
        ForeignKey("messages.id"), nullable=True
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(140), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC))

    workspace: Mapped[WorkspaceModel] = relationship(back_populates="assets")


class CanvasDocumentModel(Base):
    __tablename__ = "canvas_documents"
    __table_args__ = (UniqueConstraint("workspace_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id"), index=True)
    fabric_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    width: Mapped[int] = mapped_column(default=1600)
    height: Mapped[int] = mapped_column(default=900)
    background: Mapped[str] = mapped_column(String(32), default="#f8fafc")
    version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC))
    updated_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC))

    workspace: Mapped[WorkspaceModel] = relationship(back_populates="canvas_documents")


class GenerationRequestModel(Base):
    __tablename__ = "generation_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id"), index=True)
    user_message_id: Mapped[int | None] = mapped_column(
        ForeignKey("messages.id"), nullable=True
    )
    assistant_message_id: Mapped[int | None] = mapped_column(
        ForeignKey("messages.id"), nullable=True
    )
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    model: Mapped[str] = mapped_column(String(80), nullable=False)
    endpoint: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    request_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    response_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC))

    workspace: Mapped[WorkspaceModel] = relationship(
        back_populates="generation_requests"
    )


SessionFactory = sessionmaker[Session]


def create_session_factory(database_url: str) -> SessionFactory:
    connect_args: dict[str, Any] = {}
    engine_kwargs: dict[str, Any] = {}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
        if database_url.endswith(":memory:"):
            engine_kwargs["poolclass"] = StaticPool

    engine = create_engine(database_url, connect_args=connect_args, **engine_kwargs)
    return sessionmaker(engine, expire_on_commit=False)


def init_database(session_factory: SessionFactory) -> None:
    engine = session_factory.kw["bind"]
    Base.metadata.create_all(engine)


class WorkspaceRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_workspaces(self) -> list[WorkspaceSummary]:
        rows = self.session.scalars(
            select(WorkspaceModel).order_by(WorkspaceModel.updated_at.desc())
        ).all()
        return [self._summary(row) for row in rows]

    def create_workspace(
        self,
        title: str = "Untitled Workspace",
        summary: str | None = None,
        generation_model: str = "gpt-5.5",
    ) -> WorkspaceSummary:
        now = datetime.now(UTC)
        row = WorkspaceModel(
            title=title,
            summary=summary,
            generation_model=generation_model,
            created_at=now,
            updated_at=now,
        )
        self.session.add(row)
        self.session.flush()
        return self._summary(row)

    def get_workspace(self, workspace_id: int) -> WorkspaceDetail:
        row = self._require_workspace(workspace_id)
        document = row.canvas_documents[-1] if row.canvas_documents else None
        return WorkspaceDetail(
            **self._summary(row).model_dump(),
            messages=[self._message(message) for message in row.messages],
            assets=[self._asset(asset) for asset in row.assets],
            canvasDocument=self._canvas_document(document) if document else None,
        )

    def list_messages(self, workspace_id: int) -> list[Message]:
        row = self._require_workspace(workspace_id)
        return [self._message(message) for message in row.messages]

    def list_assets(self, workspace_id: int) -> list[DesignAsset]:
        row = self._require_workspace(workspace_id)
        return [self._asset(asset) for asset in row.assets]

    def get_canvas_document(self, workspace_id: int) -> CanvasDocument | None:
        row = self._require_workspace(workspace_id)
        document = row.canvas_documents[-1] if row.canvas_documents else None
        return self._canvas_document(document) if document else None

    def list_generation_requests(self, workspace_id: int) -> list[GenerationRequest]:
        row = self._require_workspace(workspace_id)
        return [
            self._generation_request(request)
            for request in row.generation_requests
        ]

    def update_workspace(
        self, workspace_id: int, title: str | None = None, summary: str | None = None
    ) -> WorkspaceDetail:
        row = self._require_workspace(workspace_id)
        if title is not None:
            row.title = title
        if summary is not None:
            row.summary = summary
        row.updated_at = datetime.now(UTC)
        self.session.flush()
        return self.get_workspace(workspace_id)

    def delete_workspace(self, workspace_id: int) -> None:
        row = self._require_workspace(workspace_id)
        self.session.delete(row)
        self.session.flush()

    def append_message(
        self,
        workspace_id: int,
        role: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> Message:
        row = self._require_workspace(workspace_id)
        message = MessageModel(
            workspace_id=workspace_id,
            role=role,
            content=content,
            metadata_json=metadata or {},
        )
        row.updated_at = datetime.now(UTC)
        self.session.add(message)
        self.session.flush()
        return self._message(message)

    def update_generation_model(
        self, workspace_id: int, generation_model: str
    ) -> WorkspaceDetail:
        row = self._require_workspace(workspace_id)
        row.generation_model = generation_model
        row.updated_at = datetime.now(UTC)
        self.session.flush()
        return self.get_workspace(workspace_id)

    def create_design_asset(
        self,
        workspace_id: int,
        kind: str,
        title: str,
        description: str | None = None,
        payload: dict[str, Any] | None = None,
        source_message_id: int | None = None,
    ) -> DesignAsset:
        row = self._require_workspace(workspace_id)
        asset = DesignAssetModel(
            workspace_id=workspace_id,
            source_message_id=source_message_id,
            kind=kind,
            title=title,
            description=description,
            payload_json=payload or {},
        )
        row.updated_at = datetime.now(UTC)
        self.session.add(asset)
        self.session.flush()
        return self._asset(asset)

    def save_canvas_document(
        self, workspace_id: int, document: CanvasDocument
    ) -> CanvasDocument:
        row = self._require_workspace(workspace_id)
        now = datetime.now(UTC)
        document_row = row.canvas_documents[-1] if row.canvas_documents else None
        if document_row is None:
            document_row = CanvasDocumentModel(
                workspace_id=workspace_id,
                fabric_json=document.fabricJson,
                width=document.width,
                height=document.height,
                background=document.background,
                version=1,
                created_at=now,
                updated_at=now,
            )
            self.session.add(document_row)
        else:
            document_row.fabric_json = document.fabricJson
            document_row.width = document.width
            document_row.height = document.height
            document_row.background = document.background
            document_row.version += 1
            document_row.updated_at = now
        row.updated_at = now
        self.session.flush()
        return self._canvas_document(document_row)

    def create_generation_request(
        self,
        workspace_id: int,
        user_message_id: int | None,
        assistant_message_id: int | None,
        provider: str,
        model: str,
        endpoint: str,
        status: str,
        request_json: dict[str, Any],
        response_json: dict[str, Any] | None = None,
        error_message: str | None = None,
        duration_ms: int | None = None,
    ) -> GenerationRequest:
        self._require_workspace(workspace_id)
        row = GenerationRequestModel(
            workspace_id=workspace_id,
            user_message_id=user_message_id,
            assistant_message_id=assistant_message_id,
            provider=provider,
            model=model,
            endpoint=endpoint,
            status=status,
            request_json=request_json,
            response_json=response_json,
            error_message=error_message,
            duration_ms=duration_ms,
        )
        self.session.add(row)
        self.session.flush()
        return self._generation_request(row)

    def _require_workspace(self, workspace_id: int) -> WorkspaceModel:
        row = self.session.get(WorkspaceModel, workspace_id)
        if row is None:
            raise KeyError(f"Workspace {workspace_id} does not exist")
        return row

    @staticmethod
    def _summary(row: WorkspaceModel) -> WorkspaceSummary:
        return WorkspaceSummary(
            id=row.id,
            title=row.title,
            summary=row.summary,
            generationModel=row.generation_model,
            createdAt=row.created_at,
            updatedAt=row.updated_at,
        )

    @staticmethod
    def _message(row: MessageModel) -> Message:
        return Message(
            id=row.id,
            workspaceId=row.workspace_id,
            role=row.role,  # type: ignore[arg-type]
            content=row.content,
            createdAt=row.created_at,
            metadata=row.metadata_json or {},
        )

    @staticmethod
    def _asset(row: DesignAssetModel) -> DesignAsset:
        return DesignAsset(
            id=row.id,
            workspaceId=row.workspace_id,
            sourceMessageId=row.source_message_id,
            kind=row.kind,  # type: ignore[arg-type]
            title=row.title,
            description=row.description,
            payload=row.payload_json or {},
            createdAt=row.created_at,
        )

    @staticmethod
    def _canvas_document(row: CanvasDocumentModel) -> CanvasDocument:
        return CanvasDocument(
            id=row.id,
            workspaceId=row.workspace_id,
            fabricJson=row.fabric_json or {"objects": []},
            width=row.width,
            height=row.height,
            background=row.background,
            version=row.version,
            createdAt=row.created_at,
            updatedAt=row.updated_at,
        )

    @staticmethod
    def _generation_request(row: GenerationRequestModel) -> GenerationRequest:
        return GenerationRequest(
            id=row.id,
            workspaceId=row.workspace_id,
            userMessageId=row.user_message_id,
            assistantMessageId=row.assistant_message_id,
            provider=row.provider,
            model=row.model,
            endpoint=row.endpoint,
            status=row.status,  # type: ignore[arg-type]
            requestJson=row.request_json or {},
            responseJson=row.response_json,
            errorMessage=row.error_message,
            durationMs=row.duration_ms,
            createdAt=row.created_at,
        )
