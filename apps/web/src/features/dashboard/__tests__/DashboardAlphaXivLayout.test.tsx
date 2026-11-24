import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { DashboardWorkspace } from "../components/DashboardWorkspace";
import { useWorkspaceStore } from "../stores/useWorkspaceStore";
import { useDashboardStore } from "../stores/useDashboardStore";
import { useReaderStore } from "@/features/reader/stores/useReaderStore";
import * as documentHooks from "@/features/documents/hooks/useDocumentQueries";
import * as sessionHooks from "@/features/sessions/hooks/useSessionsQuery";
import * as noteHooks from "@/features/notes/hooks/useNotesQuery";

// Mock child reader components
vi.mock("@/features/reader/components/PdfCanvasViewer", () => ({
  PdfCanvasViewer: () => <div data-testid="mock-pdf-canvas-viewer">PdfCanvasViewer</div>,
}));

vi.mock("@/features/reader/components/AbstractOnlyViewer", () => ({
  AbstractOnlyViewer: () => <div data-testid="mock-abstract-only-viewer">AbstractOnlyViewer</div>,
}));

vi.mock("@/features/documents/api/documentsApi", () => ({
  documentsApi: {
    getDocumentFileUrl: vi.fn((id: string) => `/api/v1/documents/${id}/file`),
  },
}));

describe("DashboardAlphaXivLayout", () => {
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

    useDashboardStore.setState({
      activeBbox: null,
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
        data: [{ id: "doc-1", title: "Sample Paper", status: "completed" }],
        meta: { total: 1, page: 1, per_page: 10, total_pages: 1 },
      },
      isLoading: false,
    } as any);

    vi.spyOn(documentHooks, "useDocumentDetail").mockReturnValue({
      data: {
        id: "doc-1",
        title: "Sample Paper",
        status: "completed",
        access_status: "open_access_pdf",
        pages_metadata: [],
      },
      isLoading: false,
    } as any);

    vi.spyOn(documentHooks, "useDocumentStructure").mockReturnValue({ data: undefined } as any);
    vi.spyOn(documentHooks, "useDocumentReferences").mockReturnValue({ data: undefined } as any);
    vi.spyOn(documentHooks, "useDocumentSummary").mockReturnValue({ data: undefined } as any);
    vi.spyOn(documentHooks, "useDeleteDocumentMutation").mockReturnValue({ mutateAsync: vi.fn() } as any);

    vi.spyOn(sessionHooks, "useSessionDetail").mockReturnValue({
      data: { data: { id: "session-1", title: "Session 1", version: 1 } },
    } as any);
    vi.spyOn(sessionHooks, "useAddSessionDocumentMutation").mockReturnValue({ mutateAsync: vi.fn() } as any);
    vi.spyOn(sessionHooks, "useUpdateSessionViewportMutation").mockReturnValue({ mutateAsync: vi.fn() } as any);
    vi.spyOn(sessionHooks, "useUpdateSessionMetadataMutation").mockReturnValue({ mutateAsync: vi.fn() } as any);
    vi.spyOn(sessionHooks, "useDeleteSessionMutation").mockReturnValue({ mutateAsync: vi.fn() } as any);
    vi.spyOn(noteHooks, "useCreateNoteMutation").mockReturnValue({ mutateAsync: vi.fn() } as any);
  });

  it("verifies 100% paper width and bottom-right AlphaXiv floating rail when assistant is closed, opens on click, and closes via ✕", () => {
    const handleResetChat = vi.fn();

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
            onResetChat={handleResetChat}
            sessionId="session-1"
            initialAssistantOpen={false}
          />
        </MemoryRouter>
      </QueryClientProvider>
    );

    // 1. When assistant is closed, paper container is 100% width and bottom-right 3-circle AlphaXiv rail is rendered
    const paperContainer = screen.getByTestId("paper-reader-container");
    expect(paperContainer).toHaveStyle({ width: "100%" });
    expect(paperContainer.className).toContain("w-full");

    const rail = screen.getByTestId("vertical-edge-dock");
    expect(rail).toBeInTheDocument();
    expect(rail.className).toContain("fixed");
    expect(rail.className).toContain("bottom-5");
    expect(rail.className).toContain("right-5");
    expect(screen.queryByTestId("floating-assistant-fab")).toBeNull();

    // Right assistant panel should be hidden
    const assistantPane = screen.getByTestId("assistant-pane-container");
    expect(assistantPane).toHaveStyle({ display: "none" });

    // 2. Clicking Assistant button on the floating rail opens the Assistant panel
    const assistantBtn = screen.getByTestId("edge-dock-assistant-btn");
    fireEvent.click(assistantBtn);

    // Assistant panel is now visible
    expect(assistantPane).not.toHaveStyle({ display: "none" });
    expect(assistantBtn).toHaveAttribute("aria-pressed", "true");

    // 3. Assistant header displays close button (✕) and clean minimalist header without Main Discussion select
    const closeBtn = screen.getByTestId("close-assistant-btn");
    expect(closeBtn).toBeInTheDocument();
    expect(screen.queryByTestId("new-chat-btn")).not.toBeInTheDocument();
    expect(screen.queryByTestId("reading-thread-switcher")).toBeNull();

    // 4. Clicking close-assistant-btn closes the Assistant panel and returns paper to 100% width
    fireEvent.click(closeBtn);

    expect(assistantPane).toHaveStyle({ display: "none" });
    expect(paperContainer).toHaveStyle({ width: "100%" });
    expect(screen.getByTestId("vertical-edge-dock")).toBeInTheDocument();
  });

  it("renders bottom-right 3-circle AlphaXiv rail switching between Overview, Notes, and Assistant headers", () => {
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
            initialAssistantOpen={false}
          />
        </MemoryRouter>
      </QueryClientProvider>
    );

    expect(screen.getByTestId("vertical-edge-dock")).toBeInTheDocument();
    expect(screen.queryByTestId("floating-assistant-fab")).toBeNull();

    fireEvent.click(screen.getByTestId("edge-dock-notes-btn"));
    expect(screen.getByTestId("assistant-header")).toHaveTextContent("Notes");
    expect(screen.getByTestId("reading-new-thread-btn")).toBeInTheDocument();

    fireEvent.click(screen.getByTestId("edge-dock-info-btn"));
    expect(screen.getByTestId("assistant-header")).toHaveTextContent("Overview");
    expect(screen.getByTestId("reading-new-thread-btn")).toBeInTheDocument();

    fireEvent.click(screen.getByTestId("reading-new-thread-btn"));
    expect(screen.getByTestId("assistant-header")).toHaveTextContent("Assistant");
    expect(screen.getByTestId("reading-new-thread-btn")).toBeInTheDocument();
  });
});
