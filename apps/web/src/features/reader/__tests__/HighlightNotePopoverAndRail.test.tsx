import { render, screen, fireEvent, act, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { HighlightNotePopover } from "../components/HighlightNotePopover";
import { VerticalEdgeDock } from "@/features/dashboard/components/VerticalEdgeDock";
import { NotesPanelContainer } from "@/features/notes/components/NotesPanelContainer";
import { DashboardWorkspace } from "@/features/dashboard/components/DashboardWorkspace";
import { useWorkspaceStore } from "@/features/dashboard/stores/useWorkspaceStore";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";
import { useReaderStore } from "../stores/useReaderStore";
import * as documentHooks from "@/features/documents/hooks/useDocumentQueries";
import * as sessionHooks from "@/features/sessions/hooks/useSessionsQuery";
import * as noteHooks from "@/features/notes/hooks/useNotesQuery";
import * as studyHooks from "@/features/notes/hooks/useStudyQueries";
import { sessionsApi } from "@/features/sessions/api/sessionsApi";

vi.mock("@/features/reader/components/PdfCanvasViewer", () => ({
  PdfCanvasViewer: () => <div data-testid="mock-pdf-canvas-viewer">PdfCanvasViewer</div>,
}));

vi.mock("@/features/reader/components/AbstractOnlyViewer", () => ({
  AbstractOnlyViewer: () => <div data-testid="mock-abstract-only-viewer">AbstractOnlyViewer</div>,
}));

vi.mock("@/features/documents/api/documentsApi", () => ({
  documentsApi: {
    getDocumentFileUrl: vi.fn((id: string) => `/api/v1/documents/${id}/file`),
  },
}));

function renderWithProviders(ui: React.ReactElement, initialEntries: string[] = ["/"]) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={initialEntries}>{ui}</MemoryRouter>
    </QueryClientProvider>
  );
}

describe("Task 7: AlphaXiv Floating Rail, HighlightNotePopover, Paper Scratchpad & Header Cleanup", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("test_vertical_edge_dock_shows_active_ring_and_toggles_panels", () => {
    const onToggleInfo = vi.fn();
    const onToggleNotes = vi.fn();
    const onToggleAssistant = vi.fn();

    render(
      <VerticalEdgeDock
        activePanel="notes"
        notesCount={3}
        onToggleInfo={onToggleInfo}
        onToggleNotes={onToggleNotes}
        onToggleAssistant={onToggleAssistant}
      />
    );

    const dock = screen.getByTestId("vertical-edge-dock");
    expect(dock).toBeInTheDocument();
    expect(dock.className).toContain("fixed");
    expect(dock.className).toContain("bottom-5");
    expect(dock.className).toContain("right-5");

    const infoBtn = screen.getByRole("button", { name: "Paper Info" });
    const notesBtn = screen.getByRole("button", { name: "Notes" });
    const assistantBtn = screen.getByRole("button", { name: "Assistant" });

    expect(infoBtn).toHaveAttribute("title", "Paper Info");
    expect(notesBtn).toHaveAttribute("title", "Notes");
    expect(assistantBtn).toHaveAttribute("title", "Assistant");

    // Circular styling
    expect(infoBtn.className).toContain("rounded-full");
    expect(notesBtn.className).toContain("rounded-full");
    expect(assistantBtn.className).toContain("rounded-full");

    // Notes badge count "3"
    const badge = screen.getByTestId("edge-dock-notes-count");
    expect(badge).toHaveTextContent("3");

    // Active coral ring on Notes button
    expect(notesBtn).toHaveAttribute("aria-pressed", "true");
    expect(notesBtn.className).toContain("ring-");

    // Terracotta accent on Assistant button
    expect(assistantBtn.className).toContain("#cc785c");

    // Clicking each calls respective handler
    fireEvent.click(infoBtn);
    expect(onToggleInfo).toHaveBeenCalledTimes(1);

    fireEvent.click(notesBtn);
    expect(onToggleNotes).toHaveBeenCalledTimes(1);

    fireEvent.click(assistantBtn);
    expect(onToggleAssistant).toHaveBeenCalledTimes(1);
  });

  it("test_highlight_note_popover_switches_highlights_and_dismisses_on_outside_click", async () => {
    const onClose = vi.fn();
    const onSave = vi.fn().mockResolvedValue(undefined);
    const onRefine = vi.fn().mockResolvedValue("Polished academic summary of the theorem.");
    const onAskAI = vi.fn();
    const onDelete = vi.fn().mockResolvedValue(undefined);

    const highlightA = {
      id: "hl-a",
      page_number: 2,
      highlight_color: "amber" as const,
      selected_text: "Attention weights sum to one across all key positions.",
      user_note: "Initial note A",
    };

    const highlightB = {
      id: "hl-b",
      page_number: 5,
      highlight_color: "sky" as const,
      selected_text: "Multi-head projections capture diverse subspace relationships.",
      user_note: "Initial note B",
    };

    const anchorRect = { left: 120, top: 200, width: 260, height: 24 };

    const { rerender } = render(
      <div>
        <div data-testid="outside-canvas">Outside PDF area</div>
        <HighlightNotePopover
          highlight={highlightA}
          anchorRect={anchorRect}
          onClose={onClose}
          onSave={onSave}
          onRefine={onRefine}
          onAskAI={onAskAI}
          onDelete={onDelete}
        />
      </div>
    );

    const textarea = screen.getByRole("textbox", { name: /Highlight note/i }) as HTMLTextAreaElement;
    expect(textarea.value).toBe("Initial note A");

    // Edit text and trigger Refine on highlight A
    fireEvent.change(textarea, { target: { value: "Dirty unsaved edit on highlight A" } });
    expect(textarea.value).toBe("Dirty unsaved edit on highlight A");

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /^Refine$/i }));
    });
    expect(onRefine).toHaveBeenCalledWith("hl-a", "Dirty unsaved edit on highlight A");
    expect(await screen.findByText("Polished academic summary of the theorem.")).toBeInTheDocument();

    // Switch prop from Highlight A -> Highlight B: draft, color & refinedPreview MUST reset cleanly
    rerender(
      <div>
        <div data-testid="outside-canvas">Outside PDF area</div>
        <HighlightNotePopover
          highlight={highlightB}
          anchorRect={anchorRect}
          onClose={onClose}
          onSave={onSave}
          onRefine={onRefine}
          onAskAI={onAskAI}
          onDelete={onDelete}
        />
      </div>
    );

    expect((screen.getByRole("textbox", { name: /Highlight note/i }) as HTMLTextAreaElement).value).toBe(
      "Initial note B"
    );
    expect(
      screen.queryByText("Polished academic summary of the theorem.")
    ).not.toBeInTheDocument();

    // Test color swatch click -> emerald, then Refine -> Discard -> Refine -> Accept -> Save
    fireEvent.click(screen.getByTestId("popover-swatch-emerald"));
    fireEvent.change(screen.getByRole("textbox", { name: /Highlight note/i }), {
      target: { value: "Rough draft note for highlight B" },
    });

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /^Refine$/i }));
    });
    expect(await screen.findByText("Polished academic summary of the theorem.")).toBeInTheDocument();

    // Discard leaves draft unchanged
    fireEvent.click(screen.getByRole("button", { name: /^Discard$/i }));
    expect(
      screen.queryByText("Polished academic summary of the theorem.")
    ).not.toBeInTheDocument();
    expect((screen.getByRole("textbox", { name: /Highlight note/i }) as HTMLTextAreaElement).value).toBe(
      "Rough draft note for highlight B"
    );

    // Refine again and Accept
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /^Refine$/i }));
    });
    fireEvent.click(await screen.findByRole("button", { name: /^Accept$/i }));
    expect((screen.getByRole("textbox", { name: /Highlight note/i }) as HTMLTextAreaElement).value).toBe(
      "Polished academic summary of the theorem."
    );

    // Save calls onSave with updated note and emerald color
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /^Save$/i }));
    });
    expect(onSave).toHaveBeenCalledWith(
      "hl-b",
      "Polished academic summary of the theorem.",
      "emerald"
    );

    // Ask AI calls onAskAI
    fireEvent.click(screen.getByRole("button", { name: /^Ask AI$/i }));
    expect(onAskAI).toHaveBeenCalledWith(highlightB.selected_text, 5);

    // Outside mousedown calls onClose
    fireEvent.mouseDown(screen.getByTestId("outside-canvas"));
    expect(onClose).toHaveBeenCalledTimes(1);

    // Escape key also calls onClose
    fireEvent.keyDown(document, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(2);
  });

  it("test_notes_panel_renders_scratchpad_and_clean_highlights_without_auto_tags", async () => {
    const mutateAsync = vi.fn().mockResolvedValue({
      id: "sp-1",
      user_id: "u-1",
      document_id: "doc-1",
      content: "My updated paper scratchpad",
      created_at: "2026-11-24T10:00:00Z",
      updated_at: "2026-11-24T10:01:00Z",
    });

    vi.spyOn(studyHooks, "usePaperScratchpad").mockReturnValue({
      data: {
        id: "sp-1",
        user_id: "u-1",
        document_id: "doc-1",
        content: "Existing scratchpad note",
        created_at: "2026-11-24T10:00:00Z",
        updated_at: "2026-11-24T10:00:00Z",
      },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof studyHooks.usePaperScratchpad>);

    vi.spyOn(studyHooks, "useUpdatePaperScratchpad").mockReturnValue({
      mutateAsync,
      isPending: false,
    } as unknown as ReturnType<typeof studyHooks.useUpdatePaperScratchpad>);

    vi.spyOn(noteHooks, "useNotesList").mockReturnValue({
      data: {
        data: [
          {
            id: "note-1",
            document_id: "doc-1",
            session_id: "session-1",
            selected_text: "Self-attention replaces recurrence entirely.",
            bounding_boxes: [[0.1, 0.2, 0.8, 0.3, 2]],
            page_number: 2,
            highlight_color: "amber",
            user_note: "Core architectural insight",
            tags: ["auto-seeded"],
            is_source_detached: false,
            version: 1,
            created_at: "2026-11-24T10:00:00Z",
            updated_at: "2026-11-24T10:00:00Z",
          },
          {
            id: "note-2",
            document_id: "doc-1",
            session_id: "session-1",
            selected_text: "Positional encodings inject relative order.",
            bounding_boxes: [[0.1, 0.4, 0.8, 0.5, 4]],
            page_number: 4,
            highlight_color: "emerald",
            user_note: "",
            tags: [],
            is_source_detached: false,
            version: 1,
            created_at: "2026-11-24T10:00:00Z",
            updated_at: "2026-11-24T10:00:00Z",
          },
        ],
        meta: { total: 2, page: 1, per_page: 200, total_pages: 1 },
        links: {},
      },
      isLoading: false,
      isError: false,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof noteHooks.useNotesList>);

    vi.spyOn(noteHooks, "useCreateNoteMutation").mockReturnValue({
      mutateAsync: vi.fn(),
    } as unknown as ReturnType<typeof noteHooks.useCreateNoteMutation>);
    vi.spyOn(noteHooks, "useUpdateNoteMutation").mockReturnValue({
      mutateAsync: vi.fn(),
    } as unknown as ReturnType<typeof noteHooks.useUpdateNoteMutation>);
    vi.spyOn(noteHooks, "useDeleteNoteMutation").mockReturnValue({
      mutateAsync: vi.fn(),
    } as unknown as ReturnType<typeof noteHooks.useDeleteNoteMutation>);

    vi.useFakeTimers();
    try {
      renderWithProviders(
        <NotesPanelContainer documentId="doc-1" sessionId="session-1" sessionDocumentIds={["doc-1"]} />
      );

      // Top zone: Paper Scratchpad
      const scratchpad = screen.getByPlaceholderText(
        "Write freeform notes for this paper..."
      ) as HTMLTextAreaElement;
      expect(scratchpad).toBeInTheDocument();
      expect(scratchpad.value).toBe("Existing scratchpad note");

      // Typing triggers debounced save (600ms) -> Saving... -> Saved
      fireEvent.change(scratchpad, { target: { value: "My updated paper scratchpad" } });
      expect(screen.getByText("Saving...")).toBeInTheDocument();

      await act(async () => {
        vi.advanceTimersByTime(650);
      });

      expect(mutateAsync).toHaveBeenCalledWith({
        documentId: "doc-1",
        content: "My updated paper scratchpad",
      });
      expect(screen.getByText("Saved")).toBeInTheDocument();

      // Bottom zone: HIGHLIGHTS section + search
      expect(screen.getByText(/HIGHLIGHTS/i)).toBeInTheDocument();
      expect(screen.getByPlaceholderText("Search highlights...")).toBeInTheDocument();
      expect(screen.getByRole("link", { name: /Study Studio/i })).toHaveAttribute(
        "href",
        "/notes?doc=doc-1"
      );

      // Highlight rows with 2.5px left color bar
      const rows = screen.getAllByTestId(/^highlight-row-/);
      expect(rows).toHaveLength(2);
      expect(rows[0].querySelector("[data-testid='highlight-color-bar']")).toHaveStyle({
        width: "2.5px",
      });

      // Zero 4-dot color picker on cards
      expect(screen.queryByLabelText(/Set Amber highlight/i)).toBeNull();
      expect(screen.queryByLabelText(/Set Emerald highlight/i)).toBeNull();

      // Zero #auto-seeded tags displayed
      expect(screen.queryByText(/#auto-seeded/i)).toBeNull();
      expect(screen.queryByText(/auto-seeded/i)).toBeNull();

      // Page jump chip p.2
      expect(screen.getByText("p.2")).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it("test_dashboard_workspace_removes_main_discussion_select_and_renders_recent_chats", async () => {
    useWorkspaceStore.setState({
      activeSessionId: "session-1",
      activeDocumentId: "doc-1",
      documentTitle: "Attention Is All You Need",
      activeRightTab: "chat",
      splitRatio: 50,
      zenMode: "none",
    });

    useDashboardStore.setState({
      activeBbox: null,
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
        data: [{ id: "doc-1", title: "Attention Is All You Need", status: "completed" }],
        meta: { total: 1, page: 1, per_page: 10, total_pages: 1 },
      },
      isLoading: false,
    } as unknown as ReturnType<typeof documentHooks.useDocumentsList>);

    vi.spyOn(documentHooks, "useDocumentDetail").mockReturnValue({
      data: {
        id: "doc-1",
        title: "Attention Is All You Need",
        status: "completed",
        access_status: "open_access_pdf",
        pages_metadata: [],
      },
      isLoading: false,
    } as unknown as ReturnType<typeof documentHooks.useDocumentDetail>);

    vi.spyOn(documentHooks, "useDocumentStructure").mockReturnValue({
      data: undefined,
    } as unknown as ReturnType<typeof documentHooks.useDocumentStructure>);
    vi.spyOn(documentHooks, "useDocumentReferences").mockReturnValue({
      data: undefined,
    } as unknown as ReturnType<typeof documentHooks.useDocumentReferences>);
    vi.spyOn(documentHooks, "useDocumentSummary").mockReturnValue({
      data: undefined,
    } as unknown as ReturnType<typeof documentHooks.useDocumentSummary>);
    vi.spyOn(documentHooks, "useDeleteDocumentMutation").mockReturnValue({
      mutateAsync: vi.fn(),
    } as unknown as ReturnType<typeof documentHooks.useDeleteDocumentMutation>);

    vi.spyOn(sessionHooks, "useSessionDetail").mockReturnValue({
      data: { data: { id: "session-1", title: "Session 1", version: 1 } },
    } as unknown as ReturnType<typeof sessionHooks.useSessionDetail>);
    vi.spyOn(sessionHooks, "useAddSessionDocumentMutation").mockReturnValue({
      mutateAsync: vi.fn(),
    } as unknown as ReturnType<typeof sessionHooks.useAddSessionDocumentMutation>);
    vi.spyOn(sessionHooks, "useUpdateSessionViewportMutation").mockReturnValue({
      mutate: vi.fn(),
      mutateAsync: vi.fn(),
    } as unknown as ReturnType<typeof sessionHooks.useUpdateSessionViewportMutation>);
    vi.spyOn(sessionHooks, "useUpdateSessionMetadataMutation").mockReturnValue({
      mutateAsync: vi.fn(),
    } as unknown as ReturnType<typeof sessionHooks.useUpdateSessionMetadataMutation>);
    vi.spyOn(sessionHooks, "useDeleteSessionMutation").mockReturnValue({
      mutateAsync: vi.fn(),
    } as unknown as ReturnType<typeof sessionHooks.useDeleteSessionMutation>);
    vi.spyOn(noteHooks, "useNotesList").mockReturnValue({
      data: { data: [] },
      isLoading: false,
      isError: false,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof noteHooks.useNotesList>);
    vi.spyOn(noteHooks, "useCreateNoteMutation").mockReturnValue({
      mutateAsync: vi.fn(),
    } as unknown as ReturnType<typeof noteHooks.useCreateNoteMutation>);

    vi.spyOn(sessionsApi, "listSessionThreads").mockResolvedValue([
      {
        id: "th-1",
        session_id: "session-1",
        title: "Self-Attention Complexity Analysis",
        turn_count: 3,
        last_message_preview: "O(n^2 d)",
        created_at: "2026-11-24T08:00:00Z",
        updated_at: "2026-11-24T10:00:00Z",
      },
      {
        id: "th-2",
        session_id: "session-1",
        title: "Positional Encoding Alternatives",
        turn_count: 2,
        last_message_preview: "RoPE vs sinusoidal",
        created_at: "2026-11-24T09:00:00Z",
        updated_at: "2026-11-24T11:00:00Z",
      },
    ]);
    vi.spyOn(sessionsApi, "listSessions").mockResolvedValue({
      data: [],
      meta: { total: 0, page: 1, per_page: 10, total_pages: 1 },
      links: {},
    } as unknown as Awaited<ReturnType<typeof sessionsApi.listSessions>>);

    renderWithProviders(
      <DashboardWorkspace
        messages={[]}
        inputText=""
        onChangeText={vi.fn()}
        onSend={vi.fn()}
        isGenerating={false}
        onStopGeneration={vi.fn()}
        onResetChat={vi.fn()}
        sessionId="session-1"
        initialAssistantOpen={true}
      />,
      ["/reading/session-1"]
    );

    // 1. Old reading-thread-switcher <select> ("Main Discussion") is removed
    expect(screen.queryByTestId("reading-thread-switcher")).toBeNull();
    expect(screen.queryByText("Main Discussion")).toBeNull();

    // 2. Bottom-right VerticalEdgeDock is rendered (and old single FAB is gone)
    expect(screen.getByTestId("vertical-edge-dock")).toBeInTheDocument();
    expect(screen.queryByTestId("floating-assistant-fab")).toBeNull();

    // 3. Header title shows "Assistant" in chat mode
    const header = screen.getByTestId("assistant-header");
    expect(header).toHaveTextContent("Assistant");

    // 4. Empty state displays "Continue a recent chat" when readingThreads exist
    await waitFor(() => {
      expect(screen.getByText("Continue a recent chat")).toBeInTheDocument();
    });
    expect(screen.getByText("Positional Encoding Alternatives")).toBeInTheDocument();
  });

  it("test_notes_panel_flushes_pending_scratchpad_on_unmount_and_document_switch", async () => {
    const mutateAsync = vi.fn().mockResolvedValue({
      id: "sp-1",
      user_id: "u-1",
      document_id: "doc-1",
      content: "",
      created_at: "2026-11-24T10:00:00Z",
      updated_at: "2026-11-24T10:01:00Z",
    });

    vi.spyOn(studyHooks, "usePaperScratchpad").mockImplementation((docId) => ({
      data:
        docId === "doc-1"
          ? {
              id: "sp-1",
              user_id: "u-1",
              document_id: "doc-1",
              content: "Initial doc-1 note",
              created_at: "2026-11-24T10:00:00Z",
              updated_at: "2026-11-24T10:00:00Z",
            }
          : {
              // Simulate stale doc-1 payload briefly returned while doc-2 query settles
              id: "sp-1",
              user_id: "u-1",
              document_id: "doc-1",
              content: "Stale doc-1 payload that must not hydrate doc-2",
              created_at: "2026-11-24T10:00:00Z",
              updated_at: "2026-11-24T10:00:00Z",
            },
      isLoading: false,
      isError: false,
    }) as unknown as ReturnType<typeof studyHooks.usePaperScratchpad>);

    vi.spyOn(studyHooks, "useUpdatePaperScratchpad").mockReturnValue({
      mutateAsync,
      isPending: false,
    } as unknown as ReturnType<typeof studyHooks.useUpdatePaperScratchpad>);

    vi.spyOn(noteHooks, "useNotesList").mockReturnValue({
      data: { data: [], meta: { total: 0, page: 1, per_page: 200, total_pages: 1 }, links: {} },
      isLoading: false,
      isError: false,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof noteHooks.useNotesList>);
    vi.spyOn(noteHooks, "useCreateNoteMutation").mockReturnValue({
      mutateAsync: vi.fn(),
    } as unknown as ReturnType<typeof noteHooks.useCreateNoteMutation>);
    vi.spyOn(noteHooks, "useDeleteNoteMutation").mockReturnValue({
      mutateAsync: vi.fn(),
    } as unknown as ReturnType<typeof noteHooks.useDeleteNoteMutation>);

    vi.useFakeTimers();
    try {
      // A. Unmount before 600ms debounce must immediately flush pending edit once
      const firstMount = renderWithProviders(
        <NotesPanelContainer documentId="doc-1" sessionId="session-1" sessionDocumentIds={["doc-1"]} />
      );
      const textareaA = screen.getByPlaceholderText(
        "Write freeform notes for this paper..."
      ) as HTMLTextAreaElement;
      fireEvent.change(textareaA, { target: { value: "Unsaved before panel switch" } });
      expect(mutateAsync).not.toHaveBeenCalled();

      firstMount.unmount();
      expect(mutateAsync).toHaveBeenCalledTimes(1);
      expect(mutateAsync).toHaveBeenCalledWith({
        documentId: "doc-1",
        content: "Unsaved before panel switch",
      });

      // Advancing past 600ms after unmount must NOT double-fire
      await act(async () => {
        vi.advanceTimersByTime(800);
      });
      expect(mutateAsync).toHaveBeenCalledTimes(1);

      // B. Switching documentId before 600ms must flush doc-1 edit and NOT hydrate doc-2 with stale doc-1 data
      mutateAsync.mockClear();
      const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
      const { rerender } = render(
        <QueryClientProvider client={queryClient}>
          <MemoryRouter>
            <NotesPanelContainer
              documentId="doc-1"
              sessionId="session-1"
              sessionDocumentIds={["doc-1", "doc-2"]}
            />
          </MemoryRouter>
        </QueryClientProvider>
      );
      const textareaB = screen.getByPlaceholderText(
        "Write freeform notes for this paper..."
      ) as HTMLTextAreaElement;
      fireEvent.change(textareaB, { target: { value: "Unsaved before doc switch" } });

      rerender(
        <QueryClientProvider client={queryClient}>
          <MemoryRouter>
            <NotesPanelContainer
              documentId="doc-2"
              sessionId="session-1"
              sessionDocumentIds={["doc-1", "doc-2"]}
            />
          </MemoryRouter>
        </QueryClientProvider>
      );

      expect(mutateAsync).toHaveBeenCalledTimes(1);
      expect(mutateAsync).toHaveBeenCalledWith({
        documentId: "doc-1",
        content: "Unsaved before doc switch",
      });
      expect(
        (screen.getByPlaceholderText("Write freeform notes for this paper...") as HTMLTextAreaElement)
          .value
      ).toBe("");
    } finally {
      vi.useRealTimers();
    }
  });

  it("test_highlight_note_popover_preserves_draft_and_refine_on_same_highlight_refetch", async () => {
    let resolveRefine!: (value: string) => void;
    const onRefine = vi.fn().mockImplementation(
      () =>
        new Promise<string>((resolve) => {
          resolveRefine = resolve;
        })
    );
    const anchorRect = { left: 100, top: 150, width: 220, height: 22 };

    const { rerender } = render(
      <HighlightNotePopover
        highlight={{
          id: "hl-same",
          page_number: 3,
          highlight_color: "amber",
          selected_text: "Residual connections ease optimization of deep networks.",
          user_note: "First saved note",
        }}
        anchorRect={anchorRect}
        onClose={vi.fn()}
        onSave={vi.fn().mockResolvedValue(undefined)}
        onRefine={onRefine}
        onAskAI={vi.fn()}
        onDelete={vi.fn().mockResolvedValue(undefined)}
      />
    );

    const textarea = screen.getByRole("textbox", { name: /Highlight note/i }) as HTMLTextAreaElement;
    // User types follow-up draft and clicks Refine while a background refetch of the same highlight arrives
    fireEvent.change(textarea, { target: { value: "Follow-up draft typed right after save" } });
    fireEvent.click(screen.getByRole("button", { name: /^Refine$/i }));
    expect(onRefine).toHaveBeenCalledWith("hl-same", "Follow-up draft typed right after save");

    // Simulate post-save useNotesList refetch updating highlight.user_note & highlight_color for SAME id
    rerender(
      <HighlightNotePopover
        highlight={{
          id: "hl-same",
          page_number: 3,
          highlight_color: "emerald",
          selected_text: "Residual connections ease optimization of deep networks.",
          user_note: "Server echoed older saved note",
        }}
        anchorRect={anchorRect}
        onClose={vi.fn()}
        onSave={vi.fn().mockResolvedValue(undefined)}
        onRefine={onRefine}
        onAskAI={vi.fn()}
        onDelete={vi.fn().mockResolvedValue(undefined)}
      />
    );

    // Follow-up draft must NOT be overwritten
    expect(textarea.value).toBe("Follow-up draft typed right after save");

    // In-flight Refine must NOT have been cancelled by requestSeqRef bump
    await act(async () => {
      resolveRefine("Refined follow-up synthesis for residual connections.");
    });
    expect(
      await screen.findByText("Refined follow-up synthesis for residual connections.")
    ).toBeInTheDocument();
  });
});
