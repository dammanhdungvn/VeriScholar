import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { SmartReferenceDrawer } from "../components/SmartReferenceDrawer";
import { documentsApi } from "@/features/documents/api/documentsApi";
import { sessionsApi } from "@/features/sessions/api/sessionsApi";

vi.mock("@/features/documents/api/documentsApi", () => ({
  documentsApi: {
    getReferences: vi.fn(),
    resolveReferences: vi.fn(),
    toggleReferenceStar: vi.fn(),
  },
}));

vi.mock("@/features/sessions/api/sessionsApi", () => ({
  sessionsApi: {
    ingestReference: vi.fn(),
    removeDocumentFromSession: vi.fn(),
  },
}));

describe("SmartReferenceGuardAndResolution", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("auto-resolves references in batches prioritizing visible page, shows progress, and updates badges live", async () => {
    const unverifiedRefs = [
      {
        ref_index: 1,
        raw_text: "Ref 1 raw text",
        parsed_title: "Paper One",
        parsed_authors: ["Author A"],
        parsed_year: 2021,
        doi: "10.1000/1",
        access_status: "unverified",
        pdf_url: null,
        landing_url: "https://doi.org/10.1000/1",
        is_in_session: false,
        resolved_document_id: null,
      },
      {
        ref_index: 2,
        raw_text: "Ref 2 raw text",
        parsed_title: "Paper Two",
        parsed_authors: ["Author B"],
        parsed_year: 2022,
        doi: "10.1000/2",
        access_status: "unverified",
        pdf_url: null,
        landing_url: "https://doi.org/10.1000/2",
        is_in_session: false,
        resolved_document_id: null,
      },
      {
        ref_index: 3,
        raw_text: "Ref 3 raw text",
        parsed_title: "Paper Three",
        parsed_authors: ["Author C"],
        parsed_year: 2023,
        doi: "10.1000/3",
        access_status: "unverified",
        pdf_url: null,
        landing_url: "https://doi.org/10.1000/3",
        is_in_session: false,
        resolved_document_id: null,
      },
      {
        ref_index: 4,
        raw_text: "Ref 4 raw text",
        parsed_title: "Paper Four",
        parsed_authors: ["Author D"],
        parsed_year: 2024,
        doi: "10.1000/4",
        access_status: "unverified",
        pdf_url: null,
        landing_url: "https://doi.org/10.1000/4",
        is_in_session: false,
        resolved_document_id: null,
      },
    ];

    vi.mocked(documentsApi.getReferences).mockResolvedValueOnce({
      document_id: "doc-auto-res",
      total_references: 4,
      references: unverifiedRefs as any,
    });

    let resolveBatch1: (val: any) => void = () => {};
    const batch1Promise = new Promise((resolve) => {
      resolveBatch1 = resolve;
    });

    let resolveBatch2: (val: any) => void = () => {};
    const batch2Promise = new Promise((resolve) => {
      resolveBatch2 = resolve;
    });

    vi.mocked(documentsApi.resolveReferences)
      .mockImplementationOnce(() => batch1Promise as any)
      .mockImplementationOnce(() => batch2Promise as any);

    render(
      <SmartReferenceDrawer
        isOpen={true}
        onClose={vi.fn()}
        documentId="doc-auto-res"
        sessionId="sess-1"
        pageSize={2}
      />
    );

    // Initial load: getReferences called
    await waitFor(() => {
      expect(documentsApi.getReferences).toHaveBeenCalledWith("doc-auto-res", "sess-1");
    });

    // Visible page items [1, 2] must be called first
    await waitFor(() => {
      expect(documentsApi.resolveReferences).toHaveBeenCalled();
    });

    const firstCallArgs = vi.mocked(documentsApi.resolveReferences).mock.calls[0];
    expect(firstCallArgs[0]).toBe("doc-auto-res");
    expect(firstCallArgs[1]?.refIndices).toEqual([1, 2]);

    // Progress indicator is visible while resolving
    expect(screen.getByText(/Đang kiểm tra PDF công khai: 0\/4/i)).toBeInTheDocument();

    // Now resolve first batch with updated access_status
    resolveBatch1({
      document_id: "doc-auto-res",
      total_resolved: 2,
      references: [
        {
          ref_index: 1,
          raw_text: "Ref 1 raw text",
          title: "Paper One",
          parsed_title: "Paper One",
          access_status: "open_access_pdf",
          pdf_url: "https://arxiv.org/pdf/1.pdf",
          open_access_pdf_url: "https://arxiv.org/pdf/1.pdf",
          landing_url: "https://doi.org/10.1000/1",
          sources: ["OpenAlex"],
        },
        {
          ref_index: 2,
          raw_text: "Ref 2 raw text",
          title: "Paper Two",
          parsed_title: "Paper Two",
          access_status: "paywalled",
          pdf_url: null,
          landing_url: "https://doi.org/10.1000/2",
          sources: ["Crossref"],
        },
      ],
    });

    await waitFor(() => {
      expect(screen.getByText("OPEN ACCESS")).toBeInTheDocument();
      expect(screen.getByText("PAYWALLED")).toBeInTheDocument();
    });

    // Second batch called with remaining off-screen indices [3, 4]
    await waitFor(() => {
      expect(documentsApi.resolveReferences).toHaveBeenCalledTimes(2);
    });

    const secondCallArgs = vi.mocked(documentsApi.resolveReferences).mock.calls[1];
    expect(secondCallArgs[1]?.refIndices).toEqual([3, 4]);

    resolveBatch2({
      document_id: "doc-auto-res",
      total_resolved: 2,
      references: [
        {
          ref_index: 3,
          raw_text: "Ref 3 raw text",
          title: "Paper Three",
          parsed_title: "Paper Three",
          access_status: "no_public_pdf",
          pdf_url: null,
        },
        {
          ref_index: 4,
          raw_text: "Ref 4 raw text",
          title: "Paper Four",
          parsed_title: "Paper Four",
          access_status: "open_access_pdf",
          pdf_url: "https://arxiv.org/pdf/4.pdf",
        },
      ],
    });

    await waitFor(() => {
      expect(screen.queryByTestId("resolution-progress-indicator")).not.toBeInTheDocument();
    });
  });

  it("locks + Ingest and ★ controls for non-PDF references while keeping external links clickable and allows unstarring for legacy starred items", async () => {
    const references = [
      {
        ref_index: 1,
        raw_text: "Ref 1",
        parsed_title: "Paywalled Paper",
        access_status: "paywalled",
        pdf_url: null,
        landing_url: "https://doi.org/10.1000/paywalled",
        is_starred: false,
        is_in_session: false,
      },
      {
        ref_index: 2,
        raw_text: "Ref 2",
        parsed_title: "No Public PDF Paper",
        access_status: "no_public_pdf",
        pdf_url: null,
        landing_url: "https://doi.org/10.1000/nopdf",
        is_starred: false,
        is_in_session: false,
      },
      {
        ref_index: 3,
        raw_text: "Ref 3",
        parsed_title: "Abstract Only Paper",
        access_status: "abstract_only",
        pdf_url: null,
        landing_url: "https://doi.org/10.1000/abstract",
        is_starred: false,
        is_in_session: false,
      },
      {
        ref_index: 4,
        raw_text: "Ref 4",
        parsed_title: "Unverified Paper",
        access_status: "unverified",
        pdf_url: null,
        landing_url: "https://doi.org/10.1000/unverified",
        is_starred: false,
        is_in_session: false,
      },
      {
        ref_index: 5,
        raw_text: "Ref 5",
        parsed_title: "Open Access Paper",
        access_status: "open_access_pdf",
        pdf_url: "https://example.com/oa.pdf",
        open_access_pdf_url: "https://example.com/oa.pdf",
        landing_url: "https://doi.org/10.1000/oa",
        is_starred: false,
        is_in_session: false,
      },
      {
        ref_index: 6,
        raw_text: "Ref 6",
        parsed_title: "Legacy Starred Stub",
        access_status: "no_public_pdf",
        pdf_url: null,
        landing_url: "https://doi.org/10.1000/legacy",
        is_starred: true,
        is_in_session: false,
      },
    ];

    vi.mocked(documentsApi.getReferences).mockResolvedValueOnce({
      document_id: "doc-guard",
      total_references: 6,
      references: references as any,
    });

    render(
      <SmartReferenceDrawer
        isOpen={true}
        onClose={vi.fn()}
        documentId="doc-guard"
        sessionId="sess-1"
      />
    );

    await waitFor(() => {
      expect(screen.getByText("Paywalled Paper")).toBeInTheDocument();
    });

    // Check rows 1 to 4: BOTH Ingest and Star buttons must be disabled
    for (const idx of [1, 2, 3, 4]) {
      const ingestBtn = screen.getByTestId(`ingest-ref-btn-${idx}`);
      const starBtn = screen.getByTestId(`ref-star-btn-${idx}`);

      expect(ingestBtn).toBeDisabled();
      expect(starBtn).toBeDisabled();

      // Clicking disabled buttons must not trigger API calls
      fireEvent.click(ingestBtn);
      fireEvent.click(starBtn);
    }
    expect(sessionsApi.ingestReference).not.toHaveBeenCalled();
    expect(documentsApi.toggleReferenceStar).not.toHaveBeenCalled();

    // Check external link is rendered and clickable for non-PDF reference
    const paywalledRow = screen.getByTestId("ref-row-1");
    const extLink = paywalledRow.querySelector("a[href='https://doi.org/10.1000/paywalled']");
    expect(extLink).toBeInTheDocument();

    // Verify strictly NO file input or manual upload control in rows
    expect(paywalledRow.querySelector("input[type='file']")).toBeNull();
    expect(screen.queryByText(/Upload PDF|Tải lên PDF/i)).not.toBeInTheDocument();

    // Row 5: Open Access paper must have BOTH enabled
    const oaIngestBtn = screen.getByTestId("ingest-ref-btn-5");
    const oaStarBtn = screen.getByTestId("ref-star-btn-5");
    expect(oaIngestBtn).not.toBeDisabled();
    expect(oaStarBtn).not.toBeDisabled();

    // Row 6: Legacy starred stub must have star button ENABLED so user can unstar!
    const legacyStarBtn = screen.getByTestId("ref-star-btn-6");
    expect(legacyStarBtn).not.toBeDisabled();

    vi.mocked(documentsApi.toggleReferenceStar).mockResolvedValueOnce({
      document_id: "doc-guard",
      is_starred: false,
      starred_at: null,
      folder_id: null,
      graph_extraction_status: "pruned",
    });

    fireEvent.click(legacyStarBtn);
    expect(documentsApi.toggleReferenceStar).toHaveBeenCalledWith("doc-guard", 6);
  });

  it("triggers onReextract and dispatches forced batched resolution on 'Phân giải lại'", async () => {
    const onReextract = vi.fn().mockResolvedValue(undefined);
    const initialRefs = [
      {
        ref_index: 1,
        raw_text: "Ref 1",
        parsed_title: "Paper To Reextract",
        access_status: "paywalled",
        pdf_url: null,
        is_in_session: false,
      },
      {
        ref_index: 2,
        raw_text: "Ref 2",
        parsed_title: "Already Open Paper",
        access_status: "open_access_pdf",
        pdf_url: "https://example.com/initial.pdf",
        is_in_session: false,
      },
    ];

    vi.mocked(documentsApi.getReferences).mockResolvedValue({
      document_id: "doc-reextract",
      total_references: 1,
      references: initialRefs as any,
    });

    vi.mocked(documentsApi.resolveReferences).mockResolvedValue({
      document_id: "doc-reextract",
      total_resolved: 1,
      references: [
        {
          ref_index: 1,
          raw_text: "Ref 1",
          title: "Paper To Reextract",
          access_status: "open_access_pdf",
          pdf_url: "https://example.com/reextracted.pdf",
        } as any,
      ],
    });

    render(
      <SmartReferenceDrawer
        isOpen={true}
        onClose={vi.fn()}
        documentId="doc-reextract"
        sessionId="sess-1"
        onReextract={onReextract}
      />
    );

    await waitFor(() => {
      expect(screen.getByText("Paper To Reextract")).toBeInTheDocument();
    });

    const reextractBtn = screen.getByRole("button", {
      name: /Bóc tách lại|Phân giải lại/i,
    });
    fireEvent.click(reextractBtn);

    await waitFor(() => {
      expect(onReextract).toHaveBeenCalled();
    });

    await waitFor(() => {
      expect(documentsApi.resolveReferences).toHaveBeenCalledWith(
        "doc-reextract",
        expect.objectContaining({
          refIndices: [1],
          forceRefresh: true,
        })
      );
    });
  });

  it("aborts in-flight resolution when closing drawer or switching documentId", async () => {
    let capturedSignal: AbortSignal | undefined;
    vi.mocked(documentsApi.getReferences).mockResolvedValue({
      document_id: "doc-doc1",
      total_references: 1,
      references: [
        {
          ref_index: 1,
          raw_text: "Ref 1",
          parsed_title: "Pending Resolution",
          access_status: "unverified",
          pdf_url: null,
          is_in_session: false,
        } as any,
      ],
    });

    vi.mocked(documentsApi.resolveReferences).mockImplementation((_docId, options) => {
      capturedSignal = options?.signal;
      return new Promise(() => {}); // never resolves to simulate in-flight
    });

    const { rerender } = render(
      <SmartReferenceDrawer
        isOpen={true}
        onClose={vi.fn()}
        documentId="doc-doc1"
        sessionId="sess-1"
      />
    );

    await waitFor(() => {
      expect(documentsApi.resolveReferences).toHaveBeenCalled();
    });

    expect(capturedSignal).toBeDefined();
    expect(capturedSignal?.aborted).toBe(false);

    // Closing the drawer must abort the signal
    rerender(
      <SmartReferenceDrawer
        isOpen={false}
        onClose={vi.fn()}
        documentId="doc-doc1"
        sessionId="sess-1"
      />
    );

    expect(capturedSignal?.aborted).toBe(true);

    // Switching documentId must also abort any in-flight requests and prevent stale updates
    let capturedSignal2: AbortSignal | undefined;
    const latePromise = new Promise(() => {});

    vi.mocked(documentsApi.resolveReferences).mockImplementation((docId, options) => {
      if (docId === "doc-doc2") {
        capturedSignal2 = options?.signal;
        return latePromise as any;
      }
      return new Promise(() => {});
    });

    vi.mocked(documentsApi.getReferences).mockResolvedValue({
      document_id: "doc-doc2",
      total_references: 1,
      references: [
        {
          ref_index: 1,
          raw_text: "Ref 1 on Doc 2",
          parsed_title: "Doc 2 Ref",
          access_status: "unverified",
          pdf_url: null,
          is_in_session: false,
        } as any,
      ],
    });

    rerender(
      <SmartReferenceDrawer
        isOpen={true}
        onClose={vi.fn()}
        documentId="doc-doc2"
        sessionId="sess-1"
      />
    );

    await waitFor(() => {
      expect(capturedSignal2).toBeDefined();
    });
    expect(capturedSignal2?.aborted).toBe(false);

    // Switch to doc-doc3 while doc-doc2 is still in flight
    rerender(
      <SmartReferenceDrawer
        isOpen={true}
        onClose={vi.fn()}
        documentId="doc-doc3"
        sessionId="sess-1"
      />
    );

    expect(capturedSignal2?.aborted).toBe(true);
  });

  it("displays clear ingestError banner when reference ingest returns 422 REFERENCE_NO_PUBLIC_PDF", async () => {
    const oaRef = {
      ref_index: 1,
      raw_text: "Ref 1",
      parsed_title: "Seemingly OA Paper",
      access_status: "open_access_pdf",
      pdf_url: "https://example.com/dead.pdf",
      open_access_pdf_url: "https://example.com/dead.pdf",
      is_in_session: false,
    };

    vi.mocked(documentsApi.getReferences).mockResolvedValueOnce({
      document_id: "doc-err",
      total_references: 1,
      references: [oaRef as any],
    });

    vi.mocked(sessionsApi.ingestReference).mockRejectedValueOnce({
      detail: {
        code: "REFERENCE_NO_PUBLIC_PDF",
        message:
          "Tài liệu tham khảo này không có bản PDF công khai nên không thể ingest vào phiên đọc hoặc lưu thư viện.",
      },
    });

    render(
      <SmartReferenceDrawer
        isOpen={true}
        onClose={vi.fn()}
        documentId="doc-err"
        sessionId="sess-err"
      />
    );

    await waitFor(() => {
      expect(screen.getByText("Seemingly OA Paper")).toBeInTheDocument();
    });

    const ingestBtn = screen.getByTestId("ingest-ref-btn-1");
    fireEvent.click(ingestBtn);

    await waitFor(() => {
      expect(screen.getByTestId("ingest-error-banner")).toBeInTheDocument();
      expect(
        screen.getByText(
          "Tài liệu tham khảo này không có bản PDF công khai nên không thể ingest vào phiên đọc hoặc lưu thư viện."
        )
      ).toBeInTheDocument();
    });
  });

  it("surfaces clean error state/message banner when batch resolution fails with HTTP 5xx error", async () => {
    const unverifiedRef = {
      ref_index: 1,
      raw_text: "Ref 1 raw text",
      parsed_title: "Paper To Resolve",
      parsed_authors: ["Author A"],
      parsed_year: 2021,
      access_status: "unverified",
      pdf_url: null,
      is_in_session: false,
    };

    vi.mocked(documentsApi.getReferences).mockResolvedValueOnce({
      document_id: "doc-5xx",
      total_references: 1,
      references: [unverifiedRef as any],
    });

    vi.mocked(documentsApi.resolveReferences).mockRejectedValueOnce(
      new Error("HTTP 502 Bad Gateway: Upstream scholarly provider timeout")
    );

    render(
      <SmartReferenceDrawer
        isOpen={true}
        onClose={vi.fn()}
        documentId="doc-5xx"
        sessionId="sess-1"
      />
    );

    await waitFor(() => {
      expect(screen.getByText("Paper To Resolve")).toBeInTheDocument();
    });

    await waitFor(() => {
      expect(
        screen.getByText(/HTTP 502 Bad Gateway|Không thể phân giải|Failed to resolve/i)
      ).toBeInTheDocument();
    });
  });
});
