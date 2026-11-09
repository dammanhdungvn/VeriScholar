import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import { GraphAssistantPane } from "../components/GraphAssistantPane";
import { libraryApi } from "@/features/library/api/libraryApi";
import { useWikiGraphStore } from "../stores/useWikiGraphStore";

function renderWithProviders(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>{ui}</BrowserRouter>
    </QueryClientProvider>
  );
}

describe("GraphAssistantMultiThread", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    useWikiGraphStore.getState().reset();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("1. displays empty state with empty-hint-chip-0..3 instead of a pre-populated mock assistant greeting bubble", async () => {
    vi.spyOn(libraryApi, "listGraphThreads").mockResolvedValue([]);

    renderWithProviders(<GraphAssistantPane isOpen={true} onToggleOpen={vi.fn()} />);

    // Should not contain fake hardcoded welcome message
    expect(
      screen.queryByText(/Tôi là Trợ lý Nghiên cứu Đồ thị Tri thức AI/i)
    ).not.toBeInTheDocument();

    // Should render empty hint chips 0 to 3
    expect(await screen.findByTestId("empty-hint-chip-0")).toBeInTheDocument();
    expect(screen.getByTestId("empty-hint-chip-1")).toBeInTheDocument();
    expect(screen.getByTestId("empty-hint-chip-2")).toBeInTheDocument();
    expect(screen.getByTestId("empty-hint-chip-3")).toBeInTheDocument();
  });

  it("2. renders math $O(N^2)$ and [[transformer]] wikilink cleanly and triggers onOpenWiki on click", async () => {
    const onOpenWiki = vi.fn();
    const testThreadId = "thread-math-wikilink";

    vi.spyOn(libraryApi, "listGraphThreads").mockResolvedValue([
      {
        id: testThreadId,
        title: "Wikilink & Math Thread",
        workspace_type: "graph",
        created_at: "2026-11-08T00:00:00Z",
        updated_at: "2026-11-08T00:00:00Z",
        message_count: 1,
      },
    ]);

    vi.spyOn(libraryApi, "listGraphThreadMessages").mockResolvedValue([
      {
        id: "msg-1",
        thread_id: testThreadId,
        role: "assistant",
        content: "Độ phức tạp tính toán là $O(N^2)$ trong kiến trúc [[transformer]].",
        created_at: "2026-11-08T00:00:00Z",
      },
    ]);

    renderWithProviders(
      <GraphAssistantPane
        isOpen={true}
        onToggleOpen={vi.fn()}
        threadId={testThreadId}
        onOpenWiki={onOpenWiki}
      />
    );

    // Wait for content with math and wikilink to render
    const wikilinkBtn = await screen.findByRole("button", {
      name: /transformer/i,
    });
    expect(wikilinkBtn).toBeInTheDocument();

    fireEvent.click(wikilinkBtn);
    expect(onOpenWiki).toHaveBeenCalledWith(
      expect.objectContaining({ slug: "transformer" })
    );
  });

  it("3. switches threads via WorkspaceThreadSwitcher, loads messages from libraryApi.listGraphThreadMessages, and updates active thread", async () => {
    const thread1 = {
      id: "thread-1",
      title: "Thread Attention Evolution",
      workspace_type: "graph",
      created_at: "2026-11-08T00:00:00Z",
      updated_at: "2026-11-08T00:00:00Z",
      message_count: 1,
    };
    const thread2 = {
      id: "thread-2",
      title: "Thread Research Gaps",
      workspace_type: "graph",
      created_at: "2026-11-08T00:00:00Z",
      updated_at: "2026-11-08T00:00:00Z",
      message_count: 1,
    };

    vi.spyOn(libraryApi, "listGraphThreads").mockResolvedValue([thread1, thread2]);

    const listMessagesSpy = vi
      .spyOn(libraryApi, "listGraphThreadMessages")
      .mockImplementation(async (threadId: string) => {
        if (threadId === "thread-1") {
          return [
            {
              id: "msg-t1",
              thread_id: "thread-1",
              role: "assistant",
              content: "Nội dung của cuộc hội thoại Attention.",
              created_at: "2026-11-08T00:00:00Z",
            },
          ];
        }
        if (threadId === "thread-2") {
          return [
            {
              id: "msg-t2",
              thread_id: "thread-2",
              role: "assistant",
              content: "Nội dung của cuộc hội thoại Research Gaps.",
              created_at: "2026-11-08T00:00:00Z",
            },
          ];
        }
        return [];
      });

    const onSelectThread = vi.fn();

    renderWithProviders(
      <GraphAssistantPane
        isOpen={true}
        onToggleOpen={vi.fn()}
        threadId="thread-1"
        onSelectThread={onSelectThread}
      />
    );

    // Initial thread 1 message should be visible
    expect(
      await screen.findByText("Nội dung của cuộc hội thoại Attention.")
    ).toBeInTheDocument();
    expect(listMessagesSpy).toHaveBeenCalledWith("thread-1");

    // Open thread switcher
    const switcherTrigger = screen.getByTestId("thread-switcher-trigger");
    fireEvent.click(switcherTrigger);

    // Click thread 2
    const thread2Item = await screen.findByTestId("thread-item-thread-2");
    fireEvent.click(thread2Item);

    expect(onSelectThread).toHaveBeenCalledWith("thread-2");
  });

  it("4. renders user message bubble with calm bordered surface instead of harsh orange bg-[#c15f3e]", async () => {
    vi.spyOn(libraryApi, "listGraphThreads").mockResolvedValue([]);
    vi.spyOn(libraryApi, "listGraphThreadMessages").mockResolvedValue([
      {
        id: "user-msg-1",
        thread_id: "th-1",
        role: "user",
        content: "Một câu hỏi nghiên cứu học thuật.",
        created_at: "2026-11-08T00:00:00Z",
      },
    ]);

    renderWithProviders(
      <GraphAssistantPane
        isOpen={true}
        onToggleOpen={vi.fn()}
        threadId="th-1"
      />
    );

    const userBubble = await screen.findByTestId("user-bubble-user-msg-1");
    expect(userBubble).toBeInTheDocument();
    expect(userBubble.className).not.toContain("bg-[#c15f3e]");
  });

  it("5. clears visible messages immediately when switching threads to prevent hydration flicker", async () => {
    let resolveThread2Promise: (value: any) => void;
    const thread2Deferred = new Promise((resolve) => {
      resolveThread2Promise = resolve;
    });

    vi.spyOn(libraryApi, "listGraphThreads").mockResolvedValue([
      {
        id: "thread-1",
        title: "Thread 1",
        workspace_type: "graph",
        created_at: "2026-11-08T00:00:00Z",
        updated_at: "2026-11-08T00:00:00Z",
      },
      {
        id: "thread-2",
        title: "Thread 2",
        workspace_type: "graph",
        created_at: "2026-11-08T00:00:00Z",
        updated_at: "2026-11-08T00:00:00Z",
      },
    ]);

    vi.spyOn(libraryApi, "listGraphThreadMessages").mockImplementation(
      async (threadId: string) => {
        if (threadId === "thread-1") {
          return [
            {
              id: "msg-1",
              thread_id: "thread-1",
              role: "assistant",
              content: "Unique Thread 1 Content",
              created_at: "2026-11-08T00:00:00Z",
            },
          ];
        }
        if (threadId === "thread-2") {
          return thread2Deferred as any;
        }
        return [];
      }
    );

    const { rerender } = renderWithProviders(
      <GraphAssistantPane
        isOpen={true}
        onToggleOpen={vi.fn()}
        threadId="thread-1"
      />
    );

    expect(await screen.findByText("Unique Thread 1 Content")).toBeInTheDocument();

    // Rerender with thread-2 (pending async response)
    rerender(
      <QueryClientProvider client={new QueryClient()}>
        <BrowserRouter>
          <GraphAssistantPane
            isOpen={true}
            onToggleOpen={vi.fn()}
            threadId="thread-2"
          />
        </BrowserRouter>
      </QueryClientProvider>
    );

    // Old message must be cleared immediately without waiting for thread 2 to resolve
    expect(screen.queryByText("Unique Thread 1 Content")).not.toBeInTheDocument();

    // Resolve thread 2
    resolveThread2Promise!([
      {
        id: "msg-2",
        thread_id: "thread-2",
        role: "assistant",
        content: "Unique Thread 2 Content",
        created_at: "2026-11-08T00:00:00Z",
      },
    ]);

    expect(await screen.findByText("Unique Thread 2 Content")).toBeInTheDocument();
  });

  it("6. emitting onThreadCreated during an active stream does NOT wipe the user message or in-flight tokens", async () => {
    vi.spyOn(libraryApi, "listGraphThreads").mockResolvedValue([]);
    const listMessagesSpy = vi
      .spyOn(libraryApi, "listGraphThreadMessages")
      .mockResolvedValue([]);

    vi.spyOn(libraryApi, "streamGraphChat").mockImplementation(
      async (_payload, callbacks) => {
        // Simulate stream producing event: thread
        callbacks.onThreadCreated?.({
          thread_id: "new-stream-thread-123",
          title: "New Stream Thread",
          workspace_type: "graph",
        });
        // Simulate stream producing tokens
        callbacks.onDelta?.("Tokens in flight...");
      }
    );

    renderWithProviders(
      <GraphAssistantPane isOpen={true} onToggleOpen={vi.fn()} />
    );

    const textarea = screen.getByPlaceholderText(/Hỏi về đồ thị tri thức/i);
    fireEvent.change(textarea, { target: { value: "Prompt to start stream" } });

    const sendBtn = screen.getByRole("button", { name: /Gửi yêu cầu/i });
    fireEvent.click(sendBtn);

    // Verify user message is present
    expect(await screen.findByText("Prompt to start stream")).toBeInTheDocument();

    // Verify streaming tokens are present
    expect(await screen.findByText("Tokens in flight...")).toBeInTheDocument();

    // Crucially: listGraphThreadMessages should NOT have been called to wipe the active stream
    expect(listMessagesSpy).not.toHaveBeenCalled();
  });
});
