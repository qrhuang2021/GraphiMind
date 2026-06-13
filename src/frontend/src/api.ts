import type {
  ApiClient,
  CanvasDocument,
  DesignAsset,
  ModelCatalog,
  WorkspaceDetail,
  WorkspaceSummary,
} from "./types";

const API_BASE_URL =
  import.meta.env.VITE_GRAPHIMIND_API_URL ?? "http://127.0.0.1:8000";

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...init?.headers,
    },
    ...init,
  });
  if (!response.ok) {
    const body = await response.text();
    throw new Error(body || `GraphiMind API returned ${response.status}`);
  }
  return response.json() as Promise<T>;
}

async function requestEmpty(path: string, init?: RequestInit): Promise<void> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...init?.headers,
    },
    ...init,
  });
  if (!response.ok) {
    const body = await response.text();
    throw new Error(body || `GraphiMind API returned ${response.status}`);
  }
}

export const graphimindApi: ApiClient = {
  getModelCatalog: () => requestJson<ModelCatalog>("/api/models"),
  listWorkspaces: () => requestJson<WorkspaceSummary[]>("/api/workspaces"),
  createWorkspace: (title: string, generationModel?: string) =>
    requestJson<WorkspaceSummary>("/api/workspaces", {
      method: "POST",
      body: JSON.stringify({ title, generationModel }),
    }),
  getWorkspace: (id: number) =>
    requestJson<WorkspaceDetail>(`/api/workspaces/${id}`),
  updateWorkspace: (id, patch) =>
    requestJson<WorkspaceDetail>(`/api/workspaces/${id}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),
  deleteWorkspace: (id: number) =>
    requestEmpty(`/api/workspaces/${id}`, { method: "DELETE" }),
  getAssets: (id: number) =>
    requestJson<DesignAsset[]>(`/api/workspaces/${id}/assets`),
  getCanvas: (id: number) =>
    requestJson<CanvasDocument | null>(`/api/workspaces/${id}/canvas`),
  submitMessage: (id: number, content: string) =>
    requestJson<WorkspaceDetail>(`/api/workspaces/${id}/messages`, {
      method: "POST",
      body: JSON.stringify({ content }),
    }),
  saveCanvas: (id: number, document: CanvasDocument) =>
    requestJson<WorkspaceDetail>(`/api/workspaces/${id}/canvas`, {
      method: "PUT",
      body: JSON.stringify(document),
    }),
};
