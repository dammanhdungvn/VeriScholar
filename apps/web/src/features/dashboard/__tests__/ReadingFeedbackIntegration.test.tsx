import { render, screen, fireEvent, waitFor, renderHook, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fetchEventSource } from "@microsoft/fetch-event-source";
import { useStreamingChat } from "../hooks/useStreamingChat";
import { DashboardWorkspace } from "../components/DashboardWorkspace";
import { DashboardChatStreamView } from "../components/DashboardChatStreamView";
import { sessionsApi } from "@/features/sessions/api/sessionsApi";
import { feedbackApi } from "@/features/feedback/api/feedbackApi";
import { useWorkspaceStore } from "../stores/useWorkspaceStore";
import { useReaderStore } from "@/features/reader/stores/useReaderStore";
import * as documentHooks from "@/features/documents/hooks/useDocumentQueries";
import * as sessionHooks from "@/features/sessions/hooks/useSessionsQuery";
import * as noteHooks from "@/features/notes/hooks/useNotesQuery";

vi.mock("@microsoft/fetch-event-source", () => ({
  fetchEventSource: vi.fn(),
}));

vi.mock("@/features/sessions/api/sessionsApi", () => ({
  sessionsApi: {
    createSession: vi.fn(),
    listSessionMessages: vi.fn(),
    clearSessionMessages: vi.fn(),
    removeDocumentFromSession: vi.fn(),
  },
}));

vi.mock("@/features/feedback/api/feedbackApi", () => ({
  feedbackApi: {
    submitFeedback: vi.fn(),
    deleteFeedback: vi.fn(),
  },
}));

vi.mock("@/features/reader/components/PdfCanvasViewer", () => ({
  PdfCanvasViewer: () => <div data-testid="mock-pdf-canvas-viewer" />,
}));

vi.mock("@/features/reader/components/AbstractOnlyViewer", () => ({
  AbstractOnlyViewer: () => <div data-testid="mock-abstract-only-viewer" />,
}));

vi.mock("@/features/documents/api/documentsApi", () => ({
  documentsApi: {
    getDocumentFileUrl: vi.fn((id: string) => `/api/v1/documents/${id}/file`),
  },
}));

describe("/reading Feedback Integration", () => {
  let queryClient: QueryClient;

  beforeEach(() => {
    vi.clearAllMocks();
    queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    Object.assign(navigator, {
      clipboard: { writeText: vi.fn().mockResolvedValue(undefined) },
    });

    useWorkspaceStore.setState({
      activeSessionId: "session-fb-1",
      activeDocumentId: "doc-1",
      documentTitle: "Attention Paper",
      activeRightTab: "chat",
      splitRatio: 50,
      zenMode: "none",
    });

    useReaderStore.setState({
      activeDocumentId: "doc-1",
      openDocumentIds: ["doc-1"],
      currentPage: 1,
      totalPages: 5,
      zoomRatio: 1,
      rotationDeg: 0,
    });

    vi.spyOn(documentHooks, "useDocumentsList").mockReturnValue({
      data: { data: [], meta: { total: 0, page: 1, per_page: 10, total_pages: 1 } },
      isLoading: false,
    } as any);
    vi.spyOn(documentHooks, "useDocumentDetail").mockReturnValue({
      data: { id: "doc-1", title: "Attention Paper", access_status: "open_access_pdf" },
      isLoading: false,
    } as any);
    vi.spyOn(documentHooks, "useDocumentStructure").mockReturnValue({ data: undefined } as any);
    vi.spyOn(documentHooks, "useDocumentReferences").mockReturnValue({ data: undefined } as any);
    vi.spyOn(documentHooks, "useDocumentSummary").mockReturnValue({ data: undefined } as any);
    vi.spyOn(documentHooks, "useDeleteDocumentMutation").mockReturnValue({ mutateAsync: vi.fn() } as any);
    vi.spyOn(sessionHooks, "useSessionDetail").mockReturnValue({
      data: { data: { id: "session-fb-1", title: "Session", version: 1 } },
    } as any);
    vi.spyOn(sessionHooks, "useAddSessionDocumentMutation").mockReturnValue({ mutateAsync: vi.fn() } as any);
    vi.spyOn(sessionHooks, "useUpdateSessionViewportMutation").mockReturnValue({ mutateAsync: vi.fn() } as any);
    vi.spyOn(sessionHooks, "useUpdateSessionMetadataMutation").mockReturnValue({ mutateAsync: vi.fn() } as any);
    vi.spyOn(sessionHooks, "useDeleteSessionMutation").mockReturnValue({ mutateAsync: vi.fn() } as any);
    vi.spyOn(noteHooks, "useCreateNoteMutation").mockReturnValue({ mutateAsync: vi.fn() } as any);
  });

  it("useStreamingChat promotes temp assistant ID to server turn_id on done, hydrates feedback on load, and passes feedback_context on retry", async () => {
    const serverTurnId = "11111111-1111-4111-8111-111111111111";

    vi.mocked(fetchEventSource).mockImplementation(async (_url, opts: any) => {
      opts.onmessage?.({
        event: "start",
        data: JSON.stringify({
          turn_id: serverTurnId,
          message_id: "msg_11111111",
          created_at: "2026-11-21T10:00:00Z",
        }),
      });
      opts.onmessage?.({
        event: "token",
        data: JSON.stringify({ type: "token", token: "Self-attention scales quadratically." }),
      });
      opts.onmessage?.({
        event: "done",
        data: JSON.stringify({ type: "done", finish_reason: "stop" }),
      });
    });

    const { result } = renderHook(() =>
      useStreamingChat({ activeSessionId: "session-fb-1" })
    );

    await act(async () => {
      await result.current.sendMessage("What is the complexity?");
    });

    const streamedAssistant = result.current.messages.find(
      (m) => m.role === "assistant"
    );
    expect(streamedAssistant?.id).toBe(serverTurnId);
    expect(streamedAssistant?.turn_id).toBe(serverTurnId);

    // Retry with feedback_context sends feedback_context in body while keeping user message clean
    await act(async () => {
      await result.current.sendMessage("What is the complexity?", undefined, "session-fb-1", {
        category: "incomplete_answer",
        details: "Include memory complexity too.",
        reference_message_id: serverTurnId,
      });
    });

    const lastCall = vi.mocked(fetchEventSource).mock.calls[1];
    const parsedBody = JSON.parse(String(lastCall[1]?.body));
    expect(parsedBody.message).toBe("What is the complexity?");
    expect(parsedBody.feedback_context).toEqual({
      category: "incomplete_answer",
      details: "Include memory complexity too.",
      reference_message_id: serverTurnId,
    });

    // Hydrate from listSessionMessages
    vi.mocked(sessionsApi.listSessionMessages).mockResolvedValue({
      data: [
        {
          id: "22222222-2222-4222-8222-222222222222",
          session_id: "session-fb-1",
          question: "Explain FlashAttention",
          answer: "FlashAttention tiles QKV in SRAM.",
          citations: [],
          created_at: "2026-11-21T10:05:00Z",
          feedback: {
            rating: "positive",
            category: "accurate_information",
            details: "Concise",
            updated_at: "2026-11-21T10:06:00Z",
          },
        },
      ],
      meta: {
        total: 1,
        page: 1,
        per_page: 20,
        total_pages: 1,
        request_id: "req-1",
        timestamp: "2026-11-21T10:06:00Z",
      },
      links: {
        first: "/api/v1/sessions/session-fb-1/messages?page=1",
        prev: null,
        self: "/api/v1/sessions/session-fb-1/messages?page=1",
        next: null,
        last: "/api/v1/sessions/session-fb-1/messages?page=1",
      },
    });

    await act(async () => {
      await result.current.loadExistingSession("session-fb-1");
    });

    const hydratedAssistant = result.current.messages.find(
      (m) => m.role === "assistant"
    );
    expect(hydratedAssistant?.id).toBe("22222222-2222-4222-8222-222222222222");
    expect(hydratedAssistant?.feedback?.rating).toBe("positive");
  });

  it("DashboardWorkspace and DashboardChatStreamView render MessageActionBar with clean copy, hydrated feedback, and Submit & Retry", async () => {
    const turnId = "33333333-3333-4333-8333-333333333333";
    const onRetryWithFeedback = vi.fn();
    vi.mocked(feedbackApi.submitFeedback).mockResolvedValue({
      rating: "negative",
      category: "incorrect_information",
      details: "Check BLEU score",
      updated_at: "2026-11-21T11:00:00Z",
    });

    const messages = [
      {
        id: `${turnId}-q`,
        session_id: "session-fb-1",
        role: "user" as const,
        content: "What BLEU score did Transformer achieve?",
        created_at: "2026-11-21T10:00:00Z",
      },
      {
        id: turnId,
        turn_id: turnId,
        session_id: "session-fb-1",
        role: "assistant" as const,
        content: "Transformer achieved 28.4 BLEU [Cite:1|Table 1] on WMT.",
        created_at: "2026-11-21T10:00:05Z",
        feedback: {
          rating: "positive" as const,
          category: "helpful_response",
          details: null,
          updated_at: "2026-11-21T10:01:00Z",
        },
      },
    ];

    const { unmount } = render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <DashboardWorkspace
            messages={messages}
            inputText=""
            onChangeText={vi.fn()}
            onSend={vi.fn()}
            isGenerating={false}
            onStopGeneration={vi.fn()}
            onResetChat={vi.fn()}
            onRetryWithFeedback={onRetryWithFeedback}
            sessionId="session-fb-1"
          />
        </MemoryRouter>
      </QueryClientProvider>
    );

    expect(screen.getByTestId(`like-msg-btn-${turnId}`)).toHaveAttribute(
      "aria-pressed",
      "true"
    );

    fireEvent.click(screen.getByTestId(`copy-msg-btn-${turnId}`));
    expect(navigator.clipboard.writeText).toHaveBeenCalledWith(
      "Transformer achieved 28.4 BLEU on WMT."
    );

    fireEvent.click(screen.getByTestId(`dislike-msg-btn-${turnId}`));
    fireEvent.click(screen.getByRole("radio", { name: "Incorrect information" }));
    fireEvent.change(
      screen.getByPlaceholderText("Tell us more about your feedback..."),
      { target: { value: "Check BLEU score" } }
    );
    fireEvent.click(screen.getByRole("button", { name: "Submit & Retry" }));

    await waitFor(() => {
      expect(feedbackApi.submitFeedback).toHaveBeenCalledWith(
        "session_turn",
        turnId,
        {
          rating: "negative",
          category: "incorrect_information",
          details: "Check BLEU score",
        }
      );
      expect(onRetryWithFeedback).toHaveBeenCalledWith(
        expect.objectContaining({ id: turnId }),
        "incorrect_information",
        "Check BLEU score"
      );
    });

    unmount();

    // Also verify DashboardChatStreamView uses MessageActionBar
    render(
      <DashboardChatStreamView
        messages={messages}
        inputText=""
        onChangeText={vi.fn()}
        onSend={vi.fn()}
        isGenerating={false}
        onStopGeneration={vi.fn()}
      />
    );

    expect(screen.getByTestId(`like-msg-btn-${turnId}`)).toHaveAttribute(
      "aria-pressed",
      "true"
    );
  });
});
