import { render, screen, fireEvent, within } from "@testing-library/react";
import { describe, it, expect, vi, beforeAll } from "vitest";
import { KnowledgeGraphCanvas } from "../components/KnowledgeGraphCanvas";
import type {
  FolderItem,
  LibraryGraphResponseData,
  LibraryGraphNode,
} from "../types";

beforeAll(() => {
  if (typeof window !== "undefined") {
    HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue({
      clearRect: vi.fn(),
      save: vi.fn(),
      restore: vi.fn(),
      beginPath: vi.fn(),
      arc: vi.fn(),
      fill: vi.fn(),
      stroke: vi.fn(),
      moveTo: vi.fn(),
      lineTo: vi.fn(),
      scale: vi.fn(),
      translate: vi.fn(),
      fillText: vi.fn(),
      fillRect: vi.fn(),
      setLineDash: vi.fn(),
      getLineDash: vi.fn().mockReturnValue([]),
      measureText: vi.fn().mockReturnValue({ width: 50 }),
      getBoundingClientRect: vi.fn().mockReturnValue({ width: 800, height: 600 }),
    }) as unknown as typeof HTMLCanvasElement.prototype.getContext;
  }
});

const sevenFolders: FolderItem[] = [
  {
    id: "f-llm",
    user_id: "u1",
    name: "LLMs",
    parent_id: null,
    color: "#8b5cf6",
    description: null,
    document_count: 18,
    subfolder_count: 0,
    created_at: "2026-11-23T00:00:00Z",
    updated_at: "2026-11-23T00:00:00Z",
  },
  {
    id: "f-rag",
    user_id: "u1",
    name: "RAG",
    parent_id: null,
    color: "#0ea5e9",
    description: null,
    document_count: 14,
    subfolder_count: 0,
    created_at: "2026-11-23T00:00:00Z",
    updated_at: "2026-11-23T00:00:00Z",
  },
  {
    id: "f-cv",
    user_id: "u1",
    name: "Computer Vision",
    parent_id: null,
    color: "#10b981",
    description: null,
    document_count: 12,
    subfolder_count: 0,
    created_at: "2026-11-23T00:00:00Z",
    updated_at: "2026-11-23T00:00:00Z",
  },
  {
    id: "f-se",
    user_id: "u1",
    name: "Software Engineering",
    parent_id: null,
    color: "#f59e0b",
    description: null,
    document_count: 19,
    subfolder_count: 0,
    created_at: "2026-11-23T00:00:00Z",
    updated_at: "2026-11-23T00:00:00Z",
  },
  {
    id: "f-sys",
    user_id: "u1",
    name: "Distributed Systems",
    parent_id: null,
    color: "#ec4899",
    description: null,
    document_count: 15,
    subfolder_count: 0,
    created_at: "2026-11-23T00:00:00Z",
    updated_at: "2026-11-23T00:00:00Z",
  },
  {
    id: "f-gnn",
    user_id: "u1",
    name: "Graph Neural Networks",
    parent_id: null,
    color: "#3b82f6",
    description: null,
    document_count: 11,
    subfolder_count: 0,
    created_at: "2026-11-23T00:00:00Z",
    updated_at: "2026-11-23T00:00:00Z",
  },
  {
    id: "f-rl",
    user_id: "u1",
    name: "Reinforcement Learning",
    parent_id: null,
    color: "#14b8a6",
    description: null,
    document_count: 10,
    subfolder_count: 0,
    created_at: "2026-11-23T00:00:00Z",
    updated_at: "2026-11-23T00:00:00Z",
  },
];

const mockNodesNoUncategorized: LibraryGraphNode[] = [
  {
    id: "p1",
    label: "Attention Is All You Need",
    type: "Paper",
    degree: 2,
    citation_count: 20,
    community_id: 0,
    community_label: "Dense Retrieval & Reranking",
    group: "paper",
    metadata: {
      folder_id: "f-llm",
      folder_name: "LLMs",
      domain_color: "#8b5cf6",
      publication_year: 2017,
    },
  },
  {
    id: "p2",
    label: "Retrieval-Augmented Generation for Knowledge-Intensive NLP",
    type: "Paper",
    degree: 1,
    citation_count: 15,
    community_id: 1,
    community_label: "Self-Reflective RAG",
    group: "paper",
    metadata: {
      folder_id: "f-rag",
      folder_name: "RAG",
      domain_color: "#0ea5e9",
      publication_year: 2020,
    },
  },
];

const mockGraphData: LibraryGraphResponseData = {
  nodes: mockNodesNoUncategorized,
  edges: [
    {
      source: "p1",
      target: "p2",
      relation: "CITES",
      label: "cites",
      weight: 1,
    },
  ],
  communities: [
    {
      id: 0,
      label: "Dense Retrieval & Reranking",
      paper_count: 1,
      node_ids: ["p1"],
    },
    {
      id: 1,
      label: "Self-Reflective RAG",
      paper_count: 1,
      node_ids: ["p2"],
    },
  ],
  total_nodes: 2,
  total_edges: 1,
};

describe("KnowledgeGraphCanvas Collapsible Domains & Clusters Legend", () => {
  it("renders compact 'Domains (7)' trigger pill, opens popover with all 7 folders (hiding Uncategorized when 0), selects a folder, and closes on ✕", () => {
    const onSelectDomainFolder = vi.fn();

    render(
      <KnowledgeGraphCanvas
        graphData={mockGraphData}
        selectedFolderId={null}
        folders={sevenFolders}
        onSelectDomainFolder={onSelectDomainFolder}
        isLoading={false}
      />
    );

    // Compact trigger pill is shown instead of always-expanded multi-row chip bar
    const trigger = screen.getByTestId("graph-domains-trigger");
    expect(trigger).toHaveTextContent("Domains (7)");
    expect(screen.queryByTestId("graph-domains-popover")).toBeNull();
    expect(screen.queryByTestId("legend-domain-f-llm")).toBeNull();

    // Clicking trigger opens popover
    fireEvent.click(trigger);

    const popover = screen.getByTestId("graph-domains-popover");
    expect(popover).toBeInTheDocument();

    // Since there are 7 (> 6) folders, "Search folders..." input is rendered
    expect(within(popover).getByPlaceholderText("Search folders...")).toBeInTheDocument();

    // All 7 folders are listed inside popover, and Uncategorized is hidden when count is 0
    for (const folder of sevenFolders) {
      expect(within(popover).getByTestId(`legend-domain-${folder.id}`)).toHaveTextContent(
        folder.name
      );
    }
    expect(within(popover).queryByText("Uncategorized")).toBeNull();

    // Clicking a folder calls onSelectDomainFolder(folder.id)
    fireEvent.click(within(popover).getByTestId("legend-domain-f-rag"));
    expect(onSelectDomainFolder).toHaveBeenCalledWith("f-rag");

    // Re-open popover and click ✕ close button
    if (!screen.queryByTestId("graph-domains-popover")) {
      fireEvent.click(screen.getByTestId("graph-domains-trigger"));
    }
    const closeBtn = screen.getByTestId("graph-domains-close");
    expect(closeBtn).toHaveAttribute("aria-label", "Close domains legend");
    fireEvent.click(closeBtn);
    expect(screen.queryByTestId("graph-domains-popover")).toBeNull();
  });

  it("renders 'Domains (7) · RAG' and 'Clusters (2)' pills when selectedFolderId is set, and toggles Clusters popover", () => {
    const onSelectCommunityId = vi.fn();
    const onSelectDomainFolder = vi.fn();

    render(
      <KnowledgeGraphCanvas
        graphData={mockGraphData}
        selectedFolderId="f-rag"
        folders={sevenFolders}
        selectedCommunityId={null}
        onSelectCommunityId={onSelectCommunityId}
        onSelectDomainFolder={onSelectDomainFolder}
        isLoading={false}
      />
    );

    const domainsTrigger = screen.getByTestId("graph-domains-trigger");
    expect(domainsTrigger).toHaveTextContent("Domains (7)");
    expect(domainsTrigger).toHaveTextContent("· RAG");

    const clustersTrigger = screen.getByTestId("graph-clusters-trigger");
    expect(clustersTrigger).toHaveTextContent("Clusters (2)");

    // All 7 folders remain selectable from Domains popover even when viewing single folder f-rag
    fireEvent.click(domainsTrigger);
    const domainsPopover = screen.getByTestId("graph-domains-popover");
    expect(within(domainsPopover).getByTestId("legend-domain-f-se")).toBeInTheDocument();
    fireEvent.click(within(domainsPopover).getByTestId("legend-domain-all"));
    expect(onSelectDomainFolder).toHaveBeenCalledWith(null);

    // Clicking Clusters (2) opens community sub-clusters popover
    fireEvent.click(clustersTrigger);
    const clustersPopover = screen.getByTestId("graph-clusters-popover");
    expect(clustersPopover).toBeInTheDocument();

    const comm0Btn = within(clustersPopover).getByTestId("legend-community-0");
    expect(comm0Btn).toHaveTextContent("Dense Retrieval & Reranking");
    fireEvent.click(comm0Btn);
    expect(onSelectCommunityId).toHaveBeenCalledWith(0);

    const closeClustersBtn = screen.getByTestId("graph-clusters-close");
    fireEvent.click(closeClustersBtn);
    expect(screen.queryByTestId("graph-clusters-popover")).toBeNull();
  });
});
