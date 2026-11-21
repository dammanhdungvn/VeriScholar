import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { AddDocumentModal } from "../components/AddDocumentModal";
import type { DocumentListItem } from "@/types/document";

describe("AddDocumentModal", () => {
  const mockLibraryDocs: any[] = [
    {
      id: "doc-1",
      title: "Attention Is All You Need.pdf",
      filename: "Attention Is All You Need.pdf",
      status: "completed",
      is_persistent: true,
      created_at: "2026-10-25T00:00:00Z",
      updated_at: "2026-10-25T00:00:00Z",
    },
    {
      id: "doc-2",
      title: "Attention Is All You Need",
      filename: "attention.pdf",
      status: "completed",
      is_persistent: true,
      created_at: "2026-10-25T00:00:00Z",
      updated_at: "2026-10-25T00:00:00Z",
    },
    {
      id: "doc-3",
      title: "Temporary Scratch Paper",
      filename: "scratch.pdf",
      status: "completed",
      is_persistent: false, // Temporary session upload, should NOT appear in Library tab
      created_at: "2026-10-25T00:00:00Z",
      updated_at: "2026-10-25T00:00:00Z",
    },
    {
      id: "doc-4",
      title: "Selective Attention Improves Transformer",
      filename: "selective.pdf",
      status: "completed",
      is_persistent: true,
      created_at: "2026-10-25T00:00:00Z",
      updated_at: "2026-10-25T00:00:00Z",
    },
  ];

  it("deduplicates papers with identical normalized titles and filters out non-persistent docs", () => {
    render(
      <AddDocumentModal
        isOpen={true}
        onClose={vi.fn()}
        availableLibraryDocs={mockLibraryDocs as DocumentListItem[]}
        currentDocumentIds={[]}
        onAddByDocumentId={vi.fn()}
        onAddByUrl={vi.fn()}
      />
    );

    // Attention Is All You Need should only appear once (doc-1, doc-2 deduplicated)
    const attentionCards = screen.getAllByText(/Attention Is All You Need/i);
    expect(attentionCards.length).toBe(1);

    // Selective Attention should be in the document
    expect(screen.getByText("Selective Attention Improves Transformer")).toBeInTheDocument();

    // Temporary Scratch Paper with is_persistent = false should NOT be in the document
    expect(screen.queryByText("Temporary Scratch Paper")).toBeNull();
  });

  it("renders 3 tabs including 'Tải lên PDF' and allows uploading local PDF file", async () => {
    const handleAddByFile = vi.fn().mockResolvedValue(undefined);

    render(
      <AddDocumentModal
        isOpen={true}
        onClose={vi.fn()}
        availableLibraryDocs={mockLibraryDocs as DocumentListItem[]}
        currentDocumentIds={[]}
        onAddByDocumentId={vi.fn()}
        onAddByUrl={vi.fn()}
        onAddByFile={handleAddByFile}
      />
    );

    // Tab 1: Thư viện, Tab 2: Tải lên PDF, Tab 3: Đường dẫn (URL)
    const uploadTabBtn = screen.getByRole("button", { name: /Tải lên PDF/i });
    expect(uploadTabBtn).toBeInTheDocument();

    fireEvent.click(uploadTabBtn);

    const fileInput = screen.getByTestId("session-pdf-file-input");
    expect(fileInput).toBeInTheDocument();

    const pdfFile = new File(["dummy pdf bytes"], "quantum_transformers.pdf", {
      type: "application/pdf",
    });

    fireEvent.change(fileInput, { target: { files: [pdfFile] } });

    await waitFor(() => {
      expect(handleAddByFile).toHaveBeenCalledWith(pdfFile);
    });
  });

  it("provides search filtering in 'Thư viện' tab and online paper discovery in 'Tìm bài báo' tab", async () => {
    const { discoveryApi } = await import("@/features/discovery/api/discoveryApi");
    const searchSpy = vi.spyOn(discoveryApi, "search").mockResolvedValue([
      {
        title: "Learning Phrase Representations using RNN Encoder-Decoder",
        authors: ["Kyunghyun Cho", "Yoshua Bengio"],
        publication_year: 2014,
        venue: "EMNLP 2014",
        doi: "10.3115/v1/d14-1179",
        arxiv_id: "1406.1078",
        abstract: "RNN encoder-decoder model.",
        access_status: "open_access_pdf",
        pdf_url: "https://aclanthology.org/D14-1179.pdf",
      },
    ]);
    const handleAddByPaper = vi.fn().mockResolvedValue(undefined);

    render(
      <AddDocumentModal
        isOpen={true}
        onClose={vi.fn()}
        availableLibraryDocs={mockLibraryDocs as DocumentListItem[]}
        currentDocumentIds={[]}
        onAddByDocumentId={vi.fn()}
        onAddByUrl={vi.fn()}
        onAddByPaper={handleAddByPaper}
      />
    );

    // 1. Library tab search input filters docs immediately
    const libSearchInput = screen.getByTestId("library-modal-search-input");
    fireEvent.change(libSearchInput, { target: { value: "Selective" } });
    expect(screen.getByText("Selective Attention Improves Transformer")).toBeInTheDocument();
    expect(screen.queryByText(/Attention Is All You Need/i)).not.toBeInTheDocument();

    // 2. Switch to 'Tìm bài báo' tab and run discovery search
    const searchTabBtn = screen.getByRole("button", { name: /Tìm bài báo/i });
    fireEvent.click(searchTabBtn);

    const paperSearchInput = screen.getByTestId("paper-modal-search-input");
    fireEvent.change(paperSearchInput, { target: { value: "RNN Encoder-Decoder" } });
    fireEvent.submit(paperSearchInput.closest("form")!);

    await waitFor(() => {
      expect(searchSpy).toHaveBeenCalledWith("RNN Encoder-Decoder", 15);
      expect(
        screen.getByText("Learning Phrase Representations using RNN Encoder-Decoder")
      ).toBeInTheDocument();
    });

    const addPaperBtn = screen.getByRole("button", { name: /Thêm vào phiên/i });
    fireEvent.click(addPaperBtn);

    await waitFor(() => {
      expect(handleAddByPaper).toHaveBeenCalledWith(
        expect.objectContaining({
          title: "Learning Phrase Representations using RNN Encoder-Decoder",
          pdf_url: "https://aclanthology.org/D14-1179.pdf",
        })
      );
    });
  });
});
