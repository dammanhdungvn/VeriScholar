import { useState } from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import {
  WritingAssistantPane,
  WRITING_STARTER_PROMPTS,
} from "../components/WritingAssistantPane";
import { draftsApi } from "../api/draftsApi";
import { feedbackApi } from "@/features/feedback/api/feedbackApi";
import { useWritingStore } from "../stores/useWritingStore";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";

vi.mock("../api/draftsApi", () => ({
  draftsApi: {
    undoDraft: vi.fn(),
    getPreviewPdfBlob: vi.fn(),
    streamDraftChat: vi.fn(),
    streamCoauthorChat: vi.fn(),
    listDraftThreads: vi.fn(),
    createDraftThread: vi.fn(),
    listThreadMessages: vi.fn(),
    saveWorkspaceFileContent: vi.fn(),
    updateDraft: vi.fn(),
    renameDraftThread: vi.fn(),
    listWorkspaceSkills: vi.fn(),
  },
}));

describe("WritingAssistantPaneMultiThread", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    useWritingStore.getState().reset();
    useWritingStore.setState({ activeDraftId: "draft-multi-123" });
    useDashboardStore.setState({
      selectedModel: "gpt-6-luna",
      reasoningEffort: "medium",
    });
  });

  it("1. renders assistant responses containing $$E=mc^2$$ and ```latex blocks through AcademicMarkdownRenderer", async () => {
    vi.mocked(draftsApi.listThreadMessages).mockResolvedValue([
      {
        id: "msg-math-1",
        thread_id: "thread-math",
        role: "assistant",
        content:
          "Einstein equation:\n\n$$E=mc^2$$\n\n```latex\n\\section{Introduction}\n\\begin{equation}\nE=mc^2\n\\end{equation}\n```",
        created_at: "2026-11-08T00:00:00Z",
      },
    ]);

    render(<WritingAssistantPane threadId="thread-math" />);

    // Wait for thread messages to hydrate
    await waitFor(() => {
      expect(draftsApi.listThreadMessages).toHaveBeenCalledWith(
        "draft-multi-123",
        "thread-math"
      );
    });

    // Verify KaTeX math renderer is active (rendered with .katex class)
    await waitFor(() => {
      const katexEl = document.querySelector(".katex");
      expect(katexEl).not.toBeNull();
    });

    // Verify code block is rendered as pre/code
    const codeBlock = document.querySelector("pre code");
    expect(codeBlock).not.toBeNull();
    expect(codeBlock?.textContent).toContain("\\section{Introduction}");
  });

  it("2. clicking model-selector-btn renders model-selector-popover with align='right' (right-0 class, NOT left-0)", async () => {
    render(<WritingAssistantPane />);

    const modelBtn = screen.getByTestId("model-selector-btn");
    expect(modelBtn).toBeInTheDocument();

    fireEvent.click(modelBtn);

    const popover = screen.getByTestId("model-selector-popover");
    expect(popover).toBeInTheDocument();
    expect(popover).toHaveClass("right-0");
    expect(popover).not.toHaveClass("left-0");
  });

  it("3. starts in Standby Mode when no threadId is provided: renders thread-switcher-trigger and standby-new-thread-btn, zero DB junk, and shows prompt hints", async () => {
    vi.mocked(draftsApi.listDraftThreads).mockResolvedValue([
      {
        id: "thread-existing-1",
        title: "Initial Thread",
        workspace_type: "writing",
        created_at: "2026-11-08T00:00:00Z",
        updated_at: "2026-11-08T00:00:00Z",
        message_count: 2,
      },
    ]);

    const onSelectThreadSpy = vi.fn();
    render(<WritingAssistantPane onSelectThread={onSelectThreadSpy} />);

    // Zero API calls to create threads on entry (Zero DB Junk)
    expect(draftsApi.createDraftThread).not.toHaveBeenCalled();

    // Renders thread switcher dropdown and standby '+' button in header when activeDraftId is set
    expect(screen.getByTestId("thread-switcher-trigger")).toBeInTheDocument();
    const standbyNewBtn = screen.getByTestId("standby-new-thread-btn");
    expect(standbyNewBtn).toBeInTheDocument();

    // Clicking standby '+' button resets to standby mode (onSelectThread(null))
    fireEvent.click(standbyNewBtn);
    expect(onSelectThreadSpy).toHaveBeenCalledWith(null);

    // Renders English title in header
    expect(screen.getByText("AI Writing Assistant")).toBeInTheDocument();

    // Renders empty state prompt chips
    expect(screen.getByText("Literature Review")).toBeInTheDocument();
    expect(screen.getByText("Formalize Equations")).toBeInTheDocument();
    expect(screen.getByText("Citation Consistency")).toBeInTheDocument();
  });

  it("4. when mounted with threadId, WritingAssistantPane hydrates turns via draftsApi.listThreadMessages from PostgreSQL", async () => {
    vi.mocked(draftsApi.listThreadMessages).mockResolvedValue([
      {
        id: "msg-user-h",
        thread_id: "thread-hydrated",
        role: "user",
        content: "Draft literature review for Section 2",
        created_at: "2026-11-08T00:01:00Z",
      },
      {
        id: "msg-asst-h",
        thread_id: "thread-hydrated",
        role: "assistant",
        content: "Section 2 reviews foundational attention mechanisms...",
        created_at: "2026-11-08T00:02:00Z",
      },
    ]);

    render(<WritingAssistantPane threadId="thread-hydrated" />);

    await waitFor(() => {
      expect(draftsApi.listThreadMessages).toHaveBeenCalledWith(
        "draft-multi-123",
        "thread-hydrated"
      );
    });

    await waitFor(() => {
      expect(screen.getByText("Draft literature review for Section 2")).toBeInTheDocument();
      expect(
        screen.getByText(/Section 2 reviews foundational attention mechanisms/i)
      ).toBeInTheDocument();
    });
  });

  it("5. sending first prompt in Standby Mode streams with thread_id: null and invokes onSelectThread on completion", async () => {
    const onSelectThreadSpy = vi.fn();
    vi.mocked(draftsApi.streamCoauthorChat).mockImplementation(
      async (_id, _prompt, callbacks) => {
        callbacks.onThreadCreated?.({
          thread_id: "newly-created-thread-99",
          title: "New AI Writing Session",
        });
        callbacks.onToken?.("Generated introductory paragraphs.");
        callbacks.onComplete?.({ main_tex: "\\section{Introduction}" });
      }
    );

    render(<WritingAssistantPane onSelectThread={onSelectThreadSpy} />);

    // Type prompt in Standby mode
    fireEvent.change(screen.getByRole("textbox"), {
      target: { value: "Draft Literature Review" },
    });

    // Send prompt
    const sendBtn = screen.getByRole("button", { name: /Gửi yêu cầu|Send prompt/i });
    fireEvent.click(sendBtn);

    await waitFor(() => {
      expect(draftsApi.streamCoauthorChat).toHaveBeenCalledWith(
        "draft-multi-123",
        "Draft Literature Review",
        expect.objectContaining({
          thread_id: null,
          create_new_thread: true,
        })
      );
    });

    await waitFor(() => {
      expect(onSelectThreadSpy).toHaveBeenCalledWith("newly-created-thread-99");
    });
  });

  it("6. clears visible messages and hydrates new thread messages when threadId prop changes", async () => {
    let resolveThread2Messages: ((value: any) => void) | null = null;
    vi.mocked(draftsApi.listThreadMessages).mockImplementation(
      (_draftId: string, threadId: string) => {
        if (threadId === "thread-10") {
          return Promise.resolve([
            {
              id: "msg-th-10",
              thread_id: "thread-10",
              role: "user",
              content: "Messages for Thread 10",
              created_at: "2026-11-08T00:00:00Z",
            },
          ]);
        }
        return new Promise((resolve) => {
          resolveThread2Messages = resolve;
        });
      }
    );

    function ThreadTestHarness() {
      const [currentTh, setCurrentTh] = useState<string | null>("thread-10");
      return (
        <div>
          <button onClick={() => setCurrentTh("thread-20")}>Switch to 20</button>
          <WritingAssistantPane
            threadId={currentTh}
            onSelectThread={(t) => setCurrentTh(t)}
          />
        </div>
      );
    }

    render(<ThreadTestHarness />);

    await waitFor(() => {
      expect(screen.getByText("Messages for Thread 10")).toBeInTheDocument();
    });

    // Switch to thread 20 via prop
    fireEvent.click(screen.getByText("Switch to 20"));

    // Messages should be cleared immediately while thread 20 is fetching
    expect(screen.queryByText("Messages for Thread 10")).toBeNull();

    await waitFor(() => {
      expect(resolveThread2Messages).not.toBeNull();
    });

    // Now resolve thread 20 fetch
    resolveThread2Messages!([
      {
        id: "msg-th-20",
        thread_id: "thread-20",
        role: "user",
        content: "Messages for Thread 20",
        created_at: "2026-11-08T00:01:00Z",
      },
    ]);

    await waitFor(() => {
      expect(screen.getByText("Messages for Thread 20")).toBeInTheDocument();
    });
  });

  it("7. preserves user prompt and streamed assistant tokens during Standby -> onThreadCreated transition and shows error if stream rejects", async () => {
    vi.mocked(draftsApi.listThreadMessages).mockResolvedValue([]);

    function ControlledWritingChat() {
      const [currentTh, setCurrentTh] = useState<string | null>(null);
      return (
        <WritingAssistantPane
          threadId={currentTh}
          onSelectThread={(t) => setCurrentTh(t)}
        />
      );
    }

    vi.mocked(draftsApi.streamCoauthorChat).mockImplementationOnce(
      async (_id, _prompt, callbacks) => {
        callbacks.onThreadCreated?.({
          thread_id: "thread-stream-created-1",
          title: "Fix LaTeX Compile",
        });
        callbacks.onToken?.("Đã kiểm tra và sửa lỗi biên dịch thành công.");
        callbacks.onComplete?.({ main_tex: "\\documentclass{article}\\begin{document}Fixed\\end{document}" });
      }
    );

    render(<ControlledWritingChat />);

    const textarea = screen.getByRole("textbox");
    fireEvent.change(textarea, { target: { value: "Fix lỗi paper và compile lại" } });
    fireEvent.click(screen.getByRole("button", { name: /Gửi yêu cầu|Send prompt/i }));

    expect(await screen.findByText("Fix lỗi paper và compile lại")).toBeInTheDocument();
    expect(
      await screen.findByText(/Đã kiểm tra và sửa lỗi biên dịch thành công/i)
    ).toBeInTheDocument();
    expect(draftsApi.listThreadMessages).not.toHaveBeenCalled();

    // Also verify rejecting stream clears generating state and renders error cleanly
    vi.mocked(draftsApi.streamCoauthorChat).mockRejectedValueOnce(new Error("Mất kết nối máy chủ"));
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "Thử lại" } });
    fireEvent.click(screen.getByRole("button", { name: /Gửi yêu cầu|Send prompt/i }));

    expect(await screen.findByText(/Mất kết nối máy chủ/i)).toBeInTheDocument();
    expect(screen.queryByPlaceholderText("AI is generating...")).toBeNull();
  });

  it("8. auto-saves dirty files (main.tex, references.bib, and subfiles) before streamCoauthorChat", async () => {
    vi.mocked(draftsApi.saveWorkspaceFileContent).mockResolvedValue({
      path: "chapters/ch1.tex",
      content: "% Chapter 1 content",
      total_lines: 1,
    });
    vi.mocked(draftsApi.updateDraft).mockResolvedValue({
      id: "draft-multi-123",
      user_id: "user-1",
      title: "Paper",
      content: "\\documentclass{article}\\begin{document}Updated\\end{document}",
      format: "latex",
      version: 3,
      created_at: "2026-11-08T00:00:00Z",
      updated_at: "2026-11-08T00:00:00Z",
    });

    useWritingStore.setState({
      dirtyFiles: { "chapters/ch1.tex": true, "main.tex": true },
      fileContents: { "chapters/ch1.tex": "% Chapter 1 content" },
      editorContent: "\\documentclass{article}\\begin{document}Updated\\end{document}",
      draft: {
        id: "draft-multi-123",
        user_id: "user-1",
        title: "Paper",
        content: "\\documentclass{article}\\begin{document}Updated\\end{document}",
        format: "latex",
        version: 2,
        created_at: "2026-11-08T00:00:00Z",
        updated_at: "2026-11-08T00:00:00Z",
      },
    });

    render(<WritingAssistantPane />);

    const textarea = screen.getByRole("textbox");
    fireEvent.change(textarea, { target: { value: "Review dirty changes" } });
    fireEvent.click(screen.getByRole("button", { name: /Gửi yêu cầu|Send prompt/i }));

    await waitFor(() => {
      expect(draftsApi.saveWorkspaceFileContent).toHaveBeenCalledWith(
        "draft-multi-123",
        "chapters/ch1.tex",
        "% Chapter 1 content"
      );
      expect(draftsApi.updateDraft).toHaveBeenCalled();
      expect(draftsApi.streamCoauthorChat).toHaveBeenCalled();
    });
  });

  it("9. aborts prompt send and displays inline error if dirty file auto-save fails", async () => {
    vi.mocked(draftsApi.saveWorkspaceFileContent).mockRejectedValueOnce(
      new Error("Disk write failed: permission denied")
    );

    useWritingStore.setState({
      dirtyFiles: { "chapters/ch1.tex": true },
      fileContents: { "chapters/ch1.tex": "% Bad content" },
    });

    render(<WritingAssistantPane />);

    const textarea = screen.getByRole("textbox");
    fireEvent.change(textarea, { target: { value: "Review failed save" } });
    fireEvent.click(screen.getByRole("button", { name: /Gửi yêu cầu|Send prompt/i }));

    await waitFor(() => {
      expect(draftsApi.saveWorkspaceFileContent).toHaveBeenCalledWith(
        "draft-multi-123",
        "chapters/ch1.tex",
        "% Bad content"
      );
    });

    // streamCoauthorChat MUST NOT be called!
    expect(draftsApi.streamCoauthorChat).not.toHaveBeenCalled();

    // Inline error banner must be rendered
    expect(
      await screen.findByText(/Disk write failed: permission denied|Failed to auto-save/i)
    ).toBeInTheDocument();
  });

  it("10. undoDraft triggers fetchWorkspaceFiles and restores editor snapshot", async () => {
    const fetchWorkspaceFilesSpy = vi.fn().mockResolvedValue(undefined);
    useWritingStore.setState({
      fetchWorkspaceFiles: fetchWorkspaceFilesSpy,
      draft: {
        id: "draft-multi-123",
        user_id: "user-1",
        title: "Paper",
        content: "\\documentclass{article}\\begin{document}Current\\end{document}",
        format: "latex",
        version: 2,
        created_at: "2026-11-08T00:00:00Z",
        updated_at: "2026-11-08T00:00:00Z",
        previous_snapshot: {
          content: "\\documentclass{article}\\begin{document}Restored\\end{document}",
          bib_content: "@article{restored}",
          undo: {
            content: "\\documentclass{article}\\begin{document}Restored\\end{document}",
          },
        },
      },
    });

    vi.mocked(draftsApi.undoDraft).mockResolvedValueOnce({
      id: "draft-multi-123",
      user_id: "user-1",
      title: "Paper",
      content: "\\documentclass{article}\\begin{document}Restored\\end{document}",
      bib_content: "@article{restored}",
      format: "latex",
      version: 1,
      created_at: "2026-11-08T00:00:00Z",
      updated_at: "2026-11-08T00:00:00Z",
      previous_snapshot: {
        redo: {
          content: "\\documentclass{article}\\begin{document}Current\\end{document}",
        },
      },
    });

    render(<WritingAssistantPane />);

    const undoBtn = screen.getByTestId("undo-draft-btn");
    expect(undoBtn).not.toBeDisabled();
    fireEvent.click(undoBtn);

    await waitFor(() => {
      expect(draftsApi.undoDraft).toHaveBeenCalledWith("draft-multi-123");
      expect(fetchWorkspaceFilesSpy).toHaveBeenCalledWith("draft-multi-123");
    });
  });

  it("11. dropping application/x-verischolar-path attaches @path mention to composer input", async () => {
    render(<WritingAssistantPane />);

    const dropZone = screen.getByTestId("writing-assistant-pane-root");
    fireEvent.drop(dropZone, {
      dataTransfer: {
        types: ["application/x-verischolar-path"],
        getData: (type: string) => {
          if (type === "application/x-verischolar-path") {
            return JSON.stringify({ path: "chapters/intro.tex", isDir: false });
          }
          return "";
        },
      },
    });

    const textarea = screen.getByRole("textbox") as HTMLTextAreaElement;
    expect(textarea.value).toContain("@chapters/intro.tex");
  });

  it("12. hides duplicated bottom quickActionsSlot pills when messages.length === 0 and shows them when messages.length > 0", async () => {
    // 1. With empty messages (Standby mode or empty thread)
    vi.mocked(draftsApi.listThreadMessages).mockResolvedValue([]);
    const { unmount } = render(<WritingAssistantPane />);

    // Bottom quick pills should NOT be present (since empty state already has hint prompts)
    expect(screen.queryByRole("button", { name: "Draft Literature Review" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Formalize LaTeX Equations" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Verify Citations" })).not.toBeInTheDocument();

    unmount();

    // 2. With existing messages
    vi.mocked(draftsApi.listThreadMessages).mockResolvedValue([
      {
        id: "msg-1",
        thread_id: "thread-active",
        role: "user",
        content: "Hello",
        created_at: "2026-11-15T00:00:00Z",
      },
    ]);

    render(<WritingAssistantPane threadId="thread-active" />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Draft Literature Review" })).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: "Formalize LaTeX Equations" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Verify Citations" })).toBeInTheDocument();
  });

  it("13. refreshes fetchThreads on onThreadCreated and onComplete so History popover immediately reflects newly created thread", async () => {
    vi.mocked(draftsApi.listDraftThreads)
      .mockResolvedValueOnce([])
      .mockResolvedValue([
        {
          id: "thread-new-101",
          title: "Summarize Methodology",
          workspace_type: "writing",
          created_at: "2026-11-15T12:00:00Z",
          updated_at: "2026-11-15T12:00:05Z",
          message_count: 2,
        },
      ]);

    vi.mocked(draftsApi.streamCoauthorChat).mockImplementation(
      async (_id, _prompt, callbacks) => {
        callbacks.onThreadCreated?.({
          thread_id: "thread-new-101",
          title: "Summarize Methodology",
        });
        callbacks.onToken?.("Methodology summary.");
        callbacks.onComplete?.({ final_answer: "Methodology summary." });
      }
    );

    render(<WritingAssistantPane />);

    await waitFor(() => {
      expect(draftsApi.listDraftThreads).toHaveBeenCalledTimes(1);
    });

    fireEvent.change(screen.getByRole("textbox"), {
      target: { value: "Summarize Methodology" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Send prompt/i }));

    await waitFor(() => {
      expect(vi.mocked(draftsApi.listDraftThreads).mock.calls.length).toBeGreaterThanOrEqual(2);
    });

    // Open History popover and verify the newly created thread appears immediately
    fireEvent.click(screen.getByTestId("thread-switcher-trigger"));
    expect(await screen.findByTestId("thread-item-thread-new-101")).toHaveTextContent(
      "Summarize Methodology"
    );
  });

  it("14. replaces temp assistant ID with message_id on complete, hydrates feedback, and uses Submit-only mode on Dislike (no Submit & Retry)", async () => {
    const serverMsgId = "dddd4444-4444-4444-8444-444444444444";
    const submitSpy = vi.spyOn(feedbackApi, "submitFeedback").mockResolvedValue({
      rating: "negative",
      category: "poor_formatting",
      details: "Fix equation alignment",
      updated_at: "2026-11-21T12:10:00Z",
    });

    vi.mocked(draftsApi.streamCoauthorChat).mockImplementationOnce(
      async (_id, _prompt, callbacks) => {
        callbacks.onThreadCreated?.({
          thread_id: "writing-fb-thread",
          title: "Equation Polish",
        });
        callbacks.onToken?.("Refined LaTeX derivation.");
        callbacks.onComplete?.({
          message_id: serverMsgId,
          final_answer: "Refined LaTeX derivation.",
        });
      }
    );

    render(<WritingAssistantPane />);

    fireEvent.change(screen.getByRole("textbox"), {
      target: { value: "Polish equation" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Send prompt/i }));

    const dislikeBtn = await screen.findByTestId(`dislike-msg-btn-${serverMsgId}`);
    fireEvent.click(dislikeBtn);

    // /writing disables Submit & Retry (Submit-only)
    expect(screen.getByRole("button", { name: "Submit" })).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Submit & Retry" })
    ).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("radio", { name: "Poor formatting" }));
    fireEvent.change(
      screen.getByPlaceholderText("Tell us more about your feedback..."),
      { target: { value: "Fix equation alignment" } }
    );
    fireEvent.click(screen.getByRole("button", { name: "Submit" }));

    await waitFor(() => {
      expect(submitSpy).toHaveBeenCalledWith("draft_message", serverMsgId, {
        rating: "negative",
        category: "poor_formatting",
        details: "Fix equation alignment",
      });
    });

    // Hydrates feedback from listThreadMessages
    vi.mocked(draftsApi.listThreadMessages).mockResolvedValue([
      {
        id: "eeee5555-5555-4555-8555-555555555555",
        thread_id: "writing-fb-hydrated",
        role: "assistant",
        content: "Hydrated writing turn.",
        created_at: "2026-11-21T12:00:00Z",
        feedback: {
          rating: "positive",
          category: "well_formatted",
          details: null,
          updated_at: "2026-11-21T12:02:00Z",
        },
      },
    ]);

    render(<WritingAssistantPane threadId="writing-fb-hydrated" />);
    const hydratedLikeBtn = await screen.findByTestId(
      "like-msg-btn-eeee5555-5555-4555-8555-555555555555"
    );
    expect(hydratedLikeBtn).toHaveAttribute("aria-pressed", "true");
  });

  it("15. captures follow_up_suggestions from onComplete and listThreadMessages, and fills+focuses composer without auto-sending", async () => {
    vi.mocked(draftsApi.streamCoauthorChat).mockImplementationOnce(
      async (_id, _prompt, callbacks) => {
        callbacks.onThreadCreated?.({
          thread_id: "writing-fu-thread",
          title: "Follow-up Polish",
        });
        callbacks.onToken?.("Updated LaTeX methodology.");
        callbacks.onComplete?.({
          message_id: "ffff3333-3333-4333-8333-333333333333",
          final_answer: "Updated LaTeX methodology.",
          follow_up_suggestions: [
            "Add ablation table in Section 4",
            "Verify BibTeX keys in references.bib",
          ],
        });
      }
    );

    const { unmount } = render(<WritingAssistantPane />);

    const textarea = screen.getByRole("textbox") as HTMLTextAreaElement;
    fireEvent.change(textarea, { target: { value: "Refine methodology" } });
    fireEvent.click(screen.getByRole("button", { name: /Send prompt/i }));

    const chip1 = await screen.findByTestId("followup-chip-1");
    expect(chip1).toHaveTextContent("Verify BibTeX keys in references.bib");

    fireEvent.click(chip1);
    expect(textarea).toHaveValue("Verify BibTeX keys in references.bib");
    expect(textarea).toHaveFocus();
    expect(draftsApi.streamCoauthorChat).toHaveBeenCalledTimes(1);

    unmount();

    vi.mocked(draftsApi.listThreadMessages).mockResolvedValueOnce([
      {
        id: "ffff4444-4444-4444-8444-444444444444",
        thread_id: "writing-fu-hydrated",
        role: "assistant",
        content: "Hydrated writing answer.",
        created_at: "2026-11-23T00:00:00Z",
        follow_up_suggestions: ["Polish abstract transitions"],
      },
    ]);

    render(<WritingAssistantPane threadId="writing-fu-hydrated" />);
    const hydratedChip = await screen.findByTestId("followup-chip-0");
    expect(hydratedChip).toHaveTextContent("Polish abstract transitions");
  });

  it("16. WRITING_STARTER_PROMPTS render 4 English labels with Vietnamese prompts and 1-click auto-send guarded against double-click", async () => {
    expect(WRITING_STARTER_PROMPTS.map((p) => p.label)).toEqual([
      "Literature Review",
      "Formalize Equations",
      "Citation Consistency",
      "Compile & Fix LaTeX",
    ]);
    for (const item of WRITING_STARTER_PROMPTS) {
      expect(item.prompt).toMatch(/tiếng Việt/i);
      expect(item.prompt).toMatch(/My Library|\\cite|LaTeX/);
      expect(item.prompt).not.toMatch(/demo/i);
    }

    let resolveStream!: () => void;
    vi.mocked(draftsApi.streamCoauthorChat).mockImplementation(
      () =>
        new Promise<void>((resolve) => {
          resolveStream = resolve;
        })
    );

    render(<WritingAssistantPane />);

    expect(await screen.findByText("Compile & Fix LaTeX")).toBeInTheDocument();
    const firstChip = screen.getByText("Literature Review");
    fireEvent.click(firstChip);
    fireEvent.click(firstChip);

    await waitFor(() => {
      expect(draftsApi.streamCoauthorChat).toHaveBeenCalledTimes(1);
      expect(draftsApi.streamCoauthorChat).toHaveBeenCalledWith(
        "draft-multi-123",
        WRITING_STARTER_PROMPTS[0].prompt,
        expect.objectContaining({
          thread_id: null,
          create_new_thread: true,
        })
      );
    });
    resolveStream();
  });

  it("17. WRITING_STARTER_PROMPTS[0] writes Related Work in manuscript language to avoid dropped PDF glyphs while explaining My Library sources in Vietnamese", () => {
    const litPrompt = WRITING_STARTER_PROMPTS[0].prompt;
    expect(litPrompt).toMatch(/ngôn ngữ của bản thảo/i);
    expect(litPrompt).not.toMatch(/viết mục Related Work[^.]*bằng tiếng Việt vào bản thảo/i);
    expect(litPrompt).toMatch(/giải thích.*tiếng Việt|bằng tiếng Việt/i);
    expect(litPrompt).toMatch(/My Library/);
  });

  it("18. rapid double-click on starter chip during dirty-buffer auto-save triggers streamCoauthorChat only once", async () => {
    let resolveAutoSave!: (val: unknown) => void;
    vi.mocked(draftsApi.updateDraft).mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveAutoSave = resolve;
        }) as never
    );
    vi.mocked(draftsApi.streamCoauthorChat).mockResolvedValue(undefined);

    useWritingStore.setState({
      isDirty: true,
      dirtyFiles: { "main.tex": true },
      editorContent: "\\documentclass{article}\\begin{document}Dirty edit\\end{document}",
    });

    render(<WritingAssistantPane />);

    const chip = await screen.findByText("Literature Review");
    fireEvent.click(chip);
    fireEvent.click(chip);

    expect(draftsApi.updateDraft).toHaveBeenCalledTimes(1);
    resolveAutoSave({ id: "draft-multi-123", version: 2 });

    await waitFor(() => {
      expect(draftsApi.streamCoauthorChat).toHaveBeenCalledTimes(1);
    });
  });
});
