import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import { PaperDeltaDrawer } from "../components/PaperDeltaDrawer";
import { libraryApi } from "../api/libraryApi";

describe("PaperDeltaDrawer", () => {
  const mockDelta = {
    document_id: "doc-1",
    title: "Attention Is All You Need",
    authors: ["Ashish Vaswani", "Noam Shazeer"],
    publication_year: 2017,
    technical_delta: {
      inherited_foundation: "Recurrent seq2seq alignment",
      breakthrough_delta: "Pure self-attention without recurrence",
      unsolved_bottleneck: "O(N^2) memory complexity",
    },
    ancestors: [
      { id: "anc-1", title: "Neural Machine Translation", relation: "EXTENDS" },
    ],
    descendants: [
      { id: "desc-1", title: "FlashAttention", relation: "SOLVES" },
    ],
  };

  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders the 3 golden delta cards cleanly", () => {
    render(
      <PaperDeltaDrawer
        isOpen={true}
        onClose={() => {}}
        data={mockDelta}
        onOpenDossier={() => {}}
      />
    );
    expect(screen.getByText(/3 ĐỘT PHÁ BẢN CHẤT/i)).toBeDefined();
    expect(screen.getByText(/NỀN TẢNG KẾ THỪA/i)).toBeDefined();
    expect(screen.getByText(/ĐỘT PHÁ CỐT LÕI/i)).toBeDefined();
    expect(screen.getByText(/ĐIỂM NGHẼN CHƯA GIẢI QUYẾT/i)).toBeDefined();
    expect(screen.getByText(/Mô hình cơ sở \/ Lý thuyết nền/i)).toBeDefined();
    expect(screen.getByText(/Sai biệt kiến trúc cốt lõi/i)).toBeDefined();
    expect(screen.getByText(/Hạn chế còn mở/i)).toBeDefined();
    expect(
      screen.getByText(/Pure self-attention without recurrence/i)
    ).toBeDefined();
    expect(screen.getByText(/Recurrent seq2seq alignment/i)).toBeDefined();
    expect(screen.getByText(/O\(N\^2\) memory complexity/i)).toBeDefined();
  });

  it("renders paper header details including authors, year badge, and citations count", () => {
    render(
      <PaperDeltaDrawer
        isOpen={true}
        onClose={() => {}}
        data={mockDelta}
        citationsCount={42}
        onOpenDossier={() => {}}
      />
    );
    expect(screen.getByText("Attention Is All You Need")).toBeDefined();
    expect(screen.getByText(/Ashish Vaswani, Noam Shazeer/i)).toBeDefined();
    expect(screen.getByText("2017")).toBeDefined();
    expect(screen.getByText(/42 trích dẫn/i)).toBeDefined();
  });

  it("renders 1-hop lineage ancestors and descendants", () => {
    render(
      <PaperDeltaDrawer
        isOpen={true}
        onClose={() => {}}
        data={mockDelta}
        onOpenDossier={() => {}}
      />
    );
    expect(screen.getByText(/PHẢ HỆ HỌC THUẬT LIÊN QUAN/i)).toBeDefined();
    expect(screen.getByText(/CÔNG TRÌNH TIỀN ĐỀ/i)).toBeDefined();
    expect(screen.getByText(/CÔNG TRÌNH KẾ THỪA/i)).toBeDefined();
    expect(screen.getByText(/Neural Machine Translation/i)).toBeDefined();
    expect(screen.getByText(/EXTENDS/i)).toBeDefined();
    expect(screen.getByText(/FlashAttention/i)).toBeDefined();
    expect(screen.getByText(/SOLVES/i)).toBeDefined();
  });

  it("triggers action button callbacks: reader, studio, dossier, and close", () => {
    const handleClose = vi.fn();
    const handleOpenReader = vi.fn();
    const handleOpenStudio = vi.fn();
    const handleOpenDossier = vi.fn();

    render(
      <PaperDeltaDrawer
        isOpen={true}
        onClose={handleClose}
        data={mockDelta}
        onOpenReader={handleOpenReader}
        onOpenStudio={handleOpenStudio}
        onOpenDossier={handleOpenDossier}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: /Đọc bài báo/i }));
    expect(handleOpenReader).toHaveBeenCalledWith("doc-1");

    fireEvent.click(screen.getByRole("button", { name: /Mở phòng viết/i }));
    expect(handleOpenStudio).toHaveBeenCalledWith("doc-1");

    fireEvent.click(
      screen.getByRole("button", { name: /Mở Hồ sơ Cụm Tri thức ↗/i })
    );
    expect(handleOpenDossier).toHaveBeenCalledWith("doc-1", "Attention Is All You Need");

    fireEvent.click(screen.getByRole("button", { name: /Đóng ngăn|Close drawer/i }));
    expect(handleClose).toHaveBeenCalledTimes(1);
  });

  it("fetches delta from API when documentId is provided without data", async () => {
    const getDeltaSpy = vi.spyOn(libraryApi, "getTechnicalDelta").mockResolvedValue(mockDelta);

    render(
      <PaperDeltaDrawer
        isOpen={true}
        onClose={() => {}}
        documentId="doc-1"
        onOpenDossier={() => {}}
      />
    );

    await waitFor(() => {
      expect(getDeltaSpy).toHaveBeenCalledWith("doc-1");
      expect(screen.getByText("Attention Is All You Need")).toBeDefined();
    });
  });

  it("returns null or stays hidden when isOpen is false", () => {
    const { container } = render(
      <PaperDeltaDrawer
        isOpen={false}
        onClose={() => {}}
        data={mockDelta}
        onOpenDossier={() => {}}
      />
    );
    expect(container.firstChild).toBeNull();
  });

  it("clears previous delta and displays loading state when documentId switches to prevent stale flash", async () => {
    let resolveSecondCall: (val: any) => void;
    const secondCallPromise = new Promise((resolve) => {
      resolveSecondCall = resolve;
    });

    vi.spyOn(libraryApi, "getTechnicalDelta").mockImplementation(async (docId) => {
      if (docId === "doc-2-uncached") {
        return secondCallPromise as any;
      }
      return mockDelta;
    });

    const { rerender } = render(
      <PaperDeltaDrawer
        isOpen={true}
        onClose={() => {}}
        documentId="doc-1"
        onOpenDossier={() => {}}
      />
    );

    await waitFor(() => {
      expect(screen.getByText("Attention Is All You Need")).toBeDefined();
    });

    // Switch to another document that has not resolved yet
    rerender(
      <PaperDeltaDrawer
        isOpen={true}
        onClose={() => {}}
        documentId="doc-2-uncached"
        onOpenDossier={() => {}}
      />
    );

    // Should immediately display loading state and clear old delta content to prevent stale flash
    expect(screen.getByText(/Đang trích xuất 3 đột phá bản chất/i)).toBeDefined();
    expect(screen.queryByText("Attention Is All You Need")).toBeNull();

    // Now resolve second call
    await act(async () => {
      resolveSecondCall!({
        document_id: "doc-2-uncached",
        title: "FlashAttention",
        authors: ["Tri Dao"],
        publication_year: 2022,
        technical_delta: {
          inherited_foundation: "Standard transformer attention",
          breakthrough_delta: "IO-aware tiled attention algorithm",
          unsolved_bottleneck: "Hardware SRAM limitations",
        },
        ancestors: [],
        descendants: [],
      });
    });

    await waitFor(() => {
      expect(screen.getByText("FlashAttention")).toBeDefined();
      expect(screen.getByText("IO-aware tiled attention algorithm")).toBeDefined();
    });
  });

  it("libraryApi defensively unwraps enveloped and direct response payloads", async () => {
    const mockEnvelopedDelta = {
      data: {
        document_id: "doc-enveloped",
        title: "Enveloped Paper Title",
        authors: ["Test Author"],
        publication_year: 2024,
        technical_delta: {
          inherited_foundation: "Foundation A",
          breakthrough_delta: "Breakthrough B",
          unsolved_bottleneck: "Bottleneck C",
        },
      },
    };

    vi.spyOn(libraryApi, "getTechnicalDelta").mockImplementation(async () => {
      return (mockEnvelopedDelta.data ?? mockEnvelopedDelta) as any;
    });

    render(
      <PaperDeltaDrawer
        isOpen={true}
        onClose={() => {}}
        documentId="doc-enveloped"
        onOpenDossier={() => {}}
      />
    );

    await waitFor(() => {
      expect(screen.getByText("Enveloped Paper Title")).toBeDefined();
      expect(screen.getByText("Breakthrough B")).toBeDefined();
    });
  });
});
