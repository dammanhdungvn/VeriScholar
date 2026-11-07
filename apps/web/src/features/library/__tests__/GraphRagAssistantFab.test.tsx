import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { GraphRagAssistantFab } from "../components/GraphRagAssistantFab";
import { libraryApi } from "../api/libraryApi";

vi.mock("../api/libraryApi", () => ({
  libraryApi: {
    queryGraph: vi.fn(),
  },
}));

describe("GraphRagAssistantFab", () => {
  it("opens assistant drawer when clicking the floating bubble", () => {
    render(<GraphRagAssistantFab folderId={null} />);

    // FAB button
    const fabButton = screen.getByRole("button", { name: /Trợ lý GraphRAG/i });
    expect(fabButton).toBeInTheDocument();

    // Drawer should initially not be open
    expect(screen.queryByText(/Hỏi đáp Đồ thị Tri thức GraphRAG/i)).toBeNull();

    // Click FAB
    fireEvent.click(fabButton);

    // Drawer should open
    expect(screen.getByText(/Hỏi đáp Đồ thị Tri thức GraphRAG/i)).toBeInTheDocument();
  });

  it("submits synthesis query and displays answer", async () => {
    vi.mocked(libraryApi.queryGraph).mockResolvedValueOnce({
      mode_used: "hybrid",
      answer: "Transformer vượt trội hơn RNN nhờ cơ chế Self-Attention đa đầu.",
      subgraph: { nodes: [], edges: [] },
      evidence_chunks: [],
    });

    render(<GraphRagAssistantFab folderId={null} />);

    // Open drawer
    fireEvent.click(screen.getByRole("button", { name: /Trợ lý GraphRAG/i }));

    const queryInput = screen.getByPlaceholderText(/Đặt câu hỏi đối chiếu, tổng hợp tri thức/i);
    fireEvent.change(queryInput, { target: { value: "So sánh Transformer và RNN" } });

    const sendBtn = screen.getByTestId("graphrag-submit-btn");
    fireEvent.click(sendBtn);

    await waitFor(() => {
      expect(screen.getByText(/Transformer vượt trội hơn RNN nhờ cơ chế Self-Attention/i)).toBeInTheDocument();
    });
  });

  it("passes selected model and reasoning effort to queryGraph and renders reasoning trace", async () => {
    vi.mocked(libraryApi.queryGraph).mockResolvedValueOnce({
      mode_used: "hybrid",
      answer: "Phân tích đối chiếu chỉ ra LoRA giảm 10,000 lần số tham số.",
      subgraph: { nodes: [], edges: [] },
      evidence_chunks: [],
      reasoning_trace:
        "[Bước 1 - Phân tích truy vấn]: Xác định ý định câu hỏi (Model: o3-mini, Reasoning: high)\n[Bước 2 - Duyệt Đồ thị Tri thức]: Đối chiếu thực thể",
      meta: {
        model_used: "o3-mini",
        reasoning_effort: "high",
      },
    });

    render(<GraphRagAssistantFab folderId={null} />);

    // Open drawer
    fireEvent.click(screen.getByRole("button", { name: /Trợ lý GraphRAG/i }));

    // Change model to o3-mini
    const modelSelect = screen.getByTestId("graphrag-model-select");
    fireEvent.change(modelSelect, { target: { value: "o3-mini" } });

    // Change reasoning effort to high
    const effortSelect = screen.getByTestId("graphrag-effort-select");
    fireEvent.change(effortSelect, { target: { value: "high" } });

    // Enter query and submit
    const queryInput = screen.getByPlaceholderText(/Đặt câu hỏi đối chiếu, tổng hợp tri thức/i);
    fireEvent.change(queryInput, { target: { value: "Hiệu quả tham số của LoRA" } });

    fireEvent.click(screen.getByTestId("graphrag-submit-btn"));

    await waitFor(() => {
      expect(libraryApi.queryGraph).toHaveBeenCalledWith(
        expect.objectContaining({
          query: "Hiệu quả tham số của LoRA",
          model: "o3-mini",
          reasoning_effort: "high",
        })
      );
    });

    // Check reasoning trace rendered
    await waitFor(() => {
      expect(screen.getByText(/Chuỗi lập luận AI \(Reasoning Trace\)/i)).toBeInTheDocument();
      expect(screen.getByTestId("reasoning-trace-content")).toBeInTheDocument();
      expect(screen.getByText(/\[Bước 1 - Phân tích truy vấn\]/i)).toBeInTheDocument();
    });

    // Toggle collapse
    fireEvent.click(screen.getByTestId("toggle-reasoning-trace"));
    expect(screen.queryByTestId("reasoning-trace-content")).toBeNull();
  });
});
