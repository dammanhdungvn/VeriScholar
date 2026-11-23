import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { AcademicMarkdownRenderer, formatConceptTitle, sanitizeFrontmatter } from "../AcademicMarkdownRenderer";
import { TypingWaveIndicator } from "../TypingWaveIndicator";

describe("TypingWaveIndicator", () => {
  it("renders 3 bouncing dots with staggered animation", () => {
    render(<TypingWaveIndicator />);
    const indicator = screen.getByTestId("typing-wave-indicator");
    expect(indicator).toBeInTheDocument();
    expect(indicator.children).toHaveLength(3);
  });
});

describe("AcademicMarkdownRenderer isStreaming caret", () => {
  it("renders typing caret when isStreaming is true", () => {
    render(<AcademicMarkdownRenderer content="AI is drafting this response..." isStreaming={true} />);
    const caret = screen.getByTestId("typing-caret");
    expect(caret).toBeInTheDocument();
  });

  it("does not render typing caret when isStreaming is false", () => {
    render(<AcademicMarkdownRenderer content="AI finished drafting." isStreaming={false} />);
    expect(screen.queryByTestId("typing-caret")).toBeNull();
  });

  it("does not render citation-sources-footer while streaming", () => {
    const mockCitations = [
      {
        citation_id: "cit_1",
        paper_id: "doc-1",
        page: 1,
        paper_title: "Paper One",
        bbox: [0.1, 0.2, 0.8, 0.4, 1] as [number, number, number, number, number],
      },
    ];

    render(
      <AcademicMarkdownRenderer
        content="Đang suy luận và trích dẫn theo tài liệu [1]..."
        citations={mockCitations}
        isStreaming={true}
      />
    );

    expect(screen.queryByTestId("citation-sources-footer")).toBeNull();
  });

  it("does not render citation-sources-footer after streaming finishes (footers eliminated)", () => {
    const mockCitations = [
      {
        citation_id: "cit_1",
        paper_id: "doc-1",
        page: 1,
        paper_title: "Paper One",
        bbox: [0.1, 0.2, 0.8, 0.4, 1] as [number, number, number, number, number],
      },
    ];

    render(
      <AcademicMarkdownRenderer
        content="Đã trả lời xong theo tài liệu [1]."
        citations={mockCitations}
        isStreaming={false}
      />
    );

    expect(screen.queryByTestId("citation-sources-footer")).toBeNull();
  });

  it("does not dump citations when text has no inline citation tokens", () => {
    const mockCitations = [
      {
        citation_id: "cit_1",
        paper_id: "doc-1",
        page: 1,
        paper_title: "Paper One",
        bbox: [0.1, 0.2, 0.8, 0.4, 1] as [number, number, number, number, number],
      },
      {
        citation_id: "cit_2",
        paper_id: "doc-2",
        page: 2,
        paper_title: "Paper Two",
        bbox: [0.1, 0.2, 0.8, 0.4, 2] as [number, number, number, number, number],
      },
    ];

    render(
      <AcademicMarkdownRenderer
        content="Không tìm thấy thông tin của mục này trong tài liệu."
        citations={mockCitations}
        isStreaming={false}
      />
    );

    expect(screen.queryByTestId("citation-sources-footer")).toBeNull();
  });

  it("does not render legacy footer even when multiple references are present", () => {
    const mockCitations = Array.from({ length: 8 }, (_, idx) => ({
      citation_id: `cit_${idx + 1}`,
      paper_id: `doc-${idx + 1}`,
      page: idx + 1,
      paper_title: `Paper ${idx + 1}`,
      bbox: [0.1, 0.2, 0.8, 0.4, idx + 1] as [number, number, number, number, number],
    }));

    render(
      <AcademicMarkdownRenderer
        content="Testing all references [1], [2], [3], [4], [5], [6], [7]."
        citations={mockCitations}
        isStreaming={false}
      />
    );

    expect(screen.queryByTestId("citation-sources-footer")).toBeNull();
  });

  it("renders ungrounded literature reference numbers as plain text and eliminates ghost citation badge buttons", () => {
    const mockCitations = [
      {
        citation_id: "cit_1",
        paper_id: "doc-1",
        page: 2,
        paper_title: "Attention Is All You Need",
        bbox: [0.1, 0.2, 0.8, 0.4, 2] as [number, number, number, number, number],
      },
    ];

    render(
      <AcademicMarkdownRenderer
        content="Các mô hình LSTM [13] và GRU [7] được trích dẫn trong văn bản [1]."
        citations={mockCitations}
        isStreaming={false}
      />
    );

    // Only grounded citation should be rendered as an interactive concept pill button (without brackets, full paper title, or raw Page N)
    const pills = screen.getAllByTestId("concept-pill");
    expect(pills.length).toBe(1);
    expect(pills[0].textContent).toContain("↪");
    expect(pills[0].textContent).toContain("Attention");
    expect(pills[0].textContent).not.toContain("Page 2");
    expect(pills[0].textContent).not.toContain("[");
    expect(pills[0].textContent).not.toContain("Attention Is All You Need");

    // Hovering the pill reveals Page 2 inside the preview popover badge
    fireEvent.mouseEnter(pills[0]);
    expect(screen.getByTestId("popover-page-badge").textContent).toBe("Page 2");

    // [13] and [7] should be present as text in the document, but NOT as buttons
    expect(screen.getByText(/LSTM \[13\]/)).toBeDefined();
    expect(screen.getByText(/GRU \[7\]/)).toBeDefined();
    expect(screen.queryByRole("button", { name: "[13]" })).toBeNull();
    expect(screen.queryByRole("button", { name: "[7]" })).toBeNull();
  });

  it("resolves [Cite:2] to citation index 1 (cit_2), NOT citation 0 (cit_1)", () => {
    const mockCitations = [
      {
        citation_id: "cit_1",
        paper_id: "doc-1",
        page: 1,
        paper_title: "Paper One",
        concept_name: "Self-Attention",
        bbox: [0.1, 0.2, 0.8, 0.4, 1] as [number, number, number, number, number],
      },
      {
        citation_id: "cit_2",
        paper_id: "doc-2",
        page: 2,
        paper_title: "Paper Two",
        concept_name: "Feed-Forward Networks",
        bbox: [0.1, 0.2, 0.8, 0.4, 2] as [number, number, number, number, number],
      },
      {
        citation_id: "cit_3",
        paper_id: "doc-3",
        page: 3,
        paper_title: "Paper Three",
        concept_name: "Positional Encoding",
        bbox: [0.1, 0.2, 0.8, 0.4, 3] as [number, number, number, number, number],
      },
    ];

    const handleClick = vi.fn();

    render(
      <AcademicMarkdownRenderer
        content="Theo phân tích trong [Cite:2], cấu trúc FFN giúp biến đổi biểu diễn."
        citations={mockCitations}
        onCitationClick={handleClick}
        isStreaming={false}
      />
    );

    const pill = screen.getByTestId("concept-pill");
    expect(pill).toBeInTheDocument();
    expect(pill.getAttribute("data-citation-id")).toBe("cit_2");
    expect(pill.textContent).toContain("Feed-Forward Networks");

    fireEvent.click(pill);
    expect(handleClick).toHaveBeenCalledWith(mockCitations[1], "cit_2");
  });

  it("renders ungrounded [Cite:99] as plain text instead of falling through to citation 0", () => {
    const mockCitations = [
      {
        citation_id: "cit_1",
        paper_id: "doc-1",
        page: 1,
        paper_title: "Paper One",
        concept_name: "Self-Attention",
        bbox: [0.1, 0.2, 0.8, 0.4, 1] as [number, number, number, number, number],
      },
    ];

    render(
      <AcademicMarkdownRenderer
        content="Tham chiếu không tồn tại [Cite:99] phải giữ nguyên dạng văn bản."
        citations={mockCitations}
        isStreaming={false}
      />
    );

    expect(screen.queryByTestId("concept-pill")).toBeNull();
    expect(screen.getByText(/\[Cite:99\]/)).toBeInTheDocument();
  });

  describe("formatConceptTitle", () => {
    it("sanitizes verbose prompt directives from visual inspection tools", () => {
      expect(
        formatConceptTitle("Table 3: transcribe all contents, values, row and column labels exactly as displayed")
      ).toBe("Table 3");
      expect(
        formatConceptTitle("Figure 1: Attention mechanisms in Transformer architecture")
      ).toBe("Figure 1");
      expect(
        formatConceptTitle("Bảng 2: trích xuất toàn bộ số liệu BLEU")
      ).toBe("Bảng 2");
    });

    it("formats normal camelCase / PascalCase and handles clean titles", () => {
      expect(formatConceptTitle("SelectiveAttention")).toBe("Selective Attention");
      expect(formatConceptTitle("Attention Is All You Need")).toBe("Attention Is All You Need");
    });
  });

  describe("Markdown table math rendering", () => {
    it("renders LaTeX math formulas in table headers (th) and data cells (td) via KaTeX", () => {
      const tableMarkdown = `
| $N$ | $d_{\\mathrm{model}}$ | BLEU |
| --- | --- | --- |
| 6 | 512 | 28.4 |
`;
      const { container } = render(
        <AcademicMarkdownRenderer content={tableMarkdown} isStreaming={false} />
      );

      const thElements = container.querySelectorAll("th");
      expect(thElements.length).toBe(3);

      const katexNodes = container.querySelectorAll(".katex");
      expect(katexNodes.length).toBeGreaterThanOrEqual(2);

      expect(container.textContent).not.toContain("$N$");
      expect(container.textContent).not.toContain("$d_{\\mathrm{model}}$");
    });
  });

  describe("Frontmatter sanitization", () => {
    describe("sanitizeFrontmatter helper", () => {
      it("strips standard fenced YAML with and without leading whitespace", () => {
        const standard = "---\ntitle: Attention Mechanism\nslug: attention-mechanism\n---\n\n# Body Content";
        expect(sanitizeFrontmatter(standard)).toBe("# Body Content");

        const withWhitespace = "  \n  ---\ntitle: Attention Mechanism\nslug: attention-mechanism\n---\n\n# Body Content";
        expect(sanitizeFrontmatter(withWhitespace)).toBe("# Body Content");
      });

      it("strips unfenced multiline metadata headers", () => {
        const unfenced = "title: Foo\nslug: bar\nsource_document_id: 123\n\n# Body";
        expect(sanitizeFrontmatter(unfenced)).toBe("# Body");

        const withMoreKeys = "id: doc_1\ntitle: Foo\nslug: bar\ndocument_id: doc_1\ncreated_at: 2026-01-01\nupdated_at: 2026-01-02\nsource_document_id: 123\n\n# Body";
        expect(sanitizeFrontmatter(withMoreKeys)).toBe("# Body");
      });

      it("strips single-line concatenated metadata dumps", () => {
        const singleLine = "title: Foo slug: bar source_document_id: 123\n\n# Body";
        expect(sanitizeFrontmatter(singleLine)).toBe("# Body");

        const singleLineWithSpaces = "   title: Foo slug: bar source_document_id: 123\n\n# Body";
        expect(sanitizeFrontmatter(singleLineWithSpaces)).toBe("# Body");
      });

      it("strips leading ```yaml and ```yml fences", () => {
        const yamlFence = "```yaml\ntitle: Foo\nslug: bar\n```\n\n# Body";
        expect(sanitizeFrontmatter(yamlFence)).toBe("# Body");

        const ymlFenceWithWhitespace = "  ```yml\ntitle: Foo\nslug: bar\n```\n\n# Body";
        expect(sanitizeFrontmatter(ymlFenceWithWhitespace)).toBe("# Body");
      });

      it("preserves valid code fences in markdown body that occur after content", () => {
        const contentWithFence = "# Title\n\nHere is some yaml:\n```yaml\ntitle: Preserved\n```";
        expect(sanitizeFrontmatter(contentWithFence)).toBe(contentWithFence);
      });
    });

    describe("rendered output without metadata leaks", () => {
      it("strips standard fenced YAML frontmatter before rendering", () => {
        const markdown = `---
title: Transformer Architecture
slug: transformer-architecture
source_document_id: doc-100
---

# Transformer Architecture
The Transformer is a neural network model.`;

        const { container } = render(<AcademicMarkdownRenderer content={markdown} />);
        expect(screen.getByText("Transformer Architecture")).toBeInTheDocument();
        expect(screen.getByText("The Transformer is a neural network model.")).toBeInTheDocument();
        expect(container.textContent).not.toContain("slug: transformer-architecture");
        expect(container.textContent).not.toContain("source_document_id: doc-100");
      });

      it("strips unfenced multiline metadata headers before rendering", () => {
        const markdown = `title: Untitled Academic Paper
slug: untitled-academic-paper
source_document_id: 209c090e-e9b4-4c52-b483-9c40509dcc23

# Real Title
This is the actual article content.`;

        const { container } = render(<AcademicMarkdownRenderer content={markdown} />);
        expect(screen.getByText("Real Title")).toBeInTheDocument();
        expect(screen.getByText("This is the actual article content.")).toBeInTheDocument();
        expect(container.textContent).not.toContain("source_document_id:");
        expect(container.textContent).not.toContain("slug: untitled-academic-paper");
      });

      it("strips single-line concatenated metadata dumps before rendering", () => {
        const markdown = `title: Foo slug: bar source_document_id: 123

# Body Title
Body paragraph without metadata leaks.`;

        const { container } = render(<AcademicMarkdownRenderer content={markdown} />);
        expect(screen.getByText("Body Title")).toBeInTheDocument();
        expect(screen.getByText("Body paragraph without metadata leaks.")).toBeInTheDocument();
        expect(container.textContent).not.toContain("source_document_id: 123");
        expect(container.textContent).not.toContain("slug: bar");
      });

      it("strips leading \`\`\`yaml code fence metadata before rendering", () => {
        const markdown = `\`\`\`yaml
title: Leaked Frontmatter
slug: leaked-frontmatter
source_document_id: doc-999
\`\`\`

# Rendered Document
Clean document body content.`;

        const { container } = render(<AcademicMarkdownRenderer content={markdown} />);
        expect(screen.getByText("Rendered Document")).toBeInTheDocument();
        expect(screen.getByText("Clean document body content.")).toBeInTheDocument();
        expect(container.textContent).not.toContain("leaked-frontmatter");
        expect(container.textContent).not.toContain("doc-999");
      });
    });
  });
});
