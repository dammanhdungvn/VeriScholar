import { useState, useEffect } from "react";
import { X, BookmarkPlus, Quote } from "lucide-react";
import type { BoundingBox } from "@/types/api";
import { PaperCombobox, type PaperOption } from "./PaperCombobox";

interface CreateNoteDialogProps {
  isOpen: boolean;
  onClose: () => void;
  documentId?: string | null;
  selectedText?: string;
  pageNumber?: number;
  bbox?: BoundingBox;
  papers?: PaperOption[];
  onSubmit: (payload: {
    document_id?: string | null;
    selected_text: string;
    page_number: number;
    bounding_boxes?: BoundingBox[];
    user_note?: string;
    tags?: string[];
  }) => Promise<void>;
}

export function CreateNoteDialog({
  isOpen,
  onClose,
  documentId,
  selectedText,
  pageNumber,
  bbox,
  papers,
  onSubmit,
}: CreateNoteDialogProps) {
  const hasPrefilledQuote = Boolean(selectedText && selectedText.trim().length > 0);

  const [quoteText, setQuoteText] = useState(selectedText ?? "");
  const [selectedDocId, setSelectedDocId] = useState(documentId ?? "");
  const [pageInput, setPageInput] = useState<number>(pageNumber ?? 1);
  const [userNote, setUserNote] = useState("");
  const [tagsInput, setTagsInput] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    setQuoteText(selectedText ?? "");
    setSelectedDocId(documentId ?? "");
    setPageInput(pageNumber && pageNumber >= 1 ? pageNumber : 1);
    setUserNote("");
    setTagsInput("");
    setSubmitError(null);
  }, [isOpen, selectedText, documentId, pageNumber]);

  if (!isOpen) return null;

  const effectiveQuote = hasPrefilledQuote ? selectedText! : quoteText;
  const effectiveDocId = papers ? selectedDocId || null : documentId;
  const effectivePage = hasPrefilledQuote && pageNumber ? pageNumber : Math.max(1, pageInput || 1);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!effectiveQuote.trim()) {
      setSubmitError("Please enter a quote or excerpt to save.");
      return;
    }
    setSubmitError(null);
    setIsSubmitting(true);
    try {
      const tags = tagsInput
        .split(",")
        .map((t) => t.trim())
        .filter(Boolean);

      await onSubmit({
        document_id: effectiveDocId,
        selected_text: effectiveQuote.trim(),
        page_number: effectivePage,
        bounding_boxes: bbox ? [bbox] : [],
        user_note: userNote.trim() || undefined,
        tags: tags.length > 0 ? tags : undefined,
      });

      setUserNote("");
      setTagsInput("");
      setQuoteText("");
      onClose();
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : "Failed to save note.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={hasPrefilledQuote ? "Save quote to notes" : "Create research note"}
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-xs animate-in fade-in duration-150 font-sans"
    >
      <div className="w-full max-w-lg bg-canvas dark:bg-[#1a1917] rounded-xl shadow-2xl border border-hairline dark:border-[#2f2b26] flex flex-col overflow-hidden">
        {/* Header */}
        <div className="h-11 px-4 border-b border-hairline dark:border-[#2f2b26] flex items-center justify-between">
          <div className="flex items-center gap-2 font-serif font-semibold text-xs text-ink dark:text-zinc-100">
            <BookmarkPlus className="w-4 h-4 text-primary" />
            <span>
              {hasPrefilledQuote
                ? `Save Quote to Notes (Page ${effectivePage})`
                : "New Research Note"}
            </span>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close dialog"
            className="p-1 rounded hover:bg-black/5 dark:hover:bg-white/5 text-muted hover:text-ink cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Form */}
        <form onSubmit={handleSubmit} className="p-4 space-y-3.5 text-xs">
          {submitError && (
            <div
              role="alert"
              className="px-3 py-2 rounded-lg bg-rose-500/10 border border-rose-500/30 text-xs font-sans text-rose-700 dark:text-rose-300"
            >
              {submitError}
            </div>
          )}

          {/* Quote Section */}
          {hasPrefilledQuote ? (
            <div className="p-3 rounded-md bg-surface-soft dark:bg-[#22201d] border border-hairline dark:border-[#2e2a25] space-y-1">
              <div className="flex items-center gap-1 text-3xs text-muted font-sans uppercase">
                <Quote className="w-3 h-3 text-primary" />
                <span>Selected Quote</span>
              </div>
              <p className="font-serif italic text-ink dark:text-zinc-200 line-clamp-4 leading-relaxed">
                &ldquo;{selectedText}&rdquo;
              </p>
            </div>
          ) : (
            <div className="space-y-1">
              <label
                htmlFor="create-note-quote"
                className="block text-2xs font-sans font-medium text-ink dark:text-zinc-200"
              >
                Quote / Excerpt
              </label>
              <textarea
                id="create-note-quote"
                value={quoteText}
                onChange={(e) => setQuoteText(e.target.value)}
                placeholder="Paste or type a grounded excerpt from the paper..."
                rows={3}
                className="w-full p-2.5 rounded-md bg-canvas dark:bg-[#141311] border border-hairline dark:border-[#332f29] focus:border-primary outline-none resize-none font-sans text-xs text-ink dark:text-zinc-100"
              />
            </div>
          )}

          {/* Optional Paper Selector & Page Number in standalone mode */}
          {!hasPrefilledQuote && (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
              {papers && (
                <div className="sm:col-span-2 space-y-1">
                  <label className="block text-2xs font-sans font-medium text-ink dark:text-zinc-200">
                    Source Paper (Optional)
                  </label>
                  <PaperCombobox
                    papers={papers}
                    value={selectedDocId}
                    onChange={setSelectedDocId}
                    placeholder="No source paper"
                    emptyLabel="No source paper"
                    ariaLabel="Source paper"
                  />
                </div>
              )}

              <div className={papers ? "space-y-1" : "sm:col-span-3 space-y-1"}>
                <label
                  htmlFor="create-note-page"
                  className="block text-2xs font-sans font-medium text-ink dark:text-zinc-200"
                >
                  Page Number
                </label>
                <input
                  id="create-note-page"
                  type="number"
                  min={1}
                  value={pageInput}
                  onChange={(e) => {
                    const parsed = parseInt(e.target.value, 10);
                    setPageInput(Number.isNaN(parsed) ? 1 : Math.max(1, parsed));
                  }}
                  className="w-full px-2.5 py-1.5 rounded-md bg-canvas dark:bg-[#141311] border border-hairline dark:border-[#332f29] focus:border-primary outline-none font-sans tabular-nums text-xs text-ink dark:text-zinc-100"
                />
              </div>
            </div>
          )}

          {/* User Reflection Memo */}
          <div className="space-y-1">
            <label
              htmlFor="create-note-memo"
              className="block text-2xs font-sans font-medium text-ink dark:text-zinc-200"
            >
              Personal Note / Reflection (Optional)
            </label>
            <textarea
              id="create-note-memo"
              value={userNote}
              onChange={(e) => setUserNote(e.target.value)}
              placeholder="Add your interpretation, critique, or connection to other papers..."
              rows={3}
              className="w-full p-2.5 rounded-md bg-canvas dark:bg-[#141311] border border-hairline dark:border-[#332f29] focus:border-primary outline-none resize-none font-sans text-xs text-ink dark:text-zinc-100"
            />
          </div>

          {/* Tags */}
          <div className="space-y-1">
            <label
              htmlFor="create-note-tags"
              className="block text-2xs font-sans font-medium text-ink dark:text-zinc-200"
            >
              Tags
            </label>
            <input
              id="create-note-tags"
              type="text"
              value={tagsInput}
              onChange={(e) => setTagsInput(e.target.value)}
              placeholder="e.g. methodology, formula, limitation"
              className="w-full px-2.5 py-1.5 rounded-md bg-canvas dark:bg-[#141311] border border-hairline dark:border-[#332f29] focus:border-primary outline-none font-sans text-xs text-ink dark:text-zinc-100"
            />
          </div>

          {/* Footer Actions */}
          <div className="flex items-center justify-end gap-2 pt-2 border-t border-hairline dark:border-[#2f2b26]">
            <button
              type="button"
              onClick={onClose}
              className="px-3 py-1.5 rounded-md hover:bg-black/5 dark:hover:bg-white/5 text-muted hover:text-ink font-sans font-medium cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmitting || !effectiveQuote.trim()}
              className="px-4 py-1.5 rounded-md bg-primary hover:bg-primary/90 text-white font-sans font-medium shadow-xs disabled:opacity-50 cursor-pointer"
            >
              {isSubmitting ? "Saving..." : "Save Note"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
