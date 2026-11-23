import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, beforeAll } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, useLocation } from "react-router-dom";
import { sessionsApi } from "../api/sessionsApi";
import { DashboardTaskbar } from "@/features/dashboard/components/DashboardTaskbar";
import { SessionsManagerPage } from "../components/SessionsManagerPage";
import { DashboardWorkspace } from "@/features/dashboard/components/DashboardWorkspace";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";
import { useAuthStore } from "@/features/auth/stores/useAuthStore";
import { useWorkspaceStore } from "@/features/dashboard/stores/useWorkspaceStore";
import { useReaderStore } from "@/features/reader/stores/useReaderStore";
import * as documentHooks from "@/features/documents/hooks/useDocumentQueries";
import * as sessionHooks from "@/features/sessions/hooks/useSessionsQuery";
import * as noteHooks from "@/features/notes/hooks/useNotesQuery";

vi.mock("@/features/reader/components/PdfCanvasViewer", () => ({
  PdfCanvasViewer: () => <div data-testid="mock-pdf-canvas-viewer">PdfCanvasViewer</div>,
}));

vi.mock("@/features/reader/components/AbstractOnlyViewer", () => ({
  AbstractOnlyViewer: () => <div data-testid="mock-abstract-only-viewer">AbstractOnlyViewer</div>,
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

describe("Project -> Sub-threads Hierarchy: Taskbar, /sessions Hub, and /reading Switcher", () => {
  beforeAll(() => {
    if (typeof window !== "undefined") {
      window.HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue(null) as unknown as typeof window.HTMLCanvasElement.prototype.getContext;
    }
  });

  beforeEach(() => {
    vi.restoreAllMocks();
    useDashboardStore.setState({ sidebarState: "expanded" });
    useAuthStore.setState({
      user: {
        id: "usr-wave3",
        email: "scholar@verischolar.org",
        full_name: "Dr. Evelyn Vance",
        role: "researcher",
        is_verified: true,
        created_at: "2026-11-01T00:00:00Z",
      },
    });
  });

  it("1. DashboardTaskbar fetches listSessions with top_level_only: true, renders Reading & Writing projects without /graph sub-threads, and routes writing project items with draft_id directly to /writing/${draft_id}", async () => {
    const listSessionsSpy = vi.spyOn(sessionsApi, "listSessions").mockResolvedValue({
      data: [
        {
          id: "proj-read-1",
          title: "Transformer Architecture Project",
          document_count: 3,
          paper_count: 3,
          note_count: 4,
          thread_count: 2,
          active_tab: "chat",
          is_archived: false,
          workspace_type: "reading",
          created_at: "2026-11-20T10:00:00Z",
          updated_at: "2026-11-20T12:00:00Z",
          message_count: 8,
        },
        {
          id: "proj-write-1",
          title: "NeurIPS 2026 Camera-Ready Draft",
          document_count: 2,
          paper_count: 2,
          note_count: 1,
          thread_count: 3,
          active_tab: "draft",
          is_archived: false,
          workspace_type: "writing",
          draft_id: "draft-neurips-26",
          created_at: "2026-11-21T10:00:00Z",
          updated_at: "2026-11-21T14:00:00Z",
          message_count: 5,
        },
        {
          id: "graph-subthread-should-hide",
          title: "Graph Ontology Sub-thread",
          document_count: 0,
          active_tab: "graph",
          is_archived: false,
          workspace_type: "graph",
          folder_id: "folder-1",
          created_at: "2026-11-21T09:00:00Z",
          updated_at: "2026-11-21T11:00:00Z",
          message_count: 2,
        },
      ],
      meta: {
        total: 2,
        page: 1,
        per_page: 50,
        total_pages: 1,
        request_id: "req-taskbar",
        timestamp: "2026-11-23T00:00:00Z",
      },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });

    renderWithProviders(<DashboardTaskbar />);

    await waitFor(() => {
      expect(listSessionsSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          top_level_only: true,
        })
      );
    });

    expect(await screen.findByText("Transformer Architecture Project")).toBeInTheDocument();
    expect(screen.getByText("NeurIPS 2026 Camera-Ready Draft")).toBeInTheDocument();
    // Graph sub-threads are never shown in Taskbar Recents
    expect(screen.queryByText("Graph Ontology Sub-thread")).not.toBeInTheDocument();

    const readingLink = screen.getByRole("link", { name: /Transformer Architecture Project/i });
    expect(readingLink).toHaveAttribute("href", "/reading/proj-read-1");

    const writingLink = screen.getByRole("link", { name: /NeurIPS 2026 Camera-Ready Draft/i });
    expect(writingLink).toHaveAttribute("href", "/writing/draft-neurips-26");
  });

  it("2. SessionsManagerPage calls getSessionsHub, renders accordion Project cards with 'X papers · Y notes · Z chats' (font-sans tabular-nums), enforces workspace-safe header actions, expands child sub-threads on chevron click, and auto-expands when searching a child thread title", async () => {
    const getHubSpy = vi.spyOn(sessionsApi, "getSessionsHub").mockResolvedValue({
      data: [
        {
          id: "proj-reading-101",
          workspace_type: "reading",
          title: "Multi-Modal Scaling Laws",
          draft_id: null,
          folder_id: null,
          paper_count: 3,
          note_count: 5,
          thread_count: 2,
          is_archived: false,
          updated_at: "2026-11-22T10:00:00Z",
          threads: [
            {
              id: "th-read-1",
              session_id: "proj-reading-101",
              title: "Chinchilla Compute Optimal Breakdown",
              turn_count: 4,
              last_message_preview: "Let us compare tokens per parameter...",
              created_at: "2026-11-22T09:00:00Z",
              updated_at: "2026-11-22T10:00:00Z",
            },
            {
              id: "th-read-2",
              session_id: "proj-reading-101",
              title: "Ablation Table Verification",
              turn_count: 2,
              last_message_preview: "Table 3 shows perplexity drops...",
              created_at: "2026-11-22T09:30:00Z",
              updated_at: "2026-11-22T09:45:00Z",
            },
          ],
        },
        {
          id: "proj-writing-202",
          workspace_type: "writing",
          title: "ICLR 2027 Survey Manuscript",
          draft_id: "draft-iclr-2027",
          folder_id: null,
          paper_count: 4,
          note_count: 2,
          thread_count: 1,
          is_archived: false,
          updated_at: "2026-11-22T11:00:00Z",
          threads: [
            {
              id: "th-write-1",
              session_id: "th-write-1",
              title: "Related Work Section Polishing",
              turn_count: 6,
              last_message_preview: "Refined LaTeX transitions...",
              created_at: "2026-11-22T10:15:00Z",
              updated_at: "2026-11-22T11:00:00Z",
            },
          ],
        },
        {
          id: "proj-graph-303",
          workspace_type: "graph",
          title: "All Papers",
          draft_id: null,
          folder_id: null,
          paper_count: 12,
          note_count: 0,
          thread_count: 1,
          is_archived: false,
          updated_at: "2026-11-22T12:00:00Z",
          threads: [
            {
              id: "th-graph-1",
              session_id: "th-graph-1",
              title: "Bridge Papers Between RAG and SSMs",
              turn_count: 3,
              last_message_preview: "Mamba citation cluster connects to...",
              created_at: "2026-11-22T11:30:00Z",
              updated_at: "2026-11-22T12:00:00Z",
            },
          ],
        },
      ],
      meta: {
        total: 3,
        page: 1,
        per_page: 20,
        total_pages: 1,
        request_id: "req-hub",
        timestamp: "2026-11-23T00:00:00Z",
      },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });

    renderWithProviders(<SessionsManagerPage />);

    await waitFor(() => {
      expect(getHubSpy).toHaveBeenCalled();
    });

    // Verify Project cards & compact counters with font-sans tabular-nums
    expect(await screen.findByText("Multi-Modal Scaling Laws")).toBeInTheDocument();
    const readingCounters = screen.getByText("3 papers · 5 notes · 2 chats");
    expect(readingCounters).toBeInTheDocument();
    expect(readingCounters.className).toContain("font-sans");
    expect(readingCounters.className).toContain("tabular-nums");
    expect(readingCounters.className).not.toContain("font-mono");

    // Workspace-Safe Header Actions:
    // Reading header HAS Rename, Archive, Delete
    const readingHeader = screen.getByTestId("project-header-proj-reading-101");
    expect(within(readingHeader).getByLabelText("Rename")).toBeInTheDocument();
    expect(within(readingHeader).getByLabelText("Archive")).toBeInTheDocument();
    expect(within(readingHeader).getByLabelText("Delete")).toBeInTheDocument();

    // Writing header does NOT have Rename, Archive, Delete
    const writingHeader = screen.getByTestId("project-header-proj-writing-202");
    expect(within(writingHeader).queryByLabelText("Rename")).toBeNull();
    expect(within(writingHeader).queryByLabelText("Archive")).toBeNull();
    expect(within(writingHeader).queryByLabelText("Delete")).toBeNull();
    expect(within(writingHeader).getByRole("link", { name: "Open Draft" })).toHaveAttribute(
      "href",
      "/writing/draft-iclr-2027"
    );

    // Graph header does NOT have Rename, Archive, Delete
    const graphHeader = screen.getByTestId("project-header-proj-graph-303");
    expect(within(graphHeader).queryByLabelText("Rename")).toBeNull();
    expect(within(graphHeader).queryByLabelText("Archive")).toBeNull();
    expect(within(graphHeader).queryByLabelText("Delete")).toBeNull();

    // Child threads initially collapsed
    expect(screen.queryByText("Chinchilla Compute Optimal Breakdown")).not.toBeInTheDocument();

    // Click expand chevron on reading project
    const expandReadingBtn = screen.getByTestId("project-expand-proj-reading-101");
    fireEvent.click(expandReadingBtn);

    expect(await screen.findByText("Chinchilla Compute Optimal Breakdown")).toBeInTheDocument();
    expect(screen.getByText("Ablation Table Verification")).toBeInTheDocument();

    // Child sub-thread row exposes Delete and Rename and deep-links to /reading/proj-reading-101?thread=th-read-1
    const childRow = screen.getByTestId("thread-row-th-read-1");
    expect(within(childRow).getByLabelText("Rename")).toBeInTheDocument();
    expect(within(childRow).getByLabelText("Delete")).toBeInTheDocument();
    const childLink = within(childRow).getByRole("link", { name: /Chinchilla Compute Optimal Breakdown/i });
    expect(childLink).toHaveAttribute("href", "/reading/proj-reading-101?thread=th-read-1");

    // Searching a child thread title inside an initially collapsed project (e.g. graph thread "Bridge Papers Between RAG") auto-expands that project
    const searchInput = screen.getByPlaceholderText(/search/i);
    fireEvent.change(searchInput, { target: { value: "Bridge Papers Between RAG" } });

    expect(await screen.findByText("Bridge Papers Between RAG and SSMs")).toBeInTheDocument();
    const graphThreadRow = screen.getByTestId("thread-row-th-graph-1");
    const graphThreadLink = within(graphThreadRow).getByRole("link", { name: /Bridge Papers Between RAG and SSMs/i });
    expect(graphThreadLink).toHaveAttribute("href", "/graph?thread=th-graph-1");
  });

  it("3. /reading assistant header renders inline thread switcher (data-testid='reading-thread-switcher'), + New Chat button (data-testid='reading-new-thread-btn'), switches active threadId on selection, and renders English 'Socratic Reading Companion' empty state", async () => {
    useWorkspaceStore.setState({
      activeSessionId: "session-read-1",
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
      totalPages: 12,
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
        file_size_bytes: 2048,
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
          id: "session-read-1",
          title: "Attention Reading Project",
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
    vi.spyOn(noteHooks, "useCreateNoteMutation").mockReturnValue({ mutateAsync: vi.fn() } as unknown as ReturnType<typeof noteHooks.useCreateNoteMutation>);

    const listThreadsSpy = vi.spyOn(sessionsApi, "listSessionThreads").mockResolvedValue([
      {
        id: "thread-alpha",
        session_id: "session-read-1",
        title: "Main Discussion",
        turn_count: 2,
        last_message_preview: "Multi-head attention equations...",
        created_at: "2026-11-23T08:00:00Z",
        updated_at: "2026-11-23T09:00:00Z",
      },
      {
        id: "thread-beta",
        session_id: "session-read-1",
        title: "Complexity Analysis O(n^2)",
        turn_count: 1,
        last_message_preview: "Self-attention complexity per layer...",
        created_at: "2026-11-23T09:15:00Z",
        updated_at: "2026-11-23T09:30:00Z",
      },
    ]);

    const createThreadSpy = vi.spyOn(sessionsApi, "createSessionThread").mockResolvedValue({
      id: "thread-gamma",
      session_id: "session-read-1",
      title: "New Chat",
      turn_count: 0,
      last_message_preview: null,
      created_at: "2026-11-23T10:00:00Z",
      updated_at: "2026-11-23T10:00:00Z",
    });

    const listMessagesSpy = vi.spyOn(sessionsApi, "listSessionMessages").mockResolvedValue({
      data: [],
      meta: { total: 0, page: 1, per_page: 50, total_pages: 0, request_id: "r1", timestamp: "" },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });

    function LocationDisplay() {
      const location = useLocation();
      return <div data-testid="location-display">{location.pathname + location.search}</div>;
    }

    renderWithProviders(
      <>
        <DashboardWorkspace
          messages={[]}
          inputText=""
          onChangeText={vi.fn()}
          onSend={vi.fn()}
          isGenerating={false}
          onStopGeneration={vi.fn()}
          onResetChat={vi.fn()}
          sessionId="session-read-1"
          initialAssistantOpen={true}
        />
        <LocationDisplay />
      </>,
      ["/reading/session-read-1"]
    );

    // Verify English Socratic Reading Companion empty state
    expect(await screen.findByText("Socratic Reading Companion")).toBeInTheDocument();

    // Verify listSessionThreads was called
    await waitFor(() => {
      expect(listThreadsSpy).toHaveBeenCalledWith("session-read-1");
    });

    const switcher = screen.getByTestId("reading-thread-switcher") as HTMLSelectElement;
    expect(switcher).toBeInTheDocument();
    await waitFor(() => {
      expect(switcher.value).toBe("thread-alpha");
    });

    // Switch to thread-beta
    fireEvent.change(switcher, { target: { value: "thread-beta" } });
    await waitFor(() => {
      expect(switcher.value).toBe("thread-beta");
      expect(screen.getByTestId("location-display")).toHaveTextContent("thread=thread-beta");
      expect(listMessagesSpy).toHaveBeenCalledWith(
        "session-read-1",
        expect.objectContaining({ thread_id: "thread-beta" })
      );
    });

    // Click + New Chat button
    const newThreadBtn = screen.getByTestId("reading-new-thread-btn");
    expect(newThreadBtn).toBeInTheDocument();
    fireEvent.click(newThreadBtn);

    await waitFor(() => {
      expect(createThreadSpy).toHaveBeenCalledWith("session-read-1");
      expect(switcher.value).toBe("thread-gamma");
      expect(screen.getByTestId("location-display")).toHaveTextContent("thread=thread-gamma");
    });
  });

  it("4. sessionsApi exposes getSessionsHub, listSessionThreads, createSessionThread, updateSessionThread, deleteSessionThread, translateSelection, and getSessionTurns", () => {
    expect(typeof sessionsApi.getSessionsHub).toBe("function");
    expect(typeof sessionsApi.listSessionThreads).toBe("function");
    expect(typeof sessionsApi.createSessionThread).toBe("function");
    expect(typeof sessionsApi.updateSessionThread).toBe("function");
    expect(typeof sessionsApi.deleteSessionThread).toBe("function");
    expect(typeof sessionsApi.translateSelection).toBe("function");
    expect(typeof sessionsApi.getSessionTurns).toBe("function");
    expect(typeof sessionsApi.sendSessionChat).toBe("function");
  });

  it("5. Switching threads or creating + New Chat overrides non-empty parent messages and syncs activeReadingThreadId", async () => {
    useWorkspaceStore.setState({
      activeSessionId: "session-read-1",
      activeDocumentId: "doc-read-1",
      documentTitle: "Attention Is All You Need",
      activeRightTab: "chat",
    });
    useReaderStore.setState({
      activeDocumentId: "doc-read-1",
      openDocumentIds: ["doc-read-1"],
      currentPage: 1,
      totalPages: 15,
    });

    vi.spyOn(documentHooks, "useDocumentsList").mockReturnValue({
      data: {
        data: [
          {
            id: "doc-read-1",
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
        id: "doc-read-1",
        filename: "attention.pdf",
        title: "Attention Is All You Need",
        status: "completed",
        access_status: "open_access_pdf",
        file_size_bytes: 20480,
        page_count: 15,
      },
      isLoading: false,
    } as unknown as ReturnType<typeof documentHooks.useDocumentDetail>);
    vi.spyOn(documentHooks, "useDocumentStructure").mockReturnValue({ data: undefined } as unknown as ReturnType<typeof documentHooks.useDocumentStructure>);
    vi.spyOn(documentHooks, "useDocumentReferences").mockReturnValue({ data: undefined } as unknown as ReturnType<typeof documentHooks.useDocumentReferences>);
    vi.spyOn(documentHooks, "useDocumentSummary").mockReturnValue({ data: undefined } as unknown as ReturnType<typeof documentHooks.useDocumentSummary>);
    vi.spyOn(documentHooks, "useDeleteDocumentMutation").mockReturnValue({ mutateAsync: vi.fn() } as unknown as ReturnType<typeof documentHooks.useDeleteDocumentMutation>);
    vi.spyOn(sessionHooks, "useSessionDetail").mockReturnValue({
      data: { data: { id: "session-read-1", title: "Attention Is All You Need", version: 1 } },
    } as unknown as ReturnType<typeof sessionHooks.useSessionDetail>);
    vi.spyOn(sessionHooks, "useAddSessionDocumentMutation").mockReturnValue({ mutateAsync: vi.fn() } as unknown as ReturnType<typeof sessionHooks.useAddSessionDocumentMutation>);
    vi.spyOn(sessionHooks, "useUpdateSessionViewportMutation").mockReturnValue({ mutate: vi.fn(), mutateAsync: vi.fn() } as unknown as ReturnType<typeof sessionHooks.useUpdateSessionViewportMutation>);
    vi.spyOn(sessionHooks, "useUpdateSessionMetadataMutation").mockReturnValue({ mutateAsync: vi.fn() } as unknown as ReturnType<typeof sessionHooks.useUpdateSessionMetadataMutation>);
    vi.spyOn(sessionHooks, "useDeleteSessionMutation").mockReturnValue({ mutateAsync: vi.fn() } as unknown as ReturnType<typeof sessionHooks.useDeleteSessionMutation>);
    vi.spyOn(noteHooks, "useCreateNoteMutation").mockReturnValue({ mutateAsync: vi.fn() } as unknown as ReturnType<typeof noteHooks.useCreateNoteMutation>);

    vi.spyOn(sessionsApi, "listSessionThreads").mockResolvedValue([
      {
        id: "thread-alpha",
        session_id: "session-read-1",
        title: "Main Discussion",
        turn_count: 1,
        last_message_preview: "Old parent thread question",
        created_at: "2026-11-23T08:00:00Z",
        updated_at: "2026-11-23T09:00:00Z",
      },
      {
        id: "thread-beta",
        session_id: "session-read-1",
        title: "Complexity Analysis",
        turn_count: 1,
        last_message_preview: "Beta thread question",
        created_at: "2026-11-23T09:15:00Z",
        updated_at: "2026-11-23T09:30:00Z",
      },
    ]);

    vi.spyOn(sessionsApi, "listSessionMessages").mockResolvedValue({
      data: [
        {
          id: "turn-beta-1",
          session_id: "session-read-1",
          question: "Beta thread question",
          answer: "Beta thread answer",
          citations: [],
          created_at: "2026-11-23T09:30:00Z",
        },
      ],
      meta: { total: 1, page: 1, per_page: 50, total_pages: 1, request_id: "r1", timestamp: "" },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });

    vi.spyOn(sessionsApi, "createSessionThread").mockResolvedValue({
      id: "thread-gamma",
      session_id: "session-read-1",
      title: "New Chat",
      turn_count: 0,
      last_message_preview: null,
      created_at: "2026-11-23T10:00:00Z",
      updated_at: "2026-11-23T10:00:00Z",
    });

    const oldMessages = [
      {
        id: "old-msg-1",
        session_id: "session-read-1",
        role: "user" as const,
        content: "Old parent thread question",
        created_at: "2026-11-23T08:00:00Z",
      },
    ];

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    const { rerender } = render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/reading/session-read-1"]}>
          <DashboardWorkspace
            messages={oldMessages}
            inputText=""
            onChangeText={vi.fn()}
            onSend={vi.fn()}
            isGenerating={false}
            onStopGeneration={vi.fn()}
            onResetChat={vi.fn()}
            sessionId="session-read-1"
            initialAssistantOpen={true}
          />
        </MemoryRouter>
      </QueryClientProvider>
    );

    expect(await screen.findByText("Old parent thread question")).toBeInTheDocument();

    const switcher = screen.getByTestId("reading-thread-switcher") as HTMLSelectElement;
    await waitFor(() => {
      expect(switcher.value).toBe("thread-alpha");
    });
    fireEvent.change(switcher, { target: { value: "thread-beta" } });

    expect(await screen.findByText("Beta thread answer")).toBeInTheDocument();
    expect(screen.queryByText("Old parent thread question")).not.toBeInTheDocument();
    expect(useDashboardStore.getState().activeReadingThreadId).toBe("thread-beta");

    // Flipping isGenerating true -> false must NOT revert displayedMessages to stale parent messages
    rerender(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/reading/session-read-1?thread=thread-beta"]}>
          <DashboardWorkspace
            messages={oldMessages}
            inputText=""
            onChangeText={vi.fn()}
            onSend={vi.fn()}
            isGenerating={true}
            onStopGeneration={vi.fn()}
            onResetChat={vi.fn()}
            sessionId="session-read-1"
            initialAssistantOpen={true}
          />
        </MemoryRouter>
      </QueryClientProvider>
    );
    expect(screen.getByText("Beta thread answer")).toBeInTheDocument();
    expect(screen.queryByText("Old parent thread question")).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId("reading-new-thread-btn"));

    await waitFor(() => {
      expect(screen.getByText("Socratic Reading Companion")).toBeInTheDocument();
      expect(screen.queryByText("Beta thread answer")).not.toBeInTheDocument();
      expect(screen.queryByText("Old parent thread question")).not.toBeInTheDocument();
      expect(useDashboardStore.getState().activeReadingThreadId).toBe("thread-gamma");
    });

    // Sending / generating in new thread must also NOT revert to stale parent messages
    rerender(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/reading/session-read-1?thread=thread-gamma"]}>
          <DashboardWorkspace
            messages={oldMessages}
            inputText=""
            onChangeText={vi.fn()}
            onSend={vi.fn()}
            isGenerating={true}
            onStopGeneration={vi.fn()}
            onResetChat={vi.fn()}
            sessionId="session-read-1"
            initialAssistantOpen={true}
          />
        </MemoryRouter>
      </QueryClientProvider>
    );
    expect(screen.getByText("Socratic Reading Companion")).toBeInTheDocument();
    expect(screen.queryByText("Old parent thread question")).not.toBeInTheDocument();
  });

  it("6. DashboardWorkspace calls onThreadMessagesSync when switching threads or creating + New Chat", async () => {
    useWorkspaceStore.setState({
      activeSessionId: "session-read-1",
      activeDocumentId: "doc-read-1",
      documentTitle: "Attention Is All You Need",
      activeRightTab: "chat",
    });
    useReaderStore.setState({
      activeDocumentId: "doc-read-1",
      openDocumentIds: ["doc-read-1"],
      currentPage: 1,
      totalPages: 15,
    });

    vi.spyOn(documentHooks, "useDocumentsList").mockReturnValue({
      data: {
        data: [
          {
            id: "doc-read-1",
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
        id: "doc-read-1",
        filename: "attention.pdf",
        title: "Attention Is All You Need",
        status: "completed",
        access_status: "open_access_pdf",
        file_size_bytes: 20480,
        page_count: 15,
      },
      isLoading: false,
    } as unknown as ReturnType<typeof documentHooks.useDocumentDetail>);
    vi.spyOn(documentHooks, "useDocumentStructure").mockReturnValue({ data: undefined } as unknown as ReturnType<typeof documentHooks.useDocumentStructure>);
    vi.spyOn(documentHooks, "useDocumentReferences").mockReturnValue({ data: undefined } as unknown as ReturnType<typeof documentHooks.useDocumentReferences>);
    vi.spyOn(documentHooks, "useDocumentSummary").mockReturnValue({ data: undefined } as unknown as ReturnType<typeof documentHooks.useDocumentSummary>);
    vi.spyOn(documentHooks, "useDeleteDocumentMutation").mockReturnValue({ mutateAsync: vi.fn() } as unknown as ReturnType<typeof documentHooks.useDeleteDocumentMutation>);
    vi.spyOn(sessionHooks, "useSessionDetail").mockReturnValue({
      data: { data: { id: "session-read-1", title: "Attention Is All You Need", version: 1 } },
    } as unknown as ReturnType<typeof sessionHooks.useSessionDetail>);
    vi.spyOn(sessionHooks, "useAddSessionDocumentMutation").mockReturnValue({ mutateAsync: vi.fn() } as unknown as ReturnType<typeof sessionHooks.useAddSessionDocumentMutation>);
    vi.spyOn(sessionHooks, "useUpdateSessionViewportMutation").mockReturnValue({ mutate: vi.fn(), mutateAsync: vi.fn() } as unknown as ReturnType<typeof sessionHooks.useUpdateSessionViewportMutation>);
    vi.spyOn(sessionHooks, "useUpdateSessionMetadataMutation").mockReturnValue({ mutateAsync: vi.fn() } as unknown as ReturnType<typeof sessionHooks.useUpdateSessionMetadataMutation>);
    vi.spyOn(sessionHooks, "useDeleteSessionMutation").mockReturnValue({ mutateAsync: vi.fn() } as unknown as ReturnType<typeof sessionHooks.useDeleteSessionMutation>);
    vi.spyOn(noteHooks, "useCreateNoteMutation").mockReturnValue({ mutateAsync: vi.fn() } as unknown as ReturnType<typeof noteHooks.useCreateNoteMutation>);

    vi.spyOn(sessionsApi, "listSessionThreads").mockResolvedValue([
      {
        id: "thread-alpha",
        session_id: "session-read-1",
        title: "Main Discussion",
        turn_count: 1,
        last_message_preview: "",
        created_at: "2026-11-23T08:00:00Z",
        updated_at: "2026-11-23T09:00:00Z",
      },
      {
        id: "thread-beta",
        session_id: "session-read-1",
        title: "Complexity Analysis",
        turn_count: 1,
        last_message_preview: "",
        created_at: "2026-11-23T09:15:00Z",
        updated_at: "2026-11-23T09:30:00Z",
      },
    ]);
    vi.spyOn(sessionsApi, "listSessionMessages").mockResolvedValue({
      data: [
        {
          id: "turn-beta-1",
          session_id: "session-read-1",
          question: "Beta question",
          answer: "Beta answer",
          citations: [],
          created_at: "2026-11-23T09:30:00Z",
        },
      ],
      meta: { total: 1, page: 1, per_page: 50, total_pages: 1, request_id: "r1", timestamp: "" },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });
    vi.spyOn(sessionsApi, "createSessionThread").mockResolvedValue({
      id: "thread-gamma",
      session_id: "session-read-1",
      title: "New Chat",
      turn_count: 0,
      last_message_preview: null,
      created_at: "2026-11-23T10:00:00Z",
      updated_at: "2026-11-23T10:00:00Z",
    });

    const onThreadMessagesSync = vi.fn();
    renderWithProviders(
      <DashboardWorkspace
        messages={[]}
        inputText=""
        onChangeText={vi.fn()}
        onSend={vi.fn()}
        isGenerating={false}
        onStopGeneration={vi.fn()}
        onResetChat={vi.fn()}
        onThreadMessagesSync={onThreadMessagesSync}
        sessionId="session-read-1"
        initialAssistantOpen={true}
      />,
      ["/reading/session-read-1"]
    );

    const switcher = screen.getByTestId("reading-thread-switcher") as HTMLSelectElement;
    await waitFor(() => {
      expect(switcher.value).toBe("thread-alpha");
    });

    fireEvent.change(switcher, { target: { value: "thread-beta" } });
    await waitFor(() => {
      expect(onThreadMessagesSync).toHaveBeenCalledWith(
        expect.arrayContaining([
          expect.objectContaining({ role: "user", content: "Beta question" }),
          expect.objectContaining({ role: "assistant", content: "Beta answer" }),
        ])
      );
    });

    fireEvent.click(screen.getByTestId("reading-new-thread-btn"));
    await waitFor(() => {
      expect(onThreadMessagesSync).toHaveBeenCalledWith([]);
    });
  });
});
