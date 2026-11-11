import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { FormulaDerivationView } from "../components/FormulaDerivationView";
import { useWikiGraphStore } from "../stores/useWikiGraphStore";
import type { WikiPageItem } from "@/features/library/types";

const mockFormulaWithLinks: WikiPageItem = {
  id: "f-1",
  slug: "scaled-dot-product-attention",
  title: "Scaled Dot-Product Attention",
  page_type: "formula",
  summary: "Core formula for Transformer attention mechanism.",
  markdown_content: "Mathematical details here.",
  yaml_metadata: {
    latex: "\\text{Attention}(Q, K, V) = \\text{softmax}\\left(\\frac{QK^T}{\\sqrt{d_k}}\\right)V",
    variables: {
      Q: "Queries matrix",
      K: "Keys matrix",
      V: "Values matrix",
    },
    complexity: "O(N^2 d)",
    prerequisite_slugs: ["bahdanau-attention"],
    derivative_slugs: ["multi-head-attention"],
    defined_in: ["attention-is-all-you-need"],
  },
  wikilinks: [],
  created_at: "2026-10-25T10:00:00Z",
  updated_at: "2026-10-25T10:00:00Z",
};

const mockFormulaOrphan: WikiPageItem = {
  id: "f-2",
  slug: "orphan-concept",
  title: "Independent Mathematical Axiom",
  page_type: "formula",
  summary: "A pure foundational concept without prior paper ties.",
  markdown_content: "Axiomatic content.",
  yaml_metadata: {
    latex: "e^{i\\pi} + 1 = 0",
    prerequisite_slugs: [],
    derivative_slugs: [],
    defined_in: [],
  },
  wikilinks: [],
  created_at: "2026-10-25T10:00:00Z",
  updated_at: "2026-10-25T10:00:00Z",
};

describe("FormulaDerivationView English Localization", () => {
  beforeEach(() => {
    useWikiGraphStore.getState().reset();
  });

  it("renders all sections in academic English with populated relations", () => {
    const handleSelectSlug = vi.fn();
    const handleOpenOnGraph = vi.fn();

    render(
      <FormulaDerivationView
        page={mockFormulaWithLinks}
        allPages={[mockFormulaWithLinks]}
        onSelectSlug={handleSelectSlug}
        onOpenOnGraph={handleOpenOnGraph}
      />
    );

    // Section headers and metadata in English
    expect(screen.getByText("Complexity: O(N^2 d)")).toBeInTheDocument();
    expect(screen.getByText("Open on Graph")).toBeInTheDocument();
    expect(screen.getByText("Ask AI to derive this formula")).toBeInTheDocument();
    expect(screen.getByText("Canonical Formulation")).toBeInTheDocument();
    expect(screen.getByText("Variable Glossary & Notation")).toBeInTheDocument();

    // 3 provenance columns
    expect(screen.getByText("Theoretical Prerequisites")).toBeInTheDocument();
    expect(screen.getByText("bahdanau-attention")).toBeInTheDocument();

    expect(screen.getByText("Derived Variants")).toBeInTheDocument();
    expect(screen.getByText("multi-head-attention")).toBeInTheDocument();

    expect(screen.getByText("Proposed in Paper")).toBeInTheDocument();
    expect(screen.getByText("attention-is-all-you-need")).toBeInTheDocument();

    // Clicking links triggers navigation
    fireEvent.click(screen.getByText("bahdanau-attention"));
    expect(handleSelectSlug).toHaveBeenCalledWith("bahdanau-attention");

    fireEvent.click(screen.getByRole("button", { name: /Open on Graph/i }));
    expect(handleOpenOnGraph).toHaveBeenCalledWith(mockFormulaWithLinks);
  });

  it("renders academic English fallback empty states for origin and orphan concepts", () => {
    render(
      <FormulaDerivationView
        page={mockFormulaOrphan}
        allPages={[mockFormulaOrphan]}
      />
    );

    expect(screen.getByText("Origin (No prerequisites required)")).toBeInTheDocument();
    expect(screen.getByText("No downstream derivations recorded yet")).toBeInTheDocument();
    expect(screen.getByText("Independent Mathematical Formulation")).toBeInTheDocument();
  });

  it("dispatches English prompt when clicking Ask AI button", () => {
    render(
      <FormulaDerivationView
        page={mockFormulaWithLinks}
        allPages={[mockFormulaWithLinks]}
      />
    );

    const askBtn = screen.getByRole("button", { name: /Ask AI to derive this formula/i });
    fireEvent.click(askBtn);

    const prompt = useWikiGraphStore.getState().pendingAssistantPrompt;
    expect(prompt).toBeTruthy();
    expect(prompt).toContain("Please provide a detailed step-by-step mathematical derivation");
    expect(prompt).toContain("Scaled Dot-Product Attention");
  });
});
