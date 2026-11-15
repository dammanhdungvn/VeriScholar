import { useState } from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import { GraphAssistantPane } from "../components/GraphAssistantPane";
import { libraryApi } from "@/features/library/api/libraryApi";
import { useKnowledgeGraphStore } from "../stores/useKnowledgeGraphStore";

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
    useKnowledgeGraphStore.getState().reset();
    vi.spyOn(libraryApi, "listGraphThreads").mockResolvedValue([]);
    vi.spyOn(libraryApi, "createGraphThread").mockResolvedValue({
      id: "thread-default-id",
      title: "New Thread",
      workspace_type: "graph",
      created_at: "2026-11-08T00:00:00Z",
      updated_at: "2026-11-08T00:00:00Z",
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("1. displays empty state with empty-hint-chip-0..3 in Standby Mode without pre-creating sessions", async () => {
    renderWithProviders(<GraphAssistantPane isOpen={true} onToggleOpen={vi.fn()} />);

    // Zero API calls to create thread on entry
    expect(libraryApi.createGraphThread).not.toHaveBeenCalled();

    // Compact thread switcher & New Conversation button are present in header
    expect(screen.getByTestId("thread-switcher-trigger")).toBeInTheDocument();
    expect(screen.getByTestId("new-conversation-btn")).toBeInTheDocument();

    // Should render empty hint chips 0 to 3
    expect(await screen.findByTestId("empty-hint-chip-0")).toBeInTheDocument();
    expect(screen.getByTestId("empty-hint-chip-1")).toBeInTheDocument();
    expect(screen.getByTestId("empty-hint-chip-2")).toBeInTheDocument();
    expect(screen.getByTestId("empty-hint-chip-3")).toBeInTheDocument();
  });

  it("2. renders math $O(N^2)$ and [[transformer]] wikilink cleanly and triggers onOpenWiki on click", async () => {
    const onOpenWiki = vi.fn();
    const testThreadId = "thread-math-wikilink";

    vi.spyOn(libraryApi, "listGraphThreadMessages").mockResolvedValue([
      {
        id: "msg-1",
        thread_id: testThreadId,
        role: "assistant",
        content: "Computational complexity is $O(N^2)$ in [[transformer]] architecture.",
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

  it("3. starts in Standby Mode when threadId is omitted: shows AI Graph Assistant header and prompt hints", async () => {
    renderWithProviders(<GraphAssistantPane isOpen={true} onToggleOpen={vi.fn()} />);

    expect(screen.getByText("AI Graph Assistant")).toBeInTheDocument();
    expect(screen.getByText("Attention Evolution")).toBeInTheDocument();
    expect(screen.getByText("Research Gaps")).toBeInTheDocument();
    expect(screen.getByText("Compare Methods")).toBeInTheDocument();
    expect(screen.getByText("ArXiv Discovery")).toBeInTheDocument();
  });

  it("4. renders user message bubble with calm bordered surface instead of harsh orange bg-[#c15f3e]", async () => {
    vi.spyOn(libraryApi, "listGraphThreadMessages").mockResolvedValue([
      {
        id: "user-msg-1",
        thread_id: "th-1",
        role: "user",
        content: "Research query about graph.",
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

  it("5. when mounted with threadId, hydrates turns via libraryApi.listGraphThreadMessages from PostgreSQL", async () => {
    const listMessagesSpy = vi
      .spyOn(libraryApi, "listGraphThreadMessages")
      .mockResolvedValue([
        {
          id: "msg-t1",
          thread_id: "thread-1",
          role: "assistant",
          content: "Analysis of Attention mechanism evolution.",
          created_at: "2026-11-08T00:00:00Z",
        },
      ]);

    renderWithProviders(
      <GraphAssistantPane
        isOpen={true}
        onToggleOpen={vi.fn()}
        threadId="thread-1"
      />
    );

    expect(
      await screen.findByText("Analysis of Attention mechanism evolution.")
    ).toBeInTheDocument();
    expect(listMessagesSpy).toHaveBeenCalledWith("thread-1");
  });

  it("6. sending first prompt in Standby Mode streams with thread_id: null and invokes onSelectThread", async () => {
    const onSelectThreadSpy = vi.fn();
    vi.spyOn(libraryApi, "streamGraphChat").mockImplementation(
      async (_payload, callbacks) => {
        callbacks.onThreadCreated?.({
          thread_id: "graph-new-thread-123",
          title: "Attention Evolution Chat",
        });
        callbacks.onDelta?.("Attention mechanism is derived from seq2seq.");
      }
    );

    renderWithProviders(
      <GraphAssistantPane
        isOpen={true}
        onToggleOpen={vi.fn()}
        onSelectThread={onSelectThreadSpy}
      />
    );

    // Click quick chip
    fireEvent.click(screen.getByText("Attention Evolution"));

    // Send prompt
    const sendBtn = screen.getByRole("button", { name: /Gửi yêu cầu|Send prompt/i });
    fireEvent.click(sendBtn);

    await waitFor(() => {
      expect(libraryApi.streamGraphChat).toHaveBeenCalledWith(
        expect.objectContaining({
          thread_id: null,
          message: expect.stringContaining("Bahdanau Attention"),
        }),
        expect.anything()
      );
    });

    await waitFor(() => {
      expect(onSelectThreadSpy).toHaveBeenCalledWith("graph-new-thread-123");
    });
  });

  it("7. clears visible messages immediately when switching threadId prop to prevent hydration flicker", async () => {
    let resolveThread2Promise: (value: any) => void;
    const thread2Deferred = new Promise((resolve) => {
      resolveThread2Promise = resolve;
    });

    vi.spyOn(libraryApi, "listGraphThreadMessages").mockImplementation(
      async (threadId: string) => {
        if (threadId === "thread-1") {
          return [
            {
              id: "msg-th-1",
              thread_id: "thread-1",
              role: "assistant",
              content: "Messages for Thread 1",
              created_at: "2026-11-08T00:00:00Z",
            },
          ];
        }
        return (await thread2Deferred) as any;
      }
    );

    function ThreadSwitchHarness() {
      const [threadId, setThreadId] = useState<string | null>("thread-1");
      return (
        <div>
          <button onClick={() => setThreadId("thread-2")}>Switch to Thread 2</button>
          <GraphAssistantPane
            isOpen={true}
            onToggleOpen={vi.fn()}
            threadId={threadId}
          />
        </div>
      );
    }

    renderWithProviders(<ThreadSwitchHarness />);

    expect(await screen.findByText("Messages for Thread 1")).toBeInTheDocument();

    // Click to switch
    fireEvent.click(screen.getByText("Switch to Thread 2"));

    // Should immediately clear previous messages
    expect(screen.queryByText("Messages for Thread 1")).toBeNull();

    // Resolve thread 2
    resolveThread2Promise!([
      {
        id: "msg-th-2",
        thread_id: "thread-2",
        role: "assistant",
        content: "Messages for Thread 2",
        created_at: "2026-11-08T00:01:00Z",
      },
    ]);

    expect(await screen.findByText("Messages for Thread 2")).toBeInTheDocument();
  });

  it("8. hydrates thought_duration_seconds, worked_seconds, and timeline_events without duplicating legacy toolCalls pills", async () => {
    vi.spyOn(libraryApi, "listGraphThreadMessages").mockResolvedValue([
      {
        id: "msg-hydrated-1",
        thread_id: "thread-hydrated",
        role: "assistant",
        content: "Synthesized answer from graph.",
        reasoning_trace: "Evaluated 3 citation paths.",
        thought_duration_seconds: 6,
        worked_seconds: 12,
        timeline_events: [
          {
            id: "tl-1",
            seq: 1,
            group: "explore",
            kind: "search",
            status: "done",
            title: "Searched graph nodes",
            matches_count: 3,
          },
        ],
        tool_calls: [{ name: "search_knowledge_graph" }],
        created_at: "2026-11-08T00:00:00Z",
      },
    ]);

    renderWithProviders(
      <GraphAssistantPane
        isOpen={true}
        onToggleOpen={vi.fn()}
        threadId="thread-hydrated"
      />
    );

    expect(await screen.findByText("Synthesized answer from graph.")).toBeInTheDocument();
    expect(screen.getByText(/Thought for 6s/i)).toBeInTheDocument();
    expect(screen.getByText(/Worked for 12s/i)).toBeInTheDocument();
    expect(screen.queryByTestId("react-tool-calls")).not.toBeInTheDocument();
  });

  it("9. lists graph threads in header history switcher, switches thread, and resets to standby via + New Conversation", async () => {
    const onSelectThreadSpy = vi.fn();
    vi.spyOn(libraryApi, "listGraphThreads").mockResolvedValue([
      {
        id: "graph-th-1",
        title: "Transformer Lineage",
        workspace_type: "graph",
        folder_id: "folder-1",
        created_at: "2026-11-08T00:00:00Z",
        updated_at: "2026-11-08T00:00:00Z",
        message_count: 2,
      },
    ]);
    vi.spyOn(libraryApi, "listGraphThreadMessages").mockResolvedValue([
      {
        id: "m-1",
        thread_id: "graph-th-1",
        role: "assistant",
        content: "Loaded historical graph thread.",
        created_at: "2026-11-08T00:00:00Z",
      },
    ]);

    renderWithProviders(
      <GraphAssistantPane
        isOpen={true}
        onToggleOpen={vi.fn()}
        folderId="folder-1"
        onSelectThread={onSelectThreadSpy}
      />
    );

    await waitFor(() => {
      expect(libraryApi.listGraphThreads).toHaveBeenCalledWith("folder-1");
    });

    fireEvent.click(screen.getByTestId("thread-switcher-trigger"));
    const threadItem = await screen.findByTestId("thread-item-graph-th-1");
    fireEvent.click(threadItem);

    expect(onSelectThreadSpy).toHaveBeenCalledWith("graph-th-1");
    expect(await screen.findByText("Loaded historical graph thread.")).toBeInTheDocument();

    // Click sibling + New Conversation button
    fireEvent.click(screen.getByTestId("new-conversation-btn"));
    expect(onSelectThreadSpy).toHaveBeenLastCalledWith(null);
    expect(await screen.findByTestId("chat-empty-state")).toBeInTheDocument();
  });
});
