import {
  Bot,
  Download,
  MessageSquare,
  MousePointer2,
  Plus,
  Save,
  Send,
  Square,
  Trash2,
  Type,
  UserRound,
} from "lucide-react";
import type { ReactNode } from "react";
import {
  FormEvent,
  MutableRefObject,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import { Canvas, FabricObject, Rect, Textbox } from "fabric";

import { useWorkbenchStore } from "./store";
import type {
  CanvasElement,
  CanvasDocument,
  DesignAsset,
  DesignLayoutAssetPayload,
  GenerationModel,
  InformationAssetPayload,
  LayoutSlot,
  LayoutSlotType,
  Message,
  RequestStatus,
  ToolTrace,
  WorkspaceSummary,
} from "./types";

const emptyCanvasDocument: CanvasDocument = {
  fabricJson: { objects: [] },
  width: 1600,
  height: 900,
  background: "#f8fafc",
  version: 1,
};

FabricObject.customProperties = [
  ...new Set([...(FabricObject.customProperties ?? []), "data"]),
];

interface SelectedCanvasObject {
  id: string;
  kind: CanvasElement["kind"];
  x: number;
  y: number;
  width: number;
  height: number;
  rotation: number;
  text: string | null;
  fill: string;
  fontSize: number | null;
}

interface GraphimindCanvasObjectData {
  graphimindElementId?: string;
  kind?: CanvasElement["kind"];
  sourceAssetId?: number;
  layoutAssetId?: number;
  slotType?: LayoutSlotType;
  slotIndex?: number;
  groupIndex?: number | null;
}

interface SerializedCanvasObject {
  type?: string;
  left?: number;
  top?: number;
  width?: number;
  height?: number;
  scaleX?: number;
  scaleY?: number;
  text?: string;
  fill?: unknown;
  fontSize?: number;
  data?: GraphimindCanvasObjectData;
}

export function Workbench() {
  const state = useWorkbenchStore();
  const fabricCanvasRef = useRef<Canvas | null>(null);
  const [selectedCanvasObject, setSelectedCanvasObject] =
    useState<SelectedCanvasObject | null>(null);

  useEffect(() => {
    void state.loadWorkspaces();
  }, [state.loadWorkspaces]);

  useEffect(() => {
    setSelectedCanvasObject(null);
  }, [state.selectedWorkspaceId]);

  const handleInsertAsset = useCallback((asset: DesignAsset) => {
    const canvas = fabricCanvasRef.current;
    if (!canvas || state.selectedWorkspaceId === null) {
      return;
    }
    const inserted = insertInformationAssetIntoCanvas(canvas, asset);
    setSelectedCanvasObject(inserted);
  }, [state.selectedWorkspaceId]);

  const handleApplyLayout = useCallback((asset: DesignAsset) => {
    const canvas = fabricCanvasRef.current;
    if (!canvas || state.selectedWorkspaceId === null) {
      return;
    }
    const selected = applyLayoutAssetToCanvas(canvas, asset);
    setSelectedCanvasObject(selected);
  }, [state.selectedWorkspaceId]);

  return (
    <main className="grid min-h-dvh w-full place-items-center overflow-hidden bg-slate-100 p-4 text-slate-900 sm:p-5">
      <div className="aspect-[16/9] w-full max-w-[calc((100dvh-2rem)*16/9)] overflow-hidden rounded-[1.4rem] border border-slate-200 bg-white p-3 shadow-xl sm:max-w-[calc((100dvh-2.5rem)*16/9)]">
        <div className="grid h-full min-h-0 grid-cols-[12fr_34fr_54fr] gap-3">
          <WorkspaceRail
            onCreate={() => void state.createWorkspace("Untitled Workspace")}
            onDelete={(id) => void state.deleteWorkspace(id)}
            onSelect={(id) => void state.selectWorkspace(id)}
            requestStatus={state.requestStatus}
            selectedWorkspaceId={state.selectedWorkspaceId}
            workspaces={state.workspaces}
          />
          <ChatPanel
            assets={state.assets}
            error={state.error}
            generationModels={state.generationModels}
            messages={state.messages}
            onApplyLayout={handleApplyLayout}
            onInsertAsset={handleInsertAsset}
            onSelectGenerationModel={(modelId) =>
              void state.selectGenerationModel(modelId)
            }
            onSubmit={(content) => void state.submitMessage(content)}
            requestStatus={state.requestStatus}
            selectedGenerationModel={state.selectedGenerationModel}
            workspaceSelected={state.selectedWorkspaceId !== null}
          />
          <CanvasPanel
            fabricCanvasRef={fabricCanvasRef}
            canvasDocument={state.canvasDocument ?? emptyCanvasDocument}
            onSave={(document) => void state.saveCanvas(document)}
            onSelectionChange={setSelectedCanvasObject}
            requestStatus={state.requestStatus}
            selectedObject={selectedCanvasObject}
            workspaceSelected={state.selectedWorkspaceId !== null}
          />
        </div>
      </div>
    </main>
  );
}

function WorkspaceRail({
  workspaces,
  selectedWorkspaceId,
  requestStatus,
  onCreate,
  onSelect,
  onDelete,
}: {
  workspaces: WorkspaceSummary[];
  selectedWorkspaceId: number | null;
  requestStatus: RequestStatus;
  onCreate(): void;
  onSelect(id: number): void;
  onDelete(id: number): void;
}) {
  return (
    <aside
      aria-label="Workspaces"
      className="flex min-w-0 flex-col overflow-hidden rounded-xl border border-slate-200 bg-slate-50"
    >
      <div className="flex items-center justify-between border-b border-slate-200 bg-white px-3 py-2.5">
        <div className="min-w-0">
          <h1 className="truncate text-sm font-semibold text-slate-800">GraphiMind</h1>
          <p className="mt-0.5 truncate text-xs text-slate-500">Workspace</p>
        </div>
        <button
          className="grid h-8 w-8 shrink-0 cursor-pointer place-items-center rounded-lg border border-sky-200 bg-sky-100 text-sky-800 shadow-sm transition-colors duration-200 hover:bg-sky-200 focus:outline-none focus:ring-2 focus:ring-sky-200"
          disabled={requestStatus === "loading"}
          onClick={onCreate}
          title="New Workspace"
          type="button"
        >
          <Plus className="h-4 w-4" />
        </button>
      </div>
      <div className="flex-1 space-y-2 overflow-auto p-2" aria-live="polite">
        {workspaces.length === 0 ? (
          <div className="rounded-lg border border-dashed border-slate-300 bg-white px-3 py-4 text-sm text-slate-500">
            No workspaces yet
          </div>
        ) : (
          workspaces.map((workspace) => (
            <button
              className={classNames(
                "group w-full cursor-pointer rounded-lg border px-3 py-2.5 text-left text-sm transition-colors duration-200 focus:outline-none focus:ring-2 focus:ring-sky-200",
                workspace.id === selectedWorkspaceId
                  ? "border-sky-200 bg-sky-50 text-slate-800 shadow-sm ring-1 ring-sky-100"
                  : "border-slate-200 bg-white text-slate-700 hover:bg-slate-100",
              )}
              key={workspace.id}
              onClick={() => onSelect(workspace.id)}
              type="button"
            >
              <span className="flex min-w-0 items-center gap-2">
                <span className="min-w-0 flex-1 truncate font-medium">
                  {workspace.title}
                </span>
                <span
                  className={classNames(
                    "rounded-full border px-2 py-0.5 text-[11px] font-medium",
                    workspace.id === selectedWorkspaceId
                      ? "border-sky-100 bg-white text-sky-700"
                      : "border-slate-200 bg-slate-50 text-slate-500",
                  )}
                >
                  {workspace.generationModel}
                </span>
                <span
                  className="grid h-7 w-7 place-items-center rounded-md border border-transparent text-slate-400 transition-colors duration-200 hover:border-rose-100 hover:bg-rose-50 hover:text-rose-700"
                  onClick={(event) => {
                    event.stopPropagation();
                    onDelete(workspace.id);
                  }}
                  title="Delete Workspace"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </span>
              </span>
              <span className="mt-1.5 block truncate text-xs text-slate-500">
                {formatWorkspaceTime(workspace.updatedAt)}
              </span>
              {workspace.summary ? (
                <span className="mt-1 block truncate text-xs text-slate-400">
                  {workspace.summary}
                </span>
              ) : null}
            </button>
          ))
        )}
      </div>
    </aside>
  );
}

function ChatPanel({
  assets,
  generationModels,
  messages,
  selectedGenerationModel,
  requestStatus,
  error,
  workspaceSelected,
  onApplyLayout,
  onInsertAsset,
  onSelectGenerationModel,
  onSubmit,
}: {
  assets: DesignAsset[];
  generationModels: GenerationModel[];
  messages: Message[];
  selectedGenerationModel: string | null;
  requestStatus: RequestStatus;
  error: string | null;
  workspaceSelected: boolean;
  onApplyLayout(asset: DesignAsset): void;
  onInsertAsset(asset: DesignAsset): void;
  onSelectGenerationModel(modelId: string): void;
  onSubmit(content: string): void;
}) {
  const [content, setContent] = useState("");
  const isSubmitting = requestStatus === "submitting";

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = content.trim();
    if (!trimmed || !workspaceSelected) {
      return;
    }
    onSubmit(trimmed);
    setContent("");
  }

  return (
    <section
      aria-label="Chat"
      className="flex min-w-0 flex-col overflow-hidden rounded-xl border border-slate-200 bg-white"
    >
      <PanelHeader
        icon={<MessageSquare className="h-4 w-4" />}
        meta={`${messages.length} messages`}
        right={<StatusBadge status={requestStatus} />}
        title="Chat"
      />
      <div className="flex-1 space-y-2.5 overflow-auto bg-slate-50 px-3 py-3">
        {messages.length === 0 ? (
          <div className="rounded-lg border border-dashed border-slate-300 bg-white px-3 py-4 text-sm text-slate-500">
            {workspaceSelected ? "No messages yet" : "Create a workspace to begin"}
          </div>
        ) : (
          messages.map((message, index) => (
            <MessageBubble
              assets={assets}
              key={`${message.role}-${message.id ?? index}`}
              message={message}
              onApplyLayout={onApplyLayout}
              onInsertAsset={onInsertAsset}
              workspaceSelected={workspaceSelected}
            />
          ))
        )}
        {error ? (
          <div
            aria-live="polite"
            className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700"
          >
            {error}
          </div>
        ) : null}
      </div>
      <form
        aria-label="Chat Composer"
        className="space-y-2 border-t border-slate-200 bg-white p-2.5"
        onSubmit={handleSubmit}
      >
        <div className="flex gap-2">
          <label className="sr-only" htmlFor="chat-message">
            Message
          </label>
          <input
            className="min-w-0 flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm outline-none transition-colors duration-200 placeholder:text-slate-400 focus:border-sky-200 focus:ring-2 focus:ring-sky-100 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-500"
            disabled={!workspaceSelected || isSubmitting}
            id="chat-message"
            onChange={(event) => setContent(event.target.value)}
            placeholder="Describe the infographic draft"
            value={content}
          />
          <button
            className="grid h-10 w-10 shrink-0 cursor-pointer place-items-center rounded-lg border border-sky-200 bg-sky-100 text-sky-800 shadow-sm transition-colors duration-200 hover:bg-sky-200 focus:outline-none focus:ring-2 focus:ring-sky-200 disabled:cursor-not-allowed disabled:border-slate-200 disabled:bg-slate-100 disabled:text-slate-400"
            disabled={!content.trim() || isSubmitting || !workspaceSelected}
            title="Send"
            type="submit"
          >
            <Send className="h-4 w-4" />
          </button>
        </div>
        <div className="grid grid-cols-1 gap-2">
          <GenerationSelect
            disabled={generationModels.length === 0 || !workspaceSelected}
            id="generation-model-selector"
            label="Generation Model"
            onChange={onSelectGenerationModel}
            options={generationModels}
            value={selectedGenerationModel ?? ""}
          />
        </div>
      </form>
    </section>
  );
}

function CanvasPanel({
  canvasDocument,
  requestStatus,
  selectedObject,
  workspaceSelected,
  fabricCanvasRef,
  onSelectionChange,
  onSave,
}: {
  canvasDocument: CanvasDocument;
  requestStatus: RequestStatus;
  selectedObject: SelectedCanvasObject | null;
  workspaceSelected: boolean;
  fabricCanvasRef: MutableRefObject<Canvas | null>;
  onSelectionChange(selected: SelectedCanvasObject | null): void;
  onSave(document: CanvasDocument): void;
}) {
  const canvasViewportRef = useRef<HTMLDivElement | null>(null);
  const [fallbackPreview, setFallbackPreview] = useState(false);
  const [canvasScale, setCanvasScale] = useState(1);
  const handleFallback = useCallback(() => setFallbackPreview(true), []);

  useEffect(() => {
    const viewport = canvasViewportRef.current;
    if (!viewport) {
      return;
    }

    const updateScale = () => {
      const bounds = viewport.getBoundingClientRect();
      if (bounds.width <= 0 || bounds.height <= 0) {
        return;
      }
      setCanvasScale(
        Math.min(
          bounds.width / canvasDocument.width,
          bounds.height / canvasDocument.height,
          1,
        ),
      );
    };

    updateScale();
    if (typeof ResizeObserver === "undefined") {
      return;
    }

    const observer = new ResizeObserver(updateScale);
    observer.observe(viewport);
    return () => observer.disconnect();
  }, [canvasDocument.height, canvasDocument.width]);

  function currentDocument(): CanvasDocument {
    const canvas = fabricCanvasRef.current;
    if (!canvas) {
      return canvasDocument;
    }
    return serializeCanvas(canvas, canvasDocument);
  }

  function addText() {
    const canvas = fabricCanvasRef.current;
    if (!canvas || !workspaceSelected) {
      return;
    }
    const object = new Textbox("New text", {
      left: 96,
      top: 96,
      width: 280,
      height: 80,
      fill: "#0f172a",
      fontSize: 28,
      fontFamily: "Inter, ui-sans-serif, system-ui",
      editable: true,
    });
    setGraphimindObjectData(object, {
      graphimindElementId: `canvas-text-${Date.now()}`,
      kind: "text",
    });
    canvas.add(object);
    canvas.setActiveObject(object);
    canvas.requestRenderAll();
    onSelectionChange(readSelectedObject(canvas));
  }

  function addRect() {
    const canvas = fabricCanvasRef.current;
    if (!canvas || !workspaceSelected) {
      return;
    }
    const object = new Rect({
      left: 132,
      top: 132,
      width: 220,
      height: 120,
      fill: "#dbeafe",
      rx: 16,
      ry: 16,
    });
    setGraphimindObjectData(object, {
      graphimindElementId: `canvas-rect-${Date.now()}`,
      kind: "rect",
    });
    canvas.add(object);
    canvas.setActiveObject(object);
    canvas.requestRenderAll();
    onSelectionChange(readSelectedObject(canvas));
  }

  function deleteSelection() {
    const canvas = fabricCanvasRef.current;
    const active = canvas?.getActiveObject();
    if (!canvas || !active) {
      return;
    }
    canvas.remove(active);
    canvas.discardActiveObject();
    canvas.requestRenderAll();
    onSelectionChange(null);
  }

  function exportPng() {
    const canvas = fabricCanvasRef.current;
    if (!canvas) {
      return;
    }
    const link = document.createElement("a");
    link.href = canvas.toDataURL({ format: "png", multiplier: 2 });
    link.download = "graphimind-canvas.png";
    link.click();
  }

  return (
    <section
      aria-label="Canvas"
      className="flex min-w-0 flex-col overflow-hidden rounded-xl border border-slate-200 bg-white"
    >
      <div className="flex items-center justify-between gap-3 border-b border-slate-200 px-3 py-2.5">
        <div className="flex min-w-0 items-center gap-2.5">
          <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg border border-slate-200 bg-slate-50 text-slate-600">
            <MousePointer2 className="h-4 w-4" />
          </span>
          <div className="min-w-0">
            <h2 className="truncate text-sm font-semibold text-slate-800">Canvas</h2>
            <p className="mt-0.5 text-xs text-slate-500">
              {canvasDocument.width}x{canvasDocument.height} /{" "}
              {countCanvasObjects(canvasDocument)} objects
            </p>
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-1.5">
          <ToolButton disabled={!workspaceSelected} onClick={addText} title="Add Text">
            <Type className="h-4 w-4" />
          </ToolButton>
          <ToolButton disabled={!workspaceSelected} onClick={addRect} title="Add Rectangle">
            <Square className="h-4 w-4" />
          </ToolButton>
          <ToolButton onClick={deleteSelection} title="Delete Selected">
            <Trash2 className="h-4 w-4" />
          </ToolButton>
          <ToolButton
            disabled={!workspaceSelected}
            onClick={() => onSave(currentDocument())}
            title="Save Canvas"
          >
            <Save className="h-4 w-4" />
          </ToolButton>
          <ToolButton primary onClick={exportPng} title="Export PNG">
            <Download className="h-4 w-4" />
          </ToolButton>
        </div>
      </div>
      <div className="flex min-h-0 flex-1 flex-col overflow-hidden bg-slate-100">
        <div className="flex min-h-0 flex-1 items-center justify-center overflow-hidden px-[1.2%] py-2">
          <div className="relative h-full w-full overflow-hidden" ref={canvasViewportRef}>
            <div
              className="absolute left-1/2 top-1/2 overflow-hidden rounded-lg border border-slate-300 bg-white shadow-sm"
              style={{
                height: canvasDocument.height,
                transform: `translate(-50%, -50%) scale(${canvasScale})`,
                transformOrigin: "center",
                width: canvasDocument.width,
              }}
            >
              <FabricCanvas
                canvasDocument={canvasDocument}
                fabricCanvasRef={fabricCanvasRef}
                onFallback={handleFallback}
                onSelectionChange={onSelectionChange}
              />
              {fallbackPreview ? (
                <StaticCanvasPreview canvasDocument={canvasDocument} />
              ) : null}
            </div>
            {requestStatus === "loading" || requestStatus === "saving" ? (
              <div className="absolute right-3 top-3 rounded-full border border-slate-200 bg-white/90 px-2 py-1 text-xs font-medium text-slate-600 shadow-sm">
                {requestStatus}
              </div>
            ) : null}
          </div>
        </div>
        <div
          aria-live="polite"
          className="flex h-10 shrink-0 items-center justify-between gap-3 border-t border-slate-200 bg-white px-3 text-xs text-slate-500"
        >
          <div className="flex min-w-0 items-center gap-2">
            <span className="rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 font-medium text-slate-600">
              {selectedObject ? selectedObject.kind : "No selection"}
            </span>
            <span className="truncate">
              {selectedObject
                ? `${selectedObject.id} · ${Math.round(selectedObject.width)}x${Math.round(
                    selectedObject.height,
                  )}`
                : "Select, drag, resize, or double-click text on the canvas"}
            </span>
          </div>
          <span className="shrink-0 tabular-nums">{Math.round(canvasScale * 100)}%</span>
        </div>
      </div>
    </section>
  );
}

function PanelHeader({
  icon,
  title,
  meta,
  right,
}: {
  icon: ReactNode;
  title: string;
  meta: string;
  right?: ReactNode;
}) {
  return (
    <div className="flex items-center justify-between gap-3 border-b border-slate-200 bg-white px-3 py-2.5">
      <div className="flex min-w-0 items-center gap-2.5">
        <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg border border-slate-200 bg-slate-50 text-slate-600">
          {icon}
        </span>
        <div className="min-w-0">
          <h2 className="truncate text-sm font-semibold text-slate-800">{title}</h2>
          <p className="mt-0.5 truncate text-xs text-slate-500">{meta}</p>
        </div>
      </div>
      {right}
    </div>
  );
}

function ToolButton({
  children,
  disabled,
  primary = false,
  title,
  onClick,
}: {
  children: ReactNode;
  disabled?: boolean;
  primary?: boolean;
  title: string;
  onClick(): void;
}) {
  return (
    <button
      className={classNames(
        "grid h-8 w-8 cursor-pointer place-items-center rounded-lg border transition-colors duration-200 focus:outline-none focus:ring-2 focus:ring-sky-200 disabled:cursor-not-allowed disabled:border-slate-200 disabled:bg-slate-100 disabled:text-slate-400",
        primary
          ? "border-sky-200 bg-sky-100 text-sky-800 shadow-sm hover:bg-sky-200"
          : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50",
      )}
      disabled={disabled}
      onClick={onClick}
      title={title}
      type="button"
    >
      {children}
    </button>
  );
}

function Field({ children, label }: { children: ReactNode; label: string }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-xs font-semibold text-slate-600">{label}</span>
      {children}
    </label>
  );
}

function NumberField({
  label,
  value,
  min,
  onChange,
}: {
  label: string;
  value: number;
  min?: number;
  onChange(value: number): void;
}) {
  return (
    <Field label={label}>
      <input
        className="h-9 w-full rounded-lg border border-slate-200 bg-white px-2.5 text-sm tabular-nums text-slate-700 outline-none transition-colors duration-200 focus:border-sky-200 focus:ring-2 focus:ring-sky-100"
        min={min}
        onChange={(event) => onChange(Number(event.target.value))}
        type="number"
        value={Math.round(value)}
      />
    </Field>
  );
}

function GenerationSelect({
  disabled,
  id,
  label,
  onChange,
  options,
  value,
}: {
  disabled: boolean;
  id: string;
  label: string;
  onChange(value: string): void;
  options: Array<{ id: string; label: string }>;
  value: string;
}) {
  return (
    <div className="relative min-w-0">
      <label className="sr-only" htmlFor={id}>
        {label}
      </label>
      <select
        aria-label={label}
        className="h-9 w-full min-w-0 cursor-pointer rounded-lg border border-slate-200 bg-white pl-3 pr-8 text-xs font-medium text-slate-700 outline-none transition-colors duration-200 hover:bg-slate-50 focus:border-sky-200 focus:ring-2 focus:ring-sky-100 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-500"
        disabled={disabled}
        id={id}
        onChange={(event) => onChange(event.target.value)}
        value={value}
      >
        {options.map((option) => (
          <option key={option.id} value={option.id}>
            {option.label}
          </option>
        ))}
      </select>
    </div>
  );
}

function MessageBubble({
  assets,
  message,
  onApplyLayout,
  onInsertAsset,
  workspaceSelected,
}: {
  assets: DesignAsset[];
  message: Message;
  onApplyLayout(asset: DesignAsset): void;
  onInsertAsset(asset: DesignAsset): void;
  workspaceSelected: boolean;
}) {
  const isUser = message.role === "user";
  const isPendingAgent = message.role === "assistant" && message.status === "pending";
  const now = useNow(isPendingAgent);
  const createdAt = message.createdAt ? new Date(message.createdAt) : null;
  const informationAssets = isUser
    ? []
    : informationAssetsForTraces(message.metadata?.toolTraces, assets);
  const layoutAssets = isUser
    ? []
    : layoutAssetsForTraces(message.metadata?.toolTraces, assets);
  const traceLabels = isUser
    ? []
    : toolTraceLabels(message.metadata?.toolTraces, [
        ...informationAssets.map(({ asset }) => asset),
        ...layoutAssets.map(({ asset }) => asset),
      ]);

  return (
    <div
      className={classNames(
        "flex max-w-full items-start gap-2",
        isUser ? "justify-end" : "justify-start",
      )}
    >
      {isUser ? null : <MessageAvatar role="assistant" />}
      <div
        className={classNames(
          "min-w-0 max-w-[88%]",
          isUser ? "items-end text-right" : "items-start text-left",
        )}
      >
        <div
          className={classNames(
            "mb-1 flex items-center gap-2 text-[11px] text-slate-500",
            isUser ? "justify-end" : "justify-start",
          )}
        >
          <span>{isUser ? "You" : "Agent"}</span>
          {createdAt ? (
            <time dateTime={message.createdAt}>{formatMessageTime(createdAt)}</time>
          ) : null}
          {isPendingAgent && createdAt ? (
            <span className="font-medium text-sky-700">
              {formatElapsedTime(createdAt, now)}
            </span>
          ) : null}
        </div>
        <div
          className={classNames(
            "rounded-lg border px-3 py-2 text-sm leading-5 shadow-sm",
            isUser
              ? "border-sky-200 bg-sky-50 text-slate-800"
              : "border-slate-200 bg-white text-slate-800",
            message.status === "error" ? "border-rose-200 bg-rose-50 text-rose-700" : null,
            isPendingAgent ? "border-dashed border-sky-200 bg-white text-slate-600" : null,
          )}
        >
          {isPendingAgent ? (
            <AgentWaitingIndicator />
          ) : (
            <div className="space-y-1.5">
              {traceLabels.length > 0 ? (
                <div className="space-y-1">
                  {traceLabels.map((label) => (
                    <div
                      className="truncate rounded-md border border-emerald-200 bg-emerald-50 px-2 py-1 text-xs font-medium text-emerald-700"
                      key={label}
                    >
                      {label}
                    </div>
                  ))}
                </div>
              ) : null}
              <div>{message.content}</div>
              {informationAssets.length > 0 ? (
                <div className="space-y-2 pt-1">
                  {informationAssets.map(({ asset, information }) => (
                    <InformationAssetInChat
                      asset={asset}
                      disabled={!workspaceSelected}
                      information={information}
                      key={asset.id ?? asset.title}
                      onInsert={() => onInsertAsset(asset)}
                    />
                  ))}
                </div>
              ) : null}
              {layoutAssets.length > 0 ? (
                <div className="space-y-2 pt-1">
                  {layoutAssets.map(({ asset, layout }) => (
                    <LayoutAssetInChat
                      asset={asset}
                      disabled={!workspaceSelected}
                      key={asset.id ?? asset.title}
                      layout={layout}
                      onApply={() => onApplyLayout(asset)}
                    />
                  ))}
                </div>
              ) : null}
            </div>
          )}
        </div>
      </div>
      {isUser ? <MessageAvatar role="user" /> : null}
    </div>
  );
}

function InformationAssetInChat({
  asset,
  disabled,
  information,
  onInsert,
}: {
  asset: DesignAsset;
  disabled: boolean;
  information: InformationAssetPayload;
  onInsert(): void;
}) {
  return (
    <div
      aria-label={`Information asset ${information.title}`}
      className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-left"
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="truncate text-sm font-semibold text-slate-800">
            {information.title}
          </div>
          {information.summary ? (
            <p className="mt-1 line-clamp-2 text-xs leading-5 text-slate-500">
              {information.summary}
            </p>
          ) : null}
        </div>
        <button
          className="grid h-8 w-8 shrink-0 cursor-pointer place-items-center rounded-lg border border-sky-200 bg-sky-100 text-sky-800 transition-colors duration-200 hover:bg-sky-200 focus:outline-none focus:ring-2 focus:ring-sky-200 disabled:cursor-not-allowed disabled:border-slate-200 disabled:bg-slate-100 disabled:text-slate-400"
          disabled={disabled}
          onClick={onInsert}
          title="Insert to Canvas"
          type="button"
        >
          <Plus className="h-4 w-4" />
        </button>
      </div>
      <div className="mt-2 space-y-1.5">
        {information.bulletPoints.map((bullet) => (
          <div
            className="grid min-w-0 grid-cols-[72px_minmax(0,1fr)] gap-2 rounded-md border border-slate-200 bg-white px-2 py-1.5"
            key={`${asset.id ?? asset.title}-${bullet.headline}-${bullet.iconKeyword}`}
          >
            <span className="min-w-0 self-start truncate rounded-md border border-sky-100 bg-sky-50 px-1.5 py-0.5 text-[10px] font-medium text-sky-700">
              {bullet.iconKeyword}
            </span>
            <span className="min-w-0">
              <span className="block truncate text-xs font-semibold text-slate-800">
                {bullet.headline}
              </span>
              <span className="mt-0.5 block text-xs leading-5 text-slate-600">
                {bullet.body}
              </span>
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

function LayoutAssetInChat({
  asset,
  disabled,
  layout,
  onApply,
}: {
  asset: DesignAsset;
  disabled: boolean;
  layout: DesignLayoutAssetPayload;
  onApply(): void;
}) {
  const groupCount = layout.slots.filter(
    (slot) => slot.slotType === "GroupCoordinate",
  ).length;
  const leafSlotCount = layout.slots.filter(
    (slot) => slot.slotType !== "GroupCoordinate",
  ).length;
  return (
    <div
      aria-label={`Layout asset ${asset.title}`}
      className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-left"
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="truncate text-sm font-semibold text-slate-800">
            {asset.title}
          </div>
          <p className="mt-1 line-clamp-2 text-xs leading-5 text-slate-500">
            {layout.explanation}
          </p>
        </div>
        <button
          className="inline-flex h-8 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg border border-sky-200 bg-sky-100 px-2.5 text-xs font-semibold text-sky-800 transition-colors duration-200 hover:bg-sky-200 focus:outline-none focus:ring-2 focus:ring-sky-200 disabled:cursor-not-allowed disabled:border-slate-200 disabled:bg-slate-100 disabled:text-slate-400"
          disabled={disabled}
          onClick={onApply}
          title="Apply Layout"
          type="button"
        >
          <Square className="h-3.5 w-3.5" />
          Apply
        </button>
      </div>
      <div className="mt-2 grid grid-cols-3 gap-1.5 text-xs">
        <span className="rounded-md border border-slate-200 bg-white px-2 py-1 text-slate-600">
          {layout.canvas.ratio}
        </span>
        <span className="rounded-md border border-slate-200 bg-white px-2 py-1 text-slate-600">
          {groupCount} groups
        </span>
        <span className="rounded-md border border-slate-200 bg-white px-2 py-1 text-slate-600">
          {leafSlotCount} slots
        </span>
      </div>
      {layout.usedFallback ? (
        <div className="mt-2 rounded-md border border-amber-200 bg-amber-50 px-2 py-1 text-xs font-medium text-amber-700">
          fallback layout
        </div>
      ) : null}
    </div>
  );
}

function informationAssetsForTraces(
  traces: ToolTrace[] | undefined,
  assets: DesignAsset[],
) {
  if (!traces) {
    return [];
  }
  const seen = new Set<number | string>();
  return traces.flatMap((trace) => {
    if (trace.status !== "succeeded" || !trace.assetId) {
      return [];
    }
    const asset = assets.find((item) => item.id === trace.assetId);
    if (!asset) {
      return [];
    }
    const information = getInformationAssetPayload(asset);
    if (!information) {
      return [];
    }
    const key = asset.id ?? asset.title;
    if (seen.has(key)) {
      return [];
    }
    seen.add(key);
    return [{ asset, information }];
  });
}

function layoutAssetsForTraces(
  traces: ToolTrace[] | undefined,
  assets: DesignAsset[],
) {
  if (!traces) {
    return [];
  }
  const seen = new Set<number | string>();
  return traces.flatMap((trace) => {
    if (trace.status !== "succeeded" || !trace.assetId) {
      return [];
    }
    const asset = assets.find((item) => item.id === trace.assetId);
    if (!asset) {
      return [];
    }
    const layout = getDesignLayoutAssetPayload(asset);
    if (!layout) {
      return [];
    }
    const key = asset.id ?? asset.title;
    if (seen.has(key)) {
      return [];
    }
    seen.add(key);
    return [{ asset, layout }];
  });
}

function toolTraceLabels(
  traces: ToolTrace[] | undefined,
  expandedAssets: DesignAsset[],
) {
  if (!traces) {
    return [];
  }
  if (expandedAssets.length > 0) {
    const expandedAssetIds = new Set(
      expandedAssets.flatMap((asset) => (asset.id ? [asset.id] : [])),
    );
    return traces.flatMap((trace) => {
      if (trace.status === "succeeded" && trace.assetId && expandedAssetIds.has(trace.assetId)) {
        return [];
      }
      if (trace.status === "succeeded" && trace.assetId) {
        return [`${trace.name} · created 1 asset`];
      }
      if (trace.status === "succeeded") {
        return [`${trace.name} · ${trace.summary ?? "succeeded"}`];
      }
      return [`${trace.name} · failed`];
    });
  }
  return traces.map((trace) => {
    if (trace.status === "succeeded" && trace.assetId) {
      return `${trace.name} · created 1 asset`;
    }
    if (trace.status === "succeeded") {
      return `${trace.name} · ${trace.summary ?? "succeeded"}`;
    }
    return `${trace.name} · failed`;
  });
}

function MessageAvatar({ role }: { role: Message["role"] }) {
  const isUser = role === "user";
  return (
    <div
      aria-label={isUser ? "User avatar" : "Agent avatar"}
      className={classNames(
        "grid h-7 w-7 shrink-0 place-items-center rounded-full border",
        isUser
          ? "border-sky-200 bg-sky-100 text-sky-800"
          : "border-emerald-200 bg-emerald-50 text-emerald-700",
      )}
    >
      {isUser ? <UserRound className="h-3.5 w-3.5" /> : <Bot className="h-3.5 w-3.5" />}
    </div>
  );
}

function AgentWaitingIndicator() {
  return (
    <div aria-label="Agent waiting" className="flex items-center gap-1.5">
      <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-sky-500" />
      <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-sky-500 [animation-delay:120ms]" />
      <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-sky-500 [animation-delay:240ms]" />
    </div>
  );
}

function StatusBadge({ status }: { status: RequestStatus }) {
  const statusClassName: Record<RequestStatus, string> = {
    idle: "border-slate-200 bg-white text-slate-500",
    loading: "border-sky-100 bg-sky-50 text-sky-700",
    submitting: "border-sky-100 bg-sky-50 text-sky-700",
    saving: "border-emerald-200 bg-emerald-50 text-emerald-700",
    error: "border-rose-200 bg-rose-50 text-rose-700",
  };

  return (
    <span
      className={classNames(
        "shrink-0 rounded-full border px-2 py-0.5 text-[11px] font-medium capitalize",
        statusClassName[status],
      )}
    >
      {status}
    </span>
  );
}

function FabricCanvas({
  canvasDocument,
  fabricCanvasRef,
  onFallback,
  onSelectionChange,
}: {
  canvasDocument: CanvasDocument;
  fabricCanvasRef: MutableRefObject<Canvas | null>;
  onFallback(): void;
  onSelectionChange(selected: SelectedCanvasObject | null): void;
}) {
  const canvasElementRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const element = canvasElementRef.current;
    if (!element) {
      return;
    }
    try {
      const canvas = new Canvas(element, {
        width: canvasDocument.width,
        height: canvasDocument.height,
        backgroundColor: canvasDocument.background,
        preserveObjectStacking: true,
      });
      fabricCanvasRef.current = canvas;
      void drawCanvasDocument(canvas, canvasDocument).catch(() => {
        onFallback();
      });
      const syncSelection = () => onSelectionChange(readSelectedObject(canvas));
      const clearSelection = () => onSelectionChange(null);
      canvas.on("selection:created", syncSelection);
      canvas.on("selection:updated", syncSelection);
      canvas.on("selection:cleared", clearSelection);
      canvas.on("object:modified", syncSelection);
      return () => {
        canvas?.off("selection:created", syncSelection);
        canvas?.off("selection:updated", syncSelection);
        canvas?.off("selection:cleared", clearSelection);
        canvas?.off("object:modified", syncSelection);
        fabricCanvasRef.current = null;
        canvas?.dispose();
      };
    } catch {
      onFallback();
      return undefined;
    }
  }, [canvasDocument, fabricCanvasRef, onFallback, onSelectionChange]);

  return (
    <canvas
      aria-label="Editable Canvas"
      className="h-full w-full"
      ref={canvasElementRef}
    />
  );
}

function StaticCanvasPreview({ canvasDocument }: { canvasDocument: CanvasDocument }) {
  const objects = canvasObjects(canvasDocument);
  return (
    <div
      className="absolute inset-0 overflow-hidden"
      style={{ background: canvasDocument.background }}
    >
      {objects.map((object, index) => {
        const data = object.data as GraphimindCanvasObjectData | undefined;
        const kind = data?.kind ?? (object.type === "rect" ? "rect" : "text");
        const width = Number(object.width ?? 1) * Number(object.scaleX ?? 1);
        const height = Number(object.height ?? 1) * Number(object.scaleY ?? 1);
        const left = Number(object.left ?? 0);
        const top = Number(object.top ?? 0);
        const fill = typeof object.fill === "string" ? object.fill : "#111827";
        const fontSize =
          typeof object.fontSize === "number" ? object.fontSize : 24;
        return (
          <div
            className="absolute whitespace-pre-wrap"
            key={data?.graphimindElementId ?? `${object.type ?? "object"}-${index}`}
            style={{
              left: `${(left / canvasDocument.width) * 100}%`,
              top: `${(top / canvasDocument.height) * 100}%`,
              width: `${(width / canvasDocument.width) * 100}%`,
              height: `${(height / canvasDocument.height) * 100}%`,
              background: kind === "rect" ? fill : "transparent",
              color: fill,
              fontSize: `${Math.max(12, fontSize / 2)}px`,
            }}
          >
            {kind === "text" && typeof object.text === "string" ? object.text : null}
          </div>
        );
      })}
    </div>
  );
}

async function drawCanvasDocument(canvas: Canvas, canvasDocument: CanvasDocument) {
  canvas.clear();
  canvas.backgroundColor = canvasDocument.background;
  if (countCanvasObjects(canvasDocument) > 0) {
    await canvas.loadFromJSON(canvasDocument.fabricJson);
    canvas.backgroundColor = canvasDocument.background;
  }
  canvas.requestRenderAll();
}

function insertInformationAssetIntoCanvas(
  canvas: Canvas,
  asset: DesignAsset,
): SelectedCanvasObject | null {
  const information = getInformationAssetPayload(asset);
  if (!information) {
    return null;
  }
  const existingCount = canvas.getObjects().length;
  const canvasWidth = Number(canvas.width) || 1600;
  const canvasHeight = Number(canvas.height) || 900;
  const bulletGap = information.bulletPoints.length > 4 ? 92 : 110;
  const totalHeight = 92 + information.bulletPoints.length * bulletGap;
  const baseX = Math.min(
    96 + (existingCount % 4) * 36,
    Math.max(48, canvasWidth - 860),
  );
  const baseY = Math.min(
    72 + (existingCount % 4) * 32,
    Math.max(48, canvasHeight - totalHeight - 48),
  );
  const sourceAssetId = asset.id ?? Date.now();
  const contentWidth = Math.min(760, Math.max(460, canvasWidth - baseX - 96));
  const textLeft = baseX + 142;
  const textboxes = [
    createAssetTextbox(information.title, {
      id: `asset-${sourceAssetId}-title`,
      left: baseX,
      top: baseY,
      width: contentWidth,
      height: 58,
      fill: "#0f172a",
      fontSize: 38,
      fontWeight: 700,
      sourceAssetId,
    }),
    ...information.bulletPoints.flatMap((bullet, index) => {
      const bulletTop = baseY + 92 + index * bulletGap;
      const textWidth = Math.max(300, contentWidth - 142);
      return [
        createAssetTextbox(bullet.iconKeyword, {
          id: `asset-${sourceAssetId}-bullet-${index + 1}-icon`,
          left: baseX + 18,
          top: bulletTop + 6,
          width: 104,
          height: 34,
          fill: "#0369a1",
          fontSize: 16,
          fontWeight: 700,
          sourceAssetId,
        }),
        createAssetTextbox(bullet.headline, {
          id: `asset-${sourceAssetId}-bullet-${index + 1}-headline`,
          left: textLeft,
          top: bulletTop,
          width: textWidth,
          height: 32,
          fill: "#1e293b",
          fontSize: 22,
          fontWeight: 700,
          sourceAssetId,
        }),
        createAssetTextbox(bullet.body, {
          id: `asset-${sourceAssetId}-bullet-${index + 1}-body`,
          left: textLeft,
          top: bulletTop + 34,
          width: textWidth,
          height: 54,
          fill: "#475569",
          fontSize: 18,
          sourceAssetId,
        }),
      ];
    }),
  ];

  textboxes.forEach((textbox) => canvas.add(textbox));
  canvas.setActiveObject(textboxes[0]);
  canvas.requestRenderAll();
  return readSelectedObject(canvas);
}

function createAssetTextbox(
  text: string,
  options: {
    id: string;
    left: number;
    top: number;
    width: number;
    height: number;
    fill: string;
    fontSize: number;
    fontWeight?: number;
    sourceAssetId: number;
  },
) {
  const textbox = new Textbox(text, {
    left: options.left,
    top: options.top,
    width: options.width,
    height: options.height,
    fill: options.fill,
    fontSize: options.fontSize,
    fontFamily: "Inter, ui-sans-serif, system-ui",
    fontWeight: options.fontWeight,
    editable: true,
  });
  setGraphimindObjectData(textbox, {
    graphimindElementId: options.id,
    kind: "text",
    sourceAssetId: options.sourceAssetId,
  });
  return textbox;
}

function setGraphimindObjectData(
  object: { set(key: string, value: unknown): unknown },
  data: GraphimindCanvasObjectData,
) {
  object.set("data", data);
  (object as unknown as { data: GraphimindCanvasObjectData }).data = data;
}

function applyLayoutAssetToCanvas(
  canvas: Canvas,
  asset: DesignAsset,
): SelectedCanvasObject | null {
  const layout = getDesignLayoutAssetPayload(asset);
  if (!layout) {
    return null;
  }
  const layoutAssetId = asset.id ?? Date.now();
  const sourceAssetId =
    layout.sourceInformationAssetId ?? asset.sourceMessageId ?? layoutAssetId;
  removeExistingLayoutObjects(canvas, layoutAssetId, sourceAssetId);

  const scaleX = (Number(canvas.width) || layout.canvas.width) / layout.canvas.width;
  const scaleY = (Number(canvas.height) || layout.canvas.height) / layout.canvas.height;
  const createdObjects: FabricObject[] = layout.slots.flatMap((slot) =>
    createObjectsForLayoutSlot(
      scaleLayoutSlot(slot, scaleX, scaleY),
      layout,
      layoutAssetId,
      sourceAssetId,
    ),
  );
  createdObjects.forEach((object) => canvas.add(object));
  if (createdObjects[0]) {
    canvas.setActiveObject(createdObjects[0]);
  }
  canvas.requestRenderAll();
  return readSelectedObject(canvas);
}

function removeExistingLayoutObjects(
  canvas: Canvas,
  layoutAssetId: number,
  sourceAssetId: number,
) {
  const staleObjects = canvas.getObjects().filter((object) => {
    const data = object.get("data") as GraphimindCanvasObjectData | undefined;
    if (!data) {
      return false;
    }
    return (
      data.layoutAssetId === layoutAssetId ||
      (data.sourceAssetId === sourceAssetId && data.layoutAssetId !== undefined)
    );
  });
  staleObjects.forEach((object) => canvas.remove(object));
  canvas.discardActiveObject();
}

function createObjectsForLayoutSlot(
  slot: LayoutSlot,
  layout: DesignLayoutAssetPayload,
  layoutAssetId: number,
  sourceAssetId: number,
): FabricObject[] {
  if (slot.slotType === "GroupCoordinate") {
    return [];
  }
  const data: GraphimindCanvasObjectData = {
    graphimindElementId: `layout-${layoutAssetId}-${slot.slotType}-${slot.slotIndex}`,
    kind: slot.slotType === "ThemeImage" ? "rect" : "text",
    layoutAssetId,
    sourceAssetId,
    slotType: slot.slotType,
    slotIndex: slot.slotIndex,
    groupIndex: slot.groupIndex,
  };
  if (slot.slotType === "ThemeImage") {
    const placeholder = new Rect({
      left: slot.x,
      top: slot.y,
      width: slot.width,
      height: slot.height,
      fill: "#e0f2fe",
      stroke: "#0284c7",
      strokeDashArray: [12, 8],
      strokeWidth: 3,
      rx: Math.min(12, slot.width * 0.04),
      ry: Math.min(12, slot.height * 0.04),
    });
    setGraphimindObjectData(placeholder, data);
    return [placeholder as unknown as FabricObject];
  }

  const text = textForLayoutSlot(slot, layout);
  const fontSize = fitFontSizeForSlot(
    text,
    slot.width,
    slot.height,
    maxFontSizeForSlot(slot.slotType),
    minFontSizeForSlot(slot.slotType),
  );
  const textbox = new Textbox(text, {
    left: slot.x,
    top: slot.y,
    width: slot.width,
    height: slot.height,
    fill: fillForLayoutSlot(slot.slotType),
    fontSize,
    fontFamily: "Inter, ui-sans-serif, system-ui",
    fontWeight:
      slot.slotType === "ThemeTitle" || slot.slotType === "Headline" ? 700 : 500,
    editable: true,
    textAlign: slot.slotType === "Icon" ? "center" : "left",
  });
  setGraphimindObjectData(textbox, data);
  return [textbox as unknown as FabricObject];
}

function scaleLayoutSlot(slot: LayoutSlot, scaleX: number, scaleY: number): LayoutSlot {
  return {
    ...slot,
    x: slot.x * scaleX,
    y: slot.y * scaleY,
    width: slot.width * scaleX,
    height: slot.height * scaleY,
  };
}

function textForLayoutSlot(
  slot: LayoutSlot,
  layout: DesignLayoutAssetPayload,
): string {
  if (slot.slotType === "ThemeTitle") {
    return layout.informationSnapshot.title;
  }
  const bullet =
    layout.informationSnapshot.bulletPoints[
      slot.groupIndex ?? slot.slotIndex
    ] ?? layout.informationSnapshot.bulletPoints[slot.slotIndex];
  if (slot.slotType === "Icon") {
    return bullet?.iconKeyword ?? "icon";
  }
  if (slot.slotType === "Headline") {
    return bullet?.headline ?? "Headline";
  }
  if (slot.slotType === "Content") {
    return bullet?.body ?? "Content";
  }
  return "";
}

function fitFontSizeForSlot(
  text: string,
  width: number,
  height: number,
  maxFontSize: number,
  minFontSize: number,
) {
  const content = text.trim() || " ";
  for (let fontSize = maxFontSize; fontSize >= minFontSize; fontSize -= 1) {
    const charsPerLine = Math.max(1, Math.floor(width / (fontSize * 0.52)));
    const estimatedLines = content
      .split(/\s+/)
      .reduce(
        (lines, word) => lines + Math.max(1, Math.ceil(word.length / charsPerLine)),
        0,
      );
    if (estimatedLines * fontSize * 1.22 <= height) {
      return fontSize;
    }
  }
  return minFontSize;
}

function maxFontSizeForSlot(slotType: LayoutSlotType) {
  switch (slotType) {
    case "ThemeTitle":
      return 60;
    case "Headline":
      return 30;
    case "Icon":
      return 18;
    default:
      return 22;
  }
}

function minFontSizeForSlot(slotType: LayoutSlotType) {
  return slotType === "Content" ? 10 : 12;
}

function fillForLayoutSlot(slotType: LayoutSlotType) {
  switch (slotType) {
    case "ThemeTitle":
      return "#0369a1";
    case "Icon":
      return "#0284c7";
    case "Headline":
      return "#1e293b";
    case "Content":
      return "#475569";
    default:
      return "#0f172a";
  }
}

function readSelectedObject(canvas: Canvas): SelectedCanvasObject | null {
  const object = canvas.getActiveObject();
  if (!object) {
    return null;
  }
  const data = object.get("data") as GraphimindCanvasObjectData | undefined;
  const kind = data?.kind ?? (object.type === "rect" ? "rect" : "text");
  const width = (object.width ?? 1) * (object.scaleX ?? 1);
  const height = (object.height ?? 1) * (object.scaleY ?? 1);
  return {
    id: data?.graphimindElementId ?? "selected-object",
    kind,
    x: object.left ?? 0,
    y: object.top ?? 0,
    width,
    height,
    rotation: object.angle ?? 0,
    text: kind === "text" && object instanceof Textbox ? object.text ?? "" : null,
    fill: typeof object.fill === "string" ? object.fill : "#111827",
    fontSize: kind === "text" && object instanceof Textbox ? object.fontSize ?? 24 : null,
  };
}

function serializeCanvas(canvas: Canvas, previous: CanvasDocument): CanvasDocument {
  const fabricJson = (
    canvas as unknown as { toJSON(propertiesToInclude?: string[]): unknown }
  ).toJSON(["data"]);
  return {
    ...previous,
    fabricJson: fabricJson as Record<string, unknown>,
  };
}

function canvasObjects(canvasDocument: CanvasDocument): SerializedCanvasObject[] {
  const objects = canvasDocument.fabricJson.objects;
  return Array.isArray(objects) ? (objects as SerializedCanvasObject[]) : [];
}

function countCanvasObjects(canvasDocument: CanvasDocument) {
  return canvasObjects(canvasDocument).length;
}

function getInformationAssetPayload(
  asset: DesignAsset,
): InformationAssetPayload | null {
  if (asset.kind !== "information") {
    return null;
  }
  return getInformationPayloadFromRecord(
    asset.payload ?? {},
    asset.title,
    asset.description,
  );
}

function getInformationPayloadFromRecord(
  payload: Record<string, unknown>,
  fallbackTitle: string,
  fallbackDescription?: string | null,
): InformationAssetPayload | null {
  const rawBullets = payload.bulletPoints;
  const bulletPoints = Array.isArray(rawBullets)
    ? rawBullets.flatMap((item) => {
        if (!isRecord(item)) {
          return [];
        }
        const headline = stringValue(item.headline);
        const body = stringValue(item.body);
        const iconKeyword = stringValue(item.iconKeyword);
        if (!headline || !body || !iconKeyword) {
          return [];
        }
        return [{ headline, body, iconKeyword }];
      })
    : [];
  const rawKeywords = payload.iconKeywords;
  const iconKeywords = Array.isArray(rawKeywords)
    ? rawKeywords.flatMap((item) => {
        const keyword = stringValue(item);
        return keyword ? [keyword] : [];
      })
    : bulletPoints.map((bullet) => bullet.iconKeyword);
  if (bulletPoints.length === 0) {
    return null;
  }
  return {
    title: stringValue(payload.title) || fallbackTitle,
    summary: stringValue(payload.summary) || fallbackDescription || "",
    bulletPoints,
    iconKeywords: [...new Set(iconKeywords)].slice(0, 12),
  };
}

function getDesignLayoutAssetPayload(
  asset: DesignAsset,
): DesignLayoutAssetPayload | null {
  if (asset.kind !== "layout") {
    return null;
  }
  const payload = asset.payload ?? {};
  const rawInformation = payload.informationSnapshot;
  const rawCanvas = payload.canvas;
  const rawSlots = payload.slots;
  if (!isRecord(rawInformation) || !isRecord(rawCanvas) || !Array.isArray(rawSlots)) {
    return null;
  }
  const informationSnapshot = getInformationPayloadFromRecord(
    rawInformation,
    asset.title,
    asset.description,
  );
  const canvasWidth = numberValue(rawCanvas.width);
  const canvasHeight = numberValue(rawCanvas.height);
  if (!informationSnapshot || !canvasWidth || !canvasHeight) {
    return null;
  }
  const slots = rawSlots.flatMap((item): LayoutSlot[] => {
    if (!isRecord(item)) {
      return [];
    }
    const slotType = layoutSlotTypeValue(item.slotType);
    const slotIndex = numberValue(item.slotIndex);
    const x = numberValue(item.x);
    const y = numberValue(item.y);
    const width = numberValue(item.width);
    const height = numberValue(item.height);
    if (
      !slotType ||
      slotIndex === null ||
      x === null ||
      y === null ||
      !width ||
      !height
    ) {
      return [];
    }
    return [
      {
        slotType,
        slotIndex,
        groupIndex: numberValue(item.groupIndex),
        x,
        y,
        width,
        height,
        label: stringValue(item.label) || null,
      },
    ];
  });
  if (slots.length === 0) {
    return null;
  }
  return {
    schemaVersion: 1,
    sourceInformationAssetId: numberValue(payload.sourceInformationAssetId),
    informationSnapshot,
    explanation: stringValue(payload.explanation) || asset.description || asset.title,
    canvas: {
      width: canvasWidth,
      height: canvasHeight,
      ratio: stringValue(rawCanvas.ratio) || "custom",
    },
    slots,
    usedFallback: payload.usedFallback === true,
  };
}

function firstBulletPreview(information: InformationAssetPayload) {
  const first = information.bulletPoints[0];
  return first ? `${first.headline} · ${first.body}` : information.summary;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function stringValue(value: unknown) {
  return typeof value === "string" ? value.trim() : "";
}

function numberValue(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function layoutSlotTypeValue(value: unknown): LayoutSlotType | null {
  if (typeof value !== "string") {
    return null;
  }
  const allowed: LayoutSlotType[] = [
    "ThemeTitle",
    "ThemeImage",
    "GroupCoordinate",
    "Icon",
    "Headline",
    "Content",
  ];
  return allowed.includes(value as LayoutSlotType) ? (value as LayoutSlotType) : null;
}

function useNow(enabled: boolean) {
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    if (!enabled) {
      return;
    }
    const interval = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(interval);
  }, [enabled]);

  return now;
}

function formatMessageTime(value: Date) {
  return value.toLocaleTimeString(undefined, {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

function formatElapsedTime(startedAt: Date, now: Date) {
  const totalSeconds = Math.max(
    0,
    Math.floor((now.getTime() - startedAt.getTime()) / 1000),
  );
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${minutes}m ${String(seconds).padStart(2, "0")}s`;
}

function formatWorkspaceTime(value: string) {
  return new Date(value).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function normalizeHexColor(value: string) {
  return /^#[0-9A-Fa-f]{6}$/.test(value) ? value : "#0f172a";
}

function classNames(...values: Array<string | false | null | undefined>) {
  return values.filter(Boolean).join(" ");
}
