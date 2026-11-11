/**
 * Types for Module 4 & 5: Personal Paper Library, Folders & GraphRAG Subgraph
 */

export interface FolderItem {
  id: string;
  user_id: string;
  name: string;
  parent_id: string | null;
  color: string;
  description: string | null;
  document_count: number;
  subfolder_count: number;
  created_at: string;
  updated_at: string;
}

export interface FolderTreeItem {
  id: string;
  name: string;
  parent_id: string | null;
  color: string;
  description: string | null;
  document_count: number;
  subfolders: FolderTreeItem[];
}

export interface FolderCreatePayload {
  name: string;
  parent_id?: string | null;
  color?: string;
  description?: string | null;
}

export interface FolderUpdatePayload {
  name?: string;
  parent_id?: string | null;
  color?: string;
  description?: string | null;
}

export interface FolderDocumentAssignPayload {
  document_ids: string[];
}

// ==============================================================================
// 4-Entity Knowledge Graph & GraphRAG Types (Module 5)
// ==============================================================================

export type GraphNodeType = "Paper" | "Method" | "Concept" | "Formula" | "Dataset" | "MetricResult";
export type GraphEdgeType =
  | "PROPOSES"
  | "EVALUATED_ON"
  | "ACHIEVES"
  | "CITES"
  | "REQUIRES"
  | "DERIVES_FROM"
  | "SOLVES_BOTTLENECK"
  | "DEFINED_IN"
  | "BRIDGE";
export type GraphQueryMode = "auto" | "local" | "global" | "hybrid";

export interface GraphNode {
  id: string;
  type: GraphNodeType | string;
  name: string;
  canonical_name?: string;
  degree_centrality?: number;
  role?: "method_hub" | "prior_work" | "derivative_work" | "metric" | string;
  year?: number | null;
  metadata_json?: Record<string, unknown>;
}

export interface GraphEdge {
  id?: string;
  document_id?: string;
  source: string;
  target: string;
  type: GraphEdgeType | string;
  evidence_chunk_id?: string | null;
  page_number?: number | null;
  metadata_json?: Record<string, unknown>;
}

export interface BoundingBox {
  page_number: number;
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface EvidenceChunk {
  chunk_id: string;
  document_id: string;
  page_number: number;
  chunk_text: string;
  bbox?: BoundingBox[] | null;
}

export interface GraphSubgraph {
  nodes: GraphNode[];
  edges: GraphEdge[];
  evidence?: EvidenceChunk[];
}

export interface GraphQueryRequest {
  query: string;
  mode?: GraphQueryMode;
  folder_id?: string | null;
  top_k?: number;
  model?: string | null;
  reasoning_effort?: string | null;
}

export interface GraphQueryResponseData {
  mode_used: GraphQueryMode | string;
  answer: string;
  subgraph: GraphSubgraph;
  evidence_chunks?: EvidenceChunk[];
  reasoning_trace?: string | string[] | null;
  meta?: {
    trace_id?: string;
    matched_entities?: number;
    folder_id?: string | null;
    reasoning_trace?: string | string[] | null;
    model_used?: string | null;
    reasoning_effort?: string | null;
    byok_used?: boolean;
    [key: string]: unknown;
  };
}

// ==============================================================================
// Connected Papers Bibliometrics Types (Module 5)
// ==============================================================================

export interface PriorWorkItem {
  id: string;
  title: string;
  year?: number | null;
  in_degree: number;
  citation_key?: string | null;
}

export interface DerivativeWorkItem {
  id: string;
  title: string;
  year?: number | null;
  out_degree: number;
  citation_key?: string | null;
}

export interface BibliometricCouplingEdge {
  paper_a_id: string;
  paper_b_id: string;
  shared_reference_count: number;
}

export interface BibliometricsResponseData {
  folder_id: string;
  prior_works: PriorWorkItem[];
  derivative_works: DerivativeWorkItem[];
  coupling_edges: BibliometricCouplingEdge[];
}

// ==============================================================================
// Full Library Knowledge Graph (LLM Wiki - Andrej Karpathy)
// ==============================================================================

export interface LibraryGraphNode {
  id: string;
  label: string;
  name?: string;
  type: string;
  degree: number;
  group: string;
  community_id?: number | null;
  community_label?: string | null;
  citation_count?: number;
  metadata?: {
    abstract?: string;
    publication_year?: number;
    filename?: string;
    [key: string]: unknown;
  };
  benchmarks?: Array<{ dataset: string; metric: string; value: number | string; unit?: string }>;
  formulas?: Array<{ name: string; latex?: string; prerequisites?: string[]; bottleneck_solved?: string }>;
}

export interface LibraryGraphEdge {
  source: string;
  target: string;
  relation: string;
  label: string;
  weight: number;
  isBridge?: boolean;
  bridgeReason?: string;
  bridgeCount?: number;
}

export interface EgoGraphSpotlightState {
  selectedNodeId: string | null;
  connectedNodeIds: string[];
  ancestorNodeIds: string[];
  descendantNodeIds: string[];
}

export type SubgraphEntityType = "all" | "Paper" | "Method" | "Formula" | "Benchmark" | string;

export interface SubgraphFilterOptions {
  entityType?: SubgraphEntityType;
  showBenchmarks?: boolean;
  searchQuery?: string;
  selectedCommunityId?: number | null;
}

export interface SubgraphCounts {
  all: number;
  Paper: number;
  Method: number;
  Formula: number;
  Benchmark: number;
  [key: string]: number;
}

export interface FilteredSubgraphResult {
  nodes: LibraryGraphNode[];
  edges: LibraryGraphEdge[];
  counts: SubgraphCounts;
}

export interface LibraryCommunity {
  id: number;
  label: string;
  paper_count: number;
  node_ids: string[];
}

export interface LibraryGraphResponseData {
  nodes: LibraryGraphNode[];
  edges: LibraryGraphEdge[];
  communities?: LibraryCommunity[];
  total_nodes: number;
  total_edges: number;
}

// ==============================================================================
// Compiled Academic Wiki & Research Gaps Types (Spec 05)
// ==============================================================================

export interface WikiPageItem {
  id?: string;
  slug: string;
  title: string;
  page_type: "concept" | "sota_matrix" | "gap_synthesis" | string;
  markdown_content?: string;
  summary?: string | null;
  yaml_metadata?: Record<string, unknown>;
  wikilinks: string[];
  created_at?: string;
  updated_at?: string;
}

export interface UnsolvedFrontierItem {
  domain: string;
  acknowledged_by?: string[];
  bottleneck_description: string;
  potential_solution?: string | null;
  [key: string]: unknown;
}

export interface SuggestedTopicItem {
  title: string;
  rationale: string;
}

export interface ResearchGapsResponseData {
  folder_id?: string | null;
  total_papers_analyzed: number;
  identified_limitations?: Array<{
    paper_title?: string;
    limitation?: string;
    [key: string]: unknown;
  }>;
  unsolved_frontiers: UnsolvedFrontierItem[];
  suggested_topics?: SuggestedTopicItem[];
  recommended_directions: string[];
  synthesized_matrix_markdown: string;
}

// =============================================================================
// Multi-Thread Chat Types (/library/graph/threads)
// =============================================================================

export interface GraphThreadResponse {
  id: string;
  title: string;
  workspace_type: "graph" | string;
  folder_id?: string | null;
  created_at: string;
  updated_at: string;
  message_count?: number;
}

export interface GraphMessageItem {
  id: string;
  thread_id?: string | null;
  folder_id?: string | null;
  role: "user" | "assistant" | "system" | string;
  content: string;
  reasoning_trace?: string | null;
  tool_calls?: any;
  spotlight_data?: {
    node_ids?: string[];
    edge_ids?: string[];
    path_order?: string[];
    [key: string]: any;
  } | null;
  arxiv_candidates?: any;
  created_at: string;
}

// =============================================================================
// Technical Delta & Living Cluster Synthesis Types
// =============================================================================

export interface TechnicalDeltaPayload {
  inherited_foundation: string;
  breakthrough_delta: string;
  unsolved_bottleneck: string;
}

export interface LineageNode {
  id: string;
  title: string;
  relation: string;
}

export interface TechnicalDeltaResponse {
  document_id: string;
  title?: string | null;
  authors?: string[];
  publication_year?: number | null;
  technical_delta: TechnicalDeltaPayload;
  ancestors?: LineageNode[];
  descendants?: LineageNode[];
}

export interface TradeOffMatrixItem {
  paper_title: string;
  year?: number | null;
  core_mechanism: string;
  primary_advantage: string;
  major_limitation: string;
}

export interface ClusterSynthesisRequest {
  cluster_id: string;
  topic_name: string;
  document_ids: string[];
  folder_id?: string | null;
}

export interface ClusterSynthesisResponse {
  cluster_id: string;
  topic_name: string;
  synthesis_narrative_markdown: string;
  trade_off_matrix: TradeOffMatrixItem[];
  open_frontiers: string[];
}


