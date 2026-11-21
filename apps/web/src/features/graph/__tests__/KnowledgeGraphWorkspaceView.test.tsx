import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeAll, afterEach } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import { KnowledgeGraphWorkspaceView } from "../components/KnowledgeGraphWorkspaceView";
import { libraryApi } from "@/features/library/api/libraryApi";

beforeAll(() => {
  if (typeof window !== "undefined") {
    if (!window.PointerEvent) {
      window.PointerEvent = window.MouseEvent as any;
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
    }) as any;
  }
});

function renderWithProviders(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>{ui}</BrowserRouter>
    </QueryClientProvider>
  );
}

describe("KnowledgeGraphWorkspaceView Component", () => {
  it("renders pure Knowledge Graph workspace directly without a mode switcher tab bar", async () => {
    vi.spyOn(libraryApi, "getLibraryGraph").mockResolvedValue({
      nodes: [
        {
          id: "doc-1",
          label: "Attention Is All You Need",
          type: "Paper",
          degree: 3,
          group: "paper",
          citation_count: 10,
        },
      ],
      edges: [],
      communities: [],
      total_nodes: 1,
      total_edges: 0,
    });

    renderWithProviders(<KnowledgeGraphWorkspaceView />);

    expect(screen.getByTestId("wiki-graph-workspace")).toBeInTheDocument();
    // Mode switcher tab bar and Wiki Graph tab must be completely purged
    expect(screen.queryByRole("navigation", { name: /Graph View Modes/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Wiki Graph/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Knowledge Graph/i })).not.toBeInTheDocument();
    expect(screen.getByTestId("assistant-toggle-btn")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Cluster Dossier ↗/i })).not.toBeInTheDocument();

    // Header displays Knowledge Graph badge pill with node count
    const kgBadge = screen.getByText("Knowledge Graph");
    expect(kgBadge).toBeInTheDocument();
    await waitFor(() => {
      expect(kgBadge.closest("div")).toHaveTextContent("1");
    });

    // AI Graph Assistant is closed by default on page load, floating FAB is absent
    expect(screen.queryByTestId("graph-assistant-pane")).not.toBeInTheDocument();
    expect(screen.queryByTestId("graph-assistant-fab")).not.toBeInTheDocument();

    // No duplicate reload button in header toolbar
    expect(screen.queryByRole("button", { name: /Refresh/i })).not.toBeInTheDocument();

    // Default: Graph Canvas is rendered
    expect(screen.getByTestId("knowledge-graph-canvas")).toBeInTheDocument();

    // Workspace Scope Pill shows Vietnamese default without subfolder checkbox
    const scopePill = screen.getByTestId("folder-scope-pill");
    expect(scopePill).toHaveTextContent("Toàn bộ Thư viện");
    fireEvent.click(scopePill);
    expect(screen.queryByText("Bao gồm thư mục con")).not.toBeInTheDocument();
    expect(screen.queryByTestId("folder-scope-include-subfolders")).not.toBeInTheDocument();
    fireEvent.click(scopePill);

    // No wiki controls exist
    expect(screen.queryByTestId("wiki-category-select")).not.toBeInTheDocument();
    expect(screen.queryByTestId("compile-wiki-toolbar-btn")).not.toBeInTheDocument();
    expect(screen.queryByPlaceholderText(/Search wiki pages/i)).not.toBeInTheDocument();
  });

  it("renders PaperDeltaDrawer when a paper node is selected via focus param without cluster synthesis button", async () => {
    window.history.pushState({}, "", "/graph?focus=doc-1");

    vi.spyOn(libraryApi, "getLibraryGraph").mockResolvedValue({
      nodes: [
        {
          id: "doc-1",
          label: "Attention Is All You Need",
          type: "Paper",
          degree: 3,
          group: "paper",
          citation_count: 42,
          community_id: 1,
          community_label: "Attention Mechanisms",
        },
      ],
      edges: [],
      communities: [],
      total_nodes: 1,
      total_edges: 0,
    });

    vi.spyOn(libraryApi, "getTechnicalDelta").mockResolvedValue({
      document_id: "doc-1",
      title: "Attention Is All You Need",
      authors: ["Ashish Vaswani", "Noam Shazeer"],
      publication_year: 2017,
      technical_delta: {
        inherited_foundation: "Recurrent seq2seq alignment",
        breakthrough_delta: "Pure self-attention without recurrence",
        unsolved_bottleneck: "O(N^2) memory complexity",
      },
      ancestors: [],
      descendants: [],
    });

    renderWithProviders(<KnowledgeGraphWorkspaceView />);

    // Verify 3-Second Technical Delta Drawer renders with Vietnamese labels
    expect(await screen.findByText(/Nền tảng kế thừa/i)).toBeInTheDocument();
    expect(screen.getByText(/Đột phá cốt lõi/i)).toBeInTheDocument();
    expect(screen.getByText(/Điểm nghẽn chưa giải quyết/i)).toBeInTheDocument();
    expect(screen.getByText(/Pure self-attention without recurrence/i)).toBeInTheDocument();

    // Verify cluster synthesis button is purged
    expect(screen.queryByRole("button", { name: /Open Cluster Synthesis ↗/i })).not.toBeInTheDocument();
  });

  it("does not render cluster dossier button in header toolbar", async () => {
    window.history.pushState({}, "", "/graph");

    vi.spyOn(libraryApi, "getLibraryGraph").mockResolvedValue({
      nodes: [
        {
          id: "doc-1",
          label: "Attention Is All You Need",
          type: "Paper",
          degree: 1,
          group: "paper",
        },
      ],
      edges: [],
      communities: [],
      total_nodes: 1,
      total_edges: 0,
    });

    renderWithProviders(<KnowledgeGraphWorkspaceView />);

    expect(screen.queryByTestId("cluster-dossier-toggle-btn")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Cluster Dossier ↗/i })).not.toBeInTheDocument();
  });

  it("triggers onSelectDocument only when clicking Open in Reader inside PaperDeltaDrawer", async () => {
    window.history.pushState({}, "", "/graph?focus=doc-reader-test");
    const onSelectDocMock = vi.fn();

    vi.spyOn(libraryApi, "getLibraryGraph").mockResolvedValue({
      nodes: [
        {
          id: "doc-reader-test",
          label: "Attention Is All You Need",
          type: "Paper",
          degree: 1,
          group: "paper",
          metadata: {
            filename: "vaswani2017.pdf",
          },
        },
      ],
      edges: [],
      communities: [],
      total_nodes: 1,
      total_edges: 0,
    });

    vi.spyOn(libraryApi, "getTechnicalDelta").mockResolvedValue({
      document_id: "doc-reader-test",
      title: "Attention Is All You Need",
      authors: ["Ashish Vaswani"],
      publication_year: 2017,
      technical_delta: {
        inherited_foundation: "Recurrent models",
        breakthrough_delta: "Self-attention",
        unsolved_bottleneck: "Quadratic complexity",
      },
    });

    renderWithProviders(<KnowledgeGraphWorkspaceView onSelectDocument={onSelectDocMock} />);

    expect(await screen.findByText(/Nền tảng kế thừa/i)).toBeInTheDocument();

    // Verify onSelectDocument has NOT been invoked yet
    expect(onSelectDocMock).not.toHaveBeenCalled();

    // Click 'Open in Reader' button
    const openReaderBtn = screen.getByRole("button", { name: /Open in Reader/i });
    fireEvent.click(openReaderBtn);

    // Verify onSelectDocument is now explicitly invoked
    expect(onSelectDocMock).toHaveBeenCalledWith({
      id: "doc-reader-test",
      title: "Attention Is All You Need",
      filename: "vaswani2017.pdf",
    });
  });

  it("automatically collapses AI assistant when a paper node is selected on standard screens (< 1600px)", async () => {
    // Simulate standard screen (< 1600px)
    Object.defineProperty(window, "innerWidth", { writable: true, configurable: true, value: 1440 });
    window.history.pushState({}, "", "/graph?focus=doc-collapse-test");

    vi.spyOn(libraryApi, "getLibraryGraph").mockResolvedValue({
      nodes: [
        {
          id: "doc-collapse-test",
          label: "Attention Is All You Need",
          type: "Paper",
          degree: 1,
          group: "paper",
        },
      ],
      edges: [],
      communities: [],
      total_nodes: 1,
      total_edges: 0,
    });

    vi.spyOn(libraryApi, "getTechnicalDelta").mockResolvedValue({
      document_id: "doc-collapse-test",
      title: "Attention Is All You Need",
      authors: ["Ashish Vaswani"],
      publication_year: 2017,
      technical_delta: {
        inherited_foundation: "Recurrent models",
        breakthrough_delta: "Self-attention",
        unsolved_bottleneck: "Quadratic complexity",
      },
    });

    renderWithProviders(<KnowledgeGraphWorkspaceView />);

    await waitFor(() => {
      // Paper delta drawer is open, assistant container should be collapsed automatically on <1600px
      expect(screen.queryByTestId("graph-assistant-container")).not.toBeInTheDocument();
      expect(screen.queryByTestId("graph-assistant-fab")).not.toBeInTheDocument();
    });
  });

  it("keeps AI assistant open when a paper node is selected on ultrawide screens (>= 1600px)", async () => {
    Object.defineProperty(window, "innerWidth", { writable: true, configurable: true, value: 1920 });
    window.history.pushState({}, "", "/graph?focus=doc-ultrawide-test");

    vi.spyOn(libraryApi, "getLibraryGraph").mockResolvedValue({
      nodes: [
        {
          id: "doc-ultrawide-test",
          label: "Attention Is All You Need",
          type: "Paper",
          degree: 1,
          group: "paper",
        },
      ],
      edges: [],
      communities: [],
      total_nodes: 1,
      total_edges: 0,
    });

    vi.spyOn(libraryApi, "getTechnicalDelta").mockResolvedValue({
      document_id: "doc-ultrawide-test",
      title: "Attention Is All You Need",
      authors: ["Ashish Vaswani"],
      publication_year: 2017,
      technical_delta: {
        inherited_foundation: "Recurrent models",
        breakthrough_delta: "Self-attention",
        unsolved_bottleneck: "Quadratic complexity",
      },
    });

    renderWithProviders(<KnowledgeGraphWorkspaceView />);

    // Open assistant on ultrawide
    fireEvent.click(screen.getByTestId("assistant-toggle-btn"));
    expect(screen.getByTestId("graph-assistant-container")).toBeInTheDocument();

    await waitFor(() => {
      // Paper delta drawer is open, but on ultrawide (1920px), assistant container remains open
      expect(screen.getByTestId("graph-assistant-container")).toBeInTheDocument();
    });
  });

  it("renders toolbar header with height h-14 and uses h-full with min-h-0 overflow-hidden on assistant container", () => {
    window.history.pushState({}, "", "/graph");
    renderWithProviders(<KnowledgeGraphWorkspaceView />);
    const workspace = screen.getByTestId("wiki-graph-workspace");
    expect(workspace.className).toContain("h-full");
    expect(workspace.className).not.toContain("h-screen");

    const header = document.querySelector("header");
    expect(header).toBeInTheDocument();
    expect(header?.className).toContain("h-14");

    fireEvent.click(screen.getByTestId("assistant-toggle-btn"));
    const assistantContainer = screen.getByTestId("graph-assistant-container");
    expect(assistantContainer.className).toContain("min-h-0");
    expect(assistantContainer.className).toContain("overflow-hidden");
  });
});

describe("KnowledgeGraphWorkspaceView Framed Split Layout & Camera Auto-Fit", () => {
  const originalResizeObserver = globalThis.ResizeObserver;
  const originalRaf = globalThis.requestAnimationFrame;
  const originalCancelRaf = globalThis.cancelAnimationFrame;

  afterEach(() => {
    globalThis.ResizeObserver = originalResizeObserver;
    globalThis.requestAnimationFrame = originalRaf;
    globalThis.cancelAnimationFrame = originalCancelRaf;
    vi.restoreAllMocks();
  });

  it("frames graph-panes-canvas with dark gutter, rounded-xl cards, and w-2 draggable gutter when AI Graph Assistant is open", () => {
    window.history.pushState({}, "", "/graph");
    vi.spyOn(libraryApi, "getLibraryGraph").mockResolvedValue({
      nodes: [],
      edges: [],
      communities: [],
      total_nodes: 0,
      total_edges: 0,
    });

    renderWithProviders(<KnowledgeGraphWorkspaceView />);

    const panesCanvas = screen.getByTestId("graph-panes-canvas");
    expect(panesCanvas.className).toContain("bg-[#ebe6dd]");
    expect(panesCanvas.className).toContain("dark:bg-[#0c0b0a]");
    expect(panesCanvas.className).toContain("md:p-1.5");
    expect(panesCanvas.className).toContain("min-h-0");
    expect(panesCanvas.className).toContain("overflow-hidden");

    const canvasCard = screen.getByTestId("graph-canvas-card");
    expect(canvasCard.className).toContain("rounded-xl");
    expect(canvasCard.className).toContain("md:border");
    expect(canvasCard.className).toContain("bg-[#fbf9f5]");
    expect(canvasCard.className).toContain("dark:bg-[#141311]");
    expect(canvasCard.className).toContain("overflow-hidden");
    expect(canvasCard.contains(screen.getByTestId("knowledge-graph-canvas"))).toBe(true);

    // Closed by default: no resize gutter or assistant card
    expect(screen.queryByTestId("assistant-resize-handle")).not.toBeInTheDocument();
    expect(screen.queryByTestId("graph-assistant-container")).not.toBeInTheDocument();

    // Open AI Graph Assistant
    fireEvent.click(screen.getByTestId("assistant-toggle-btn"));

    const resizeHandle = screen.getByTestId("assistant-resize-handle");
    const assistantContainer = screen.getByTestId("graph-assistant-container");

    expect(resizeHandle.className).toContain("w-2");
    expect(resizeHandle.className).toContain("shrink-0");
    expect(assistantContainer.className).toContain("rounded-xl");
    expect(assistantContainer.className).toContain("md:border");
    expect(assistantContainer.className).toContain("bg-[#fbf9f5]");
    expect(assistantContainer.className).toContain("dark:bg-[#161513]");
    expect(assistantContainer.className).toContain("overflow-hidden");

    // Resize gutter sits directly between graph-canvas-card and graph-assistant-container inside graph-panes-canvas
    const directChildren = Array.from(panesCanvas.children);
    expect(directChildren.indexOf(canvasCard)).toBeLessThan(directChildren.indexOf(resizeHandle));
    expect(directChildren.indexOf(resizeHandle)).toBeLessThan(directChildren.indexOf(assistantContainer));
  });

  it("handles assistant open/close and container resize cleanly with 0 nodes (NaN/Infinity safe)", async () => {
    window.history.pushState({}, "", "/graph");
    vi.spyOn(libraryApi, "getLibraryGraph").mockResolvedValue({
      nodes: [],
      edges: [],
      communities: [],
      total_nodes: 0,
      total_edges: 0,
    });

    let resizeCallback: ResizeObserverCallback | null = null;
    const observeMock = vi.fn();
    const disconnectMock = vi.fn();

    class MockResizeObserver {
      constructor(cb: ResizeObserverCallback) {
        resizeCallback = cb;
      }
      observe = observeMock;
      unobserve = vi.fn();
      disconnect = disconnectMock;
    }

    globalThis.ResizeObserver = MockResizeObserver as unknown as typeof ResizeObserver;

    renderWithProviders(<KnowledgeGraphWorkspaceView />);

    await waitFor(() => {
      expect(screen.getByTestId("knowledge-graph-container")).toHaveAttribute(
        "data-visible-node-count",
        "0"
      );
    });

    expect(observeMock).toHaveBeenCalled();

    const triggerResize = (width: number, height: number) => {
      act(() => {
        resizeCallback?.(
          [
            {
              target: screen.getByTestId("knowledge-graph-container"),
              contentRect: {
                width,
                height,
                top: 0,
                left: 0,
                bottom: height,
                right: width,
                x: 0,
                y: 0,
                toJSON: () => ({}),
              },
            } as unknown as ResizeObserverEntry,
          ],
          {} as ResizeObserver
        );
      });
    };

    const toggleBtn = screen.getByTestId("assistant-toggle-btn");
    const canvas = screen.getByTestId("knowledge-graph-canvas");

    expect(() => {
      triggerResize(1200, 600);
      fireEvent.click(toggleBtn); // Open
      triggerResize(812, 600);
      triggerResize(0, 0);
      const handle = screen.getByTestId("assistant-resize-handle");
      fireEvent.pointerDown(handle);
      triggerResize(700, 600);
      fireEvent.pointerUp(window);
      fireEvent.click(toggleBtn); // Close
      triggerResize(1200, 600);
    }).not.toThrow();

    const zoomVal = Number(canvas.getAttribute("data-camera-zoom"));
    const panXVal = Number(canvas.getAttribute("data-camera-pan-x"));
    const panYVal = Number(canvas.getAttribute("data-camera-pan-y"));
    expect(Number.isFinite(zoomVal)).toBe(true);
    expect(Number.isFinite(panXVal)).toBe(true);
    expect(Number.isFinite(panYVal)).toBe(true);
  });

  it("adjusts camera via ResizeObserver on assistant open/close, shifts pan during drag, auto-fits on drag-end, and preserves manual wheel zoom", async () => {
    window.history.pushState({}, "", "/graph");
    Object.defineProperty(window, "innerWidth", { writable: true, configurable: true, value: 1400 });

    vi.spyOn(libraryApi, "getLibraryGraph").mockResolvedValue({
      nodes: [
        {
          id: "doc-1",
          label: "Attention Is All You Need",
          type: "Paper",
          degree: 2,
          group: "paper",
          citation_count: 15,
        },
        {
          id: "doc-2",
          label: "BERT: Pre-training",
          type: "Paper",
          degree: 1,
          group: "paper",
          citation_count: 8,
        },
      ],
      edges: [
        {
          source: "doc-1",
          target: "doc-2",
          relation: "CITES",
          label: "cites",
          weight: 1.0,
        },
      ],
      communities: [],
      total_nodes: 2,
      total_edges: 1,
    });

    let resizeCallback: ResizeObserverCallback | null = null;
    class MockResizeObserver {
      constructor(cb: ResizeObserverCallback) {
        resizeCallback = cb;
      }
      observe = vi.fn();
      unobserve = vi.fn();
      disconnect = vi.fn();
    }
    globalThis.ResizeObserver = MockResizeObserver as unknown as typeof ResizeObserver;

    // Controlled rAF & performance.now for deterministic tween stepping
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

    const flushRafStep = (advanceMs: number) => {
      act(() => {
        fakeNow += advanceMs;
        const callbacks = Array.from(rafQueue.entries());
        rafQueue.clear();
        for (const [, cb] of callbacks) {
          cb(fakeNow);
        }
      });
    };

    renderWithProviders(<KnowledgeGraphWorkspaceView />);

    await waitFor(() => {
      expect(screen.getByTestId("knowledge-graph-container")).toHaveAttribute(
        "data-visible-node-count",
        "2"
      );
    });

    const container = screen.getByTestId("knowledge-graph-container");
    const canvas = screen.getByTestId("knowledge-graph-canvas");
    expect(container).toHaveAttribute("data-auto-fit-trigger", "false-380");

    const emitResize = (width: number, height: number) => {
      act(() => {
        resizeCallback?.(
          [
            {
              target: container,
              contentRect: {
                width,
                height,
                top: 0,
                left: 0,
                bottom: height,
                right: width,
                x: 0,
                y: 0,
                toJSON: () => ({}),
              },
            } as unknown as ResizeObserverEntry,
          ],
          {} as ResizeObserver
        );
      });
    };

    // 1. Establish baseline container size (1200 x 600)
    emitResize(1200, 600);

    // 2. Open AI Graph Assistant -> container narrows (1200 -> 500, |dw| > 24)
    const toggleBtn = screen.getByTestId("assistant-toggle-btn");
    fireEvent.click(toggleBtn);
    expect(container).toHaveAttribute("data-auto-fit-trigger", "true-380");

    emitResize(500, 600);
    flushRafStep(160);
    flushRafStep(200);

    const narrowedZoom = Number(canvas.getAttribute("data-camera-zoom"));
    const narrowedPanX = Number(canvas.getAttribute("data-camera-pan-x"));
    expect(Number.isFinite(narrowedZoom)).toBe(true);
    expect(Number.isFinite(narrowedPanX)).toBe(true);

    // 3. Close AI Graph Assistant -> container widens (500 -> 1200, |dw| > 24)
    fireEvent.click(toggleBtn);
    expect(container).toHaveAttribute("data-auto-fit-trigger", "false-380");

    emitResize(1200, 600);
    flushRafStep(160);
    flushRafStep(200);

    const widenedZoom = Number(canvas.getAttribute("data-camera-zoom"));
    const widenedPanX = Number(canvas.getAttribute("data-camera-pan-x"));
    expect(widenedZoom).toBeGreaterThanOrEqual(narrowedZoom);
    expect(widenedPanX).not.toBeCloseTo(narrowedPanX, 0);

    // 4. Re-open assistant and drag resize handle: pan shifts by dw/2 immediately, zoom stays unchanged during drag
    fireEvent.click(toggleBtn);
    emitResize(800, 600);
    flushRafStep(350);

    const beforeDragZoom = Number(canvas.getAttribute("data-camera-zoom"));
    const beforeDragPanX = Number(canvas.getAttribute("data-camera-pan-x"));

    const handle = screen.getByTestId("assistant-resize-handle");
    fireEvent.pointerDown(handle);

    // During drag, container shrinks by dw = -100 (800 -> 700)
    emitResize(700, 600);
    flushRafStep(16);

    const duringDragZoom = Number(canvas.getAttribute("data-camera-zoom"));
    const duringDragPanX = Number(canvas.getAttribute("data-camera-pan-x"));
    expect(duringDragZoom).toBeCloseTo(beforeDragZoom, 3);
    expect(duringDragPanX).toBeCloseTo(beforeDragPanX - 50, 0);

    // 5. Drag ends (true -> false) -> smooth auto-fit tween adjusts camera to final container size
    fireEvent.pointerUp(window);
    flushRafStep(350);

    const postDragZoom = Number(canvas.getAttribute("data-camera-zoom"));
    expect(Number.isFinite(postDragZoom)).toBe(true);

    // 6. Manual wheel zoom after container stabilizes is never overridden
    fireEvent.wheel(canvas, { deltaY: -120, clientX: 300, clientY: 300, ctrlKey: false });
    const manualZoom = Number(canvas.getAttribute("data-camera-zoom"));
    expect(manualZoom).not.toBeCloseTo(postDragZoom, 3);

    // Sub-threshold resize jitter (|dw| <= 24) does not override manual zoom
    emitResize(710, 600);
    flushRafStep(350);
    expect(Number(canvas.getAttribute("data-camera-zoom"))).toBeCloseTo(manualZoom, 3);
  });
});
