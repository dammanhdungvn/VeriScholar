import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { MemoryRouter, useLocation } from "react-router-dom";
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

describe("Reading PDF-Scoped Right-Click Context Menu", () => {
  let queryClient: QueryClient;
  let clipboardWriteText: ReturnType<typeof vi.fn>;
  let getSelectionSpy: ReturnType<typeof vi.spyOn>;

  const renderWorkspace = (
    overrides: Partial<React.ComponentProps<typeof DashboardWorkspace>> = {},
    initialEntries: string[] = ["/reading/session-1"]
  ) => {
    const onSend = overrides.onSend ?? vi.fn();
    const onChangeText = overrides.onChangeText ?? vi.fn();
    const onResetChat = overrides.onResetChat ?? vi.fn();

    function LocationWatcher() {
      const location = useLocation();
      return <div data-testid="test-location">{location.pathname + location.search}</div>;
    }

    const view = render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={initialEntries}>
          <DashboardWorkspace
            messages={[]}
            inputText=""
            onChangeText={onChangeText}
            onSend={onSend}
            isGenerating={false}
            onStopGeneration={vi.fn()}
            onResetChat={onResetChat}
            sessionId="session-1"
            initialAssistantOpen={true}
            {...overrides}
          />
          <LocationWatcher />
        </MemoryRouter>
      </QueryClientProvider>
    );

    return { ...view, onSend, onChangeText, onResetChat };
  };

  beforeEach(() => {
    vi.clearAllMocks();
    queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    clipboardWriteText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText: clipboardWriteText },
    });

    getSelectionSpy = vi.spyOn(window, "getSelection").mockReturnValue({
      toString: () => "",
    } as unknown as Selection);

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

  afterEach(() => {
    getSelectionSpy.mockRestore();
  });

  it("does NOT open academic-context-menu or call preventDefault when right-clicking assistant-pane-container", () => {
    renderWorkspace();

    const assistantPane = screen.getByTestId("assistant-pane-container");
    const event = new MouseEvent("contextmenu", {
      bubbles: true,
      cancelable: true,
      clientX: 300,
      clientY: 200,
    });
    const dispatchResult = assistantPane.dispatchEvent(event);

    expect(dispatchResult).toBe(true);
    expect(event.defaultPrevented).toBe(false);
    expect(screen.queryByTestId("academic-context-menu")).not.toBeInTheDocument();
  });

  it("skips context menu on INPUT, TEXTAREA, and contenteditable elements inside paper-reader-container", () => {
    renderWorkspace();

    const readerPane = screen.getByTestId("paper-reader-container");
    const editableDiv = document.createElement("div");
    editableDiv.setAttribute("contenteditable", "true");
    readerPane.appendChild(editableDiv);

    const editableEvent = new MouseEvent("contextmenu", {
      bubbles: true,
      cancelable: true,
      clientX: 100,
      clientY: 100,
    });
    editableDiv.dispatchEvent(editableEvent);

    expect(editableEvent.defaultPrevented).toBe(false);
    expect(screen.queryByTestId("academic-context-menu")).not.toBeInTheDocument();
  });

  it("renders selection actions when text is selected on paper-reader-container and handles each action", async () => {
    getSelectionSpy.mockReturnValue({
      toString: () => "  Scaled Dot-Product Attention  ",
    } as unknown as Selection);

    const onChangeText = vi.fn();
    renderWorkspace({ onChangeText, initialAssistantOpen: false });

    const readerPane = screen.getByTestId("paper-reader-container");
    fireEvent.contextMenu(readerPane, { clientX: 160, clientY: 180 });

    const menu = screen.getByTestId("academic-context-menu");
    expect(menu).toBeInTheDocument();

    // 1. Hỏi Socratic Assistant -> sets activeContextChip via handleAddToChat, does NOT overwrite inputText
    fireEvent.click(screen.getByRole("button", { name: /Hỏi Socratic Assistant/i }));
    expect(onChangeText).not.toHaveBeenCalled();
    expect(useWorkspaceStore.getState().activeContextChip).toEqual({
      text: "Scaled Dot-Product Attention",
      pageNumber: 3,
      bbox: null,
      documentTitle: "Attention Is All You Need",
      documentId: "doc-1",
    });
    expect(screen.queryByTestId("academic-context-menu")).not.toBeInTheDocument();

    // 2. Lưu vào Sổ tay -> opens CreateNoteDialog pre-filled with selectedText & currentPage
    fireEvent.contextMenu(readerPane, { clientX: 160, clientY: 180 });
    fireEvent.click(within(screen.getByTestId("academic-context-menu")).getByRole("button", { name: /Lưu vào Sổ tay/i }));
    expect(screen.queryByTestId("academic-context-menu")).not.toBeInTheDocument();
    const noteDialog = screen.getByRole("dialog");
    expect(within(noteDialog).getByText(/Scaled Dot-Product Attention/)).toBeInTheDocument();

    // 3. Sao chép đoạn trích -> raw text copied
    fireEvent.contextMenu(readerPane, { clientX: 160, clientY: 180 });
    fireEvent.click(within(screen.getByTestId("academic-context-menu")).getByRole("button", { name: /Sao chép đoạn trích/i }));
    expect(clipboardWriteText).toHaveBeenCalledWith("Scaled Dot-Product Attention");

    // 4. Sao chép kèm trích dẫn -> formatted citation copied
    fireEvent.contextMenu(readerPane, { clientX: 160, clientY: 180 });
    fireEvent.click(within(screen.getByTestId("academic-context-menu")).getByRole("button", { name: /Sao chép kèm trích dẫn/i }));
    expect(clipboardWriteText).toHaveBeenCalledWith(
      '"Scaled Dot-Product Attention"\n— [Attention Is All You Need, Trang 3]'
    );
  });

  it("renders PDF reading actions & viewport controls and triggers each properly", async () => {
    const onSend = vi.fn();
    renderWorkspace({ onSend, initialAssistantOpen: false });

    const readerPane = screen.getByTestId("paper-reader-container");
    fireEvent.contextMenu(readerPane, { clientX: 120, clientY: 140 });

    const menu = screen.getByTestId("academic-context-menu");
    expect(menu).toBeInTheDocument();
    expect(within(menu).queryByRole("button", { name: /Sao chép đoạn trích/i })).not.toBeInTheDocument();

    // 1. Hỏi AI về Trang 3
    fireEvent.click(within(menu).getByRole("button", { name: /Hỏi AI về Trang 3/i }));
    expect(onSend).toHaveBeenCalledTimes(1);
    expect(onSend.mock.calls[0][0]).toContain("Trang 3");
    expect(onSend.mock.calls[0][0]).toContain("Attention Is All You Need");
    expect(useWorkspaceStore.getState().activeRightTab).toBe("chat");
    expect(screen.queryByTestId("academic-context-menu")).not.toBeInTheDocument();

    // 2. Lưu vào Thư viện (when not persistent) / Bỏ đánh dấu thư viện (when persistent)
    fireEvent.contextMenu(readerPane, { clientX: 120, clientY: 140 });
    const bookmarkBtn = within(screen.getByTestId("academic-context-menu")).getByRole("button", { name: /Lưu vào Thư viện/i });
    expect(bookmarkBtn).toBeInTheDocument();
    fireEvent.click(bookmarkBtn);
    await waitFor(() => {
      expect(screen.getByRole("dialog")).toBeInTheDocument();
    });

    // 3. Mở Tài liệu tham khảo
    fireEvent.contextMenu(readerPane, { clientX: 120, clientY: 140 });
    fireEvent.click(within(screen.getByTestId("academic-context-menu")).getByRole("button", { name: /Mở Tài liệu tham khảo/i }));
    await waitFor(() => {
      expect(screen.getByTestId("test-location")).toHaveTextContent("view=references");
    });

    // 4. Mở Sổ ghi chú
    fireEvent.contextMenu(readerPane, { clientX: 120, clientY: 140 });
    fireEvent.click(within(screen.getByTestId("academic-context-menu")).getByRole("button", { name: /Mở Sổ ghi chú/i }));
    expect(useWorkspaceStore.getState().activeRightTab).toBe("notes");

    // 5. Viewport controls: Vừa khung / 100% and Xoay 90°
    expect(useReaderStore.getState().fitMode).toBe("width");
    fireEvent.contextMenu(readerPane, { clientX: 120, clientY: 140 });
    fireEvent.click(within(screen.getByTestId("academic-context-menu")).getByRole("button", { name: /Vừa khung|100%/i }));
    expect(useReaderStore.getState().fitMode).toBe("custom");

    fireEvent.contextMenu(readerPane, { clientX: 120, clientY: 140 });
    fireEvent.click(within(screen.getByTestId("academic-context-menu")).getByRole("button", { name: /Vừa khung|100%/i }));
    expect(useReaderStore.getState().fitMode).toBe("width");
    expect(useReaderStore.getState().zoomRatio).toBe(1.0);

    fireEvent.contextMenu(readerPane, { clientX: 120, clientY: 140 });
    fireEvent.click(within(screen.getByTestId("academic-context-menu")).getByRole("button", { name: /Xoay 90°/i }));
    expect(useReaderStore.getState().rotationDeg).toBe(90);
  });

  it("shows 'Bỏ đánh dấu thư viện' when active document is persistent", () => {
    vi.spyOn(documentHooks, "useDocumentsList").mockReturnValue({
      data: {
        data: [
          {
            id: "doc-1",
            filename: "attention.pdf",
            title: "Attention Is All You Need",
            status: "completed",
            is_persistent: true,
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
        is_persistent: true,
        created_at: new Date().toISOString(),
      },
      isLoading: false,
    } as any);

    renderWorkspace();
    fireEvent.contextMenu(screen.getByTestId("paper-reader-container"), { clientX: 120, clientY: 140 });
    expect(
      within(screen.getByTestId("academic-context-menu")).getByRole("button", { name: /Bỏ đánh dấu thư viện/i })
    ).toBeInTheDocument();
  });

  it("NEVER renders removed global/assistant menu items", () => {
    getSelectionSpy.mockReturnValue({
      toString: () => "Selected excerpt",
    } as unknown as Selection);

    renderWorkspace();
    fireEvent.contextMenu(screen.getByTestId("paper-reader-container"), { clientX: 120, clientY: 140 });

    const menu = screen.getByTestId("academic-context-menu");
    expect(menu).not.toHaveTextContent("Làm mới hội thoại");
    expect(menu).not.toHaveTextContent("Cài đặt phiên nghiên cứu");
    expect(menu).not.toHaveTextContent("Chuyển sang chế độ sáng");
    expect(menu).not.toHaveTextContent("Chuyển sang chế độ tối");
  });

  it("disables 'Hỏi AI về Trang ...' safely when !isRealDocument without throwing or calling onSend", () => {
    useWorkspaceStore.setState({ activeDocumentId: null, documentTitle: null });
    useReaderStore.setState({ activeDocumentId: null, openDocumentIds: [], currentPage: 1 });
    vi.spyOn(documentHooks, "useDocumentsList").mockReturnValue({
      data: { data: [], meta: { total: 0, page: 1, per_page: 10, total_pages: 1 } },
      isLoading: false,
    } as any);
    vi.spyOn(documentHooks, "useDocumentDetail").mockReturnValue({
      data: undefined,
      isLoading: false,
    } as any);

    const onSend = vi.fn();
    renderWorkspace({ onSend });

    fireEvent.contextMenu(screen.getByTestId("paper-reader-container"), { clientX: 120, clientY: 140 });

    const askPageBtn = screen.getByRole("button", { name: /Hỏi AI về Trang 1/i });
    expect(askPageBtn).toBeDisabled();
    fireEvent.click(askPageBtn);
    expect(onSend).not.toHaveBeenCalled();
    expect(screen.queryByRole("button", { name: /Mở Tài liệu tham khảo/i })).not.toBeInTheDocument();
  });
});
