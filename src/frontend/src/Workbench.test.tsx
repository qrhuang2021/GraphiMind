import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useWorkbenchStore } from "./store";
import type { DesignAsset } from "./types";
import { Workbench } from "./Workbench";

const informationAsset: DesignAsset = {
  id: 7,
  workspaceId: 1,
  sourceMessageId: 3,
  kind: "information",
  title: "Solar Adoption Snapshot",
  description: "A compact overview of household solar growth.",
  payload: {
    title: "Solar Adoption Snapshot",
    summary: "A compact overview of household solar growth.",
    bulletPoints: [
      {
        headline: "Costs dropped",
        body: "Panel costs fell enough to unlock mainstream adoption.",
        iconKeyword: "price tag",
      },
      {
        headline: "Storage improved",
        body: "Battery packages make evening usage more practical.",
        iconKeyword: "battery",
      },
      {
        headline: "Policy helped",
        body: "Local incentives shortened payback windows.",
        iconKeyword: "policy",
      },
    ],
    iconKeywords: ["price tag", "battery", "policy"],
  },
  createdAt: "2026-05-18T00:03:00Z",
};

const toolTraceMessage = {
  role: "assistant" as const,
  content: "Created an information asset.",
  metadata: {
    toolTraces: [
      {
        name: "collect_information",
        status: "succeeded" as const,
        assetId: 7,
        summary: "created 1 asset",
      },
    ],
  },
};

const layoutAsset: DesignAsset = {
  id: 11,
  workspaceId: 1,
  sourceMessageId: 4,
  kind: "layout",
  title: "Layout: Solar Adoption Snapshot",
  description: "A title, image, and grouped bullet layout.",
  payload: {
    schemaVersion: 1,
    sourceInformationAssetId: 7,
    informationSnapshot: informationAsset.payload,
    explanation: "A title, image, and grouped bullet layout.",
    canvas: { width: 1024, height: 576, ratio: "16:9" },
    slots: [
      {
        slotType: "ThemeTitle",
        slotIndex: 0,
        x: 64,
        y: 32,
        width: 896,
        height: 82,
      },
      {
        slotType: "ThemeImage",
        slotIndex: 0,
        x: 64,
        y: 144,
        width: 360,
        height: 360,
      },
      {
        slotType: "GroupCoordinate",
        slotIndex: 0,
        groupIndex: 0,
        x: 472,
        y: 144,
        width: 488,
        height: 116,
      },
      {
        slotType: "Icon",
        slotIndex: 0,
        groupIndex: 0,
        x: 488,
        y: 160,
        width: 58,
        height: 58,
      },
      {
        slotType: "Headline",
        slotIndex: 0,
        groupIndex: 0,
        x: 568,
        y: 156,
        width: 376,
        height: 32,
      },
      {
        slotType: "Content",
        slotIndex: 0,
        groupIndex: 0,
        x: 568,
        y: 194,
        width: 376,
        height: 50,
      },
    ],
    usedFallback: false,
  },
  createdAt: "2026-05-18T00:04:00Z",
};

const layoutTraceMessage = {
  role: "assistant" as const,
  content: "Created a layout asset.",
  metadata: {
    toolTraces: [
      {
        name: "design_layout",
        status: "succeeded" as const,
        assetId: 11,
        summary: "created 1 asset",
      },
    ],
  },
};

describe("Workbench", () => {
  afterEach(() => {
    cleanup();
  });

  beforeEach(() => {
    useWorkbenchStore.setState({
      workspaces: [
        {
          id: 1,
          title: "Solar workspace",
          summary: null,
          generationModel: "gpt-5.5",
          createdAt: "2026-05-18T00:00:00Z",
          updatedAt: "2026-05-18T00:00:00Z",
        },
      ],
      selectedWorkspaceId: 1,
      generationModels: [
        { id: "gpt-5.5", label: "GPT-5.5", isDefault: true },
        { id: "gpt-5.4-mini", label: "GPT-5.4 Mini", isDefault: false },
      ],
      selectedGenerationModel: "gpt-5.5",
      messages: [{ role: "assistant", content: "Plain assistant reply." }],
      assets: [],
      canvasDocument: {
        width: 1600,
        height: 900,
        background: "#f8fafc",
        fabricJson: { objects: [] },
        version: 1,
      },
      requestStatus: "idle",
      error: null,
      loadWorkspaces: vi.fn(),
      createWorkspace: vi.fn(),
      selectWorkspace: vi.fn(),
      deleteWorkspace: vi.fn(),
      updateWorkspaceTitle: vi.fn(),
      selectGenerationModel: vi.fn(),
      submitMessage: vi.fn(),
      saveCanvas: vi.fn(),
    });
  });

  it("renders the three-region desktop Workbench", () => {
    render(<Workbench />);

    expect(screen.getByRole("complementary", { name: "Workspaces" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Chat" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Canvas" })).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Assets" })).toBeNull();
    expect(screen.queryByRole("region", { name: "Inspector" })).toBeNull();
    expect(screen.getByPlaceholderText("Describe the infographic draft")).toBeInTheDocument();
    expect(screen.queryByText(/design run/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/login/i)).not.toBeInTheDocument();
  });

  it("creates and deletes Workspaces from the rail", () => {
    render(<Workbench />);

    fireEvent.click(screen.getByTitle("New Workspace"));
    fireEvent.click(screen.getByTitle("Delete Workspace"));

    expect(useWorkbenchStore.getState().createWorkspace).toHaveBeenCalledWith(
      "Untitled Workspace",
    );
    expect(useWorkbenchStore.getState().deleteWorkspace).toHaveBeenCalledWith(1);
  });

  it("renders a Generation Model selector in the Chat Composer", () => {
    render(<Workbench />);

    const selector = screen.getByRole("combobox", { name: "Generation Model" });
    expect(selector).toHaveValue("gpt-5.5");
    expect(screen.getByRole("option", { name: "GPT-5.5" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "GPT-5.4 Mini" })).toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Generation Effort" })).toBeNull();

    fireEvent.change(selector, { target: { value: "gpt-5.4-mini" } });

    expect(useWorkbenchStore.getState().selectGenerationModel).toHaveBeenCalledWith(
      "gpt-5.4-mini",
    );
  });

  it("renders user and Agent avatars with message timestamps", () => {
    useWorkbenchStore.setState({
      messages: [
        {
          role: "user",
          content: "Make a solar infographic.",
          createdAt: "2026-05-18T00:01:00Z",
        },
        {
          role: "assistant",
          content: "Plain assistant reply.",
          createdAt: "2026-05-18T00:02:00Z",
        },
      ],
    });

    render(<Workbench />);

    const chat = screen.getByRole("region", { name: "Chat" });
    expect(screen.getByLabelText("User avatar")).toBeInTheDocument();
    expect(screen.getByLabelText("Agent avatar")).toBeInTheDocument();
    expect(within(chat).getAllByText(/\d{2}:\d{2}/)).toHaveLength(2);
  });

  it("renders a pending Agent waiting bubble with elapsed time", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-05-18T00:02:05Z"));
    useWorkbenchStore.setState({
      requestStatus: "submitting",
      messages: [
        {
          role: "user",
          content: "Make a solar infographic.",
          createdAt: "2026-05-18T00:00:00Z",
          status: "pending",
        },
        {
          role: "assistant",
          content: "",
          createdAt: "2026-05-18T00:00:00Z",
          status: "pending",
          metadata: { waiting: true },
        },
      ],
    });

    render(<Workbench />);

    expect(screen.getByLabelText("Agent waiting")).toBeInTheDocument();
    expect(screen.getByText("2m 05s")).toBeInTheDocument();

    vi.useRealTimers();
  });

  it("renders collect_information results as an inline Chat information block", () => {
    useWorkbenchStore.setState({
      assets: [informationAsset],
      messages: [toolTraceMessage],
    });

    render(<Workbench />);

    const chat = screen.getByRole("region", { name: "Chat" });
    expect(
      within(chat).getByLabelText("Information asset Solar Adoption Snapshot"),
    ).toBeInTheDocument();
    expect(within(chat).getByText("A compact overview of household solar growth.")).toBeInTheDocument();
    expect(within(chat).getByText("Costs dropped")).toBeInTheDocument();
    expect(within(chat).getByText("Panel costs fell enough to unlock mainstream adoption.")).toBeInTheDocument();
    expect(within(chat).getByText("price tag")).toBeInTheDocument();
    expect(within(chat).getByText("battery")).toBeInTheDocument();
    expect(within(chat).getByTitle("Insert to Canvas")).toBeInTheDocument();
    expect(within(chat).queryByText(/collect_information/)).toBeNull();
  });

  it("renders design_layout results as an inline Chat layout block", () => {
    useWorkbenchStore.setState({
      assets: [informationAsset, layoutAsset],
      messages: [layoutTraceMessage],
    });

    render(<Workbench />);

    const chat = screen.getByRole("region", { name: "Chat" });
    expect(
      within(chat).getByLabelText("Layout asset Layout: Solar Adoption Snapshot"),
    ).toBeInTheDocument();
    expect(
      within(chat).getByText("A title, image, and grouped bullet layout."),
    ).toBeInTheDocument();
    expect(within(chat).getByText("16:9")).toBeInTheDocument();
    expect(within(chat).getByTitle("Apply Layout")).toBeInTheDocument();
    expect(within(chat).queryByText(/design_layout/)).toBeNull();
  });

  it("renders Canvas tools, 16:9 dimensions, and bottom selection status", () => {
    render(<Workbench />);

    expect(screen.getByTitle("Add Text")).toBeInTheDocument();
    expect(screen.getByTitle("Add Rectangle")).toBeInTheDocument();
    expect(screen.getByTitle("Save Canvas")).toBeInTheDocument();
    expect(screen.getByTitle("Export PNG")).toBeInTheDocument();
    expect(screen.getByText("1600x900 / 0 objects")).toBeInTheDocument();
    expect(
      screen.getByText("Select, drag, resize, or double-click text on the canvas"),
    ).toBeInTheDocument();
  });

  it("disables Chat information insertion when no workspace is selected", () => {
    useWorkbenchStore.setState({
      selectedWorkspaceId: null,
      messages: [toolTraceMessage],
      assets: [informationAsset],
      canvasDocument: null,
    });

    render(<Workbench />);

    expect(screen.getByTitle("Insert to Canvas")).toBeDisabled();
    expect(screen.getByPlaceholderText("Describe the infographic draft")).toBeDisabled();
  });

  it("inserts an information block into the Fabric canvas as separated editable parts", () => {
    useWorkbenchStore.setState({
      assets: [informationAsset],
      messages: [toolTraceMessage],
    });
    render(<Workbench />);

    fireEvent.click(screen.getByTitle("Insert to Canvas"));

    expect(screen.getByText(/asset-7-title/)).toBeInTheDocument();
    expect(screen.getByText(/text/)).toBeInTheDocument();
  });

  it("applies a layout asset into Fabric objects with layout metadata", () => {
    const saveCanvas = vi.fn();
    useWorkbenchStore.setState({
      assets: [informationAsset, layoutAsset],
      messages: [layoutTraceMessage],
      saveCanvas,
    });
    render(<Workbench />);

    fireEvent.click(screen.getByTitle("Apply Layout"));
    fireEvent.click(screen.getByTitle("Save Canvas"));

    expect(screen.getByText(/layout-11-ThemeTitle-0/)).toBeInTheDocument();
    expect(saveCanvas).toHaveBeenCalledTimes(1);
    const savedDocument = saveCanvas.mock.calls[0][0];
    const objects = savedDocument.fabricJson.objects;
    expect(objects).toHaveLength(5);
    expect(objects[0].data).toMatchObject({
      layoutAssetId: 11,
      sourceAssetId: 7,
      slotType: "ThemeTitle",
      slotIndex: 0,
    });
    expect(objects.map((object: { data?: { slotType?: string } }) => object.data?.slotType)).toEqual([
      "ThemeTitle",
      "ThemeImage",
      "Icon",
      "Headline",
      "Content",
    ]);
  });

  it("reapplies the same source layout without stacking duplicate objects", () => {
    const saveCanvas = vi.fn();
    useWorkbenchStore.setState({
      assets: [informationAsset, layoutAsset],
      messages: [layoutTraceMessage],
      saveCanvas,
    });
    render(<Workbench />);

    fireEvent.click(screen.getByTitle("Apply Layout"));
    fireEvent.click(screen.getByTitle("Apply Layout"));
    fireEvent.click(screen.getByTitle("Save Canvas"));

    const savedDocument = saveCanvas.mock.calls[0][0];
    expect(savedDocument.fabricJson.objects).toHaveLength(5);
  });
});
