import React, { useState, useEffect } from "react";
import { Brain, Loader2, ChevronDown, Copy, Check } from "lucide-react";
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
 * Minimalist, unified AI reasoning trace presentation modeled after leading AI research
 * platforms (Claude, Antigravity, DeepSeek).
 *
 * - Expanded automatically with left vertical rail while actively thinking
 *   (isThinkingActive || (isStreaming && !hasAnswerStarted)).
 * - Renders Markdown + KaTeX math inside the rail.
 * - Automatically collapses into a compact single-line pill button ("Thought for Xs")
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

  const autoExpanded =
    isThinking ||
    (isStreaming ? Boolean(defaultExpanded && !hasAnswerStarted) : Boolean(defaultExpanded));

  const isExpanded = userExpanded !== null ? userExpanded : autoExpanded;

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

  const [isCopied, setIsCopied] = useState(false);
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
          className={cn(
            "group inline-flex items-center gap-1.5 text-xs text-zinc-500 hover:text-zinc-800 dark:text-zinc-400 dark:hover:text-zinc-200 transition-colors select-none py-1 px-2 -ml-1 rounded-md cursor-pointer focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-zinc-400",
            "bg-[#f4efe6]/60 dark:bg-[#211f1c]/60 border border-[#e5dfd4] dark:border-[#332f28] hover:border-zinc-300 dark:hover:border-zinc-700"
          )}
        >
          {isThinking && workingStatusTestId ? (
            <span
              data-testid={workingStatusTestId}
              className="inline-flex items-center gap-1.5"
            >
              <Loader2 className="w-3.5 h-3.5 animate-spin text-coral-500 shrink-0" />
              <span className="font-mono text-xs">{pillLabel}</span>
            </span>
          ) : (
            <>
              {isThinking ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin text-coral-500 shrink-0" />
              ) : (
                <Brain className="w-3.5 h-3.5 text-coral-500/80 group-hover:text-coral-600 transition-colors shrink-0" />
              )}
              <span className="font-mono text-xs">{pillLabel}</span>
            </>
          )}
          <ChevronDown
            className={cn(
              "w-3.5 h-3.5 text-zinc-400 transition-transform duration-200 shrink-0",
              isExpanded && "rotate-180"
            )}
          />
        </button>

        {Boolean(thought) && isExpanded && (
          <button
            type="button"
            data-testid="copy-thinking-btn"
            onClick={handleCopy}
            title="Copy thought process"
            className="p-1 text-zinc-400 hover:text-zinc-700 dark:hover:text-zinc-200 hover:bg-[#f4efe6] dark:hover:bg-[#211f1c] rounded transition-colors cursor-pointer"
          >
            {isCopied ? (
              <Check className="w-3.5 h-3.5 text-emerald-500" />
            ) : (
              <Copy className="w-3.5 h-3.5" />
            )}
          </button>
        )}
      </div>

      {isExpanded && (
        <div
          data-testid={contentTestId || (testId ? `${testId}-content` : "reasoning-content")}
          className="border-l-2 border-stone-200 dark:border-stone-800 pl-3.5 my-2 text-xs text-zinc-600 dark:text-zinc-400 font-sans leading-relaxed select-text"
        >
          {children ?? (
            <AcademicMarkdownRenderer content={thought} isStreaming={isThinking} />
          )}
        </div>
      )}
    </div>
  );
}
