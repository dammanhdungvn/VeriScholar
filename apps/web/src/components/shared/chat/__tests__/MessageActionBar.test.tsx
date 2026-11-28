import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import {
  MessageActionBar,
  isUnpersistedClientMessageId,
} from "../MessageActionBar";
import { feedbackApi } from "@/features/feedback/api/feedbackApi";

vi.mock("@/features/feedback/api/feedbackApi", () => ({
  feedbackApi: {
    submitFeedback: vi.fn(),
    deleteFeedback: vi.fn(),
  },
}));

describe("MessageActionBar", () => {
  let writeTextMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    vi.clearAllMocks();
    writeTextMock = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, {
      clipboard: {
        writeText: writeTextMock,
      },
    });
  });

  it("copies cleaned markdown via stripCitationMarkupForCopy(content) when Copy is clicked", () => {
    const rawContent =
      "Transformer achieves 28.4 BLEU [Cite:1|Translation Results] on WMT [ ↪ Core Idea ].";

    render(
      <MessageActionBar
        messageId="msg-copy-1"
        content={rawContent}
        targetType="session_turn"
      />
    );

    const copyBtn = screen.getByTestId("copy-msg-btn-msg-copy-1");
    fireEvent.click(copyBtn);

    expect(writeTextMock).toHaveBeenCalledWith(
      "Transformer achieves 28.4 BLEU on WMT."
    );
  });

  it("opens positive modal on Like -> Submit calls feedbackApi.submitFeedback with rating='positive' and 0 retry calls", async () => {
    const onRetryWithFeedback = vi.fn();
    const onFeedbackChange = vi.fn();
    vi.mocked(feedbackApi.submitFeedback).mockResolvedValue({
      rating: "positive",
      category: "helpful_response",
      details: "Great summary",
      updated_at: "2026-11-21T10:00:00Z",
    });

    render(
      <MessageActionBar
        messageId="turn-uuid-1"
        content="Sample answer"
        targetType="session_turn"
        enableRetryOnDislike={true}
        onFeedbackChange={onFeedbackChange}
        onRetryWithFeedback={onRetryWithFeedback}
      />
    );

    const likeBtn = screen.getByTestId("like-msg-btn-turn-uuid-1");
    expect(likeBtn).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(likeBtn);

    expect(
      screen.getByRole("heading", { name: "What did you like?" })
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("radio", { name: "Helpful response" }));
    fireEvent.change(
      screen.getByPlaceholderText("Tell us more about your feedback..."),
      { target: { value: "Great summary" } }
    );
    fireEvent.click(screen.getByRole("button", { name: "Submit" }));

    await waitFor(() => {
      expect(feedbackApi.submitFeedback).toHaveBeenCalledWith(
        "session_turn",
        "turn-uuid-1",
        {
          rating: "positive",
          category: "helpful_response",
          details: "Great summary",
        }
      );
    });

    expect(onRetryWithFeedback).not.toHaveBeenCalled();
    expect(onFeedbackChange).toHaveBeenCalledWith(
      "turn-uuid-1",
      expect.objectContaining({ rating: "positive", category: "helpful_response" })
    );
    await waitFor(() => {
      expect(likeBtn).toHaveAttribute("aria-pressed", "true");
    });
  });

  it("toggles off active Like button via feedbackApi.deleteFeedback without opening modal", async () => {
    const onFeedbackChange = vi.fn();
    vi.mocked(feedbackApi.deleteFeedback).mockResolvedValue(undefined);

    render(
      <MessageActionBar
        messageId="turn-uuid-2"
        content="Sample answer"
        targetType="session_turn"
        initialFeedback={{
          rating: "positive",
          category: "helpful_response",
          details: null,
          updated_at: "2026-11-21T10:00:00Z",
        }}
        onFeedbackChange={onFeedbackChange}
      />
    );

    const likeBtn = screen.getByTestId("like-msg-btn-turn-uuid-2");
    expect(likeBtn).toHaveAttribute("aria-pressed", "true");

    fireEvent.click(likeBtn);

    expect(
      screen.queryByRole("heading", { name: "What did you like?" })
    ).not.toBeInTheDocument();

    await waitFor(() => {
      expect(feedbackApi.deleteFeedback).toHaveBeenCalledWith(
        "session_turn",
        "turn-uuid-2"
      );
    });

    expect(onFeedbackChange).toHaveBeenCalledWith("turn-uuid-2", null);
    await waitFor(() => {
      expect(likeBtn).toHaveAttribute("aria-pressed", "false");
    });
  });

  it("Dislike -> Submit sends feedback with 0 retry calls; Submit & Retry sends feedback AND invokes onRetryWithFeedback(category, details)", async () => {
    const onRetryWithFeedback = vi.fn();
    vi.mocked(feedbackApi.submitFeedback).mockResolvedValue({
      rating: "negative",
      category: "incorrect_information",
      details: "Wrong memory bound",
      updated_at: "2026-11-21T10:05:00Z",
    });

    const { rerender } = render(
      <MessageActionBar
        messageId="graph-msg-1"
        content="Graph answer"
        targetType="graph_message"
        enableRetryOnDislike={true}
        onRetryWithFeedback={onRetryWithFeedback}
      />
    );

    // 1. Plain Submit -> 0 retries
    fireEvent.click(screen.getByTestId("dislike-msg-btn-graph-msg-1"));
    fireEvent.click(screen.getByRole("radio", { name: "Incorrect information" }));
    fireEvent.change(
      screen.getByPlaceholderText("Tell us more about your feedback..."),
      { target: { value: "Wrong memory bound" } }
    );
    fireEvent.click(screen.getByRole("button", { name: "Submit" }));

    await waitFor(() => {
      expect(feedbackApi.submitFeedback).toHaveBeenCalledWith(
        "graph_message",
        "graph-msg-1",
        {
          rating: "negative",
          category: "incorrect_information",
          details: "Wrong memory bound",
        }
      );
    });
    expect(onRetryWithFeedback).not.toHaveBeenCalled();

    // 2. Submit & Retry -> submitFeedback AND onRetryWithFeedback(category, details)
    vi.clearAllMocks();
    rerender(
      <MessageActionBar
        messageId="graph-msg-2"
        content="Another graph answer"
        targetType="graph_message"
        enableRetryOnDislike={true}
        onRetryWithFeedback={onRetryWithFeedback}
      />
    );

    fireEvent.click(screen.getByTestId("dislike-msg-btn-graph-msg-2"));
    fireEvent.click(screen.getByRole("radio", { name: "Incorrect information" }));
    fireEvent.change(
      screen.getByPlaceholderText("Tell us more about your feedback..."),
      { target: { value: "Wrong memory bound" } }
    );
    fireEvent.click(screen.getByRole("button", { name: "Submit & Retry" }));

    await waitFor(() => {
      expect(feedbackApi.submitFeedback).toHaveBeenCalledWith(
        "graph_message",
        "graph-msg-2",
        {
          rating: "negative",
          category: "incorrect_information",
          details: "Wrong memory bound",
        }
      );
      expect(onRetryWithFeedback).toHaveBeenCalledWith(
        "incorrect_information",
        "Wrong memory bound"
      );
    });
  });

  it("renders active thumb highlight immediately from hydrated initialFeedback without user interaction", () => {
    render(
      <MessageActionBar
        messageId="hydrated-msg-1"
        content="Hydrated answer"
        targetType="draft_message"
        enableRetryOnDislike={false}
        initialFeedback={{
          rating: "negative",
          category: "poor_formatting",
          details: "Broken table",
          updated_at: "2026-11-21T09:00:00Z",
        }}
      />
    );

    const likeBtn = screen.getByTestId("like-msg-btn-hydrated-msg-1");
    const dislikeBtn = screen.getByTestId("dislike-msg-btn-hydrated-msg-1");
    expect(likeBtn).toHaveAttribute("aria-pressed", "false");
    expect(dislikeBtn).toHaveAttribute("aria-pressed", "true");
    expect(dislikeBtn.className).toContain("text-rose-600");
  });

  it("displays non-blocking error toast when feedbackApi fails without breaking UI state", async () => {
    vi.mocked(feedbackApi.submitFeedback).mockRejectedValueOnce(
      new Error("Network error")
    );

    render(
      <MessageActionBar
        messageId="turn-err-toast-1"
        content="Response content"
        targetType="session_turn"
      />
    );

    fireEvent.click(screen.getByTestId("like-msg-btn-turn-err-toast-1"));
    fireEvent.click(screen.getByRole("button", { name: "Submit" }));

    await waitFor(() => {
      expect(screen.getByTestId("feedback-error-toast")).toBeInTheDocument();
    });
    expect(screen.getByTestId("like-msg-btn-turn-err-toast-1")).toHaveAttribute(
      "aria-pressed",
      "false"
    );
  });

  it("hides Like/Dislike for unpersisted synthetic message IDs (Copy only) and honors explicit canRate override", () => {
    expect(isUnpersistedClientMessageId("")).toBe(true);
    expect(isUnpersistedClientMessageId("   ")).toBe(true);
    expect(isUnpersistedClientMessageId("asst-1700000000")).toBe(true);
    expect(isUnpersistedClientMessageId("assistant-1700000000")).toBe(true);
    expect(isUnpersistedClientMessageId("err-1700000000")).toBe(true);
    expect(isUnpersistedClientMessageId("user-1700000000")).toBe(true);
    expect(isUnpersistedClientMessageId("temp-123")).toBe(true);
    expect(isUnpersistedClientMessageId("error-123")).toBe(true);
    expect(isUnpersistedClientMessageId("local-123")).toBe(true);
    expect(isUnpersistedClientMessageId("streaming-123")).toBe(true);
    expect(isUnpersistedClientMessageId("graph-msg-1")).toBe(false);

    const syntheticIds = [
      "asst-1700000000",
      "assistant-1700000000",
      "err-1700000000",
    ];
    for (const id of syntheticIds) {
      const { unmount } = render(
        <MessageActionBar
          messageId={id}
          content="Aborted partial response"
          targetType="session_turn"
        />
      );
      expect(screen.getByTestId(`copy-msg-btn-${id}`)).toBeInTheDocument();
      expect(screen.queryByTestId(`like-msg-btn-${id}`)).toBeNull();
      expect(screen.queryByTestId(`dislike-msg-btn-${id}`)).toBeNull();
      unmount();
    }

    // Explicit canRate={true} enables rating even for synthetic ID
    const { rerender } = render(
      <MessageActionBar
        messageId="asst-1700000000"
        content="Override enabled"
        targetType="session_turn"
        canRate={true}
      />
    );
    expect(screen.getByTestId("like-msg-btn-asst-1700000000")).toBeInTheDocument();
    expect(screen.getByTestId("dislike-msg-btn-asst-1700000000")).toBeInTheDocument();

    // Explicit canRate={false} disables rating even for persisted UUID ID
    rerender(
      <MessageActionBar
        messageId="11111111-1111-4111-8111-111111111111"
        content="Override disabled"
        targetType="session_turn"
        canRate={false}
      />
    );
    expect(
      screen.getByTestId("copy-msg-btn-11111111-1111-4111-8111-111111111111")
    ).toBeInTheDocument();
    expect(
      screen.queryByTestId("like-msg-btn-11111111-1111-4111-8111-111111111111")
    ).toBeNull();
    expect(
      screen.queryByTestId("dislike-msg-btn-11111111-1111-4111-8111-111111111111")
    ).toBeNull();
  });

  it("releases isSubmitting right after submitFeedback resolves while retry is pending and decouples retry rejection from feedback error toast", async () => {
    vi.mocked(feedbackApi.submitFeedback).mockResolvedValue({
      rating: "negative",
      category: "incomplete_answer",
      details: "Need benchmarks",
      updated_at: "2026-11-21T13:00:00Z",
    });

    let rejectRetry!: (err: Error) => void;
    const retryDeferred = new Promise<void>((_resolve, reject) => {
      rejectRetry = reject;
    });
    const onRetryWithFeedback = vi.fn().mockReturnValue(retryDeferred);

    render(
      <MessageActionBar
        messageId="persisted-turn-retry-1"
        content="Initial answer"
        targetType="session_turn"
        enableRetryOnDislike={true}
        onRetryWithFeedback={onRetryWithFeedback}
      />
    );

    fireEvent.click(screen.getByTestId("dislike-msg-btn-persisted-turn-retry-1"));
    fireEvent.click(screen.getByRole("radio", { name: "Incomplete answer" }));
    fireEvent.click(screen.getByRole("button", { name: "Submit & Retry" }));

    await waitFor(() => {
      expect(feedbackApi.submitFeedback).toHaveBeenCalledTimes(1);
      expect(onRetryWithFeedback).toHaveBeenCalledTimes(1);
    });

    // Modal should already be closed and Like/Dislike buttons enabled while retry is still pending
    expect(screen.queryByTestId("feedback-modal")).toBeNull();
    expect(screen.getByTestId("dislike-msg-btn-persisted-turn-retry-1")).not.toBeDisabled();
    expect(screen.getByTestId("like-msg-btn-persisted-turn-retry-1")).not.toBeDisabled();
    expect(screen.getByTestId("dislike-msg-btn-persisted-turn-retry-1")).toHaveAttribute(
      "aria-pressed",
      "true"
    );

    // Reject the retry stream without an explicit message -> must NOT display "Could not submit feedback..."
    rejectRetry(new Error(""));
    await waitFor(() => {
      expect(screen.getByTestId("feedback-error-toast")).toBeInTheDocument();
    });
    expect(screen.getByTestId("feedback-error-toast").textContent).not.toContain(
      "Could not submit feedback"
    );
  });
});
