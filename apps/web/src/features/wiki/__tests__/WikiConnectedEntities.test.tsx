import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { WikiConnectedEntitiesGrid } from "../components/WikiConnectedEntitiesGrid";
import { WikiWikilinkPopover } from "../components/WikiWikilinkPopover";
import type { WikiPageItem } from "@/features/library/types";

describe("WikiConnectedEntitiesGrid", () => {
  const mockCurrentPage: WikiPageItem = {
    slug: "bert-pretraining",
    title: "BERT: Pre-training of Deep Bidirectional Transformers",
    page_type: "paper",
    wikilinks: ["attention-is-all-you-need", "roberta-optimization"],
    created_at: "2026-11-10T00:00:00Z",
    updated_at: "2026-11-10T00:00:00Z",
  };

  const mockAllPages: WikiPageItem[] = [
    mockCurrentPage,
    {
      slug: "attention-is-all-you-need",
      title: "Attention Is All You Need",
      page_type: "paper",
      summary: "Foundational architecture introducing self-attention mechanisms without recurrence.",
      wikilinks: [],
      yaml_metadata: { publication_year: 2017, session_id: "sess-attn-1" },
      created_at: "2026-11-10T00:00:00Z",
      updated_at: "2026-11-10T00:00:00Z",
    },
    {
      slug: "roberta-optimization",
      title: "RoBERTa: A Robustly Optimized BERT Pretraining Approach",
      page_type: "paper",
      summary: "Comprehensive replication and hyperparameter tuning for bidirectional transformers.",
      wikilinks: [],
      yaml_metadata: { publication_year: 2019, document_id: "doc-roberta-1" },
      created_at: "2026-11-10T00:00:00Z",
      updated_at: "2026-11-10T00:00:00Z",
    },
  ];

  it("renders structured cards for foundational and derived works instead of raw badges", () => {
    render(
      <MemoryRouter>
        <WikiConnectedEntitiesGrid
          currentPage={mockCurrentPage}
          allPages={mockAllPages}
        />
      </MemoryRouter>
    );

    expect(screen.getByText(/Foundational References/i)).toBeInTheDocument();
    expect(screen.getByText(/Attention Is All You Need/i)).toBeInTheDocument();
    expect(screen.getByText(/Derived Lineages & Adaptations/i)).toBeInTheDocument();
    expect(screen.getByText(/RoBERTa/i)).toBeInTheDocument();
    // Verify no raw orange bracket badges like [[attention-is-all-you-need]]
    expect(screen.queryByText(/\[\[attention-is-all-you-need\]\]/)).not.toBeInTheDocument();
  });

  it("renders publication year chip, category pill, 1-line snippet, and reading action", () => {
    render(
      <MemoryRouter>
        <WikiConnectedEntitiesGrid
          currentPage={mockCurrentPage}
          allPages={mockAllPages}
        />
      </MemoryRouter>
    );

    // Year chips
    expect(screen.getByText("2017")).toBeInTheDocument();
    expect(screen.getByText("2019")).toBeInTheDocument();

    // Category pills (uppercase paper)
    const categoryBadges = screen.getAllByText(/paper/i);
    expect(categoryBadges.length).toBeGreaterThan(0);

    // Snippet
    expect(
      screen.getByText(/Foundational architecture introducing self-attention/i)
    ).toBeInTheDocument();

    // Quick navigation / reading links
    const readingLinks = screen.getAllByRole("link", { name: /Read Paper/i });
    expect(readingLinks.length).toBe(2);
    expect(readingLinks[0]).toHaveAttribute("href", "/reading/sess-attn-1");
    expect(readingLinks[1]).toHaveAttribute("href", "/reading/doc-roberta-1");
  });

  it("invokes onSelectSlug when card is clicked or navigated", () => {
    const handleSelect = vi.fn();
    render(
      <MemoryRouter>
        <WikiConnectedEntitiesGrid
          currentPage={mockCurrentPage}
          allPages={mockAllPages}
          onSelectSlug={handleSelect}
        />
      </MemoryRouter>
    );

    const titleBtn = screen.getByText(/Attention Is All You Need/i);
    fireEvent.click(titleBtn);
    expect(handleSelect).toHaveBeenCalledWith("attention-is-all-you-need");
  });

  it("handles empty wikilinks gracefully", () => {
    const emptyPage: WikiPageItem = {
      ...mockCurrentPage,
      wikilinks: [],
    };

    const { container } = render(
      <MemoryRouter>
        <WikiConnectedEntitiesGrid
          currentPage={emptyPage}
          allPages={mockAllPages}
        />
      </MemoryRouter>
    );

    expect(screen.queryByText(/Foundational References/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Derived Lineages & Adaptations/i)).not.toBeInTheDocument();
    expect(container.firstChild).toBeNull();
  });
});

describe("WikiWikilinkPopover", () => {
  const targetPage: WikiPageItem = {
    slug: "attention-is-all-you-need",
    title: "Attention Is All You Need",
    page_type: "paper",
    summary: "Foundational architecture introducing self-attention mechanisms across NLP and vision domains.",
    wikilinks: [],
    yaml_metadata: { publication_year: 2017 },
    created_at: "2026-11-10T00:00:00Z",
    updated_at: "2026-11-10T00:00:00Z",
  };

  it("renders trigger and displays 3-second summary popover on hover", () => {
    render(
      <MemoryRouter>
        <WikiWikilinkPopover slug="attention-is-all-you-need" targetPage={targetPage}>
          <span data-testid="custom-trigger">[[attention-is-all-you-need]]</span>
        </WikiWikilinkPopover>
      </MemoryRouter>
    );

    const trigger = screen.getByTestId("custom-trigger");
    expect(trigger).toBeInTheDocument();

    // Before hover, popover is not visible
    expect(screen.queryByTestId("wikilink-popover")).not.toBeInTheDocument();

    // Hover trigger
    fireEvent.mouseEnter(trigger);

    const popover = screen.getByTestId("wikilink-popover");
    expect(popover).toBeInTheDocument();
    expect(popover).toHaveTextContent("Attention Is All You Need");
    expect(popover).toHaveTextContent("paper");
    expect(popover).toHaveTextContent("2017");
    expect(popover).toHaveTextContent(/Foundational architecture introducing self-attention/i);

    // Quick navigation link
    const wikiLink = screen.getByRole("link", { name: /Open Wiki/i });
    expect(wikiLink).toHaveAttribute("href", "/wiki/attention-is-all-you-need");

    // Mouse leave hides popover
    fireEvent.mouseLeave(trigger);
    expect(screen.queryByTestId("wikilink-popover")).not.toBeInTheDocument();
  });

  it("resolves target page from allPages if targetPage prop is omitted", () => {
    const allPages = [targetPage];
    render(
      <MemoryRouter>
        <WikiWikilinkPopover slug="attention-is-all-you-need" allPages={allPages} />
      </MemoryRouter>
    );

    const trigger = screen.getByRole("button");
    expect(trigger).toBeInTheDocument();

    fireEvent.mouseEnter(trigger);
    expect(screen.getByTestId("wikilink-popover")).toHaveTextContent("Attention Is All You Need");
  });
});
