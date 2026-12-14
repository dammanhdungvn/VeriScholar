import { useState, useEffect, useContext, useRef, useCallback } from "react";
import {
  Sparkles,
  X,
  RotateCcw,
  RotateCw,
} from "lucide-react";
import { QueryClientContext } from "@tanstack/react-query";
import { useShallow } from "zustand/react/shallow";
import { useWritingStore } from "../stores/useWritingStore";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";
import { draftsApi } from "../api/draftsApi";
import { documentsApi } from "@/features/documents/api/documentsApi";
import { sessionsApi } from "@/features/sessions/api/sessionsApi";
import {
  UnifiedAssistantMessageList,
  UnifiedAssistantComposer,
  WorkspaceThreadSwitcher,
  SourceAttributionsStrip,
  useRafStreamBuffer,
  normalizeQuotesMetadata,
  type QueuedQuoteItem,
  type SourceAttributionItem,
  type UnifiedChatMessage,
  DEFAULT_COMPOSER_SKILLS,
  extractMentionsFromText,
  type ComposerSkillItem,
  type ComposerMentionItem,
  type PromptHint,
} from "@/components/shared/chat";
import type { TimelineEventItem, DraftThreadResponse, WorkspaceFileNode } from "../types";
import type { FeedbackSummary } from "@/features/feedback/api/feedbackApi";
import {
  createSafeObjectUrl,
  mergeAttachmentMetadataWithPreviews,
  normalizeAttachmentsMetadata,
  uploadImageAttachment,
  type UploadedAttachmentItem,
} from "@/features/attachments/api/attachmentsApi";
import { cn } from "@/lib/utils";
import { ActionTooltip } from "@/components/ui/tooltip";
import { normalizeWorkspaceTree } from "../lib/workspaceTreeUtils";
import {
  upsertBibtexEntry,
  resolveAttributionBibtex,
  insertCitationCommandIntoTex,
} from "../lib/bibtexUtils";

function flattenWorkspacePaths(nodes: WorkspaceFileNode[]): ComposerMentionItem[] {
  const folders: ComposerMentionItem[] = [];
  const files: ComposerMentionItem[] = [];

  function traverse(list: WorkspaceFileNode[]) {
    for (const node of list) {
      if (node.type === "directory") {
        const folderPath = node.path.endsWith("/") ? node.path : `${node.path}/`;
        folders.push({ path: folderPath, isDir: true });
        if (node.children && node.children.length > 0) {
          traverse(node.children);
        }
      } else {
        files.push({ path: node.path, isDir: false });
      }
    }
  }

  traverse(normalizeWorkspaceTree(nodes || []));

  const known = new Set(files.map((f) => f.path));
  if (!known.has("main.tex")) {
    files.push({ path: "main.tex", isDir: false });
  }
  if (!known.has("references.bib")) {
    files.push({ path: "references.bib", isDir: false });
  }

  return [...folders, ...files];
}

export const WRITING_STARTER_PROMPTS: PromptHint[] = [
  {
    label: "Literature Review",
    prompt:
      "Tra cứu các bài báo liên quan trong My Library (đặc biệt Attention Is All You Need, FlashAttention, PagedAttention) để viết mục Related Work ngắn gọn đúng ngôn ngữ của bản thảo kèm số liệu thực, chèn \\cite{} chuẩn vào references.bib, biên dịch PDF và giải thích kèm liệt kê rõ từng bài báo nguồn đã sử dụng bằng tiếng Việt.",
  },
  {
    label: "Formalize Equations",
    prompt:
      "Chuẩn hóa các công thức toán học cốt lõi của cơ chế Scaled Dot-Product Attention và Multi-Head Attention vào bản thảo LaTeX dựa trên tài liệu trong My Library, giải thích bằng tiếng Việt và biên dịch kiểm tra.",
  },
  {
    label: "Citation Consistency",
    prompt:
      "Kiểm tra đối chiếu toàn bộ trích dẫn \\cite{} trong main.tex với references.bib và My Library, báo cáo bằng tiếng Việt những số liệu hoặc khóa BibTeX cần đồng bộ và cập nhật chuẩn.",
  },
  {
    label: "Compile & Fix LaTeX",
    prompt:
      "Biên dịch bản thảo LaTeX hiện tại bằng CLSILatexCompiler, tự động đọc log sửa toàn bộ lỗi cú pháp nếu có rồi biên dịch lại ra PDF hoàn chỉnh và báo cáo ngắn gọn bằng tiếng Việt.",
  },
];

export interface WritingAssistantPaneProps {
  onSendAssistantPrompt?: (prompt: string) => Promise<void>;
  onClose?: () => void;
  externalPrompt?: string;
  pendingExternalMention?: { path: string; isDir?: boolean } | null;
  threadId?: string | null;
  onSelectThread?: (threadId: string | null) => void;
  onOpenWorkspaceFile?: (filePath: string, line?: number) => void;
  onWorkspaceSync?: (sync: {
    created_files?: string[];
    updated_files?: string[];
    deleted_files?: string[];
  }) => void;
}

export function WritingAssistantPane({
  onSendAssistantPrompt,
  onClose,
  externalPrompt,
  pendingExternalMention,
  threadId: controlledThreadId,
  onSelectThread,
  onOpenWorkspaceFile,
  onWorkspaceSync: onWorkspaceSyncProp,
}: WritingAssistantPaneProps) {
  const queryClient = useContext(QueryClientContext);

  const {
    activeDraftId,
    activeThreadId: storeThreadId,
    setActiveThreadId: setStoreThreadId,
    draft,
    setDraft,
    markSaved,
    setCompileResult,
    setPreviewPdfBlobUrl,
    setEditorContent,
    setEditorBibContent,
    assistantPrompt,
    setAssistantPrompt,
    queuedQuotes,
    removeQueuedQuote,
    clearQueuedQuotes,
    isAssisting,
    setAssisting,
    addExecutionBadge,
  } = useWritingStore(
    useShallow((s) => ({
      activeDraftId: s.activeDraftId,
      activeThreadId: s.activeThreadId,
      setActiveThreadId: s.setActiveThreadId,
      draft: s.draft,
      setDraft: s.setDraft,
      markSaved: s.markSaved,
      setCompileResult: s.setCompileResult,
      setPreviewPdfBlobUrl: s.setPreviewPdfBlobUrl,
      setEditorContent: s.setEditorContent,
      setEditorBibContent: s.setEditorBibContent,
      assistantPrompt: s.assistantPrompt,
      setAssistantPrompt: s.setAssistantPrompt,
      queuedQuotes: s.queuedQuotes,
      removeQueuedQuote: s.removeQueuedQuote,
      clearQueuedQuotes: s.clearQueuedQuotes,
      isAssisting: s.isAssisting,
      setAssisting: s.setAssisting,
      addExecutionBadge: s.addExecutionBadge,
    }))
  );

  const selectedModel = useDashboardStore((s) => s.selectedModel);
  const reasoningEffort = useDashboardStore((s) => s.reasoningEffort);

  const activeThreadIdState =
    controlledThreadId !== undefined ? controlledThreadId : storeThreadId;

  const [messages, setMessages] = useState<UnifiedChatMessage[]>([]);
  const [promptInput, setPromptInput] = useState("");
  const [composerFocusTrigger, setComposerFocusTrigger] = useState(0);
  const [activeSkill, setActiveSkill] = useState<string | null>(null);
  const [mentions, setMentions] = useState<string[]>([]);
  const [skillsList, setSkillsList] = useState<ComposerSkillItem[]>(DEFAULT_COMPOSER_SKILLS);

  const workspaceFiles = useWritingStore((s) => s.workspaceFiles);
  const workspacePaths = flattenWorkspacePaths(workspaceFiles);

  const [undoWarning, setUndoWarning] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [isUndoing, setIsUndoing] = useState(false);
  const [threads, setThreads] = useState<DraftThreadResponse[]>([]);
  const [isLoadingThreads, setIsLoadingThreads] = useState(false);
  const [savingSources, setSavingSources] = useState<Record<string, boolean>>({});
  const [savedSources, setSavedSources] = useState<Record<string, boolean>>({});

  const currentAssistantMessageIdRef = useRef<string | null>(null);
  const createdThreadDuringStreamRef = useRef<string | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);
  const isSendingRef = useRef(false);
  const previewRefreshSeqRef = useRef(0);

  const refreshPreviewPdf = useCallback(
    async (draftId: string): Promise<boolean> => {
      if (!draftId || typeof draftsApi.getPreviewPdfBlob !== "function") return false;
      const initialState = useWritingStore.getState();
      const initialDraftId = initialState.activeDraftId ?? initialState.draft?.id;
      if (initialDraftId !== draftId) return false;
      const seq = ++previewRefreshSeqRef.current;
      try {
        const blob = await draftsApi.getPreviewPdfBlob(draftId);
        if (blob && (blob instanceof Blob || typeof (blob as any)?.size === "number")) {
          const currentState = useWritingStore.getState();
          const currentDraftId = currentState.activeDraftId ?? currentState.draft?.id;
          if (seq !== previewRefreshSeqRef.current || currentDraftId !== draftId) {
            return false;
          }
          const url = URL.createObjectURL(blob);
          const prevUrl = currentState.previewPdfBlobUrl;
          if (
            prevUrl &&
            prevUrl !== url &&
            prevUrl.startsWith("blob:") &&
            typeof URL.revokeObjectURL === "function"
          ) {
            URL.revokeObjectURL(prevUrl);
          }
          setPreviewPdfBlobUrl(url);
          return true;
        }
        return false;
      } catch (e) {
        console.error("Failed to refresh PDF preview:", e);
        return false;
      }
    },
    [setPreviewPdfBlobUrl]
  );

  // Hydrate available skills from backend
  useEffect(() => {
    if (!activeDraftId || typeof draftsApi.listWorkspaceSkills !== "function") return;
    let isMounted = true;
    try {
      const p = draftsApi.listWorkspaceSkills(activeDraftId);
      if (p && typeof (p as any).then === "function") {
        (p as Promise<any>)
          .then((skills) => {
            if (!isMounted || !Array.isArray(skills)) return;
            setSkillsList(
              skills.map((s) => ({
                name: s.name,
                command: s.command.startsWith("/") ? s.command : `/${s.command}`,
                description: s.description,
                category: s.category,
                source: s.source,
              }))
            );
          })
          .catch((err) => {
            console.warn("Failed to list workspace skills", err);
          });
      }
    } catch (err) {
      console.warn("Failed to invoke listWorkspaceSkills", err);
    }
    return () => {
      isMounted = false;
    };
  }, [activeDraftId]);

  const fetchThreads = useCallback(async () => {
    if (!activeDraftId || typeof draftsApi.listDraftThreads !== "function") return;
    try {
      setIsLoadingThreads(true);
      const res = await draftsApi.listDraftThreads(activeDraftId);
      if (Array.isArray(res)) {
        setThreads(res);
      }
    } catch (err) {
      console.warn("Failed to list draft threads", err);
    } finally {
      setIsLoadingThreads(false);
    }
  }, [activeDraftId]);

  useEffect(() => {
    fetchThreads();
  }, [fetchThreads]);

  const handleNewThread = () => {
    onSelectThread?.(null);
    setStoreThreadId(null);
  };

  const handleRenameThread = async (tId: string, newTitle: string) => {
    if (!activeDraftId || typeof draftsApi.renameDraftThread !== "function") return;
    try {
      await draftsApi.renameDraftThread(activeDraftId, tId, newTitle);
      await fetchThreads();
      queryClient?.invalidateQueries({ queryKey: ["sessions"] });
      queryClient?.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
      queryClient?.invalidateQueries({ queryKey: ["writing", "threads"] });
    } catch (err) {
      console.error("Failed to rename draft thread:", err);
    }
  };

  const handleArchiveThread = async (tId: string) => {
    try {
      if (typeof sessionsApi.batchArchiveSessions === "function") {
        await sessionsApi.batchArchiveSessions([tId], true);
      }
      await fetchThreads();
      queryClient?.invalidateQueries({ queryKey: ["sessions"] });
      queryClient?.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
      queryClient?.invalidateQueries({ queryKey: ["writing", "threads"] });
      if (activeThreadIdState === tId) {
        onSelectThread?.(null);
        setStoreThreadId(null);
      }
    } catch (err) {
      console.error("Failed to archive thread:", err);
    }
  };

  const handleDeleteThread = async (tId: string) => {
    try {
      if (typeof sessionsApi.deleteSession === "function") {
        await sessionsApi.deleteSession(tId);
      }
      await fetchThreads();
      queryClient?.invalidateQueries({ queryKey: ["sessions"] });
      queryClient?.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
      queryClient?.invalidateQueries({ queryKey: ["writing", "threads"] });
      if (activeThreadIdState === tId) {
        onSelectThread?.(null);
        setStoreThreadId(null);
      }
    } catch (err) {
      console.error("Failed to delete thread:", err);
    }
  };

  useEffect(() => {
    if (pendingExternalMention?.path) {
      const isDir = Boolean(pendingExternalMention.isDir);
      const cleanPath =
        isDir && !pendingExternalMention.path.endsWith("/")
          ? `${pendingExternalMention.path}/`
          : pendingExternalMention.path;
      setMentions((prev) => (prev.includes(cleanPath) ? prev : [...prev, cleanPath]));
      const mention = isDir
        ? `@${pendingExternalMention.path}/`
        : `@${pendingExternalMention.path}`;
      setPromptInput((prev) => (prev ? `${prev} ${mention}` : mention));
    }
  }, [pendingExternalMention]);

  const rafBuffer = useRafStreamBuffer<"thought" | "content">((key, delta) => {
    setMessages((prev) =>
      prev.map((msg) => {
        if (msg.id !== currentAssistantMessageIdRef.current) return msg;
        if (key === "thought") {
          return {
            ...msg,
            thought: (msg.thought || "") + delta,
          };
        }
        return {
          ...msg,
          isThinkingActive: false,
          content: (msg.content || "") + delta,
        };
      })
    );
  });

  // 1. Hydrate messages from thread if activeThreadIdState is present, otherwise reset to Standby
  useEffect(() => {
    if (!activeDraftId) {
      setMessages([]);
      return;
    }

    if (!activeThreadIdState) {
      if (!abortControllerRef.current) {
        setMessages([]);
      }
      return;
    }

    if (
      abortControllerRef.current ||
      createdThreadDuringStreamRef.current === activeThreadIdState
    ) {
      return;
    }

    let isMounted = true;
    const loadThreadMessages = async () => {
      if (typeof draftsApi.listThreadMessages !== "function") return;
      try {
        setMessages([]);
        const msgs = await draftsApi.listThreadMessages(
          activeDraftId,
          activeThreadIdState
        );
        if (!isMounted) return;
        if (Array.isArray(msgs)) {
          setMessages(
            msgs.map((m) => {
              const hydratedQuotes = normalizeQuotesMetadata(
                m.quotes_metadata ?? (m as any).quotes
              );
              const hydratedAttachments = normalizeAttachmentsMetadata(
                m.attachments_metadata ?? (m as any).attachments
              );
              return {
                id: m.id,
                role: (m.role as "user" | "assistant" | "system") || "assistant",
                content: m.content || "",
                thought: m.reasoning_trace || (m as any).thought || undefined,
                thought_duration_seconds:
                  m.thought_duration_seconds ?? m.thoughtDurationSeconds ?? (m as any).durationSeconds ?? undefined,
                workedSeconds: m.worked_seconds ?? m.workedSeconds ?? undefined,
                worked_seconds: m.worked_seconds ?? m.workedSeconds ?? undefined,
                timelineEvents: Array.isArray(m.timeline_events)
                  ? m.timeline_events
                  : Array.isArray((m as any).timelineEvents)
                  ? (m as any).timelineEvents
                  : undefined,
                toolCalls: Array.isArray(m.tool_calls) ? m.tool_calls : undefined,
                sourceAttributions:
                  Array.isArray(m.source_attributions) && m.source_attributions.length > 0
                    ? m.source_attributions
                    : Array.isArray((m as any).sourceAttributions) &&
                      (m as any).sourceAttributions.length > 0
                    ? (m as any).sourceAttributions
                    : undefined,
                followUpSuggestions: (() => {
                  const raw = Array.isArray(m.follow_up_suggestions)
                    ? m.follow_up_suggestions
                    : Array.isArray((m as any).followUpSuggestions)
                    ? (m as any).followUpSuggestions
                    : undefined;
                  if (!raw) return undefined;
                  const filtered = raw.filter(
                    (s: unknown): s is string => typeof s === "string" && s.trim().length > 0
                  );
                  return filtered.length > 0 ? filtered : undefined;
                })(),
                ...(hydratedQuotes
                  ? { quotes: hydratedQuotes, quotes_metadata: hydratedQuotes }
                  : {}),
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
      } catch (e) {
        console.warn("Failed to load thread messages", e);
      }
    };

    loadThreadMessages();

    return () => {
      isMounted = false;
    };
  }, [activeDraftId, activeThreadIdState]);

  // Zero-Click Focus when selection context buffer is passed
  useEffect(() => {
    const promptToSet =
      externalPrompt !== undefined ? externalPrompt : assistantPrompt;
    if (promptToSet) {
      const timer = setTimeout(() => {
        setPromptInput(promptToSet);
      }, 0);
      return () => clearTimeout(timer);
    }
  }, [externalPrompt, assistantPrompt]);

  const handleUndo = async () => {
    if (!activeDraftId) return;
    try {
      setIsUndoing(true);
      setUndoWarning(null);

      const store = useWritingStore.getState();
      const preUndoSnapshot = store.draft?.previous_snapshot;

      const restored = await draftsApi.undoDraft(activeDraftId);
      if (restored) {
        setEditorContent(restored.content);
        setEditorBibContent(restored.bib_content || "");
        if (draft) {
          setDraft(restored);
        }
      }

      // Refresh workspace file tree
      if (typeof store.fetchWorkspaceFiles === "function") {
        await store.fetchWorkspaceFiles(activeDraftId);
      }

      // Reload/close affected open subfile tabs
      const snapshotFiles =
        preUndoSnapshot?.files ||
        preUndoSnapshot?.undo?.files ||
        preUndoSnapshot?.redo?.files;
      if (snapshotFiles && typeof snapshotFiles === "object") {
        for (const [subfilePath, expectedContent] of Object.entries(snapshotFiles)) {
          if (expectedContent === null) {
            store.closeWorkspaceTab?.(subfilePath);
          } else if (store.openFiles?.includes(subfilePath)) {
            store.reloadWorkspaceFileFromDisk?.(activeDraftId, subfilePath);
          }
        }
      }
    } catch (err: any) {
      const msg =
        err?.message ||
        "No previous backup snapshot available to undo.";
      setUndoWarning(msg);
    } finally {
      setIsUndoing(false);
    }
  };

  const handleOpenFile = (filePath: string, line?: number) => {
    if (onOpenWorkspaceFile) {
      onOpenWorkspaceFile(filePath, line);
      return;
    }
    const storeState = useWritingStore.getState() as any;
    if (typeof storeState.openWorkspaceFile === "function") {
      storeState.openWorkspaceFile(filePath, line);
    } else if (filePath === "main.tex" || filePath === "references.bib") {
      storeState.setActiveFile?.(filePath);
    }
  };

  const handleQuoteClick = (quote: QueuedQuoteItem) => {
    if (quote.filePath) {
      handleOpenFile(quote.filePath, quote.lineStart ?? undefined);
    }
  };

  const handleSendPrompt = async (
    textToSend?: string,
    options?: {
      activeSkill?: string | null;
      mentions?: string[];
      quotes?: QueuedQuoteItem[];
      images?: File[];
    }
  ) => {
    const effectiveQuotes =
      options?.quotes && options.quotes.length > 0
        ? options.quotes
        : queuedQuotes;
    const hasQuotes = effectiveQuotes.length > 0;
    const effectiveImages =
      options?.images && options.images.length > 0 ? options.images : undefined;
    const hasImages = Boolean(effectiveImages && effectiveImages.length > 0);
    const rawText =
      typeof textToSend === "string" && textToSend.trim()
        ? textToSend
        : promptInput.trim()
        ? promptInput
        : hasQuotes
        ? effectiveQuotes.length === 1
          ? "Explain or review this quoted section."
          : "Explain or review these quoted sections."
        : hasImages
        ? "Analyze this uploaded image or formula."
        : "";
    if (
      !rawText.trim() ||
      !activeDraftId ||
      isAssisting ||
      useWritingStore.getState().isAssisting ||
      abortControllerRef.current ||
      isSendingRef.current
    ) {
      return;
    }
    isSendingRef.current = true;
    try {
    const p = rawText.trim();

    // 1. Auto-save all dirty buffers before chat, aborting cleanly if save fails
    const store = useWritingStore.getState();
    const dirtyFilesMap = store.dirtyFiles || {};
    const isMainDirty = Boolean(dirtyFilesMap["main.tex"]);
    const isBibDirty = Boolean(dirtyFilesMap["references.bib"]);
    const dirtySubfiles = Object.keys(dirtyFilesMap).filter(
      (f) => dirtyFilesMap[f] && f !== "main.tex" && f !== "references.bib"
    );

    if (isMainDirty || isBibDirty || dirtySubfiles.length > 0) {
      try {
        if (isMainDirty || isBibDirty) {
          if (typeof draftsApi.updateDraft === "function" && activeDraftId) {
            const updated = await draftsApi.updateDraft(activeDraftId, {
              content: store.editorContent,
              bib_content: store.editorBibContent,
              version: store.draft?.version,
            });
            if (updated) {
              store.markSaved(updated);
            }
          }
        }

        for (const subfilePath of dirtySubfiles) {
          const fileContent = store.fileContents[subfilePath] ?? "";
          if (typeof draftsApi.saveWorkspaceFileContent === "function" && activeDraftId) {
            await draftsApi.saveWorkspaceFileContent(
              activeDraftId,
              subfilePath,
              fileContent
            );
          }
        }

        useWritingStore.setState((s) => {
          const nextDirty = { ...s.dirtyFiles };
          delete nextDirty["main.tex"];
          delete nextDirty["references.bib"];
          for (const f of dirtySubfiles) {
            delete nextDirty[f];
          }
          return {
            dirtyFiles: nextDirty,
            isDirty: Object.values(nextDirty).some(Boolean),
          };
        });
        setSaveError(null);
      } catch (saveErr: any) {
        console.error("Auto-save failed before sending prompt:", saveErr);
        const errMsg = saveErr?.message || "Failed to auto-save files before sending prompt.";
        setSaveError(errMsg);
        return; // Abort prompt send cleanly
      }
    }

    setPromptInput("");
    setAssistantPrompt("");
    if (hasQuotes) {
      clearQueuedQuotes();
    }

    const parsedSkillFromPrompt = (() => {
      const slashMatch = p.match(/^\/([a-zA-Z0-9_\-]+)/);
      if (slashMatch) {
        const cmdName = slashMatch[1].toLowerCase();
        const found = skillsList.find(
          (s) =>
            s.name.toLowerCase() === cmdName ||
            s.command.toLowerCase().replace(/^\//, "") === cmdName
        );
        return found ? found.name : cmdName;
      }
      return null;
    })();

    const effectiveActiveSkill =
      options?.activeSkill ?? activeSkill ?? parsedSkillFromPrompt ?? null;

    const extractedMentions = extractMentionsFromText(p);
    const combinedMentions = Array.from(
      new Set([
        ...(options?.mentions ?? []),
        ...mentions,
        ...extractedMentions,
      ])
    );

    setActiveSkill(null);
    setMentions([]);

    const userMsgId = `user-${Date.now()}`;
    const assistantMsgId = `assistant-${Date.now()}`;
    let resolvedAssistantMsgId = assistantMsgId;
    currentAssistantMessageIdRef.current = assistantMsgId;

    const optimisticAttachments: UploadedAttachmentItem[] | undefined =
      effectiveImages
        ? effectiveImages.map((file, idx) => ({
            id: `pending-att-${Date.now()}-${idx}`,
            filename: file.name,
            mime_type: file.type || "image/png",
            size_bytes: file.size,
            url: "",
            previewUrl: createSafeObjectUrl(file),
          }))
        : undefined;

    setMessages((prev) => [
      ...prev,
      {
        id: userMsgId,
        role: "user",
        content: p,
        ...(hasQuotes
          ? { quotes: effectiveQuotes, quotes_metadata: effectiveQuotes }
          : {}),
        ...(optimisticAttachments
          ? {
              attachments: optimisticAttachments,
              attachments_metadata: optimisticAttachments,
            }
          : {}),
      },
      {
        id: assistantMsgId,
        role: "assistant",
        content: "",
        thought: "",
        isThinkingActive: false,
        is_streaming: true,
        isStreaming: true,
        created_at: new Date().toISOString(),
      },
    ]);

    setAssisting(true);

    let attachmentIds: string[] = [];
    if (effectiveImages && effectiveImages.length > 0) {
      try {
        const uploaded = await Promise.all(
          effectiveImages.map((file) => uploadImageAttachment(file, "writing"))
        );
        attachmentIds = uploaded.map((a) => a.id);
        const merged = mergeAttachmentMetadataWithPreviews(
          uploaded,
          optimisticAttachments
        );
        if (merged) {
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === userMsgId
                ? { ...msg, attachments: merged, attachments_metadata: merged }
                : msg
            )
          );
        }
      } catch (uploadErr) {
        console.error("Failed to upload writing image attachment:", uploadErr);
        setMessages((prev) =>
          prev.map((msg) =>
            msg.id === assistantMsgId
              ? {
                  ...msg,
                  is_streaming: false,
                  isStreaming: false,
                  isThinkingActive: false,
                  content:
                    "❌ Failed to upload image attachment. Please check the file format (PNG/JPEG/WEBP, <= 10 MB) and try again.",
                }
              : msg
          )
        );
        setAssisting(false);
        return;
      }
    }

    const controller = new AbortController();
    abortControllerRef.current = controller;
    let compiledDuringTurn = false;
    let workspaceMutatedDuringTurn = false;
    let refreshedPdfSinceLastEdit = false;
    let compileRefreshPromise: Promise<boolean> | null = null;
    let rootBibRemovedDuringTurn = false;
    let hasHandledStreamError = false;

    try {
      const streamAssistantChat =
        draftsApi.streamCoauthorChat || draftsApi.streamDraftChat;
      await streamAssistantChat.call(
        draftsApi,
        activeDraftId,
        p,
        {
          signal: controller.signal,
          model: selectedModel,
          reasoningEffort,
          thread_id: activeThreadIdState ?? null,
          create_new_thread: !activeThreadIdState,
          active_skill: effectiveActiveSkill,
          mentions: combinedMentions,
          ...(hasQuotes ? { quotes: effectiveQuotes } : {}),
          ...(attachmentIds.length > 0
            ? { attachment_ids: attachmentIds }
            : {}),
          onThreadCreated: (payload) => {
            if (payload?.thread_id) {
              createdThreadDuringStreamRef.current = payload.thread_id;
              setStoreThreadId(payload.thread_id);
              onSelectThread?.(payload.thread_id);
              void fetchThreads();
              queryClient?.invalidateQueries({ queryKey: ["sessions"] });
              queryClient?.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
              queryClient?.invalidateQueries({ queryKey: ["sessions", "list"] });
              queryClient?.invalidateQueries({ queryKey: ["writing", "threads"] });
            }
          },
          onReasoning: (reasoningText) => {
            setMessages((prev) => {
              const target = prev.find((m) => m.id === resolvedAssistantMsgId);
              if (!target || target.isThinkingActive) return prev;
              return prev.map((msg) =>
                msg.id === resolvedAssistantMsgId ? { ...msg, isThinkingActive: true } : msg
              );
            });
            rafBuffer.enqueue("thought", reasoningText);
          },
          onReasoningDone: (payload) => {
            rafBuffer.flushKey("thought");
            setMessages((prev) =>
              prev.map((msg) => {
                if (msg.id !== resolvedAssistantMsgId) return msg;
                return {
                  ...msg,
                  isThinkingActive: false,
                  thought_duration_seconds:
                    payload?.duration_seconds ?? msg.thought_duration_seconds,
                };
              })
            );
          },
          onTimelineItem: (item: TimelineEventItem) => {
            rafBuffer.flushKey("thought");
            setMessages((prev) =>
              prev.map((msg) => {
                if (msg.id !== resolvedAssistantMsgId) return msg;
                const currentEvents = msg.timelineEvents ? [...msg.timelineEvents] : [];
                const existingIdx = currentEvents.findIndex((e) => e.id === item.id);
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
          onWorkspaceSync: (sync) => {
            if (
              (sync?.created_files?.length ?? 0) > 0 ||
              (sync?.updated_files?.length ?? 0) > 0 ||
              (sync?.deleted_files?.length ?? 0) > 0
            ) {
              workspaceMutatedDuringTurn = true;
              refreshedPdfSinceLastEdit = false;
              compileRefreshPromise = null;
            }
            if (sync?.deleted_files?.includes("references.bib")) {
              rootBibRemovedDuringTurn = true;
            }
            if (
              sync?.created_files?.includes("references.bib") ||
              sync?.updated_files?.includes("references.bib")
            ) {
              rootBibRemovedDuringTurn = false;
            }
            if (onWorkspaceSyncProp) {
              onWorkspaceSyncProp(sync);
            } else {
              const storeState = useWritingStore.getState() as any;
              if (typeof storeState.applyWorkspaceSync === "function") {
                storeState.applyWorkspaceSync(sync);
              }
            }
          },
          onCompileAttempt: (payload) => {
            if (payload?.success) {
              compiledDuringTurn = true;
              const liveState = useWritingStore.getState();
              const targetId = activeDraftId || liveState.draft?.id;
              const liveDraftId = liveState.activeDraftId ?? liveState.draft?.id;
              if (targetId && liveDraftId === targetId) {
                setCompileResult(null);
                refreshedPdfSinceLastEdit = true;
                compileRefreshPromise = refreshPreviewPdf(targetId);
              }
            }
          },
          onBadge: (badge) => {
            addExecutionBadge(badge);
            setMessages((prev) =>
              prev.map((msg) => {
                if (msg.id === resolvedAssistantMsgId) {
                  const currentBadges = (msg as any).badges || [];
                  return currentBadges.includes(badge)
                    ? msg
                    : { ...msg, badges: [...currentBadges, badge] };
                }
                return msg;
              })
            );
          },
          onToken: (token) => {
            rafBuffer.enqueue("content", token);
          },
          onComplete: async (data) => {
            rafBuffer.flushAll();
            setAssisting(false);
            const prevId = resolvedAssistantMsgId;
            const nextId =
              typeof data?.message_id === "string" && data.message_id.trim()
                ? data.message_id.trim()
                : prevId;
            resolvedAssistantMsgId = nextId;
            const completeAttachments = normalizeAttachmentsMetadata(
              data?.attachments_metadata ?? data?.attachmentsMetadata
            );
            setMessages((prev) =>
              prev.map((msg) => {
                if (msg.id === userMsgId && completeAttachments) {
                  const mergedUserAtts = mergeAttachmentMetadataWithPreviews(
                    completeAttachments,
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
                const completeAttributions = Array.isArray(data?.source_attributions)
                  ? data.source_attributions
                  : Array.isArray(data?.sourceAttributions)
                  ? data.sourceAttributions
                  : undefined;
                const rawFollowUps = Array.isArray(data?.follow_up_suggestions)
                  ? data.follow_up_suggestions
                  : Array.isArray(data?.followUpSuggestions)
                  ? data.followUpSuggestions
                  : undefined;
                const completeFollowUps = rawFollowUps
                  ? rawFollowUps.filter(
                      (s: unknown): s is string => typeof s === "string" && s.trim().length > 0
                    )
                  : undefined;
                return {
                  ...msg,
                  id: nextId,
                  is_streaming: false,
                  isStreaming: false,
                  isThinkingActive: false,
                  thought: data?.reasoning_trace ?? msg.thought,
                  thought_duration_seconds:
                    data?.thought_duration_seconds ?? msg.thought_duration_seconds,
                  workedSeconds: data?.worked_seconds ?? msg.workedSeconds,
                  timelineEvents: data?.timeline_events ?? msg.timelineEvents,
                  sourceAttributions:
                    completeAttributions && completeAttributions.length > 0
                      ? completeAttributions
                      : msg.sourceAttributions,
                  followUpSuggestions:
                    completeFollowUps && completeFollowUps.length > 0
                      ? completeFollowUps
                      : msg.followUpSuggestions,
                };
              })
            );
            if (data?.main_tex) {
              setEditorContent(data.main_tex);
            }
            if (typeof data?.bib_content === "string") {
              const currentStore = useWritingStore.getState();
              const rootBibAbsent =
                !("references.bib" in currentStore.fileContents) &&
                !currentStore.openFiles.includes("references.bib");
              if (data.bib_content === "" && (rootBibAbsent || rootBibRemovedDuringTurn)) {
                useWritingStore.setState((s) => {
                  const nextFileContents = { ...s.fileContents };
                  const nextDirtyFiles = { ...s.dirtyFiles };
                  delete nextFileContents["references.bib"];
                  delete nextDirtyFiles["references.bib"];
                  return {
                    editorBibContent: "",
                    fileContents: nextFileContents,
                    dirtyFiles: nextDirtyFiles,
                  };
                });
              } else {
                setEditorBibContent(data.bib_content);
              }
            }

            const currentDraft = useWritingStore.getState().draft;
            if (currentDraft) {
              const updatedDraft = {
                ...currentDraft,
                version: data?.version ?? currentDraft.version,
                previous_snapshot:
                  data?.previous_snapshot !== undefined
                    ? data.previous_snapshot
                    : currentDraft.previous_snapshot,
                content: data?.main_tex ?? currentDraft.content,
                bib_content:
                  typeof data?.bib_content === "string"
                    ? data.bib_content
                    : currentDraft.bib_content,
              };
              markSaved(updatedDraft);
            }
            useWritingStore.setState({ isDirty: false });

            void fetchThreads();
            queryClient?.invalidateQueries({ queryKey: ["sessions"] });
            queryClient?.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
            queryClient?.invalidateQueries({ queryKey: ["writing", "threads"] });

            const targetId = activeDraftId || currentDraft?.id;
            if (workspaceMutatedDuringTurn && targetId) {
              const storeState = useWritingStore.getState();
              if (typeof storeState.fetchWorkspaceFiles === "function") {
                void storeState.fetchWorkspaceFiles(targetId);
              }
            }

            // Refresh PDF preview asynchronously without blocking chat completion UI
            const didTurnCompile = compiledDuringTurn || data?.compilation_status === "success";
            if ((didTurnCompile || data?.main_tex) && targetId) {
              void (async () => {
                let refreshed = false;
                if (refreshedPdfSinceLastEdit && compileRefreshPromise) {
                  refreshed = await compileRefreshPromise;
                }
                if (!refreshed) {
                  refreshed = await refreshPreviewPdf(targetId);
                }
                if (refreshed && didTurnCompile) {
                  setCompileResult(null);
                }
              })();
            }
          },
          onFollowUps: (data: {
            message_id?: string;
            follow_up_suggestions?: string[] | null;
          }) => {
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
                : resolvedAssistantMsgId;
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === targetId || msg.id === resolvedAssistantMsgId
                  ? { ...msg, followUpSuggestions: validFollowUps }
                  : msg
              )
            );
          },
          onError: (err) => {
            hasHandledStreamError = true;
            rafBuffer.flushAll();
            console.error("Stream draft chat error:", err);
            const errorMsg =
              typeof err === "string"
                ? err
                : err?.error || err?.message || "Có lỗi xảy ra khi trợ lý AI xử lý yêu cầu.";
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === resolvedAssistantMsgId
                  ? {
                      ...msg,
                      is_streaming: false,
                      isStreaming: false,
                      isThinkingActive: false,
                      content: msg.content
                        ? `${msg.content}\n\n❌ ${errorMsg}`
                        : `❌ ${errorMsg}`,
                    }
                  : msg
              )
            );
          },
        }
      );
    } catch (err: any) {
      rafBuffer.flushAll();
      if (err?.name !== "AbortError" && !hasHandledStreamError) {
        console.error("Failed to stream chat:", err);
        const errMsg =
          typeof err === "string"
            ? err
            : err?.message || "Không thể kết nối tới AI Writing Assistant. Vui lòng thử lại.";
        setMessages((prev) =>
          prev.map((msg) =>
            msg.id === resolvedAssistantMsgId
              ? {
                  ...msg,
                  is_streaming: false,
                  isStreaming: false,
                  isThinkingActive: false,
                  content: msg.content ? `${msg.content}\n\n❌ ${errMsg}` : `❌ ${errMsg}`,
                }
              : msg
          )
        );
      }
    } finally {
      rafBuffer.flushAll();
      setMessages((prev) =>
        prev.map((msg) =>
          msg.id === resolvedAssistantMsgId && (msg.is_streaming || msg.isStreaming)
            ? { ...msg, is_streaming: false, isStreaming: false, isThinkingActive: false }
            : msg
        )
      );
      setAssisting(false);
      abortControllerRef.current = null;
      createdThreadDuringStreamRef.current = null;
    }

    if (onSendAssistantPrompt) {
      await onSendAssistantPrompt(p);
    }
    } finally {
      isSendingRef.current = false;
    }
  };

  const handleFeedbackChange = useCallback(
    (messageId: string, feedback: FeedbackSummary | null) => {
      setMessages((prev) =>
        prev.map((msg) => (msg.id === messageId ? { ...msg, feedback } : msg))
      );
    },
    []
  );

  const handleSelectFollowUp = useCallback((suggestion: string) => {
    setPromptInput(suggestion);
    setComposerFocusTrigger((n) => n + 1);
  }, []);

  const promptPresets = [
    "Draft Literature Review",
    "Formalize LaTeX Equations",
    "Verify Citations",
  ];

  const latexQuickChips = (
    <div className="flex items-center gap-1.5 px-1 overflow-x-auto min-w-0 py-0.5 no-scrollbar">
      {promptPresets.map((preset, i) => (
        <button
          key={i}
          type="button"
          onClick={() => {
            setPromptInput(preset);
          }}
          className="text-xs px-2.5 py-1 rounded-full bg-white dark:bg-[#252320] border border-[#e2dcd2] dark:border-[#2e2b26] text-muted hover:text-ink dark:text-zinc-300 hover:border-coral-500/40 transition-all cursor-pointer shadow-2xs whitespace-nowrap shrink-0"
        >
          {preset}
        </button>
      ))}
    </div>
  );

  const previousSnapshot = draft?.previous_snapshot;
  const isRedoAvailable = Boolean(previousSnapshot?.redo && !previousSnapshot?.undo);
  const isUndoAvailable = Boolean(
    previousSnapshot?.undo ||
      (!previousSnapshot?.undo && !previousSnapshot?.redo && previousSnapshot?.content)
  );
  const hasSnapshot = isRedoAvailable || isUndoAvailable;

  const handleInsertCitationFromAttribution = useCallback(
    (item: SourceAttributionItem) => {
      const storeState = useWritingStore.getState();
      const { citeKey, bibEntry } = resolveAttributionBibtex(item);

      const currentBib =
        storeState.fileContents["references.bib"] ??
        storeState.editorBibContent ??
        "";
      const { bibContent: nextBib, inserted } = upsertBibtexEntry(
        currentBib,
        citeKey,
        bibEntry
      );
      if (inserted) {
        storeState.setWorkspaceFileContent("references.bib", nextBib);
      }

      const targetTexFile = storeState.activeFile?.endsWith(".tex")
        ? storeState.activeFile
        : "main.tex";
      const currentTex =
        storeState.fileContents[targetTexFile] ??
        (targetTexFile === "main.tex" ? storeState.editorContent : "");
      const activeSelection =
        storeState.activeFile === targetTexFile ? storeState.selectionRange : null;

      const { texContent: nextTex, nextCursor } = insertCitationCommandIntoTex(
        currentTex,
        citeKey,
        activeSelection
      );
      storeState.setWorkspaceFileContent(targetTexFile, nextTex);
      if (storeState.activeFile === targetTexFile) {
        storeState.setSelectionRange({ start: nextCursor, end: nextCursor });
      }
    },
    []
  );

  const handleSaveArxivSource = useCallback(async (item: SourceAttributionItem) => {
    setSavingSources((prev) => ({ ...prev, [item.id]: true }));
    try {
      await documentsApi.ingestDocument({
        title: item.title,
        arxiv_id: item.arxiv_id ?? null,
        publication_year: item.year ?? null,
        abstract: item.snippet ?? null,
        pdf_url: item.arxiv_id ? `https://arxiv.org/pdf/${item.arxiv_id}.pdf` : null,
        ...(Array.isArray(item.authors) && item.authors.length > 0
          ? { authors: item.authors }
          : {}),
        is_persistent: true,
      });
      queryClient?.invalidateQueries({ queryKey: ["documents"] });
      queryClient?.invalidateQueries({ queryKey: ["library", "graph"] });
      queryClient?.invalidateQueries({ queryKey: ["folders"] });
      setSavedSources((prev) => ({ ...prev, [item.id]: true }));
    } catch (err) {
      console.error("Failed to save arXiv paper from writing assistant:", err);
    } finally {
      setSavingSources((prev) => ({ ...prev, [item.id]: false }));
    }
  }, [queryClient]);

  const renderMessageExtras = (msg: UnifiedChatMessage) => {
    const customBadges = (msg as any).badges as string[] | undefined;
    const attributions = msg.sourceAttributions || [];
    if (
      (!customBadges || customBadges.length === 0) &&
      attributions.length === 0
    ) {
      return null;
    }
    return (
      <>
        {customBadges && customBadges.length > 0 && (
          <div className="flex flex-wrap gap-1.5 pt-1">
            {customBadges.map((badge, idx) => (
              <span
                key={idx}
                className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-sans font-medium bg-coral-500/10 text-coral-700 dark:text-coral-300 border border-coral-500/20 animate-in fade-in"
              >
                {badge}
              </span>
            ))}
          </div>
        )}
        {attributions.length > 0 && (
          <SourceAttributionsStrip
            attributions={attributions}
            workspace="writing"
            onSelectLibrarySource={handleInsertCitationFromAttribution}
            onSaveArxivSource={handleSaveArxivSource}
            onInsertBibtexSource={handleInsertCitationFromAttribution}
            savingIds={savingSources}
            savedIds={savedSources}
          />
        )}
      </>
    );
  };

  const emptyStateProps = {
    title: "AI Academic Co-Author",
    subtitle:
      "Draft literature reviews, formalize LaTeX equations, and verify BibTeX citations.",
    prompts: WRITING_STARTER_PROMPTS,
    onSelectPrompt: (p: string) => {
      if (
        isAssisting ||
        useWritingStore.getState().isAssisting ||
        abortControllerRef.current ||
        isSendingRef.current
      ) {
        return;
      }
      void handleSendPrompt(p);
    },
    recentChats: threads.map((t) => ({
      id: t.id,
      title: t.title,
      updatedAt: t.updated_at,
      messageCount: t.message_count,
    })),
    activeChatId: activeThreadIdState,
    maxRecentChats: 2,
    onSelectRecentChat: (tId: string) => {
      onSelectThread?.(tId);
      setStoreThreadId(tId);
    },
  };

  return (
    <div
      data-testid="writing-assistant-pane-root"
      onDragOver={(e) => {
        if (e.dataTransfer.types.includes("application/x-verischolar-path")) {
          e.preventDefault();
          e.dataTransfer.dropEffect = "copy";
        }
      }}
      onDrop={(e) => {
        const data = e.dataTransfer.getData("application/x-verischolar-path");
        if (data) {
          e.preventDefault();
          try {
            const { path, isDir } = JSON.parse(data);
            if (path) {
              const cleanPath = isDir && !path.endsWith("/") ? `${path}/` : path;
              setMentions((prev) => (prev.includes(cleanPath) ? prev : [...prev, cleanPath]));
              const mention = isDir ? `@${path}/` : `@${path}`;
              setPromptInput((prev) => (prev ? `${prev} ${mention}` : mention));
            }
          } catch {
            // ignore
          }
        }
      }}
      className="w-full h-full flex flex-col bg-[#faf9f5] dark:bg-[#181715] overflow-hidden select-text shrink-0 font-anthropic-sans"
    >
      {/* 1. Header (aligned with /reading Assistant) */}
      <div className="h-11 px-3 border-b border-[#e6dfd8] dark:border-[#2a2824] bg-white/80 dark:bg-[#1c1b18]/80 backdrop-blur-sm flex items-center justify-between text-ink dark:text-[#f3f2ef] shrink-0 relative z-30 gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <div className="w-6 h-6 rounded-lg bg-[#cc785c]/15 flex items-center justify-center text-[#cc785c] shrink-0">
            <Sparkles className="w-3.5 h-3.5" />
          </div>
          <h2 className="font-serif font-bold text-xs sm:text-sm text-ink dark:text-[#f3f2ef] leading-tight truncate">
            AI Writing Assistant
          </h2>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          {activeDraftId && (
            <>
              <button
                type="button"
                data-testid="standby-new-thread-btn"
                onClick={handleNewThread}
                aria-label="New Chat"
                className="inline-flex items-center justify-center h-7 px-2 rounded-lg border border-[#e5dfd4] dark:border-[#38332c] bg-white/90 dark:bg-[#252320] hover:bg-coral-500/10 hover:border-coral-500/40 text-xs font-sans font-medium text-coral-600 dark:text-coral-400 transition-colors cursor-pointer shrink-0"
              >
                <span>+ New Chat</span>
              </button>
              <WorkspaceThreadSwitcher
                threads={threads}
                activeThreadId={activeThreadIdState}
                triggerVariant="icon"
                popoverAlign="right"
                newThreadLabel="New Conversation"
                onSelectThread={(tId) => {
                  onSelectThread?.(tId);
                  setStoreThreadId(tId);
                }}
                onNewThread={handleNewThread}
                onRenameThread={handleRenameThread}
                onArchiveThread={handleArchiveThread}
                onDeleteThread={handleDeleteThread}
                isLoading={isLoadingThreads}
              />
            </>
          )}

          {/* Symmetrical Icon-only Undo / Redo Button */}
          <ActionTooltip
            label={isRedoAvailable ? "Redo AI changes" : "Undo AI changes"}
            side="bottom"
          >
            <button
              type="button"
              data-testid="undo-draft-btn"
              onClick={handleUndo}
              disabled={isUndoing || isAssisting || !hasSnapshot}
              aria-label={isRedoAvailable ? "Redo AI changes" : "Undo AI changes"}
              className={cn(
                "h-7 w-7 flex items-center justify-center rounded-lg hover:bg-[#eae4d9] dark:hover:bg-[#282622] text-ink dark:text-zinc-200 cursor-pointer disabled:opacity-40 transition-colors shrink-0",
                isRedoAvailable && "text-emerald-700 dark:text-emerald-400"
              )}
            >
              {isRedoAvailable ? (
                <RotateCw className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />
              ) : (
                <RotateCcw className="w-3.5 h-3.5 text-amber-600 dark:text-amber-400" />
              )}
            </button>
          </ActionTooltip>

          {onClose && (
            <ActionTooltip label="Close AI Assistant" side="bottom">
              <button
                type="button"
                data-testid="close-assistant-pane-btn"
                onClick={onClose}
                aria-label="Close AI Assistant"
                className="h-7 w-7 flex items-center justify-center rounded-lg hover:bg-[#eae4d9] dark:hover:bg-[#282622] text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-200 transition-colors cursor-pointer shrink-0"
              >
                <X className="w-4 h-4" />
              </button>
            </ActionTooltip>
          )}
        </div>
      </div>

      {/* Save Error Banner */}
      {saveError && (
        <div className="mx-3 mt-2 p-2.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-800 dark:text-rose-200 text-xs flex items-center justify-between animate-in fade-in">
          <span className="truncate pr-2">⚠️ {saveError}</span>
          <button
            type="button"
            onClick={() => setSaveError(null)}
            className="p-0.5 hover:bg-rose-500/20 rounded cursor-pointer shrink-0"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* Undo Warning Banner */}
      {undoWarning && (
        <div className="mx-3 mt-2 p-2.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-800 dark:text-amber-200 text-xs flex items-center justify-between animate-in fade-in">
          <span className="truncate pr-2">{undoWarning}</span>
          <button
            type="button"
            onClick={() => setUndoWarning(null)}
            className="p-0.5 hover:bg-amber-500/20 rounded cursor-pointer shrink-0"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* 2. Unified Assistant Message List */}
      <UnifiedAssistantMessageList
        messages={messages}
        isGenerating={isAssisting}
        assistantName="Co-Author AI"
        emptyStateProps={emptyStateProps}
        renderMessageExtras={renderMessageExtras}
        onOpenFile={handleOpenFile}
        onQuoteClick={handleQuoteClick}
        feedbackTargetType="draft_message"
        enableRetryOnDislike={false}
        onFeedbackChange={handleFeedbackChange}
        onSelectFollowUp={handleSelectFollowUp}
        className="px-3 sm:px-4 pt-4 pb-4"
      />

      {/* 3. Bottom Composer Strip */}
      <div className="p-3 border-t border-[#ece8df] dark:border-[#2a2824] bg-[#f5f1e8] dark:bg-[#1c1b18] shrink-0">
        <UnifiedAssistantComposer
          value={promptInput}
          onChange={setPromptInput}
          onSend={handleSendPrompt}
          focusTrigger={composerFocusTrigger}
          isGenerating={isAssisting}
          onStopGeneration={() => {
            rafBuffer.flushAll();
            abortControllerRef.current?.abort();
            abortControllerRef.current = null;
            setAssisting(false);
          }}
          disabled={!activeDraftId}
          placeholder={
            isAssisting
              ? "AI is generating..."
              : (messages.length > 0 ? "Ask a follow-up..." : "How can I help you?")
          }
          quickActionsSlot={messages.length > 0 ? latexQuickChips : undefined}
          showModelSelector={true}
          showReasoning={true}
          popoverAlign="right"
          sendTitle="Send prompt"
          sendAriaLabel="Send prompt"
          selectedModel={selectedModel}
          onSelectModel={(model) => useDashboardStore.getState().setSelectedModel(model)}
          skills={skillsList}
          workspacePaths={workspacePaths}
          activeSkill={activeSkill}
          onSelectSkill={setActiveSkill}
          mentions={mentions}
          onChangeMentions={setMentions}
          queuedQuotes={queuedQuotes}
          onRemoveQuote={removeQueuedQuote}
          onQuoteClick={handleQuoteClick}
        />
      </div>
    </div>
  );
}
