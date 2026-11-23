import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, fireEvent, waitFor, within, act } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useParams, useNavigate, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { NotesHubPage } from "../components/NotesHubPage";
import { NotesPanelContainer } from "../components/NotesPanelContainer";
import { DashboardTaskbar } from "@/features/dashboard/components/DashboardTaskbar";
import { notesApi } from "../api/notesApi";
import { foldersApi } from "@/features/library/api/foldersApi";
import { documentsApi } from "@/features/documents/api/documentsApi";
import { draftsApi } from "@/features/writing/api/draftsApi";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";
import { useAuthStore } from "@/features/auth/stores/useAuthStore";
import { useReaderStore } from "@/features/reader/stores/useReaderStore";

// Polyfill PointerEvent in jsdom so pointer drag events preserve button & clientX/clientY
if (typeof window !== "undefined" && !window.PointerEvent) {
  window.PointerEvent = window.MouseEvent as unknown as typeof PointerEvent;
}

function WritingDraftProbe() {
  const { draftId } = useParams<{ draftId: string }>();
  return <div data-testid="writing-draft-route">{`/writing/${draftId}`}</div>;
}

vi.mock("../api/notesApi", () => ({
  notesApi: {
    listNotes: vi.fn(),
    synthesizeNotes: vi.fn(),
    createNote: vi.fn(),
    getNoteDetail: vi.fn(),
    updateNote: vi.fn(),
    deleteNote: vi.fn(),
    autoSeedNotes: vi.fn(),
  },
}));

vi.mock("@/features/library/api/foldersApi", () => ({
  foldersApi: {
    listFolders: vi.fn(),
  },
}));

vi.mock("@/features/documents/api/documentsApi", () => ({
  documentsApi: {
    listDocuments: vi.fn(),
  },
}));

vi.mock("@/features/writing/api/draftsApi", () => ({
  draftsApi: {
    createDraft: vi.fn(),
  },
}));

function renderWithQuery(ui: React.ReactElement, initialEntries: string[] = ["/notes"]) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={initialEntries}>
        <Routes>
          <Route path="/notes" element={ui} />
          <Route path="/writing/:draftId" element={<WritingDraftProbe />} />
          <Route path="*" element={ui} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

const mockNotes = [
  {
    id: "note-1",
    document_id: "doc-1",
    document_title: "Attention Is All You Need",
    folder_id: "folder-1",
    selected_text: "Scaled dot-product attention computes weights via softmax.",
    bounding_boxes: [[0.1, 0.2, 0.8, 0.3, 4]] as [number, number, number, number, number][],
    page_number: 4,
    user_note: "Core formula intuition",
    tags: ["attention", "transformer"],
    is_source_detached: false,
    version: 1,
    created_at: "2026-11-20T10:00:00Z",
    updated_at: "2026-11-20T10:00:00Z",
  },
  {
    id: "note-2",
    document_id: "doc-2",
    document_title: "Mamba: Linear-Time Sequence Modeling",
    folder_id: "folder-2",
    selected_text: "Selective state spaces filter irrelevant context in linear time.",
    bounding_boxes: [[0.15, 0.25, 0.85, 0.35, 7]] as [number, number, number, number, number][],
    page_number: 7,
    user_note: "Compare O(N) vs O(N^2)",
    tags: ["ssm", "efficiency"],
    is_source_detached: false,
    version: 1,
    created_at: "2026-11-21T10:00:00Z",
    updated_at: "2026-11-21T10:00:00Z",
  },
];

describe("NotesHubPage & Notes Navigation", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    sessionStorage.clear();
    useDashboardStore.setState({
      sidebarState: "expanded",
      selectedModel: "gpt-6-luna",
    });
    useAuthStore.setState({
      user: {
        id: "usr-1",
        email: "scholar@example.com",
        full_name: "Dr. Ada Lovelace",
        role: "researcher",
        is_verified: true,
        created_at: "2026-11-01T00:00:00Z",
      },
    });

    vi.mocked(foldersApi.listFolders).mockResolvedValue([
      {
        id: "folder-1",
        user_id: "usr-1",
        name: "Transformers",
        parent_id: null,
        color: "coral",
        description: null,
        document_count: 1,
        subfolder_count: 0,
        created_at: "2026-11-01T00:00:00Z",
        updated_at: "2026-11-01T00:00:00Z",
      },
      {
        id: "folder-2",
        user_id: "usr-1",
        name: "State Space Models",
        parent_id: null,
        color: "slate",
        description: null,
        document_count: 1,
        subfolder_count: 0,
        created_at: "2026-11-01T00:00:00Z",
        updated_at: "2026-11-01T00:00:00Z",
      },
    ]);

    vi.mocked(documentsApi.listDocuments).mockResolvedValue({
      data: [
        {
          id: "doc-1",
          filename: "attention.pdf",
          title: "Attention Is All You Need",
          status: "completed",
          is_persistent: true,
          created_at: "2026-11-01T00:00:00Z",
        },
        {
          id: "doc-2",
          filename: "mamba.pdf",
          title: "Mamba: Linear-Time Sequence Modeling",
          status: "completed",
          is_persistent: true,
          created_at: "2026-11-02T00:00:00Z",
        },
      ],
      meta: { total: 2, page: 1, per_page: 100, total_pages: 1, request_id: "req-1", timestamp: "" },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });

    vi.mocked(notesApi.listNotes).mockResolvedValue({
      data: mockNotes,
      meta: { total: 2, page: 1, per_page: 50, total_pages: 1, request_id: "req-2", timestamp: "" },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });
  });

  it("renders /notes hub with English controls and loads cross-paper notes", async () => {
    renderWithQuery(<NotesHubPage />);

    expect(screen.getByRole("heading", { name: "Notes" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /New Note/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /New Note/i })).toHaveTextContent(/^New Note$/);
    expect(screen.getByRole("button", { name: /Auto-Generate Notes/i })).toBeInTheDocument();

    // State A: crisp empty guidance when 0 notes are selected
    expect(
      screen.getByText(/Select a note on the left to inspect and refine it, or check 1\+ notes to synthesize across papers\./i)
    ).toBeInTheDocument();

    expect(
      await screen.findByText(/Scaled dot-product attention computes weights via softmax\./i)
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Selective state spaces filter irrelevant context in linear time\./i)
    ).toBeInTheDocument();

    // Select visible notes -> State B: Synthesis setup bar appears
    fireEvent.click(screen.getByRole("button", { name: /Select Visible/i }));
    expect(screen.getByRole("button", { name: "Study Guide" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Literature Review" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Research Gaps" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Active Recall" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Lab Brief" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Synthesize/i })).toBeInTheDocument();

    // Default GPT-6 Luna model visible
    expect(screen.getByText("GPT-6 Luna")).toBeInTheDocument();
  });

  it("filters by folder/document/tag, toggles selection, synthesizes, and reveals frozen quote & Open in Reader on badge click", async () => {
    vi.mocked(notesApi.synthesizeNotes).mockResolvedValue({
      id: "syn-1",
      title: "Attention vs State Space Models",
      mode: "literature_review",
      language: "en",
      markdown_content:
        "# Cross-Paper Synthesis\n\nTransformers use softmax attention [Badge:1], whereas Mamba uses selective scan [Badge:2].",
      interactive_badges: [
        {
          badge_id: "badge_1",
          note_id: "note-1",
          document_id: "doc-1",
          citation_label: "[1]",
          page_number: 4,
          bounding_boxes: [[0.1, 0.2, 0.8, 0.3, 4]],
          quote_text: "Scaled dot-product attention computes weights via softmax.",
          is_source_detached: false,
        },
        {
          badge_id: "badge_2",
          note_id: "note-2",
          document_id: null,
          citation_label: "[2]",
          page_number: 7,
          bounding_boxes: [],
          quote_text: "Selective state spaces filter irrelevant context in linear time.",
          is_source_detached: true,
        },
      ],
      source_note_ids: ["note-1", "note-2"],
      created_at: "2026-11-22T10:00:00Z",
      updated_at: "2026-11-22T10:00:00Z",
    });

    renderWithQuery(<NotesHubPage />, ["/notes?folder=folder-1&doc=doc-1&tag=attention"]);

    await waitFor(() => {
      expect(notesApi.listNotes).toHaveBeenCalledWith(
        expect.objectContaining({
          folder_id: "folder-1",
          document_id: "doc-1",
          tag: "attention",
        })
      );
    });

    // Wait for folders options to populate, then change folder filter
    await screen.findByRole("option", { name: "State Space Models" });
    const folderSelect = screen.getByLabelText("Filter by folder");
    fireEvent.change(folderSelect, { target: { value: "folder-2" } });
    await waitFor(() => {
      expect(notesApi.listNotes).toHaveBeenCalledWith(
        expect.objectContaining({ folder_id: "folder-2" })
      );
    });

    // Select visible notes once the filtered query settles
    const selectVisibleBtn = screen.getByRole("button", { name: /Select Visible/i });
    await waitFor(() => {
      expect(selectVisibleBtn).not.toBeDisabled();
    });
    fireEvent.click(selectVisibleBtn);

    // Choose Literature Review mode
    fireEvent.click(screen.getByRole("button", { name: "Literature Review" }));

    // Trigger synthesis
    const synthesizeBtn = screen.getByRole("button", { name: /Synthesize/i });
    expect(synthesizeBtn).not.toBeDisabled();
    fireEvent.click(synthesizeBtn);

    await waitFor(() => {
      expect(notesApi.synthesizeNotes).toHaveBeenCalledWith(
        expect.objectContaining({
          note_ids: ["note-1", "note-2"],
          mode: "literature_review",
          language: "vi",
          model: "gpt-6-luna",
        })
      );
    });

    // Markdown output rendered
    expect(await screen.findByText("Cross-Paper Synthesis")).toBeInTheDocument();

    // Interactive source badge chip click reveals frozen quote & Open in Reader link
    const badge1Btn = screen.getByTestId("interactive-badge-badge_1");
    fireEvent.click(badge1Btn);

    const inspectionPanel = screen.getByTestId("badge-evidence-panel");
    expect(inspectionPanel).toHaveTextContent(
      "Scaled dot-product attention computes weights via softmax."
    );
    const openReaderLink = within(inspectionPanel).getByRole("link", { name: /Open in Reader/i });
    expect(openReaderLink).toHaveAttribute("href", "/dashboard?doc=doc-1&page=4");

    // Clicking Open in Reader pre-populates useReaderStore with document, page, and citation bbox
    useReaderStore.getState().resetReader();
    fireEvent.click(openReaderLink);
    expect(useReaderStore.getState().activeDocumentId).toBe("doc-1");
    expect(useReaderStore.getState().openDocumentIds).toEqual(["doc-1"]);
    expect(useReaderStore.getState().currentPage).toBe(4);
    expect(useReaderStore.getState().activeCitationId).toBe("badge_1");

    // Detached badge without document_id omits Open in Reader link
    const badge2Btn = screen.getByTestId("interactive-badge-badge_2");
    fireEvent.click(badge2Btn);
    const detachedPanel = screen.getByTestId("badge-evidence-panel");
    expect(detachedPanel).toHaveTextContent(
      "Selective state spaces filter irrelevant context in linear time."
    );
    expect(within(detachedPanel).queryByRole("link", { name: /Open in Reader/i })).not.toBeInTheDocument();
  });

  it("creates a LaTeX draft via draftsApi.createDraft and navigates to /writing/<draftId> on Send to Writing", async () => {
    vi.mocked(notesApi.synthesizeNotes).mockResolvedValue({
      id: "syn-2",
      title: "Transformer Study Guide",
      mode: "concept_lesson",
      language: "en",
      markdown_content: "## Key Mechanism\n\nAttention weights scale by sqrt(d_k) [Badge:1].",
      interactive_badges: [
        {
          badge_id: "badge_1",
          note_id: "note-1",
          document_id: "doc-1",
          citation_label: "[1]",
          page_number: 4,
          bounding_boxes: [],
          quote_text: "Scaled dot-product attention computes weights via softmax.",
          is_source_detached: false,
        },
      ],
      source_note_ids: ["note-1"],
      created_at: "2026-11-22T10:00:00Z",
      updated_at: "2026-11-22T10:00:00Z",
    });

    vi.mocked(draftsApi.createDraft).mockResolvedValue({
      id: "draft-new-42",
      user_id: "usr-1",
      title: "Transformer Study Guide",
      content: "\\documentclass{article}...",
      format: "latex",
      version: 1,
      created_at: "2026-11-22T10:00:00Z",
      updated_at: "2026-11-22T10:00:00Z",
    });

    renderWithQuery(<NotesHubPage />);
    await screen.findByText(/Scaled dot-product attention/i);

    fireEvent.click(screen.getByRole("button", { name: /Select Visible/i }));
    fireEvent.click(screen.getByRole("button", { name: /Synthesize/i }));

    await screen.findByText("Key Mechanism");

    const sendToWritingBtn = screen.getByRole("button", { name: /Send to Writing/i });
    fireEvent.click(sendToWritingBtn);

    await waitFor(() => {
      expect(draftsApi.createDraft).toHaveBeenCalledWith(
        expect.objectContaining({
          title: "Transformer Study Guide",
          format: "latex",
          content: expect.stringContaining("\\documentclass{article}"),
        })
      );
      expect(screen.getByTestId("writing-draft-route")).toHaveTextContent(
        "/writing/draft-new-42"
      );
    });
  });

  it("renders Notes navigation link in DashboardTaskbar and Study Hub link in NotesPanelContainer", async () => {
    renderWithQuery(<DashboardTaskbar />);
    const notesLink = screen.getByTestId("nav-notes-link");
    expect(notesLink).toHaveAttribute("href", "/notes");
    expect(notesLink).toHaveTextContent("Notes");

    renderWithQuery(<NotesPanelContainer documentId="doc-99" />);
    const studyHubLink = await screen.findByRole("link", { name: /Study Hub/i });
    expect(studyHubLink).toHaveAttribute("href", "/notes?doc=doc-99");
  });

  it("resizes split pane via keyboard ArrowRight/ArrowLeft on separator and persists splitRatio", async () => {
    renderWithQuery(<NotesHubPage />);
    await screen.findByText(/Scaled dot-product attention/i);

    const separator = screen.getByRole("separator", { name: /Resize/i });
    const leftPane = screen.getByRole("region", { name: "Research Notes Collection" });

    expect(separator).toHaveAttribute("aria-valuenow", "44");
    expect(leftPane.style.width).toBe("44%");

    fireEvent.keyDown(separator, { key: "ArrowRight" });
    expect(separator).toHaveAttribute("aria-valuenow", "46");
    expect(leftPane.style.width).toBe("46%");
    expect(localStorage.getItem("verischolar.notes.splitRatio")).toBe("46");

    fireEvent.keyDown(separator, { key: "ArrowLeft" });
    fireEvent.keyDown(separator, { key: "ArrowLeft" });
    expect(separator).toHaveAttribute("aria-valuenow", "42");
    expect(localStorage.getItem("verischolar.notes.splitRatio")).toBe("42");

    fireEvent.doubleClick(separator);
    expect(separator).toHaveAttribute("aria-valuenow", "44");
    expect(localStorage.getItem("verischolar.notes.splitRatio")).toBe("44");
  });

  it("debounces unified search input into q param and maps #tag searches", async () => {
    renderWithQuery(<NotesHubPage />);
    await screen.findByText(/Scaled dot-product attention/i);

    const searchInput = screen.getByPlaceholderText("Search notes, quotes, or #tags...");
    fireEvent.change(searchInput, { target: { value: "softmax" } });

    await waitFor(
      () => {
        expect(notesApi.listNotes).toHaveBeenCalledWith(
          expect.objectContaining({ q: "softmax" })
        );
      },
      { timeout: 1500 }
    );

    fireEvent.change(searchInput, { target: { value: "#transformer" } });
    await waitFor(
      () => {
        expect(notesApi.listNotes).toHaveBeenCalledWith(
          expect.objectContaining({ tag: "transformer" })
        );
      },
      { timeout: 1500 }
    );
  });

  it("exports synthesized markdown via Export .md and persists synthesis in sessionStorage", async () => {
    vi.mocked(notesApi.synthesizeNotes).mockResolvedValue({
      id: "syn-export-1",
      title: "Exportable Review",
      mode: "literature_review",
      language: "en",
      markdown_content: "# Exportable Review\n\nContent here.",
      interactive_badges: [],
      source_note_ids: ["note-1"],
      created_at: "2026-11-22T10:00:00Z",
      updated_at: "2026-11-22T10:00:00Z",
    });

    const createObjectUrlSpy = vi
      .spyOn(URL, "createObjectURL")
      .mockReturnValue("blob:mock-md-url");
    const revokeObjectUrlSpy = vi
      .spyOn(URL, "revokeObjectURL")
      .mockImplementation(() => {});
    const anchorClickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => {});

    try {
      renderWithQuery(<NotesHubPage />);
      await screen.findByText(/Scaled dot-product attention/i);

      fireEvent.click(screen.getByRole("button", { name: /Select Visible/i }));
      fireEvent.click(screen.getByRole("button", { name: /Synthesize/i }));
      await screen.findByText("Content here.");

      expect(sessionStorage.getItem("verischolar.notes.lastSynthesis")).toContain(
        "syn-export-1"
      );

      fireEvent.click(screen.getByRole("button", { name: /Export \.md/i }));
      expect(createObjectUrlSpy).toHaveBeenCalledTimes(1);
      expect(anchorClickSpy).toHaveBeenCalledTimes(1);
      expect(revokeObjectUrlSpy).toHaveBeenCalledWith("blob:mock-md-url");
    } finally {
      createObjectUrlSpy.mockRestore();
      revokeObjectUrlSpy.mockRestore();
      anchorClickSpy.mockRestore();
    }
  });

  it("triggers Auto-Generate Notes and opens CreateNoteDialog on + New Note", async () => {
    vi.mocked(notesApi.autoSeedNotes).mockResolvedValue({
      created_count: 4,
      skipped_papers: 1,
      processed_papers: 3,
    });
    vi.mocked(notesApi.createNote).mockResolvedValue({
      data: {
        id: "note-new-1",
        document_id: "doc-1",
        selected_text: "New manual quote",
        bounding_boxes: [],
        page_number: 2,
        user_note: "Important insight",
        tags: ["methodology"],
        frozen_snapshot: {},
        is_source_detached: false,
        version: 1,
        created_at: "2026-11-22T12:00:00Z",
        updated_at: "2026-11-22T12:00:00Z",
      },
      headers: new Headers(),
      etag: '"v1"',
    });

    renderWithQuery(<NotesHubPage />);
    await screen.findByText(/Scaled dot-product attention/i);

    fireEvent.click(screen.getByRole("button", { name: /Auto-Generate Notes/i }));
    await waitFor(() => {
      expect(notesApi.autoSeedNotes).toHaveBeenCalledWith(
        expect.objectContaining({ folder_id: null })
      );
    });
    expect(await screen.findByText(/Generated 4 notes/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /New Note/i }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toBeInTheDocument();
    expect(within(dialog).getByLabelText(/Quote/i)).toBeInTheDocument();
  });

  it("displays meta.total in header and paginates with Prev/Next when total_pages > 1", async () => {
    vi.mocked(notesApi.listNotes).mockImplementation(async (params) => {
      const page = params?.page ?? 1;
      return {
        data: page === 2 ? [mockNotes[1]] : [mockNotes[0]],
        meta: {
          total: 103,
          page,
          per_page: 100,
          total_pages: 2,
          request_id: `req-page-${page}`,
          timestamp: "",
        },
        links: { first: "", prev: null, self: "", next: null, last: "" },
      };
    });

    renderWithQuery(<NotesHubPage />);

    expect(await screen.findByText(/103 notes · 0 selected/i)).toBeInTheDocument();
    const headerCounter = screen.getByText(/103 notes · 0 selected/i);
    expect(headerCounter).toHaveClass("tabular-nums");
    expect(headerCounter).not.toHaveClass("font-mono");

    const pageIndicator = screen.getByText("Page 1 of 2");
    expect(pageIndicator).toBeInTheDocument();
    expect(pageIndicator).toHaveClass("tabular-nums");
    expect(pageIndicator).not.toHaveClass("font-mono");

    const prevBtn = screen.getByRole("button", { name: "Prev" });
    const nextBtn = screen.getByRole("button", { name: "Next" });
    expect(prevBtn).toBeDisabled();
    expect(nextBtn).not.toBeDisabled();

    fireEvent.click(nextBtn);

    await waitFor(() => {
      expect(notesApi.listNotes).toHaveBeenCalledWith(
        expect.objectContaining({ page: 2, per_page: 300 })
      );
    });
    expect(await screen.findByText("Page 2 of 2")).toBeInTheDocument();

    // Changing folder filter resets page back to 1
    await screen.findByRole("option", { name: "Transformers" });
    fireEvent.change(screen.getByLabelText("Filter by folder"), {
      target: { value: "folder-1" },
    });
    await waitFor(() => {
      expect(notesApi.listNotes).toHaveBeenCalledWith(
        expect.objectContaining({ folder_id: "folder-1", page: 1, per_page: 300 })
      );
    });
  });

  it("syncs searchInput on external ?tag= navigation (Back/Forward) without overwriting URL back via stale debounce", async () => {
    let navFn!: ReturnType<typeof useNavigate>;
    let latestLocationSearch = "";

    function NavHarness() {
      navFn = useNavigate();
      const loc = useLocation();
      latestLocationSearch = loc.search;
      return <NotesHubPage />;
    }

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/notes?tag=attention", "/notes?tag=mamba"]} initialIndex={0}>
          <Routes>
            <Route path="/notes" element={<NavHarness />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>
    );

    const searchInput = screen.getByPlaceholderText(
      "Search notes, quotes, or #tags..."
    ) as HTMLInputElement;
    expect(searchInput.value).toBe("#attention");

    await waitFor(() => {
      expect(notesApi.listNotes).toHaveBeenCalledWith(
        expect.objectContaining({ tag: "attention" })
      );
    });

    // External navigation (Forward to ?tag=mamba)
    act(() => {
      navFn(1);
    });

    await waitFor(() => {
      expect(searchInput.value).toBe("#mamba");
      expect(latestLocationSearch).toBe("?tag=mamba");
    });

    // Wait past the 250ms debounce window and ensure URL was NOT overwritten back to ?tag=attention
    await act(async () => {
      await new Promise((r) => setTimeout(r, 320));
    });
    expect(latestLocationSearch).toBe("?tag=mamba");
    expect(searchInput.value).toBe("#mamba");

    // External navigation Back to ?tag=attention, then to /notes (no tag)
    act(() => {
      navFn(-1);
    });
    await waitFor(() => {
      expect(searchInput.value).toBe("#attention");
      expect(latestLocationSearch).toBe("?tag=attention");
    });

    act(() => {
      navFn("/notes");
    });
    await waitFor(() => {
      expect(searchInput.value).toBe("");
      expect(latestLocationSearch).toBe("");
    });

    await act(async () => {
      await new Promise((r) => setTimeout(r, 320));
    });
    expect(latestLocationSearch).toBe("");
    expect(searchInput.value).toBe("");
  });

  it("cleans up window pointer listeners if unmounted mid-split-divider drag", async () => {
    const addSpy = vi.spyOn(window, "addEventListener");
    const removeSpy = vi.spyOn(window, "removeEventListener");

    try {
      const { unmount } = renderWithQuery(<NotesHubPage />);
      await screen.findByText(/Scaled dot-product attention/i);

      const separator = screen.getByRole("separator", { name: /Resize/i });
      fireEvent.pointerDown(separator, { button: 0, clientX: 400 });

      const addedEvents = addSpy.mock.calls.map(([evt]) => evt);
      expect(addedEvents).toContain("pointermove");
      expect(addedEvents).toContain("pointerup");
      expect(addedEvents).toContain("pointercancel");

      unmount();

      const removedEvents = removeSpy.mock.calls.map(([evt]) => evt);
      expect(removedEvents).toContain("pointermove");
      expect(removedEvents).toContain("pointerup");
      expect(removedEvents).toContain("pointercancel");

      // Dispatching pointermove/pointerup after unmount must not throw
      expect(() => {
        window.dispatchEvent(new Event("pointermove"));
        window.dispatchEvent(new Event("pointerup"));
      }).not.toThrow();
    } finally {
      addSpy.mockRestore();
      removeSpy.mockRestore();
    }
  });
});
