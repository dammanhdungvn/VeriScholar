import { useState, useEffect } from "react";
import type { ChatMessage } from "@/types/dashboard";
import { ThinkingBlock } from "@/components/shared/chat";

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
 * Minimalist AI reasoning presentation wrapping shared `<ThinkingBlock />`.
 * Preserves legacy message contract and multi-step reasoning trace formatting.
 */
export function SocraticThinkingBlock({ message }: SocraticThinkingBlockProps) {
  const isStreaming = Boolean(message.is_streaming);
  const hasAnswerStarted = Boolean(message.content && message.content.length > 0);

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

  // If message has no thought and is not streaming, do not render
  if (!message.thought && !isStreaming) {
    return null;
  }

  const duration =
    typeof message.thought_duration_seconds === "number"
      ? message.thought_duration_seconds
      : seconds;

  return (
    <ThinkingBlock
      thought={message.thought || ""}
      isStreaming={isStreaming}
      hasAnswerStarted={hasAnswerStarted}
      durationSeconds={duration}
      testId="socratic-thinking-block"
      buttonTestId="socratic-thinking-header"
      contentTestId="socratic-thought-content"
      workingStatusTestId="socratic-working-status"
    >
      {renderReasoningTrace(message.thought || "")}
    </ThinkingBlock>
  );
}
