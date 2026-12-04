import React, { useRef, useEffect } from "react";
import { Sparkles, User, Wrench, Loader2 } from "lucide-react";
import { AcademicMarkdownRenderer } from "@/components/shared/AcademicMarkdownRenderer";
import { TypingWaveIndicator } from "@/components/shared/TypingWaveIndicator";
import { ThinkingBlock } from "./ThinkingBlock";
import { ExecutionTimeline, type TimelineEventItem } from "./ExecutionTimeline";
import { MessageActionBar } from "./MessageActionBar";
import { FollowUpSuggestionsBar } from "./FollowUpSuggestionsBar";
import {
  QuoteChipsBar,
  normalizeQuotesMetadata,
  type QueuedQuoteItem,
} from "./QuoteChipsBar";
import { AttachmentChipsBar } from "./AttachmentChipsBar";
import {
  normalizeAttachmentsMetadata,
  type UploadedAttachmentItem,
} from "@/features/attachments/api/attachmentsApi";
import type {
  FeedbackSummary,
  FeedbackTargetType,
} from "@/features/feedback/api/feedbackApi";
import type { CitationBadgeData } from "@/types/dashboard";
import {
  UnifiedAssistantEmptyState,
  type UnifiedAssistantEmptyStateProps,
} from "./UnifiedAssistantEmptyState";
import { cn } from "@/lib/utils";

export interface SourceAttributionItem {
  id: string;
  source_type: "library_graph" | "library_pdf" | "arxiv_live";
  title: string;
  authors?: string[] | null;
  year?: number | null;
  document_id?: string | null;
  node_id?: string | null;
  arxiv_id?: string | null;
  snippet?: string | null;
  score?: number | null;
  bibtex_key?: string | null;
  bibtex_entry?: string | null;
}

export interface UnifiedChatMessageToolCall {
  id?: string;
  name: string;
  args?: Record<string, unknown> | string;
  result?: unknown;
  status?: "running" | "done" | "error";
}

export interface UnifiedChatMessage {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  thought?: string;
  thought_duration_seconds?: number;
  durationSeconds?: number;
  isThinkingActive?: boolean;
  timelineEvents?: TimelineEventItem[];
  timeline_events?: TimelineEventItem[];
  workedSeconds?: number;
  worked_seconds?: number;
  toolCalls?: UnifiedChatMessageToolCall[];
  isStreaming?: boolean;
  is_streaming?: boolean;
  citations?: CitationBadgeData[];
  sourceAttributions?: SourceAttributionItem[];
  feedback?: FeedbackSummary | null;
  followUpSuggestions?: string[];
  follow_up_suggestions?: string[];
  quotes?: QueuedQuoteItem[];
  quotes_metadata?: QueuedQuoteItem[];
  attachments?: UploadedAttachmentItem[];
  attachments_metadata?: UploadedAttachmentItem[];
  created_at?: string | number;
}

export interface UnifiedAssistantMessageListProps {
  messages: UnifiedChatMessage[];
  isGenerating?: boolean;
  assistantName?: string;
  userName?: string;
  assistantAvatar?: React.ReactNode;
  userAvatar?: React.ReactNode;
  renderMessageExtras?: (message: UnifiedChatMessage) => React.ReactNode;
  emptyStateProps?: UnifiedAssistantEmptyStateProps;
  onWikilinkClick?: (slug: string) => void;
  onCitationClick?: (citation: CitationBadgeData | null | string, citId?: string) => void;
  onCopyMessage?: (text: string, msgId: string) => void;
  onOpenFile?: (filePath: string, line?: number) => void;
  onQuoteClick?: (quote: QueuedQuoteItem) => void;
  feedbackTargetType?: FeedbackTargetType;
  enableRetryOnDislike?: boolean;
  onFeedbackChange?: (messageId: string, feedback: FeedbackSummary | null) => void;
  onRetryWithFeedback?: (
    message: UnifiedChatMessage,
    category: string | null,
    details: string | null
  ) => void | Promise<void>;
  onSelectFollowUp?: (suggestion: string) => void;
  className?: string;
  scrollRef?: React.RefObject<HTMLDivElement | null>;
}

export function UnifiedAssistantMessageList({
  messages,
  isGenerating = false,
  assistantName = "Socratic",
  userName = "Học giả",
  assistantAvatar,
  userAvatar,
  renderMessageExtras,
  emptyStateProps,
  onWikilinkClick,
  onCitationClick,
  onCopyMessage,
  onOpenFile,
  onQuoteClick,
  feedbackTargetType,
  enableRetryOnDislike = true,
  onFeedbackChange,
  onRetryWithFeedback,
  onSelectFollowUp,
  className,
  scrollRef,
}: UnifiedAssistantMessageListProps) {
  const localContainerRef = useRef<HTMLDivElement>(null);
  const containerRef = scrollRef || localContainerRef;

  useEffect(() => {
    if (containerRef.current) {
      containerRef.current.scrollTop = containerRef.current.scrollHeight;
    }
  }, [messages, isGenerating, containerRef]);

  return (
    <div
      ref={containerRef}
      className={cn(
        "flex-1 overflow-y-auto px-3 sm:px-5 pt-5 pb-4 space-y-6 max-w-5xl w-full mx-auto scrollbar-none",
        className
      )}
    >
      {messages.length === 0 && emptyStateProps && (
        <UnifiedAssistantEmptyState {...emptyStateProps} />
      )}

      {messages.map((message, idx) => {
        const isUser = message.role === "user";
        const isStreaming = Boolean(message.isStreaming || message.is_streaming);
        const followUpSuggestions =
          message.followUpSuggestions ?? message.follow_up_suggestions;
        const isLatestNonStreamingAssistant =
          idx === messages.length - 1 && !isStreaming && !isGenerating;

        if (isUser) {
          const bubbleQuotes = normalizeQuotesMetadata(
            message.quotes ?? message.quotes_metadata
          );
          const bubbleAttachments = normalizeAttachmentsMetadata(
            message.attachments ?? message.attachments_metadata
          );
          return (
            <div key={message.id} className="flex justify-end">
              <div
                data-testid={`user-bubble-${message.id}`}
                className="max-w-[90%] sm:max-w-[85%] px-4 sm:px-5 py-3 rounded-2xl rounded-tr-xs bg-white dark:bg-[#252320] border border-[#e8e4dc] dark:border-[#38342c] text-ink dark:text-zinc-100 text-xs sm:text-sm font-anthropic-sans shadow-xs select-text"
              >
                <div className="flex items-center gap-1.5 text-3xs font-sans text-muted dark:text-zinc-400 mb-1.5">
                  {userAvatar || <User className="w-3 h-3 text-coral-600 dark:text-coral-400" />}
                  <span className="font-medium">{userName}</span>
                </div>
                {bubbleAttachments && bubbleAttachments.length > 0 && (
                  <AttachmentChipsBar
                    variant="bubble"
                    attachments={bubbleAttachments}
                    className="mb-2"
                  />
                )}
                {bubbleQuotes && bubbleQuotes.length > 0 && (
                  <QuoteChipsBar
                    quotes={bubbleQuotes}
                    variant="bubble"
                    onQuoteClick={onQuoteClick}
                    className="mb-2"
                  />
                )}
                <div className="leading-relaxed whitespace-pre-wrap">{message.content}</div>
              </div>
            </div>
          );
        }

        const timelineItems = message.timelineEvents ?? message.timeline_events;
        const hasTimelineItems = Boolean(timelineItems && timelineItems.length > 0);
        const hasAnswer = Boolean(message.content && message.content.length > 0);
        const effectiveWorkedSeconds = message.workedSeconds ?? message.worked_seconds;

        return (
          <div key={message.id} className="flex gap-2.5 sm:gap-3 w-full">
            {/* Assistant Avatar Emblem */}
            <div className="w-8 h-8 rounded-xl bg-coral-500/10 border border-coral-500/20 text-coral-600 dark:text-coral-400 flex items-center justify-center shrink-0 mt-1 shadow-2xs">
              {assistantAvatar || <Sparkles className="w-4 h-4" />}
            </div>

            {/* Assistant Body */}
            <div className="flex-1 space-y-3 min-w-0 select-text">
              <div className="text-3xs font-sans font-medium text-muted dark:text-zinc-500 flex items-center gap-2">
                <span className="font-semibold text-ink dark:text-zinc-300 font-anthropic-sans">
                  {assistantName}
                </span>
              </div>

              {/* Collapsible Reasoning / Thinking Tokens (Rendered ONCE per message) */}
              {(Boolean(message.thought) || Boolean(message.isThinkingActive)) && (
                <ThinkingBlock
                  thought={message.thought || ""}
                  isStreaming={isStreaming}
                  isThinkingActive={
                    message.isThinkingActive !== undefined
                      ? message.isThinkingActive
                      : isStreaming && !hasAnswer && !hasTimelineItems
                  }
                  hasAnswerStarted={hasAnswer || hasTimelineItems}
                  durationSeconds={message.thought_duration_seconds ?? message.durationSeconds}
                />
              )}

              {/* Antigravity-style Execution Timeline for Tool Steps */}
              {hasTimelineItems && (
                <ExecutionTimeline
                  timelineEvents={timelineItems}
                  isStreaming={isStreaming}
                  workedSeconds={effectiveWorkedSeconds}
                  onOpenFile={onOpenFile}
                />
              )}

              {/* ReAct Tool Call Badges (suppressed when structured ExecutionTimeline is present) */}
              {!hasTimelineItems && message.toolCalls && message.toolCalls.length > 0 && (
                <div className="flex flex-wrap gap-1.5" data-testid="react-tool-calls">
                  {message.toolCalls.map((tool, tIdx) => (
                    <span
                      key={tool.id || tIdx}
                      data-testid="react-tool-pill"
                      className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-3xs font-sans bg-[#ede8df] dark:bg-[#252320] border border-[#ded8cd] dark:border-[#38342c] text-ink dark:text-zinc-300"
                    >
                      <Wrench className="w-2.5 h-2.5 text-coral-600 dark:text-coral-400" />
                      <span>{tool.name}</span>
                      {tool.status === "running" && (
                        <Loader2 className="w-2.5 h-2.5 animate-spin text-coral-500" />
                      )}
                    </span>
                  ))}
                </div>
              )}

              {/* Pre-content Typing Wave Indicator */}
              {isStreaming && !message.content && !message.thought && (
                <div className="py-1">
                  <TypingWaveIndicator />
                </div>
              )}

              {/* Formatted Academic Markdown, KaTeX & Wikilinks */}
              {Boolean(message.content) && (
                <AcademicMarkdownRenderer
                  content={message.content}
                  isStreaming={isStreaming}
                  citations={message.citations}
                  onCitationClick={onCitationClick}
                  onWikilinkClick={onWikilinkClick}
                />
              )}

              {/* Custom Extra Slots (e.g. Graph Spotlight badges, ArXiv cards, BibTeX alerts) */}
              {renderMessageExtras?.(message)}

              {/* Action Toolbar */}
              {!isStreaming && Boolean(message.content) && (
                <MessageActionBar
                  messageId={message.id}
                  content={message.content}
                  targetType={feedbackTargetType}
                  initialFeedback={message.feedback ?? null}
                  enableRetryOnDislike={enableRetryOnDislike}
                  onCopyMessage={onCopyMessage}
                  onFeedbackChange={onFeedbackChange}
                  onRetryWithFeedback={
                    onRetryWithFeedback
                      ? (category, details) =>
                          onRetryWithFeedback(message, category, details)
                      : undefined
                  }
                />
              )}

              {/* Follow-up Suggestions (fill-only chips on latest non-streaming assistant message) */}
              {onSelectFollowUp &&
                isLatestNonStreamingAssistant &&
                followUpSuggestions &&
                followUpSuggestions.length > 0 && (
                  <FollowUpSuggestionsBar
                    suggestions={followUpSuggestions}
                    onSelectSuggestion={onSelectFollowUp}
                  />
                )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
