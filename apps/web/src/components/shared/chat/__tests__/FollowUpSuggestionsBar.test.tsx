import { useState } from "react";
import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  FollowUpSuggestionsBar,
  UnifiedAssistantMessageList,
  UnifiedAssistantComposer,
  type UnifiedChatMessage,
} from "../index";
import { DashboardChatStreamView } from "@/features/dashboard/components/DashboardChatStreamView";
import { DashboardWorkspace } from "@/features/dashboard/components/DashboardWorkspace";
import { useWorkspaceStore } from "@/features/dashboard/stores/useWorkspaceStore";
import { useReaderStore } from "@/features/reader/stores/useReaderStore";
import * as documentHooks from "@/features/documents/hooks/useDocumentQueries";
import * as sessionHooks from "@/features/sessions/hooks/useSessionsQuery";
import * as noteHooks from "@/features/notes/hooks/useNotesQuery";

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

describe("FollowUpSuggestionsBar", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    Object.assign(navigator, {
      clipboard: { writeText: vi.fn().mockResolvedValue(undefined) },
    });
  });

  it("renders null when suggestions are missing, empty, or whitespace-only", () => {
    const onSelect = vi.fn();
    const { container, rerender } = render(
      <FollowUpSuggestionsBar suggestions={null} onSelectSuggestion={onSelect} />
    );
    expect(container).toBeEmptyDOMElement();

    rerender(<FollowUpSuggestionsBar suggestions={[]} onSelectSuggestion={onSelect} />);
    expect(container).toBeEmptyDOMElement();

    rerender(
      <FollowUpSuggestionsBar suggestions={["   ", ""]} onSelectSuggestion={onSelect} />
    );
    expect(container).toBeEmptyDOMElement();
  });

  it("renders ↳ suggestion pill buttons with font-sans (never font-mono) and calls onSelectSuggestion on click", () => {
    const onSelect = vi.fn();
    const suggestions = [
      "Compare multi-head attention with linear attention",
      "How does positional encoding generalize to longer sequences?",
    ];

    render(
      <FollowUpSuggestionsBar suggestions={suggestions} onSelectSuggestion={onSelect} />
    );

    const chip0 = screen.getByTestId("followup-chip-0");
    const chip1 = screen.getByTestId("followup-chip-1");

    expect(chip0).toHaveTextContent("↳");
    expect(chip0).toHaveTextContent(suggestions[0]);
    expect(chip1).toHaveTextContent("↳");
    expect(chip1).toHaveTextContent(suggestions[1]);
    expect(chip0.className).toContain("font-sans");
    expect(chip0.className).not.toContain("font-mono");

    fireEvent.click(chip1);
    expect(onSelect).toHaveBeenCalledTimes(1);
    expect(onSelect).toHaveBeenCalledWith(suggestions[1]);
  });

  it("UnifiedAssistantMessageList renders FollowUpSuggestionsBar only on the latest non-streaming assistant message and fills+focuses composer without sending", () => {
    const onSend = vi.fn();

    function Harness({ messages, isGenerating = false }: { messages: UnifiedChatMessage[]; isGenerating?: boolean }) {
      const [val, setVal] = useState("");
      const [focusTrigger, setFocusTrigger] = useState(0);
      return (
        <div>
          <UnifiedAssistantMessageList
            messages={messages}
            isGenerating={isGenerating}
            onSelectFollowUp={(suggestion) => {
              setVal(suggestion);
              setFocusTrigger((n) => n + 1);
            }}
          />
          <UnifiedAssistantComposer
            value={val}
            onChange={setVal}
            onSend={onSend}
            inputTestId="harness-composer-textarea"
            focusTrigger={focusTrigger}
          />
        </div>
      );
    }

    const twoTurnMessages: UnifiedChatMessage[] = [
      { id: "u1", role: "user", content: "First question" },
      {
        id: "a1",
        role: "assistant",
        content: "First answer",
        followUpSuggestions: ["Old suggestion should not show"],
      },
      { id: "u2", role: "user", content: "Second question" },
      {
        id: "a2",
        role: "assistant",
        content: "Second answer",
        followUpSuggestions: ["Latest follow-up 1", "Latest follow-up 2"],
      },
    ];

    const { rerender } = render(<Harness messages={twoTurnMessages} />);

    expect(screen.queryByText("Old suggestion should not show")).not.toBeInTheDocument();
    const chip0 = screen.getByTestId("followup-chip-0");
    expect(chip0).toHaveTextContent("↳Latest follow-up 1");

    fireEvent.click(chip0);

    const textarea = screen.getByTestId("harness-composer-textarea") as HTMLTextAreaElement;
    expect(textarea.value).toBe("Latest follow-up 1");
    expect(textarea).toHaveFocus();
    expect(onSend).not.toHaveBeenCalled();

    // Streaming latest message suppresses follow-up chips
    rerender(
      <Harness
        isGenerating={true}
        messages={[
          ...twoTurnMessages.slice(0, 3),
          {
            id: "a2",
            role: "assistant",
            content: "Streaming...",
            isStreaming: true,
            followUpSuggestions: ["Latest follow-up 1"],
          },
        ]}
      />
    );
    expect(screen.queryByTestId("followup-chip-0")).not.toBeInTheDocument();
  });

  it("DashboardChatStreamView removes bottom-hint-chip completely and renders fill-only FollowUpSuggestionsBar", () => {
    const onSend = vi.fn();

    function StreamHarness({ initialMessages }: { initialMessages: any[] }) {
      const [text, setText] = useState("");
      return (
        <DashboardChatStreamView
          messages={initialMessages}
          inputText={text}
          onChangeText={setText}
          onSend={onSend}
          isGenerating={false}
          onStopGeneration={vi.fn()}
        />
      );
    }

    const { rerender } = render(<StreamHarness initialMessages={[]} />);
    expect(screen.queryByTestId("bottom-hint-chip-0")).not.toBeInTheDocument();
    expect(screen.getByTestId("empty-hint-chip-0")).toBeInTheDocument();

    rerender(
      <StreamHarness
        initialMessages={[
          {
            id: "u-1",
            session_id: "s-1",
            role: "user",
            content: "Summarize attention",
            created_at: "2026-11-23T00:00:00Z",
          },
          {
            id: "a-1",
            session_id: "s-1",
            role: "assistant",
            content: "Attention computes weighted combinations.",
            created_at: "2026-11-23T00:00:01Z",
            follow_up_suggestions: [
              "Compare scaled dot-product vs additive attention",
              "Analyze O(n^2) memory bottleneck",
            ],
          },
        ]}
      />
    );

    expect(screen.queryByTestId("bottom-hint-chip-0")).not.toBeInTheDocument();
    const chip = screen.getByTestId("followup-chip-0");
    expect(chip).toHaveTextContent("Compare scaled dot-product vs additive attention");

    fireEvent.click(chip);

    const textarea = screen.getByRole("textbox") as HTMLTextAreaElement;
    expect(textarea.value).toBe("Compare scaled dot-product vs additive attention");
    expect(textarea).toHaveFocus();
    expect(onSend).not.toHaveBeenCalled();
  });

  it("DashboardWorkspace removes bottom-hint-chip completely and fills+focuses composer on followup chip click without sending", () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    useWorkspaceStore.setState({
      activeSessionId: "session-fu-1",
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
      data: { data: { id: "session-fu-1", title: "Session", version: 1 } },
    } as any);
    vi.spyOn(sessionHooks, "useAddSessionDocumentMutation").mockReturnValue({ mutateAsync: vi.fn() } as any);
    vi.spyOn(sessionHooks, "useUpdateSessionViewportMutation").mockReturnValue({ mutateAsync: vi.fn() } as any);
    vi.spyOn(sessionHooks, "useUpdateSessionMetadataMutation").mockReturnValue({ mutateAsync: vi.fn() } as any);
    vi.spyOn(sessionHooks, "useDeleteSessionMutation").mockReturnValue({ mutateAsync: vi.fn() } as any);
    vi.spyOn(noteHooks, "useCreateNoteMutation").mockReturnValue({ mutateAsync: vi.fn() } as any);

    const onSend = vi.fn();

    function WorkspaceHarness({ initialMessages }: { initialMessages: any[] }) {
      const [text, setText] = useState("");
      return (
        <QueryClientProvider client={queryClient}>
          <MemoryRouter>
            <DashboardWorkspace
              messages={initialMessages}
              inputText={text}
              onChangeText={setText}
              onSend={onSend}
              isGenerating={false}
              onStopGeneration={vi.fn()}
              onResetChat={vi.fn()}
              sessionId="session-fu-1"
            />
          </MemoryRouter>
        </QueryClientProvider>
      );
    }

    const { rerender } = render(<WorkspaceHarness initialMessages={[]} />);
    expect(screen.queryByTestId("bottom-hint-chip-0")).not.toBeInTheDocument();
    expect(screen.getByTestId("empty-hint-chip-0")).toBeInTheDocument();

    rerender(
      <WorkspaceHarness
        initialMessages={[
          {
            id: "u-1",
            session_id: "session-fu-1",
            role: "user",
            content: "What is QKV?",
            created_at: "2026-11-23T00:00:00Z",
          },
          {
            id: "a-1",
            session_id: "session-fu-1",
            role: "assistant",
            content: "Query, Key, and Value projections.",
            created_at: "2026-11-23T00:00:01Z",
            followUpSuggestions: [
              "Show the matrix dimensions of Q, K, V",
              "Explain why d_k scaling prevents vanishing gradients",
            ],
          },
        ]}
      />
    );

    expect(screen.queryByTestId("bottom-hint-chip-0")).not.toBeInTheDocument();
    const chip1 = screen.getByTestId("followup-chip-1");
    expect(chip1).toHaveTextContent("Explain why d_k scaling prevents vanishing gradients");

    fireEvent.click(chip1);

    const textarea = screen.getByRole("textbox") as HTMLTextAreaElement;
    expect(textarea.value).toBe("Explain why d_k scaling prevents vanishing gradients");
    expect(textarea).toHaveFocus();
    expect(onSend).not.toHaveBeenCalled();
  });
});
