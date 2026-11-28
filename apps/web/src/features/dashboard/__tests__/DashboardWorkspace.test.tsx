import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { MemoryRouter, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { DashboardWorkspace } from "../components/DashboardWorkspace";
import { useWorkspaceStore } from "../stores/useWorkspaceStore";
import { useReaderStore } from "@/features/reader/stores/useReaderStore";
import * as documentHooks from "@/features/documents/hooks/useDocumentQueries";
import * as sessionHooks from "@/features/sessions/hooks/useSessionsQuery";
import * as noteHooks from "@/features/notes/hooks/useNotesQuery";

// Mock child reader components
vi.mock("@/features/reader/components/PdfCanvasViewer", () => ({
  PdfCanvasViewer: () => <div data-testid="mock-pdf-canvas-viewer">PdfCanvasViewer</div>,
}));

vi.mock("@/features/reader/components/AbstractOnlyViewer", () => ({
  AbstractOnlyViewer: ({ document }: { document: { title?: string } }) => (
    <div data-testid="mock-abstract-only-viewer">AbstractOnlyViewer: {document?.title}</div>
  ),
}));

// Mock API client
vi.mock("@/features/documents/api/documentsApi", () => ({
  documentsApi: {
    getDocumentFileUrl: vi.fn((id: string) => `/api/v1/documents/${id}/file`),
    extractReferences: vi.fn(),
  },
}));

describe("DashboardWorkspace Conditional Reader Routing", () => {
  let queryClient: QueryClient;

  beforeEach(() => {
    vi.clearAllMocks();
    queryClient = new QueryClient({
      defaultOptions: {
        queries: { retry: false },
      },
    });

    useWorkspaceStore.setState({
      activeSessionId: "session-1",
      activeDocumentId: "doc-1",
      documentTitle: "Sample Paper",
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

    // Default mock hook returns
    vi.spyOn(documentHooks, "useDocumentsList").mockReturnValue({
      data: {
        data: [
          {
            id: "doc-1",
            filename: "sample.pdf",
            title: "Sample Paper",
            status: "completed",
            is_persistent: true,
            created_at: new Date().toISOString(),
          },
        ],
        meta: { total: 1, page: 1, per_page: 10, total_pages: 1 },
      },
      isLoading: false,
    } as any);

    vi.spyOn(documentHooks, "useDocumentStructure").mockReturnValue({
      data: undefined,
    } as any);

    vi.spyOn(documentHooks, "useDocumentReferences").mockReturnValue({
      data: undefined,
    } as any);

    vi.spyOn(documentHooks, "useDocumentSummary").mockReturnValue({
      data: undefined,
    } as any);

    vi.spyOn(documentHooks, "useDeleteDocumentMutation").mockReturnValue({
      mutateAsync: vi.fn(),
    } as any);

    vi.spyOn(sessionHooks, "useSessionDetail").mockReturnValue({
      data: {
        data: {
          id: "session-1",
          title: "Session 1",
          version: 1,
          viewport_state: { page: 1, zoom_ratio: 1.0 },
        },
      },
    } as any);

    vi.spyOn(sessionHooks, "useAddSessionDocumentMutation").mockReturnValue({
      mutateAsync: vi.fn(),
    } as any);

    vi.spyOn(sessionHooks, "useUpdateSessionViewportMutation").mockReturnValue({
      mutateAsync: vi.fn(),
    } as any);

    vi.spyOn(sessionHooks, "useUpdateSessionMetadataMutation").mockReturnValue({
      mutateAsync: vi.fn(),
    } as any);

    vi.spyOn(sessionHooks, "useDeleteSessionMutation").mockReturnValue({
      mutateAsync: vi.fn(),
    } as any);

    vi.spyOn(noteHooks, "useCreateNoteMutation").mockReturnValue({
      mutateAsync: vi.fn(),
    } as any);
  });

  it("renders AbstractOnlyViewer and does NOT render PdfCanvasViewer when access_status is 'abstract_only'", () => {
    vi.spyOn(documentHooks, "useDocumentDetail").mockReturnValue({
      data: {
        id: "doc-1",
        filename: "sample.pdf",
        title: "Abstract Only Paper",
        authors: ["Author 1"],
        publication_year: 2024,
        doi: "10.1234/test",
        chunk_count: 0,
        file_size_bytes: 0,
        status: "abstract_only",
        access_status: "abstract_only",
        is_persistent: false,
        pages_metadata: [],
        created_at: new Date().toISOString(),
      },
      isLoading: false,
    } as any);

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <DashboardWorkspace
            messages={[]}
            inputText=""
            onChangeText={vi.fn()}
            onSend={vi.fn()}
            isGenerating={false}
            onStopGeneration={vi.fn()}
            onResetChat={vi.fn()}
            sessionId="session-1"
          />
        </MemoryRouter>
      </QueryClientProvider>
    );

    expect(screen.getByTestId("mock-abstract-only-viewer")).toBeInTheDocument();
    expect(screen.getByText(/AbstractOnlyViewer: Abstract Only Paper/)).toBeInTheDocument();
    expect(screen.queryByTestId("mock-pdf-canvas-viewer")).not.toBeInTheDocument();
  });

  it("renders PdfCanvasViewer and does NOT render AbstractOnlyViewer when access_status is 'open_access_pdf'", () => {
    vi.spyOn(documentHooks, "useDocumentDetail").mockReturnValue({
      data: {
        id: "doc-1",
        filename: "sample.pdf",
        title: "Full PDF Paper",
        authors: ["Author 2"],
        publication_year: 2023,
        doi: "10.1234/full",
        chunk_count: 5,
        file_size_bytes: 10240,
        status: "completed",
        access_status: "open_access_pdf",
        is_persistent: true,
        pages_metadata: [],
        created_at: new Date().toISOString(),
      },
      isLoading: false,
    } as any);

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <DashboardWorkspace
            messages={[]}
            inputText=""
            onChangeText={vi.fn()}
            onSend={vi.fn()}
            isGenerating={false}
            onStopGeneration={vi.fn()}
            onResetChat={vi.fn()}
            sessionId="session-1"
          />
        </MemoryRouter>
      </QueryClientProvider>
    );

    expect(screen.getByTestId("mock-pdf-canvas-viewer")).toBeInTheDocument();
    expect(screen.queryByTestId("mock-abstract-only-viewer")).not.toBeInTheDocument();
  });
});

describe("DashboardWorkspace URL Synchronization (?view=references)", () => {
  let queryClient: QueryClient;

  beforeEach(() => {
    vi.clearAllMocks();
    queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    useWorkspaceStore.setState({
      activeSessionId: "session-1",
      activeDocumentId: "doc-1",
      documentTitle: "Sample Paper",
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
        data: [{ id: "doc-1", filename: "sample.pdf", title: "Sample Paper", status: "completed", is_persistent: true }],
        meta: { total: 1, page: 1, per_page: 10, total_pages: 1 },
      },
      isLoading: false,
    } as any);

    vi.spyOn(documentHooks, "useDocumentDetail").mockReturnValue({
      data: { id: "doc-1", title: "Sample Paper", access_status: "open_access_pdf" },
      isLoading: false,
    } as any);

    vi.spyOn(documentHooks, "useDocumentStructure").mockReturnValue({ data: undefined } as any);
    vi.spyOn(documentHooks, "useDocumentReferences").mockReturnValue({
      data: {
        document_id: "doc-1",
        references: [
          {
            ref_index: 1,
            raw_text: "Vaswani et al. (2017)",
            parsed: { title: "Attention Is All You Need", authors: ["Vaswani et al."], year: 2017 },
          },
        ],
      },
    } as any);
    vi.spyOn(documentHooks, "useDocumentSummary").mockReturnValue({ data: undefined } as any);
    vi.spyOn(sessionHooks, "useSessionDetail").mockReturnValue({
      data: { data: { id: "session-1", title: "Session 1", viewport_state: { page: 1 } } },
    } as any);
  });

  it("mounts reference drawer when URL has ?view=references and closes it when clicking close button", async () => {
    function LocationWatcher() {
      const location = useLocation();
      return <div data-testid="test-location">{location.pathname + location.search}</div>;
    }

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/reading/session-1?view=references"]}>
          <DashboardWorkspace
            messages={[]}
            inputText=""
            onChangeText={vi.fn()}
            onSend={vi.fn()}
            isGenerating={false}
            onStopGeneration={vi.fn()}
            onResetChat={vi.fn()}
            sessionId="session-1"
          />
          <LocationWatcher />
        </MemoryRouter>
      </QueryClientProvider>
    );

    // Modal/Drawer should be open because ?view=references is present
    expect(screen.getByTestId("smart-reference-drawer")).toBeInTheDocument();
    expect(screen.getByTestId("test-location")).toHaveTextContent("/reading/session-1?view=references");

    // Click close button
    const closeBtn = screen.getByTestId("close-drawer-btn");
    fireEvent.click(closeBtn);

    // URL parameter view=references should be removed
    await waitFor(() => {
      expect(screen.getByTestId("test-location")).toHaveTextContent("/reading/session-1");
      expect(screen.getByTestId("test-location")).not.toHaveTextContent("view=references");
    });
  });

  it("opens reference drawer and sets view=references while preserving other search params", async () => {
    function LocationWatcher() {
      const location = useLocation();
      return <div data-testid="test-location">{location.pathname + location.search}</div>;
    }

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/reading/session-1?page=2"]}>
          <DashboardWorkspace
            messages={[]}
            inputText=""
            onChangeText={vi.fn()}
            onSend={vi.fn()}
            isGenerating={false}
            onStopGeneration={vi.fn()}
            onResetChat={vi.fn()}
            sessionId="session-1"
          />
          <LocationWatcher />
        </MemoryRouter>
      </QueryClientProvider>
    );

    expect(screen.queryByTestId("smart-reference-drawer")).not.toBeInTheDocument();
    expect(screen.getByTestId("test-location")).toHaveTextContent("/reading/session-1?page=2");

    // Open overflow menu and click open references
    const overflowMenuBtn = screen.getByTestId("viewport-overflow-menu-btn");
    fireEvent.click(overflowMenuBtn);

    const openRefBtn = screen.getByTestId("overflow-open-references-btn");
    fireEvent.click(openRefBtn);

    await waitFor(() => {
      expect(screen.getByTestId("smart-reference-drawer")).toBeInTheDocument();
      expect(screen.getByTestId("test-location")).toHaveTextContent("page=2");
      expect(screen.getByTestId("test-location")).toHaveTextContent("view=references");
    });

    // Close the drawer and ensure page=2 is still preserved
    const closeBtn = screen.getByTestId("close-drawer-btn");
    fireEvent.click(closeBtn);

    await waitFor(() => {
      expect(screen.getByTestId("test-location")).toHaveTextContent("page=2");
      expect(screen.getByTestId("test-location")).not.toHaveTextContent("view=references");
    });
  });

  it("displays real paper titles from sessionDetail.documents in DocumentTabBar instead of 'Bài báo <id>' fallback", () => {
    useReaderStore.setState({
      activeDocumentId: "76e35387-6498-452e-af9c-5ff72e676c97",
      openDocumentIds: ["doc-1", "76e35387-6498-452e-af9c-5ff72e676c97"],
      currentPage: 3,
      totalPages: 15,
    });

    vi.spyOn(sessionHooks, "useSessionDetail").mockReturnValue({
      data: {
        data: {
          id: "session-1",
          title: "Session 1",
          viewport_state: { page: 1 },
          documents: [
            {
              id: "76e35387-6498-452e-af9c-5ff72e676c97",
              title: "Le",
              filename: "reference_3.pdf",
              status: "abstract_only",
              file_size_bytes: 0,
              added_at: new Date().toISOString(),
              display_order: 1,
            },
          ],
        },
      },
    } as any);

    vi.spyOn(documentHooks, "useDocumentDetail").mockReturnValue({
      data: {
        id: "76e35387-6498-452e-af9c-5ff72e676c97",
        filename: "reference_3.pdf",
        title: "Le",
        file_size_bytes: 0,
        status: "abstract_only",
        access_status: "paywalled",
        is_persistent: false,
        pages_metadata: [],
        created_at: new Date().toISOString(),
      },
      isLoading: false,
    } as any);

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <DashboardWorkspace
            messages={[]}
            inputText=""
            onChangeText={vi.fn()}
            onSend={vi.fn()}
            isGenerating={false}
            onStopGeneration={vi.fn()}
            onResetChat={vi.fn()}
            sessionId="session-1"
          />
        </MemoryRouter>
      </QueryClientProvider>
    );

    expect(screen.queryByText(/Bài báo 76e353/i)).not.toBeInTheDocument();
    expect(screen.getAllByText("Le").length).toBeGreaterThan(0);
    // Page count should reset for abstract_only docs instead of showing stale 3 / 15
    expect(screen.queryByText("15")).not.toBeInTheDocument();
  });

  it("renders AbstractOnlyViewer instead of 404 PdfCanvasViewer when document is downloading with 0 bytes", () => {
    vi.spyOn(documentHooks, "useDocumentDetail").mockReturnValue({
      data: {
        id: "doc-1",
        filename: "ref.pdf",
        title: "Pending Ref Paper",
        file_size_bytes: 0,
        status: "downloading",
        access_status: "open_access_pdf",
        is_persistent: false,
        pages_metadata: [],
        created_at: new Date().toISOString(),
      },
      isLoading: false,
    } as any);

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <DashboardWorkspace
            messages={[]}
            inputText=""
            onChangeText={vi.fn()}
            onSend={vi.fn()}
            isGenerating={false}
            onStopGeneration={vi.fn()}
            onResetChat={vi.fn()}
            sessionId="session-1"
          />
        </MemoryRouter>
      </QueryClientProvider>
    );

    expect(screen.getByTestId("mock-abstract-only-viewer")).toBeInTheDocument();
    expect(screen.queryByTestId("mock-pdf-canvas-viewer")).not.toBeInTheDocument();
  });

  it("displays an error notification banner when re-extracting references fails", async () => {
    const { documentsApi } = await import("@/features/documents/api/documentsApi");
    vi.mocked(documentsApi.extractReferences).mockRejectedValueOnce(
      new Error("Underlying physical file for document not found.")
    );

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/reading/session-1?view=references"]}>
          <DashboardWorkspace
            messages={[]}
            inputText=""
            onChangeText={vi.fn()}
            onSend={vi.fn()}
            isGenerating={false}
            onStopGeneration={vi.fn()}
            onResetChat={vi.fn()}
            sessionId="session-1"
          />
        </MemoryRouter>
      </QueryClientProvider>
    );

    const reextractBtn = screen.getByRole("button", { name: "Bóc tách lại danh mục tham khảo" });
    fireEvent.click(reextractBtn);

    await waitFor(() => {
      expect(screen.getByTestId("workspace-toast-banner")).toHaveTextContent(
        /Underlying physical file for document not found|Không thể phân giải lại/i
      );
    });
  });

  it("disables CSS width transition while actively dragging the split-pane divider", () => {
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/reading/session-1"]}>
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
          />
        </MemoryRouter>
      </QueryClientProvider>
    );

    const divider = screen.getByRole("separator");
    const readerPane = screen.getByTestId("paper-reader-container");
    const assistantPane = screen.getByTestId("assistant-pane-container");

    expect(readerPane.className).toContain("transition-[width]");
    fireEvent.pointerDown(divider);

    expect(readerPane.className).not.toContain("transition-[width]");
    expect(assistantPane.className).not.toContain("transition-[width]");

    fireEvent.pointerUp(window);
    expect(readerPane.className).toContain("transition-[width]");
  });

  it("fetches paper-scoped recent chats in empty state, navigates on click, and creates a pre-attached reading session from header switcher", async () => {
    const { sessionsApi } = await import("@/features/sessions/api/sessionsApi");
    const listSpy = vi.spyOn(sessionsApi, "listSessions").mockResolvedValue({
      data: [
        {
          id: "session-1",
          title: "Current Session",
          document_count: 1,
          active_tab: "chat",
          is_archived: false,
          workspace_type: "reading",
          message_count: 2,
          created_at: "2026-11-21T08:00:00Z",
          updated_at: "2026-11-21T11:50:00Z",
        },
        {
          id: "session-prev-1",
          title: "Deep Dive: Self-Attention",
          document_count: 1,
          active_tab: "chat",
          is_archived: false,
          workspace_type: "reading",
          message_count: 4,
          created_at: "2026-11-21T07:00:00Z",
          updated_at: "2026-11-21T11:00:00Z",
        },
        {
          id: "session-empty-paper-default",
          title: "Nghiên cứu: Sample Paper",
          document_count: 1,
          active_tab: "chat",
          is_archived: false,
          workspace_type: "reading",
          message_count: 0,
          created_at: "2026-11-21T06:00:00Z",
          updated_at: "2026-11-21T10:30:00Z",
        },
        {
          id: "session-prev-2",
          title: "Positional Encoding Check",
          document_count: 1,
          active_tab: "chat",
          is_archived: false,
          workspace_type: "reading",
          message_count: 3,
          created_at: "2026-11-21T05:00:00Z",
          updated_at: "2026-11-21T09:00:00Z",
        },
        {
          id: "session-prev-3",
          title: "Decoder Masking Notes",
          document_count: 1,
          active_tab: "chat",
          is_archived: false,
          workspace_type: "reading",
          message_count: 1,
          created_at: "2026-11-21T04:00:00Z",
          updated_at: "2026-11-21T08:00:00Z",
        },
        {
          id: "session-prev-4",
          title: "Overflow Older Thread",
          document_count: 1,
          active_tab: "chat",
          is_archived: false,
          workspace_type: "reading",
          message_count: 5,
          created_at: "2026-11-21T03:00:00Z",
          updated_at: "2026-11-21T07:00:00Z",
        },
      ],
      meta: { total: 6, page: 1, per_page: 10, total_pages: 1, request_id: "req-1", timestamp: "2026-11-21T12:00:00Z" },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });
    const createSpy = vi.spyOn(sessionsApi, "createSession").mockResolvedValue({
      data: {
        id: "session-fresh-99",
        title: "Nghiên cứu: Sample Paper",
        document_ids: ["doc-1"],
        active_document_id: "doc-1",
        viewport_state: { page: 1, zoom_ratio: 1, scroll_top: 0 },
        active_tab: "chat",
        is_archived: false,
        version: 1,
        workspace_type: "reading",
        created_at: "2026-11-21T12:00:00Z",
        updated_at: "2026-11-21T12:00:00Z",
      },
      headers: new Headers(),
      etag: '"v1"',
    });

    function LocationWatcher() {
      const location = useLocation();
      return <div data-testid="test-location">{location.pathname}</div>;
    }

    const { rerender } = render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/reading/session-1"]}>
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
          />
          <LocationWatcher />
        </MemoryRouter>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(listSpy).toHaveBeenCalledWith({
        document_id: "doc-1",
        workspace_type: "reading",
        per_page: 10,
      });
    });

    expect(await screen.findByText("Continue a recent chat")).toBeInTheDocument();
    const recentItems = screen.getAllByTestId("recent-chat-item");
    expect(recentItems).toHaveLength(3);
    expect(recentItems[0]).toHaveTextContent("Deep Dive: Self-Attention");
    expect(recentItems[1]).toHaveTextContent("Positional Encoding Check");
    expect(recentItems[2]).toHaveTextContent("Decoder Masking Notes");
    expect(screen.queryByText("Overflow Older Thread")).toBeNull();
    expect(screen.queryByText("Nghiên cứu: Sample Paper")).toBeNull();

    // Clicking a recent chat navigates to /reading/{id}
    fireEvent.click(recentItems[0]);
    expect(screen.getByTestId("test-location")).toHaveTextContent("/reading/session-prev-1");

    // Clicking New Conversation while already on a 0-turn active session short-circuits duplicate empty-session creation
    expect(screen.queryByText("New Chat")).toBeNull();
    fireEvent.click(screen.getByTestId("thread-switcher-trigger"));
    fireEvent.click(screen.getByTestId("new-thread-btn"));
    expect(createSpy).not.toHaveBeenCalled();

    // Once an active session has turns, header switcher New Conversation enters Lazy Draft
    // inside the same Reading project instead of spawning a duplicate Reading session
    rerender(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/reading/session-2"]}>
          <DashboardWorkspace
            messages={[
              {
                id: "m-1",
                session_id: "session-2",
                role: "user",
                content: "Summarize section 3",
                created_at: "2026-11-21T11:55:00Z",
              },
            ]}
            inputText=""
            onChangeText={vi.fn()}
            onSend={vi.fn()}
            isGenerating={false}
            onStopGeneration={vi.fn()}
            onResetChat={vi.fn()}
            sessionId="session-2"
            initialAssistantOpen={true}
          />
          <LocationWatcher />
        </MemoryRouter>
      </QueryClientProvider>
    );

    expect(screen.getByText("Summarize section 3")).toBeInTheDocument();
    fireEvent.click(screen.getByTestId("thread-switcher-trigger"));
    fireEvent.click(screen.getByTestId("new-thread-btn"));

    await waitFor(() => {
      expect(createSpy).not.toHaveBeenCalled();
      expect(screen.getByTestId("chat-empty-state")).toBeInTheDocument();
      expect(screen.queryByText("Summarize section 3")).not.toBeInTheDocument();
    });

    listSpy.mockRestore();
    createSpy.mockRestore();
  });

  it("renders tab-synced color-coded citation pills and switches activeDocumentId + page + bbox on click", () => {
    useReaderStore.setState({
      activeDocumentId: "doc-1",
      openDocumentIds: ["doc-1", "doc-2"],
      currentPage: 1,
      totalPages: 5,
    });

    vi.spyOn(documentHooks, "useDocumentDetail").mockImplementation((docId) => {
      if (docId === "doc-2") {
        return {
          data: {
            id: "doc-2",
            filename: "bert.pdf",
            title: "BERT: Pre-training of Deep Bidirectional Transformers",
            file_size_bytes: 2048,
            status: "completed",
            is_persistent: true,
            page_count: 16,
            pages_metadata: [],
            created_at: new Date().toISOString(),
          },
          isLoading: false,
        } as any;
      }
      return {
        data: {
          id: "doc-1",
          filename: "attention.pdf",
          title: "Attention Is All You Need",
          file_size_bytes: 1024,
          status: "completed",
          is_persistent: true,
          page_count: 15,
          pages_metadata: [],
          created_at: new Date().toISOString(),
        },
        isLoading: false,
      } as any;
    });

    vi.spyOn(sessionHooks, "useSessionDetail").mockReturnValue({
      data: {
        data: {
          id: "session-1",
          title: "Multi-Paper Session",
          viewport_state: { page: 1 },
          documents: [
            {
              id: "doc-1",
              title: "Attention Is All You Need",
              filename: "attention.pdf",
              status: "completed",
              file_size_bytes: 1024,
              added_at: new Date().toISOString(),
              display_order: 0,
            },
            {
              id: "doc-2",
              title: "BERT: Pre-training of Deep Bidirectional Transformers",
              filename: "bert.pdf",
              status: "completed",
              file_size_bytes: 2048,
              added_at: new Date().toISOString(),
              display_order: 1,
            },
          ],
        },
      },
    } as any);

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/reading/session-1"]}>
          <DashboardWorkspace
            messages={[
              {
                id: "m-multi",
                session_id: "session-1",
                role: "assistant",
                content: "Compare [Cite:1|Self-Attention] with [Cite:2].",
                created_at: new Date().toISOString(),
                citations: [
                  {
                    citation_id: "cit_1",
                    document_id: "doc-1",
                    paper_title: "Attention Is All You Need",
                    page_number: 3,
                    concept_name: "Self-Attention",
                    bbox: [0.1, 0.2, 0.8, 0.3, 3],
                    snippet: "Self-attention relates different positions...",
                  },
                  {
                    citation_id: "cit_2",
                    document_id: "doc-2",
                    paper_title: "BERT: Pre-training of Deep Bidirectional Transformers",
                    page_number: 9,
                    bbox: [0.15, 0.25, 0.85, 0.35, 9],
                    snippet: "BERT uses masked language models...",
                  },
                ],
              },
            ]}
            inputText=""
            onChangeText={vi.fn()}
            onSend={vi.fn()}
            isGenerating={false}
            onStopGeneration={vi.fn()}
            onResetChat={vi.fn()}
            sessionId="session-1"
            initialAssistantOpen={true}
          />
        </MemoryRouter>
      </QueryClientProvider>
    );

    const tabDots = screen.getAllByTestId("tab-paper-color-dot");
    expect(tabDots).toHaveLength(2);

    const pillDots = screen.getAllByTestId("citation-paper-dot");
    expect(pillDots).toHaveLength(2);
    expect((pillDots[0] as HTMLElement).style.backgroundColor).toBe(
      (tabDots[0] as HTMLElement).style.backgroundColor
    );
    expect((pillDots[1] as HTMLElement).style.backgroundColor).toBe(
      (tabDots[1] as HTMLElement).style.backgroundColor
    );

    const pills = screen.getAllByTestId("concept-pill");
    expect(pills[0].textContent).toContain("Attention ·");
    expect(pills[0].textContent).toContain("Self-Attention");
    expect(pills[1].textContent).toContain("BERT");
    expect(pills[1].textContent).not.toContain("Page 9");

    // Clicking pill for doc-2 switches active tab, sets page 9 (not clamped to doc-1's 5), and highlights bbox
    fireEvent.click(pills[1]);
    const readerState = useReaderStore.getState();
    expect(readerState.activeDocumentId).toBe("doc-2");
    expect(readerState.currentPage).toBe(9);
    expect(readerState.activeBbox).toEqual([0.15, 0.25, 0.85, 0.35, 9]);
  });
});
