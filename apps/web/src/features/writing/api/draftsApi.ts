import { fetchEventSource } from "@microsoft/fetch-event-source";
import {
  apiClient,
  apiClientWithMeta,
  apiClientBlob,
  resolveApiUrl,
  type ApiPaginatedResult,
} from "@/lib/api-client";
import { AUTH_TOKEN_STORAGE_KEY } from "@/features/auth/stores/useAuthStore";
import type {
  QueuedQuoteItem,
  SourceAttributionItem,
} from "@/components/shared/chat";
import type {
  Draft,
  CreateDraftRequest,
  UpdateDraftRequest,
  CompileDraftResponse,
  DraftAssistRequest,
  DraftAssistResponse,
  CreateDraftAssetRequest,
  DraftAsset,
  DraftAssetListResponse,
  SyncTexForwardResult,
  SyncTexInverseResult,
  DraftThreadResponse,
  DraftMessageItem,
  TimelineEventItem,
  WorkspaceFileNode,
  WorkspaceFileContent,
  WorkspaceSkillMetadata,
} from "../types";

export const draftsApi = {
  /**
   * POST /api/v1/drafts
   * Create a new research writing draft.
   */
  async createDraft(request: CreateDraftRequest): Promise<Draft> {
    return apiClient<Draft>("/drafts", {
      method: "POST",
      body: JSON.stringify(request),
    });
  },

  /**
   * GET /api/v1/drafts
   * List paginated research writing drafts for current user.
   */
  async listDrafts(
    page: number = 1,
    perPage: number = 20
  ): Promise<ApiPaginatedResult<Draft>> {
    const searchParams = new URLSearchParams({
      page: String(page),
      per_page: String(perPage),
    });

    const endpoint = `/drafts?${searchParams.toString()}`;
    return apiClientWithMeta<Draft>(endpoint, {
      method: "GET",
    });
  },


  /**
   * GET /api/v1/drafts/{id}
   * Retrieve full draft details by ID.
   */
  async getDraft(id: string): Promise<Draft> {
    return apiClient<Draft>(`/drafts/${id}`, {
      method: "GET",
    });
  },

  /**
   * PUT /api/v1/drafts/{id}
   * Update draft with Optimistic Concurrency Control (OCC).
   */
  async updateDraft(
    id: string,
    request: UpdateDraftRequest,
    ifMatch?: string
  ): Promise<Draft> {
    const etag = ifMatch
      ? ifMatch.startsWith('"')
        ? ifMatch
        : `"${ifMatch}"`
      : `"v${request.version}"`;
    return apiClient<Draft>(`/drafts/${id}`, {
      method: "PUT",
      headers: {
        "If-Match": etag,
      },
      body: JSON.stringify(request),
    });
  },

  /**
   * DELETE /api/v1/drafts/{id}
   * Delete draft permanently.
   */
  async deleteDraft(id: string): Promise<void> {
    return apiClient<void>(`/drafts/${id}`, {
      method: "DELETE",
    });
  },

  /**
   * POST /api/v1/drafts/{id}/compile
   * Trigger sandboxed LaTeX compilation with Agentic self-healing.
   */
  async compileDraft(id: string): Promise<CompileDraftResponse> {
    return apiClient<CompileDraftResponse>(`/drafts/${id}/compile`, {
      method: "POST",
    });
  },

  /**
   * URL for live PDF preview iframe/canvas.
   */
  getPreviewPdfUrl(id: string): string {
    return resolveApiUrl(`/drafts/${id}/preview.pdf`);
  },

  /**
   * GET /api/v1/drafts/{id}/preview.pdf
   * Fetch rendered PDF preview blob.
   */
  async getPreviewPdfBlob(id: string): Promise<Blob> {
    return apiClientBlob(`/drafts/${id}/preview.pdf`);
  },

  /**
   * POST /api/v1/drafts/{id}/assist
   * Request AI writing assist suggestions without directly overwriting the draft.
   */
  async assistDraft(
    id: string,
    request: DraftAssistRequest
  ): Promise<DraftAssistResponse> {
    return apiClient<DraftAssistResponse>(`/drafts/${id}/assist`, {
      method: "POST",
      body: JSON.stringify(request),
    });
  },

  /**
   * POST /api/v1/drafts/{id}:export-bundle
   * Download camera-ready academic submission bundle (.zip).
   */
  async exportBundle(id: string): Promise<Blob> {
    return apiClientBlob(`/drafts/${id}:export-bundle`, {
      method: "POST",
    });
  },

  /**
   * GET /api/v1/drafts/{id}/assets
   * Retrieve list of academic assets associated with the draft.
   */
  async listAssets(id: string): Promise<DraftAssetListResponse> {
    return apiClient<DraftAssetListResponse>(`/drafts/${id}/assets`, {
      method: "GET",
    });
  },

  /**
   * POST /api/v1/drafts/{id}/assets
   * Register or upload a draft asset.
   */
  async createAsset(
    id: string,
    request: CreateDraftAssetRequest
  ): Promise<DraftAsset> {
    return apiClient<DraftAsset>(`/drafts/${id}/assets`, {
      method: "POST",
      body: JSON.stringify(request),
    });
  },

  /**
   * POST /api/v1/drafts/{id}/synctex:forward
   * Forward search: source line -> PDF coordinates.
   */
  async synctexForward(
    id: string,
    file: string = "main.tex",
    line: number,
    col: number = 1
  ): Promise<SyncTexForwardResult> {
    const data = await apiClient<{
      page: number;
      h?: number;
      v?: number;
      x?: number;
      y?: number;
      width: number;
      height: number;
    }>(`/drafts/${id}/synctex:forward`, {
      method: "POST",
      body: JSON.stringify({ file, line, column: col }),
    });
    return {
      page: data.page,
      x: data.x ?? data.h ?? 0,
      y: data.y ?? data.v ?? 0,
      width: data.width,
      height: data.height,
    };
  },

  /**
   * POST /api/v1/drafts/{id}/synctex:inverse
   * Inverse search: PDF page & point click -> source file and line.
   */
  async synctexInverse(
    id: string,
    page: number,
    x: number,
    y: number
  ): Promise<SyncTexInverseResult> {
    const data = await apiClient<{
      file: string;
      line: number;
      column?: number;
      col?: number;
    }>(`/drafts/${id}/synctex:inverse`, {
      method: "POST",
      body: JSON.stringify({ page, x, y }),
    });
    return {
      file: data.file,
      line: data.line,
      col: data.col ?? data.column ?? 1,
    };
  },

  /**
   * POST /api/v1/drafts/{id}/compile:clear-cache
   * Clear sandbox cache and perform clean compilation.
   */
  async recompileClearCache(id: string): Promise<CompileDraftResponse> {
    return apiClient<CompileDraftResponse>(`/drafts/${id}/compile:clear-cache`, {
      method: "POST",
    });
  },

  /**
   * POST /api/v1/drafts/{id}:undo
   * Undo AI modifications and restore previous snapshot.
   */
  async undoDraft(id: string): Promise<Draft> {
    return apiClient<Draft>(`/drafts/${id}:undo`, {
      method: "POST",
    });
  },

  /**
   * GET /api/v1/drafts/{id}/threads
   * List conversation threads for a writing draft.
   */
  async listDraftThreads(draftId: string): Promise<DraftThreadResponse[]> {
    return apiClient<DraftThreadResponse[]>(`/drafts/${draftId}/threads`, {
      method: "GET",
    });
  },

  /**
   * POST /api/v1/drafts/{id}/threads
   * Create a new conversation thread for a writing draft.
   */
  async createDraftThread(
    draftId: string,
    title?: string
  ): Promise<DraftThreadResponse> {
    return apiClient<DraftThreadResponse>(`/drafts/${draftId}/threads`, {
      method: "POST",
      body: JSON.stringify(title ? { title } : {}),
    });
  },

  /**
   * PATCH /api/v1/drafts/{id}/threads/{thread_id}
   * Rename a conversation thread for a writing draft.
   */
  async renameDraftThread(
    draftId: string,
    threadId: string,
    title: string
  ): Promise<DraftThreadResponse> {
    return apiClient<DraftThreadResponse>(
      `/drafts/${draftId}/threads/${threadId}`,
      {
        method: "PATCH",
        body: JSON.stringify({ title }),
      }
    );
  },

  /**
   * GET /api/v1/drafts/{id}/threads/{thread_id}/messages
   * List persisted messages for a specific draft conversation thread.
   */
  async listThreadMessages(
    draftId: string,
    threadId: string
  ): Promise<DraftMessageItem[]> {
    return apiClient<DraftMessageItem[]>(
      `/drafts/${draftId}/threads/${threadId}/messages`,
      {
        method: "GET",
      }
    );
  },

  /**
   * POST /api/v1/drafts/{id}/chat:stream
   * Stream unbuffered SSE responses for AI Co-Author assistant.
   */
  async streamDraftChat(
    id: string,
    prompt: string,
    callbacks: {
      onToken?: (token: string) => void;
      onBadge?: (badge: string) => void;
      onReasoning?: (text: string) => void;
      onReasoningDone?: (payload: { duration_seconds?: number }) => void;
      onTimelineItem?: (item: TimelineEventItem) => void;
      onWorkspaceSync?: (sync: {
        created_files?: string[];
        updated_files?: string[];
        deleted_files?: string[];
      }) => void;
      onCompileAttempt?: (payload: { attempt: number; success: boolean }) => void;
      onComplete?: (data: {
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
      onThreadCreated?: (payload: {
        thread_id: string;
        title: string;
        workspace_type?: string;
      }) => void;
      signal?: AbortSignal;
      model?: string;
      reasoningEffort?: string;
      threadId?: string | null;
      thread_id?: string | null;
      create_new_thread?: boolean;
      active_skill?: string | null;
      mentions?: string[];
      quotes?: QueuedQuoteItem[];
      attachment_ids?: string[];
    },
    options?: {
      model?: string;
      reasoningEffort?: string;
      threadId?: string | null;
      thread_id?: string | null;
      create_new_thread?: boolean;
      active_skill?: string | null;
      mentions?: string[];
      quotes?: QueuedQuoteItem[];
      attachment_ids?: string[];
      onCompileAttempt?: (payload: { attempt: number; success: boolean }) => void;
      onThreadCreated?: (payload: {
        thread_id: string;
        title: string;
        workspace_type?: string;
      }) => void;
    }
  ): Promise<void> {
    const url = resolveApiUrl(`/drafts/${id}/chat:stream`);
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
    };

    try {
      const token =
        typeof window !== "undefined"
          ? localStorage.getItem(AUTH_TOKEN_STORAGE_KEY)
          : null;
      if (token) {
        headers.Authorization = `Bearer ${token}`;
      }
    } catch {
      // Ignore storage errors
    }

    const effectiveModel = options?.model ?? callbacks.model;
    const effectiveReasoningEffort = options?.reasoningEffort ?? callbacks.reasoningEffort;
    const effectiveThreadId =
      options?.thread_id ??
      options?.threadId ??
      callbacks.thread_id ??
      callbacks.threadId;
    const effectiveCreateNewThread =
      options?.create_new_thread ?? callbacks.create_new_thread;
    const effectiveActiveSkill =
      options?.active_skill ?? callbacks.active_skill;
    const effectiveMentions =
      options?.mentions ?? callbacks.mentions;
    const effectiveQuotes =
      options?.quotes ?? callbacks.quotes;
    const effectiveAttachmentIds =
      options?.attachment_ids ?? callbacks.attachment_ids;

    const bodyPayload: Record<string, any> = {
      prompt,
      message: prompt,
    };
    if (effectiveModel) {
      bodyPayload.model = effectiveModel;
    }
    if (effectiveReasoningEffort) {
      bodyPayload.reasoning_effort = effectiveReasoningEffort;
    }
    if (effectiveThreadId) {
      bodyPayload.thread_id = effectiveThreadId;
    }
    if (effectiveCreateNewThread !== undefined) {
      bodyPayload.create_new_thread = effectiveCreateNewThread;
    }
    if (effectiveActiveSkill) {
      bodyPayload.active_skill = effectiveActiveSkill;
    }
    if (Array.isArray(effectiveMentions) && effectiveMentions.length > 0) {
      bodyPayload.mentions = effectiveMentions;
    }
    if (Array.isArray(effectiveQuotes) && effectiveQuotes.length > 0) {
      bodyPayload.quotes = effectiveQuotes;
    }
    if (Array.isArray(effectiveAttachmentIds) && effectiveAttachmentIds.length > 0) {
      bodyPayload.attachment_ids = effectiveAttachmentIds;
    }

    let hasStreamedTokens = false;
    let streamTerminatedCleanly = false;

    await fetchEventSource(url, {
      method: "POST",
      headers,
      body: JSON.stringify(bodyPayload),
      signal: callbacks.signal,
      openWhenHidden: true,
      async onopen(response) {
        if (!response.ok) {
          throw new Error(`SSE Connection failed with HTTP ${response.status}`);
        }
      },
      onmessage(event) {
        if (!event.data) return;
        try {
          const parsed = JSON.parse(event.data);
          const evName = event.event || parsed.type || parsed.event;

          // Multi-thread notification
          if (evName === "thread") {
            const threadPayload = {
              thread_id:
                parsed.thread_id ||
                parsed.data?.thread_id ||
                parsed.id ||
                parsed.data?.id,
              title: parsed.title || parsed.data?.title || "",
              workspace_type:
                parsed.workspace_type || parsed.data?.workspace_type || "writing",
            };
            callbacks.onThreadCreated?.(threadPayload);
            options?.onThreadCreated?.(threadPayload);
          }

          // Reasoning trace detection
          if (evName === "reasoning" || evName === "thought") {
            const rawReasoning =
              typeof parsed === "string"
                ? parsed
                : (parsed.content ??
                  parsed.text ??
                  parsed.delta ??
                  parsed.thought ??
                  parsed.reasoning ??
                  parsed.message ??
                  parsed.data?.content ??
                  parsed.data?.text ??
                  parsed.data?.thought ??
                  parsed.data?.reasoning ??
                  parsed.data?.delta);
            const reasoningText = typeof rawReasoning === "string" ? rawReasoning : "";
            if (reasoningText !== "") {
              callbacks.onReasoning?.(reasoningText);
            }
          }

          // Reasoning completion detection
          if (evName === "reasoning_done") {
            const durationSeconds =
              parsed.duration_seconds ??
              parsed.data?.duration_seconds ??
              parsed.duration ??
              parsed.data?.duration;
            callbacks.onReasoningDone?.({
              duration_seconds:
                typeof durationSeconds === "number" ? durationSeconds : undefined,
            });
          }

          // Timeline items (agent explorer & actuator steps)
          if (evName === "timeline_item") {
            const itemData = parsed.data || parsed;
            if (itemData && itemData.id) {
              callbacks.onTimelineItem?.(itemData as TimelineEventItem);
            }
          }

          // Workspace file mutations synchronization
          if (evName === "workspace_sync") {
            const syncData = parsed.data || parsed;
            callbacks.onWorkspaceSync?.(syncData);
          }

          // Compilation attempt notification
          if (evName === "compile_attempt") {
            const compileData = parsed.data || parsed;
            const compilePayload = {
              attempt:
                typeof compileData.attempt === "number"
                  ? compileData.attempt
                  : Number(compileData.attempt ?? 1),
              success: Boolean(compileData.success),
            };
            callbacks.onCompileAttempt?.(compilePayload);
            options?.onCompileAttempt?.(compilePayload);
          }

          // Badge detection
          if (evName === "thinking" || evName === "status" || evName === "badge") {
            const badgeText = parsed.badge || parsed.message || parsed.status || parsed.data?.message;
            if (badgeText) {
              callbacks.onBadge?.(badgeText);
            }
          } else if (evName === "tool_start") {
            const toolName = parsed.name || parsed.data?.name;
            if (toolName === "query_library_graph_rag") {
              callbacks.onBadge?.("🔍 Tra cứu GraphRAG");
            } else if (toolName === "edit_latex_files") {
              callbacks.onBadge?.("✍️ Cập nhật mã nguồn");
            } else if (toolName === "compile_latex_e2b") {
              callbacks.onBadge?.("⚙️ Biên dịch E2B");
            } else if (toolName) {
              callbacks.onBadge?.(`⚙️ ${toolName}`);
            }
          }

          // Token emission
          if (evName === "token" || evName === "delta") {
            const rawDelta =
              typeof parsed === "string"
                ? parsed
                : parsed.content ??
                  parsed.text ??
                  parsed.delta ??
                  parsed.token ??
                  parsed.message ??
                  parsed.data?.content ??
                  parsed.data?.text ??
                  parsed.data?.delta ??
                  parsed.data?.token;
            const tokenStr = typeof rawDelta === "string" ? rawDelta : "";
            if (tokenStr !== "") {
              hasStreamedTokens = true;
              callbacks.onToken?.(tokenStr);
            }
          } else if (parsed.token) {
            hasStreamedTokens = true;
            callbacks.onToken?.(parsed.token);
          }

          // Completion
          if (evName === "done") {
            streamTerminatedCleanly = true;
            const payload =
              parsed.data && typeof parsed.data === "object"
                ? { ...parsed, ...parsed.data }
                : parsed;
            const answer =
              payload.final_answer ??
              payload.answer ??
              parsed.final_answer ??
              parsed.answer;
            if (!hasStreamedTokens && answer) {
              callbacks.onToken?.(answer);
            }
            callbacks.onComplete?.(payload);
          }

          // Post-done async follow-up suggestions
          if (evName === "follow_ups") {
            const payload =
              parsed.data && typeof parsed.data === "object"
                ? { ...parsed, ...parsed.data }
                : parsed;
            callbacks.onFollowUps?.(payload);
          }

          // Error
          if (evName === "error") {
            streamTerminatedCleanly = true;
            callbacks.onError?.(parsed);
          }
        } catch {
          if (event.data) {
            hasStreamedTokens = true;
            callbacks.onToken?.(event.data);
          }
        }
      },
      onclose() {
        if (!streamTerminatedCleanly && !callbacks.signal?.aborted) {
          throw new Error("SSE stream closed unexpectedly before completion.");
        }
      },
      onerror(err) {
        // Firefox can throw TypeError("Error in input stream") when the HTTP/1.1 chunked
        // SSE connection closes immediately after `done` or when aborted by the user.
        if (streamTerminatedCleanly || callbacks.signal?.aborted) {
          const abortErr = new Error("SSE stream already terminated");
          abortErr.name = "AbortError";
          throw abortErr;
        }
        callbacks.onError?.(err);
        throw err;
      },
    });
  },

  /**
   * POST /api/v1/drafts/{id}/chat:stream
   * Stream unbuffered SSE responses for AI Co-Author assistant (alias for streamDraftChat).
   */
  async streamCoauthorChat(
    id: string,
    prompt: string,
    callbacks: {
      onToken?: (token: string) => void;
      onBadge?: (badge: string) => void;
      onReasoning?: (text: string) => void;
      onReasoningDone?: (payload: { duration_seconds?: number }) => void;
      onTimelineItem?: (item: TimelineEventItem) => void;
      onWorkspaceSync?: (sync: {
        created_files?: string[];
        updated_files?: string[];
        deleted_files?: string[];
      }) => void;
      onCompileAttempt?: (payload: { attempt: number; success: boolean }) => void;
      onComplete?: (data: {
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
      onThreadCreated?: (payload: {
        thread_id: string;
        title: string;
        workspace_type?: string;
      }) => void;
      signal?: AbortSignal;
      model?: string;
      reasoningEffort?: string;
      threadId?: string | null;
      thread_id?: string | null;
      create_new_thread?: boolean;
      active_skill?: string | null;
      mentions?: string[];
      quotes?: QueuedQuoteItem[];
      attachment_ids?: string[];
    },
    options?: {
      model?: string;
      reasoningEffort?: string;
      threadId?: string | null;
      thread_id?: string | null;
      create_new_thread?: boolean;
      active_skill?: string | null;
      mentions?: string[];
      quotes?: QueuedQuoteItem[];
      attachment_ids?: string[];
      onCompileAttempt?: (payload: { attempt: number; success: boolean }) => void;
      onThreadCreated?: (payload: {
        thread_id: string;
        title: string;
        workspace_type?: string;
      }) => void;
    }
  ): Promise<void> {
    return options !== undefined
      ? this.streamDraftChat(id, prompt, callbacks, options)
      : this.streamDraftChat(id, prompt, callbacks);
  },

  /**
   * GET /api/v1/drafts/{id}/files
   * List files and folders in workspace.
   */
  async listWorkspaceFiles(id: string): Promise<WorkspaceFileNode[]> {
    return apiClient<WorkspaceFileNode[]>(`/drafts/${id}/files`, {
      method: "GET",
    });
  },

  /**
   * GET /api/v1/drafts/{id}/files/content?path={path}
   * Get text content of a workspace file.
   */
  async getWorkspaceFileContent(
    id: string,
    path: string
  ): Promise<WorkspaceFileContent> {
    const searchParams = new URLSearchParams({ path });
    return apiClient<WorkspaceFileContent>(
      `/drafts/${id}/files/content?${searchParams.toString()}`,
      {
        method: "GET",
      }
    );
  },

  /**
   * GET /api/v1/drafts/{id}/files/raw?path={path}
   * Retrieve binary/raw file content as a Blob.
   */
  async getWorkspaceRawBlob(id: string, path: string): Promise<Blob> {
    const searchParams = new URLSearchParams({ path });
    return apiClientBlob(`/drafts/${id}/files/raw?${searchParams.toString()}`, {
      method: "GET",
    });
  },

  /**
   * PUT /api/v1/drafts/{id}/files/content
   * Save or overwrite content of a workspace file.
   */
  async saveWorkspaceFileContent(
    id: string,
    path: string,
    content: string
  ): Promise<WorkspaceFileContent> {
    return apiClient<WorkspaceFileContent>(`/drafts/${id}/files/content`, {
      method: "PUT",
      body: JSON.stringify({ path, content }),
    });
  },

  /**
   * POST /api/v1/drafts/{id}/files/mkdir
   * Create a directory in workspace.
   */
  async createWorkspaceFolder(
    id: string,
    path: string
  ): Promise<WorkspaceFileNode> {
    return apiClient<WorkspaceFileNode>(`/drafts/${id}/files/mkdir`, {
      method: "POST",
      body: JSON.stringify({ path }),
    });
  },

  /**
   * POST /api/v1/drafts/{id}/files/rename
   * Rename or move a workspace file or directory.
   */
  async renameWorkspaceEntry(
    id: string,
    oldPath: string,
    newPath: string
  ): Promise<WorkspaceFileNode> {
    return apiClient<WorkspaceFileNode>(`/drafts/${id}/files/rename`, {
      method: "POST",
      body: JSON.stringify({ old_path: oldPath, new_path: newPath }),
    });
  },

  /**
   * DELETE /api/v1/drafts/{id}/files?path={path}
   * Delete a file or directory in workspace.
   */
  async deleteWorkspaceEntry(id: string, path: string): Promise<void> {
    const searchParams = new URLSearchParams({ path });
    return apiClient<void>(`/drafts/${id}/files?${searchParams.toString()}`, {
      method: "DELETE",
    });
  },

  /**
   * POST /api/v1/drafts/{id}/files:copy
   * Copy a file or directory in workspace.
   */
  async copyWorkspaceEntry(
    id: string,
    sourcePath: string,
    targetPath: string
  ): Promise<WorkspaceFileNode> {
    return apiClient<WorkspaceFileNode>(`/drafts/${id}/files:copy`, {
      method: "POST",
      body: JSON.stringify({ source_path: sourcePath, target_path: targetPath }),
    });
  },

  /**
   * POST /api/v1/drafts/{id}/workspace/upload
   * Upload external file or zip archive to workspace directory via multipart form.
   */
  async uploadWorkspaceFile(
    id: string,
    file: File,
    targetDir: string = ""
  ): Promise<WorkspaceFileNode[]> {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("target_dir", targetDir);
    return apiClient<WorkspaceFileNode[]>(`/drafts/${id}/workspace/upload`, {
      method: "POST",
      body: formData,
    });
  },

  /**
   * GET /api/v1/drafts/{id}/skills
   * List available built-in and workspace skills for the draft.
   */
  async listWorkspaceSkills(id: string): Promise<WorkspaceSkillMetadata[]> {
    return apiClient<WorkspaceSkillMetadata[]>(`/drafts/${id}/skills`, {
      method: "GET",
    });
  },
};

