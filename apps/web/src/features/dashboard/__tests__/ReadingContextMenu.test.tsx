import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { DashboardWorkspace } from "../components/DashboardWorkspace";
import { useWorkspaceStore } from "../stores/useWorkspaceStore";
import { useReaderStore } from "@/features/reader/stores/useReaderStore";
import * as documentHooks from "@/features/documents/hooks/useDocumentQueries";
import * as sessionHooks from "@/features/sessions/hooks/useSessionsQuery";
import * as noteHooks from "@/features/notes/hooks/useNotesQuery";

vi.mock("@/features/reader/components/PdfCanvasViewer", () => ({
  PdfCanvasViewer: () => <div data-testid="mock-pdf-canvas-viewer">PdfCanvasViewer</div>,
}));

vi.mock("@/features/reader/components/AbstractOnlyViewer", () => ({
  AbstractOnlyViewer: ({ document }: { document: { title?: string } }) => (
    <div data-testid="mock-abstract-only-viewer">AbstractOnlyViewer: {document?.title}</div>
  ),
}));

vi.mock("@/features/documents/api/documentsApi", () => ({
  documentsApi: {
    getDocumentFileUrl: vi.fn((id: string) => `/api/v1/documents/${id}/file`),
    extractReferences: vi.fn(),
  },
}));

describe("Reading PDF Context Menu Removal (Wave 3 Pillar 3)", () => {
  let queryClient: QueryClient;

  const renderWorkspace = (
    overrides: Partial<React.ComponentProps<typeof DashboardWorkspace>> = {}
  ) => {
    return render(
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
            {...overrides}
          />
        </MemoryRouter>
      </QueryClientProvider>
    );
  };

  beforeEach(() => {
    vi.clearAllMocks();
    queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    useWorkspaceStore.setState({
      activeSessionId: "session-1",
      activeDocumentId: "doc-1",
      documentTitle: "Attention Is All You Need",
      activeRightTab: "chat",
      splitRatio: 50,
      zenMode: "none",
      activeContextChip: null,
    });

    useReaderStore.setState({
      activeDocumentId: "doc-1",
      openDocumentIds: ["doc-1"],
      currentPage: 3,
      totalPages: 15,
      zoomRatio: 1.0,
      rotationDeg: 0,
      fitMode: "width",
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
        ],
        meta: { total: 1, page: 1, per_page: 10, total_pages: 1 },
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
        file_size_bytes: 20480,
        page_count: 15,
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
          title: "Session 1",
          version: 1,
          viewport_state: { page: 3, zoom_ratio: 1.0 },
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

  it("does NOT render academic-context-menu or prevent native right-click on paper-reader-container", () => {
    renderWorkspace();

    const readerPane = screen.getByTestId("paper-reader-container");
    const event = new MouseEvent("contextmenu", {
      bubbles: true,
      cancelable: true,
      clientX: 160,
      clientY: 180,
    });
    const dispatchResult = readerPane.dispatchEvent(event);

    expect(dispatchResult).toBe(true);
    expect(event.defaultPrevented).toBe(false);
    expect(screen.queryByTestId("academic-context-menu")).not.toBeInTheDocument();
  });

  it("does NOT render academic-context-menu on PDF canvas child or assistant pane", () => {
    renderWorkspace();

    const pdfMock = screen.getByTestId("mock-pdf-canvas-viewer");
    fireEvent.contextMenu(pdfMock, { clientX: 120, clientY: 140 });
    expect(screen.queryByTestId("academic-context-menu")).not.toBeInTheDocument();

    const assistantPane = screen.getByTestId("assistant-pane-container");
    fireEvent.contextMenu(assistantPane, { clientX: 300, clientY: 200 });
    expect(screen.queryByTestId("academic-context-menu")).not.toBeInTheDocument();
  });
});
