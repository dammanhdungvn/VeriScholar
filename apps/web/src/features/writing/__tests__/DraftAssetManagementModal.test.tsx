import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { DraftAssetManagementModal } from "../components/DraftAssetManagementModal";
import { draftsApi } from "../api/draftsApi";
import { useWritingStore } from "../stores/useWritingStore";

vi.mock("../api/draftsApi", () => ({
  draftsApi: {
    listAssets: vi.fn(),
    createAsset: vi.fn(),
  },
}));

describe("DraftAssetManagementModal", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useWritingStore.getState().reset();
    useWritingStore.setState({ activeDraftId: "test-draft-123" });
  });

  it("renders dropzone with multiple attribute on file input and no redundant empty state box when empty", async () => {
    vi.mocked(draftsApi.listAssets).mockResolvedValue({
      draft_id: "test-draft-123",
      items: [],
      total: 0,
    });

    render(<DraftAssetManagementModal isOpen={true} onClose={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByTestId("asset-dropzone")).toBeInTheDocument();
    });

    const fileInput = screen.getByTestId("asset-file-input") as HTMLInputElement;
    expect(fileInput).toBeInTheDocument();
    expect(fileInput.multiple).toBe(true);

    // Verify redundant bulky empty box is removed
    expect(screen.queryByText(/Chưa có asset nào trong bản thảo/i)).toBeNull();
  });

  it("supports batch uploading multiple files concurrently", async () => {
    vi.mocked(draftsApi.listAssets).mockResolvedValue({
      draft_id: "test-draft-123",
      items: [],
      total: 0,
    });

    vi.mocked(draftsApi.createAsset).mockImplementation(async (_draftId, payload) => ({
      id: `asset-${payload.filename}`,
      draft_id: "test-draft-123",
      asset_type: payload.asset_type || "image",
      filename: payload.filename,
      file_size_bytes: 512,
      storage_url: `/assets/${payload.filename}`,
      caption: payload.caption,
      latex_label: payload.latex_label,
      created_at: "2026-10-29T00:00:00Z",
    }));

    render(<DraftAssetManagementModal isOpen={true} onClose={vi.fn()} />);

    const fileInput = screen.getByTestId("asset-file-input");

    const file1 = new File(["dummy content 1"], "fig1.png", { type: "image/png" });
    const file2 = new File(["dummy content 2"], "fig2.jpg", { type: "image/jpeg" });

    fireEvent.change(fileInput, { target: { files: [file1, file2] } });

    await waitFor(() => {
      expect(draftsApi.createAsset).toHaveBeenCalledTimes(2);
    });

    expect(await screen.findByText("fig1.png")).toBeInTheDocument();
    expect(await screen.findByText("fig2.jpg")).toBeInTheDocument();
  });

  it("does not force caption or 'Chèn vào bài' CTA on upload, blocks unsupported folder files, and preserves repo paths + zip created_items", async () => {
    vi.mocked(draftsApi.listAssets).mockResolvedValue({
      draft_id: "draft-123",
      items: [],
      total: 0,
    });

    vi.mocked(draftsApi.createAsset).mockImplementation(async (draftId, payload) => {
      if (payload.filename === "bundle.zip") {
        const z1 = {
          id: "z1",
          draft_id: draftId,
          asset_type: "image" as const,
          filename: "figures/z1.png",
          file_size_bytes: 512,
          created_at: "2026-10-25T10:00:00Z",
        };
        const z2 = {
          id: "z2",
          draft_id: draftId,
          asset_type: "supplementary" as const,
          filename: "sections/z2.tex",
          file_size_bytes: 256,
          created_at: "2026-10-25T10:00:00Z",
        };
        return { ...z1, created_items: [z1, z2] };
      }
      return {
        id: `id-${payload.filename}`,
        draft_id: draftId,
        asset_type: payload.asset_type ?? "image",
        filename: payload.filename,
        file_size_bytes: 128,
        caption: payload.caption,
        created_at: "2026-10-25T10:00:00Z",
      };
    });

    render(<DraftAssetManagementModal isOpen={true} onClose={vi.fn()} />);

    const folderInput = await screen.findByTestId("asset-folder-input") as HTMLInputElement;
    expect(folderInput).toBeInTheDocument();

    // 1. Folder containing an unsupported .py file must be rejected cleanly without calling API
    const goodImg = new File(["img"], "arch.png", { type: "image/png" });
    Object.defineProperty(goodImg, "webkitRelativePath", { value: "figures/arch.png" });
    const badScript = new File(["print(1)"], "bad.py", { type: "text/x-python" });
    Object.defineProperty(badScript, "webkitRelativePath", { value: "scripts/bad.py" });

    fireEvent.change(folderInput, { target: { files: [goodImg, badScript] } });

    expect(await screen.findByText(/bad\.py/i)).toBeInTheDocument();
    expect(draftsApi.createAsset).not.toHaveBeenCalled();

    // 2. Valid repo folder (skipping .DS_Store, preserving relative paths, NO forced caption)
    const dsStore = new File(["ds"], ".DS_Store", { type: "application/octet-stream" });
    Object.defineProperty(dsStore, "webkitRelativePath", { value: "figures/.DS_Store" });
    const texSec = new File(["\\section{Intro}"], "intro.tex", { type: "text/x-tex" });
    Object.defineProperty(texSec, "webkitRelativePath", { value: "sections/intro.tex" });

    fireEvent.change(folderInput, { target: { files: [goodImg, texSec, dsStore] } });

    await waitFor(() => {
      expect(draftsApi.createAsset).toHaveBeenCalledTimes(2);
    });
    expect(draftsApi.createAsset).toHaveBeenCalledWith(
      "test-draft-123",
      expect.objectContaining({
        filename: "figures/arch.png",
        asset_type: "image",
      })
    );
    const firstPayload = vi.mocked(draftsApi.createAsset).mock.calls[0][1];
    expect(firstPayload.caption).toBeUndefined();
    expect(draftsApi.createAsset).toHaveBeenCalledWith(
      "test-draft-123",
      expect.objectContaining({
        filename: "sections/intro.tex",
        asset_type: "supplementary",
      })
    );
    expect(screen.queryByText(/Chèn vào bài/i)).toBeNull();
    expect(screen.queryByText(/Biểu đồ/i)).toBeNull();

    // 3. Zip upload expands created_items into list
    const fileInput = screen.getByTestId("asset-file-input") as HTMLInputElement;
    const zipFile = new File(["PK\x03\x04"], "bundle.zip", { type: "application/zip" });
    fireEvent.change(fileInput, { target: { files: [zipFile] } });

    expect(await screen.findByText("figures/z1.png")).toBeInTheDocument();
    expect(await screen.findByText("sections/z2.tex")).toBeInTheDocument();
  });
});
