import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { fetchEventSource } from "@microsoft/fetch-event-source";
import { normalizeCitation, useStreamingChat } from "../hooks/useStreamingChat";

vi.mock("@microsoft/fetch-event-source", () => ({
  fetchEventSource: vi.fn(),
}));

vi.mock("@/features/sessions/api/sessionsApi", () => ({
  sessionsApi: {
    createSession: vi.fn(),
    listSessionMessages: vi.fn(),
    clearSessionMessages: vi.fn(),
  },
}));

describe("normalizeCitation", () => {
  it("preserves full bounding_boxes array and assigns primary bbox", () => {
    const raw = {
      citation_id: "cit_1",
      paper_id: "doc-123",
      page_number: 1,
      bounding_boxes: [
        [0.1, 0.2, 0.4, 0.3, 1],
        [0.1, 0.35, 0.4, 0.45, 1],
      ],
      document_title: "Test Paper",
    };

    const normalized = normalizeCitation(raw);
    expect(normalized.citation_id).toBe("cit_1");
    expect(normalized.paper_id).toBe("doc-123");
    expect(normalized.page).toBe(1);
    expect(normalized.bbox).toEqual([0.1, 0.2, 0.4, 0.3, 1]);
    expect(normalized.bounding_boxes).toEqual([
      [0.1, 0.2, 0.4, 0.3, 1],
      [0.1, 0.35, 0.4, 0.45, 1],
    ]);
  });

  it("falls back to wrapping single bbox in bounding_boxes when bounding_boxes is missing", () => {
    const raw = {
      citation_id: "cit_2",
      document_id: "doc-456",
      page: 2,
      bbox: [0.05, 0.1, 0.5, 0.2, 2],
      paper_title: "Single Bbox Paper",
    };

    const normalized = normalizeCitation(raw);
    expect(normalized.citation_id).toBe("cit_2");
    expect(normalized.paper_id).toBe("doc-456");
    expect(normalized.page).toBe(2);
    expect(normalized.bbox).toEqual([0.05, 0.1, 0.5, 0.2, 2]);
    expect(normalized.bounding_boxes).toEqual([[0.05, 0.1, 0.5, 0.2, 2]]);
  });

  it("deduplicates citations with identical citation_id across multi-turn streaming chunks", () => {
    const rawList1 = [
      { citation_id: "cit_1", document_id: "doc-1", page_number: 1, title: "Paper 1" },
    ];
    const rawList2 = [
      { citation_id: "cit_1", document_id: "doc-1", page_number: 1, title: "Paper 1" },
      { citation_id: "cit_2", document_id: "doc-2", page_number: 2, title: "Paper 2" },
    ];

    const merged = new Map<string, ReturnType<typeof normalizeCitation>>();
    for (const c of [...rawList1.map(normalizeCitation), ...rawList2.map(normalizeCitation)]) {
      const key = c.citation_id || `${c.paper_id}:${c.page}:${c.snippet?.slice(0, 50)}`;
      merged.set(key, c);
    }
    const deduplicated = Array.from(merged.values());

    expect(deduplicated).toHaveLength(2);
    expect(deduplicated.map((c) => c.citation_id)).toEqual(["cit_1", "cit_2"]);
  });
});

describe("useStreamingChat composer draft preservation", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("preserves unsent composer inputText when sendMessage is called with an explicit prompt (e.g. Submit & Retry), and clears it when sending from inputText", async () => {
    vi.mocked(fetchEventSource).mockImplementation(async (_url, opts: any) => {
      opts.onmessage?.({
        event: "done",
        data: JSON.stringify({ type: "done", turn_id: "turn-retry-1", finish_reason: "stop" }),
      });
    });

    const { result } = renderHook(() =>
      useStreamingChat({ activeSessionId: "session-1" })
    );

    act(() => {
      result.current.setInputText("Unsent draft question");
    });
    expect(result.current.inputText).toBe("Unsent draft question");

    await act(async () => {
      await result.current.sendMessage("Preceding prompt to retry", undefined, "session-1", {
        category: "incomplete_answer",
        details: "More depth",
        reference_message_id: "turn-old-1",
      });
    });

    expect(result.current.inputText).toBe("Unsent draft question");

    // Sending without explicitPrompt consumes and clears inputText
    await act(async () => {
      await result.current.sendMessage();
    });
    expect(result.current.inputText).toBe("");
  });

  it("clears inputText when setInputText(chipPrompt) is followed by sendMessage(chipPrompt) without feedbackContext (hint chips)", async () => {
    vi.mocked(fetchEventSource).mockImplementation(async (_url, opts: any) => {
      opts.onmessage?.({
        event: "done",
        data: JSON.stringify({ type: "done", turn_id: "turn-chip-1", finish_reason: "stop" }),
      });
    });

    const { result } = renderHook(() =>
      useStreamingChat({ activeSessionId: "session-1" })
    );

    const chipPrompt = "Hãy tóm tắt ngắn gọn và toàn diện nội dung bài báo này.";
    act(() => {
      result.current.setInputText(chipPrompt);
    });
    expect(result.current.inputText).toBe(chipPrompt);

    await act(async () => {
      await result.current.sendMessage(chipPrompt);
    });
    expect(result.current.inputText).toBe("");

    // Retrying with feedbackContext while user has an unsent draft preserves that draft
    act(() => {
      result.current.setInputText("Unsent follow-up draft");
    });
    await act(async () => {
      await result.current.sendMessage(chipPrompt, undefined, "session-1", {
        category: "incomplete_answer",
        details: "Include tables",
        reference_message_id: "turn-chip-1",
      });
    });
    expect(result.current.inputText).toBe("Unsent follow-up draft");
  });

  it("captures follow_up_suggestions from SSE done event and hydrates them from listSessionMessages", async () => {
    const { sessionsApi } = await import("@/features/sessions/api/sessionsApi");

    vi.mocked(fetchEventSource).mockImplementationOnce(async (_url, opts: any) => {
      opts.onmessage?.({
        event: "token",
        data: JSON.stringify({ type: "token", token: "Attention scales quadratically." }),
      });
      opts.onmessage?.({
        event: "done",
        data: JSON.stringify({
          type: "done",
          turn_id: "turn-fu-1",
          finish_reason: "stop",
          follow_up_suggestions: [
            "Compare with FlashAttention memory complexity",
            "Inspect multi-head projections",
          ],
        }),
      });
    });

    const { result } = renderHook(() =>
      useStreamingChat({ activeSessionId: "session-fu-1" })
    );

    await act(async () => {
      await result.current.sendMessage("Explain attention complexity");
    });

    const streamedAssistant = result.current.messages.find(
      (m) => m.role === "assistant"
    );
    expect(streamedAssistant?.followUpSuggestions).toEqual([
      "Compare with FlashAttention memory complexity",
      "Inspect multi-head projections",
    ]);

    vi.mocked(sessionsApi.listSessionMessages).mockResolvedValueOnce({
      data: [
        {
          id: "turn-fu-hydrated",
          session_id: "session-fu-1",
          question: "Explain positional encoding",
          answer: "Sinusoidal embeddings encode token order.",
          citations: [],
          created_at: "2026-11-23T00:00:00Z",
          follow_up_suggestions: ["Compare RoPE vs sinusoidal PE"],
        },
      ],
      meta: { total: 1, page: 1, per_page: 20, total_pages: 1 },
    } as any);

    await act(async () => {
      await result.current.loadExistingSession("session-fu-1");
    });

    const hydratedAssistant = result.current.messages.find(
      (m) => m.role === "assistant"
    );
    expect(hydratedAssistant?.followUpSuggestions).toEqual([
      "Compare RoPE vs sinusoidal PE",
    ]);
  });
});
