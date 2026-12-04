import { apiClient, resolveApiUrl } from "@/lib/api-client";
import { AUTH_TOKEN_STORAGE_KEY } from "@/features/auth/stores/useAuthStore";
import { documentsApi } from "@/features/documents/api/documentsApi";
import type { SourceAttributionItem, TimelineEventItem } from "@/components/shared/chat";
import type { FeedbackContextPayload } from "@/features/feedback/api/feedbackApi";
import type {
  GraphQueryRequest,
  GraphQueryResponseData,
  LibraryGraphResponseData,
  WikiPageItem,
  ResearchGapsResponseData,
  GraphThreadResponse,
  GraphMessageItem,
  TechnicalDeltaResponse,
} from "../types";

export interface GraphThreadMessage extends GraphMessageItem {
  timeline_events?: TimelineEventItem[] | null;
  thought_duration_seconds?: number | null;
  thoughtDurationSeconds?: number | null;
  worked_seconds?: number | null;
  workedSeconds?: number | null;
}

export type GraphMessageResponse = GraphThreadMessage;

/**
 * Normalizes graph folderId from query parameters or function arguments.
 * Returns null for "", undefined, or "all" (case-insensitive).
 */
export function normalizeGraphFolderId(raw: string | null | undefined): string | null {
  if (!raw) return null;
  const trimmed = raw.trim();
  if (!trimmed || trimmed.toLowerCase() === "all") return null;
  return trimmed;
}

export const libraryApi = {
  /**
   * Dual-level GraphRAG query: micro CTE traversal, macro community summaries, or hybrid
   */
  async queryGraph(payload: GraphQueryRequest): Promise<GraphQueryResponseData> {
    return apiClient<GraphQueryResponseData>("/library/graph:query", {
      method: "POST",
      body: JSON.stringify({
        query: payload.query,
        mode: payload.mode || "hybrid",
        folder_id: payload.folder_id || null,
        top_k: payload.top_k || 5,
        model: payload.model || undefined,
        reasoning_effort: payload.reasoning_effort || undefined,
      }),
    });
  },

  /**
   * Get full personal knowledge graph across user's library (LLM Wiki)
   */
  async getLibraryGraph(
    folderIdOrOptions?: string | null | { folderId?: string | null; includeSubfolders?: boolean; includeBenchmarks?: boolean },
    includeSubfolders: boolean = true,
    includeBenchmarks: boolean = false
  ): Promise<LibraryGraphResponseData> {
    let folderId: string | null | undefined = null;
    let incSub = includeSubfolders;
    let incBench = includeBenchmarks;

    if (folderIdOrOptions && typeof folderIdOrOptions === "object") {
      folderId = folderIdOrOptions.folderId;
      if (folderIdOrOptions.includeSubfolders !== undefined) incSub = folderIdOrOptions.includeSubfolders;
      if (folderIdOrOptions.includeBenchmarks !== undefined) incBench = folderIdOrOptions.includeBenchmarks;
    } else {
      folderId = folderIdOrOptions;
    }

    const normalizedFolderId = normalizeGraphFolderId(folderId);

    const params = new URLSearchParams();
    if (normalizedFolderId) params.append("folder_id", normalizedFolderId);
    if (!incSub) params.append("include_subfolders", "false");
    if (incBench) params.append("include_benchmarks", "true");
    const query = params.toString() ? `?${params.toString()}` : "";
    return apiClient<LibraryGraphResponseData>(`/library/graph${query}`, {
      method: "GET",
    });
  },

  /**
   * Alias for getLibraryGraph
   */
  async getGraph(
    folderIdOrOptions?: string | null | { folderId?: string | null; includeSubfolders?: boolean; includeBenchmarks?: boolean },
    includeSubfolders: boolean = true,
    includeBenchmarks: boolean = false
  ): Promise<LibraryGraphResponseData> {
    return this.getLibraryGraph(folderIdOrOptions, includeSubfolders, includeBenchmarks);
  },

  /**
   * Get 3-Second Technical Delta and 1-hop lineage for a paper
   */
  async getTechnicalDelta(documentId: string): Promise<TechnicalDeltaResponse> {
    const res = await apiClient<any>(`/graph/documents/${encodeURIComponent(documentId)}/technical-delta`, {
      method: "GET",
    });
    return res?.data ?? res;
  },

  /**
   * Get user documents list from library
   */
  async getDocuments(params?: any): Promise<any[]> {
    try {
      const res = await documentsApi.listDocuments(params);
      return Array.isArray(res) ? res : res?.data ?? [];
    } catch {
      return [];
    }
  },

  /**
   * List compiled academic wiki pages
   */
  async listWikiPages(
    folderId?: string | null,
    includeSubfolders: boolean = true
  ): Promise<WikiPageItem[]> {
    const params = new URLSearchParams();
    if (folderId) {
      params.append("folder_id", folderId);
      params.append("include_subfolders", String(includeSubfolders));
    } else if (!includeSubfolders) {
      params.append("include_subfolders", "false");
    }
    const query = params.toString() ? `?${params.toString()}` : "";
    const res = await apiClient<{ total: number; pages: WikiPageItem[] } | WikiPageItem[]>(`/library/wiki${query}`, {
      method: "GET",
    });
    if (Array.isArray(res)) {
      return res;
    }
    return (res as { total: number; pages: WikiPageItem[] })?.pages ?? [];
  },

  /**
   * Get a compiled academic wiki page by slug
   */
  async getWikiPage(slug: string): Promise<WikiPageItem> {
    return apiClient<WikiPageItem>(`/library/wiki/${encodeURIComponent(slug)}`, {
      method: "GET",
    });
  },

  /**
   * Compile or seed academic wiki pages from user library
   */
  async compileWikiPages(
    folderIdOrPayload?:
      | string
      | null
      | {
          folder_id?: string | null;
          folderId?: string | null;
          include_subfolders?: boolean;
          includeSubfolders?: boolean;
        },
    includeSubfolders: boolean = true
  ): Promise<WikiPageItem[]> {
    let folder_id: string | null = null;
    let incSub = includeSubfolders;

    if (folderIdOrPayload && typeof folderIdOrPayload === "object") {
      folder_id = folderIdOrPayload.folder_id ?? folderIdOrPayload.folderId ?? null;
      if (folderIdOrPayload.include_subfolders !== undefined) incSub = folderIdOrPayload.include_subfolders;
      else if (folderIdOrPayload.includeSubfolders !== undefined) incSub = folderIdOrPayload.includeSubfolders;
    } else if (typeof folderIdOrPayload === "string") {
      folder_id = folderIdOrPayload;
    }

    const payload =
      folder_id !== null && folder_id !== undefined
        ? { folder_id, include_subfolders: incSub }
        : undefined;

    const res = await apiClient<{ total: number; pages: WikiPageItem[] } | WikiPageItem[]>("/library/wiki:compile", {
      method: "POST",
      body: payload ? JSON.stringify(payload) : undefined,
    });
    if (Array.isArray(res)) {
      return res;
    }
    return (res as { total: number; pages: WikiPageItem[] })?.pages ?? [];
  },

  /**
   * Synthesize research gaps across library papers
   */
  async getResearchGaps(folderId?: string | null, topK: number = 5): Promise<ResearchGapsResponseData> {
    return apiClient<ResearchGapsResponseData>("/library/research-gaps", {
      method: "POST",
      body: JSON.stringify({
        folder_id: folderId || null,
        top_k: topK,
      }),
    });
  },

  /**
   * GET /api/v1/library/graph/threads
   * List conversation threads for graph workspace.
   */
  async listGraphThreads(folderId?: string | null): Promise<GraphThreadResponse[]> {
    try {
      const params = folderId ? `?folder_id=${encodeURIComponent(folderId)}` : "";
      const res = await apiClient<GraphThreadResponse[]>(`/library/graph/threads${params}`, {
        method: "GET",
      });
      return Array.isArray(res) ? res : [];
    } catch {
      return [];
    }
  },

  /**
   * POST /api/v1/library/graph/threads
   * Create a new conversation thread for graph workspace.
   */
  async createGraphThread(
    title?: string,
    folderId?: string | null
  ): Promise<GraphThreadResponse> {
    return apiClient<GraphThreadResponse>("/library/graph/threads", {
      method: "POST",
      body: JSON.stringify({
        title: title || undefined,
        folder_id: folderId || null,
      }),
    });
  },

  /**
   * GET /api/v1/library/graph/threads/{thread_id}/messages
   * List persisted messages for a graph conversation thread.
   */
  async listGraphThreadMessages(threadId: string): Promise<GraphThreadMessage[]> {
    return apiClient<GraphThreadMessage[]>(
      `/library/graph/threads/${encodeURIComponent(threadId)}/messages`,
      {
        method: "GET",
      }
    );
  },

  /**
   * POST /api/v1/library/graph/chat:stream
   * Stream chat session with GraphAgent emitting canvas spotlighting, wiki, and thread events.
   */
  async streamGraphChat(
    payload: {
      message: string;
      model?: string | null;
      reasoning_effort?: string | null;
      folder_id?: string | null;
      thread_id?: string | null;
      history?: Array<{ role: string; content: string }>;
      feedback_context?: FeedbackContextPayload | null;
      attachment_ids?: string[];
    },
    callbacks: {
      onThreadCreated?: (payload: {
        thread_id: string;
        title: string;
        workspace_type?: string;
        folder_id?: string | null;
      }) => void;
      onReasoning?: (content: string) => void;
      onReasoningDone?: (data: { duration_seconds?: number; step_index?: number }) => void;
      onTimelineItem?: (data: TimelineEventItem) => void;
      onToolCall?: (data: { name: string; arguments?: Record<string, unknown> }) => void;
      onObservation?: (data: { name: string; result?: any }) => void;
      onSpotlight?: (payload: { node_ids: string[]; edge_ids: string[]; path_order?: string[] }) => void;
      onOpenWiki?: (payload: { slug: string; heading_anchor?: string }) => void;
      onDelta?: (content: string) => void;
      onDone?: (data: {
        source_attributions?: SourceAttributionItem[] | null;
        follow_up_suggestions?: string[] | null;
        [key: string]: any;
      }) => void;
      onFollowUps?: (data: {
        message_id?: string;
        follow_up_suggestions?: string[] | null;
        [key: string]: any;
      }) => void;
      onError?: (err: any) => void;
      signal?: AbortSignal;
    }
  ): Promise<void> {
    const url = resolveApiUrl("/library/graph/chat:stream");
    let token: string | null = null;
    try {
      token = typeof window !== "undefined" ? localStorage.getItem(AUTH_TOKEN_STORAGE_KEY) : null;
    } catch {
      // Ignore storage errors
    }

    const response = await fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "text/event-stream",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(payload),
      signal: callbacks.signal,
    });

    if (!response.ok) {
      throw new Error(`Chat stream request failed: ${response.status} ${response.statusText}`);
    }

    const reader = response.body?.getReader();
    if (!reader) throw new Error("No response body readable stream");

    const decoder = new TextDecoder();
    let buffer = "";
    let currentEvent = "";
    let receivedTerminalEvent = false;

    while (true) {
      const { done, value } = await reader.read();
      if (done) {
        if (!receivedTerminalEvent && !callbacks.signal?.aborted) {
          callbacks.onError?.("Kết nối trợ lý bị gián đoạn trước khi hoàn tất.");
        }
        break;
      }

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() || "";

      for (const line of lines) {
        const trimmed = line.trim();
        if (!trimmed) {
          currentEvent = "";
          continue;
        }
        if (trimmed.startsWith("event:")) {
          currentEvent = trimmed.slice(6).trim();
        } else if (trimmed.startsWith("data:")) {
          const dataStr = trimmed.slice(5).trim();
          try {
            const data = JSON.parse(dataStr);
            switch (currentEvent) {
              case "thread": {
                const threadPayload = {
                  thread_id: data.thread_id || data.id,
                  title: data.title || "",
                  workspace_type: data.workspace_type || "graph",
                  folder_id: data.folder_id ?? null,
                };
                callbacks.onThreadCreated?.(threadPayload);
                break;
              }
              case "reasoning": {
                if (data.content) callbacks.onReasoning?.(data.content);
                break;
              }
              case "reasoning_done": {
                const durationSeconds =
                  data?.duration_seconds ?? data?.data?.duration_seconds ?? data?.duration;
                const stepIndex = data?.step_index ?? data?.data?.step_index;
                callbacks.onReasoningDone?.({
                  duration_seconds:
                    typeof durationSeconds === "number" ? durationSeconds : undefined,
                  step_index: typeof stepIndex === "number" ? stepIndex : undefined,
                });
                break;
              }
              case "timeline_item": {
                const itemData = data?.data || data;
                if (itemData && (itemData.id || itemData.seq !== undefined)) {
                  callbacks.onTimelineItem?.(itemData as TimelineEventItem);
                }
                break;
              }
              case "tool_call": {
                callbacks.onToolCall?.(data);
                break;
              }
              case "observation": {
                callbacks.onObservation?.(data);
                break;
              }
              case "graph_spotlight": {
                const nodeIds = Array.isArray(data.node_ids) ? data.node_ids : [];
                const edgeIds = Array.isArray(data.edge_ids) ? data.edge_ids : [];
                const pathOrder = Array.isArray(data.path_order) ? data.path_order : undefined;
                callbacks.onSpotlight?.({
                  node_ids: nodeIds,
                  edge_ids: edgeIds,
                  path_order: pathOrder,
                });
                break;
              }
              case "open_wiki": {
                callbacks.onOpenWiki?.({
                  slug: data.slug,
                  heading_anchor: data.heading_anchor,
                });
                break;
              }
              case "delta": {
                if (data.content) callbacks.onDelta?.(data.content);
                break;
              }
              case "done": {
                receivedTerminalEvent = true;
                const donePayload =
                  data?.data && typeof data.data === "object"
                    ? { ...data, ...data.data }
                    : data;
                callbacks.onDone?.(donePayload);
                break;
              }
              case "follow_ups": {
                const followUpsPayload =
                  data?.data && typeof data.data === "object"
                    ? { ...data, ...data.data }
                    : data;
                callbacks.onFollowUps?.(followUpsPayload);
                break;
              }
              case "error": {
                receivedTerminalEvent = true;
                callbacks.onError?.(data.error || "Không thể hoàn thành yêu cầu");
                break;
              }
            }
          } catch (err) {
            console.warn("SSE json parse error:", err, dataStr);
          }
        }
      }
    }
  },
};
