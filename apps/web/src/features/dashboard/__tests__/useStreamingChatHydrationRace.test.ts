import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { fetchEventSource } from "@microsoft/fetch-event-source";
import { sessionsApi } from "@/features/sessions/api/sessionsApi";
import { useStreamingChat } from "../hooks/useStreamingChat";

vi.mock("@microsoft/fetch-event-source", () => ({
  fetchEventSource: vi.fn(),
}));

describe("useStreamingChat loadExistingSession hydration race", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("does not wipe active streaming messages when an earlier listSessionMessages resolves empty", async () => {
    let resolveListMessages!: (value: { data: [] }) => void;
    const pendingList = new Promise<{ data: [] }>((resolve) => {
      resolveListMessages = resolve;
    });

    vi.spyOn(sessionsApi, "listSessionMessages").mockReturnValue(
      pendingList as unknown as ReturnType<typeof sessionsApi.listSessionMessages>
    );

    let resolveStream!: () => void;
    vi.mocked(fetchEventSource).mockImplementation(async (_url, opts: any) => {
      opts.onmessage?.({
        event: "token",
        data: JSON.stringify({ token: "Tóm tắt tiếng Việt" }),
      });
      await new Promise<void>((resolve) => {
        resolveStream = resolve;
      });
      opts.onmessage?.({
        event: "done",
        data: JSON.stringify({ content: "Tóm tắt tiếng Việt" }),
      });
    });

    const { result } = renderHook(() =>
      useStreamingChat({ activeSessionId: "sess-race-1" })
    );

    // 1. Start loading session history (GET /sessions/sess-race-1/messages in flight)
    let loadPromise!: Promise<void>;
    act(() => {
      loadPromise = result.current.loadExistingSession("sess-race-1");
    });

    // 2. User immediately clicks starter chip while GET /messages is still pending
    let sendPromise!: Promise<void>;
    act(() => {
      sendPromise = result.current.sendMessage("Tóm tắt bài báo này");
    });

    // 3. Earlier GET /messages resolves with empty array []
    await act(async () => {
      resolveListMessages({ data: [] });
      await loadPromise;
    });

    // 4. Streaming messages must NOT be wiped to []
    expect(result.current.messages.length).toBe(2);
    expect(result.current.messages[0].role).toBe("user");
    expect(result.current.messages[1].role).toBe("assistant");

    // 5. Complete stream cleanly
    await act(async () => {
      resolveStream();
      await sendPromise;
    });

    expect(result.current.messages.length).toBe(2);
    expect(result.current.messages[1].content).toContain("Tóm tắt tiếng Việt");
  });
});
