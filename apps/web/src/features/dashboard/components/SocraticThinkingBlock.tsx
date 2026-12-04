import { useState, useEffect } from "react";
import type { ChatMessage } from "@/types/dashboard";
import { ThinkingBlock } from "@/components/shared/chat";
import { AcademicMarkdownRenderer } from "@/components/shared/AcademicMarkdownRenderer";

export interface SocraticThinkingBlockProps {
  message: ChatMessage;
}

const STEP_LINE_RE = /^[•\-*]?\s*\[((?:Bước\s*\d+|Tra cứu bổ sung|Đọc mục lục|Đọc trực quan)[^\]]*)\]:\s*(.*)$/i;

function renderReasoningTrace(thought: string, isThinking: boolean) {
  const trimmedAll = thought.trim();
  if (!trimmedAll) {
    if (!isThinking) return null;
    return (
      <div className="flex items-center gap-2 py-0.5 text-zinc-500 dark:text-zinc-400">
        <span className="inline-block w-1.5 h-1.5 rounded-full bg-coral-500 animate-pulse shrink-0" />
        <span>Đang phân tích câu hỏi và truy xuất tài liệu...</span>
      </div>
    );
  }

  const lines = thought.split("\n");
  const hasSteps = lines.some((l) => STEP_LINE_RE.test(l.trim()));

  if (!hasSteps) {
    return <AcademicMarkdownRenderer content={thought} isStreaming={isThinking} />;
  }

  // Group into alternating step cards and markdown prose blocks (for live GPT-6 reasoning summaries)
  type Block =
    | { kind: "step"; title: string; body: string; modelName: string | null; reasoningEffort: string | null }
    | { kind: "markdown"; text: string };
  const blocks: Block[] = [];
  let proseBuf: string[] = [];

  const flushProse = () => {
    const joined = proseBuf.join("\n").trim();
    if (joined) {
      blocks.push({ kind: "markdown", text: joined });
    }
    proseBuf = [];
  };

  for (const rawLine of lines) {
    const trimmed = rawLine.trim();
    const stepMatch = trimmed.match(STEP_LINE_RE);
    if (stepMatch) {
      flushProse();
      const stepTitle = stepMatch[1];
      let body = stepMatch[2];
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
      blocks.push({ kind: "step", title: stepTitle, body, modelName, reasoningEffort });
    } else {
      proseBuf.push(rawLine);
    }
  }
  flushProse();

  return (
    <div className="space-y-2 not-italic">
      {blocks.map((block, idx) => {
        const isLastBlock = idx === blocks.length - 1;
        if (block.kind === "step") {
          return (
            <div key={idx} className="space-y-0.5">
              <div className="flex items-center gap-2 flex-wrap">
                {isThinking && isLastBlock && (
                  <span className="inline-block w-1.5 h-1.5 rounded-full bg-coral-500 animate-pulse shrink-0" />
                )}
                <span className="font-semibold text-zinc-700 dark:text-zinc-300">
                  [{block.title}]
                </span>
                {(block.modelName || block.reasoningEffort) && (
                  <span className="inline-flex items-center gap-1.5 text-3xs font-sans">
                    {block.modelName && (
                      <span className="px-1.5 py-0.5 rounded bg-zinc-200/60 dark:bg-zinc-800 text-zinc-600 dark:text-zinc-300 font-medium">
                        {block.modelName}
                      </span>
                    )}
                    {block.reasoningEffort && (
                      <span className="px-1.5 py-0.5 rounded bg-coral-100/60 dark:bg-coral-950/40 text-coral-600 dark:text-coral-400 font-medium">
                        effort: {block.reasoningEffort}
                      </span>
                    )}
                  </span>
                )}
              </div>
              <p className="text-zinc-600 dark:text-zinc-400 leading-relaxed font-sans">
                {block.body}
              </p>
            </div>
          );
        }

        return (
          <div key={idx} className="pt-1 border-t border-stone-200/60 dark:border-zinc-800/80">
            <AcademicMarkdownRenderer
              content={block.text}
              isStreaming={isThinking && isLastBlock}
              className="text-xs text-zinc-600 dark:text-zinc-400"
            />
          </div>
        );
      })}
    </div>
  );
}

/**
 * SocraticThinkingBlock:
 * Minimalist AI reasoning presentation wrapping shared `<ThinkingBlock />`.
 * Preserves legacy message contract and multi-step + live Markdown reasoning trace formatting.
 */
export function SocraticThinkingBlock({ message }: SocraticThinkingBlockProps) {
  const isStreaming = Boolean(message.is_streaming);
  const hasAnswerStarted = Boolean(message.content && message.content.length > 0);
  const isThinking = isStreaming && !hasAnswerStarted;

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
      {renderReasoningTrace(message.thought || "", isThinking)}
    </ThinkingBlock>
  );
}
