import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { PaperComparisonModal } from "../components/PaperComparisonModal";
import type { WikiPageItem } from "@/features/library/types";

const basePaper: WikiPageItem = {
  id: "paper-1",
  slug: "transformer-paper",
  title: "Attention Is All You Need",
  page_type: "paper",
  markdown_content: "Paper content",
  wikilinks: [],
  yaml_metadata: {
    authors: ["Vaswani et al."],
    year: 2017,
    formulas: [
      {
        latex: "\\text{Attention}(Q, K, V) = \\text{softmax}\\left(\\frac{QK^T}{\\sqrt{d_k}}\\right)V",
      },
    ],
    complexity: "O(N^2)",
    breakthrough: "Self-attention mechanism replaces recurrent layers entirely",
    limitation: "High memory consumption for long sequences",
    benchmarks: [
      { dataset: "WMT 2014 En-De", metric: "BLEU", value: 28.4 },
    ],
  },
  created_at: "2026-10-25T10:00:00Z",
  updated_at: "2026-10-25T10:00:00Z",
};

const comparePaper: WikiPageItem = {
  id: "paper-2",
  slug: "bert-paper",
  title: "BERT: Pre-training of Deep Bidirectional Transformers",
  page_type: "paper",
  markdown_content: "BERT content",
  wikilinks: [],
  yaml_metadata: {
    authors: ["Devlin et al."],
    year: 2018,
    formulas: [
      {
        latex: "\\mathcal{L}_{\\text{MLM}}(\\theta)",
      },
    ],
    complexity: "O(N^2)",
    breakthrough: "Bidirectional context pretraining using masked language modeling",
    limitation: "Massive compute resources required for pretraining",
    benchmarks: [
      { dataset: "GLUE", metric: "Avg", value: 80.5, unit: "pts" },
    ],
  },
  created_at: "2026-10-25T10:00:00Z",
  updated_at: "2026-10-25T10:00:00Z",
};

const sparsePaper: WikiPageItem = {
  id: "paper-3",
  slug: "sparse-paper",
  title: "Minimalist Research Paper",
  page_type: "paper",
  markdown_content: "",
  wikilinks: [],
  yaml_metadata: {},
  created_at: "2026-10-25T10:00:00Z",
  updated_at: "2026-10-25T10:00:00Z",
};

describe("PaperComparisonModal English Localization", () => {
  it("renders comparison dialog with academic English headings and labels", () => {
    const handleClose = vi.fn();
    const handleSelectSlug = vi.fn();

    render(
      <PaperComparisonModal
        isOpen={true}
        onClose={handleClose}
        basePaper={basePaper}
        allPages={[basePaper, comparePaper]}
        onSelectSlug={handleSelectSlug}
      />
    );

    // Modal Title & Subtitle in English
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByText("Paper Comparison & Cross-Analysis")).toBeInTheDocument();
    expect(
      screen.getByText(
        "Direct comparative analysis of mathematical formulations, computational complexity, and breakthroughs"
      )
    ).toBeInTheDocument();

    // Close button accessibility
    const closeBtn = screen.getByRole("button", { name: "Close" });
    expect(closeBtn).toBeInTheDocument();

    // Paper selector row labels
    expect(screen.getByText("Current Paper:")).toBeInTheDocument();
    expect(screen.getByText("Compare with:")).toBeInTheDocument();

    // Section headings (in both columns)
    expect(screen.getAllByRole("heading", { name: "Core Formulation" }).length).toBe(2);
    expect(screen.getAllByRole("heading", { name: "Computational Complexity" }).length).toBe(2);
    expect(screen.getAllByRole("heading", { name: "Breakthroughs" }).length).toBe(2);
    expect(screen.getAllByRole("heading", { name: "Limitations" }).length).toBe(2);
    expect(screen.getAllByRole("heading", { name: "Empirical Benchmarks" }).length).toBe(2);

    // Open Wiki button
    const openWikiBtn = screen.getByRole("button", { name: /Open Wiki/i });
    expect(openWikiBtn).toBeInTheDocument();
    fireEvent.click(openWikiBtn);
    expect(handleSelectSlug).toHaveBeenCalledWith("bert-paper");
    expect(handleClose).toHaveBeenCalled();
  });

  it("handles Escape key to close modal", () => {
    const handleClose = vi.fn();

    render(
      <PaperComparisonModal
        isOpen={true}
        onClose={handleClose}
        basePaper={basePaper}
        allPages={[basePaper, comparePaper]}
      />
    );

    fireEvent.keyDown(window, { key: "Escape" });
    expect(handleClose).toHaveBeenCalledTimes(1);
  });

  it("renders academic English fallbacks when metadata fields are missing", () => {
    render(
      <PaperComparisonModal
        isOpen={true}
        onClose={vi.fn()}
        basePaper={sparsePaper}
        allPages={[sparsePaper, sparsePaper]}
      />
    );

    // Complexity fallback
    expect(screen.getByText("Unspecified")).toBeInTheDocument();
    // Formula fallback
    expect(screen.getByText("No formal mathematical formulation")).toBeInTheDocument();
    // Breakthrough fallback
    expect(screen.getByText("Primary Academic Breakthrough")).toBeInTheDocument();
    // Limitation fallback
    expect(screen.getByText("No documented limitations")).toBeInTheDocument();
    // Benchmark fallback
    expect(screen.getByText("No benchmarks recorded")).toBeInTheDocument();
  });

  it("renders 'No comparable papers found.' when candidate list is empty", () => {
    render(
      <PaperComparisonModal
        isOpen={true}
        onClose={vi.fn()}
        basePaper={basePaper}
        allPages={[basePaper]} // Only basePaper in allPages, so candidates = []
      />
    );

    expect(screen.getByText("No comparable papers found.")).toBeInTheDocument();
  });
});
