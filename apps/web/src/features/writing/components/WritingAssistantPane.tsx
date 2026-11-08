import { useState, useEffect, useContext } from "react";
import {
  Sparkles,
  X,
  RotateCcw,
  RotateCw,
} from "lucide-react";
import { QueryClientContext } from "@tanstack/react-query";
import { useWritingStore } from "../stores/useWritingStore";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";
import { draftsApi } from "../api/draftsApi";
import {
  UnifiedAssistantMessageList,
  UnifiedAssistantComposer,
  WorkspaceThreadSwitcher,
  type WorkspaceThread,
  type UnifiedChatMessage,
} from "@/components/shared/chat";
import { cn } from "@/lib/utils";
import type { DraftThreadResponse } from "../types";

export interface WritingAssistantPaneProps {
  onSendAssistantPrompt?: (prompt: string) => Promise<void>;
  onClose?: () => void;
  externalPrompt?: string;
  threadId?: string | null;
  onSelectThread?: (threadId: string | null) => void;
}

export function WritingAssistantPane({
  onSendAssistantPrompt,
  onClose,
  externalPrompt,
  threadId: controlledThreadId,
  onSelectThread,
}: WritingAssistantPaneProps) {
  const queryClient = useContext(QueryClientContext);

  const {
    activeDraftId,
    activeThreadId: storeThreadId,
    setActiveThreadId: setStoreThreadId,
    draft,
    setDraft,
    markSaved,
    setPreviewPdfBlobUrl,
    setEditorContent,
    setEditorBibContent,
    assistantPrompt,
    setAssistantPrompt,
    isAssisting,
    setAssisting,
    addExecutionBadge,
  } = useWritingStore();

  const selectedModel = useDashboardStore((s) => s.selectedModel);
  const reasoningEffort = useDashboardStore((s) => s.reasoningEffort);

  const activeThreadIdState =
    controlledThreadId !== undefined ? controlledThreadId : storeThreadId;

  const [messages, setMessages] = useState<UnifiedChatMessage[]>([]);
  const [threads, setThreads] = useState<WorkspaceThread[]>([]);
  const [isLoadingThreads, setIsLoadingThreads] = useState(false);
  const [promptInput, setPromptInput] = useState("");
  const [undoWarning, setUndoWarning] = useState<string | null>(null);
  const [isUndoing, setIsUndoing] = useState(false);

  // 1. Immediately restore chat history from localStorage on activeDraftId change
  useEffect(() => {
    if (!activeDraftId) {
      setMessages([]);
      setThreads([]);
      return;
    }
    try {
      const storageKey = `verischolar_writing_chat_${activeDraftId}`;
      const saved = localStorage.getItem(storageKey);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed) && parsed.length > 0) {
          setMessages(parsed);
          return;
        }
      }
      setMessages([]);
    } catch (e) {
      console.warn("Failed to load writing assistant chat history from localStorage", e);
      setMessages([]);
    }
  }, [activeDraftId]);

  // 2. Fetch threads in background when activeDraftId changes
  useEffect(() => {
    if (!activeDraftId) return;

    let isMounted = true;
    const fetchThreads = async () => {
      if (typeof draftsApi.listDraftThreads !== "function") {
        return;
      }
      try {
        setIsLoadingThreads(true);
        const apiThreads = await draftsApi.listDraftThreads(activeDraftId);
        if (!isMounted) return;
        if (Array.isArray(apiThreads) && apiThreads.length > 0) {
          const mappedThreads: WorkspaceThread[] = apiThreads.map((t) => ({
            id: t.id,
            title: t.title,
            messageCount: t.message_count,
            message_count: t.message_count,
            updatedAt: t.updated_at,
            createdAt: t.created_at,
            workspaceType: "writing",
          }));
          setThreads(mappedThreads);
        } else {
          setThreads([]);
        }
      } catch (err) {
        // In unit test or offline environments where listDraftThreads rejects, reset threads
        if (isMounted) {
          console.warn("Failed to list draft threads", err);
          setThreads([]);
        }
      } finally {
        if (isMounted) {
          setIsLoadingThreads(false);
        }
      }
    };

    fetchThreads();

    return () => {
      isMounted = false;
    };
  }, [activeDraftId]);

  // Hydrate messages when activeThreadIdState changes
  useEffect(() => {
    if (!activeDraftId || !activeThreadIdState) return;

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
            msgs.map((m) => ({
              id: m.id,
              role: (m.role as "user" | "assistant" | "system") || "assistant",
              content: m.content || "",
              toolCalls: Array.isArray(m.tool_calls) ? m.tool_calls : undefined,
              created_at: m.created_at,
            }))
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

  // Persist chat messages for this draft (localStorage fallback)
  useEffect(() => {
    if (!activeDraftId) return;
    try {
      const storageKey = `verischolar_writing_chat_${activeDraftId}`;
      if (messages.length > 0) {
        localStorage.setItem(storageKey, JSON.stringify(messages));
      }
    } catch (e) {
      console.warn("Failed to persist writing assistant chat history to localStorage", e);
    }
  }, [messages, activeDraftId]);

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
      const restored = await draftsApi.undoDraft(activeDraftId);
      if (restored) {
        setEditorContent(restored.content);
        setEditorBibContent(restored.bib_content || "");
        if (draft) {
          setDraft(restored);
        }
      }
    } catch (err: any) {
      const msg =
        err?.message ||
        "Không có bản sao lưu trước đó để thực hiện thao tác hoàn tác.";
      setUndoWarning(msg);
    } finally {
      setIsUndoing(false);
    }
  };

  const handleSelectThread = (threadId: string) => {
    setMessages([]);
    setStoreThreadId(threadId);
    onSelectThread?.(threadId);
  };

  const handleNewThread = async () => {
    if (!activeDraftId) return;
    try {
      let createdThread: DraftThreadResponse | null = null;
      if (typeof draftsApi.createDraftThread === "function") {
        createdThread = await draftsApi.createDraftThread(activeDraftId);
      }
      const newThreadId = createdThread?.id || `thread-${Date.now()}`;
      const newThreadTitle = createdThread?.title || "Cuộc hội thoại mới";

      const newWorkspaceThread: WorkspaceThread = {
        id: newThreadId,
        title: newThreadTitle,
        messageCount: 0,
        message_count: 0,
        createdAt: createdThread?.created_at || new Date().toISOString(),
        updatedAt: createdThread?.updated_at || new Date().toISOString(),
        workspaceType: "writing",
      };

      setThreads((prev) => [
        newWorkspaceThread,
        ...prev.filter((t) => t.id !== newThreadId),
      ]);
      setStoreThreadId(newThreadId);
      onSelectThread?.(newThreadId);
      setMessages([]);

      queryClient?.invalidateQueries({ queryKey: ["sessions"] });
      queryClient?.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
    } catch (err) {
      console.error("Failed to create new draft thread:", err);
      setMessages([]);
      setStoreThreadId(null);
      onSelectThread?.(null);
    }
  };

  const handleSendPrompt = async (textToSend?: string) => {
    const rawText = typeof textToSend === "string" && textToSend.trim() ? textToSend : promptInput;
    if (!rawText.trim() || !activeDraftId || isAssisting) return;
    const p = rawText.trim();
    setPromptInput("");
    setAssistantPrompt("");

    const userMsgId = `user-${Date.now()}`;
    const assistantMsgId = `assistant-${Date.now()}`;

    setMessages((prev) => [
      ...prev,
      { id: userMsgId, role: "user", content: p },
      {
        id: assistantMsgId,
        role: "assistant",
        content: "",
        thought: "",
        is_streaming: true,
        isStreaming: true,
        created_at: new Date().toISOString(),
      },
    ]);

    setAssisting(true);

    try {
      const streamAssistantChat =
        draftsApi.streamCoauthorChat || draftsApi.streamDraftChat;
      await streamAssistantChat.call(
        draftsApi,
        activeDraftId,
        p,
        {
          model: selectedModel,
          reasoningEffort,
          thread_id: activeThreadIdState,
          onThreadCreated: (payload) => {
            if (payload?.thread_id) {
              setStoreThreadId(payload.thread_id);
              onSelectThread?.(payload.thread_id);
              setThreads((prev) => {
                const exists = prev.some((t) => t.id === payload.thread_id);
                if (exists) {
                  return prev.map((t) =>
                    t.id === payload.thread_id
                      ? { ...t, title: payload.title || t.title }
                      : t
                  );
                }
                return [
                  {
                    id: payload.thread_id,
                    title: payload.title || "Cuộc hội thoại mới",
                    messageCount: 1,
                    message_count: 1,
                    createdAt: new Date().toISOString(),
                    updatedAt: new Date().toISOString(),
                    workspaceType: "writing",
                  },
                  ...prev,
                ];
              });
              queryClient?.invalidateQueries({ queryKey: ["sessions"] });
              queryClient?.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
            }
          },
          onReasoning: (reasoningText) => {
            setMessages((prev) =>
              prev.map((msg) => {
                if (msg.id === assistantMsgId) {
                  const updatedThought = msg.thought
                    ? `${msg.thought}\n${reasoningText}`
                    : reasoningText;
                  return { ...msg, thought: updatedThought, is_streaming: true, isStreaming: true };
                }
                return msg;
              })
            );
          },
          onBadge: (badge) => {
            addExecutionBadge(badge);
            setMessages((prev) =>
              prev.map((msg) => {
                if (msg.id === assistantMsgId) {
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
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMsgId
                  ? { ...msg, content: msg.content + token }
                  : msg
              )
            );
          },
          onComplete: async (data) => {
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMsgId
                  ? { ...msg, is_streaming: false, isStreaming: false }
                  : msg
              )
            );
            if (data?.main_tex) {
              setEditorContent(data.main_tex);
            }
            if (data?.bib_content) {
              setEditorBibContent(data.bib_content);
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
                  data?.bib_content !== undefined
                    ? data.bib_content
                    : currentDraft.bib_content,
              };
              markSaved(updatedDraft);
            }
            useWritingStore.setState({ isDirty: false });

            queryClient?.invalidateQueries({ queryKey: ["sessions"] });
            queryClient?.invalidateQueries({ queryKey: ["dashboard", "sessions"] });

            // Refresh PDF preview if compilation succeeded or main_tex was updated
            if (data?.compilation_status === "success" || data?.main_tex) {
              const targetId = activeDraftId || currentDraft?.id;
              if (targetId) {
                try {
                  const blob = await draftsApi.getPreviewPdfBlob(targetId);
                  if (blob && (blob instanceof Blob || typeof (blob as any)?.size === "number")) {
                    const url = URL.createObjectURL(blob);
                    const prevUrl = useWritingStore.getState().previewPdfBlobUrl;
                    if (
                      prevUrl &&
                      prevUrl !== url &&
                      prevUrl.startsWith("blob:") &&
                      typeof URL.revokeObjectURL === "function"
                    ) {
                      URL.revokeObjectURL(prevUrl);
                    }
                    setPreviewPdfBlobUrl(url);
                  }
                } catch (e) {
                  console.error("Failed to refresh PDF preview:", e);
                }
              }
            }
          },
          onError: (err) => {
            console.error("Stream draft chat error:", err);
            const errorMsg =
              typeof err === "string"
                ? err
                : err?.error || err?.message || "Có lỗi xảy ra khi trợ lý AI xử lý yêu cầu.";
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMsgId
                  ? {
                      ...msg,
                      is_streaming: false,
                      isStreaming: false,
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
      console.error("Failed to stream chat:", err);
    } finally {
      setAssisting(false);
    }

    if (onSendAssistantPrompt) {
      await onSendAssistantPrompt(p);
    }
  };

  const promptPresets = [
    "Viết Literature Review từ các bài đã đọc",
    "Chuẩn hóa văn phong học thuật",
    "Rà soát tính nhất quán luận điểm",
  ];

  const latexQuickChips = (
    <div className="flex flex-wrap gap-1.5 px-1">
      {promptPresets.map((preset, i) => (
        <button
          key={i}
          type="button"
          onClick={() => {
            setPromptInput(preset);
          }}
          className="text-xs px-2.5 py-1 rounded-full bg-white dark:bg-[#252320] border border-[#e2dcd2] dark:border-[#2e2b26] text-muted hover:text-ink dark:text-zinc-300 hover:border-coral-500/40 transition-all cursor-pointer shadow-2xs whitespace-nowrap"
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

  const renderMessageExtras = (msg: UnifiedChatMessage) => {
    const customBadges = (msg as any).badges as string[] | undefined;
    if (!customBadges || customBadges.length === 0) return null;
    return (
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
    );
  };

  const emptyStateProps = {
    title: "Trợ lý Soạn thảo LaTeX Học thuật",
    subtitle:
      "Yêu cầu viết Literature Review từ bài đọc trong Thư viện, chuẩn hóa văn phong hoặc tự động sửa lỗi biên dịch.",
    prompts: [
      {
        label: "Literature Review",
        prompt: "Viết Literature Review từ các bài đã đọc",
      },
      {
        label: "Chuẩn hóa văn phong",
        prompt: "Chuẩn hóa văn phong học thuật",
      },
      {
        label: "Rà soát tính nhất quán",
        prompt: "Rà soát tính nhất quán luận điểm",
      },
    ],
    onSelectPrompt: (p: string) => setPromptInput(p),
  };

  return (
    <div className="w-full h-full flex flex-col bg-[#faf9f5] dark:bg-[#181715] overflow-hidden select-none shrink-0 font-anthropic-sans">
      {/* 1. Header with Thread Switcher, Undo & Close Button */}
      <div className="h-11 px-3.5 border-b border-[#ece8df] dark:border-[#2a2824] bg-[#f5f1e8] dark:bg-[#1e1c19] flex items-center justify-between text-xs font-semibold text-ink dark:text-zinc-200 shrink-0 gap-2">
        <div className="flex items-center gap-2 font-anthropic-serif min-w-0">
          <div className="w-5 h-5 rounded-lg bg-coral-500/10 flex items-center justify-center text-coral-600 dark:text-coral-400 shrink-0">
            <Sparkles className="w-3.5 h-3.5" />
          </div>
          <span className="font-semibold text-ink dark:text-zinc-100 tracking-tight shrink-0 hidden sm:inline">
            Trợ lý Học thuật AI
          </span>
          <span className="sr-only">AI Writing Assistant</span>

          <WorkspaceThreadSwitcher
            threads={threads}
            activeThreadId={activeThreadIdState}
            onSelectThread={handleSelectThread}
            onNewThread={handleNewThread}
            isLoading={isLoadingThreads}
            placeholder="Cuộc hội thoại"
            newThreadLabel="+ Cuộc hội thoại mới"
          />
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          {/* Symmetrical Undo / Redo Button */}
          <button
            type="button"
            data-testid="undo-draft-btn"
            onClick={handleUndo}
            disabled={isUndoing || isAssisting || !hasSnapshot}
            className={cn(
              "px-2.5 py-1 rounded-lg bg-white dark:bg-[#282622] hover:bg-[#eae4d9] dark:hover:bg-[#302d28] border border-[#e2dcd2] dark:border-[#38332c] text-ink dark:text-zinc-200 text-xs font-sans flex items-center gap-1.5 cursor-pointer disabled:opacity-40 transition-colors shadow-2xs",
              isRedoAvailable && "text-emerald-700 dark:text-emerald-400 border-emerald-500/30"
            )}
            title={
              isRedoAvailable
                ? "Khôi phục lại thay đổi AI vừa sinh (Redo)"
                : "Hoàn tác thay đổi của AI về bản trước"
            }
          >
            {isRedoAvailable ? (
              <>
                <RotateCw className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />
                <span>Khôi phục (Redo)</span>
              </>
            ) : (
              <>
                <RotateCcw className="w-3.5 h-3.5 text-amber-600 dark:text-amber-400" />
                <span>Hoàn tác</span>
              </>
            )}
          </button>

          {onClose && (
            <button
              type="button"
              data-testid="close-assistant-pane-btn"
              onClick={onClose}
              className="p-1.5 rounded-lg hover:bg-[#eae4d9] dark:hover:bg-[#282622] text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-200 transition-colors cursor-pointer"
              title="Ẩn trợ lý AI (X)"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>
      </div>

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
        className="px-3 sm:px-4 py-4"
      />

      {/* 3. Bottom Composer Strip */}
      <div className="p-3 border-t border-[#ece8df] dark:border-[#2a2824] bg-[#f5f1e8] dark:bg-[#1c1b18] shrink-0">
        <UnifiedAssistantComposer
          value={promptInput}
          onChange={setPromptInput}
          onSend={handleSendPrompt}
          isGenerating={isAssisting}
          disabled={!activeDraftId}
          placeholder={
            isAssisting
              ? "AI đang tiến hành phân tích..."
              : "Yêu cầu AI viết tiếp hoặc sửa văn phong..."
          }
          quickActionsSlot={latexQuickChips}
          showModelSelector={true}
          showReasoning={true}
          popoverAlign="right"
          sendTitle="Gửi prompt"
          sendAriaLabel="Gửi prompt"
          selectedModel={selectedModel}
          onSelectModel={(model) => useDashboardStore.getState().setSelectedModel(model)}
        />
      </div>
    </div>
  );
}
