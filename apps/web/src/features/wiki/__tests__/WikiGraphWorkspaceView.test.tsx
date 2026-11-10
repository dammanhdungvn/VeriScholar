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
    expect(screen.getByRole("button", { name: /Knowledge Graph/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Wiki Graph/i })).toBeInTheDocument();

    // Default: Graph Canvas is rendered
    expect(screen.getByTestId("knowledge-graph-canvas")).toBeInTheDocument();

    // Switch to Wiki Graph mode
    const wikiTabBtn = screen.getByRole("button", { name: /Wiki Graph/i });
    fireEvent.click(wikiTabBtn);

    // Category dropdown selector should be rendered
    const categorySelect = screen.getByTestId("wiki-category-select");
    expect(categorySelect).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getAllByText("Self-Attention Mechanism").length).toBeGreaterThanOrEqual(1);
      expect(screen.getAllByText("Attention Is All You Need").length).toBeGreaterThanOrEqual(1);
      expect(within(categorySelect).getByRole("option", { name: /All Pages \(2\)/i })).toBeInTheDocument();
      expect(within(categorySelect).getByRole("option", { name: /Papers \(1\)/i })).toBeInTheDocument();
      expect(within(categorySelect).getByRole("option", { name: /Formulas & Concepts \(1\)/i })).toBeInTheDocument();
      expect(within(categorySelect).getByRole("option", { name: /Research Gaps/i })).toBeInTheDocument();
    });

    const sidebar = screen.getByRole("complementary", { name: /Wiki Pages List|Danh sách trang wiki/i });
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
      expect(screen.getByText(/Research Gaps Matrix|Ma trận khoảng trống nghiên cứu/i)).toBeInTheDocument();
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
    const wikiTabBtn = screen.getByRole("button", { name: /Wiki Graph/i });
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

    const wikiTabBtn = screen.getByRole("button", { name: /Wiki Graph/i });
    fireEvent.click(wikiTabBtn);

    await waitFor(() => {
      expect(screen.getByText(/No Knowledge Wiki Pages Yet|Chưa có trang Wiki tri thức nào/i)).toBeInTheDocument();
    });

    const compileBtn = screen.getByRole("button", { name: /Compile Wiki from Library|Biên soạn Wiki từ Thư viện/i });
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

    const wikiTabBtn = screen.getByRole("button", { name: /Wiki Graph/i });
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

    const wikiTabBtn = screen.getByRole("button", { name: /Wiki Graph/i });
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

    const wikiTabBtn = screen.getByRole("button", { name: /Wiki Graph/i });
    fireEvent.click(wikiTabBtn);

    const sidebar = await screen.findByRole("complementary", {
      name: /Wiki Pages List|Danh sách trang wiki/i,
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
    expect(within(categorySelect).getByRole("option", { name: /All Pages \(2\)/i })).toBeInTheDocument();
  });
});
