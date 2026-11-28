import { useEffect, useRef } from "react";
import {
  Sparkles,
  BookOpen,
  Table2,
  Sigma,
  HelpCircle,
  Compass,
  X,
} from "lucide-react";
import type {
  SynthesisConfigRequest,
  SynthesisDepth,
  SynthesisFormatType,
  SynthesisLanguage,
} from "@/types/study";
import { cn } from "@/lib/utils";

export interface SynthesizeOptionsPopoverProps {
  isOpen: boolean;
  onClose: () => void;
  selectedCount: number;
  selectedPaperCount: number;
  config: SynthesisConfigRequest;
  onChangeConfig: (next: SynthesisConfigRequest) => void;
  onRunSynthesis: (config: SynthesisConfigRequest) => void;
  isStreaming?: boolean;
}

export interface SynthesisFormatOption {
  id: SynthesisFormatType;
  label: string;
  description: string;
  icon: typeof BookOpen;
}

export const SYNTHESIS_FORMAT_OPTIONS: SynthesisFormatOption[] = [
  {
    id: "80_20_guide",
    label: "80/20 Study Guide",
    description: "Pareto-distilled core principles, intuitions, and must-know takeaways.",
    icon: BookOpen,
  },
  {
    id: "literature_matrix",
    label: "Literature Review Matrix",
    description: "Comparative table of methods, baselines, metrics, and trade-offs.",
    icon: Table2,
  },
  {
    id: "math_breakdown",
    label: "Math & Algorithm Breakdown",
    description: "Step-by-step derivations, notation glossary, and complexity proofs.",
    icon: Sigma,
  },
  {
    id: "active_recall",
    label: "Active Recall & Defense Q&A",
    description: "Socratic thesis-defense questions, flashcards, and self-test probes.",
    icon: HelpCircle,
  },
  {
    id: "research_gaps",
    label: "Research Gaps & Open Questions",
    description: "Unresolved limitations, contradictions, and future research directions.",
    icon: Compass,
  },
];

export const SYNTHESIS_DEPTH_OPTIONS: Array<{
  id: SynthesisDepth;
  label: string;
}> = [
  { id: "concise", label: "Executive Concise" },
  { id: "balanced", label: "Balanced Academic" },
  { id: "deep_technical", label: "Deep Technical" },
];

export const SYNTHESIS_LANGUAGE_OPTIONS: Array<{
  id: SynthesisLanguage;
  label: string;
}> = [
  { id: "auto", label: "Auto" },
  { id: "en", label: "English" },
  { id: "vi", label: "Vietnamese" },
];

export function SynthesizeOptionsPopover({
  isOpen,
  onClose,
  selectedCount,
  selectedPaperCount,
  config,
  onChangeConfig,
  onRunSynthesis,
  isStreaming = false,
}: SynthesizeOptionsPopoverProps) {
  const popoverRef = useRef<HTMLDivElement | null>(null);

  const activeFormat: SynthesisFormatType = config.format_type ?? "80_20_guide";
  const activeDepth: SynthesisDepth = config.depth ?? "balanced";
  const activeLanguage: SynthesisLanguage = config.language ?? "auto";
  const customFocus = config.custom_focus ?? "";

  useEffect(() => {
    if (!isOpen) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };

    const handleClickOutside = (e: MouseEvent) => {
      const target = e.target as HTMLElement | null;
      if (target?.closest('[data-testid="synthesize-trigger-btn"]')) {
        return;
      }
      if (popoverRef.current && !popoverRef.current.contains(target)) {
        onClose();
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    document.addEventListener("mousedown", handleClickOutside);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const handleRun = () => {
    if (isStreaming || selectedCount === 0) return;
    const trimmedFocus = customFocus.trim();
    onRunSynthesis({
      format_type: activeFormat,
      depth: activeDepth,
      language: activeLanguage,
      custom_focus: trimmedFocus.length > 0 ? trimmedFocus : null,
    });
    onClose();
  };

  return (
    <div
      ref={popoverRef}
      role="dialog"
      aria-label="Synthesis Options"
      data-testid="synthesize-options-popover"
      className="absolute bottom-full left-0 mb-2 z-50 w-[min(420px,calc(100vw-2rem))] rounded-2xl bg-white dark:bg-[#1f1e1b] border border-hairline dark:border-[#38332c] shadow-[0_14px_40px_rgba(20,20,19,0.16)] dark:shadow-[0_14px_40px_rgba(0,0,0,0.5)] p-3.5 space-y-3 font-sans text-xs animate-in fade-in zoom-in-95 duration-150"
    >
      {/* Header */}
      <div className="flex items-center justify-between gap-2 pb-2 border-b border-hairline/70 dark:border-[#2f2b26]">
        <div className="flex items-center gap-2 min-w-0">
          <div className="w-6 h-6 rounded-lg bg-[#cc785c]/12 text-[#cc785c] flex items-center justify-center shrink-0">
            <Sparkles className="w-3.5 h-3.5" />
          </div>
          <div className="min-w-0">
            <h3 className="font-serif font-semibold text-xs text-ink dark:text-zinc-100 leading-tight">
              Synthesize Selected Notes
            </h3>
            <p className="text-[11px] font-sans tabular-nums text-muted dark:text-zinc-400">
              {selectedCount} {selectedCount === 1 ? "note" : "notes"} ·{" "}
              {selectedPaperCount} {selectedPaperCount === 1 ? "paper" : "papers"}
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close synthesis options"
          className="p-1 rounded-md text-muted hover:text-ink dark:hover:text-zinc-200 hover:bg-black/5 dark:hover:bg-white/5 cursor-pointer"
        >
          <X className="w-3.5 h-3.5" />
        </button>
      </div>

      {/* Format Selector */}
      <div className="space-y-1.5">
        <span className="block text-[11px] font-semibold uppercase tracking-wider text-muted dark:text-zinc-400">
          Format
        </span>
        <div className="grid grid-cols-1 gap-1">
          {SYNTHESIS_FORMAT_OPTIONS.map((option) => {
            const Icon = option.icon;
            const isSelected = activeFormat === option.id;
            return (
              <button
                key={option.id}
                type="button"
                aria-pressed={isSelected}
                onClick={() =>
                  onChangeConfig({ ...config, format_type: option.id })
                }
                className={cn(
                  "w-full flex items-start gap-2.5 px-2.5 py-2 rounded-xl border text-left transition-all cursor-pointer",
                  isSelected
                    ? "border-[#cc785c]/70 bg-[#cc785c]/8 dark:bg-[#cc785c]/15 text-ink dark:text-zinc-100"
                    : "border-hairline/70 dark:border-[#302c26] bg-surface-soft/30 dark:bg-[#181715] text-ink dark:text-zinc-200 hover:border-[#cc785c]/40"
                )}
              >
                <Icon
                  className={cn(
                    "w-3.5 h-3.5 mt-0.5 shrink-0",
                    isSelected ? "text-[#cc785c]" : "text-muted"
                  )}
                />
                <div className="min-w-0 flex-1">
                  <div className="font-medium text-xs leading-snug">
                    {option.label}
                  </div>
                  <div className="text-[11px] text-muted dark:text-zinc-400 leading-snug mt-0.5">
                    {option.description}
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {/* Depth Segmented Pills */}
      <div className="space-y-1.5">
        <span className="block text-[11px] font-semibold uppercase tracking-wider text-muted dark:text-zinc-400">
          Depth
        </span>
        <div className="grid grid-cols-3 gap-1 p-0.5 rounded-lg bg-[#f3eee6] dark:bg-[#171614] border border-hairline/70 dark:border-[#2f2b26]">
          {SYNTHESIS_DEPTH_OPTIONS.map((opt) => {
            const isSelected = activeDepth === opt.id;
            return (
              <button
                key={opt.id}
                type="button"
                aria-pressed={isSelected}
                onClick={() => onChangeConfig({ ...config, depth: opt.id })}
                className={cn(
                  "px-2 py-1.5 rounded-md text-[11px] font-medium transition-all cursor-pointer text-center",
                  isSelected
                    ? "bg-white dark:bg-[#2c2924] text-ink dark:text-zinc-100 shadow-2xs"
                    : "text-muted hover:text-ink dark:hover:text-zinc-200"
                )}
              >
                {opt.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Language Pills */}
      <div className="space-y-1.5">
        <span className="block text-[11px] font-semibold uppercase tracking-wider text-muted dark:text-zinc-400">
          Language
        </span>
        <div className="inline-flex items-center gap-1 p-0.5 rounded-lg bg-[#f3eee6] dark:bg-[#171614] border border-hairline/70 dark:border-[#2f2b26]">
          {SYNTHESIS_LANGUAGE_OPTIONS.map((opt) => {
            const isSelected = activeLanguage === opt.id;
            return (
              <button
                key={opt.id}
                type="button"
                aria-pressed={isSelected}
                onClick={() => onChangeConfig({ ...config, language: opt.id })}
                className={cn(
                  "px-3 py-1 rounded-md text-[11px] font-medium transition-all cursor-pointer",
                  isSelected
                    ? "bg-white dark:bg-[#2c2924] text-ink dark:text-zinc-100 shadow-2xs"
                    : "text-muted hover:text-ink dark:hover:text-zinc-200"
                )}
              >
                {opt.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Custom Focus */}
      <div className="space-y-1">
        <label
          htmlFor="synthesize-custom-focus"
          className="block text-[11px] font-semibold uppercase tracking-wider text-muted dark:text-zinc-400"
        >
          Custom Focus (Optional)
        </label>
        <textarea
          id="synthesize-custom-focus"
          rows={2}
          value={customFocus}
          onChange={(e) =>
            onChangeConfig({ ...config, custom_focus: e.target.value })
          }
          placeholder="e.g. Emphasize ablation results, mathematical intuition, or open bottlenecks..."
          className="w-full px-2.5 py-2 rounded-xl bg-surface-soft/40 dark:bg-[#151412] border border-hairline dark:border-[#332f29] focus:border-[#cc785c] outline-none resize-none text-xs font-sans text-ink dark:text-zinc-100 placeholder:text-muted/70"
        />
      </div>

      {/* Footer CTA */}
      <div className="flex items-center justify-end gap-2 pt-1 border-t border-hairline/70 dark:border-[#2f2b26]">
        <button
          type="button"
          onClick={onClose}
          className="px-3 py-1.5 rounded-lg text-xs font-medium text-muted hover:text-ink dark:hover:text-zinc-200 hover:bg-black/5 dark:hover:bg-white/5 cursor-pointer"
        >
          Cancel
        </button>
        <button
          type="button"
          onClick={handleRun}
          disabled={isStreaming || selectedCount === 0}
          className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-[#cc785c] hover:bg-[#b86245] text-white text-xs font-medium shadow-xs disabled:opacity-50 cursor-pointer transition-colors"
        >
          <Sparkles className="w-3.5 h-3.5" />
          <span>Run Synthesis</span>
        </button>
      </div>
    </div>
  );
}
