import { render, screen, fireEvent, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, beforeAll } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { ScholarSelectionMenu } from "../components/ScholarSelectionMenu";
import { PdfCanvasViewer } from "../components/PdfCanvasViewer";
import { DashboardWorkspace } from "@/features/dashboard/components/DashboardWorkspace";
import { notesApi } from "@/features/notes/api/notesApi";
import { useWorkspaceStore } from "@/features/dashboard/stores/useWorkspaceStore";
import { useReaderStore } from "../stores/useReaderStore";
import * as documentHooks from "@/features/documents/hooks/useDocumentQueries";
import * as sessionHooks from "@/features/sessions/hooks/useSessionsQuery";
import * as noteHooks from "@/features/notes/hooks/useNotesQuery";

vi.mock("@/hooks/useTheme", () => ({
  useTheme: () => ({ theme: "light", isDark: false, toggleTheme: vi.fn() }),
}));

vi.mock("../lib/pdfRenderQueue", () => ({
  getCachedPdfDocument: vi.fn().mockResolvedValue({
    numPages: 3,
    getPage: vi.fn().mockResolvedValue({
      getViewport: () => ({ width: 600, height: 800, scale: 1 }),
      render: () => ({ promise: Promise.resolve(), cancel: vi.fn() }),
      getTextContent: vi.fn().mockResolvedValue({ items: [] }),
    }),
  }),
  clearCachedPdfDocument: vi.fn(),
  pdfRenderQueue: {
    enqueue: vi.fn().mockResolvedValue(undefined),
    cancel: vi.fn(),
  },
}));

describe("ScholarSelectionMenu English Toolbar, Inline Translate, Multi-Color Highlight/Refine & Context Menu Removal", () => {
  beforeAll(() => {
    if (typeof window !== "undefined" && !("IntersectionObserver" in window)) {
      class MockIntersectionObserver {
        observe = vi.fn();
        unobserve = vi.fn();
        disconnect = vi.fn();
      }
      vi.stubGlobal("IntersectionObserver", MockIntersectionObserver);
    }
  });

  beforeEach(() => {
    vi.restoreAllMocks();
    localStorage.clear();
  });

  it("1. ScholarSelectionMenu renders Ask AI, Note, Translate, Copy (and does NOT render 'Trích dẫn', 'Đưa vào Chat', 'Vào sổ tay', or 'Chuốt ý')", () => {
    render(
      <ScholarSelectionMenu
        selectedText="Scaled Dot-Product Attention computes the dot products of the query with all keys."
        coord={{ x: 240, y: 180 }}
        pageNumber={4}
        bbox={[0.1, 0.2, 0.8, 0.3, 4]}
        documentTitle="Attention Is All You Need"
        onAddToNote={vi.fn()}
        onAddToChat={vi.fn()}
        onClearSelection={vi.fn()}
      />
    );

    const menu = screen.getByTestId("scholar-selection-menu");
    expect(menu).toBeInTheDocument();

    expect(screen.getByRole("button", { name: /Ask AI/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Note$/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Translate/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Copy$/i })).toBeInTheDocument();

    expect(menu).not.toHaveTextContent("Trích dẫn");
    expect(menu).not.toHaveTextContent("Đưa vào Chat");
    expect(menu).not.toHaveTextContent("Vào sổ tay");
    expect(menu).not.toHaveTextContent("Sao chép");
    expect(menu).not.toHaveTextContent("Chuốt ý");
  });

  it("2. Clicking Translate opens the language picker ('Search languages...'), calls onTranslate(selectedText, 'Vietnamese') on selecting Vietnamese, shows 'Translating to Vietnamese...' while pending, displays the translated result, and closes on clicking '✕'", async () => {
    let resolveTranslation!: (val: string) => void;
    const onTranslateMock = vi.fn().mockImplementation(
      () =>
        new Promise<string>((resolve) => {
          resolveTranslation = resolve;
        })
    );

    render(
      <ScholarSelectionMenu
        selectedText="Multi-head attention allows the model to jointly attend to information from different representation subspaces."
        coord={{ x: 250, y: 200 }}
        pageNumber={5}
        documentTitle="Attention Is All You Need"
        onAddToNote={vi.fn()}
        onTranslate={onTranslateMock}
        onClearSelection={vi.fn()}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: /Translate/i }));

    const searchInput = screen.getByPlaceholderText("Search languages...");
    expect(searchInput).toBeInTheDocument();

    const vietnameseOption = screen.getByRole("button", { name: "Vietnamese" });
    fireEvent.click(vietnameseOption);

    expect(onTranslateMock).toHaveBeenCalledWith(
      "Multi-head attention allows the model to jointly attend to information from different representation subspaces.",
      "Vietnamese"
    );
    expect(localStorage.getItem("verischolar_translate_lang")).toBe("Vietnamese");
    expect(screen.getByText(/Translating to Vietnamese\.\.\./i)).toBeInTheDocument();

    await act(async () => {
      resolveTranslation(
        "Cơ chế chú ý đa đầu cho phép mô hình đồng thời chú ý đến thông tin từ các không gian biểu diễn khác nhau."
      );
    });

    expect(
      await screen.findByText(
        /Cơ chế chú ý đa đầu cho phép mô hình đồng thời chú ý đến thông tin từ các không gian biểu diễn khác nhau\./i
      )
    ).toBeInTheDocument();

    const closeBtn = screen.getByTestId("translate-popover-close");
    expect(closeBtn).toHaveTextContent("✕");
    fireEvent.click(closeBtn);

    expect(screen.queryByPlaceholderText("Search languages...")).not.toBeInTheDocument();
  });

  it("3. Clicking Note opens the inline highlight & note popover with 4 color swatches (amber, emerald, sky, rose), 1-click Highlight saves immediately with highlight_color, and clicking Refine calls refineNote, displays refined preview with Accept / Discard, and updates textarea only when Accept is clicked", async () => {
    const onSaveHighlightOrNote = vi.fn().mockResolvedValue(undefined);
    const onClearSelection = vi.fn();
    const refineSpy = vi.spyOn(notesApi, "refineNote").mockResolvedValue({
      refined_note:
        "Self-attention reduces maximum path length between long-range dependencies to O(1) operations.",
      model: "gpt-6-luna",
    });

    const { rerender } = render(
      <ScholarSelectionMenu
        selectedText="Self-attention connects all positions with a constant number of sequentially executed operations."
        coord={{ x: 260, y: 220 }}
        pageNumber={6}
        bbox={[0.12, 0.35, 0.85, 0.42, 6]}
        documentTitle="Attention Is All You Need"
        onAddToNote={vi.fn()}
        onSaveHighlightOrNote={onSaveHighlightOrNote}
        onClearSelection={onClearSelection}
      />
    );

    // Open Note popover
    fireEvent.click(screen.getByRole("button", { name: /^Note$/i }));

    const amberSwatch = screen.getByTestId("highlight-swatch-amber");
    const emeraldSwatch = screen.getByTestId("highlight-swatch-emerald");
    const skySwatch = screen.getByTestId("highlight-swatch-sky");
    const roseSwatch = screen.getByTestId("highlight-swatch-rose");

    expect(amberSwatch).toBeInTheDocument();
    expect(emeraldSwatch).toBeInTheDocument();
    expect(skySwatch).toBeInTheDocument();
    expect(roseSwatch).toBeInTheDocument();

    // Select emerald swatch and click 1-click Highlight
    fireEvent.click(emeraldSwatch);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /^Highlight$/i }));
    });

    expect(onSaveHighlightOrNote).toHaveBeenCalledWith(
      expect.objectContaining({
        selectedText:
          "Self-attention connects all positions with a constant number of sequentially executed operations.",
        pageNumber: 6,
        bbox: [0.12, 0.35, 0.85, 0.42, 6],
        highlightColor: "emerald",
        userNote: "",
      })
    );

    // Re-open Note popover to test Refine with Accept / Discard
    rerender(
      <ScholarSelectionMenu
        selectedText="Self-attention connects all positions with a constant number of sequentially executed operations."
        coord={{ x: 260, y: 220 }}
        pageNumber={6}
        bbox={[0.12, 0.35, 0.85, 0.42, 6]}
        documentTitle="Attention Is All You Need"
        onAddToNote={vi.fn()}
        onSaveHighlightOrNote={onSaveHighlightOrNote}
        onClearSelection={onClearSelection}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: /^Note$/i }));

    const textarea = screen.getByPlaceholderText(
      "Write your note or key takeaway..."
    ) as HTMLTextAreaElement;
    const refineBtn = screen.getByRole("button", { name: /^Refine$/i });

    // Disabled when draft note < 8 chars
    expect(refineBtn).toBeDisabled();
    fireEvent.change(textarea, { target: { value: "short" } });
    expect(refineBtn).toBeDisabled();

    // Enabled when >= 8 chars
    const initialDraft = "self attention makes path length O(1) for long dependencies";
    fireEvent.change(textarea, { target: { value: initialDraft } });
    expect(refineBtn).not.toBeDisabled();

    // Click Refine
    await act(async () => {
      fireEvent.click(refineBtn);
    });

    expect(refineSpy).toHaveBeenCalledWith(
      expect.objectContaining({
        selected_text:
          "Self-attention connects all positions with a constant number of sequentially executed operations.",
        draft_note: initialDraft,
      })
    );

    // Preview is displayed, but textarea value is NOT yet mutated
    expect(
      await screen.findByText(
        "Self-attention reduces maximum path length between long-range dependencies to O(1) operations."
      )
    ).toBeInTheDocument();
    expect(textarea.value).toBe(initialDraft);

    // Click Discard first -> preview disappears, textarea remains initialDraft
    fireEvent.click(screen.getByRole("button", { name: /^Discard$/i }));
    expect(
      screen.queryByText(
        "Self-attention reduces maximum path length between long-range dependencies to O(1) operations."
      )
    ).not.toBeInTheDocument();
    expect(textarea.value).toBe(initialDraft);

    // Click Refine again and click Accept -> textarea updates to refined_note
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /^Refine$/i }));
    });
    fireEvent.click(await screen.findByRole("button", { name: /^Accept$/i }));
    expect(textarea.value).toBe(
      "Self-attention reduces maximum path length between long-range dependencies to O(1) operations."
    );
  });

  it("4. PdfCanvasViewer renders persistent colored highlight overlays (data-testid='pdf-persistent-highlight') and clicking one invokes onHighlightClick", async () => {
    const onHighlightClick = vi.fn();
    render(
      <PdfCanvasViewer
        documentId="doc-hl-1"
        fileUrl="/api/v1/documents/doc-hl-1/file"
        currentPage={1}
        zoomRatio={1}
        rotationDeg={0}
        activeBbox={null}
        highlights={[
          {
            id: "note-emerald-1",
            page_number: 1,
            bounding_boxes: [[0.15, 0.2, 0.65, 0.28, 1]],
            highlight_color: "emerald",
            selected_text: "Highlighted theorem on page 1",
            user_note: "Important convergence bound",
          },
        ]}
        onHighlightClick={onHighlightClick}
      />
    );

    const overlay = await screen.findByTestId("pdf-persistent-highlight");
    expect(overlay).toBeInTheDocument();
    expect(overlay).toHaveAttribute("data-highlight-color", "emerald");
    expect(overlay.className).toContain("pointer-events-none");
    expect(overlay.className).toContain("z-[1]");

    const textLayer = document.querySelector(".textLayer");
    expect(textLayer).not.toBeNull();
    expect(textLayer?.className).toContain("z-[2]");

    fireEvent.click(overlay);
    expect(onHighlightClick).toHaveBeenCalledWith(
      "note-emerald-1",
      expect.objectContaining({ pageNumber: 1 })
    );

    // Clicking on the .page container over the highlight box when selection is empty invokes onHighlightClick;
    // when text is selected, it does NOT invoke onHighlightClick.
    onHighlightClick.mockClear();
    const pageBox = overlay.closest(".page") as HTMLElement;
    expect(pageBox).not.toBeNull();
    vi.spyOn(pageBox, "getBoundingClientRect").mockReturnValue({
      left: 0,
      top: 0,
      width: 1000,
      height: 1000,
      right: 1000,
      bottom: 1000,
      x: 0,
      y: 0,
      toJSON: () => ({}),
    });

    fireEvent.click(pageBox, { clientX: 300, clientY: 240 });
    expect(onHighlightClick).toHaveBeenCalledWith(
      "note-emerald-1",
      expect.objectContaining({ pageNumber: 1 })
    );

    onHighlightClick.mockClear();
    const getSelSpy = vi.spyOn(window, "getSelection").mockReturnValue({
      toString: () => "selected text",
    } as unknown as Selection);
    fireEvent.click(pageBox, { clientX: 300, clientY: 240 });
    expect(onHighlightClick).not.toHaveBeenCalled();
    getSelSpy.mockRestore();
  });

  it("5. Right-clicking on the PDF area in DashboardWorkspace no longer renders data-testid='academic-context-menu'", () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    useWorkspaceStore.setState({
      activeSessionId: "session-1",
      activeDocumentId: "doc-1",
      documentTitle: "Attention Is All You Need",
      activeRightTab: "chat",
      splitRatio: 50,
      zenMode: "none",
    });

    useReaderStore.setState({
      activeDocumentId: "doc-1",
      openDocumentIds: ["doc-1"],
      currentPage: 1,
      totalPages: 10,
      zoomRatio: 1.0,
      rotationDeg: 0,
    });

    vi.spyOn(documentHooks, "useDocumentsList").mockReturnValue({
      data: {
        data: [
          {
            id: "doc-1",
            filename: "attention.pdf",
            title: "Attention Is All You Need",
            status: "completed",
            is_persistent: true,
            created_at: new Date().toISOString(),
          },
        ],
        meta: { total: 1, page: 1, per_page: 10, total_pages: 1 },
      },
      isLoading: false,
    } as unknown as ReturnType<typeof documentHooks.useDocumentsList>);

    vi.spyOn(documentHooks, "useDocumentDetail").mockReturnValue({
      data: {
        id: "doc-1",
        filename: "attention.pdf",
        title: "Attention Is All You Need",
        status: "completed",
        access_status: "open_access_pdf",
        file_size_bytes: 20480,
        page_count: 10,
      },
      isLoading: false,
    } as unknown as ReturnType<typeof documentHooks.useDocumentDetail>);

    vi.spyOn(documentHooks, "useDocumentStructure").mockReturnValue({ data: undefined } as unknown as ReturnType<typeof documentHooks.useDocumentStructure>);
    vi.spyOn(documentHooks, "useDocumentReferences").mockReturnValue({ data: undefined } as unknown as ReturnType<typeof documentHooks.useDocumentReferences>);
    vi.spyOn(documentHooks, "useDocumentSummary").mockReturnValue({ data: undefined } as unknown as ReturnType<typeof documentHooks.useDocumentSummary>);
    vi.spyOn(documentHooks, "useDeleteDocumentMutation").mockReturnValue({ mutateAsync: vi.fn() } as unknown as ReturnType<typeof documentHooks.useDeleteDocumentMutation>);
    vi.spyOn(sessionHooks, "useSessionDetail").mockReturnValue({
      data: {
        data: {
          id: "session-1",
          title: "Session 1",
          version: 1,
          viewport_state: { page: 1, zoom_ratio: 1.0, scroll_top: 0 },
        },
      },
      isLoading: false,
    } as unknown as ReturnType<typeof sessionHooks.useSessionDetail>);
    vi.spyOn(sessionHooks, "useAddSessionDocumentMutation").mockReturnValue({ mutateAsync: vi.fn() } as unknown as ReturnType<typeof sessionHooks.useAddSessionDocumentMutation>);
    vi.spyOn(sessionHooks, "useUpdateSessionViewportMutation").mockReturnValue({ mutate: vi.fn(), mutateAsync: vi.fn() } as unknown as ReturnType<typeof sessionHooks.useUpdateSessionViewportMutation>);
    vi.spyOn(sessionHooks, "useUpdateSessionMetadataMutation").mockReturnValue({ mutateAsync: vi.fn() } as unknown as ReturnType<typeof sessionHooks.useUpdateSessionMetadataMutation>);
    vi.spyOn(sessionHooks, "useDeleteSessionMutation").mockReturnValue({ mutateAsync: vi.fn() } as unknown as ReturnType<typeof sessionHooks.useDeleteSessionMutation>);
    const useNotesListSpy = vi.spyOn(noteHooks, "useNotesList").mockReturnValue({
      data: { data: [] },
      isLoading: false,
      isError: false,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof noteHooks.useNotesList>);
    vi.spyOn(noteHooks, "useCreateNoteMutation").mockReturnValue({ mutateAsync: vi.fn() } as unknown as ReturnType<typeof noteHooks.useCreateNoteMutation>);

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/reading/session-1"]}>
          <DashboardWorkspace sessionId="session-1" messages={[]} />
        </MemoryRouter>
      </QueryClientProvider>
    );

    expect(useNotesListSpy).toHaveBeenCalledWith(
      expect.objectContaining({
        session_id: "session-1",
        document_id: "doc-1",
        per_page: 200,
      }),
      expect.objectContaining({ enabled: true })
    );

    const readerPane = screen.getByTestId("paper-reader-container");
    fireEvent.contextMenu(readerPane, { clientX: 160, clientY: 180 });

    expect(screen.queryByTestId("academic-context-menu")).not.toBeInTheDocument();
  });

  it("6. Preserves Note popover & draft text on save rejection and ignores stale translation responses", async () => {
    const failingSave = vi.fn().mockRejectedValue(new Error("Network 500"));
    const onClearSelection = vi.fn();

    render(
      <ScholarSelectionMenu
        selectedText="Layer normalization stabilizes hidden state dynamics."
        coord={{ x: 240, y: 180 }}
        pageNumber={3}
        documentTitle="Attention Is All You Need"
        onAddToNote={vi.fn()}
        onSaveHighlightOrNote={failingSave}
        onClearSelection={onClearSelection}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: /^Note$/i }));
    const textarea = screen.getByPlaceholderText(
      "Write your note or key takeaway..."
    ) as HTMLTextAreaElement;
    fireEvent.change(textarea, { target: { value: "Keep this important draft" } });

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /^Save$/i }));
    });

    expect(screen.getByTestId("selection-note-popover")).toBeInTheDocument();
    expect(screen.getByTestId("note-save-error")).toHaveTextContent("Network 500");
    expect(textarea.value).toBe("Keep this important draft");
    expect(onClearSelection).not.toHaveBeenCalled();
  });

  it("7. Ignores stale translation response if user picks a newer target language while an earlier translation is in flight", async () => {
    let resolveFirst!: (val: string) => void;
    let resolveSecond!: (val: string) => void;
    const onTranslate = vi
      .fn()
      .mockImplementationOnce(
        () =>
          new Promise<string>((resolve) => {
            resolveFirst = resolve;
          })
      )
      .mockImplementationOnce(
        () =>
          new Promise<string>((resolve) => {
            resolveSecond = resolve;
          })
      );

    render(
      <ScholarSelectionMenu
        selectedText="Positional encodings inject sequence order."
        coord={{ x: 240, y: 180 }}
        pageNumber={3}
        documentTitle="Attention Is All You Need"
        onAddToNote={vi.fn()}
        onTranslate={onTranslate}
        onClearSelection={vi.fn()}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: /Translate/i }));
    fireEvent.click(screen.getByRole("button", { name: "Vietnamese" }));
    fireEvent.click(screen.getByRole("button", { name: "English" }));

    await act(async () => {
      resolveSecond("Fresh English output");
    });
    expect(await screen.findByText("Fresh English output")).toBeInTheDocument();

    await act(async () => {
      resolveFirst("Stale Vietnamese output");
    });
    expect(screen.queryByText("Stale Vietnamese output")).not.toBeInTheDocument();
    expect(screen.getByText("Fresh English output")).toBeInTheDocument();
  });
});
