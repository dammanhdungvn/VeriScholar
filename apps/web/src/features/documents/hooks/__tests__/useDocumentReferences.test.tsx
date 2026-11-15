import { renderHook, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useDocumentReferences } from "../useDocumentQueries";
import { documentsApi } from "../../api/documentsApi";
import type { DocumentReferenceItem } from "@/types/document";

vi.mock("../../api/documentsApi", () => ({
  documentsApi: {
    getReferences: vi.fn(),
    extractReferences: vi.fn(),
  },
}));

function createWrapper() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });

  return ({ children }: { children: React.ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
}

describe("useDocumentReferences hook (Bug 6-FE)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("calls getReferences first and loads persisted access_status and PDF sources without calling extractReferences", async () => {
    const persistedReferences = [
      {
        ref_index: 1,
        raw_text: "Attention Is All You Need",
        parsed_title: "Attention Is All You Need",
        parsed_authors: ["Vaswani et al."],
        parsed_year: 2017,
        arxiv_id: "1706.03762",
        doi: "10.48550/arXiv.1706.03762",
        access_status: "open_access_pdf",
        pdf_url: "https://arxiv.org/pdf/1706.03762.pdf",
        open_access_pdf_url: "https://arxiv.org/pdf/1706.03762.pdf",
        landing_url: "https://arxiv.org/abs/1706.03762",
        sources: ["arXiv"],
        is_in_session: false,
      },
    ];

    vi.mocked(documentsApi.getReferences).mockResolvedValueOnce({
      document_id: "doc-123",
      total_references: 1,
      references: persistedReferences as any,
    });

    const { result } = renderHook(() => useDocumentReferences("doc-123"), {
      wrapper: createWrapper(),
    });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });

    expect(documentsApi.getReferences).toHaveBeenCalledWith("doc-123");
    expect(documentsApi.extractReferences).not.toHaveBeenCalled();

    expect((result.current.data?.references[0] as DocumentReferenceItem).access_status).toBe("open_access_pdf");
    expect((result.current.data?.references[0] as DocumentReferenceItem).pdf_url).toBe("https://arxiv.org/pdf/1706.03762.pdf");
  });

  it("falls back to extractReferences when getReferences returns 0 references", async () => {
    vi.mocked(documentsApi.getReferences).mockResolvedValueOnce({
      document_id: "doc-unextracted",
      total_references: 0,
      references: [],
    });

    vi.mocked(documentsApi.extractReferences).mockResolvedValueOnce({
      document_id: "doc-unextracted",
      total_extracted: 1,
      references: [
        {
          ref_index: 1,
          raw_text: "Raw Unextracted Citation",
          parsed: {
            title: "Raw Citation",
            authors: ["Author X"],
            year: 2020,
            arxiv_id: null,
            doi: null,
          },
        },
      ] as any,
    });

    const { result } = renderHook(() => useDocumentReferences("doc-unextracted"), {
      wrapper: createWrapper(),
    });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });

    expect(documentsApi.getReferences).toHaveBeenCalledWith("doc-unextracted");
    expect(documentsApi.extractReferences).toHaveBeenCalledWith("doc-unextracted");
    expect(result.current.data?.references.length).toBe(1);
  });

  it("falls back to extractReferences when getReferences rejects with an error", async () => {
    vi.mocked(documentsApi.getReferences).mockRejectedValueOnce(new Error("404 Not Found"));

    vi.mocked(documentsApi.extractReferences).mockResolvedValueOnce({
      document_id: "doc-fallback",
      total_extracted: 1,
      references: [
        {
          ref_index: 1,
          raw_text: "Fallback Ref",
          parsed: {
            title: "Fallback Title",
            authors: [],
            year: 2019,
          },
        },
      ] as any,
    });

    const { result } = renderHook(() => useDocumentReferences("doc-fallback"), {
      wrapper: createWrapper(),
    });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });

    expect(documentsApi.getReferences).toHaveBeenCalledWith("doc-fallback");
    expect(documentsApi.extractReferences).toHaveBeenCalledWith("doc-fallback");
  });
});
