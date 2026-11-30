import { render, screen, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { DashboardWorkspace } from "../components/DashboardWorkspace";
import { BboxHighlightLayer } from "@/features/reader/components/BboxHighlightLayer";
import { useWorkspaceStore } from "../stores/useWorkspaceStore";
import { useReaderStore } from "@/features/reader/stores/useReaderStore";
import * as documentHooks from "@/features/documents/hooks/useDocumentQueries";
import * as sessionHooks from "@/features/sessions/hooks/useSessionsQuery";
import * as noteHooks from "@/features/notes/hooks/useNotesQuery";

vi.mock("@/features/reader/components/PdfCanvasViewer", () => ({
  PdfCanvasViewer: () => <div data-testid="mock-pdf-viewer">PDF</div>,
}));

describe("Reading workspace systematic bugfixes", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useWorkspaceStore.setState({
      activeSessionId: "sess-occ-1",
      activeDocumentId: "doc-1",
      documentTitle: "FlashAttention",
      activeRightTab: "chat",
      splitRatio: 50,
      zenMode: "workspace",
    });
    useReaderStore.setState({
      activeDocumentId: "doc-1",
      openDocumentIds: ["doc-1"],
      currentPage: 2,
      totalPages: 10,
      zoomRatio: 1.0,
      rotationDeg: 0,
    });
  });

  it("does NOT fire viewport OCC PATCH with 'vundefined' before sessionVersion loads, and renders English chrome controls", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const viewportMutateSpy = vi.fn();
      vi.spyOn(documentHooks, "useDocumentsList").mockReturnValue({
        data: { data: [], meta: { total: 0, page: 1, per_page: 10, total_pages: 0 } },
        isLoading: false,
      } as unknown as ReturnType<typeof documentHooks.useDocumentsList>);
      vi.spyOn(documentHooks, "useDocumentDetail").mockReturnValue({
        data: {
          id: "doc-1",
          filename: "fa.pdf",
          title: "FlashAttention",
          status: "completed",
          access_status: "open_access_pdf",
          file_size_bytes: 1024,
        },
        isLoading: false,
      } as unknown as ReturnType<typeof documentHooks.useDocumentDetail>);
      vi.spyOn(documentHooks, "useDocumentStructure").mockReturnValue({ data: undefined } as unknown as ReturnType<typeof documentHooks.useDocumentStructure>);
      vi.spyOn(documentHooks, "useDocumentReferences").mockReturnValue({ data: undefined } as unknown as ReturnType<typeof documentHooks.useDocumentReferences>);
      vi.spyOn(documentHooks, "useDocumentSummary").mockReturnValue({ data: undefined } as unknown as ReturnType<typeof documentHooks.useDocumentSummary>);
      vi.spyOn(documentHooks, "useDeleteDocumentMutation").mockReturnValue({ mutateAsync: vi.fn() } as unknown as ReturnType<typeof documentHooks.useDeleteDocumentMutation>);
      // Session detail still loading -> sessionVersion is undefined!
      vi.spyOn(sessionHooks, "useSessionDetail").mockReturnValue({
        data: undefined,
        isLoading: true,
      } as unknown as ReturnType<typeof sessionHooks.useSessionDetail>);
      vi.spyOn(sessionHooks, "useAddSessionDocumentMutation").mockReturnValue({ mutateAsync: vi.fn() } as unknown as ReturnType<typeof sessionHooks.useAddSessionDocumentMutation>);
      vi.spyOn(sessionHooks, "useUpdateSessionViewportMutation").mockReturnValue({
        mutate: viewportMutateSpy,
        mutateAsync: vi.fn(),
      } as unknown as ReturnType<typeof sessionHooks.useUpdateSessionViewportMutation>);
      vi.spyOn(sessionHooks, "useUpdateSessionMetadataMutation").mockReturnValue({ mutateAsync: vi.fn() } as unknown as ReturnType<typeof sessionHooks.useUpdateSessionMetadataMutation>);
      vi.spyOn(noteHooks, "useNotesList").mockReturnValue({ data: [], isLoading: false } as unknown as ReturnType<typeof noteHooks.useNotesList>);
      vi.spyOn(noteHooks, "useCreateNoteMutation").mockReturnValue({ mutateAsync: vi.fn() } as unknown as ReturnType<typeof noteHooks.useCreateNoteMutation>);

      const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
      render(
        <QueryClientProvider client={queryClient}>
          <MemoryRouter>
            <DashboardWorkspace
              messages={[]}
              inputText=""
              onChangeText={vi.fn()}
              onSend={vi.fn()}
              isGenerating={true}
              onStopGeneration={vi.fn()}
              onUploadFile={vi.fn()}
              onResetChat={vi.fn()}
              sessionId="sess-occ-1"
              sessionVersion={undefined}
            />
          </MemoryRouter>
        </QueryClientProvider>
      );

      await act(async () => {
        await vi.advanceTimersByTimeAsync(2000);
      });

      // Must NEVER send etag: "vundefined"
      expect(viewportMutateSpy).not.toHaveBeenCalled();

      // UI Chrome buttons must be 100% English
      expect(screen.getByTestId("zen-exit-pill")).toHaveTextContent("Restore Split (Esc)");
      expect(screen.getByRole("button", { name: "Stop" })).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it("suppresses synthetic full-page [0, 0, 1, 1, page] overlays while rendering real tight bounding boxes", () => {
    const { rerender } = render(
      <BboxHighlightLayer bbox={[0, 0, 1, 1, 3]} currentPage={3} />
    );
    expect(screen.queryByTestId("grounded-bbox-overlay")).toBeNull();

    rerender(<BboxHighlightLayer bbox={[0.12, 0.25, 0.84, 0.36, 3]} currentPage={3} />);
    expect(screen.getByTestId("grounded-bbox-overlay")).toBeInTheDocument();
  });
});
