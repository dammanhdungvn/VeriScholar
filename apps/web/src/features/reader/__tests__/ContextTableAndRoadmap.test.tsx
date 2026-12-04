import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { SmartReferenceDrawer } from "../components/SmartReferenceDrawer";
import { ReferenceListModal } from "../components/ReferenceListModal";
import { BridgeHintCard } from "../components/BridgeHintCard";
import { documentsApi } from "@/features/documents/api/documentsApi";
import { sessionsApi } from "@/features/sessions/api/sessionsApi";
import { useReaderStore } from "../stores/useReaderStore";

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
    ingestReferences: vi.fn(),
    removeDocumentFromSession: vi.fn(),
  },
}));

describe("BridgeHintCard Component", () => {
  const defaultProps = {
    refIndex: 3,
    conceptName: "Cơ chế Tự Chú Ý (Self-Attention)",
    paperTitle: "Attention Is All You Need",
    authors: "Vaswani et al.",
    year: 2017,
    reason: "Bài báo hiện tại áp dụng Transformer nhưng không giải thích chi tiết ma trận Q, K, V.",
    canIngest: true,
    onIngest: vi.fn(),
    onDismiss: vi.fn(),
    isIngesting: false,
  };

  it("renders Amber badge and displays concept, paper title, and reason", () => {
    render(<BridgeHintCard {...defaultProps} />);

    // 1. Amber badge
    expect(
      screen.getByText(/GỢI Ý LỘ TRÌNH HỌC TUẦN TỰ \(A → B → C → D\)/i)
    ).toBeInTheDocument();

    // 2. Paper title & Ref index
    expect(screen.getByText(/Attention Is All You Need/i)).toBeInTheDocument();
    expect(screen.getAllByText(/\[3\]/i).length).toBeGreaterThan(0);

    // 3. Concept name
    expect(
      screen.getByText(/Cơ chế Tự Chú Ý \(Self-Attention\)/i)
    ).toBeInTheDocument();

    // 4. Reason
    expect(
      screen.getByText(/áp dụng Transformer nhưng không giải thích chi tiết/i)
    ).toBeInTheDocument();
  });

  it("triggers onIngest when clicking [➕ Nạp bài [k] vào phiên chat này]", () => {
    const onIngest = vi.fn();
    render(<BridgeHintCard {...defaultProps} onIngest={onIngest} />);

    const ingestBtn = screen.getByRole("button", {
      name: /Nạp bài.*\[3\].*vào phiên chat/i,
    });
    fireEvent.click(ingestBtn);
    expect(onIngest).toHaveBeenCalledTimes(1);
  });

  it("triggers onDismiss when clicking [Bỏ qua]", () => {
    const onDismiss = vi.fn();
    render(<BridgeHintCard {...defaultProps} onDismiss={onDismiss} />);

    const dismissBtn = screen.getByRole("button", { name: /Bỏ qua/i });
    fireEvent.click(dismissBtn);
    expect(onDismiss).toHaveBeenCalledTimes(1);
  });

  it("disables ingest button and shows loading state when isIngesting is true", () => {
    render(<BridgeHintCard {...defaultProps} isIngesting={true} />);

    const ingestBtn = screen.getByRole("button", {
      name: /Đang nạp|Nạp bài/i,
    });
    expect(ingestBtn).toBeDisabled();
  });

  it("disables ingest button when canIngest is false", () => {
    render(<BridgeHintCard {...defaultProps} canIngest={false} />);

    const ingestBtn = screen.getByRole("button", {
      name: /Nạp bài/i,
    });
    expect(ingestBtn).toBeDisabled();
  });
});

describe("SmartReferenceDrawer 5-Column Paginated Table", () => {
  const mockReferences = [
    {
      ref_index: 1,
      raw_text: "Vaswani et al. (2017). Attention is all you need.",
      parsed_title: "Attention Is All You Need",
      parsed_authors: ["Vaswani et al."],
      parsed_year: 2017,
      doi: "10.48550/arXiv.1706.03762",
      arxiv_id: "1706.03762",
      access_status: "open_access_pdf",
      pdf_url: "https://arxiv.org/pdf/1706.03762.pdf",
      landing_url: "https://arxiv.org/abs/1706.03762",
      is_in_session: false,
      resolved_document_id: null,
    },
    {
      ref_index: 2,
      raw_text: "He et al. (2016). Deep Residual Learning for Image Recognition.",
      parsed_title: "Deep Residual Learning for Image Recognition",
      parsed_authors: ["He et al."],
      parsed_year: 2016,
      doi: "10.1109/CVPR.2016.90",
      arxiv_id: "1512.03385",
      access_status: "paywalled",
      pdf_url: null,
      landing_url: "https://doi.org/10.1109/CVPR.2016.90",
      is_in_session: true,
      resolved_document_id: "doc-he-2016",
    },
    {
      ref_index: 3,
      raw_text: "Goodfellow et al. (2014). Generative Adversarial Networks.",
      parsed_title: "Generative Adversarial Nets",
      parsed_authors: ["Goodfellow et al."],
      parsed_year: 2014,
      doi: null,
      arxiv_id: "1406.2661",
      access_status: "open_access_pdf",
      pdf_url: "https://arxiv.org/pdf/1406.2661.pdf",
      landing_url: "https://arxiv.org/abs/1406.2661",
      is_in_session: false,
      resolved_document_id: null,
    },
  ];

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders 5 columns properly with standardized English keywords, badges, and actions", () => {
    render(
      <SmartReferenceDrawer
        isOpen={true}
        onClose={vi.fn()}
        documentId="source-doc-id"
        sessionId="active-session-id"
        references={mockReferences as any}
      />
    );

    // Verify 5 column headers exist
    expect(screen.getByRole("columnheader", { name: /^Document$/i })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: /^Authors$/i })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: /^Year$/i })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: /^Status$/i })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: /^Actions$/i })).toBeInTheDocument();

    // Column 1: Document details
    expect(screen.getByText(/Attention Is All You Need/i)).toBeInTheDocument();
    expect(screen.getByText(/\[1\]/i)).toBeInTheDocument();
    expect(screen.queryByText(/arXiv: 1706\.03762/i)).not.toBeInTheDocument();

    // Column 2: Authors
    expect(screen.getByText("Vaswani et al.")).toBeInTheDocument();
    expect(screen.getByText("He et al.")).toBeInTheDocument();

    // Column 3: Year
    expect(screen.getByText("2017")).toBeInTheDocument();
    expect(screen.getByText("2016")).toBeInTheDocument();

    // Column 4: Standardized English status badges
    // Ref 1 (open access, not in session) -> OPEN ACCESS
    expect(screen.getAllByText("OPEN ACCESS").length).toBeGreaterThan(0);
    // Ref 2 (in session) -> IN SESSION takes precedence
    expect(screen.getByText("IN SESSION")).toBeInTheDocument();

    // Column 5: Action buttons (icon-only for compact table density, accessible via aria-label)
    const ingestButtons = screen.getAllByRole("button", { name: /Ingest/i });
    expect(ingestButtons.length).toBeGreaterThan(0);
    ingestButtons.forEach((btn) => expect(btn.textContent?.trim()).toBe(""));

    const removeButtons = screen.getAllByRole("button", { name: /Remove/i });
    expect(removeButtons.length).toBeGreaterThan(0);
    removeButtons.forEach((btn) => expect(btn.textContent?.trim()).toBe(""));

    // External link
    const links = screen.getAllByRole("link");
    const arxivLink = links.find((l) => l.getAttribute("href")?.includes("arxiv.org"));
    expect(arxivLink).toBeInTheDocument();
  });

  it("renders pagination controls and supports page size changes", () => {
    const manyReferences = Array.from({ length: 25 }, (_, i) => ({
      ref_index: i + 1,
      raw_text: `Author ${i + 1} (2020). Paper Title ${i + 1}.`,
      parsed_title: `Paper Title ${i + 1}`,
      parsed_authors: [`Author ${i + 1}`],
      parsed_year: 2020,
      doi: `10.1000/ref${i + 1}`,
      arxiv_id: null,
      access_status: "open_access_pdf",
      pdf_url: null,
      landing_url: `https://doi.org/10.1000/ref${i + 1}`,
      is_in_session: false,
      resolved_document_id: null,
    }));

    render(
      <SmartReferenceDrawer
        isOpen={true}
        onClose={vi.fn()}
        documentId="source-doc-id"
        sessionId="active-session-id"
        references={manyReferences as any}
      />
    );

    // Default pageSize is 10: page 1 shows Paper Title 1 to 10
    expect(screen.getByText("Paper Title 1")).toBeInTheDocument();
    expect(screen.getByText("Paper Title 10")).toBeInTheDocument();
    expect(screen.queryByText("Paper Title 11")).not.toBeInTheDocument();

    // Compact pagination info & icon-only Prev/Next (no redundant footer Close button)
    expect(screen.getByTestId("ref-pagination-info")).toHaveTextContent(/1–10\s*\/\s*25/);
    expect(screen.queryByTestId("close-drawer-footer-btn")).not.toBeInTheDocument();

    // Click Next (icon-only)
    const nextBtn = screen.getByTestId("ref-pagination-next");
    expect(nextBtn.textContent?.trim()).toBe("");
    fireEvent.click(nextBtn);

    // Page 2 shows Paper Title 11 to 20
    expect(screen.getByText("Paper Title 11")).toBeInTheDocument();
    expect(screen.queryByText("Paper Title 1")).not.toBeInTheDocument();

    // Change page size to 20
    const pageSizeSelect = screen.getByRole("combobox", { name: /Rows per page/i });
    fireEvent.change(pageSizeSelect, { target: { value: "20" } });

    // Page resets to 1, showing 20 items
    expect(screen.getByText("Paper Title 1")).toBeInTheDocument();
    expect(screen.getByText("Paper Title 20")).toBeInTheDocument();
    expect(screen.queryByText("Paper Title 21")).not.toBeInTheDocument();
  });

  it("filters reference list quickly via search input (title, author, DOI/arXiv)", () => {
    render(
      <SmartReferenceDrawer
        isOpen={true}
        onClose={vi.fn()}
        documentId="source-doc-id"
        sessionId="active-session-id"
        references={mockReferences as any}
      />
    );

    const searchInput = screen.getByPlaceholderText(/Lọc theo tiêu đề, tác giả/i);

    // Search by title
    fireEvent.change(searchInput, { target: { value: "Residual" } });
    expect(screen.getByText(/Deep Residual Learning/i)).toBeInTheDocument();
    expect(screen.queryByText(/Attention Is All You Need/i)).not.toBeInTheDocument();

    // Search by author
    fireEvent.change(searchInput, { target: { value: "Goodfellow" } });
    expect(screen.getByText(/Generative Adversarial Nets/i)).toBeInTheDocument();
    expect(screen.queryByText(/Deep Residual Learning/i)).not.toBeInTheDocument();

    // Search by arxiv id
    fireEvent.change(searchInput, { target: { value: "1706.03762" } });
    expect(screen.getByText(/Attention Is All You Need/i)).toBeInTheDocument();
    expect(screen.queryByText(/Generative Adversarial Nets/i)).not.toBeInTheDocument();
  });

  it("calls sessionsApi.ingestReference when clicking [➕ Thêm vào chat] and transitions to [🗑️ Xóa khỏi chat]", async () => {
    vi.mocked(sessionsApi.ingestReference).mockResolvedValueOnce({
      session_id: "active-session-id",
      document_id: "doc-new-ingested",
      title: "Attention Is All You Need",
      status: "parsing",
      access_status: "open_access_pdf",
      ref_index: 1,
      total_documents_in_session: 2,
      ingested_documents: [
        { id: "doc-new-ingested", title: "Attention Is All You Need", filename: "reference_1.pdf" },
      ],
    } as any);

    render(
      <SmartReferenceDrawer
        isOpen={true}
        onClose={vi.fn()}
        documentId="source-doc-id"
        sessionId="active-session-id"
        currentDocCount={1}
        references={mockReferences as any}
      />
    );

    // Find row 1's add button
    const row1 = screen.getByTestId("ref-row-1");
    const addBtn = row1.querySelector("button[data-action='ingest']");
    expect(addBtn).toBeInTheDocument();
    fireEvent.click(addBtn!);

    await waitFor(() => {
      expect(sessionsApi.ingestReference).toHaveBeenCalledWith(
        "active-session-id",
        "source-doc-id",
        1
      );
    });

    // After successful ingest, row 1 now shows remove action [🗑️ Xóa khỏi chat]
    await waitFor(() => {
      const removeBtn = row1.querySelector("button[data-action='remove']");
      expect(removeBtn).toBeInTheDocument();
    });
  });

  it("calls sessionsApi.removeDocumentFromSession when clicking [🗑️ Xóa khỏi chat]", async () => {
    vi.mocked(sessionsApi.removeDocumentFromSession).mockResolvedValueOnce(undefined);

    render(
      <SmartReferenceDrawer
        isOpen={true}
        onClose={vi.fn()}
        documentId="source-doc-id"
        sessionId="active-session-id"
        currentDocCount={2}
        references={mockReferences as any}
      />
    );

    const row2 = screen.getByTestId("ref-row-2");
    const removeBtn = row2.querySelector("button[data-action='remove']");
    expect(removeBtn).toBeInTheDocument();
    fireEvent.click(removeBtn!);

    await waitFor(() => {
      expect(sessionsApi.removeDocumentFromSession).toHaveBeenCalledWith(
        "active-session-id",
        "doc-he-2016"
      );
    });
  });

  it("disables [➕ Thêm vào chat] button when session reaches 5 documents limit", () => {
    render(
      <SmartReferenceDrawer
        isOpen={true}
        onClose={vi.fn()}
        documentId="source-doc-id"
        sessionId="active-session-id"
        currentDocCount={5}
        references={mockReferences as any}
      />
    );

    const row1 = screen.getByTestId("ref-row-1");
    const addBtn = row1.querySelector("button[data-action='ingest']") as HTMLButtonElement;
    expect(addBtn).toBeDisabled();
    expect(screen.getByTestId("capacity-warning-banner")).toBeInTheDocument();
  });

  it("fetches references via documentsApi.getReferences when opened without prop references", async () => {
    vi.mocked(documentsApi.getReferences).mockResolvedValueOnce({
      document_id: "source-doc-id",
      total_references: 1,
      references: [mockReferences[0] as any],
    });

    render(
      <SmartReferenceDrawer
        isOpen={true}
        onClose={vi.fn()}
        documentId="source-doc-id"
        sessionId="active-session-id"
      />
    );

    await waitFor(() => {
      expect(documentsApi.getReferences).toHaveBeenCalledWith(
        "source-doc-id",
        "active-session-id"
      );
    });

    await waitFor(() => {
      expect(screen.getByText(/Attention Is All You Need/i)).toBeInTheDocument();
    });
  });

  it("maintains fixed table alignment and uniform action slot spacing for rows without external links", () => {
    const mixedReferences = [
      ...mockReferences,
      {
        ref_index: 4,
        raw_text: "Le (2017).",
        parsed_title: "Le",
        parsed_authors: ["Denny Britz", "Anna Goldie", "Minh-Thang Luong"],
        parsed_year: 2017,
        doi: null,
        arxiv_id: null,
        access_status: "unverified",
        pdf_url: null,
        landing_url: null,
        is_in_session: false,
        resolved_document_id: null,
      },
    ];

    render(
      <SmartReferenceDrawer
        isOpen={true}
        onClose={vi.fn()}
        documentId="source-doc-id"
        sessionId="active-session-id"
        references={mixedReferences as any}
      />
    );

    const table = screen.getByRole("table", { name: /Academic references data table/i });
    expect(table).toHaveClass("table-fixed");

    // Row 4 has no external URL, so its Actions cell must still reserve a w-7 spacer slot
    // keeping Ingest buttons aligned with rows that have an external link icon.
    const row4 = screen.getByTestId("ref-row-4");
    const spacer = row4.querySelector("[data-testid='external-link-spacer']");
    expect(spacer).toBeInTheDocument();
    expect(spacer).toHaveClass("w-7");

    // Index badge uses fixed-width tabular-nums so [10] doesn't shift titles
    expect(row4.querySelector("[data-testid='ref-index-4']")).toHaveClass("tabular-nums");

    // Library-style document icon badge exists on each row
    expect(row4.querySelector("[data-testid='ref-doc-icon-4']")).toBeInTheDocument();
  });

  it("renders My Library-style Star column, saves paper to My Library when starred, and shows Vietnamese hover tooltips", async () => {
    vi.mocked(documentsApi.toggleReferenceStar).mockResolvedValueOnce({
      document_id: "saved-lib-doc-1",
      is_starred: true,
      starred_at: "2026-11-14T13:00:00Z",
      folder_id: null,
      graph_extraction_status: "queued",
    });

    render(
      <SmartReferenceDrawer
        isOpen={true}
        onClose={vi.fn()}
        documentId="source-doc-id"
        sessionId="active-session-id"
        currentDocCount={5}
        references={mockReferences as any}
      />
    );

    // 6th column header for Star matching My Library
    expect(screen.getByRole("columnheader", { name: "★" })).toBeInTheDocument();

    // Star button exists even when session is at 5/5 capacity and uses Vietnamese tooltip
    const starBtn = screen.getByTestId("ref-star-btn-1");
    expect(starBtn).toHaveAttribute("title", "Lưu vào My Library");
    expect(starBtn).not.toBeDisabled();

    fireEvent.click(starBtn);

    await waitFor(() => {
      expect(documentsApi.toggleReferenceStar).toHaveBeenCalledWith("source-doc-id", 1);
    });

    await waitFor(() => {
      expect(starBtn).toHaveAttribute("title", "Bỏ đánh dấu sao");
      const starSvg = starBtn.querySelector("svg");
      expect(starSvg?.getAttribute("class") || "").toContain("fill-amber-400");
    });

    // External link & action buttons show Vietnamese hover tooltips
    const row1 = screen.getByTestId("ref-row-1");
    const extLink = row1.querySelector("a[target='_blank']");
    expect(extLink).toHaveAttribute("title", "Mở liên kết ngoài trong tab mới");
  });

  it("never gets stuck loading or refetches in a loop when prop references arrive or parent rerenders", async () => {
    let resolveRefs!: (value: unknown) => void;
    vi.mocked(documentsApi.getReferences).mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveRefs = resolve;
        }) as any
    );

    const apiRefItems = [
      {
        ref_index: 1,
        raw_text: "Layer normalization",
        parsed: {
          title: "Layer normalization",
          authors: ["Jimmy Lei Ba"],
          year: 2016,
          arxiv_id: "1607.06450",
          doi: null,
        },
      },
    ];

    const { rerender } = render(
      <ReferenceListModal
        isOpen={true}
        onClose={vi.fn()}
        documentId="doc-e4b1"
        sessionId="sess-2c9c"
        references={[]}
      />
    );

    expect(screen.getByText(/Resolving academic references/i)).toBeInTheDocument();

    // Parent React Query delivers 1 reference while getReferences hydration is still in flight
    rerender(
      <ReferenceListModal
        isOpen={true}
        onClose={vi.fn()}
        documentId="doc-e4b1"
        sessionId="sess-2c9c"
        references={apiRefItems as any}
      />
    );

    // Table MUST render immediately instead of staying stuck on spinner
    expect(screen.queryByText(/Resolving academic references/i)).not.toBeInTheDocument();
    expect(screen.getByTestId("ref-row-1")).toBeInTheDocument();

    // Another parent rerender must NOT re-trigger getReferences
    rerender(
      <ReferenceListModal
        isOpen={true}
        onClose={vi.fn()}
        documentId="doc-e4b1"
        sessionId="sess-2c9c"
        references={[...apiRefItems] as any}
      />
    );

    expect(documentsApi.getReferences).toHaveBeenCalledTimes(1);

    resolveRefs({
      document_id: "doc-e4b1",
      total_references: 1,
      references: [
        {
          ref_index: 1,
          raw_text: "Layer normalization",
          parsed_title: "Layer normalization",
          parsed_authors: ["Jimmy Lei Ba"],
          parsed_year: 2016,
          arxiv_id: "1607.06450",
          access_status: "open_access_pdf",
          is_in_session: false,
          is_starred: true,
        },
      ],
    });

    await waitFor(() => {
      const starBtn = screen.getByTestId("ref-star-btn-1");
      expect(starBtn).toHaveAttribute("title", "Bỏ đánh dấu sao");
    });

    // Re-extract button must NOT remain stuck disabled
    expect(screen.getByRole("button", { name: "Bóc tách lại danh mục tham khảo" })).not.toBeDisabled();
  });

  it("preserves source paper context when ingesting multiple references sequentially and lets user explicitly switch tab via Mở tab", async () => {
    useReaderStore.setState({
      activeDocumentId: "source-doc-id",
      openDocumentIds: ["source-doc-id"],
    });

    vi.mocked(sessionsApi.ingestReference).mockResolvedValueOnce({
      session_id: "active-session-id",
      document_id: "doc-ref-paywalled",
      title: "Le",
      status: "abstract_only",
      access_status: "paywalled",
      ref_index: 1,
      total_documents_in_session: 2,
      ingested_documents: [
        { id: "doc-ref-paywalled", title: "Le", filename: "reference_1.pdf" },
      ],
    } as any);

    const onClose = vi.fn();
    const onIngestSuccess = vi.fn();

    render(
      <SmartReferenceDrawer
        isOpen={true}
        onClose={onClose}
        documentId="source-doc-id"
        sessionId="active-session-id"
        currentDocCount={1}
        onIngestSuccess={onIngestSuccess}
        references={
          [
            {
              ref_index: 1,
              raw_text: "Denny Britz et al. Massive Exploration...",
              parsed_title: "Le",
              parsed_authors: ["Denny Britz"],
              parsed_year: 2017,
              access_status: "open_access_pdf",
              pdf_url: "https://arxiv.org/pdf/1703.03906.pdf",
              is_in_session: false,
            },
          ] as any
        }
      />
    );

    fireEvent.click(screen.getByTestId("ingest-ref-btn-1"));

    await waitFor(() => {
      expect(onIngestSuccess).toHaveBeenCalledTimes(1);
    });

    // Must keep drawer open and activeDocumentId untouched on source paper so user can continue browsing/ingesting
    expect(onClose).not.toHaveBeenCalled();
    expect(useReaderStore.getState().activeDocumentId).toBe("source-doc-id");
    expect(useReaderStore.getState().openDocumentIds).toContain("doc-ref-paywalled");

    // Ingest success must stay silent (no noisy "Đã thêm ... vào phiên đọc" feedback banner)
    expect(
      screen.queryByText(/Đã thêm "Le" vào phiên đọc/i)
    ).not.toBeInTheDocument();

    // User can explicitly click "Mở tab" to jump to the newly ingested document and close the drawer
    const openTabBtn = screen.getByTestId("open-ref-tab-btn-1");
    expect(openTabBtn).toHaveAttribute("title", "Mở tab bài báo này để đọc");
    fireEvent.click(openTabBtn);

    expect(useReaderStore.getState().activeDocumentId).toBe("doc-ref-paywalled");
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
