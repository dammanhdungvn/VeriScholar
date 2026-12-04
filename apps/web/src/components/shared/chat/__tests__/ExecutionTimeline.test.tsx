import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import {
  ExecutionTimeline,
  type TimelineEventItem,
} from "../ExecutionTimeline";

describe("ExecutionTimeline", () => {
  it("renders 'Worked for 12s' (or 'Working...' while streaming) collapsible trace header", () => {
    const { rerender } = render(
      <ExecutionTimeline
        workedSeconds={12}
        timelineEvents={[
          {
            id: "ev-1",
            group: "explore",
            kind: "read",
            title: "Analyzed main.tex #L1-40",
            status: "done",
          },
        ]}
      />
    );

    const workedBtn = screen.getByRole("button", { name: /Worked for 12s/i });
    expect(workedBtn).toBeInTheDocument();
    // Default collapsed when not streaming
    expect(workedBtn).toHaveAttribute("aria-expanded", "false");

    // Click to expand
    fireEvent.click(workedBtn);
    expect(workedBtn).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("Analyzed main.tex #L1-40")).toBeInTheDocument();

    // Rerender in active streaming mode without final workedSeconds
    rerender(
      <ExecutionTimeline
        isStreaming={true}
        timelineEvents={[
          {
            id: "ev-1",
            group: "explore",
            kind: "read",
            title: "Analyzed main.tex #L1-40",
            status: "running",
          },
        ]}
      />
    );

    const workingBtn = screen.getByRole("button", { name: /Working\.\.\./i });
    expect(workingBtn).toBeInTheDocument();
    // Default expanded while streaming
    expect(workingBtn).toHaveAttribute("aria-expanded", "true");

    // Formatted minutes and seconds
    rerender(
      <ExecutionTimeline
        workedSeconds={75}
        timelineEvents={[]}
      />
    );
    expect(screen.getByRole("button", { name: /Worked for 1m 15s/i })).toBeInTheDocument();
  });

  it("renders grouped 'Explored Files, ran commands' containing file and search rows and invokes onOpenFile on click", () => {
    const onOpenFile = vi.fn();
    const events: TimelineEventItem[] = [
      {
        id: "ev-read-1",
        group: "explore",
        kind: "read",
        title: "Analyzed main.tex #L1-40",
        file_path: "main.tex",
        start_line: 1,
        end_line: 40,
        status: "done",
      },
      {
        id: "ev-search-1",
        group: "explore",
        kind: "search",
        title: 'Searched "attention"',
        status: "done",
      },
      {
        id: "ev-create-1",
        group: "explore",
        kind: "create",
        title: "Created chapters/intro.tex",
        file_path: "chapters/intro.tex",
        start_line: 1,
        status: "done",
      },
    ];

    render(
      <ExecutionTimeline
        timelineEvents={events}
        workedSeconds={5}
        defaultExpanded={true}
        onOpenFile={onOpenFile}
      />
    );

    expect(screen.getByText(/Explored Files, ran commands/i)).toBeInTheDocument();

    // File read row with line numbers
    const fileLink = screen.getByText("Analyzed main.tex #L1-40");
    expect(fileLink).toBeInTheDocument();

    // Search row
    expect(screen.getByText('Searched "attention"')).toBeInTheDocument();

    // Created file row
    expect(screen.getByText("Created chapters/intro.tex")).toBeInTheDocument();

    // Clicking file link invokes onOpenFile("main.tex", 1)
    fireEvent.click(fileLink);
    expect(onOpenFile).toHaveBeenCalledTimes(1);
    expect(onOpenFile).toHaveBeenCalledWith("main.tex", 1);
  });

  it("renders 'Ran compile check' command row and clicking expands inline monospace command, output, and exit code pill", () => {
    const events: TimelineEventItem[] = [
      {
        id: "ev-cmd-1",
        group: "execute",
        kind: "command",
        title: "Ran compile check",
        command: "xelatex -interaction=nonstopmode main.tex",
        output: "Output written on main.pdf (1 page, 32412 bytes).\nTranscript written on main.log.",
        exit_code: 0,
        status: "done",
      },
    ];

    render(
      <ExecutionTimeline
        timelineEvents={events}
        workedSeconds={10}
        defaultExpanded={true}
      />
    );

    // Command row summary
    const cmdRow = screen.getByText("Ran compile check");
    expect(cmdRow).toBeInTheDocument();

    // Before clicking, the inline command details are not visible
    expect(screen.queryByText(/Output written on main\.pdf/i)).not.toBeInTheDocument();

    // Click command row to expand inline details
    fireEvent.click(cmdRow);

    // Monospace command with dollar prefix
    expect(
      screen.getByText((content) => content.includes("$ xelatex -interaction=nonstopmode main.tex"))
    ).toBeInTheDocument();

    // Output is displayed
    expect(screen.getByText(/Output written on main\.pdf/i)).toBeInTheDocument();

    // Exit code pill
    expect(screen.getByText(/exit 0/i)).toBeInTheDocument();
  });

  it("renders minimalist borderless inline toggle and flat rows without heavy nested bordered boxes", () => {
    const events: TimelineEventItem[] = [
      {
        id: "ev-read-1",
        group: "explore",
        kind: "read",
        title: "Read main.tex",
        file_path: "main.tex",
        status: "done",
      },
      {
        id: "ev-cmd-1",
        group: "execute",
        kind: "command",
        title: "Run latexmk",
        command: "latexmk -pdf main.tex",
        output: "Success",
        exit_code: 0,
        status: "done",
      },
    ];

    render(
      <ExecutionTimeline
        timelineEvents={events}
        workedSeconds={8}
        defaultExpanded={true}
      />
    );

    const toggle = screen.getByTestId("execution-timeline-toggle");
    expect(toggle.className).not.toContain("bg-[#f4efe6]");
    expect(toggle.className).not.toContain("border-[#e5dfd4]");
    expect(toggle.querySelector("svg.lucide-terminal")).toBeNull();
    const toggleChevron = toggle.querySelector("svg.lucide-chevron-right");
    expect(toggleChevron).not.toBeNull();
    expect(toggleChevron?.getAttribute("class")).toContain("rotate-90");

    const content = screen.getByTestId("execution-timeline-content");
    expect(content.className).toContain("border-l");
    expect(content.className).not.toContain("border-l-2");

    // No nested heavy bordered boxes around explore cluster or command row
    const exploreBtn = screen.getByRole("button", { name: /Explored files, ran commands/i });
    expect(exploreBtn.parentElement?.className).not.toContain("rounded-lg border");

    const cmdRowBtn = screen.getByRole("button", { name: /Run latexmk/i });
    expect(cmdRowBtn.parentElement?.className).not.toContain("rounded-lg border");
  });

  it("auto-displays concrete evidence output under explore items while streaming and toggles when finished", () => {
    const events: TimelineEventItem[] = [
      {
        id: "tl-search-1",
        group: "explore",
        kind: "search",
        title: 'Search paper: "RAG non-parametric memory updates"',
        status: "done",
        matches_count: 10,
        output:
          "p.1 · Abstract: RAG combines parametric seq2seq memory with a non-parametric Wikipedia index.\np.6 · Memory Updates: Replacing the index updates world knowledge without retraining.",
      },
    ];

    const { rerender } = render(
      <ExecutionTimeline timelineEvents={events} isStreaming={true} />
    );

    const outputBox = screen.getByTestId("timeline-explore-output-tl-search-1");
    expect(outputBox).toBeInTheDocument();
    expect(outputBox.textContent).toContain("p.1 · Abstract:");
    expect(outputBox.textContent).toContain("Replacing the index updates world knowledge");

    // After streaming ends, timeline collapses cleanly and can be expanded on click
    rerender(
      <ExecutionTimeline timelineEvents={events} isStreaming={false} workedSeconds={6} />
    );
    expect(screen.queryByTestId("timeline-explore-output-tl-search-1")).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId("execution-timeline-toggle"));
    fireEvent.click(screen.getByText('Search paper: "RAG non-parametric memory updates"'));
    expect(screen.getByTestId("timeline-explore-output-tl-search-1")).toBeInTheDocument();
  });
});
