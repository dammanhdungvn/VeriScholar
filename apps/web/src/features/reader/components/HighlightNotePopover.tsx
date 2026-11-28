import { useEffect, useMemo, useRef, useState } from "react";
import { Check, Loader2, MessageSquarePlus, Sparkles, Trash2, X } from "lucide-react";
import type { HighlightColor } from "@/types/note";
import type { PdfHighlightItem } from "./PdfPageCanvas";
import { HIGHLIGHT_SWATCHES } from "./ScholarSelectionMenu";
import { cn } from "@/lib/utils";

export interface HighlightNotePopoverProps {
  highlight: PdfHighlightItem;
  anchorRect: { left: number; top: number; width: number; height: number };
  onClose: () => void;
  onSave: (noteId: string, content: string, color: HighlightColor) => Promise<void>;
  onRefine: (noteId: string, draft: string) => Promise<string>;
  onAskAI: (selectedText: string, pageNumber: number) => void;
  onDelete: (noteId: string) => Promise<void>;
}

const POPOVER_WIDTH = 320;
const VIEWPORT_MARGIN = 12;

const QUOTE_ACCENT_BAR: Record<HighlightColor, string> = {
  amber: "bg-amber-400",
  emerald: "bg-emerald-400",
  sky: "bg-sky-400",
  rose: "bg-rose-400",
};

export function HighlightNotePopover({
  highlight,
  anchorRect,
  onClose,
  onSave,
  onRefine,
  onAskAI,
  onDelete,
}: HighlightNotePopoverProps) {
  const popoverRef = useRef<HTMLDivElement | null>(null);
  const requestSeqRef = useRef<number>(0);
  const prevHighlightIdRef = useRef<string>(highlight.id);

  const [selectedColor, setSelectedColor] = useState<HighlightColor>(
    highlight.highlight_color || "amber"
  );
  const [draft, setDraft] = useState<string>(highlight.user_note ?? "");
  const [refinedPreview, setRefinedPreview] = useState<string | null>(null);
  const [isRefining, setIsRefining] = useState<boolean>(false);
  const [isSaving, setIsSaving] = useState<boolean>(false);
  const [isDeleting, setIsDeleting] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // Reset all internal state cleanly ONLY when switching to a different highlight
  // (never wipe follow-up edits or cancel in-flight Refine on post-save prop refetches of the same highlight)
  useEffect(() => {
    if (prevHighlightIdRef.current === highlight.id) return;
    prevHighlightIdRef.current = highlight.id;
    requestSeqRef.current += 1;
    setSelectedColor(highlight.highlight_color || "amber");
    setDraft(highlight.user_note ?? "");
    setRefinedPreview(null);
    setIsRefining(false);
    setIsSaving(false);
    setIsDeleting(false);
    setErrorMessage(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [highlight.id]);

  // Dismiss on outside mousedown (ignoring clicks inside popover or on persistent highlight elements) and Escape
  useEffect(() => {
    const handleMouseDown = (event: MouseEvent) => {
      const target = event.target;
      if (!(target instanceof Element)) return;
      if (popoverRef.current?.contains(target)) return;
      if (
        target.closest(".pdf-persistent-highlight") ||
        target.closest('[data-testid="pdf-persistent-highlight"]')
      ) {
        return;
      }
      onClose();
    };

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        onClose();
      }
    };

    document.addEventListener("mousedown", handleMouseDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handleMouseDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [onClose]);

  const positionStyle = useMemo(() => {
    const viewportWidth = typeof window !== "undefined" ? window.innerWidth : 1280;
    const viewportHeight = typeof window !== "undefined" ? window.innerHeight : 800;

    const centeredLeft = anchorRect.left + anchorRect.width / 2 - POPOVER_WIDTH / 2;
    const clampedLeft = Math.max(
      VIEWPORT_MARGIN,
      Math.min(centeredLeft, Math.max(VIEWPORT_MARGIN, viewportWidth - POPOVER_WIDTH - VIEWPORT_MARGIN))
    );

    const estimatedHeight = 280;
    const belowTop = anchorRect.top + anchorRect.height + 10;
    const fitsBelow = belowTop + estimatedHeight <= viewportHeight - VIEWPORT_MARGIN;
    const computedTop = fitsBelow
      ? Math.max(VIEWPORT_MARGIN, belowTop)
      : Math.max(VIEWPORT_MARGIN, anchorRect.top - estimatedHeight - 10);

    return {
      left: `${Math.round(clampedLeft)}px`,
      top: `${Math.round(computedTop)}px`,
      width: `${POPOVER_WIDTH}px`,
    };
  }, [anchorRect.height, anchorRect.left, anchorRect.top, anchorRect.width]);

  const handleRefine = async () => {
    const trimmed = draft.trim();
    if (trimmed.length < 4 || isRefining) return;
    const seq = ++requestSeqRef.current;
    setIsRefining(true);
    setErrorMessage(null);
    try {
      const refined = await onRefine(highlight.id, trimmed);
      if (requestSeqRef.current !== seq) return;
      setRefinedPreview(refined);
    } catch (err) {
      if (requestSeqRef.current !== seq) return;
      setErrorMessage(err instanceof Error ? err.message : "Could not refine note.");
    } finally {
      if (requestSeqRef.current === seq) {
        setIsRefining(false);
      }
    }
  };

  const handleSave = async () => {
    if (isSaving || isDeleting) return;
    const seq = ++requestSeqRef.current;
    setIsSaving(true);
    setErrorMessage(null);
    try {
      await onSave(highlight.id, draft, selectedColor);
      if (requestSeqRef.current !== seq) return;
      setRefinedPreview(null);
    } catch (err) {
      if (requestSeqRef.current !== seq) return;
      setErrorMessage(err instanceof Error ? err.message : "Could not save note.");
    } finally {
      if (requestSeqRef.current === seq) {
        setIsSaving(false);
      }
    }
  };

  const handleDelete = async () => {
    if (isDeleting || isSaving) return;
    const seq = ++requestSeqRef.current;
    setIsDeleting(true);
    setErrorMessage(null);
    try {
      await onDelete(highlight.id);
      if (requestSeqRef.current !== seq) return;
      onClose();
    } catch (err) {
      if (requestSeqRef.current !== seq) return;
      setErrorMessage(err instanceof Error ? err.message : "Could not delete highlight.");
      setIsDeleting(false);
    }
  };

  return (
    <div
      ref={popoverRef}
      role="dialog"
      aria-label="Highlight note popover"
      data-testid="highlight-note-popover"
      style={positionStyle}
      onClick={(e) => e.stopPropagation()}
      onMouseDown={(e) => e.stopPropagation()}
      className="fixed z-50 rounded-xl bg-white/98 dark:bg-[#1f1d1a]/98 backdrop-blur-md border border-[#e3ddd2] dark:border-[#36312a] shadow-xl p-3 space-y-2.5 text-xs font-sans select-text animate-in fade-in zoom-in-95 duration-150"
    >
      {/* Top Row: 4 Color Dots + Page Chip + Close (✕) */}
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5" role="group" aria-label="Highlight color">
          {HIGHLIGHT_SWATCHES.map((swatch) => {
            const isSelected = selectedColor === swatch.color;
            return (
              <button
                key={swatch.color}
                type="button"
                data-testid={`popover-swatch-${swatch.color}`}
                onClick={() => setSelectedColor(swatch.color)}
                aria-label={`Select ${swatch.label} highlight`}
                aria-pressed={isSelected}
                title={swatch.label}
                className={cn(
                  "w-4 h-4 rounded-full transition-transform cursor-pointer",
                  swatch.dotClass,
                  isSelected
                    ? "ring-2 ring-offset-1 ring-ink dark:ring-white scale-110"
                    : "opacity-55 hover:opacity-100"
                )}
              />
            );
          })}
        </div>

        <div className="flex items-center gap-1.5">
          <span className="px-1.5 py-0.5 rounded bg-[#f5f1ea] dark:bg-[#2a2723] text-[10px] font-sans tabular-nums text-muted dark:text-zinc-400">
            p.{highlight.page_number}
          </span>
          <button
            type="button"
            data-testid="highlight-popover-close"
            onClick={onClose}
            aria-label="Close"
            title="Close (Esc)"
            className="p-1 rounded-md text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-100 hover:bg-[#f5f1ea] dark:hover:bg-[#2a2723] transition-colors cursor-pointer"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Clamped Excerpt Preview */}
      {highlight.selected_text && (
        <div className="flex items-stretch gap-2 pl-0.5">
          <span
            className={cn(
              "w-[2.5px] rounded-full shrink-0",
              QUOTE_ACCENT_BAR[selectedColor] ?? QUOTE_ACCENT_BAR.amber
            )}
          />
          <p className="font-serif italic text-[11px] leading-relaxed text-ink/85 dark:text-zinc-300 line-clamp-2">
            &ldquo;{highlight.selected_text}&rdquo;
          </p>
        </div>
      )}

      {/* Note Draft Textarea */}
      <textarea
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        aria-label="Highlight note"
        placeholder="Write a note for this highlight..."
        rows={3}
        className="w-full p-2 rounded-lg bg-[#faf8f4] dark:bg-[#151412] border border-[#e3ddd2] dark:border-[#332e27] focus:border-[#cc785c] outline-none resize-none text-xs font-sans text-ink dark:text-zinc-100 placeholder:text-muted/70 leading-relaxed"
      />

      {/* Inline AI Refine Preview (Accept / Discard) */}
      {refinedPreview && (
        <div
          data-testid="highlight-refine-preview"
          className="p-2 rounded-lg bg-[#cc785c]/8 border border-[#cc785c]/30 space-y-1.5"
        >
          <p className="text-xs font-sans text-ink dark:text-zinc-100 leading-relaxed">
            {refinedPreview}
          </p>
          <div className="flex items-center justify-end gap-1.5">
            <button
              type="button"
              onClick={() => setRefinedPreview(null)}
              className="px-2 py-0.5 rounded text-[11px] font-sans font-medium text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-100 cursor-pointer"
            >
              Discard
            </button>
            <button
              type="button"
              onClick={() => {
                setDraft(refinedPreview);
                setRefinedPreview(null);
              }}
              className="px-2 py-0.5 rounded text-[11px] font-sans font-medium bg-[#cc785c] hover:bg-[#b8674d] text-white cursor-pointer"
            >
              Accept
            </button>
          </div>
        </div>
      )}

      {errorMessage && (
        <div
          data-testid="highlight-popover-error"
          className="p-1.5 rounded-md bg-rose-500/10 border border-rose-500/30 text-rose-600 dark:text-rose-400 text-[11px] font-sans"
        >
          {errorMessage}
        </div>
      )}

      {/* Action Bar: Refine | Ask AI | Delete | Save */}
      <div className="flex items-center justify-between gap-1.5 pt-0.5">
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => void handleRefine()}
            disabled={draft.trim().length < 4 || isRefining}
            title="Refine note with AI"
            className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-sans font-medium bg-[#f5f1ea] dark:bg-[#2a2723] hover:bg-[#ece6db] dark:hover:bg-[#35312b] text-ink dark:text-zinc-200 border border-[#e3ddd2] dark:border-[#3a342c] disabled:opacity-40 disabled:pointer-events-none transition-colors cursor-pointer"
          >
            {isRefining ? (
              <Loader2 className="w-3 h-3 animate-spin" />
            ) : (
              <Sparkles className="w-3 h-3 text-[#cc785c]" />
            )}
            <span>Refine</span>
          </button>

          <button
            type="button"
            onClick={() => onAskAI(highlight.selected_text ?? "", highlight.page_number)}
            title="Ask AI about this highlight"
            className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-sans font-medium text-muted hover:text-ink dark:text-zinc-300 dark:hover:text-zinc-100 hover:bg-[#f5f1ea] dark:hover:bg-[#2a2723] transition-colors cursor-pointer"
          >
            <MessageSquarePlus className="w-3 h-3" />
            <span>Ask AI</span>
          </button>
        </div>

        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => void handleDelete()}
            disabled={isDeleting || isSaving}
            aria-label="Delete"
            title="Delete"
            className="inline-flex items-center gap-1 px-1.5 py-1 rounded-md text-[11px] font-sans font-medium text-muted hover:text-rose-600 dark:text-zinc-400 dark:hover:text-rose-400 hover:bg-rose-500/10 disabled:opacity-40 transition-colors cursor-pointer"
          >
            <Trash2 className="w-3 h-3" />
            <span className="sr-only">Delete</span>
          </button>

          <button
            type="button"
            onClick={() => void handleSave()}
            disabled={isSaving || isDeleting}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-[11px] font-sans font-medium bg-[#cc785c] hover:bg-[#b8674d] text-white disabled:opacity-50 transition-colors cursor-pointer shadow-2xs"
          >
            {isSaving ? (
              <Loader2 className="w-3 h-3 animate-spin" />
            ) : (
              <Check className="w-3 h-3" />
            )}
            <span>Save</span>
          </button>
        </div>
      </div>
    </div>
  );
}
