import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { DraftAssetManagementModal } from "../components/DraftAssetManagementModal";
import { draftsApi } from "../api/draftsApi";
import { useWritingStore } from "../stores/useWritingStore";
import type { WorkspaceFileNode } from "../types";

vi.mock("../api/draftsApi", () => ({
  draftsApi: {
    listAssets: vi.fn(),
    createAsset: vi.fn(),
    listWorkspaceFiles: vi.fn(),
    uploadWorkspaceFile: vi.fn(),
  },
}));

function makeFileEntry(fullPath: string, file: File) {
  return {
    isFile: true,
    isDirectory: false,
    name: file.name,
    fullPath,
    file: (cb: (f: File) => void) => cb(file),
  };
}

function makeDirEntry(fullPath: string, name: string, children: unknown[]) {
  return {
    isFile: false,
    isDirectory: true,
    name,
    fullPath,
    createReader: () => {
      let consumed = false;
      return {
        readEntries: (cb: (entries: unknown[]) => void) => {
          if (consumed) {
            cb([]);
          } else {
            consumed = true;
            cb(children);
          }
        },
      };
    },
  };
}

describe("DraftAssetManagementModal", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useWritingStore.getState().reset();
    useWritingStore.setState({ activeDraftId: "test-draft-123" });
    vi.mocked(draftsApi.listWorkspaceFiles).mockResolvedValue([
      { path: "main.tex", name: "main.tex", type: "file", size: 120, is_text: true },
      { path: "references.bib", name: "references.bib", type: "file", size: 80, is_text: true },
    ]);
  });

  it("renders a single clickable dropzone and file input with no Select Folder button or webkitdirectory input", async () => {
    render(<DraftAssetManagementModal isOpen={true} onClose={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByTestId("asset-dropzone")).toBeInTheDocument();
    });

    const fileInput = screen.getByTestId("asset-file-input") as HTMLInputElement;
    expect(fileInput).toBeInTheDocument();
    expect(fileInput.multiple).toBe(true);

    // Unified UX: no Select Folder button, no Select Files / .zip button, no asset-folder-input
    expect(screen.queryByTestId("asset-folder-input")).toBeNull();
    expect(screen.queryByRole("button", { name: /Select Folder/i })).toBeNull();
    expect(screen.queryByRole("button", { name: /Select Files/i })).toBeNull();
    expect(
      screen.getByText(/Drop files, folders, or \.zip archives here — or click to browse/i)
    ).toBeInTheDocument();

    // Verify redundant bulky empty box is removed
    expect(screen.queryByText(/Chưa có asset nào trong bản thảo/i)).toBeNull();
  });

  it("supports batch uploading multiple files via uploadWorkspaceFile and displays refreshed workspaceFiles", async () => {
    const uploadedNodes: WorkspaceFileNode[] = [
      { path: "main.tex", name: "main.tex", type: "file", size: 120, is_text: true },
      { path: "references.bib", name: "references.bib", type: "file", size: 80, is_text: true },
      { path: "fig1.png", name: "fig1.png", type: "file", size: 512, is_text: false },
      { path: "fig2.jpg", name: "fig2.jpg", type: "file", size: 640, is_text: false },
    ];

    vi.mocked(draftsApi.uploadWorkspaceFile).mockImplementation(async (_draftId, file) => [
      { path: file.name, name: file.name, type: "file", size: 512, is_text: false },
    ]);

    render(<DraftAssetManagementModal isOpen={true} onClose={vi.fn()} />);

    await waitFor(() => {
      expect(draftsApi.listWorkspaceFiles).toHaveBeenCalledWith("test-draft-123");
    });

    vi.mocked(draftsApi.listWorkspaceFiles).mockResolvedValueOnce(uploadedNodes);

    const fileInput = screen.getByTestId("asset-file-input");
    const file1 = new File(["dummy content 1"], "fig1.png", { type: "image/png" });
    const file2 = new File(["dummy content 2"], "fig2.jpg", { type: "image/jpeg" });

    fireEvent.change(fileInput, { target: { files: [file1, file2] } });

    await waitFor(() => {
      expect(draftsApi.uploadWorkspaceFile).toHaveBeenCalledTimes(2);
    });
    expect(draftsApi.uploadWorkspaceFile).toHaveBeenCalledWith("test-draft-123", file1, "");
    expect(draftsApi.uploadWorkspaceFile).toHaveBeenCalledWith("test-draft-123", file2, "");

    expect(await screen.findByText("fig1.png")).toBeInTheDocument();
    expect(await screen.findByText("fig2.jpg")).toBeInTheDocument();
    // main.tex and root references.bib must be excluded from project assets list
    expect(screen.queryByText("main.tex")).toBeNull();
    expect(screen.queryByText("references.bib")).toBeNull();
  });

  it("drops folder containing figures/arch.png and .DS_Store: skips .DS_Store, uploads arch.png to figures, refreshes workspaceFiles, and displays figures/arch.png", async () => {
    const fetchSpy = vi.spyOn(useWritingStore.getState(), "fetchWorkspaceFiles");
    const archFile = new File(["png-bytes"], "arch.png", { type: "image/png" });
    const dsStoreFile = new File(["junk"], ".DS_Store", { type: "application/octet-stream" });

    vi.mocked(draftsApi.uploadWorkspaceFile).mockResolvedValueOnce([
      { path: "figures/arch.png", name: "arch.png", type: "file", size: 256, is_text: false },
    ]);

    render(<DraftAssetManagementModal isOpen={true} onClose={vi.fn()} />);

    await waitFor(() => {
      expect(draftsApi.listWorkspaceFiles).toHaveBeenCalledWith("test-draft-123");
    });

    vi.mocked(draftsApi.listWorkspaceFiles).mockResolvedValueOnce([
      { path: "main.tex", name: "main.tex", type: "file", size: 120, is_text: true },
      {
        path: "figures",
        name: "figures",
        type: "directory",
        children: [
          {
            path: "figures/arch.png",
            name: "arch.png",
            type: "file",
            size: 256,
            is_text: false,
          },
        ],
      },
    ]);

    const figuresDirEntry = makeDirEntry("/figures", "figures", [
      makeFileEntry("/figures/arch.png", archFile),
      makeFileEntry("/figures/.DS_Store", dsStoreFile),
    ]);

    const dropzone = screen.getByTestId("asset-dropzone");
    fireEvent.drop(dropzone, {
      dataTransfer: {
        items: [{ webkitGetAsEntry: () => figuresDirEntry }],
        files: [],
      },
    });

    await waitFor(() => {
      expect(draftsApi.uploadWorkspaceFile).toHaveBeenCalledTimes(1);
    });
    expect(draftsApi.uploadWorkspaceFile).toHaveBeenCalledWith(
      "test-draft-123",
      archFile,
      "figures"
    );
    expect(fetchSpy).toHaveBeenCalledWith("test-draft-123");
    expect(await screen.findByText("figures/arch.png")).toBeInTheDocument();
    expect(screen.queryByText(/\.DS_Store/i)).toBeNull();
    expect(screen.queryByText(/Chèn vào bài/i)).toBeNull();

    fetchSpy.mockRestore();
  });

  it("drops a .zip archive to root targetDir and atomically rejects a folder containing bad.py with 0 upload calls", async () => {
    const zipFile = new File(["PK\x03\x04"], "bundle.zip", { type: "application/zip" });

    vi.mocked(draftsApi.uploadWorkspaceFile).mockResolvedValueOnce([
      { path: "figures/z1.png", name: "z1.png", type: "file", size: 512, is_text: false },
      { path: "sections/z2.tex", name: "z2.tex", type: "file", size: 256, is_text: true },
    ]);

    render(<DraftAssetManagementModal isOpen={true} onClose={vi.fn()} />);

    await waitFor(() => {
      expect(draftsApi.listWorkspaceFiles).toHaveBeenCalledWith("test-draft-123");
    });

    const dropzone = screen.getByTestId("asset-dropzone");

    // 1. Atomic rejection when folder contains unsupported bad.py -> 0 upload calls
    const goodImg = new File(["img"], "arch.png", { type: "image/png" });
    const badPy = new File(["print(1)"], "bad.py", { type: "text/x-python" });
    const badFolderEntry = makeDirEntry("/project", "project", [
      makeFileEntry("/project/arch.png", goodImg),
      makeFileEntry("/project/bad.py", badPy),
    ]);

    fireEvent.drop(dropzone, {
      dataTransfer: {
        items: [{ webkitGetAsEntry: () => badFolderEntry }],
        files: [],
      },
    });

    expect(await screen.findByText(/bad\.py/i)).toBeInTheDocument();
    expect(draftsApi.uploadWorkspaceFile).not.toHaveBeenCalled();

    // 2. Dropping a .zip calls uploadWorkspaceFile(draftId, zipFile, "") and refreshes workspaceFiles
    vi.mocked(draftsApi.listWorkspaceFiles).mockResolvedValueOnce([
      { path: "main.tex", name: "main.tex", type: "file", size: 120, is_text: true },
      {
        path: "figures",
        name: "figures",
        type: "directory",
        children: [
          { path: "figures/z1.png", name: "z1.png", type: "file", size: 512, is_text: false },
        ],
      },
      {
        path: "sections",
        name: "sections",
        type: "directory",
        children: [
          { path: "sections/z2.tex", name: "z2.tex", type: "file", size: 256, is_text: true },
        ],
      },
    ]);

    fireEvent.drop(dropzone, {
      dataTransfer: {
        items: [],
        files: [zipFile],
      },
    });

    await waitFor(() => {
      expect(draftsApi.uploadWorkspaceFile).toHaveBeenCalledTimes(1);
    });
    expect(draftsApi.uploadWorkspaceFile).toHaveBeenCalledWith("test-draft-123", zipFile, "");
    expect(await screen.findByText("figures/z1.png")).toBeInTheDocument();
    expect(await screen.findByText("sections/z2.tex")).toBeInTheDocument();
  });

  it("rejects invalid files synchronously before entering uploading state and validates only once", async () => {
    const assetUtils = await import("../lib/assetUtils");
    const validateSpy = vi.spyOn(assetUtils, "validateRepoUploadFiles");

    render(<DraftAssetManagementModal isOpen={true} onClose={vi.fn()} />);

    await waitFor(() => {
      expect(draftsApi.listWorkspaceFiles).toHaveBeenCalledWith("test-draft-123");
    });

    const badFile = new File(["#!/bin/sh"], "script.sh", { type: "text/x-shellscript" });
    const fileInput = screen.getByTestId("asset-file-input");

    fireEvent.change(fileInput, { target: { files: [badFile] } });

    expect(await screen.findByText(/script\.sh/i)).toBeInTheDocument();
    expect(draftsApi.uploadWorkspaceFile).not.toHaveBeenCalled();
    expect(validateSpy).toHaveBeenCalledTimes(1);

    validateSpy.mockRestore();
  });

  it("scopes uploads to assetModalTargetDir from store, displays target badge, and clears on close", async () => {
    vi.mocked(draftsApi.uploadWorkspaceFile).mockResolvedValue([
      {
        name: "diagram.png",
        path: "figures/sub/diagram.png",
        type: "file",
        size: 512,
      },
    ]);

    useWritingStore.getState().openAssetModal("/figures/sub/");
    expect(useWritingStore.getState().assetModalTargetDir).toBe("figures/sub");

    render(<DraftAssetManagementModal />);

    await waitFor(() => {
      expect(draftsApi.listWorkspaceFiles).toHaveBeenCalledWith("test-draft-123");
    });

    const badge = screen.getByTestId("upload-target-dir-badge");
    expect(badge).toHaveTextContent("Target: figures/sub/");

    const file = new File(["png-bytes"], "diagram.png", { type: "image/png" });
    fireEvent.change(screen.getByTestId("asset-file-input"), { target: { files: [file] } });

    await waitFor(() => {
      expect(draftsApi.uploadWorkspaceFile).toHaveBeenCalledWith(
        "test-draft-123",
        file,
        "figures/sub"
      );
    });

    useWritingStore.getState().closeAssetModal();
    expect(useWritingStore.getState().assetModalTargetDir).toBe("");
  });
});
