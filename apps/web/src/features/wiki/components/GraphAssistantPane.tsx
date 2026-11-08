import { useState, useRef, useEffect, useCallback } from "react";
import {
  Sparkles,
  Send,
  Square,
  Bot,
  User,
  Plus,
  Check,
  Loader2,
  ChevronDown,
  ChevronUp,
  X,
  Brain,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { resolveApiUrl } from "@/lib/api-client";
import { AUTH_TOKEN_STORAGE_KEY } from "@/features/auth/stores/useAuthStore";
import { documentsApi } from "@/features/documents/api/documentsApi";
import {
  ModelSelectorPopover,
  getModelDisplayName,
} from "@/components/shared/ModelSelectorPopover";
import { ReasoningPopover } from "@/features/dashboard/components/ReasoningPopover";
import { AcademicMarkdownRenderer } from "@/components/shared/AcademicMarkdownRenderer";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";

export interface GraphAssistantPaneProps {
  isOpen: boolean;
  onToggleOpen: () => void;
  folderId?: string | null;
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

export function GraphAssistantPane({
  isOpen,
  onToggleOpen,
  folderId = null,
  onSpotlight,
  onOpenWiki,
  className,
}: GraphAssistantPaneProps) {
  const storeSelectedModel = useDashboardStore((s) => s.selectedModel);
  const reasoningEffort = useDashboardStore((s) => s.reasoningEffort);

  const [model, setModel] = useState(storeSelectedModel || "gpt-6-luna");
  const [isModelSelectorOpen, setIsModelSelectorOpen] = useState(false);
  const [isReasoningOpen, setIsReasoningOpen] = useState(false);
  const [inputPrompt, setInputPrompt] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [isReasoningExpanded, setIsReasoningExpanded] = useState<Record<string, boolean>>({});
  const [importingState, setImportingState] = useState<Record<string, "idle" | "loading" | "done" | "error">>({});

  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "welcome-1",
      role: "assistant",
      content:
        "Xin chào! Tôi là Trợ lý Nghiên cứu Đồ thị Tri thức AI. Bạn có thể hỏi tôi về mối liên kết giữa các bài báo, yêu cầu làm nổi bật các đường tiến hóa trên đồ thị, mở bài viết Wiki học thuật hoặc tìm kiếm tài liệu trên arXiv.",
      createdAt: new Date(),
    },
  ]);

  // Restore persisted chat messages for this folder
  useEffect(() => {
    try {
      const storageKey = `verischolar_graph_chat_${folderId || "root"}`;
      const saved = localStorage.getItem(storageKey);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed) && parsed.length > 0) {
          setMessages(
            parsed.map((m: any) => ({
              ...m,
              createdAt: m.createdAt ? new Date(m.createdAt) : new Date(),
            }))
          );
        }
      }
    } catch (e) {
      console.warn("Failed to load graph assistant chat history from localStorage", e);
    }
  }, [folderId]);

  // Persist chat messages for this folder
  useEffect(() => {
    try {
      const storageKey = `verischolar_graph_chat_${folderId || "root"}`;
      if (messages.length > 1 || (messages.length === 1 && messages[0].id !== "welcome-1")) {
        localStorage.setItem(storageKey, JSON.stringify(messages));
      }
    } catch (e) {
      console.warn("Failed to persist graph assistant chat history to localStorage", e);
    }
  }, [messages, folderId]);

  const abortControllerRef = useRef<AbortController | null>(null);
  const scrollContainerRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  // Auto scroll to bottom
  const scrollToBottom = useCallback(() => {
    if (scrollContainerRef.current) {
      scrollContainerRef.current.scrollTop = scrollContainerRef.current.scrollHeight;
    }
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [messages, scrollToBottom]);

  if (!isOpen) {
    return null;
  }

  const handleStopStreaming = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    setIsStreaming(false);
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

  const handleSubmit = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const prompt = inputPrompt.trim();
    if (!prompt || isStreaming) return;

    const userMessageId = `user-${Date.now()}`;
    const assistantMessageId = `asst-${Date.now()}`;

    const newUserMsg: ChatMessage = {
      id: userMessageId,
      role: "user",
      content: prompt,
      createdAt: new Date(),
    };

    const newAssistantMsg: ChatMessage = {
      id: assistantMessageId,
      role: "assistant",
      content: "",
      reasoning: "",
      tools: [],
      arxivPapers: [],
      createdAt: new Date(),
    };

    setMessages((prev) => [...prev, newUserMsg, newAssistantMsg]);
    setInputPrompt("");
    setIsStreaming(true);

    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      const token = typeof window !== "undefined" ? localStorage.getItem(AUTH_TOKEN_STORAGE_KEY) : null;
      const url = resolveApiUrl("/library/graph/chat:stream");

      const response = await fetch(url, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "text/event-stream",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({
          message: prompt,
          model,
          reasoning_effort: reasoningEffort,
          folder_id: folderId || null,
          history: messages
            .filter((m) => m.role === "user" || m.role === "assistant")
            .map((m) => ({ role: m.role, content: m.content })),
        }),
        signal: controller.signal,
      });

      if (!response.ok) {
        throw new Error(`Chat stream request failed: ${response.status} ${response.statusText}`);
      }

      const reader = response.body?.getReader();
      if (!reader) throw new Error("No response body readable stream");

      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";

        let currentEvent = "";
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
                case "reasoning": {
                  if (data.content) {
                    setMessages((prev) =>
                      prev.map((msg) =>
                        msg.id === assistantMessageId
                          ? { ...msg, reasoning: (msg.reasoning || "") + data.content }
                          : msg
                      )
                    );
                  }
                  break;
                }

                case "tool_call": {
                  const toolName = data.name || "tool";
                  const toolBadge: AssistantToolBadge = {
                    id: `tool-${Date.now()}-${Math.random().toString(36).substring(2, 6)}`,
                    name: toolName,
                    label: getToolDisplayInfo(toolName),
                    status: "running",
                    arguments: data.arguments,
                  };
                  setMessages((prev) =>
                    prev.map((msg) =>
                      msg.id === assistantMessageId
                        ? { ...msg, tools: [...(msg.tools || []), toolBadge] }
                        : msg
                    )
                  );
                  break;
                }

                case "observation": {
                  const toolName = data.name;
                  const result = data.result;

                  setMessages((prev) =>
                    prev.map((msg) => {
                      if (msg.id !== assistantMessageId) return msg;
                      const updatedTools = (msg.tools || []).map((t) =>
                        t.name === toolName ? { ...t, status: "completed" as const, result } : t
                      );
                      const papers =
                        result?.papers && Array.isArray(result.papers) ? result.papers : msg.arxivPapers;
                      return {
                        ...msg,
                        tools: updatedTools,
                        arxivPapers: papers,
                      };
                    })
                  );
                  break;
                }

                case "graph_spotlight": {
                  const nodeIds = Array.isArray(data.node_ids) ? data.node_ids : [];
                  const edgeIds = Array.isArray(data.edge_ids) ? data.edge_ids : [];
                  const pathOrder = Array.isArray(data.path_order) ? data.path_order : undefined;
                  onSpotlight?.({
                    node_ids: nodeIds,
                    edge_ids: edgeIds,
                    path_order: pathOrder,
                  });
                  break;
                }

                case "open_wiki": {
                  onOpenWiki?.({
                    slug: data.slug,
                    heading_anchor: data.heading_anchor,
                  });
                  break;
                }

                case "delta": {
                  if (data.content) {
                    setMessages((prev) =>
                      prev.map((msg) =>
                        msg.id === assistantMessageId
                          ? { ...msg, content: (msg.content || "") + data.content }
                          : msg
                      )
                    );
                  }
                  break;
                }

                case "done": {
                  setIsStreaming(false);
                  break;
                }

                case "error": {
                  setMessages((prev) =>
                    prev.map((msg) =>
                      msg.id === assistantMessageId
                        ? {
                            ...msg,
                            content:
                              msg.content +
                              `\n\n*(Lỗi: ${data.error || "Không thể hoàn thành yêu cầu"})*`,
                          }
                        : msg
                    )
                  );
                  setIsStreaming(false);
                  break;
                }
              }
            } catch (err) {
              console.warn("SSE json parse error:", err, dataStr);
            }
          }
        }
      }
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

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  return (
    <aside
      data-testid="graph-assistant-pane"
      className={cn(
        "w-80 sm:w-96 h-full flex flex-col bg-white dark:bg-[#1c1b18] border-l border-[#e8e4dc] dark:border-[#2e2b26] shrink-0 z-20 shadow-xs",
        className
      )}
    >
      {/* 1. Header */}
      <div className="h-12 px-3.5 border-b border-[#e8e4dc] dark:border-[#2e2b26] flex items-center justify-between shrink-0 bg-[#fdfcf9] dark:bg-[#1f1d1a]">
        <div className="flex items-center gap-2">
          <div className="w-6 h-6 rounded-lg bg-[#c15f3e]/10 flex items-center justify-center text-[#c15f3e]">
            <Sparkles className="w-3.5 h-3.5" />
          </div>
          <div>
            <h3 className="text-xs font-semibold text-ink dark:text-zinc-100 leading-tight">
              Trợ lý Nghiên cứu AI
            </h3>
            <p className="text-[10px] text-muted">GraphRAG & GraphWiki</p>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          {/* Model Selector Popover */}
          <div className="relative">
            <button
              type="button"
              onClick={() => {
                setIsModelSelectorOpen((prev) => !prev);
                setIsReasoningOpen(false);
              }}
              data-testid="model-selector-btn"
              aria-label={`Chọn mô hình AI (hiện tại: ${model})`}
              title={`Mô hình: ${model}. Nhấp để đổi.`}
              className="h-6 px-2 rounded-md flex items-center gap-1 text-[11px] font-medium bg-black/[0.04] dark:bg-white/[0.05] text-muted dark:text-zinc-300 hover:bg-black/[0.08] dark:hover:bg-white/[0.08] hover:text-ink dark:hover:text-white transition-colors cursor-pointer"
            >
              <span data-testid="model-selector-label" className="max-w-[80px] truncate">
                {getModelDisplayName(model)}
              </span>
              <ChevronDown className="w-3 h-3 opacity-60" />
            </button>
            <ModelSelectorPopover
              isOpen={isModelSelectorOpen}
              onClose={() => setIsModelSelectorOpen(false)}
              selectedModel={model}
              onSelectModel={(m) => setModel(m)}
              align="right"
              position="bottom"
            />
          </div>

          {/* Socratic Reasoning Trigger */}
          <div className="relative">
            <ReasoningPopover
              isOpen={isReasoningOpen}
              onClose={() => setIsReasoningOpen(false)}
              align="right"
              position="bottom"
            />
            <button
              type="button"
              onClick={() => {
                setIsReasoningOpen((prev) => !prev);
                setIsModelSelectorOpen(false);
              }}
              data-testid="toggle-reasoning-btn"
              aria-label="Cài đặt mức độ suy luận"
              title={`Mức độ Suy luận: ${reasoningEffort.toUpperCase()}. Nhấp để tinh chỉnh.`}
              className={cn(
                "h-6 px-1.5 rounded-md flex items-center gap-1 text-[11px] font-medium transition-colors cursor-pointer",
                reasoningEffort !== "light" && reasoningEffort !== "off"
                  ? "bg-sky-500/15 dark:bg-sky-400/20 text-sky-600 dark:text-sky-300 ring-1 ring-sky-400/40"
                  : "bg-black/[0.04] dark:bg-white/[0.05] text-muted dark:text-zinc-500 hover:bg-black/[0.08] dark:hover:bg-white/[0.08]"
              )}
            >
              <Brain className="w-3.5 h-3.5 text-sky-600 dark:text-sky-400" />
            </button>
          </div>

          {/* Close / Collapse button */}
          <button
            type="button"
            onClick={onToggleOpen}
            className="p-1 rounded-md hover:bg-black/5 dark:hover:bg-white/5 text-muted hover:text-ink cursor-pointer"
            title="Đóng trợ lý"
            aria-label="Đóng trợ lý"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* 2. Chat Messages History */}
      <div
        ref={scrollContainerRef}
        className="flex-1 overflow-y-auto p-3.5 space-y-4 text-xs"
      >
        {messages.map((msg, index) => (
          <div
            key={msg.id}
            className={cn(
              "flex flex-col gap-1.5",
              msg.role === "user" ? "items-end" : "items-start"
            )}
          >
            {/* Sender Badge */}
            <div className="flex items-center gap-1.5 text-[10px] text-muted font-medium">
              {msg.role === "user" ? (
                <>
                  <span>Bạn</span>
                  <User className="w-3 h-3 text-[#c15f3e]" />
                </>
              ) : (
                <>
                  <Bot className="w-3 h-3 text-[#4f46e5]" />
                  <span>Trợ lý Nghiên cứu AI</span>
                </>
              )}
            </div>

            {/* Bubble */}
            <div
              className={cn(
                "rounded-xl p-3 leading-relaxed max-w-[95%]",
                msg.role === "user"
                  ? "bg-[#c15f3e] text-white rounded-tr-xs"
                  : "bg-[#f7f5f0] dark:bg-[#252320] text-ink dark:text-zinc-100 rounded-tl-xs border border-[#e8e4dc] dark:border-[#322f2a]"
              )}
            >
              {/* Collapsible Reasoning Block */}
              {msg.reasoning && (
                <div className="mb-2.5 rounded-lg border border-[#e2dcd2] dark:border-[#322f2a] bg-white/70 dark:bg-[#1a1916]/70 overflow-hidden text-[11px]">
                  <button
                    type="button"
                    onClick={() =>
                      setIsReasoningExpanded((prev) => ({
                        ...prev,
                        [msg.id]: !prev[msg.id],
                      }))
                    }
                    className="w-full px-2.5 py-1.5 flex items-center justify-between font-mono text-muted hover:text-ink transition-colors cursor-pointer"
                  >
                    <span className="flex items-center gap-1.5 font-medium">
                      <Sparkles className="w-3 h-3 text-[#c15f3e]" />
                      Suy nghĩ AI
                    </span>
                    {isReasoningExpanded[msg.id] ? (
                      <ChevronUp className="w-3 h-3" />
                    ) : (
                      <ChevronDown className="w-3 h-3" />
                    )}
                  </button>
                  {(isReasoningExpanded[msg.id] ?? true) && (
                    <div className="px-2.5 py-2 border-t border-[#e2dcd2] dark:border-[#322f2a] text-muted dark:text-zinc-400 font-mono text-[10.5px] whitespace-pre-wrap leading-relaxed max-h-40 overflow-y-auto">
                      {msg.reasoning}
                    </div>
                  )}
                </div>
              )}

              {/* Tool Execution Badges */}
              {msg.tools && msg.tools.length > 0 && (
                <div className="flex flex-wrap gap-1.5 mb-2.5">
                  {msg.tools.map((t) => (
                    <span
                      key={t.id}
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[10px] font-medium bg-white dark:bg-[#1e1c19] border border-[#e2dcd2] dark:border-[#322f2a] text-ink dark:text-zinc-200"
                    >
                      {t.status === "running" ? (
                        <Loader2 className="w-2.5 h-2.5 animate-spin text-[#c15f3e]" />
                      ) : (
                        <Check className="w-2.5 h-2.5 text-emerald-600" />
                      )}
                      <span>{t.label}</span>
                    </span>
                  ))}
                </div>
              )}

              {/* Message text content */}
              <div className="leading-relaxed font-sans">
                {msg.role === "assistant" ? (
                  <AcademicMarkdownRenderer
                    content={msg.content}
                    isStreaming={isStreaming && index === messages.length - 1}
                  />
                ) : (
                  <div className="whitespace-pre-wrap">{msg.content}</div>
                )}
              </div>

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
            </div>
          </div>
        ))}
      </div>

      {/* 3. Input Toolbar */}
      <div className="p-3 border-t border-[#e8e4dc] dark:border-[#2e2b26] bg-[#fdfcf9] dark:bg-[#1f1d1a] shrink-0">
        <form onSubmit={handleSubmit} className="flex flex-col gap-2">
          <div className="relative rounded-lg border border-[#e2dcd2] dark:border-[#322f2a] bg-white dark:bg-[#252320] focus-within:border-[#c15f3e] transition-colors p-2">
            <textarea
              ref={textareaRef}
              rows={2}
              value={inputPrompt}
              onChange={(e) => setInputPrompt(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Hỏi về đồ thị tri thức, tác giả, xu hướng nghiên cứu..."
              className="w-full bg-transparent resize-none outline-none text-xs text-ink dark:text-zinc-100 placeholder:text-muted"
            />

            <div className="flex items-center justify-between pt-1">
              <span className="text-[10px] text-muted">Enter để gửi • Shift+Enter xuống dòng</span>
              {isStreaming ? (
                <button
                  type="button"
                  onClick={handleStopStreaming}
                  className="px-2.5 py-1 rounded-md bg-rose-500 hover:bg-rose-600 text-white text-xs font-medium flex items-center gap-1 cursor-pointer"
                  title="Dừng sinh phản hồi"
                  aria-label="Dừng sinh phản hồi"
                >
                  <Square className="w-3 h-3" />
                  <span>Dừng</span>
                </button>
              ) : (
                <button
                  type="submit"
                  disabled={!inputPrompt.trim()}
                  className="px-2.5 py-1 rounded-md bg-[#c15f3e] hover:bg-[#a64e30] disabled:opacity-40 text-white text-xs font-medium flex items-center gap-1 cursor-pointer transition-colors"
                  title="Gửi yêu cầu"
                  aria-label="Gửi yêu cầu"
                >
                  <Send className="w-3 h-3" />
                  <span>Gửi</span>
                </button>
              )}
            </div>
          </div>
        </form>
      </div>
    </aside>
  );
}
