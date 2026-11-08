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
    vi.mocked(draftsApi.listDraftThreads).mockResolvedValue([
      {
        id: "thread-math",
        title: "Toán học & LaTeX",
        workspace_type: "writing",
        draft_id: "draft-multi-123",
        created_at: "2026-11-08T00:00:00Z",
        updated_at: "2026-11-08T00:00:00Z",
        message_count: 1,
      },
    ]);

    vi.mocked(draftsApi.listThreadMessages).mockResolvedValue([
      {
        id: "msg-math-1",
        thread_id: "thread-math",
        role: "assistant",
        content:
          "Công thức Einstein:\n\n$$E=mc^2$$\n\n```latex\n\\section{Giới thiệu}\n\\begin{equation}\nE=mc^2\n\\end{equation}\n```",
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

    // Verify code block is rendered as pre/code and not flat whitespace-pre-wrap
    const codeBlock = document.querySelector("pre code");
    expect(codeBlock).not.toBeNull();
    expect(codeBlock?.textContent).toContain("\\section{Giới thiệu}");
  });

  it("2. clicking model-selector-btn renders model-selector-popover with align='right' (right-0 class, NOT left-0)", async () => {
    vi.mocked(draftsApi.listDraftThreads).mockResolvedValue([]);

    render(<WritingAssistantPane />);

    const modelBtn = screen.getByTestId("model-selector-btn");
    expect(modelBtn).toBeInTheDocument();

    fireEvent.click(modelBtn);

    const popover = screen.getByTestId("model-selector-popover");
    expect(popover).toBeInTheDocument();
    expect(popover).toHaveClass("right-0");
    expect(popover).not.toHaveClass("left-0");
  });

  it("3. clicking + Cuộc hội thoại mới creates a new thread via draftsApi.createDraftThread and clears visible messages while keeping old thread selectable", async () => {
    const thread1 = {
      id: "thread-1",
      title: "Hội thoại 1",
      workspace_type: "writing",
      draft_id: "draft-multi-123",
      created_at: "2026-11-08T00:00:00Z",
      updated_at: "2026-11-08T00:00:00Z",
      message_count: 1,
    };

    const thread2 = {
      id: "thread-2",
      title: "Cuộc hội thoại mới",
      workspace_type: "writing",
      draft_id: "draft-multi-123",
      created_at: "2026-11-08T01:00:00Z",
      updated_at: "2026-11-08T01:00:00Z",
      message_count: 0,
    };

    vi.mocked(draftsApi.listDraftThreads).mockResolvedValue([thread1]);
    vi.mocked(draftsApi.listThreadMessages).mockResolvedValue([
      {
        id: "msg-old-1",
        thread_id: "thread-1",
        role: "user",
        content: "Nội dung hội thoại cũ số 1",
        created_at: "2026-11-08T00:00:00Z",
      },
    ]);
    vi.mocked(draftsApi.createDraftThread).mockResolvedValue(thread2);

    render(<WritingAssistantPane threadId="thread-1" />);

    // Verify initial message shows up
    await waitFor(() => {
      expect(screen.getByText("Nội dung hội thoại cũ số 1")).toBeInTheDocument();
    });

    // Open thread switcher
    const switcherTrigger = screen.getByTestId("thread-switcher-trigger");
    fireEvent.click(switcherTrigger);

    // Click + Cuộc hội thoại mới
    const newThreadBtn = screen.getByTestId("new-thread-btn");
    fireEvent.click(newThreadBtn);

    await waitFor(() => {
      expect(draftsApi.createDraftThread).toHaveBeenCalledWith("draft-multi-123");
    });

    // Visible messages should be cleared for the new thread
    await waitFor(() => {
      expect(screen.queryByText("Nội dung hội thoại cũ số 1")).toBeNull();
    });

    // Re-open switcher and verify old thread is still available
    fireEvent.click(screen.getByTestId("thread-switcher-trigger"));
    expect(screen.getByTestId("thread-item-thread-1")).toBeInTheDocument();
  });

  it("4. when mounted with threadId, WritingAssistantPane hydrates turns via draftsApi.listThreadMessages", async () => {
    vi.mocked(draftsApi.listDraftThreads).mockResolvedValue([
      {
        id: "thread-hydrated",
        title: "Cuộc hội thoại từ PostgreSQL",
        workspace_type: "writing",
        draft_id: "draft-multi-123",
        created_at: "2026-11-08T00:00:00Z",
        updated_at: "2026-11-08T00:00:00Z",
        message_count: 2,
      },
    ]);

    vi.mocked(draftsApi.listThreadMessages).mockResolvedValue([
      {
        id: "msg-user-h",
        thread_id: "thread-hydrated",
        role: "user",
        content: "Tóm tắt chương 2",
        created_at: "2026-11-08T00:01:00Z",
      },
      {
        id: "msg-asst-h",
        thread_id: "thread-hydrated",
        role: "assistant",
        content: "Chương 2 trình bày kiến trúc mô hình...",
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
      expect(screen.getByText("Tóm tắt chương 2")).toBeInTheDocument();
      expect(
        screen.getByText(/Chương 2 trình bày kiến trúc mô hình/i)
      ).toBeInTheDocument();
    });
  });

  it("5. clears messages and threads when switching to another draft with no saved chat history", async () => {
    // Draft A has messages in localStorage
    localStorage.setItem(
      "verischolar_writing_chat_draft-A",
      JSON.stringify([
        {
          id: "msg-draft-A",
          role: "assistant",
          content: "Nội dung của Draft A",
        },
      ])
    );

    useWritingStore.setState({ activeDraftId: "draft-A" });
    const { rerender } = render(<WritingAssistantPane key="draft-A" />);

    expect(screen.getByText("Nội dung của Draft A")).toBeInTheDocument();

    // Switch to Draft B (no localStorage messages)
    useWritingStore.setState({ activeDraftId: "draft-B", activeThreadId: null });
    rerender(<WritingAssistantPane key="draft-B" />);

    await waitFor(() => {
      expect(screen.queryByText("Nội dung của Draft A")).toBeNull();
    });
  });

  it("6. clears visible messages immediately on thread selection to prevent message flicker", async () => {
    const thread1 = {
      id: "thread-10",
      title: "Thread 10",
      workspace_type: "writing",
      draft_id: "draft-multi-123",
      created_at: "2026-11-08T00:00:00Z",
      updated_at: "2026-11-08T00:00:00Z",
      message_count: 1,
    };
    const thread2 = {
      id: "thread-20",
      title: "Thread 20",
      workspace_type: "writing",
      draft_id: "draft-multi-123",
      created_at: "2026-11-08T00:00:00Z",
      updated_at: "2026-11-08T00:00:00Z",
      message_count: 1,
    };

    vi.mocked(draftsApi.listDraftThreads).mockResolvedValue([thread1, thread2]);

    let resolveThread2Messages: ((value: any) => void) | null = null;
    vi.mocked(draftsApi.listThreadMessages).mockImplementation(
      (_draftId: string, threadId: string) => {
        if (threadId === "thread-10") {
          return Promise.resolve([
            {
              id: "msg-th-10",
              thread_id: "thread-10",
              role: "user",
              content: "Tin nhắn Thread 10",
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
        <WritingAssistantPane
          threadId={currentTh}
          onSelectThread={(t) => setCurrentTh(t)}
        />
      );
    }

    render(<ThreadTestHarness />);

    await waitFor(() => {
      expect(screen.getByText("Tin nhắn Thread 10")).toBeInTheDocument();
    });

    // Switch to thread 20
    fireEvent.click(screen.getByTestId("thread-switcher-trigger"));
    fireEvent.click(screen.getByTestId("thread-item-thread-20"));

    // Messages should be cleared immediately even though thread 20 is still fetching
    expect(screen.queryByText("Tin nhắn Thread 10")).toBeNull();

    // Wait for listThreadMessages to be invoked for thread 20
    await waitFor(() => {
      expect(resolveThread2Messages).not.toBeNull();
    });

    // Now resolve thread 20 fetch
    resolveThread2Messages!([
      {
        id: "msg-th-20",
        thread_id: "thread-20",
        role: "user",
        content: "Tin nhắn Thread 20",
        created_at: "2026-11-08T00:01:00Z",
      },
    ]);

    await waitFor(() => {
      expect(screen.getByText("Tin nhắn Thread 20")).toBeInTheDocument();
    });
  });
});
