import { render, screen, waitFor, fireEvent, within } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { WikiKnowledgeBasePage } from "../components/WikiKnowledgeBasePage";
import { libraryApi } from "@/features/library/api/libraryApi";
import type { WikiPageItem } from "@/features/library/types";

vi.mock("@/features/library/api/libraryApi", () => ({
  libraryApi: {
    listWikiPages: vi.fn(),
    getWikiPage: vi.fn(),
    compileWikiPages: vi.fn(),
    getGraph: vi.fn().mockResolvedValue({ nodes: [], edges: [], communities: [] }),
  },
}));

const mockPages: WikiPageItem[] = [
  {
    slug: "attention-is-all-you-need",
    title: "Attention Is All You Need",
    page_type: "paper",
    summary: "Foundational architecture introducing self-attention mechanisms without recurrence.",
    wikilinks: ["transformer-xl", "bert-pretraining"],
    yaml_metadata: {
      publication_year: 2017,
      session_id: "sess-attn-1",
      prerequisite_slugs: ["seq2seq-attention"],
      derivative_slugs: ["bert-pretraining"],
      formulas: [{ name: "Scaled Dot-Product", slug: "scaled-dot-product-attention" }],
    },
    created_at: "2026-11-10T00:00:00Z",
    updated_at: "2026-11-10T00:00:00Z",
  },
  {
    slug: "bert-pretraining",
    title: "BERT: Pre-training of Deep Bidirectional Transformers",
    page_type: "paper",
    summary: "Bidirectional transformer representations.",
    wikilinks: ["attention-is-all-you-need"],
    yaml_metadata: {
      publication_year: 2018,
      document_id: "doc-bert-1",
      prerequisite_slugs: ["attention-is-all-you-need"],
      derivative_slugs: [],
      formulas: [],
    },
    created_at: "2026-11-10T00:00:00Z",
    updated_at: "2026-11-10T00:00:00Z",
  },
  {
    slug: "scaled-dot-product-attention",
    title: "Scaled Dot-Product Attention Formula",
    page_type: "formula",
    summary: "Mathematical formulation of scaled dot-product attention.",
    wikilinks: ["attention-is-all-you-need"],
    yaml_metadata: {
      prerequisite_slugs: [],
      derivative_slugs: [],
      formulas: [],
    },
    created_at: "2026-11-10T00:00:00Z",
    updated_at: "2026-11-10T00:00:00Z",
  },
  {
    slug: "transformer-clusters-synthesis",
    title: "Transformer Architectures Synthesis",
    page_type: "sota_matrix",
    summary: "Synthesis matrix of attention variations.",
    wikilinks: ["attention-is-all-you-need", "bert-pretraining"],
    yaml_metadata: {
      prerequisite_slugs: [],
      derivative_slugs: [],
      formulas: [],
    },
    created_at: "2026-11-10T00:00:00Z",
    updated_at: "2026-11-10T00:00:00Z",
  },
];

const mockDetailedPage: WikiPageItem = {
  ...mockPages[0],
  markdown_content: `# Attention Is All You Need

> **The 1-Minute Takeaway:** Transformers replace recurrence with multi-head self-attention, achieving SOTA on WMT 2014 English-to-German.

## 1. Context & The Broken Past
Recurrent models generate a sequence of hidden states, which inherently precludes parallelization.

## 2. Core Mechanism & Intuition
The scaled dot-product attention is defined as:
$$\\text{Attention}(Q, K, V) = \\text{softmax}\\left(\\frac{QK^T}{\\sqrt{d_k}}\\right)V$$

## 3. The Technical Delta: What Actually Changed
Self-attention connects all pairs of input tokens directly in $O(1)$ sequential operations.
`,
};

describe("WikiKnowledgeBasePage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders academic reading stage with breadcrumbs, TOC, metadata, and connected entities on cold-load with slug", async () => {
    vi.mocked(libraryApi.listWikiPages).mockResolvedValue(mockPages);
    vi.mocked(libraryApi.getWikiPage).mockResolvedValue(mockDetailedPage);

    render(
      <MemoryRouter initialEntries={["/wiki/attention-is-all-you-need"]}>
        <Routes>
          <Route path="/wiki/:slug" element={<WikiKnowledgeBasePage />} />
        </Routes>
      </MemoryRouter>
    );

    // Verify loading and then rendering
    await waitFor(() => {
      expect(screen.getByTestId("wiki-breadcrumb")).toBeInTheDocument();
      expect(screen.getByText(/The 1-Minute Takeaway:/i)).toBeInTheDocument();
      expect(screen.getAllByText(/Context & The Broken Past/i).length).toBeGreaterThan(0);
    });

    // Check breadcrumb
    expect(screen.getByTestId("wiki-breadcrumb")).toHaveTextContent(/Academic Wiki/i);
    expect(screen.getByTestId("wiki-breadcrumb")).toHaveTextContent(/Attention Is All You Need/i);

    // Check Right Context Rail TOC
    expect(screen.getByTestId("wiki-toc")).toBeInTheDocument();
    expect(screen.getByText(/Table of Contents/i)).toBeInTheDocument();
    const toc = screen.getByTestId("wiki-toc");
    expect(within(toc).getByText(/Context & The Broken Past/i)).toBeInTheDocument();
    expect(within(toc).getByText(/Core Mechanism & Intuition/i)).toBeInTheDocument();

    // Check MiniEgoGraph in right rail
    expect(screen.getByTestId("mini-ego-graph")).toBeInTheDocument();

    // Check connected entities grid
    expect(screen.getByTestId("wiki-connected-entities-grid")).toBeInTheDocument();
    expect(screen.getByText(/Derived Lineages & Adaptations/i)).toBeInTheDocument();
  });

  it("defaults to the first wiki page when navigating to /wiki with no slug", async () => {
    vi.mocked(libraryApi.listWikiPages).mockResolvedValue(mockPages);
    vi.mocked(libraryApi.getWikiPage).mockResolvedValue(mockDetailedPage);

    render(
      <MemoryRouter initialEntries={["/wiki"]}>
        <Routes>
          <Route path="/wiki" element={<WikiKnowledgeBasePage />} />
          <Route path="/wiki/:slug" element={<WikiKnowledgeBasePage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(libraryApi.listWikiPages).toHaveBeenCalled();
      expect(libraryApi.getWikiPage).toHaveBeenCalledWith("attention-is-all-you-need");
      expect(screen.getByTestId("article-title")).toHaveTextContent(/Attention Is All You Need/i);
    });
  });

  it("filters sidebar list by category tabs (All, Papers, Synthesis, Formulas)", async () => {
    vi.mocked(libraryApi.listWikiPages).mockResolvedValue(mockPages);
    vi.mocked(libraryApi.getWikiPage).mockResolvedValue(mockDetailedPage);

    render(
      <MemoryRouter initialEntries={["/wiki/attention-is-all-you-need"]}>
        <Routes>
          <Route path="/wiki/:slug" element={<WikiKnowledgeBasePage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByTestId("article-title")).toHaveTextContent(/Attention Is All You Need/i);
    });

    const sidebar = screen.getByTestId("wiki-sidebar");

    // Left sidebar category tabs
    const allTab = screen.getByRole("tab", { name: /^All/i });
    const papersTab = screen.getByRole("tab", { name: /^Papers/i });
    const synthesisTab = screen.getByRole("tab", { name: /^Synthesis/i });
    const formulasTab = screen.getByRole("tab", { name: /^Formulas/i });

    expect(allTab).toBeInTheDocument();
    expect(papersTab).toBeInTheDocument();
    expect(synthesisTab).toBeInTheDocument();
    expect(formulasTab).toBeInTheDocument();

    // Filter to Synthesis
    fireEvent.click(synthesisTab);
    expect(within(sidebar).getByText("Transformer Architectures Synthesis")).toBeInTheDocument();
    expect(within(sidebar).queryByText("Scaled Dot-Product Attention Formula")).not.toBeInTheDocument();

    // Filter to Formulas
    fireEvent.click(formulasTab);
    expect(within(sidebar).getByText("Scaled Dot-Product Attention Formula")).toBeInTheDocument();
    expect(within(sidebar).queryByText("Transformer Architectures Synthesis")).not.toBeInTheDocument();

    // Filter to Papers
    fireEvent.click(papersTab);
    expect(within(sidebar).getByText("Attention Is All You Need")).toBeInTheDocument();
    expect(within(sidebar).getByText("BERT: Pre-training of Deep Bidirectional Transformers")).toBeInTheDocument();
    expect(within(sidebar).queryByText("Scaled Dot-Product Attention Formula")).not.toBeInTheDocument();
  });

  it("filters sidebar list by search input", async () => {
    vi.mocked(libraryApi.listWikiPages).mockResolvedValue(mockPages);
    vi.mocked(libraryApi.getWikiPage).mockResolvedValue(mockDetailedPage);

    render(
      <MemoryRouter initialEntries={["/wiki/attention-is-all-you-need"]}>
        <Routes>
          <Route path="/wiki/:slug" element={<WikiKnowledgeBasePage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByPlaceholderText("Search scholarly wiki...")).toBeInTheDocument();
    });

    const sidebar = screen.getByTestId("wiki-sidebar");
    const searchInput = screen.getByPlaceholderText("Search scholarly wiki...");
    fireEvent.change(searchInput, { target: { value: "BERT" } });

    expect(within(sidebar).getByText("BERT: Pre-training of Deep Bidirectional Transformers")).toBeInTheDocument();
    expect(within(sidebar).queryByText("Scaled Dot-Product Attention Formula")).not.toBeInTheDocument();
  });

  it("triggers compileWikiPages when Compile Wiki button is clicked and displays loading state", async () => {
    vi.mocked(libraryApi.listWikiPages).mockResolvedValue(mockPages);
    vi.mocked(libraryApi.getWikiPage).mockResolvedValue(mockDetailedPage);
    vi.mocked(libraryApi.compileWikiPages).mockImplementation(
      () => new Promise((resolve) => setTimeout(() => resolve(mockPages), 50))
    );

    render(
      <MemoryRouter initialEntries={["/wiki/attention-is-all-you-need"]}>
        <Routes>
          <Route path="/wiki/:slug" element={<WikiKnowledgeBasePage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/Compile Wiki from Library/i)).toBeInTheDocument();
    });

    const compileBtn = screen.getByText(/Compile Wiki from Library/i);
    fireEvent.click(compileBtn);

    // Button should transition into loading state
    expect(screen.getByText(/Compiling Wiki/i)).toBeInTheDocument();

    await waitFor(() => {
      expect(libraryApi.compileWikiPages).toHaveBeenCalled();
    });
  });

  it("renders graceful empty state when library has no wiki pages", async () => {
    vi.mocked(libraryApi.listWikiPages).mockResolvedValue([]);

    render(
      <MemoryRouter initialEntries={["/wiki"]}>
        <Routes>
          <Route path="/wiki" element={<WikiKnowledgeBasePage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/No wiki articles compiled yet/i)).toBeInTheDocument();
      expect(screen.getByTestId("empty-compile-btn")).toBeInTheDocument();
    });
  });

  it("renders graceful not-found state when requested slug is invalid", async () => {
    vi.mocked(libraryApi.listWikiPages).mockResolvedValue(mockPages);
    vi.mocked(libraryApi.getWikiPage).mockRejectedValue(new Error("Not found"));

    render(
      <MemoryRouter initialEntries={["/wiki/non-existent-slug"]}>
        <Routes>
          <Route path="/wiki/:slug" element={<WikiKnowledgeBasePage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/Wiki article not found/i)).toBeInTheDocument();
      expect(screen.getByText(/Return to Knowledge Base/i)).toBeInTheDocument();
    });
  });
});
