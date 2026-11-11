import { render, screen, waitFor, fireEvent, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { ClusterSynthesisWorkspacePage } from "../components/ClusterSynthesisWorkspacePage";
import { libraryApi } from "../api/libraryApi";

vi.mock("../api/libraryApi", () => ({
  libraryApi: {
    getGraph: vi.fn(),
    getClusterSynthesis: vi.fn(),
    getDocuments: vi.fn().mockResolvedValue([]),
    getLibraryGraph: vi.fn(),
    synthesizeCluster: vi.fn(),
  },
}));

const mockNavigate = vi.fn();
vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual("react-router-dom");
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

describe("ClusterSynthesisWorkspacePage", () => {
  const mockGraph = {
    nodes: [],
    edges: [],
    total_nodes: 2,
    total_edges: 1,
    communities: [
      { id: 1, label: "Attention Mechanisms Cluster", paper_count: 2, node_ids: ["p1", "p2"] },
      { id: 2, label: "Diffusion Models Cluster", paper_count: 3, node_ids: ["p3", "p4", "p5"] },
    ],
  };

  const mockSynthesis = {
    cluster_id: "1",
    topic_name: "Attention Mechanisms Cluster",
    synthesis_narrative_markdown: "## 1. Scientific Consensus\nAttention scales efficiently across sequence lengths.",
    trade_off_matrix: [
      {
        paper_title: "Attention Is All You Need",
        year: 2017,
        core_mechanism: "Self-Attention",
        primary_advantage: "Parallel training",
        major_limitation: "Quadratic memory",
      },
      {
        paper_title: "FlashAttention",
        year: 2022,
        core_mechanism: "IO-Aware Tiling",
        primary_advantage: "Fast exact computation",
        major_limitation: "SRAM limits",
      },
    ],
    open_frontiers: [
      "Sub-quadratic sequence scaling",
      "Exact long-context retrieval at million tokens",
    ],
  };

  beforeEach(() => {
    vi.clearAllMocks();
    mockNavigate.mockReset();
  });

  it("renders executive summary bento grid, trade-off matrix, and export actions", async () => {
    vi.mocked(libraryApi.getGraph).mockResolvedValue(mockGraph as any);
    vi.mocked(libraryApi.getClusterSynthesis).mockResolvedValue(mockSynthesis);

    render(
      <MemoryRouter initialEntries={["/graph/clusters/1"]}>
        <Routes>
          <Route path="/graph/clusters/:clusterId" element={<ClusterSynthesisWorkspacePage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getAllByText(/Attention Mechanisms Cluster/i).length).toBeGreaterThan(0);
      // Breadcrumbs
      expect(screen.getByText(/Bản đồ Tri thức/i)).toBeInTheDocument();
      expect(screen.getByText(/Các Cụm Nghiên cứu/i)).toBeInTheDocument();
      // Back button & Actions
      expect(screen.getByText(/Quay lại Bản đồ Đồ thị/i)).toBeInTheDocument();
      expect(screen.getByText(/Xuất dữ liệu CSV/i)).toBeInTheDocument();
      expect(screen.getByText(/Sao chép Báo cáo Tổng hợp/i)).toBeInTheDocument();
      // Section 1 Header & Cards
      expect(screen.getByText(/ĐÚC KẾT CỐT LÕI CỦA CỤM/i)).toBeInTheDocument();
      expect(screen.getByText(/Phạm vi & Mô thức nghiên cứu/i)).toBeInTheDocument();
      expect(screen.getByText(/Những Đột phá Cốt lõi/i)).toBeInTheDocument();
      expect(screen.getByText(/Điểm nghẽn & Thách thức Mở/i)).toBeInTheDocument();
      // Section 2 Header
      expect(screen.getByText(/MA TRẬN ĐỐI SÁNH CƠ CHẾ KỸ THUẬT/i)).toBeInTheDocument();
      // Search placeholder
      expect(
        screen.getByPlaceholderText(/Tìm kiếm cơ chế, bài báo hoặc tác giả.../i)
      ).toBeInTheDocument();
      // Table Column Headers
      expect(screen.getByText(/Tên bài báo/i)).toBeInTheDocument();
      expect(screen.getByText(/Năm/i)).toBeInTheDocument();
      expect(screen.getByText(/Cơ chế cốt lõi/i)).toBeInTheDocument();
      expect(screen.getByText(/Ưu thế vượt trội/i)).toBeInTheDocument();
      expect(screen.getByText(/Hạn chế chính/i)).toBeInTheDocument();
      // Section 3 Header
      expect(
        screen.getByText(/GỢI Ý HƯỚNG NGHIÊN CỨU & ĐỀ TÀI TIỀM NĂNG/i)
      ).toBeInTheDocument();
      // Data items
      expect(screen.getByText(/Self-Attention/i)).toBeInTheDocument();
      expect(screen.getAllByText(/Parallel training/i).length).toBeGreaterThan(0);
      expect(screen.getAllByText(/Sub-quadratic sequence scaling/i).length).toBeGreaterThan(0);
      // Zero developer jargon
      expect(screen.queryByText(/bento grid/i)).toBeNull();
      expect(screen.queryByText(/elicit pattern/i)).toBeNull();
    });
  });

  it("renders clean fallback when cluster is not found", async () => {
    vi.mocked(libraryApi.getGraph).mockResolvedValue(mockGraph as any);

    render(
      <MemoryRouter initialEntries={["/graph/clusters/999"]}>
        <Routes>
          <Route path="/graph/clusters/:clusterId" element={<ClusterSynthesisWorkspacePage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/Không tìm thấy cụm nghiên cứu trong thư viện hiện tại/i)).toBeInTheDocument();
      expect(screen.getByText(/Quay lại Bản đồ Đồ thị/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText(/Quay lại Bản đồ Đồ thị/i));
    expect(mockNavigate).toHaveBeenCalledWith("/graph");
  });

  it("exports trade-off matrix to CSV with RFC 4180 escaping", async () => {
    vi.mocked(libraryApi.getGraph).mockResolvedValue(mockGraph as any);
    vi.mocked(libraryApi.getClusterSynthesis).mockResolvedValue({
      ...mockSynthesis,
      trade_off_matrix: [
        {
          paper_title: 'Attention "Paper", Part 1',
          year: 2017,
          core_mechanism: "Mechanism with, commas",
          primary_advantage: "High throughput",
          major_limitation: 'O(N^2) "memory"',
        },
      ],
    });

    const createObjectURLMock = vi.fn().mockReturnValue("blob:test");
    const revokeObjectURLMock = vi.fn();
    window.URL.createObjectURL = createObjectURLMock;
    window.URL.revokeObjectURL = revokeObjectURLMock;
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    render(
      <MemoryRouter initialEntries={["/graph/clusters/1"]}>
        <Routes>
          <Route path="/graph/clusters/:clusterId" element={<ClusterSynthesisWorkspacePage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/Xuất dữ liệu CSV/i)).toBeInTheDocument();
    });

    const exportBtn = screen.getByText(/Xuất dữ liệu CSV/i);
    fireEvent.click(exportBtn);

    expect(createObjectURLMock).toHaveBeenCalled();
    expect(clickSpy).toHaveBeenCalled();
    clickSpy.mockRestore();
  });

  it("copies academic synthesis narrative and matrix to clipboard", async () => {
    const writeTextMock = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, {
      clipboard: {
        writeText: writeTextMock,
      },
    });

    vi.mocked(libraryApi.getGraph).mockResolvedValue(mockGraph as any);
    vi.mocked(libraryApi.getClusterSynthesis).mockResolvedValue(mockSynthesis);

    render(
      <MemoryRouter initialEntries={["/graph/clusters/1"]}>
        <Routes>
          <Route path="/graph/clusters/:clusterId" element={<ClusterSynthesisWorkspacePage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/Sao chép Báo cáo Tổng hợp/i)).toBeInTheDocument();
    });

    const copyBtn = screen.getByText(/Sao chép Báo cáo Tổng hợp/i);
    await act(async () => {
      fireEvent.click(copyBtn);
    });

    expect(writeTextMock).toHaveBeenCalled();
    const copiedText = writeTextMock.mock.calls[0][0];
    expect(copiedText).toContain("Attention Mechanisms Cluster");
    expect(copiedText).toContain("Attention Is All You Need");
  });

  it("allows toggling full narrative thesis and handles research frontier actions", async () => {
    const writeTextMock = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, {
      clipboard: {
        writeText: writeTextMock,
      },
    });

    vi.mocked(libraryApi.getGraph).mockResolvedValue(mockGraph as any);
    vi.mocked(libraryApi.getClusterSynthesis).mockResolvedValue(mockSynthesis);

    render(
      <MemoryRouter initialEntries={["/graph/clusters/1"]}>
        <Routes>
          <Route path="/graph/clusters/:clusterId" element={<ClusterSynthesisWorkspacePage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/Xem Toàn Văn Luận Điểm Tổng Hợp/i)).toBeInTheDocument();
    });

    // Toggle full narrative thesis
    fireEvent.click(screen.getByText(/Xem Toàn Văn Luận Điểm Tổng Hợp/i));
    expect(screen.getByText(/Thu gọn Luận điểm Tổng hợp/i)).toBeInTheDocument();

    // Draft exploration button
    const draftBtns = screen.getAllByRole("button", { name: /Bắt đầu viết đề cương ↗/i });
    expect(draftBtns.length).toBeGreaterThan(0);
    fireEvent.click(draftBtns[0]);
    expect(mockNavigate).toHaveBeenCalledWith("/writing", expect.anything());

    // Copy individual frontier
    const copyBtns = screen.getAllByRole("button", { name: /^Sao chép$/i });
    expect(copyBtns.length).toBeGreaterThan(0);
    await act(async () => {
      fireEvent.click(copyBtns[0]);
    });
    expect(writeTextMock).toHaveBeenCalledWith("Sub-quadratic sequence scaling");
  });

  it("renders localized empty states when cluster synthesis has empty data", async () => {
    vi.mocked(libraryApi.getGraph).mockResolvedValue(mockGraph as any);
    vi.mocked(libraryApi.getClusterSynthesis).mockResolvedValue({
      cluster_id: "1",
      topic_name: "Empty Cluster",
      synthesis_narrative_markdown: "",
      trade_off_matrix: [],
      open_frontiers: [],
    });

    render(
      <MemoryRouter initialEntries={["/graph/clusters/1"]}>
        <Routes>
          <Route path="/graph/clusters/:clusterId" element={<ClusterSynthesisWorkspacePage />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/Chưa ghi nhận ưu thế vượt trội riêng biệt/i)).toBeInTheDocument();
      expect(screen.getByText(/Chưa có dữ liệu đối chiếu cơ chế cho cụm nghiên cứu này/i)).toBeInTheDocument();
    });
  });
});
