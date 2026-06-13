import json

from graphimind.drafts import DraftPipeline, FakeProvider, ProviderResponse


def test_pipeline_builds_infographic_draft_from_provider_text_and_layout():
    provider = FakeProvider(
        text_responses=[
            ProviderResponse(
                content=json.dumps(
                    {
                        "title": "Solar Adoption Snapshot",
                        "summary": "A compact overview of household solar growth.",
                        "blocks": [
                            {
                                "heading": "Costs dropped",
                                "body": "Panel costs fell enough to unlock mainstream adoption.",
                            },
                            {
                                "heading": "Storage improved",
                                "body": "Battery packages make evening usage more practical.",
                            },
                            {
                                "heading": "Policy helped",
                                "body": "Local incentives shortened payback windows.",
                            },
                        ],
                    }
                )
            )
        ],
        layout_responses=[
            ProviderResponse(
                content=json.dumps(
                    {
                        "elements": [
                            {
                                "id": "title",
                                "kind": "text",
                                "x": 80,
                                "y": 64,
                                "width": 720,
                                "height": 72,
                                "text": "Solar Adoption Snapshot",
                                "fontSize": 44,
                                "fill": "#111827",
                            },
                            {
                                "id": "block-1",
                                "kind": "text",
                                "x": 96,
                                "y": 180,
                                "width": 320,
                                "height": 160,
                                "text": "Costs dropped",
                                "fontSize": 28,
                                "fill": "#2563eb",
                            },
                            {
                                "id": "accent",
                                "kind": "rect",
                                "x": 72,
                                "y": 160,
                                "width": 960,
                                "height": 18,
                                "fill": "#dbeafe",
                            },
                        ]
                    }
                )
            )
        ],
    )

    outcome = DraftPipeline(provider).generate(
        "Create an infographic about household solar adoption."
    )

    assert outcome.used_fallback is False
    assert outcome.draft.title == "Solar Adoption Snapshot"
    assert len(outcome.draft.blocks) == 3
    assert outcome.draft.elements[0].text == "Solar Adoption Snapshot"
    assert outcome.assistant_message.role == "assistant"


def test_pipeline_repairs_invalid_provider_json_before_falling_back():
    provider = FakeProvider(
        text_responses=[ProviderResponse(content="{not json")],
        repair_responses=[
            ProviderResponse(
                content=json.dumps(
                    {
                        "title": "Repairable Draft",
                        "summary": "The provider fixed the text payload.",
                        "blocks": [
                            {"heading": "One", "body": "First repaired block."},
                            {"heading": "Two", "body": "Second repaired block."},
                            {"heading": "Three", "body": "Third repaired block."},
                        ],
                    }
                )
            )
        ],
        layout_responses=[
            ProviderResponse(
                content=json.dumps(
                    {
                        "elements": [
                            {
                                "id": "title",
                                "kind": "text",
                                "x": 80,
                                "y": 60,
                                "width": 600,
                                "height": 80,
                                "text": "Repairable Draft",
                            }
                        ]
                    }
                )
            )
        ],
    )

    outcome = DraftPipeline(provider).generate("Repair this infographic draft.")

    assert outcome.used_fallback is False
    assert outcome.draft.title == "Repairable Draft"


def test_pipeline_returns_deterministic_fallback_when_provider_fails():
    provider = FakeProvider()

    outcome = DraftPipeline(provider).generate("Map the product launch risks.")

    assert outcome.used_fallback is True
    assert outcome.draft.title == "Map the product launch risks."
    assert len(outcome.draft.blocks) == 3
    assert outcome.draft.elements[0].id == "fallback-title"
    assert "fallback" in outcome.assistant_message.content.lower()
