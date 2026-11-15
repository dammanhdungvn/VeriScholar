import { render, screen, fireEvent, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { WritingWorkspace } from "../components/WritingWorkspace";
import { WritingSidebar } from "../components/WritingSidebar";
import { WritingEditorPane } from "../components/WritingEditorPane";
import { useWritingStore } from "../stores/useWritingStore";
import { draftsApi } from "../api/draftsApi";
import type { Draft, WorkspaceFileNode } from "../types";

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
    streamCoauthorChat: vi.fn(),
    listAssets: vi.fn(),
    createAsset: vi.fn(),
    getPreviewPdfBlob: vi.fn(),
    getPreviewPdfUrl: vi.fn((id: string) => `/api/v1/drafts/${id}/preview.pdf`),
    exportBundle: vi.fn(),
    assistDraft: vi.fn(),
    // Workspace File APIs
    listWorkspaceFiles: vi.fn(),
    getWorkspaceFileContent: vi.fn(),
    saveWorkspaceFileContent: vi.fn(),
    createWorkspaceFolder: vi.fn(),
    renameWorkspaceEntry: vi.fn(),
    deleteWorkspaceEntry: vi.fn(),
  },
}));

// Mock pdfjs-init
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

// Mock Canvas getContext in jsdom
HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue({
  setTransform: vi.fn(),
  scale: vi.fn(),
}) as any;

// Mock IntersectionObserver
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

const renderWithRouter = (ui: React.ReactElement) =>
  render(<MemoryRouter>{ui}</MemoryRouter>);

describe("Task 7: VS Code Multi-File Explorer & Multi-Tab Editor IDE", () => {
  const mockDraft: Draft = {
    id: "draft-ide-123",
    user_id: "user-123",
    title: "Multi-File Academic Paper",
    content: "\\documentclass{article}\n\\begin{document}\nMain text\n\\end{document}",
    bib_content: "@article{key,\n  title={Paper}\n}",
    format: "latex",
    version: 1,
    created_at: "2026-11-15T10:00:00Z",
    updated_at: "2026-11-15T10:00:00Z",
  };

  const sampleTree: WorkspaceFileNode[] = [
    {
      path: "main.tex",
      name: "main.tex",
      type: "file",
      size: 120,
      is_text: true,
      updated_at: "2026-11-15T10:00:00Z",
    },
    {
      path: "references.bib",
      name: "references.bib",
      type: "file",
      size: 80,
      is_text: true,
      updated_at: "2026-11-15T10:00:00Z",
    },
    {
      path: ".latexmkrc",
      name: ".latexmkrc",
      type: "file",
      size: 45,
      is_text: true,
      updated_at: "2026-11-15T10:00:00Z",
    },
    {
      path: "AGENTS.md",
      name: "AGENTS.md",
      type: "file",
      size: 210,
      is_text: true,
      updated_at: "2026-11-15T10:00:00Z",
    },
    {
      path: "chapters",
      name: "chapters",
      type: "directory",
      size: 0,
      is_text: false,
      updated_at: "2026-11-15T10:00:00Z",
      children: [
        {
          path: "chapters/intro.tex",
          name: "intro.tex",
          type: "file",
          size: 340,
          is_text: true,
          updated_at: "2026-11-15T10:00:00Z",
        },
      ],
    },
  ];

  beforeEach(() => {
    vi.clearAllMocks();
    useWritingStore.getState().reset();
    useWritingStore.getState().setDraft(mockDraft);

    vi.mocked(draftsApi.listWorkspaceFiles).mockResolvedValue(sampleTree);
    vi.mocked(draftsApi.getWorkspaceFileContent).mockImplementation(
      async (_id, path) => {
        if (path === "chapters/intro.tex") {
          return {
            path: "chapters/intro.tex",
            content: "\\section{Introduction}\nLine 2\nLine 3\nLine 4\nLine 5\nLine 6\nLine 7\nLine 8\nLine 9\nLine 10\nLine 11\nLine 12\nLine 13\nLine 14\nLine 15\nLine 16\nLine 17\nLine 18\nLine 19\nLine 20\nLine 21\nLine 22\nLine 23\nLine 24 citation target",
            total_lines: 24,
            size: 340,
          };
        }
        if (path === ".latexmkrc") {
          return {
            path: ".latexmkrc",
            content: "$pdf_mode = 1;\n$post_mode = 0;",
            total_lines: 2,
            size: 45,
          };
        }
        return {
          path,
          content: `Content of ${path}`,
          total_lines: 1,
          size: 20,
        };
      }
    );
    vi.mocked(draftsApi.listAssets).mockResolvedValue({
      draft_id: "draft-ide-123",
      items: [],
      total: 0,
    });
  });

  describe("1. WritingSidebar VS Code Tree & Actions", () => {
    it("renders recursive nested folders and files (chapters/ -> intro.tex, .latexmkrc, AGENTS.md)", async () => {
      useWritingStore.setState({ workspaceFiles: sampleTree });

      render(<WritingSidebar />);

      // main.tex and references.bib
      expect(screen.getByTestId("file-main-tex")).toBeInTheDocument();
      expect(screen.getByTestId("file-references-bib")).toBeInTheDocument();

      // Dotfile and Markdown
      expect(screen.getByText(".latexmkrc")).toBeInTheDocument();
      expect(screen.getByText("AGENTS.md")).toBeInTheDocument();

      // Folder chapters and nested intro.tex
      expect(screen.getByText("chapters")).toBeInTheDocument();
      expect(screen.getByText("intro.tex")).toBeInTheDocument();
    });

    it("toggles folder expand and collapse", async () => {
      useWritingStore.setState({ workspaceFiles: sampleTree });

      render(<WritingSidebar />);

      const folderBtn = screen.getByRole("button", { name: /chapters/i });
      expect(screen.getByText("intro.tex")).toBeInTheDocument();

      // Collapse folder
      fireEvent.click(folderBtn);
      expect(screen.queryByText("intro.tex")).not.toBeInTheDocument();

      // Expand folder
      fireEvent.click(folderBtn);
      expect(screen.getByText("intro.tex")).toBeInTheDocument();
    });

    it("supports '+ File' creating nested file chapters/method.tex", async () => {
      useWritingStore.setState({ workspaceFiles: sampleTree, activeDraftId: "draft-ide-123" });
      vi.mocked(draftsApi.saveWorkspaceFileContent).mockResolvedValue({
        path: "chapters/method.tex",
        content: "",
        total_lines: 0,
        version: 1,
      });

      render(<WritingSidebar />);

      const newFileBtn = screen.getByTestId("sidebar-new-file-btn");
      await act(async () => {
        fireEvent.click(newFileBtn);
      });

      const inlineInput = screen.getByTestId("explorer-inline-input");
      fireEvent.change(inlineInput, { target: { value: "chapters/method.tex" } });
      await act(async () => {
        fireEvent.keyDown(inlineInput, { key: "Enter" });
      });

      expect(draftsApi.saveWorkspaceFileContent).toHaveBeenCalledWith(
        "draft-ide-123",
        "chapters/method.tex",
        ""
      );
      // It should open the newly created file
      expect(useWritingStore.getState().openFiles).toContain("chapters/method.tex");
      expect(useWritingStore.getState().activeFile).toBe("chapters/method.tex");
    });

    it("supports '+ Folder' creating a directory appendix", async () => {
      useWritingStore.setState({ workspaceFiles: sampleTree, activeDraftId: "draft-ide-123" });
      vi.mocked(draftsApi.createWorkspaceFolder).mockResolvedValue({
        path: "appendix",
        name: "appendix",
        type: "directory",
        updated_at: new Date().toISOString(),
      });

      render(<WritingSidebar />);

      const newFolderBtn = screen.getByTestId("sidebar-new-folder-btn");
      await act(async () => {
        fireEvent.click(newFolderBtn);
      });

      const inlineInput = screen.getByTestId("explorer-inline-input");
      fireEvent.change(inlineInput, { target: { value: "appendix" } });
      await act(async () => {
        fireEvent.keyDown(inlineInput, { key: "Enter" });
      });

      expect(draftsApi.createWorkspaceFolder).toHaveBeenCalledWith(
        "draft-ide-123",
        "appendix"
      );
    });

    it("protects main.tex from rename and delete in UI", async () => {
      useWritingStore.setState({ workspaceFiles: sampleTree, activeDraftId: "draft-ide-123" });

      render(<WritingSidebar />);

      // main.tex should not have delete or rename buttons
      expect(screen.queryByTestId("delete-file-main-tex")).not.toBeInTheDocument();
      expect(screen.queryByTestId("rename-file-main-tex")).not.toBeInTheDocument();

      // chapters/intro.tex should have delete button
      expect(screen.getByTestId("delete-file-chapters-intro-tex")).toBeInTheDocument();
    });
  });

  describe("2. WritingEditorPane Multi-Tab Editing & Non-.tex Toolbar Behavior", () => {
    it("opens custom tabs, switches tabs preserving unsaved edits, and shows dirty indicator dot", async () => {
      useWritingStore.setState({
        activeDraftId: "draft-ide-123",
        openFiles: ["main.tex", "references.bib", "chapters/intro.tex", ".latexmkrc"],
        activeFile: "chapters/intro.tex",
        fileContents: {
          "main.tex": "Main doc content",
          "references.bib": "Bib content",
          "chapters/intro.tex": "Draft intro paragraph",
          ".latexmkrc": "$pdf_mode = 1;",
        },
        dirtyFiles: {
          "chapters/intro.tex": true,
        },
      });

      render(<WritingEditorPane />);

      // Tab bar should render all open tabs
      expect(screen.getByTestId("editor-tab-main")).toBeInTheDocument();
      expect(screen.getByTestId("editor-tab-bib")).toBeInTheDocument();
      expect(screen.getByTestId("editor-tab-chapters-intro-tex")).toBeInTheDocument();
      expect(screen.getByTestId("editor-tab--latexmkrc")).toBeInTheDocument();

      // intro.tex should display dirty dot indicator
      expect(screen.getByTestId("tab-dirty-chapters-intro-tex")).toBeInTheDocument();

      // Textarea content matches chapters/intro.tex
      const textarea = screen.getByTestId("writing-editor-textarea") as HTMLTextAreaElement;
      expect(textarea.value).toBe("Draft intro paragraph");

      // Switch to .latexmkrc
      fireEvent.click(screen.getByTestId("editor-tab--latexmkrc"));
      expect(useWritingStore.getState().activeFile).toBe(".latexmkrc");
      expect(textarea.value).toBe("$pdf_mode = 1;");
    });

    it("hides LaTeX-only formatting buttons on non-.tex files cleanly while keeping line numbers active", async () => {
      useWritingStore.setState({
        activeDraftId: "draft-ide-123",
        openFiles: ["main.tex", ".latexmkrc"],
        activeFile: "main.tex",
        fileContents: {
          "main.tex": "Line 1\nLine 2",
          ".latexmkrc": "config line 1\nconfig line 2",
        },
      });

      const { rerender } = render(<WritingEditorPane />);

      // On main.tex: Bold button is present
      expect(screen.getByTestId("format-bold-btn")).toBeInTheDocument();

      // Switch to .latexmkrc
      act(() => {
        useWritingStore.getState().setActiveFile(".latexmkrc");
      });
      rerender(<WritingEditorPane />);

      // On .latexmkrc: Bold button is hidden
      expect(screen.queryByTestId("format-bold-btn")).not.toBeInTheDocument();

      // Line numbers gutter is still rendered
      expect(screen.getByText("1")).toBeInTheDocument();
      expect(screen.getByText("2")).toBeInTheDocument();
      expect(screen.getByTestId("writing-editor-textarea")).toBeInTheDocument();
    });

    it("displays 'Updated on disk — Reload / Keep mine' banner when diskModifiedFiles[activeFile] is true", async () => {
      useWritingStore.setState({
        activeDraftId: "draft-ide-123",
        openFiles: ["main.tex", "chapters/intro.tex"],
        activeFile: "chapters/intro.tex",
        fileContents: {
          "chapters/intro.tex": "My unsaved local edits",
        },
        dirtyFiles: {
          "chapters/intro.tex": true,
        },
        diskModifiedFiles: {
          "chapters/intro.tex": true,
        },
      });

      render(<WritingEditorPane />);

      // Banner is rendered
      expect(screen.getByTestId("disk-modified-banner")).toBeInTheDocument();
      expect(screen.getByText(/Updated on disk — Reload \/ Keep mine/i)).toBeInTheDocument();

      // Click "Keep mine"
      const keepBtn = screen.getByTestId("keep-mine-file-btn");
      fireEvent.click(keepBtn);

      expect(useWritingStore.getState().diskModifiedFiles["chapters/intro.tex"]).toBeFalsy();
      expect(useWritingStore.getState().fileContents["chapters/intro.tex"]).toBe("My unsaved local edits");
    });

    it("Reload button loads fresh disk content and clears dirty + diskModified flags", async () => {
      useWritingStore.setState({
        activeDraftId: "draft-ide-123",
        openFiles: ["main.tex", "chapters/intro.tex"],
        activeFile: "chapters/intro.tex",
        fileContents: {
          "chapters/intro.tex": "My unsaved local edits",
        },
        dirtyFiles: {
          "chapters/intro.tex": true,
        },
        diskModifiedFiles: {
          "chapters/intro.tex": true,
        },
      });

      vi.mocked(draftsApi.getWorkspaceFileContent).mockResolvedValueOnce({
        path: "chapters/intro.tex",
        content: "Fresh disk content from agent",
        total_lines: 1,
        size: 29,
      });

      render(<WritingEditorPane />);

      const reloadBtn = screen.getByTestId("reload-disk-file-btn");
      await act(async () => {
        fireEvent.click(reloadBtn);
      });

      expect(draftsApi.getWorkspaceFileContent).toHaveBeenCalledWith(
        "draft-ide-123",
        "chapters/intro.tex"
      );
      expect(useWritingStore.getState().fileContents["chapters/intro.tex"]).toBe("Fresh disk content from agent");
      expect(useWritingStore.getState().dirtyFiles["chapters/intro.tex"]).toBeFalsy();
      expect(useWritingStore.getState().diskModifiedFiles["chapters/intro.tex"]).toBeFalsy();
    });
  });

  describe("3. Timeline Citation Jump with Nonce", () => {
    it("openWorkspaceFile triggers pendingScrollTarget with incrementing nonce and focuses line", async () => {
      useWritingStore.setState({
        activeDraftId: "draft-ide-123",
        openFiles: ["main.tex"],
        activeFile: "main.tex",
        fileContents: {
          "main.tex": "Line 1\nLine 2",
        },
      });

      // Jump 1
      await act(async () => {
        await useWritingStore.getState().openWorkspaceFile("chapters/intro.tex", 24);
      });

      const target1 = useWritingStore.getState().pendingScrollTarget;
      expect(useWritingStore.getState().activeFile).toBe("chapters/intro.tex");
      expect(useWritingStore.getState().openFiles).toContain("chapters/intro.tex");
      expect(target1?.nonce).toBeDefined();

      // Repeated jump with same line generates distinct nonce
      await act(async () => {
        await useWritingStore.getState().openWorkspaceFile("chapters/intro.tex", 24);
      });
      const target2 = useWritingStore.getState().pendingScrollTarget;

      expect(target2?.nonce).toBeDefined();
      expect(target2!.nonce).toBeGreaterThan(target1!.nonce);

      // Now when WritingEditorPane mounts, it executes jump and clears pendingScrollTarget
      render(<WritingEditorPane />);
      expect(useWritingStore.getState().pendingScrollTarget).toBeNull();
    });
  });

  describe("4. applyWorkspaceSync Behavior", () => {
    it("automatically reloads clean open tabs and closes deleted tabs", async () => {
      useWritingStore.setState({
        activeDraftId: "draft-ide-123",
        openFiles: ["main.tex", "chapters/intro.tex", "old_draft.tex"],
        activeFile: "chapters/intro.tex",
        fileContents: {
          "chapters/intro.tex": "Old clean content",
          "old_draft.tex": "Will be deleted",
        },
        dirtyFiles: {
          "chapters/intro.tex": false,
        },
      });

      vi.mocked(draftsApi.getWorkspaceFileContent).mockResolvedValueOnce({
        path: "chapters/intro.tex",
        content: "Auto-synced content from AI tool",
        total_lines: 1,
        size: 32,
      });

      await act(async () => {
        await useWritingStore.getState().applyWorkspaceSync("draft-ide-123", {
          updated_files: ["chapters/intro.tex"],
          deleted_files: ["old_draft.tex"],
        });
      });

      // Updated file reloaded automatically because it was clean
      expect(useWritingStore.getState().fileContents["chapters/intro.tex"]).toBe("Auto-synced content from AI tool");
      expect(useWritingStore.getState().diskModifiedFiles["chapters/intro.tex"]).toBeFalsy();

      // Deleted file removed from open tabs
      expect(useWritingStore.getState().openFiles).not.toContain("old_draft.tex");
    });

    it("marks diskModifiedFiles = true instead of overwriting when tab has unsaved edits", async () => {
      useWritingStore.setState({
        activeDraftId: "draft-ide-123",
        openFiles: ["main.tex", "chapters/intro.tex"],
        activeFile: "chapters/intro.tex",
        fileContents: {
          "chapters/intro.tex": "User is actively typing here",
        },
        dirtyFiles: {
          "chapters/intro.tex": true,
        },
      });

      await act(async () => {
        await useWritingStore.getState().applyWorkspaceSync("draft-ide-123", {
          updated_files: ["chapters/intro.tex"],
        });
      });

      // User's unsaved edits are preserved
      expect(useWritingStore.getState().fileContents["chapters/intro.tex"]).toBe("User is actively typing here");
      // Marked as disk modified
      expect(useWritingStore.getState().diskModifiedFiles["chapters/intro.tex"]).toBe(true);
    });
  });

  describe("5. Constraint Check: No Interactive Terminal Panel", () => {
    it("confirms NO interactive terminal or shell input panel is rendered anywhere in WritingWorkspace", async () => {
      useWritingStore.setState({
        activeDraftId: "draft-ide-123",
        workspaceFiles: sampleTree,
      });

      renderWithRouter(<WritingWorkspace />);

      // Assert no terminal elements
      expect(screen.queryByTestId("interactive-terminal")).not.toBeInTheDocument();
      expect(screen.queryByTestId("shell-terminal-panel")).not.toBeInTheDocument();
      expect(screen.queryByTestId("xterm-container")).not.toBeInTheDocument();
      expect(screen.queryByRole("textbox", { name: /terminal|bash|shell/i })).not.toBeInTheDocument();
    });
  });

  describe("6. Fix Round 1 Regressions", () => {
    it("deleting a dirty file purges dirtyFiles and fileContents so save does NOT recreate it", async () => {
      useWritingStore.setState({
        activeDraftId: "draft-ide-123",
        openFiles: ["main.tex", "chapters/temp.tex"],
        activeFile: "chapters/temp.tex",
        workspaceFiles: [
          ...sampleTree,
          {
            path: "chapters/temp.tex",
            name: "temp.tex",
            type: "file",
            size: 50,
            is_text: true,
            updated_at: "2026-11-15T10:00:00Z",
          },
        ],
        fileContents: {
          "main.tex": "Main doc",
          "references.bib": "Bib doc",
          "chapters/temp.tex": "Temp content to be deleted",
        },
        dirtyFiles: {
          "chapters/temp.tex": true,
        },
        isDirty: true,
      });

      vi.mocked(draftsApi.deleteWorkspaceEntry).mockResolvedValue(undefined);
      vi.spyOn(window, "confirm").mockReturnValue(true);

      render(<WritingSidebar />);

      const deleteBtn = screen.getByTestId("delete-file-chapters-temp-tex");
      await act(async () => {
        fireEvent.click(deleteBtn);
      });

      const confirmBtn = screen.getByTestId("delete-modal-confirm-btn");
      await act(async () => {
        fireEvent.click(confirmBtn);
      });

      expect(draftsApi.deleteWorkspaceEntry).toHaveBeenCalledWith("draft-ide-123", "chapters/temp.tex");

      const state = useWritingStore.getState();
      expect(state.fileContents["chapters/temp.tex"]).toBeUndefined();
      expect(state.dirtyFiles["chapters/temp.tex"]).toBeFalsy();
      expect(state.openFiles).not.toContain("chapters/temp.tex");
      expect(state.isDirty).toBe(false);
    });

    it("renaming a dirty file migrates dirtyFiles and fileContents to newPath without resurrecting oldPath", async () => {
      useWritingStore.setState({
        activeDraftId: "draft-ide-123",
        openFiles: ["main.tex", "chapters/old.tex"],
        activeFile: "chapters/old.tex",
        workspaceFiles: [
          ...sampleTree,
          {
            path: "chapters/old.tex",
            name: "old.tex",
            type: "file",
            size: 50,
            is_text: true,
            updated_at: "2026-11-15T10:00:00Z",
          },
        ],
        fileContents: {
          "main.tex": "Main doc",
          "references.bib": "Bib doc",
          "chapters/old.tex": "Unsaved edits in old.tex",
        },
        dirtyFiles: {
          "chapters/old.tex": true,
        },
        isDirty: true,
      });

      vi.mocked(draftsApi.renameWorkspaceEntry).mockResolvedValue({
        path: "chapters/new.tex",
        name: "new.tex",
        type: "file",
        updated_at: new Date().toISOString(),
      });
      vi.spyOn(window, "prompt").mockReturnValue("chapters/new.tex");

      render(<WritingSidebar />);

      const renameBtn = screen.getByTestId("rename-file-chapters-old-tex");
      await act(async () => {
        fireEvent.click(renameBtn);
      });

      const inlineInput = screen.getByTestId("explorer-inline-input");
      fireEvent.change(inlineInput, { target: { value: "chapters/new.tex" } });
      await act(async () => {
        fireEvent.keyDown(inlineInput, { key: "Enter" });
      });

      expect(draftsApi.renameWorkspaceEntry).toHaveBeenCalledWith(
        "draft-ide-123",
        "chapters/old.tex",
        "chapters/new.tex"
      );

      const state = useWritingStore.getState();
      expect(state.fileContents["chapters/old.tex"]).toBeUndefined();
      expect(state.dirtyFiles["chapters/old.tex"]).toBeFalsy();
      expect(state.openFiles).not.toContain("chapters/old.tex");
      expect(state.fileContents["chapters/new.tex"]).toBe("Unsaved edits in old.tex");
      expect(state.dirtyFiles["chapters/new.tex"]).toBe(true);
      expect(state.openFiles).toContain("chapters/new.tex");
    });

    it("setDraft with a new draft.id clears cached fileContents, dirtyFiles, and diskModifiedFiles from previous draft", () => {
      useWritingStore.setState({
        activeDraftId: "draft-ide-123",
        openFiles: ["main.tex", "references.bib", "chapters/intro.tex"],
        activeFile: "chapters/intro.tex",
        fileContents: {
          "main.tex": "Doc 1",
          "references.bib": "Bib 1",
          "chapters/intro.tex": "Intro 1 from draft 1",
        },
        dirtyFiles: {
          "chapters/intro.tex": true,
        },
        diskModifiedFiles: {
          "chapters/intro.tex": true,
        },
        isDirty: true,
      });

      const nextDraft: Draft = {
        id: "draft-new-999",
        user_id: "user-123",
        title: "Brand New Draft",
        content: "\\documentclass{article}\n\\begin{document}\nNew Draft Content\n\\end{document}",
        bib_content: "@article{new,\n  title={New}\n}",
        format: "latex",
        version: 1,
        created_at: "2026-11-15T12:00:00Z",
        updated_at: "2026-11-15T12:00:00Z",
      };

      act(() => {
        useWritingStore.getState().setDraft(nextDraft);
      });

      const state = useWritingStore.getState();
      expect(state.activeDraftId).toBe("draft-new-999");
      expect(state.fileContents["chapters/intro.tex"]).toBeUndefined();
      expect(state.dirtyFiles["chapters/intro.tex"]).toBeFalsy();
      expect(state.diskModifiedFiles["chapters/intro.tex"]).toBeFalsy();
      expect(state.openFiles).toEqual(["main.tex", "references.bib"]);
      expect(state.activeFile).toBe("main.tex");
      expect(state.isDirty).toBe(false);
    });

    it("applyWorkspaceSync invalidates cached content of closed clean files", async () => {
      useWritingStore.setState({
        activeDraftId: "draft-ide-123",
        openFiles: ["main.tex"],
        activeFile: "main.tex",
        fileContents: {
          "main.tex": "Main doc",
          "references.bib": "Bib doc",
          "chapters/closed.tex": "Stale cached content",
        },
        dirtyFiles: {
          "chapters/closed.tex": false,
        },
      });

      await act(async () => {
        await useWritingStore.getState().applyWorkspaceSync("draft-ide-123", {
          updated_files: ["chapters/closed.tex"],
        });
      });

      const state = useWritingStore.getState();
      expect(state.fileContents["chapters/closed.tex"]).toBeUndefined();
    });

    it("openWorkspaceFile with line on uncached file waits for async fetch before clearing pendingScrollTarget", async () => {
      let resolveFetch: (val: any) => void;
      const fetchPromise = new Promise((resolve) => {
        resolveFetch = resolve;
      });

      vi.mocked(draftsApi.getWorkspaceFileContent).mockImplementation(async (_id, path) => {
        if (path === "chapters/slow.tex") {
          return fetchPromise as any;
        }
        return { path, content: "ok", total_lines: 1, size: 2 };
      });

      useWritingStore.setState({
        activeDraftId: "draft-ide-123",
        openFiles: ["main.tex"],
        activeFile: "main.tex",
        fileContents: {
          "main.tex": "Line 1\nLine 2",
        },
        pendingScrollTarget: null,
      });

      render(<WritingEditorPane />);

      let openPromise: Promise<void>;
      act(() => {
        openPromise = useWritingStore.getState().openWorkspaceFile("chapters/slow.tex", 24);
      });

      expect(useWritingStore.getState().pendingScrollTarget).not.toBeNull();
      expect(useWritingStore.getState().pendingScrollTarget?.line).toBe(24);

      await act(async () => {
        resolveFetch!({
          path: "chapters/slow.tex",
          content: "Line 1\nLine 2\nLine 3\nLine 4\nLine 5\nLine 6\nLine 7\nLine 8\nLine 9\nLine 10\nLine 11\nLine 12\nLine 13\nLine 14\nLine 15\nLine 16\nLine 17\nLine 18\nLine 19\nLine 20\nLine 21\nLine 22\nLine 23\nLine 24 target",
          total_lines: 24,
          size: 200,
        });
        await openPromise!;
      });

      expect(useWritingStore.getState().fileContents["chapters/slow.tex"]).toBeDefined();
      expect(useWritingStore.getState().pendingScrollTarget).toBeNull();
    });

    it("saving when only custom workspace file is dirty does NOT call updateDraft", async () => {
      useWritingStore.setState({
        activeDraftId: "draft-ide-123",
        draft: mockDraft,
        editorTitle: mockDraft.title,
        editorContent: mockDraft.content,
        editorBibContent: mockDraft.bib_content || "",
        openFiles: ["main.tex", "chapters/intro.tex"],
        activeFile: "chapters/intro.tex",
        fileContents: {
          "main.tex": mockDraft.content,
          "references.bib": mockDraft.bib_content || "",
          "chapters/intro.tex": "Edited intro only",
        },
        dirtyFiles: {
          "chapters/intro.tex": true,
        },
        isDirty: true,
      });

      vi.mocked(draftsApi.saveWorkspaceFileContent).mockResolvedValue({
        path: "chapters/intro.tex",
        content: "Edited intro only",
        total_lines: 1,
        version: 1,
      });

      renderWithRouter(<WritingWorkspace />);

      const saveBtn = screen.getByTestId("save-draft-btn");
      await act(async () => {
        fireEvent.click(saveBtn);
      });

      expect(draftsApi.saveWorkspaceFileContent).toHaveBeenCalledWith(
        "draft-ide-123",
        "chapters/intro.tex",
        "Edited intro only"
      );

      expect(draftsApi.updateDraft).not.toHaveBeenCalled();
      expect(useWritingStore.getState().isDirty).toBe(false);
    });

    it("handleAddNewFile saves new file to disk before openWorkspaceFile to prevent 404 GET", async () => {
      useWritingStore.setState({
        draft: mockDraft,
        activeDraftId: mockDraft.id,
        workspaceFiles: sampleTree,
        openFiles: ["main.tex"],
        activeFile: "main.tex",
        fileContents: {
          "main.tex": mockDraft.content,
        },
        dirtyFiles: {},
        isDirty: false,
      });

      const callOrder: string[] = [];
      vi.mocked(draftsApi.saveWorkspaceFileContent).mockImplementation(async () => {
        callOrder.push("saveWorkspaceFileContent");
        return { path: "chapters/new_file.tex", content: "", total_lines: 0, version: 1 };
      });
      vi.mocked(draftsApi.getWorkspaceFileContent).mockImplementation(async () => {
        callOrder.push("getWorkspaceFileContent");
        return { path: "chapters/new_file.tex", content: "", total_lines: 0, version: 1 };
      });
      vi.mocked(draftsApi.listWorkspaceFiles).mockImplementation(async () => {
        callOrder.push("listWorkspaceFiles");
        return [];
      });

      renderWithRouter(<WritingSidebar />);

      const newFileBtn = screen.getByTestId("sidebar-new-file-btn");
      await act(async () => {
        fireEvent.click(newFileBtn);
      });

      const inlineInput = screen.getByTestId("explorer-inline-input");
      fireEvent.change(inlineInput, { target: { value: "chapters/new_file.tex" } });
      await act(async () => {
        fireEvent.keyDown(inlineInput, { key: "Enter" });
      });

      expect(draftsApi.saveWorkspaceFileContent).toHaveBeenCalledWith(
        "draft-ide-123",
        "chapters/new_file.tex",
        ""
      );
      expect(callOrder[0]).toBe("saveWorkspaceFileContent");
      expect(useWritingStore.getState().openFiles).toContain("chapters/new_file.tex");
      expect(useWritingStore.getState().activeFile).toBe("chapters/new_file.tex");
    });

    it("handleSave preserves mid-flight typing to custom files without wiping dirtyFiles and keeps isSaving true until settled", async () => {
      useWritingStore.setState({
        draft: mockDraft,
        activeDraftId: mockDraft.id,
        openFiles: ["main.tex", "chapters/intro.tex"],
        activeFile: "chapters/intro.tex",
        fileContents: {
          "main.tex": mockDraft.content,
          "references.bib": mockDraft.bib_content || "",
          "chapters/intro.tex": "Initial Content",
        },
        dirtyFiles: {
          "chapters/intro.tex": true,
        },
        isDirty: true,
      });

      let resolveSave: (value: any) => void;
      const savePromise = new Promise((resolve) => {
        resolveSave = resolve;
      });

      vi.mocked(draftsApi.saveWorkspaceFileContent).mockImplementation(async () => {
        return savePromise as any;
      });

      renderWithRouter(<WritingWorkspace />);

      const saveBtn = screen.getByTestId("save-draft-btn");
      let saveClickPromise: Promise<boolean>;
      act(() => {
        saveClickPromise = Promise.resolve(fireEvent.click(saveBtn));
      });

      // Verify isSaving is true while custom save is in flight
      expect(useWritingStore.getState().isSaving).toBe(true);

      // Concurrent typing happens during save!
      act(() => {
        useWritingStore.getState().setWorkspaceFileContent(
          "chapters/intro.tex",
          "Initial Content with mid-flight typing"
        );
      });

      // Now resolve the async save
      await act(async () => {
        resolveSave!({
          path: "chapters/intro.tex",
          content: "Initial Content",
          total_lines: 1,
          version: 1,
        });
        await saveClickPromise!;
      });

      // isSaving has completed
      expect(useWritingStore.getState().isSaving).toBe(false);

      // Mid-flight edit MUST be preserved as dirty!
      const state = useWritingStore.getState();
      expect(state.fileContents["chapters/intro.tex"]).toBe(
        "Initial Content with mid-flight typing"
      );
      expect(state.dirtyFiles["chapters/intro.tex"]).toBe(true);
      expect(state.isDirty).toBe(true);
    });

  });
});
