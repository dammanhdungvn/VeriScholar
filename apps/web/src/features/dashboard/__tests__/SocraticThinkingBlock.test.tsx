import { render, screen, fireEvent, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { SocraticThinkingBlock } from "../components/SocraticThinkingBlock";
import type { ChatMessage } from "@/types/dashboard";

describe("SocraticThinkingBlock Component", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("renders live thinking status during streaming (Thought for Xs)", () => {
    const message: ChatMessage = {
      id: "asst-1",
      session_id: "s-1",
      role: "assistant",
      content: "",
      created_at: new Date(Date.now()).toISOString(),
      is_streaming: true,
      thought: "Checking hypotheses against section 3...",
      citations: [
        {
          citation_id: "c-1",
          paper_id: "p-1",
          paper_title: "Paper",
          page: 3,
          bbox: [0, 0, 1, 1, 3],
        },
      ],
    };

    render(<SocraticThinkingBlock message={message} />);

    // Live thinking indicator renders during stream
    expect(screen.getByTestId("socratic-working-status")).toBeInTheDocument();
    expect(screen.getByText(/Thought for \d+s/i)).toBeInTheDocument();
    // Does NOT render robotic debug bounding box lines
    expect(screen.queryByText(/Analyzed Bounding Box/i)).toBeNull();

    // Timer increments live
    act(() => {
      vi.advanceTimersByTime(2000);
    });
    expect(screen.getByText(/Thought for \d+s/i)).toBeInTheDocument();
  });

  it("automatically collapses to single header (Thought for Xs) when is_streaming is false", () => {
    const message: ChatMessage = {
      id: "asst-2",
      session_id: "s-1",
      role: "assistant",
      content: "Final answer",
      created_at: new Date(Date.now() - 3000).toISOString(),
      is_streaming: false,
      thought: "Detailed internal chain of thought reasoning.",
      thought_duration_seconds: 3,
      citations: [
        {
          citation_id: "c-1",
          paper_id: "p-1",
          paper_title: "Paper",
          page: 1,
          bbox: [0, 0, 1, 1, 1],
        },
      ],
    };

    render(<SocraticThinkingBlock message={message} />);

    // Header displays Thought for 3s
    const header = screen.getByRole("button", {
      name: /Thought for 3s/i,
    });
    expect(header).toBeInTheDocument();

    // Detailed full thought text is collapsed (hidden)
    expect(
      screen.queryByText("Detailed internal chain of thought reasoning.")
    ).not.toBeInTheDocument();
    expect(screen.queryByText(/Analyzed Bounding Box/i)).toBeNull();
  });

  it("expands thought monologue on click, and collapses on second click", () => {
    const message: ChatMessage = {
      id: "asst-3",
      session_id: "s-1",
      role: "assistant",
      content: "Complete response",
      created_at: new Date().toISOString(),
      is_streaming: false,
      thought: "Synthesizing theoretical framework from section 2.",
      thought_duration_seconds: 4,
    };

    render(<SocraticThinkingBlock message={message} />);

    // Header exists in collapsed state
    const header = screen.getByRole("button", {
      name: /Thought for 4s/i,
    });
    expect(header).toBeInTheDocument();
    expect(
      screen.queryByText("Synthesizing theoretical framework from section 2.")
    ).not.toBeInTheDocument();

    // 1st click: expands
    fireEvent.click(header);
    expect(
      screen.getByText("Synthesizing theoretical framework from section 2.")
    ).toBeInTheDocument();
    // Must NOT render robotic bounding box lines
    expect(screen.queryByText(/Analyzed Bounding Box/i)).toBeNull();

    // 2nd click: collapses back
    fireEvent.click(header);
    expect(
      screen.queryByText("Synthesizing theoretical framework from section 2.")
    ).not.toBeInTheDocument();
  });

  it("returns null when message has no thought and is not streaming", () => {
    const message: ChatMessage = {
      id: "asst-4",
      session_id: "s-1",
      role: "assistant",
      content: "Hello",
      created_at: new Date().toISOString(),
      is_streaming: false,
    };

    const { container } = render(<SocraticThinkingBlock message={message} />);
    expect(container.firstChild).toBeNull();
  });

  it("renders multi-step reasoning trace with step titles and model/effort badges", () => {
    const multiStepThought = [
      "• [Bước 1 — Phân tích ý định & câu hỏi]: Xác định trọng tâm (Model: gpt-4o, Reasoning: medium)",
      "• [Bước 2 — Truy xuất ngữ cảnh tài liệu (Hybrid RAG)]: Đã đối chiếu 1 bài báo",
      "• [Bước 3 — Kiểm chứng dẫn chứng & tọa độ PDF]: Xác thực nội dung tại Trang 1, 8",
      "• [Bước 4 — Tổng hợp phản hồi học thuật]: Đóng gói câu trả lời kèm trích dẫn [Cite:N].",
    ].join("\n");

    const message: ChatMessage = {
      id: "asst-5",
      session_id: "s-1",
      role: "assistant",
      content: "Complete response",
      created_at: new Date().toISOString(),
      is_streaming: false,
      thought: multiStepThought,
      thought_duration_seconds: 5,
    };

    render(<SocraticThinkingBlock message={message} />);

    // Expand thought
    const header = screen.getByRole("button", { name: /Thought for 5s/i });
    fireEvent.click(header);

    // Verify step titles are rendered
    expect(
      screen.getByText(/\[Bước 1 — Phân tích ý định & câu hỏi\]/i)
    ).toBeInTheDocument();
    expect(
      screen.getByText(/\[Bước 2 — Truy xuất ngữ cảnh tài liệu \(Hybrid RAG\)\]/i)
    ).toBeInTheDocument();
    expect(
      screen.getByText(/\[Bước 3 — Kiểm chứng dẫn chứng & tọa độ PDF\]/i)
    ).toBeInTheDocument();
    expect(
      screen.getByText(/\[Bước 4 — Tổng hợp phản hồi học thuật\]/i)
    ).toBeInTheDocument();

    // Verify model and effort badges
    expect(screen.getByText("gpt-4o")).toBeInTheDocument();
    expect(screen.getByText(/effort: medium/i)).toBeInTheDocument();
  });

  it("parses model and reasoning effort badges even with trailing period", () => {
    const multiStepThought =
      "• [Bước 1 — Phân tích ý định & câu hỏi]: Phân tích câu hỏi (Model: o3-mini, Reasoning: high).";

    const message: ChatMessage = {
      id: "asst-6",
      session_id: "s-1",
      role: "assistant",
      content: "Answer",
      created_at: new Date().toISOString(),
      is_streaming: false,
      thought: multiStepThought,
    };

    render(<SocraticThinkingBlock message={message} />);
    const header = screen.getByRole("button");
    fireEvent.click(header);

    expect(screen.getByText("o3-mini")).toBeInTheDocument();
    expect(screen.getByText(/effort: high/i)).toBeInTheDocument();
    expect(screen.getByText("Phân tích câu hỏi")).toBeInTheDocument();
  });

  it("renders thought monologue with clean left border and no rigid debug border boxes", () => {
    const message: ChatMessage = {
      id: "msg-thought-1",
      session_id: "s-thought-1",
      role: "assistant",
      content: "Final answer",
      created_at: new Date().toISOString(),
      thought: "[Bước 1 — Phân tích]: Xác định yêu cầu.\n[Bước 2 — Tra cứu]: Đã trích xuất tài liệu.",
      is_streaming: false,
      thought_duration_seconds: 4,
    };
    const { container } = render(<SocraticThinkingBlock message={message} />);

    // Click to expand
    fireEvent.click(screen.getByText(/thought for 4s/i));

    // Verify text is present in clean typography
    expect(screen.getByText(/Xác định yêu cầu/i)).toBeInTheDocument();
    // Verify no rigid border class 'border-[#e5dfd4]/60' or debug box wrappers
    expect(container.querySelectorAll(".border-\\[\\#e5dfd4\\]\\/60").length).toBe(0);
    // Verify clean left border
    const thoughtContent = screen.getByTestId("socratic-thought-content");
    expect(thoughtContent.className).toMatch(/border-l/);
    expect(thoughtContent.className).toMatch(/border-stone-200/);
  });
});
