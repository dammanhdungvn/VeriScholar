import { render, screen, waitFor, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { WritingPage } from "../components/WritingPage";
import { WritingHeaderBar } from "../components/WritingHeaderBar";
import { useWritingStore } from "../stores/useWritingStore";
import { draftsApi } from "../api/draftsApi";

vi.mock("../components/WritingPreviewPane", () => ({
  WritingPreviewPane: () => <div data-testid="mock-writing-preview">Preview</div>,
}));

describe("Writing deep-link ?thread=, setDraft race condition, and OCC version sync", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useWritingStore.getState().reset();
  });

  it("auto-opens WritingAssistantPane and preserves ?thread= even when switching from a previously loaded draft", async () => {
    useWritingStore.getState().setDraft({
      id: "draft-old",
      user_id: "u1",
      title: "Old Draft",
      content: "\\section{Old}",
      bib_content: "",
      format: "latex",
      version: 1,
      created_at: "2026-11-28T00:00:00Z",
      updated_at: "2026-11-28T00:00:00Z",
    });

    vi.spyOn(draftsApi, "getDraft").mockResolvedValue({
      id: "draft-new",
      user_id: "u1",
      title: "New Target Draft",
      content: "\\section{Intro}",
      bib_content: "",
      format: "latex",
      version: 3,
      created_at: "2026-11-29T00:00:00Z",
      updated_at: "2026-11-29T00:00:00Z",
    });
    vi.spyOn(draftsApi, "listWorkspaceFiles").mockResolvedValue([]);
    vi.spyOn(draftsApi, "listWorkspaceSkills").mockResolvedValue([]);
    vi.spyOn(draftsApi, "compileDraft").mockResolvedValue({
      draft_id: "draft-new",
      success: false,
      errors: [],
      logs: "",
      retries_attempted: 0,
    });
    vi.spyOn(draftsApi, "listDraftThreads").mockResolvedValue([
      {
        id: "thread-target-99",
        draft_id: "draft-new",
        workspace_type: "writing",
        title: "Saved Co-Author Discussion",
        message_count: 2,
        created_at: "2026-11-29T01:00:00Z",
        updated_at: "2026-11-29T02:00:00Z",
      },
    ]);
    const listMsgsSpy = vi.spyOn(draftsApi, "listThreadMessages").mockResolvedValue([
      {
        id: "m-1",
        thread_id: "thread-target-99",
        role: "user",
        content: "Help formalize Theorem 1.",
        created_at: "2026-11-29T01:00:00Z",
      },
    ]);

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/writing/draft-new?thread=thread-target-99"]}>
          <Routes>
            <Route path="/writing/:draftId" element={<WritingPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>
    );

    expect(await screen.findByTestId("thread-switcher-trigger")).toBeInTheDocument();
    await waitFor(() => {
      expect(listMsgsSpy).toHaveBeenCalledWith("draft-new", "thread-target-99");
    });
    expect(await screen.findByText("Help formalize Theorem 1.")).toBeInTheDocument();
  });

  it("resynchronizes draft.version via getDraft on 409 conflict instead of looping forever every 2s", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const getDraftSpy = vi
        .spyOn(draftsApi, "getDraft")
        .mockResolvedValueOnce({
          id: "draft-occ",
          user_id: "u1",
          title: "OCC Draft",
          content: "\\section{V1}",
          bib_content: "",
          format: "latex",
          version: 1,
          created_at: "2026-11-29T00:00:00Z",
          updated_at: "2026-11-29T00:00:00Z",
        })
        .mockResolvedValue({
          id: "draft-occ",
          user_id: "u1",
          title: "OCC Draft",
          content: "\\section{V1}",
          bib_content: "",
          format: "latex",
          version: 5,
          created_at: "2026-11-29T00:00:00Z",
          updated_at: "2026-11-29T01:00:00Z",
        });

      vi.spyOn(draftsApi, "listWorkspaceFiles").mockResolvedValue([]);
      vi.spyOn(draftsApi, "listWorkspaceSkills").mockResolvedValue([]);
      vi.spyOn(draftsApi, "compileDraft").mockResolvedValue({
        draft_id: "draft-occ",
        success: false,
        errors: [],
        logs: "",
        retries_attempted: 0,
      });

      const conflictError = Object.assign(new Error("Draft version conflict"), { status: 409 });
      const updateSpy = vi
        .spyOn(draftsApi, "updateDraft")
        .mockRejectedValueOnce(conflictError)
        .mockResolvedValueOnce({
          id: "draft-occ",
          user_id: "u1",
          title: "OCC Draft",
          content: "\\section{V2}",
          bib_content: "",
          format: "latex",
          version: 6,
          created_at: "2026-11-29T00:00:00Z",
          updated_at: "2026-11-29T02:00:00Z",
        });

      const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false } },
      });

      render(
        <QueryClientProvider client={queryClient}>
          <MemoryRouter initialEntries={["/writing/draft-occ"]}>
            <Routes>
              <Route path="/writing/:draftId" element={<WritingPage />} />
            </Routes>
          </MemoryRouter>
        </QueryClientProvider>
      );

      await waitFor(() => {
        expect(useWritingStore.getState().draft?.version).toBe(1);
      });

      act(() => {
        useWritingStore.getState().setEditorContent("\\section{V2}");
      });

      await act(async () => {
        await vi.advanceTimersByTimeAsync(2200);
      });

      await waitFor(() => {
        expect(updateSpy).toHaveBeenCalledTimes(2);
      });
      expect(getDraftSpy).toHaveBeenCalledTimes(2);
      expect(useWritingStore.getState().draft?.version).toBe(6);
      expect(useWritingStore.getState().isDirty).toBe(false);
    } finally {
      vi.useRealTimers();
    }
  });

  it("uses English UI tooltips on WritingHeaderBar controls", () => {
    render(
      <MemoryRouter>
        <WritingHeaderBar />
      </MemoryRouter>
    );

    expect(screen.getByTestId("header-back-projects-btn")).toHaveAttribute(
      "title",
      "Back to Paper Projects"
    );
  });
});
