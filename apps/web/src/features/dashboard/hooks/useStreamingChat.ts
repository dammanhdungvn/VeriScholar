import { useState, useRef, useCallback, useEffect } from "react";
import { fetchEventSource } from "@microsoft/fetch-event-source";
import type { ChatMessage, CitationBadgeData } from "@/types/dashboard";
import type { SessionTurnItem } from "@/types/session";
import type {
  FeedbackContextPayload,
  FeedbackSummary,
} from "@/features/feedback/api/feedbackApi";
import { AUTH_TOKEN_STORAGE_KEY } from "@/features/auth/stores/useAuthStore";
import { sessionsApi } from "@/features/sessions/api/sessionsApi";
import { generateRequestId, resolveApiUrl } from "@/lib/api-client";
import {
  useRafStreamBuffer,
  normalizeQuotesMetadata,
  type QueuedQuoteItem,
} from "@/components/shared/chat";
import {
  createSafeObjectUrl,
  mergeAttachmentMetadataWithPreviews,
  normalizeAttachmentsMetadata,
  uploadImageAttachment,
  type UploadedAttachmentItem,
} from "@/features/attachments/api/attachmentsApi";
import { useReaderStore } from "@/features/reader/stores/useReaderStore";
import { useDashboardStore } from "../stores/useDashboardStore";

export interface SendMessageOptions {
  customRequestId?: string;
  targetSessionId?: string;
  threadId?: string | null;
  feedbackContext?: FeedbackContextPayload | null;
  quotes?: QueuedQuoteItem[];
  images?: File[];
}

interface UseStreamingChatOptions {
  activeSessionId?: string;
  onSessionCreated?: (sessionId: string) => void;
}

export function normalizeCitation(raw: unknown): CitationBadgeData {
  const item = (typeof raw === "object" && raw !== null ? raw : {}) as Record<string, unknown>;
  const page = Number(item.page ?? item.page_number ?? 1);
  let bbox: [number, number, number, number, number] = [0, 0, 1, 1, page];

  const rawBoxes = Array.isArray(item.bounding_boxes)
    ? (item.bounding_boxes.filter(
        (b) => Array.isArray(b) && b.length === 5
      ) as [number, number, number, number, number][])
    : [];

  if (Array.isArray(item.bbox) && item.bbox.length === 5) {
    bbox = item.bbox as [number, number, number, number, number];
  } else if (rawBoxes.length > 0) {
    bbox = rawBoxes[0];
  }

  return {
    citation_id: typeof item.citation_id === "string" ? item.citation_id : undefined,
    paper_id: String(item.paper_id ?? item.document_id ?? ""),
    paper_title: String(item.paper_title ?? item.document_title ?? "Tài liệu trích dẫn"),
    page,
    bbox,
    bounding_boxes: rawBoxes.length > 0 ? rawBoxes : [bbox],
    snippet:
      typeof item.snippet === "string"
        ? item.snippet
        : typeof item.content === "string"
        ? item.content
        : undefined,
    concept_name: typeof item.concept_name === "string" ? item.concept_name : undefined,
    content: typeof item.content === "string" ? item.content : undefined,
  };
}

function normalizeFollowUpSuggestions(raw: unknown): string[] | undefined {
  if (!Array.isArray(raw)) return undefined;
  const cleaned = raw
    .filter((item): item is string => typeof item === "string")
    .map((item) => item.trim())
    .filter((item) => item.length > 0);
  return cleaned.length > 0 ? cleaned : undefined;
}

export function mapSessionTurnsToChatMessages(turns: SessionTurnItem[]): ChatMessage[] {
  const mappedMessages: ChatMessage[] = [];
  for (const turn of turns) {
    const hydratedQuotes = normalizeQuotesMetadata(turn.quotes_metadata);
    const hydratedAttachments = normalizeAttachmentsMetadata(
      turn.attachments_metadata
    );
    mappedMessages.push({
      id: `${turn.id}-q`,
      session_id: turn.session_id,
      role: "user",
      content: turn.question,
      ...(hydratedQuotes
        ? { quotes: hydratedQuotes, quotes_metadata: hydratedQuotes }
        : {}),
      ...(hydratedAttachments
        ? {
            attachments: hydratedAttachments,
            attachments_metadata: hydratedAttachments,
          }
        : {}),
      created_at: turn.created_at,
    });
    const hydratedFollowUps = normalizeFollowUpSuggestions(
      turn.follow_up_suggestions
    );
    mappedMessages.push({
      id: turn.id,
      turn_id: turn.id,
      session_id: turn.session_id,
      role: "assistant",
      content: turn.answer,
      citations: turn.citations?.map(normalizeCitation),
      feedback: turn.feedback ?? null,
      followUpSuggestions: hydratedFollowUps,
      follow_up_suggestions: hydratedFollowUps,
      created_at: turn.created_at,
    });
  }
  return mappedMessages;
}

export function useStreamingChat({
  activeSessionId,
  onSessionCreated,
}: UseStreamingChatOptions = {}) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);

  const [inputText, setInputText] = useState("");
  const [isGenerating, setIsGenerating] = useState(false);
  const isCancelledRef = useRef(false);
  const abortControllerRef = useRef<AbortController | null>(null);
  const messageMutationVersionRef = useRef(0);

  const currentAssistantMsgIdRef = useRef<string | null>(null);
  const latestThoughtDurationRef = useRef<number | undefined>(undefined);

  const streamBuffer = useRafStreamBuffer<"thought" | "content">((key, delta) => {
    setMessages((prev) =>
      prev.map((msg) => {
        if (msg.id !== currentAssistantMsgIdRef.current) return msg;
        if (key === "thought") {
          return {
            ...msg,
            thought: (msg.thought || "") + delta,
            thought_duration_seconds:
              latestThoughtDurationRef.current ?? msg.thought_duration_seconds,
          };
        }
        return {
          ...msg,
          content: (msg.content || "") + delta,
        };
      })
    );
  });

  const [prevSessionId, setPrevSessionId] = useState(activeSessionId);
  if (activeSessionId !== prevSessionId) {
    setPrevSessionId(activeSessionId);
    if (!isGenerating) {
      setMessages([]);
    }
  }

  // Clean up abort controller on unmount
  useEffect(() => {
    return () => {
      if (abortControllerRef.current) {
        abortControllerRef.current.abort();
      }
      isCancelledRef.current = true;
    };
  }, []);

  const stopGeneration = useCallback(() => {
    isCancelledRef.current = true;
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    streamBuffer.flushAll();
    setIsGenerating(false);
    setMessages((prev) =>
      prev.map((msg) => (msg.is_streaming ? { ...msg, is_streaming: false } : msg))
    );
  }, [streamBuffer]);

  const sendMessage = useCallback(
    async (
      explicitPrompt?: string,
      customRequestIdOrOptions?: string | SendMessageOptions,
      targetSessionIdArg?: string,
      feedbackContextArg?: FeedbackContextPayload | null
    ) => {
      const optionsObj =
        typeof customRequestIdOrOptions === "object" &&
        customRequestIdOrOptions !== null
          ? customRequestIdOrOptions
          : undefined;
      const customRequestId =
        typeof customRequestIdOrOptions === "string"
          ? customRequestIdOrOptions
          : optionsObj?.customRequestId;
      const targetSessionId = targetSessionIdArg ?? optionsObj?.targetSessionId;
      const feedbackContext =
        feedbackContextArg !== undefined
          ? feedbackContextArg
          : optionsObj?.feedbackContext;
      const quotes =
        optionsObj?.quotes && optionsObj.quotes.length > 0
          ? optionsObj.quotes
          : undefined;
      const images =
        optionsObj?.images && optionsObj.images.length > 0
          ? optionsObj.images
          : undefined;

      const textToSend =
        (explicitPrompt ?? inputText).trim() ||
        (images ? "Analyze this uploaded image or formula." : "");
      if (!textToSend || isGenerating) return;

      // Invalidate any in-flight loadExistingSession hydration so a stale empty GET cannot wipe active messages
      messageMutationVersionRef.current += 1;

      if (!feedbackContext) {
        setInputText("");
      }
      isCancelledRef.current = false;

      let effectiveSessionId = targetSessionId || activeSessionId;

      const userMsgId = `user-${Date.now()}`;
      const assistantMsgId = `asst-${Date.now()}`;

      const optimisticAttachments: UploadedAttachmentItem[] | undefined = images
        ? images.map((file, idx) => ({
            id: `pending-att-${Date.now()}-${idx}`,
            filename: file.name,
            mime_type: file.type || "image/png",
            size_bytes: file.size,
            url: "",
            previewUrl: createSafeObjectUrl(file),
          }))
        : undefined;

      const userMessage: ChatMessage = {
        id: userMsgId,
        session_id: effectiveSessionId ?? "session-default",
        role: "user",
        content: textToSend,
        ...(quotes ? { quotes, quotes_metadata: quotes } : {}),
        ...(optimisticAttachments
          ? {
              attachments: optimisticAttachments,
              attachments_metadata: optimisticAttachments,
            }
          : {}),
        created_at: new Date().toISOString(),
      };

      const initialAssistantMessage: ChatMessage = {
        id: assistantMsgId,
        session_id: effectiveSessionId ?? "session-default",
        role: "assistant",
        content: "",
        created_at: new Date().toISOString(),
        is_streaming: true,
      };

      currentAssistantMsgIdRef.current = assistantMsgId;
      latestThoughtDurationRef.current = undefined;

      setMessages((prev) => [...prev, userMessage, initialAssistantMessage]);
      setIsGenerating(true);
      if (!effectiveSessionId) {
        try {
          const titleSnippet = textToSend.slice(0, 32);
          const createRes = await sessionsApi.createSession({
            title: `Nghiên cứu: ${titleSnippet}`,
          });
          if (createRes?.data?.id) {
            effectiveSessionId = createRes.data.id;
            onSessionCreated?.(effectiveSessionId);
          }
        } catch (err) {
          console.warn("Could not auto-create session for chat:", err);
        }
      }

      // If no session could be established, fail explicitly
      if (!effectiveSessionId) {
        setIsGenerating(false);
        setMessages((prev) =>
          prev.map((msg) =>
            msg.id === assistantMsgId
              ? {
                  ...msg,
                  content:
                    "Không thể khởi tạo phiên nghiên cứu trên máy chủ backend. Vui lòng kiểm tra kết nối API.",
                  is_streaming: false,
                }
              : msg
          )
        );
        return;
      }

      // Upload any staged images before opening the chat SSE stream
      let uploadedAttachments: UploadedAttachmentItem[] = [];
      let attachmentIds: string[] = [];
      if (images && images.length > 0) {
        try {
          uploadedAttachments = await Promise.all(
            images.map((file) => uploadImageAttachment(file, "reading"))
          );
          attachmentIds = uploadedAttachments.map((a) => a.id);
          const mergedOptimistic = mergeAttachmentMetadataWithPreviews(
            uploadedAttachments,
            optimisticAttachments
          );
          if (mergedOptimistic) {
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === userMsgId
                  ? {
                      ...msg,
                      attachments: mergedOptimistic,
                      attachments_metadata: mergedOptimistic,
                    }
                  : msg
              )
            );
          }
        } catch (uploadErr) {
          console.error("Failed to upload image attachment:", uploadErr);
          setIsGenerating(false);
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === assistantMsgId
                ? {
                    ...msg,
                    content:
                      "Failed to upload image attachment. Please check the file format (PNG/JPEG/WEBP, <= 10 MB) and try again.",
                    is_streaming: false,
                  }
                : msg
            )
          );
          return;
        }
      }

      // Real SSE Stream via @microsoft/fetch-event-source
      const controller = new AbortController();
      abortControllerRef.current = controller;

      const streamStartTime = Date.now();
      let citationsList: CitationBadgeData[] = [];

      const queueToken = (tokenText: string) => {
        if (!tokenText) return;
        if (latestThoughtDurationRef.current === undefined) {
          latestThoughtDurationRef.current = Math.max(
            1,
            Math.round((Date.now() - streamStartTime) / 1000)
          );
        }
        streamBuffer.enqueue("content", tokenText);
      };

      let streamFinished = false;
      let serverTurnId: string | null = null;
      let followUpSuggestions: string[] | undefined;
      let doneAttachmentsMetadata: UploadedAttachmentItem[] | undefined;

      const finishStream = (promoteServerTurnId = false) => {
        if (streamFinished) return;
        streamFinished = true;

        streamBuffer.flushAll();

        if (latestThoughtDurationRef.current === undefined) {
          latestThoughtDurationRef.current = Math.max(
            1,
            Math.round((Date.now() - streamStartTime) / 1000)
          );
        }

        const finalTurnId = promoteServerTurnId ? serverTurnId : null;

        setMessages((prev) =>
          prev.map((msg) => {
            if (msg.id === userMsgId && doneAttachmentsMetadata) {
              const mergedUserAtts = mergeAttachmentMetadataWithPreviews(
                doneAttachmentsMetadata,
                msg.attachments ?? msg.attachments_metadata ?? optimisticAttachments
              );
              return {
                ...msg,
                ...(mergedUserAtts
                  ? {
                      attachments: mergedUserAtts,
                      attachments_metadata: mergedUserAtts,
                    }
                  : {}),
              };
            }
            if (msg.id === assistantMsgId) {
              const elapsedSec = Math.max(
                1,
                Math.round((Date.now() - streamStartTime) / 1000)
              );
              return {
                ...msg,
                id: finalTurnId || msg.id,
                turn_id: finalTurnId ?? msg.turn_id,
                is_streaming: false,
                citations: citationsList.length > 0 ? citationsList : msg.citations,
                thought_duration_seconds:
                  msg.thought_duration_seconds ?? latestThoughtDurationRef.current,
                worked_seconds:
                  msg.timeline_events && msg.timeline_events.length > 0
                    ? msg.worked_seconds ?? elapsedSec
                    : msg.worked_seconds,
                followUpSuggestions: followUpSuggestions ?? msg.followUpSuggestions,
                follow_up_suggestions: followUpSuggestions ?? msg.follow_up_suggestions,
              };
            }
            return msg.is_streaming ? { ...msg, is_streaming: false } : msg;
          })
        );
        setIsGenerating(false);
      };

      const token = typeof window !== "undefined" ? localStorage.getItem(AUTH_TOKEN_STORAGE_KEY) : null;
      const url = resolveApiUrl(`/sessions/${effectiveSessionId}/messages`);
      const finalRequestId = generateRequestId(customRequestId);

      const { selectedModel, reasoningEffort, chatScopeMode, activeReadingThreadId } =
        useDashboardStore.getState();
      const { activeDocumentId } = useReaderStore.getState();
      const focusedDocumentId =
        activeDocumentId && activeDocumentId !== "doc-default" ? activeDocumentId : null;
      const urlThreadId =
        typeof window !== "undefined"
          ? new URLSearchParams(window.location.search).get("thread")?.trim() || undefined
          : undefined;
      const resolvedThreadId =
        optionsObj?.threadId ?? activeReadingThreadId ?? urlThreadId ?? undefined;

      try {
        await fetchEventSource(url, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            ...(token ? { Authorization: `Bearer ${token}` } : {}),
            "X-Request-ID": finalRequestId,
          },
          body: JSON.stringify({
            message: textToSend,
            model: selectedModel,
            reasoning_effort: reasoningEffort,
            scope: chatScopeMode,
            ...(resolvedThreadId ? { thread_id: resolvedThreadId } : {}),
            ...(focusedDocumentId ? { focused_document_id: focusedDocumentId } : {}),
            ...(feedbackContext ? { feedback_context: feedbackContext } : {}),
            ...(quotes ? { quotes } : {}),
            ...(attachmentIds.length > 0 ? { attachment_ids: attachmentIds } : {}),
          }),
          signal: controller.signal,
          openWhenHidden: true,
          async onopen(response) {
            if (response.ok) return;
            const errorText = await response.text().catch(() => "");
            throw new Error(`SSE stream connection failed (${response.status}): ${errorText}`);
          },
          onmessage(ev) {
            if (isCancelledRef.current) return;

            // Post-done asynchronous follow-up suggestions event (arrives ~1s after done)
            if (ev.event === "follow_ups") {
              try {
                const parsed = JSON.parse(ev.data);
                const asyncFollowUps = normalizeFollowUpSuggestions(
                  parsed.follow_up_suggestions ?? parsed.data?.follow_up_suggestions
                );
                if (asyncFollowUps && asyncFollowUps.length > 0) {
                  const targetTurnId =
                    typeof parsed.turn_id === "string" && parsed.turn_id
                      ? parsed.turn_id
                      : serverTurnId;
                  setMessages((prev) =>
                    prev.map((msg) =>
                      msg.id === assistantMsgId ||
                      (targetTurnId && msg.turn_id === targetTurnId)
                        ? { ...msg, follow_up_suggestions: asyncFollowUps }
                        : msg
                    )
                  );
                }
              } catch {
                // Ignore malformed follow_ups event
              }
              return;
            }

            if (streamFinished) return;

            // Direct check for [DONE] token or empty done event
            if (ev.data === "[DONE]" || ev.data === "DONE") {
              finishStream();
              controller.abort();
              return;
            }

            if (ev.event === "done" && !ev.data) {
              finishStream(true);
              controller.abort();
              return;
            }

            try {
              const parsed = JSON.parse(ev.data);

              if (ev.event === "start" || parsed.type === "start") {
                if (typeof parsed.turn_id === "string" && parsed.turn_id) {
                  serverTurnId = parsed.turn_id;
                }
                return;
              }

              if (
                ev.event === "done" ||
                parsed.type === "done" ||
                parsed.finish_reason ||
                parsed.status === "completed"
              ) {
                if (typeof parsed.turn_id === "string" && parsed.turn_id) {
                  serverTurnId = parsed.turn_id;
                }
                const parsedFollowUps = normalizeFollowUpSuggestions(
                  parsed.follow_up_suggestions ?? parsed.data?.follow_up_suggestions
                );
                if (parsedFollowUps) {
                  followUpSuggestions = parsedFollowUps;
                }
                const parsedAttachments = normalizeAttachmentsMetadata(
                  parsed.attachments_metadata ?? parsed.data?.attachments_metadata
                );
                if (parsedAttachments) {
                  doneAttachmentsMetadata = parsedAttachments;
                }
                finishStream(true);
                if (!parsed.follow_ups_pending) {
                  controller.abort();
                }
                return;
              }

              if (ev.event === "timeline_item" || parsed.type === "timeline_item") {
                const tlItem = parsed.data && typeof parsed.data === "object" ? parsed.data : parsed;
                if (tlItem && (tlItem.id || tlItem.title)) {
                  setMessages((prev) =>
                    prev.map((msg) => {
                      if (msg.id !== assistantMsgId) return msg;
                      const current = msg.timeline_events ? [...msg.timeline_events] : [];
                      const existingIdx = current.findIndex((e) => e.id === tlItem.id);
                      if (existingIdx >= 0) {
                        current[existingIdx] = { ...current[existingIdx], ...tlItem };
                      } else {
                        current.push(tlItem);
                      }
                      current.sort((a, b) => (a.seq ?? 0) - (b.seq ?? 0));
                      return { ...msg, timeline_events: current };
                    })
                  );
                }
                return;
              }

              if (
                ev.event === "reasoning" ||
                parsed.type === "reasoning" ||
                parsed.type === "thinking" ||
                parsed.type === "thought"
              ) {
                const thoughtToken =
                  parsed.thought || parsed.token || parsed.content || "";
                if (typeof parsed.thought_duration_seconds === "number") {
                  latestThoughtDurationRef.current = parsed.thought_duration_seconds;
                }
                streamBuffer.enqueue("thought", thoughtToken);
              } else if (parsed.type === "token" || parsed.type === "content") {
                const tokenText = parsed.token || parsed.text || parsed.content || "";
                queueToken(tokenText);
              } else if (
                ev.event === "citations" ||
                parsed.type === "citation" ||
                parsed.type === "citations" ||
                Array.isArray(parsed.citations)
              ) {
                const rawCites = Array.isArray(parsed.citations)
                  ? parsed.citations
                  : parsed.citation
                  ? [parsed.citation]
                  : [];
                const newCites: CitationBadgeData[] = rawCites.map(normalizeCitation);
                const merged = new Map<string, CitationBadgeData>();
                for (const c of [...citationsList, ...newCites]) {
                  const key = c.citation_id || `${c.paper_id}:${c.page}:${c.snippet?.slice(0, 50)}`;
                  merged.set(key, c);
                }
                citationsList = Array.from(merged.values());
                setMessages((prev) =>
                  prev.map((msg) =>
                    msg.id === assistantMsgId
                      ? { ...msg, citations: citationsList }
                      : msg
                  )
                );
              } else if (parsed.type === "presupposition_alert") {
                setMessages((prev) =>
                  prev.map((msg) =>
                    msg.id === assistantMsgId
                      ? { ...msg, presupposition_alert: parsed.alert }
                      : msg
                  )
                );
              } else if (parsed.token || parsed.text) {
                queueToken(parsed.token || parsed.text);
              }
            } catch {
              if (ev.event === "done") {
                finishStream(true);
                controller.abort();
                return;
              }
              if (ev.data && ev.data !== "[DONE]" && ev.data !== "DONE") {
                queueToken(ev.data);
              }
            }
          },
          async onclose() {
            // Server closed connection normally
            finishStream();
            controller.abort();
          },
          onerror(err) {
            if (controller.signal.aborted || streamFinished) {
              return;
            }
            console.error("SSE stream error:", err);
            if (!isCancelledRef.current) {
              streamBuffer.flushAll();
              setMessages((prev) =>
                prev.map((msg) =>
                  msg.id === assistantMsgId
                    ? {
                        ...msg,
                        content:
                          msg.content ||
                          "Không thể kết nối đến máy chủ Socratic Assistant để hoàn tất suy luận. Vui lòng kiểm tra kết nối mạng và thử lại.",
                        is_streaming: false,
                      }
                    : msg
                )
              );
              setIsGenerating(false);
            }
            throw err;
          },
        });
      } catch {
        if (!controller.signal.aborted && !isCancelledRef.current) {
          streamBuffer.flushAll();
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === assistantMsgId
                ? {
                    ...msg,
                    content: msg.content || "Lỗi kết nối khi gửi câu hỏi tới hệ thống.",
                    is_streaming: false,
                  }
                : msg
            )
          );
          setIsGenerating(false);
        }
      } finally {
        // Enforce state transition to idle regardless of what happened
        finishStream();
        setIsGenerating(false);
        abortControllerRef.current = null;
      }
    },
    [inputText, isGenerating, activeSessionId, onSessionCreated]
  );

  const resetChat = useCallback(async () => {
    messageMutationVersionRef.current += 1;
    stopGeneration();
    setMessages([]);
    if (activeSessionId) {
      try {
        await sessionsApi.clearSessionMessages(activeSessionId);
      } catch (err) {
        console.warn("Failed to clear messages on backend:", err);
      }
    }
  }, [stopGeneration, activeSessionId]);

  const loadExistingSession = useCallback(
    async (sessionId: string, threadId?: string | null) => {
      if (isGenerating || abortControllerRef.current !== null) return;
      const loadVersion = ++messageMutationVersionRef.current;
      stopGeneration();
      try {
        const response = await sessionsApi.listSessionMessages(
          sessionId,
          threadId ? { thread_id: threadId } : {}
        );
        if (messageMutationVersionRef.current !== loadVersion || abortControllerRef.current !== null) {
          return;
        }
        if (response.data && response.data.length > 0) {
          setMessages(mapSessionTurnsToChatMessages(response.data));
          return;
        }
      } catch {
        // Fallback to empty if offline/not found
      }
      if (messageMutationVersionRef.current !== loadVersion || abortControllerRef.current !== null) {
        return;
      }
      setMessages([]);
    },
    [stopGeneration, isGenerating]
  );

  const updateMessageFeedback = useCallback(
    (messageId: string, feedback: FeedbackSummary | null) => {
      setMessages((prev) =>
        prev.map((msg) =>
          msg.id === messageId || msg.turn_id === messageId
            ? { ...msg, feedback }
            : msg
        )
      );
    },
    []
  );

  const replaceMessages = useCallback(
    (nextMessages: ChatMessage[]) => {
      messageMutationVersionRef.current += 1;
      stopGeneration();
      setMessages(nextMessages);
    },
    [stopGeneration]
  );

  return {
    messages,
    inputText,
    setInputText,
    isGenerating,
    sendMessage,
    stopGeneration,
    resetChat,
    loadExistingSession,
    replaceMessages,
    updateMessageFeedback,
  };
}
