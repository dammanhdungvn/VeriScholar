import { useState, useRef, useEffect, useContext, useCallback } from "react";
import {
  Sparkles,
  Check,
  Plus,
  Loader2,
  X,
} from "lucide-react";
import { QueryClientContext } from "@tanstack/react-query";
import { cn } from "@/lib/utils";
import { ActionTooltip } from "@/components/ui/tooltip";
import { documentsApi } from "@/features/documents/api/documentsApi";
import { libraryApi } from "@/features/library/api/libraryApi";
import { sessionsApi } from "@/features/sessions/api/sessionsApi";
import type { GraphThreadResponse } from "@/features/library/types";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";
import { useKnowledgeGraphStore } from "../stores/useKnowledgeGraphStore";
import {
  UnifiedAssistantMessageList,
  UnifiedAssistantComposer,
  WorkspaceThreadSwitcher,
  SourceAttributionsStrip,
  useRafStreamBuffer,
  findPrecedingUserPrompt,
  type SourceAttributionItem,
  type TimelineEventItem,
  type UnifiedChatMessage,
  type UnifiedChatMessageToolCall,
  type PromptHint,
} from "@/components/shared/chat";
import type {
  FeedbackContextPayload,
  FeedbackSummary,
} from "@/features/feedback/api/feedbackApi";
import {
  createSafeObjectUrl,
  mergeAttachmentMetadataWithPreviews,
  normalizeAttachmentsMetadata,
  uploadImageAttachment,
  type UploadedAttachmentItem,
} from "@/features/attachments/api/attachmentsApi";

export interface GraphAssistantPaneProps {
  isOpen: boolean;
  onToggleOpen: () => void;
  folderId?: string | null;
  threadId?: string | null;
  onSelectThread?: (threadId: string | null) => void;
  onSpotlight?: (payload: { node_ids: string[]; edge_ids: string[]; path_order?: string[] }) => void;
  onOpenWiki?: (payload: { slug: string; heading_anchor?: string }) => void;
  className?: string;
}

export interface ArxivPaperCandidate {
  title: string;
  authors?: string[];
  publication_year?: number | null;
  arxiv_id?: string | null;
  doi?: string | null;
  abstract?: string | null;
  pdf_url?: string | null;
  venue?: string | null;
}

export interface AssistantToolBadge {
  id: string;
  name: string;
  label: string;
  status: "running" | "completed";
  arguments?: Record<string, unknown>;
  result?: unknown;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  reasoning?: string;
  tools?: AssistantToolBadge[];
  arxivPapers?: ArxivPaperCandidate[];
  createdAt: Date;
}

export interface GraphChatMessage extends UnifiedChatMessage {
  spotlightData?: {
    node_ids?: string[];
    edge_ids?: string[];
    path_order?: string[];
  };
  arxivPapers?: ArxivPaperCandidate[];
}

function getToolDisplayInfo(name: string): string {
  switch (name) {
    case "search_knowledge_graph":
      return "Knowledge Graph Search";
    case "spotlight_canvas_subgraph":
      return "Spotlight Canvas Subgraph";
    case "search_academic_web_arxiv":
      return "ArXiv Academic Search";
    default:
      return name;
  }
}

export const GRAPH_ASSISTANT_PROMPTS: PromptHint[] = [
  {
    label: "Attention Evolution",
    prompt:
      "Truy vết tiến hóa từ Bahdanau Attention đến Attention Is All You Need và các kiến trúc tối ưu như FlashAttention, PagedAttention, GQA trong Knowledge Graph, trả lời bằng tiếng Việt và bật Spotlight các bài liên quan.",
  },
  {
    label: "Research Gaps",
    prompt:
      "Phân tích các khoảng trống nghiên cứu (research gaps) và điểm nghẽn chưa được giải quyết giữa các bài báo trong Knowledge Graph này bằng tiếng Việt, dẫn rõ từng bài báo nguồn.",
  },
  {
    label: "Compare Methods",
    prompt:
      "So sánh kiến trúc thuật toán và đánh đổi hiệu năng thực nghiệm giữa các phương pháp nổi bật trong đồ thị tri thức bằng tiếng Việt kèm nguồn trích dẫn.",
  },
  {
    label: "ArXiv Discovery",
    prompt:
      "Tìm thêm các bài báo arXiv mới liên quan đến tối ưu Attention và Transformer chưa có trong thư viện để đề xuất mở rộng đồ thị, giải thích bằng tiếng Việt.",
  },
];

export function GraphAssistantPane({
  isOpen,
  onToggleOpen,
  folderId = null,
  threadId: controlledThreadId,
  onSelectThread,
  onSpotlight,
  onOpenWiki,
  className,
}: GraphAssistantPaneProps) {
  const queryClient = useContext(QueryClientContext);

  const storeSelectedModel = useDashboardStore((s) => s.selectedModel);
  const setStoreSelectedModel = useDashboardStore((s) => s.setSelectedModel);
  const reasoningEffort = useDashboardStore((s) => s.reasoningEffort);

  const storeThreadId = useKnowledgeGraphStore((s) => s.activeThreadId);
  const setStoreThreadId = useKnowledgeGraphStore((s) => s.setActiveThreadId);
  const pendingAssistantPrompt = useKnowledgeGraphStore((s) => s.pendingAssistantPrompt);
  const setPendingAssistantPrompt = useKnowledgeGraphStore((s) => s.setPendingAssistantPrompt);

  const activeThreadIdState =
    controlledThreadId !== undefined ? controlledThreadId : storeThreadId;

  const [model, setModel] = useState(storeSelectedModel || "gpt-6-luna");
  useEffect(() => {
    if (storeSelectedModel) {
      setModel(storeSelectedModel);
    }
  }, [storeSelectedModel]);
  const [inputPrompt, setInputPrompt] = useState("");
  const [composerFocusTrigger, setComposerFocusTrigger] = useState(0);
  const [isStreaming, setIsStreaming] = useState(false);
  const [importingState, setImportingState] = useState<Record<string, "idle" | "loading" | "done" | "error">>({});

  const [messages, setMessages] = useState<UnifiedChatMessage[]>([]);
  const [threads, setThreads] = useState<GraphThreadResponse[]>([]);
  const [isLoadingThreads, setIsLoadingThreads] = useState(false);
  const currentAssistantMessageIdRef = useRef<string | null>(null);

  const visibleThreads = threads.filter((t) => {
    if (t.id === activeThreadIdState) return true;
    const isPlaceholderTitle = /^(new (chat|conversation|thread|graph chat)|knowledge graph inquiry|graph chat thread|untitled.*)$/i.test(
      (t.title || "").trim()
    );
    if ((t.message_count ?? 0) === 0 && isPlaceholderTitle) {
      return false;
    }
    return true;
  });

  const rafBuffer = useRafStreamBuffer<"thought" | "content">((key, delta) => {
    setMessages((prev) =>
      prev.map((msg) => {
        if (msg.id !== currentAssistantMessageIdRef.current) return msg;
        if (key === "thought") {
          return { ...msg, thought: (msg.thought || "") + delta };
        }
        return { ...msg, content: (msg.content || "") + delta };
      })
    );
  });

  const abortControllerRef = useRef<AbortController | null>(null);
  const createdThreadDuringStreamRef = useRef<string | null>(null);
  const handleSendPromptRef = useRef<
    (
      promptToSend?: string,
      options?: {
        activeSkill?: string | null;
        mentions?: string[];
        feedbackContext?: FeedbackContextPayload | null;
        images?: File[];
      }
    ) => Promise<void>
  >(() => Promise.resolve());

  const fetchThreads = useCallback(async () => {
    if (!isOpen || typeof libraryApi.listGraphThreads !== "function") return;
    try {
      setIsLoadingThreads(true);
      const res = await libraryApi.listGraphThreads(folderId);
      if (Array.isArray(res)) {
        setThreads(res);
      }
    } catch (err) {
      console.warn("Failed to list graph threads", err);
    } finally {
      setIsLoadingThreads(false);
    }
  }, [isOpen, folderId]);

  useEffect(() => {
    fetchThreads();
  }, [fetchThreads]);

  const handleNewConversation = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    rafBuffer.flushAll();
    setIsStreaming(false);
    setStoreThreadId(null);
    onSelectThread?.(null);
    setMessages([]);
    setInputPrompt("");
  };

  const handleRenameThread = async (tId: string, newTitle: string) => {
    try {
      let etag = "v1";
      if (typeof sessionsApi.getSessionDetail === "function") {
        try {
          const detail = await sessionsApi.getSessionDetail(tId);
          etag =
            detail.headers?.get?.("etag") ||
            detail.headers?.get?.("ETag") ||
            `v${detail.data?.version || 1}`;
        } catch {
          etag = "v1";
        }
      }
      if (typeof sessionsApi.updateSessionMetadata === "function") {
        await sessionsApi.updateSessionMetadata(tId, newTitle, etag);
      }
      setThreads((prev) =>
        prev.map((t) => (t.id === tId ? { ...t, title: newTitle } : t))
      );
      await fetchThreads();
      queryClient?.invalidateQueries({ queryKey: ["sessions"] });
      queryClient?.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
    } catch (err) {
      console.error("Failed to rename graph thread:", err);
    }
  };

  const handleArchiveThread = async (tId: string) => {
    try {
      if (typeof sessionsApi.batchArchiveSessions === "function") {
        await sessionsApi.batchArchiveSessions([tId], true);
      }
      setThreads((prev) => prev.filter((t) => t.id !== tId));
      await fetchThreads();
      queryClient?.invalidateQueries({ queryKey: ["sessions"] });
      queryClient?.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
      if (activeThreadIdState === tId) {
        setStoreThreadId(null);
        onSelectThread?.(null);
        setMessages([]);
      }
    } catch (err) {
      console.error("Failed to archive graph thread:", err);
    }
  };

  const handleDeleteThread = async (tId: string) => {
    try {
      if (typeof sessionsApi.deleteSession === "function") {
        await sessionsApi.deleteSession(tId);
      }
      setThreads((prev) => prev.filter((t) => t.id !== tId));
      await fetchThreads();
      queryClient?.invalidateQueries({ queryKey: ["sessions"] });
      queryClient?.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
      if (activeThreadIdState === tId) {
        setStoreThreadId(null);
        onSelectThread?.(null);
        setMessages([]);
      }
    } catch (err) {
      console.error("Failed to delete graph thread:", err);
    }
  };

  // Sync external/pending prompt from store and auto-send
  useEffect(() => {
    if (pendingAssistantPrompt) {
      const prompt = pendingAssistantPrompt;
      setPendingAssistantPrompt(null);
      setInputPrompt("");
      handleSendPromptRef.current(prompt);
    }
  }, [pendingAssistantPrompt, setPendingAssistantPrompt]);

  // Hydrate messages from thread if activeThreadIdState is set, otherwise reset to Standby
  useEffect(() => {
    let isMounted = true;

    if (activeThreadIdState) {
      if (createdThreadDuringStreamRef.current === activeThreadIdState) {
        createdThreadDuringStreamRef.current = null;
        return;
      }
      setMessages([]);
      const loadThreadMessages = async () => {
        if (typeof libraryApi.listGraphThreadMessages !== "function") return;
        try {
          const msgs = await libraryApi.listGraphThreadMessages(activeThreadIdState);
          if (!isMounted) return;
          if (Array.isArray(msgs)) {
            setMessages(
              msgs.map((m) => {
                const timelineEvents =
                  Array.isArray(m.timeline_events) && m.timeline_events.length > 0
                    ? m.timeline_events
                    : undefined;
                let parsedTools: UnifiedChatMessageToolCall[] | undefined = undefined;
                if (!timelineEvents && Array.isArray(m.tool_calls)) {
                  parsedTools = m.tool_calls.map((t: any) => ({
                    name: getToolDisplayInfo(t.name || t),
                    status: "done" as const,
                  }));
                }
                const hydratedAttachments = normalizeAttachmentsMetadata(
                  m.attachments_metadata ?? (m as any).attachments
                );
                return {
                  id: m.id,
                  role: m.role as "user" | "assistant" | "system",
                  content: m.content,
                  thought: m.reasoning_trace || undefined,
                  thought_duration_seconds:
                    m.thought_duration_seconds ?? m.thoughtDurationSeconds ?? undefined,
                  workedSeconds: m.worked_seconds ?? m.workedSeconds ?? undefined,
                  timelineEvents,
                  isThinkingActive: false,
                  toolCalls: parsedTools,
                  spotlightData: m.spotlight_data || undefined,
                  arxivPapers: Array.isArray(m.arxiv_candidates) ? m.arxiv_candidates : undefined,
                  sourceAttributions:
                    Array.isArray(m.source_attributions) && m.source_attributions.length > 0
                      ? m.source_attributions
                      : undefined,
                  followUpSuggestions: Array.isArray(m.follow_up_suggestions)
                    ? m.follow_up_suggestions.filter(
                        (s: unknown): s is string => typeof s === "string" && s.trim().length > 0
                      )
                    : undefined,
                  ...(hydratedAttachments
                    ? {
                        attachments: hydratedAttachments,
                        attachments_metadata: hydratedAttachments,
                      }
                    : {}),
                  feedback: m.feedback ?? null,
                  created_at: m.created_at,
                };
              })
            );
          }
        } catch (err) {
          if (isMounted) {
            console.warn("Failed to load graph thread messages", err);
          }
        }
      };

      loadThreadMessages();
    } else if (!abortControllerRef.current) {
      setMessages([]);
    }

    return () => {
      isMounted = false;
    };
  }, [activeThreadIdState]);

  const handleWikilinkClick = useCallback(
    (slug: string) => {
      onOpenWiki?.({ slug });
    },
    [onOpenWiki]
  );

  const handleStopStreaming = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    rafBuffer.flushAll();
    const activeId = currentAssistantMessageIdRef.current;
    if (activeId) {
      setMessages((prev) =>
        prev.map((msg) =>
          msg.id === activeId
            ? { ...msg, isStreaming: false, is_streaming: false, isThinkingActive: false }
            : msg
        )
      );
    }
    setIsStreaming(false);
  };

  const handleImportPaper = async (
    paper: ArxivPaperCandidate,
    attributionId?: string
  ) => {
    const paperKey = paper.arxiv_id || paper.doi || paper.title;
    const keysToUpdate = attributionId && attributionId !== paperKey ? [paperKey, attributionId] : [paperKey];
    const setStatus = (status: "idle" | "loading" | "done" | "error") => {
      setImportingState((prev) => {
        const next = { ...prev };
        for (const k of keysToUpdate) {
          next[k] = status;
        }
        return next;
      });
    };

    setStatus("loading");

    try {
      await documentsApi.ingestDocument({
        title: paper.title,
        arxiv_id: paper.arxiv_id,
        doi: paper.doi,
        pdf_url: paper.pdf_url,
        abstract: paper.abstract,
        authors: paper.authors,
        publication_year: paper.publication_year,
        folder_id: folderId,
        is_persistent: true,
      });

      queryClient?.invalidateQueries({ queryKey: ["documents"] });
      queryClient?.invalidateQueries({ queryKey: ["library", "graph"] });
      queryClient?.invalidateQueries({ queryKey: ["folders"] });

      setStatus("done");
    } catch (err) {
      console.error("Failed to import arXiv paper:", err);
      setStatus("error");
    }
  };

  const handleSaveArxivAttribution = (item: SourceAttributionItem) => {
    void handleImportPaper(
      {
        title: item.title,
        authors: Array.isArray(item.authors) ? item.authors : undefined,
        arxiv_id: item.arxiv_id ?? null,
        publication_year: item.year ?? null,
        abstract: item.snippet ?? null,
        pdf_url: item.arxiv_id ? `https://arxiv.org/pdf/${item.arxiv_id}.pdf` : null,
      },
      item.id
    );
  };

  const handleSendPrompt = async (
    promptToSend?: string,
    options?: {
      activeSkill?: string | null;
      mentions?: string[];
      feedbackContext?: FeedbackContextPayload | null;
      images?: File[];
    }
  ) => {
    const images =
      options?.images && options.images.length > 0 ? options.images : undefined;
    const prompt =
      (promptToSend || inputPrompt).trim() ||
      (images ? "Analyze this uploaded image or formula." : "");
    if (!prompt || isStreaming || abortControllerRef.current) return;

    const userMessageId = `user-${Date.now()}`;
    const assistantMessageId = `asst-${Date.now()}`;
    let resolvedAssistantId = assistantMessageId;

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

    const newUserMsg: GraphChatMessage = {
      id: userMessageId,
      role: "user",
      content: prompt,
      ...(optimisticAttachments
        ? {
            attachments: optimisticAttachments,
            attachments_metadata: optimisticAttachments,
          }
        : {}),
      created_at: new Date().toISOString(),
    };

    const newAssistantMsg: GraphChatMessage = {
      id: assistantMessageId,
      role: "assistant",
      content: "",
      thought: "",
      toolCalls: [],
      arxivPapers: [],
      isStreaming: true,
      is_streaming: true,
      created_at: new Date().toISOString(),
    };

    setMessages((prev) => [...prev, newUserMsg, newAssistantMsg]);
    currentAssistantMessageIdRef.current = assistantMessageId;
    if (!options?.feedbackContext) {
      setInputPrompt("");
    }
    setIsStreaming(true);

    let attachmentIds: string[] = [];
    if (images && images.length > 0) {
      try {
        const uploaded = await Promise.all(
          images.map((file) => uploadImageAttachment(file, "graph"))
        );
        attachmentIds = uploaded.map((a) => a.id);
        const merged = mergeAttachmentMetadataWithPreviews(
          uploaded,
          optimisticAttachments
        );
        if (merged) {
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === userMessageId
                ? { ...msg, attachments: merged, attachments_metadata: merged }
                : msg
            )
          );
        }
      } catch (uploadErr) {
        console.error("Failed to upload graph image attachment:", uploadErr);
        setMessages((prev) =>
          prev.map((msg) =>
            msg.id === assistantMessageId
              ? {
                  ...msg,
                  content:
                    "Failed to upload image attachment. Please verify the image format (PNG/JPEG/WEBP, <= 10 MB) and try again.",
                  isStreaming: false,
                  is_streaming: false,
                  isThinkingActive: false,
                }
              : msg
          )
        );
        setIsStreaming(false);
        return;
      }
    }

    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      await libraryApi.streamGraphChat(
        {
          message: prompt,
          model,
          reasoning_effort: reasoningEffort,
          folder_id: folderId || null,
          thread_id: activeThreadIdState || null,
          history: messages
            .filter((m) => m.role === "user" || m.role === "assistant")
            .map((m) => ({ role: m.role, content: m.content })),
          ...(options?.feedbackContext
            ? { feedback_context: options.feedbackContext }
            : {}),
          ...(attachmentIds.length > 0
            ? { attachment_ids: attachmentIds }
            : {}),
        },
        {
          signal: controller.signal,
          onThreadCreated: (threadPayload) => {
            createdThreadDuringStreamRef.current = threadPayload.thread_id;
            setStoreThreadId(threadPayload.thread_id);
            onSelectThread?.(threadPayload.thread_id);
            fetchThreads();
            if (queryClient) {
              queryClient.invalidateQueries({ queryKey: ["graph-threads"] });
              queryClient.invalidateQueries({ queryKey: ["sessions"] });
              queryClient.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
              queryClient.invalidateQueries({ queryKey: ["sessions", "list"] });
            }
          },
          onReasoning: (content) => {
            setMessages((prev) => {
              const target = prev.find((m) => m.id === resolvedAssistantId);
              if (!target || target.isThinkingActive) return prev;
              return prev.map((msg) =>
                msg.id === resolvedAssistantId ? { ...msg, isThinkingActive: true } : msg
              );
            });
            rafBuffer.enqueue("thought", content);
          },
          onReasoningDone: (data) => {
            rafBuffer.flushAll();
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === resolvedAssistantId
                  ? {
                      ...msg,
                      isThinkingActive: false,
                      thought_duration_seconds:
                        data?.duration_seconds ?? msg.thought_duration_seconds,
                    }
                  : msg
              )
            );
          },
          onTimelineItem: (item: TimelineEventItem) => {
            rafBuffer.flushAll();
            setMessages((prev) =>
              prev.map((msg) => {
                if (msg.id !== resolvedAssistantId) return msg;
                const currentEvents = msg.timelineEvents ? [...msg.timelineEvents] : [];
                const existingIdx = currentEvents.findIndex((e) =>
                  item.id ? e.id === item.id : e.seq !== undefined && e.seq === item.seq
                );
                if (existingIdx >= 0) {
                  currentEvents[existingIdx] = {
                    ...currentEvents[existingIdx],
                    ...item,
                  };
                } else {
                  currentEvents.push(item);
                }
                currentEvents.sort((a, b) => (a.seq ?? 0) - (b.seq ?? 0));
                return {
                  ...msg,
                  isThinkingActive: false,
                  timelineEvents: currentEvents,
                };
              })
            );
          },
          onToolCall: (data) => {
            rafBuffer.flushAll();
            const toolName = data.name || "tool";
            const toolBadge: UnifiedChatMessageToolCall = {
              id: `tool-${Date.now()}-${Math.random().toString(36).substring(2, 6)}`,
              name: getToolDisplayInfo(toolName),
              status: "running",
              args: data.arguments,
            };
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === resolvedAssistantId
                  ? {
                      ...msg,
                      isThinkingActive: false,
                      toolCalls: [...(msg.toolCalls || []), toolBadge],
                    }
                  : msg
              )
            );
          },
          onObservation: (data) => {
            rafBuffer.flushAll();
            const toolName = data.name;
            const result = data.result;

            setMessages((prev) =>
              prev.map((msg) => {
                if (msg.id !== resolvedAssistantId) return msg;
                const updatedTools = (msg.toolCalls || []).map((t) =>
                  t.name.includes(toolName) || t.name === getToolDisplayInfo(toolName)
                    ? { ...t, status: "done" as const, result }
                    : t
                );
                const papers =
                  result?.papers && Array.isArray(result.papers)
                    ? result.papers
                    : Array.isArray(result)
                    ? result
                    : (msg as GraphChatMessage).arxivPapers;
                return {
                  ...msg,
                  toolCalls: updatedTools,
                  arxivPapers: papers,
                };
              })
            );
          },
          onSpotlight: (payload) => {
            rafBuffer.flushAll();
            onSpotlight?.(payload);
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === resolvedAssistantId
                  ? { ...msg, spotlightData: payload }
                  : msg
              )
            );
          },
          onOpenWiki: (payload) => {
            onOpenWiki?.(payload);
          },
          onDelta: (content) => {
            setMessages((prev) => {
              const target = prev.find((m) => m.id === resolvedAssistantId);
              if (!target || !target.isThinkingActive) return prev;
              return prev.map((msg) =>
                msg.id === resolvedAssistantId ? { ...msg, isThinkingActive: false } : msg
              );
            });
            rafBuffer.enqueue("content", content);
          },
          onDone: (data) => {
            rafBuffer.flushAll();
            setIsStreaming(false);
            void fetchThreads();
            if (queryClient) {
              queryClient.invalidateQueries({ queryKey: ["graph-threads"] });
              queryClient.invalidateQueries({ queryKey: ["sessions"] });
              queryClient.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
              queryClient.invalidateQueries({ queryKey: ["sessions", "list"] });
            }
            const prevId = resolvedAssistantId;
            const nextId =
              typeof data?.message_id === "string" && data.message_id.trim()
                ? data.message_id.trim()
                : prevId;
            resolvedAssistantId = nextId;
            const doneAttachments = normalizeAttachmentsMetadata(
              data?.attachments_metadata ?? data?.data?.attachments_metadata
            );
            setMessages((prev) =>
              prev.map((msg) => {
                if (msg.id === userMessageId && doneAttachments) {
                  const mergedUserAtts = mergeAttachmentMetadataWithPreviews(
                    doneAttachments,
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
                if (msg.id !== prevId) return msg;
                const finalAnswer = data?.final_answer ?? data?.answer ?? data?.content;
                const doneAttributions = Array.isArray(data?.source_attributions)
                  ? data.source_attributions
                  : Array.isArray(data?.data?.source_attributions)
                  ? data.data.source_attributions
                  : undefined;
                const rawFollowUps = Array.isArray(data?.follow_up_suggestions)
                  ? data.follow_up_suggestions
                  : Array.isArray(data?.data?.follow_up_suggestions)
                  ? data.data.follow_up_suggestions
                  : undefined;
                const doneFollowUps = rawFollowUps
                  ? rawFollowUps.filter(
                      (s: unknown): s is string => typeof s === "string" && s.trim().length > 0
                    )
                  : undefined;
                return {
                  ...msg,
                  id: nextId,
                  content:
                    !msg.content && typeof finalAnswer === "string" && finalAnswer
                      ? finalAnswer
                      : msg.content,
                  thought: data?.reasoning_trace ?? msg.thought,
                  isStreaming: false,
                  is_streaming: false,
                  isThinkingActive: false,
                  thought_duration_seconds:
                    data?.thought_duration_seconds ?? msg.thought_duration_seconds,
                  workedSeconds: data?.worked_seconds ?? msg.workedSeconds,
                  timelineEvents:
                    Array.isArray(data?.timeline_events) && data.timeline_events.length > 0
                      ? data.timeline_events
                      : msg.timelineEvents,
                  sourceAttributions:
                    doneAttributions && doneAttributions.length > 0
                      ? doneAttributions
                      : msg.sourceAttributions,
                  followUpSuggestions:
                    doneFollowUps && doneFollowUps.length > 0
                      ? doneFollowUps
                      : msg.followUpSuggestions,
                };
              })
            );
            setIsStreaming(false);
          },
          onFollowUps: (data) => {
            const rawFollowUps = Array.isArray(data?.follow_up_suggestions)
              ? data.follow_up_suggestions
              : [];
            const validFollowUps = rawFollowUps.filter(
              (s: unknown): s is string => typeof s === "string" && s.trim().length > 0
            );
            if (validFollowUps.length === 0) return;
            const targetId =
              typeof data?.message_id === "string" && data.message_id
                ? data.message_id
                : resolvedAssistantId;
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === targetId || msg.id === resolvedAssistantId
                  ? { ...msg, followUpSuggestions: validFollowUps }
                  : msg
              )
            );
          },
          onError: (errText) => {
            rafBuffer.flushAll();
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === resolvedAssistantId
                  ? {
                      ...msg,
                      content:
                        msg.content +
                        `\n\n*(Error: ${errText || "Unable to complete request"})*`,
                      isStreaming: false,
                      is_streaming: false,
                      isThinkingActive: false,
                    }
                  : msg
              )
            );
            setIsStreaming(false);
          },
        }
      );
    } catch (err: any) {
      if (err.name !== "AbortError") {
        console.error("Graph chat streaming error:", err);
        rafBuffer.flushAll();
        setMessages((prev) =>
          prev.map((msg) =>
            msg.id === resolvedAssistantId
              ? {
                  ...msg,
                  content:
                    msg.content ||
                    "An error occurred while connecting to the AI Research Assistant. Please try again later.",
                  isStreaming: false,
                  is_streaming: false,
                  isThinkingActive: false,
                }
              : msg
          )
        );
      }
    } finally {
      rafBuffer.flushAll();
      setMessages((prev) =>
        prev.map((msg) =>
          msg.id === resolvedAssistantId &&
          (msg.isStreaming || msg.is_streaming || msg.isThinkingActive)
            ? {
                ...msg,
                isStreaming: false,
                is_streaming: false,
                isThinkingActive: false,
              }
            : msg
        )
      );
      setIsStreaming(false);
      abortControllerRef.current = null;
    }
  };
  handleSendPromptRef.current = handleSendPrompt;

  const handleFeedbackChange = useCallback(
    (messageId: string, feedback: FeedbackSummary | null) => {
      setMessages((prev) =>
        prev.map((msg) => (msg.id === messageId ? { ...msg, feedback } : msg))
      );
    },
    []
  );

  const handleRetryWithFeedback = async (
    message: UnifiedChatMessage,
    category: string | null,
    details: string | null
  ) => {
    const precedingPrompt = findPrecedingUserPrompt(messages, message.id);
    if (!precedingPrompt) return;
    await handleSendPrompt(precedingPrompt, {
      feedbackContext: {
        category: category ?? null,
        details: details ?? null,
        reference_message_id: message.id,
      },
    });
  };

  const renderMessageExtras = (message: UnifiedChatMessage) => {
    const msg = message as GraphChatMessage;
    const attributions = msg.sourceAttributions || [];
    const hasArxivAttributions = attributions.some(
      (a) => a.source_type === "arxiv_live"
    );

    const savingIds: Record<string, boolean> = {};
    const savedIds: Record<string, boolean> = {};
    for (const attr of attributions) {
      const attrKey = attr.arxiv_id || attr.title;
      const status = importingState[attr.id] || importingState[attrKey];
      if (status === "loading") savingIds[attr.id] = true;
      if (status === "done") savedIds[attr.id] = true;
    }

    return (
      <>
        {/* Spotlight Badge */}
        {msg.spotlightData &&
          msg.spotlightData.node_ids &&
          msg.spotlightData.node_ids.length > 0 && (
            <div className="mt-2 inline-flex items-center gap-1.5 text-xs text-[#c15f3e] font-medium bg-[#c15f3e]/10 px-2.5 py-1 rounded-lg border border-[#c15f3e]/20">
              <Sparkles className="w-3.5 h-3.5" />
              <span>
                Highlighted {msg.spotlightData.node_ids.length} papers on graph.
              </span>
            </div>
          )}

        {/* Grounded Sources (N) Strip */}
        {attributions.length > 0 && (
          <SourceAttributionsStrip
            attributions={attributions}
            workspace="graph"
            onSelectLibrarySource={(item) => {
              const targetId = item.node_id || item.document_id;
              if (targetId) {
                onSpotlight?.({ node_ids: [targetId], edge_ids: [] });
              }
            }}
            onSaveArxivSource={handleSaveArxivAttribution}
            savingIds={savingIds}
            savedIds={savedIds}
          />
        )}

        {/* Legacy ArXiv Paper Candidates Cards (when not already covered by sourceAttributions) */}
        {!hasArxivAttributions && msg.arxivPapers && msg.arxivPapers.length > 0 && (
          <div className="mt-2.5 pt-2.5 border-t border-[#e2dcd2] dark:border-[#322f2a] space-y-1.5">
            <span className="text-[10px] font-semibold text-muted uppercase tracking-wider block">
              Suggested Papers from arXiv ({msg.arxivPapers.length})
            </span>
            <div className="space-y-1.5">
              {msg.arxivPapers.map((paper, idx) => {
                const paperKey = paper.arxiv_id || paper.doi || paper.title;
                const importStatus = importingState[paperKey] || "idle";

                return (
                  <div
                    key={idx}
                    className="p-2.5 rounded-lg bg-white dark:bg-[#1a1916] border border-[#e2dcd2] dark:border-[#322f2a] space-y-1.5 shadow-2xs"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <h4 className="font-medium text-xs text-ink dark:text-zinc-100 line-clamp-2">
                        {paper.title}
                      </h4>
                    </div>

                    <div className="flex items-center gap-2 text-[10px] text-muted flex-wrap">
                      {paper.publication_year && <span>{paper.publication_year}</span>}
                      {paper.authors && paper.authors.length > 0 && (
                        <span className="truncate max-w-[150px]">
                          {paper.authors.join(", ")}
                        </span>
                      )}
                      {paper.arxiv_id && (
                        <span className="font-mono text-[9px] px-1 py-0.2 bg-muted/10 rounded">
                          arXiv:{paper.arxiv_id}
                        </span>
                      )}
                    </div>

                    <div className="pt-1 flex items-center justify-between gap-2">
                      <button
                        type="button"
                        onClick={() => handleImportPaper(paper)}
                        disabled={importStatus === "loading" || importStatus === "done"}
                        className={cn(
                          "px-2 py-1 rounded text-[11px] font-medium flex items-center gap-1 transition-colors cursor-pointer",
                          importStatus === "done"
                            ? "bg-emerald-500/10 text-emerald-600 border border-emerald-500/20"
                            : "bg-[#c15f3e]/10 text-[#c15f3e] hover:bg-[#c15f3e]/20 border border-[#c15f3e]/30"
                        )}
                      >
                        {importStatus === "loading" ? (
                          <>
                            <Loader2 className="w-3 h-3 animate-spin" />
                            <span>Importing...</span>
                          </>
                        ) : importStatus === "done" ? (
                          <>
                            <Check className="w-3 h-3" />
                            <span>Imported</span>
                          </>
                        ) : (
                          <>
                            <Plus className="w-3 h-3" />
                            <span>Import to Library & Graph</span>
                          </>
                        )}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </>
    );
  };

  const handleSelectFollowUp = useCallback((suggestion: string) => {
    setInputPrompt(suggestion);
    setComposerFocusTrigger((n) => n + 1);
  }, []);

  if (!isOpen) {
    return null;
  }

  return (
    <aside
      data-testid="graph-assistant-pane"
      className={cn(
        "h-full min-h-0 overflow-hidden flex flex-col bg-white dark:bg-[#1c1b18] border-l border-[#e8e4dc] dark:border-[#2e2b26] shrink-0 z-20 shadow-xs",
        className || "w-80 sm:w-96"
      )}
    >
      {/* 1. Header with WorkspaceThreadSwitcher (aligned with /reading Assistant) */}
      <div className="h-11 px-3 border-b border-[#e6dfd8] dark:border-[#2a2824] bg-white/80 dark:bg-[#1c1b18]/80 backdrop-blur-sm flex items-center justify-between text-ink dark:text-[#f3f2ef] shrink-0 relative z-30 gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <div className="w-6 h-6 rounded-lg bg-[#cc785c]/15 flex items-center justify-center text-[#cc785c] shrink-0">
            <Sparkles className="w-3.5 h-3.5" />
          </div>
          <h2 className="font-serif font-bold text-xs sm:text-sm text-ink dark:text-[#f3f2ef] leading-tight truncate">
            Assistant
          </h2>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            data-testid="new-conversation-btn"
            onClick={handleNewConversation}
            className="inline-flex items-center justify-center h-7 px-2 rounded-lg border border-[#e5dfd4] dark:border-[#38332c] bg-white/90 dark:bg-[#252320] hover:bg-coral-500/10 hover:border-coral-500/40 text-xs font-sans font-medium text-coral-600 dark:text-coral-400 transition-colors cursor-pointer shrink-0"
            title="New Chat"
            aria-label="New Chat"
          >
            <span>+ New Chat</span>
          </button>

          <WorkspaceThreadSwitcher
            threads={visibleThreads}
            activeThreadId={activeThreadIdState}
            onSelectThread={(tId) => {
              setStoreThreadId(tId);
              onSelectThread?.(tId);
            }}
            onNewThread={handleNewConversation}
            onRenameThread={handleRenameThread}
            onArchiveThread={handleArchiveThread}
            onDeleteThread={handleDeleteThread}
            isLoading={isLoadingThreads}
            newThreadLabel="New Conversation"
            placeholder="Chat History"
            triggerVariant="icon"
            popoverAlign="right"
          />

          {onToggleOpen && (
            <ActionTooltip label="Close AI Assistant" side="bottom">
              <button
                type="button"
                data-testid="close-assistant-pane-btn"
                onClick={onToggleOpen}
                className="inline-flex items-center justify-center w-7 h-7 rounded-lg border border-[#e5dfd4] dark:border-[#38332c] bg-white/80 dark:bg-[#252320] hover:bg-[#f5f1ea] dark:hover:bg-[#2e2b26] text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-100 transition-colors cursor-pointer shrink-0 shadow-2xs"
                title="Close AI Assistant"
                aria-label="Close AI Assistant"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </ActionTooltip>
          )}
        </div>
      </div>

      {/* 2. Unified Message List */}
      <UnifiedAssistantMessageList
        messages={messages}
        isGenerating={isStreaming}
        assistantName="Graph Agent"
        userName="You"
        onWikilinkClick={handleWikilinkClick}
        feedbackTargetType="graph_message"
        enableRetryOnDislike={true}
        onFeedbackChange={handleFeedbackChange}
        onRetryWithFeedback={handleRetryWithFeedback}
        onSelectFollowUp={handleSelectFollowUp}
        emptyStateProps={{
          title: "Socratic Graph Assistant",
          subtitle: "Explore knowledge graph lineages, detect research gaps, and discover arXiv papers.",
          prompts: GRAPH_ASSISTANT_PROMPTS,
          onSelectPrompt: (prompt) => {
            if (isStreaming || abortControllerRef.current) return;
            void handleSendPrompt(prompt);
          },
          recentChats: threads.map((t) => ({
            id: t.id,
            title: t.title,
            updatedAt: t.updated_at,
            messageCount: t.message_count,
          })),
          activeChatId: activeThreadIdState,
          maxRecentChats: 3,
          onSelectRecentChat: (tId) => {
            setStoreThreadId(tId);
            onSelectThread?.(tId);
          },
          testId: "chat-empty-state",
        }}
        renderMessageExtras={renderMessageExtras}
        className="px-3 sm:px-4 py-4 pb-6"
      />

      {/* 3. Bottom Composer */}
      <div className="p-3 border-t border-[#ece8df] dark:border-[#2a2824] bg-[#f5f1e8] dark:bg-[#1c1b18] shrink-0">
        <UnifiedAssistantComposer
          value={inputPrompt}
          onChange={setInputPrompt}
          onSend={handleSendPrompt}
          focusTrigger={composerFocusTrigger}
          isGenerating={isStreaming}
          onStopGeneration={handleStopStreaming}
          placeholder={messages.length > 0 ? "Ask a follow-up..." : "How can I help you?"}
          sendTitle="Send prompt"
          sendAriaLabel="Send prompt"
          showModelSelector={true}
          showReasoning={true}
          selectedModel={model}
          onSelectModel={(nextModel) => {
            setModel(nextModel);
            setStoreSelectedModel?.(nextModel);
          }}
          popoverAlign="right"
        />
      </div>
    </aside>
  );
}
