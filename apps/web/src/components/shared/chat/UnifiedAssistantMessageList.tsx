import React, { useRef, useEffect, useState } from "react";
import { Sparkles, User, Copy, Check, Wrench, Loader2 } from "lucide-react";
import { AcademicMarkdownRenderer } from "@/components/shared/AcademicMarkdownRenderer";
import { TypingWaveIndicator } from "@/components/shared/TypingWaveIndicator";
import { ThinkingBlock } from "./ThinkingBlock";
import { ExecutionTimeline, type TimelineEventItem } from "./ExecutionTimeline";
import type { CitationBadgeData } from "@/types/dashboard";
import {
  UnifiedAssistantEmptyState,
  type UnifiedAssistantEmptyStateProps,
} from "./UnifiedAssistantEmptyState";
import { cn } from "@/lib/utils";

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
  className,
  scrollRef,
}: UnifiedAssistantMessageListProps) {
  const localContainerRef = useRef<HTMLDivElement>(null);
  const containerRef = scrollRef || localContainerRef;
  const [copiedMsgId, setCopiedMsgId] = useState<string | null>(null);

  useEffect(() => {
    if (containerRef.current) {
      containerRef.current.scrollTop = containerRef.current.scrollHeight;
    }
  }, [messages, isGenerating, containerRef]);

  const handleCopy = (msgId: string, text: string) => {
    if (navigator?.clipboard?.writeText) {
      navigator.clipboard.writeText(text).catch(() => {});
    }
    setCopiedMsgId(msgId);
    onCopyMessage?.(text, msgId);
    setTimeout(() => setCopiedMsgId(null), 2000);
  };

  return (
    <div
      ref={containerRef}
      className={cn(
        "flex-1 overflow-y-auto px-4 sm:px-6 py-6 space-y-6 max-w-4xl w-full mx-auto scrollbar-none",
        className
      )}
    >
      {messages.length === 0 && emptyStateProps && (
        <UnifiedAssistantEmptyState {...emptyStateProps} />
      )}

      {messages.map((message) => {
        const isUser = message.role === "user";
        const isStreaming = Boolean(message.isStreaming || message.is_streaming);

        if (isUser) {
          return (
            <div key={message.id} className="flex justify-end">
              <div
                data-testid={`user-bubble-${message.id}`}
                className="max-w-2xl px-4 sm:px-5 py-3 rounded-2xl rounded-tr-xs bg-white dark:bg-[#252320] border border-[#e8e4dc] dark:border-[#38342c] text-ink dark:text-zinc-100 text-xs sm:text-sm font-anthropic-sans shadow-xs select-text"
              >
                <div className="flex items-center gap-1.5 text-3xs font-sans text-muted dark:text-zinc-400 mb-1.5">
                  {userAvatar || <User className="w-3 h-3 text-coral-600 dark:text-coral-400" />}
                  <span className="font-medium">{userName}</span>
                </div>
                <div className="leading-relaxed whitespace-pre-wrap">{message.content}</div>
              </div>
            </div>
          );
        }

        return (
          <div key={message.id} className="flex gap-3.5 max-w-3xl">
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
              {(() => {
                const timelineItems = message.timelineEvents ?? message.timeline_events;
                const hasTimelineItems = Boolean(timelineItems && timelineItems.length > 0);
                const hasAnswer = Boolean(message.content && message.content.length > 0);
                const effectiveWorkedSeconds = message.workedSeconds ?? message.worked_seconds;

                return (
                  <>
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
                  </>
                );
              })()}

              {/* ReAct Tool Call Badges */}
              {message.toolCalls && message.toolCalls.length > 0 && (
                <div className="flex flex-wrap gap-1.5" data-testid="react-tool-calls">
                  {message.toolCalls.map((tool, tIdx) => (
                    <span
                      key={tool.id || tIdx}
                      data-testid="react-tool-pill"
                      className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-3xs font-mono bg-[#ede8df] dark:bg-[#252320] border border-[#ded8cd] dark:border-[#38342c] text-ink dark:text-zinc-300"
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
                <div className="flex items-center gap-1.5 pt-1 text-muted dark:text-zinc-500 text-xs">
                  <button
                    type="button"
                    data-testid={`copy-msg-btn-${message.id}`}
                    onClick={() => handleCopy(message.id, message.content)}
                    title="Sao chép câu trả lời"
                    className="p-1.5 rounded-lg hover:bg-white dark:hover:bg-[#252320] border border-transparent hover:border-[#e5dfd4] dark:hover:border-[#38332c] hover:text-ink dark:hover:text-zinc-200 transition-all cursor-pointer"
                  >
                    {copiedMsgId === message.id ? (
                      <Check className="w-3.5 h-3.5 text-emerald-500" />
                    ) : (
                      <Copy className="w-3.5 h-3.5" />
                    )}
                  </button>
                </div>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
