import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, beforeAll } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, useLocation } from "react-router-dom";
import { GraphAssistantPane } from "../components/GraphAssistantPane";
import { KnowledgeGraphWorkspaceView } from "../components/KnowledgeGraphWorkspaceView";
import { PaperDeltaDrawer } from "@/features/library/components/PaperDeltaDrawer";
import { libraryApi } from "@/features/library/api/libraryApi";
import { foldersApi } from "@/features/library/api/foldersApi";
import { sessionsApi } from "@/features/sessions/api/sessionsApi";
import { useKnowledgeGraphStore } from "../stores/useKnowledgeGraphStore";

beforeAll(() => {
  if (typeof window !== "undefined") {
    window.HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue({
      clearRect: vi.fn(),
      save: vi.fn(),
      restore: vi.fn(),
      scale: vi.fn(),
      translate: vi.fn(),
      beginPath: vi.fn(),
      arc: vi.fn(),
      fill: vi.fn(),
      stroke: vi.fn(),
      moveTo: vi.fn(),
      lineTo: vi.fn(),
      fillText: vi.fn(),
      fillRect: vi.fn(),
      setLineDash: vi.fn(),
      getLineDash: vi.fn().mockReturnValue([]),
      measureText: vi.fn().mockReturnValue({ width: 40 }),
    }) as unknown as typeof HTMLCanvasElement.prototype.getContext;
  }
});

function LocationEcho() {
  const loc = useLocation();
  return <div data-testid="loc-echo">{loc.pathname + loc.search}</div>;
}

describe("Graph workspace systematic bugfixes", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useKnowledgeGraphStore.setState({
      activeThreadId: null,
      selectedFolderId: null,
      pendingAssistantPrompt: null,
    });
  });

  it("wires Rename, Archive, and Delete actions and pill title in GraphAssistantPane WorkspaceThreadSwitcher", async () => {
    vi.spyOn(libraryApi, "listGraphThreads").mockResolvedValue([
      {
        id: "g-thread-1",
        title: "Graph Memory Chain",
        workspace_type: "graph",
        folder_id: null,
        message_count: 4,
        created_at: "2026-11-29T00:00:00Z",
        updated_at: "2026-11-29T01:00:00Z",
      },
    ]);
    vi.spyOn(libraryApi, "listGraphThreadMessages").mockResolvedValue([]);
    vi.spyOn(sessionsApi, "getSessionDetail").mockResolvedValue({
      data: {
        id: "g-thread-1",
        title: "Graph Memory Chain",
        document_ids: [],
        viewport_state: { page: 1, zoom_ratio: 1, scroll_top: 0 },
        active_tab: "graph",
        is_archived: false,
        version: 4,
        created_at: "2026-11-29T00:00:00Z",
        updated_at: "2026-11-29T01:00:00Z",
      },
      etag: '"v4"',
      headers: new Headers({ ETag: '"v4"' }),
    });
    const renameSpy = vi.spyOn(sessionsApi, "updateSessionMetadata").mockResolvedValue({
      data: {
        id: "g-thread-1",
        title: "Renamed Graph Chain",
        document_ids: [],
        viewport_state: { page: 1, zoom_ratio: 1, scroll_top: 0 },
        active_tab: "graph",
        is_archived: false,
        version: 5,
        created_at: "2026-11-29T00:00:00Z",
        updated_at: "2026-11-29T01:05:00Z",
      },
      etag: '"v5"',
      headers: new Headers({ ETag: '"v5"' }),
    });
    const archiveSpy = vi
      .spyOn(sessionsApi, "batchArchiveSessions")
      .mockResolvedValue({ affected_count: 1, ids: ["g-thread-1"] });
    const deleteSpy = vi.spyOn(sessionsApi, "deleteSession").mockResolvedValue(undefined);
    const onSelectThread = vi.fn();

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <GraphAssistantPane
            isOpen={true}
            onToggleOpen={vi.fn()}
            threadId="g-thread-1"
            onSelectThread={onSelectThread}
          />
        </MemoryRouter>
      </QueryClientProvider>
    );

    const switcherTrigger = await screen.findByTestId("thread-switcher-trigger");
    expect(switcherTrigger).toHaveAttribute("aria-label", "Chat History");
    expect(switcherTrigger.textContent).toBe("");

    fireEvent.click(switcherTrigger);
    expect(await screen.findByText("Graph Memory Chain")).toBeInTheDocument();
    const renameBtn = await screen.findByTestId("rename-thread-btn-g-thread-1");
    expect(screen.getByTestId("archive-thread-btn-g-thread-1")).toBeInTheDocument();
    expect(screen.getByTestId("delete-thread-btn-g-thread-1")).toBeInTheDocument();

    fireEvent.click(renameBtn);
    const renameInput = screen.getByTestId("rename-thread-input-g-thread-1");
    fireEvent.change(renameInput, { target: { value: "Renamed Graph Chain" } });
    fireEvent.keyDown(renameInput, { key: "Enter" });

    await waitFor(() => {
      expect(renameSpy).toHaveBeenCalledWith("g-thread-1", "Renamed Graph Chain", '"v4"');
    });

    fireEvent.click(screen.getByTestId("archive-thread-btn-g-thread-1"));
    await waitFor(() => {
      expect(archiveSpy).toHaveBeenCalledWith(["g-thread-1"], true);
    });

    fireEvent.click(await screen.findByTestId("delete-thread-btn-g-thread-1"));
    await waitFor(() => {
      expect(deleteSpy).toHaveBeenCalledWith("g-thread-1");
    });
  });

  it("clears stale ?thread= on folder switch and resolves ?focus= via metadata.document_id once", async () => {
    vi.spyOn(foldersApi, "listFolders").mockResolvedValue([
      {
        id: "f-llm",
        user_id: "u1",
        name: "LLMs",
        parent_id: null,
        color: "#8b5cf6",
        description: null,
        document_count: 1,
        subfolder_count: 0,
        created_at: "2026-11-29T00:00:00Z",
        updated_at: "2026-11-29T00:00:00Z",
      },
    ]);
    vi.spyOn(libraryApi, "getLibraryGraph").mockResolvedValue({
      nodes: [
        {
          id: "entity-node-99",
          label: "Visual Instruction Tuning",
          type: "Paper",
          group: "paper",
          degree: 1,
          metadata: {
            document_id: "doc-llava-1",
            filename: "llava.pdf",
          },
        },
      ],
      edges: [],
      communities: [],
      total_nodes: 1,
      total_edges: 0,
    });
    vi.spyOn(libraryApi, "listGraphThreads").mockResolvedValue([]);
    vi.spyOn(libraryApi, "listGraphThreadMessages").mockResolvedValue([]);
    vi.spyOn(libraryApi, "getTechnicalDelta").mockResolvedValue({
      document_id: "doc-llava-1",
      title: "Visual Instruction Tuning",
      authors: ["Haotian Liu"],
      publication_year: 2023,
      technical_delta: {
        inherited_foundation: "CLIP + Vicuna",
        breakthrough_delta: "GPT-4 visual instruction data",
        unsolved_bottleneck: "Hallucination on fine OCR",
      },
      ancestors: [],
      descendants: [],
    });

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/graph?folder=all&thread=old-thread-1&focus=doc-llava-1"]}>
          <KnowledgeGraphWorkspaceView />
          <LocationEcho />
        </MemoryRouter>
      </QueryClientProvider>
    );

    // 1. ?focus=doc-llava-1 matched metadata.document_id and opened Technical Delta Drawer
    const drawer = await screen.findByLabelText("Technical Delta Drawer");
    expect(drawer).toBeInTheDocument();

    // Closing drawer keeps it closed
    fireEvent.click(within(drawer).getByLabelText("Close drawer"));
    expect(screen.queryByLabelText("Technical Delta Drawer")).toBeNull();

    // 2. Switching folder scope removes stale ?thread=old-thread-1
    fireEvent.click(screen.getByTestId("folder-scope-pill"));
    fireEvent.click(await screen.findByTestId("folder-scope-option-f-llm"));

    await waitFor(() => {
      const loc = screen.getByTestId("loc-echo").textContent || "";
      expect(loc).toContain("folder=f-llm");
      expect(loc).not.toContain("thread=old-thread-1");
    });
  });

  it("renders duplicate document_id lineage edges without React duplicate-key console errors and uses English 'Retry'", async () => {
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    vi.spyOn(libraryApi, "getTechnicalDelta").mockRejectedValueOnce(new Error("Network fail"));

    const { rerender } = render(
      <PaperDeltaDrawer
        isOpen={true}
        onClose={vi.fn()}
        documentId="doc-err"
      />
    );

    expect(await screen.findByRole("button", { name: "Retry" })).toBeInTheDocument();

    rerender(
      <PaperDeltaDrawer
        isOpen={true}
        onClose={vi.fn()}
        documentId="doc-main"
        data={{
          document_id: "doc-main",
          title: "Main Paper",
          authors: [],
          publication_year: 2025,
          technical_delta: {
            inherited_foundation: "Base",
            breakthrough_delta: "Delta",
            unsolved_bottleneck: "Gap",
          },
          ancestors: [
            { id: "27d78ee8-dup", title: "LLaVA", relation: "EXTENDS" },
            { id: "27d78ee8-dup", title: "LLaVA", relation: "COMPARES_WITH" },
          ],
          descendants: [
            { id: "99aabbcc-dup", title: "LLaVA-1.5", relation: "EXTENDS" },
            { id: "99aabbcc-dup", title: "LLaVA-1.5", relation: "EVALUATES" },
          ],
        }}
      />
    );

    const dupKeyErrors = errorSpy.mock.calls.filter((args) =>
      args.some((a) => String(a).includes("same key"))
    );
    expect(dupKeyErrors).toHaveLength(0);
  });
});
