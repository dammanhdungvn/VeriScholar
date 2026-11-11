import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { PaperLineageDossier } from "../components/PaperLineageDossier";
import { FormulaDerivationView } from "../components/FormulaDerivationView";
import { useWikiGraphStore } from "../stores/useWikiGraphStore";
import type { WikiPageItem } from "@/features/library/types";

const mockPaperPage: WikiPageItem = {
  id: "w-paper-1",
  slug: "attention-is-all-you-need",
  title: "Attention Is All You Need",
  page_type: "paper",
  markdown_content: "# Attention Is All You Need\n\nFull text notes.",
  summary: "Đặt nền móng cho Transformer.",
  yaml_metadata: {
    authors: ["Ashish Vaswani", "Noam Shazeer", "Niki Parmar"],
    year: 2017,
    doi: "10.48550/arXiv.1706.03762",
    citations_count: 120000,
    complexity: "O(N^2)",
    breakthrough: "Loại bỏ hồi quy RNN và tích chập bằng self-attention toàn cục",
    limitation: "Độ phức tạp bộ nhớ bậc hai theo chiều dài chuỗi",
    prerequisite_slugs: ["bahdanau-attention"],
    derivative_slugs: ["bert", "gpt-3"],
    formulas: [
      {
        name: "Scaled Dot-Product Attention Formula",
        latex: "\\text{Attention}(Q, K, V) = \\text{softmax}\\left(\\frac{QK^T}{\\sqrt{d_k}}\\right)V",
        variables: {
          Q: "Ma trận truy vấn",
          K: "Ma trận khóa",
          V: "Ma trận giá trị",
          d_k: "Kích thước vector chiều không gian khóa",
        },
        prerequisite_slug: "bahdanau-attention",
        prerequisite_title: "Bahdanau Attention",
      },
    ],
    benchmarks: [
      {
        dataset: "WMT 2014 En-De",
        metric: "BLEU",
        value: 28.4,
      },
      {
        dataset: "WMT 2014 En-Fr",
        metric: "BLEU",
        value: 41.8,
      },
    ],
  },
  wikilinks: ["bahdanau-attention", "bert", "gpt-3"],
  created_at: "2026-10-25T10:00:00Z",
  updated_at: "2026-10-25T10:00:00Z",
};

const mockComparePaper: WikiPageItem = {
  id: "w-paper-2",
  slug: "bert",
  title: "BERT: Pre-training of Deep Bidirectional Transformers",
  page_type: "paper",
  markdown_content: "# BERT\n\nFull text notes.",
  summary: "Pre-trained bidirectional representations.",
  yaml_metadata: {
    authors: ["Jacob Devlin", "Ming-Wei Chang"],
    year: 2018,
    complexity: "O(N^2)",
    breakthrough: "Mô hình ngôn ngữ hai chiều có điều kiện sâu",
    limitation: "Chi phí tiền huấn luyện cực lớn",
    formulas: [
      {
        name: "Masked Language Model Objective",
        latex: "\\mathcal{L}_{\\text{MLM}}(\\theta) = -\\sum_{i \\in M} \\log P(x_i | \\tilde{x}; \\theta)",
      },
    ],
    benchmarks: [
      {
        dataset: "GLUE Benchmark",
        metric: "Average Score",
        value: 80.5,
      },
    ],
  },
  wikilinks: ["attention-is-all-you-need"],
  created_at: "2026-10-25T10:00:00Z",
  updated_at: "2026-10-25T10:00:00Z",
};

const mockFormulaPage: WikiPageItem = {
  id: "w-formula-1",
  slug: "scaled-dot-product-attention",
  title: "Scaled Dot-Product Attention",
  page_type: "formula",
  markdown_content: "# Scaled Dot-Product Attention\n\nDerivation text.",
  summary: "Cơ chế chú ý tích vô hướng thu phóng.",
  yaml_metadata: {
    latex: "\\text{Attention}(Q, K, V) = \\text{softmax}\\left(\\frac{QK^T}{\\sqrt{d_k}}\\right)V",
    variables: {
      Q: "Ma trận truy vấn",
      K: "Ma trận khóa",
      V: "Ma trận giá trị",
      d_k: "Kích thước khóa",
    },
    prerequisite_slugs: ["bahdanau-attention"],
    derivative_slugs: ["multi-head-attention"],
    defined_in: ["attention-is-all-you-need"],
  },
  wikilinks: ["bahdanau-attention", "multi-head-attention"],
  created_at: "2026-10-25T10:00:00Z",
  updated_at: "2026-10-25T10:00:00Z",
};

describe("PaperLineageDossier & FormulaDerivationView", () => {
  beforeEach(() => {
    useWikiGraphStore.getState().reset();
  });

  it("Evolution Ribbon renders clean academic breadcrumb flow and clicking invokes onSelectSlug", () => {
    const handleSelectSlug = vi.fn();
    render(
      <PaperLineageDossier
        page={mockPaperPage}
        allPages={[mockPaperPage, mockComparePaper]}
        onSelectSlug={handleSelectSlug}
      />
    );

    // Evolution ribbon renders prerequisite, current paper, and derivatives with zero jargon
    const ribbon = screen.getByTestId("evolution-ribbon");
    expect(ribbon).toBeInTheDocument();
    expect(screen.queryByText(/KNOWLEDGE EVOLUTION LINEAGE/i)).not.toBeInTheDocument();
    expect(ribbon).toHaveTextContent("Kế thừa từ");
    expect(ribbon).toHaveTextContent("bahdanau-attention");
    expect(ribbon).toHaveTextContent("Bài viết trọng tâm");
    expect(ribbon).toHaveTextContent("Attention Is All You Need");
    expect(ribbon).toHaveTextContent("Công trình phát triển tiếp");
    expect(ribbon).toHaveTextContent(/bert/i);
    expect(ribbon).toHaveTextContent("gpt-3");

    // Click on derivative badge inside ribbon
    const bertBadge = screen.getByRole("button", { name: /bert/i });
    fireEvent.click(bertBadge);
    expect(handleSelectSlug).toHaveBeenCalledWith("bert");
  });

  it("renders breakthrough callout with 'Điểm Đột Phá Nổi Bật' and no legacy jargon", () => {
    render(
      <PaperLineageDossier
        page={mockPaperPage}
        allPages={[mockPaperPage, mockComparePaper]}
      />
    );

    expect(screen.queryByText(/Key Insights/i)).not.toBeInTheDocument();
    expect(screen.getByText("Điểm Đột Phá Nổi Bật")).toBeInTheDocument();
    expect(
      screen.getByText("Loại bỏ hồi quy RNN và tích chập bằng self-attention toàn cục")
    ).toBeInTheDocument();
  });

  it("Interactive Formula Stepper renders KaTeX formula, variable glossary, and dispatches prompt to AI", () => {
    render(
      <PaperLineageDossier
        page={mockPaperPage}
        allPages={[mockPaperPage, mockComparePaper]}
      />
    );

    // Formula stepper
    expect(screen.getByText("Scaled Dot-Product Attention Formula")).toBeInTheDocument();
    // Variable glossary items
    expect(screen.getAllByText("Q").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("Ma trận truy vấn")).toBeInTheDocument();
    expect(screen.getAllByText("K").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("d_k").length).toBeGreaterThanOrEqual(1);

    // Benchmarks table
    expect(screen.getByText("WMT 2014 En-De")).toBeInTheDocument();
    expect(screen.getByText("28.4")).toBeInTheDocument();

    // Action button to ask AI
    const askAiBtn = screen.getByRole("button", {
      name: /Ask AI About Prerequisite|Hỏi AI giải thích bước tiền đề/i,
    });
    expect(askAiBtn).toBeInTheDocument();
    fireEvent.click(askAiBtn);

    const pendingPrompt = useWikiGraphStore.getState().pendingAssistantPrompt;
    expect(pendingPrompt).toBeTruthy();
    expect(pendingPrompt).toContain("Scaled Dot-Product Attention Formula");
  });

  it("MiniEgoGraph starts collapsed, displays Vietnamese labels, and toggles SVG mini-graph", () => {
    const handleOpenOnGraph = vi.fn();
    render(
      <PaperLineageDossier
        page={mockPaperPage}
        allPages={[mockPaperPage, mockComparePaper]}
        onOpenOnGraph={handleOpenOnGraph}
      />
    );

    // No developer jargon
    expect(screen.queryByText(/1-Hop Ego Graph/i)).not.toBeInTheDocument();
    expect(screen.getByText("Mạng Lưới Liên Kết Nhanh")).toBeInTheDocument();
    expect(screen.getByText(/\(1 tiền đề · 2 kế thừa · 1 công thức\)/i)).toBeInTheDocument();

    // Action button to view on graph
    const viewGraphBtns = screen.getAllByRole("button", { name: /Xem trên Đồ thị/i });
    expect(viewGraphBtns.length).toBeGreaterThanOrEqual(1);

    // Initial button text is "Mở rộng mạng lưới"
    expect(screen.queryByText(/Expand 1-Hop Graph/i)).not.toBeInTheDocument();
    const toggleBtn = screen.getByRole("button", { name: /Mở rộng mạng lưới/i });
    expect(toggleBtn).toBeInTheDocument();
    expect(screen.queryByTestId("mini-ego-graph-svg")).not.toBeInTheDocument();

    // Toggle open
    fireEvent.click(toggleBtn);
    expect(screen.getByTestId("mini-ego-graph-svg")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Thu gọn mạng lưới/i })).toBeInTheDocument();
    expect(screen.queryByText(/Collapse 1-Hop Graph/i)).not.toBeInTheDocument();
  });

  it("handles empty prerequisites and successors gracefully with minimal indicators and collapsed ego graph", () => {
    const emptyPaper: WikiPageItem = {
      ...mockPaperPage,
      id: "w-empty-1",
      slug: "isolated-paper",
      title: "Isolated Paper",
      yaml_metadata: {
        authors: ["Test Author"],
        year: 2024,
        prerequisite_slugs: [],
        derivative_slugs: [],
        formulas: [],
      },
    };

    render(
      <PaperLineageDossier
        page={emptyPaper}
        allPages={[emptyPaper]}
      />
    );

    const ribbon = screen.getByTestId("evolution-ribbon");
    expect(ribbon).toHaveTextContent("Gốc nghiên cứu");
    expect(ribbon).toHaveTextContent("Chưa có công trình kế thừa");

    // Ego graph displays 0 counts and starts collapsed
    expect(screen.getByText(/\(0 tiền đề · 0 kế thừa · 0 công thức\)/i)).toBeInTheDocument();
    expect(screen.queryByTestId("mini-ego-graph-svg")).not.toBeInTheDocument();
  });

  it("clicking 'Đối chiếu Bài báo' opens PaperComparisonModal rendering side-by-side comparison", () => {
    render(
      <PaperLineageDossier
        page={mockPaperPage}
        allPages={[mockPaperPage, mockComparePaper]}
      />
    );

    const compareBtn = screen.getByRole("button", { name: /Đối chiếu Bài báo|Compare Paper|So sánh trực tiếp/i });
    expect(compareBtn).toBeInTheDocument();
    fireEvent.click(compareBtn);

    // Modal dialog is opened
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByText(/Paper Comparison & Cross-Analysis/i)).toBeInTheDocument();
    expect(screen.getAllByRole("heading", { name: /Computational Complexity/i }).length).toBe(2);
    expect(screen.getAllByRole("heading", { name: /Breakthroughs/i }).length).toBe(2);
    expect(screen.getAllByRole("heading", { name: /Limitations/i }).length).toBe(2);
  });

  it("FormulaDerivationView renders KaTeX equation hero + prerequisite chain + downstream adaptations", () => {
    render(
      <FormulaDerivationView
        page={mockFormulaPage}
        allPages={[mockFormulaPage, mockPaperPage]}
      />
    );

    expect(screen.getAllByText("Scaled Dot-Product Attention").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Theoretical Prerequisites/i)).toBeInTheDocument();
    expect(screen.getByText(/bahdanau-attention/i)).toBeInTheDocument();
    expect(screen.getByText(/Derived Variants/i)).toBeInTheDocument();
    expect(screen.getByText(/multi-head-attention/i)).toBeInTheDocument();

    // Ask AI derivation button
    const askDerivBtn = screen.getByRole("button", {
      name: /Ask AI to derive this formula/i,
    });
    expect(askDerivBtn).toBeInTheDocument();
    fireEvent.click(askDerivBtn);

    const pendingPrompt = useWikiGraphStore.getState().pendingAssistantPrompt;
    expect(pendingPrompt).toBeTruthy();
    expect(pendingPrompt).toContain("Scaled Dot-Product Attention");
  });
});
