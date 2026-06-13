import { create } from "zustand";
import { createStore, type StateCreator } from "zustand/vanilla";

import { graphimindApi } from "./api";
import type {
  ApiClient,
  CanvasDocument,
  DesignAsset,
  GenerationModel,
  Message,
  RequestStatus,
  WorkspaceDetail,
  WorkspaceSummary,
} from "./types";

export interface WorkbenchState {
  generationModels: GenerationModel[];
  workspaces: WorkspaceSummary[];
  selectedWorkspaceId: number | null;
  selectedGenerationModel: string | null;
  messages: Message[];
  assets: DesignAsset[];
  canvasDocument: CanvasDocument | null;
  requestStatus: RequestStatus;
  error: string | null;
  loadWorkspaces(): Promise<void>;
  createWorkspace(title?: string): Promise<void>;
  selectWorkspace(id: number): Promise<void>;
  deleteWorkspace(id: number): Promise<void>;
  updateWorkspaceTitle(title: string): Promise<void>;
  selectGenerationModel(generationModel: string): Promise<void>;
  submitMessage(content: string): Promise<void>;
  saveCanvas(document: CanvasDocument): Promise<void>;
}

function applyDetail(
  set: Parameters<StateCreator<WorkbenchState>>[0],
  detail: WorkspaceDetail,
) {
  set((state) => ({
    workspaces: upsertWorkspace(state.workspaces, detail),
    selectedWorkspaceId: detail.id,
    selectedGenerationModel: detail.generationModel,
    messages: detail.messages,
    assets: detail.assets,
    canvasDocument: detail.canvasDocument,
    requestStatus: "idle",
    error: null,
  }));
}

function clearWorkspaceSelection(set: Parameters<StateCreator<WorkbenchState>>[0]) {
  set({
    selectedWorkspaceId: null,
    messages: [],
    assets: [],
    canvasDocument: null,
    requestStatus: "idle",
    error: null,
  });
}

function createWorkbenchSlice(api: ApiClient): StateCreator<WorkbenchState> {
  return (set, get) => ({
    generationModels: [],
    workspaces: [],
    selectedWorkspaceId: null,
    selectedGenerationModel: null,
    messages: [],
    assets: [],
    canvasDocument: null,
    requestStatus: "idle",
    error: null,
    async loadWorkspaces() {
      set({ requestStatus: "loading", error: null });
      try {
        const [catalog, workspaces] = await Promise.all([
          api.getModelCatalog(),
          api.listWorkspaces(),
        ]);
        const defaultGenerationModel =
          catalog.generationModels.find((model) => model.isDefault)?.id ??
          catalog.generationModels[0]?.id ??
          null;
        set({
          workspaces,
          generationModels: catalog.generationModels,
          selectedGenerationModel: defaultGenerationModel,
        });
        const selectedId = get().selectedWorkspaceId ?? workspaces[0]?.id ?? null;
        if (selectedId === null) {
          clearWorkspaceSelection(set);
          return;
        }
        const detail = await api.getWorkspace(selectedId);
        applyDetail(set, detail);
      } catch (error) {
        set({ requestStatus: "error", error: toErrorMessage(error) });
      }
    },
    async createWorkspace(title = "Untitled Workspace") {
      set({ requestStatus: "loading", error: null });
      try {
        const workspace = await api.createWorkspace(
          title,
          get().selectedGenerationModel ?? undefined,
        );
        const detail = await api.getWorkspace(workspace.id);
        applyDetail(set, detail);
      } catch (error) {
        set({ requestStatus: "error", error: toErrorMessage(error) });
      }
    },
    async selectWorkspace(id: number) {
      set({ requestStatus: "loading", error: null });
      try {
        const detail = await api.getWorkspace(id);
        applyDetail(set, detail);
      } catch (error) {
        set({ requestStatus: "error", error: toErrorMessage(error) });
      }
    },
    async deleteWorkspace(id: number) {
      set({ requestStatus: "loading", error: null });
      try {
        await api.deleteWorkspace(id);
        const remaining = get().workspaces.filter((workspace) => workspace.id !== id);
        set({ workspaces: remaining });
        if (get().selectedWorkspaceId !== id) {
          set({ requestStatus: "idle", error: null });
          return;
        }
        const nextId = remaining[0]?.id ?? null;
        if (nextId === null) {
          clearWorkspaceSelection(set);
          return;
        }
        const detail = await api.getWorkspace(nextId);
        applyDetail(set, detail);
      } catch (error) {
        set({ requestStatus: "error", error: toErrorMessage(error) });
      }
    },
    async updateWorkspaceTitle(title: string) {
      const selectedId = get().selectedWorkspaceId;
      const trimmed = title.trim();
      if (selectedId === null || !trimmed) {
        return;
      }
      set({ requestStatus: "saving", error: null });
      try {
        const detail = await api.updateWorkspace(selectedId, { title: trimmed });
        applyDetail(set, detail);
      } catch (error) {
        set({ requestStatus: "error", error: toErrorMessage(error) });
      }
    },
    async selectGenerationModel(generationModel: string) {
      const selectedId = get().selectedWorkspaceId;
      if (selectedId === null) {
        set({ selectedGenerationModel: generationModel });
        return;
      }
      set({ requestStatus: "loading", error: null });
      try {
        const detail = await api.updateWorkspace(selectedId, { generationModel });
        applyDetail(set, detail);
      } catch (error) {
        set({ requestStatus: "error", error: toErrorMessage(error) });
      }
    },
    async submitMessage(content: string) {
      const selectedId = get().selectedWorkspaceId;
      if (selectedId === null) {
        set({ requestStatus: "error", error: "Select a Workspace first." });
        return;
      }
      const createdAt = new Date().toISOString();
      const optimisticMessages: Message[] = [
        ...get().messages,
        {
          role: "user",
          content,
          createdAt,
          status: "pending",
          metadata: { optimistic: true },
        },
        {
          role: "assistant",
          content: "",
          createdAt,
          status: "pending",
          metadata: { optimistic: true, waiting: true },
        },
      ];
      set({ requestStatus: "submitting", error: null, messages: optimisticMessages });
      try {
        const detail = await api.submitMessage(selectedId, content);
        applyDetail(set, detail);
      } catch (error) {
        const message = toErrorMessage(error);
        set({
          requestStatus: "error",
          error: message,
          messages: optimisticMessages.map((item) =>
            item.role === "assistant" && item.status === "pending"
              ? { ...item, content: message, status: "error" }
              : item,
          ),
        });
      }
    },
    async saveCanvas(document: CanvasDocument) {
      const selectedId = get().selectedWorkspaceId;
      if (selectedId === null) {
        set({ requestStatus: "error", error: "Select a Workspace first." });
        return;
      }
      set({ requestStatus: "saving", error: null });
      try {
        const detail = await api.saveCanvas(selectedId, document);
        applyDetail(set, detail);
      } catch (error) {
        set({ requestStatus: "error", error: toErrorMessage(error) });
      }
    },
  });
}

export function createWorkbenchStore(api: ApiClient = graphimindApi) {
  return createStore<WorkbenchState>()(createWorkbenchSlice(api));
}

export const useWorkbenchStore = create<WorkbenchState>()(
  createWorkbenchSlice(graphimindApi),
);

function upsertWorkspace(
  workspaces: WorkspaceSummary[],
  incoming: WorkspaceSummary,
): WorkspaceSummary[] {
  const withoutIncoming = workspaces.filter((workspace) => workspace.id !== incoming.id);
  return [incoming, ...withoutIncoming].sort((a, b) =>
    b.updatedAt.localeCompare(a.updatedAt),
  );
}

function toErrorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}
