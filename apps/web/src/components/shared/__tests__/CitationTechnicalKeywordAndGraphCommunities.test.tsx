import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi, beforeAll } from "vitest";
import { AcademicMarkdownRenderer } from "../AcademicMarkdownRenderer";
import { KnowledgeGraphCanvas } from "@/features/library/components/KnowledgeGraphCanvas";
import type { CitationBadgeData } from "@/types/dashboard";
import type { LibraryGraphResponseData } from "@/features/library/types";

beforeAll(() => {
  HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue({
    clearRect: vi.fn(),
    save: vi.fn(),
    restore: vi.fn(),
    beginPath: vi.fn(),
    arc: vi.fn(),
    fill: vi.fn(),
    stroke: vi.fn(),
    moveTo: vi.fn(),
    lineTo: vi.fn(),
    scale: vi.fn(),
    translate: vi.fn(),
    fillText: vi.fn(),
    getBoundingClientRect: vi.fn().mockReturnValue({ width: 800, height: 600 }),
  }) as unknown as typeof HTMLCanvasElement.prototype.getContext;
});

describe("English technical keyword citation pills & non-zero Graph communities", () => {
  it("replaces Vietnamese prose labels in [Cite:N|...] on English papers with standard English technical keywords instead of rendering 'Self-RAG · Suy luận thích ứng'", () => {
    const citations: CitationBadgeData[] = [
      {
        citation_id: "cit_4",
        document_id: "doc-selfrag",
        paper_id: "doc-selfrag",
        paper_title: "Self-RAG: Learning to Retrieve, Generate, and Critique through Self-Reflection",
        page: 2,
        concept_name: "Page 2",
        snippet:
          "Self-RAG trains an arbitrary LM to learn to reflect on its own generation process using Retrieval Tokens and Critique Tokens (ISREL, ISSUP, ISUSE) for Adaptive Inference.",
      },
      {
        citation_id: "cit_8",
        document_id: "doc-graphrag",
        paper_id: "doc-graphrag",
        paper_title: "From Local to Global: A Graph RAG Approach to Query-Focused Summarization",
        page: 5,
        concept_name: "3.2 Community Summaries",
        snippet: "Hierarchical Leiden community detection builds bottom-up Community Summaries.",
      },
    ];

    render(
      <AcademicMarkdownRenderer
        content="Self-RAG xử lý linh hoạt [Cite:4|Suy luận thích ứng] trong khi GraphRAG gom cụm [Cite:8|Tổng hợp toàn cục]."
        citations={citations}
        isMultiPaper={true}
        documentMetaById={{
          "doc-selfrag": { color: "#3b82f6", shortLabel: "Self-RAG" },
          "doc-graphrag": { color: "#10b981", shortLabel: "From Local" },
        }}
      />
    );

    const pills = screen.getAllByTestId("concept-pill");
    expect(pills).toHaveLength(2);
    // Must NOT contain Vietnamese prose labels on English papers
    expect(pills[0].textContent).not.toContain("Suy luận thích ứng");
    expect(pills[1].textContent).not.toContain("Tổng hợp toàn cục");
    // Pill 1 extracts technical keyword from snippet, Pill 2 uses English section concept_name
    expect(pills[0].textContent).toContain("Self-RAG");
    expect(pills[0].textContent).toMatch(/Retrieval Tokens|Critique Tokens|Adaptive Inference|Self-Reflection/);
    expect(pills[1].textContent).toContain("Community Summaries");
  });

  it("hides 0-paper orphan entity clusters in KnowledgeGraphCanvas 'All Communities' dropdown and sorts by paper_count descending", () => {
    const graphData: LibraryGraphResponseData = {
      total_nodes: 3,
      total_edges: 1,
      nodes: [
        {
          id: "p1",
          label: "LoRA Paper",
          type: "Paper",
          degree: 1,
          citation_count: 10,
          community_id: 2,
          group: "paper",
        },
        {
          id: "p2",
          label: "QLoRA Paper",
          type: "Paper",
          degree: 1,
          citation_count: 8,
          community_id: 2,
          group: "paper",
        },
        {
          id: "c1",
          label: "Orphan Concept",
          type: "Concept",
          degree: 0,
          citation_count: 0,
          community_id: 1,
          group: "concept",
        },
      ],
      edges: [],
      communities: [
        { id: 1, label: "Late interaction", paper_count: 0, node_ids: ["c1"] },
        { id: 3, label: "CQA-B", paper_count: 0, node_ids: [] },
        { id: 4, label: "Dense Retrieval", paper_count: 1, node_ids: ["p1"] },
        { id: 2, label: "Parameter-Efficient Fine-Tuning", paper_count: 5, node_ids: ["p1", "p2"] },
      ],
    };

    render(<KnowledgeGraphCanvas graphData={graphData} isLoading={false} />);

    // Only the 2 non-zero-paper communities should be shown (count = 2, NOT 4!)
    expect(screen.getByText("All Communities (2)")).toBeInTheDocument();
    expect(screen.queryByText(/Late interaction \(0 papers\)/i)).toBeNull();
    expect(screen.queryByText(/CQA-B \(0 papers\)/i)).toBeNull();

    const select = screen.getByRole("combobox", { name: /Filter by community/i });
    const options = Array.from(select.querySelectorAll("option")).map((o) => o.textContent);
    expect(options).toEqual([
      "All Communities (2)",
      "Parameter-Efficient Fine-Tuning (5 papers)",
      "Dense Retrieval (1 paper)",
    ]);
  });
});
