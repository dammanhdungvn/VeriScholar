import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, beforeEach, vi } from "vitest";
import { WritingEditorPane } from "../components/WritingEditorPane";
import { useWritingStore } from "../stores/useWritingStore";
import {
  buildCiteKeyFromPaper,
  buildBibtexEntryFromPaper,
  upsertBibtexEntry,
} from "../lib/bibtexUtils";
import { useAllPersistentDocuments } from "@/features/documents/hooks/useDocumentQueries";

vi.mock("@/features/documents/hooks/useDocumentQueries", () => ({
  useAllPersistentDocuments: vi.fn(),
}));

const MOCK_PAPERS = [
  {
    id: "doc-vaswani",
    filename: "attention.pdf",
    title: "Attention Is All You Need",
    status: "completed",
    is_persistent: true,
    created_at: "2026-01-01T00:00:00Z",
    authors: ["Ashish Vaswani", "Noam Shazeer"],
    publication_year: 2017,
  },
  {
    id: "doc-bert",
    filename: "bert.pdf",
    title: "BERT: Pre-training of Deep Bidirectional Transformers",
    status: "completed",
    is_persistent: true,
    created_at: "2026-01-02T00:00:00Z",
    authors: ["Jacob Devlin", "Ming-Wei Chang"],
    publication_year: 2019,
  },
];

describe("CitationPickerPopover & BibTeX utilities", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useWritingStore.getState().reset();
    vi.mocked(useAllPersistentDocuments).mockReturnValue({
      data: MOCK_PAPERS,
      isLoading: false,
      isSuccess: true,
    } as ReturnType<typeof useAllPersistentDocuments>);
  });

  it("test_build_cite_key_and_idempotent_upsert", () => {
    const key = buildCiteKeyFromPaper({
      id: "doc-vaswani",
      title: "Attention Is All You Need",
      authors: ["Ashish Vaswani", "Noam Shazeer"],
      publication_year: 2017,
    });
    expect(key).toBe("vaswani2017attention");

    const entry = buildBibtexEntryFromPaper(
      {
        id: "doc-vaswani",
        title: "Attention Is All You Need",
        authors: ["Ashish Vaswani", "Noam Shazeer"],
        publication_year: 2017,
      },
      key
    );
    expect(entry).toContain("@article{vaswani2017attention,");

    const first = upsertBibtexEntry("", "vaswani2017attention", entry);
    expect(first.inserted).toBe(true);
    expect(first.bibContent).toContain("@article{vaswani2017attention,");

    const second = upsertBibtexEntry(first.bibContent, "vaswani2017attention", entry);
    expect(second.inserted).toBe(false);
    expect(second.bibContent).toBe(first.bibContent);
    expect(second.bibContent.match(/@article\{vaswani2017attention,/g)).toHaveLength(1);
  });

  it("test_cite_button_opens_searchable_picker_and_inserts_citation_at_cursor", () => {
    const initialTex = "\\documentclass{article}\n\\begin{document}\nHello  world.\n\\end{document}";
    const cursorPos = initialTex.indexOf(" world."); // right after "Hello "

    useWritingStore.setState({
      activeDraftId: "draft-cite-1",
      activeFile: "main.tex",
      editorContent: initialTex,
      editorBibContent: "",
      fileContents: {
        "main.tex": initialTex,
        "references.bib": "",
      },
      selectionRange: { start: cursorPos, end: cursorPos },
    });

    render(<WritingEditorPane />);

    const textarea = screen.getByTestId("writing-editor-textarea") as HTMLTextAreaElement;
    textarea.setSelectionRange(cursorPos, cursorPos);
    fireEvent.select(textarea);

    const citeBtn = screen.getByTestId("insert-cite-btn");
    expect(citeBtn).toHaveTextContent("Cite");
    expect(citeBtn.className).not.toMatch(/\bfont-mono\b/);

    fireEvent.click(citeBtn);

    const popover = screen.getByTestId("citation-picker-popover");
    expect(popover).toBeInTheDocument();
    expect(popover.querySelector(".font-mono")).toBeNull();

    const searchInput = screen.getByPlaceholderText("Search library papers...");
    fireEvent.change(searchInput, { target: { value: "Attention" } });

    expect(screen.getByText("Attention Is All You Need")).toBeInTheDocument();
    expect(
      screen.queryByText("BERT: Pre-training of Deep Bidirectional Transformers")
    ).not.toBeInTheDocument();

    fireEvent.click(screen.getByText("Attention Is All You Need"));

    const afterFirstState = useWritingStore.getState();
    expect(afterFirstState.fileContents["main.tex"]).toBe(
      "\\documentclass{article}\n\\begin{document}\nHello \\cite{vaswani2017attention} world.\n\\end{document}"
    );
    expect(afterFirstState.fileContents["references.bib"]).toContain(
      "@article{vaswani2017attention,"
    );

    // Click Cite and insert the same paper a second time -> references.bib must remain idempotent
    fireEvent.click(screen.getByTestId("insert-cite-btn"));
    fireEvent.click(screen.getByText("Attention Is All You Need"));

    const afterSecondState = useWritingStore.getState();
    const bibMatches =
      afterSecondState.fileContents["references.bib"]?.match(
        /@article\{vaswani2017attention,/g
      ) ?? [];
    expect(bibMatches).toHaveLength(1);
    expect(
      afterSecondState.fileContents["main.tex"]?.match(/\\cite\{vaswani2017attention\}/g)
    ).toHaveLength(2);
  });
});
