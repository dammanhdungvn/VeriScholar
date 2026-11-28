import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import {
  ContextualRecentChats,
  type RecentChatItem,
} from "../ContextualRecentChats";
import { UnifiedAssistantEmptyState } from "../UnifiedAssistantEmptyState";
import { sessionsApi } from "@/features/sessions/api/sessionsApi";

describe("ContextualRecentChats", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-11-21T12:00:00Z"));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('renders heading "Continue a recent chat" and caps visible rows at maxItems (3 for /reading & /graph, 2 for /writing)', () => {
    const items: RecentChatItem[] = [
      {
        id: "chat-1",
        title: "Attention scaling laws",
        updatedAt: "2026-11-21T11:55:00Z",
        messageCount: 4,
      },
      {
        id: "chat-2",
        title: "KV cache quantization",
        updatedAt: "2026-11-21T11:00:00Z",
        messageCount: 2,
      },
      {
        id: "chat-3",
        title: "FlashAttention tiling",
        updatedAt: "2026-11-21T09:00:00Z",
        messageCount: 6,
      },
      {
        id: "chat-4",
        title: "Older experiment notes",
        updatedAt: "2026-11-20T12:00:00Z",
        messageCount: 3,
      },
    ];

    const { rerender } = render(
      <ContextualRecentChats items={items} maxItems={3} onSelect={vi.fn()} />
    );

    expect(screen.getByText("Continue a recent chat")).toBeInTheDocument();
    let rows = screen.getAllByTestId("recent-chat-item");
    expect(rows).toHaveLength(3);
    expect(rows[0]).toHaveTextContent("Attention scaling laws");
    expect(rows[1]).toHaveTextContent("KV cache quantization");
    expect(rows[2]).toHaveTextContent("FlashAttention tiling");
    expect(screen.queryByText("Older experiment notes")).toBeNull();

    rerender(
      <ContextualRecentChats items={items} maxItems={2} onSelect={vi.fn()} />
    );

    rows = screen.getAllByTestId("recent-chat-item");
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("Attention scaling laws");
    expect(rows[1]).toHaveTextContent("KV cache quantization");
    expect(screen.queryByText("FlashAttention tiling")).toBeNull();
  });

  it("excludes activeChatId and excludes unnamed 0-turn sessions (messageCount === 0 && default title)", () => {
    const items: RecentChatItem[] = [
      {
        id: "active-1",
        title: "Current Active Thread",
        updatedAt: "2026-11-21T11:58:00Z",
        messageCount: 5,
      },
      {
        id: "unnamed-empty-1",
        title: "New Conversation",
        updatedAt: "2026-11-21T11:57:00Z",
        messageCount: 0,
      },
      {
        id: "unnamed-empty-2",
        title: "Untitled Session",
        updatedAt: "2026-11-21T11:56:00Z",
        messageCount: 0,
      },
      {
        id: "unnamed-empty-3",
        title: "Phiên nghiên cứu 21/11/2026 11:50",
        updatedAt: "2026-11-21T11:50:00Z",
        messageCount: 0,
      },
      {
        id: "unnamed-empty-4",
        title: "Paper Draft — New Thread",
        updatedAt: "2026-11-21T11:45:00Z",
        messageCount: 0,
      },
      {
        id: "unnamed-empty-5",
        title: "Nghiên cứu: Attention Is All You Need",
        updatedAt: "2026-11-21T11:44:00Z",
        messageCount: 0,
      },
      {
        id: "unnamed-empty-6",
        title: "Phiên nghiên cứu: Draft Reading",
        updatedAt: "2026-11-21T11:43:00Z",
        messageCount: 0,
      },
      {
        id: "named-zero-turn",
        title: "My Transformer Notes",
        updatedAt: "2026-11-21T11:40:00Z",
        messageCount: 0,
      },
      {
        id: "eligible-paper-named",
        title: "Nghiên cứu: Attention Is All You Need",
        updatedAt: "2026-11-21T11:35:00Z",
        messageCount: 2,
      },
      {
        id: "eligible-1",
        title: "Baseline Comparison",
        updatedAt: "2026-11-21T11:30:00Z",
        messageCount: 3,
      },
    ];

    render(
      <ContextualRecentChats
        items={items}
        activeChatId="active-1"
        maxItems={5}
        onSelect={vi.fn()}
      />
    );

    const rows = screen.getAllByTestId("recent-chat-item");
    expect(rows).toHaveLength(3);
    expect(screen.queryByText("Current Active Thread")).toBeNull();
    expect(screen.queryByText("New Conversation")).toBeNull();
    expect(screen.queryByText("Untitled Session")).toBeNull();
    expect(screen.queryByText(/21\/11\/2026/)).toBeNull();
    expect(screen.queryByText("Phiên nghiên cứu: Draft Reading")).toBeNull();
    expect(screen.queryByText("Paper Draft — New Thread")).toBeNull();
    expect(rows[0]).toHaveTextContent("My Transformer Notes");
    expect(rows[1]).toHaveTextContent("Nghiên cứu: Attention Is All You Need");
    expect(rows[2]).toHaveTextContent("Baseline Comparison");
  });

  it("invokes onSelect(item.id) on click, has data-testid='recent-chat-item', and displays relative timestamp", () => {
    const onSelect = vi.fn();
    const items: RecentChatItem[] = [
      {
        id: "chat-abc",
        title: "Sparse Attention Analysis",
        updatedAt: "2026-11-21T11:45:00Z",
        messageCount: 4,
      },
      {
        id: "chat-def",
        title: "Ablation Table Review",
        updatedAt: "2026-11-19T12:00:00Z",
        messageCount: 2,
      },
    ];

    render(
      <ContextualRecentChats items={items} maxItems={3} onSelect={onSelect} />
    );

    const rows = screen.getAllByTestId("recent-chat-item");
    expect(rows[0]).toHaveTextContent("15 minutes ago");
    expect(rows[1]).toHaveTextContent("2 days ago");

    fireEvent.click(rows[0]);
    expect(onSelect).toHaveBeenCalledTimes(1);
    expect(onSelect).toHaveBeenCalledWith("chat-abc");
  });

  it("returns null (renders nothing) when no eligible recent chats exist", () => {
    const { container, rerender } = render(
      <ContextualRecentChats items={[]} onSelect={vi.fn()} />
    );
    expect(container.firstChild).toBeNull();

    rerender(
      <ContextualRecentChats
        items={[
          {
            id: "only-active",
            title: "Active Chat",
            updatedAt: "2026-11-21T11:59:00Z",
            messageCount: 2,
          },
          {
            id: "only-empty",
            title: "New Chat",
            updatedAt: "2026-11-21T11:58:00Z",
            messageCount: 0,
          },
        ]}
        activeChatId="only-active"
        onSelect={vi.fn()}
      />
    );
    expect(container.firstChild).toBeNull();
  });

  it("integrates inside UnifiedAssistantEmptyState below prompt chips and forwards document_id in sessionsApi.listSessions", async () => {
    const onSelectRecentChat = vi.fn();
    const recentChats: RecentChatItem[] = [
      {
        id: "r1",
        title: "Sparse Attention Notes",
        updatedAt: "2026-11-21T11:30:00Z",
        messageCount: 3,
      },
      {
        id: "r2",
        title: "Ablation Results",
        updatedAt: "2026-11-21T10:00:00Z",
        messageCount: 2,
      },
      {
        id: "r3",
        title: "Third Thread",
        updatedAt: "2026-11-21T09:00:00Z",
        messageCount: 1,
      },
    ];

    render(
      <UnifiedAssistantEmptyState
        onSelectPrompt={vi.fn()}
        recentChats={recentChats}
        activeChatId="r2"
        maxRecentChats={2}
        onSelectRecentChat={onSelectRecentChat}
      />
    );

    expect(screen.getByText("Continue a recent chat")).toBeInTheDocument();
    const rows = screen.getAllByTestId("recent-chat-item");
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("Sparse Attention Notes");
    expect(rows[1]).toHaveTextContent("Third Thread");

    fireEvent.click(rows[0]);
    expect(onSelectRecentChat).toHaveBeenCalledWith("r1");

    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      headers: new Headers({ "content-type": "application/json" }),
      json: async () => ({
        data: [],
        meta: { total: 0, page: 1, per_page: 5, total_pages: 0 },
        links: { first: "", prev: null, self: "", next: null, last: "" },
      }),
    });
    const originalFetch = globalThis.fetch;
    globalThis.fetch = fetchMock as unknown as typeof fetch;
    try {
      await sessionsApi.listSessions({ document_id: "doc-uuid-123", per_page: 5 });
      expect(fetchMock).toHaveBeenCalledTimes(1);
      const calledUrl = String(fetchMock.mock.calls[0][0]);
      expect(calledUrl).toContain("/sessions?");
      expect(calledUrl).toContain("document_id=doc-uuid-123");
      expect(calledUrl).toContain("per_page=5");
    } finally {
      globalThis.fetch = originalFetch;
    }
  });
});
