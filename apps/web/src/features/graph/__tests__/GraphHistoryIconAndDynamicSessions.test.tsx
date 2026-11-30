import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, beforeAll } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { GraphAssistantPane } from "../components/GraphAssistantPane";
import { KnowledgeGraphWorkspaceView } from "../components/KnowledgeGraphWorkspaceView";
import { StudyAssistantPane } from "@/features/notes/components/StudyAssistantPane";
import { AppLayout } from "@/features/dashboard/components/AppLayout";
import { libraryApi } from "@/features/library/api/libraryApi";
import { foldersApi } from "@/features/library/api/foldersApi";
import * as dashboardSessionsModule from "@/features/dashboard/hooks/useDashboardSessions";
import { useKnowledgeGraphStore } from "../stores/useKnowledgeGraphStore";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";
import { useAuthStore } from "@/features/auth/stores/useAuthStore";

beforeAll(() => {
  if (typeof window !== "undefined") {
    window.HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue({
      clearRect: vi.fn(),
      save: vi.fn(),
      restore: vi.fn(),
      scale: vi.fn(),
      translate: vi.fn(),
      beginPath: vi.fn(),
      arc: vi.fn(),
      fill: vi.fn(),
      stroke: vi.fn(),
      moveTo: vi.fn(),
      lineTo: vi.fn(),
      fillText: vi.fn(),
      fillRect: vi.fn(),
      setLineDash: vi.fn(),
      getLineDash: vi.fn().mockReturnValue([]),
      measureText: vi.fn().mockReturnValue({ width: 40 }),
    }) as unknown as typeof HTMLCanvasElement.prototype.getContext;
  }
});

describe("Graph History Icon & Dynamic Session Unfreezing", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useKnowledgeGraphStore.getState().reset();
    useDashboardStore.setState({ sidebarState: "expanded" });
    useAuthStore.setState({
      user: {
        id: "u-graph-hist",
        email: "scholar@verischolar.org",
        full_name: "Dr. Ada",
        role: "researcher",
        is_verified: true,
        created_at: "2026-11-01T00:00:00Z",
      },
    });
  });

  it("1. renders icon-only History button (no inline thread title pill) in GraphAssistantPane and StudyAssistantPane", async () => {
    vi.spyOn(libraryApi, "listGraphThreads").mockResolvedValue([
      {
        id: "g-th-1",
        title: "Long Graph Conversation Title That Must Not Crowd Header",
        workspace_type: "graph",
        folder_id: null,
        message_count: 12,
        created_at: "2026-11-29T00:00:00Z",
        updated_at: "2026-11-29T01:00:00Z",
      },
    ]);
    vi.spyOn(libraryApi, "listGraphThreadMessages").mockResolvedValue([]);

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const { unmount } = render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <GraphAssistantPane isOpen={true} onToggleOpen={vi.fn()} threadId="g-th-1" />
        </MemoryRouter>
      </QueryClientProvider>
    );

    const graphTrigger = await screen.findByTestId("thread-switcher-trigger");
    expect(graphTrigger).toHaveAttribute("aria-label", "Chat History");
    expect(graphTrigger.textContent).toBe("");
    expect(screen.getByTestId("thread-switcher-active-dot")).toBeInTheDocument();
    expect(graphTrigger.querySelector("svg.lucide-history")).not.toBeNull();
    expect(graphTrigger.querySelector("svg.lucide-message-square")).toBeNull();

    unmount();

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <StudyAssistantPane
            threads={[
              {
                id: "n-th-1",
                user_id: "u-graph-hist",
                title: "Study Synthesis Thread",
                workspace_type: "notes",
                message_count: 4,
                created_at: "2026-11-29T00:00:00Z",
                updated_at: "2026-11-29T01:00:00Z",
              },
            ]}
            activeThreadId="n-th-1"
            messages={[]}
            isLoadingThreads={false}
            isLoadingMessages={false}
            isStreaming={false}
            selectedNoteCount={0}
            selectedPaperCount={0}
            revisingLesson={null}
            selectedModel="gpt-6-luna"
            reasoningEffort="medium"
            synthesisConfig={{ format_type: "80_20_guide" }}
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
            onUpdateRevisingLesson={vi.fn()}
            onSendToWriting={vi.fn()}
            onCitationNavigate={vi.fn()}
          />
        </MemoryRouter>
      </QueryClientProvider>
    );

    const studyTrigger = screen.getByTestId("thread-switcher-trigger");
    expect(studyTrigger).toHaveAttribute("aria-label", "Chat History");
    expect(studyTrigger.textContent).toBe("");
    expect(studyTrigger.querySelector("svg.lucide-history")).not.toBeNull();
  });

  it("2. refreshes Graph threads on stream completion (onDone) and hides 0-message placeholder zombie threads from History", async () => {
    const listThreadsSpy = vi
      .spyOn(libraryApi, "listGraphThreads")
      .mockResolvedValueOnce([
        {
          id: "g-zombie-0",
          title: "Knowledge Graph Inquiry",
          workspace_type: "graph",
          folder_id: null,
          message_count: 0,
          created_at: "2026-11-28T00:00:00Z",
          updated_at: "2026-11-28T00:00:00Z",
        },
        {
          id: "g-real-1",
          title: "Attention Evolution",
          workspace_type: "graph",
          folder_id: null,
          message_count: 2,
          created_at: "2026-11-29T00:00:00Z",
          updated_at: "2026-11-29T00:05:00Z",
        },
      ])
      .mockResolvedValue([
        {
          id: "g-new-99",
          title: "Knowledge Graph Inquiry",
          workspace_type: "graph",
          folder_id: null,
          message_count: 0,
          created_at: "2026-11-30T00:00:00Z",
          updated_at: "2026-11-30T00:00:00Z",
        },
        {
          id: "g-new-99-done",
          title: "PagedAttention Memory Analysis",
          workspace_type: "graph",
          folder_id: null,
          message_count: 2,
          created_at: "2026-11-30T00:00:00Z",
          updated_at: "2026-11-30T00:01:00Z",
        },
      ]);

    vi.spyOn(libraryApi, "streamGraphChat").mockImplementation(async (_payload, callbacks) => {
      callbacks.onThreadCreated?.({
        thread_id: "g-new-99-done",
        title: "Knowledge Graph Inquiry",
      });
      callbacks.onDelta?.("PagedAttention partitions KV cache.");
      callbacks.onDone?.({
        status: "completed",
        message_id: "msg-done-99",
      });
    });

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <GraphAssistantPane isOpen={true} onToggleOpen={vi.fn()} />
        </MemoryRouter>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(listThreadsSpy).toHaveBeenCalledTimes(1);
    });

    // Open history popover: 0-msg placeholder zombie must NOT clutter history
    fireEvent.click(screen.getByTestId("thread-switcher-trigger"));
    expect(screen.getByTestId("thread-item-g-real-1")).toBeInTheDocument();
    expect(screen.queryByTestId("thread-item-g-zombie-0")).toBeNull();
    fireEvent.click(screen.getByTestId("thread-switcher-trigger"));

    // Stream a prompt -> listGraphThreads called on thread creation AND again onDone
    const input = screen.getByPlaceholderText(/How can I help you|Ask a follow-up/i);
    fireEvent.change(input, { target: { value: "Analyze PagedAttention" } });
    fireEvent.click(screen.getByRole("button", { name: /Send prompt|Gửi yêu cầu/i }));

    await waitFor(() => {
      expect(listThreadsSpy.mock.calls.length).toBeGreaterThanOrEqual(3);
    });
  });

  it("3. KnowledgeGraphWorkspaceView mounted at /graph without ?thread= never leaks stale activeThreadId from Zustand store", async () => {
    useKnowledgeGraphStore.setState({ activeThreadId: "stale-eval-thread-id" });
    vi.spyOn(foldersApi, "listFolders").mockResolvedValue([]);
    vi.spyOn(libraryApi, "getLibraryGraph").mockResolvedValue({
      nodes: [],
      edges: [],
      communities: [],
      total_nodes: 0,
      total_edges: 0,
    });
    vi.spyOn(libraryApi, "listGraphThreads").mockResolvedValue([]);
    const listMsgsSpy = vi.spyOn(libraryApi, "listGraphThreadMessages").mockResolvedValue([]);

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/graph"]}>
          <Routes>
            <Route path="/graph" element={<KnowledgeGraphWorkspaceView />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>
    );

    fireEvent.click(screen.getByTestId("assistant-toggle-btn"));
    expect(await screen.findByTestId("chat-empty-state")).toBeInTheDocument();
    expect(listMsgsSpy).not.toHaveBeenCalledWith("stale-eval-thread-id");
  });

  it("4. AppLayout lets DashboardTaskbar dynamically fetch Graph sessions when Filter -> Graph is selected", async () => {
    const useDashSpy = vi
      .spyOn(dashboardSessionsModule, "useDashboardSessions")
      .mockImplementation((opts?: any) => {
        if (opts?.workspaceType === "graph") {
          return {
            sessions: [
              {
                id: "real-graph-sess-1",
                title: "Graph Chat — Transformer Lineage",
                document_ids: [],
                workspace_type: "graph",
                folder_id: null,
                version: 1,
                is_archived: false,
                created_at: "2026-11-29T00:00:00Z",
                updated_at: "2026-11-29T01:00:00Z",
              },
            ],
            activeSession: undefined,
            activeSessionId: undefined,
            isLoading: false,
            error: null,
            createSession: vi.fn(),
            deleteSession: vi.fn(),
            updateTitle: vi.fn(),
            selectSession: vi.fn(),
          };
        }
        return {
          sessions: [
            {
              id: "real-read-sess-1",
              title: "Reading Attention Paper",
              document_ids: ["d1"],
              workspace_type: "reading",
              version: 1,
              is_archived: false,
              created_at: "2026-11-29T00:00:00Z",
              updated_at: "2026-11-29T01:00:00Z",
            },
          ],
          activeSession: undefined,
          activeSessionId: undefined,
          isLoading: false,
          error: null,
          createSession: vi.fn(),
          deleteSession: vi.fn(),
          updateTitle: vi.fn(),
          selectSession: vi.fn(),
        };
      });

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/graph"]}>
          <Routes>
            <Route element={<AppLayout />}>
              <Route path="/graph" element={<div data-testid="graph-outlet">Graph</div>} />
            </Route>
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>
    );

    expect(screen.getByText("Reading Attention Paper")).toBeInTheDocument();

    fireEvent.click(screen.getByTestId("recents-filter-btn"));
    fireEvent.click(screen.getByRole("menuitem", { name: /^Graph$/i }));

    expect(useDashSpy).toHaveBeenCalledWith({
      includeArchived: false,
      workspaceType: "graph",
      topLevelOnly: false,
    });
    expect(await screen.findByText("Graph Chat — Transformer Lineage")).toBeInTheDocument();
  });
});
