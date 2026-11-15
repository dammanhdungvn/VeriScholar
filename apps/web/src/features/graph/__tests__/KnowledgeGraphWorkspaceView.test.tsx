import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeAll } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import { KnowledgeGraphWorkspaceView } from "../components/KnowledgeGraphWorkspaceView";
import { libraryApi } from "@/features/library/api/libraryApi";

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
