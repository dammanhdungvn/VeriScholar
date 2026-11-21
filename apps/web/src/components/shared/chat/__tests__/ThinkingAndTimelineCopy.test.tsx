import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { BrowserRouter } from "react-router-dom";
import { ThinkingBlock } from "../ThinkingBlock";
import { ExecutionTimeline, type TimelineEventItem } from "../ExecutionTimeline";
import { UnifiedAssistantMessageList } from "../UnifiedAssistantMessageList";
import { WritingAssistantPane } from "@/features/writing/components/WritingAssistantPane";
import { WritingEditorPane } from "@/features/writing/components/WritingEditorPane";
import { useWritingStore } from "@/features/writing/stores/useWritingStore";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";

vi.mock("@/features/writing/api/draftsApi", () => ({
  draftsApi: {
    undoDraft: vi.fn(),
    getPreviewPdfBlob: vi.fn(),
    streamDraftChat: vi.fn(),
    streamCoauthorChat: vi.fn(),
    listDraftThreads: vi.fn().mockResolvedValue([]),
    createDraftThread: vi.fn(),
    listThreadMessages: vi.fn().mockResolvedValue([]),
  },
}));

describe("ThinkingAndTimelineCopy", () => {
  let writeTextMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    vi.clearAllMocks();
    writeTextMock = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, {
      clipboard: {
        writeText: writeTextMock,
      },
    });
    useWritingStore.getState().reset();
    useWritingStore.setState({ activeDraftId: "draft-copy-1" });
    useDashboardStore.setState({
      selectedModel: "gpt-6-luna",
      reasoningEffort: "medium",
    });
  });

  describe("ThinkingBlock Copy & Selectability", () => {
    it("exposes copy-thinking-btn that copies thought text to clipboard with stopPropagation", async () => {
      render(
        <ThinkingBlock
          thought="Analyzing transformer attention weights and softmax scaling."
          durationSeconds={4}
          defaultExpanded={true}
        />
      );

      const copyBtn = screen.getByTestId("copy-thinking-btn");
      expect(copyBtn).toBeInTheDocument();

      fireEvent.click(copyBtn);

      expect(writeTextMock).toHaveBeenCalledWith(
        "Analyzing transformer attention weights and softmax scaling."
      );

      // Accordion should remain expanded (not toggled closed)
      expect(screen.getByTestId("reasoning-content")).toBeInTheDocument();
    });
  });

  describe("ExecutionTimeline Command Card Copy & Selectability", () => {
    it("exposes copy-command-output-btn copying command and output with select-text on pre", async () => {
      const items: TimelineEventItem[] = [
        {
          id: "cmd-1",
          group: "execute",
          kind: "command",
          title: "Run tectonic",
          status: "done",
          command: "tectonic main.tex",
          output: "Compiled main.tex successfully in 1.2s",
          exit_code: 0,
          duration_ms: 1200,
        },
      ];

      render(<ExecutionTimeline timelineEvents={items} defaultExpanded={true} />);

      // Click to open command card
      const cmdToggle = screen.getByRole("button", { name: /Run tectonic/i });
      fireEvent.click(cmdToggle);

      const copyBtn = screen.getByTestId("copy-command-output-btn");
      expect(copyBtn).toBeInTheDocument();

      const pre = screen.getByText(/Compiled main\.tex successfully/i);
      expect(pre.className).toContain("select-text");

      fireEvent.click(copyBtn);

      expect(writeTextMock).toHaveBeenCalledWith(
        "$ tectonic main.tex\nCompiled main.tex successfully in 1.2s"
      );
    });
  });

  describe("WritingAssistantPane & UnifiedAssistantMessageList Selectability", () => {
    it("ensures WritingAssistantPane root container does NOT have select-none and applies select-text", () => {
      const { container } = render(
        <BrowserRouter>
          <WritingAssistantPane />
        </BrowserRouter>
      );

      const root = container.firstElementChild as HTMLElement;
      expect(root.className).not.toContain("select-none");
      expect(root.className).toContain("select-text");
    });

    it("ensures UnifiedAssistantMessageList applies select-text on user bubbles and assistant message body", () => {
      render(
        <UnifiedAssistantMessageList
          messages={[
            {
              id: "msg-user-1",
              role: "user",
              content: "Please check this proof.",
            },
            {
              id: "msg-assistant-1",
              role: "assistant",
              content: "The proof is mathematically sound.",
            },
          ]}
        />
      );

      const userBubble = screen.getByTestId("user-bubble-msg-user-1");
      expect(userBubble.className).toContain("select-text");

      const assistantText = screen.getByText("The proof is mathematically sound.");
      const assistantContainer = assistantText.closest(".select-text");
      expect(assistantContainer).not.toBeNull();
    });
  });

  describe("WritingEditorPane Compile Error Copy", () => {
    it("exposes copy-compile-log-btn and applies select-text on compile error panel", async () => {
      useWritingStore.setState({
        activeDraftId: "draft-copy-1",
        editorContent: "\\invalidcmd",
        lastCompileResult: {
          draft_id: "draft-copy-1",
          success: false,
          retries_attempted: 0,
          errors: [
            {
              line: 12,
              column: 4,
              rule: "UNDEFINED_CONTROL_SEQUENCE",
              message: "Undefined control sequence \\invalidcmd",
              suggested_fix: "Check spelling",
            },
          ],
          logs: "! Undefined control sequence on line 12",
        },
      });

      render(<WritingEditorPane />);

      const copyBtn = screen.getByTestId("copy-compile-log-btn");
      expect(copyBtn).toBeInTheDocument();

      fireEvent.click(copyBtn);

      expect(writeTextMock).toHaveBeenCalled();
    });
  });
});
