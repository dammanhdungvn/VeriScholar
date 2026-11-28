import { render, screen, fireEvent, waitFor, renderHook, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fetchEventSource } from "@microsoft/fetch-event-source";
import { useStreamingChat } from "../hooks/useStreamingChat";
import { DashboardWorkspace } from "../components/DashboardWorkspace";
import { useDashboardStore } from "../stores/useDashboardStore";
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

describe("/reading RAG Scope Pill & 1-Click Save to Notes", () => {
  let queryClient: QueryClient;
  let createNoteMutateAsync: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    vi.clearAllMocks();
    queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    useDashboardStore.getState().reset();
    useWorkspaceStore.setState({
      activeSessionId: "session-scope-1",
      activeDocumentId: "doc-1",
      documentTitle: "Attention Is All You Need",
      activeRightTab: "chat",
      splitRatio: 50,
      zenMode: "none",
    });
    useReaderStore.getState().resetReader();
    useReaderStore.setState({
      activeDocumentId: "doc-1",
      openDocumentIds: ["doc-1", "doc-2"],
      currentPage: 3,
      totalPages: 12,
    });

    createNoteMutateAsync = vi.fn().mockResolvedValue({
      data: { id: "note-created-1" },
    });

    vi.spyOn(documentHooks, "useDocumentsList").mockReturnValue({
      data: {
        data: [
          {
            id: "doc-1",
            title: "Attention Is All You Need",
            filename: "attention.pdf",
            status: "completed",
            is_persistent: true,
            created_at: "2026-11-20T00:00:00Z",
          },
          {
            id: "doc-2",
            title: "BERT: Pre-training of Deep Bidirectional Transformers",
            filename: "bert.pdf",
            status: "completed",
            is_persistent: true,
            created_at: "2026-11-20T00:00:00Z",
          },
        ],
        meta: { total: 2, page: 1, per_page: 10, total_pages: 1 },
      },
      isLoading: false,
    } as any);
    vi.spyOn(documentHooks, "useDocumentDetail").mockReturnValue({
      data: {
        id: "doc-1",
        title: "Attention Is All You Need",
        filename: "attention.pdf",
        access_status: "open_access_pdf",
      },
      isLoading: false,
    } as any);
    vi.spyOn(documentHooks, "useDocumentStructure").mockReturnValue({ data: undefined } as any);
    vi.spyOn(documentHooks, "useDocumentReferences").mockReturnValue({ data: undefined } as any);
    vi.spyOn(documentHooks, "useDocumentSummary").mockReturnValue({ data: undefined } as any);
    vi.spyOn(documentHooks, "useDeleteDocumentMutation").mockReturnValue({ mutateAsync: vi.fn() } as any);
    vi.spyOn(sessionHooks, "useSessionDetail").mockReturnValue({
      data: { data: { id: "session-scope-1", title: "Session", version: 1 } },
    } as any);
    vi.spyOn(sessionHooks, "useAddSessionDocumentMutation").mockReturnValue({ mutateAsync: vi.fn() } as any);
    vi.spyOn(sessionHooks, "useUpdateSessionViewportMutation").mockReturnValue({ mutateAsync: vi.fn() } as any);
    vi.spyOn(sessionHooks, "useUpdateSessionMetadataMutation").mockReturnValue({ mutateAsync: vi.fn() } as any);
    vi.spyOn(sessionHooks, "useDeleteSessionMutation").mockReturnValue({ mutateAsync: vi.fn() } as any);
    vi.spyOn(noteHooks, "useCreateNoteMutation").mockReturnValue({
      mutateAsync: createNoteMutateAsync,
      isPending: false,
    } as any);
  });

  it("useStreamingChat sends scope and focused_document_id based on chatScopeMode and activeDocumentId", async () => {
    vi.mocked(fetchEventSource).mockImplementation(async (_url, opts: any) => {
      opts.onmessage?.({
        event: "done",
        data: JSON.stringify({ type: "done", turn_id: "turn-1", finish_reason: "stop" }),
      });
    });

    const { result } = renderHook(() =>
      useStreamingChat({ activeSessionId: "session-scope-1" })
    );

    // Default multi_paper
    expect(useDashboardStore.getState().chatScopeMode).toBe("multi_paper");
    await act(async () => {
      await result.current.sendMessage("Compare Attention and BERT");
    });

    const multiCallBody = JSON.parse(
      String(vi.mocked(fetchEventSource).mock.calls[0][1]?.body)
    );
    expect(multiCallBody.scope).toBe("multi_paper");
    expect(multiCallBody.focused_document_id).toBe("doc-1");

    // Switch to single_paper
    act(() => {
      useDashboardStore.getState().setChatScopeMode("single_paper");
    });
    await act(async () => {
      await result.current.sendMessage("Explain scaled dot-product attention");
    });

    const singleCallBody = JSON.parse(
      String(vi.mocked(fetchEventSource).mock.calls[1][1]?.body)
    );
    expect(singleCallBody.scope).toBe("single_paper");
    expect(singleCallBody.focused_document_id).toBe("doc-1");
  });

  it("renders reading-scope-pill only when >= 2 papers are open and toggles All N Papers <-> Active: <ShortName>", () => {
    useReaderStore.setState({ openDocumentIds: ["doc-1"], activeDocumentId: "doc-1" });

    const { rerender } = render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <DashboardWorkspace sessionId="session-scope-1" messages={[]} />
        </MemoryRouter>
      </QueryClientProvider>
    );

    expect(screen.queryByTestId("reading-scope-pill")).not.toBeInTheDocument();

    act(() => {
      useReaderStore.setState({ openDocumentIds: ["doc-1", "doc-2"], activeDocumentId: "doc-2" });
    });

    rerender(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <DashboardWorkspace sessionId="session-scope-1" messages={[]} />
        </MemoryRouter>
      </QueryClientProvider>
    );

    const pill = screen.getByTestId("reading-scope-pill");
    expect(pill).toBeInTheDocument();
    expect(pill).toHaveTextContent("All 2 Papers");
    expect(pill).not.toHaveClass("font-mono");

    fireEvent.click(pill);
    expect(useDashboardStore.getState().chatScopeMode).toBe("single_paper");
    expect(pill).toHaveTextContent("Active: BERT");

    fireEvent.click(pill);
    expect(useDashboardStore.getState().chatScopeMode).toBe("multi_paper");
    expect(pill).toHaveTextContent("All 2 Papers");
  });

  it("renders Save to Notes button on assistant messages and calls createNoteMutation with grounded citation and ai-insight tag", async () => {
    const turnId = "44444444-4444-4444-8444-444444444444";
    const messages = [
      {
        id: `${turnId}-q`,
        session_id: "session-scope-1",
        role: "user" as const,
        content: "Why scale dot-product attention?",
        created_at: "2026-11-23T07:00:00Z",
      },
      {
        id: turnId,
        turn_id: turnId,
        session_id: "session-scope-1",
        role: "assistant" as const,
        content:
          "Scaling by 1/sqrt(d_k) prevents large dot products from pushing softmax into small-gradient regions [Cite:1|Section 3.2.1].",
        citations: [
          {
            citation_id: "cit_1",
            paper_id: "doc-1",
            paper_title: "Attention Is All You Need",
            page: 4,
            bbox: [0.1, 0.2, 0.8, 0.3, 4] as [number, number, number, number, number],
            snippet: "We suspect that for large values of dk, the dot products grow large in magnitude.",
          },
        ],
        created_at: "2026-11-23T07:00:05Z",
      },
    ];

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <DashboardWorkspace sessionId="session-scope-1" messages={messages} />
        </MemoryRouter>
      </QueryClientProvider>
    );

    const saveBtn = screen.getByTestId("save-answer-to-notes-btn");
    expect(saveBtn).toHaveAttribute("title", "Save to Notes");
    fireEvent.click(saveBtn);

    await waitFor(() => {
      expect(createNoteMutateAsync).toHaveBeenCalledWith(
        expect.objectContaining({
          document_id: "doc-1",
          page_number: 4,
          selected_text:
            "We suspect that for large values of dk, the dot products grow large in magnitude.",
          tags: ["ai-insight"],
        })
      );
      expect(screen.getByTestId("workspace-toast-banner")).toHaveTextContent(
        /Saved to Notes/i
      );
    });
  });
});
