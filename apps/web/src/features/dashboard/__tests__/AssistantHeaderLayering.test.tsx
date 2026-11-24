import type { ReactElement } from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { DashboardWorkspace } from "../components/DashboardWorkspace";
import { GraphAssistantPane } from "@/features/graph/components/GraphAssistantPane";
import { WritingAssistantPane } from "@/features/writing/components/WritingAssistantPane";
import { StudyAssistantPane } from "@/features/notes/components/StudyAssistantPane";

function renderWithProviders(ui: ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>
  );
}

function classTokens(el: Element): string[] {
  return (el.getAttribute("class") ?? "").split(/\s+/).filter(Boolean);
}

describe("Assistant Header Popover Stacking Context (All 4 Workspaces)", () => {
  it("keeps Reading assistant-header at relative z-30 above empty-state hint chips (z-0)", () => {
    renderWithProviders(<DashboardWorkspace initialAssistantOpen={true} />);

    const header = screen.getByTestId("assistant-header");
    const headerClasses = classTokens(header);
    expect(headerClasses).toContain("relative");
    expect(headerClasses).toContain("z-30");
    expect(headerClasses).not.toContain("z-10");

    const firstHintChip = screen.getByTestId("empty-hint-chip-0");
    const hintGrid = firstHintChip.parentElement;
    expect(hintGrid).not.toBeNull();
    const hintGridClasses = classTokens(hintGrid as Element);
    expect(hintGridClasses).not.toContain("z-20");
    expect(hintGridClasses).toContain("z-0");

    const trigger = screen.getByTestId("thread-switcher-trigger");
    fireEvent.click(trigger);
    const popover = screen.getByTestId("thread-switcher-popover");
    expect(header.contains(popover)).toBe(true);
  });

  it("sets relative z-30 on GraphAssistantPane header wrapping WorkspaceThreadSwitcher", () => {
    renderWithProviders(
      <GraphAssistantPane isOpen={true} onToggleOpen={vi.fn()} />
    );

    const pane = screen.getByTestId("graph-assistant-pane");
    const header = pane.firstElementChild;
    expect(header).not.toBeNull();
    const headerClasses = classTokens(header as Element);
    expect(headerClasses).toContain("relative");
    expect(headerClasses).toContain("z-30");
  });

  it("sets relative z-30 on WritingAssistantPane header wrapping WorkspaceThreadSwitcher", () => {
    renderWithProviders(<WritingAssistantPane />);

    const title = screen.getByText("AI Writing Assistant");
    const header = title.parentElement?.parentElement;
    expect(header).not.toBeNull();
    const headerClasses = classTokens(header as Element);
    expect(headerClasses).toContain("relative");
    expect(headerClasses).toContain("z-30");
  });

  it("sets relative z-30 on StudyAssistantPane header wrapping WorkspaceThreadSwitcher", () => {
    renderWithProviders(
      <StudyAssistantPane
        threads={[]}
        activeThreadId={null}
        messages={[]}
        isStreaming={false}
        selectedNoteCount={0}
        selectedPaperCount={0}
        revisingLesson={null}
        selectedModel="gemini-2.5-pro"
        reasoningEffort="medium"
        synthesisConfig={{
          format_type: "80_20_guide",
          depth: "balanced",
          language: "auto",
        }}
        onSelectModel={vi.fn()}
        onChangeReasoningEffort={vi.fn()}
        onChangeSynthesisConfig={vi.fn()}
        onSendMessage={vi.fn()}
        onStopStreaming={vi.fn()}
        onNewThread={vi.fn()}
        onSelectThread={vi.fn()}
        onRenameThread={vi.fn()}
        onDeleteThread={vi.fn()}
        onClearSelection={vi.fn()}
        onDetachRevisingLesson={vi.fn()}
        onSaveMessageAsLesson={vi.fn()}
        onUpdateRevisingLesson={vi.fn()}
        onSendToWriting={vi.fn()}
        onCitationNavigate={vi.fn()}
      />
    );

    const pane = screen.getByTestId("study-assistant-pane");
    const header = pane.firstElementChild;
    expect(header).not.toBeNull();
    const headerClasses = classTokens(header as Element);
    expect(headerClasses).toContain("relative");
    expect(headerClasses).toContain("z-30");
  });
});
