export type MessageRole = "user" | "assistant";
export type MessageStatus = "pending" | "error";
export type RequestStatus = "idle" | "loading" | "submitting" | "saving" | "error";

export interface ToolTrace {
  name: string;
  status: "succeeded" | "failed";
  summary?: string;
  assetId?: number;
  error?: string;
}

export interface MessageMetadata {
  toolTraces?: ToolTrace[];
  [key: string]: unknown;
}

export interface Message {
  id?: number;
  workspaceId?: number;
  role: MessageRole;
  content: string;
  createdAt?: string;
  metadata?: MessageMetadata;
  status?: MessageStatus;
}

export interface GenerationModel {
  id: string;
  label: string;
  isDefault: boolean;
}

export interface ModelCatalog {
  generationModels: GenerationModel[];
}

export interface DesignAsset {
  id?: number;
  workspaceId?: number;
  sourceMessageId?: number | null;
  kind: "information" | "text" | "icon" | "image" | "background" | "layout";
  title: string;
  description?: string | null;
  payload?: Record<string, unknown>;
  createdAt?: string;
}

export interface InformationBulletPoint {
  headline: string;
  body: string;
  iconKeyword: string;
}

export interface InformationAssetPayload {
  title: string;
  summary: string;
  bulletPoints: InformationBulletPoint[];
  iconKeywords: string[];
}

export type LayoutSlotType =
  | "ThemeTitle"
  | "ThemeImage"
  | "GroupCoordinate"
  | "Icon"
  | "Headline"
  | "Content";

export interface LayoutCanvas {
  width: number;
  height: number;
  ratio: string;
}

export interface LayoutSlot {
  slotType: LayoutSlotType;
  slotIndex: number;
  groupIndex?: number | null;
  x: number;
  y: number;
  width: number;
  height: number;
  label?: string | null;
}

export interface DesignLayoutAssetPayload {
  schemaVersion: 1;
  sourceInformationAssetId?: number | null;
  informationSnapshot: InformationAssetPayload;
  explanation: string;
  canvas: LayoutCanvas;
  slots: LayoutSlot[];
  usedFallback?: boolean;
}

export interface CanvasElement {
  id: string;
  kind: "text" | "rect";
  x: number;
  y: number;
  width: number;
  height: number;
  rotation?: number;
  text?: string | null;
  fill?: string;
  fontSize?: number | null;
}

export interface CanvasDocument {
  id?: number;
  workspaceId?: number;
  fabricJson: Record<string, unknown>;
  width: number;
  height: number;
  background: string;
  version?: number;
  createdAt?: string;
  updatedAt?: string;
}

export interface WorkspaceSummary {
  id: number;
  title: string;
  summary: string | null;
  generationModel: string;
  createdAt: string;
  updatedAt: string;
}

export interface WorkspaceDetail extends WorkspaceSummary {
  messages: Message[];
  assets: DesignAsset[];
  canvasDocument: CanvasDocument | null;
}

export interface ApiClient {
  getModelCatalog(): Promise<ModelCatalog>;
  listWorkspaces(): Promise<WorkspaceSummary[]>;
  createWorkspace(title: string, generationModel?: string): Promise<WorkspaceSummary>;
  getWorkspace(id: number): Promise<WorkspaceDetail>;
  updateWorkspace(
    id: number,
    patch: Partial<Pick<WorkspaceSummary, "title" | "summary" | "generationModel">>,
  ): Promise<WorkspaceDetail>;
  deleteWorkspace(id: number): Promise<void>;
  getAssets(id: number): Promise<DesignAsset[]>;
  getCanvas(id: number): Promise<CanvasDocument | null>;
  submitMessage(id: number, content: string): Promise<WorkspaceDetail>;
  saveCanvas(id: number, document: CanvasDocument): Promise<WorkspaceDetail>;
}
