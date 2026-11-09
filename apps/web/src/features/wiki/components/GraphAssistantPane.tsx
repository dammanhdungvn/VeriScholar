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
import { documentsApi } from "@/features/documents/api/documentsApi";
import { libraryApi } from "@/features/library/api/libraryApi";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";
import { useWikiGraphStore } from "../stores/useWikiGraphStore";
import {
  UnifiedAssistantMessageList,
  UnifiedAssistantComposer,
  WorkspaceThreadSwitcher,
  type WorkspaceThread,
  type UnifiedChatMessage,
  type UnifiedChatMessageToolCall,
  type PromptHint,
} from "@/components/shared/chat";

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
      return "🔍 Tìm kiếm đồ thị tri thức";
    case "spotlight_canvas_subgraph":
      return "🎯 Làm nổi bật đồ thị";
    case "open_wiki_section":
      return "📖 Mở trang Wiki";
    case "search_academic_web_arxiv":
      return "🌐 Tìm kiếm ArXiv học thuật";
    default:
      return `⚙️ ${name}`;
  }
}

export const GRAPH_ASSISTANT_PROMPTS: PromptHint[] = [
  {
    label: "Tiến hóa Attention",
    prompt: "Phân tích đường tiến hóa từ cơ chế Attention nguyên bản đến Transformer hiện đại.",
  },
  {
    label: "Phát hiện khoảng trống",
    prompt: "Tìm các khoảng trống nghiên cứu và hạn chế còn tồn đọng trong các bài báo thuộc thư viện.",
  },
  {
    label: "So sánh phương pháp",
    prompt: "So sánh các mô hình và phương pháp nghiên cứu cốt lõi được đề xuất trong đồ thị.",
  },
  {
    label: "Tìm paper trên arXiv",
    prompt: "Tìm kiếm các bài báo mới nhất liên quan trên arXiv và đề xuất nạp vào đồ thị.",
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
  const reasoningEffort = useDashboardStore((s) => s.reasoningEffort);

  const storeThreadId = useWikiGraphStore((s) => s.activeThreadId);
  const setStoreThreadId = useWikiGraphStore((s) => s.setActiveThreadId);
  const pendingAssistantPrompt = useWikiGraphStore((s) => s.pendingAssistantPrompt);
  const setPendingAssistantPrompt = useWikiGraphStore((s) => s.setPendingAssistantPrompt);

  const activeThreadIdState =
    controlledThreadId !== undefined ? controlledThreadId : storeThreadId;

  const [model, setModel] = useState(storeSelectedModel || "gpt-6-luna");
  const [inputPrompt, setInputPrompt] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [importingState, setImportingState] = useState<Record<string, "idle" | "loading" | "done" | "error">>({});

  const [messages, setMessages] = useState<UnifiedChatMessage[]>(() => {
    if (typeof window === "undefined") return [];
    try {
      const storageKey = `verischolar_graph_chat_${folderId || "root"}`;
      const saved = localStorage.getItem(storageKey);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed) && parsed.length > 0) {
          return parsed;
        }
      }
    } catch {}
    return [];
  });
  const [threads, setThreads] = useState<WorkspaceThread[]>([]);
  const [isLoadingThreads, setIsLoadingThreads] = useState(false);

  const abortControllerRef = useRef<AbortController | null>(null);
  const createdThreadDuringStreamRef = useRef<string | null>(null);
  const handleSendPromptRef = useRef<(promptToSend?: string) => Promise<void>>(() => Promise.resolve());

  // Sync external/pending prompt from store and auto-send
  useEffect(() => {
    if (pendingAssistantPrompt) {
      const prompt = pendingAssistantPrompt;
      setPendingAssistantPrompt(null);
      setInputPrompt("");
      handleSendPromptRef.current(prompt);
    }
  }, [pendingAssistantPrompt, setPendingAssistantPrompt]);

  // 1. Fetch threads when folderId changes
  useEffect(() => {
    let isMounted = true;
    const fetchThreads = async () => {
      if (typeof libraryApi.listGraphThreads !== "function") return;
      setIsLoadingThreads(true);
      try {
        const apiThreads = await libraryApi.listGraphThreads(folderId || null);
        if (!isMounted) return;
        if (Array.isArray(apiThreads)) {
          const mapped: WorkspaceThread[] = apiThreads.map((t) => ({
            id: t.id,
            title: t.title,
            messageCount: t.message_count,
            message_count: t.message_count,
            updatedAt: t.updated_at,
            createdAt: t.created_at,
            workspaceType: "graph",
          }));
          setThreads(mapped);
        }
      } catch (err) {
        if (isMounted) {
          console.warn("Failed to list graph threads", err);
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
  }, [folderId]);

  // 2. Hydrate messages from thread if activeThreadIdState is set, otherwise restore from localStorage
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
                let parsedTools: UnifiedChatMessageToolCall[] | undefined = undefined;
                if (Array.isArray(m.tool_calls)) {
                  parsedTools = m.tool_calls.map((t: any) => ({
                    name: getToolDisplayInfo(t.name || t),
                    status: "done" as const,
                  }));
                }
                return {
                  id: m.id,
                  role: m.role as "user" | "assistant" | "system",
                  content: m.content,
                  thought: m.reasoning_trace || undefined,
                  toolCalls: parsedTools,
                  spotlightData: m.spotlight_data || undefined,
                  arxivPapers: Array.isArray(m.arxiv_candidates) ? m.arxiv_candidates : undefined,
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
    } else {
      // LocalStorage fallback for folder
      try {
        const storageKey = `verischolar_graph_chat_${folderId || "root"}`;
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
        console.warn("Failed to load graph chat from localStorage", e);
        setMessages([]);
      }
    }

    return () => {
      isMounted = false;
    };
  }, [activeThreadIdState, folderId]);

  // Persist messages to localStorage as fallback
  useEffect(() => {
    if (messages.length === 0) return;
    try {
      const storageKey = `verischolar_graph_chat_${folderId || "root"}`;
      localStorage.setItem(storageKey, JSON.stringify(messages));
    } catch (e) {
      console.warn("Failed to persist graph chat history to localStorage", e);
    }
  }, [messages, folderId]);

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
    setIsStreaming(false);
  };

  const handleSelectThread = (selectedId: string) => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    setIsStreaming(false);
    createdThreadDuringStreamRef.current = null;
    setMessages([]);
    setStoreThreadId(selectedId);
    onSelectThread?.(selectedId);
  };

  const handleNewThread = async () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    setIsStreaming(false);
    createdThreadDuringStreamRef.current = null;
    setMessages([]);
    setStoreThreadId(null);
    onSelectThread?.(null);
    try {
      if (typeof libraryApi.createGraphThread === "function") {
        const newTh = await libraryApi.createGraphThread(
          "Cuộc hội thoại Đồ thị mới",
          folderId || null
        );
        if (newTh && newTh.id) {
          const mapped: WorkspaceThread = {
            id: newTh.id,
            title: newTh.title,
            workspaceType: "graph",
            messageCount: 0,
            message_count: 0,
            createdAt: newTh.created_at,
            updatedAt: newTh.updated_at,
          };
          setThreads((prev) => [mapped, ...prev]);
          setStoreThreadId(newTh.id);
          onSelectThread?.(newTh.id);
          if (queryClient) {
            queryClient.invalidateQueries({ queryKey: ["graph-threads"] });
            queryClient.invalidateQueries({ queryKey: ["sessions"] });
            queryClient.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
            queryClient.invalidateQueries({ queryKey: ["sessions", "list"] });
          }
        }
      }
    } catch (e) {
      console.warn("Failed to create new graph thread", e);
    }
  };

  const handleImportPaper = async (paper: ArxivPaperCandidate) => {
    const paperKey = paper.arxiv_id || paper.doi || paper.title;
    setImportingState((prev) => ({ ...prev, [paperKey]: "loading" }));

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
      });

      setImportingState((prev) => ({ ...prev, [paperKey]: "done" }));
    } catch (err) {
      console.error("Failed to import arXiv paper:", err);
      setImportingState((prev) => ({ ...prev, [paperKey]: "error" }));
    }
  };

  const handleSendPrompt = async (promptToSend?: string) => {
    const prompt = (promptToSend || inputPrompt).trim();
    if (!prompt || isStreaming) return;

    const userMessageId = `user-${Date.now()}`;
    const assistantMessageId = `asst-${Date.now()}`;

    const newUserMsg: GraphChatMessage = {
      id: userMessageId,
      role: "user",
      content: prompt,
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
    setInputPrompt("");
    setIsStreaming(true);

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
        },
        {
          signal: controller.signal,
          onThreadCreated: (threadPayload) => {
            createdThreadDuringStreamRef.current = threadPayload.thread_id;
            setStoreThreadId(threadPayload.thread_id);
            onSelectThread?.(threadPayload.thread_id);
            setThreads((prev) => {
              if (prev.some((t) => t.id === threadPayload.thread_id)) return prev;
              return [
                {
                  id: threadPayload.thread_id,
                  title: threadPayload.title || prompt,
                  workspaceType: "graph",
                  createdAt: new Date().toISOString(),
                  updatedAt: new Date().toISOString(),
                  messageCount: 2,
                },
                ...prev,
              ];
            });
            if (queryClient) {
              queryClient.invalidateQueries({ queryKey: ["graph-threads"] });
              queryClient.invalidateQueries({ queryKey: ["sessions"] });
              queryClient.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
              queryClient.invalidateQueries({ queryKey: ["sessions", "list"] });
            }
          },
          onReasoning: (content) => {
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMessageId
                  ? { ...msg, thought: (msg.thought || "") + content }
                  : msg
              )
            );
          },
          onToolCall: (data) => {
            const toolName = data.name || "tool";
            const toolBadge: UnifiedChatMessageToolCall = {
              id: `tool-${Date.now()}-${Math.random().toString(36).substring(2, 6)}`,
              name: getToolDisplayInfo(toolName),
              status: "running",
              args: data.arguments,
            };
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMessageId
                  ? { ...msg, toolCalls: [...(msg.toolCalls || []), toolBadge] }
                  : msg
              )
            );
          },
          onObservation: (data) => {
            const toolName = data.name;
            const result = data.result;

            setMessages((prev) =>
              prev.map((msg) => {
                if (msg.id !== assistantMessageId) return msg;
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
            onSpotlight?.(payload);
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMessageId
                  ? { ...msg, spotlightData: payload }
                  : msg
              )
            );
          },
          onOpenWiki: (payload) => {
            onOpenWiki?.(payload);
          },
          onDelta: (content) => {
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMessageId
                  ? { ...msg, content: (msg.content || "") + content }
                  : msg
              )
            );
          },
          onDone: () => {
            setIsStreaming(false);
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMessageId
                  ? { ...msg, isStreaming: false, is_streaming: false }
                  : msg
              )
            );
          },
          onError: (errText) => {
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMessageId
                  ? {
                      ...msg,
                      content:
                        msg.content +
                        `\n\n*(Lỗi: ${errText || "Không thể hoàn thành yêu cầu"})*`,
                      isStreaming: false,
                      is_streaming: false,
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
        setMessages((prev) =>
          prev.map((msg) =>
            msg.id === assistantMessageId
              ? {
                  ...msg,
                  content:
                    msg.content ||
                    "Đã xảy ra lỗi khi kết nối với Trợ lý Nghiên cứu AI. Vui lòng thử lại sau.",
                  isStreaming: false,
                  is_streaming: false,
                }
              : msg
          )
        );
      }
    } finally {
      setIsStreaming(false);
      abortControllerRef.current = null;
    }
  };
  handleSendPromptRef.current = handleSendPrompt;

  const renderMessageExtras = (message: UnifiedChatMessage) => {
    const msg = message as GraphChatMessage;
    return (
      <>
        {/* Spotlight Badge */}
        {msg.spotlightData &&
          msg.spotlightData.node_ids &&
          msg.spotlightData.node_ids.length > 0 && (
            <div className="mt-2 inline-flex items-center gap-1.5 text-xs text-[#c15f3e] font-medium bg-[#c15f3e]/10 px-2.5 py-1 rounded-lg border border-[#c15f3e]/20">
              <Sparkles className="w-3.5 h-3.5" />
              <span>
                Đã làm nổi bật {msg.spotlightData.node_ids.length} bài báo trên đồ thị.
              </span>
            </div>
          )}

        {/* ArXiv Paper Candidates Cards */}
        {msg.arxivPapers && msg.arxivPapers.length > 0 && (
          <div className="mt-3 pt-3 border-t border-[#e2dcd2] dark:border-[#322f2a] space-y-2">
            <span className="text-[10px] font-semibold text-muted uppercase tracking-wider block">
              Đề xuất bài báo từ arXiv ({msg.arxivPapers.length})
            </span>
            <div className="space-y-2">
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
                            <span>Đang nạp...</span>
                          </>
                        ) : importStatus === "done" ? (
                          <>
                            <Check className="w-3 h-3" />
                            <span>Đã nhập</span>
                          </>
                        ) : (
                          <>
                            <Plus className="w-3 h-3" />
                            <span>Nhập vào Thư viện & Graph</span>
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

  if (!isOpen) {
    return null;
  }

  return (
    <aside
      data-testid="graph-assistant-pane"
      className={cn(
        "w-80 sm:w-96 h-full flex flex-col bg-white dark:bg-[#1c1b18] border-l border-[#e8e4dc] dark:border-[#2e2b26] shrink-0 z-20 shadow-xs",
        className
      )}
    >
      {/* 1. Header with WorkspaceThreadSwitcher */}
      <div className="h-11 px-3.5 border-b border-[#ece8df] dark:border-[#2a2824] bg-[#f5f1e8] dark:bg-[#1e1c19] flex items-center justify-between text-xs font-semibold text-ink dark:text-zinc-200 shrink-0 gap-2">
        <div className="flex items-center gap-2 font-anthropic-serif min-w-0">
          <div className="w-5 h-5 rounded-lg bg-coral-500/10 flex items-center justify-center text-coral-600 dark:text-coral-400 shrink-0">
            <Sparkles className="w-3.5 h-3.5" />
          </div>
          <span className="font-semibold text-ink dark:text-zinc-100 tracking-tight shrink-0 hidden sm:inline">
            Trợ lý Nghiên cứu AI
          </span>
          <span className="sr-only">AI Graph Assistant</span>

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
          {onToggleOpen && (
            <button
              type="button"
              data-testid="close-assistant-pane-btn"
              onClick={onToggleOpen}
              className="p-1.5 rounded-lg hover:bg-[#eae4d9] dark:hover:bg-[#282622] text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-200 transition-colors cursor-pointer"
              title="Đóng trợ lý"
              aria-label="Đóng trợ lý"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>
      </div>

      {/* 2. Unified Message List */}
      <UnifiedAssistantMessageList
        messages={messages}
        isGenerating={isStreaming}
        assistantName="Trợ lý Đồ thị AI"
        userName="Bạn"
        onWikilinkClick={handleWikilinkClick}
        emptyStateProps={{
          title: "Socratic Graph Assistant sẵn sàng",
          subtitle: "Khám phá đồ thị tri thức, phân tích tiến hóa học thuật hoặc tìm kiếm tài liệu trên arXiv.",
          prompts: GRAPH_ASSISTANT_PROMPTS,
          onSelectPrompt: (prompt) => handleSendPrompt(prompt),
          testId: "chat-empty-state",
        }}
        renderMessageExtras={renderMessageExtras}
        className="px-3 sm:px-4 py-4"
      />

      {/* 3. Bottom Composer */}
      <div className="p-3 border-t border-[#ece8df] dark:border-[#2a2824] bg-[#f5f1e8] dark:bg-[#1c1b18] shrink-0">
        <UnifiedAssistantComposer
          value={inputPrompt}
          onChange={setInputPrompt}
          onSend={handleSendPrompt}
          isGenerating={isStreaming}
          onStopGeneration={handleStopStreaming}
          placeholder="Hỏi về đồ thị tri thức, tác giả, xu hướng nghiên cứu..."
          sendAriaLabel="Gửi yêu cầu"
          showModelSelector={true}
          showReasoning={true}
          selectedModel={model}
          onSelectModel={setModel}
          popoverAlign="right"
        />
      </div>
    </aside>
  );
}
