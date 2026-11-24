import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation, useParams } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { NotesHubPage } from "../components/NotesHubPage";
import { notesApi } from "../api/notesApi";
import { foldersApi } from "@/features/library/api/foldersApi";
import { documentsApi } from "@/features/documents/api/documentsApi";
import { sessionsApi } from "@/features/sessions/api/sessionsApi";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";
import { useAuthStore } from "@/features/auth/stores/useAuthStore";
import type { NoteListItemResponse } from "@/types/note";

vi.mock("../api/notesApi", () => ({
  notesApi: {
    listNotes: vi.fn(),
    synthesizeNotes: vi.fn(),
    createNote: vi.fn(),
    getNoteDetail: vi.fn(),
    updateNote: vi.fn(),
    deleteNote: vi.fn(),
    autoSeedNotes: vi.fn(),
    refineNote: vi.fn(),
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
  {
    id: "note-4",
    document_id: null,
    document_title: null,
    session_id: null,
    session_title: null,
    folder_id: null,
    folder_name: null,
    highlight_color: "rose" as const,
    selected_text: "Detached general research observation.",
    bounding_boxes: [],
    page_number: 1,
    user_note: "General memo",
    tags: [],
    is_source_detached: true,
    version: 1,
    created_at: "2026-11-18T09:00:00Z",
    updated_at: "2026-11-18T09:00:00Z",
  },
];

describe("Task 8: NotesHub Project->Paper Grouping, Inspector, Controlled ReasoningPopover, and Open in Session", () => {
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
      meta: { total: 4, page: 1, per_page: 300, total_pages: 1, request_id: "req-2", timestamp: "" },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });
  });

  it("groups notes into collapsible Reading Project -> Paper accordions, places session-less notes in Standalone / Library Notes, and supports project & paper checkboxes", async () => {
    renderNotesHub();

    await waitFor(() => {
      expect(notesApi.listNotes).toHaveBeenCalledWith(
        expect.objectContaining({ per_page: 300 })
      );
    });

    // Project groups rendered
    const projectAccordion = await screen.findByTestId("project-group-session-1");
    expect(within(projectAccordion).getByText("Transformer Scaling Project")).toBeInTheDocument();
    expect(within(projectAccordion).getByText("Attention Is All You Need")).toBeInTheDocument();
    expect(within(projectAccordion).getByText("Scaling Laws for Neural Language Models")).toBeInTheDocument();

    const standaloneAccordion = screen.getByTestId("project-group-standalone");
    expect(within(standaloneAccordion).getByText("Standalone / Library Notes")).toBeInTheDocument();
    expect(within(standaloneAccordion).getByText("Standalone Paper")).toBeInTheDocument();
    expect(within(standaloneAccordion).getByText("General Notes")).toBeInTheDocument();

    // Filter by All Projects dropdown
    const projectSelect = screen.getByLabelText("Filter by project");
    expect(within(projectSelect).getByRole("option", { name: "All Projects" })).toBeInTheDocument();
    expect(within(projectSelect).getByRole("option", { name: "Standalone / Library Notes" })).toBeInTheDocument();

    // Project checkbox selects all notes in that project
    const projectCheckbox = within(projectAccordion).getByRole("checkbox", {
      name: /Select all notes in project Transformer Scaling Project/i,
    });
    fireEvent.click(projectCheckbox);
    expect(screen.getByText(/4 notes · 2 selected/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Synthesize \(2\)/i })).toBeInTheDocument();

    // Clear selection, then use Paper checkbox for single paper
    fireEvent.click(screen.getByRole("button", { name: /^Clear$/i }));
    expect(screen.getByText(/4 notes · 0 selected/i)).toBeInTheDocument();

    const paperCheckbox = within(projectAccordion).getByRole("checkbox", {
      name: /Select all notes in paper Attention Is All You Need/i,
    });
    fireEvent.click(paperCheckbox);
    expect(screen.getByText(/4 notes · 1 selected/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Synthesize \(1\)/i })).toBeInTheDocument();
  });

  it("opens Note Inspector & Editor on card click when 0 notes checked, supports Refine + Save, and navigates on Open in Session", async () => {
    vi.mocked(notesApi.refineNote).mockResolvedValue({
      refined_note: "Softmax normalizes scaled attention logits across keys.",
      model: "gpt-6-luna",
    });
    vi.mocked(notesApi.updateNote).mockResolvedValue({
      data: {
        ...sampleNotes[0],
        bounding_boxes: sampleNotes[0].bounding_boxes ?? [],
        user_note: "Softmax normalizes scaled attention logits across keys.",
        highlight_color: "rose",
        frozen_snapshot: {},
        version: 3,
      },
      headers: new Headers({ ETag: '"v3"' }),
      etag: '"v3"',
    });

    renderNotesHub();

    // Crisp empty guidance when 0 notes checked and no note active
    expect(
      await screen.findByText(/Select a note on the left to inspect and refine it, or check 1\+ notes to synthesize across papers\./i)
    ).toBeInTheDocument();

    // Click note-1 card -> stays on /notes and opens inline Note Inspector & Editor
    fireEvent.click(await screen.findByTestId("hub-note-card-note-1"));
    expect(screen.getByTestId("current-pathname")).toHaveTextContent("/notes");

    const inspector = await screen.findByTestId("note-inspector-pane");
    expect(within(inspector).getByText("Transformer Scaling Project")).toBeInTheDocument();
    expect(within(inspector).getByText("Attention Is All You Need")).toBeInTheDocument();
    expect(within(inspector).getByText("Page 4")).toBeInTheDocument();
    expect(
      within(inspector).getByText(/Scaled dot-product attention computes weights via softmax\./i)
    ).toBeInTheDocument();

    // Refine with inline Accept / Discard
    const noteTextarea = within(inspector).getByLabelText(/Personal Note/i);
    expect(noteTextarea).toHaveValue("Rough note about softmax scaling");

    fireEvent.click(within(inspector).getByRole("button", { name: /^Refine$/i }));
    await waitFor(() => {
      expect(notesApi.refineNote).toHaveBeenCalledWith({
        selected_text: "Scaled dot-product attention computes weights via softmax.",
        draft_note: "Rough note about softmax scaling",
      });
    });

    expect(
      await within(inspector).findByText("Softmax normalizes scaled attention logits across keys.")
    ).toBeInTheDocument();
    fireEvent.click(within(inspector).getByRole("button", { name: /^Accept$/i }));
    expect(noteTextarea).toHaveValue("Softmax normalizes scaled attention logits across keys.");

    // Switch highlight color swatch to Rose and Save
    fireEvent.click(within(inspector).getByRole("button", { name: /Set Rose highlight/i }));
    fireEvent.click(within(inspector).getByRole("button", { name: /^Save$/i }));

    await waitFor(() => {
      expect(notesApi.updateNote).toHaveBeenCalledWith(
        "note-1",
        {
          user_note: "Softmax normalizes scaled attention logits across keys.",
          tags: ["attention", "transformer"],
          highlight_color: "rose",
        },
        '"v2"'
      );
    });

    // Open in Session for note with existing session_id
    fireEvent.click(within(inspector).getByRole("button", { name: /Open in Session/i }));
    expect(await screen.findByTestId("reading-session-route")).toHaveTextContent(
      "/reading/session-1?doc=doc-1&page=4&note=note-1&tab=notes"
    );
  });

  it("creates a dedicated Reading Session when Open in Session is clicked on a standalone note without session_id", async () => {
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
    fireEvent.click(await screen.findByTestId("hub-note-card-note-3"));

    const inspector = await screen.findByTestId("note-inspector-pane");
    fireEvent.click(within(inspector).getByRole("button", { name: /Open in Session/i }));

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

  it("switches to Cross-Paper Synthesis when >=1 notes checked, shows 1-line mode descriptions, and uses controlled ReasoningPopover without mutating useDashboardStore", async () => {
    vi.mocked(notesApi.synthesizeNotes).mockResolvedValue({
      id: "syn-ctrl-1",
      title: "Controlled Synthesis",
      mode: "research_gap",
      language: "vi",
      markdown_content: "## Open Gaps\n\nNeeds linear-time attention verification.",
      interactive_badges: [],
      source_note_ids: ["note-1", "note-2"],
      created_at: "2026-11-23T00:00:00Z",
      updated_at: "2026-11-23T00:00:00Z",
    });

    renderNotesHub();
    await screen.findByTestId("hub-note-card-note-1");

    // Check 2 notes -> switches right pane to Synthesis workspace
    fireEvent.click(screen.getByRole("button", { name: /Select Visible/i }));
    const rightPane = screen.getByRole("region", { name: "Knowledge Synthesis Workspace" });

    // Mode helper descriptions
    expect(
      within(rightPane).getByText(
        "Structured conceptual breakdown with step-by-step explanations and formula intuition."
      )
    ).toBeInTheDocument();

    fireEvent.click(within(rightPane).getByRole("button", { name: "Research Gaps" }));
    expect(
      within(rightPane).getByText(
        "Critical analysis of unresolved limitations, contradictions, and open future directions."
      )
    ).toBeInTheDocument();

    // Open controlled ReasoningPopover and pick Extra High + switch model to gpt-6.1-sol
    const reasoningBtn = within(rightPane).getByTestId("notes-reasoning-btn");
    expect(reasoningBtn).toHaveTextContent("Medium");
    fireEvent.click(reasoningBtn);

    const popover = screen.getByTestId("reasoning-popover");
    expect(within(popover).getByTestId("reasoning-step-light")).toBeInTheDocument();
    expect(within(popover).getByTestId("reasoning-step-medium")).toBeInTheDocument();
    expect(within(popover).getByTestId("reasoning-step-high")).toBeInTheDocument();
    expect(within(popover).getByTestId("reasoning-step-extra_high")).toBeInTheDocument();

    fireEvent.click(within(popover).getByTestId("reasoning-step-extra_high"));
    expect(reasoningBtn).toHaveTextContent("Extra High");

    fireEvent.click(within(popover).getByTestId("reasoning-model-trigger"));
    fireEvent.click(screen.getByTestId("model-option-gpt-6.1-sol"));
    expect(within(rightPane).getByTestId("notes-model-selector-btn")).toHaveTextContent("GPT-6.1 Sol");

    // CRITICAL: useDashboardStore must remain untouched!
    expect(useDashboardStore.getState().reasoningEffort).toBe("light");
    expect(useDashboardStore.getState().selectedModel).toBe("gpt-6-luna");

    // Trigger synthesis and verify payload carries local reasoning_effort & model
    fireEvent.click(within(rightPane).getByRole("button", { name: /Synthesize \(4\)/i }));

    await waitFor(() => {
      expect(notesApi.synthesizeNotes).toHaveBeenCalledWith(
        expect.objectContaining({
          note_ids: ["note-1", "note-2", "note-3", "note-4"],
          mode: "research_gap",
          model: "gpt-6.1-sol",
          reasoning_effort: "extra_high",
        })
      );
    });

    expect(await screen.findByText("Open Gaps")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Copy Markdown/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Export \.md/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Send to Writing/i })).toBeInTheDocument();
  });

  it("preserves 'Note saved.' notice across same-note version refetch and clears it only on edit or note switch", async () => {
    let currentNotes: NoteListItemResponse[] = [...sampleNotes];
    vi.mocked(notesApi.listNotes).mockImplementation(async () => ({
      data: currentNotes,
      meta: { total: currentNotes.length, page: 1, per_page: 300, total_pages: 1, request_id: "r-save", timestamp: "" },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    }));

    vi.mocked(notesApi.updateNote).mockImplementation(async (noteId, payload) => {
      currentNotes = currentNotes.map((n) =>
        n.id === noteId
          ? {
              ...n,
              user_note: payload.user_note ?? n.user_note,
              tags: payload.tags ?? n.tags,
              highlight_color: payload.highlight_color ?? n.highlight_color,
              version: n.version + 1,
            }
          : n
      );
      const updated = currentNotes.find((n) => n.id === noteId)!;
      return {
        data: { ...updated, bounding_boxes: updated.bounding_boxes ?? [], frozen_snapshot: {} },
        headers: new Headers({ ETag: `"v${updated.version}"` }),
        etag: `"v${updated.version}"`,
      };
    });

    renderNotesHub();

    fireEvent.click(await screen.findByTestId("hub-note-card-note-1"));
    const inspector = await screen.findByTestId("note-inspector-pane");
    const textarea = within(inspector).getByLabelText(/Personal Note/i);
    fireEvent.change(textarea, { target: { value: "Updated softmax note" } });
    fireEvent.click(within(inspector).getByRole("button", { name: /^Save$/i }));

    // Even after listNotes refetches with version: 3, "Note saved." remains visible!
    expect(await within(inspector).findByText("Note saved.")).toBeInTheDocument();
    await waitFor(() => {
      expect(notesApi.listNotes).toHaveBeenCalledTimes(2);
    });
    expect(within(inspector).getByText("Note saved.")).toBeInTheDocument();

    // Editing draft clears the notice
    fireEvent.change(textarea, { target: { value: "Further edit" } });
    expect(within(inspector).queryByText("Note saved.")).not.toBeInTheDocument();
  });

  it("ignores stale Refine and Save completions/errors after switching to another note", async () => {
    let resolveRefine1!: (val: { refined_note: string; model: string }) => void;
    const refinePromise1 = new Promise<{ refined_note: string; model: string }>((res) => {
      resolveRefine1 = res;
    });
    vi.mocked(notesApi.refineNote).mockReturnValueOnce(refinePromise1);

    let rejectSave1!: (err: Error) => void;
    const savePromise1 = new Promise<never>((_res, rej) => {
      rejectSave1 = rej;
    });
    vi.mocked(notesApi.updateNote).mockReturnValueOnce(savePromise1);

    renderNotesHub();

    // Start Refine and Save on note-1
    fireEvent.click(await screen.findByTestId("hub-note-card-note-1"));
    const inspector = await screen.findByTestId("note-inspector-pane");
    fireEvent.click(within(inspector).getByRole("button", { name: /^Refine$/i }));
    fireEvent.click(within(inspector).getByRole("button", { name: /^Save$/i }));

    // Immediately switch to note-2 before note-1 async calls settle
    fireEvent.click(screen.getByTestId("hub-note-card-note-2"));
    expect(await within(inspector).findByText("Scaling Laws for Neural Language Models")).toBeInTheDocument();

    // Resolve stale note-1 Refine and reject stale note-1 Save
    resolveRefine1({ refined_note: "STALE NOTE 1 REFINED TEXT", model: "gpt-6-luna" });
    rejectSave1(new Error("STALE NOTE 1 SAVE ERROR"));

    await waitFor(() => {
      expect(within(inspector).queryByText("STALE NOTE 1 REFINED TEXT")).not.toBeInTheDocument();
      expect(within(inspector).queryByText("STALE NOTE 1 SAVE ERROR")).not.toBeInTheDocument();
    });
    expect(within(inspector).getByRole("button", { name: /^Refine$/i })).not.toBeDisabled();
  });

  it("prunes hidden selections when All Projects filter hides previously selected notes", async () => {
    renderNotesHub();

    const projectAccordion = await screen.findByTestId("project-group-session-1");
    fireEvent.click(
      within(projectAccordion).getByRole("checkbox", {
        name: /Select all notes in project Transformer Scaling Project/i,
      })
    );
    expect(screen.getByText(/4 notes · 2 selected/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Synthesize \(2\)/i })).toBeInTheDocument();

    // Switch All Projects filter to Standalone / Library Notes -> note-1 & note-2 are hidden & pruned
    fireEvent.change(screen.getByLabelText("Filter by project"), {
      target: { value: "standalone" },
    });

    await waitFor(() => {
      expect(screen.getByText(/4 notes · 0 selected/i)).toBeInTheDocument();
    });
    expect(screen.queryByRole("button", { name: /Synthesize/i })).not.toBeInTheDocument();
    expect(
      screen.getByText(/Select a note on the left to inspect and refine it, or check 1\+ notes to synthesize across papers\./i)
    ).toBeInTheDocument();
  });
});
