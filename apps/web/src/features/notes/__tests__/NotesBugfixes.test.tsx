import { StrictMode } from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { StudyAssistantPane } from "../components/StudyAssistantPane";
import { AcademicMarkdownRenderer } from "@/components/shared/AcademicMarkdownRenderer";
import { DashboardContainer } from "@/features/dashboard/components/DashboardContainer";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";
import { sessionsApi } from "@/features/sessions/api/sessionsApi";

vi.mock("@/features/dashboard/components/DashboardWorkspace", () => ({
  DashboardWorkspace: ({ sessionId }: { sessionId?: string }) => (
    <div data-testid="mock-dashboard-workspace">Session:{sessionId || "none"}</div>
  ),
}));

function LocationDisplay() {
  const loc = useLocation();
  return <div data-testid="current-url">{loc.pathname + loc.search}</div>;
}

describe("Notes Studio & AcademicMarkdownRenderer systematic bugfixes", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("deduplicates StudyAssistantPane 'Sources' chips, matches exact citation index on same-page notes, and exposes Archive in Study History", async () => {
    const onCitationNavigate = vi.fn();
    const onArchiveThread = vi.fn();

    render(
      <StudyAssistantPane
        threads={[
          {
            id: "st-1",
            user_id: "u1",
            workspace_type: "notes",
            title: "LoRA & Attention Synthesis",
            updated_at: "2026-11-29T10:00:00Z",
            created_at: "2026-11-29T09:00:00Z",
            message_count: 2,
          },
        ]}
        activeThreadId="st-1"
        messages={[
          {
            id: "msg-study-1",
            clientKey: "msg-study-1",
            role: "assistant",
            content: "Compare first highlight [1] with second highlight on same page [2].",
            reasoning_trace: null,
            selected_note_ids: [],
            synthesis_config: null,
            source_attributions: [
              {
                index: 1,
                source_type: "note",
                note_id: "note-first",
                document_id: "doc-lora",
                document_title: "LoRA Paper",
                page_number: 5,
                bounding_boxes: [[0.1, 0.1, 0.5, 0.2, 5]],
                snippet: "First excerpt on page 5",
              },
              {
                index: 2,
                source_type: "note",
                note_id: "note-second",
                document_id: "doc-lora",
                document_title: "LoRA Paper",
                page_number: 5,
                bounding_boxes: [[0.1, 0.6, 0.5, 0.7, 5]],
                snippet: "Second excerpt on page 5",
              },
              {
                index: 3,
                source_type: "paper_chunk",
                chunk_id: "chunk-3",
                document_id: "doc-lora",
                document_title: "LoRA Paper",
                page_number: 5,
                bounding_boxes: [[0.2, 0.8, 0.6, 0.9, 5]],
                snippet: "Third excerpt on same page 5",
              },
            ],
            follow_up_suggestions: [],
            created_at: "2026-11-29T10:00:00Z",
          },
        ]}
        isStreaming={false}
        selectedNoteCount={0}
        selectedPaperCount={0}
        revisingLesson={null}
        selectedModel="gpt-6-luna"
        reasoningEffort="medium"
        synthesisConfig={{ format_type: "80_20_guide" }}
        onSelectModel={vi.fn()}
        onChangeReasoningEffort={vi.fn()}
        onChangeSynthesisConfig={vi.fn()}
        onSendMessage={vi.fn()}
        onStopStreaming={vi.fn()}
        onNewThread={vi.fn()}
        onSelectThread={vi.fn()}
        onRenameThread={vi.fn()}
        onArchiveThread={onArchiveThread}
        onDeleteThread={vi.fn()}
        onClearSelection={vi.fn()}
        onDetachRevisingLesson={vi.fn()}
        onSaveMessageAsLesson={vi.fn()}
        onUpdateRevisingLesson={vi.fn()}
        onSendToWriting={vi.fn()}
        onCitationNavigate={onCitationNavigate}
      />
    );

    // 1. Sources footer must deduplicate 3 same-(doc, page) attributions into 1 chip
    const sourceButtons = screen
      .getAllByRole("button")
      .filter((btn) => btn.textContent?.includes("LoRA Paper") && btn.textContent?.includes("p.5"));
    expect(sourceButtons).toHaveLength(1);

    // 2. Clicking citation [2] must pass note-second's attribution (not note-first!)
    const conceptPills = screen.getAllByTestId("concept-pill");
    expect(conceptPills).toHaveLength(2);
    fireEvent.click(conceptPills[1]);
    expect(onCitationNavigate).toHaveBeenCalledWith(
      "doc-lora",
      5,
      expect.objectContaining({ note_id: "note-second" })
    );

    // 3. Thread switcher exposes Archive button
    fireEvent.click(screen.getByTestId("thread-switcher-trigger"));
    fireEvent.click(await screen.findByTestId("archive-thread-btn-st-1"));
    expect(onArchiveThread).toHaveBeenCalledWith("st-1");
  });

  it("parses comma-separated numeric citation brackets like [1, 2] into clickable ConceptPills", () => {
    const onClick = vi.fn();
    render(
      <AcademicMarkdownRenderer
        content="Synthesizing Attention and LoRA [1, 2] yields strong gains."
        citations={[
          {
            citation_id: "cit_1",
            document_id: "d1",
            paper_id: "d1",
            paper_title: "Attention Paper",
            page: 3,
            concept_name: "[1]",
          },
          {
            citation_id: "cit_2",
            document_id: "d2",
            paper_id: "d2",
            paper_title: "LoRA Paper",
            page: 4,
            concept_name: "[2]",
          },
        ]}
        onCitationClick={onClick}
      />
    );

    const pills = screen.getAllByTestId("concept-pill");
    expect(pills).toHaveLength(2);
  });

  it("upgrades /dashboard?doc=<id>&page=<n> deep-link in DashboardContainer to /reading/<matchedSessionId>?doc=<id>&page=<n> even across StrictMode and store state transitions", async () => {
    // Simulate coming from a previous active Reading session so Effect #1 triggers setActiveSessionId(undefined)
    // and cleans up the first effect run while listSessions is still in flight.
    useDashboardStore.setState({ activeSessionId: "previous-session-id" });

    vi.spyOn(sessionsApi, "listSessions").mockImplementation(
      () =>
        new Promise((resolve) => {
          setTimeout(() => {
            resolve({
              data: [
                {
                  id: "existing-read-sess-42",
                  title: "Attention Deep Dive",
                  document_count: 1,
                  active_tab: "chat",
                  is_archived: false,
                  workspace_type: "reading",
                  created_at: "2026-11-29T00:00:00Z",
                  updated_at: "2026-11-29T01:00:00Z",
                },
              ],
              meta: {
                total: 1,
                page: 1,
                per_page: 20,
                total_pages: 1,
                request_id: "r-deep",
                timestamp: "2026-11-29T01:00:00Z",
              },
              links: { first: "", prev: null, self: "", next: null, last: "" },
            });
          }, 15);
        })
    );

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <StrictMode>
        <QueryClientProvider client={queryClient}>
          <MemoryRouter initialEntries={["/dashboard?doc=doc-attn-1&page=7"]}>
            <Routes>
              <Route path="/dashboard" element={<DashboardContainer hideTaskbar={true} />} />
              <Route path="/reading/:sessionId" element={<DashboardContainer hideTaskbar={true} />} />
            </Routes>
            <LocationDisplay />
          </MemoryRouter>
        </QueryClientProvider>
      </StrictMode>
    );

    await waitFor(() => {
      expect(screen.getByTestId("current-url")).toHaveTextContent(
        "/reading/existing-read-sess-42?doc=doc-attn-1&page=7"
      );
    });
  });
});
