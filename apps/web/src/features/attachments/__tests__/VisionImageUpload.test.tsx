import { render, screen, fireEvent, waitFor, act, renderHook } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fetchEventSource } from "@microsoft/fetch-event-source";
import {
  uploadImageAttachment,
  fetchAttachmentBlobUrl,
  type UploadedAttachmentItem,
} from "../api/attachmentsApi";
import {
  UnifiedAssistantComposer,
  UnifiedAssistantMessageList,
  AttachmentChipsBar,
} from "@/components/shared/chat";
import { DashboardChatInputBox } from "@/features/dashboard/components/DashboardChatInputBox";
import { DashboardWorkspace } from "@/features/dashboard/components/DashboardWorkspace";
import { useStreamingChat } from "@/features/dashboard/hooks/useStreamingChat";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";
import { useWorkspaceStore } from "@/features/dashboard/stores/useWorkspaceStore";
import { useReaderStore } from "@/features/reader/stores/useReaderStore";
import { sessionsApi } from "@/features/sessions/api/sessionsApi";
import { libraryApi } from "@/features/library/api/libraryApi";
import { GraphAssistantPane } from "@/features/graph/components/GraphAssistantPane";
import { useKnowledgeGraphStore } from "@/features/graph/stores/useKnowledgeGraphStore";
import { draftsApi } from "@/features/writing/api/draftsApi";
import { WritingAssistantPane } from "@/features/writing/components/WritingAssistantPane";
import { useWritingStore } from "@/features/writing/stores/useWritingStore";
import { AUTH_TOKEN_STORAGE_KEY } from "@/features/auth/stores/useAuthStore";
import * as documentHooks from "@/features/documents/hooks/useDocumentQueries";
import * as sessionHooks from "@/features/sessions/hooks/useSessionsQuery";
import * as noteHooks from "@/features/notes/hooks/useNotesQuery";
import type { Draft } from "@/features/writing/types";

vi.mock("@microsoft/fetch-event-source", () => ({
  fetchEventSource: vi.fn(),
}));

vi.mock("@/features/reader/components/PdfCanvasViewer", () => ({
  PdfCanvasViewer: () => <div data-testid="mock-pdf-canvas-viewer" />,
}));

vi.mock("@/features/reader/components/AbstractOnlyViewer", () => ({
  AbstractOnlyViewer: () => <div data-testid="mock-abstract-only-viewer" />,
}));

vi.mock("@/features/documents/api/documentsApi", () => ({
  documentsApi: {
    getDocumentFileUrl: vi.fn((id: string) => `/api/v1/documents/${id}/file`),
    extractReferences: vi.fn(),
  },
}));

vi.mock("@/features/reader/lib/pdfjs-init", () => ({
  pdfjsLib: {
    getDocument: vi.fn().mockReturnValue({
      promise: Promise.resolve({
        numPages: 1,
        getPage: vi.fn().mockResolvedValue({
          getViewport: vi.fn().mockReturnValue({ width: 595.32, height: 841.92 }),
          render: vi.fn().mockReturnValue({
            promise: Promise.resolve(),
            cancel: vi.fn(),
          }),
        }),
      }),
    }),
  },
}));

function makePngFile(name = "formula.png", sizeBytes = 256): File {
  const bytes = new Uint8Array(sizeBytes);
  bytes.set([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
  return new File([bytes], name, { type: "image/png" });
}

describe("Vision Image / Formula Upload UI Across /reading, /graph, /writing", () => {
  let queryClient: QueryClient;

  beforeEach(() => {
    vi.clearAllMocks();
    queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, "test-jwt-token");

    if (typeof URL.createObjectURL !== "function") {
      Object.defineProperty(URL, "createObjectURL", {
        writable: true,
        configurable: true,
        value: vi.fn(() => "blob:mock-preview-1"),
      });
    } else {
      vi.spyOn(URL, "createObjectURL").mockImplementation(() => "blob:mock-preview-1");
    }

    if (typeof URL.revokeObjectURL !== "function") {
      Object.defineProperty(URL, "revokeObjectURL", {
        writable: true,
        configurable: true,
        value: vi.fn(),
      });
    } else {
      vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
    }

    useWorkspaceStore.getState().resetWorkspace();
    useWritingStore.getState().reset();
    useKnowledgeGraphStore.setState({ activeThreadId: null });
    useDashboardStore.setState({
      selectedModel: "gpt-6-luna",
      reasoningEffort: "light",
      activeBbox: null,
    });
    useReaderStore.setState({
      activeDocumentId: "doc-1",
      openDocumentIds: ["doc-1"],
      currentPage: 1,
      totalPages: 5,
    });
  });

  it("attachmentsApi.uploadImageAttachment sends FormData with workspace_type & bearer token, and fetchAttachmentBlobUrl fetches protected bytes", async () => {
    const uploadedPayload: UploadedAttachmentItem = {
      id: "att-123",
      filename: "equation.png",
      mime_type: "image/png",
      size_bytes: 256,
      url: "/api/v1/attachments/att-123",
      text_summary: null,
    };

    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ data: uploadedPayload, meta: {} }), {
          status: 201,
          headers: { "Content-Type": "application/json" },
        })
      )
      .mockResolvedValueOnce(
        new Response(new Blob(["png-bytes"], { type: "image/png" }), {
          status: 200,
          headers: { "Content-Type": "image/png" },
        })
      );

    const file = makePngFile("equation.png");
    const result = await uploadImageAttachment(file, "reading");

    expect(result).toEqual(uploadedPayload);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [uploadUrl, uploadInit] = fetchMock.mock.calls[0];
    expect(String(uploadUrl)).toContain("/attachments:upload");
    expect(uploadInit?.method).toBe("POST");
    expect(uploadInit?.body).toBeInstanceOf(FormData);
    const formData = uploadInit?.body as FormData;
    expect(formData.get("workspace_type")).toBe("reading");
    expect((formData.get("file") as File)?.name).toBe("equation.png");
    const headers = new Headers(uploadInit?.headers);
    expect(headers.get("Authorization")).toBe("Bearer test-jwt-token");

    const blobUrl = await fetchAttachmentBlobUrl("/api/v1/attachments/att-123");
    expect(blobUrl).toBe("blob:mock-preview-1");
    expect(fetchMock).toHaveBeenCalledTimes(2);
    const [blobFetchUrl, blobInit] = fetchMock.mock.calls[1];
    expect(String(blobFetchUrl)).toContain("/api/v1/attachments/att-123");
    const blobHeaders = new Headers(blobInit?.headers);
    expect(blobHeaders.get("Authorization")).toBe("Bearer test-jwt-token");

    fetchMock.mockRestore();
  });

  it("UnifiedAssistantComposer stages images via picker/drop/paste, enforces limits, removes chips, and submits with images", () => {
    const onSend = vi.fn();
    render(
      <UnifiedAssistantComposer
        value=""
        onChange={vi.fn()}
        onSend={onSend}
      />
    );

    const attachBtn = screen.getByTestId("composer-plus-attach-btn");
    expect(attachBtn).toHaveAttribute("aria-label", "Attach image or formula");

    const fileInput = screen.getByTestId("composer-image-input") as HTMLInputElement;
    expect(fileInput).toHaveAttribute(
      "accept",
      expect.stringContaining("image/png")
    );

    const img1 = makePngFile("formula-1.png", 512);
    const img2 = new File([new Uint8Array([0xff, 0xd8, 0xff, 0xe0])], "chart.jpg", {
      type: "image/jpeg",
    });
    const tooLarge = makePngFile("huge.png", 11 * 1024 * 1024);

    fireEvent.change(fileInput, { target: { files: [img1, tooLarge] } });

    const stagedChips = screen.getAllByTestId("staged-image-chip");
    expect(stagedChips).toHaveLength(1);
    expect(stagedChips[0]).toHaveTextContent("formula-1.png");

    // Paste second image into textarea
    const textarea = screen.getByRole("textbox");
    fireEvent.paste(textarea, {
      clipboardData: {
        files: [img2],
        items: [],
      },
    });

    expect(screen.getAllByTestId("staged-image-chip")).toHaveLength(2);

    // Remove first image
    const removeButtons = screen.getAllByRole("button", { name: "Remove image" });
    fireEvent.click(removeButtons[0]);
    expect(screen.getAllByTestId("staged-image-chip")).toHaveLength(1);
    expect(screen.getByTestId("staged-image-chip")).toHaveTextContent("chart.jpg");

    // Can send even with empty text when image is staged
    const sendBtn = screen.getByTestId("send-msg-btn");
    expect(sendBtn).not.toBeDisabled();
    fireEvent.click(sendBtn);

    expect(onSend).toHaveBeenCalledWith(
      expect.any(String),
      expect.objectContaining({
        images: [img2],
      })
    );
    expect(screen.queryByTestId("staged-image-chip")).not.toBeInTheDocument();
  });

  it("DashboardChatInputBox supports both PDF files (staged-file-chip) and image attachments (staged-image-chip)", () => {
    const onSend = vi.fn();
    const onSendWithFiles = vi.fn();

    render(
      <DashboardChatInputBox
        inputText=""
        onChangeText={vi.fn()}
        onSend={onSend}
        onSendWithFiles={onSendWithFiles}
      />
    );

    // Attach image via unified + attachment file input
    const imageInput = screen.getByLabelText("Đính kèm bài báo PDF") as HTMLInputElement;
    expect(imageInput).toHaveAttribute("accept", expect.stringContaining("image/png"));
    const formulaImg = makePngFile("loss-curve.png");
    fireEvent.change(imageInput, { target: { files: [formulaImg] } });

    const stagedImgChip = screen.getByTestId("staged-image-chip");
    expect(stagedImgChip).toHaveTextContent("loss-curve.png");

    // Send without text -> calls onSend with fallback prompt & images
    const sendBtn = screen.getByRole("button", { name: /Gửi câu hỏi/i });
    expect(sendBtn).not.toBeDisabled();
    fireEvent.click(sendBtn);

    expect(onSend).toHaveBeenCalledWith(
      expect.any(String),
      expect.objectContaining({
        images: [formulaImg],
      })
    );
    expect(onSendWithFiles).not.toHaveBeenCalled();

    // Verify dropping a PDF still stages as staged-file-chip and invokes onSendWithFiles
    const pillContainer = screen.getByTestId("chat-input-pill-container");
    const pdfFile = new File(["%PDF-1.4"], "paper.pdf", { type: "application/pdf" });
    fireEvent.drop(pillContainer, { dataTransfer: { files: [pdfFile] } });
    expect(screen.getByTestId("staged-file-chip")).toHaveTextContent("paper.pdf");
  });

  it("AttachmentChipsBar bubble variant renders previewUrl directly and fetches protected blob URL for hydrated attachments", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(new Blob(["img"], { type: "image/png" }), {
        status: 200,
        headers: { "Content-Type": "image/png" },
      })
    );

    const hydratedAtt: UploadedAttachmentItem = {
      id: "att-hydrated-1",
      filename: "hydrated-formula.png",
      mime_type: "image/png",
      size_bytes: 1024,
      url: "/api/v1/attachments/att-hydrated-1",
      text_summary: "Scaled dot-product attention equation",
    };

    render(
      <div>
        <AttachmentChipsBar variant="bubble" attachments={[hydratedAtt]} />
        <UnifiedAssistantMessageList
          messages={[
            {
              id: "uml-user-1",
              role: "user",
              content: "Compare with preview",
              attachments: [
                {
                  id: "att-local-1",
                  filename: "local-preview.png",
                  mime_type: "image/png",
                  size_bytes: 512,
                  url: "/api/v1/attachments/att-local-1",
                  previewUrl: "blob:local-direct",
                  text_summary: "Local preview formula",
                },
              ],
            },
          ]}
        />
      </div>
    );

    const chips = screen.getAllByTestId("bubble-image-chip-0");
    const chip = chips[0];
    expect(chip).toHaveTextContent("hydrated-formula.png");
    expect(chip).toHaveAttribute("title", "Scaled dot-product attention equation");

    await waitFor(() => {
      const img = chip.querySelector("img");
      expect(img).toHaveAttribute("src", "blob:mock-preview-1");
    });

    expect(chips[1]).toHaveTextContent("local-preview.png");
    expect(chips[1].querySelector("img")).toHaveAttribute("src", "blob:local-direct");

    fetchMock.mockRestore();
  });

  it("useStreamingChat uploads reading images, sends attachment_ids in POST body, attaches preview to user bubble, and hydrates attachments_metadata", async () => {
    const uploaded: UploadedAttachmentItem = {
      id: "att-read-1",
      filename: "attn-eq.png",
      mime_type: "image/png",
      size_bytes: 256,
      url: "/api/v1/attachments/att-read-1",
      text_summary: null,
    };

    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify({ data: uploaded, meta: {} }), {
        status: 201,
        headers: { "Content-Type": "application/json" },
      })
    );

    const sseMock = vi.mocked(fetchEventSource);
    sseMock.mockImplementationOnce(async (_url, opts: any) => {
      opts.onmessage?.({
        event: "done",
        data: JSON.stringify({
          type: "done",
          turn_id: "turn-img-1",
          finish_reason: "stop",
          attachments_metadata: [
            {
              ...uploaded,
              text_summary: "Attention(Q,K,V) = softmax(QK^T/sqrt(d_k))V",
            },
          ],
        }),
      });
    });

    vi.spyOn(sessionsApi, "listSessionMessages").mockResolvedValueOnce({
      data: [
        {
          id: "turn-hydrated-1",
          session_id: "session-1",
          question: "What is this formula?",
          answer: "It is scaled dot-product attention.",
          citations: [],
          attachments_metadata: [
            {
              id: "att-hydrated-read",
              filename: "saved-eq.png",
              mime_type: "image/png",
              size_bytes: 512,
              url: "/api/v1/attachments/att-hydrated-read",
              text_summary: "Softmax attention",
            },
          ],
          created_at: "2026-11-23T00:00:00Z",
        },
      ],
      meta: { total: 1, page: 1, per_page: 50, total_pages: 1 },
      links: {},
    } as any);

    const { result } = renderHook(() =>
      useStreamingChat({ activeSessionId: "session-1" })
    );

    const imgFile = makePngFile("attn-eq.png");
    await act(async () => {
      await result.current.sendMessage("Explain this formula", {
        images: [imgFile],
      });
    });

    expect(sseMock).toHaveBeenCalledTimes(1);
    const sseOpts = sseMock.mock.calls[0][1] as any;
    const sentBody = JSON.parse(sseOpts.body);
    expect(sentBody.attachment_ids).toEqual(["att-read-1"]);

    const userMsg = result.current.messages.find((m) => m.role === "user");
    expect(userMsg?.attachments?.[0]).toMatchObject({
      id: "att-read-1",
      filename: "attn-eq.png",
      text_summary: "Attention(Q,K,V) = softmax(QK^T/sqrt(d_k))V",
    });

    await act(async () => {
      await result.current.loadExistingSession("session-1");
    });

    const hydratedUser = result.current.messages.find((m) => m.role === "user");
    expect(hydratedUser?.attachments_metadata?.[0]).toMatchObject({
      id: "att-hydrated-read",
      filename: "saved-eq.png",
    });

    fetchMock.mockRestore();
  });

  it("DashboardWorkspace renders user bubble image attachment chips", () => {
    vi.spyOn(documentHooks, "useDocumentsList").mockReturnValue({
      data: { data: [], meta: { total: 0, page: 1, per_page: 10, total_pages: 1 } },
      isLoading: false,
    } as any);
    vi.spyOn(documentHooks, "useDocumentDetail").mockReturnValue({
      data: undefined,
      isLoading: false,
    } as any);
    vi.spyOn(documentHooks, "useDocumentStatusQuery").mockReturnValue({
      data: undefined,
    } as any);
    vi.spyOn(documentHooks, "useDocumentStructure").mockReturnValue({
      data: undefined,
      isLoading: false,
    } as any);
    vi.spyOn(documentHooks, "useDocumentReferences").mockReturnValue({
      data: undefined,
      isLoading: false,
    } as any);
    vi.spyOn(documentHooks, "useDocumentSummary").mockReturnValue({
      data: undefined,
      isLoading: false,
    } as any);
    vi.spyOn(sessionHooks, "useSessionDetail").mockReturnValue({
      data: undefined,
    } as any);
    vi.spyOn(noteHooks, "useNotesList").mockReturnValue({
      data: [],
      isLoading: false,
    } as any);

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <DashboardWorkspace
            sessionId="session-ws-1"
            messages={[
              {
                id: "m-user-1",
                session_id: "session-ws-1",
                role: "user",
                content: "Explain this equation",
                created_at: "2026-11-23T00:00:00Z",
                attachments: [
                  {
                    id: "att-ws-1",
                    filename: "eq.png",
                    mime_type: "image/png",
                    size_bytes: 128,
                    url: "/api/v1/attachments/att-ws-1",
                    previewUrl: "blob:local-eq",
                    text_summary: "Transformer equation",
                  },
                ],
              },
            ]}
          />
        </MemoryRouter>
      </QueryClientProvider>
    );

    const bubbleChip = screen.getByTestId("bubble-image-chip-0");
    expect(bubbleChip).toHaveTextContent("eq.png");
    expect(bubbleChip.querySelector("img")).toHaveAttribute("src", "blob:local-eq");
  });

  it("/graph GraphAssistantPane uploads image with workspace_type='graph', passes attachment_ids, and renders bubble chip", async () => {
    const uploaded: UploadedAttachmentItem = {
      id: "att-graph-1",
      filename: "graph-diagram.png",
      mime_type: "image/png",
      size_bytes: 512,
      url: "/api/v1/attachments/att-graph-1",
      text_summary: null,
    };

    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify({ data: uploaded, meta: {} }), {
        status: 201,
        headers: { "Content-Type": "application/json" },
      })
    );

    vi.spyOn(libraryApi, "listGraphThreads").mockResolvedValue([]);
    const streamSpy = vi
      .spyOn(libraryApi, "streamGraphChat")
      .mockImplementation(async (_payload, callbacks) => {
        callbacks.onDelta?.("This diagram shows a residual block.");
        callbacks.onDone?.({
          message_id: "gm-asst-1",
          attachments_metadata: [
            { ...uploaded, text_summary: "ResNet skip connection diagram" },
          ],
        });
      });

    render(
      <QueryClientProvider client={queryClient}>
        <GraphAssistantPane isOpen={true} onToggleOpen={vi.fn()} />
      </QueryClientProvider>
    );

    const imageInput = screen.getByTestId("composer-image-input") as HTMLInputElement;
    fireEvent.change(imageInput, {
      target: { files: [makePngFile("graph-diagram.png")] },
    });

    expect(screen.getByTestId("staged-image-chip")).toHaveTextContent("graph-diagram.png");

    fireEvent.click(screen.getByTestId("send-msg-btn"));

    await waitFor(() => {
      expect(streamSpy).toHaveBeenCalledTimes(1);
    });

    expect(streamSpy.mock.calls[0][0].attachment_ids).toEqual(["att-graph-1"]);
    const bubbleChip = await screen.findByTestId("bubble-image-chip-0");
    expect(bubbleChip).toHaveTextContent("graph-diagram.png");

    fetchMock.mockRestore();
  });

  it("/writing WritingAssistantPane uploads image with workspace_type='writing', passes attachment_ids, and hydrates attachments_metadata", async () => {
    const mockDraft: Draft = {
      id: "draft-vision-1",
      user_id: "user-1",
      title: "Vision Draft",
      content: "\\section{Method}",
      format: "latex",
      version: 1,
      created_at: "2026-11-23T00:00:00Z",
      updated_at: "2026-11-23T00:00:00Z",
    };

    const uploaded: UploadedAttachmentItem = {
      id: "att-write-1",
      filename: "matrix-eq.png",
      mime_type: "image/png",
      size_bytes: 384,
      url: "/api/v1/attachments/att-write-1",
      text_summary: null,
    };

    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify({ data: uploaded, meta: {} }), {
        status: 201,
        headers: { "Content-Type": "application/json" },
      })
    );

    vi.spyOn(draftsApi, "listDraftThreads").mockResolvedValue([]);
    vi.spyOn(draftsApi, "listWorkspaceSkills").mockResolvedValue([]);
    const streamSpy = vi
      .spyOn(draftsApi, "streamCoauthorChat")
      .mockImplementation(async (_id, _prompt, callbacks) => {
        callbacks.onToken?.("Here is the LaTeX equation.");
        await callbacks.onComplete?.({
          message_id: "wm-asst-1",
          attachments_metadata: [
            { ...uploaded, text_summary: "Matrix multiplication equation" },
          ],
        });
      });

    act(() => {
      useWritingStore.getState().setDraft(mockDraft);
    });

    render(
      <QueryClientProvider client={queryClient}>
        <WritingAssistantPane />
      </QueryClientProvider>
    );

    const imageInput = screen.getByTestId("composer-image-input") as HTMLInputElement;
    fireEvent.change(imageInput, {
      target: { files: [makePngFile("matrix-eq.png")] },
    });

    fireEvent.click(screen.getByTestId("send-msg-btn"));

    await waitFor(() => {
      expect(streamSpy).toHaveBeenCalledTimes(1);
    });

    expect(streamSpy.mock.calls[0][2].attachment_ids).toEqual(["att-write-1"]);
    const bubbleChip = await screen.findByTestId("bubble-image-chip-0");
    expect(bubbleChip).toHaveTextContent("matrix-eq.png");

    fetchMock.mockRestore();
  });
});
