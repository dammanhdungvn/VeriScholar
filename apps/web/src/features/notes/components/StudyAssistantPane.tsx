import React, { useState, useRef, useEffect, useMemo, useCallback } from "react";
import {
  Sparkles,
  ArrowUp,
  Square,
  ChevronDown,
  Brain,
  BookMarked,
  Copy,
  Check,
  PenTool,
  RefreshCw,
  X,
  MessageSquare,
  ChevronRight,
  AlertCircle,
  FileText,
} from "lucide-react";
import {
  ModelSelectorPopover,
  getModelDisplayName,
} from "@/components/shared/ModelSelectorPopover";
import { ReasoningPopover } from "@/features/dashboard/components/ReasoningPopover";
import {
  WorkspaceThreadSwitcher,
  UnifiedReasoningTrace,
  FollowUpSuggestionsBar,
  type TimelineEventItem,
} from "@/components/shared/chat";
import { AcademicMarkdownRenderer } from "@/components/shared/AcademicMarkdownRenderer";
import { SynthesizeOptionsPopover } from "./SynthesizeOptionsPopover";
import type { ReasoningEffortLevel } from "@/features/dashboard/stores/useDashboardStore";
import type { CitationBadgeData } from "@/types/dashboard";
import type {
  StudyLessonResponse,
  StudySourceAttribution,
  StudyThreadResponse,
  SynthesisConfigRequest,
} from "@/types/study";
import { cn } from "@/lib/utils";

export interface StudyChatMessage {
  id: string;
  clientKey?: string;
  role: "user" | "assistant";
  content: string;
  reasoning_trace: string | null;
  selected_note_ids: string[];
  synthesis_config: SynthesisConfigRequest | Record<string, unknown> | null;
  source_attributions: StudySourceAttribution[];
  follow_up_suggestions: string[];
  created_at: string;
  isStreaming?: boolean;
  thinkingStage?: string | null;
  timeline_events?: TimelineEventItem[];
  worked_seconds?: number;
}

export interface StudyAssistantPaneProps {
  threads: StudyThreadResponse[];
  activeThreadId: string | null;
  messages: StudyChatMessage[];
  isLoadingThreads?: boolean;
  isLoadingMessages?: boolean;
  isStreaming: boolean;
  streamError?: string | null;
  selectedNoteCount: number;
  selectedPaperCount: number;
  revisingLesson: StudyLessonResponse | null;
  selectedModel: string;
  reasoningEffort: ReasoningEffortLevel;
  synthesisConfig: SynthesisConfigRequest;
  onSelectModel: (modelId: string) => void;
  onChangeReasoningEffort: (level: ReasoningEffortLevel) => void;
  onChangeSynthesisConfig: (config: SynthesisConfigRequest) => void;
  onSendMessage: (
    message: string,
    synthesisConfig?: SynthesisConfigRequest | null
  ) => void;
  onStopStreaming: () => void;
  onNewThread: () => void;
  onSelectThread: (threadId: string) => void;
  onRenameThread: (threadId: string, newTitle: string) => Promise<void> | void;
  onArchiveThread?: (threadId: string) => Promise<void> | void;
  onDeleteThread: (threadId: string) => Promise<void> | void;
  onClearSelection: () => void;
  onDetachRevisingLesson: () => void;
  onSaveMessageAsLesson: (message: StudyChatMessage) => void;
  onUpdateRevisingLesson: (
    lesson: StudyLessonResponse,
    message: StudyChatMessage
  ) => Promise<boolean | void> | boolean | void;
  onSendToWriting: (
    title: string,
    markdown: string
  ) => Promise<boolean | void> | boolean | void;
  onCitationNavigate: (
    documentId: string,
    pageNumber: number,
    attribution?: StudySourceAttribution
  ) => void;
  onDismissError?: () => void;
}

const STUDY_STARTER_PROMPTS: Array<{
  title: string;
  subtitle: string;
  prompt: string;
}> = [
  {
    title: "80/20 Core Takeaways",
    subtitle: "Distill high-leverage insights across your saved highlights",
    prompt:
      "Synthesize an 80/20 study guide covering the core principles, intuitions, and must-know insights across my research notes.",
  },
  {
    title: "Compare Papers & Methods",
    subtitle: "Build a side-by-side matrix of approaches and trade-offs",
    prompt:
      "Build a structured literature review comparison matrix contrasting methodologies, datasets, and trade-offs across my highlighted papers.",
  },
  {
    title: "Explain Math & Algorithms",
    subtitle: "Break down derivations, notation, and complexity bounds",
    prompt:
      "Walk me through the key mathematical derivations, notation, and algorithmic complexity in my saved highlights.",
  },
  {
    title: "Quiz Me for Oral Defense",
    subtitle: "Generate Socratic defense questions with model answers",
    prompt:
      "Generate active recall and thesis oral-defense questions grounded in my notes with concise model answers.",
  },
];

function getReasoningLabel(effort: ReasoningEffortLevel): string {
  switch (effort) {
    case "light":
    case "off":
      return "Light";
    case "low":
    case "medium":
      return "Medium";
    case "high":
      return "High";
    case "extra_high":
      return "Extra High";
    default:
      return "Medium";
  }
}

function mapAttributionsToCitations(
  attributions: StudySourceAttribution[]
): CitationBadgeData[] {
  return attributions.map((attr, idx) => {
    const num = attr.index ?? idx + 1;
    return {
      citation_id: `cit_${num}`,
      document_id: attr.document_id ?? undefined,
      paper_id: attr.document_id ?? undefined,
      paper_title: attr.document_title || "Source Paper",
      document_title: attr.document_title || "Source Paper",
      page: attr.page_number ?? 1,
      page_number: attr.page_number ?? 1,
      bbox: attr.bounding_boxes?.[0],
      bounding_boxes: attr.bounding_boxes,
      snippet: attr.snippet || attr.quote_text || undefined,
      concept_name: attr.citation_label || `[${num}]`,
    };
  });
}

function extractTitleFromMarkdown(markdown: string, fallback: string): string {
  const heading = markdown.match(/^#{1,3}\s+(.+)$/m);
  if (heading && heading[1].trim().length > 0) {
    return heading[1].trim().replace(/[*_`]/g, "").slice(0, 120);
  }
  return fallback;
}

function formatRecentTime(isoString: string): string {
  const ts = Date.parse(isoString);
  if (Number.isNaN(ts)) return "";
  const diffSec = Math.max(0, Math.floor((Date.now() - ts) / 1000));
  if (diffSec < 60) return "just now";
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  const diffDay = Math.floor(diffHr / 24);
  if (diffDay < 7) return `${diffDay}d ago`;
  return new Date(ts).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
  });
}

interface StudyAssistantMessageItemProps {
  msg: StudyChatMessage;
  isLast: boolean;
  revisingLesson: StudyLessonResponse | null;
  copiedMessageId: string | null;
  updatedMessageId: string | null;
  sendingWritingId: string | null;
  onCitationNavigate: (
    documentId: string,
    pageNumber: number,
    attribution?: StudySourceAttribution
  ) => void;
  onSaveMessageAsLesson: (message: StudyChatMessage) => void;
  onUpdateLessonClick: (message: StudyChatMessage) => void;
  onCopyMarkdown: (message: StudyChatMessage) => void;
  onSendToWritingClick: (message: StudyChatMessage) => void;
  onSelectFollowUp: (suggestion: string) => void;
}

const StudyAssistantMessageItem = React.memo(function StudyAssistantMessageItem({
  msg,
  isLast,
  revisingLesson,
  copiedMessageId,
  updatedMessageId,
  sendingWritingId,
  onCitationNavigate,
  onSaveMessageAsLesson,
  onUpdateLessonClick,
  onCopyMarkdown,
  onSendToWritingClick,
  onSelectFollowUp,
}: StudyAssistantMessageItemProps) {
  const mappedCitations = useMemo(
    () => mapAttributionsToCitations(msg.source_attributions),
    [msg.source_attributions]
  );

  const uniqueSources = useMemo(() => {
    const seen = new Set<string>();
    const deduped: StudySourceAttribution[] = [];
    for (const attr of msg.source_attributions) {
      if (!attr.document_id) continue;
      const key = `${attr.document_id}:${attr.page_number ?? 1}`;
      if (seen.has(key)) continue;
      seen.add(key);
      deduped.push(attr);
    }
    return deduped;
  }, [msg.source_attributions]);

  const handleCitationClick = useCallback(
    (cit: CitationBadgeData | null | string, maybeCitId?: string) => {
      if (!cit || typeof cit === "string") return;
      const docId = cit.document_id || cit.paper_id;
      if (!docId) return;
      const page = cit.page ?? cit.page_number ?? 1;
      const rawCitId = cit.citation_id || maybeCitId || "";
      const numMatch = rawCitId.match(/^(?:cit_)?(\d+)$/);
      const targetIndex = numMatch ? Number.parseInt(numMatch[1], 10) : null;
      const matchingAttr =
        (targetIndex !== null
          ? msg.source_attributions.find(
              (a, idx) => (a.index ?? idx + 1) === targetIndex
            )
          : undefined) ??
        msg.source_attributions.find(
          (a) => a.document_id === docId && (a.page_number ?? 1) === page
        );
      onCitationNavigate(docId, page, matchingAttr);
    },
    [msg.source_attributions, onCitationNavigate]
  );

  return (
    <div
      data-testid={`study-assistant-msg-${msg.id}`}
      className="space-y-2.5"
    >
      {((msg.timeline_events && msg.timeline_events.length > 0) ||
        Boolean(msg.reasoning_trace && msg.reasoning_trace.trim()) ||
        (msg.isStreaming && !msg.content)) && (
        <UnifiedReasoningTrace
          thought={msg.reasoning_trace ?? ""}
          timelineEvents={msg.timeline_events}
          isStreaming={Boolean(msg.isStreaming)}
          isThinkingActive={Boolean(
            msg.isStreaming &&
              !msg.content &&
              (!msg.timeline_events || msg.timeline_events.length === 0)
          )}
          hasAnswerStarted={Boolean(msg.content)}
          workedSeconds={msg.worked_seconds}
          activeStatusLabel={
            msg.isStreaming && !msg.content && !msg.reasoning_trace
              ? msg.thinkingStage || "Synthesizing grounded notes..."
              : undefined
          }
        />
      )}

      {msg.content && (
        <div className="rounded-2xl bg-white dark:bg-[#1c1b18] border border-hairline/80 dark:border-[#2e2a25] px-4 py-3.5 shadow-2xs">
          <AcademicMarkdownRenderer
            content={msg.content}
            citations={mappedCitations}
            isStreaming={Boolean(msg.isStreaming)}
            onCitationClick={handleCitationClick}
          />

          {/* Grounded Source Pills */}
          {!msg.isStreaming && uniqueSources.length > 0 && (
            <div className="mt-3 pt-2.5 border-t border-hairline/60 dark:border-[#2c2823] flex flex-wrap items-center gap-1.5">
              <span className="text-[10px] font-semibold uppercase tracking-wider text-muted dark:text-zinc-500 mr-1">
                Sources
              </span>
              {uniqueSources.map((attr, sIdx) => (
                <button
                  key={`${msg.id}-src-${sIdx}`}
                  type="button"
                  onClick={() =>
                    onCitationNavigate(
                      attr.document_id!,
                      attr.page_number ?? 1,
                      attr
                    )
                  }
                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-sans tabular-nums bg-surface-soft/70 dark:bg-[#25231f] border border-hairline/70 dark:border-[#36322b] text-muted-strong dark:text-zinc-300 hover:border-[#cc785c] hover:text-[#cc785c] transition-colors cursor-pointer"
                >
                  <FileText className="w-3 h-3 shrink-0" />
                  <span className="truncate max-w-[160px]">
                    {attr.document_title || "Source Paper"}
                  </span>
                  <span className="text-muted dark:text-zinc-500">
                    p.{attr.page_number ?? 1}
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Per-Message Action Strip */}
      {!msg.isStreaming && msg.content && (
        <div
          data-testid={`study-message-actions-${msg.id}`}
          className="flex items-center flex-wrap gap-1.5 pl-1"
        >
          <button
            type="button"
            onClick={() => onSaveMessageAsLesson(msg)}
            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[11px] font-medium bg-[#cc785c]/10 hover:bg-[#cc785c]/20 text-[#b86245] dark:text-[#e6a187] border border-[#cc785c]/25 transition-colors cursor-pointer"
          >
            <BookMarked className="w-3 h-3" />
            <span>Save as Lesson</span>
          </button>

          {revisingLesson && (
            <button
              type="button"
              onClick={() => onUpdateLessonClick(msg)}
              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[11px] font-medium bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300 border border-emerald-500/25 transition-colors cursor-pointer"
            >
              {updatedMessageId === msg.id ? (
                <Check className="w-3 h-3" />
              ) : (
                <RefreshCw className="w-3 h-3" />
              )}
              <span>
                {updatedMessageId === msg.id ? "Lesson Updated" : "Update Lesson"}
              </span>
            </button>
          )}

          <button
            type="button"
            onClick={() => onCopyMarkdown(msg)}
            className="inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] font-medium text-muted-strong dark:text-zinc-300 hover:text-ink dark:hover:text-zinc-100 hover:bg-black/5 dark:hover:bg-white/5 transition-colors cursor-pointer"
          >
            {copiedMessageId === msg.id ? (
              <Check className="w-3 h-3 text-emerald-600" />
            ) : (
              <Copy className="w-3 h-3" />
            )}
            <span>{copiedMessageId === msg.id ? "Copied" : "Copy Markdown"}</span>
          </button>

          <button
            type="button"
            onClick={() => onSendToWritingClick(msg)}
            disabled={sendingWritingId === msg.id}
            className="inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] font-medium text-muted-strong dark:text-zinc-300 hover:text-ink dark:hover:text-zinc-100 hover:bg-black/5 dark:hover:bg-white/5 disabled:opacity-50 transition-colors cursor-pointer"
          >
            <PenTool className="w-3 h-3" />
            <span>
              {sendingWritingId === msg.id
                ? "Opening Draft..."
                : "Send to Writing"}
            </span>
          </button>
        </div>
      )}

      {/* Follow-up Suggestions on Latest Reply */}
      {isLast && !msg.isStreaming && msg.follow_up_suggestions.length > 0 && (
        <FollowUpSuggestionsBar
          suggestions={msg.follow_up_suggestions}
          onSelectSuggestion={onSelectFollowUp}
        />
      )}
    </div>
  );
});

export function StudyAssistantPane({
  threads,
  activeThreadId,
  messages,
  isLoadingThreads = false,
  isLoadingMessages = false,
  isStreaming,
  streamError,
  selectedNoteCount,
  selectedPaperCount,
  revisingLesson,
  selectedModel,
  reasoningEffort,
  synthesisConfig,
  onSelectModel,
  onChangeReasoningEffort,
  onChangeSynthesisConfig,
  onSendMessage,
  onStopStreaming,
  onNewThread,
  onSelectThread,
  onRenameThread,
  onArchiveThread,
  onDeleteThread,
  onClearSelection,
  onDetachRevisingLesson,
  onSaveMessageAsLesson,
  onUpdateRevisingLesson,
  onSendToWriting,
  onCitationNavigate,
  onDismissError,
}: StudyAssistantPaneProps) {
  const [composerText, setComposerText] = useState("");
  const [isModelPopoverOpen, setIsModelPopoverOpen] = useState(false);
  const [isReasoningPopoverOpen, setIsReasoningPopoverOpen] = useState(false);
  const [isSynthesizePopoverOpen, setIsSynthesizePopoverOpen] = useState(false);
  const [copiedMessageId, setCopiedMessageId] = useState<string | null>(null);
  const [updatedMessageId, setUpdatedMessageId] = useState<string | null>(null);
  const [sendingWritingId, setSendingWritingId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const composerRef = useRef<HTMLTextAreaElement | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (selectedNoteCount === 0 && isSynthesizePopoverOpen) {
      setIsSynthesizePopoverOpen(false);
    }
  }, [selectedNoteCount, isSynthesizePopoverOpen]);

  useEffect(() => {
    if (messagesEndRef.current && typeof messagesEndRef.current.scrollIntoView === "function") {
      messagesEndRef.current.scrollIntoView({ behavior: "smooth", block: "end" });
    }
  }, [messages.length, isStreaming]);

  const recentThreads = useMemo(
    () =>
      threads
        .filter((t) => t.id !== activeThreadId)
        .slice(0, 3),
    [threads, activeThreadId]
  );

  const handleSubmit = (e?: React.FormEvent) => {
    e?.preventDefault();
    const trimmed = composerText.trim();
    if (!trimmed || isStreaming) return;
    setComposerText("");
    onSendMessage(trimmed, null);
  };

  const handleRunSynthesis = (cfg: SynthesisConfigRequest) => {
    const formatLabels: Record<string, string> = {
      "80_20_guide": "80/20 Study Guide",
      literature_matrix: "Literature Review Matrix",
      math_breakdown: "Math & Algorithm Breakdown",
      active_recall: "Active Recall & Defense Q&A",
      research_gaps: "Research Gaps & Open Questions",
    };
    const label = formatLabels[cfg.format_type ?? "80_20_guide"] ?? "Study Synthesis";
    const focusSuffix = cfg.custom_focus ? ` — Focus: ${cfg.custom_focus}` : "";
    const promptText = `Synthesize ${selectedNoteCount} selected ${
      selectedNoteCount === 1 ? "note" : "notes"
    } into a ${label}${focusSuffix}.`;
    onSendMessage(promptText, cfg);
  };

  const handleCopyMarkdown = useCallback(async (msg: StudyChatMessage) => {
    try {
      if (navigator?.clipboard?.writeText) {
        await navigator.clipboard.writeText(msg.content);
      }
      setCopiedMessageId(msg.id);
      window.setTimeout(() => {
        setCopiedMessageId((prev) => (prev === msg.id ? null : prev));
      }, 2000);
    } catch {
      // Ignore clipboard failures in restricted contexts
    }
  }, []);

  const handleUpdateLessonClick = useCallback(
    async (msg: StudyChatMessage) => {
      if (!revisingLesson) return;
      setActionError(null);
      try {
        const result = await onUpdateRevisingLesson(revisingLesson, msg);
        if (result === false) return;
        setUpdatedMessageId(msg.id);
        window.setTimeout(() => {
          setUpdatedMessageId((prev) => (prev === msg.id ? null : prev));
        }, 2500);
      } catch (err) {
        setActionError(
          err instanceof Error ? err.message : "Failed to update study lesson."
        );
      }
    },
    [revisingLesson, onUpdateRevisingLesson]
  );

  const handleSendToWritingClick = useCallback(
    async (msg: StudyChatMessage) => {
      setSendingWritingId(msg.id);
      setActionError(null);
      try {
        const title = extractTitleFromMarkdown(
          msg.content,
          revisingLesson?.title || "Study Synthesis Draft"
        );
        await onSendToWriting(title, msg.content);
      } catch (err) {
        setActionError(
          err instanceof Error ? err.message : "Failed to create writing draft."
        );
      } finally {
        setSendingWritingId(null);
      }
    },
    [revisingLesson?.title, onSendToWriting]
  );

  const handleSelectFollowUp = useCallback((suggestion: string) => {
    setComposerText(suggestion);
    composerRef.current?.focus();
  }, []);

  return (
    <div
      data-testid="study-assistant-pane"
      className="flex flex-col h-full bg-canvas dark:bg-[#161513] overflow-hidden font-sans text-xs"
    >
      {/* Unified Study Assistant Header (aligned with /reading Assistant) */}
      <div className="h-11 px-3 border-b border-[#e6dfd8] dark:border-[#2a2824] flex items-center justify-between gap-2 shrink-0 relative z-30 bg-white/80 dark:bg-[#1c1b18]/80 backdrop-blur-sm">
        <div className="flex items-center gap-2 min-w-0">
          <div className="w-6 h-6 rounded-lg bg-[#cc785c]/15 text-[#cc785c] flex items-center justify-center shrink-0">
            <Sparkles className="w-3.5 h-3.5" />
          </div>
          <h2 className="font-serif font-bold text-xs sm:text-sm text-ink dark:text-[#f3f2ef] leading-tight truncate">
            Study Assistant
          </h2>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            onClick={onNewThread}
            className="inline-flex items-center justify-center h-7 px-2 rounded-lg border border-[#e5dfd4] dark:border-[#38332c] bg-white/90 dark:bg-[#252320] hover:bg-coral-500/10 hover:border-coral-500/40 text-xs font-sans font-medium text-coral-600 dark:text-coral-400 transition-colors cursor-pointer shrink-0"
          >
            <span>+ New Chat</span>
          </button>

          <WorkspaceThreadSwitcher
            threads={threads}
            activeThreadId={activeThreadId}
            onSelectThread={onSelectThread}
            onNewThread={onNewThread}
            onRenameThread={onRenameThread}
            onArchiveThread={onArchiveThread}
            onDeleteThread={onDeleteThread}
            isLoading={isLoadingThreads}
            placeholder="Chat History"
            newThreadLabel="New Study Chat"
            triggerVariant="icon"
            popoverAlign="right"
          />
        </div>
      </div>

      {/* Active Revision Banner */}
      {revisingLesson && (
        <div
          data-testid="active-revision-banner"
          className="px-4 py-2 border-b border-[#cc785c]/30 bg-[#cc785c]/8 dark:bg-[#cc785c]/15 flex items-center justify-between gap-2 shrink-0"
        >
          <div className="flex items-center gap-2 min-w-0">
            <BookMarked className="w-3.5 h-3.5 text-[#cc785c] shrink-0" />
            <span className="text-xs font-medium text-ink dark:text-zinc-100 truncate">
              Revising: {revisingLesson.title}
            </span>
          </div>
          <button
            type="button"
            onClick={onDetachRevisingLesson}
            className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-medium text-muted-strong dark:text-zinc-300 hover:text-ink hover:bg-black/5 dark:hover:bg-white/10 cursor-pointer shrink-0"
          >
            <X className="w-3 h-3" />
            <span>Detach</span>
          </button>
        </div>
      )}

      {/* Main Message Stream or Empty State */}
      <div className="flex-1 overflow-y-auto px-4 sm:px-6 py-4 space-y-5">
        {isLoadingMessages && messages.length === 0 ? (
          <div className="space-y-3 py-8 max-w-2xl mx-auto">
            <div className="h-12 w-2/3 ml-auto rounded-2xl bg-surface-soft/70 dark:bg-[#22201d] animate-pulse" />
            <div className="h-28 w-full rounded-2xl bg-surface-soft/50 dark:bg-[#1e1d1a] animate-pulse" />
          </div>
        ) : messages.length === 0 ? (
          <div
            data-testid="study-assistant-empty-state"
            className="max-w-xl mx-auto py-8 flex flex-col items-center text-center space-y-5"
          >
            <div className="w-12 h-12 rounded-2xl bg-[#cc785c]/12 text-[#cc785c] flex items-center justify-center border border-[#cc785c]/25 shadow-2xs">
              <Sparkles className="w-6 h-6" />
            </div>

            <div className="space-y-1.5">
              <h3 className="font-serif font-semibold text-base text-ink dark:text-zinc-100">
                Dual-Layer Research Study Studio
              </h3>
              <p className="text-xs text-muted dark:text-zinc-400 leading-relaxed max-w-md mx-auto">
                Ask across your highlights and full paper chunks, or check notes on the left to run structured 80/20 synthesis and save reusable lessons.
              </p>
            </div>

            {/* 4 Study Starter Cards */}
            <div className="w-full grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-left">
              {STUDY_STARTER_PROMPTS.map((starter, idx) => (
                <button
                  key={starter.title}
                  type="button"
                  data-testid={`study-starter-card-${idx}`}
                  onClick={() => onSendMessage(starter.prompt, null)}
                  className="p-3 rounded-xl border border-hairline dark:border-[#34302a] bg-white dark:bg-[#1e1d1a] hover:border-[#cc785c]/60 hover:bg-[#cc785c]/[0.03] transition-all text-left cursor-pointer shadow-2xs group"
                >
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-ink dark:text-zinc-100 group-hover:text-[#cc785c]">
                    <Sparkles className="w-3.5 h-3.5 text-[#cc785c] shrink-0" />
                    <span>{starter.title}</span>
                  </div>
                  <p className="mt-1 text-[11px] text-muted dark:text-zinc-400 leading-snug">
                    {starter.subtitle}
                  </p>
                </button>
              ))}
            </div>

            {/* Continue a recent study chat (last 3 threads) */}
            {recentThreads.length > 0 && (
              <div
                data-testid="study-recent-chats"
                className="w-full pt-2 space-y-2 text-left"
              >
                <div className="px-1 text-[11px] font-medium text-muted dark:text-zinc-400">
                  Continue a recent study chat
                </div>
                <div className="space-y-1.5">
                  {recentThreads.map((thread) => (
                    <button
                      key={thread.id}
                      type="button"
                      onClick={() => onSelectThread(thread.id)}
                      className="w-full flex items-center justify-between gap-2.5 px-3 py-2 rounded-xl border border-hairline dark:border-[#34302a] bg-white/90 dark:bg-[#1e1d1a] hover:border-[#cc785c]/60 hover:bg-[#cc785c]/[0.03] transition-all cursor-pointer text-left group"
                    >
                      <div className="flex items-center gap-2 min-w-0 flex-1">
                        <MessageSquare className="w-3.5 h-3.5 text-muted group-hover:text-[#cc785c] shrink-0" />
                        <span className="text-xs font-medium text-ink dark:text-zinc-200 truncate">
                          {thread.title || "Untitled Study Chat"}
                        </span>
                      </div>
                      <div className="flex items-center gap-2 shrink-0 text-[11px] font-sans tabular-nums text-muted dark:text-zinc-500">
                        <span>{formatRecentTime(thread.updated_at)}</span>
                        <ChevronRight className="w-3.5 h-3.5 group-hover:text-[#cc785c] transition-colors" />
                      </div>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        ) : (
          <div className="max-w-3xl mx-auto space-y-5">
            {messages.map((msg, idx) => {
              const isLast = idx === messages.length - 1;
              if (msg.role === "user") {
                return (
                  <div
                    key={msg.clientKey ?? msg.id}
                    data-testid={`study-user-msg-${msg.id}`}
                    className="flex justify-end"
                  >
                    <div className="max-w-[85%] rounded-2xl px-4 py-2.5 bg-[#f2ece2] dark:bg-[#272420] text-ink dark:text-zinc-100 border border-hairline/70 dark:border-[#38332c] text-xs sm:text-sm leading-relaxed whitespace-pre-wrap">
                      {msg.content}
                    </div>
                  </div>
                );
              }

              return (
                <StudyAssistantMessageItem
                  key={msg.clientKey ?? msg.id}
                  msg={msg}
                  isLast={isLast}
                  revisingLesson={revisingLesson}
                  copiedMessageId={copiedMessageId}
                  updatedMessageId={updatedMessageId}
                  sendingWritingId={sendingWritingId}
                  onCitationNavigate={onCitationNavigate}
                  onSaveMessageAsLesson={onSaveMessageAsLesson}
                  onUpdateLessonClick={(m) => void handleUpdateLessonClick(m)}
                  onCopyMarkdown={(m) => void handleCopyMarkdown(m)}
                  onSendToWritingClick={(m) => void handleSendToWritingClick(m)}
                  onSelectFollowUp={handleSelectFollowUp}
                />
              );
            })}
            <div ref={messagesEndRef} />
          </div>
        )}
      </div>

      {/* Stream / Action Error Banner */}
      {(streamError || actionError) && (
        <div
          role="alert"
          className="mx-4 mb-2 px-3 py-2 rounded-xl bg-rose-500/10 border border-rose-500/30 flex items-center justify-between gap-2 text-xs text-rose-700 dark:text-rose-300 shrink-0"
        >
          <div className="flex items-center gap-2 min-w-0">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span className="truncate">{streamError || actionError}</span>
          </div>
          {(onDismissError || actionError) && (
            <button
              type="button"
              onClick={() => {
                setActionError(null);
                onDismissError?.();
              }}
              aria-label="Dismiss error"
              className="p-0.5 rounded hover:bg-rose-500/15 cursor-pointer shrink-0"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      )}

      {/* Bottom Composer Region (Contextual Selection Bar + Unified Composer) */}
      <div className="px-4 pb-3.5 pt-2 border-t border-hairline/70 dark:border-[#2b2824] bg-canvas dark:bg-[#161513] shrink-0 space-y-2">
        {/* Contextual Selection Bar (rendered ONLY when selectedNoteCount > 0) */}
        {selectedNoteCount > 0 && (
          <div
            data-testid="contextual-selection-bar"
            className="relative flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-[#f5efe6] dark:bg-[#23201c] border border-[#cc785c]/35"
          >
            <SynthesizeOptionsPopover
              isOpen={isSynthesizePopoverOpen}
              onClose={() => setIsSynthesizePopoverOpen(false)}
              selectedCount={selectedNoteCount}
              selectedPaperCount={selectedPaperCount}
              config={synthesisConfig}
              onChangeConfig={onChangeSynthesisConfig}
              onRunSynthesis={handleRunSynthesis}
              isStreaming={isStreaming}
            />

            <span className="text-xs font-sans font-medium tabular-nums text-ink dark:text-zinc-100">
              {selectedNoteCount} {selectedNoteCount === 1 ? "note" : "notes"}{" "}
              selected · {selectedPaperCount}{" "}
              {selectedPaperCount === 1 ? "paper" : "papers"}
            </span>

            <div className="flex items-center gap-1.5 shrink-0">
              <button
                type="button"
                data-testid="synthesize-trigger-btn"
                onClick={() => setIsSynthesizePopoverOpen((prev) => !prev)}
                disabled={isStreaming}
                aria-expanded={isSynthesizePopoverOpen}
                className="inline-flex items-center gap-1 px-3 py-1 rounded-lg bg-[#cc785c] hover:bg-[#b86245] text-white text-xs font-medium shadow-2xs disabled:opacity-50 cursor-pointer transition-colors"
              >
                <Sparkles className="w-3.5 h-3.5" />
                <span>Synthesize</span>
                <ChevronDown
                  className={cn(
                    "w-3 h-3 transition-transform",
                    isSynthesizePopoverOpen && "rotate-180"
                  )}
                />
              </button>

              <button
                type="button"
                onClick={() => {
                  setIsSynthesizePopoverOpen(false);
                  onClearSelection();
                }}
                className="px-2 py-1 rounded-lg text-xs font-medium text-muted hover:text-ink dark:hover:text-zinc-200 hover:bg-black/5 dark:hover:bg-white/5 cursor-pointer"
              >
                Clear
              </button>
            </div>
          </div>
        )}

        {/* Unified Assistant Composer Box (aligned with /reading) */}
        <form
          onSubmit={handleSubmit}
          className="rounded-2xl bg-white dark:bg-[#212120] border border-[#e5dfd4] dark:border-[#38342e] focus-within:border-[#cc785c]/70 shadow-sm transition-colors"
        >
          <textarea
            ref={composerRef}
            rows={2}
            value={composerText}
            onChange={(e) => setComposerText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                handleSubmit();
              }
            }}
            placeholder={
              revisingLesson
                ? `Ask Study Assistant to revise "${revisingLesson.title}"...`
                : "How can I help you?"
            }
            aria-label="Ask Study Assistant"
            className="w-full px-4 pt-3.5 pb-1 bg-transparent outline-none resize-none text-sm text-ink dark:text-[#f5f3ed] placeholder:text-muted/70 leading-relaxed font-anthropic-sans"
          />

          <div className="px-3 pb-2.5 pt-0.5 flex items-center justify-between gap-2">
            <div />

            {/* Right Controls: Model Selector, Reasoning Brain Icon, Send/Stop */}
            <div className="flex items-center gap-1.5 sm:gap-2 relative">
              <div className="relative">
                <button
                  type="button"
                  data-testid="study-model-selector-btn"
                  onClick={() => {
                    setIsReasoningPopoverOpen(false);
                    setIsModelPopoverOpen((prev) => !prev);
                  }}
                  className="h-8 px-2.5 rounded-full flex items-center gap-1 text-xs font-medium bg-black/[0.04] dark:bg-white/[0.05] text-muted dark:text-zinc-300 hover:bg-black/[0.08] dark:hover:bg-white/[0.08] hover:text-ink dark:hover:text-white transition-colors cursor-pointer"
                >
                  <span>{getModelDisplayName(selectedModel)}</span>
                  <ChevronDown className="w-3 h-3 opacity-60" />
                </button>
                <ModelSelectorPopover
                  isOpen={isModelPopoverOpen}
                  onClose={() => setIsModelPopoverOpen(false)}
                  selectedModel={selectedModel}
                  onSelectModel={onSelectModel}
                  align="right"
                  position="top"
                />
              </div>

              <div className="relative">
                <button
                  type="button"
                  data-testid="study-reasoning-btn"
                  onClick={() => {
                    setIsModelPopoverOpen(false);
                    setIsReasoningPopoverOpen((prev) => !prev);
                  }}
                  aria-label={`Configure reasoning (${getReasoningLabel(reasoningEffort)})`}
                  title={`Reasoning: ${getReasoningLabel(reasoningEffort)}`}
                  className={cn(
                    "w-8 h-8 rounded-full flex items-center justify-center transition-all cursor-pointer relative",
                    reasoningEffort !== "light" && reasoningEffort !== "off"
                      ? "bg-sky-500/15 dark:bg-sky-400/20 text-sky-600 dark:text-sky-300 ring-1 ring-sky-400/40 shadow-2xs"
                      : "bg-black/[0.04] dark:bg-white/[0.05] text-muted dark:text-zinc-500 hover:bg-black/[0.08] dark:hover:bg-white/[0.08]"
                  )}
                >
                  <Brain
                    className={cn(
                      "w-4 h-4 transition-transform",
                      reasoningEffort !== "light" && reasoningEffort !== "off"
                        ? "text-sky-600 dark:text-sky-400 scale-105"
                        : "text-muted dark:text-zinc-500"
                    )}
                  />
                  {reasoningEffort !== "light" && reasoningEffort !== "off" && (
                    <span className="absolute -top-0.5 -right-0.5 w-2 h-2 rounded-full bg-sky-500 dark:bg-sky-400 ring-2 ring-white dark:ring-[#212120]" />
                  )}
                  <span className="sr-only">{getReasoningLabel(reasoningEffort)}</span>
                </button>
                <ReasoningPopover
                  isOpen={isReasoningPopoverOpen}
                  onClose={() => setIsReasoningPopoverOpen(false)}
                  align="right"
                  position="top"
                  value={reasoningEffort}
                  onChange={onChangeReasoningEffort}
                  selectedModel={selectedModel}
                  onSelectModel={onSelectModel}
                />
              </div>

              {/* Send / Stop CTA */}
              {isStreaming ? (
                <button
                  type="button"
                  onClick={onStopStreaming}
                  aria-label="Stop generating"
                  className="w-8 h-8 rounded-full inline-flex items-center justify-center bg-ink dark:bg-white text-white dark:text-black cursor-pointer transition-colors"
                >
                  <Square className="w-3.5 h-3.5 fill-current" />
                </button>
              ) : (
                <button
                  type="submit"
                  aria-label="Send message"
                  disabled={!composerText.trim()}
                  className={cn(
                    "w-8 h-8 rounded-full inline-flex items-center justify-center transition-all duration-200",
                    composerText.trim()
                      ? "bg-ink dark:bg-white text-white dark:text-black shadow-sm hover:scale-105 active:scale-95 cursor-pointer"
                      : "bg-black/10 dark:bg-white/10 text-muted/40 dark:text-zinc-600 cursor-not-allowed"
                  )}
                >
                  <ArrowUp className="w-4 h-4 stroke-[2.5]" />
                </button>
              )}
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
