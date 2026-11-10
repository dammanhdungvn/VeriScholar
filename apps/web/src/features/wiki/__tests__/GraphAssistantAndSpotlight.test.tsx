import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeAll, beforeEach, afterEach } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import { WikiGraphWorkspaceView } from "../components/WikiGraphWorkspaceView";
import { GraphAssistantPane } from "../components/GraphAssistantPane";
import { libraryApi } from "@/features/library/api/libraryApi";
import { documentsApi } from "@/features/documents/api/documentsApi";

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

    vi.spyOn(libraryApi, "listWikiPages").mockResolvedValue([
      {
        id: "w-1",
        slug: "attention-mechanism",
        title: "Self-Attention Mechanism",
        page_type: "concept",
        markdown_content: "Chi tiết cơ chế Self-Attention...",
        yaml_metadata: {},
        wikilinks: ["transformer"],
        created_at: "2026-10-25T10:00:00Z",
        updated_at: "2026-10-25T10:00:00Z",
      },
    ]);

    vi.spyOn(libraryApi, "getWikiPage").mockResolvedValue({
      id: "w-1",
      slug: "attention-mechanism",
      title: "Self-Attention Mechanism",
      page_type: "concept",
      markdown_content: "Chi tiết cơ chế Self-Attention...",
      yaml_metadata: {},
      wikilinks: ["transformer"],
      created_at: "2026-10-25T10:00:00Z",
      updated_at: "2026-10-25T10:00:00Z",
    });

    vi.spyOn(libraryApi, "getResearchGaps").mockResolvedValue({
      total_papers_analyzed: 2,
      identified_limitations: [],
      unsolved_frontiers: [],
      recommended_directions: [],
      synthesized_matrix_markdown: "",
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders GraphAssistantPane in WikiGraphWorkspaceView with toggle button to expand/collapse", async () => {
    renderWithProviders(<WikiGraphWorkspaceView />);

    // Toggle button in header
    const assistantToggleBtn = screen.getByRole("button", { name: /AI Graph Assistant|Trợ lý AI Graph/i });
    expect(assistantToggleBtn).toBeInTheDocument();

    // Default: assistant pane is open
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

    // Verify reasoning content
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

    renderWithProviders(<WikiGraphWorkspaceView />);

    const input = screen.getByPlaceholderText(/How can I help you|Ask a follow-up|Ask about knowledge graph|Hỏi về đồ thị tri thức/i);
    fireEvent.change(input, { target: { value: "Spotlight doc 1 and doc 2" } });
    const submitBtn = screen.getByRole("button", { name: /Send prompt|Gửi yêu cầu/i });
    fireEvent.click(submitBtn);

    await waitFor(() => {
      const canvasEl = screen.getByTestId("knowledge-graph-canvas");
      expect(canvasEl).toHaveAttribute("data-spotlight-nodes", "doc-1,doc-2");
    });
  });

  it("displays floating pill [ Xem cụm liên quan trên đồ thị ] when switching to Wiki tab while spotlight is active, and clicking switches back to Graph tab", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input: any) => {
      const url = typeof input === "string" ? input : input.url;
      if (url.includes("/library/graph/chat:stream")) {
        return createSSEStreamResponse([
          {
            event: "graph_spotlight",
            data: {
              node_ids: ["doc-1", "doc-2"],
              edge_ids: [],
              path_order: [],
            },
          },
          { event: "done", data: { status: "completed" } },
        ]);
      }
      return new Response("Not found", { status: 404 });
    });

    renderWithProviders(<WikiGraphWorkspaceView />);

    // Send spotlight query
    const input = screen.getByPlaceholderText(/How can I help you|Ask a follow-up|Ask about knowledge graph|Hỏi về đồ thị tri thức/i);
    fireEvent.change(input, { target: { value: "Show cluster" } });
    fireEvent.click(screen.getByRole("button", { name: /Send prompt|Gửi yêu cầu/i }));

    await waitFor(() => {
      const canvasEl = screen.getByTestId("knowledge-graph-canvas");
      expect(canvasEl).toHaveAttribute("data-spotlight-nodes", "doc-1,doc-2");
    });

    // Switch to Wiki Graph tab
    const wikiTabBtn = screen.getByRole("button", { name: /Wiki Graph/i });
    fireEvent.click(wikiTabBtn);

    // Floating pill button should be visible with node count
    const pillBtn = await screen.findByRole("button", {
      name: /View subgraph in canvas \(2 nodes\)|Xem cụm liên quan trên đồ thị \(2 nút\)/i,
    });
    expect(pillBtn).toBeInTheDocument();

    // Clicking pill button switches back to Graph tab
    fireEvent.click(pillBtn);
    expect(screen.getByTestId("knowledge-graph-canvas")).toBeInTheDocument();
  });

  it("handles open_wiki event by navigating to wiki slug and sub-tab", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input: any) => {
      const url = typeof input === "string" ? input : input.url;
      if (url.includes("/library/graph/chat:stream")) {
        return createSSEStreamResponse([
          {
            event: "open_wiki",
            data: {
              slug: "attention-mechanism",
              heading_anchor: "scaled-dot-product",
            },
          },
          {
            event: "delta",
            data: { content: "Mở trang wiki về cơ chế Attention." },
          },
          { event: "done", data: { status: "completed" } },
        ]);
      }
      return new Response("Not found", { status: 404 });
    });

    renderWithProviders(<WikiGraphWorkspaceView />);

    const input = screen.getByPlaceholderText(/How can I help you|Ask a follow-up|Ask about knowledge graph|Hỏi về đồ thị tri thức/i);
    fireEvent.change(input, { target: { value: "Open attention wiki" } });
    fireEvent.click(screen.getByRole("button", { name: /Send prompt|Gửi yêu cầu/i }));

    // Auto navigate to wiki mode & active page
    await waitFor(() => {
      expect(screen.getAllByText("Self-Attention Mechanism").length).toBeGreaterThanOrEqual(1);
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

  it("renders floating FAB button when assistant is collapsed and clicking reopens it", async () => {
    renderWithProviders(<WikiGraphWorkspaceView />);

    // Collapse assistant via header button
    const assistantToggleBtn = screen.getByRole("button", { name: /AI Graph Assistant|Trợ lý AI Graph/i });
    fireEvent.click(assistantToggleBtn);
    expect(screen.queryByTestId("graph-assistant-pane")).not.toBeInTheDocument();

    // Floating FAB is visible with bottom-20 offset (preventing canvas zoom collision)
    const fabBtn = screen.getByTestId("graph-assistant-fab");
    expect(fabBtn).toBeInTheDocument();
    expect(fabBtn.className).toContain("bottom-20");

    // Clicking FAB reopens assistant
    fireEvent.click(fabBtn);
    expect(screen.getByTestId("graph-assistant-pane")).toBeInTheDocument();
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
    renderWithProviders(<WikiGraphWorkspaceView />);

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
});
