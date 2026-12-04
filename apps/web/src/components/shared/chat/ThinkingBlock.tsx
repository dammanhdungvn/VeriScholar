import React, { useState, useEffect, useRef } from "react";
import { Loader2, ChevronRight, Copy, Check } from "lucide-react";
import { cn } from "@/lib/utils";
import { AcademicMarkdownRenderer } from "@/components/shared/AcademicMarkdownRenderer";

export interface ThinkingBlockProps {
  thought: string;
  isStreaming?: boolean;
  isThinkingActive?: boolean;
  hasAnswerStarted?: boolean;
  durationSeconds?: number;
  defaultExpanded?: boolean;
  testId?: string;
  buttonTestId?: string;
  contentTestId?: string;
  workingStatusTestId?: string;
  className?: string;
  title?: string;
  children?: React.ReactNode;
}

/**
 * ThinkingBlock:
 * Minimalist, borderless inline AI reasoning trace presentation modeled after
 * Antigravity / Claude.
 *
 * - Expanded automatically with thin left vertical hairline guide while actively thinking.
 * - Renders Markdown + KaTeX math inside the rail.
 * - Automatically collapses into a clean single-line inline toggle ("Thought for Xs")
 *   as soon as hasAnswerStarted becomes true or streaming ends.
 * - Respects explicit user click toggle and prevents subsequent stream updates from
 *   overriding user choice.
 */
export function ThinkingBlock({
  thought,
  isStreaming = false,
  isThinkingActive,
  hasAnswerStarted = false,
  durationSeconds,
  defaultExpanded,
  testId,
  buttonTestId,
  contentTestId,
  workingStatusTestId,
  className,
  title,
  children,
}: ThinkingBlockProps) {
  const isThinking = Boolean(
    isThinkingActive ?? (isStreaming && !hasAnswerStarted)
  );

  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  useEffect(() => {
    if (!isThinking) return;
    const timer = setInterval(() => {
      setElapsedSeconds((prev) => prev + 1);
    }, 1000);
    return () => clearInterval(timer);
  }, [isThinking]);

  // userExpanded is null until user manually clicks toggle
  const [userExpanded, setUserExpanded] = useState<boolean | null>(null);
  const [isCopied, setIsCopied] = useState(false);
  const contentScrollRef = useRef<HTMLDivElement | null>(null);

  const autoExpanded =
    isThinking ||
    (isStreaming ? Boolean(defaultExpanded && !hasAnswerStarted) : Boolean(defaultExpanded));

  const isExpanded = userExpanded !== null ? userExpanded : autoExpanded;

  // Auto-scroll reasoning rail as new real-time thought tokens stream in
  useEffect(() => {
    if (!isThinking || !isExpanded) return;
    const el = contentScrollRef.current;
    if (el) {
      el.scrollTop = el.scrollHeight;
    }
  }, [thought, isThinking, isExpanded]);

  const handleToggle = () => {
    setUserExpanded(!isExpanded);
  };

  // If there is no thought and not actively thinking, don't render anything
  if (!thought && !isThinking) {
    return null;
  }

  const effectiveDuration =
    typeof durationSeconds === "number"
      ? durationSeconds
      : elapsedSeconds > 0
      ? elapsedSeconds
      : undefined;

  const pillLabel =
    title ||
    (typeof effectiveDuration === "number" && effectiveDuration > 0
      ? `Thought for ${effectiveDuration}s`
      : isThinking
      ? "Thinking..."
      : "Thought process");

  const handleCopy = (e: React.MouseEvent) => {
    e.stopPropagation();
    if (!thought) return;
    if (navigator?.clipboard?.writeText) {
      navigator.clipboard.writeText(thought).catch(() => {});
    }
    setIsCopied(true);
    setTimeout(() => setIsCopied(false), 2000);
  };

  return (
    <div
      data-testid={testId || "reasoning-accordion"}
      className={cn("my-1.5 text-xs", className)}
    >
      <div className="flex items-center gap-1.5">
        <button
          type="button"
          onClick={handleToggle}
          data-testid={buttonTestId || (testId ? `${testId}-header` : "reasoning-toggle")}
          aria-expanded={isExpanded}
          className="group inline-flex items-center gap-1 text-xs font-sans text-zinc-500 hover:text-zinc-800 dark:text-zinc-400 dark:hover:text-zinc-200 transition-colors select-none py-0.5 rounded cursor-pointer focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-zinc-400"
        >
          {isThinking && workingStatusTestId ? (
            <span
              data-testid={workingStatusTestId}
              className="inline-flex items-center gap-1.5"
            >
              <Loader2 className="w-3 h-3 animate-spin text-coral-500 shrink-0" />
              <span>{pillLabel}</span>
            </span>
          ) : (
            <>
              {isThinking && (
                <Loader2 className="w-3 h-3 animate-spin text-coral-500 shrink-0" />
              )}
              <span>{pillLabel}</span>
            </>
          )}
          <ChevronRight
            className={cn(
              "w-3.5 h-3.5 text-zinc-400 transition-transform duration-200 shrink-0",
              isExpanded && "rotate-90"
            )}
          />
        </button>

        {Boolean(thought) && isExpanded && (
          <button
            type="button"
            data-testid="copy-thinking-btn"
            onClick={handleCopy}
            aria-label="Copy thought process"
            className="p-1 text-zinc-400 hover:text-zinc-700 dark:hover:text-zinc-200 hover:bg-black/[0.04] dark:hover:bg-white/[0.04] rounded transition-colors cursor-pointer"
          >
            {isCopied ? (
              <Check className="w-3 h-3 text-emerald-500" />
            ) : (
              <Copy className="w-3 h-3" />
            )}
          </button>
        )}
      </div>

      {isExpanded && (
        <div
          ref={contentScrollRef}
          data-testid={contentTestId || (testId ? `${testId}-content` : "reasoning-content")}
          className="border-l border-stone-200/80 dark:border-zinc-800 pl-3 my-1.5 max-h-64 overflow-y-auto scrollbar-thin text-xs text-zinc-600 dark:text-zinc-400 font-sans leading-relaxed select-text"
        >
          {children ? (
            children
          ) : thought.trim() ? (
            <AcademicMarkdownRenderer content={thought} isStreaming={isThinking} />
          ) : isThinking ? (
            <div className="flex items-center gap-2 py-0.5 text-zinc-500 dark:text-zinc-400">
              <span className="inline-block w-1.5 h-1.5 rounded-full bg-coral-500 animate-pulse shrink-0" />
              <span>Đang khởi tạo ngữ cảnh và phân tích yêu cầu...</span>
            </div>
          ) : null}
        </div>
      )}
    </div>
  );
}
