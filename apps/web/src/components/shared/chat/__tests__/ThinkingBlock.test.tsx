import { render, screen, fireEvent, act, renderHook } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { ThinkingBlock } from "../ThinkingBlock";
import { useRafStreamBuffer } from "../useRafStreamBuffer";

describe("ThinkingBlock Component", () => {
  it("is expanded while isStreaming=true and hasAnswerStarted=false, rendering markdown in the vertical rail", () => {
    render(
      <ThinkingBlock
        thought="**Analyze** the problem carefully."
        isStreaming={true}
        hasAnswerStarted={false}
        durationSeconds={3}
      />
    );

    const toggle = screen.getByRole("button", { name: /Thought for 3s/i });
    expect(toggle).toBeInTheDocument();
    expect(toggle).toHaveAttribute("aria-expanded", "true");

    const strongEl = screen.getByText("Analyze");
    expect(strongEl.tagName.toLowerCase()).toBe("strong");

    const content = screen.getByTestId("reasoning-content");
    expect(content).toBeInTheDocument();
    expect(content.className).toContain("border-l");
    expect(content.className).not.toContain("border-l-2");

    // Minimalist borderless inline toggle (no heavy pill chrome) with ChevronRight rotated 90deg
    expect(toggle.className).not.toContain("border-[#e5dfd4]");
    expect(toggle.className).not.toContain("bg-[#f4efe6]");
    const chevron = toggle.querySelector("svg.lucide-chevron-right");
    expect(chevron).not.toBeNull();
    expect(chevron?.getAttribute("class")).toContain("rotate-90");
  });

  it("automatically collapses into single-line pill when hasAnswerStarted transitions from false to true", () => {
    const { rerender } = render(
      <ThinkingBlock
        thought="Checking definitions and constraints."
        isStreaming={true}
        hasAnswerStarted={false}
        durationSeconds={5}
      />
    );

    const toggle = screen.getByRole("button", { name: /Thought for 5s/i });
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("Checking definitions and constraints.")).toBeInTheDocument();

    // Answer starts streaming
    rerender(
      <ThinkingBlock
        thought="Checking definitions and constraints."
        isStreaming={true}
        hasAnswerStarted={true}
        durationSeconds={5}
      />
    );

    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(
      screen.queryByText("Checking definitions and constraints.")
    ).not.toBeInTheDocument();
    expect(screen.queryByTestId("reasoning-content")).not.toBeInTheDocument();
  });

  it("respects manual user expand toggle after auto-collapse and prevents stream updates from collapsing it", () => {
    const { rerender } = render(
      <ThinkingBlock
        thought="Synthesizing multi-hop proof."
        isStreaming={true}
        hasAnswerStarted={true}
        durationSeconds={4}
      />
    );

    const toggle = screen.getByRole("button", { name: /Thought for 4s/i });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("Synthesizing multi-hop proof.")).not.toBeInTheDocument();

    // User manually clicks to expand
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("Synthesizing multi-hop proof.")).toBeInTheDocument();

    // Subsequent stream update arrives while stream is finishing
    rerender(
      <ThinkingBlock
        thought="Synthesizing multi-hop proof. Complete."
        isStreaming={false}
        hasAnswerStarted={true}
        durationSeconds={4}
      />
    );

    // Manual expansion remains respected!
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(
      screen.getByText("Synthesizing multi-hop proof. Complete.")
    ).toBeInTheDocument();
  });

  it("respects manual collapse during thinking stream", () => {
    const { rerender } = render(
      <ThinkingBlock
        thought="Checking references."
        isStreaming={true}
        hasAnswerStarted={false}
        durationSeconds={2}
      />
    );

    const toggle = screen.getByRole("button", { name: /Thought for 2s/i });
    expect(toggle).toHaveAttribute("aria-expanded", "true");

    // User explicitly collapses during thinking
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("Checking references.")).not.toBeInTheDocument();

    // hasAnswerStarted becomes true
    rerender(
      <ThinkingBlock
        thought="Checking references."
        isStreaming={true}
        hasAnswerStarted={true}
        durationSeconds={2}
      />
    );

    expect(toggle).toHaveAttribute("aria-expanded", "false");
  });

  it("returns null when thought is empty and not streaming", () => {
    const { container } = render(
      <ThinkingBlock thought="" isStreaming={false} />
    );
    expect(container.firstChild).toBeNull();
  });

  it("supports custom testId and buttonTestId", () => {
    render(
      <ThinkingBlock
        thought="Custom test IDs."
        isStreaming={false}
        durationSeconds={1}
        testId="custom-accordion"
        buttonTestId="custom-toggle"
        contentTestId="custom-body"
        defaultExpanded={true}
      />
    );

    expect(screen.getByTestId("custom-accordion")).toBeInTheDocument();
    expect(screen.getByTestId("custom-toggle")).toBeInTheDocument();
    expect(screen.getByTestId("custom-body")).toBeInTheDocument();
  });

  it("freezes live elapsed timer when hasAnswerStarted transitions to true even while isStreaming remains true", () => {
    vi.useFakeTimers();
    try {
      const { rerender } = render(
        <ThinkingBlock
          thought="Thinking through hypotheses..."
          isStreaming={true}
          hasAnswerStarted={false}
        />
      );

      // Advance by 3 seconds during thinking phase
      act(() => {
        vi.advanceTimersByTime(3000);
      });

      // Answer starts streaming (isStreaming remains true)
      rerender(
        <ThinkingBlock
          thought="Thinking through hypotheses..."
          isStreaming={true}
          hasAnswerStarted={true}
        />
      );

      // Advance another 5 seconds while answer is streaming
      act(() => {
        vi.advanceTimersByTime(5000);
      });

      // The pill should freeze at 3s and not increment to 8s!
      const toggle = screen.getByRole("button", { name: /Thought for 3s/i });
      expect(toggle).toBeInTheDocument();
      expect(screen.queryByText(/Thought for 8s/i)).not.toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it("returns null when thought is empty, isStreaming is true, and hasAnswerStarted is true", () => {
    const { container } = render(
      <ThinkingBlock thought="" isStreaming={true} hasAnswerStarted={true} />
    );
    expect(container.firstChild).toBeNull();
  });

  it("renders borderless inline toggle without Brain box chrome when collapsed", () => {
    render(
      <ThinkingBlock
        thought="Reasoning steps"
        isStreaming={false}
        durationSeconds={4}
      />
    );

    const toggle = screen.getByTestId("reasoning-toggle");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(toggle.className).not.toContain("bg-[#f4efe6]");
    expect(toggle.className).not.toContain("border-[#e5dfd4]");
    expect(toggle.querySelector("svg.lucide-brain")).toBeNull();
    const chevron = toggle.querySelector("svg.lucide-chevron-right");
    expect(chevron).not.toBeNull();
    expect(chevron?.getAttribute("class")).not.toContain("rotate-90");
  });
});

describe("useRafStreamBuffer Hook", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("batches rapid enqueues within an animation frame", () => {
    const onFlush = vi.fn();
    const { result } = renderHook(() =>
      useRafStreamBuffer<"thought" | "answer">(onFlush)
    );

    act(() => {
      result.current.enqueue("thought", "Chunk 1 ");
      result.current.enqueue("thought", "Chunk 2 ");
      result.current.enqueue("thought", "Chunk 3");
    });

    // Before rAF fires, onFlush has not been called
    expect(onFlush).not.toHaveBeenCalled();

    // Advance animation frame
    act(() => {
      vi.advanceTimersByTime(16);
    });

    // Batched into a single call with concatenated delta
    expect(onFlush).toHaveBeenCalledTimes(1);
    expect(onFlush).toHaveBeenCalledWith("thought", "Chunk 1 Chunk 2 Chunk 3");
  });

  it("flushAll() synchronously flushes all queued keys immediately", () => {
    const onFlush = vi.fn();
    const { result } = renderHook(() =>
      useRafStreamBuffer<"reasoning" | "answer">({ onFlush })
    );

    act(() => {
      result.current.enqueue("reasoning", "Thinking trace");
      result.current.enqueue("answer", "Answer text");
    });

    expect(onFlush).not.toHaveBeenCalled();

    // Synchronous flush
    act(() => {
      result.current.flushAll();
    });

    expect(onFlush).toHaveBeenCalledTimes(2);
    expect(onFlush).toHaveBeenCalledWith("reasoning", "Thinking trace");
    expect(onFlush).toHaveBeenCalledWith("answer", "Answer text");

    // Subsequent rAF does not flush again
    act(() => {
      vi.advanceTimersByTime(32);
    });
    expect(onFlush).toHaveBeenCalledTimes(2);
  });

  it("flushKey() flushes only the targeted key synchronously", () => {
    const onFlush = vi.fn();
    const { result } = renderHook(() =>
      useRafStreamBuffer<"keyA" | "keyB">(onFlush)
    );

    act(() => {
      result.current.enqueue("keyA", "Alpha");
      result.current.enqueue("keyB", "Beta");
      result.current.flushKey("keyA");
    });

    expect(onFlush).toHaveBeenCalledTimes(1);
    expect(onFlush).toHaveBeenCalledWith("keyA", "Alpha");

    act(() => {
      result.current.flushAll();
    });

    expect(onFlush).toHaveBeenCalledTimes(2);
    expect(onFlush).toHaveBeenCalledWith("keyB", "Beta");
  });

  it("reset() discards pending buffer without triggering flush", () => {
    const onFlush = vi.fn();
    const { result } = renderHook(() =>
      useRafStreamBuffer<string>(onFlush)
    );

    act(() => {
      result.current.enqueue("k", "Discard me");
      result.current.reset();
      result.current.flushAll();
    });

    expect(onFlush).not.toHaveBeenCalled();
  });

  it("cleans up pending animation frame on unmount", () => {
    const onFlush = vi.fn();
    const { result, unmount } = renderHook(() =>
      useRafStreamBuffer<string>(onFlush)
    );

    act(() => {
      result.current.enqueue("k", "Pending");
    });

    unmount();

    act(() => {
      vi.advanceTimersByTime(32);
    });

    expect(onFlush).not.toHaveBeenCalled();
  });

  it("returns referentially stable buffer instance across re-renders when handlers do not change", () => {
    const onFlush = vi.fn();
    const { result, rerender } = renderHook(() =>
      useRafStreamBuffer<string>(onFlush)
    );

    const initialInstance = result.current;
    rerender();
    expect(result.current).toBe(initialInstance);
  });
});
