import { useState } from "react";
import {
  Quote,
  Tag,
  Trash2,
  Edit3,
  ArrowUpRight,
  Check,
  Eye,
  Sparkles,
  Loader2,
} from "lucide-react";
import type { NoteResponse, NoteListItemResponse } from "@/types/note";
import {
  notesApi,
  type HighlightColor,
  type RefineNoteRequest,
  type RefineNoteResponse,
} from "../api/notesApi";
import { HIGHLIGHT_SWATCHES } from "@/features/reader/components/ScholarSelectionMenu";
import { cn } from "@/lib/utils";

const CARD_ACCENT_BORDER: Record<HighlightColor, string> = {
  amber: "border-l-4 border-l-amber-400",
  emerald: "border-l-4 border-l-emerald-400",
  sky: "border-l-4 border-l-sky-400",
  rose: "border-l-4 border-l-rose-400",
};

interface NoteCardProps {
  note: NoteResponse | NoteListItemResponse;
  onJumpToPage?: (page: number, noteId: string) => void;
  onUpdateNote?: (
    noteId: string,
    updatedNote: string,
    tags: string[],
    version: number,
    highlightColor?: HighlightColor
  ) => Promise<void>;
  onDeleteNote?: (noteId: string) => Promise<void>;
  onInspectNote?: (noteId: string) => void;
  onRefineNote?: (payload: RefineNoteRequest) => Promise<RefineNoteResponse>;
  isHighlighted?: boolean;
}

export function NoteCard({
  note,
  onJumpToPage,
  onUpdateNote,
  onDeleteNote,
  onInspectNote,
  onRefineNote,
  isHighlighted = false,
}: NoteCardProps) {
  const [isEditing, setIsEditing] = useState(false);
  const [editedUserNote, setEditedUserNote] = useState(note.user_note || "");
  const [editedTags, setEditedTags] = useState(note.tags.join(", "));
  const [editedColor, setEditedColor] = useState<HighlightColor>(
    note.highlight_color || "amber"
  );
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isRefining, setIsRefining] = useState(false);
  const [refinedPreview, setRefinedPreview] = useState<string | null>(null);
  const [cardError, setCardError] = useState<string | null>(null);

  const activeColor: HighlightColor = note.highlight_color || "amber";

  const handleSave = async () => {
    if (!onUpdateNote || isSubmitting) return;
    setIsSubmitting(true);
    setCardError(null);
    try {
      const parsedTags = editedTags
        .split(",")
        .map((t) => t.trim())
        .filter(Boolean);
      await onUpdateNote(
        note.id,
        editedUserNote,
        parsedTags,
        note.version,
        editedColor
      );
      setRefinedPreview(null);
      setIsEditing(false);
    } catch (err) {
      setCardError(err instanceof Error ? err.message : "Could not save note.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleQuickColorChange = async (color: HighlightColor) => {
    if (!onUpdateNote || color === activeColor || isSubmitting) return;
    setIsSubmitting(true);
    setCardError(null);
    try {
      await onUpdateNote(
        note.id,
        note.user_note || "",
        note.tags,
        note.version,
        color
      );
    } catch (err) {
      setCardError(
        err instanceof Error ? err.message : "Could not update highlight color."
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleRefine = async () => {
    if (editedUserNote.trim().length < 8 || isRefining) return;
    setIsRefining(true);
    setCardError(null);
    try {
      const refineFn = onRefineNote ?? notesApi.refineNote.bind(notesApi);
      const res = await refineFn({
        selected_text: note.selected_text,
        draft_note: editedUserNote.trim(),
      });
      setRefinedPreview(res.refined_note);
    } catch (err) {
      setCardError(err instanceof Error ? err.message : "Could not refine note.");
    } finally {
      setIsRefining(false);
    }
  };

  return (
    <div
      role="article"
      data-testid={`note-card-${note.id}`}
      aria-label={`Note on page ${note.page_number}`}
      className={cn(
        "p-4 rounded-lg bg-surface-card dark:bg-[#1f1e1b] border border-hairline dark:border-[#332f29] space-y-2.5 transition-all duration-150 hover:shadow-2xs text-xs",
        CARD_ACCENT_BORDER[activeColor] ?? CARD_ACCENT_BORDER.amber,
        isHighlighted && "ring-2 ring-primary/60 shadow-sm"
      )}
    >
      {/* Quotation block with Citation Reference */}
      <div className="flex items-start gap-2 text-ink dark:text-zinc-100">
        <Quote className="w-3.5 h-3.5 text-primary shrink-0 mt-0.5" />
        <p className="flex-1 font-serif italic text-xs leading-relaxed line-clamp-4">
          &ldquo;{note.selected_text}&rdquo;
        </p>
      </div>

      {/* Page Badge & Detached Status */}
      <div className="flex items-center justify-between text-[11px] pt-1">
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => onJumpToPage?.(note.page_number, note.id)}
            aria-label={`Jump to page ${note.page_number}`}
            className="inline-flex items-center gap-0.5 px-2 py-0.5 rounded-full font-sans tabular-nums text-[10px] font-semibold bg-surface-soft hover:bg-surface-cream-strong dark:bg-[#282622] text-primary transition-colors border border-hairline cursor-pointer"
          >
            <span>Page {note.page_number}</span>
            <ArrowUpRight className="w-2.5 h-2.5" />
          </button>

          {note.is_source_detached && (
            <span className="px-1.5 py-0.5 rounded text-[10px] bg-amber-500/10 text-amber-600 dark:text-amber-400 font-sans">
              Detached
            </span>
          )}
        </div>

        {/* Action icons */}
        <div className="flex items-center gap-1">
          {onUpdateNote && !isEditing && (
            <div className="flex items-center gap-1 mr-1">
              {HIGHLIGHT_SWATCHES.map((swatch) => (
                <button
                  key={swatch.color}
                  type="button"
                  onClick={() => void handleQuickColorChange(swatch.color)}
                  aria-label={`Set ${swatch.label} highlight`}
                  className={cn(
                    "w-2.5 h-2.5 rounded-full transition-transform cursor-pointer",
                    swatch.dotClass,
                    activeColor === swatch.color
                      ? "ring-1 ring-offset-1 ring-ink dark:ring-white scale-110"
                      : "opacity-45 hover:opacity-100"
                  )}
                />
              ))}
            </div>
          )}

          {onInspectNote && (
            <button
              type="button"
              onClick={() => onInspectNote(note.id)}
              aria-label="Inspect note details"
              title="Inspect Frozen Snapshot"
              className="p-1 rounded text-muted hover:text-ink transition-colors cursor-pointer"
            >
              <Eye className="w-3.5 h-3.5" />
            </button>
          )}

          {onUpdateNote && !isEditing && (
            <button
              type="button"
              onClick={() => {
                setEditedUserNote(note.user_note || "");
                setEditedTags(note.tags.join(", "));
                setEditedColor(activeColor);
                setRefinedPreview(null);
                setIsEditing(true);
              }}
              aria-label="Edit note"
              className="p-1 rounded text-muted hover:text-ink transition-colors cursor-pointer"
            >
              <Edit3 className="w-3.5 h-3.5" />
            </button>
          )}

          {onDeleteNote && (
            <button
              type="button"
              onClick={() => onDeleteNote(note.id)}
              aria-label="Delete note"
              className="p-1 rounded text-muted hover:text-rose-500 transition-colors cursor-pointer"
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>

      {/* User Memo Note or Edit Form */}
      {isEditing ? (
        <div className="pt-2 border-t border-hairline dark:border-[#332f29] space-y-2">
          <div className="flex items-center gap-1.5">
            {HIGHLIGHT_SWATCHES.map((swatch) => (
              <button
                key={swatch.color}
                type="button"
                onClick={() => setEditedColor(swatch.color)}
                aria-label={`Select ${swatch.label} highlight`}
                className={cn(
                  "w-4 h-4 rounded-full cursor-pointer",
                  swatch.dotClass,
                  editedColor === swatch.color
                    ? "ring-2 ring-offset-1 ring-ink dark:ring-white scale-110"
                    : "opacity-60 hover:opacity-100"
                )}
              />
            ))}
          </div>

          <textarea
            value={editedUserNote}
            onChange={(e) => setEditedUserNote(e.target.value)}
            placeholder="Write your note or key takeaway..."
            rows={2}
            className="w-full p-2 text-xs rounded-md bg-canvas dark:bg-[#161513] border border-hairline focus:border-primary outline-none resize-none font-sans"
          />

          {refinedPreview && (
            <div className="p-2 rounded-md bg-primary/5 border border-primary/30 space-y-1.5">
              <p className="text-xs text-ink dark:text-zinc-100">{refinedPreview}</p>
              <div className="flex justify-end gap-1.5">
                <button
                  type="button"
                  onClick={() => setRefinedPreview(null)}
                  className="px-2 py-0.5 rounded text-[11px] text-muted hover:text-ink cursor-pointer"
                >
                  Discard
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setEditedUserNote(refinedPreview);
                    setRefinedPreview(null);
                  }}
                  className="px-2 py-0.5 rounded text-[11px] font-medium bg-primary text-white cursor-pointer"
                >
                  Accept
                </button>
              </div>
            </div>
          )}

          <input
            type="text"
            value={editedTags}
            onChange={(e) => setEditedTags(e.target.value)}
            placeholder="Tags (comma-separated: method, formula...)"
            className="w-full px-2 py-1 text-xs rounded-md bg-canvas dark:bg-[#161513] border border-hairline focus:border-primary outline-none font-sans"
          />
          <div className="flex items-center justify-between gap-1.5 pt-1">
            <button
              type="button"
              onClick={() => void handleRefine()}
              disabled={editedUserNote.trim().length < 8 || isRefining}
              className="inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] font-medium bg-surface-soft dark:bg-[#282521] border border-hairline hover:border-primary/50 disabled:opacity-40 cursor-pointer"
            >
              {isRefining ? (
                <Loader2 className="w-3 h-3 animate-spin" />
              ) : (
                <Sparkles className="w-3 h-3 text-primary" />
              )}
              <span>Refine</span>
            </button>

            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => {
                  setRefinedPreview(null);
                  setIsEditing(false);
                }}
                className="px-2 py-1 rounded text-[11px] hover:bg-black/5 dark:hover:bg-white/5 text-muted cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleSave}
                disabled={isSubmitting}
                className="px-2.5 py-1 rounded text-[11px] font-medium bg-primary text-white hover:bg-primary/90 flex items-center gap-1 cursor-pointer"
              >
                <Check className="w-3 h-3" />
                <span>Save</span>
              </button>
            </div>
          </div>
        </div>
      ) : (
        note.user_note && (
          <div className="p-2 rounded bg-surface-soft/60 dark:bg-[#252320] border border-hairline/60 dark:border-[#2f2b26] text-muted-strong dark:text-zinc-300 font-sans text-xs leading-relaxed">
            {note.user_note}
          </div>
        )
      )}

      {/* Tags list */}
      {note.tags && note.tags.length > 0 && !isEditing && (
        <div className="flex flex-wrap items-center gap-1 pt-1">
          <Tag className="w-2.5 h-2.5 text-muted/60 shrink-0" />
          {note.tags.map((tag, idx) => (
            <span
              key={idx}
              className="px-1.5 py-0.5 rounded text-[10px] font-sans bg-surface-cream-strong/50 dark:bg-[#2c2925] text-muted border border-hairline/40"
            >
              #{tag}
            </span>
          ))}
        </div>
      )}

      {cardError && (
        <div
          data-testid="note-card-error"
          className="p-2 rounded bg-rose-500/10 border border-rose-500/30 text-rose-600 dark:text-rose-400 text-[11px]"
        >
          {cardError}
        </div>
      )}
    </div>
  );
}
