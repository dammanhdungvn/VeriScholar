import { fetchEventSource } from "@microsoft/fetch-event-source";
import { apiClient, generateRequestId, resolveApiUrl } from "@/lib/api-client";
import { AUTH_TOKEN_STORAGE_KEY } from "@/features/auth/stores/useAuthStore";
import type { TimelineEventItem } from "@/components/shared/chat/ExecutionTimeline";
import type {
  LessonFolderCreateRequest,
  LessonFolderResponse,
  LessonFolderUpdateRequest,
  ListStudyLessonsParams,
  PaperScratchpadResponse,
  PaperScratchpadUpdateRequest,
  StudyChatStreamRequest,
  StudyLessonCreateRequest,
  StudyLessonResponse,
  StudyLessonUpdateRequest,
  StudyMessageResponse,
  StudyStreamCallbacks,
  StudyStreamCitationsEvent,
  StudyStreamDoneEvent,
  StudyStreamErrorEvent,
  StudyStreamFollowUpsEvent,
  StudyStreamThinkingEvent,
  StudyStreamTitleEvent,
  StudyStreamTokenEvent,
  StudyThreadCreateRequest,
  StudyThreadResponse,
  StudyThreadUpdateRequest,
} from "@/types/study";

export const studyApi = {
  // ==========================================================================
  // Paper Scratchpads
  // ==========================================================================

  async getScratchpad(documentId: string): Promise<PaperScratchpadResponse> {
    return apiClient<PaperScratchpadResponse>(`/study/scratchpads/${documentId}`);
  },

  async upsertScratchpad(
    documentId: string,
    data: PaperScratchpadUpdateRequest
  ): Promise<PaperScratchpadResponse> {
    return apiClient<PaperScratchpadResponse>(`/study/scratchpads/${documentId}`, {
      method: "PUT",
      body: JSON.stringify(data),
    });
  },

  // ==========================================================================
  // Lesson Folders
  // ==========================================================================

  async listFolders(): Promise<LessonFolderResponse[]> {
    return apiClient<LessonFolderResponse[]>("/study/folders");
  },

  async createFolder(data: LessonFolderCreateRequest): Promise<LessonFolderResponse> {
    return apiClient<LessonFolderResponse>("/study/folders", {
      method: "POST",
      body: JSON.stringify(data),
    });
  },

  async updateFolder(
    folderId: string,
    data: LessonFolderUpdateRequest
  ): Promise<LessonFolderResponse> {
    return apiClient<LessonFolderResponse>(`/study/folders/${folderId}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    });
  },

  async deleteFolder(folderId: string): Promise<void> {
    return apiClient<void>(`/study/folders/${folderId}`, {
      method: "DELETE",
    });
  },

  // ==========================================================================
  // Study Lessons
  // ==========================================================================

  async listLessons(params: ListStudyLessonsParams = {}): Promise<StudyLessonResponse[]> {
    const query = new URLSearchParams();
    if (params.folder_id) query.set("folder_id", params.folder_id);
    if (params.format_type) query.set("format_type", params.format_type);
    if (params.q) query.set("q", params.q);
    const qs = query.toString();
    return apiClient<StudyLessonResponse[]>(qs ? `/study/lessons?${qs}` : "/study/lessons");
  },

  async createLesson(data: StudyLessonCreateRequest): Promise<StudyLessonResponse> {
    return apiClient<StudyLessonResponse>("/study/lessons", {
      method: "POST",
      body: JSON.stringify(data),
    });
  },

  async getLesson(lessonId: string): Promise<StudyLessonResponse> {
    return apiClient<StudyLessonResponse>(`/study/lessons/${lessonId}`);
  },

  async updateLesson(
    lessonId: string,
    data: StudyLessonUpdateRequest
  ): Promise<StudyLessonResponse> {
    return apiClient<StudyLessonResponse>(`/study/lessons/${lessonId}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    });
  },

  async deleteLesson(lessonId: string): Promise<void> {
    return apiClient<void>(`/study/lessons/${lessonId}`, {
      method: "DELETE",
    });
  },

  // ==========================================================================
  // Study Assistant Threads & Dual-Layer RAG Streaming
  // ==========================================================================

  async listThreads(): Promise<StudyThreadResponse[]> {
    return apiClient<StudyThreadResponse[]>("/study/threads");
  },

  async createThread(data?: StudyThreadCreateRequest): Promise<StudyThreadResponse> {
    return apiClient<StudyThreadResponse>("/study/threads", {
      method: "POST",
      body: JSON.stringify(data ?? {}),
    });
  },

  async listThreadMessages(threadId: string): Promise<StudyMessageResponse[]> {
    return apiClient<StudyMessageResponse[]>(`/study/threads/${threadId}/messages`);
  },

  async updateThread(
    threadId: string,
    data: StudyThreadUpdateRequest
  ): Promise<StudyThreadResponse> {
    return apiClient<StudyThreadResponse>(`/study/threads/${threadId}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    });
  },

  async deleteThread(threadId: string): Promise<void> {
    return apiClient<void>(`/study/threads/${threadId}`, {
      method: "DELETE",
    });
  },

  async streamThreadMessage(
    threadId: string,
    payload: StudyChatStreamRequest,
    callbacks: StudyStreamCallbacks = {},
    requestId?: string
  ): Promise<void> {
    let token: string | null = null;
    if (typeof window !== "undefined") {
      try {
        token = localStorage.getItem(AUTH_TOKEN_STORAGE_KEY);
      } catch {
        token = null;
      }
    }

    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
      "X-Request-ID": generateRequestId(requestId),
    };
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }

    const url = resolveApiUrl(`/study/threads/${threadId}/messages:stream`);
    let streamTerminatedCleanly = false;

    await fetchEventSource(url, {
      method: "POST",
      headers,
      body: JSON.stringify(payload),
      signal: callbacks.signal,
      openWhenHidden: true,
      async onopen(response) {
        if (response.ok && response.headers.get("content-type")?.includes("text/event-stream")) {
          return;
        }
        let errMessage = `Study stream failed: ${response.status} ${response.statusText}`;
        try {
          const errJson = (await response.json()) as {
            error?: { message?: string };
            detail?: { message?: string } | string;
          };
          if (errJson?.error?.message) {
            errMessage = errJson.error.message;
          } else if (typeof errJson?.detail === "string") {
            errMessage = errJson.detail;
          } else if (errJson?.detail?.message) {
            errMessage = errJson.detail.message;
          }
        } catch {
          // Ignore non-JSON error payloads
        }
        throw new Error(errMessage);
      },
      onmessage(ev) {
        if (!ev.data) return;
        try {
          const parsed: unknown = JSON.parse(ev.data);
          switch (ev.event) {
            case "thinking":
              callbacks.onThinking?.(parsed as StudyStreamThinkingEvent);
              break;
            case "timeline_item":
              callbacks.onTimelineItem?.(parsed as TimelineEventItem);
              break;
            case "token":
              callbacks.onToken?.(parsed as StudyStreamTokenEvent);
              break;
            case "citations":
              callbacks.onCitations?.(parsed as StudyStreamCitationsEvent);
              break;
            case "title":
              callbacks.onTitle?.(parsed as StudyStreamTitleEvent);
              break;
            case "done":
              streamTerminatedCleanly = true;
              callbacks.onDone?.(parsed as StudyStreamDoneEvent);
              break;
            case "follow_ups":
              callbacks.onFollowUps?.(parsed as StudyStreamFollowUpsEvent);
              break;
            case "error":
              streamTerminatedCleanly = true;
              callbacks.onError?.(parsed as StudyStreamErrorEvent);
              break;
            default:
              break;
          }
        } catch (err) {
          callbacks.onError?.(err instanceof Error ? err : new Error(String(err)));
        }
      },
      onerror(err) {
        if (streamTerminatedCleanly || callbacks.signal?.aborted) {
          const abortErr = new Error("Study SSE stream already terminated");
          abortErr.name = "AbortError";
          throw abortErr;
        }
        callbacks.onError?.(err instanceof Error ? err : new Error(String(err)));
        throw err;
      },
    });
  },
};
