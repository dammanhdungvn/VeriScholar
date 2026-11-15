import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { WritingAssistantPane } from "../components/WritingAssistantPane";
import { draftsApi } from "../api/draftsApi";
import { useWritingStore } from "../stores/useWritingStore";

vi.mock("../api/draftsApi", () => ({
  draftsApi: {
    undoDraft: vi.fn(),
    streamDraftChat: vi.fn(),
  },
}));

describe("WritingAssistantPane", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useWritingStore.getState().reset();
    useWritingStore.setState({ activeDraftId: "draft-123" });
  });

  it("renders icon-only undo button without Undo text or native title when undo snapshot is available", () => {
    useWritingStore.setState({
      draft: {
        id: "draft-123",
        user_id: "u-1",
        title: "Test Draft",
        content: "New content",
        format: "latex",
        version: 2,
        created_at: "2026-10-29T00:00:00Z",
        updated_at: "2026-10-29T00:00:00Z",
        previous_snapshot: {
          undo: {
            content: "Old content",
            version: 1,
            saved_at: "2026-10-29T00:00:00Z",
          },
          redo: null,
        },
      },
    });

    render(<WritingAssistantPane onClose={vi.fn()} />);

    const undoBtn = screen.getByTestId("undo-draft-btn");
    expect(undoBtn).toBeInTheDocument();
    expect(undoBtn).not.toBeDisabled();
    expect(undoBtn).toHaveAttribute("aria-label", "Undo AI changes");
    expect(undoBtn).not.toHaveAttribute("title");
    expect(undoBtn.textContent).toBe("");

    const newBtn = screen.getByTestId("standby-new-thread-btn");
    expect(newBtn).toHaveAttribute("aria-label", "New Conversation");
    expect(newBtn).not.toHaveAttribute("title");

    const historyBtn = screen.getByTestId("thread-switcher-trigger");
    expect(historyBtn).toHaveAttribute("aria-label", "Chat History");
    expect(historyBtn).not.toHaveAttribute("title");

    const closeBtn = screen.getByTestId("close-assistant-pane-btn");
    expect(closeBtn).toHaveAttribute("aria-label", "Close AI Assistant");
    expect(closeBtn).not.toHaveAttribute("title");
  });

  it("dynamically updates aria-label to 'Redo AI changes' when redo snapshot is available (icon-only)", () => {
    useWritingStore.setState({
      draft: {
        id: "draft-123",
        user_id: "u-1",
        title: "Test Draft",
        content: "Old content restored",
        format: "latex",
        version: 3,
        created_at: "2026-10-29T00:00:00Z",
        updated_at: "2026-10-29T00:00:00Z",
        previous_snapshot: {
          undo: null,
          redo: {
            content: "AI generated content",
            version: 2,
            saved_at: "2026-10-29T00:00:00Z",
          },
        },
      },
    });

    render(<WritingAssistantPane />);

    const redoBtn = screen.getByTestId("undo-draft-btn");
    expect(redoBtn).toBeInTheDocument();
    expect(redoBtn).toHaveAttribute("aria-label", "Redo AI changes");
    expect(redoBtn).not.toHaveAttribute("title");
    expect(redoBtn.textContent).toBe("");
  });

  it("calls draftsApi.undoDraft when clicked", async () => {
    useWritingStore.setState({
      draft: {
        id: "draft-123",
        user_id: "u-1",
        title: "Test Draft",
        content: "New content",
        format: "latex",
        version: 2,
        created_at: "2026-10-29T00:00:00Z",
        updated_at: "2026-10-29T00:00:00Z",
        previous_snapshot: {
          undo: { content: "Old content" },
        },
      },
    });

    vi.mocked(draftsApi.undoDraft).mockResolvedValue({
      id: "draft-123",
      user_id: "u-1",
      title: "Test Draft",
      content: "Old content",
      format: "latex",
      version: 3,
      created_at: "2026-10-29T00:00:00Z",
      updated_at: "2026-10-29T00:00:00Z",
      previous_snapshot: {
        undo: null,
        redo: { content: "New content" },
      },
    });

    render(<WritingAssistantPane />);

    const undoBtn = screen.getByTestId("undo-draft-btn");
    fireEvent.click(undoBtn);

    expect(draftsApi.undoDraft).toHaveBeenCalledWith("draft-123");
  });
});
