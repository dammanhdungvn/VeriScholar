import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, fireEvent, waitFor, within, act } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { NotesLeftPanel, type NotesLeftPanelProps } from "../components/NotesLeftPanel";
import { notesApi } from "../api/notesApi";
import { studyApi } from "../api/studyApi";
import { foldersApi } from "@/features/library/api/foldersApi";
import { draftsApi } from "@/features/writing/api/draftsApi";
import type { NoteListItemResponse } from "@/types/note";
import type { LessonFolderResponse, StudyLessonResponse } from "@/types/study";

vi.mock("../api/notesApi", () => ({
  notesApi: {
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
    updateLesson: vi.fn(),
    deleteLesson: vi.fn(),
  },
}));

vi.mock("@/features/library/api/foldersApi", () => ({
  foldersApi: {
    listFolders: vi.fn(),
  },
}));

vi.mock("@/features/writing/api/draftsApi", () => ({
  draftsApi: {
    createDraft: vi.fn(),
  },
}));

const mockNotes: NoteListItemResponse[] = [
  {
    id: "note-1",
    document_id: "doc-1",
    document_title: "Attention Is All You Need",
    session_id: "sess-1",
    session_title: "Attention Is All You Need",
    folder_id: "dom-1",
    folder_name: "Transformers",
    selected_text: "Scaled dot-product attention computes weights via softmax over QK^T / sqrt(d_k).",
    page_number: 4,
    highlight_color: "amber",
    user_note: "divide by sqrt dk so softmax does not saturate",
    tags: ["auto-seeded", "attention"],
    is_source_detached: false,
    version: 1,
    created_at: "2026-11-24T10:00:00Z",
    updated_at: "2026-11-24T10:00:00Z",
  },
  {
    id: "note-2",
    document_id: "doc-1",
    document_title: "Attention Is All You Need",
    session_id: "sess-1",
    session_title: "Attention Is All You Need",
    folder_id: "dom-1",
    folder_name: "Transformers",
    selected_text: "Multi-head attention allows the model to jointly attend to information from different subspaces.",
    page_number: 5,
    highlight_color: "sky",
    user_note: "Parallel projections across h=8 heads",
    tags: ["auto-seeded"],
    is_source_detached: false,
    version: 2,
    created_at: "2026-11-24T10:05:00Z",
    updated_at: "2026-11-24T10:05:00Z",
  },
  {
    id: "note-3",
    document_id: "doc-2",
    document_title: "Mamba: Linear-Time Sequence Modeling",
    session_id: "sess-2",
    session_title: "Mamba: Linear-Time Sequence Modeling",
    folder_id: "dom-2",
    folder_name: "State Space Models",
    selected_text: "Selective state spaces filter irrelevant context in linear time.",
    page_number: 7,
    highlight_color: "emerald",
    user_note: "O(N) sequence scaling vs quadratic attention",
    tags: [],
    is_source_detached: false,
    version: 1,
    created_at: "2026-11-24T11:00:00Z",
    updated_at: "2026-11-24T11:00:00Z",
  },
];

const mockLessonFolders: LessonFolderResponse[] = [
  {
    id: "lfolder-1",
    user_id: "usr-1",
    name: "Transformers",
    display_order: 0,
    lesson_count: 3,
    created_at: "2026-11-20T09:00:00Z",
    updated_at: "2026-11-20T09:00:00Z",
  },
  {
    id: "lfolder-2",
    user_id: "usr-1",
    name: "RAG Systems",
    display_order: 1,
    lesson_count: 1,
    created_at: "2026-11-21T09:00:00Z",
    updated_at: "2026-11-21T09:00:00Z",
  },
];

const mockLessons: StudyLessonResponse[] = [
  {
    id: "lesson-1",
    user_id: "usr-1",
    folder_id: "lfolder-1",
    folder_name: "Transformers",
    title: "Attention & Scaling 80/20 Playbook",
    format_type: "80_20_guide",
    markdown_content: "# Attention Playbook\nCore insights.",
    source_note_ids: ["note-1", "note-2"],
    source_document_ids: ["doc-1", "doc-2"],
    source_attributions: [],
    created_at: "2026-11-24T09:00:00Z",
    updated_at: "2026-11-24T12:00:00Z",
  },
  {
    id: "lesson-2",
    user_id: "usr-1",
    folder_id: "lfolder-1",
    folder_name: "Transformers",
    title: "Attention vs SSM Comparison Matrix",
    format_type: "literature_matrix",
    markdown_content: "| Model | Complexity |",
    source_note_ids: ["note-1", "note-3"],
    source_document_ids: ["doc-1", "doc-2"],
    source_attributions: [],
    created_at: "2026-11-24T09:30:00Z",
    updated_at: "2026-11-24T12:15:00Z",
  },
  {
    id: "lesson-3",
    user_id: "usr-1",
    folder_id: "lfolder-1",
    folder_name: "Transformers",
    title: "Softmax Variance & Gradient Math",
    format_type: "math_breakdown",
    markdown_content: "$$\\mathrm{Var}(q \\cdot k) = d_k$$",
    source_note_ids: ["note-1"],
    source_document_ids: ["doc-1"],
    source_attributions: [],
    created_at: "2026-11-24T10:00:00Z",
    updated_at: "2026-11-24T12:30:00Z",
  },
  {
    id: "lesson-4",
    user_id: "usr-1",
    folder_id: "lfolder-2",
    folder_name: "RAG Systems",
    title: "Retrieval Grounding Defense Drills",
    format_type: "active_recall",
    markdown_content: "Q: Why dual-layer retrieval?",
    source_note_ids: ["note-3"],
    source_document_ids: ["doc-2"],
    source_attributions: [],
    created_at: "2026-11-24T10:30:00Z",
    updated_at: "2026-11-24T12:45:00Z",
  },
  {
    id: "lesson-5",
    user_id: "usr-1",
    folder_id: null,
    folder_name: null,
    title: "Open Long-Context Memory Gaps",
    format_type: "research_gaps",
    markdown_content: "Unresolved KV-cache bottlenecks.",
    source_note_ids: ["note-2", "note-3"],
    source_document_ids: ["doc-1", "doc-2"],
    source_attributions: [],
    created_at: "2026-11-24T11:00:00Z",
    updated_at: "2026-11-24T13:00:00Z",
  },
  {
    id: "lesson-6",
    user_id: "usr-1",
    folder_id: null,
    folder_name: null,
    title: "Scratch Synthesis Draft",
    format_type: "custom",
    markdown_content: "Custom notes.",
    source_note_ids: [],
    source_document_ids: ["doc-1"],
    source_attributions: [],
    created_at: "2026-11-24T11:15:00Z",
    updated_at: "2026-11-24T13:10:00Z",
  },
];

function renderPanel(overrides: Partial<NotesLeftPanelProps> = {}) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });

  const defaultProps: NotesLeftPanelProps = {
    activeTab: "notes",
    onTabChange: vi.fn(),
    notes: mockNotes,
    selectedNoteIds: new Set<string>(),
    onToggleNoteSelect: vi.fn(),
    onTogglePaperSelect: vi.fn(),
    onOpenCreateNote: vi.fn(),
    activeLessonId: null,
    onSelectLesson: vi.fn(),
    onOpenCreateLesson: vi.fn(),
    ...overrides,
  };

  return {
    props: defaultProps,
    ...render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/notes"]}>
          <NotesLeftPanel {...defaultProps} />
        </MemoryRouter>
      </QueryClientProvider>
    ),
  };
}

describe("NotesLeftPanel", () => {
  beforeEach(() => {
    vi.clearAllMocks();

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

    vi.mocked(studyApi.listFolders).mockResolvedValue(mockLessonFolders);
    vi.mocked(studyApi.listLessons).mockResolvedValue(mockLessons);
    vi.mocked(studyApi.createFolder).mockResolvedValue({
      id: "lfolder-3",
      user_id: "usr-1",
      name: "Thesis Ch.2",
      display_order: 2,
      lesson_count: 0,
      created_at: "2026-11-24T13:20:00Z",
      updated_at: "2026-11-24T13:20:00Z",
    });
    vi.mocked(studyApi.updateFolder).mockResolvedValue({
      ...mockLessonFolders[0],
      name: "Core Transformers",
    });
    vi.mocked(studyApi.deleteFolder).mockResolvedValue(undefined);
    vi.mocked(studyApi.updateLesson).mockResolvedValue({
      ...mockLessons[0],
      folder_id: "lfolder-2",
      folder_name: "RAG Systems",
    });
    vi.mocked(studyApi.deleteLesson).mockResolvedValue(undefined);

    vi.mocked(notesApi.refineNote).mockResolvedValue({
      refined_note:
        "Dividing the dot product QK^T by sqrt(d_k) stabilizes variance and prevents softmax saturation.",
      model: "gpt-6-luna",
    });
    vi.mocked(notesApi.updateNote).mockResolvedValue({
      data: {
        ...mockNotes[0],
        user_note:
          "Dividing the dot product QK^T by sqrt(d_k) stabilizes variance and prevents softmax saturation.",
        bounding_boxes: [],
        frozen_snapshot: {},
        version: 2,
      },
      etag: '"v2"',
      headers: new Headers(),
    });
    vi.mocked(notesApi.deleteNote).mockResolvedValue(undefined);
    vi.mocked(draftsApi.createDraft).mockResolvedValue({
      id: "draft-123",
      title: "Attention & Scaling 80/20 Playbook",
      format: "latex",
      content: "",
      created_at: "2026-11-24T13:20:00Z",
      updated_at: "2026-11-24T13:20:00Z",
    } as never);
  });

  it("test_notes_tab_groups_flat_by_paper_and_removes_clutter", async () => {
    const { props } = renderPanel();

    // Segmented top tabs with counts
    expect(screen.getByRole("tab", { name: /Notes\s*\(3\)/i })).toHaveAttribute(
      "aria-selected",
      "true"
    );
    await waitFor(() => {
      expect(screen.getByRole("tab", { name: /Lessons\s*\(6\)/i })).toBeInTheDocument();
    });

    // Flat paper-first groups (each paper title appears once, never double-nested with identical session name)
    expect(screen.getAllByText("Attention Is All You Need")).toHaveLength(1);
    expect(screen.getAllByText("Mamba: Linear-Time Sequence Modeling")).toHaveLength(1);

    // Subtle Domain Folder badges on paper groups
    const attentionGroup = screen.getByTestId("paper-group-doc-1");
    expect(within(attentionGroup).getByText("Transformers")).toBeInTheDocument();
    expect(within(attentionGroup).getByText("2")).toBeInTheDocument();

    const mambaGroup = screen.getByTestId("paper-group-doc-2");
    expect(within(mambaGroup).getByText("State Space Models")).toBeInTheDocument();
    expect(within(mambaGroup).getByText("1")).toBeInTheDocument();

    // Paper-level checkbox selects all notes in that paper
    const paperCheckbox = within(attentionGroup).getByRole("checkbox", {
      name: /Select all notes in Attention Is All You Need/i,
    });
    fireEvent.click(paperCheckbox);
    expect(props.onTogglePaperSelect).toHaveBeenCalledWith(["note-1", "note-2"]);

    // Note-level checkbox toggles single note
    const noteCheckbox = screen.getByTestId("note-checkbox-note-3");
    fireEvent.click(noteCheckbox);
    expect(props.onToggleNoteSelect).toHaveBeenCalledWith("note-3");

    // Clutter completely removed
    expect(screen.queryByRole("button", { name: /Select Visible/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Auto-Generate Notes/i })).not.toBeInTheDocument();
    expect(screen.queryByText(/All Projects/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /highlight/i })).not.toBeInTheDocument();

    // Zero #auto-seeded tags; genuine user tag renders; empty tags row hidden
    expect(screen.queryByText(/#?auto-seeded/i)).not.toBeInTheDocument();
    expect(screen.getByText("#attention")).toBeInTheDocument();
    expect(
      within(screen.getByTestId("note-row-note-2")).queryByTestId("note-tags-row")
    ).not.toBeInTheDocument();
    expect(
      within(screen.getByTestId("note-row-note-3")).queryByTestId("note-tags-row")
    ).not.toBeInTheDocument();

    // Read-only 2.5px vertical accent bar present
    const accentBar = within(screen.getByTestId("note-row-note-1")).getByTestId(
      "note-accent-bar"
    );
    expect(accentBar).toHaveStyle({ width: "2.5px" });

    // Domain Folder filter dropdown works
    const folderFilter = screen.getByRole("combobox", { name: /Filter by domain folder/i });
    fireEvent.change(folderFilter, { target: { value: "dom-2" } });
    expect(screen.queryByText("Attention Is All You Need")).not.toBeInTheDocument();
    expect(screen.getByText("Mamba: Linear-Time Sequence Modeling")).toBeInTheDocument();

    // Contextual + New button on Notes tab calls onOpenCreateNote
    fireEvent.click(screen.getByRole("button", { name: /New Note/i }));
    expect(props.onOpenCreateNote).toHaveBeenCalledTimes(1);
  });

  it("test_clicking_note_expands_inline_editor_with_refine_accept_discard", async () => {
    renderPanel();

    // Inline editor is closed initially
    expect(screen.queryByTestId("inline-note-editor-note-1")).not.toBeInTheDocument();

    // Click note card body to expand inline accordion editor
    fireEvent.click(screen.getByTestId("note-row-body-note-1"));

    const editor = await screen.findByTestId("inline-note-editor-note-1");
    const textarea = within(editor).getByRole("textbox", { name: /Personal Note/i });
    expect(textarea).toHaveValue("divide by sqrt dk so softmax does not saturate");

    // Open in Reading link & Delete button present
    const openLink = within(editor).getByRole("link", { name: /Open in Reading/i });
    expect(openLink).toHaveAttribute(
      "href",
      "/reading/sess-1?doc=doc-1&page=4&note=note-1&tab=notes"
    );
    expect(within(editor).getByRole("button", { name: /^Delete$/i })).toBeInTheDocument();

    // Click Refine -> shows inline preview with Accept and Discard
    fireEvent.click(within(editor).getByRole("button", { name: /Refine/i }));

    await waitFor(() => {
      expect(notesApi.refineNote).toHaveBeenCalledWith({
        selected_text: mockNotes[0].selected_text,
        draft_note: "divide by sqrt dk so softmax does not saturate",
      });
    });

    expect(
      await within(editor).findByText(
        /Dividing the dot product QK\^T by sqrt\(d_k\) stabilizes variance/i
      )
    ).toBeInTheDocument();

    // Click Discard -> preview dismissed and original draft preserved
    fireEvent.click(within(editor).getByRole("button", { name: /^Discard$/i }));
    expect(
      within(editor).queryByRole("button", { name: /^Accept$/i })
    ).not.toBeInTheDocument();
    expect(textarea).toHaveValue("divide by sqrt dk so softmax does not saturate");

    // Refine again and click Accept -> updates textarea
    fireEvent.click(within(editor).getByRole("button", { name: /Refine/i }));
    const acceptBtn = await within(editor).findByRole("button", { name: /^Accept$/i });
    fireEvent.click(acceptBtn);
    expect(textarea).toHaveValue(
      "Dividing the dot product QK^T by sqrt(d_k) stabilizes variance and prevents softmax saturation."
    );

    // Click Save -> calls useUpdateNoteMutation -> notesApi.updateNote
    fireEvent.click(within(editor).getByRole("button", { name: /^Save$/i }));
    await waitFor(() => {
      expect(notesApi.updateNote).toHaveBeenCalledWith(
        "note-1",
        {
          user_note:
            "Dividing the dot product QK^T by sqrt(d_k) stabilizes variance and prevents softmax saturation.",
        },
        '"v1"'
      );
    });

    // Click Delete -> calls useDeleteNoteMutation -> notesApi.deleteNote
    fireEvent.click(within(editor).getByRole("button", { name: /^Delete$/i }));
    await waitFor(() => {
      expect(notesApi.deleteNote).toHaveBeenCalledWith("note-1");
    });
  });

  it("test_lessons_tab_displays_folders_format_badges_and_folder_crud", async () => {
    const { props } = renderPanel({
      activeTab: "lessons",
      activeLessonId: "lesson-1",
    });

    // Wait for folders & lessons to load
    expect(await screen.findByText("Attention & Scaling 80/20 Playbook")).toBeInTheDocument();

    // User folders + Uncategorized group present
    expect(screen.getByTestId("lesson-folder-lfolder-1")).toBeInTheDocument();
    expect(screen.getByTestId("lesson-folder-lfolder-2")).toBeInTheDocument();
    expect(screen.getByTestId("lesson-folder-uncategorized")).toBeInTheDocument();
    expect(screen.getByText("Transformers")).toBeInTheDocument();
    expect(screen.getByText("RAG Systems")).toBeInTheDocument();
    expect(screen.getByText("Uncategorized")).toBeInTheDocument();

    // Semantic format badges
    expect(screen.getByText("80/20 Guide")).toBeInTheDocument();
    expect(screen.getByText("Matrix")).toBeInTheDocument();
    expect(screen.getByText("Math")).toBeInTheDocument();
    expect(screen.getByText("Active Recall")).toBeInTheDocument();
    expect(screen.getByText("Research Gaps")).toBeInTheDocument();
    expect(screen.getByText("Custom")).toBeInTheDocument();

    // Clicking a lesson card fires onSelectLesson(id)
    fireEvent.click(screen.getByTestId("lesson-card-lesson-2"));
    expect(props.onSelectLesson).toHaveBeenCalledWith("lesson-2");

    // + Folder inline creation
    fireEvent.click(screen.getByRole("button", { name: /^\+\s*Folder$/i }));
    const folderInput = screen.getByPlaceholderText(/Folder name/i);
    fireEvent.change(folderInput, { target: { value: "Thesis Ch.2" } });
    fireEvent.click(screen.getByRole("button", { name: /^Create$/i }));

    await waitFor(() => {
      expect(studyApi.createFolder).toHaveBeenCalledWith({ name: "Thesis Ch.2" });
    });

    // Folder rename action
    fireEvent.click(screen.getByRole("button", { name: /Rename folder Transformers/i }));
    const renameFolderInput = screen.getByRole("textbox", {
      name: /Rename folder Transformers input/i,
    });
    fireEvent.change(renameFolderInput, { target: { value: "Core Transformers" } });
    fireEvent.click(screen.getByRole("button", { name: /Save folder name/i }));
    await waitFor(() => {
      expect(studyApi.updateFolder).toHaveBeenCalledWith("lfolder-1", {
        name: "Core Transformers",
      });
    });

    // Folder delete action
    fireEvent.click(screen.getByRole("button", { name: /Delete folder RAG Systems/i }));
    await waitFor(() => {
      expect(studyApi.deleteFolder).toHaveBeenCalledWith("lfolder-2");
    });

    // Lesson ⋮ menu exposes Rename, Move to Folder, Export .md, Send to Writing, Delete
    fireEvent.click(
      screen.getByRole("button", {
        name: /Lesson actions for Attention & Scaling 80\/20 Playbook/i,
      })
    );
    const menu = screen.getByRole("menu");
    expect(within(menu).getByRole("menuitem", { name: /Rename/i })).toBeInTheDocument();
    expect(within(menu).getByRole("menuitem", { name: /Move to Folder/i })).toBeInTheDocument();
    expect(within(menu).getByRole("menuitem", { name: /Export \.md/i })).toBeInTheDocument();
    expect(within(menu).getByRole("menuitem", { name: /Send to Writing/i })).toBeInTheDocument();
    expect(within(menu).getByRole("menuitem", { name: /Delete/i })).toBeInTheDocument();

    // Move lesson to another folder
    fireEvent.click(within(menu).getByRole("menuitem", { name: /Move to Folder/i }));
    fireEvent.click(within(menu).getByRole("button", { name: /^RAG Systems$/i }));
    await waitFor(() => {
      expect(studyApi.updateLesson).toHaveBeenCalledWith("lesson-1", {
        folder_id: "lfolder-2",
      });
    });

    // Contextual + New button on Lessons tab calls onOpenCreateLesson
    fireEvent.click(screen.getByRole("button", { name: /New Lesson/i }));
    expect(props.onOpenCreateLesson).toHaveBeenCalledTimes(1);
  });

  it("test_keyboard_activation_does_not_swallow_nested_controls", async () => {
    const { unmount } = renderPanel({ activeTab: "notes" });

    // Space on nested note checkbox must NOT be prevented or expand the inline editor
    const noteCheckbox = screen.getByTestId("note-checkbox-note-1");
    const spaceEvent = new KeyboardEvent("keydown", {
      key: " ",
      bubbles: true,
      cancelable: true,
    });
    noteCheckbox.dispatchEvent(spaceEvent);
    expect(spaceEvent.defaultPrevented).toBe(false);
    expect(screen.queryByTestId("inline-note-editor-note-1")).not.toBeInTheDocument();

    // Direct Enter on the note card body DOES expand the inline editor
    fireEvent.keyDown(screen.getByTestId("note-row-body-note-1"), { key: "Enter" });
    expect(screen.getByTestId("inline-note-editor-note-1")).toBeInTheDocument();

    unmount();

    // On Lessons tab: Enter on nested ⋮ menu button must NOT be prevented or select the lesson
    const { props } = renderPanel({ activeTab: "lessons" });
    const menuTrigger = await screen.findByRole("button", {
      name: /Lesson actions for Attention & Scaling 80\/20 Playbook/i,
    });
    const enterEvent = new KeyboardEvent("keydown", {
      key: "Enter",
      bubbles: true,
      cancelable: true,
    });
    menuTrigger.dispatchEvent(enterEvent);
    expect(enterEvent.defaultPrevented).toBe(false);
    expect(props.onSelectLesson).not.toHaveBeenCalled();

    // Direct Enter on lesson card DOES invoke onSelectLesson
    fireEvent.keyDown(screen.getByTestId("lesson-card-lesson-2"), { key: "Enter" });
    expect(props.onSelectLesson).toHaveBeenCalledWith("lesson-2");
  });

  it("test_async_refine_race_does_not_leak_into_another_note", async () => {
    let resolveRefine!: (value: { refined_note: string; model: string }) => void;
    const deferredRefine = new Promise<{ refined_note: string; model: string }>(
      (resolve) => {
        resolveRefine = resolve;
      }
    );
    vi.mocked(notesApi.refineNote).mockReturnValueOnce(deferredRefine);

    renderPanel({ activeTab: "notes" });

    // Expand Note 1 and start Refine (stays pending)
    fireEvent.click(screen.getByTestId("note-row-body-note-1"));
    const editor1 = screen.getByTestId("inline-note-editor-note-1");
    const refineBtn1 = within(editor1).getByRole("button", { name: /Refine/i });
    fireEvent.click(refineBtn1);
    expect(refineBtn1).toBeDisabled();

    // Switch to Note 2 before Note 1's Refine resolves
    fireEvent.click(screen.getByTestId("note-row-body-note-2"));
    const editor2 = screen.getByTestId("inline-note-editor-note-2");
    const refineBtn2 = within(editor2).getByRole("button", { name: /Refine/i });
    expect(refineBtn2).not.toBeDisabled();
    expect(within(editor2).queryByTestId("inline-refine-preview")).not.toBeInTheDocument();

    // Resolve Note 1's stale Refine promise
    await act(async () => {
      resolveRefine({
        refined_note: "STALE_REFINED_TEXT_FOR_NOTE_1",
        model: "gpt-6-luna",
      });
      await Promise.resolve();
    });

    // Note 2 must never display Note 1's refined preview or loading state
    expect(screen.queryByText("STALE_REFINED_TEXT_FOR_NOTE_1")).not.toBeInTheDocument();
    expect(within(editor2).queryByTestId("inline-refine-preview")).not.toBeInTheDocument();
    expect(within(editor2).getByRole("textbox", { name: /Personal Note/i })).toHaveValue(
      "Parallel projections across h=8 heads"
    );
    expect(refineBtn2).not.toBeDisabled();
  });

  it("test_clearing_existing_personal_note_sends_empty_string_never_null", async () => {
    renderPanel({ activeTab: "notes" });

    fireEvent.click(screen.getByTestId("note-row-body-note-1"));
    const editor = await screen.findByTestId("inline-note-editor-note-1");
    const textarea = within(editor).getByRole("textbox", { name: /Personal Note/i });
    expect(textarea).toHaveValue("divide by sqrt dk so softmax does not saturate");

    // Clear the existing personal note text and save
    fireEvent.change(textarea, { target: { value: "" } });
    fireEvent.click(within(editor).getByRole("button", { name: /^Save$/i }));

    await waitFor(() => {
      expect(notesApi.updateNote).toHaveBeenCalledWith(
        "note-1",
        { user_note: "" },
        '"v1"'
      );
    });
    expect(notesApi.updateNote).not.toHaveBeenCalledWith(
      "note-1",
      { user_note: null },
      '"v1"'
    );
  });
});
