import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeAll, beforeEach, afterEach } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import { KnowledgeGraphWorkspaceView } from "../components/KnowledgeGraphWorkspaceView";
import { GraphAssistantPane } from "../components/GraphAssistantPane";
import { libraryApi } from "@/features/library/api/libraryApi";
import { foldersApi } from "@/features/library/api/foldersApi";
import { documentsApi } from "@/features/documents/api/documentsApi";
import { useKnowledgeGraphStore } from "../stores/useKnowledgeGraphStore";

beforeAll(() => {
  if (typeof window !== "undefined") {
    if (!window.PointerEvent) {
      window.PointerEvent = window.MouseEvent as any;
    }
    window.HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue({
      clearRect: vi.fn(),
      save: vi.fn(),
      restore: vi.fn(),
      scale: vi.fn(),
      translate: vi.fn(),
      beginPath: vi.fn(),
      arc: vi.fn(),
      fill: vi.fn(),
      stroke: vi.fn(),
      moveTo: vi.fn(),
      lineTo: vi.fn(),
      fillText: vi.fn(),
      fillRect: vi.fn(),
      setLineDash: vi.fn(),
      getLineDash: vi.fn().mockReturnValue([]),
      measureText: vi.fn().mockReturnValue({ width: 50 }),
      getBoundingClientRect: vi.fn().mockReturnValue({ width: 800, height: 600 }),
    }) as any;
  }
});

function renderWithProviders(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>{ui}</BrowserRouter>
    </QueryClientProvider>
  );
}

function createSSEStreamResponse(events: Array<{ event?: string; data: any }>) {
  const text = events
    .map((e) =>
      e.event
        ? `event: ${e.event}\ndata: ${JSON.stringify(e.data)}\n\n`
        : `data: ${JSON.stringify(e.data)}\n\n`
    )
    .join("");
  const encoder = new TextEncoder();
  const stream = new ReadableStream({
    start(controller) {
      controller.enqueue(encoder.encode(text));
      controller.close();
    },
  });
  return new Response(stream, {
    status: 200,
    headers: { "Content-Type": "text/event-stream" },
  });
}

describe("GraphAssistantPane & Spotlight Integration", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useKnowledgeGraphStore.getState().reset();
    vi.spyOn(libraryApi, "listGraphThreads").mockResolvedValue([]);

    vi.spyOn(libraryApi, "getLibraryGraph").mockResolvedValue({
      nodes: [
        {
          id: "doc-1",
          label: "Attention Is All You Need",
          type: "Paper",
          degree: 3,
          group: "paper",
          citation_count: 10,
        },
        {
          id: "doc-2",
          label: "BERT: Pre-training",
          type: "Paper",
          degree: 2,
          group: "paper",
          citation_count: 5,
        },
      ],
      edges: [
        {
          source: "doc-1",
          target: "doc-2",
          relation: "cites",
          label: "cites",
          weight: 1.0,
        },
      ],
      communities: [],
      total_nodes: 2,
      total_edges: 1,
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders GraphAssistantPane in WikiGraphWorkspaceView with toggle button to expand/collapse", async () => {
    renderWithProviders(<KnowledgeGraphWorkspaceView />);

    // Toggle button in header
    const assistantToggleBtn = screen.getByTestId("assistant-toggle-btn");
    expect(assistantToggleBtn).toBeInTheDocument();

    // Default: assistant pane is closed, floating fab is removed
    expect(screen.queryByTestId("graph-assistant-pane")).not.toBeInTheDocument();
    expect(screen.queryByTestId("graph-assistant-fab")).not.toBeInTheDocument();

    // Click to expand
    fireEvent.click(assistantToggleBtn);
    expect(screen.getByTestId("graph-assistant-pane")).toBeInTheDocument();

    // Resize handle is present in container
    expect(screen.getByTestId("assistant-resize-handle")).toBeInTheDocument();

    // Click to collapse
    fireEvent.click(assistantToggleBtn);
    expect(screen.queryByTestId("graph-assistant-pane")).not.toBeInTheDocument();

    // Click to reopen
    fireEvent.click(assistantToggleBtn);
    expect(screen.getByTestId("graph-assistant-pane")).toBeInTheDocument();
  });

  it("submits user prompt to /api/v1/library/graph/chat:stream and handles streaming events", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input: any) => {
      const url = typeof input === "string" ? input : input.url;
      if (url.includes("/library/graph/chat:stream")) {
        return createSSEStreamResponse([
          { event: "reasoning", data: { content: "Đang phân tích cấu trúc đồ thị..." } },
          {
            event: "tool_call",
            data: { name: "search_knowledge_graph", arguments: { query: "attention" } },
          },
          {
            event: "observation",
            data: { name: "search_knowledge_graph", result: { status: "success" } },
          },
          {
            event: "delta",
            data: { content: "Kiến trúc Transformer bắt nguồn từ cơ chế Attention..." },
          },
          { event: "done", data: { status: "completed" } },
        ]);
      }
      return new Response("Not found", { status: 404 });
    });

    renderWithProviders(
      <GraphAssistantPane isOpen={true} onToggleOpen={vi.fn()} />
    );

    const input = screen.getByPlaceholderText(/How can I help you|Ask a follow-up|Ask about knowledge graph|Hỏi về đồ thị tri thức/i);
    fireEvent.change(input, {
      target: { value: "Phân tích xu hướng phát triển từ Attention đến Transformer" },
    });

    const submitBtn = screen.getByRole("button", { name: /Send prompt|Gửi yêu cầu/i });
    fireEvent.click(submitBtn);

    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.stringContaining("/library/graph/chat:stream"),
        expect.objectContaining({
          method: "POST",
        })
      );
    });

    // Verify reasoning content (expand collapsed thinking block)
    const reasoningToggle = await screen.findByTestId("reasoning-toggle");
    fireEvent.click(reasoningToggle);
    await waitFor(() => {
      expect(screen.getByText(/Đang phân tích cấu trúc đồ thị.../i)).toBeInTheDocument();
    });

    // Verify tool badge
    expect(screen.getByText(/Knowledge Graph Search|Tìm kiếm đồ thị tri thức/i)).toBeInTheDocument();

    // Verify streamed delta text
    await waitFor(() => {
      expect(
        screen.getByText(/Kiến trúc Transformer bắt nguồn từ cơ chế Attention.../i)
      ).toBeInTheDocument();
    });
  });

  it("updates canvas spotlightNodeIds when graph_spotlight event is received", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input: any) => {
      const url = typeof input === "string" ? input : input.url;
      if (url.includes("/library/graph/chat:stream")) {
        return createSSEStreamResponse([
          {
            event: "graph_spotlight",
            data: {
              node_ids: ["doc-1", "doc-2"],
              edge_ids: ["e-1"],
              path_order: ["doc-1", "doc-2"],
            },
          },
          {
            event: "delta",
            data: { content: "Đã làm nổi bật 2 bài báo trên đồ thị." },
          },
          { event: "done", data: { status: "completed" } },
        ]);
      }
      return new Response("Not found", { status: 404 });
    });

    renderWithProviders(<KnowledgeGraphWorkspaceView />);

    // Open assistant first
    fireEvent.click(screen.getByTestId("assistant-toggle-btn"));

    const input = screen.getByPlaceholderText(/How can I help you|Ask a follow-up|Ask about knowledge graph|Hỏi về đồ thị tri thức/i);
    fireEvent.change(input, { target: { value: "Spotlight doc 1 and doc 2" } });
    const submitBtn = screen.getByRole("button", { name: /Send prompt|Gửi yêu cầu/i });
    fireEvent.click(submitBtn);

    await waitFor(() => {
      const canvasEl = screen.getByTestId("knowledge-graph-canvas");
      expect(canvasEl).toHaveAttribute("data-spotlight-nodes", "doc-1,doc-2");
    });
  });

  it("renders ArXiv paper candidate card with import action", async () => {
    const ingestSpy = vi
      .spyOn(documentsApi, "ingestDocument" as any)
      .mockResolvedValue({ id: "doc-new", title: "Attention Is All You Need" } as any);

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input: any) => {
      const url = typeof input === "string" ? input : input.url;
      if (url.includes("/library/graph/chat:stream")) {
        return createSSEStreamResponse([
          {
            event: "observation",
            data: {
              name: "search_academic_web_arxiv",
              result: {
                papers: [
                  {
                    title: "Attention Is All You Need",
                    authors: ["Ashish Vaswani", "Noam Shazeer"],
                    publication_year: 2017,
                    arxiv_id: "1706.03762",
                    pdf_url: "https://arxiv.org/pdf/1706.03762.pdf",
                  },
                ],
              },
            },
          },
          { event: "done", data: { status: "completed" } },
        ]);
      }
      return new Response("Not found", { status: 404 });
    });

    renderWithProviders(
      <GraphAssistantPane isOpen={true} onToggleOpen={vi.fn()} />
    );

    const input = screen.getByPlaceholderText(/How can I help you|Ask a follow-up|Ask about knowledge graph|Hỏi về đồ thị tri thức/i);
    fireEvent.change(input, { target: { value: "Tìm bài báo Transformer trên arXiv" } });
    fireEvent.click(screen.getByRole("button", { name: /Send prompt|Gửi yêu cầu/i }));

    // Paper card displayed
    const paperCard = await screen.findByText("Attention Is All You Need");
    expect(paperCard).toBeInTheDocument();
    expect(screen.getByText(/1706.03762/i)).toBeInTheDocument();

    // Import action button
    const importBtn = screen.getByRole("button", {
      name: /Import to Library & Graph|Nhập vào Thư viện & Graph/i,
    });
    expect(importBtn).toBeInTheDocument();

    fireEvent.click(importBtn);

    await waitFor(() => {
      expect(ingestSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          title: "Attention Is All You Need",
          arxiv_id: "1706.03762",
        })
      );
    });

    // Check updated button status
    await waitFor(() => {
      expect(screen.getByText(/Imported|Đã nhập/i)).toBeInTheDocument();
    });
  });

  it("renders ModelSelectorPopover and ReasoningPopover in GraphAssistantPane header", async () => {
    renderWithProviders(<GraphAssistantPane isOpen={true} onToggleOpen={vi.fn()} />);

    // Model trigger button
    const modelBtn = screen.getByTestId("model-selector-btn");
    expect(modelBtn).toBeInTheDocument();
    expect(screen.getByTestId("model-selector-label")).toHaveTextContent("GPT-6 Luna");

    // Click to open popover
    fireEvent.click(modelBtn);
    expect(screen.getByTestId("model-selector-popover")).toBeInTheDocument();
    expect(screen.getByText("GPT-6.1 Terra")).toBeInTheDocument();
    expect(screen.getByText("GPT-6.1 Sol")).toBeInTheDocument();
    expect(screen.getByText("GPT-6 Astra")).toBeInTheDocument();

    // Select GPT-6.1 Terra
    fireEvent.click(screen.getByText("GPT-6.1 Terra"));
    expect(screen.getByTestId("model-selector-label")).toHaveTextContent("GPT-6.1 Terra");

    // Reasoning trigger button
    const reasoningBtn = screen.getByTestId("toggle-reasoning-btn");
    expect(reasoningBtn).toBeInTheDocument();
    fireEvent.click(reasoningBtn);
    expect(screen.getByTestId("reasoning-popover")).toBeInTheDocument();
  });

  it("does not render floating FAB button and opens/collapses assistant via header toggle button", async () => {
    renderWithProviders(<KnowledgeGraphWorkspaceView />);

    // Default: assistant is collapsed on load, floating FAB is absent
    expect(screen.queryByTestId("graph-assistant-fab")).not.toBeInTheDocument();

    // Header toggle button opens assistant
    const assistantToggleBtn = screen.getByTestId("assistant-toggle-btn");
    fireEvent.click(assistantToggleBtn);
    expect(screen.getByTestId("graph-assistant-pane")).toBeInTheDocument();
    expect(screen.queryByTestId("graph-assistant-fab")).not.toBeInTheDocument();

    // Clicking header toggle button collapses assistant; FAB remains absent
    fireEvent.click(assistantToggleBtn);
    expect(screen.queryByTestId("graph-assistant-pane")).not.toBeInTheDocument();
    expect(screen.queryByTestId("graph-assistant-fab")).not.toBeInTheDocument();
  });

  it("starts in clean Standby Mode without pre-creating sessions or loading stale cache", async () => {
    const createThreadSpy = vi.spyOn(libraryApi, "createGraphThread");

    renderWithProviders(
      <GraphAssistantPane isOpen={true} onToggleOpen={vi.fn()} folderId="folder-test-123" />
    );

    // Standby mode shows empty hints
    expect(await screen.findByTestId("chat-empty-state")).toBeInTheDocument();
    expect(createThreadSpy).not.toHaveBeenCalled();
  });

  it("allows resizing the assistant drawer via pointer drag handle", async () => {
    Object.defineProperty(window, "innerWidth", { writable: true, configurable: true, value: 1200 });
    renderWithProviders(<KnowledgeGraphWorkspaceView />);

    // Open assistant first
    fireEvent.click(screen.getByTestId("assistant-toggle-btn"));

    const container = screen.getByTestId("graph-assistant-container");
    expect(container).toHaveStyle({ width: "380px" });

    const handle = screen.getByTestId("assistant-resize-handle");
    fireEvent.pointerDown(handle);

    await waitFor(() => {
      fireEvent.pointerMove(window, {
        clientX: 700, // 1200 - 700 = 500px width
      });
      expect(container).toHaveStyle({ width: "500px" });
    });

    fireEvent.pointerUp(window);
  });

  it("preserves streamed messages when SSE emits event: thread before delta in KnowledgeGraphWorkspaceView", async () => {
    vi.spyOn(libraryApi, "listGraphThreadMessages").mockResolvedValue([]);
    vi.spyOn(foldersApi, "listFolders").mockResolvedValue([]);
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/library/graph/chat:stream")) {
        return createSSEStreamResponse([
          { event: "thread", data: { thread_id: "new-graph-thread-777", title: "New Graph Chat" } },
          { event: "delta", data: { content: "Đây là phân tích mạng trích dẫn từ Graph Agent." } },
          { event: "done", data: { finish_reason: "stop" } },
        ]);
      }
      return new Response(JSON.stringify({ success: true, data: [] }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });

    renderWithProviders(<KnowledgeGraphWorkspaceView />);
    fireEvent.click(screen.getByTestId("assistant-toggle-btn"));

    const input = await screen.findByPlaceholderText(/How can I help you|Ask a follow-up|Ask about knowledge graph|Hỏi về đồ thị tri thức/i);
    fireEvent.change(input, { target: { value: "Phân tích graph Transformer" } });
    fireEvent.click(screen.getByTestId("send-msg-btn"));

    expect(await screen.findByText("Phân tích graph Transformer")).toBeInTheDocument();
    expect(
      await screen.findByText(/Đây là phân tích mạng trích dẫn từ Graph Agent/i)
    ).toBeInTheDocument();
    expect(libraryApi.listGraphThreadMessages).not.toHaveBeenCalled();
  });

  it("renders Thought for Xs and Worked for Xs execution timeline from SSE reasoning_done and timeline_item events", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input: any) => {
      const url = typeof input === "string" ? input : input.url;
      if (url.includes("/library/graph/chat:stream")) {
        return createSSEStreamResponse([
          { event: "reasoning", data: { content: "Checking citation hops in graph..." } },
          { event: "reasoning_done", data: { duration_seconds: 5, step_index: 0 } },
          {
            event: "timeline_item",
            data: {
              id: "step-1",
              seq: 1,
              group: "explore",
              kind: "search",
              status: "done",
              title: "Searched knowledge graph",
              matches_count: 4,
            },
          },
          { event: "delta", data: { content: "Found 4 related papers." } },
          {
            event: "done",
            data: {
              status: "completed",
              thought_duration_seconds: 5,
              worked_seconds: 9,
            },
          },
        ]);
      }
      return new Response("Not found", { status: 404 });
    });

    renderWithProviders(<GraphAssistantPane isOpen={true} onToggleOpen={vi.fn()} />);

    const pane = screen.getByTestId("graph-assistant-pane");
    expect(pane.className).toContain("min-h-0");
    expect(pane.className).toContain("overflow-hidden");

    const input = screen.getByPlaceholderText(/How can I help you|Ask a follow-up/i);
    fireEvent.change(input, { target: { value: "Trace graph citations" } });
    fireEvent.click(screen.getByRole("button", { name: /Send prompt|Gửi yêu cầu/i }));

    const traceToggle = await screen.findByRole("button", { name: /Thought for 9s/i });
    expect(traceToggle).toBeInTheDocument();
    fireEvent.click(traceToggle);
    expect(screen.getByText("knowledge graph")).toBeInTheDocument();
    expect(screen.getByText("Checking citation hops in graph...")).toBeInTheDocument();
    expect(await screen.findByText("Found 4 related papers.")).toBeInTheDocument();
    expect(screen.queryByTestId("typing-wave")).not.toBeInTheDocument();
  });

  it("finalizes streaming state and shows error when SSE stream drops unexpectedly without done event", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input: any) => {
      const url = typeof input === "string" ? input : input.url;
      if (url.includes("/library/graph/chat:stream")) {
        return createSSEStreamResponse([
          { event: "reasoning", data: { content: "Starting analysis..." } },
        ]);
      }
      return new Response("Not found", { status: 404 });
    });

    renderWithProviders(<GraphAssistantPane isOpen={true} onToggleOpen={vi.fn()} />);

    const input = screen.getByPlaceholderText(/How can I help you|Ask a follow-up/i);
    fireEvent.change(input, { target: { value: "Drop stream test" } });
    fireEvent.click(screen.getByRole("button", { name: /Send prompt|Gửi yêu cầu/i }));

    expect(
      await screen.findByText(/Kết nối trợ lý bị gián đoạn trước khi hoàn tất/i)
    ).toBeInTheDocument();
    expect(screen.queryByTestId("typing-wave")).not.toBeInTheDocument();
    // Send button should be back to idle (not stop generation button)
    expect(screen.getByRole("button", { name: /Send prompt|Gửi yêu cầu/i })).toBeInTheDocument();
  });

  it("projects non-Paper graph_spotlight entity IDs onto connected visible Paper nodes instead of dimming canvas", async () => {
    window.history.replaceState({}, "", "/");
    vi.spyOn(libraryApi, "getLibraryGraph").mockResolvedValue({
      nodes: [
        {
          id: "paper_hu_2021",
          label: "LoRA: Low-Rank Adaptation of Large Language Models",
          type: "Paper",
          degree: 2,
          group: "paper",
          citation_count: 15,
          metadata: { paper_id: "doc-hu-2021", document_id: "doc-hu-2021" },
        },
        {
          id: "paper_dettmers_2023",
          label: "QLoRA: Efficient Finetuning of Quantized LLMs",
          type: "Paper",
          degree: 1,
          group: "paper",
          citation_count: 9,
          metadata: { paper_id: "doc-dettmers-2023", document_id: "doc-dettmers-2023" },
        },
        {
          id: "node_lora",
          label: "LoRA",
          type: "Method",
          degree: 2,
          group: "method",
          metadata: { document_id: "doc-hu-2021" },
        },
      ],
      edges: [
        {
          source: "paper_hu_2021",
          target: "node_lora",
          relation: "PROPOSES",
          label: "proposes",
          weight: 1.0,
        },
        {
          source: "paper_dettmers_2023",
          target: "paper_hu_2021",
          relation: "EXTENDS",
          label: "extends",
          weight: 1.0,
        },
      ],
      communities: [],
      total_nodes: 3,
      total_edges: 2,
    });

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input: any) => {
      const url = typeof input === "string" ? input : input.url;
      if (url.includes("/library/graph/chat:stream")) {
        return createSSEStreamResponse([
          {
            event: "graph_spotlight",
            data: {
              node_ids: ["node_lora"],
              edge_ids: [],
              path_order: ["node_lora"],
            },
          },
          {
            event: "delta",
            data: { content: "Highlighted LoRA paper." },
          },
          { event: "done", data: { status: "completed" } },
        ]);
      }
      return new Response("Not found", { status: 404 });
    });

    renderWithProviders(<KnowledgeGraphWorkspaceView />);

    fireEvent.click(screen.getByTestId("assistant-toggle-btn"));
    const input = screen.getByPlaceholderText(/How can I help you|Ask a follow-up|Ask about knowledge graph|Hỏi về đồ thị tri thức/i);
    fireEvent.change(input, { target: { value: "Highlight LoRA" } });
    fireEvent.click(screen.getByRole("button", { name: /Send prompt|Gửi yêu cầu/i }));

    await waitFor(() => {
      const canvasEl = screen.getByTestId("knowledge-graph-canvas");
      expect(canvasEl).toHaveAttribute("data-spotlight-nodes", "paper_hu_2021");
    });
  });

  it("resolveCanvasSpotlight maps document_id, non-Paper entities, pathOrder, and auto-includes visible edges", async () => {
    const mod = await import("../components/KnowledgeGraphWorkspaceView");
    const resolveCanvasSpotlight = (mod as any).resolveCanvasSpotlight;
    expect(typeof resolveCanvasSpotlight).toBe("function");

    const rawNodes = [
      {
        id: "paper_hu_2021",
        label: "LoRA Paper",
        type: "Paper",
        degree: 2,
        group: "paper",
        metadata: { paper_id: "doc-hu", document_id: "doc-hu" },
      },
      {
        id: "paper_dettmers_2023",
        label: "QLoRA Paper",
        type: "Paper",
        degree: 1,
        group: "paper",
        metadata: { paper_id: "doc-qlora", document_id: "doc-qlora" },
      },
      {
        id: "node_lora",
        label: "LoRA",
        type: "Method",
        degree: 1,
        group: "method",
        metadata: { document_id: "doc-hu" },
      },
    ];
    const rawEdges = [
      {
        id: "e-lora",
        source: "paper_hu_2021",
        target: "node_lora",
        relation: "PROPOSES",
        label: "proposes",
        weight: 1,
      },
      {
        id: "e-extends",
        source: "paper_dettmers_2023",
        target: "paper_hu_2021",
        relation: "EXTENDS",
        label: "extends",
        weight: 1,
      },
    ];

    const resolved = resolveCanvasSpotlight(
      {
        node_ids: ["node_lora", "doc-qlora"],
        edge_ids: [],
        path_order: ["node_lora", "doc-qlora"],
      },
      rawNodes,
      rawEdges
    );

    expect(resolved.nodeIds).toEqual(["paper_hu_2021", "paper_dettmers_2023"]);
    expect(resolved.pathOrder).toEqual(["paper_hu_2021", "paper_dettmers_2023"]);
    expect(resolved.edgeIds).toContain("e-extends");
  });
});
