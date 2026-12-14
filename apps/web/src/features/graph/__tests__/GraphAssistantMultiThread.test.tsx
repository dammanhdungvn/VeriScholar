import { useState } from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import {
  GraphAssistantPane,
  GRAPH_ASSISTANT_PROMPTS,
} from "../components/GraphAssistantPane";
import { libraryApi } from "@/features/library/api/libraryApi";
import { feedbackApi } from "@/features/feedback/api/feedbackApi";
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

  it("3. starts in Standby Mode when threadId is omitted: shows Assistant header and prompt hints", async () => {
    renderWithProviders(<GraphAssistantPane isOpen={true} onToggleOpen={vi.fn()} />);

    expect(screen.getByText("Assistant")).toBeInTheDocument();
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

    // Single-click quick chip immediately sends without requiring a second click on Send
    fireEvent.click(screen.getByText("Attention Evolution"));

    await waitFor(() => {
      expect(libraryApi.streamGraphChat).toHaveBeenCalledTimes(1);
      expect(libraryApi.streamGraphChat).toHaveBeenCalledWith(
        expect.objectContaining({
          thread_id: null,
          message: expect.stringContaining("Bahdanau Attention"),
        }),
        expect.anything()
      );
      expect(libraryApi.streamGraphChat).toHaveBeenCalledWith(
        expect.objectContaining({
          message: expect.stringContaining("Attention Is All You Need"),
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
    const traceToggle = screen.getByRole("button", { name: /Thought for 12s/i });
    expect(traceToggle).toBeInTheDocument();
    expect(screen.queryByTestId("react-tool-calls")).not.toBeInTheDocument();
    fireEvent.click(traceToggle);
    expect(screen.getByText("graph nodes")).toBeInTheDocument();
    expect(screen.getByText("Evaluated 3 citation paths.")).toBeInTheDocument();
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

  it("10. replaces temp assistant ID with done.message_id for immediate feedback, hydrates persisted feedback, and supports Submit & Retry with feedback_context", async () => {
    const serverMsgId = "aaaa1111-1111-4111-8111-111111111111";
    const submitSpy = vi.spyOn(feedbackApi, "submitFeedback").mockResolvedValue({
      rating: "negative",
      category: "incomplete_answer",
      details: "Add 2024 follow-ups",
      updated_at: "2026-11-21T12:00:00Z",
    });

    const streamSpy = vi
      .spyOn(libraryApi, "streamGraphChat")
      .mockImplementationOnce(async (_payload, callbacks) => {
        callbacks.onThreadCreated?.({
          thread_id: "graph-fb-thread-1",
          title: "Graph Feedback Thread",
        });
        callbacks.onDelta?.("Bahdanau introduced additive attention.");
        callbacks.onDone?.({
          status: "completed",
          message_id: serverMsgId,
        });
      })
      .mockImplementationOnce(async (_payload, callbacks) => {
        callbacks.onDelta?.("Bahdanau (2015) -> Vaswani (2017) -> FlashAttention (2022/2024).");
        callbacks.onDone?.({
          status: "completed",
          message_id: "bbbb2222-2222-4222-8222-222222222222",
        });
      });

    renderWithProviders(<GraphAssistantPane isOpen={true} onToggleOpen={vi.fn()} />);

    const input = screen.getByPlaceholderText(/How can I help you|Ask a follow-up/i);
    fireEvent.change(input, { target: { value: "Trace attention lineage" } });
    fireEvent.click(screen.getByRole("button", { name: /Send prompt|Gửi yêu cầu/i }));

    expect(
      await screen.findByText("Bahdanau introduced additive attention.")
    ).toBeInTheDocument();

    // Server message_id replaced the temporary client ID immediately
    const dislikeBtn = await screen.findByTestId(`dislike-msg-btn-${serverMsgId}`);
    fireEvent.click(dislikeBtn);

    fireEvent.click(screen.getByRole("radio", { name: "Incomplete answer" }));
    fireEvent.change(
      screen.getByPlaceholderText("Tell us more about your feedback..."),
      { target: { value: "Add 2024 follow-ups" } }
    );
    fireEvent.click(screen.getByRole("button", { name: "Submit & Retry" }));

    await waitFor(() => {
      expect(submitSpy).toHaveBeenCalledWith("graph_message", serverMsgId, {
        rating: "negative",
        category: "incomplete_answer",
        details: "Add 2024 follow-ups",
      });
      expect(streamSpy).toHaveBeenCalledTimes(2);
    });

    expect(streamSpy.mock.calls[1][0]).toEqual(
      expect.objectContaining({
        message: "Trace attention lineage",
        feedback_context: {
          category: "incomplete_answer",
          details: "Add 2024 follow-ups",
          reference_message_id: serverMsgId,
        },
      })
    );

    expect(
      await screen.findByText(
        "Bahdanau (2015) -> Vaswani (2017) -> FlashAttention (2022/2024)."
      )
    ).toBeInTheDocument();

    // Also verify feedback hydration on thread load
    vi.spyOn(libraryApi, "listGraphThreadMessages").mockResolvedValue([
      {
        id: "cccc3333-3333-4333-8333-333333333333",
        thread_id: "graph-hydrated-fb",
        role: "assistant",
        content: "Hydrated graph response.",
        created_at: "2026-11-21T12:00:00Z",
        feedback: {
          rating: "positive",
          category: "helpful_response",
          details: null,
          updated_at: "2026-11-21T12:01:00Z",
        },
      },
    ]);

    renderWithProviders(
      <GraphAssistantPane
        isOpen={true}
        onToggleOpen={vi.fn()}
        threadId="graph-hydrated-fb"
      />
    );

    const hydratedLikeBtn = await screen.findByTestId(
      "like-msg-btn-cccc3333-3333-4333-8333-333333333333"
    );
    expect(hydratedLikeBtn).toHaveAttribute("aria-pressed", "true");
  });

  it("11. renders up to 3 eligible recent chats in empty state and selects thread on click", async () => {
    const onSelectThreadSpy = vi.fn();
    vi.spyOn(libraryApi, "listGraphThreads").mockResolvedValue([
      {
        id: "g-1",
        title: "Attention Lineage",
        workspace_type: "graph",
        created_at: "2026-11-21T08:00:00Z",
        updated_at: "2026-11-21T11:50:00Z",
        message_count: 3,
      },
      {
        id: "g-empty",
        title: "Knowledge Graph Inquiry",
        workspace_type: "graph",
        created_at: "2026-11-21T08:00:00Z",
        updated_at: "2026-11-21T11:40:00Z",
        message_count: 0,
      },
      {
        id: "g-2",
        title: "Sparse Transformers Gap",
        workspace_type: "graph",
        created_at: "2026-11-21T08:00:00Z",
        updated_at: "2026-11-21T11:30:00Z",
        message_count: 2,
      },
      {
        id: "g-3",
        title: "RoPE Extrapolation",
        workspace_type: "graph",
        created_at: "2026-11-21T08:00:00Z",
        updated_at: "2026-11-21T11:20:00Z",
        message_count: 4,
      },
      {
        id: "g-4",
        title: "Fourth Older Thread",
        workspace_type: "graph",
        created_at: "2026-11-21T08:00:00Z",
        updated_at: "2026-11-21T11:10:00Z",
        message_count: 1,
      },
    ]);

    renderWithProviders(
      <GraphAssistantPane
        isOpen={true}
        onToggleOpen={vi.fn()}
        onSelectThread={onSelectThreadSpy}
      />
    );

    expect(await screen.findByText("Continue a recent chat")).toBeInTheDocument();
    const items = screen.getAllByTestId("recent-chat-item");
    expect(items).toHaveLength(3);
    expect(items[0]).toHaveTextContent("Attention Lineage");
    expect(items[1]).toHaveTextContent("Sparse Transformers Gap");
    expect(items[2]).toHaveTextContent("RoPE Extrapolation");
    expect(screen.queryByText("Fourth Older Thread")).toBeNull();
    expect(screen.queryByText("Knowledge Graph Inquiry")).toBeNull();

    fireEvent.click(items[1]);
    expect(onSelectThreadSpy).toHaveBeenCalledWith("g-2");
  });

  it("12. preserves unsent composer draft when triggering Submit & Retry while clearing composer on normal send", async () => {
    const serverMsgId = "dddd1111-1111-4111-8111-111111111111";
    vi.spyOn(feedbackApi, "submitFeedback").mockResolvedValue({
      rating: "negative",
      category: "incomplete_answer",
      details: "Add details",
      updated_at: "2026-11-21T12:00:00Z",
    });

    vi.spyOn(libraryApi, "streamGraphChat")
      .mockImplementationOnce(async (_payload, callbacks) => {
        callbacks.onThreadCreated?.({
          thread_id: "graph-draft-preserve-thread",
          title: "Draft Preserve Thread",
        });
        callbacks.onDelta?.("Initial graph answer.");
        callbacks.onDone?.({
          status: "completed",
          message_id: serverMsgId,
        });
      })
      .mockImplementationOnce(async (_payload, callbacks) => {
        callbacks.onDelta?.("Retried graph answer.");
        callbacks.onDone?.({
          status: "completed",
          message_id: "eeee2222-2222-4222-8222-222222222222",
        });
      });

    renderWithProviders(<GraphAssistantPane isOpen={true} onToggleOpen={vi.fn()} />);

    const input = screen.getByPlaceholderText(/How can I help you|Ask a follow-up/i);
    fireEvent.change(input, { target: { value: "Explain sparse attention" } });
    fireEvent.click(screen.getByRole("button", { name: /Send prompt|Gửi yêu cầu/i }));

    expect(await screen.findByText("Initial graph answer.")).toBeInTheDocument();
    // Normal send clears the composer input
    expect(input).toHaveValue("");

    // User types an unsent follow-up draft in the composer
    fireEvent.change(input, { target: { value: "Unsent follow-up draft" } });
    expect(input).toHaveValue("Unsent follow-up draft");

    // Trigger Dislike -> Submit & Retry on the earlier assistant message
    fireEvent.click(await screen.findByTestId(`dislike-msg-btn-${serverMsgId}`));
    fireEvent.click(screen.getByRole("radio", { name: "Incomplete answer" }));
    fireEvent.click(screen.getByRole("button", { name: "Submit & Retry" }));

    expect(await screen.findByText("Retried graph answer.")).toBeInTheDocument();
    expect(input).toHaveValue("Unsent follow-up draft");
  });

  it("13. captures follow_up_suggestions from onDone and listGraphThreadMessages, and fills+focuses composer without auto-sending", async () => {
    const streamSpy = vi
      .spyOn(libraryApi, "streamGraphChat")
      .mockImplementationOnce(async (_payload, callbacks) => {
        callbacks.onThreadCreated?.({
          thread_id: "graph-fu-thread",
          title: "Follow-up Thread",
        });
        callbacks.onDelta?.("Graph lineage response.");
        callbacks.onDone?.({
          status: "completed",
          message_id: "ffff1111-1111-4111-8111-111111111111",
          follow_up_suggestions: [
            "Trace citation ancestors for Transformer",
            "Highlight unsolved bottlenecks",
          ],
        });
      });

    const { unmount } = renderWithProviders(
      <GraphAssistantPane isOpen={true} onToggleOpen={vi.fn()} />
    );

    const input = screen.getByPlaceholderText(/How can I help you|Ask a follow-up/i);
    fireEvent.change(input, { target: { value: "Trace attention" } });
    fireEvent.click(screen.getByRole("button", { name: /Send prompt|Gửi yêu cầu/i }));

    const chip0 = await screen.findByTestId("followup-chip-0");
    expect(chip0).toHaveTextContent("Trace citation ancestors for Transformer");

    fireEvent.click(chip0);
    expect(input).toHaveValue("Trace citation ancestors for Transformer");
    expect(input).toHaveFocus();
    expect(streamSpy).toHaveBeenCalledTimes(1);

    unmount();

    vi.spyOn(libraryApi, "listGraphThreadMessages").mockResolvedValueOnce([
      {
        id: "ffff2222-2222-4222-8222-222222222222",
        thread_id: "graph-fu-hydrated",
        role: "assistant",
        content: "Hydrated graph answer.",
        created_at: "2026-11-23T00:00:00Z",
        follow_up_suggestions: ["Explore 2-hop neighborhood"],
      },
    ]);

    renderWithProviders(
      <GraphAssistantPane
        isOpen={true}
        onToggleOpen={vi.fn()}
        threadId="graph-fu-hydrated"
      />
    );

    const hydratedChip = await screen.findByTestId("followup-chip-0");
    expect(hydratedChip).toHaveTextContent("Explore 2-hop neighborhood");
  });

  it("15. GRAPH_ASSISTANT_PROMPTS keep English labels with Vietnamese prompts and guard rapid double-click while streaming", async () => {
    expect(GRAPH_ASSISTANT_PROMPTS.map((p) => p.label)).toEqual([
      "Attention Evolution",
      "Research Gaps",
      "Compare Methods",
      "ArXiv Discovery",
    ]);
    for (const item of GRAPH_ASSISTANT_PROMPTS) {
      expect(item.prompt).toMatch(/tiếng Việt/i);
      expect(item.prompt).not.toMatch(/demo/i);
    }

    let resolveStream!: () => void;
    const streamSpy = vi
      .spyOn(libraryApi, "streamGraphChat")
      .mockImplementation(
        () =>
          new Promise<void>((resolve) => {
            resolveStream = resolve;
          })
      );

    renderWithProviders(<GraphAssistantPane isOpen={true} onToggleOpen={vi.fn()} />);

    const chip = await screen.findByTestId("empty-hint-chip-0");
    fireEvent.click(chip);
    fireEvent.click(chip);

    await waitFor(() => {
      expect(streamSpy).toHaveBeenCalledTimes(1);
    });
    resolveStream();
  });
});
