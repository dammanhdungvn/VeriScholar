import { cn } from "@/lib/utils";

export interface FollowUpSuggestionsBarProps {
  suggestions?: string[] | null;
  onSelectSuggestion: (suggestion: string) => void;
  className?: string;
}

/**
 * Renders compact fill-only follow-up suggestion pills below the latest assistant message.
 * Clicking a chip populates and focuses the composer input without auto-sending.
 */
export function FollowUpSuggestionsBar({
  suggestions,
  onSelectSuggestion,
  className,
}: FollowUpSuggestionsBarProps) {
  const validSuggestions = (suggestions ?? [])
    .map((item) => (typeof item === "string" ? item.trim() : ""))
    .filter((item) => item.length > 0);

  if (validSuggestions.length === 0) {
    return null;
  }

  return (
    <div
      data-testid="followup-suggestions-bar"
      aria-label="Follow-up suggestions"
      className={cn("flex flex-wrap items-center gap-1.5 pt-1.5", className)}
    >
      {validSuggestions.map((suggestion, idx) => (
        <button
          key={`${idx}-${suggestion}`}
          type="button"
          data-testid={`followup-chip-${idx}`}
          onClick={() => onSelectSuggestion(suggestion)}
          className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-sans border border-[#e5dfd4] dark:border-[#38342e] bg-white/90 dark:bg-[#22211e] text-ink-muted dark:text-zinc-300 hover:text-ink dark:hover:text-zinc-100 hover:border-coral-500/50 hover:bg-[#f6f2ea] dark:hover:bg-[#2b2722] transition-all cursor-pointer shadow-2xs text-left active:scale-95 select-none"
        >
          <span aria-hidden="true" className="text-coral-600 dark:text-coral-400 shrink-0">
            ↳
          </span>
          <span>{suggestion}</span>
        </button>
      ))}
    </div>
  );
}
