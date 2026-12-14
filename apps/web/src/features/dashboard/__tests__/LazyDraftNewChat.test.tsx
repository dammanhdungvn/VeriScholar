import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, useLocation } from "react-router-dom";
import {
  DashboardWorkspace,
  READING_STARTER_PROMPTS,
} from "../components/DashboardWorkspace";
import { useDashboardStore } from "../stores/useDashboardStore";
import { useWorkspaceStore } from "../stores/useWorkspaceStore";
import { useReaderStore } from "@/features/reader/stores/useReaderStore";
import { sessionsApi } from "@/features/sessions/api/sessionsApi";
import * as documentHooks from "@/features/documents/hooks/useDocumentQueries";
import * as sessionHooks from "@/features/sessions/hooks/useSessionsQuery";
import * as noteHooks from "@/features/notes/hooks/useNotesQuery";

vi.mock("@/features/reader/components/PdfCanvasViewer", () => ({
  PdfCanvasViewer: () => <div data-testid="mock-pdf-canvas-viewer">PdfCanvasViewer</div>,
}));

vi.mock("@/features/reader/components/AbstractOnlyViewer", () => ({
  AbstractOnlyViewer: () => <div data-testid="mock-abstract-only-viewer">AbstractOnlyViewer</div>,
}));

function LocationDisplay() {
  const location = useLocation();
  return <div data-testid="lazy-draft-location">{location.pathname + location.search}</div>;
}

describe("Wave 4.5 Task 3: Zero-Spam Lazy Draft + New Chat", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useWorkspaceStore.setState({
      activeSessionId: "session-read-1",
      activeDocumentId: "doc-1",
      documentTitle: "Attention Is All You Need",
      activeRightTab: "notes",
      splitRatio: 50,
      zenMode: "none",
    });
    useDashboardStore.setState({
      activeSessionId: "session-read-1",
      activeReadingThreadId: "thread-alpha",
      activeBbox: null,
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
            created_at: "2026-11-01T00:00:00Z",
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
        file_size_bytes: 20480,
        page_count: 12,
      },
      isLoading: false,
    } as unknown as ReturnType<typeof documentHooks.useDocumentDetail>);

    vi.spyOn(documentHooks, "useDocumentStructure").mockReturnValue({
      data: undefined,
    } as unknown as ReturnType<typeof documentHooks.useDocumentStructure>);
    vi.spyOn(documentHooks, "useDocumentReferences").mockReturnValue({
      data: undefined,
    } as unknown as ReturnType<typeof documentHooks.useDocumentReferences>);
    vi.spyOn(documentHooks, "useDocumentSummary").mockReturnValue({
      data: undefined,
    } as unknown as ReturnType<typeof documentHooks.useDocumentSummary>);
    vi.spyOn(documentHooks, "useDeleteDocumentMutation").mockReturnValue({
      mutateAsync: vi.fn(),
    } as unknown as ReturnType<typeof documentHooks.useDeleteDocumentMutation>);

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
    vi.spyOn(sessionHooks, "useAddSessionDocumentMutation").mockReturnValue({
      mutateAsync: vi.fn(),
    } as unknown as ReturnType<typeof sessionHooks.useAddSessionDocumentMutation>);
    vi.spyOn(sessionHooks, "useUpdateSessionViewportMutation").mockReturnValue({
      mutate: vi.fn(),
      mutateAsync: vi.fn(),
    } as unknown as ReturnType<typeof sessionHooks.useUpdateSessionViewportMutation>);
    vi.spyOn(sessionHooks, "useUpdateSessionMetadataMutation").mockReturnValue({
      mutateAsync: vi.fn(),
    } as unknown as ReturnType<typeof sessionHooks.useUpdateSessionMetadataMutation>);
    vi.spyOn(sessionHooks, "useDeleteSessionMutation").mockReturnValue({
      mutateAsync: vi.fn(),
    } as unknown as ReturnType<typeof sessionHooks.useDeleteSessionMutation>);

    vi.spyOn(noteHooks, "useCreateNoteMutation").mockReturnValue({
      mutateAsync: vi.fn(),
    } as unknown as ReturnType<typeof noteHooks.useCreateNoteMutation>);
    vi.spyOn(noteHooks, "useUpdateNoteMutation").mockReturnValue({
      mutateAsync: vi.fn(),
    } as unknown as ReturnType<typeof noteHooks.useUpdateNoteMutation>);
    vi.spyOn(noteHooks, "useDeleteNoteMutation").mockReturnValue({
      mutateAsync: vi.fn(),
    } as unknown as ReturnType<typeof noteHooks.useDeleteNoteMutation>);
    vi.spyOn(noteHooks, "useNotesList").mockReturnValue({
      data: {
        data: [],
        meta: { total: 0, page: 1, per_page: 200, total_pages: 0, request_id: "r", timestamp: "" },
        links: { first: "", prev: null, self: "", next: null, last: "" },
      },
      isLoading: false,
      isError: false,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof noteHooks.useNotesList>);
  });

  it("test_clicking_new_chat_from_notes_switches_to_chat_and_does_not_spam_threads", async () => {
    vi.spyOn(sessionsApi, "listSessionThreads").mockResolvedValue([
      {
        id: "thread-alpha",
        session_id: "session-read-1",
        title: "Scaled Dot-Product Attention",
        turn_count: 2,
        last_message_preview: "Why divide by sqrt(d_k)?",
        created_at: "2026-11-23T08:00:00Z",
        updated_at: "2026-11-23T09:00:00Z",
      },
      {
        id: "thread-beta",
        session_id: "session-read-1",
        title: "Positional Encoding",
        turn_count: 1,
        last_message_preview: "Sinusoidal vs learned embeddings",
        created_at: "2026-11-23T09:15:00Z",
        updated_at: "2026-11-23T09:30:00Z",
      },
    ]);

    const createThreadSpy = vi.spyOn(sessionsApi, "createSessionThread").mockResolvedValue({
      id: "thread-lazy-created",
      session_id: "session-read-1",
      title: "New Chat",
      turn_count: 0,
      last_message_preview: null,
      created_at: "2026-11-24T10:00:00Z",
      updated_at: "2026-11-24T10:00:00Z",
    });

    const createSessionSpy = vi.spyOn(sessionsApi, "createSession");
    const onSendSpy = vi.fn();
    const onThreadMessagesSyncSpy = vi.fn();

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/reading/session-read-1?thread=thread-alpha"]}>
          <DashboardWorkspace
            messages={[
              {
                id: "msg-old-1",
                session_id: "session-read-1",
                role: "user",
                content: "Old thread message that must disappear on New Chat",
                created_at: "2026-11-23T08:00:00Z",
              },
            ]}
            inputText=""
            onChangeText={vi.fn()}
            onSend={onSendSpy}
            isGenerating={false}
            onStopGeneration={vi.fn()}
            onResetChat={vi.fn()}
            onThreadMessagesSync={onThreadMessagesSyncSpy}
            sessionId="session-read-1"
            initialAssistantOpen={true}
          />
          <LocationDisplay />
        </MemoryRouter>
      </QueryClientProvider>
    );

    // Initially on Notes tab
    expect(screen.getByTestId("assistant-header")).toHaveTextContent("Notes");
    expect(screen.queryByTestId("chat-empty-state")).toBeNull();

    // Spam-click + New Chat 3 times directly from Notes tab
    const newThreadBtn = screen.getByTestId("reading-new-thread-btn");
    fireEvent.click(newThreadBtn);
    fireEvent.click(newThreadBtn);
    fireEvent.click(newThreadBtn);

    // Also trigger "New Conversation" twice via WorkspaceThreadSwitcher (5 total clicks)
    fireEvent.click(screen.getByTestId("thread-switcher-trigger"));
    fireEvent.click(screen.getByTestId("new-thread-btn"));
    fireEvent.click(screen.getByTestId("thread-switcher-trigger"));
    fireEvent.click(screen.getByTestId("new-thread-btn"));

    // Right pane switched to Chat with clean empty state & stripped ?thread= param
    expect(await screen.findByTestId("chat-empty-state")).toBeInTheDocument();
    expect(useWorkspaceStore.getState().activeRightTab).toBe("chat");
    expect(screen.getByTestId("assistant-header")).toHaveTextContent("Assistant");
    expect(
      screen.queryByText("Old thread message that must disappear on New Chat")
    ).not.toBeInTheDocument();
    expect(screen.getByTestId("lazy-draft-location")).toHaveTextContent("/reading/session-read-1");
    expect(screen.getByTestId("lazy-draft-location").textContent).not.toContain("thread=");
    expect(useDashboardStore.getState().activeReadingThreadId).toBeNull();
    expect(onThreadMessagesSyncSpy).toHaveBeenCalledWith([]);

    // Zero backend spam on + New Chat / New Conversation clicks
    expect(createThreadSpy).toHaveBeenCalledTimes(0);
    expect(createSessionSpy).toHaveBeenCalledTimes(0);

    // Sending a prompt (via empty-state hint chip) lazily creates/binds the thread exactly once and passes threadId to onSend
    fireEvent.click(screen.getByTestId("empty-hint-chip-0"));

    await waitFor(() => {
      expect(createThreadSpy).toHaveBeenCalledTimes(1);
      expect(createThreadSpy).toHaveBeenCalledWith("session-read-1");
      expect(onSendSpy).toHaveBeenCalledWith(
        READING_STARTER_PROMPTS[0].prompt,
        expect.objectContaining({ threadId: "thread-lazy-created" })
      );
      expect(useDashboardStore.getState().activeReadingThreadId).toBe("thread-lazy-created");
      expect(screen.getByTestId("lazy-draft-location")).toHaveTextContent(
        "/reading/session-read-1?thread=thread-lazy-created"
      );
    });
  });

  it("test_failed_lazy_create_thread_shows_error_toast_and_does_not_call_onSend", async () => {
    vi.spyOn(sessionsApi, "listSessionThreads").mockResolvedValue([
      {
        id: "thread-alpha",
        session_id: "session-read-1",
        title: "Scaled Dot-Product Attention",
        turn_count: 1,
        last_message_preview: "Existing question",
        created_at: "2026-11-23T08:00:00Z",
        updated_at: "2026-11-23T09:00:00Z",
      },
    ]);

    const createThreadSpy = vi
      .spyOn(sessionsApi, "createSessionThread")
      .mockRejectedValueOnce(new Error("500 Internal Server Error"));
    const consoleErrorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    const onSendSpy = vi.fn();

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/reading/session-read-1?thread=thread-alpha"]}>
          <DashboardWorkspace
            messages={[]}
            inputText=""
            onChangeText={vi.fn()}
            onSend={onSendSpy}
            isGenerating={false}
            onStopGeneration={vi.fn()}
            onResetChat={vi.fn()}
            sessionId="session-read-1"
            initialAssistantOpen={true}
          />
        </MemoryRouter>
      </QueryClientProvider>
    );

    // Enter Lazy Draft from Notes tab
    fireEvent.click(screen.getByTestId("reading-new-thread-btn"));
    expect(await screen.findByTestId("chat-empty-state")).toBeInTheDocument();

    // Attempt to send first prompt while createSessionThread rejects
    fireEvent.click(screen.getByTestId("empty-hint-chip-0"));

    await waitFor(() => {
      expect(createThreadSpy).toHaveBeenCalledTimes(1);
      expect(screen.getByTestId("workspace-toast-banner")).toHaveTextContent(
        "Could not start a new conversation. Please try again."
      );
    });
    expect(onSendSpy).not.toHaveBeenCalled();

    consoleErrorSpy.mockRestore();
  });

  it("test_sending_without_lazy_draft_while_active_thread_unresolved_does_not_fork_new_thread", async () => {
    useWorkspaceStore.setState({
      activeSessionId: "session-read-1",
      activeDocumentId: "doc-1",
      documentTitle: "Attention Is All You Need",
      activeRightTab: "chat",
      splitRatio: 50,
      zenMode: "none",
    });
    useDashboardStore.setState({
      activeSessionId: "session-read-1",
      activeReadingThreadId: null,
      activeBbox: null,
    });

    // Keep listSessionThreads pending so activeThreadId remains null before send
    vi.spyOn(sessionsApi, "listSessionThreads").mockImplementation(
      () => new Promise(() => {})
    );
    const createThreadSpy = vi.spyOn(sessionsApi, "createSessionThread");
    const onSendSpy = vi.fn();

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/reading/session-read-1"]}>
          <DashboardWorkspace
            messages={[
              {
                id: "existing-turn-1",
                session_id: "session-read-1",
                role: "user",
                content: "Existing question in default thread",
                created_at: "2026-11-23T08:00:00Z",
              },
            ]}
            inputText="Follow-up on Table 2"
            onChangeText={vi.fn()}
            onSend={onSendSpy}
            isGenerating={false}
            onStopGeneration={vi.fn()}
            onResetChat={vi.fn()}
            sessionId="session-read-1"
            initialAssistantOpen={true}
          />
        </MemoryRouter>
      </QueryClientProvider>
    );

    expect(screen.getByText("Existing question in default thread")).toBeInTheDocument();
    expect(useDashboardStore.getState().activeReadingThreadId).toBeNull();

    // Send directly without clicking + New Chat
    const sendBtn = screen.getByRole("button", { name: /Gửi câu hỏi/i });
    fireEvent.click(sendBtn);

    await waitFor(() => {
      expect(onSendSpy).toHaveBeenCalledTimes(1);
      expect(onSendSpy).toHaveBeenCalledWith("Follow-up on Table 2");
    });
    expect(createThreadSpy).not.toHaveBeenCalled();
  });

  it("test_mid_stream_new_chat_stops_generation_and_disables_empty_hint_chips", async () => {
    vi.spyOn(sessionsApi, "listSessionThreads").mockResolvedValue([
      {
        id: "thread-alpha",
        session_id: "session-read-1",
        title: "Scaled Dot-Product Attention",
        turn_count: 1,
        last_message_preview: "Streaming response...",
        created_at: "2026-11-23T08:00:00Z",
        updated_at: "2026-11-23T09:00:00Z",
      },
    ]);

    const createThreadSpy = vi.spyOn(sessionsApi, "createSessionThread");
    const onStopGenerationSpy = vi.fn();
    const onSendSpy = vi.fn();

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/reading/session-read-1?thread=thread-alpha"]}>
          <DashboardWorkspace
            messages={[
              {
                id: "streaming-msg-1",
                session_id: "session-read-1",
                role: "user",
                content: "Explain attention heads",
                created_at: "2026-11-24T08:00:00Z",
              },
            ]}
            inputText=""
            onChangeText={vi.fn()}
            onSend={onSendSpy}
            isGenerating={true}
            onStopGeneration={onStopGenerationSpy}
            onResetChat={vi.fn()}
            sessionId="session-read-1"
            initialAssistantOpen={true}
          />
        </MemoryRouter>
      </QueryClientProvider>
    );

    // (a) Clicking + New Chat while isGenerating={true} stops the active stream first
    fireEvent.click(screen.getByTestId("reading-new-thread-btn"));
    expect(onStopGenerationSpy).toHaveBeenCalledTimes(1);

    // (b) While isGenerating remains true, empty-hint-chip-0 is disabled and cannot trigger lazy thread creation
    const firstHintChip = await screen.findByTestId("empty-hint-chip-0");
    expect(firstHintChip).toBeDisabled();
    fireEvent.click(firstHintChip);

    expect(createThreadSpy).not.toHaveBeenCalled();
    expect(onSendSpy).not.toHaveBeenCalled();
  });

  it("test_reading_starter_prompts_have_english_labels_and_vietnamese_grounded_prompts", () => {
    expect(READING_STARTER_PROMPTS).toHaveLength(4);
    expect(READING_STARTER_PROMPTS.map((p) => p.label)).toEqual([
      "Summarize Paper",
      "Key Contributions",
      "Methodology & Formulas",
      "Limitations & Gaps",
    ]);
    for (const item of READING_STARTER_PROMPTS) {
      expect(item.prompt).toMatch(/tiếng Việt|tóm tắt|phân tích|trình bày/i);
      expect(item.prompt).toMatch(/trích dẫn/i);
      expect(item.prompt).not.toMatch(/demo/i);
    }
  });

  it("test_rapid_double_click_during_lazy_thread_creation_sends_only_once", async () => {
    let resolveCreateThread!: (val: unknown) => void;
    const createThreadSpy = vi
      .spyOn(sessionsApi, "createSessionThread")
      .mockImplementation(
        () =>
          new Promise((resolve) => {
            resolveCreateThread = resolve;
          }) as never
      );
    vi.spyOn(sessionsApi, "listSessionThreads").mockResolvedValue([]);

    const onSendSpy = vi.fn().mockResolvedValue(undefined);
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });

    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={["/reading/session-read-1"]}>
          <LocationDisplay />
          <DashboardWorkspace
            messages={[]}
            inputText=""
            onChangeText={vi.fn()}
            onSend={onSendSpy}
            isGenerating={false}
            onStopGeneration={vi.fn()}
            onResetChat={vi.fn()}
            sessionId="session-read-1"
            initialAssistantOpen={true}
          />
        </MemoryRouter>
      </QueryClientProvider>
    );

    fireEvent.click(screen.getByTestId("reading-new-thread-btn"));
    const firstChip = await screen.findByTestId("empty-hint-chip-0");
    fireEvent.click(firstChip);
    fireEvent.click(firstChip);

    expect(createThreadSpy).toHaveBeenCalledTimes(1);
    resolveCreateThread({
      id: "thread-race-1",
      session_id: "session-read-1",
      title: "New Chat",
      turn_count: 0,
      created_at: "2026-12-14T15:00:00Z",
      updated_at: "2026-12-14T15:00:00Z",
    });

    await waitFor(() => {
      expect(onSendSpy).toHaveBeenCalledTimes(1);
    });
  });
});
