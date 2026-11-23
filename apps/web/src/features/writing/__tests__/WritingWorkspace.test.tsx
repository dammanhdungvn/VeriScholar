import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { WritingWorkspace } from "../components/WritingWorkspace";
import { useWritingStore } from "../stores/useWritingStore";
import { draftsApi } from "../api/draftsApi";
import type { Draft, DraftAssetListResponse, CompileDraftResponse } from "../types";

// Mock draftsApi
vi.mock("../api/draftsApi", () => ({
  draftsApi: {
    getDraft: vi.fn(),
    updateDraft: vi.fn(),
    compileDraft: vi.fn(),
    recompileClearCache: vi.fn(),
    undoDraft: vi.fn(),
    synctexForward: vi.fn(),
    synctexInverse: vi.fn(),
    streamDraftChat: vi.fn(),
    listAssets: vi.fn(),
    createAsset: vi.fn(),
    getPreviewPdfBlob: vi.fn(),
    getPreviewPdfUrl: vi.fn((id: string) => `/api/v1/drafts/${id}/preview.pdf`),
    exportBundle: vi.fn(),
    assistDraft: vi.fn(),
  },
}));

// Mock pdfjs-init
vi.mock("@/features/reader/lib/pdfjs-init", () => ({
  pdfjsLib: {
    getDocument: vi.fn().mockReturnValue({
      promise: Promise.resolve({
        numPages: 2,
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

// Mock Canvas getContext in jsdom
HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue({
  setTransform: vi.fn(),
  scale: vi.fn(),
}) as any;

// Polyfill PointerEvent in jsdom so pointer drag events preserve clientX/clientY
if (typeof window !== "undefined" && !window.PointerEvent) {
  window.PointerEvent = window.MouseEvent as any;
}

// Mock IntersectionObserver in jsdom
class MockIntersectionObserver {
  callback: any;
  observe = vi.fn((_el) => {
    this.callback([{ isIntersecting: true, intersectionRatio: 1.0 }], this);
  });
  unobserve = vi.fn();
  disconnect = vi.fn();
  constructor(callback: any) {
    this.callback = callback;
  }
}
window.IntersectionObserver = MockIntersectionObserver as any;
globalThis.IntersectionObserver = MockIntersectionObserver as any;

// Helper to render with MemoryRouter
const renderWithRouter = (ui: React.ReactElement) => render(<MemoryRouter>{ui}</MemoryRouter>);

describe("Overleaf-Parity Writing Workspace (Plan 06, Task 6)", () => {
  const mockDraft: Draft = {
    id: "draft-456",
    user_id: "user-123",
    title: "Deep Reinforcement Learning Survey",
    content: "\\documentclass{article}\n\\begin{document}\nHello World\n\\end{document}",
    bib_content: "@article{sample,\n  title={Sample},\n  year={2026}\n}",
    format: "latex",
    previous_snapshot: {
      undo: { content: "old" },
    },
    version: 3,
    created_at: "2026-10-25T10:00:00Z",
    updated_at: "2026-10-25T10:00:00Z",
  };

  beforeEach(() => {
    vi.clearAllMocks();
    useWritingStore.getState().reset();

    // Default mock returns
    vi.mocked(draftsApi.listAssets).mockResolvedValue({
      draft_id: "draft-456",
      items: [
        {
          id: "asset-1",
          draft_id: "draft-456",
          asset_type: "image",
          filename: "figures/pipeline_arch.png",
          file_size_bytes: 1024,
          storage_url: "/api/v1/drafts/draft-456/assets/asset-1/figures/pipeline_arch.png",
          caption: "Architecture",
          latex_label: "fig:pipeline",
          created_at: "2026-10-25T10:00:00Z",
        },
      ],
      total: 1,
    } as DraftAssetListResponse);

    vi.mocked(draftsApi.compileDraft).mockResolvedValue({
      draft_id: "draft-456",
      success: true,
      pdf_preview_url: "/api/v1/drafts/draft-456/preview.pdf",
      errors: [],
      logs: "Compiled successfully",
      retries_attempted: 0,
    } as CompileDraftResponse);

    vi.mocked(draftsApi.recompileClearCache).mockResolvedValue({
      draft_id: "draft-456",
      success: true,
      pdf_preview_url: "/api/v1/drafts/draft-456/preview.pdf",
      errors: [],
      logs: "Cache cleared and compiled clean",
      retries_attempted: 0,
    } as CompileDraftResponse);

    vi.mocked(draftsApi.getPreviewPdfBlob).mockResolvedValue(
      new Blob(["fake pdf content"], { type: "application/pdf" })
    );

    // Initialize store with test draft
    act(() => {
      useWritingStore.getState().setDraft(mockDraft);
    });
  });

  it("renders single smart Recompile button and removes bulky clear-cache action bar", async () => {
    renderWithRouter(<WritingWorkspace />);
    expect(screen.getByTestId("recompile-btn")).toBeInTheDocument();
    expect(screen.queryByText(/Bản Dựng PDF Trực Tiếp/i)).toBeNull();
    expect(screen.queryByText(/🧹 Xóa đệm & Dựng lại/i)).toBeNull();
  });

  it("renders Assistant toggle button in header bar and removes bottom-right FAB", async () => {
    renderWithRouter(<WritingWorkspace />);
    expect(screen.queryByTestId("writing-assistant-fab")).toBeNull();
    const toggleBtn = screen.getByTestId("writing-assistant-toggle-btn");
    expect(toggleBtn).toBeInTheDocument();
    fireEvent.click(toggleBtn);
    expect(screen.getByTestId("writing-assistant-drawer")).toBeInTheDocument();
  });

  it("1. Renders 2 columns workspace (Editor, PDF Preview) with Assistant toggled from header", () => {
    renderWithRouter(<WritingWorkspace />);

    // Verify Editor & Preview are in the document
    expect(screen.getByTestId("writing-editor-textarea")).toBeInTheDocument();
    expect(screen.getByTestId("writing-preview-pane")).toBeInTheDocument();
    // Assistant toggle is in header and bottom-right FAB is absent
    expect(screen.getByTestId("writing-assistant-toggle-btn")).toBeInTheDocument();
    expect(screen.queryByTestId("writing-assistant-fab")).toBeNull();
  });

  it("2. Supports file tab switching between main.tex and references.bib", () => {
    render(
      <MemoryRouter>
        <WritingWorkspace />
      </MemoryRouter>
    );

    const textarea = screen.getByTestId("writing-editor-textarea") as HTMLTextAreaElement;
    expect(textarea.value).toContain("\\documentclass{article}");

    // Click references.bib tab
    const bibTab = screen.getByTestId("editor-tab-bib");
    fireEvent.click(bibTab);

    // Textarea value should now show bib_content
    expect(textarea.value).toContain("@article{sample");

    // Edit references.bib
    fireEvent.change(textarea, { target: { value: "@article{modified,\n  title={Modified}\n}" } });
    expect(useWritingStore.getState().editorBibContent).toContain("@article{modified");

    // Switch back to main.tex
    const mainTab = screen.getByTestId("editor-tab-main");
    fireEvent.click(mainTab);
    expect(textarea.value).toContain("\\documentclass{article}");
  });

  it("3. File tree displays main.tex, references.bib, and figures/ assets", async () => {
    render(
      <MemoryRouter>
        <WritingWorkspace />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByTestId("file-main-tex")).toBeInTheDocument();
      expect(screen.getByTestId("file-references-bib")).toBeInTheDocument();
      expect(screen.getByText(/pipeline_arch\.png/i)).toBeInTheDocument();
    });
  });

  it("4. Action [Clear cache & Recompile] calls draftsApi.recompileClearCache", async () => {
    renderWithRouter(<WritingWorkspace />);

    // Click recompile dropdown trigger
    const dropdownTrigger = await screen.findByTestId("recompile-dropdown-trigger");
    fireEvent.click(dropdownTrigger);

    const clearCacheBtn = await screen.findByTestId("recompile-clear-cache-btn");
    expect(clearCacheBtn).toBeInTheDocument();

    await act(async () => {
      fireEvent.click(clearCacheBtn);
    });

    expect(draftsApi.recompileClearCache).toHaveBeenCalledWith("draft-456");
  });

  it("5. SyncTeX forward displays highlight box, and inverse search double-click jumps editor to file and line", async () => {
    vi.mocked(draftsApi.synctexInverse).mockResolvedValue({
      file: "main.tex",
      line: 42,
      col: 1,
    });

    render(
      <MemoryRouter>
        <WritingWorkspace />
      </MemoryRouter>
    );

    // Forward search test: manually set highlight box or trigger forward search
    act(() => {
      useWritingStore.getState().setActiveHighlightBox({
        page: 1,
        x: 72,
        y: 100,
        width: 400,
        height: 20,
      });
    });

    // Yellow highlight box should be present on page 1
    const highlightBox = await screen.findByTestId("synctex-highlight-box");
    expect(highlightBox).toBeInTheDocument();

    // Inverse search test: double-click on PDF page canvas container
    const previewPage1 = await screen.findByTestId("preview-page-1");
    await act(async () => {
      fireEvent.doubleClick(previewPage1, { clientX: 150, clientY: 200 });
    });

    expect(draftsApi.synctexInverse).toHaveBeenCalledWith("draft-456", 1, expect.any(Number), expect.any(Number));
  });

  it("6. AI Assistant Chat streams response and dynamically displays execution badges", async () => {
    vi.mocked(draftsApi.streamDraftChat).mockImplementation(async (_id, _prompt, callbacks) => {
      callbacks.onBadge?.("🔍 Tra cứu GraphRAG");
      callbacks.onBadge?.("⚙️ Biên dịch E2B");
      callbacks.onToken?.("Đang tối ưu cấu trúc bài báo...");
      callbacks.onComplete?.({
        main_tex: "\\documentclass{article}\n\\begin{document}\nPatched\n\\end{document}",
      });
    });

    renderWithRouter(<WritingWorkspace />);

    // Open assistant drawer via header toggle
    fireEvent.click(screen.getByTestId("writing-assistant-toggle-btn"));

    const promptInput = screen.getByPlaceholderText(/How can I help you|Ask a follow-up|Ask AI|Yêu cầu AI/i);
    fireEvent.change(promptInput, { target: { value: "Viết lại phần tóm tắt" } });

    const sendBtn = screen.getByTitle(/Send prompt|Gửi prompt/i);
    await act(async () => {
      fireEvent.click(sendBtn);
    });

    expect(draftsApi.streamDraftChat).toHaveBeenCalledWith(
      "draft-456",
      "Viết lại phần tóm tắt",
      expect.any(Object)
    );

    // Badges should be displayed
    await waitFor(() => {
      expect(screen.getByText("🔍 Tra cứu GraphRAG")).toBeInTheDocument();
      expect(screen.getByText("⚙️ Biên dịch E2B")).toBeInTheDocument();
      expect(screen.getByText("Đang tối ưu cấu trúc bài báo...")).toBeInTheDocument();
    });
  });

  it("7. Undo button [↩️ Hoàn tác] triggers undoDraft and restores editor content and bib content", async () => {
    vi.mocked(draftsApi.undoDraft).mockResolvedValue({
      ...mockDraft,
      content: "\\documentclass{article}\n% Restored original\n\\end{document}",
      bib_content: "@article{restored,\n  year={2025}\n}",
      version: 4,
    });

    renderWithRouter(<WritingWorkspace />);

    // Open assistant drawer via header toggle
    fireEvent.click(screen.getByTestId("writing-assistant-toggle-btn"));

    const undoBtn = screen.getByTestId("undo-draft-btn");
    expect(undoBtn).toBeInTheDocument();

    await act(async () => {
      fireEvent.click(undoBtn);
    });

    expect(draftsApi.undoDraft).toHaveBeenCalledWith("draft-456");

    await waitFor(() => {
      expect(useWritingStore.getState().editorContent).toContain("% Restored original");
      expect(useWritingStore.getState().editorBibContent).toContain("@article{restored");
    });
  });

  it("8. Minimalist header and tabs: removes <-, Files, v1 badge, and line counts from tabs", () => {
    renderWithRouter(<WritingWorkspace />);

    // Arrow back link and files button should not exist in header
    expect(screen.queryByTitle("Dashboard")).toBeNull();
    expect(screen.queryByTestId("toggle-file-tree-btn")).toBeNull();
    expect(screen.queryByText(/^v\d+$/)).toBeNull();

    // Line counts should not be in tabs
    expect(screen.queryByText(/\(\d+\s*dòng\)/)).toBeNull();
  });

  it("9. Supports closing tabs with X and unhiding sidebar when collapsed", async () => {
    renderWithRouter(<WritingWorkspace />);

    // references.bib tab has close button X
    const closeBibBtn = screen.getByTestId("close-tab-references.bib");
    expect(closeBibBtn).toBeInTheDocument();

    fireEvent.click(closeBibBtn);

    // Tab references.bib is now closed
    expect(screen.queryByTestId("editor-tab-bib")).toBeNull();

    // Collapse sidebar
    const collapseBtn = screen.getByTestId("sidebar-collapse-btn");
    fireEvent.click(collapseBtn);

    // Sidebar should be hidden
    expect(useWritingStore.getState().isFileTreeOpen).toBe(false);

    // Unhide button should appear on tab strip
    const unhideBtn = screen.getByTestId("unhide-sidebar-btn");
    expect(unhideBtn).toBeInTheDocument();

    // Click unhide button
    fireEvent.click(unhideBtn);
    expect(useWritingStore.getState().isFileTreeOpen).toBe(true);

    // Now clicking references.bib in sidebar re-opens it
    const sidebarBib = await screen.findByTestId("file-references-bib");
    fireEvent.click(sidebarBib);
    expect(screen.getByTestId("editor-tab-bib")).toBeInTheDocument();
  });

  it("10. Seamless workspace mode toggles: 4-mode Layout popover without mode-dual-ai", async () => {
    renderWithRouter(<WritingWorkspace />);

    // Default mode is dual-code (Editor + PDF)
    expect(screen.getByTestId("editor-tab-main")).toBeInTheDocument();
    expect(screen.getByTestId("recompile-dropdown-trigger")).toBeInTheDocument();
    expect(screen.queryByTestId("writing-assistant-drawer")).toBeNull();

    // Open layout popover and verify only the 4 concise modes are shown
    const layoutBtn = screen.getByTestId("header-layout-dropdown");
    fireEvent.click(layoutBtn);

    expect(screen.getByTestId("mode-dual-code")).toBeInTheDocument();
    expect(screen.getByTestId("mode-tri-pane")).toBeInTheDocument();
    expect(screen.getByTestId("mode-zen-code")).toBeInTheDocument();
    expect(screen.getByTestId("mode-zen-pdf")).toBeInTheDocument();
    expect(screen.queryByTestId("mode-dual-ai")).toBeNull();

    // Switch to 3-Pane (+ AI) (tri-pane: Code + PDF + AI Assistant)
    fireEvent.click(screen.getByTestId("mode-tri-pane"));

    expect(useWritingStore.getState().workspaceMode).toBe("tri-pane");
    expect(screen.getByTestId("editor-tab-main")).toBeInTheDocument();
    expect(screen.getByTestId("recompile-dropdown-trigger")).toBeInTheDocument();
    expect(screen.getByTestId("writing-assistant-drawer")).toBeInTheDocument();

    // Switch to Code Only (zen-code)
    fireEvent.click(screen.getByTestId("header-layout-dropdown"));
    fireEvent.click(screen.getByTestId("mode-zen-code"));

    expect(useWritingStore.getState().workspaceMode).toBe("zen-code");
    expect(screen.getByTestId("editor-tab-main")).toBeInTheDocument();
    expect(screen.queryByTestId("recompile-dropdown-trigger")).toBeNull();
    expect(screen.queryByTestId("writing-assistant-drawer")).toBeNull();

    // Switch to PDF Only (zen-pdf)
    fireEvent.click(screen.getByTestId("header-layout-dropdown"));
    fireEvent.click(screen.getByTestId("mode-zen-pdf"));

    expect(useWritingStore.getState().workspaceMode).toBe("zen-pdf");
    expect(screen.queryByTestId("editor-tab-main")).toBeNull();
    expect(screen.getByTestId("recompile-dropdown-trigger")).toBeInTheDocument();
    expect(screen.queryByTestId("writing-assistant-drawer")).toBeNull();

    // Switch back to Split (Code + PDF) (dual-code)
    fireEvent.click(screen.getByTestId("header-layout-dropdown"));
    fireEvent.click(screen.getByTestId("mode-dual-code"));

    expect(useWritingStore.getState().workspaceMode).toBe("dual-code");
    expect(screen.getByTestId("editor-tab-main")).toBeInTheDocument();
    expect(screen.getByTestId("recompile-dropdown-trigger")).toBeInTheDocument();
    expect(screen.queryByTestId("writing-assistant-drawer")).toBeNull();
  });

  it("11. Renders Overleaf-style repo folder hierarchy in sidebar and refreshes when assetsVersion bumps", async () => {
    vi.mocked(draftsApi.listAssets)
      .mockResolvedValueOnce({
        draft_id: "draft-456",
        items: [
          {
            id: "a1",
            draft_id: "draft-456",
            asset_type: "image",
            filename: "figures/pipeline_arch.png",
            file_size_bytes: 1024,
            created_at: "2026-10-25T10:00:00Z",
          },
        ],
        total: 1,
      })
      .mockResolvedValue({
        draft_id: "draft-456",
        items: [
          {
            id: "a1",
            draft_id: "draft-456",
            asset_type: "image",
            filename: "figures/pipeline_arch.png",
            file_size_bytes: 1024,
            created_at: "2026-10-25T10:00:00Z",
          },
          {
            id: "a2",
            draft_id: "draft-456",
            asset_type: "supplementary",
            filename: "sections/intro.tex",
            file_size_bytes: 512,
            created_at: "2026-10-25T10:01:00Z",
          },
        ],
        total: 2,
      });

    renderWithRouter(<WritingWorkspace />);

    expect(await screen.findByTestId("repo-folder-figures")).toBeInTheDocument();
    expect(await screen.findByText("pipeline_arch.png")).toBeInTheDocument();

    act(() => {
      (useWritingStore.getState() as any).bumpAssetsVersion();
    });

    expect(await screen.findByTestId("repo-folder-sections")).toBeInTheDocument();
    expect(await screen.findByText("intro.tex")).toBeInTheDocument();
  });

  it("12. Does not prefetch raw preview.pdf URL while blob loads and clears compile/load errors on Recompile", async () => {
    const { pdfjsLib } = await import("@/features/reader/lib/pdfjs-init");

    // 1. Simulate initial preview fetch failing and initial auto-compile failing, then succeeding on manual Recompile
    vi.mocked(draftsApi.getPreviewPdfBlob)
      .mockRejectedValueOnce(new Error("Chưa có bản xem trước PDF"))
      .mockResolvedValueOnce(new Blob(["%PDF-1.4"], { type: "application/pdf" }));
    vi.mocked(draftsApi.compileDraft)
      .mockResolvedValueOnce({
        draft_id: "draft-456",
        success: false,
        errors: [{ line: 5, column: 0, rule: "latex", message: "Undefined control sequence" }],
        logs: "Compile error",
        retries_attempted: 0,
      })
      .mockResolvedValueOnce({
        draft_id: "draft-456",
        success: true,
        errors: [],
        logs: "ok",
        retries_attempted: 0,
      });

    const urlCreateSpy = vi.fn(() => "blob:http://localhost/compiled-preview");
    const origCreate = URL.createObjectURL;
    URL.createObjectURL = urlCreateSpy as any;

    try {
      renderWithRouter(<WritingWorkspace />);

      // Must show real compile/load error and MUST NOT have fired pdfjs getDocument against raw /preview.pdf URL
      expect(
        await screen.findByText(/Lỗi biên dịch \(dòng 5\): Undefined control sequence/i)
      ).toBeInTheDocument();
      const calledRawPreview = vi
        .mocked(pdfjsLib.getDocument)
        .mock.calls.some((args) => String(args[0]).includes("/drafts/draft-456/preview.pdf"));
      expect(calledRawPreview).toBe(false);

      // Click Recompile -> error clears and PDF page renders with numPages = 2
      fireEvent.click(screen.getByTestId("recompile-btn"));
      expect(await screen.findByTestId("preview-page-1")).toBeInTheDocument();
      expect(screen.queryByText(/Lỗi biên dịch \(dòng 5\): Undefined control sequence/i)).toBeNull();
    } finally {
      URL.createObjectURL = origCreate;
    }
  });

  it("13. Renders framed rounded-xl cards with w-2 gutters and docks AI Assistant inline inside writing-panes-canvas on desktop", async () => {
    const origInnerWidth = window.innerWidth;
    Object.defineProperty(window, "innerWidth", {
      configurable: true,
      writable: true,
      value: 1600,
    });

    try {
      renderWithRouter(<WritingWorkspace />);

      const canvas = screen.getByTestId("writing-panes-canvas");
      expect(canvas).toBeInTheDocument();
      expect(canvas.className).toContain("bg-[#ebe6dd]");
      expect(canvas.className).toContain("dark:bg-[#0c0b0a]");
      expect(canvas.className).toContain("md:p-1.5");

      const sidebarCard = screen.getByTestId("sidebar-container");
      const editorCard = screen.getByTestId("editor-pane-card");
      const previewCard = screen.getByTestId("preview-pane-card");
      expect(canvas).toContainElement(sidebarCard);
      expect(canvas).toContainElement(editorCard);
      expect(canvas).toContainElement(previewCard);
      expect(sidebarCard.className).toContain("rounded-xl");
      expect(editorCard.className).toContain("rounded-xl");
      expect(previewCard.className).toContain("rounded-xl");

      const sidebarSplitter = screen.getByTestId("sidebar-resizable-splitter");
      const editorPreviewSplitter = screen.getByTestId("editor-preview-splitter");
      expect(sidebarSplitter.className).toContain("w-2");
      expect(editorPreviewSplitter.className).toContain("w-2");

      // Open AI Assistant and verify desktop inline docking inside writing-panes-canvas
      fireEvent.click(screen.getByTestId("writing-assistant-toggle-btn"));

      const drawer = screen.getByTestId("writing-assistant-drawer");
      const backdrop = screen.getByTestId("writing-assistant-backdrop");
      const assistantHandle = screen.getByTestId("assistant-resize-handle");

      expect(canvas).toContainElement(drawer);
      expect(canvas).toContainElement(assistantHandle);
      expect(drawer.className).toContain("md:relative");
      expect(drawer.className).toContain("md:rounded-xl");
      expect(drawer.className).toContain("fixed");
      expect(backdrop.className).toContain("md:hidden");
      expect(assistantHandle.className).toContain("w-2");

      // Verify assistant resize handle clamps width against [320, min(640, floor(containerWidth * 0.48))]
      vi.spyOn(canvas, "getBoundingClientRect").mockReturnValue({
        left: 0,
        right: 1200,
        top: 0,
        bottom: 800,
        width: 1200,
        height: 800,
        x: 0,
        y: 0,
        toJSON: () => ({}),
      });

      fireEvent.pointerDown(assistantHandle, { clientX: 780 });
      // Attempt huge width (1100px) -> clamped to floor(1200 * 0.48) = 576px
      fireEvent.pointerMove(window, { clientX: 100 });
      await waitFor(() => {
        expect(drawer).toHaveStyle({ width: "576px" });
      });
      // Attempt tiny width (100px) -> clamped to 320px floor
      fireEvent.pointerMove(window, { clientX: 1100 });
      await waitFor(() => {
        expect(drawer).toHaveStyle({ width: "320px" });
      });
      fireEvent.pointerUp(window);
      expect(drawer).toHaveStyle({ width: "320px" });
    } finally {
      Object.defineProperty(window, "innerWidth", {
        configurable: true,
        writable: true,
        value: origInnerWidth,
      });
    }
  });

  it("14. On medium desktop (1280px), opening AI Assistant auto-collapses Files and closing restores Files", () => {
    const origInnerWidth = window.innerWidth;
    Object.defineProperty(window, "innerWidth", {
      configurable: true,
      writable: true,
      value: 1280,
    });

    try {
      renderWithRouter(<WritingWorkspace />);

      expect(useWritingStore.getState().isFileTreeOpen).toBe(true);
      expect(screen.getByTestId("sidebar-container")).toBeInTheDocument();

      // Open AI Assistant -> Files auto-collapses
      fireEvent.click(screen.getByTestId("writing-assistant-toggle-btn"));
      expect(screen.getByTestId("writing-assistant-drawer")).toBeInTheDocument();
      expect(useWritingStore.getState().isFileTreeOpen).toBe(false);
      expect(screen.queryByTestId("sidebar-container")).toBeNull();

      // Close AI Assistant -> Files automatically restores
      fireEvent.click(screen.getByTestId("close-assistant-pane-btn"));
      expect(screen.queryByTestId("writing-assistant-drawer")).toBeNull();
      expect(useWritingStore.getState().isFileTreeOpen).toBe(true);
      expect(screen.getByTestId("sidebar-container")).toBeInTheDocument();
    } finally {
      Object.defineProperty(window, "innerWidth", {
        configurable: true,
        writable: true,
        value: origInnerWidth,
      });
    }
  });

  it("15. Respects manual File Tree re-open on 1280px and keeps all 4 panes open on wide desktop (1600px)", () => {
    const origInnerWidth = window.innerWidth;

    try {
      // Part 1: Medium desktop (1280px) manual re-open should not be overridden on assistant close
      Object.defineProperty(window, "innerWidth", {
        configurable: true,
        writable: true,
        value: 1280,
      });

      const { unmount } = renderWithRouter(<WritingWorkspace />);

      // Open AI Assistant -> auto-collapses Files
      fireEvent.click(screen.getByTestId("writing-assistant-toggle-btn"));
      expect(useWritingStore.getState().isFileTreeOpen).toBe(false);

      // User manually re-opens Files while AI Assistant is open
      fireEvent.click(screen.getByTestId("unhide-sidebar-btn"));
      expect(useWritingStore.getState().isFileTreeOpen).toBe(true);
      expect(screen.getByTestId("sidebar-container")).toBeInTheDocument();
      expect(screen.getByTestId("writing-assistant-drawer")).toBeInTheDocument();

      // Closing AI Assistant keeps Files open (does not override manual user state)
      fireEvent.click(screen.getByTestId("close-assistant-pane-btn"));
      expect(useWritingStore.getState().isFileTreeOpen).toBe(true);
      expect(screen.getByTestId("sidebar-container")).toBeInTheDocument();

      // Verify auto-collapse flag is cleared on manual re-open: manually collapsing afterwards stays closed on assistant close
      fireEvent.click(screen.getByTestId("writing-assistant-toggle-btn"));
      expect(useWritingStore.getState().isFileTreeOpen).toBe(false);
      fireEvent.click(screen.getByTestId("unhide-sidebar-btn"));
      expect(useWritingStore.getState().isFileTreeOpen).toBe(true);
      fireEvent.click(screen.getByTestId("sidebar-collapse-btn"));
      expect(useWritingStore.getState().isFileTreeOpen).toBe(false);
      fireEvent.click(screen.getByTestId("close-assistant-pane-btn"));
      expect(useWritingStore.getState().isFileTreeOpen).toBe(false);

      unmount();

      // Part 2: Wide desktop (1600px) keeps Files open so all 4 panes coexist
      act(() => {
        useWritingStore.getState().reset();
        useWritingStore.getState().setDraft(mockDraft);
      });
      Object.defineProperty(window, "innerWidth", {
        configurable: true,
        writable: true,
        value: 1600,
      });

      renderWithRouter(<WritingWorkspace />);
      expect(useWritingStore.getState().isFileTreeOpen).toBe(true);

      fireEvent.click(screen.getByTestId("writing-assistant-toggle-btn"));
      expect(useWritingStore.getState().isFileTreeOpen).toBe(true);
      expect(screen.getByTestId("sidebar-container")).toBeInTheDocument();
      expect(screen.getByTestId("editor-pane-card")).toBeInTheDocument();
      expect(screen.getByTestId("preview-pane-card")).toBeInTheDocument();
      expect(screen.getByTestId("writing-assistant-drawer")).toBeInTheDocument();
    } finally {
      Object.defineProperty(window, "innerWidth", {
        configurable: true,
        writable: true,
        value: origInnerWidth,
      });
    }
  });

  it("18. WritingPreviewPane toolbar keeps page counter and zoom controls single-line without wrapping or clipping", () => {
    renderWithRouter(<WritingWorkspace />);

    const controlsStrip = screen.getByTestId("preview-controls-strip");
    const pageNav = screen.getByTestId("preview-page-nav");
    const recompileTrigger = screen.getByTestId("recompile-dropdown-trigger");

    expect(controlsStrip.className).toContain("overflow-x-auto");
    expect(controlsStrip.className).toContain("min-w-0");
    expect(controlsStrip.contains(pageNav)).toBe(true);
    // Keep Recompile split dropdown outside overflow-x-auto so its popup menu is never clipped
    expect(controlsStrip.contains(recompileTrigger)).toBe(false);

    expect(pageNav.className).toContain("shrink-0");
    expect(pageNav.className).toContain("whitespace-nowrap");

    const pageCounter = pageNav.querySelector("span") as HTMLElement;
    expect(pageCounter.className).toContain("whitespace-nowrap");
  });

  it("19. Closes assistant drawer on mobile (<768px) when in tri-pane or dual-ai mode via toggle, backdrop, or close button", () => {
    const origInnerWidth = window.innerWidth;
    Object.defineProperty(window, "innerWidth", {
      configurable: true,
      writable: true,
      value: 375,
    });

    try {
      renderWithRouter(<WritingWorkspace />);

      // Switch to tri-pane on mobile viewport with mobileActiveTab also set to assistant
      act(() => {
        useWritingStore.getState().setWorkspaceMode("tri-pane");
        useWritingStore.getState().setMobileActiveTab("assistant");
      });
      expect(screen.getByTestId("writing-assistant-drawer")).toBeInTheDocument();

      // Clicking header Assistant toggle must close drawer and keep it closed
      fireEvent.click(screen.getByTestId("writing-assistant-toggle-btn"));
      expect(screen.queryByTestId("writing-assistant-drawer")).toBeNull();
      expect(useWritingStore.getState().workspaceMode).toBe("dual-code");
      expect(useWritingStore.getState().mobileActiveTab).toBe("editor");

      // Switch to dual-ai on mobile viewport and close via backdrop
      act(() => {
        useWritingStore.getState().setWorkspaceMode("dual-ai");
      });
      expect(screen.getByTestId("writing-assistant-drawer")).toBeInTheDocument();
      fireEvent.click(screen.getByTestId("writing-assistant-backdrop"));
      expect(screen.queryByTestId("writing-assistant-drawer")).toBeNull();
      expect(useWritingStore.getState().workspaceMode).toBe("dual-code");

      // Switch to dual-ai on mobile viewport and close via pane close button
      act(() => {
        useWritingStore.getState().setWorkspaceMode("dual-ai");
      });
      expect(screen.getByTestId("writing-assistant-drawer")).toBeInTheDocument();
      fireEvent.click(screen.getByTestId("close-assistant-pane-btn"));
      expect(screen.queryByTestId("writing-assistant-drawer")).toBeNull();
      expect(useWritingStore.getState().workspaceMode).toBe("dual-code");
    } finally {
      Object.defineProperty(window, "innerWidth", {
        configurable: true,
        writable: true,
        value: origInnerWidth,
      });
    }
  });
});
