from sqlalchemy import text

from graphimind.persistence import (
    WorkspaceRepository,
    create_session_factory,
    init_database,
)
from graphimind.schemas import CanvasDocument


def test_repository_persists_workspace_messages_assets_and_canvas_document():
    session_factory = create_session_factory("sqlite+pysqlite:///:memory:")
    init_database(session_factory)

    with session_factory() as session:
        repository = WorkspaceRepository(session)
        workspace = repository.create_workspace(
            title="Solar map", generation_model="gpt-5.4-mini"
        )
        user = repository.append_message(
            workspace.id, role="user", content="Make a solar chart."
        )
        assistant = repository.append_message(
            workspace.id, role="assistant", content="Draft generated."
        )
        repository.create_design_asset(
            workspace.id,
            kind="information",
            title="Solar facts",
            description="Collected source material.",
            payload={"bullets": ["Panel costs dropped"]},
            source_message_id=assistant.id,
        )
        repository.save_canvas_document(
            workspace.id,
            CanvasDocument(
                fabricJson={"objects": [{"type": "textbox", "text": "Solar map"}]},
                width=1200,
                height=800,
                background="#ffffff",
            ),
        )
        repository.create_generation_request(
            workspace_id=workspace.id,
            user_message_id=user.id,
            assistant_message_id=assistant.id,
            provider="jiekou",
            model="gpt-5.4-mini",
            endpoint="https://example.test/chat",
            status="succeeded",
            request_json={"model": "gpt-5.4-mini"},
            response_json={"choices": []},
            duration_ms=12,
        )
        session.commit()

    with session_factory() as session:
        repository = WorkspaceRepository(session)
        detail = repository.get_workspace(workspace.id)
        requests = repository.list_generation_requests(workspace.id)

    assert detail.title == "Solar map"
    assert detail.generationModel == "gpt-5.4-mini"
    assert [message.role for message in detail.messages] == ["user", "assistant"]
    assert detail.assets[0].title == "Solar facts"
    assert detail.assets[0].sourceMessageId == assistant.id
    assert detail.canvasDocument is not None
    assert detail.canvasDocument.fabricJson["objects"][0]["text"] == "Solar map"
    assert requests[0].assistantMessageId == assistant.id
    assert requests[0].durationMs == 12


def test_repository_updates_generation_model_without_locking_after_messages():
    session_factory = create_session_factory("sqlite+pysqlite:///:memory:")
    init_database(session_factory)

    with session_factory() as session:
        repository = WorkspaceRepository(session)
        workspace = repository.create_workspace(
            title="Quality workspace",
            generation_model="gpt-5.5",
        )
        repository.append_message(
            workspace.id,
            role="user",
            content="Make a quality infographic.",
        )
        detail = repository.update_generation_model(workspace.id, "gpt-5.4-mini")
        session.commit()

    assert detail.generationModel == "gpt-5.4-mini"


def test_repository_upserts_canvas_document_and_increments_version():
    session_factory = create_session_factory("sqlite+pysqlite:///:memory:")
    init_database(session_factory)

    with session_factory() as session:
        repository = WorkspaceRepository(session)
        workspace = repository.create_workspace(title="Canvas")
        first = repository.save_canvas_document(
            workspace.id,
            CanvasDocument(fabricJson={"objects": []}),
        )
        second = repository.save_canvas_document(
            workspace.id,
            CanvasDocument(fabricJson={"objects": [{"type": "rect"}]}),
        )
        session.commit()

    with session_factory() as session:
        document_count = session.execute(
            text("SELECT COUNT(*) FROM canvas_documents")
        ).scalar_one()

    assert first.version == 1
    assert second.version == 2
    assert second.fabricJson["objects"][0]["type"] == "rect"
    assert document_count == 1


def test_repository_deletes_workspace_with_related_records():
    session_factory = create_session_factory("sqlite+pysqlite:///:memory:")
    init_database(session_factory)

    with session_factory() as session:
        repository = WorkspaceRepository(session)
        workspace = repository.create_workspace(title="Delete me")
        user = repository.append_message(workspace.id, role="user", content="Make a chart.")
        repository.create_design_asset(
            workspace.id,
            kind="text",
            title="Caption",
            source_message_id=user.id,
        )
        repository.save_canvas_document(
            workspace.id,
            CanvasDocument(fabricJson={"objects": []}),
        )
        repository.create_generation_request(
            workspace_id=workspace.id,
            user_message_id=user.id,
            assistant_message_id=None,
            provider="jiekou",
            model="gpt-5.5",
            endpoint="https://example.test/chat",
            status="failed",
            request_json={"model": "gpt-5.5"},
            error_message="boom",
        )
        repository.delete_workspace(workspace.id)
        session.commit()

    with session_factory() as session:
        counts = {
            name: session.execute(text(f"SELECT COUNT(*) FROM {name}")).scalar_one()
            for name in [
                "workspaces",
                "messages",
                "design_assets",
                "canvas_documents",
                "generation_requests",
            ]
        }

    assert counts == {
        "workspaces": 0,
        "messages": 0,
        "design_assets": 0,
        "canvas_documents": 0,
        "generation_requests": 0,
    }
