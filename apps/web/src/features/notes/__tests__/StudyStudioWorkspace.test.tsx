import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useParams, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { NotesHubPage } from "../components/NotesHubPage";
import { StudyAssistantPane } from "../components/StudyAssistantPane";
import { LessonDocumentPane } from "../components/LessonDocumentPane";
import { notesApi } from "../api/notesApi";
import { studyApi } from "../api/studyApi";
import { STUDY_QUERY_KEYS } from "../hooks/useStudyQueries";
import { foldersApi } from "@/features/library/api/foldersApi";
import { documentsApi } from "@/features/documents/api/documentsApi";
import { draftsApi } from "@/features/writing/api/draftsApi";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";
import { useAuthStore } from "@/features/auth/stores/useAuthStore";
import type { NoteListItemResponse } from "@/types/note";
import type {
  LessonFolderResponse,
  StudyLessonResponse,
  StudyMessageResponse,
  StudyThreadResponse,
} from "@/types/study";

vi.mock("../api/notesApi", () => ({
  notesApi: {
    listNotes: vi.fn(),
    createNote: vi.fn(),
    updateNote: vi.fn(),
    deleteNote: vi.fn(),
    refineNote: vi.fn(),
    getNoteDetail: vi.fn(),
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

vi.mock("@/features/writing/api/draftsApi", () => ({
  draftsApi: {
    createDraft: vi.fn(),
  },
}));

function WritingRouteProbe() {
  const { draftId } = useParams<{ draftId: string }>();
  return <div data-testid="writing-route">{`/writing/${draftId}`}</div>;
}

function ReadingRouteProbe() {
  const loc = useLocation();
  return <div data-testid="reading-route">{`${loc.pathname}${loc.search}`}</div>;
}

function renderStudyStudio(initialEntries: string[] = ["/notes"]) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  return {
    queryClient,
    ...render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={initialEntries}>
          <Routes>
            <Route path="/notes" element={<NotesHubPage />} />
            <Route path="/writing/:draftId" element={<WritingRouteProbe />} />
            <Route path="/reading" element={<ReadingRouteProbe />} />
            <Route path="/reading/:sessionId" element={<ReadingRouteProbe />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>
    ),
  };
}

const mockNotes: NoteListItemResponse[] = [
  {
    id: "note-1",
    document_id: "doc-1",
    document_title: "Attention Is All You Need",
    session_id: "sess-1",
    session_title: "Transformers Study",
    folder_id: "dom-1",
    folder_name: "Transformers",
    highlight_color: "amber",
    selected_text: "Scaled dot-product attention scales by 1/sqrt(d_k) before softmax.",
    bounding_boxes: [[0.1, 0.2, 0.8, 0.3, 4]],
    page_number: 4,
    user_note: "Prevents softmax gradient saturation",
    tags: ["attention"],
    is_source_detached: false,
    version: 1,
    created_at: "2026-11-24T09:00:00Z",
    updated_at: "2026-11-24T09:00:00Z",
  },
  {
    id: "note-2",
    document_id: "doc-2",
    document_title: "Mamba: Linear-Time Sequence Modeling",
    session_id: "sess-2",
    session_title: "SSM Study",
    folder_id: "dom-2",
    folder_name: "State Space Models",
    highlight_color: "emerald",
    selected_text: "Selective state spaces filter irrelevant context in O(N) linear time.",
    bounding_boxes: [[0.15, 0.25, 0.85, 0.35, 7]],
    page_number: 7,
    user_note: "Linear complexity vs quadratic self-attention",
    tags: ["ssm"],
    is_source_detached: false,
    version: 1,
    created_at: "2026-11-24T09:30:00Z",
    updated_at: "2026-11-24T09:30:00Z",
  },
];

const mockFolders: LessonFolderResponse[] = [
  {
    id: "lfolder-1",
    user_id: "usr-1",
    name: "Transformers",
    display_order: 0,
    lesson_count: 0,
    created_at: "2026-11-20T09:00:00Z",
    updated_at: "2026-11-20T09:00:00Z",
  },
  {
    id: "lfolder-2",
    user_id: "usr-1",
    name: "Exam Prep",
    display_order: 1,
    lesson_count: 0,
    created_at: "2026-11-21T09:00:00Z",
    updated_at: "2026-11-21T09:00:00Z",
  },
];

describe("Study Studio Workspace", () => {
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
        id: "dom-1",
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
        id: "dom-2",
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
      meta: { total: 2, page: 1, per_page: 100, total_pages: 1, request_id: "req-d", timestamp: "" },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });

    vi.mocked(notesApi.listNotes).mockResolvedValue({
      data: mockNotes,
      meta: { total: 2, page: 1, per_page: 300, total_pages: 1, request_id: "req-n", timestamp: "" },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });

    vi.mocked(studyApi.listFolders).mockResolvedValue(mockFolders);
    vi.mocked(studyApi.listLessons).mockResolvedValue([]);
    vi.mocked(studyApi.listThreads).mockResolvedValue([
      {
        id: "thread-recent-1",
        user_id: "usr-1",
        title: "Attention vs SSM Complexity",
        workspace_type: "study",
        message_count: 4,
        created_at: "2026-11-23T10:00:00Z",
        updated_at: "2026-11-24T10:00:00Z",
      },
    ]);
    vi.mocked(studyApi.listThreadMessages).mockResolvedValue([]);
  });

  it("test_notes_hub_renders_study_assistant_immediately_with_no_empty_right_pane", async () => {
    expect(StudyAssistantPane).toBeDefined();
    expect(LessonDocumentPane).toBeDefined();

    renderStudyStudio();

    // Study Assistant is immediately visible on landing with 0 selected notes
    expect(screen.getByText("Study Assistant")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /New Chat/i })).toBeInTheDocument();
    expect(screen.getByTestId("thread-switcher-trigger")).toBeInTheDocument();

    // Model selector (GPT-6 Luna default) + ReasoningPopover (Light / Medium / High / Extra High)
    const modelBtn = screen.getByTestId("study-model-selector-btn");
    expect(modelBtn).toHaveTextContent("GPT-6 Luna");
    fireEvent.click(modelBtn);
    expect(screen.getByTestId("model-selector-popover")).toBeInTheDocument();
    expect(screen.getByTestId("model-option-gpt-6-luna")).toBeInTheDocument();
    expect(screen.getByTestId("model-option-gpt-6.1-terra")).toBeInTheDocument();
    expect(screen.getByTestId("model-option-gpt-6.1-sol")).toBeInTheDocument();
    expect(screen.getByTestId("model-option-gpt-6-astra")).toBeInTheDocument();
    fireEvent.click(screen.getByTestId("model-option-gpt-6.1-sol"));
    expect(modelBtn).toHaveTextContent("GPT-6.1 Sol");

    const reasoningBtn = screen.getByTestId("study-reasoning-btn");
    fireEvent.click(reasoningBtn);
    const reasoningPopover = screen.getByTestId("reasoning-popover");
    expect(within(reasoningPopover).getByTestId("reasoning-step-light")).toBeInTheDocument();
    expect(within(reasoningPopover).getByTestId("reasoning-step-medium")).toBeInTheDocument();
    expect(within(reasoningPopover).getByTestId("reasoning-step-high")).toBeInTheDocument();
    expect(within(reasoningPopover).getByTestId("reasoning-step-extra_high")).toBeInTheDocument();
    fireEvent.click(within(reasoningPopover).getByTestId("reasoning-step-high"));
    expect(reasoningBtn).toHaveTextContent("High");

    // Local controlled state must NOT mutate global useDashboardStore
    expect(useDashboardStore.getState().selectedModel).toBe("gpt-6-luna");
    expect(useDashboardStore.getState().reasoningEffort).toBe("light");

    // Recent study chat appears in empty state
    expect(await screen.findByText("Continue a recent study chat")).toBeInTheDocument();
    expect(screen.getByText("Attention vs SSM Complexity")).toBeInTheDocument();

    // Legacy clutter MUST NOT exist
    expect(screen.queryByText(/Note Inspector & Synthesis/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Auto-Generate Notes/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Select Visible/i })).not.toBeInTheDocument();
    expect(screen.queryByTestId("contextual-selection-bar")).not.toBeInTheDocument();
  });

  it("test_selecting_notes_reveals_contextual_synthesize_popover_with_80_20_options", async () => {
    const createdThread: StudyThreadResponse = {
      id: "thread-syn-1",
      user_id: "usr-1",
      title: "80/20 Study Guide",
      workspace_type: "study",
      message_count: 0,
      created_at: "2026-11-24T12:00:00Z",
      updated_at: "2026-11-24T12:00:00Z",
    };
    vi.mocked(studyApi.createThread).mockResolvedValue(createdThread);
    vi.mocked(studyApi.streamThreadMessage).mockImplementation(
      async (_threadId, _payload, callbacks) => {
        callbacks?.onThinking?.({
          stage: "retrieving",
          content: "Inspecting 2 selected notes across 2 papers...",
        });
        callbacks?.onToken?.({
          token: "# 80/20 Scaling & Attention Playbook\n\nCore takeaway: Softmax scaling prevents gradient saturation [1], while Mamba achieves O(N) scan [2].",
          content:
            "# 80/20 Scaling & Attention Playbook\n\nCore takeaway: Softmax scaling prevents gradient saturation [1], while Mamba achieves O(N) scan [2].",
        });
        callbacks?.onDone?.({
          thread_id: "thread-syn-1",
          message_id: "msg-assistant-1",
          content:
            "# 80/20 Scaling & Attention Playbook\n\nCore takeaway: Softmax scaling prevents gradient saturation [1], while Mamba achieves O(N) scan [2].",
          reasoning_trace: "Inspecting 2 selected notes across 2 papers...",
          citations: [
            {
              index: 1,
              document_id: "doc-1",
              document_title: "Attention Is All You Need",
              page_number: 4,
              snippet: "Scaled dot-product attention scales by 1/sqrt(d_k) before softmax.",
              citation_label: "[1]",
            },
            {
              index: 2,
              document_id: "doc-2",
              document_title: "Mamba: Linear-Time Sequence Modeling",
              page_number: 7,
              snippet: "Selective state spaces filter irrelevant context in O(N) linear time.",
              citation_label: "[2]",
            },
          ],
          source_attributions: [
            {
              index: 1,
              document_id: "doc-1",
              document_title: "Attention Is All You Need",
              page_number: 4,
              snippet: "Scaled dot-product attention scales by 1/sqrt(d_k) before softmax.",
              citation_label: "[1]",
            },
            {
              index: 2,
              document_id: "doc-2",
              document_title: "Mamba: Linear-Time Sequence Modeling",
              page_number: 7,
              snippet: "Selective state spaces filter irrelevant context in O(N) linear time.",
              citation_label: "[2]",
            },
          ],
          follow_up_suggestions: ["Compare memory complexity during decoding"],
          title: "80/20 Scaling & Attention Playbook",
          model: "gpt-6-luna",
        });
      }
    );

    renderStudyStudio();

    // Wait for notes to render on the left
    await screen.findByTestId("note-checkbox-note-1");

    // Check 2 notes across 2 papers
    fireEvent.click(screen.getByTestId("note-checkbox-note-1"));
    fireEvent.click(screen.getByTestId("note-checkbox-note-2"));

    // Contextual selection bar appears
    const selectionBar = screen.getByTestId("contextual-selection-bar");
    expect(selectionBar).toHaveTextContent("2 notes selected · 2 papers");

    // Click Synthesize -> opens SynthesizeOptionsPopover
    fireEvent.click(within(selectionBar).getByTestId("synthesize-trigger-btn"));
    const popover = screen.getByTestId("synthesize-options-popover");

    // All 5 Format options visible in the initially open Format drawer
    expect(within(popover).getAllByRole("button", { name: /80\/20 Study Guide/i }).length).toBeGreaterThanOrEqual(1);
    expect(within(popover).getByRole("button", { name: /Literature Review Matrix/i })).toBeInTheDocument();
    expect(within(popover).getByRole("button", { name: /Math & Algorithm Breakdown/i })).toBeInTheDocument();
    expect(within(popover).getByRole("button", { name: /Active Recall & Defense Q&A/i })).toBeInTheDocument();
    expect(within(popover).getByRole("button", { name: /Research Gaps & Open Questions/i })).toBeInTheDocument();

    // Opening Depth drawer closes Format drawer and reveals Depth pills
    fireEvent.click(within(popover).getByTestId("synthesize-drawer-depth"));
    expect(within(popover).queryByRole("button", { name: /Literature Review Matrix/i })).not.toBeInTheDocument();
    expect(within(popover).getByRole("button", { name: /Executive Concise/i })).toBeInTheDocument();
    expect(within(popover).getAllByRole("button", { name: /Balanced Academic/i }).length).toBeGreaterThanOrEqual(1);
    expect(within(popover).getByRole("button", { name: /Deep Technical/i })).toBeInTheDocument();
    fireEvent.click(within(popover).getByRole("button", { name: /Deep Technical/i }));

    // Opening Language drawer closes Depth drawer and reveals Language pills
    fireEvent.click(within(popover).getByTestId("synthesize-drawer-language"));
    expect(within(popover).queryByRole("button", { name: /Executive Concise/i })).not.toBeInTheDocument();
    expect(within(popover).getAllByRole("button", { name: /Auto/i }).length).toBeGreaterThanOrEqual(1);
    expect(within(popover).getByRole("button", { name: /^English$/i })).toBeInTheDocument();
    expect(within(popover).getByRole("button", { name: /^Vietnamese$/i })).toBeInTheDocument();
    fireEvent.click(within(popover).getByRole("button", { name: /^English$/i }));

    // Opening Custom Focus drawer closes Language drawer and reveals Focus input
    fireEvent.click(within(popover).getByTestId("synthesize-drawer-focus"));
    expect(within(popover).queryByRole("button", { name: /^Vietnamese$/i })).not.toBeInTheDocument();
    const customFocusInput = within(popover).getByLabelText(/Custom Focus/i);
    fireEvent.change(customFocusInput, {
      target: { value: "Contrast KV-cache vs recurrent state memory" },
    });

    // Click Run Synthesis
    fireEvent.click(within(popover).getByRole("button", { name: /Run Synthesis/i }));

    await waitFor(() => {
      expect(studyApi.streamThreadMessage).toHaveBeenCalledWith(
        "thread-syn-1",
        expect.objectContaining({
          selected_note_ids: ["note-1", "note-2"],
          synthesis_config: {
            format_type: "80_20_guide",
            depth: "deep_technical",
            language: "en",
            custom_focus: "Contrast KV-cache vs recurrent state memory",
          },
          model: "gpt-6-luna",
          reasoning_effort: "medium",
        }),
        expect.any(Object)
      );
    });

    // Streamed reply renders in Study Assistant with per-message actions
    expect(
      await screen.findByText("80/20 Scaling & Attention Playbook")
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Save as Lesson/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Copy Markdown/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Send to Writing/i })).toBeInTheDocument();
  });

  it("test_save_as_lesson_and_lesson_document_revise_loop_preserves_chat_thread", async () => {
    const savedLessons: StudyLessonResponse[] = [];
    vi.mocked(studyApi.listLessons).mockImplementation(async () => [...savedLessons]);

    const existingThread: StudyThreadResponse = {
      id: "thread-loop-1",
      user_id: "usr-1",
      title: "Transformer Scaling Synthesis",
      workspace_type: "study",
      message_count: 2,
      created_at: "2026-11-24T10:00:00Z",
      updated_at: "2026-11-24T11:00:00Z",
    };
    const threadMessages: StudyMessageResponse[] = [
      {
        id: "msg-u-1",
        user_id: "usr-1",
        thread_id: "thread-loop-1",
        role: "user",
        content: "Synthesize my attention notes into an 80/20 guide.",
        reasoning_trace: null,
        selected_note_ids: ["note-1"],
        synthesis_config: { format_type: "80_20_guide", depth: "balanced", language: "en" },
        source_attributions: [],
        follow_up_suggestions: [],
        created_at: "2026-11-24T11:00:00Z",
        updated_at: "2026-11-24T11:00:00Z",
      },
      {
        id: "msg-a-1",
        user_id: "usr-1",
        thread_id: "thread-loop-1",
        role: "assistant",
        content: "# Attention Core Playbook\n\nKey equation: softmax(QK^T / sqrt(d_k))V [1].",
        reasoning_trace: null,
        selected_note_ids: ["note-1"],
        synthesis_config: { format_type: "80_20_guide", depth: "balanced", language: "en" },
        source_attributions: [
          {
            index: 1,
            document_id: "doc-1",
            document_title: "Attention Is All You Need",
            page_number: 4,
            snippet: "Scaled dot-product attention scales by 1/sqrt(d_k) before softmax.",
            citation_label: "[1]",
          },
        ],
        follow_up_suggestions: [],
        created_at: "2026-11-24T11:00:05Z",
        updated_at: "2026-11-24T11:00:05Z",
      },
    ];

    vi.mocked(studyApi.listThreads).mockResolvedValue([existingThread]);
    vi.mocked(studyApi.listThreadMessages).mockResolvedValue(threadMessages);

    vi.mocked(studyApi.createLesson).mockImplementation(async (payload) => {
      const created: StudyLessonResponse = {
        id: "lesson-saved-1",
        user_id: "usr-1",
        folder_id: payload.folder_id ?? null,
        folder_name: payload.folder_id === "lfolder-1" ? "Transformers" : null,
        title: payload.title,
        format_type: payload.format_type ?? "80_20_guide",
        markdown_content: payload.markdown_content ?? "",
        source_note_ids: payload.source_note_ids ?? [],
        source_document_ids: payload.source_document_ids ?? [],
        source_attributions: payload.source_attributions ?? [],
        created_at: "2026-11-24T12:10:00Z",
        updated_at: "2026-11-24T12:10:00Z",
      };
      savedLessons.push(created);
      return created;
    });

    vi.mocked(studyApi.streamThreadMessage).mockImplementation(
      async (threadId, payload, callbacks) => {
        callbacks?.onDone?.({
          thread_id: threadId,
          message_id: "msg-a-2",
          content: "# Attention Core Playbook (Revised)\n\nAdded variance derivation proof.",
          reasoning_trace: null,
          citations: [],
          source_attributions: [],
          follow_up_suggestions: [],
          title: "Transformer Scaling Synthesis",
          model: payload.model || "gpt-6-luna",
        });
      }
    );

    vi.mocked(studyApi.updateLesson).mockImplementation(async (lessonId, payload) => {
      const target = savedLessons.find((l) => l.id === lessonId)!;
      const updated: StudyLessonResponse = {
        ...target,
        title: payload.title ?? target.title,
        markdown_content: payload.markdown_content ?? target.markdown_content,
        updated_at: "2026-11-24T12:15:00Z",
      };
      savedLessons[0] = updated;
      return updated;
    });

    renderStudyStudio();

    // Open recent chat thread so we have an active thread with assistant message
    const recentChatBtn = await screen.findByText("Transformer Scaling Synthesis");
    fireEvent.click(recentChatBtn);

    expect(await screen.findByText("Attention Core Playbook")).toBeInTheDocument();

    // Click "Save as Lesson" on assistant reply
    fireEvent.click(screen.getByRole("button", { name: /Save as Lesson/i }));

    const modal = screen.getByRole("dialog", { name: /Save as Study Lesson/i });
    const titleInput = within(modal).getByLabelText(/Lesson Title/i);
    expect(titleInput).toHaveValue("Attention Core Playbook");

    // Pick Transformers folder and submit
    const folderSelect = within(modal).getByLabelText(/^Folder$/i);
    fireEvent.change(folderSelect, { target: { value: "lfolder-1" } });
    fireEvent.click(within(modal).getByRole("button", { name: /Save Lesson/i }));

    await waitFor(() => {
      expect(studyApi.createLesson).toHaveBeenCalledWith(
        expect.objectContaining({
          title: "Attention Core Playbook",
          folder_id: "lfolder-1",
          format_type: "80_20_guide",
          markdown_content: expect.stringContaining("softmax(QK^T / sqrt(d_k))V"),
        })
      );
    });

    // Switch left tab to Lessons and verify the newly saved lesson appears
    fireEvent.click(screen.getByRole("tab", { name: /Lessons/i }));
    const lessonCard = await screen.findByTestId("lesson-card-lesson-saved-1");
    expect(lessonCard).toHaveTextContent("Attention Core Playbook");

    // Click lesson -> opens LessonDocumentPane with Document | Study Assistant switcher & Preview | Edit
    fireEvent.click(lessonCard);

    expect(screen.getByTestId("right-pane-mode-switcher")).toBeInTheDocument();
    expect(screen.getByTestId("lesson-document-pane")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Preview$/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Edit$/i })).toBeInTheDocument();

    // Toggle Edit mode works
    fireEvent.click(screen.getByRole("button", { name: /^Edit$/i }));
    expect(screen.getByLabelText(/Lesson markdown editor/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /^Preview$/i }));

    // Click "Revise with AI" -> switches right pane back to Study Assistant preserving active thread ID AND pinning activeLessonId!
    fireEvent.click(screen.getByRole("button", { name: /Revise with AI/i }));

    // Active revision banner appears AND previous conversation message is STILL preserved!
    const revisionBanner = screen.getByTestId("active-revision-banner");
    expect(revisionBanner).toHaveTextContent("Revising: Attention Core Playbook");
    expect(screen.getByText("Synthesize my attention notes into an 80/20 guide.")).toBeInTheDocument();

    // Send a revision prompt -> MUST use the SAME preserved thread ID ("thread-loop-1") AND active_lesson_id ("lesson-saved-1")!
    const composer = screen.getByLabelText("Ask Study Assistant");
    fireEvent.change(composer, { target: { value: "Add a variance derivation proof" } });
    fireEvent.click(screen.getByRole("button", { name: /Send message/i }));

    await waitFor(() => {
      expect(studyApi.streamThreadMessage).toHaveBeenCalledWith(
        "thread-loop-1",
        expect.objectContaining({
          message: "Add a variance derivation proof",
          active_lesson_id: "lesson-saved-1",
        }),
        expect.any(Object)
      );
    });

    // Revised reply shows "Update Lesson" button -> clicking updates lesson in place
    expect(await screen.findByText("Attention Core Playbook (Revised)")).toBeInTheDocument();
    const updateButtons = screen.getAllByRole("button", { name: /Update Lesson/i });
    fireEvent.click(updateButtons[updateButtons.length - 1]);

    await waitFor(() => {
      expect(studyApi.updateLesson).toHaveBeenCalledWith(
        "lesson-saved-1",
        expect.objectContaining({
          markdown_content: expect.stringContaining("Added variance derivation proof"),
        })
      );
    });

    // Send to Writing from assistant reply creates LaTeX draft & navigates to /writing/<id>
    vi.mocked(draftsApi.createDraft).mockResolvedValue({
      id: "draft-study-99",
      user_id: "usr-1",
      title: "Attention Core Playbook (Revised)",
      content: "\\documentclass{article}...",
      format: "latex",
      version: 1,
      created_at: "2026-11-24T12:20:00Z",
      updated_at: "2026-11-24T12:20:00Z",
    });

    const writingButtons = screen.getAllByRole("button", { name: /Send to Writing/i });
    fireEvent.click(writingButtons[writingButtons.length - 1]);

    await waitFor(() => {
      expect(draftsApi.createDraft).toHaveBeenCalledWith(
        expect.objectContaining({
          title: "Attention Core Playbook (Revised)",
          format: "latex",
          content: expect.stringContaining("\\documentclass{article}"),
        })
      );
      expect(screen.getByTestId("writing-route")).toHaveTextContent(
        "/writing/draft-study-99"
      );
    });
  });

  it("test_reasoning_deltas_concatenate_without_newlines_and_retrieving_stage_does_not_pollute_reasoning_trace", async () => {
    vi.mocked(studyApi.createThread).mockResolvedValue({
      id: "thread-think-1",
      user_id: "usr-1",
      title: "New Study Chat",
      workspace_type: "study",
      message_count: 0,
      created_at: "2026-11-24T12:00:00Z",
      updated_at: "2026-11-24T12:00:00Z",
    });

    let releaseAfterRetrieving!: () => void;
    const retrievingGate = new Promise<void>((resolve) => {
      releaseAfterRetrieving = resolve;
    });

    vi.mocked(studyApi.streamThreadMessage).mockImplementation(
      async (threadId, _payload, callbacks) => {
        callbacks?.onThinking?.({
          stage: "retrieving",
          content: "Retrieving selected notes...",
        });
        await retrievingGate;
        callbacks?.onThinking?.({ stage: "reasoning", content: "Scaled " });
        callbacks?.onThinking?.({ stage: "reasoning", content: "dot-product " });
        callbacks?.onThinking?.({ stage: "reasoning", content: "prevents saturation." });
        callbacks?.onToken?.({
          token: "Final grounded answer.",
          content: "Final grounded answer.",
        });
        callbacks?.onDone?.({
          thread_id: threadId,
          message_id: "msg-think-1",
          content: "Final grounded answer.",
          reasoning_trace: null,
          citations: [],
          source_attributions: [],
          follow_up_suggestions: [],
          title: "Scaled Dot-Product Attention",
          model: "gpt-6-luna",
        });
      }
    );

    renderStudyStudio();

    const composer = screen.getByLabelText("Ask Study Assistant");
    fireEvent.change(composer, { target: { value: "Explain attention scaling" } });
    fireEvent.click(screen.getByRole("button", { name: /Send message/i }));

    // During stage: "retrieving", status label is shown in toggle without polluting reasoning content
    await waitFor(() => {
      expect(screen.getByTestId("reasoning-toggle")).toHaveTextContent(
        "Retrieving selected notes..."
      );
    });
    expect(screen.getByTestId("reasoning-content").textContent ?? "").not.toContain(
      "Retrieving selected notes..."
    );

    // Release reasoning token deltas + done
    releaseAfterRetrieving();

    expect(await screen.findByText("Final grounded answer.")).toBeInTheDocument();

    // Expand completed ThinkingBlock to inspect accumulated reasoning_trace
    fireEvent.click(screen.getByTestId("reasoning-toggle"));
    const reasoningContent = screen.getByTestId("reasoning-content");
    expect(reasoningContent.textContent).toBe("Scaled dot-product prevents saturation.");
    expect(reasoningContent.textContent).not.toContain("Retrieving selected notes...");
    expect(reasoningContent.textContent).not.toContain("\n");
  });

  it("test_thread_creation_uses_empty_payload_for_auto_titling_and_onDone_invalidates_thread_messages", async () => {
    vi.mocked(studyApi.createThread).mockResolvedValue({
      id: "thread-auto-1",
      user_id: "usr-1",
      title: "New Study Chat",
      workspace_type: "study",
      message_count: 0,
      created_at: "2026-11-24T12:00:00Z",
      updated_at: "2026-11-24T12:00:00Z",
    });

    vi.mocked(studyApi.streamThreadMessage).mockImplementation(
      async (threadId, _payload, callbacks) => {
        callbacks?.onThinking?.({
          stage: "retrieving",
          content: "Retrieving selected notes...",
        });
        callbacks?.onToken?.({
          token: "Synthesized explanation.",
          content: "Synthesized explanation.",
        });
        callbacks?.onDone?.({
          thread_id: threadId,
          message_id: "msg-auto-1",
          content: "Synthesized explanation.",
          reasoning_trace: null,
          citations: [],
          source_attributions: [],
          follow_up_suggestions: [],
          title: "Attention Scaling Insights",
          model: "gpt-6-luna",
        });
      }
    );

    const { queryClient } = renderStudyStudio();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const composer = screen.getByLabelText("Ask Study Assistant");
    fireEvent.change(composer, {
      target: {
        value:
          "Compare scaled dot-product attention variance stabilization against selective state space models",
      },
    });
    fireEvent.click(screen.getByRole("button", { name: /Send message/i }));

    expect(await screen.findByText("Synthesized explanation.")).toBeInTheDocument();

    // Backend Turn-1 auto-titling requires creating the thread with {} (default placeholder)
    expect(studyApi.createThread).toHaveBeenCalledWith({});

    // Only retrieving stage occurred (no reasoning deltas), so reasoning accordion must not render
    expect(screen.queryByTestId("reasoning-accordion")).not.toBeInTheDocument();

    // onDone invalidates both threads list and this thread's messages query
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: STUDY_QUERY_KEYS.threads(),
    });
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: STUDY_QUERY_KEYS.threadMessages("thread-auto-1"),
    });
  });

  it("test_update_lesson_and_send_to_writing_rejections_surface_alert_without_unhandled_rejection", async () => {
    const unhandledRejections: unknown[] = [];
    const onUnhandled = (event: PromiseRejectionEvent) => {
      unhandledRejections.push(event.reason);
    };
    window.addEventListener("unhandledrejection", onUnhandled);

    try {
      const savedLesson: StudyLessonResponse = {
        id: "lesson-err-1",
        user_id: "usr-1",
        folder_id: "lfolder-1",
        folder_name: "Transformers",
        title: "Attention Core Playbook",
        format_type: "80_20_guide",
        markdown_content: "# Attention Core Playbook\n\nInitial content.",
        source_note_ids: ["note-1"],
        source_document_ids: ["doc-1"],
        source_attributions: [],
        created_at: "2026-11-24T10:00:00Z",
        updated_at: "2026-11-24T10:00:00Z",
      };
      const existingThread: StudyThreadResponse = {
        id: "thread-err-1",
        user_id: "usr-1",
        title: "Revision Error Thread",
        workspace_type: "study",
        message_count: 2,
        created_at: "2026-11-24T10:00:00Z",
        updated_at: "2026-11-24T11:00:00Z",
      };
      const threadMessages: StudyMessageResponse[] = [
        {
          id: "msg-err-u1",
          user_id: "usr-1",
          thread_id: "thread-err-1",
          role: "user",
          content: "Revise my lesson",
          reasoning_trace: null,
          selected_note_ids: ["note-1"],
          synthesis_config: null,
          source_attributions: [],
          follow_up_suggestions: [],
          created_at: "2026-11-24T11:00:00Z",
          updated_at: "2026-11-24T11:00:00Z",
        },
        {
          id: "msg-err-a1",
          user_id: "usr-1",
          thread_id: "thread-err-1",
          role: "assistant",
          content: "# Attention Core Playbook\n\nUpdated derivation draft.",
          reasoning_trace: null,
          selected_note_ids: ["note-1"],
          synthesis_config: null,
          source_attributions: [],
          follow_up_suggestions: [],
          created_at: "2026-11-24T11:00:05Z",
          updated_at: "2026-11-24T11:00:05Z",
        },
      ];

      vi.mocked(studyApi.listLessons).mockResolvedValue([savedLesson]);
      vi.mocked(studyApi.listThreads).mockResolvedValue([existingThread]);
      vi.mocked(studyApi.listThreadMessages).mockResolvedValue(threadMessages);
      vi.mocked(studyApi.updateLesson).mockRejectedValue(
        new Error("Lesson save conflict on server")
      );
      vi.mocked(draftsApi.createDraft).mockRejectedValue(
        new Error("Writing service temporarily unavailable")
      );

      renderStudyStudio();

      // Open thread, then attach lesson via Lessons tab -> Revise with AI
      fireEvent.click(await screen.findByText("Revision Error Thread"));
      expect(await screen.findByText("Attention Core Playbook")).toBeInTheDocument();

      fireEvent.click(screen.getByRole("tab", { name: /Lessons/i }));
      fireEvent.click(await screen.findByTestId("lesson-card-lesson-err-1"));
      fireEvent.click(screen.getByRole("button", { name: /Revise with AI/i }));

      // Trigger Update Lesson rejection -> surfaces alert & does NOT falsely show "Lesson Updated"
      fireEvent.click(screen.getByRole("button", { name: /Update Lesson/i }));
      expect(await screen.findByRole("alert")).toHaveTextContent(
        "Lesson save conflict on server"
      );
      expect(screen.queryByRole("button", { name: /Lesson Updated/i })).not.toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Update Lesson/i })).toBeInTheDocument();

      // Trigger Send to Writing rejection -> surfaces alert & resets button state
      fireEvent.click(screen.getByRole("button", { name: /Send to Writing/i }));
      expect(await screen.findByRole("alert")).toHaveTextContent(
        "Writing service temporarily unavailable"
      );
      await waitFor(() => {
        expect(screen.getByRole("button", { name: /Send to Writing/i })).not.toBeDisabled();
      });

      // Also verify StudyAssistantPane's own defensive guard catches directly rejected callbacks
      const { unmount } = render(
        <StudyAssistantPane
          threads={[]}
          activeThreadId="t-direct"
          messages={[
            {
              id: "m-direct-1",
              role: "assistant",
              content: "# Direct Guard Test\n\nContent.",
              reasoning_trace: null,
              selected_note_ids: [],
              synthesis_config: null,
              source_attributions: [],
              follow_up_suggestions: [],
              created_at: "2026-11-24T12:00:00Z",
            },
          ]}
          isStreaming={false}
          selectedNoteCount={0}
          selectedPaperCount={0}
          revisingLesson={savedLesson}
          selectedModel="gpt-6-luna"
          reasoningEffort="medium"
          synthesisConfig={{ format_type: "80_20_guide", depth: "balanced", language: "auto" }}
          onSelectModel={vi.fn()}
          onChangeReasoningEffort={vi.fn()}
          onChangeSynthesisConfig={vi.fn()}
          onSendMessage={vi.fn()}
          onStopStreaming={vi.fn()}
          onNewThread={vi.fn()}
          onSelectThread={vi.fn()}
          onRenameThread={vi.fn()}
          onDeleteThread={vi.fn()}
          onClearSelection={vi.fn()}
          onDetachRevisingLesson={vi.fn()}
          onSaveMessageAsLesson={vi.fn()}
          onUpdateRevisingLesson={vi.fn().mockRejectedValue(new Error("Direct update boom"))}
          onSendToWriting={vi.fn().mockRejectedValue(new Error("Direct writing boom"))}
          onCitationNavigate={vi.fn()}
        />
      );

      const directPane = screen.getAllByTestId("study-assistant-pane")[1];
      fireEvent.click(within(directPane).getByRole("button", { name: /Update Lesson/i }));
      expect(await within(directPane).findByRole("alert")).toHaveTextContent(
        "Direct update boom"
      );

      fireEvent.click(within(directPane).getByRole("button", { name: /Send to Writing/i }));
      expect(await within(directPane).findByRole("alert")).toHaveTextContent(
        "Direct writing boom"
      );
      unmount();

      // Allow microtasks to settle before verifying zero unhandled rejections
      await new Promise((resolve) => setTimeout(resolve, 0));
      expect(unhandledRejections).toHaveLength(0);
    } finally {
      window.removeEventListener("unhandledrejection", onUnhandled);
    }
  });
});
