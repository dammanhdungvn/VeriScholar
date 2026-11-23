import { useState } from "react";
import { render, screen, fireEvent, waitFor, act, renderHook } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  QuoteChipsBar,
  UnifiedAssistantComposer,
  UnifiedAssistantMessageList,
  type QueuedQuoteItem,
} from "../index";
import { DashboardWorkspace } from "@/features/dashboard/components/DashboardWorkspace";
import { DashboardChatInputBox } from "@/features/dashboard/components/DashboardChatInputBox";
import { useWorkspaceStore } from "@/features/dashboard/stores/useWorkspaceStore";
import { useReaderStore } from "@/features/reader/stores/useReaderStore";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";
import { useStreamingChat } from "@/features/dashboard/hooks/useStreamingChat";
import { sessionsApi } from "@/features/sessions/api/sessionsApi";
import { WritingWorkspace } from "@/features/writing/components/WritingWorkspace";
import { WritingAssistantPane } from "@/features/writing/components/WritingAssistantPane";
import { useWritingStore } from "@/features/writing/stores/useWritingStore";
import { draftsApi } from "@/features/writing/api/draftsApi";
import * as documentHooks from "@/features/documents/hooks/useDocumentQueries";
import * as sessionHooks from "@/features/sessions/hooks/useSessionsQuery";
import * as noteHooks from "@/features/notes/hooks/useNotesQuery";
import type { Draft } from "@/features/writing/types";

vi.mock("@/features/reader/components/PdfCanvasViewer", () => ({
  PdfCanvasViewer: () => <div data-testid="mock-pdf-canvas-viewer" />,
}));

vi.mock("@/features/reader/components/AbstractOnlyViewer", () => ({
  AbstractOnlyViewer: () => <div data-testid="mock-abstract-only-viewer" />,
}));

vi.mock("@/features/documents/api/documentsApi", () => ({
  documentsApi: {
    getDocumentFileUrl: vi.fn((id: string) => `/api/v1/documents/${id}/file`),
    extractReferences: vi.fn(),
  },
}));

vi.mock("@/features/reader/lib/pdfjs-init", () => ({
  pdfjsLib: {
    getDocument: vi.fn().mockReturnValue({
      promise: Promise.resolve({
        numPages: 1,
        getPage: vi.fn().mockResolvedValue({
          getViewport: vi.fn().mockReturnValue({ width: 595.32, height: 841.92 }),
          render: vi.fn().mockReturnValue({
            promise: Promise.resolve(),
            cancel: vi.fn(),
          }),
        }),
      }),
    }),
  },
}));

vi.mock("@microsoft/fetch-event-source", () => ({
  fetchEventSource: vi.fn(),
}));

describe("Multi-Quote Inline Queueing (Composer + Sent User Bubble)", () => {
  let queryClient: QueryClient;

  beforeEach(() => {
    vi.clearAllMocks();
    queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    Object.assign(navigator, {
      clipboard: { writeText: vi.fn().mockResolvedValue(undefined) },
    });

    useWorkspaceStore.getState().resetWorkspace();
    useWritingStore.getState().reset();
    useDashboardStore.setState({
      selectedModel: "5.6 Luna",
      reasoningEffort: "light",
      activeBbox: null,
    });
    useReaderStore.setState({
      activeDocumentId: "doc-1",
      openDocumentIds: ["doc-1", "doc-2"],
      currentPage: 1,
      totalPages: 12,
      zoomRatio: 1,
      rotationDeg: 0,
      activeBbox: null,
    });

    vi.spyOn(documentHooks, "useDocumentsList").mockReturnValue({
      data: {
        data: [
          {
            id: "doc-1",
            filename: "attention.pdf",
            title: "Attention Is All You Need",
            status: "completed",
            is_persistent: false,
            created_at: new Date().toISOString(),
          },
          {
            id: "doc-2",
            filename: "bert.pdf",
            title: "BERT: Pre-training of Deep Bidirectional Transformers",
            status: "completed",
            is_persistent: false,
            created_at: new Date().toISOString(),
          },
        ],
        meta: { total: 2, page: 1, per_page: 10, total_pages: 1 },
      },
      isLoading: false,
    } as any);

    vi.spyOn(documentHooks, "useDocumentDetail").mockReturnValue({
      data: {
        id: "doc-1",
        filename: "attention.pdf",
        title: "Attention Is All You Need",
        status: "completed",
        access_status: "open_access_pdf",
        file_size_bytes: 10240,
        page_count: 12,
        is_persistent: false,
        created_at: new Date().toISOString(),
      },
      isLoading: false,
    } as any);

    vi.spyOn(documentHooks, "useDocumentStructure").mockReturnValue({ data: undefined } as any);
    vi.spyOn(documentHooks, "useDocumentReferences").mockReturnValue({
      data: { document_id: "doc-1", references: [] },
    } as any);
    vi.spyOn(documentHooks, "useDocumentSummary").mockReturnValue({ data: undefined } as any);
    vi.spyOn(documentHooks, "useDeleteDocumentMutation").mockReturnValue({
      mutateAsync: vi.fn(),
    } as any);

    vi.spyOn(sessionHooks, "useSessionDetail").mockReturnValue({
      data: {
        data: {
          id: "session-1",
          title: "Reading Session",
          version: 1,
          document_ids: ["doc-1", "doc-2"],
          viewport_state: { page: 1, zoom_ratio: 1 },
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

  it("QuoteChipsBar renders composer & bubble variants with font-sans (never font-mono) and supports remove + click", () => {
    const sampleQuotes: QueuedQuoteItem[] = [
      {
        id: "q-1",
        text: "Scaled dot-product attention computes the dot products of the query with all keys.",
        sourceLabel: "Attention · p.3",
        documentId: "doc-1",
        pageNumber: 3,
      },
      {
        id: "q-2",
        text: "BERT is designed to pre-train deep bidirectional representations.",
        sourceLabel: "BERT · p.1",
        documentId: "doc-2",
        pageNumber: 1,
      },
    ];

    const onRemoveQuote = vi.fn();
    const onQuoteClick = vi.fn();

    const { rerender } = render(
      <QuoteChipsBar
        quotes={sampleQuotes}
        variant="composer"
        onRemoveQuote={onRemoveQuote}
        onQuoteClick={onQuoteClick}
      />
    );

    const chip0 = screen.getByTestId("composer-quote-chip-0");
    const chip1 = screen.getByTestId("composer-quote-chip-1");
    expect(chip0).toHaveTextContent("Attention · p.3");
    expect(chip0).toHaveTextContent("Scaled dot-product attention");
    expect(chip1).toHaveTextContent("BERT · p.1");
    expect(chip0.className).not.toContain("font-mono");
    expect(chip1.className).not.toContain("font-mono");

    const removeButtons = screen.getAllByRole("button", { name: "Remove quote" });
    expect(removeButtons).toHaveLength(2);
    fireEvent.click(removeButtons[0]);
    expect(onRemoveQuote).toHaveBeenCalledWith("q-1");

    rerender(
      <QuoteChipsBar
        quotes={sampleQuotes}
        variant="bubble"
        onQuoteClick={onQuoteClick}
      />
    );

    expect(screen.queryByRole("button", { name: "Remove quote" })).not.toBeInTheDocument();
    const bubbleChip1 = screen.getByTestId("bubble-quote-chip-1");
    expect(bubbleChip1).toHaveTextContent("BERT · p.1");
    fireEvent.click(bubbleChip1);
    expect(onQuoteClick).toHaveBeenCalledWith(sampleQuotes[1]);
  });

  it("useWorkspaceStore queues up to 5 quotes, deduplicates, removes individually, and keeps activeContextChip synced", () => {
    const store = useWorkspaceStore.getState();

    act(() => {
      store.addQueuedQuote({
        text: "Quote one",
        sourceLabel: "Attention · p.2",
        documentId: "doc-1",
        pageNumber: 2,
      });
      // Duplicate should be ignored
      store.addQueuedQuote({
        text: "  Quote one  ",
        sourceLabel: "Attention · p.2",
        documentId: "doc-1",
        pageNumber: 2,
      });
      store.addQueuedQuote({
        text: "Quote two",
        sourceLabel: "BERT · p.4",
        documentId: "doc-2",
        pageNumber: 4,
      });
    });

    expect(useWorkspaceStore.getState().queuedQuotes).toHaveLength(2);
    expect(useWorkspaceStore.getState().activeContextChip?.text).toBe("Quote one");

    const secondId = useWorkspaceStore.getState().queuedQuotes[1].id;
    const firstId = useWorkspaceStore.getState().queuedQuotes[0].id;

    act(() => {
      useWorkspaceStore.getState().removeQueuedQuote(firstId);
    });
    expect(useWorkspaceStore.getState().queuedQuotes).toHaveLength(1);
    expect(useWorkspaceStore.getState().queuedQuotes[0].id).toBe(secondId);
    expect(useWorkspaceStore.getState().activeContextChip?.text).toBe("Quote two");

    // Cap at 5
    act(() => {
      for (let i = 3; i <= 8; i++) {
        useWorkspaceStore.getState().addQueuedQuote({
          text: `Quote ${i}`,
          sourceLabel: `Paper · p.${i}`,
          documentId: "doc-1",
          pageNumber: i,
        });
      }
    });
    expect(useWorkspaceStore.getState().queuedQuotes).toHaveLength(5);

    act(() => {
      useWorkspaceStore.getState().clearQueuedQuotes();
    });
    expect(useWorkspaceStore.getState().queuedQuotes).toHaveLength(0);
    expect(useWorkspaceStore.getState().activeContextChip).toBeNull();
  });

  it("/reading queues 2+ quotes without overwriting typed draft text, removes one, and sends structured quotes without raw prefix text", () => {
    const onSend = vi.fn();

    function ReadingHarness() {
      const [text, setText] = useState("Compare these two equations:");
      const queuedQuotes = useWorkspaceStore((s) => s.queuedQuotes);
      const removeQueuedQuote = useWorkspaceStore((s) => s.removeQueuedQuote);
      const clearQueuedQuotes = useWorkspaceStore((s) => s.clearQueuedQuotes);

      return (
        <DashboardChatInputBox
          inputText={text}
          onChangeText={setText}
          onSend={onSend}
          queuedQuotes={queuedQuotes}
          onRemoveQuote={removeQueuedQuote}
          onClearQuotes={clearQueuedQuotes}
        />
      );
    }

    render(<ReadingHarness />);

    act(() => {
      useWorkspaceStore.getState().addQueuedQuote({
        text: "Attention(Q, K, V) = softmax(QK^T / sqrt(d_k))V",
        sourceLabel: "Attention · p.4",
        documentId: "doc-1",
        pageNumber: 4,
        bbox: [0.1, 0.2, 0.8, 0.3, 4],
      });
      useWorkspaceStore.getState().addQueuedQuote({
        text: "Multi-head attention allows the model to jointly attend to information.",
        sourceLabel: "Attention · p.5",
        documentId: "doc-1",
        pageNumber: 5,
        bbox: [0.1, 0.4, 0.8, 0.5, 5],
      });
    });

    const textarea = screen.getByRole("textbox") as HTMLTextAreaElement;
    expect(textarea.value).toBe("Compare these two equations:");
    expect(screen.getByTestId("composer-quote-chip-0")).toHaveTextContent("Attention · p.4");
    expect(screen.getByTestId("composer-quote-chip-1")).toHaveTextContent("Attention · p.5");

    // Add a 3rd quote then remove the 2nd quote
    act(() => {
      useWorkspaceStore.getState().addQueuedQuote({
        text: "Bidirectional Transformer encoder",
        sourceLabel: "BERT · p.2",
        documentId: "doc-2",
        pageNumber: 2,
      });
    });
    expect(screen.getByTestId("composer-quote-chip-2")).toHaveTextContent("BERT · p.2");

    const removeButtons = screen.getAllByRole("button", { name: "Remove quote" });
    fireEvent.click(removeButtons[1]);

    expect(screen.getAllByRole("button", { name: "Remove quote" })).toHaveLength(2);
    expect(screen.queryByText("Attention · p.5")).not.toBeInTheDocument();

    // Send
    fireEvent.click(screen.getByRole("button", { name: /Gửi câu hỏi/i }));

    expect(onSend).toHaveBeenCalledTimes(1);
    const [sentText, sentOpts] = onSend.mock.calls[0];
    expect(sentText).toBe("Compare these two equations:");
    expect(sentText).not.toContain("📎");
    expect(sentOpts?.quotes).toHaveLength(2);
    expect(sentOpts?.quotes[0].sourceLabel).toBe("Attention · p.4");
    expect(sentOpts?.quotes[1].sourceLabel).toBe("BERT · p.2");
    expect(useWorkspaceStore.getState().queuedQuotes).toHaveLength(0);
  });

  it("/reading DashboardWorkspace renders quote chips in sent user bubble and clicking chip navigates to page + bbox + document tab", () => {
    useWorkspaceStore.setState({
      activeSessionId: "session-1",
      activeDocumentId: "doc-1",
      documentTitle: "Attention Is All You Need",
      activeRightTab: "chat",
    });

    const quotes: QueuedQuoteItem[] = [
      {
        id: "bq-1",
        text: "First quoted passage from Attention",
        sourceLabel: "Attention · p.4",
        documentId: "doc-1",
        pageNumber: 4,
        bbox: [0.1, 0.2, 0.6, 0.3, 4],
      },
      {
        id: "bq-2",
        text: "Second quoted passage from BERT",
        sourceLabel: "BERT · p.7",
        documentId: "doc-2",
        pageNumber: 7,
        bbox: [0.2, 0.3, 0.7, 0.4, 7],
      },
    ];

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <DashboardWorkspace
            sessionId="session-1"
            initialAssistantOpen={true}
            messages={[
              {
                id: "u-msg-1",
                session_id: "session-1",
                role: "user",
                content: "Compare these two concepts.",
                created_at: "2026-11-23T10:00:00Z",
                quotes_metadata: quotes,
              },
            ]}
          />
        </MemoryRouter>
      </QueryClientProvider>
    );

    const chip0 = screen.getByTestId("bubble-quote-chip-0");
    const chip1 = screen.getByTestId("bubble-quote-chip-1");
    expect(chip0).toHaveTextContent("Attention · p.4");
    expect(chip1).toHaveTextContent("BERT · p.7");

    // Click chip1 from doc-2 -> switches active document tab to doc-2 and navigates to page 7 + bbox
    fireEvent.click(chip1);
    expect(useReaderStore.getState().activeDocumentId).toBe("doc-2");
    expect(useReaderStore.getState().currentPage).toBe(7);
    expect(useDashboardStore.getState().activeBbox).toEqual([0.2, 0.3, 0.7, 0.4, 7]);
  });

  it("useStreamingChat attaches quotes to optimistic user message, sends quotes in POST body, and hydrates quotes_metadata on loadExistingSession", async () => {
    const { fetchEventSource } = await import("@microsoft/fetch-event-source");
    vi.mocked(fetchEventSource).mockResolvedValue(undefined);

    vi.spyOn(sessionsApi, "listSessionMessages").mockResolvedValue({
      data: [
        {
          id: "turn-99",
          session_id: "session-1",
          question: "Explain this",
          answer: "Here is the explanation.",
          citations: [],
          quotes_metadata: [
            {
              id: "hq-1",
              text: "Hydrated excerpt",
              sourceLabel: "Attention · p.3",
              documentId: "doc-1",
              pageNumber: 3,
            },
          ],
          created_at: "2026-11-23T10:00:00Z",
        },
      ],
      meta: { total: 1, page: 1, per_page: 20, total_pages: 1 },
    } as any);

    const { result } = renderHook(() =>
      useStreamingChat({ activeSessionId: "session-1" })
    );

    const quote: QueuedQuoteItem = {
      id: "sq-1",
      text: "Self-attention relates different positions.",
      sourceLabel: "Attention · p.2",
      documentId: "doc-1",
      pageNumber: 2,
    };

    await act(async () => {
      await result.current.sendMessage("Explain this", { quotes: [quote] });
    });

    const sentUserMsg = result.current.messages.find((m) => m.role === "user");
    expect(sentUserMsg?.content).toBe("Explain this");
    expect(sentUserMsg?.quotes).toEqual([quote]);

    expect(fetchEventSource).toHaveBeenCalledTimes(1);
    const fetchOpts = vi.mocked(fetchEventSource).mock.calls[0][1] as any;
    const parsedBody = JSON.parse(fetchOpts.body);
    expect(parsedBody.message).toBe("Explain this");
    expect(parsedBody.quotes).toEqual([quote]);

    await act(async () => {
      await result.current.loadExistingSession("session-1");
    });

    const hydratedUserMsg = result.current.messages.find((m) => m.role === "user");
    expect(hydratedUserMsg?.quotes_metadata?.[0].text).toBe("Hydrated excerpt");
    expect(hydratedUserMsg?.quotes_metadata?.[0].sourceLabel).toBe("Attention · p.3");
  });

  it("/writing Add to Chat appends structured file quote chips without overwriting draft input, sends quotes, and clicking bubble chip jumps to file:line", async () => {
    const mockDraft: Draft = {
      id: "draft-writing-1",
      user_id: "user-1",
      title: "Multi-Quote Paper",
      content: "Line 1\nSecond line selected\nThird line selected\nLine 4",
      bib_content: "@article{k,\n  title={T}\n}",
      format: "latex",
      version: 1,
      created_at: "2026-11-23T00:00:00Z",
      updated_at: "2026-11-23T00:00:00Z",
    };

    vi.spyOn(draftsApi, "listAssets").mockResolvedValue({
      draft_id: "draft-writing-1",
      items: [],
      total: 0,
    });
    vi.spyOn(draftsApi, "compileDraft").mockResolvedValue({
      draft_id: "draft-writing-1",
      success: true,
      errors: [],
      logs: "",
      retries_attempted: 0,
    });
    vi.spyOn(draftsApi, "getPreviewPdfBlob").mockResolvedValue(
      new Blob(["%PDF-1.4"], { type: "application/pdf" })
    );
    vi.spyOn(draftsApi, "listDraftThreads").mockResolvedValue([]);
    vi.spyOn(draftsApi, "listWorkspaceSkills").mockResolvedValue([]);
    const streamSpy = vi
      .spyOn(draftsApi, "streamCoauthorChat")
      .mockImplementation(async (_id, _prompt, callbacks) => {
        callbacks.onToken?.("Reviewed your selected lines.");
        callbacks.onComplete?.({ message_id: "asst-msg-1" });
      });

    act(() => {
      useWritingStore.getState().setDraft(mockDraft);
      useWritingStore.getState().setWorkspaceMode("tri-pane");
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <WritingWorkspace />
        </MemoryRouter>
      </QueryClientProvider>
    );

    // Pre-type a draft prompt in assistant composer
    const composerTextarea = screen.getByPlaceholderText(
      /How can I help you|Ask a follow-up/i
    ) as HTMLTextAreaElement;
    fireEvent.change(composerTextarea, { target: { value: "Refine clarity:" } });
    expect(composerTextarea.value).toBe("Refine clarity:");

    // Select lines 2-3 in WritingEditorPane
    const editorTextarea = screen.getByTestId(
      "writing-editor-textarea"
    ) as HTMLTextAreaElement;
    const startIdx = mockDraft.content.indexOf("Second line selected");
    const endIdx = startIdx + "Second line selected\nThird line selected".length;
    editorTextarea.selectionStart = startIdx;
    editorTextarea.selectionEnd = endIdx;
    fireEvent.select(editorTextarea);

    const addToChatBtn = await screen.findByTestId("selection-add-to-chat-btn");
    fireEvent.click(addToChatBtn);

    // Typed prompt must NOT be overwritten; structured quote chip appears in composer
    expect(composerTextarea.value).toBe("Refine clarity:");
    const chip0 = await screen.findByTestId("composer-quote-chip-0");
    expect(chip0).toHaveTextContent("main.tex:2-3");
    expect(chip0).toHaveTextContent("Second line selected");

    // Queue a 2nd quote from line 4
    const line4Start = mockDraft.content.indexOf("Line 4");
    editorTextarea.selectionStart = line4Start;
    editorTextarea.selectionEnd = line4Start + "Line 4".length;
    fireEvent.select(editorTextarea);
    fireEvent.click(await screen.findByTestId("selection-add-to-chat-btn"));

    expect(screen.getByTestId("composer-quote-chip-1")).toHaveTextContent("main.tex:4");

    // Remove the 2nd quote and keep the 1st
    const removeButtons = screen.getAllByRole("button", { name: "Remove quote" });
    expect(removeButtons).toHaveLength(2);
    fireEvent.click(removeButtons[1]);
    expect(screen.queryByTestId("composer-quote-chip-1")).not.toBeInTheDocument();

    // Send prompt
    const sendBtn = screen.getByTestId("send-msg-btn");
    await act(async () => {
      fireEvent.click(sendBtn);
    });

    await waitFor(() => {
      expect(streamSpy).toHaveBeenCalledTimes(1);
    });

    const streamCallArgs = streamSpy.mock.calls[0];
    expect(streamCallArgs[1]).toBe("Refine clarity:");
    expect(streamCallArgs[2].quotes).toHaveLength(1);
    expect(streamCallArgs[2].quotes?.[0]).toMatchObject({
      filePath: "main.tex",
      lineStart: 2,
      lineEnd: 3,
      sourceLabel: "main.tex:2-3",
    });

    // Sent user bubble renders clickable quote chip
    const bubbleChip = await screen.findByTestId("bubble-quote-chip-0");
    expect(bubbleChip).toHaveTextContent("main.tex:2-3");

    // Switch away to references.bib, then click the bubble quote chip to jump back to main.tex:2
    fireEvent.click(screen.getByTestId("editor-tab-bib"));
    expect(useWritingStore.getState().activeFile).toBe("references.bib");

    fireEvent.click(bubbleChip);
    await waitFor(() => {
      expect(useWritingStore.getState().activeFile).toBe("main.tex");
    });
  });

  it("/writing WritingAssistantPane hydrates quotes_metadata from listThreadMessages and UnifiedAssistantComposer supports quote send", async () => {
    const mockDraft: Draft = {
      id: "draft-hydrate-1",
      user_id: "user-1",
      title: "Hydrated Quotes Draft",
      content: "\\section{Intro}",
      format: "latex",
      version: 1,
      created_at: "2026-11-23T00:00:00Z",
      updated_at: "2026-11-23T00:00:00Z",
    };

    vi.spyOn(draftsApi, "listDraftThreads").mockResolvedValue([]);
    vi.spyOn(draftsApi, "listWorkspaceSkills").mockResolvedValue([]);
    vi.spyOn(draftsApi, "listThreadMessages").mockResolvedValue([
      {
        id: "dm-1",
        thread_id: "thread-1",
        role: "user",
        content: "Check this section.",
        quotes_metadata: [
          {
            id: "wq-1",
            text: "Quoted LaTeX equation",
            sourceLabel: "sections/method.tex:12-18",
            filePath: "sections/method.tex",
            lineStart: 12,
            lineEnd: 18,
          },
        ],
        created_at: "2026-11-23T00:00:00Z",
      },
      {
        id: "dm-2",
        thread_id: "thread-1",
        role: "assistant",
        content: "Looks good.",
        created_at: "2026-11-23T00:00:01Z",
      },
    ]);

    const onOpenWorkspaceFile = vi.fn();

    act(() => {
      useWritingStore.getState().setDraft(mockDraft);
      useWritingStore.getState().setActiveThreadId("thread-1");
    });

    render(
      <QueryClientProvider client={queryClient}>
        <WritingAssistantPane onOpenWorkspaceFile={onOpenWorkspaceFile} />
      </QueryClientProvider>
    );

    const bubbleChip = await screen.findByTestId("bubble-quote-chip-0");
    expect(bubbleChip).toHaveTextContent("sections/method.tex:12-18");
    expect(bubbleChip).toHaveTextContent("Quoted LaTeX equation");

    fireEvent.click(bubbleChip);
    expect(onOpenWorkspaceFile).toHaveBeenCalledWith("sections/method.tex", 12);
  });

  it("UnifiedAssistantComposer & UnifiedAssistantMessageList render quote chips cleanly", () => {
    const onSend = vi.fn();
    const quotes: QueuedQuoteItem[] = [
      {
        id: "uq-1",
        text: "Selected equation",
        sourceLabel: "main.tex:10-12",
        filePath: "main.tex",
        lineStart: 10,
        lineEnd: 12,
      },
    ];

    render(
      <div>
        <UnifiedAssistantMessageList
          messages={[
            {
              id: "um-1",
              role: "user",
              content: "Please check",
              quotes,
            },
          ]}
        />
        <UnifiedAssistantComposer
          value=""
          onChange={vi.fn()}
          onSend={onSend}
          queuedQuotes={quotes}
        />
      </div>
    );

    expect(screen.getByTestId("bubble-quote-chip-0")).toHaveTextContent("main.tex:10-12");
    expect(screen.getByTestId("composer-quote-chip-0")).toHaveTextContent("main.tex:10-12");

    // Can send even with empty text when queuedQuotes is non-empty
    const sendBtn = screen.getByTestId("send-msg-btn");
    expect(sendBtn).not.toBeDisabled();
    fireEvent.click(sendBtn);
    expect(onSend).toHaveBeenCalledWith(expect.any(String), expect.objectContaining({ quotes }));
  });
});
