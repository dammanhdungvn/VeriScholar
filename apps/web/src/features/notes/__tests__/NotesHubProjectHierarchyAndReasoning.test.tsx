import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation, useParams } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { NotesHubPage } from "../components/NotesHubPage";
import { notesApi } from "../api/notesApi";
import { studyApi } from "../api/studyApi";
import { foldersApi } from "@/features/library/api/foldersApi";
import { documentsApi } from "@/features/documents/api/documentsApi";
import { sessionsApi } from "@/features/sessions/api/sessionsApi";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";
import { useAuthStore } from "@/features/auth/stores/useAuthStore";
import type { NoteListItemResponse } from "@/types/note";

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

vi.mock("@/features/sessions/api/sessionsApi", () => ({
  sessionsApi: {
    listSessions: vi.fn(),
    createSession: vi.fn(),
  },
}));

function ReadingSessionProbe() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const loc = useLocation();
  return (
    <div data-testid="reading-session-route">
      {`/reading/${sessionId}${loc.search}`}
    </div>
  );
}

function NotesRouteProbe() {
  const loc = useLocation();
  return (
    <>
      <div data-testid="current-pathname">{loc.pathname}</div>
      <NotesHubPage />
    </>
  );
}

function renderNotesHub(initialEntries: string[] = ["/notes"]) {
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
          <Route path="/notes" element={<NotesRouteProbe />} />
          <Route path="/reading/:sessionId" element={<ReadingSessionProbe />} />
          <Route path="*" element={<NotesRouteProbe />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

const sampleNotes: NoteListItemResponse[] = [
  {
    id: "note-1",
    document_id: "doc-1",
    document_title: "Attention Is All You Need",
    session_id: "session-1",
    session_title: "Transformer Scaling Project",
    folder_id: "folder-1",
    folder_name: "Transformers",
    highlight_color: "amber" as const,
    selected_text: "Scaled dot-product attention computes weights via softmax.",
    bounding_boxes: [[0.1, 0.2, 0.8, 0.3, 4]] as [number, number, number, number, number][],
    page_number: 4,
    user_note: "Rough note about softmax scaling",
    tags: ["attention", "transformer"],
    is_source_detached: false,
    version: 2,
    created_at: "2026-11-20T10:00:00Z",
    updated_at: "2026-11-22T10:00:00Z",
  },
  {
    id: "note-2",
    document_id: "doc-2",
    document_title: "Scaling Laws for Neural Language Models",
    session_id: "session-1",
    session_title: "Transformer Scaling Project",
    folder_id: "folder-1",
    folder_name: "Transformers",
    highlight_color: "emerald" as const,
    selected_text: "Performance depends strongly on scale and weakly on shape.",
    bounding_boxes: [],
    page_number: 2,
    user_note: "Power-law relationship",
    tags: ["scaling"],
    is_source_detached: false,
    version: 1,
    created_at: "2026-11-20T11:00:00Z",
    updated_at: "2026-11-21T11:00:00Z",
  },
  {
    id: "note-3",
    document_id: "doc-3",
    document_title: "Standalone Paper",
    session_id: null,
    session_title: null,
    folder_id: null,
    folder_name: null,
    highlight_color: "sky" as const,
    selected_text: "Standalone highlight outside any reading project.",
    bounding_boxes: [],
    page_number: 5,
    user_note: "Check standalone session creation",
    tags: ["standalone"],
    is_source_detached: false,
    version: 1,
    created_at: "2026-11-19T09:00:00Z",
    updated_at: "2026-11-19T09:00:00Z",
  },
];

describe("Study Studio Paper Grouping, Inline Note Editor, Open in Reading, and Controlled ReasoningPopover", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    sessionStorage.clear();
    useDashboardStore.setState({
      sidebarState: "expanded",
      selectedModel: "gpt-6-luna",
      reasoningEffort: "light",
      isReasoningEnabled: false,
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
        document_count: 2,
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
          filename: "scaling.pdf",
          title: "Scaling Laws for Neural Language Models",
          status: "completed",
          is_persistent: true,
          created_at: "2026-11-02T00:00:00Z",
        },
        {
          id: "doc-3",
          filename: "standalone.pdf",
          title: "Standalone Paper",
          status: "completed",
          is_persistent: true,
          created_at: "2026-11-03T00:00:00Z",
        },
      ],
      meta: { total: 3, page: 1, per_page: 100, total_pages: 1, request_id: "req-1", timestamp: "" },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });

    vi.mocked(notesApi.listNotes).mockResolvedValue({
      data: sampleNotes,
      meta: { total: 3, page: 1, per_page: 300, total_pages: 1, request_id: "req-2", timestamp: "" },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });

    vi.mocked(studyApi.listFolders).mockResolvedValue([]);
    vi.mocked(studyApi.listLessons).mockResolvedValue([]);
    vi.mocked(studyApi.listThreads).mockResolvedValue([]);
    vi.mocked(studyApi.listThreadMessages).mockResolvedValue([]);
  });

  it("groups notes flat by paper with paper-level checkboxes driving the contextual selection bar", async () => {
    renderNotesHub();

    const doc1Group = await screen.findByTestId("paper-group-doc-1");
    expect(within(doc1Group).getByText("Attention Is All You Need")).toBeInTheDocument();
    expect(screen.getByTestId("paper-group-doc-2")).toBeInTheDocument();
    expect(screen.getByTestId("paper-group-doc-3")).toBeInTheDocument();

    const paperCheckbox = within(doc1Group).getByRole("checkbox", {
      name: /Select all notes in Attention Is All You Need/i,
    });
    fireEvent.click(paperCheckbox);

    const selectionBar = screen.getByTestId("contextual-selection-bar");
    expect(selectionBar).toHaveTextContent("1 note selected · 1 paper");
    expect(within(selectionBar).getByTestId("synthesize-trigger-btn")).toBeInTheDocument();

    fireEvent.click(within(selectionBar).getByRole("button", { name: /^Clear$/i }));
    expect(screen.queryByTestId("contextual-selection-bar")).not.toBeInTheDocument();
  });

  it("expands inline note editor on click with Refine + Accept + Save and navigates on Open in Reading", async () => {
    vi.mocked(notesApi.refineNote).mockResolvedValue({
      refined_note: "Softmax normalizes scaled attention logits across keys.",
      model: "gpt-6-luna",
    });
    vi.mocked(notesApi.updateNote).mockResolvedValue({
      data: {
        ...sampleNotes[0],
        bounding_boxes: sampleNotes[0].bounding_boxes ?? [],
        user_note: "Softmax normalizes scaled attention logits across keys.",
        frozen_snapshot: {},
        version: 3,
      },
      headers: new Headers({ ETag: '"v3"' }),
      etag: '"v3"',
    });

    renderNotesHub();

    // Expand note-1 inline accordion editor
    fireEvent.click(await screen.findByTestId("note-row-body-note-1"));
    expect(screen.getByTestId("current-pathname")).toHaveTextContent("/notes");

    const editor = await screen.findByTestId("inline-note-editor-note-1");
    const textarea = within(editor).getByLabelText(/Personal Note/i);
    expect(textarea).toHaveValue("Rough note about softmax scaling");

    fireEvent.click(within(editor).getByRole("button", { name: /^Refine$/i }));
    await waitFor(() => {
      expect(notesApi.refineNote).toHaveBeenCalledWith({
        selected_text: "Scaled dot-product attention computes weights via softmax.",
        draft_note: "Rough note about softmax scaling",
      });
    });

    expect(
      await within(editor).findByText("Softmax normalizes scaled attention logits across keys.")
    ).toBeInTheDocument();
    fireEvent.click(within(editor).getByRole("button", { name: /^Accept$/i }));
    expect(textarea).toHaveValue("Softmax normalizes scaled attention logits across keys.");

    fireEvent.click(within(editor).getByRole("button", { name: /^Save$/i }));
    await waitFor(() => {
      expect(notesApi.updateNote).toHaveBeenCalledWith(
        "note-1",
        {
          user_note: "Softmax normalizes scaled attention logits across keys.",
        },
        '"v2"'
      );
    });

    fireEvent.click(within(editor).getByRole("link", { name: /Open in Reading/i }));
    expect(await screen.findByTestId("reading-session-route")).toHaveTextContent(
      "/reading/session-1?doc=doc-1&page=4&note=note-1&tab=notes"
    );
  });

  it("creates a dedicated Reading Session when Open in Reading is clicked on a standalone note without session_id", async () => {
    vi.mocked(sessionsApi.listSessions).mockResolvedValue({
      data: [],
      meta: { total: 0, page: 1, per_page: 20, total_pages: 0, request_id: "r1", timestamp: "" },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });
    vi.mocked(sessionsApi.createSession).mockResolvedValue({
      data: {
        id: "session-created-77",
        title: "Standalone Paper",
        document_ids: ["doc-3"],
        viewport_state: { page: 1, zoom_ratio: 1, scroll_top: 0 },
        active_tab: "notes",
        is_archived: false,
        version: 1,
        created_at: "2026-11-23T00:00:00Z",
        updated_at: "2026-11-23T00:00:00Z",
      },
      headers: new Headers(),
      etag: '"v1"',
    });

    renderNotesHub();
    fireEvent.click(await screen.findByTestId("note-row-body-note-3"));

    const editor = await screen.findByTestId("inline-note-editor-note-3");
    fireEvent.click(within(editor).getByRole("link", { name: /Open in Reading/i }));

    await waitFor(() => {
      expect(sessionsApi.listSessions).toHaveBeenCalledWith({
        document_id: "doc-3",
        workspace_type: "reading",
      });
      expect(sessionsApi.createSession).toHaveBeenCalledWith({
        title: "Standalone Paper",
        initial_document_ids: ["doc-3"],
      });
      expect(screen.getByTestId("reading-session-route")).toHaveTextContent(
        "/reading/session-created-77?doc=doc-3&page=5&note=note-3&tab=notes"
      );
    });
  });

  it("uses local controlled ReasoningPopover & ModelSelectorPopover in Study Assistant without mutating useDashboardStore", async () => {
    vi.mocked(studyApi.createThread).mockResolvedValue({
      id: "thread-ctrl-1",
      user_id: "usr-1",
      title: "Controlled Study Chat",
      workspace_type: "study",
      message_count: 0,
      created_at: "2026-11-24T12:00:00Z",
      updated_at: "2026-11-24T12:00:00Z",
    });
    vi.mocked(studyApi.streamThreadMessage).mockImplementation(
      async (threadId, payload, callbacks) => {
        callbacks?.onDone?.({
          thread_id: threadId,
          message_id: "msg-ctrl-1",
          content: "## Open Gaps\n\nNeeds linear-time attention verification.",
          reasoning_trace: null,
          citations: [],
          source_attributions: [],
          follow_up_suggestions: [],
          title: "Controlled Study Chat",
          model: payload.model || "gpt-6.1-sol",
        });
      }
    );

    renderNotesHub();
    await screen.findByTestId("note-row-note-1");

    const rightPane = screen.getByRole("region", { name: "Study Studio Workspace" });
    const reasoningBtn = within(rightPane).getByTestId("study-reasoning-btn");
    expect(reasoningBtn).toHaveTextContent("Medium");
    fireEvent.click(reasoningBtn);

    const popover = screen.getByTestId("reasoning-popover");
    fireEvent.click(within(popover).getByTestId("reasoning-step-extra_high"));
    expect(reasoningBtn).toHaveTextContent("Extra High");

    fireEvent.click(within(popover).getByTestId("reasoning-model-trigger"));
    fireEvent.click(screen.getByTestId("model-option-gpt-6.1-sol"));
    expect(within(rightPane).getByTestId("study-model-selector-btn")).toHaveTextContent(
      "GPT-6.1 Sol"
    );

    // CRITICAL: useDashboardStore must remain untouched!
    expect(useDashboardStore.getState().reasoningEffort).toBe("light");
    expect(useDashboardStore.getState().selectedModel).toBe("gpt-6-luna");

    // Send a message and verify payload carries local reasoning_effort & model
    const composer = within(rightPane).getByPlaceholderText(/Ask Study Assistant/i);
    fireEvent.change(composer, { target: { value: "Identify open research gaps" } });
    fireEvent.click(within(rightPane).getByRole("button", { name: /Send message/i }));

    await waitFor(() => {
      expect(studyApi.streamThreadMessage).toHaveBeenCalledWith(
        "thread-ctrl-1",
        expect.objectContaining({
          message: "Identify open research gaps",
          model: "gpt-6.1-sol",
          reasoning_effort: "extra_high",
        }),
        expect.any(Object)
      );
    });
  });
});
