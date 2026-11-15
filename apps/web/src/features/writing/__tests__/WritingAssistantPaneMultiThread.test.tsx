import { useState } from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { WritingAssistantPane } from "../components/WritingAssistantPane";
import { draftsApi } from "../api/draftsApi";
import { useWritingStore } from "../stores/useWritingStore";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";

vi.mock("../api/draftsApi", () => ({
  draftsApi: {
    undoDraft: vi.fn(),
    getPreviewPdfBlob: vi.fn(),
    streamDraftChat: vi.fn(),
    streamCoauthorChat: vi.fn(),
    listDraftThreads: vi.fn(),
    createDraftThread: vi.fn(),
    listThreadMessages: vi.fn(),
  },
}));

describe("WritingAssistantPaneMultiThread", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    useWritingStore.getState().reset();
    useWritingStore.setState({ activeDraftId: "draft-multi-123" });
    useDashboardStore.setState({
      selectedModel: "gpt-6-luna",
      reasoningEffort: "medium",
    });
  });

  it("1. renders assistant responses containing $$E=mc^2$$ and ```latex blocks through AcademicMarkdownRenderer", async () => {
    vi.mocked(draftsApi.listThreadMessages).mockResolvedValue([
      {
        id: "msg-math-1",
        thread_id: "thread-math",
        role: "assistant",
        content:
          "Einstein equation:\n\n$$E=mc^2$$\n\n```latex\n\\section{Introduction}\n\\begin{equation}\nE=mc^2\n\\end{equation}\n```",
        created_at: "2026-11-08T00:00:00Z",
      },
    ]);

    render(<WritingAssistantPane threadId="thread-math" />);

    // Wait for thread messages to hydrate
    await waitFor(() => {
      expect(draftsApi.listThreadMessages).toHaveBeenCalledWith(
        "draft-multi-123",
        "thread-math"
      );
    });

    // Verify KaTeX math renderer is active (rendered with .katex class)
    await waitFor(() => {
      const katexEl = document.querySelector(".katex");
      expect(katexEl).not.toBeNull();
    });

    // Verify code block is rendered as pre/code
    const codeBlock = document.querySelector("pre code");
    expect(codeBlock).not.toBeNull();
    expect(codeBlock?.textContent).toContain("\\section{Introduction}");
  });

  it("2. clicking model-selector-btn renders model-selector-popover with align='right' (right-0 class, NOT left-0)", async () => {
    render(<WritingAssistantPane />);

    const modelBtn = screen.getByTestId("model-selector-btn");
    expect(modelBtn).toBeInTheDocument();

    fireEvent.click(modelBtn);

    const popover = screen.getByTestId("model-selector-popover");
    expect(popover).toBeInTheDocument();
    expect(popover).toHaveClass("right-0");
    expect(popover).not.toHaveClass("left-0");
  });

  it("3. starts in Standby Mode when no threadId is provided: zero initial DB thread calls and shows prompt hints", async () => {
    render(<WritingAssistantPane />);

    // Zero API calls to create threads on entry (Zero DB Junk)
    expect(draftsApi.createDraftThread).not.toHaveBeenCalled();

    // Does not render nested thread switcher dropdown in header
    expect(screen.queryByTestId("thread-switcher-trigger")).toBeNull();

    // Renders English title in header
    expect(screen.getByText("AI Writing Assistant")).toBeInTheDocument();

    // Renders empty state prompt chips
    expect(screen.getByText("Literature Review")).toBeInTheDocument();
    expect(screen.getByText("Formalize Equations")).toBeInTheDocument();
    expect(screen.getByText("Citation Consistency")).toBeInTheDocument();
  });

  it("4. when mounted with threadId, WritingAssistantPane hydrates turns via draftsApi.listThreadMessages from PostgreSQL", async () => {
    vi.mocked(draftsApi.listThreadMessages).mockResolvedValue([
      {
        id: "msg-user-h",
        thread_id: "thread-hydrated",
        role: "user",
        content: "Draft literature review for Section 2",
        created_at: "2026-11-08T00:01:00Z",
      },
      {
        id: "msg-asst-h",
        thread_id: "thread-hydrated",
        role: "assistant",
        content: "Section 2 reviews foundational attention mechanisms...",
        created_at: "2026-11-08T00:02:00Z",
      },
    ]);

    render(<WritingAssistantPane threadId="thread-hydrated" />);

    await waitFor(() => {
      expect(draftsApi.listThreadMessages).toHaveBeenCalledWith(
        "draft-multi-123",
        "thread-hydrated"
      );
    });

    await waitFor(() => {
      expect(screen.getByText("Draft literature review for Section 2")).toBeInTheDocument();
      expect(
        screen.getByText(/Section 2 reviews foundational attention mechanisms/i)
      ).toBeInTheDocument();
    });
  });

  it("5. sending first prompt in Standby Mode streams with thread_id: null and invokes onSelectThread on completion", async () => {
    const onSelectThreadSpy = vi.fn();
    vi.mocked(draftsApi.streamCoauthorChat).mockImplementation(
      async (_id, _prompt, callbacks) => {
        callbacks.onThreadCreated?.({
          thread_id: "newly-created-thread-99",
          title: "New AI Writing Session",
        });
        callbacks.onToken?.("Generated introductory paragraphs.");
        callbacks.onComplete?.({ main_tex: "\\section{Introduction}" });
      }
    );

    render(<WritingAssistantPane onSelectThread={onSelectThreadSpy} />);

    // Click quick chip to populate prompt
    fireEvent.click(screen.getByText("Draft Literature Review"));

    // Send prompt
    const sendBtn = screen.getByRole("button", { name: /Gửi yêu cầu|Send prompt/i });
    fireEvent.click(sendBtn);

    await waitFor(() => {
      expect(draftsApi.streamCoauthorChat).toHaveBeenCalledWith(
        "draft-multi-123",
        "Draft Literature Review",
        expect.objectContaining({
          thread_id: null,
        })
      );
    });

    await waitFor(() => {
      expect(onSelectThreadSpy).toHaveBeenCalledWith("newly-created-thread-99");
    });
  });

  it("6. clears visible messages and hydrates new thread messages when threadId prop changes", async () => {
    let resolveThread2Messages: ((value: any) => void) | null = null;
    vi.mocked(draftsApi.listThreadMessages).mockImplementation(
      (_draftId: string, threadId: string) => {
        if (threadId === "thread-10") {
          return Promise.resolve([
            {
              id: "msg-th-10",
              thread_id: "thread-10",
              role: "user",
              content: "Messages for Thread 10",
              created_at: "2026-11-08T00:00:00Z",
            },
          ]);
        }
        return new Promise((resolve) => {
          resolveThread2Messages = resolve;
        });
      }
    );

    function ThreadTestHarness() {
      const [currentTh, setCurrentTh] = useState<string | null>("thread-10");
      return (
        <div>
          <button onClick={() => setCurrentTh("thread-20")}>Switch to 20</button>
          <WritingAssistantPane
            threadId={currentTh}
            onSelectThread={(t) => setCurrentTh(t)}
          />
        </div>
      );
    }

    render(<ThreadTestHarness />);

    await waitFor(() => {
      expect(screen.getByText("Messages for Thread 10")).toBeInTheDocument();
    });

    // Switch to thread 20 via prop
    fireEvent.click(screen.getByText("Switch to 20"));

    // Messages should be cleared immediately while thread 20 is fetching
    expect(screen.queryByText("Messages for Thread 10")).toBeNull();

    await waitFor(() => {
      expect(resolveThread2Messages).not.toBeNull();
    });

    // Now resolve thread 20 fetch
    resolveThread2Messages!([
      {
        id: "msg-th-20",
        thread_id: "thread-20",
        role: "user",
        content: "Messages for Thread 20",
        created_at: "2026-11-08T00:01:00Z",
      },
    ]);

    await waitFor(() => {
      expect(screen.getByText("Messages for Thread 20")).toBeInTheDocument();
    });
  });

  it("7. preserves user prompt and streamed assistant tokens during Standby -> onThreadCreated transition and shows error if stream rejects", async () => {
    vi.mocked(draftsApi.listThreadMessages).mockResolvedValue([]);

    function ControlledWritingChat() {
      const [currentTh, setCurrentTh] = useState<string | null>(null);
      return (
        <WritingAssistantPane
          threadId={currentTh}
          onSelectThread={(t) => setCurrentTh(t)}
        />
      );
    }

    vi.mocked(draftsApi.streamCoauthorChat).mockImplementationOnce(
      async (_id, _prompt, callbacks) => {
        callbacks.onThreadCreated?.({
          thread_id: "thread-stream-created-1",
          title: "Fix LaTeX Compile",
        });
        callbacks.onToken?.("Đã kiểm tra và sửa lỗi biên dịch thành công.");
        callbacks.onComplete?.({ main_tex: "\\documentclass{article}\\begin{document}Fixed\\end{document}" });
      }
    );

    render(<ControlledWritingChat />);

    const textarea = screen.getByRole("textbox");
    fireEvent.change(textarea, { target: { value: "Fix lỗi paper và compile lại" } });
    fireEvent.click(screen.getByRole("button", { name: /Gửi yêu cầu|Send prompt/i }));

    expect(await screen.findByText("Fix lỗi paper và compile lại")).toBeInTheDocument();
    expect(
      await screen.findByText(/Đã kiểm tra và sửa lỗi biên dịch thành công/i)
    ).toBeInTheDocument();
    expect(draftsApi.listThreadMessages).not.toHaveBeenCalled();

    // Also verify rejecting stream clears generating state and renders error cleanly
    vi.mocked(draftsApi.streamCoauthorChat).mockRejectedValueOnce(new Error("Mất kết nối máy chủ"));
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "Thử lại" } });
    fireEvent.click(screen.getByRole("button", { name: /Gửi yêu cầu|Send prompt/i }));

    expect(await screen.findByText(/Mất kết nối máy chủ/i)).toBeInTheDocument();
    expect(screen.queryByPlaceholderText("AI is generating...")).toBeNull();
  });
});
