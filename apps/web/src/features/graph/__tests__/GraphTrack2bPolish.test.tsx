import { render, screen, fireEvent, within, waitFor, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeAll, beforeEach, afterEach } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { KnowledgeGraphWorkspaceView } from "../components/KnowledgeGraphWorkspaceView";
import {
  KnowledgeGraphCanvas,
  COMMUNITY_PALETTE,
  resolveGraphNodeColor,
} from "@/features/library/components/KnowledgeGraphCanvas";
import { libraryApi } from "@/features/library/api/libraryApi";
import { foldersApi } from "@/features/library/api/foldersApi";
import { useKnowledgeGraphStore } from "../stores/useKnowledgeGraphStore";
import type { LibraryGraphResponseData, LibraryGraphNode, FolderItem } from "@/features/library/types";

beforeAll(() => {
  if (typeof window !== "undefined") {
    if (!window.PointerEvent) {
      window.PointerEvent = window.MouseEvent as unknown as typeof PointerEvent;
    }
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
      measureText: vi.fn().mockReturnValue({ width: 50 }),
      getBoundingClientRect: vi.fn().mockReturnValue({ width: 800, height: 600 }),
    }) as unknown as typeof HTMLCanvasElement.prototype.getContext;
  }
});

const mockFolders: FolderItem[] = [
  {
    id: "f1",
    user_id: "u1",
    name: "LLMs",
    parent_id: null,
    color: "#8b5cf6",
    description: null,
    document_count: 2,
    subfolder_count: 0,
    created_at: "2026-11-23T00:00:00Z",
    updated_at: "2026-11-23T00:00:00Z",
  },
  {
    id: "f2",
    user_id: "u1",
    name: "RAG",
    parent_id: null,
    color: "#0ea5e9",
    description: null,
    document_count: 1,
    subfolder_count: 0,
    created_at: "2026-11-23T00:00:00Z",
    updated_at: "2026-11-23T00:00:00Z",
  },
];

const mockNodes: LibraryGraphNode[] = [
  {
    id: "p1",
    label: "Attention Is All You Need",
    type: "Paper",
    degree: 2,
    citation_count: 20,
    community_id: 0,
    community_label: "Transformers & Attention",
    group: "paper",
    metadata: {
      folder_id: "f1",
      folder_name: "LLMs",
      domain_color: "#8b5cf6",
      publication_year: 2017,
      filename: "attention.pdf",
    },
  },
  {
    id: "p2",
    label: "Retrieval-Augmented Generation for Knowledge-Intensive NLP",
    type: "Paper",
    degree: 1,
    citation_count: 15,
    community_id: 1,
    community_label: "Diffusion Vision",
    group: "paper",
    metadata: {
      folder_id: "f2",
      folder_name: "RAG",
      domain_color: "#0ea5e9",
      publication_year: 2020,
      filename: "rag.pdf",
    },
  },
  {
    id: "p3",
    label: "Uncategorized Preprint",
    type: "Paper",
    degree: 1,
    citation_count: 2,
    community_id: 1,
    community_label: "Diffusion Vision",
    group: "paper",
    metadata: {
      folder_id: null,
      folder_name: null,
      domain_color: null,
      publication_year: 2024,
    },
  },
];

const mockGraphData: LibraryGraphResponseData = {
  nodes: mockNodes,
  edges: [
    {
      source: "p1",
      target: "p2",
      relation: "CITES",
      label: "cites",
      weight: 1,
    },
  ],
  communities: [
    {
      id: 0,
      label: "Transformers & Attention",
      paper_count: 1,
      node_ids: ["p1"],
    },
    {
      id: 1,
      label: "Diffusion Vision",
      paper_count: 3,
      node_ids: ["p2", "p3", "p4"],
    },
  ],
  total_nodes: 3,
  total_edges: 1,
};

function renderWorkspace() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
        gcTime: 0,
      },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/graph"]}>
        <KnowledgeGraphWorkspaceView />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("Track 2B Task 4: /graph Domain Colors, Interactive Legend, Quick Search & English Polish", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useKnowledgeGraphStore.getState().reset();
    vi.spyOn(foldersApi, "listFolders").mockResolvedValue(mockFolders);
    vi.spyOn(libraryApi, "getLibraryGraph").mockResolvedValue(mockGraphData);
    vi.spyOn(libraryApi, "listGraphThreads").mockResolvedValue([]);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("test_renders_assistant_toggle_and_all_papers_english_labels", async () => {
    renderWorkspace();

    const toggleBtn = screen.getByTestId("assistant-toggle-btn");
    expect(toggleBtn).toHaveTextContent("Assistant");
    expect(toggleBtn).not.toHaveTextContent("AI Graph Assistant");

    const scopePill = screen.getByTestId("folder-scope-pill");
    expect(scopePill).toHaveTextContent("All Papers");
    expect(scopePill).not.toHaveTextContent("Toàn bộ Thư viện");

    // Open Assistant pane and verify pane header also uses "Assistant"
    fireEvent.click(toggleBtn);
    const pane = screen.getByTestId("graph-assistant-pane");
    expect(within(pane).getByText("Assistant")).toBeInTheDocument();
    expect(within(pane).queryByText("AI Graph Assistant")).toBeNull();
    await waitFor(() => {
      expect(libraryApi.listGraphThreads).toHaveBeenCalled();
    });
  });

  it("test_community_dropdown_singular_plural_grammar", () => {
    render(
      <KnowledgeGraphCanvas
        graphData={mockGraphData}
        isLoading={false}
      />
    );

    const select = screen.getByRole("combobox", { name: /Filter by community/i });
    expect(within(select).getByText("Transformers & Attention (1 paper)")).toBeInTheDocument();
    expect(within(select).getByText("Diffusion Vision (3 papers)")).toBeInTheDocument();
  });

  it("test_all_papers_interactive_domain_legend_and_color_resolution", () => {
    const onSelectDomainFolder = vi.fn();
    const onSelectCommunityId = vi.fn();

    const { rerender } = render(
      <KnowledgeGraphCanvas
        graphData={mockGraphData}
        selectedFolderId={null}
        folders={mockFolders}
        onSelectDomainFolder={onSelectDomainFolder}
        isLoading={false}
      />
    );

    const legend = screen.getByTestId("graph-legend");
    expect(legend.className).toContain("pointer-events-auto");

    fireEvent.click(within(legend).getByTestId("graph-domains-trigger"));
    const llmBtn = within(legend).getByRole("button", { name: /LLMs/i });
    const ragBtn = within(legend).getByRole("button", { name: /RAG/i });
    expect(llmBtn).toHaveTextContent("1");
    expect(ragBtn).toHaveTextContent("1");

    fireEvent.click(llmBtn);
    expect(onSelectDomainFolder).toHaveBeenCalledWith("f1");

    // Single-folder mode shows clickable sub-cluster chips inside Clusters popover
    rerender(
      <KnowledgeGraphCanvas
        graphData={mockGraphData}
        selectedFolderId="f1"
        folders={mockFolders}
        selectedCommunityId={null}
        onSelectCommunityId={onSelectCommunityId}
        isLoading={false}
      />
    );

    fireEvent.click(within(legend).getByTestId("graph-clusters-trigger"));
    const clusterBtn = within(legend).getByRole("button", {
      name: /Transformers & Attention/i,
    });
    fireEvent.click(clusterBtn);
    expect(onSelectCommunityId).toHaveBeenCalledWith(0);

    // Verify pure color resolution helper
    expect(resolveGraphNodeColor(mockNodes[0], null)).toBe("#8b5cf6");
    expect(resolveGraphNodeColor(mockNodes[2], null)).toBe("#64748b");

    const singleFolderColor = resolveGraphNodeColor(mockNodes[0], "f1");
    expect(COMMUNITY_PALETTE).toContain(singleFolderColor);
    expect(singleFolderColor.toLowerCase()).not.toBe("#c15f3e");
    expect(singleFolderColor.toLowerCase()).not.toBe("#cc785c");
  });

  it("test_quick_search_dropdown_selects_and_focuses_node_without_hiding_graph", () => {
    const onSelectNode = vi.fn();
    const { container } = render(
      <KnowledgeGraphCanvas
        graphData={mockGraphData}
        selectedFolderId={null}
        onSelectNode={onSelectNode}
        isLoading={false}
      />
    );

    const graphContainer = container.querySelector(
      "[data-testid='knowledge-graph-container']"
    ) as HTMLElement;
    expect(graphContainer.getAttribute("data-visible-node-count")).toBe("3");

    // Fit View and Zoom/Reset English controls exist
    expect(screen.getByRole("button", { name: "Fit View" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Zoom In" })).toHaveAttribute("title", "Zoom In");
    expect(screen.getByRole("button", { name: "Zoom Out" })).toHaveAttribute("title", "Zoom Out");
    expect(screen.getByRole("button", { name: "Reset View" })).toHaveAttribute("title", "Reset View");

    const searchInput = screen.getByPlaceholderText("Search papers...");
    fireEvent.change(searchInput, { target: { value: "Attention" } });

    // All nodes remain visible on canvas while typing
    expect(graphContainer.getAttribute("data-visible-node-count")).toBe("3");

    const dropdown = screen.getByTestId("quick-search-dropdown");
    const suggestion = within(dropdown).getByRole("button", {
      name: /Attention Is All You Need/i,
    });
    expect(suggestion).toBeInTheDocument();

    fireEvent.click(suggestion);
    expect(onSelectNode).toHaveBeenCalledWith(
      expect.objectContaining({ id: "p1", label: "Attention Is All You Need" })
    );
    expect(graphContainer.getAttribute("data-visible-node-count")).toBe("3");
    expect(screen.queryByTestId("quick-search-dropdown")).toBeNull();
  });

  it("test_no_coral_in_community_palette_and_no_font_mono_in_chrome", async () => {
    const lowerPalette = COMMUNITY_PALETTE.map((c) => c.toLowerCase());
    expect(lowerPalette).not.toContain("#c15f3e");
    expect(lowerPalette).not.toContain("#cc785c");

    const { container } = renderWorkspace();
    expect(await screen.findByTestId("graph-legend")).toBeInTheDocument();

    const scopePill = screen.getByTestId("folder-scope-pill");
    fireEvent.click(scopePill);

    const legend = screen.getByTestId("graph-legend");
    const dropdown = screen.getByTestId("folder-scope-dropdown");
    const buttons = Array.from(container.querySelectorAll("button"));

    for (const el of [legend, dropdown, ...buttons]) {
      expect(el.className).not.toMatch(/\bfont-mono\b/);
      expect(el.querySelector(".font-mono")).toBeNull();
    }
    expect(legend.textContent).not.toMatch(/#[0-9a-fA-F]{3,6}\b/);
  });

  it("clears prior ego selection when clicking a Library chip in GraphAssistantPane so spotlight is not masked", async () => {
    window.history.pushState({}, "", "/graph");
    Object.defineProperty(window, "innerWidth", { writable: true, configurable: true, value: 1920 });

    vi.spyOn(libraryApi, "listGraphThreadMessages").mockResolvedValue([
      {
        id: "msg-lib-spotlight",
        thread_id: "thread-spotlight-1",
        role: "assistant",
        content: "See Vaswani et al.",
        source_attributions: [
          {
            id: "graph:p1",
            source_type: "library_graph",
            title: "Attention Is All You Need",
            year: 2017,
            document_id: "p1",
            node_id: "p1",
            snippet: "Self-attention.",
          },
        ],
        created_at: "2026-11-23T09:00:00Z",
      },
    ]);
    vi.spyOn(libraryApi, "getTechnicalDelta").mockResolvedValue({
      document_id: "p2",
      title: "Retrieval-Augmented Generation for Knowledge-Intensive NLP",
      authors: ["Patrick Lewis"],
      publication_year: 2020,
      technical_delta: {
        inherited_foundation: "Dense retrieval",
        breakthrough_delta: "End-to-end RAG",
        unsolved_bottleneck: "Index freshness",
      },
    });

    renderWorkspace();

    // 1. Select p2 first (activates ego spotlight on p2)
    const nodeP2Btn = await screen.findByTestId("node-p2");
    fireEvent.click(nodeP2Btn);
    const canvas = screen.getByTestId("knowledge-graph-canvas");
    expect(canvas).toHaveAttribute("data-ego-spotlight", "active");
    expect(canvas).toHaveAttribute("data-selected-node", "p2");

    // 2. Open Assistant, hydrate thread, click Library chip for p1
    fireEvent.click(screen.getByTestId("assistant-toggle-btn"));
    useKnowledgeGraphStore.getState().setActiveThreadId("thread-spotlight-1");

    const assistantPane = screen.getByTestId("graph-assistant-pane");
    const sourcesToggle = await within(assistantPane).findByRole("button", { name: /Sources \(1\)/i });
    fireEvent.click(sourcesToggle);
    fireEvent.click(within(assistantPane).getByRole("button", { name: /Attention Is All You Need/i }));

    // Prior ego selection must be cleared so spotlight on p1 is visible
    await waitFor(() => {
      expect(canvas).toHaveAttribute("data-ego-spotlight", "inactive");
      expect(canvas).not.toHaveAttribute("data-selected-node");
      expect(canvas).toHaveAttribute("data-spotlight-nodes", "p1");
    });
  });

  it("preserves Quick Search node camera focus when collapsing Assistant on <1600px viewports", async () => {
    window.history.pushState({}, "", "/graph");
    Object.defineProperty(window, "innerWidth", { writable: true, configurable: true, value: 1440 });

    const originalRaf = globalThis.requestAnimationFrame;
    const originalCancelRaf = globalThis.cancelAnimationFrame;
    const originalResizeObserver = globalThis.ResizeObserver;
    const originalGetRect = HTMLElement.prototype.getBoundingClientRect;

    try {
      HTMLElement.prototype.getBoundingClientRect = vi.fn().mockReturnValue({
        width: 800,
        height: 400,
        top: 0,
        left: 0,
        bottom: 400,
        right: 800,
        x: 0,
        y: 0,
        toJSON: () => ({}),
      });

      let resizeCallback: ResizeObserverCallback | null = null;
      globalThis.ResizeObserver = class MockResizeObserver {
        constructor(cb: ResizeObserverCallback) {
          resizeCallback = cb;
        }
        observe = vi.fn();
        unobserve = vi.fn();
        disconnect = vi.fn();
      } as unknown as typeof ResizeObserver;

      let fakeNow = 1000;
      vi.spyOn(performance, "now").mockImplementation(() => fakeNow);
      let nextRafId = 1;
      const rafQueue = new Map<number, FrameRequestCallback>();
      globalThis.requestAnimationFrame = vi.fn((cb: FrameRequestCallback) => {
        const id = nextRafId++;
        rafQueue.set(id, cb);
        return id;
      });
      globalThis.cancelAnimationFrame = vi.fn((id: number) => {
        rafQueue.delete(id);
      });

      // Deterministic spread across p1, p2, p3 so fitting all nodes yields lower zoom (< 2.0)
      vi.spyOn(Math, "random")
        .mockReturnValueOnce(0)
        .mockReturnValueOnce(0)
        .mockReturnValueOnce(1)
        .mockReturnValueOnce(1)
        .mockReturnValue(0.5);

      vi.spyOn(libraryApi, "getTechnicalDelta").mockResolvedValue({
        document_id: "p1",
        title: "Attention Is All You Need",
        authors: ["Ashish Vaswani"],
        publication_year: 2017,
        technical_delta: {
          inherited_foundation: "RNN",
          breakthrough_delta: "Self-Attention",
          unsolved_bottleneck: "Quadratic cost",
        },
      });

      renderWorkspace();
      const container = await screen.findByTestId("knowledge-graph-container");
      const canvas = screen.getByTestId("knowledge-graph-canvas");

      // Open Assistant first (autoFitTrigger = "true-380")
      fireEvent.click(screen.getByTestId("assistant-toggle-btn"));
      expect(container).toHaveAttribute("data-auto-fit-trigger", "true-380");

      // Establish baseline container size with Assistant open
      act(() => {
        resizeCallback?.(
          [
            {
              target: container,
              contentRect: {
                width: 800,
                height: 400,
                top: 0,
                left: 0,
                bottom: 400,
                right: 800,
                x: 0,
                y: 0,
                toJSON: () => ({}),
              },
            } as unknown as ResizeObserverEntry,
          ],
          {} as ResizeObserver
        );
      });

      // Select p1 via Quick Search on <1600px viewport -> collapses Assistant ("false-380")
      const searchInput = screen.getByPlaceholderText("Search papers...");
      fireEvent.change(searchInput, { target: { value: "Attention" } });
      const dropdown = screen.getByTestId("quick-search-dropdown");
      fireEvent.click(within(dropdown).getByRole("button", { name: /Attention Is All You Need/i }));

      await waitFor(() => {
        expect(container).toHaveAttribute("data-auto-fit-trigger", "false-380");
      });

      // Simulate ResizeObserver widening container after assistant collapse (800 -> 1180)
      act(() => {
        resizeCallback?.(
          [
            {
              target: container,
              contentRect: {
                width: 1180,
                height: 400,
                top: 0,
                left: 0,
                bottom: 400,
                right: 1180,
                x: 0,
                y: 0,
                toJSON: () => ({}),
              },
            } as unknown as ResizeObserverEntry,
          ],
          {} as ResizeObserver
        );
      });

      // Flush rAF steps to complete tween animation
      act(() => {
        fakeNow += 400;
        const cbs = Array.from(rafQueue.entries());
        rafQueue.clear();
        for (const [, cb] of cbs) cb(fakeNow);
      });

      // Fitting single focused node at h=400 yields zoom = min(400*0.75/200, 2.0) = 1.500
      // Fitting all spread nodes (spanY = 310) would have zoomed out to 400*0.75/310 = 0.968
      const zoomAfterCollapse = Number(canvas.getAttribute("data-camera-zoom"));
      expect(zoomAfterCollapse).toBeCloseTo(1.5, 2);
    } finally {
      globalThis.requestAnimationFrame = originalRaf;
      globalThis.cancelAnimationFrame = originalCancelRaf;
      globalThis.ResizeObserver = originalResizeObserver;
      HTMLElement.prototype.getBoundingClientRect = originalGetRect;
    }
  });
});
