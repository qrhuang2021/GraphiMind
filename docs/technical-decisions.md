# Technical Decisions

This document records the public implementation decisions for the current GraphiMind codebase. It focuses on the code in `src/`, not on private refactor notes or local reference material.

## Scope

The paper, [arXiv:2401.13245](https://arxiv.org/abs/2401.13245), describes GraphiMind as an LLM-centric, tool-augmented, and canvas-grounded system for information graphics authoring. The current repository implements a local-first subset of that workflow:

- a textual conversational interface;
- an agent-managed tool loop;
- structured design resources stored as `DesignAsset` records;
- local workspace persistence;
- a Fabric.js canvas for editable placement, saving, and export.

The repository is not yet a full reproduction of every tool described in the paper. In particular, the public implementation does not yet include real pivot figure generation, background image generation, Iconify SVG binding, InstructPix2Pix-style image manipulation, or SAM-style clipping.

## Runtime Architecture

- Frontend: React, Vite, TypeScript, Tailwind CSS, Zustand, Fabric.js.
- Backend: FastAPI, Pydantic, SQLAlchemy, SQLite.
- Model gateway: OpenAI-compatible chat completions through the configured Jiekou endpoint.
- Persistence: local SQLite database initialized with `SQLAlchemy.create_all`.
- API style: REST endpoints under `/api/*`.

The first public version is intentionally local-first. It does not implement login, remote deployment, multi-user collaboration, permissions, or a production migration system.

## Domain Objects

The public implementation uses these core terms:

- `Workspace`: a local information-graphics project.
- `Message`: one chat message from the user or assistant.
- `DesignAsset`: a generated or structured design resource that can be displayed in Chat and applied to the canvas.
- `CanvasDocument`: the saved Fabric.js canvas document for a workspace.
- `GenerationRequest`: a recorded LLM request/response trace for reproducibility and debugging.

These names are engineering API names. They are meant to make the codebase maintainable and do not need to exactly mirror every term used in the paper prose.

## Agent and Tool Loop

The backend implements a scheduling-execution loop:

1. The agent receives the dialogue history and available tool signatures.
2. The model either replies directly or returns tool calls.
3. The backend validates tool arguments with Pydantic models.
4. The backend executes the selected tool.
5. Tool results are serialized back into the conversation.
6. The final assistant response and all LLM calls are stored.

The current tool registry contains:

- `collect_information`: creates structured information assets with title, summary, bullet points, and icon keywords.
- `design_layout`: creates structured layout assets from an information asset.

The paper discusses design tasks such as information collection, visual element design, pivot figure design, background design, layout customization, image manipulation, and clipping. In this repository, the public tool names are deliberately narrower and code-oriented.

## Layout Representation

The paper describes a tuple-based hierarchical layout DSL. The public implementation uses structured JSON as the canonical layout representation:

- `LayoutCanvas` records the target canvas size and ratio.
- `LayoutSlot` records flat editable slots such as `ThemeTitle`, `ThemeImage`, `GroupCoordinate`, `Icon`, `Headline`, and `Content`.
- `DesignLayoutAssetPayload` stores the source information snapshot, explanation, canvas, slots, and fallback status.

The backend still includes compatibility parsing for tuple-like legacy layout outputs, but new generated layout assets are normalized into the JSON slot schema before storage.

## Canvas Boundary

The agent creates assets; it does not silently mutate the canvas. The frontend displays generated information and layout assets inside Chat. The user explicitly inserts information or applies a layout to the Fabric canvas.

This boundary keeps the workflow inspectable:

- Chat shows what was generated.
- Canvas shows what has been explicitly applied.
- Save Canvas persists the current Fabric JSON.
- GenerationRequest records model/tool requests for later inspection.

## Paper Description vs Public Code

The public implementation follows the paper's agent-tool-canvas framing, but some engineering choices differ from the paper description:

- The paper describes GraphiMind at the system level; this repository currently releases a local-first implementation of the core workflow.
- The paper describes a broader tool library. This codebase currently implements `collect_information` and `design_layout`; other design-resource tools are TODO.
- The paper describes pivot figure and background image generation using image-generation models. The public implementation currently uses editable placeholders for image slots.
- The paper describes Iconify-based visual element retrieval. The public implementation currently stores icon keywords and uses text placeholders.
- The paper describes image manipulation and SAM-style clipping. These are not yet included.
- The paper describes a tuple-based layout DSL. The public implementation uses structured JSON slots as the canonical saved format and keeps compatibility parsing for tuple-like outputs.
- The paper references ChatGPT/GPT-4 as tool managers or executors in the prototype discussion. The public implementation is wired to an OpenAI-compatible chat completions gateway configured locally.

## TODO

- Add real icon search and SVG asset binding.
- Add pivot/theme image generation.
- Add background image generation.
- Add image upload and asset library workflows.
- Add image manipulation and local clipping workflows.
- Expand canvas editing controls for alignment, layer ordering, undo/redo, text style, and color editing.
- Add browser-level end-to-end tests for the full local workbench.
- Add example workspaces or sanitized demo data.
