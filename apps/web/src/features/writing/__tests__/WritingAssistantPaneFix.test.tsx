import { render, screen, fireEvent, waitFor } from "@testing-library/react";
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
      const input = screen.getByPlaceholderText(/Yêu cầu AI viết tiếp/i);
      fireEvent.change(input, { target: { value: "Bổ sung phần thảo luận" } });
      const submitBtn = screen.getByTitle("Gửi prompt");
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

    it("persists and restores chat messages from localStorage keyed by activeDraftId", () => {
      const draftId = "draft-persist-test";
      const storageKey = `verischolar_writing_chat_${draftId}`;
      localStorage.setItem(
        storageKey,
        JSON.stringify([
          {
            id: "msg-persisted",
            role: "assistant",
            content: "Nội dung học thuật được giữ bền vững.",
          },
        ])
      );

      useWritingStore.setState({ activeDraftId: draftId });
      render(<WritingAssistantPane />);

      expect(screen.getByText("Nội dung học thuật được giữ bền vững.")).toBeInTheDocument();
      localStorage.removeItem(storageKey);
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

      const input = screen.getByPlaceholderText(/Yêu cầu AI viết tiếp/i);
      fireEvent.change(input, { target: { value: "Viết tóm tắt mở đầu" } });
      const submitBtn = screen.getByTitle("Gửi prompt");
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

      const input = screen.getByPlaceholderText(/Yêu cầu AI viết tiếp/i);
      fireEvent.change(input, { target: { value: "Thêm tác giả Đàm Mạnh Dũng" } });
      const submitBtn = screen.getByTitle("Gửi prompt");
      fireEvent.click(submitBtn);

      // Verify reasoning trace is rendered
      await waitFor(() => {
        expect(screen.getAllByText(/Suy luận/i)[0]).toBeInTheDocument();
      });
    });
  });
});
