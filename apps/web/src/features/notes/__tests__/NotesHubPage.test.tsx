import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useParams, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { NotesHubPage } from "../components/NotesHubPage";
import { NotesPanelContainer } from "../components/NotesPanelContainer";
import { DashboardTaskbar } from "@/features/dashboard/components/DashboardTaskbar";
import { notesApi } from "../api/notesApi";
import { studyApi } from "../api/studyApi";
import { foldersApi } from "@/features/library/api/foldersApi";
import { documentsApi } from "@/features/documents/api/documentsApi";
import { draftsApi } from "@/features/writing/api/draftsApi";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";
import { useAuthStore } from "@/features/auth/stores/useAuthStore";
import { useReaderStore } from "@/features/reader/stores/useReaderStore";
import type { StudyLessonResponse } from "@/types/study";

// Polyfill PointerEvent in jsdom so pointer drag events preserve button & clientX/clientY
if (typeof window !== "undefined" && !window.PointerEvent) {
  window.PointerEvent = window.MouseEvent as unknown as typeof PointerEvent;
}

function WritingDraftProbe() {
  const { draftId } = useParams<{ draftId: string }>();
  return <div data-testid="writing-draft-route">{`/writing/${draftId}`}</div>;
}

function ReadingRouteProbe() {
  const loc = useLocation();
  return <div data-testid="reading-route">{`${loc.pathname}${loc.search}`}</div>;
}

vi.mock("../api/notesApi", () => ({
  notesApi: {
    listNotes: vi.fn(),
    createNote: vi.fn(),
    getNoteDetail: vi.fn(),
    updateNote: vi.fn(),
    deleteNote: vi.fn(),
    refineNote: vi.fn(),
  },
}));

vi.mock("../api/studyApi", () => ({
  studyApi: {
    getScratchpad: vi.fn(),
    upsertScratchpad: vi.fn(),
    listFolders: vi.fn(),
    createFolder: vi.fn(),
    updateFolder: vi.fn(),
    deleteFolder: vi.fn(),
    listLessons: vi.fn(),
    createLesson: vi.fn(),
    getLesson: vi.fn(),
    updateLesson: vi.fn(),
    deleteLesson: vi.fn(),
    listThreads: vi.fn(),
    createThread: vi.fn(),
    listThreadMessages: vi.fn(),
    updateThread: vi.fn(),
    deleteThread: vi.fn(),
    streamThreadMessage: vi.fn(),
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
          <Route path="/reading" element={<ReadingRouteProbe />} />
          <Route path="/reading/:sessionId" element={<ReadingRouteProbe />} />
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
    folder_name: "Transformers",
    highlight_color: "amber" as const,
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
    folder_name: "State Space Models",
    highlight_color: "emerald" as const,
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

const mockLessons: StudyLessonResponse[] = [
  {
    id: "lesson-1",
    user_id: "usr-1",
    folder_id: null,
    folder_name: null,
    title: "Exportable Review",
    format_type: "literature_matrix",
    markdown_content: "# Exportable Review\n\nContent here [1].",
    source_note_ids: ["note-1"],
    source_document_ids: ["doc-1"],
    source_attributions: [
      {
        index: 1,
        document_id: "doc-1",
        document_title: "Attention Is All You Need",
        page_number: 4,
        bounding_boxes: [[0.1, 0.2, 0.8, 0.3, 4]],
        snippet: "Scaled dot-product attention computes weights via softmax.",
        citation_label: "[1]",
      },
    ],
    created_at: "2026-11-22T10:00:00Z",
    updated_at: "2026-11-22T10:00:00Z",
  },
];

describe("NotesHubPage & Study Studio Navigation", () => {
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
      meta: { total: 2, page: 1, per_page: 300, total_pages: 1, request_id: "req-2", timestamp: "" },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });

    vi.mocked(studyApi.getScratchpad).mockResolvedValue({
      id: null,
      user_id: "usr-1",
      document_id: "doc-99",
      content: "",
      created_at: null,
      updated_at: null,
    });
    vi.mocked(studyApi.listFolders).mockResolvedValue([]);
    vi.mocked(studyApi.listLessons).mockResolvedValue(mockLessons);
    vi.mocked(studyApi.listThreads).mockResolvedValue([]);
    vi.mocked(studyApi.listThreadMessages).mockResolvedValue([]);
  });

  it("renders /notes Study Studio with Notes/Lessons tabs, Study Assistant immediately, and zero legacy clutter", async () => {
    renderWithQuery(<NotesHubPage />);

    expect(await screen.findByRole("tab", { name: /Notes \(2\)/i })).toBeInTheDocument();
    expect(await screen.findByRole("tab", { name: /Lessons \(1\)/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /New Note/i })).toBeInTheDocument();
    expect(screen.getByText("Study Assistant")).toBeInTheDocument();
    expect(screen.getByText("GPT-6 Luna")).toBeInTheDocument();

    expect(
      screen.getByText(/Scaled dot-product attention computes weights via softmax\./i)
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Selective state spaces filter irrelevant context in linear time\./i)
    ).toBeInTheDocument();

    // Legacy clutter removed
    expect(screen.queryByRole("button", { name: /Auto-Generate Notes/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Select Visible/i })).not.toBeInTheDocument();
    expect(screen.queryByText(/Note Inspector & Synthesis/i)).not.toBeInTheDocument();
  });

  it("forwards URL query filters to notesApi.listNotes and opens CreateNoteDialog on + New", async () => {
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

    fireEvent.click(screen.getByRole("button", { name: /New Note/i }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toBeInTheDocument();
    expect(within(dialog).getByLabelText(/Quote/i)).toBeInTheDocument();
  });

  it("opens LessonDocumentPane, exports .md, sends to Writing, and jumps to Reading with reader store sync", async () => {
    vi.mocked(draftsApi.createDraft).mockResolvedValue({
      id: "draft-new-42",
      user_id: "usr-1",
      title: "Exportable Review",
      content: "\\documentclass{article}...",
      format: "latex",
      version: 1,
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
      fireEvent.click(await screen.findByRole("tab", { name: /Lessons \(1\)/i }));
      fireEvent.click(await screen.findByTestId("lesson-card-lesson-1"));

      const docPane = screen.getByTestId("lesson-document-pane");
      expect(within(docPane).getByDisplayValue("Exportable Review")).toBeInTheDocument();

      // Export .md
      fireEvent.click(within(docPane).getByRole("button", { name: /Export \.md/i }));
      expect(createObjectUrlSpy).toHaveBeenCalledTimes(1);
      expect(anchorClickSpy).toHaveBeenCalledTimes(1);
      expect(revokeObjectUrlSpy).toHaveBeenCalledWith("blob:mock-md-url");

      // Expand Sources cabinet drawer & click source paper pill -> syncs reader store & navigates to /reading
      useReaderStore.getState().resetReader();
      const sourceStrip = within(docPane).getByTestId("lesson-source-papers-strip");
      fireEvent.click(within(sourceStrip).getByRole("button", { name: /Sources/i }));
      fireEvent.click(
        within(sourceStrip).getByRole("button", { name: /Attention Is All You Need/i })
      );
      expect(useReaderStore.getState().activeDocumentId).toBe("doc-1");
      expect(useReaderStore.getState().openDocumentIds).toEqual(["doc-1"]);
      expect(useReaderStore.getState().currentPage).toBe(4);
      expect(screen.getByTestId("reading-route")).toHaveTextContent(
        "/reading?doc=doc-1&page=4"
      );
    } finally {
      createObjectUrlSpy.mockRestore();
      revokeObjectUrlSpy.mockRestore();
      anchorClickSpy.mockRestore();
    }
  });

  it("creates a LaTeX draft via draftsApi.createDraft and navigates to /writing/<draftId> on Lesson Send to Writing", async () => {
    vi.mocked(draftsApi.createDraft).mockResolvedValue({
      id: "draft-new-42",
      user_id: "usr-1",
      title: "Exportable Review",
      content: "\\documentclass{article}...",
      format: "latex",
      version: 1,
      created_at: "2026-11-22T10:00:00Z",
      updated_at: "2026-11-22T10:00:00Z",
    });

    renderWithQuery(<NotesHubPage />);
    fireEvent.click(await screen.findByRole("tab", { name: /Lessons \(1\)/i }));
    fireEvent.click(await screen.findByTestId("lesson-card-lesson-1"));

    const docPane = screen.getByTestId("lesson-document-pane");
    fireEvent.click(within(docPane).getByRole("button", { name: /Send to Writing/i }));

    await waitFor(() => {
      expect(draftsApi.createDraft).toHaveBeenCalledWith(
        expect.objectContaining({
          title: "Exportable Review",
          format: "latex",
          content: expect.stringContaining("\\documentclass{article}"),
        })
      );
      expect(screen.getByTestId("writing-draft-route")).toHaveTextContent(
        "/writing/draft-new-42"
      );
    });
  });

  it("renders Notes navigation link in DashboardTaskbar and Study Studio link in NotesPanelContainer", async () => {
    renderWithQuery(<DashboardTaskbar />);
    const notesLink = screen.getByTestId("nav-notes-link");
    expect(notesLink).toHaveAttribute("href", "/notes");
    expect(notesLink).toHaveTextContent("Notes");

    renderWithQuery(<NotesPanelContainer documentId="doc-99" />);
    const studyStudioLink = await screen.findByRole("link", { name: /Study Studio/i });
    expect(studyStudioLink).toHaveAttribute("href", "/notes?doc=doc-99");
  });

  it("resizes split pane via keyboard ArrowRight/ArrowLeft on separator and persists splitRatio", async () => {
    renderWithQuery(<NotesHubPage />);
    await screen.findByText(/Scaled dot-product attention/i);

    const separator = screen.getByRole("separator", { name: /Resize/i });
    const leftPane = screen.getByRole("region", { name: "Research Notes Collection" });

    expect(separator).toHaveAttribute("aria-valuenow", "42");
    expect(leftPane.style.width).toBe("42%");

    fireEvent.keyDown(separator, { key: "ArrowRight" });
    expect(separator).toHaveAttribute("aria-valuenow", "44");
    expect(leftPane.style.width).toBe("44%");
    expect(localStorage.getItem("verischolar.notes.splitRatio")).toBe("44");

    fireEvent.keyDown(separator, { key: "ArrowLeft" });
    fireEvent.keyDown(separator, { key: "ArrowLeft" });
    expect(separator).toHaveAttribute("aria-valuenow", "40");
    expect(localStorage.getItem("verischolar.notes.splitRatio")).toBe("40");

    fireEvent.doubleClick(separator);
    expect(separator).toHaveAttribute("aria-valuenow", "42");
    expect(localStorage.getItem("verischolar.notes.splitRatio")).toBe("42");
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
