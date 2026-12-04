import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { UnifiedReasoningTrace } from "../UnifiedReasoningTrace";
import type { TimelineEventItem } from "../ExecutionTimeline";

describe("UnifiedReasoningTrace", () => {
  const sampleEvents: TimelineEventItem[] = [
    {
      id: "tl_search_1",
      group: "explore",
      kind: "search",
      title: 'Search paper: "weights"',
      matches_count: 10,
      status: "done",
      output:
        "p.5 · 3.2 Abstractive QA: MSMARCO open-domain task\np.1 · Page 1: Large pre-trained language models",
    },
  ];

  it("merges tool steps and native reasoning under ONE minimalist header without 'Explored files, ran commands' nesting", () => {
    render(
      <UnifiedReasoningTrace
        timelineEvents={sampleEvents}
        thought="**Considering distributed representation**\n\nImplicit knowledge in weights is hard to edit."
        workedSeconds={19}
        durationSeconds={18}
        isStreaming={false}
        hasAnswerStarted={true}
      />
    );

    const toggle = screen.getByTestId("reasoning-toggle");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(toggle.textContent).toContain("Thought for 19s");
    expect(screen.queryByText(/Worked for/i)).toBeNull();

    // Expanding reveals BOTH the flat search row (verb + target split) and native reasoning
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.queryByText(/Explored files, ran commands/i)).toBeNull();
    expect(screen.getByText("Search paper")).toBeInTheDocument();
    expect(screen.getByText('"weights"')).toBeInTheDocument();
    expect(screen.getByText("10 matches")).toBeInTheDocument();
    expect(screen.getByText("Considering distributed representation")).toBeInTheDocument();

    // Evidence snippets start collapsed when finished, and open on row click
    expect(screen.queryByTestId("timeline-explore-output-tl_search_1")).toBeNull();
    fireEvent.click(screen.getByText('"weights"'));
    const outputEl = screen.getByTestId("timeline-explore-output-tl_search_1");
    expect(outputEl.textContent).toContain("MSMARCO open-domain task");
  });

  it("auto-expands with concrete evidence snippets while streaming in Light mode and collapses to single Worked line when done", () => {
    const { rerender } = render(
      <UnifiedReasoningTrace
        timelineEvents={sampleEvents}
        thought=""
        isStreaming={true}
        hasAnswerStarted={false}
      />
    );

    expect(screen.getByTestId("reasoning-toggle")).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByTestId("timeline-explore-output-tl_search_1").textContent).toContain(
      "Large pre-trained language models"
    );

    rerender(
      <UnifiedReasoningTrace
        timelineEvents={sampleEvents}
        thought=""
        workedSeconds={6}
        isStreaming={false}
        hasAnswerStarted={true}
      />
    );

    const toggle = screen.getByTestId("reasoning-toggle");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(toggle.textContent).toContain("Worked for 6s");
    expect(screen.queryByText(/Thought for/i)).toBeNull();
  });

  it("supports clicking file-linked steps via onOpenFile and copying native thought", () => {
    const onOpenFile = vi.fn();
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });

    render(
      <UnifiedReasoningTrace
        timelineEvents={[
          {
            id: "ev-1",
            group: "explore",
            kind: "read",
            title: "Analyzed main.tex #L1-40",
            file_path: "main.tex",
            start_line: 1,
            status: "done",
          },
        ]}
        thought="Checking IMRAD structure."
        workedSeconds={12}
        defaultExpanded={true}
        onOpenFile={onOpenFile}
      />
    );

    fireEvent.click(screen.getByText("main.tex #L1-40"));
    expect(onOpenFile).toHaveBeenCalledWith("main.tex", 1);

    fireEvent.click(screen.getByTestId("copy-thinking-btn"));
    expect(writeText).toHaveBeenCalledWith("Checking IMRAD structure.");
  });
});
