import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { WritingSidebar } from "../components/WritingSidebar";
import { WritingEditorPane } from "../components/WritingEditorPane";
import { useWritingStore } from "../stores/useWritingStore";
import { draftsApi } from "../api/draftsApi";
import type { WorkspaceFileNode } from "../types";

vi.mock("../api/draftsApi", () => ({
  draftsApi: {
    listAssets: vi.fn().mockResolvedValue({ items: [], total: 0 }),
    listWorkspaceFiles: vi.fn(),
    getWorkspaceFileContent: vi.fn(),
    getWorkspaceRawBlob: vi.fn(),
    saveWorkspaceFileContent: vi.fn(),
    createWorkspaceFolder: vi.fn(),
    renameWorkspaceEntry: vi.fn(),
    deleteWorkspaceEntry: vi.fn(),
    copyWorkspaceEntry: vi.fn(),
    uploadWorkspaceFile: vi.fn(),
  },
}));

describe("WritingSidebarIdeUx", () => {
  const sampleWorkspaceFiles: WorkspaceFileNode[] = [
    {
      path: "main.tex",
      name: "main.tex",
      type: "file",
      size: 100,
      is_text: true,
    },
    {
      path: "references.bib",
      name: "references.bib",
      type: "file",
      size: 50,
      is_text: true,
    },
    {
      path: "chapters",
      name: "chapters",
      type: "directory",
      children: [
        {
          path: "chapters/intro.tex",
          name: "intro.tex",
          type: "file",
          size: 200,
          is_text: true,
        },
        {
          path: "chapters/sub",
          name: "sub",
          type: "directory",
          children: [],
        },
      ],
    },
    {
      path: "docs",
      name: "docs",
      type: "directory",
      children: [],
    },
    {
      path: "figures",
      name: "figures",
      type: "directory",
      children: [
        {
          path: "figures/diagram.png",
          name: "diagram.png",
          type: "file",
          size: 1024,
          is_text: false,
        },
      ],
    },
    {
      path: "backup",
      name: "backup",
      type: "directory",
      children: [
        {
          path: "backup/model.bin",
          name: "model.bin",
          type: "file",
          size: 2048,
          is_text: false,
        },
      ],
    },
  ];

  beforeEach(() => {
    vi.clearAllMocks();
    useWritingStore.getState().reset();
    useWritingStore.setState({
      activeDraftId: "draft-ide-123",
      workspaceFiles: sampleWorkspaceFiles,
      activeSidebarTab: "files",
      isFileTreeOpen: true,
    });
  });

  it("1. right-clicking chapters/intro.tex opens English context menu with all actions", async () => {
    render(<WritingSidebar />);

    const introFile = screen.getByTestId("file-chapters-intro-tex");
    expect(introFile).toBeInTheDocument();

    fireEvent.contextMenu(introFile, { clientX: 200, clientY: 300 });

    const menu = await screen.findByTestId("explorer-context-menu");
    expect(menu).toBeInTheDocument();

    expect(screen.getByTestId("ctx-menu-open")).toHaveTextContent("Open");
    expect(screen.getByTestId("ctx-menu-add-to-chat")).toHaveTextContent("Add to Chat");
    expect(screen.getByTestId("ctx-menu-new-file")).toHaveTextContent("New File...");
    expect(screen.getByTestId("ctx-menu-new-folder")).toHaveTextContent("New Folder...");
    expect(screen.getByTestId("ctx-menu-cut")).toHaveTextContent("Cut");
    expect(screen.getByTestId("ctx-menu-copy")).toHaveTextContent("Copy");
    expect(screen.getByTestId("ctx-menu-move-to")).toHaveTextContent("Move to...");
    expect(screen.getByTestId("ctx-menu-copy-path")).toHaveTextContent("Copy Relative Path");
    expect(screen.getByTestId("ctx-menu-rename")).toHaveTextContent("Rename");
    expect(screen.getByTestId("ctx-menu-delete")).toHaveTextContent("Delete");
  });

  it("2. right-clicking main.tex disables or hides Delete to protect root paper", async () => {
    render(<WritingSidebar />);

    const mainFile = screen.getByTestId("file-main-tex");
    fireEvent.contextMenu(mainFile, { clientX: 100, clientY: 100 });

    const menu = await screen.findByTestId("explorer-context-menu");
    expect(menu).toBeInTheDocument();

    const deleteBtn = screen.queryByTestId("ctx-menu-delete");
    if (deleteBtn) {
      expect(deleteBtn).toBeDisabled();
    } else {
      expect(deleteBtn).toBeNull();
    }
  });

  it("3. clicking New File... opens inline input (never window.prompt) and commits on Enter", async () => {
    const promptSpy = vi.spyOn(window, "prompt");
    vi.mocked(draftsApi.saveWorkspaceFileContent).mockResolvedValueOnce({
      path: "chapters/method.tex",
      content: "",
      total_lines: 0,
    });

    render(<WritingSidebar />);

    const introFile = screen.getByTestId("file-chapters-intro-tex");
    fireEvent.contextMenu(introFile, { clientX: 200, clientY: 200 });

    const newFileMenuItem = await screen.findByTestId("ctx-menu-new-file");
    fireEvent.click(newFileMenuItem);

    expect(promptSpy).not.toHaveBeenCalled();

    const inlineInput = await screen.findByTestId("explorer-inline-input");
    expect(inlineInput).toBeInTheDocument();

    fireEvent.change(inlineInput, { target: { value: "method.tex" } });
    fireEvent.keyDown(inlineInput, { key: "Enter" });

    await waitFor(() => {
      expect(draftsApi.saveWorkspaceFileContent).toHaveBeenCalledWith(
        "draft-ide-123",
        "chapters/method.tex",
        ""
      );
    });

    promptSpy.mockRestore();
  });

  it("4. pressing Escape in inline input cancels without saving", async () => {
    render(<WritingSidebar />);

    const introFile = screen.getByTestId("file-chapters-intro-tex");
    fireEvent.contextMenu(introFile, { clientX: 200, clientY: 200 });

    const newFileMenuItem = await screen.findByTestId("ctx-menu-new-file");
    fireEvent.click(newFileMenuItem);

    const inlineInput = await screen.findByTestId("explorer-inline-input");
    fireEvent.change(inlineInput, { target: { value: "abandoned.tex" } });
    fireEvent.keyDown(inlineInput, { key: "Escape" });

    expect(screen.queryByTestId("explorer-inline-input")).toBeNull();
    expect(draftsApi.saveWorkspaceFileContent).not.toHaveBeenCalled();
  });

  it("5. clicking New Folder... renders inline input and calls createWorkspaceFolder", async () => {
    const promptSpy = vi.spyOn(window, "prompt");
    vi.mocked(draftsApi.createWorkspaceFolder).mockResolvedValueOnce({
      path: "appendix",
      name: "appendix",
      type: "directory",
    });

    render(<WritingSidebar />);

    const newFolderToolbarBtn = screen.getByTestId("sidebar-new-folder-btn");
    fireEvent.click(newFolderToolbarBtn);

    expect(promptSpy).not.toHaveBeenCalled();

    const inlineInput = await screen.findByTestId("explorer-inline-input");
    fireEvent.change(inlineInput, { target: { value: "appendix" } });
    fireEvent.keyDown(inlineInput, { key: "Enter" });

    await waitFor(() => {
      expect(draftsApi.createWorkspaceFolder).toHaveBeenCalledWith(
        "draft-ide-123",
        "appendix"
      );
    });

    promptSpy.mockRestore();
  });

  it("6. Rename context menu opens inline input and calls renameWorkspaceEntry", async () => {
    const promptSpy = vi.spyOn(window, "prompt");
    vi.mocked(draftsApi.renameWorkspaceEntry).mockResolvedValueOnce({
      path: "chapters/introduction.tex",
      name: "introduction.tex",
      type: "file",
    });

    render(<WritingSidebar />);

    const introFile = screen.getByTestId("file-chapters-intro-tex");
    fireEvent.contextMenu(introFile, { clientX: 200, clientY: 200 });

    const renameMenuItem = await screen.findByTestId("ctx-menu-rename");
    fireEvent.click(renameMenuItem);

    expect(promptSpy).not.toHaveBeenCalled();

    const inlineInput = await screen.findByTestId("explorer-inline-input");
    expect(inlineInput).toHaveValue("intro.tex");

    fireEvent.change(inlineInput, { target: { value: "introduction.tex" } });
    fireEvent.keyDown(inlineInput, { key: "Enter" });

    await waitFor(() => {
      expect(draftsApi.renameWorkspaceEntry).toHaveBeenCalledWith(
        "draft-ide-123",
        "chapters/intro.tex",
        "chapters/introduction.tex"
      );
    });

    promptSpy.mockRestore();
  });

  it("7. Delete action opens confirmation modal (never window.confirm) and calls deleteWorkspaceEntry on confirm", async () => {
    const confirmSpy = vi.spyOn(window, "confirm");
    vi.mocked(draftsApi.deleteWorkspaceEntry).mockResolvedValueOnce(undefined);

    render(<WritingSidebar />);

    const introFile = screen.getByTestId("file-chapters-intro-tex");
    fireEvent.contextMenu(introFile, { clientX: 200, clientY: 200 });

    const deleteMenuItem = await screen.findByTestId("ctx-menu-delete");
    fireEvent.click(deleteMenuItem);

    expect(confirmSpy).not.toHaveBeenCalled();

    const modal = await screen.findByTestId("delete-confirm-modal");
    expect(modal).toBeInTheDocument();
    expect(screen.getByText(/Are you sure you want to delete/i)).toBeInTheDocument();
    expect(screen.getByText("chapters/intro.tex")).toBeInTheDocument();

    const confirmBtn = screen.getByTestId("delete-modal-confirm-btn");
    fireEvent.click(confirmBtn);

    await waitFor(() => {
      expect(draftsApi.deleteWorkspaceEntry).toHaveBeenCalledWith(
        "draft-ide-123",
        "chapters/intro.tex"
      );
    });

    confirmSpy.mockRestore();
  });

  it("8. Move to... opens destination folder modal and calls renameWorkspaceEntry", async () => {
    vi.mocked(draftsApi.renameWorkspaceEntry).mockResolvedValueOnce({
      path: "docs/intro.tex",
      name: "intro.tex",
      type: "file",
    });

    render(<WritingSidebar />);

    const introFile = screen.getByTestId("file-chapters-intro-tex");
    fireEvent.contextMenu(introFile, { clientX: 200, clientY: 200 });

    const moveMenuItem = await screen.findByTestId("ctx-menu-move-to");
    fireEvent.click(moveMenuItem);

    const moveModal = await screen.findByTestId("move-entry-modal");
    expect(moveModal).toBeInTheDocument();

    const docsOption = screen.getByTestId("move-target-docs");
    fireEvent.click(docsOption);

    const moveBtn = screen.getByTestId("move-modal-confirm-btn");
    fireEvent.click(moveBtn);

    await waitFor(() => {
      expect(draftsApi.renameWorkspaceEntry).toHaveBeenCalledWith(
        "draft-ide-123",
        "chapters/intro.tex",
        "docs/intro.tex"
      );
    });
  });

  it("9. internal drag and drop moves file to target folder and guards against self/descendant loop", async () => {
    vi.mocked(draftsApi.renameWorkspaceEntry).mockResolvedValueOnce({
      path: "docs/intro.tex",
      name: "intro.tex",
      type: "file",
    });

    render(<WritingSidebar />);

    const introFile = screen.getByTestId("file-chapters-intro-tex");
    expect(introFile).toBeInTheDocument();
    const docsFolder = screen.getByTestId("repo-folder-docs");

    // 1. Move file to docs folder
    fireEvent.drop(docsFolder, {
      dataTransfer: {
        getData: (type: string) => {
          if (type === "application/x-verischolar-path") {
            return JSON.stringify({ path: "chapters/intro.tex", isDir: false });
          }
          return "";
        },
      },
    });

    await waitFor(() => {
      expect(draftsApi.renameWorkspaceEntry).toHaveBeenCalledWith(
        "draft-ide-123",
        "chapters/intro.tex",
        "docs/intro.tex"
      );
    });

    // 2. Loop guard: moving chapters into chapters/sub must be blocked!
    const subFolder = screen.getByTestId("repo-folder-chapters-sub");
    fireEvent.drop(subFolder, {
      dataTransfer: {
        getData: (type: string) => {
          if (type === "application/x-verischolar-path") {
            return JSON.stringify({ path: "chapters", isDir: true });
          }
          return "";
        },
      },
    });

    // renameWorkspaceEntry should NOT be called for self/descendant drop
    expect(draftsApi.renameWorkspaceEntry).toHaveBeenCalledTimes(1);
  });

  it("10. dropping an external OS File onto figures folder calls uploadWorkspaceFile", async () => {
    const fakeFile = new File(["fake image content"], "figure1.png", { type: "image/png" });
    vi.mocked(draftsApi.uploadWorkspaceFile).mockResolvedValueOnce([
      {
        path: "figures/figure1.png",
        name: "figure1.png",
        type: "file",
        size: 18,
        is_text: false,
      },
    ]);

    render(<WritingSidebar />);

    const figuresFolder = screen.getByTestId("repo-folder-figures");

    fireEvent.drop(figuresFolder, {
      dataTransfer: {
        files: [fakeFile],
        getData: () => "",
      },
    });

    await waitFor(() => {
      expect(draftsApi.uploadWorkspaceFile).toHaveBeenCalledWith(
        "draft-ide-123",
        fakeFile,
        "figures"
      );
    });
  });

  it("11. Add to Chat context menu triggers onAddToChat callback", async () => {
    const onAddToChatSpy = vi.fn();
    render(<WritingSidebar onAddToChat={onAddToChatSpy} />);

    const introFile = screen.getByTestId("file-chapters-intro-tex");
    fireEvent.contextMenu(introFile, { clientX: 200, clientY: 200 });

    const addToChatMenuItem = await screen.findByTestId("ctx-menu-add-to-chat");
    fireEvent.click(addToChatMenuItem);

    expect(onAddToChatSpy).toHaveBeenCalledWith("chapters/intro.tex", false);
  });

  it("12. Copy and Paste calls copyWorkspaceEntry with new path", async () => {
    vi.mocked(draftsApi.copyWorkspaceEntry).mockResolvedValueOnce({
      path: "backup/intro.tex",
      name: "intro.tex",
      type: "file",
    });

    render(<WritingSidebar />);

    // 1. Copy chapters/intro.tex
    const introFile = screen.getByTestId("file-chapters-intro-tex");
    fireEvent.contextMenu(introFile, { clientX: 200, clientY: 200 });
    const copyMenuItem = await screen.findByTestId("ctx-menu-copy");
    fireEvent.click(copyMenuItem);

    // 2. Paste into backup folder
    const backupFolder = screen.getByTestId("repo-folder-backup");
    fireEvent.contextMenu(backupFolder, { clientX: 250, clientY: 250 });
    const pasteMenuItem = await screen.findByTestId("ctx-menu-paste");
    fireEvent.click(pasteMenuItem);

    await waitFor(() => {
      expect(draftsApi.copyWorkspaceEntry).toHaveBeenCalledWith(
        "draft-ide-123",
        "chapters/intro.tex",
        "backup/intro.tex"
      );
    });
  });

  it("13. Copy Relative Path writes path to clipboard", async () => {
    const writeTextSpy = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, {
      clipboard: {
        writeText: writeTextSpy,
      },
    });

    render(<WritingSidebar />);

    const introFile = screen.getByTestId("file-chapters-intro-tex");
    fireEvent.contextMenu(introFile, { clientX: 200, clientY: 200 });

    const copyPathItem = await screen.findByTestId("ctx-menu-copy-path");
    fireEvent.click(copyPathItem);

    expect(writeTextSpy).toHaveBeenCalledWith("chapters/intro.tex");
  });

  it("14. ExplorerContextMenu is rendered via createPortal in document.body at z-[9999]", async () => {
    render(<WritingSidebar />);

    const introFile = screen.getByTestId("file-chapters-intro-tex");
    fireEvent.contextMenu(introFile, { clientX: 200, clientY: 200 });

    const menu = await screen.findByTestId("explorer-context-menu");
    expect(menu).toBeInTheDocument();
    expect(menu.parentElement).toBe(document.body);
    expect(menu.className).toContain("z-[9999]");
  });

  it("15. folder rows have inline hover Delete button opening DeleteConfirmModal", async () => {
    render(<WritingSidebar />);

    const deleteFolderBtn = screen.getByTestId("delete-folder-chapters");
    expect(deleteFolderBtn).toBeInTheDocument();

    fireEvent.click(deleteFolderBtn);

    const modal = await screen.findByTestId("delete-confirm-modal");
    expect(modal).toBeInTheDocument();
    expect(within(modal).getByText("chapters")).toBeInTheDocument();
  });

  it("16. Cut dims the cut row and displays feedback banner, and Copy Relative Path shows feedback", async () => {
    Object.assign(navigator, {
      clipboard: {
        writeText: vi.fn().mockResolvedValue(undefined),
      },
    });

    render(<WritingSidebar />);

    // 1. Cut chapters/intro.tex
    const introFile = screen.getByTestId("file-chapters-intro-tex");
    fireEvent.contextMenu(introFile, { clientX: 200, clientY: 200 });
    const cutItem = await screen.findByTestId("ctx-menu-cut");
    fireEvent.click(cutItem);

    // Row should be dimmed
    expect(introFile.className).toMatch(/opacity-(40|50)/);

    // Explorer feedback pill/banner should be visible
    const feedbackPill = await screen.findByTestId("explorer-feedback-banner");
    expect(feedbackPill).toBeInTheDocument();
    expect(feedbackPill).toHaveTextContent(/Cut/i);

    // 2. Copy Relative Path shows feedback
    fireEvent.contextMenu(introFile, { clientX: 200, clientY: 200 });
    const copyPathItem = await screen.findByTestId("ctx-menu-copy-path");
    fireEvent.click(copyPathItem);

    await waitFor(() => {
      expect(screen.getByTestId("explorer-feedback-banner")).toHaveTextContent(/Copied path/i);
    });
  });

  it("17. Rename inline input renders directly inside the target row", async () => {
    render(<WritingSidebar />);

    const introFile = screen.getByTestId("file-chapters-intro-tex");
    fireEvent.contextMenu(introFile, { clientX: 200, clientY: 200 });

    const renameItem = await screen.findByTestId("ctx-menu-rename");
    fireEvent.click(renameItem);

    const inlineInput = await screen.findByTestId("explorer-inline-input");
    expect(inlineInput).toBeInTheDocument();
    expect(introFile).toContainElement(inlineInput);
  });

  it("18. opening binary image asset (.png) calls draftsApi.getWorkspaceRawBlob and renders image-asset-viewer", async () => {
    const fakeBlob = new Blob(["fake png bytes"], { type: "image/png" });
    vi.mocked(draftsApi.getWorkspaceRawBlob).mockResolvedValueOnce(fakeBlob);

    const createObjectURLSpy = vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:http://localhost/fake-img");
    const revokeObjectURLSpy = vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});

    useWritingStore.setState({
      activeDraftId: "draft-ide-123",
      activeFile: "figures/diagram.png",
      openFiles: ["figures/diagram.png"],
    });

    const { unmount } = render(<WritingEditorPane />);

    await waitFor(() => {
      expect(draftsApi.getWorkspaceRawBlob).toHaveBeenCalledWith("draft-ide-123", "figures/diagram.png");
    });

    const viewer = await screen.findByTestId("image-asset-viewer");
    expect(viewer).toBeInTheDocument();
    expect(within(viewer).getByText("diagram.png")).toBeInTheDocument();

    const img = screen.getByRole("img");
    expect(img).toHaveAttribute("src", "blob:http://localhost/fake-img");

    unmount();
    expect(revokeObjectURLSpy).toHaveBeenCalledWith("blob:http://localhost/fake-img");

    createObjectURLSpy.mockRestore();
    revokeObjectURLSpy.mockRestore();
  });

  it("19. opening unsupported non-image binary (.bin) renders binary-asset-notice rather than blank textarea", async () => {
    useWritingStore.setState({
      activeDraftId: "draft-ide-123",
      activeFile: "backup/model.bin",
      openFiles: ["backup/model.bin"],
    });

    render(<WritingEditorPane />);

    const notice = await screen.findByTestId("binary-asset-notice");
    expect(notice).toBeInTheDocument();
    expect(within(notice).getByText("model.bin")).toBeInTheDocument();
    expect(screen.queryByTestId("writing-editor-textarea")).not.toBeInTheDocument();
  });

  it("20. dropping a file onto a file row inside figures/ targets figures/ parent directory instead of bubbling to root", async () => {
    vi.mocked(draftsApi.renameWorkspaceEntry).mockResolvedValueOnce({
      path: "figures/intro.tex",
      name: "intro.tex",
      type: "file",
    });

    render(<WritingSidebar />);

    const diagramFile = screen.getByTestId("file-figures-diagram-png");
    expect(diagramFile).toBeInTheDocument();

    fireEvent.drop(diagramFile, {
      dataTransfer: {
        getData: (type: string) => {
          if (type === "application/x-verischolar-path") {
            return JSON.stringify({ path: "chapters/intro.tex", isDir: false });
          }
          return "";
        },
      },
    });

    await waitFor(() => {
      expect(draftsApi.renameWorkspaceEntry).toHaveBeenCalledTimes(1);
      expect(draftsApi.renameWorkspaceEntry).toHaveBeenCalledWith(
        "draft-ide-123",
        "chapters/intro.tex",
        "figures/intro.tex"
      );
    });
  });

  it("21. MoveEntryModal resets selectedDir on open/targetPath change to avoid initial same-folder no-op and disables Move when destination equals source", async () => {
    const { rerender } = render(<WritingSidebar />);

    // Open Move modal on chapters/intro.tex
    const introFile = screen.getByTestId("file-chapters-intro-tex");
    fireEvent.contextMenu(introFile, { clientX: 200, clientY: 200 });
    fireEvent.click(await screen.findByTestId("ctx-menu-move-to"));

    const moveModal = await screen.findByTestId("move-entry-modal");
    expect(moveModal).toBeInTheDocument();

    // Selecting its current parent folder "chapters" makes destination === source ("chapters/intro.tex") -> Move disabled!
    fireEvent.click(screen.getByTestId("move-target-chapters"));
    const moveBtn = screen.getByTestId("move-modal-confirm-btn");
    expect(moveBtn).toBeDisabled();

    // Close modal and open on root file references.bib -> selectedDir must NOT default to "" (no-op); Move must be enabled!
    fireEvent.click(screen.getByTestId("move-modal-cancel-btn"));
    const bibFile = screen.getByTestId("file-references-bib");
    fireEvent.contextMenu(bibFile, { clientX: 200, clientY: 200 });
    fireEvent.click(await screen.findByTestId("ctx-menu-move-to"));

    const moveBtn2 = screen.getByTestId("move-modal-confirm-btn");
    expect(moveBtn2).not.toBeDisabled();

    // Clicking Root for a root file disables Move
    fireEvent.click(screen.getByTestId("move-target-root"));
    expect(moveBtn2).toBeDisabled();

    rerender(<WritingSidebar />);
  });

  it("22. displays visible explorer-error-banner (role='alert') when create/rename/paste/drop/delete/move operations fail", async () => {
    vi.mocked(draftsApi.saveWorkspaceFileContent).mockRejectedValueOnce(
      new Error("Permission denied creating file")
    );
    vi.mocked(draftsApi.deleteWorkspaceEntry).mockRejectedValueOnce(
      new Error("Cannot delete locked file")
    );
    vi.mocked(draftsApi.renameWorkspaceEntry).mockRejectedValueOnce(
      new Error("Move target already exists")
    );
    vi.mocked(draftsApi.copyWorkspaceEntry).mockRejectedValueOnce(
      new Error("Copy failed on disk")
    );

    render(<WritingSidebar />);

    // 1. commitInlineInput failure
    fireEvent.click(screen.getByTestId("sidebar-new-file-btn"));
    const inlineInput = await screen.findByTestId("explorer-inline-input");
    fireEvent.change(inlineInput, { target: { value: "fail.tex" } });
    fireEvent.keyDown(inlineInput, { key: "Enter" });

    let alert = await screen.findByTestId("explorer-error-banner");
    expect(alert).toHaveAttribute("role", "alert");
    expect(alert).toHaveTextContent(/Permission denied creating file/i);

    // 2. DeleteConfirmModal.onConfirm failure
    fireEvent.contextMenu(screen.getByTestId("file-chapters-intro-tex"), { clientX: 200, clientY: 200 });
    fireEvent.click(await screen.findByTestId("ctx-menu-delete"));
    fireEvent.click(await screen.findByTestId("delete-modal-confirm-btn"));

    await waitFor(() => {
      expect(screen.getByTestId("explorer-error-banner")).toHaveTextContent(
        /Cannot delete locked file/i
      );
    });

    // 3. MoveEntryModal.onConfirm failure
    fireEvent.contextMenu(screen.getByTestId("file-chapters-intro-tex"), { clientX: 200, clientY: 200 });
    fireEvent.click(await screen.findByTestId("ctx-menu-move-to"));
    fireEvent.click(await screen.findByTestId("move-target-docs"));
    fireEvent.click(screen.getByTestId("move-modal-confirm-btn"));

    await waitFor(() => {
      expect(screen.getByTestId("explorer-error-banner")).toHaveTextContent(
        /Move target already exists/i
      );
    });

    // 4. handlePaste failure
    fireEvent.contextMenu(screen.getByTestId("file-chapters-intro-tex"), { clientX: 200, clientY: 200 });
    fireEvent.click(await screen.findByTestId("ctx-menu-copy"));
    fireEvent.contextMenu(screen.getByTestId("repo-folder-backup"), { clientX: 200, clientY: 200 });
    fireEvent.click(await screen.findByTestId("ctx-menu-paste"));

    await waitFor(() => {
      expect(screen.getByTestId("explorer-error-banner")).toHaveTextContent(
        /Copy failed on disk/i
      );
    });

    // 5. handleDropOnDir failure
    vi.mocked(draftsApi.renameWorkspaceEntry).mockRejectedValueOnce(
      new Error("Drop move failed")
    );
    fireEvent.drop(screen.getByTestId("repo-folder-docs"), {
      dataTransfer: {
        getData: (type: string) =>
          type === "application/x-verischolar-path"
            ? JSON.stringify({ path: "chapters/intro.tex", isDir: false })
            : "",
      },
    });

    await waitFor(() => {
      expect(screen.getByTestId("explorer-error-banner")).toHaveTextContent(
        /Drop move failed/i
      );
    });
  });

  it("23. renders VS Code-style folder subtree containment with vertical indent guide and Empty folder hint", () => {
    render(<WritingSidebar />);

    // 1. Expanded folder subtree wraps header + children container with border-l indent guide
    const figuresSubtree = screen.getByTestId("folder-subtree-figures");
    const figuresHeader = within(figuresSubtree).getByTestId("repo-folder-figures");
    const figuresChildren = within(figuresSubtree).getByTestId("folder-children-figures");

    expect(figuresHeader).toBeInTheDocument();
    expect(figuresChildren).toHaveClass("border-l");
    expect(within(figuresChildren).getByTestId("file-figures-diagram-png")).toBeInTheDocument();

    // 2. Empty expanded folder shows subtle Empty folder placeholder inside its children guide container
    const docsSubtree = screen.getByTestId("folder-subtree-docs");
    const docsChildren = within(docsSubtree).getByTestId("folder-children-docs");
    expect(within(docsChildren).getByTestId("folder-empty-docs")).toHaveTextContent("Empty folder");
  });

  it("24. unified folder subtree drop zone accepts .jpg drop anywhere inside expanded folder and prevents child dragLeave flicker", async () => {
    const workspaceWithJpg: WorkspaceFileNode[] = [
      ...sampleWorkspaceFiles,
      {
        path: "cover.jpg",
        name: "cover.jpg",
        type: "file",
        size: 512,
        is_text: false,
      },
    ];
    useWritingStore.setState({ workspaceFiles: workspaceWithJpg });

    vi.mocked(draftsApi.renameWorkspaceEntry).mockResolvedValueOnce({
      path: "figures/cover.jpg",
      name: "cover.jpg",
      type: "file",
    });

    render(<WritingSidebar />);

    const figuresSubtree = screen.getByTestId("folder-subtree-figures");
    const figuresChildren = screen.getByTestId("folder-children-figures");

    // Drag over folder header highlights subtree
    fireEvent.dragOver(screen.getByTestId("repo-folder-figures"));
    expect(figuresSubtree.className).toMatch(/ring-1/);

    // Moving cursor from header to children container inside same subtree must NOT clear highlight
    const internalLeave = new MouseEvent("dragleave", {
      bubbles: true,
      cancelable: true,
      relatedTarget: figuresChildren,
    });
    fireEvent(figuresSubtree, internalLeave);
    expect(figuresSubtree.className).toMatch(/ring-1/);

    // Moving cursor outside the subtree DOES clear highlight
    const externalLeave = new MouseEvent("dragleave", {
      bubbles: true,
      cancelable: true,
      relatedTarget: screen.getByTestId("file-main-tex"),
    });
    fireEvent(figuresSubtree, externalLeave);
    expect(figuresSubtree.className).not.toMatch(/ring-1/);

    // Re-enter subtree highlight before dropping
    fireEvent.dragOver(figuresChildren);
    expect(figuresSubtree.className).toMatch(/ring-1/);

    // Dropping .jpg onto expanded children container moves cover.jpg into figures/cover.jpg
    fireEvent.drop(figuresChildren, {
      dataTransfer: {
        getData: (type: string) =>
          type === "application/x-verischolar-path"
            ? JSON.stringify({ path: "cover.jpg", isDir: false })
            : "",
      },
    });

    await waitFor(() => {
      expect(draftsApi.renameWorkspaceEntry).toHaveBeenCalledWith(
        "draft-ide-123",
        "cover.jpg",
        "figures/cover.jpg"
      );
    });
  });

  it("25. dropping a .jpg file onto a collapsed folder automatically expands it so nested items appear", async () => {
    const workspaceWithJpg: WorkspaceFileNode[] = [
      ...sampleWorkspaceFiles,
      {
        path: "img-0.jpg",
        name: "img-0.jpg",
        type: "file",
        size: 512,
        is_text: false,
      },
    ];
    useWritingStore.setState({ workspaceFiles: workspaceWithJpg });
    vi.mocked(draftsApi.renameWorkspaceEntry).mockResolvedValueOnce({
      path: "figures/img-0.jpg",
      name: "img-0.jpg",
      type: "file",
    });

    render(<WritingSidebar />);

    // Collapse figures/ first
    const figuresHeaderBtn = within(screen.getByTestId("repo-folder-figures")).getByRole("button", {
      name: /figures/i,
    });
    fireEvent.click(figuresHeaderBtn);
    expect(screen.queryByTestId("folder-children-figures")).toBeNull();

    // Drop img-0.jpg onto collapsed figures/
    fireEvent.drop(screen.getByTestId("repo-folder-figures"), {
      dataTransfer: {
        getData: (type: string) =>
          type === "application/x-verischolar-path"
            ? JSON.stringify({ path: "img-0.jpg", isDir: false })
            : "",
      },
    });

    await waitFor(() => {
      expect(draftsApi.renameWorkspaceEntry).toHaveBeenCalledWith(
        "draft-ide-123",
        "img-0.jpg",
        "figures/img-0.jpg"
      );
      expect(screen.getByTestId("folder-children-figures")).toBeInTheDocument();
    });
  });

  it("26. disables dragging on protected main.tex while keeping .jpg images and folders draggable", () => {
    const workspaceWithJpg: WorkspaceFileNode[] = [
      ...sampleWorkspaceFiles,
      {
        path: "photo.jpg",
        name: "photo.jpg",
        type: "file",
        size: 512,
        is_text: false,
      },
    ];
    useWritingStore.setState({ workspaceFiles: workspaceWithJpg });

    render(<WritingSidebar />);

    expect(screen.getByTestId("file-main-tex")).toHaveAttribute("draggable", "false");
    expect(screen.getByTestId("file-photo-jpg")).toHaveAttribute("draggable", "true");
    expect(screen.getByTestId("repo-folder-figures")).toHaveAttribute("draggable", "true");
  });

  it("27. normalizes flat API file list into nested VS Code tree without root duplicate or false Empty folder", () => {
    const flatApiEntries: WorkspaceFileNode[] = [
      { path: "chapter", name: "chapter", type: "directory", size: 0, is_text: false },
      { path: "chapter/photo.jpg", name: "photo.jpg", type: "file", size: 512, is_text: false },
      { path: "main.tex", name: "main.tex", type: "file", size: 100, is_text: true },
      { path: "references.bib", name: "references.bib", type: "file", size: 50, is_text: true },
    ];

    useWritingStore.getState().setWorkspaceFiles(flatApiEntries);
    render(<WritingSidebar />);

    const chapterSubtree = screen.getByTestId("folder-subtree-chapter");
    const chapterChildren = within(chapterSubtree).getByTestId("folder-children-chapter");

    // Child image MUST be nested inside folder-children-chapter, never showing Empty folder
    expect(within(chapterChildren).getByTestId("file-chapter-photo-jpg")).toBeInTheDocument();
    expect(screen.queryByTestId("folder-empty-chapter")).toBeNull();

    // And MUST NOT appear duplicated anywhere outside chapter
    expect(screen.getAllByTestId("file-chapter-photo-jpg")).toHaveLength(1);
  });

  it("28. deduplicates mixed flat and nested entries returned from listWorkspaceFiles", async () => {
    vi.mocked(draftsApi.listWorkspaceFiles).mockResolvedValueOnce([
      {
        path: "figures",
        name: "figures",
        type: "directory",
        children: [
          { path: "figures/img.jpg", name: "img.jpg", type: "file", size: 256, is_text: false },
        ],
      },
      // Same nested file also present as a flat entry (mixed payload)
      { path: "figures/img.jpg", name: "img.jpg", type: "file", size: 256, is_text: false },
      { path: "main.tex", name: "main.tex", type: "file", size: 100, is_text: true },
    ]);

    await useWritingStore.getState().fetchWorkspaceFiles("draft-ide-123");
    render(<WritingSidebar />);

    expect(screen.getAllByTestId("file-figures-img-jpg")).toHaveLength(1);
    const figuresChildren = within(screen.getByTestId("folder-subtree-figures")).getByTestId(
      "folder-children-figures"
    );
    expect(within(figuresChildren).getByTestId("file-figures-img-jpg")).toBeInTheDocument();
  });

  it("29. normalizes nested inline New File path, expands ancestor chain, and rejects parent traversal", async () => {
    vi.mocked(draftsApi.saveWorkspaceFileContent).mockResolvedValueOnce({
      path: "chapters/sec1/intro.tex",
      content: "",
      total_lines: 0,
    });
    vi.mocked(draftsApi.listWorkspaceFiles).mockResolvedValueOnce([
      ...sampleWorkspaceFiles,
      {
        path: "chapters/sec1/intro.tex",
        name: "intro.tex",
        type: "file",
        size: 0,
        is_text: true,
      },
    ]);

    render(<WritingSidebar />);

    // Collapse chapters/ first so we can verify ancestor expansion on nested file creation
    const chaptersHeaderBtn = within(screen.getByTestId("repo-folder-chapters")).getByRole(
      "button",
      { name: /chapters/i }
    );
    fireEvent.click(chaptersHeaderBtn);
    expect(screen.queryByTestId("folder-children-chapters")).toBeNull();

    // 1. Create nested file with redundant slashes: //chapters//sec1//intro.tex
    fireEvent.click(screen.getByTestId("sidebar-new-file-btn"));
    const inlineInput = await screen.findByTestId("explorer-inline-input");
    fireEvent.change(inlineInput, { target: { value: "//chapters//sec1//intro.tex" } });
    fireEvent.keyDown(inlineInput, { key: "Enter" });

    await waitFor(() => {
      expect(draftsApi.saveWorkspaceFileContent).toHaveBeenCalledWith(
        "draft-ide-123",
        "chapters/sec1/intro.tex",
        ""
      );
    });

    // Ancestor chain must be expanded
    await waitFor(() => {
      expect(screen.getByTestId("folder-children-chapters")).toBeInTheDocument();
      expect(screen.getByTestId("folder-children-chapters-sec1")).toBeInTheDocument();
    });

    // 2. Parent traversal ../escape.tex must show explorer-error-banner without calling API
    vi.mocked(draftsApi.saveWorkspaceFileContent).mockClear();
    fireEvent.click(screen.getByTestId("sidebar-new-file-btn"));
    const traversalInput = await screen.findByTestId("explorer-inline-input");
    fireEvent.change(traversalInput, { target: { value: "../escape.tex" } });
    fireEvent.keyDown(traversalInput, { key: "Enter" });

    const errorBanner = await screen.findByTestId("explorer-error-banner");
    expect(errorBanner).toBeInTheDocument();
    expect(errorBanner).toHaveTextContent(/Invalid path.*parent traversal/i);
    expect(draftsApi.saveWorkspaceFileContent).not.toHaveBeenCalled();
  });

  it("30. dropping a nested directory entry via webkitGetAsEntry onto folder-subtree-figures preserves nested targetDir", async () => {
    const plotFile = new File(["png-bytes"], "plot.png", { type: "image/png" });
    vi.mocked(draftsApi.uploadWorkspaceFile).mockResolvedValueOnce([
      {
        path: "figures/myfigs/sub/plot.png",
        name: "plot.png",
        type: "file",
        size: 9,
        is_text: false,
      },
    ]);

    const plotEntry = {
      isFile: true,
      isDirectory: false,
      name: "plot.png",
      fullPath: "/myfigs/sub/plot.png",
      file: (cb: (f: File) => void) => cb(plotFile),
    };
    const subEntry = {
      isFile: false,
      isDirectory: true,
      name: "sub",
      fullPath: "/myfigs/sub",
      createReader: () => {
        let done = false;
        return {
          readEntries: (cb: (entries: unknown[]) => void) => {
            if (done) cb([]);
            else {
              done = true;
              cb([plotEntry]);
            }
          },
        };
      },
    };
    const rootDirEntry = {
      isFile: false,
      isDirectory: true,
      name: "myfigs",
      fullPath: "/myfigs",
      createReader: () => {
        let done = false;
        return {
          readEntries: (cb: (entries: unknown[]) => void) => {
            if (done) cb([]);
            else {
              done = true;
              cb([subEntry]);
            }
          },
        };
      },
    };

    render(<WritingSidebar />);

    const figuresSubtree = screen.getByTestId("folder-subtree-figures");
    fireEvent.drop(figuresSubtree, {
      dataTransfer: {
        items: [{ webkitGetAsEntry: () => rootDirEntry }],
        files: [],
        getData: () => "",
      },
    });

    await waitFor(() => {
      expect(draftsApi.uploadWorkspaceFile).toHaveBeenCalledWith(
        "draft-ide-123",
        plotFile,
        "figures/myfigs/sub"
      );
    });
  });

  it("31. dropping OS-junk-only files (.DS_Store) does not show Uploaded success feedback", async () => {
    const dsStoreFile = new File(["junk"], ".DS_Store", { type: "application/octet-stream" });
    render(<WritingSidebar />);

    const figuresSubtree = screen.getByTestId("folder-subtree-figures");
    fireEvent.drop(figuresSubtree, {
      dataTransfer: {
        items: [],
        files: [dsStoreFile],
        getData: () => "",
      },
    });

    await waitFor(() => {
      expect(screen.getByTestId("explorer-feedback-banner")).toHaveTextContent(
        /No supported LaTeX files found in drop/i
      );
    });
    expect(screen.getByTestId("explorer-feedback-banner")).not.toHaveTextContent(/Uploaded to/i);
    expect(draftsApi.uploadWorkspaceFile).not.toHaveBeenCalled();
  });

  it("32. inline creation trims segments and rejects whitespace-padded '..' and '.' segments client-side", async () => {
    render(<WritingSidebar />);

    // 1. Whitespace-padded '..' segment must be rejected without API call
    fireEvent.click(screen.getByTestId("sidebar-new-file-btn"));
    let inlineInput = await screen.findByTestId("explorer-inline-input");
    fireEvent.change(inlineInput, { target: { value: "chapters/ .. /escape.tex" } });
    fireEvent.keyDown(inlineInput, { key: "Enter" });

    expect(await screen.findByTestId("explorer-error-banner")).toBeInTheDocument();
    expect(draftsApi.saveWorkspaceFileContent).not.toHaveBeenCalled();

    // 2. Single-dot '.' segment must be rejected without API call
    fireEvent.click(screen.getByTestId("sidebar-new-file-btn"));
    inlineInput = await screen.findByTestId("explorer-inline-input");
    fireEvent.change(inlineInput, { target: { value: "./sub/note.tex" } });
    fireEvent.keyDown(inlineInput, { key: "Enter" });

    expect(await screen.findByTestId("explorer-error-banner")).toBeInTheDocument();
    expect(draftsApi.saveWorkspaceFileContent).not.toHaveBeenCalled();

    // 3. Valid padded segments are trimmed cleanly before saving
    vi.mocked(draftsApi.saveWorkspaceFileContent).mockResolvedValueOnce({
      path: "chapters/sec2/note.tex",
      content: "",
      total_lines: 0,
    });
    fireEvent.click(screen.getByTestId("sidebar-new-file-btn"));
    inlineInput = await screen.findByTestId("explorer-inline-input");
    fireEvent.change(inlineInput, { target: { value: " chapters / sec2 / note.tex " } });
    fireEvent.keyDown(inlineInput, { key: "Enter" });

    await waitFor(() => {
      expect(draftsApi.saveWorkspaceFileContent).toHaveBeenCalledWith(
        "draft-ide-123",
        "chapters/sec2/note.tex",
        ""
      );
    });
  });

  it("Wave 1: Upload Here scopes targetDir for folder, file parent, and empty explorer background", async () => {
    const onUploadAsset = vi.fn();
    useWritingStore.setState({
      activeDraftId: "draft-ide-123",
      workspaceFiles: [
        { name: "main.tex", path: "main.tex", type: "file" },
        {
          name: "figures",
          path: "figures",
          type: "directory",
          children: [{ name: "plot.png", path: "figures/plot.png", type: "file" }],
        },
      ],
    });

    render(<WritingSidebar onUploadAsset={onUploadAsset} />);

    // 1. Folder -> targetDir = "figures"
    fireEvent.contextMenu(screen.getByTestId("repo-folder-figures"));
    fireEvent.click(screen.getByTestId("ctx-menu-upload-here"));
    expect(onUploadAsset).toHaveBeenLastCalledWith("figures");

    // 2. Nested file -> targetDir = "figures"
    fireEvent.contextMenu(screen.getByTestId("file-figures-plot-png"));
    fireEvent.click(screen.getByTestId("ctx-menu-upload-here"));
    expect(onUploadAsset).toHaveBeenLastCalledWith("figures");

    // 3. Empty background -> targetDir = ""
    fireEvent.contextMenu(screen.getByTestId("explorer-file-tree"));
    fireEvent.click(screen.getByTestId("ctx-menu-upload-here"));
    expect(onUploadAsset).toHaveBeenLastCalledWith("");
  });

  it("Wave 1: Download fetches raw blob for binary files, text content for .tex files, and hides on folders", async () => {
    const mockBlob = new Blob(["binary-png"], { type: "image/png" });
    vi.mocked(draftsApi.getWorkspaceRawBlob).mockResolvedValue(mockBlob);
    vi.mocked(draftsApi.getWorkspaceFileContent).mockResolvedValue({
      path: "sections/intro.tex",
      content: "\\section{Intro}",
      total_lines: 1,
    });

    const createObjectUrlSpy = vi
      .spyOn(URL, "createObjectURL")
      .mockReturnValue("blob:mock-download-url");
    const revokeObjectUrlSpy = vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
    const anchorClickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => {});

    try {
      useWritingStore.setState({
        activeDraftId: "draft-ide-123",
        fileContents: {},
        workspaceFiles: [
          { name: "main.tex", path: "main.tex", type: "file" },
          {
            name: "figures",
            path: "figures",
            type: "directory",
            children: [{ name: "plot.png", path: "figures/plot.png", type: "file" }],
          },
          {
            name: "sections",
            path: "sections",
            type: "directory",
            children: [{ name: "intro.tex", path: "sections/intro.tex", type: "file" }],
          },
        ],
      });

      render(<WritingSidebar />);

      // Folder should NOT show Download
      fireEvent.contextMenu(screen.getByTestId("repo-folder-figures"));
      expect(screen.queryByTestId("ctx-menu-download")).not.toBeInTheDocument();

      // Binary file downloads via getWorkspaceRawBlob
      fireEvent.contextMenu(screen.getByTestId("file-figures-plot-png"));
      fireEvent.click(screen.getByTestId("ctx-menu-download"));
      await waitFor(() => {
        expect(draftsApi.getWorkspaceRawBlob).toHaveBeenCalledWith(
          "draft-ide-123",
          "figures/plot.png"
        );
      });
      expect(anchorClickSpy).toHaveBeenCalledTimes(1);
      expect(revokeObjectUrlSpy).toHaveBeenCalledWith("blob:mock-download-url");

      // Text file downloads via getWorkspaceFileContent
      fireEvent.contextMenu(screen.getByTestId("file-sections-intro-tex"));
      fireEvent.click(screen.getByTestId("ctx-menu-download"));
      await waitFor(() => {
        expect(draftsApi.getWorkspaceFileContent).toHaveBeenCalledWith(
          "draft-ide-123",
          "sections/intro.tex"
        );
      });
      expect(anchorClickSpy).toHaveBeenCalledTimes(2);
    } finally {
      createObjectUrlSpy.mockRestore();
      revokeObjectUrlSpy.mockRestore();
      anchorClickSpy.mockRestore();
    }
  });

  it("Wave 1: locks Cut, Move to, Rename, Delete and F2/Delete keys for main.tex", async () => {
    useWritingStore.setState({
      activeDraftId: "draft-ide-123",
      workspaceFiles: [
        { name: "main.tex", path: "main.tex", type: "file" },
        { name: "references.bib", path: "references.bib", type: "file" },
      ],
    });

    render(<WritingSidebar />);

    const mainRow = screen.getByTestId("file-main-tex");
    fireEvent.contextMenu(mainRow);

    expect(screen.getByTestId("ctx-menu-cut")).toBeDisabled();
    expect(screen.getByTestId("ctx-menu-move-to")).toBeDisabled();
    expect(screen.getByTestId("ctx-menu-rename")).toBeDisabled();
    expect(screen.getByTestId("ctx-menu-delete")).toBeDisabled();
    expect(screen.getByTestId("ctx-menu-copy")).not.toBeDisabled();
    expect(screen.getByTestId("ctx-menu-download")).not.toBeDisabled();

    // F2 on main.tex should not enter inline rename
    fireEvent.keyDown(mainRow, { key: "F2" });
    expect(screen.queryByTestId("explorer-inline-input")).not.toBeInTheDocument();
  });

  it("Wave 2: Duplicate copies files in-place, computes non-colliding sibling path for folders, and blocks self/descendant paste", async () => {
    vi.mocked(draftsApi.copyWorkspaceEntry).mockResolvedValue({
      path: "sections/intro copy.tex",
      copied: true,
    } as any);

    useWritingStore.setState({
      activeDraftId: "draft-ide-123",
      workspaceFiles: [
        { name: "main.tex", path: "main.tex", type: "file" },
        {
          name: "sections",
          path: "sections",
          type: "directory",
          children: [{ name: "intro.tex", path: "sections/intro.tex", type: "file" }],
        },
        {
          name: "figures",
          path: "figures",
          type: "directory",
          children: [{ name: "sub", path: "figures/sub", type: "directory", children: [] }],
        },
        { name: "figures copy", path: "figures copy", type: "directory", children: [] },
      ],
    });

    render(<WritingSidebar />);

    // 1. Duplicate file calls copyWorkspaceEntry(id, path, path)
    fireEvent.contextMenu(screen.getByTestId("file-sections-intro-tex"));
    fireEvent.click(screen.getByTestId("ctx-menu-duplicate"));
    await waitFor(() => {
      expect(draftsApi.copyWorkspaceEntry).toHaveBeenCalledWith(
        "draft-ide-123",
        "sections/intro.tex",
        "sections/intro.tex"
      );
    });

    // 2. Duplicate folder skips existing "figures copy" -> "figures copy 2"
    vi.mocked(draftsApi.copyWorkspaceEntry).mockClear();
    fireEvent.contextMenu(screen.getByTestId("repo-folder-figures"));
    fireEvent.click(screen.getByTestId("ctx-menu-duplicate"));
    await waitFor(() => {
      expect(draftsApi.copyWorkspaceEntry).toHaveBeenCalledWith(
        "draft-ide-123",
        "figures",
        "figures copy 2"
      );
    });

    // 3. Copy folder "figures" and paste into "figures/sub" -> blocked with error banner
    vi.mocked(draftsApi.copyWorkspaceEntry).mockClear();
    fireEvent.contextMenu(screen.getByTestId("repo-folder-figures"));
    fireEvent.click(screen.getByTestId("ctx-menu-copy"));
    fireEvent.contextMenu(screen.getByTestId("repo-folder-figures-sub"));
    fireEvent.click(screen.getByTestId("ctx-menu-paste"));

    expect(await screen.findByTestId("explorer-error-banner")).toHaveTextContent(
      /cannot (paste|copy|move) folder/i
    );
    expect(draftsApi.copyWorkspaceEntry).not.toHaveBeenCalled();
  });

  it("Wave 2: Copy LaTeX Snippet writes snippet for files and hides on folders", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText },
    });

    useWritingStore.setState({
      activeDraftId: "draft-ide-123",
      workspaceFiles: [
        { name: "main.tex", path: "main.tex", type: "file" },
        {
          name: "figures",
          path: "figures",
          type: "directory",
          children: [{ name: "plot.png", path: "figures/plot.png", type: "file" }],
        },
        {
          name: "sections",
          path: "sections",
          type: "directory",
          children: [{ name: "intro.tex", path: "sections/intro.tex", type: "file" }],
        },
      ],
    });

    render(<WritingSidebar />);

    // Hidden on folder
    fireEvent.contextMenu(screen.getByTestId("repo-folder-figures"));
    expect(screen.queryByTestId("ctx-menu-copy-latex")).not.toBeInTheDocument();

    // Image snippet
    fireEvent.contextMenu(screen.getByTestId("file-figures-plot-png"));
    fireEvent.click(screen.getByTestId("ctx-menu-copy-latex"));
    expect(writeText).toHaveBeenCalledWith(expect.stringContaining("\\includegraphics"));
    expect(writeText).toHaveBeenLastCalledWith(expect.stringContaining("figures/plot.png"));

    // .tex snippet
    fireEvent.contextMenu(screen.getByTestId("file-sections-intro-tex"));
    fireEvent.click(screen.getByTestId("ctx-menu-copy-latex"));
    expect(writeText).toHaveBeenLastCalledWith(expect.stringContaining("\\input{"));
  });

  it("Wave 2: Collapse All appears only on empty background and collapses all expanded folders", async () => {
    useWritingStore.setState({
      activeDraftId: "draft-ide-123",
      workspaceFiles: [
        { name: "main.tex", path: "main.tex", type: "file" },
        {
          name: "figures",
          path: "figures",
          type: "directory",
          children: [{ name: "plot.png", path: "figures/plot.png", type: "file" }],
        },
        {
          name: "sections",
          path: "sections",
          type: "directory",
          children: [{ name: "intro.tex", path: "sections/intro.tex", type: "file" }],
        },
      ],
    });

    render(<WritingSidebar />);

    // Both folders expanded by default
    expect(screen.getByTestId("folder-children-figures")).toBeInTheDocument();
    expect(screen.getByTestId("folder-children-sections")).toBeInTheDocument();

    // Not shown on file or folder context menus
    fireEvent.contextMenu(screen.getByTestId("file-main-tex"));
    expect(screen.queryByTestId("ctx-menu-collapse-all")).not.toBeInTheDocument();
    fireEvent.contextMenu(screen.getByTestId("repo-folder-figures"));
    expect(screen.queryByTestId("ctx-menu-collapse-all")).not.toBeInTheDocument();

    // Shown on empty Explorer background and collapses all folders
    fireEvent.contextMenu(screen.getByTestId("explorer-file-tree"));
    fireEvent.click(screen.getByTestId("ctx-menu-collapse-all"));
    expect(screen.queryByTestId("folder-children-figures")).not.toBeInTheDocument();
    expect(screen.queryByTestId("folder-children-sections")).not.toBeInTheDocument();
  });
});
