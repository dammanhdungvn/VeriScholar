import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { AcademicMarkdownRenderer } from "../AcademicMarkdownRenderer";

describe("AcademicMarkdownRenderer semantic citation pills", () => {
  const singleDocCitations = [
    { citation_id: "cit_1", document_id: "doc-1", paper_title: "Attention Is All You Need", page_number: 1, concept_name: "Page 1", snippet: "We propose Transformer..." },
    { citation_id: "cit_2", document_id: "doc-1", paper_title: "Attention Is All You Need", page_number: 8, concept_name: "Page 8", snippet: "28.4 BLEU..." },
  ];

  it("renders [Cite:1|Core Idea] without outer square brackets and invokes onCitationClick with cit_1", () => {
    const onClick = vi.fn();
    render(
      <AcademicMarkdownRenderer
        content="Transformer drops recurrence [Cite:1|Core Idea]."
        citations={singleDocCitations}
        onCitationClick={onClick}
      />
    );
    const pill = screen.getByRole("button", { name: /Core Idea/i });
    expect(pill.textContent).not.toContain("[");
    expect(pill.textContent).not.toContain("Attention Is All You Need");
    fireEvent.click(pill);
    expect(onClick).toHaveBeenCalledWith(expect.objectContaining({ citation_id: "cit_1" }), "cit_1");
  });

  it("collapses consecutive duplicate pills referencing the same citation or (page_number, normalized_label)", () => {
    render(
      <AcademicMarkdownRenderer
        content="Parallel training [Cite:1|Core Idea] [Cite:1|Core Idea] [Cite:2|Translation Results]."
        citations={singleDocCitations}
      />
    );
    expect(screen.getAllByRole("button", { name: /Core Idea/i })).toHaveLength(1);
    expect(screen.getAllByRole("button", { name: /Translation Results/i })).toHaveLength(1);
  });

  it("leaves ungrounded numeric [Cite:99|Fake] as plain text and preserves inline math brackets $A[i,j]$", () => {
    const { container } = render(
      <AcademicMarkdownRenderer
        content="Matrix $A[i,j]$ with bad tag [Cite:99|Fake]."
        citations={singleDocCitations}
      />
    );
    expect(screen.queryByRole("button", { name: /Fake/i })).toBeNull();
    expect(container.textContent).toContain("[Cite:99|Fake]");
  });

  it("prepends compact paper prefix only when citations span >= 2 distinct documents", () => {
    const multiDocCitations = [
      ...singleDocCitations,
      { citation_id: "cit_3", document_id: "doc-2", paper_title: "BERT: Pre-training", page_number: 2, concept_name: "MLM", snippet: "Masked LM..." },
    ];
    render(
      <AcademicMarkdownRenderer
        content="Compare [Cite:1|Core Idea] vs [Cite:3|Masked LM]."
        citations={multiDocCitations}
      />
    );
    expect(screen.getByRole("button", { name: /Attention.*Core Idea/i })).toBeTruthy();
    expect(screen.getByRole("button", { name: /BERT.*Masked LM/i })).toBeTruthy();
  });

  it("does not collapse consecutive pills from different documents even with identical page_number and label", () => {
    const multiDocSamePageCitations = [
      {
        citation_id: "cit_1",
        document_id: "doc-1",
        paper_title: "Attention Is All You Need",
        page_number: 1,
        concept_name: "Core Idea",
        snippet: "Transformer drops recurrence...",
      },
      {
        citation_id: "cit_2",
        document_id: "doc-2",
        paper_title: "BERT: Pre-training",
        page_number: 1,
        concept_name: "Core Idea",
        snippet: "Bidirectional Transformer encoder...",
      },
    ];

    render(
      <AcademicMarkdownRenderer
        content="Compare [Cite:1|Core Idea] [Cite:2|Core Idea]."
        citations={multiDocSamePageCitations}
      />
    );

    const pills = screen.getAllByTestId("concept-pill");
    expect(pills).toHaveLength(2);
    expect(screen.getByRole("button", { name: "Attention · Core Idea" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "BERT · Core Idea" })).toBeTruthy();
  });

  it("falls back to ShortTitle without Page N on pill surface when historical concept_name equals paper_title", () => {
    const historicalMultiDocCitations = [
      {
        citation_id: "cit_1",
        document_id: "doc-1",
        paper_title: "Attention Is All You Need",
        page_number: 4,
        concept_name: "Attention Is All You Need",
        snippet: "Scaled dot-product attention...",
      },
      {
        citation_id: "cit_2",
        document_id: "doc-2",
        paper_title: "BERT: Pre-training",
        page_number: 2,
        concept_name: "MLM",
        snippet: "Masked language model...",
      },
    ];

    render(
      <AcademicMarkdownRenderer
        content="See [Cite:1] and [Cite:2]."
        citations={historicalMultiDocCitations}
      />
    );

    const firstPill = screen.getByRole("button", { name: "Attention" });
    expect(firstPill).toBeTruthy();
    expect(firstPill.textContent).toContain("Attention");
    expect(firstPill.textContent).not.toContain("Page 4");
    expect(firstPill.textContent).not.toContain("Attention Is All You Need");

    fireEvent.mouseEnter(firstPill);
    expect(screen.getByTestId("popover-page-badge").textContent).toBe("Page 4");
  });

  it("renders tab-synced color dots with documentMetaById, strips Page N labels, and never duplicates paper prefix", () => {
    const docMeta = {
      "doc-1": { color: "#cc785c", shortLabel: "Attention" },
      "doc-2": { color: "#6366f1", shortLabel: "BERT" },
    };
    const multiDocCitations = [
      {
        citation_id: "cit_1",
        document_id: "doc-1",
        paper_title: "Attention Is All You Need",
        page_number: 3,
        concept_name: "Core Idea",
        snippet: "Scaled dot-product...",
      },
      {
        citation_id: "cit_2",
        document_id: "doc-2",
        paper_title: "BERT: Pre-training",
        page_number: 4,
        concept_name: "Page 4",
        snippet: "Masked LM pre-training...",
      },
    ];

    render(
      <AcademicMarkdownRenderer
        content="Compare [Cite:1|Core Idea] and [Cite:2] and [Cite:2|BERT]."
        citations={multiDocCitations}
        documentMetaById={docMeta}
        isMultiPaper={true}
      />
    );

    const dots = screen.getAllByTestId("citation-paper-dot");
    expect(dots).toHaveLength(3);
    expect((dots[0] as HTMLElement).style.backgroundColor).toBe("rgb(204, 120, 92)");
    expect((dots[1] as HTMLElement).style.backgroundColor).toBe("rgb(99, 102, 241)");

    const pills = screen.getAllByTestId("concept-pill");
    expect(pills[0].textContent).toContain("Attention ·");
    expect(pills[0].textContent).toContain("Core Idea");
    expect(pills[1].textContent).toContain("BERT");
    expect(pills[1].textContent).not.toContain("Page 4");
    expect(pills[2].textContent).toBe("BERT");
  });

  it("preserves Vietnamese Unicode letters in normalizeKey so distinct labels never collapse while duplicates do", () => {
    const vnCitations = [
      {
        citation_id: "cit_1",
        document_id: "doc-1",
        paper_title: "Nghiên cứu Việt ngữ",
        page_number: 3,
        concept_name: "Đánh giá",
        snippet: "Đánh giá thực nghiệm...",
      },
      {
        citation_id: "cit_2",
        document_id: "doc-1",
        paper_title: "Nghiên cứu Việt ngữ",
        page_number: 3,
        concept_name: "Định giá",
        snippet: "Định giá tham số...",
      },
    ];

    render(
      <AcademicMarkdownRenderer
        content="So sánh [Cite:1|Đánh giá] [Cite:2|Định giá] và lặp [Cite:1|Đánh giá] [Cite:1|Đánh giá]."
        citations={vnCitations}
      />
    );

    expect(screen.getAllByRole("button", { name: "Đánh giá" })).toHaveLength(2);
    expect(screen.getAllByRole("button", { name: "Định giá" })).toHaveLength(1);
  });
});
