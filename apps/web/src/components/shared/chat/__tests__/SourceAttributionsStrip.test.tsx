import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import {
  SourceAttributionsStrip,
  type SourceAttributionItem,
} from "../SourceAttributionsStrip";
import { GraphAssistantPane } from "@/features/graph/components/GraphAssistantPane";
import { WritingAssistantPane } from "@/features/writing/components/WritingAssistantPane";
import { libraryApi } from "@/features/library/api/libraryApi";
import { draftsApi } from "@/features/writing/api/draftsApi";
import { documentsApi } from "@/features/documents/api/documentsApi";
import { useKnowledgeGraphStore } from "@/features/graph/stores/useKnowledgeGraphStore";
import { useWritingStore } from "@/features/writing/stores/useWritingStore";
import {
  buildCiteKeyFromPaper,
  buildBibtexEntryFromPaper,
  upsertBibtexEntry,
} from "@/features/writing/lib/bibtexUtils";

function renderWithProviders(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });
  return {
    queryClient,
    ...render(
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>{ui}</BrowserRouter>
      </QueryClientProvider>
    ),
  };
}

const LIBRARY_ITEM: SourceAttributionItem = {
  id: "graph:node-vaswani",
  source_type: "library_graph",
  title: "Attention Is All You Need",
  year: 2017,
  document_id: "doc-vaswani",
  node_id: "node-vaswani",
  snippet: "The dominant sequence transduction models are based on complex recurrent or convolutional neural networks.",
  score: 0.94,
  bibtex_key: "vaswani2017attention",
  bibtex_entry:
    "@article{vaswani2017attention, author={Ashish Vaswani and Noam Shazeer}, title={Attention Is All You Need}, year={2017}}",
};

const ARXIV_ITEM: SourceAttributionItem = {
  id: "arxiv:2401.12345",
  source_type: "arxiv_live",
  title: "FlashAttention-3: Fast and Accurate Attention with Asynchrony",
  year: 2024,
  arxiv_id: "2401.12345",
  snippet: "We develop techniques to speed up attention on Hopper GPUs via warp-specialization and FP8.",
  score: 0.88,
  bibtex_key: "shah2024flashattention3",
  bibtex_entry:
    "@article{shah2024flashattention3, author={Jay Shah}, title={FlashAttention-3}, year={2024}, eprint={2401.12345}, archivePrefix={arXiv}}",
};

describe("SourceAttributionsStrip", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useKnowledgeGraphStore.getState().reset();
    useWritingStore.getState().reset();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("test_renders_collapsible_sources_count_and_expands_chips", () => {
    render(
      <SourceAttributionsStrip
        attributions={[LIBRARY_ITEM, ARXIV_ITEM]}
        workspace="graph"
      />
    );

    const strip = screen.getByTestId("sources-attributions-strip");
    const toggle = screen.getByRole("button", { name: /Sources \(2\)/i });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("Attention Is All You Need")).not.toBeInTheDocument();

    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("Attention Is All You Need")).toBeInTheDocument();
    expect(
      screen.getByText("FlashAttention-3: Fast and Accurate Attention with Asynchrony")
    ).toBeInTheDocument();
    expect(screen.getByText("Library")).toBeInTheDocument();
    expect(screen.getByText("ArXiv Live")).toBeInTheDocument();

    // UI chrome must not use font-mono
    expect(strip.className).not.toMatch(/\bfont-mono\b/);
    expect(strip.querySelector(".font-mono")).toBeNull();
  });

  it("test_graph_workspace_clicking_library_chip_triggers_spotlight", () => {
    const onSelectLibrarySource = vi.fn();

    render(
      <SourceAttributionsStrip
        attributions={[LIBRARY_ITEM, ARXIV_ITEM]}
        workspace="graph"
        onSelectLibrarySource={onSelectLibrarySource}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: /Sources \(2\)/i }));
    const libraryChip = screen.getByRole("button", {
      name: /Attention Is All You Need/i,
    });
    fireEvent.click(libraryChip);

    expect(onSelectLibrarySource).toHaveBeenCalledTimes(1);
    expect(onSelectLibrarySource).toHaveBeenCalledWith(LIBRARY_ITEM);
  });

  it("test_arxiv_live_chip_supports_save_to_library_and_insert_bibtex", () => {
    const onSaveArxivSource = vi.fn();
    const onInsertBibtexSource = vi.fn();

    render(
      <SourceAttributionsStrip
        attributions={[ARXIV_ITEM]}
        workspace="writing"
        onSaveArxivSource={onSaveArxivSource}
        onInsertBibtexSource={onInsertBibtexSource}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: /Sources \(1\)/i }));

    const saveBtn = screen.getByRole("button", { name: /Save to Library/i });
    const insertBtn = screen.getByRole("button", { name: /Insert BibTeX/i });

    fireEvent.click(saveBtn);
    expect(onSaveArxivSource).toHaveBeenCalledTimes(1);
    expect(onSaveArxivSource).toHaveBeenCalledWith(ARXIV_ITEM);

    fireEvent.click(insertBtn);
    expect(onInsertBibtexSource).toHaveBeenCalledTimes(1);
    expect(onInsertBibtexSource).toHaveBeenCalledWith(ARXIV_ITEM);
  });

  it("builds deterministic cite keys and upserts BibTeX entries idempotently", () => {
    const key = buildCiteKeyFromPaper({
      id: "doc-1",
      title: "Attention Is All You Need",
      authors: ["Ashish Vaswani", "Noam Shazeer"],
      publication_year: 2017,
    });
    expect(key).toBe("vaswani2017attention");

    const entry = buildBibtexEntryFromPaper(
      {
        id: "doc-1",
        title: "Attention Is All You Need",
        authors: ["Ashish Vaswani", "Noam Shazeer"],
        publication_year: 2017,
      },
      key
    );
    expect(entry).toContain("@article{vaswani2017attention,");

    const first = upsertBibtexEntry("", key, entry);
    expect(first.inserted).toBe(true);
    expect(first.bibContent).toContain("@article{vaswani2017attention,");

    const second = upsertBibtexEntry(first.bibContent, key, entry);
    expect(second.inserted).toBe(false);
    expect(second.bibContent).toBe(first.bibContent);
  });

  it("test_graph_and_writing_assistant_panes_hydrate_source_attributions_from_done_and_history", async () => {
    // 1. GraphAssistantPane: history hydration + spotlight + Save to Library
    vi.spyOn(libraryApi, "listGraphThreads").mockResolvedValue([]);
    vi.spyOn(libraryApi, "listGraphThreadMessages").mockResolvedValue([
      {
        id: "graph-hist-1",
        thread_id: "thread-hist-graph",
        role: "assistant",
        content: "Grounded historical graph synthesis.",
        source_attributions: [LIBRARY_ITEM],
        created_at: "2026-11-23T09:00:00Z",
      },
    ]);
    const onSpotlight = vi.fn();

    const { unmount: unmountGraphHistory } = renderWithProviders(
      <GraphAssistantPane
        isOpen={true}
        onToggleOpen={vi.fn()}
        threadId="thread-hist-graph"
        onSpotlight={onSpotlight}
      />
    );

    const histSourcesToggle = await screen.findByRole("button", {
      name: /Sources \(1\)/i,
    });
    fireEvent.click(histSourcesToggle);
    fireEvent.click(screen.getByRole("button", { name: /Attention Is All You Need/i }));
    expect(onSpotlight).toHaveBeenCalledWith({
      node_ids: ["node-vaswani"],
      edge_ids: [],
    });
    unmountGraphHistory();

    // 2. GraphAssistantPane: SSE onDone with source_attributions + Save to Library
    const ingestSpy = vi
      .spyOn(documentsApi, "ingestDocument")
      .mockResolvedValue({ id: "doc-saved-1" });
    vi.spyOn(libraryApi, "streamGraphChat").mockImplementation(
      async (_payload, callbacks) => {
        callbacks.onThreadCreated?.({
          thread_id: "graph-live-1",
          title: "ArXiv Fallback",
        });
        callbacks.onDelta?.("No matching papers found — searching ArXiv Live.");
        callbacks.onDone?.({
          status: "completed",
          message_id: "graph-msg-live-1",
          source_attributions: [ARXIV_ITEM],
        });
      }
    );

    const { unmount: unmountGraphLive, queryClient: graphLiveQueryClient } = renderWithProviders(
      <GraphAssistantPane isOpen={true} onToggleOpen={vi.fn()} folderId="folder-1" />
    );
    const graphInvalidateSpy = vi.spyOn(graphLiveQueryClient, "invalidateQueries");

    fireEvent.change(screen.getByRole("textbox"), {
      target: { value: "Search FlashAttention-3" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Send prompt/i }));

    const liveGraphToggle = await screen.findByRole("button", {
      name: /Sources \(1\)/i,
    });
    fireEvent.click(liveGraphToggle);
    expect(screen.getByText("ArXiv Live")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Save to Library/i }));
    await waitFor(() => {
      expect(ingestSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          title: ARXIV_ITEM.title,
          arxiv_id: "2401.12345",
          folder_id: "folder-1",
          is_persistent: true,
        })
      );
    });
    await waitFor(() => {
      expect(graphInvalidateSpy).toHaveBeenCalledWith({ queryKey: ["documents"] });
      expect(graphInvalidateSpy).toHaveBeenCalledWith({ queryKey: ["library", "graph"] });
      expect(graphInvalidateSpy).toHaveBeenCalledWith({ queryKey: ["folders"] });
    });
    expect(await screen.findByRole("button", { name: /Saved/i })).toBeDisabled();
    unmountGraphLive();

    // 3. WritingAssistantPane: history hydration + SSE onComplete + Insert BibTeX + Save to Library
    useWritingStore.setState({
      activeDraftId: "draft-writing-1",
      activeFile: "main.tex",
      editorContent: "\\documentclass{article}\\begin{document}\nIntro.\n\\end{document}",
      editorBibContent: "",
      fileContents: {
        "main.tex": "\\documentclass{article}\\begin{document}\nIntro.\n\\end{document}",
        "references.bib": "",
      },
      selectionRange: { start: 44, end: 44 },
    });

    vi.spyOn(draftsApi, "listDraftThreads").mockResolvedValue([]);
    vi.spyOn(draftsApi, "listWorkspaceSkills").mockResolvedValue([]);
    vi.spyOn(draftsApi, "updateDraft").mockResolvedValue({
      id: "draft-writing-1",
      user_id: "u-1",
      title: "Draft",
      content: useWritingStore.getState().editorContent,
      bib_content: useWritingStore.getState().editorBibContent,
      format: "latex",
      version: 2,
      created_at: "2026-11-23T09:00:00Z",
      updated_at: "2026-11-23T09:00:00Z",
    });
    vi.spyOn(draftsApi, "listThreadMessages").mockResolvedValue([
      {
        id: "writing-hist-1",
        thread_id: "thread-hist-writing",
        role: "assistant",
        content: "Hydrated writing synthesis.",
        source_attributions: [LIBRARY_ITEM],
        created_at: "2026-11-23T09:05:00Z",
      },
    ]);

    const { unmount: unmountWritingHistory } = renderWithProviders(
      <WritingAssistantPane threadId="thread-hist-writing" />
    );

    const writingHistToggle = await screen.findByRole("button", {
      name: /Sources \(1\)/i,
    });
    expect(writingHistToggle).toBeInTheDocument();
    fireEvent.click(writingHistToggle);
    fireEvent.click(screen.getByRole("button", { name: /Attention Is All You Need/i }));
    expect(useWritingStore.getState().fileContents["main.tex"]).toContain(
      "\\cite{vaswani2017attention}"
    );
    expect(useWritingStore.getState().fileContents["references.bib"]).toContain(
      "@article{vaswani2017attention,"
    );
    unmountWritingHistory();

    const writingArxivWithAuthors: SourceAttributionItem = {
      ...ARXIV_ITEM,
      authors: ["Jay Shah", "Tri Dao"],
    };

    vi.spyOn(draftsApi, "streamCoauthorChat").mockImplementation(
      async (_id, _prompt, callbacks) => {
        callbacks.onThreadCreated?.({
          thread_id: "writing-live-1",
          title: "FlashAttention Draft",
        });
        callbacks.onToken?.("Drafted section grounded on ArXiv Live.");
        callbacks.onComplete?.({
          message_id: "writing-msg-live-1",
          final_answer: "Drafted section grounded on ArXiv Live.",
          source_attributions: [writingArxivWithAuthors],
        });
      }
    );

    const { queryClient: writingLiveQueryClient } = renderWithProviders(<WritingAssistantPane />);
    const writingInvalidateSpy = vi.spyOn(writingLiveQueryClient, "invalidateQueries");
    fireEvent.change(screen.getByRole("textbox"), {
      target: { value: "Cite FlashAttention-3" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Send prompt/i }));

    const writingLiveToggle = await screen.findByRole("button", {
      name: /Sources \(1\)/i,
    });
    fireEvent.click(writingLiveToggle);
    fireEvent.click(screen.getByRole("button", { name: /Insert BibTeX/i }));

    const stateAfterFirstInsert = useWritingStore.getState();
    expect(stateAfterFirstInsert.fileContents["main.tex"]).toContain(
      "\\cite{shah2024flashattention3}"
    );
    expect(stateAfterFirstInsert.fileContents["references.bib"]).toContain(
      "@article{shah2024flashattention3,"
    );

    // Clicking Insert BibTeX again must not duplicate the BibTeX entry in references.bib
    fireEvent.click(screen.getByRole("button", { name: /Insert BibTeX/i }));
    const bibAfterSecond = useWritingStore.getState().fileContents["references.bib"];
    expect(bibAfterSecond.match(/@article\{shah2024flashattention3,/g)?.length).toBe(1);

    // Save to Library on WritingAssistantPane passes is_persistent: true, authors, and invalidates React Query caches
    fireEvent.click(screen.getByRole("button", { name: /Save to Library/i }));
    await waitFor(() => {
      expect(ingestSpy).toHaveBeenCalledTimes(2);
      expect(ingestSpy).toHaveBeenLastCalledWith(
        expect.objectContaining({
          title: ARXIV_ITEM.title,
          arxiv_id: "2401.12345",
          authors: ["Jay Shah", "Tri Dao"],
          is_persistent: true,
        })
      );
    });
    await waitFor(() => {
      expect(writingInvalidateSpy).toHaveBeenCalledWith({ queryKey: ["documents"] });
      expect(writingInvalidateSpy).toHaveBeenCalledWith({ queryKey: ["library", "graph"] });
      expect(writingInvalidateSpy).toHaveBeenCalledWith({ queryKey: ["folders"] });
    });
  });

  it("forwards source_attributions from SSE done events in streamGraphChat", async () => {
    const ssePayload =
      `event: delta\ndata: ${JSON.stringify({ content: "Grounded answer." })}\n\n` +
      `event: done\ndata: ${JSON.stringify({
        status: "completed",
        message_id: "sse-msg-1",
        source_attributions: [LIBRARY_ITEM, ARXIV_ITEM],
      })}\n\n`;
    const encoder = new TextEncoder();
    const stream = new ReadableStream({
      start(controller) {
        controller.enqueue(encoder.encode(ssePayload));
        controller.close();
      },
    });
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(stream, {
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
      })
    );

    const onDone = vi.fn();
    await libraryApi.streamGraphChat(
      { message: "Explain attention" },
      { onDone }
    );

    expect(onDone).toHaveBeenCalledWith(
      expect.objectContaining({
        message_id: "sse-msg-1",
        source_attributions: [LIBRARY_ITEM, ARXIV_ITEM],
      })
    );
  });

  it("forwards source_attributions from SSE done events in streamCoauthorChat", async () => {
    const ssePayload =
      `event: token\ndata: ${JSON.stringify({ token: "Drafted text." })}\n\n` +
      `event: done\ndata: ${JSON.stringify({
        final_answer: "Drafted text.",
        message_id: "writing-sse-1",
        source_attributions: [LIBRARY_ITEM],
      })}\n\n`;
    const encoder = new TextEncoder();
    const stream = new ReadableStream({
      start(controller) {
        controller.enqueue(encoder.encode(ssePayload));
        controller.close();
      },
    });
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(stream, {
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
      })
    );

    const onComplete = vi.fn();
    await draftsApi.streamCoauthorChat(
      "draft-1",
      "Cite Vaswani",
      { onComplete }
    );

    expect(onComplete).toHaveBeenCalledWith(
      expect.objectContaining({
        message_id: "writing-sse-1",
        source_attributions: [LIBRARY_ITEM],
      })
    );
  });

  it("toggles long snippet excerpt and renders Library badge for library_pdf items", () => {
    const longSnippetItem: SourceAttributionItem = {
      id: "pdf:doc-2",
      source_type: "library_pdf",
      title: "BERT: Pre-training of Deep Bidirectional Transformers",
      year: 2019,
      document_id: "doc-2",
      snippet: "A".repeat(180),
      bibtex_key: "devlin2019bert",
    };

    render(
      <SourceAttributionsStrip
        attributions={[longSnippetItem]}
        workspace="writing"
        onSelectLibrarySource={vi.fn()}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: /Sources \(1\)/i }));
    expect(screen.getByText("Library")).toBeInTheDocument();
    expect(screen.getByText("\\cite{devlin2019bert}")).toBeInTheDocument();

    const excerptBtn = screen.getByRole("button", { name: /Show excerpt/i });
    fireEvent.click(excerptBtn);
    expect(
      screen.getByRole("button", { name: /Hide excerpt/i })
    ).toBeInTheDocument();
  });
});
