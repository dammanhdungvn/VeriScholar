import { describe, it, expect, vi, beforeEach } from "vitest";
import { fetchEventSource } from "@microsoft/fetch-event-source";
import { draftsApi } from "../api/draftsApi";

vi.mock("@microsoft/fetch-event-source", () => ({
  fetchEventSource: vi.fn(),
}));

describe("draftsApi.streamDraftChat Firefox input-stream resilience", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("suppresses spurious Firefox 'Error in input stream' thrown after done event", async () => {
    const onComplete = vi.fn();
    const onError = vi.fn();
    const onToken = vi.fn();

    vi.mocked(fetchEventSource).mockImplementation(async (_url, opts: any) => {
      opts.onmessage?.({
        event: "token",
        data: JSON.stringify({ delta: "Đã cập nhật Related Work thành công." }),
      });
      opts.onmessage?.({
        event: "done",
        data: JSON.stringify({ final_answer: "Đã cập nhật Related Work thành công." }),
      });
      // Firefox throws TypeError("Error in input stream") when chunked SSE closes right after done
      opts.onerror?.(new TypeError("Error in input stream"));
    });

    await expect(
      draftsApi.streamDraftChat("draft-1", "Draft Related Work", {
        onToken,
        onComplete,
        onError,
      })
    ).rejects.toMatchObject({ name: "AbortError" });

    expect(onComplete).toHaveBeenCalledTimes(1);
    expect(onError).not.toHaveBeenCalled();
  });

  it("propagates real mid-stream errors before done exactly once to onError", async () => {
    const onError = vi.fn();

    vi.mocked(fetchEventSource).mockImplementation(async (_url, opts: any) => {
      opts.onerror?.(new TypeError("Error in input stream"));
    });

    await expect(
      draftsApi.streamDraftChat("draft-1", "Draft Related Work", { onError })
    ).rejects.toThrow("Error in input stream");

    expect(onError).toHaveBeenCalledTimes(1);
  });
});
