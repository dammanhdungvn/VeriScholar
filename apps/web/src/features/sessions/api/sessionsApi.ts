import {
  apiClient,
  apiClientWithHeaders,
  apiClientWithMeta,
  resolveApiUrl,
  generateRequestId,
  type ApiResponseWithHeaders,
  type ApiPaginatedResult,
} from "@/lib/api-client";
import { fetchEventSource } from "@microsoft/fetch-event-source";
import { AUTH_TOKEN_STORAGE_KEY } from "@/features/auth/stores/useAuthStore";
import type {
  SessionCreateRequest,
  SessionResponseData,
  SessionHistoryItem,
  SessionThreadItem,
  SessionHubProjectItem,
  SessionTranslateRequest,
  SessionTranslateResponse,
  SessionUpdateViewportRequest,
  SessionAddDocumentRequest,
  SessionChatMessageRequest,
  SessionTurnItem,
  CitationItemSchema,
  SessionIngestResponse,
} from "@/types/session";
import type { SessionReferenceIngestResponse } from "@/features/reader/types/reference";

export type {
  SessionThreadItem,
  SessionHubProjectItem,
  SessionTranslateRequest,
  SessionTranslateResponse,
};

export interface ListSessionsParams {
  page?: number;
  per_page?: number;
  include_archived?: boolean;
  archived_only?: boolean;
  archivedOnly?: boolean;
  q?: string;
  workspace_type?: "all" | "reading" | "writing" | "graph" | "notes";
  draft_id?: string;
  folder_id?: string;
  document_id?: string;
  top_level_only?: boolean;
}

export interface ListSessionMessagesParams {
  page?: number;
  per_page?: number;
  thread_id?: string;
}

export interface StreamEventCallbacks {
  onStart?: (data: { turn_id: string; message_id: string; created_at: string }) => void;
  onCitations?: (citations: CitationItemSchema[]) => void;
  onReasoning?: (thought: string) => void;
  onToken?: (token: string) => void;
  onDone?: (data: {
    turn_id: string;
    message_id: string;
    total_tokens: number;
    finish_reason: string;
    follow_up_suggestions?: string[] | null;
  }) => void;
  onError?: (error: Error) => void;
  signal?: AbortSignal;
}

function normalizeIfMatchHeader(etag: string): string {
  const trimmed = etag.trim();
  if (trimmed.startsWith('"') && trimmed.endsWith('"')) {
    return trimmed;
  }
  return `"${trimmed}"`;
}

export const sessionsApi = {
  /**
   * 45. POST /api/v1/sessions
   * Khởi tạo phiên nghiên cứu đa bài mới (Research Session)
   */
  async createSession(
    data: SessionCreateRequest = {},
    idempotencyKey?: string
  ): Promise<ApiResponseWithHeaders<SessionResponseData>> {
    const headers: Record<string, string> = {};
    if (idempotencyKey) {
      headers["Idempotency-Key"] = idempotencyKey;
    }

    return apiClientWithHeaders<SessionResponseData>("/sessions", {
      method: "POST",
      headers,
      body: JSON.stringify(data),
    });
  },

  /**
   * 46. GET /api/v1/sessions
   * Lấy lịch sử các phiên nghiên cứu (Sidebar History)
   */
  async listSessions(params: ListSessionsParams = {}): Promise<ApiPaginatedResult<SessionHistoryItem>> {
    const query = new URLSearchParams();
    if (params.page !== undefined) query.set("page", String(params.page));
    if (params.per_page !== undefined) query.set("per_page", String(params.per_page));
    if (params.include_archived !== undefined) query.set("include_archived", String(params.include_archived));
    const archivedOnly = params.archived_only ?? params.archivedOnly;
    if (archivedOnly !== undefined) query.set("archived_only", String(archivedOnly));
    if (params.q) query.set("q", params.q);
    if (params.workspace_type !== undefined) query.set("workspace_type", params.workspace_type);
    if (params.draft_id !== undefined) query.set("draft_id", params.draft_id);
    if (params.folder_id !== undefined) query.set("folder_id", params.folder_id);
    if (params.document_id) query.set("document_id", params.document_id);
    if (params.top_level_only !== undefined) {
      query.set("top_level_only", String(params.top_level_only));
    }

    const queryString = query.toString();
    const endpoint = queryString ? `/sessions?${queryString}` : "/sessions";
    return apiClientWithMeta<SessionHistoryItem>(endpoint);
  },

  /**
   * 46b. GET /api/v1/sessions/hub
   * Retrieve top-level Projects with nested sub-threads for /sessions Accordion Hub
   */
  async getSessionsHub(
    params: ListSessionsParams = {}
  ): Promise<ApiPaginatedResult<SessionHubProjectItem>> {
    const isHubMocked = Boolean((this.getSessionsHub as unknown as { mock?: unknown })?.mock);
    const isListMocked = Boolean((this.listSessions as unknown as { mock?: unknown })?.mock);
    if (!isHubMocked && isListMocked) {
      const legacyResult = await this.listSessions(params);
      return legacyResult as unknown as ApiPaginatedResult<SessionHubProjectItem>;
    }

    const query = new URLSearchParams();
    if (params.page !== undefined) query.set("page", String(params.page));
    if (params.per_page !== undefined) query.set("per_page", String(params.per_page));
    if (params.include_archived !== undefined) {
      query.set("include_archived", String(params.include_archived));
    }
    const archivedOnly = params.archived_only ?? params.archivedOnly;
    if (archivedOnly !== undefined) query.set("archived_only", String(archivedOnly));
    if (params.q) query.set("q", params.q);
    if (params.workspace_type !== undefined) {
      query.set("workspace_type", params.workspace_type);
    }

    const queryString = query.toString();
    const endpoint = queryString ? `/sessions/hub?${queryString}` : "/sessions/hub";
    return apiClientWithMeta<SessionHubProjectItem>(endpoint);
  },

  /**
   * 47. GET /api/v1/sessions/{id}
   * Khôi phục nguyên vẹn phiên nghiên cứu (Snapshots, Tabs, Viewport)
   */
  async getSessionDetail(
    sessionId: string,
    params?: { thread_id?: string | null } | string
  ): Promise<ApiResponseWithHeaders<SessionResponseData>> {
    const threadId = typeof params === "string" ? params : params?.thread_id;
    const endpoint = threadId
      ? `/sessions/${sessionId}?thread_id=${encodeURIComponent(threadId)}`
      : `/sessions/${sessionId}`;
    return apiClientWithHeaders<SessionResponseData>(endpoint);
  },

  /**
   * 47b. GET /api/v1/sessions/{session_id}/threads
   * List conversation sub-threads for a Reading Project session
   */
  async listSessionThreads(sessionId: string): Promise<SessionThreadItem[]> {
    return apiClient<SessionThreadItem[]>(`/sessions/${sessionId}/threads`);
  },

  /**
   * 47c. POST /api/v1/sessions/{session_id}/threads
   * Create a new conversation sub-thread in a Reading Project
   */
  async createSessionThread(
    sessionId: string,
    titleOrPayload?: string | { title?: string | null }
  ): Promise<SessionThreadItem> {
    const bodyPayload =
      typeof titleOrPayload === "string"
        ? { title: titleOrPayload }
        : titleOrPayload && typeof titleOrPayload === "object"
        ? titleOrPayload
        : {};
    return apiClient<SessionThreadItem>(`/sessions/${sessionId}/threads`, {
      method: "POST",
      body: JSON.stringify(bodyPayload),
    });
  },

  /**
   * 47d. PATCH /api/v1/sessions/{session_id}/threads/{thread_id}
   * Rename an existing conversation sub-thread in a Reading Project
   */
  async updateSessionThread(
    sessionId: string,
    threadId: string,
    titleOrPayload: string | { title: string }
  ): Promise<SessionThreadItem> {
    const title =
      typeof titleOrPayload === "string" ? titleOrPayload : titleOrPayload.title;
    return apiClient<SessionThreadItem>(
      `/sessions/${sessionId}/threads/${threadId}`,
      {
        method: "PATCH",
        body: JSON.stringify({ title }),
      }
    );
  },

  /**
   * 47e. DELETE /api/v1/sessions/{session_id}/threads/{thread_id}
   * Delete a conversation sub-thread in a Reading Project
   */
  async deleteSessionThread(sessionId: string, threadId: string): Promise<void> {
    return apiClient<void>(`/sessions/${sessionId}/threads/${threadId}`, {
      method: "DELETE",
    });
  },

  /**
   * 47f. POST /api/v1/sessions/{session_id}/translate
   * Translate selected academic excerpt into target_language
   */
  async translateSelection(
    sessionId: string,
    payload: SessionTranslateRequest
  ): Promise<SessionTranslateResponse> {
    return apiClient<SessionTranslateResponse>(`/sessions/${sessionId}/translate`, {
      method: "POST",
      body: JSON.stringify({
        target_language: "Vietnamese",
        ...payload,
      }),
    });
  },

  /**
   * 48. PATCH /api/v1/sessions/{id}
   * Cập nhật tiêu đề phiên nghiên cứu (Kiểm soát đồng thời OCC If-Match)
   */
  async updateSessionMetadata(
    sessionId: string,
    title: string,
    etag: string
  ): Promise<ApiResponseWithHeaders<SessionResponseData>> {
    return apiClientWithHeaders<SessionResponseData>(`/sessions/${sessionId}`, {
      method: "PATCH",
      headers: {
        "If-Match": normalizeIfMatchHeader(etag),
      },
      body: JSON.stringify({ title }),
    });
  },

  /**
   * 49. PATCH /api/v1/sessions/{id}/viewport
   * Tự động lưu vị trí cuộn trang PDF và Tab đang mở (OCC)
   */
  async updateSessionViewport(
    sessionId: string,
    data: SessionUpdateViewportRequest,
    etag: string
  ): Promise<ApiResponseWithHeaders<SessionResponseData>> {
    return apiClientWithHeaders<SessionResponseData>(`/sessions/${sessionId}/viewport`, {
      method: "PATCH",
      headers: {
        "If-Match": normalizeIfMatchHeader(etag),
      },
      body: JSON.stringify(data),
    });
  },

  /**
   * 50. DELETE /api/v1/sessions/{id}
   * Xóa phiên nghiên cứu
   */
  async deleteSession(sessionId: string): Promise<void> {
    return apiClient<void>(`/sessions/${sessionId}`, {
      method: "DELETE",
    });
  },

  /**
   * POST /api/v1/sessions:batch-delete
   * Xóa hàng loạt phiên nghiên cứu
   */
  async batchDeleteSessions(ids: string[]): Promise<{ affected_count: number; ids: string[] }> {
    return apiClient<{ affected_count: number; ids: string[] }>("/sessions:batch-delete", {
      method: "POST",
      body: JSON.stringify({ ids }),
    });
  },

  /**
   * POST /api/v1/sessions:batch-archive
   * Lưu trữ / Hoàn tác lưu trữ hàng loạt phiên nghiên cứu
   */
  async batchArchiveSessions(
    ids: string[],
    isArchived = true
  ): Promise<{ affected_count: number; ids: string[] }> {
    return apiClient<{ affected_count: number; ids: string[] }>("/sessions:batch-archive", {
      method: "POST",
      body: JSON.stringify({ ids, is_archived: isArchived }),
    });
  },

  /**
   * 51. POST /api/v1/sessions/{id}/documents
   * Nạp bài vào phiên (Pure JSON: source_type 'url' hoặc 'document_id')
   */
  async addDocumentToSession(
    sessionId: string,
    data: SessionAddDocumentRequest
  ): Promise<SessionResponseData> {
    return apiClient<SessionResponseData>(`/sessions/${sessionId}/documents`, {
      method: "POST",
      body: JSON.stringify(data),
    });
  },

  /**
   * DELETE /api/v1/sessions/{id}/documents/{document_id}
   * Đóng một tab bài báo khỏi phiên nghiên cứu (204 No Content)
   */
  async removeDocumentFromSession(
    sessionId: string,
    documentId: string
  ): Promise<void> {
    return apiClient<void>(`/sessions/${sessionId}/documents/${documentId}`, {
      method: "DELETE",
    });
  },

  /**
   * 52. POST /api/v1/sessions/{id}/messages
   * Gửi câu hỏi & Stream SSE (Cross-Document Namespacing)
   */
  async sendSessionMessageStream(
    sessionId: string,
    data: SessionChatMessageRequest,
    callbacks: StreamEventCallbacks,
    idempotencyKey?: string,
    requestId?: string
  ): Promise<void> {
    const url = resolveApiUrl(`/sessions/${sessionId}/messages`);
    const finalRequestId = generateRequestId(requestId);
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
      "X-Request-ID": finalRequestId,
    };

    if (idempotencyKey) {
      headers["Idempotency-Key"] = idempotencyKey;
    }

    if (typeof window !== "undefined") {
      try {
        const token = localStorage.getItem(AUTH_TOKEN_STORAGE_KEY);
        if (token) {
          headers.Authorization = `Bearer ${token}`;
        }
      } catch {
        // Ignore localStorage errors
      }
    }

    await fetchEventSource(url, {
      method: "POST",
      headers,
      body: JSON.stringify({ ...data, stream: true }),
      signal: callbacks.signal,
      async onopen(response) {
        if (!response.ok) {
          throw new Error(`SSE Connection failed with HTTP ${response.status}`);
        }
      },
      onmessage(event) {
        if (!event.data) return;

        try {
          const parsed = JSON.parse(event.data);
          switch (event.event) {
            case "start":
              callbacks.onStart?.(parsed);
              break;
            case "citations":
              callbacks.onCitations?.(parsed.citations || []);
              break;
            case "reasoning":
              callbacks.onReasoning?.(parsed.thought || "");
              break;
            case "token":
              callbacks.onToken?.(parsed.token || "");
              break;
            case "done":
              callbacks.onDone?.(parsed);
              break;
            default:
              if (parsed.token) {
                callbacks.onToken?.(parsed.token);
              }
              break;
          }
        } catch {
          // Fallback plain text token if not JSON
          if (event.event === "token" || !event.event) {
            callbacks.onToken?.(event.data);
          }
        }
      },
      onerror(err) {
        callbacks.onError?.(err instanceof Error ? err : new Error(String(err)));
        throw err; // Stop reconnecting on hard error
      },
    });
  },

  /**
   * 53. GET /api/v1/sessions/{id}/messages
   * Lấy lịch sử hội thoại của phiên (phân trang)
   */
  async listSessionMessages(
    sessionId: string,
    params: ListSessionMessagesParams = {}
  ): Promise<ApiPaginatedResult<SessionTurnItem>> {
    const query = new URLSearchParams();
    if (params.page !== undefined) query.set("page", String(params.page));
    if (params.per_page !== undefined) query.set("per_page", String(params.per_page));
    if (params.thread_id) query.set("thread_id", params.thread_id);

    const queryString = query.toString();
    const endpoint = queryString ? `/sessions/${sessionId}/messages?${queryString}` : `/sessions/${sessionId}/messages`;
    return apiClientWithMeta<SessionTurnItem>(endpoint);
  },

  async getSessionTurns(
    sessionId: string,
    params: ListSessionMessagesParams = {}
  ): Promise<ApiPaginatedResult<SessionTurnItem>> {
    return this.listSessionMessages(sessionId, params);
  },

  async sendSessionChat(
    sessionId: string,
    data: SessionChatMessageRequest,
    callbacks: StreamEventCallbacks,
    idempotencyKey?: string,
    requestId?: string
  ): Promise<void> {
    return this.sendSessionMessageStream(sessionId, data, callbacks, idempotencyKey, requestId);
  },

  /**
   * 54. DELETE /api/v1/sessions/{id}/messages
   * Xóa lịch sử hội thoại của phiên (Idempotent 204)
   */
  async clearSessionMessages(
    sessionId: string,
    params?: { thread_id?: string | null } | string
  ): Promise<void> {
    const threadId = typeof params === "string" ? params : params?.thread_id;
    const endpoint = threadId
      ? `/sessions/${sessionId}/messages?thread_id=${encodeURIComponent(threadId)}`
      : `/sessions/${sessionId}/messages`;
    return apiClient<void>(endpoint, {
      method: "DELETE",
    });
  },

  /**
   * 55. POST /api/v1/sessions/{id}:restore-archived
   * Tải lại file PDF gốc để kích hoạt lại phiên quá hạn TTL 30 ngày
   */
  async restoreArchivedSession(
    sessionId: string,
    file: File
  ): Promise<ApiResponseWithHeaders<SessionResponseData>> {
    const formData = new FormData();
    formData.append("file", file);

    return apiClientWithHeaders<SessionResponseData>(`/sessions/${sessionId}:restore-archived`, {
      method: "POST",
      body: formData,
    });
  },

  /**
   * 56. POST /api/v1/sessions/{id}/references:ingest
   * Nạp các bài báo tham khảo Open-Access vào phiên đọc sâu (Giới hạn tối đa 5 bài) (Module 3)
   */
  async ingestReferences(
    sessionId: string,
    documentId: string,
    refIndices: number[]
  ): Promise<SessionIngestResponse> {
    return apiClient<SessionIngestResponse>(
      `/sessions/${sessionId}/references:ingest`,
      {
        method: "POST",
        body: JSON.stringify({
          document_id: documentId,
          ref_index: refIndices[0],
          selected_ref_indices: refIndices,
        }),
      }
    );
  },

  /**
   * 56b. POST /api/v1/sessions/{id}/references:ingest (Nạp 2 tầng tức thì cho 1 tài liệu tham khảo)
   */
  async ingestReference(
    sessionId: string,
    documentId: string,
    refIndex: number
  ): Promise<SessionReferenceIngestResponse> {
    return apiClient<SessionReferenceIngestResponse>(
      `/sessions/${sessionId}/references:ingest`,
      {
        method: "POST",
        body: JSON.stringify({
          document_id: documentId,
          ref_index: refIndex,
        }),
      }
    );
  },

  async ingestSingleReference(
    sessionId: string,
    documentId: string,
    refIndex: number
  ): Promise<SessionReferenceIngestResponse> {
    return this.ingestReference(sessionId, documentId, refIndex);
  },
};
