import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import {
  ScholarlyResultCard,
  formatScholarlyAuthors,
  sanitizeAcademicTitle,
  cleanScholarlyAbstract,
} from "../components/ScholarlyResultCard";
import type { ScholarlyPaper } from "../api/discoveryApi";

describe("ScholarlyResultCard Utilities", () => {
  describe("formatScholarlyAuthors", () => {
    it("returns 'Unknown authors' when author list is empty", () => {
      expect(formatScholarlyAuthors([])).toBe("Unknown authors");
    });

    it("joins up to 2 authors directly with comma", () => {
      expect(formatScholarlyAuthors(["Alice"])).toBe("Alice");
      expect(formatScholarlyAuthors(["Alice", "Bob"])).toBe("Alice, Bob");
    });

    it("truncates 3 or more authors to first two followed by 'et al.'", () => {
      expect(formatScholarlyAuthors(["Alice", "Bob", "Charlie"])).toBe(
        "Alice, Bob et al."
      );
      const fiftyAuthors = Array.from({ length: 50 }, (_, i) => `Researcher ${i + 1}`);
      expect(formatScholarlyAuthors(fiftyAuthors)).toBe(
        "Researcher 1, Researcher 2 et al."
      );
    });
  });

  describe("sanitizeAcademicTitle", () => {
    it("preserves clean academic titles without LaTeX", () => {
      const title = "Retrieval-Augmented Generation for Large Language Models: A Survey";
      expect(sanitizeAcademicTitle(title)).toBe(title);
    });

    it("cleans raw LaTeX math expressions and symbols", () => {
      const rawTitle = "$B^0_s\\to\\mu^+\\mu^-$ branching fraction measurement";
      const cleaned = sanitizeAcademicTitle(rawTitle);
      expect(cleaned).not.toContain("$");
      expect(cleaned).not.toContain("\\to");
      expect(cleaned).not.toContain("\\mu");
      expect(cleaned).toContain("->");
      expect(cleaned).toContain("mu");
    });
  });

  describe("cleanScholarlyAbstract", () => {
    it("handles empty or undefined abstract", () => {
      expect(cleanScholarlyAbstract("")).toEqual({ preview: "", markdown: "" });
      expect(cleanScholarlyAbstract(undefined)).toEqual({ preview: "", markdown: "" });
    });

    it("strips redundant leading title header and recovers markdown structure", () => {
      const raw =
        "# Attention is All You Need arXiv (Cornell University). Published: 2017-06-12. ## Authors: Ashish Vaswani et al. ## Topics - NLP - Transformers";
      const { preview, markdown } = cleanScholarlyAbstract(raw, "Attention Is All You Need");

      // Markdown should have duplicate title stripped and newlines added before headings and bullets
      expect(markdown).not.toContain("# Attention is All You Need");
      expect(markdown).toContain("## Authors:");
      expect(markdown).toContain("\n- NLP");
      expect(markdown).toContain("\n- Transformers");

      // Preview should be clean text without markdown heading hashtags or bullet dashes
      expect(preview).not.toContain("#");
      expect(preview).not.toContain("##");
      expect(preview).toContain("Authors: Ashish Vaswani");
      expect(preview).toContain("NLP");
    });
  });
});

describe("ScholarlyResultCard Component", () => {
  const basePaper: ScholarlyPaper = {
    title: "$B^0_s\\to\\mu^+\\mu^-$ Differential Branching Ratio",
    authors: [
      "CMS Collaboration",
      "LHCb Collaboration",
      "ATLAS Collaboration",
      "Alice Cooper",
    ],
    publication_year: 2024,
    venue: "Nature Physics",
    doi: "10.1038/s41567-024-001",
    arxiv_id: "2401.00001",
    abstract:
      "This is a long academic abstract detailing quantum decay rates and empirical measurements observed in particle collisions.",
    access_status: "open_access_pdf",
    is_peer_reviewed: true,
  };

  it("renders truncated authors, sanitized title, and peer-reviewed badge", () => {
    render(<ScholarlyResultCard paper={basePaper} onOpenReading={vi.fn()} />);

    // Truncated authors
    expect(
      screen.getByText("CMS Collaboration, LHCb Collaboration et al.")
    ).toBeInTheDocument();

    // Sanitized title
    expect(
      screen.getByText("B^0_s -> mu^+mu^- Differential Branching Ratio")
    ).toBeInTheDocument();
    expect(screen.queryByText(/\$B\^0_s/)).not.toBeInTheDocument();

    // Badges
    expect(screen.getByText("OPEN ACCESS")).toBeInTheDocument();
    expect(screen.getByText("PEER REVIEWED")).toBeInTheDocument();

    // Year and venue
    expect(screen.getByText("2024")).toBeInTheDocument();
    expect(screen.getByText("Nature Physics")).toBeInTheDocument();
  });

  it("limits abstract to line-clamp-2 and supports expansion with AcademicMarkdownRenderer", () => {
    render(<ScholarlyResultCard paper={basePaper} onOpenReading={vi.fn()} />);

    const abstractElem = screen.getByText(basePaper.abstract!);
    expect(abstractElem).toHaveClass("line-clamp-2");

    const expandBtn = screen.getByText("Read full abstract");
    fireEvent.click(expandBtn);

    expect(screen.getByTestId("scholarly-abstract-markdown")).toBeInTheDocument();
    expect(screen.getByText("Collapse")).toBeInTheDocument();

    // Collapse again returns to line-clamp-2 preview
    fireEvent.click(screen.getByText("Collapse"));
    expect(screen.getByText(basePaper.abstract!)).toHaveClass("line-clamp-2");
  });

  it("renders external DOI and arXiv links with target='_blank' and rel='noreferrer'", () => {
    render(<ScholarlyResultCard paper={basePaper} onOpenReading={vi.fn()} />);

    const doiLink = screen.getByRole("link", { name: /DOI:/i });
    expect(doiLink).toHaveAttribute("target", "_blank");
    expect(doiLink).toHaveAttribute("rel", "noreferrer");
    expect(doiLink).toHaveAttribute("href", `https://doi.org/${basePaper.doi}`);

    const arxivLink = screen.getByRole("link", { name: /arXiv:/i });
    expect(arxivLink).toHaveAttribute("target", "_blank");
    expect(arxivLink).toHaveAttribute("rel", "noreferrer");
    expect(arxivLink).toHaveAttribute("href", `https://arxiv.org/abs/${basePaper.arxiv_id}`);
  });

  it("renders 'ABSTRACT ONLY' badge for abstract_only paper without peer-reviewed tag when false", () => {
    const paywalledPaper: ScholarlyPaper = {
      ...basePaper,
      access_status: "abstract_only",
      is_peer_reviewed: false,
    };

    render(<ScholarlyResultCard paper={paywalledPaper} onOpenReading={vi.fn()} />);

    expect(screen.getByText("ABSTRACT ONLY")).toBeInTheDocument();
    expect(screen.queryByText("PEER REVIEWED")).not.toBeInTheDocument();
  });
});
