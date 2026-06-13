import { describe, expect, it, vi } from "vitest";

import { createWorkbenchStore } from "./store";
import type {
  ApiClient,
  GenerationModel,
  WorkspaceDetail,
} from "./types";

const modelCatalog: GenerationModel[] = [
  { id: "gpt-5.5", label: "GPT-5.5", isDefault: true },
  { id: "gpt-5.4-mini", label: "GPT-5.4 Mini", isDefault: false },
];

const emptyDetail: WorkspaceDetail = {
  id: 1,
  title: "Solar workspace",
  summary: null,
  generationModel: "gpt-5.5",
  createdAt: "2026-05-18T00:00:00Z",
  updatedAt: "2026-05-18T00:00:00Z",
  messages: [],
  assets: [],
  canvasDocument: null,
};

function createApi(overrides: Partial<ApiClient> = {}): ApiClient {
  return {
    getModelCatalog: async () => ({
      generationModels: modelCatalog,
    }),
    listWorkspaces: async () => [emptyDetail],
    createWorkspace: async (title, generationModel) => ({
      ...emptyDetail,
      title,
      generationModel: generationModel ?? "gpt-5.5",
    }),
    getWorkspace: async () => emptyDetail,
    updateWorkspace: async (_id, patch) => ({
      ...emptyDetail,
      ...patch,
      summary: patch.summary ?? emptyDetail.summary,
    }),
    deleteWorkspace: async () => undefined,
    getAssets: async () => [],
    getCanvas: async () => null,
    submitMessage: async () => ({
      ...emptyDetail,
      messages: [
        { role: "user", content: "Make a solar infographic." },
        { role: "assistant", content: "Plain assistant reply." },
      ],
      canvasDocument: null,
    }),
    saveCanvas: async (_id, document) => ({
      ...emptyDetail,
      canvasDocument: document,
    }),
    ...overrides,
  };
}

describe("Workbench store", () => {
  it("loads Workspaces and selects the first workspace with its Chat", async () => {
    const store = createWorkbenchStore(createApi());

    await store.getState().loadWorkspaces();

    expect(store.getState().selectedWorkspaceId).toBe(1);
    expect(store.getState().generationModels).toEqual(modelCatalog);
    expect(store.getState().selectedGenerationModel).toBe("gpt-5.5");
    expect(store.getState().workspaces[0]?.title).toBe("Solar workspace");
    expect(store.getState().messages).toEqual([]);
    expect(store.getState().assets).toEqual([]);
    expect(store.getState().canvasDocument).toBeNull();
  });

  it("updates the selected Generation Model", async () => {
    const store = createWorkbenchStore(createApi());
    store.setState({
      selectedWorkspaceId: 1,
      selectedGenerationModel: "gpt-5.5",
    });

    await store.getState().selectGenerationModel("gpt-5.4-mini");

    expect(store.getState().selectedGenerationModel).toBe("gpt-5.4-mini");
  });

  it("deletes the selected Workspace and clears the empty selection", async () => {
    const store = createWorkbenchStore(createApi());
    store.setState({ selectedWorkspaceId: 1, workspaces: [emptyDetail] });

    await store.getState().deleteWorkspace(1);

    expect(store.getState().selectedWorkspaceId).toBeNull();
    expect(store.getState().workspaces).toEqual([]);
    expect(store.getState().messages).toEqual([]);
  });

  it("submits a Chat Composer message without changing Canvas state", async () => {
    const store = createWorkbenchStore(createApi());
    store.setState({ selectedWorkspaceId: 1 });

    await store.getState().submitMessage("Make a solar infographic.");

    expect(store.getState().requestStatus).toBe("idle");
    expect(store.getState().messages).toHaveLength(2);
    expect(store.getState().canvasDocument).toBeNull();
  });

  it("saves a Canvas document returned by the API", async () => {
    const store = createWorkbenchStore(createApi());
    store.setState({ selectedWorkspaceId: 1 });

    await store.getState().saveCanvas({
      fabricJson: { objects: [{ type: "textbox", text: "Solar" }] },
      width: 1200,
      height: 800,
      background: "#ffffff",
    });

    expect(store.getState().canvasDocument?.fabricJson).toEqual({
      objects: [{ type: "textbox", text: "Solar" }],
    });
  });

  it("shows optimistic user and pending assistant Messages while submit is in flight", async () => {
    let resolveSubmit: (detail: WorkspaceDetail) => void = () => undefined;
    const submitPromise = new Promise<WorkspaceDetail>((resolve) => {
      resolveSubmit = resolve;
    });
    const store = createWorkbenchStore(
      createApi({
        submitMessage: vi.fn(async () => submitPromise),
      }),
    );
    store.setState({ selectedWorkspaceId: 1 });

    const pendingSubmit = store
      .getState()
      .submitMessage("Make a solar infographic.");

    expect(store.getState().requestStatus).toBe("submitting");
    expect(store.getState().messages).toMatchObject([
      { role: "user", content: "Make a solar infographic.", status: "pending" },
      { role: "assistant", status: "pending" },
    ]);

    resolveSubmit({
      ...emptyDetail,
      messages: [
        { role: "user", content: "Make a solar infographic." },
        { role: "assistant", content: "Plain assistant reply." },
      ],
    });
    await pendingSubmit;

    expect(store.getState().requestStatus).toBe("idle");
    expect(store.getState().messages).toEqual([
      { role: "user", content: "Make a solar infographic." },
      { role: "assistant", content: "Plain assistant reply." },
    ]);
  });
});
