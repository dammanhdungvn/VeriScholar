import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import {
  createMemoryRouter,
  RouterProvider,
  MemoryRouter,
  useLocation,
} from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { router } from "@/app/routes";
import { AppLayout } from "@/features/dashboard/components/AppLayout";
import { DashboardContainer } from "@/features/dashboard/components/DashboardContainer";
import { DashboardTaskbar } from "@/features/dashboard/components/DashboardTaskbar";
import { DiscoveryPage } from "@/features/discovery/components/DiscoveryPage";
import { LibraryPage } from "@/features/library/components/LibraryPage";
import { KnowledgeGraphPage } from "@/features/graph/components/KnowledgeGraphPage";
import { WritingWorkspace } from "@/features/writing/components/WritingWorkspace";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";
import { useWorkspaceStore } from "@/features/dashboard/stores/useWorkspaceStore";
import * as dashboardSessionsHook from "@/features/dashboard/hooks/useDashboardSessions";
import * as documentHooks from "@/features/documents/hooks/useDocumentQueries";
import { discoveryApi } from "@/features/discovery/api/discoveryApi";
import { sessionsApi } from "@/features/sessions/api/sessionsApi";

vi.mock("@/features/dashboard/components/DashboardAmbientBackground", () => ({
  DashboardAmbientBackground: () => <div data-testid="mock-ambient-bg" />,
}));

vi.mock("@/features/reader/components/PdfCanvasViewer", () => ({
  PdfCanvasViewer: () => <div data-testid="mock-pdf-canvas-viewer">PDF Viewer</div>,
}));

vi.mock("@/features/reader/components/AbstractOnlyViewer", () => ({
  AbstractOnlyViewer: () => <div data-testid="mock-abstract-only-viewer">Abstract Viewer</div>,
}));

vi.mock("@/features/graph/components/KnowledgeGraphWorkspaceView", () => ({
  KnowledgeGraphWorkspaceView: ({
    onSelectDocument,
  }: {
    onSelectDocument: (doc: { id: string; title?: string; filename: string }) => void;
  }) => (
    <div data-testid="mock-wiki-graph-view">
      <button
        type="button"
        data-testid="wiki-open-doc-btn"
        onClick={() =>
          onSelectDocument({
            id: "doc-wiki-1",
            title: "GraphRAG Paper",
            filename: "graphrag.pdf",
          })
        }
      >
        Open Wiki Doc
      </button>
    </div>
  ),
  WikiGraphWorkspaceView: ({
    onSelectDocument,
  }: {
    onSelectDocument: (doc: { id: string; title?: string; filename: string }) => void;
  }) => (
    <div data-testid="mock-wiki-graph-view">
      <button
        type="button"
        data-testid="wiki-open-doc-btn"
        onClick={() =>
          onSelectDocument({
            id: "doc-wiki-1",
            title: "GraphRAG Paper",
            filename: "graphrag.pdf",
          })
        }
      >
        Open Wiki Doc
      </button>
    </div>
  ),
}));

function Locationprobe() {
  const location = useLocation();
  return (
    <div data-testid="location-probe">
      {location.pathname}
      {location.search}
    </div>
  );
}

function createTestQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });
}

describe("Semantic Frontend Routes (/reading/:sessionId & /search)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useDashboardStore.setState({
      sidebarState: "expanded",
      activeSessionId: undefined,
      appMode: "chat",
    });
    useWorkspaceStore.getState().resetWorkspace();
  });

  it("renders Deep Reading workspace at /reading/:sessionId", async () => {
    vi.spyOn(dashboardSessionsHook, "useDashboardSessions").mockReturnValue({
      sessions: [
        {
          id: "sess-reading-101",
          title: "Attention Deep Reading",
          document_ids: ["doc-101"],
          is_archived: false,
          created_at: "2026-11-07T00:00:00Z",
          updated_at: "2026-11-07T00:00:00Z",
        },
      ],
      activeSession: {
        id: "sess-reading-101",
        title: "Attention Deep Reading",
        document_ids: ["doc-101"],
        is_archived: false,
        created_at: "2026-11-07T00:00:00Z",
        updated_at: "2026-11-07T00:00:00Z",
      },
      selectSession: vi.fn(),
      createSession: vi.fn(),
      deleteSession: vi.fn(),
      updateTitle: vi.fn(),
    } as any);

    const testRouter = createMemoryRouter(router.routes, {
      initialEntries: ["/reading/sess-reading-101"],
    });

    render(
      <QueryClientProvider client={createTestQueryClient()}>
        <RouterProvider router={testRouter} />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(testRouter.state.location.pathname).toBe("/reading/sess-reading-101");
      expect(screen.getAllByText(/Attention Deep Reading/i).length).toBeGreaterThan(0);
    });
  });

  it("renders Paper Search / DiscoveryPage at /search", async () => {
    vi.spyOn(dashboardSessionsHook, "useDashboardSessions").mockReturnValue({
      sessions: [],
      selectSession: vi.fn(),
      createSession: vi.fn(),
      deleteSession: vi.fn(),
      updateTitle: vi.fn(),
    } as any);

    const testRouter = createMemoryRouter(router.routes, {
      initialEntries: ["/search"],
    });

    render(
      <QueryClientProvider client={createTestQueryClient()}>
        <RouterProvider router={testRouter} />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(testRouter.state.location.pathname).toBe("/search");
      expect(screen.getByText(/^Discovery$/i)).toBeInTheDocument();
    });
  });

  it("renders SessionsManagerPage at /sessions", async () => {
    vi.spyOn(sessionsApi, "listSessions").mockResolvedValue({
      data: [],
      meta: {
        total: 0,
        page: 1,
        per_page: 50,
        total_pages: 0,
        request_id: "req-test",
        timestamp: "2026-11-09T00:00:00Z",
      },
      links: {
        first: "",
        prev: null,
        self: "",
        next: null,
        last: "",
      },
    });

    const testRouter = createMemoryRouter(router.routes, {
      initialEntries: ["/sessions"],
    });

    render(
      <QueryClientProvider client={createTestQueryClient()}>
        <RouterProvider router={testRouter} />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(testRouter.state.location.pathname).toBe("/sessions");
      expect(screen.getByText("Chats & Tasks")).toBeInTheDocument();
    });
  });

  it("redirects legacy /dashboard/:sessionId and /research/:sessionId to /reading/:sessionId, and /reading to /dashboard", async () => {
    vi.spyOn(dashboardSessionsHook, "useDashboardSessions").mockReturnValue({
      sessions: [],
      selectSession: vi.fn(),
      createSession: vi.fn(),
      deleteSession: vi.fn(),
      updateTitle: vi.fn(),
    } as any);

    const legacyDashboardRouter = createMemoryRouter(router.routes, {
      initialEntries: ["/dashboard/sess-legacy-1"],
    });
    const { unmount: unmount1 } = render(
      <QueryClientProvider client={createTestQueryClient()}>
        <RouterProvider router={legacyDashboardRouter} />
      </QueryClientProvider>
    );
    await waitFor(() => {
      expect(legacyDashboardRouter.state.location.pathname).toBe("/reading/sess-legacy-1");
    });
    unmount1();

    const legacyResearchRouter = createMemoryRouter(router.routes, {
      initialEntries: ["/research/sess-legacy-2"],
    });
    const { unmount: unmount2 } = render(
      <QueryClientProvider client={createTestQueryClient()}>
        <RouterProvider router={legacyResearchRouter} />
      </QueryClientProvider>
    );
    await waitFor(() => {
      expect(legacyResearchRouter.state.location.pathname).toBe("/reading/sess-legacy-2");
    });
    unmount2();

    const bareReadingRouter = createMemoryRouter(router.routes, {
      initialEntries: ["/reading"],
    });
    const { unmount: unmount3 } = render(
      <QueryClientProvider client={createTestQueryClient()}>
        <RouterProvider router={bareReadingRouter} />
      </QueryClientProvider>
    );
    await waitFor(() => {
      expect(bareReadingRouter.state.location.pathname).toBe("/dashboard");
    });
    unmount3();
  });

  it("pushes /reading/:sessionId when selecting a session in AppLayout & DashboardTaskbar", async () => {
    const dummySessions = [
      {
        id: "sess-taskbar-1",
        title: "Taskbar Session 1",
        is_archived: false,
        created_at: "",
        updated_at: "",
      },
    ];
    vi.spyOn(dashboardSessionsHook, "useDashboardSessions").mockReturnValue({
      sessions: dummySessions,
      selectSession: vi.fn(),
      createSession: vi.fn(),
      deleteSession: vi.fn(),
      updateTitle: vi.fn(),
    } as any);

    render(
      <QueryClientProvider client={createTestQueryClient()}>
        <MemoryRouter initialEntries={["/dashboard"]}>
          <AppLayout />
          <Locationprobe />
        </MemoryRouter>
      </QueryClientProvider>
    );

    fireEvent.click(screen.getByText("Taskbar Session 1"));
    await waitFor(() => {
      expect(screen.getByTestId("location-probe")).toHaveTextContent("/reading/sess-taskbar-1");
    });

    // Also test standalone DashboardTaskbar default onSelectSession
    const { unmount } = render(
      <QueryClientProvider client={createTestQueryClient()}>
        <MemoryRouter initialEntries={["/dashboard"]}>
          <DashboardTaskbar sessions={dummySessions as any} />
          <Locationprobe />
        </MemoryRouter>
      </QueryClientProvider>
    );
    unmount();
  });

  it("pushes /reading/:sessionId when opening a paper from DashboardContainer & DiscoveryPage", async () => {
    vi.spyOn(dashboardSessionsHook, "useDashboardSessions").mockReturnValue({
      sessions: [],
      selectSession: vi.fn(),
      createSession: vi.fn(),
      deleteSession: vi.fn(),
      updateTitle: vi.fn(),
    } as any);

    vi.spyOn(discoveryApi, "search").mockResolvedValue([
      {
        title: "Attention Is All You Need",
        authors: ["Vaswani et al."],
        publication_year: 2017,
        access_status: "open_access_pdf",
        pdf_url: "https://arxiv.org/pdf/1706.03762.pdf",
      },
    ]);
    vi.spyOn(discoveryApi, "openReading").mockResolvedValue({
      session_id: "sess-opened-999",
      document_id: "doc-999",
      status: "completed",
      access_status: "open_access_pdf",
    });

    const { unmount } = render(
      <QueryClientProvider client={createTestQueryClient()}>
        <MemoryRouter initialEntries={["/search"]}>
          <DiscoveryPage />
          <Locationprobe />
        </MemoryRouter>
      </QueryClientProvider>
    );

    const searchInput = screen.getByPlaceholderText(/search papers/i);
    fireEvent.change(searchInput, { target: { value: "Attention" } });
    fireEvent.keyDown(searchInput, { key: "Enter", code: "Enter" });

    await waitFor(() => {
      expect(screen.getByText(/Deep Read|Đọc sâu/i)).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText(/Deep Read|Đọc sâu/i));

    await waitFor(() => {
      expect(screen.getByTestId("location-probe")).toHaveTextContent("/reading/sess-opened-999");
    });
    unmount();

    // Also test DashboardContainer selecting a session from taskbar
    vi.spyOn(dashboardSessionsHook, "useDashboardSessions").mockReturnValue({
      sessions: [
        {
          id: "sess-dc-777",
          title: "Container Session 777",
          is_archived: false,
          created_at: "",
          updated_at: "",
        },
      ],
      selectSession: vi.fn(),
      createSession: vi.fn(),
      deleteSession: vi.fn(),
      updateTitle: vi.fn(),
    } as any);

    render(
      <QueryClientProvider client={createTestQueryClient()}>
        <MemoryRouter initialEntries={["/dashboard"]}>
          <DashboardContainer />
          <Locationprobe />
        </MemoryRouter>
      </QueryClientProvider>
    );

    fireEvent.click(screen.getByText("Container Session 777"));
    await waitFor(() => {
      expect(screen.getByTestId("location-probe")).toHaveTextContent("/reading/sess-dc-777");
    });
  });

  it("pushes /reading/:sessionId from LibraryPage, WikiGraphPage, and WritingWorkspace", async () => {
    const mockCreateSession = vi
      .fn()
      .mockResolvedValue({ id: "sess-lib-888", title: "Research: Attention" });
    vi.spyOn(dashboardSessionsHook, "useDashboardSessions").mockReturnValue({
      sessions: [
        {
          id: "sess-writing-555",
          title: "Writing Linked Session",
          is_archived: false,
          created_at: "",
          updated_at: "",
        },
      ],
      createSession: mockCreateSession,
      selectSession: vi.fn(),
      deleteSession: vi.fn(),
      updateTitle: vi.fn(),
    } as any);

    vi.spyOn(documentHooks, "useDocumentsList").mockReturnValue({
      data: {
        data: [
          {
            id: "doc-lib-1",
            title: "Library Paper 1",
            filename: "lib1.pdf",
            is_starred: true,
            is_persistent: true,
            status: "completed",
            page_count: 10,
            created_at: "2026-11-07T00:00:00Z",
          },
        ],
        total: 1,
        page: 1,
        per_page: 24,
        total_pages: 1,
      },
      isLoading: false,
    } as any);

    vi.spyOn(sessionsApi, "addDocumentToSession").mockResolvedValue({} as any);

    // 1. LibraryPage
    const { unmount: unmountLib } = render(
      <QueryClientProvider client={createTestQueryClient()}>
        <MemoryRouter initialEntries={["/library"]}>
          <LibraryPage />
          <Locationprobe />
        </MemoryRouter>
      </QueryClientProvider>
    );

    fireEvent.click(screen.getByText("Library Paper 1").closest("div")!);
    await waitFor(() => {
      expect(screen.getByTestId("location-probe")).toHaveTextContent("/reading/sess-lib-888");
    });
    unmountLib();

    // 2. KnowledgeGraphPage
    mockCreateSession.mockResolvedValueOnce({ id: "sess-wiki-444", title: "Research: GraphRAG" });
    const { unmount: unmountWiki } = render(
      <QueryClientProvider client={createTestQueryClient()}>
        <MemoryRouter initialEntries={["/graph"]}>
          <KnowledgeGraphPage />
          <Locationprobe />
        </MemoryRouter>
      </QueryClientProvider>
    );

    fireEvent.click(screen.getByTestId("wiki-open-doc-btn"));
    await waitFor(() => {
      expect(screen.getByTestId("location-probe")).toHaveTextContent("/reading/sess-wiki-444");
    });
    unmountWiki();

    // 3. WritingWorkspace taskbar session selection
    const { unmount: unmountWriting } = render(
      <QueryClientProvider client={createTestQueryClient()}>
        <MemoryRouter initialEntries={["/writing"]}>
          <WritingWorkspace
            hideTaskbar={false}
            sessions={[
              {
                id: "sess-writing-555",
                title: "Writing Linked Session",
                is_archived: false,
                created_at: "",
                updated_at: "",
              } as any,
            ]}
          />
          <Locationprobe />
        </MemoryRouter>
      </QueryClientProvider>
    );

    fireEvent.click(screen.getByText("Writing Linked Session"));
    await waitFor(() => {
      expect(screen.getByTestId("location-probe")).toHaveTextContent("/reading/sess-writing-555");
    });
    unmountWriting();
  });

  it("navigates to /search when Paper Search tab is clicked in DashboardTaskbar", async () => {
    render(
      <MemoryRouter initialEntries={["/dashboard"]}>
        <DashboardTaskbar />
        <Locationprobe />
      </MemoryRouter>
    );

    const paperSearchBtn = screen.getByRole("button", { name: "Paper Search" });
    fireEvent.click(paperSearchBtn);

    await waitFor(() => {
      expect(screen.getByTestId("location-probe")).toHaveTextContent("/search");
    });
  });
});
