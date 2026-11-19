import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { WritingAssistantPane } from "../components/WritingAssistantPane";
import { draftsApi } from "../api/draftsApi";
import { useWritingStore } from "../stores/useWritingStore";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";
import { fetchEventSource } from "@microsoft/fetch-event-source";

vi.mock("@microsoft/fetch-event-source", () => ({
  fetchEventSource: vi.fn(),
}));

vi.mock("../api/draftsApi", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api/draftsApi")>();
  return {
    ...actual,
    draftsApi: {
      ...actual.draftsApi,
      undoDraft: vi.fn(),
      getPreviewPdfBlob: vi.fn(),
    },
  };
});

describe("WritingAssistantPaneFix", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useWritingStore.getState().reset();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  describe("streamDraftChat Token Deduplication", () => {
    it("does not duplicate assistant response tokens on done event when tokens were already streamed", async () => {
      const onToken = vi.fn();
      const onComplete = vi.fn();

      vi.mocked(fetchEventSource).mockImplementation(async (_url, options: any) => {
        // Stream token 1
        options.onmessage({
          event: "token",
          data: JSON.stringify({ token: "Xin chào " }),
        });
        // Stream token 2
        options.onmessage({
          event: "token",
          data: JSON.stringify({ token: "thế giới!" }),
        });
        // Emit done event containing the aggregated final_answer
        options.onmessage({
          event: "done",
          data: JSON.stringify({
            final_answer: "Xin chào thế giới!",
            version: 2,
            previous_snapshot: { undo: { content: "old text" } },
          }),
        });
      });

      await draftsApi.streamDraftChat("draft-1", "Lập dàn ý bài báo", {
        onToken,
        onComplete,
      });

      // onToken should be called for streamed tokens, but NOT again for final_answer in done event
      expect(onToken).toHaveBeenCalledTimes(2);
      expect(onToken).toHaveBeenNthCalledWith(1, "Xin chào ");
      expect(onToken).toHaveBeenNthCalledWith(2, "thế giới!");

      // onComplete should receive the done payload with version and previous_snapshot
      expect(onComplete).toHaveBeenCalledWith(
        expect.objectContaining({
          final_answer: "Xin chào thế giới!",
          version: 2,
          previous_snapshot: { undo: { content: "old text" } },
        })
      );
    });

    it("falls back to emitting answer in done event if no tokens were streamed", async () => {
      const onToken = vi.fn();
      const onComplete = vi.fn();

      vi.mocked(fetchEventSource).mockImplementation(async (_url, options: any) => {
        // Non-streaming endpoint or direct answer in done event
        options.onmessage({
          event: "done",
          data: JSON.stringify({
            final_answer: "Câu trả lời trực tiếp",
            version: 2,
          }),
        });
      });

      await draftsApi.streamDraftChat("draft-1", "Lập dàn ý bài báo", {
        onToken,
        onComplete,
      });

      expect(onToken).toHaveBeenCalledTimes(1);
      expect(onToken).toHaveBeenCalledWith("Câu trả lời trực tiếp");
      expect(onComplete).toHaveBeenCalled();
    });

    it("streamCoauthorChat forwards compile_attempt SSE events to onCompileAttempt callback", async () => {
      const onCompileAttempt = vi.fn();
      const onComplete = vi.fn();

      vi.mocked(fetchEventSource).mockImplementation(async (_url, options: any) => {
        options.onmessage({
          event: "compile_attempt",
          data: JSON.stringify({ attempt: 1, success: true }),
        });
        options.onmessage({
          event: "done",
          data: JSON.stringify({
            final_answer: "Compiled cleanly.",
            version: 2,
          }),
        });
      });

      await draftsApi.streamCoauthorChat("draft-1", "Compile subfile", {
        onCompileAttempt,
        onComplete,
      });

      expect(onCompileAttempt).toHaveBeenCalledTimes(1);
      expect(onCompileAttempt).toHaveBeenCalledWith({ attempt: 1, success: true });
      expect(onComplete).toHaveBeenCalledTimes(1);
    });
  });

  describe("WritingAssistantPane OCC Version, Undo, and PDF Refresh", () => {
    it("updates draft version, enables undo button, clears isDirty, and refreshes PDF preview on stream completion", async () => {
      const initialDraft = {
        id: "draft-123",
        user_id: "user-1",
        title: "Nghiên cứu GraphRAG",
        content: "\\section{Mở đầu}\nNội dung cũ",
        bib_content: "@article{old}",
        format: "latex" as const,
        version: 1,
        created_at: "2026-11-01T00:00:00Z",
        updated_at: "2026-11-01T00:00:00Z",
        previous_snapshot: null,
      };

      useWritingStore.setState({
        activeDraftId: "draft-123",
        draft: initialDraft,
        editorContent: initialDraft.content,
        isDirty: false,
        previewPdfBlobUrl: "blob:http://localhost/old-preview.pdf",
      });

      const mockPdfBlob = new Blob(["fake pdf"], { type: "application/pdf" });
      vi.mocked(draftsApi.getPreviewPdfBlob).mockResolvedValue(mockPdfBlob);
      const originalCreateObjectURL = window.URL.createObjectURL;
      const originalRevokeObjectURL = window.URL.revokeObjectURL;
      window.URL.createObjectURL = vi.fn().mockReturnValue("blob:http://localhost/preview.pdf");
      window.URL.revokeObjectURL = vi.fn();

      // Spy on streamDraftChat implementation
      const streamDraftChatSpy = vi.spyOn(draftsApi, "streamDraftChat").mockImplementation(
        async (_id, _prompt, callbacks) => {
          callbacks.onToken?.("Đã cập nhật bài báo thành công.");
          callbacks.onComplete?.({
            answer: "Đã cập nhật bài báo thành công.",
            final_answer: "Đã cập nhật bài báo thành công.",
            version: 2,
            previous_snapshot: {
              undo: {
                content: "\\section{Mở đầu}\nNội dung cũ",
                version: 1,
                saved_at: "2026-11-01T00:00:00Z",
              },
              redo: null,
            },
            main_tex: "\\section{Mở đầu}\nNội dung mới từ AI",
            bib_content: "@article{new}",
            compilation_status: "success",
          });
        }
      );

      render(<WritingAssistantPane />);

      // The Undo button should initially be disabled since previous_snapshot is null
      const undoBtn = screen.getByTestId("undo-draft-btn");
      expect(undoBtn).toBeDisabled();

      // Submit prompt to assistant
      const input = screen.getByPlaceholderText(/How can I help you|Ask a follow-up|Ask AI|Yêu cầu AI/i);
      fireEvent.change(input, { target: { value: "Bổ sung phần thảo luận" } });
      const submitBtn = screen.getByTitle(/Send prompt|Gửi prompt/i);
      fireEvent.click(submitBtn);

      await waitFor(() => {
        expect(streamDraftChatSpy).toHaveBeenCalled();
      });

      // 1. Verify OCC version was updated in Zustand store
      await waitFor(() => {
        expect(useWritingStore.getState().draft?.version).toBe(2);
      });

      // 2. Verify previous_snapshot was saved in draft store
      expect(useWritingStore.getState().draft?.previous_snapshot).toEqual({
        undo: {
          content: "\\section{Mở đầu}\nNội dung cũ",
          version: 1,
          saved_at: "2026-11-01T00:00:00Z",
        },
        redo: null,
      });

      // 3. Verify isDirty is false so manual save does not conflict
      expect(useWritingStore.getState().isDirty).toBe(false);

      // 4. Verify Undo button is now enabled
      expect(undoBtn).not.toBeDisabled();

      // 5. Verify PDF preview blob was fetched, old blob URL revoked, and new URL set
      expect(draftsApi.getPreviewPdfBlob).toHaveBeenCalledWith("draft-123");
      expect(window.URL.revokeObjectURL).toHaveBeenCalledWith(
        "blob:http://localhost/old-preview.pdf"
      );
      expect(useWritingStore.getState().previewPdfBlobUrl).toBe("blob:http://localhost/preview.pdf");

      window.URL.createObjectURL = originalCreateObjectURL;
      window.URL.revokeObjectURL = originalRevokeObjectURL;
    });

    it("refreshes previewPdfBlobUrl and revokes prior blob URL on successful onCompileAttempt even when onComplete has no main_tex", async () => {
      const initialDraft = {
        id: "draft-subfile-1",
        user_id: "user-1",
        title: "Subfile Paper",
        content: "\\documentclass{article}\\begin{document}\\input{chapters/ch1}\\end{document}",
        bib_content: "",
        format: "latex" as const,
        version: 1,
        created_at: "2026-11-01T00:00:00Z",
        updated_at: "2026-11-01T00:00:00Z",
        previous_snapshot: null,
      };

      const originalFetchWorkspaceFiles = useWritingStore.getState().fetchWorkspaceFiles;
      const fetchWorkspaceFilesSpy = vi.fn().mockResolvedValue(undefined);
      useWritingStore.setState({
        activeDraftId: "draft-subfile-1",
        draft: initialDraft,
        editorContent: initialDraft.content,
        isDirty: false,
        previewPdfBlobUrl: "blob:http://localhost/old-subfile-preview.pdf",
        fetchWorkspaceFiles: fetchWorkspaceFilesSpy,
      });

      const mockPdfBlob = new Blob(["updated subfile pdf"], { type: "application/pdf" });
      vi.mocked(draftsApi.getPreviewPdfBlob).mockResolvedValue(mockPdfBlob);
      const originalCreateObjectURL = window.URL.createObjectURL;
      const originalRevokeObjectURL = window.URL.revokeObjectURL;
      window.URL.createObjectURL = vi
        .fn()
        .mockReturnValue("blob:http://localhost/new-subfile-preview.pdf");
      window.URL.revokeObjectURL = vi.fn();

      const streamSpy = vi
        .spyOn(draftsApi, "streamCoauthorChat")
        .mockImplementation(async (_id, _prompt, callbacks: any) => {
          callbacks.onWorkspaceSync?.({
            created_files: [],
            updated_files: ["chapters/ch1.tex"],
            deleted_files: [],
          });
          callbacks.onCompileAttempt?.({ attempt: 1, success: true });
          callbacks.onToken?.("Updated chapters/ch1.tex and compiled.");
          callbacks.onComplete?.({
            final_answer: "Updated chapters/ch1.tex and compiled.",
            version: 2,
          });
        });

      try {
        render(<WritingAssistantPane />);

        const input = screen.getByPlaceholderText(
          /How can I help you|Ask a follow-up|Ask AI|Yêu cầu AI/i
        );
        fireEvent.change(input, { target: { value: "Update chapters/ch1.tex" } });
        const submitBtn = screen.getByTitle(/Send prompt|Gửi prompt/i);
        fireEvent.click(submitBtn);

        await waitFor(() => {
          expect(streamSpy).toHaveBeenCalled();
        });

        await waitFor(() => {
          expect(draftsApi.getPreviewPdfBlob).toHaveBeenCalledWith("draft-subfile-1");
          expect(window.URL.revokeObjectURL).toHaveBeenCalledWith(
            "blob:http://localhost/old-subfile-preview.pdf"
          );
          expect(useWritingStore.getState().previewPdfBlobUrl).toBe(
            "blob:http://localhost/new-subfile-preview.pdf"
          );
        });
        expect(draftsApi.getPreviewPdfBlob).toHaveBeenCalledTimes(1);
        expect(fetchWorkspaceFilesSpy).toHaveBeenCalledWith("draft-subfile-1");
      } finally {
        useWritingStore.setState({ fetchWorkspaceFiles: originalFetchWorkspaceFiles });
        window.URL.createObjectURL = originalCreateObjectURL;
        window.URL.revokeObjectURL = originalRevokeObjectURL;
      }
    });

    it("clears pre-existing failed lastCompileResult when AI compiles cleanly (onCompileAttempt and onComplete)", async () => {
      const initialDraft = {
        id: "draft-compile-fix-1",
        user_id: "user-1",
        title: "Compile Recovery",
        content: "\\documentclass{article}\\begin{document}\\broken\\end{document}",
        bib_content: "",
        format: "latex" as const,
        version: 1,
        created_at: "2026-11-01T00:00:00Z",
        updated_at: "2026-11-01T00:00:00Z",
        previous_snapshot: null,
      };

      useWritingStore.setState({
        activeDraftId: "draft-compile-fix-1",
        draft: initialDraft,
        editorContent: initialDraft.content,
        lastCompileResult: {
          success: false,
          errors: [{ line: 1, message: "Undefined control sequence \\broken" }],
          logs: "! Undefined control sequence.",
        } as any,
      });

      const mockPdfBlob = new Blob(["fixed pdf"], { type: "application/pdf" });
      vi.mocked(draftsApi.getPreviewPdfBlob).mockResolvedValue(mockPdfBlob);
      const originalCreateObjectURL = window.URL.createObjectURL;
      const originalRevokeObjectURL = window.URL.revokeObjectURL;
      window.URL.createObjectURL = vi.fn().mockReturnValue("blob:http://localhost/fixed.pdf");
      window.URL.revokeObjectURL = vi.fn();

      const streamSpy = vi
        .spyOn(draftsApi, "streamCoauthorChat")
        .mockImplementationOnce(async (_id, _prompt, callbacks: any) => {
          callbacks.onCompileAttempt?.({ attempt: 1, success: true });
          await callbacks.onComplete?.({
            final_answer: "Fixed the LaTeX command and compiled cleanly.",
            main_tex: "\\documentclass{article}\\begin{document}Fixed\\end{document}",
            compilation_status: "success",
            version: 2,
          });
        })
        .mockImplementationOnce(async (_id, _prompt, callbacks: any) => {
          await callbacks.onComplete?.({
            final_answer: "Recompiled cleanly on completion.",
            compilation_status: "success",
            version: 3,
          });
        });

      try {
        render(<WritingAssistantPane />);

        const input = screen.getByPlaceholderText(
          /How can I help you|Ask a follow-up|Ask AI|Yêu cầu AI/i
        );
        // Turn 1: cleared via onCompileAttempt({ success: true }) without duplicate PDF fetch
        fireEvent.change(input, { target: { value: "Fix the compile error" } });
        fireEvent.click(screen.getByTitle(/Send prompt|Gửi prompt/i));

        await waitFor(() => {
          expect(streamSpy).toHaveBeenCalledTimes(1);
          expect(useWritingStore.getState().lastCompileResult).toBeNull();
          expect(useWritingStore.getState().previewPdfBlobUrl).toBe(
            "blob:http://localhost/fixed.pdf"
          );
        });
        expect(draftsApi.getPreviewPdfBlob).toHaveBeenCalledTimes(1);

        // Turn 2: cleared via onComplete({ compilation_status: "success" }) after preview refresh
        useWritingStore.setState({
          lastCompileResult: {
            success: false,
            errors: [{ line: 5, message: "Missing $ inserted" }],
            logs: "! Missing $ inserted.",
          } as any,
        });
        fireEvent.change(input, { target: { value: "Fix math mode" } });
        fireEvent.click(screen.getByTitle(/Send prompt|Gửi prompt/i));

        await waitFor(() => {
          expect(streamSpy).toHaveBeenCalledTimes(2);
          expect(useWritingStore.getState().lastCompileResult).toBeNull();
        });
        expect(draftsApi.getPreviewPdfBlob).toHaveBeenCalledTimes(2);
      } finally {
        window.URL.createObjectURL = originalCreateObjectURL;
        window.URL.revokeObjectURL = originalRevokeObjectURL;
      }
    });

    it("guards null bib_content and does not re-insert deleted references.bib into fileContents on completion", async () => {
      const initialDraft = {
        id: "draft-bib-guard-1",
        user_id: "user-1",
        title: "Bib Guard Paper",
        content: "\\documentclass{article}\\begin{document}Hi\\end{document}",
        bib_content: "@article{old2026}",
        format: "latex" as const,
        version: 1,
        created_at: "2026-11-01T00:00:00Z",
        updated_at: "2026-11-01T00:00:00Z",
        previous_snapshot: null,
      };

      // Case 1: bib_content: null must not overwrite editorBibContent with null
      useWritingStore.setState({
        activeDraftId: "draft-bib-guard-1",
        draft: initialDraft,
        editorContent: initialDraft.content,
        editorBibContent: "@article{old2026}",
        openFiles: ["main.tex", "references.bib"],
        fileContents: {
          "main.tex": initialDraft.content,
          "references.bib": "@article{old2026}",
        },
      });

      const streamSpy = vi
        .spyOn(draftsApi, "streamCoauthorChat")
        .mockImplementationOnce(async (_id, _prompt, callbacks: any) => {
          await callbacks.onComplete?.({
            final_answer: "Reviewed.",
            bib_content: null,
            version: 2,
          });
        })
        .mockImplementationOnce(async (_id, _prompt, callbacks: any) => {
          // Simulate workspace_sync having removed root references.bib during move/delete
          useWritingStore.setState((s) => {
            const nextContents = { ...s.fileContents };
            delete nextContents["references.bib"];
            return {
              openFiles: s.openFiles.filter((f) => f !== "references.bib"),
              fileContents: nextContents,
            };
          });
          callbacks.onWorkspaceSync?.({
            created_files: ["bib/references.bib"],
            updated_files: [],
            deleted_files: ["references.bib"],
          });
          await callbacks.onComplete?.({
            final_answer: "Moved references.bib into bib/.",
            bib_content: "",
            version: 3,
          });
        });

      render(<WritingAssistantPane />);

      // Turn 1: bib_content: null
      const input = screen.getByPlaceholderText(
        /How can I help you|Ask a follow-up|Ask AI|Yêu cầu AI/i
      );
      fireEvent.change(input, { target: { value: "Review draft" } });
      fireEvent.click(screen.getByTitle(/Send prompt|Gửi prompt/i));

      await waitFor(() => {
        expect(streamSpy).toHaveBeenCalledTimes(1);
        expect(useWritingStore.getState().draft?.version).toBe(2);
      });
      expect(typeof useWritingStore.getState().editorBibContent).toBe("string");
      expect(useWritingStore.getState().editorBibContent).toBe("@article{old2026}");

      // Turn 2: root references.bib moved/deleted + done returns bib_content: ""
      fireEvent.change(input, { target: { value: "Move references.bib to bib/" } });
      fireEvent.click(screen.getByTitle(/Send prompt|Gửi prompt/i));

      await waitFor(() => {
        expect(streamSpy).toHaveBeenCalledTimes(2);
        expect(useWritingStore.getState().draft?.version).toBe(3);
      });
      expect(useWritingStore.getState().editorBibContent).toBe("");
      expect("references.bib" in useWritingStore.getState().fileContents).toBe(false);
      expect(useWritingStore.getState().dirtyFiles["references.bib"]).toBeUndefined();
    });

    it("does not allocate an object URL when refreshPreviewPdf resolves after switching drafts", async () => {
      const initialDraft = {
        id: "draft-race-1",
        user_id: "user-1",
        title: "Race Paper",
        content: "\\documentclass{article}\\begin{document}Hi\\end{document}",
        bib_content: "",
        format: "latex" as const,
        version: 1,
        created_at: "2026-11-01T00:00:00Z",
        updated_at: "2026-11-01T00:00:00Z",
        previous_snapshot: null,
      };

      useWritingStore.setState({
        activeDraftId: "draft-race-1",
        draft: initialDraft,
        editorContent: initialDraft.content,
        previewPdfBlobUrl: "blob:http://localhost/initial.pdf",
      });

      let resolveBlob: (blob: Blob) => void = () => {};
      const pendingBlobPromise = new Promise<Blob>((resolve) => {
        resolveBlob = resolve;
      });
      vi.mocked(draftsApi.getPreviewPdfBlob).mockReturnValueOnce(pendingBlobPromise);

      const originalCreateObjectURL = window.URL.createObjectURL;
      const originalRevokeObjectURL = window.URL.revokeObjectURL;
      const createObjectURLMock = vi.fn().mockReturnValue("blob:http://localhost/stale.pdf");
      window.URL.createObjectURL = createObjectURLMock;
      window.URL.revokeObjectURL = vi.fn();

      vi.spyOn(draftsApi, "streamCoauthorChat").mockImplementationOnce(
        async (_id, _prompt, callbacks: any) => {
          callbacks.onCompileAttempt?.({ attempt: 1, success: true });
          // Switch active draft before the preview blob resolves
          useWritingStore.setState({
            activeDraftId: "draft-other-2",
            draft: { ...initialDraft, id: "draft-other-2" },
            previewPdfBlobUrl: "blob:http://localhost/other-draft.pdf",
          });
          resolveBlob(new Blob(["stale pdf"], { type: "application/pdf" }));
          await callbacks.onComplete?.({
            final_answer: "Done.",
            version: 2,
          });
        }
      );

      try {
        render(<WritingAssistantPane />);

        const input = screen.getByPlaceholderText(
          /How can I help you|Ask a follow-up|Ask AI|Yêu cầu AI/i
        );
        fireEvent.change(input, { target: { value: "Compile draft" } });
        fireEvent.click(screen.getByTitle(/Send prompt|Gửi prompt/i));

        await waitFor(() => {
          expect(draftsApi.getPreviewPdfBlob).toHaveBeenCalledWith("draft-race-1");
        });
        await act(async () => {
          await pendingBlobPromise;
        });

        expect(createObjectURLMock).not.toHaveBeenCalled();
        expect(useWritingStore.getState().previewPdfBlobUrl).toBe(
          "blob:http://localhost/other-draft.pdf"
        );
      } finally {
        window.URL.createObjectURL = originalCreateObjectURL;
        window.URL.revokeObjectURL = originalRevokeObjectURL;
      }
    });
  });

  describe("Reasoning Controls and Reasoning Trace", () => {
    it("renders interactive ModelSelectorPopover and ReasoningPopover triggers instead of static badge", async () => {
      useWritingStore.setState({
        activeDraftId: "draft-123",
      });
      useDashboardStore.setState({
        selectedModel: "gpt-6-luna",
        reasoningEffort: "medium",
      });

      render(<WritingAssistantPane />);

      // Verify Model Selector button exists and shows current flagship model
      const modelBtn = screen.getByTestId("model-selector-btn");
      expect(modelBtn).toBeInTheDocument();
      expect(modelBtn).toHaveTextContent(/GPT-6 Luna/i);

      // Verify Reasoning toggle button exists
      const reasoningBtn = screen.getByTestId("toggle-reasoning-btn");
      expect(reasoningBtn).toBeInTheDocument();

      // Click model button opens ModelSelectorPopover with right-0 alignment
      fireEvent.click(modelBtn);
      const modelPopover = screen.getByTestId("model-selector-popover");
      expect(modelPopover).toBeInTheDocument();
      expect(modelPopover).toHaveClass("right-0");

      // Click reasoning button opens ReasoningPopover with right-0 alignment
      fireEvent.click(reasoningBtn);
      const reasoningPopover = screen.getByTestId("reasoning-popover");
      expect(reasoningPopover).toBeInTheDocument();
      expect(reasoningPopover).toHaveClass("right-0");
      expect(screen.getByTestId("reasoning-slider")).toBeInTheDocument();
    });

    it("starts in clean Standby Mode without restoring stale unmanaged local storage messages", () => {
      const draftId = "draft-persist-test";
      useWritingStore.setState({ activeDraftId: draftId });
      render(<WritingAssistantPane />);

      expect(screen.getByTestId("chat-empty-state")).toBeInTheDocument();
    });

    it("WritingAssistantPane forwards selectedModel from useDashboardStore to draftsApi coauthor stream", async () => {
      useWritingStore.setState({
        activeDraftId: "draft-123",
      });
      useDashboardStore.setState({
        selectedModel: "gpt-6.1-terra",
        reasoningEffort: "medium",
      });

      const streamSpy = vi.spyOn(draftsApi, "streamDraftChat").mockImplementation(
        async (_id, _prompt, callbacks) => {
          callbacks.onComplete?.({ final_answer: "Done" });
        }
      );

      render(<WritingAssistantPane />);

      const input = screen.getByPlaceholderText(/How can I help you|Ask a follow-up|Ask AI|Yêu cầu AI/i);
      fireEvent.change(input, { target: { value: "Viết tóm tắt mở đầu" } });
      const submitBtn = screen.getByTitle(/Send prompt|Gửi prompt/i);
      fireEvent.click(submitBtn);

      await waitFor(() => {
        expect(streamSpy).toHaveBeenCalledWith(
          "draft-123",
          "Viết tóm tắt mở đầu",
          expect.objectContaining({
            model: "gpt-6.1-terra",
            reasoningEffort: "medium",
          })
        );
      });
    });

    it("streamDraftChat forwards model and reasoning_effort in request payload", async () => {
      let capturedBody: any = null;
      vi.mocked(fetchEventSource).mockImplementation(async (_url, options: any) => {
        capturedBody = JSON.parse(options.body);
        options.onmessage({
          event: "done",
          data: JSON.stringify({ final_answer: "Done" }),
        });
      });

      await draftsApi.streamDraftChat(
        "draft-1",
        "Thêm tác giả Đàm Mạnh Dũng",
        {
          onComplete: vi.fn(),
        },
        {
          model: "gpt-6-luna",
          reasoningEffort: "high",
        }
      );

      expect(capturedBody).toMatchObject({
        prompt: "Thêm tác giả Đàm Mạnh Dũng",
        model: "gpt-6-luna",
        reasoning_effort: "high",
      });
    });

    it("streamDraftChat invokes onReasoning callback for reasoning SSE events", async () => {
      const onReasoning = vi.fn();
      const onToken = vi.fn();

      vi.mocked(fetchEventSource).mockImplementation(async (_url, options: any) => {
        options.onmessage({
          event: "reasoning",
          data: JSON.stringify({ text: "Phân tích yêu cầu bổ sung tác giả..." }),
        });
        options.onmessage({
          event: "token",
          data: JSON.stringify({ token: "Đã thêm tác giả." }),
        });
        options.onmessage({
          event: "done",
          data: JSON.stringify({ final_answer: "Đã thêm tác giả." }),
        });
      });

      await draftsApi.streamDraftChat(
        "draft-1",
        "Thêm tác giả",
        {
          onReasoning,
          onToken,
        }
      );

      expect(onReasoning).toHaveBeenCalledWith("Phân tích yêu cầu bổ sung tác giả...");
      expect(onToken).toHaveBeenCalledWith("Đã thêm tác giả.");
    });

    it("streamDraftChat handles JSON string primitive in reasoning SSE event without dropping delta", async () => {
      const onReasoning = vi.fn();
      const onToken = vi.fn();

      vi.mocked(fetchEventSource).mockImplementation(async (_url, options: any) => {
        options.onmessage({
          event: "reasoning",
          data: JSON.stringify("Phân tích"),
        });
        options.onmessage({
          event: "token",
          data: JSON.stringify({ token: "Kết quả" }),
        });
        options.onmessage({
          event: "done",
          data: JSON.stringify({ final_answer: "Kết quả" }),
        });
      });

      await draftsApi.streamDraftChat(
        "draft-1",
        "Thêm tác giả",
        {
          onReasoning,
          onToken,
        }
      );

      expect(onReasoning).toHaveBeenCalledWith("Phân tích");
      expect(onToken).toHaveBeenCalledWith("Kết quả");
    });

    it("renders collapsible Reasoning Trace (Thought for Xs) inside assistant message card", async () => {
      useWritingStore.setState({
        activeDraftId: "draft-123",
      });

      vi.spyOn(draftsApi, "streamDraftChat").mockImplementation(
        async (_id, _prompt, callbacks) => {
          callbacks.onReasoning?.("Đang kiểm tra tệp main.tex và phân tích cấu trúc tác giả...");
          callbacks.onToken?.("Đã cập nhật tác giả thành công.");
          callbacks.onComplete?.({
            final_answer: "Đã cập nhật tác giả thành công.",
            main_tex: "\\author{Đàm Mạnh Dũng}",
          });
        }
      );

      render(<WritingAssistantPane />);

      const input = screen.getByPlaceholderText(/How can I help you|Ask a follow-up|Ask AI|Yêu cầu AI/i);
      fireEvent.change(input, { target: { value: "Thêm tác giả Đàm Mạnh Dũng" } });
      const submitBtn = screen.getByTitle(/Send prompt|Gửi prompt/i);
      fireEvent.click(submitBtn);

      // Verify reasoning trace is rendered
      await waitFor(() => {
        expect(screen.getByTestId("reasoning-accordion")).toBeInTheDocument();
      });
    });

    it("concatenates sequential reasoning deltas directly without injecting newline characters", async () => {
      useWritingStore.setState({
        activeDraftId: "draft-123",
      });

      vi.spyOn(draftsApi, "streamDraftChat").mockImplementation(
        async (_id, _prompt, callbacks) => {
          callbacks.onReasoning?.("Phân");
          callbacks.onReasoning?.(" tích");
          callbacks.onReasoning?.(" yêu cầu");
          callbacks.onComplete?.({
            final_answer: "Xong.",
          });
        }
      );

      render(<WritingAssistantPane />);

      const input = screen.getByPlaceholderText(/How can I help you|Ask a follow-up|Ask AI|Yêu cầu AI/i);
      fireEvent.change(input, { target: { value: "Phân tích" } });
      const submitBtn = screen.getByTitle(/Send prompt|Gửi prompt/i);
      fireEvent.click(submitBtn);

      await waitFor(() => {
        expect(screen.getByTestId("reasoning-accordion")).toBeInTheDocument();
      });

      // Expand reasoning accordion to view text
      const toggle = screen.getByRole("button", { name: /Thought|Thinking/i });
      fireEvent.click(toggle);

      const content = screen.getByTestId("reasoning-content");
      expect(content.textContent).toContain("Phân tích yêu cầu");
      expect(content.textContent).not.toContain("Phân\n tích");
      expect(content.textContent).not.toContain("Phân\n");
    });

    it("streams onReasoning, onTimelineItem, and onToken updating UI cleanly and collapses ThinkingBlock once onToken starts", async () => {
      useWritingStore.setState({
        activeDraftId: "draft-123",
      });

      let capturedCallbacks: any = null;
      let streamResolver: () => void = () => {};
      const streamPromise = new Promise<void>((resolve) => {
        streamResolver = resolve;
      });

      vi.spyOn(draftsApi, "streamDraftChat").mockImplementation(
        async (_id, _prompt, callbacks) => {
          capturedCallbacks = callbacks;
          return streamPromise;
        }
      );

      render(<WritingAssistantPane />);

      const input = screen.getByPlaceholderText(/How can I help you|Ask a follow-up|Ask AI|Yêu cầu AI/i);
      fireEvent.change(input, { target: { value: "Viết intro" } });
      const submitBtn = screen.getByTitle(/Send prompt|Gửi prompt/i);
      fireEvent.click(submitBtn);

      await waitFor(() => {
        expect(capturedCallbacks).not.toBeNull();
      });

      // 1. Stream reasoning: ThinkingBlock is active ("Thinking...")
      await act(async () => {
        capturedCallbacks.onReasoning("Bắt đầu suy nghĩ...");
      });
      await waitFor(() => {
        expect(screen.getByTestId("reasoning-accordion")).toBeInTheDocument();
        expect(screen.getByRole("button", { name: /Thinking\.\.\./i })).toBeInTheDocument();
      });

      // 2. Stream timeline item
      await act(async () => {
        capturedCallbacks.onTimelineItem({
          id: "tl-1",
          group: "explore",
          kind: "read",
          title: "Analyzed main.tex #L1-40",
          file_path: "main.tex",
          start_line: 1,
          end_line: 40,
          status: "done",
        });
      });

      // 3. Stream token: answer begins, which auto-collapses ThinkingBlock
      await act(async () => {
        capturedCallbacks.onToken("Đây là phần mở đầu.");
      });

      await waitFor(() => {
        // ThinkingBlock should no longer show "Thinking..." but auto-collapsed "Thought for" or "Thought process"
        expect(screen.queryByRole("button", { name: /Thinking\.\.\./i })).not.toBeInTheDocument();
        expect(screen.getByText("Đây là phần mở đầu.")).toBeInTheDocument();
      });

      // Complete stream
      await act(async () => {
        capturedCallbacks.onComplete({
          final_answer: "Đây là phần mở đầu.",
          worked_seconds: 4,
        });
        streamResolver();
      });

      await waitFor(() => {
        expect(screen.getByRole("button", { name: /Worked for 4s/i })).toBeInTheDocument();
      });
    });

    it("hydrates thread messages with reasoning_trace and timeline_events on mount, rendering collapsed ThinkingBlock and ExecutionTimeline", async () => {
      useWritingStore.setState({
        activeDraftId: "draft-123",
        activeThreadId: "thread-xyz",
      });

      vi.spyOn(draftsApi, "listThreadMessages").mockResolvedValue([
        {
          id: "msg-user-1",
          thread_id: "thread-xyz",
          role: "user",
          content: "Tạo dàn ý",
          created_at: "2026-11-15T00:00:00Z",
        },
        {
          id: "msg-asst-1",
          thread_id: "thread-xyz",
          role: "assistant",
          content: "Dàn ý hoàn chỉnh.",
          reasoning_trace: "Suy luận chi tiết về cấu trúc IMRAD.",
          thought_duration_seconds: 6,
          worked_seconds: 14,
          timeline_events: [
            {
              id: "ev-1",
              group: "explore",
              kind: "read",
              title: "Analyzed main.tex #L1-40",
              file_path: "main.tex",
              start_line: 1,
              end_line: 40,
              status: "done",
            },
          ],
          created_at: "2026-11-15T00:00:01Z",
        },
      ]);

      render(<WritingAssistantPane />);

      // Wait for thread messages to hydrate
      await waitFor(() => {
        expect(screen.getByText("Dàn ý hoàn chỉnh.")).toBeInTheDocument();
      });

      // Both ThinkingBlock and ExecutionTimeline should be rendered and start collapsed
      const thoughtBtn = screen.getByRole("button", { name: /Thought for 6s/i });
      expect(thoughtBtn).toBeInTheDocument();
      expect(thoughtBtn).toHaveAttribute("aria-expanded", "false");

      const workedBtn = screen.getByRole("button", { name: /Worked for 14s/i });
      expect(workedBtn).toBeInTheDocument();
      expect(workedBtn).toHaveAttribute("aria-expanded", "false");

      // Expand ExecutionTimeline
      fireEvent.click(workedBtn);
      expect(screen.getByText("Analyzed main.tex #L1-40")).toBeInTheDocument();
    });

    it("batches rapid bursts of onToken and onReasoning deltas cleanly via useRafStreamBuffer without losing trailing text on onComplete", async () => {
      useWritingStore.setState({
        activeDraftId: "draft-123",
      });

      let capturedCallbacks: any = null;
      vi.spyOn(draftsApi, "streamDraftChat").mockImplementation(
        async (_id, _prompt, callbacks) => {
          capturedCallbacks = callbacks;
        }
      );

      render(<WritingAssistantPane />);

      const input = screen.getByPlaceholderText(/How can I help you|Ask a follow-up|Ask AI|Yêu cầu AI/i);
      fireEvent.change(input, { target: { value: "Tóm tắt" } });
      const submitBtn = screen.getByTitle(/Send prompt|Gửi prompt/i);
      fireEvent.click(submitBtn);

      await waitFor(() => {
        expect(capturedCallbacks).not.toBeNull();
      });

      // Rapid burst of reasoning chunks
      await act(async () => {
        capturedCallbacks.onReasoning("Phân ");
        capturedCallbacks.onReasoning("tích ");
        capturedCallbacks.onReasoning("dữ liệu ");
        capturedCallbacks.onReasoning("nghiên cứu.");
      });

      // Rapid burst of answer tokens
      await act(async () => {
        capturedCallbacks.onToken("Kết ");
        capturedCallbacks.onToken("quả ");
        capturedCallbacks.onToken("thực nghiệm.");
      });

      // Complete stream synchronously — flushes all queued deltas via flushAll()
      await act(async () => {
        capturedCallbacks.onComplete({
          final_answer: "Kết quả thực nghiệm.",
          thought_duration_seconds: 3,
          worked_seconds: 7,
        });
      });

      await waitFor(() => {
        expect(screen.getByText("Kết quả thực nghiệm.")).toBeInTheDocument();
      });

      // ThinkingBlock should show duration and contain concatenated monologue without extra newlines
      const thoughtBtn = screen.getByRole("button", { name: /Thought for 3s/i });
      expect(thoughtBtn).toBeInTheDocument();
      expect(thoughtBtn).toHaveAttribute("aria-expanded", "false");

      fireEvent.click(thoughtBtn);
      const content = screen.getByTestId("reasoning-content");
      expect(content.textContent).toContain("Phân tích dữ liệu nghiên cứu.");
      expect(content.textContent).not.toContain("Phân \ntích");
    });
  });
});
