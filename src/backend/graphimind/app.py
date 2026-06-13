from __future__ import annotations

import os
from typing import Any, Protocol

from fastapi import Depends, FastAPI, HTTPException, Response, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from graphimind.agent import AgentLoopError, AgentToolLoop
from graphimind.agent_tools import (
    LlmCallRecord,
    ToolExecutionContext,
    ToolExecutor,
    create_default_tool_registry,
)
from graphimind.persistence import (
    SessionFactory,
    WorkspaceRepository,
    create_session_factory,
    init_database,
)
from graphimind.providers import ChatCompletionResult, JiekouChatClient, JiekouChatError
from graphimind.schemas import (
    CanvasDocument,
    DesignAsset,
    GenerationModel,
    GenerationRequest,
    WorkspaceDetail,
    WorkspaceSummary,
)
from graphimind.settings import Settings


class ChatClient(Protocol):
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


class CreateWorkspaceRequest(BaseModel):
    title: str = Field(default="Untitled Workspace", min_length=1, max_length=140)
    generationModel: str | None = Field(default=None, min_length=1, max_length=80)


class UpdateWorkspaceRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=140)
    summary: str | None = Field(default=None, max_length=500)
    generationModel: str | None = Field(default=None, min_length=1, max_length=80)


class SubmitMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class ModelCatalogResponse(BaseModel):
    generationModels: list[GenerationModel]


def create_app(
    session_factory: SessionFactory | None = None,
    chat_client: ChatClient | None = None,
) -> FastAPI:
    settings = Settings.from_env()
    if session_factory is None:
        if settings.database_url.startswith("sqlite:///./data"):
            os.makedirs("data", exist_ok=True)
        session_factory = create_session_factory(settings.database_url)

    init_database(session_factory)
    llm_client = chat_client or JiekouChatClient(settings)
    tool_registry = create_default_tool_registry()
    tool_executor = ToolExecutor(tool_registry)
    agent_loop = AgentToolLoop(llm_client, tool_registry, tool_executor)

    app = FastAPI(title="GraphiMind API")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def get_session():
        with session_factory() as session:
            yield session

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/models", response_model=ModelCatalogResponse)
    def list_models():
        return ModelCatalogResponse(
            generationModels=[
                GenerationModel(
                    id=model.id,
                    label=model.label,
                    isDefault=model.is_default,
                )
                for model in settings.generation_model_catalog
            ],
        )

    @app.get("/api/workspaces", response_model=list[WorkspaceSummary])
    def list_workspaces(session: Session = Depends(get_session)):
        return WorkspaceRepository(session).list_workspaces()

    @app.post(
        "/api/workspaces",
        response_model=WorkspaceSummary,
        status_code=status.HTTP_201_CREATED,
    )
    def create_workspace(
        request: CreateWorkspaceRequest,
        session: Session = Depends(get_session),
    ):
        repository = WorkspaceRepository(session)
        generation_model = request.generationModel or settings.default_generation_model
        _ensure_generation_model(settings, generation_model)
        workspace = repository.create_workspace(
            title=request.title,
            generation_model=generation_model,
        )
        session.commit()
        return workspace

    @app.get("/api/workspaces/{workspace_id}", response_model=WorkspaceDetail)
    def get_workspace(workspace_id: int, session: Session = Depends(get_session)):
        repository = WorkspaceRepository(session)
        try:
            return repository.get_workspace(workspace_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.patch("/api/workspaces/{workspace_id}", response_model=WorkspaceDetail)
    def update_workspace(
        workspace_id: int,
        request: UpdateWorkspaceRequest,
        session: Session = Depends(get_session),
    ):
        repository = WorkspaceRepository(session)
        try:
            detail = repository.update_workspace(
                workspace_id, title=request.title, summary=request.summary
            )
            if request.generationModel is not None:
                _ensure_generation_model(settings, request.generationModel)
                detail = repository.update_generation_model(
                    workspace_id, request.generationModel
                )
            session.commit()
            return detail
        except KeyError as exc:
            session.rollback()
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.delete("/api/workspaces/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_workspace(workspace_id: int, session: Session = Depends(get_session)):
        repository = WorkspaceRepository(session)
        try:
            repository.delete_workspace(workspace_id)
            session.commit()
            return Response(status_code=status.HTTP_204_NO_CONTENT)
        except KeyError as exc:
            session.rollback()
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/workspaces/{workspace_id}/assets", response_model=list[DesignAsset])
    def list_assets(workspace_id: int, session: Session = Depends(get_session)):
        repository = WorkspaceRepository(session)
        try:
            return repository.list_assets(workspace_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get(
        "/api/workspaces/{workspace_id}/canvas",
        response_model=CanvasDocument | None,
    )
    def get_canvas_document(
        workspace_id: int,
        session: Session = Depends(get_session),
    ):
        repository = WorkspaceRepository(session)
        try:
            return repository.get_canvas_document(workspace_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.put("/api/workspaces/{workspace_id}/canvas", response_model=WorkspaceDetail)
    def save_canvas_document(
        workspace_id: int,
        document: CanvasDocument,
        session: Session = Depends(get_session),
    ):
        repository = WorkspaceRepository(session)
        try:
            repository.save_canvas_document(workspace_id, document)
            session.commit()
            return repository.get_workspace(workspace_id)
        except KeyError as exc:
            session.rollback()
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get(
        "/api/workspaces/{workspace_id}/generation-requests",
        response_model=list[GenerationRequest],
    )
    def list_generation_requests(
        workspace_id: int,
        session: Session = Depends(get_session),
    ):
        repository = WorkspaceRepository(session)
        try:
            return repository.list_generation_requests(workspace_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/workspaces/{workspace_id}/messages", response_model=WorkspaceDetail)
    def submit_message(
        workspace_id: int,
        request: SubmitMessageRequest,
        session: Session = Depends(get_session),
    ):
        repository = WorkspaceRepository(session)
        try:
            workspace = repository.get_workspace(workspace_id)
            user_message = repository.append_message(
                workspace_id, role="user", content=request.content
            )
            try:
                outcome = agent_loop.run(
                    repository.list_messages(workspace_id),
                    workspace.generationModel,
                    ToolExecutionContext(
                        workspace_id=workspace_id,
                        user_message_id=user_message.id or 0,
                        generation_model=workspace.generationModel,
                        repository=repository,
                        llm_client=llm_client,
                    ),
                )
            except AgentLoopError as exc:
                _record_llm_calls(
                    repository,
                    workspace_id,
                    user_message.id,
                    None,
                    exc.records,
                )
                session.commit()
                raise HTTPException(
                    status_code=502,
                    detail=f"Jiekou agent request failed: {exc}",
                ) from exc

            tool_traces = [result.to_trace() for result in outcome.tool_results]
            assistant_message = repository.append_message(
                workspace_id,
                role="assistant",
                content=outcome.content,
                metadata={"toolTraces": tool_traces} if tool_traces else {},
            )
            _record_llm_calls(
                repository,
                workspace_id,
                user_message.id,
                assistant_message.id,
                outcome.call_records,
            )
            session.commit()
            return repository.get_workspace(workspace_id)
        except KeyError as exc:
            session.rollback()
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    return app


def _ensure_generation_model(settings: Settings, generation_model: str) -> None:
    if not any(model.id == generation_model for model in settings.generation_model_catalog):
        raise HTTPException(
            status_code=422,
            detail=f"Generation Model '{generation_model}' is not configured",
        )


def _record_llm_calls(
    repository: WorkspaceRepository,
    workspace_id: int,
    user_message_id: int | None,
    assistant_message_id: int | None,
    records: list[LlmCallRecord],
) -> None:
    for record in records:
        repository.create_generation_request(
            workspace_id=workspace_id,
            user_message_id=user_message_id,
            assistant_message_id=assistant_message_id,
            provider=record.provider,
            model=record.model,
            endpoint=record.endpoint,
            status=record.status,
            request_json=record.request_with_trace(),
            response_json=record.response_json,
            error_message=record.error_message,
            duration_ms=record.duration_ms,
        )
