import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";
import { describe, it, expect, vi, beforeAll } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import { WikiGraphWorkspaceView } from "../components/WikiGraphWorkspaceView";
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

describe("WikiGraphWorkspaceView Component", () => {
  it("renders Graph workspace with 2 primary modes (Knowledge Graph, Wiki Graph) and sub-tabs", async () => {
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

    vi.spyOn(libraryApi, "listWikiPages").mockResolvedValue([
      {
        id: "w-1",
        slug: "attention-mechanism",
        title: "Self-Attention Mechanism",
        page_type: "concept",
        markdown_content: "Scaled Dot-Product Attention equation: $\\text{Attention}(Q,K,V)$",
        yaml_metadata: {},
        wikilinks: ["transformer"],
        created_at: "2026-10-25T10:00:00Z",
        updated_at: "2026-10-25T10:00:00Z",
      },
      {
        id: "w-2",
        slug: "attention-is-all-you-need",
        title: "Attention Is All You Need",
        page_type: "paper",
        markdown_content: "Landmark paper introducing Transformer.",
        yaml_metadata: {},
        wikilinks: ["attention-mechanism"],
        created_at: "2026-10-25T10:00:00Z",
        updated_at: "2026-10-25T10:00:00Z",
      },
    ]);

    vi.spyOn(libraryApi, "getResearchGaps").mockResolvedValue({
      total_papers_analyzed: 5,
      identified_limitations: [{ limitation: "Quadratic memory bottleneck" }],
      unsolved_frontiers: [
        {
          domain: "Efficiency",
          bottleneck_description: "Linear attention without accuracy degradation",
          acknowledged_by: ["Attention Paper"],
        },
      ],
      recommended_directions: ["FlashAttention hardware alignment"],
      synthesized_matrix_markdown: "### Research Gaps Summary\n\n- Frontier 1",
    });

    renderWithProviders(<WikiGraphWorkspaceView />);

    expect(screen.getByTestId("wiki-graph-workspace")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Đồ thị Tri thức/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Bách khoa Wiki/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Trợ lý AI Đồ thị/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Hồ sơ Cụm học thuật ↗/i })).toBeInTheDocument();

    // Default: Graph Canvas is rendered
    expect(screen.getByTestId("knowledge-graph-canvas")).toBeInTheDocument();

    // Workspace Scope Pill shows Vietnamese default
    const scopePill = screen.getByTestId("folder-scope-pill");
    expect(scopePill).toHaveTextContent("Toàn bộ Thư viện");
    fireEvent.click(scopePill);
    expect(screen.getByText("Bao gồm thư mục con")).toBeInTheDocument();
    fireEvent.click(scopePill);

    // Switch to Wiki Graph mode
    const wikiTabBtn = screen.getByRole("button", { name: /Bách khoa Wiki/i });
    fireEvent.click(wikiTabBtn);

    // Category dropdown selector should be rendered with Vietnamese options
    const categorySelect = screen.getByTestId("wiki-category-select");
    expect(categorySelect).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getAllByText("Self-Attention Mechanism").length).toBeGreaterThanOrEqual(1);
      expect(screen.getAllByText("Attention Is All You Need").length).toBeGreaterThanOrEqual(1);
      expect(within(categorySelect).getByRole("option", { name: /Tất cả tài liệu \(2\)/i })).toBeInTheDocument();
      expect(within(categorySelect).getByRole("option", { name: /Bài báo khoa học \(1\)/i })).toBeInTheDocument();
      expect(within(categorySelect).getByRole("option", { name: /Công thức & Khái niệm \(1\)/i })).toBeInTheDocument();
      expect(within(categorySelect).getByRole("option", { name: /Khoảng trống Nghiên cứu/i })).toBeInTheDocument();
    });

    const sidebar = screen.getByRole("complementary", { name: /Danh sách trang wiki/i });
    const itemButtons = within(sidebar).getAllByRole("button");
    expect(itemButtons.length).toBe(2);

    // Decluttered list items: display clean title and badge, without raw [[slug]] text in visual view
    expect(within(itemButtons[0]).getByText("Self-Attention Mechanism")).toBeInTheDocument();
    expect(within(itemButtons[0]).getByText("concept")).toBeInTheDocument();
    expect(within(itemButtons[0]).queryByText("[[attention-mechanism]]")).not.toBeInTheDocument();
    expect(itemButtons[0]).toHaveAttribute("title", "[[attention-mechanism]]");

    expect(within(itemButtons[1]).getByText("Attention Is All You Need")).toBeInTheDocument();
    expect(within(itemButtons[1]).getByText("paper")).toBeInTheDocument();
    expect(within(itemButtons[1]).queryByText("[[attention-is-all-you-need]]")).not.toBeInTheDocument();
    expect(itemButtons[1]).toHaveAttribute("title", "[[attention-is-all-you-need]]");

    // Filter by Papers tab
    fireEvent.change(categorySelect, { target: { value: "paper" } });
    await waitFor(() => {
      expect(within(sidebar).getByText("Attention Is All You Need")).toBeInTheDocument();
      expect(within(sidebar).queryByText("Self-Attention Mechanism")).not.toBeInTheDocument();
    });

    // Filter by Formulas & Concepts tab
    fireEvent.change(categorySelect, { target: { value: "formula" } });

    await waitFor(() => {
      expect(within(sidebar).getByText("Self-Attention Mechanism")).toBeInTheDocument();
      expect(within(sidebar).queryByText("Attention Is All You Need")).not.toBeInTheDocument();
    });

    // Switch to Research Gaps sub-tab
    fireEvent.change(categorySelect, { target: { value: "gaps" } });

    await waitFor(() => {
      expect(screen.getByText(/Ma trận Khoảng trống Nghiên cứu/i)).toBeInTheDocument();
      expect(screen.getByText(/Điểm nghẽn Kỹ thuật & Chân trời Chưa giải quyết/i)).toBeInTheDocument();
      expect(screen.getByText(/5 bài báo đã phân tích/i)).toBeInTheDocument();
      expect(screen.getByText(/Thách thức & Điểm nghẽn Cốt tử/i)).toBeInTheDocument();
      expect(screen.getByText(/FlashAttention hardware alignment/i)).toBeInTheDocument();
    });
  });

  it("handles unwrapped wiki envelope { total, pages } without map error", async () => {
    vi.spyOn(libraryApi, "getLibraryGraph").mockResolvedValue({
      nodes: [],
      edges: [],
      communities: [],
      total_nodes: 0,
      total_edges: 0,
    });

    // Mock API returning raw envelope object { total, pages }
    vi.spyOn(libraryApi, "listWikiPages").mockResolvedValue({
      total: 1,
      pages: [
        {
          id: "w-envelope-1",
          slug: "envelope-concept",
          title: "Envelope Normalized Concept",
          page_type: "method",
          markdown_content: "Content tested successfully",
          yaml_metadata: {},
          wikilinks: [],
          created_at: "2026-10-25T10:00:00Z",
          updated_at: "2026-10-25T10:00:00Z",
        },
      ],
    } as any);

    renderWithProviders(<WikiGraphWorkspaceView />);

    // Switch to Wiki Graph mode
    const wikiTabBtn = screen.getByRole("button", { name: /Bách khoa Wiki/i });
    fireEvent.click(wikiTabBtn);

    await waitFor(() => {
      expect(screen.getAllByText("Envelope Normalized Concept").length).toBeGreaterThanOrEqual(1);
    });
  });

  it("renders empty state and allows compiling wiki pages", async () => {
    vi.spyOn(libraryApi, "getLibraryGraph").mockResolvedValue({
      nodes: [],
      edges: [],
      communities: [],
      total_nodes: 0,
      total_edges: 0,
    });
    vi.spyOn(libraryApi, "listWikiPages").mockResolvedValue([]);
    const compileSpy = vi.spyOn(libraryApi, "compileWikiPages").mockResolvedValue([]);

    renderWithProviders(<WikiGraphWorkspaceView />);

    const wikiTabBtn = screen.getByRole("button", { name: /Bách khoa Wiki/i });
    fireEvent.click(wikiTabBtn);

    await waitFor(() => {
      expect(screen.getByText(/Chưa có trang Wiki tri thức nào/i)).toBeInTheDocument();
    });

    const compileBtn = screen.getByRole("button", { name: /Biên soạn Wiki từ Thư viện/i });
    expect(compileBtn).toBeInTheDocument();
    fireEvent.click(compileBtn);

    expect(compileSpy).toHaveBeenCalledTimes(1);
  });

  it("fetches full wiki page detail when page is active", async () => {
    vi.spyOn(libraryApi, "getLibraryGraph").mockResolvedValue({
      nodes: [],
      edges: [],
      communities: [],
      total_nodes: 0,
      total_edges: 0,
    });
    vi.spyOn(libraryApi, "listWikiPages").mockResolvedValue([
      {
        id: "w-item-1",
        slug: "lora-adaptation",
        title: "LoRA Low-Rank Adaptation",
        page_type: "method",
        markdown_content: "Preview lead",
        yaml_metadata: {},
        wikilinks: ["transformer"],
        created_at: "2026-10-25T10:00:00Z",
        updated_at: "2026-10-25T10:00:00Z",
      },
    ]);
    const getWikiPageSpy = vi.spyOn(libraryApi, "getWikiPage").mockResolvedValue({
      id: "w-item-1",
      slug: "lora-adaptation",
      title: "LoRA Low-Rank Adaptation",
      page_type: "method",
      markdown_content: "Full mathematical formula: $W = W_0 + \\Delta W$",
      yaml_metadata: {},
      wikilinks: ["transformer"],
      created_at: "2026-10-25T10:00:00Z",
      updated_at: "2026-10-25T10:00:00Z",
    });

    renderWithProviders(<WikiGraphWorkspaceView />);

    const wikiTabBtn = screen.getByRole("button", { name: /Bách khoa Wiki/i });
    fireEvent.click(wikiTabBtn);

    await waitFor(() => {
      expect(getWikiPageSpy).toHaveBeenCalledWith("lora-adaptation");
    });
  });

  it("always shows 'Biên soạn Wiki từ Thư viện' button in toolbar even when wiki pages exist", async () => {
    vi.spyOn(libraryApi, "getLibraryGraph").mockResolvedValue({
      nodes: [],
      edges: [],
      communities: [],
      total_nodes: 0,
      total_edges: 0,
    });
    vi.spyOn(libraryApi, "listWikiPages").mockResolvedValue([
      {
        id: "w-item-1",
        slug: "lora-adaptation",
        title: "LoRA Low-Rank Adaptation",
        page_type: "method",
        markdown_content: "Preview lead",
        yaml_metadata: {},
        wikilinks: ["transformer"],
        created_at: "2026-10-25T10:00:00Z",
        updated_at: "2026-10-25T10:00:00Z",
      },
    ]);
    vi.spyOn(libraryApi, "getWikiPage").mockResolvedValue({
      id: "w-item-1",
      slug: "lora-adaptation",
      title: "LoRA Low-Rank Adaptation",
      page_type: "method",
      markdown_content: "Content",
      yaml_metadata: {},
      wikilinks: [],
      created_at: "2026-10-25T10:00:00Z",
      updated_at: "2026-10-25T10:00:00Z",
    });

    renderWithProviders(<WikiGraphWorkspaceView />);

    const wikiTabBtn = screen.getByRole("button", { name: /Bách khoa Wiki/i });
    fireEvent.click(wikiTabBtn);

    await waitFor(() => {
      expect(screen.getAllByText("LoRA Low-Rank Adaptation").length).toBeGreaterThanOrEqual(1);
    });

    // The toolbar button is visible and clickable even though wiki pages are already loaded
    const compileBtn = screen.getByTestId("compile-wiki-toolbar-btn");
    expect(compileBtn).toBeInTheDocument();
  });

  it("declutters wiki page list and filters out untitled pages with no real content", async () => {
    vi.spyOn(libraryApi, "getLibraryGraph").mockResolvedValue({
      nodes: [],
      edges: [],
      communities: [],
      total_nodes: 0,
      total_edges: 0,
    });

    vi.spyOn(libraryApi, "listWikiPages").mockResolvedValue([
      {
        id: "valid-1",
        slug: "valid-concept",
        title: "Valid Concept",
        page_type: "concept",
        markdown_content: "Real content here",
        yaml_metadata: {},
        wikilinks: [],
        created_at: "2026-10-25T10:00:00Z",
        updated_at: "2026-10-25T10:00:00Z",
      },
      {
        id: "junk-1",
        slug: "untitled-junk",
        title: "Untitled",
        page_type: "concept",
        markdown_content: "",
        summary: null,
        yaml_metadata: {},
        wikilinks: [],
        created_at: "2026-10-25T10:00:00Z",
        updated_at: "2026-10-25T10:00:00Z",
      },
      {
        id: "junk-2",
        slug: "nameless-junk",
        title: "   ",
        page_type: "paper",
        markdown_content: "   ",
        summary: "",
        yaml_metadata: {},
        wikilinks: [],
        created_at: "2026-10-25T10:00:00Z",
        updated_at: "2026-10-25T10:00:00Z",
      },
      {
        id: "valid-untitled",
        slug: "untitled-with-content",
        title: "Untitled",
        page_type: "formula",
        markdown_content: "Formula derivation content",
        summary: null,
        yaml_metadata: {},
        wikilinks: [],
        created_at: "2026-10-25T10:00:00Z",
        updated_at: "2026-10-25T10:00:00Z",
      },
    ]);

    renderWithProviders(<WikiGraphWorkspaceView />);

    const wikiTabBtn = screen.getByRole("button", { name: /Bách khoa Wiki/i });
    fireEvent.click(wikiTabBtn);

    const sidebar = await screen.findByRole("complementary", {
      name: /Danh sách trang wiki/i,
    });

    await waitFor(() => {
      expect(within(sidebar).getByText("Valid Concept")).toBeInTheDocument();
      expect(within(sidebar).getByText("Untitled")).toBeInTheDocument(); // valid-untitled has content
    });

    // Junk pages should be filtered out
    expect(within(sidebar).queryByText("untitled-junk")).not.toBeInTheDocument();
    expect(within(sidebar).queryByText("nameless-junk")).not.toBeInTheDocument();

    // Verify raw [[slug]] is not rendered in button text
    expect(within(sidebar).queryByText("[[valid-concept]]")).not.toBeInTheDocument();
    expect(within(sidebar).queryByText("[[untitled-with-content]]")).not.toBeInTheDocument();

    // Verify category counts reflect filtered valid items (2 valid items)
    const categorySelect = screen.getByTestId("wiki-category-select");
    expect(within(categorySelect).getByRole("option", { name: /Tất cả tài liệu \(2\)/i })).toBeInTheDocument();
  });

  it("renders PaperDeltaDrawer when a paper node is selected via focus param and opens cluster dossier in a new tab", async () => {
    const windowOpenSpy = vi.spyOn(window, "open").mockImplementation(() => null);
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

    renderWithProviders(<WikiGraphWorkspaceView />);

    // Verify 3-Second Technical Delta Drawer renders with Vietnamese labels
    expect(await screen.findByText(/Nền tảng kế thừa/i)).toBeInTheDocument();
    expect(screen.getByText(/Đột phá cốt lõi/i)).toBeInTheDocument();
    expect(screen.getByText(/Điểm nghẽn chưa giải quyết/i)).toBeInTheDocument();
    expect(screen.getByText(/Pure self-attention without recurrence/i)).toBeInTheDocument();

    // Click 'Mở Hồ sơ Cụm Tri thức ↗' inside PaperDeltaDrawer
    const synthBtn = screen.getByRole("button", { name: /Mở Hồ sơ Cụm Tri thức ↗/i });
    fireEvent.click(synthBtn);

    // Verify window.open was called with /graph/clusters/1 in a new tab
    expect(windowOpenSpy).toHaveBeenCalledWith("/graph/clusters/1", "_blank");
  });

  it("opens cluster dossier in a new tab via header toolbar button 'Hồ sơ Cụm học thuật ↗'", async () => {
    const windowOpenSpy = vi.spyOn(window, "open").mockImplementation(() => null);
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

    renderWithProviders(<WikiGraphWorkspaceView />);

    const dossierBtn = screen.getByTestId("cluster-dossier-toggle-btn");
    expect(dossierBtn).toBeInTheDocument();
    expect(dossierBtn).toHaveTextContent("Hồ sơ Cụm học thuật ↗");

    fireEvent.click(dossierBtn);

    expect(windowOpenSpy).toHaveBeenCalledWith("/graph/clusters/0", "_blank");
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

    renderWithProviders(<WikiGraphWorkspaceView onSelectDocument={onSelectDocMock} />);

    expect(await screen.findByText(/Nền tảng kế thừa/i)).toBeInTheDocument();

    // Verify onSelectDocument has NOT been invoked yet
    expect(onSelectDocMock).not.toHaveBeenCalled();

    // Click 'Đọc bài báo' button
    const openReaderBtn = screen.getByRole("button", { name: /Đọc bài báo/i });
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

    renderWithProviders(<WikiGraphWorkspaceView />);

    await waitFor(() => {
      // Paper delta drawer is open, assistant container should be collapsed automatically on <1600px
      expect(screen.queryByTestId("graph-assistant-container")).not.toBeInTheDocument();
      expect(screen.getByTestId("graph-assistant-fab")).toBeInTheDocument();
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

    renderWithProviders(<WikiGraphWorkspaceView />);

    await waitFor(() => {
      // Paper delta drawer is open, but on ultrawide (1920px), assistant container remains open
      expect(screen.getByTestId("graph-assistant-container")).toBeInTheDocument();
    });
  });

  it("renders toolbar header with height h-14 to match /search and global constraints", () => {
    window.history.pushState({}, "", "/graph");
    renderWithProviders(<WikiGraphWorkspaceView />);
    const header = document.querySelector("header");
    expect(header).toBeInTheDocument();
    expect(header?.className).toContain("h-14");
  });
});
