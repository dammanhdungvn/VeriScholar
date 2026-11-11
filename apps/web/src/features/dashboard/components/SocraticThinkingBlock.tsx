import { useState, useEffect, useRef } from "react";
import { Brain, Loader2, ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";
import type { ChatMessage } from "@/types/dashboard";

export interface SocraticThinkingBlockProps {
  message: ChatMessage;
}

function renderReasoningTrace(thought: string) {
  const lines = thought.split("\n").filter((l) => l.trim().length > 0);
  const isMultiStep = lines.some((l) => /^[•\-*]?\s*\[Bước\s*\d+/i.test(l.trim()));

  if (!isMultiStep) {
    return <span className="whitespace-pre-wrap">{thought}</span>;
  }

  return (
    <div className="space-y-2 not-italic">
      {lines.map((line, idx) => {
        const trimmed = line.trim();
        const stepMatch = trimmed.match(/^[•\-*]?\s*\[(Bước\s*\d+[^\]]*)\]:\s*(.*)$/i);
        if (stepMatch) {
          const stepTitle = stepMatch[1];
          let body = stepMatch[2];

          // Parse optional badges: (Model: ..., Reasoning: ...)
          const modelBadgeMatch = body.match(
            /\((?:Model:\s*([^,)]+))?(?:,\s*)?(?:Reasoning:\s*([^)]+))?\)\.?$/i
          );
          let modelName: string | null = null;
          let reasoningEffort: string | null = null;
          if (modelBadgeMatch) {
            modelName = modelBadgeMatch[1]?.trim() || null;
            reasoningEffort = modelBadgeMatch[2]?.trim() || null;
            body = body.slice(0, modelBadgeMatch.index).trim();
          }

          return (
            <div key={idx} className="space-y-0.5">
              <div className="flex items-center gap-2 flex-wrap">
                <span className="font-semibold text-zinc-700 dark:text-zinc-300">
                  [{stepTitle}]
                </span>
                {(modelName || reasoningEffort) && (
                  <span className="inline-flex items-center gap-1.5 text-3xs font-mono">
                    {modelName && (
                      <span className="px-1.5 py-0.5 rounded bg-zinc-200/60 dark:bg-zinc-800 text-zinc-600 dark:text-zinc-300 font-medium">
                        {modelName}
                      </span>
                    )}
                    {reasoningEffort && (
                      <span className="px-1.5 py-0.5 rounded bg-coral-100/60 dark:bg-coral-950/40 text-coral-600 dark:text-coral-400 font-medium">
                        effort: {reasoningEffort}
                      </span>
                    )}
                  </span>
                )}
              </div>
              <p className="text-zinc-600 dark:text-zinc-400 leading-relaxed font-sans">
                {body}
              </p>
            </div>
          );
        }

        return (
          <p key={idx} className="text-zinc-600 dark:text-zinc-400 leading-relaxed font-sans">
            {line}
          </p>
        );
      })}
    </div>
  );
}

/**
 * SocraticThinkingBlock:
 * Minimalist AI reasoning presentation modeled after leading AI research platforms
 * (Claude, DeepSeek, ChatGPT).
 * - During streaming: displays a subtle live stopwatch ("Thought for Xs") and optional
 *   streaming thought monologue.
 * - When finished: automatically collapses into a clean, single-line header ("Thought for Xs").
 * - When expanded: reveals the pure internal thought monologue with a soft left accent border.
 */
export function SocraticThinkingBlock({ message }: SocraticThinkingBlockProps) {
  const isStreaming = Boolean(message.is_streaming);
  const [isExpanded, setIsExpanded] = useState(false);

  const [seconds, setSeconds] = useState(() => {
    if (typeof message.thought_duration_seconds === "number") {
      return message.thought_duration_seconds;
    }
    if (message.created_at) {
      const diff = Math.floor(
        (Date.now() - new Date(message.created_at).getTime()) / 1000
      );
      return Math.max(1, diff);
    }
    return 1;
  });

  // Track elapsed seconds live while streaming
  useEffect(() => {
    if (!isStreaming) return;
    const timer = setInterval(() => {
      setSeconds((prev) => prev + 1);
    }, 1000);
    return () => clearInterval(timer);
  }, [isStreaming]);

  // When streaming transitions to false, auto-collapse into single-line header
  const prevStreamingRef = useRef(isStreaming);
  useEffect(() => {
    if (prevStreamingRef.current && !isStreaming) {
      setIsExpanded(false);
    }
    prevStreamingRef.current = isStreaming;
  }, [isStreaming]);

  // If message has no thought and is not streaming, do not render
  if (!message.thought && !isStreaming) {
    return null;
  }

  const duration =
    typeof message.thought_duration_seconds === "number"
      ? message.thought_duration_seconds
      : seconds;

  // Active state during streaming
  if (isStreaming) {
    return (
      <div
        data-testid="socratic-thinking-block"
        className="my-1.5 text-xs space-y-1.5"
      >
        {/* Working status indicator with live timer */}
        <div
          data-testid="socratic-working-status"
          className="flex items-center gap-2 text-coral-600 dark:text-coral-400 font-medium select-none"
        >
          <Loader2 className="w-3.5 h-3.5 animate-spin text-coral-500" />
          <span className="font-mono text-xs">{`Thought for ${seconds}s`}</span>
        </div>

        {/* Streaming Thought Text if available */}
        {message.thought && (
          <div
            data-testid="socratic-thought-content"
            className="border-l-2 border-stone-200 dark:border-stone-800 pl-3.5 my-2 text-xs text-zinc-600 dark:text-zinc-400 font-sans leading-relaxed whitespace-pre-wrap"
          >
            {renderReasoningTrace(message.thought)}
          </div>
        )}
      </div>
    );
  }

  // Finished state: single-line collapsible header
  return (
    <div
      data-testid="socratic-thinking-block"
      className="my-1.5 text-xs"
    >
      <button
        type="button"
        onClick={() => setIsExpanded((prev) => !prev)}
        data-testid="socratic-thinking-header"
        aria-expanded={isExpanded}
        aria-controls={`socratic-thought-${message.id}`}
        className="group inline-flex items-center gap-1.5 text-xs text-zinc-500 hover:text-zinc-800 dark:text-zinc-400 dark:hover:text-zinc-200 transition-colors select-none py-1 px-1.5 -ml-1.5 rounded cursor-pointer focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-zinc-400"
      >
        <Brain className="w-3.5 h-3.5 text-coral-500/80 group-hover:text-coral-600 transition-colors shrink-0" />
        <span className="font-mono text-xs">{`Thought for ${duration}s`}</span>
        <ChevronDown
          className={cn(
            "w-3.5 h-3.5 text-zinc-400 transition-transform duration-200 shrink-0",
            isExpanded && "rotate-180"
          )}
        />
      </button>

      {/* Expanded Thought Monologue */}
      {isExpanded && message.thought && (
        <div
          id={`socratic-thought-${message.id}`}
          data-testid="socratic-thought-content"
          className="border-l-2 border-stone-200 dark:border-stone-800 pl-3.5 my-2 text-xs text-zinc-600 dark:text-zinc-400 font-sans leading-relaxed whitespace-pre-wrap"
        >
          {renderReasoningTrace(message.thought)}
        </div>
      )}
    </div>
  );
}
