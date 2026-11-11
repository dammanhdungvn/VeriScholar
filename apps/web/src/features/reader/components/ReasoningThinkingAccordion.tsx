import { useState } from "react";
import { ChevronDown, Sparkles } from "lucide-react";
import { cn } from "@/lib/utils";

export interface ReasoningThinkingAccordionProps {
  thoughtContent?: string;
  isStreaming?: boolean;
  defaultExpanded?: boolean;
  className?: string;
}

/**
 * Scholarly Chain-of-Thought Reasoning Accordion:
 * Displays active thinking state with shimmer animation during streaming inference,
 * and collapses into a "Thinking Finished" accordion once reasoning concludes.
 */
export function ReasoningThinkingAccordion({
  thoughtContent = "",
  isStreaming = false,
  defaultExpanded = false,
  className,
}: ReasoningThinkingAccordionProps) {
  const [isOpen, setIsOpen] = useState(defaultExpanded);

  // If there is no thought content and not streaming, do not render
  if (!thoughtContent && !isStreaming) {
    return null;
  }

  const toggleOpen = () => {
    setIsOpen((prev) => !prev);
  };

  return (
    <div
      data-testid="reasoning-thinking-accordion"
      className={cn("my-2 text-xs", className)}
    >
      <button
        type="button"
        onClick={toggleOpen}
        aria-expanded={isOpen}
        aria-controls="reasoning-thought-content"
        className="group inline-flex items-center gap-1.5 text-xs text-zinc-500 hover:text-zinc-800 dark:text-zinc-400 dark:hover:text-zinc-200 transition-colors select-none py-1 px-1.5 -ml-1.5 rounded cursor-pointer focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-zinc-400"
      >
        {isStreaming ? (
          <div className="flex items-center gap-1.5 text-amber-600 dark:text-amber-400 font-medium">
            <Sparkles className="w-3.5 h-3.5 animate-spin text-amber-500 shrink-0" style={{ animationDuration: "3s" }} />
            <span className="font-medium tracking-tight animate-pulse font-mono text-xs">
              Thinking...
            </span>
          </div>
        ) : (
          <div className="flex items-center gap-1.5">
            <span className="flex items-center justify-center w-3.5 h-3.5 rounded-full bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 text-[10px] font-bold shrink-0">
              ✓
            </span>
            <span className="font-medium tracking-tight text-zinc-600 dark:text-zinc-300 font-mono text-xs">
              Thinking Finished
            </span>
          </div>
        )}

        <ChevronDown
          className={cn(
            "w-3.5 h-3.5 text-zinc-400 transition-transform duration-200 shrink-0",
            isOpen && "rotate-180"
          )}
        />
      </button>

      {/* Collapsible Chain-of-Thought Content */}
      {isOpen && (
        <div
          id="reasoning-thought-content"
          data-testid="reasoning-thought-content"
          className="border-l-2 border-stone-200 dark:border-stone-800 pl-3.5 my-2 text-xs text-zinc-600 dark:text-zinc-400 font-sans leading-relaxed whitespace-pre-wrap"
        >
          {thoughtContent}
        </div>
      )}
    </div>
  );
}
