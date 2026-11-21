import { render, screen, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeAll, beforeEach } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { KnowledgeGraphWorkspaceView } from "../components/KnowledgeGraphWorkspaceView";
import { libraryApi, normalizeGraphFolderId } from "@/features/library/api/libraryApi";
import { foldersApi } from "@/features/library/api/foldersApi";
import { useKnowledgeGraphStore } from "../stores/useKnowledgeGraphStore";
import * as apiClientModule from "@/lib/api-client";

beforeAll(() => {
  if (typeof window !== "undefined") {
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
      measureText: vi.fn().mockReturnValue({ width: 50 }),
      getBoundingClientRect: vi.fn().mockReturnValue({ width: 800, height: 600 }),
    }) as any;
  }
});

function renderWithProviders(initialRoute: string = "/graph") {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
        gcTime: 0,
      },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialRoute]}>
        <Routes>
          <Route path="*" element={<KnowledgeGraphWorkspaceView />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("Graph Deep-Link Hydration & Folder Normalization", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useKnowledgeGraphStore.getState().reset();
    vi.spyOn(foldersApi, "listFolders").mockResolvedValue([]);
    vi.spyOn(libraryApi, "listGraphThreadMessages").mockResolvedValue([]);
  });

  it("normalizeGraphFolderId normalizes empty, undefined, and 'all' (case-insensitive) to null", () => {
    expect(normalizeGraphFolderId("all")).toBeNull();
    expect(normalizeGraphFolderId("ALL")).toBeNull();
    expect(normalizeGraphFolderId("  all  ")).toBeNull();
    expect(normalizeGraphFolderId("")).toBeNull();
    expect(normalizeGraphFolderId("   ")).toBeNull();
    expect(normalizeGraphFolderId(null)).toBeNull();
    expect(normalizeGraphFolderId(undefined)).toBeNull();
    expect(normalizeGraphFolderId("folder-123")).toBe("folder-123");
    expect(normalizeGraphFolderId("  folder-456  ")).toBe("folder-456");
  });

  it("libraryApi.getLibraryGraph ignores folderId='all' and omits folder_id query parameter", async () => {
    const apiClientSpy = vi.spyOn(apiClientModule, "apiClient").mockResolvedValue({
      nodes: [],
      edges: [],
      communities: [],
      total_nodes: 0,
      total_edges: 0,
    });

    await libraryApi.getLibraryGraph("all");
    expect(apiClientSpy).toHaveBeenCalledWith("/library/graph", { method: "GET" });

    apiClientSpy.mockClear();
    await libraryApi.getLibraryGraph({ folderId: "ALL" });
    expect(apiClientSpy).toHaveBeenCalledWith("/library/graph", { method: "GET" });

    apiClientSpy.mockClear();
    await libraryApi.getLibraryGraph("folder-99");
    expect(apiClientSpy).toHaveBeenCalledWith("/library/graph?folder_id=folder-99", { method: "GET" });
  });

  it("normalizes folder=all to null, fetches full graph without ?folder_id=all, and opens GraphAssistantPane when ?thread= is present", async () => {
    const getGraphSpy = vi.spyOn(libraryApi, "getLibraryGraph").mockResolvedValue({
      nodes: [
        {
          id: "node-p1",
          label: "Attention Is All You Need",
          type: "Paper",
          degree: 2,
          group: "paper",
        },
      ],
      edges: [],
      communities: [],
      total_nodes: 1,
      total_edges: 0,
    });

    renderWithProviders("/graph?folder=all&thread=thread-abc-123");

    // Assert libraryApi.getLibraryGraph is called with folderId: null
    await waitFor(() => {
      expect(getGraphSpy).toHaveBeenCalled();
    });
    expect(getGraphSpy).toHaveBeenCalledWith(null, false, false);

    // Assert GraphAssistantPane is open immediately because ?thread= is present
    expect(screen.getByTestId("graph-assistant-pane")).toBeInTheDocument();
  });

  it("preserves paper node selection auto-collapsing assistant on viewports < 1600px after thread deep-link hydration", async () => {
    Object.defineProperty(window, "innerWidth", { writable: true, configurable: true, value: 1440 });

    vi.spyOn(libraryApi, "getLibraryGraph").mockResolvedValue({
      nodes: [
        {
          id: "doc-auto-collapse",
          label: "Attention Is All You Need",
          type: "Paper",
          degree: 1,
          group: "paper",
        },
      ],
      edges: [],
      communities: [],
      total_nodes: 1,
      total_edges: 0,
    });

    vi.spyOn(libraryApi, "getTechnicalDelta").mockResolvedValue({
      document_id: "doc-auto-collapse",
      title: "Attention Is All You Need",
      authors: ["Ashish Vaswani"],
      publication_year: 2017,
      technical_delta: {
        inherited_foundation: "RNN",
        breakthrough_delta: "Self-Attention",
        unsolved_bottleneck: "Memory",
      },
    });

    renderWithProviders("/graph?folder=all&thread=thread-abc-123&focus=doc-auto-collapse");

    // Once paper node is focused on <1600px, assistant auto-collapses to give room to PaperDeltaDrawer
    await waitFor(() => {
      expect(screen.queryByTestId("graph-assistant-pane")).not.toBeInTheDocument();
    });
    expect(await screen.findByText(/Nền tảng kế thừa/i)).toBeInTheDocument();
  });
});
