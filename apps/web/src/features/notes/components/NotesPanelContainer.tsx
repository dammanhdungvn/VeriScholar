import { useState, useMemo, useRef, useEffect, useCallback } from "react";
import { Link } from "react-router-dom";
import {
  Search,
  Plus,
  BookOpen,
  AlertCircle,
  RefreshCw,
  Sparkles,
  ArrowUpRight,
  Trash2,
  Eye,
  Tag,
} from "lucide-react";
import {
  useNotesList,
  useCreateNoteMutation,
  useDeleteNoteMutation,
} from "../hooks/useNotesQuery";
import { usePaperScratchpad, useUpdatePaperScratchpad } from "../hooks/useStudyQueries";
import type { HighlightColor } from "@/types/note";
import { CreateNoteDialog } from "./CreateNoteDialog";
import { NoteDetailModal } from "./NoteDetailModal";
import { useReaderStore } from "@/features/reader/stores/useReaderStore";
import { cn } from "@/lib/utils";

interface NotesPanelContainerProps {
  documentId?: string | null;
  sessionId?: string | null;
  sessionDocumentIds?: string[];
  focusedNoteId?: string | null;
}

const HIGHLIGHT_BAR_COLORS: Record<HighlightColor, string> = {
  amber: "bg-amber-400",
  emerald: "bg-emerald-400",
  sky: "bg-sky-400",
  rose: "bg-rose-400",
};

function filterUserTags(tags: string[] | null | undefined): string[] {
  if (!Array.isArray(tags)) return [];
  return tags.filter((tag) => {
    const normalized = tag.trim().toLowerCase();
    return normalized.length > 0 && normalized !== "auto-seeded" && normalized !== "#auto-seeded";
  });
}

export function NotesPanelContainer({
  documentId,
  sessionId,
  sessionDocumentIds,
  focusedNoteId,
}: NotesPanelContainerProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [inspectNoteId, setInspectNoteId] = useState<string | null>(null);

  // Paper Scratchpad state (600ms debounced auto-save)
  const normalizedDocId =
    documentId && documentId !== "doc-default" ? documentId : null;
  const { data: scratchpadData } = usePaperScratchpad(normalizedDocId);
  const updateScratchpadMutation = useUpdatePaperScratchpad();

  const [scratchpadText, setScratchpadText] = useState<string>("");
  const [saveStatus, setSaveStatus] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const lastLoadedDocRef = useRef<string | null>(normalizedDocId);
  const hasHydratedRef = useRef<boolean>(false);
  const isDirtyRef = useRef<boolean>(false);
  const saveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pendingSaveRef = useRef<{ documentId: string; content: string } | null>(null);
  const mutateScratchpadRef = useRef(updateScratchpadMutation.mutateAsync);
  mutateScratchpadRef.current = updateScratchpadMutation.mutateAsync;

  const flushPendingSave = useCallback((updateState: boolean) => {
    if (saveTimerRef.current) {
      clearTimeout(saveTimerRef.current);
      saveTimerRef.current = null;
    }
    const pending = pendingSaveRef.current;
    if (!pending) return;
    pendingSaveRef.current = null;

    const { documentId: targetDocId, content } = pending;
    void mutateScratchpadRef
      .current({ documentId: targetDocId, content })
      .then(() => {
        if (updateState && lastLoadedDocRef.current === targetDocId && !pendingSaveRef.current) {
          isDirtyRef.current = false;
          setSaveStatus("saved");
        }
      })
      .catch(() => {
        if (updateState && lastLoadedDocRef.current === targetDocId && !pendingSaveRef.current) {
          setSaveStatus("error");
        }
      });
  }, []);

  useEffect(() => {
    if (lastLoadedDocRef.current !== normalizedDocId) {
      flushPendingSave(false);
      lastLoadedDocRef.current = normalizedDocId;
      hasHydratedRef.current = false;
      isDirtyRef.current = false;
      setScratchpadText("");
      setSaveStatus("idle");
    }
  }, [normalizedDocId, flushPendingSave]);

  useEffect(() => {
    if (
      !normalizedDocId ||
      !scratchpadData ||
      scratchpadData.document_id !== normalizedDocId
    ) {
      return;
    }
    if (!hasHydratedRef.current && !isDirtyRef.current) {
      hasHydratedRef.current = true;
      setScratchpadText(scratchpadData.content ?? "");
      if (scratchpadData.updated_at) {
        setSaveStatus("saved");
      }
    }
  }, [normalizedDocId, scratchpadData]);

  useEffect(() => {
    return () => {
      flushPendingSave(false);
    };
  }, [flushPendingSave]);

  const handleScratchpadChange = (nextValue: string) => {
    setScratchpadText(nextValue);
    isDirtyRef.current = true;

    if (!normalizedDocId) {
      return;
    }

    pendingSaveRef.current = { documentId: normalizedDocId, content: nextValue };
    setSaveStatus("saving");
    if (saveTimerRef.current) {
      clearTimeout(saveTimerRef.current);
    }

    saveTimerRef.current = setTimeout(() => {
      flushPendingSave(true);
    }, 600);
  };

  const {
    data: notesData,
    isLoading,
    isError,
    refetch,
  } = useNotesList({
    session_id: sessionId || undefined,
    document_id: !sessionId ? (normalizedDocId || undefined) : undefined,
    per_page: 200,
  });

  const createMutation = useCreateNoteMutation();
  const deleteMutation = useDeleteNoteMutation();

  const setActiveCitation = useReaderStore((s) => s.setActiveCitation);
  const noteRefsMap = useRef<Map<string, HTMLDivElement>>(new Map());

  const notes = useMemo(() => {
    const raw = notesData?.data || [];
    const scoped = !sessionId
      ? raw
      : (() => {
          const allowedDocs = new Set(sessionDocumentIds || []);
          return raw.filter((n) => {
            if (n.session_id) {
              return n.session_id === sessionId;
            }
            if (allowedDocs.size > 0 && n.document_id) {
              return allowedDocs.has(n.document_id);
            }
            return true;
          });
        })();

    const needle = searchQuery.trim().toLowerCase();
    if (!needle) return scoped;

    return scoped.filter((n) => {
      const quoteMatch = (n.selected_text || "").toLowerCase().includes(needle);
      const noteMatch = (n.user_note || "").toLowerCase().includes(needle);
      const tagMatch = filterUserTags(n.tags).some((t) => t.toLowerCase().includes(needle));
      return quoteMatch || noteMatch || tagMatch;
    });
  }, [notesData, sessionId, sessionDocumentIds, searchQuery]);

  useEffect(() => {
    if (!focusedNoteId) return;
    const targetEl = noteRefsMap.current.get(focusedNoteId);
    if (targetEl && typeof targetEl.scrollIntoView === "function") {
      targetEl.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }, [focusedNoteId, notes]);

  const handleJumpToPage = (page: number, noteId: string) => {
    const note = notes.find((n) => n.id === noteId);
    const bboxes = note?.bounding_boxes;
    const bbox = bboxes && bboxes.length > 0 ? bboxes[0] : null;
    if (note?.document_id) {
      useReaderStore.getState().setActiveDocumentId(note.document_id);
    }
    setActiveCitation(noteId, bbox, page);
  };

  const handleDeleteNote = async (noteId: string) => {
    await deleteMutation.mutateAsync(noteId);
  };

  return (
    <div
      role="region"
      aria-label="Paper Notes and Highlights"
      className="flex-1 flex flex-col h-full bg-canvas dark:bg-[#181715] overflow-hidden text-xs font-sans"
    >
      {/* Top Action Bar */}
      <div className="h-10 px-4 border-b border-hairline dark:border-[#2b2824] flex items-center justify-between gap-2 shrink-0 bg-surface-soft/40 dark:bg-[#1a1917]">
        <div className="flex items-center gap-2 min-w-0">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-muted dark:text-zinc-400">
            Paper Notes
          </span>
          {saveStatus === "saving" && (
            <span
              data-testid="scratchpad-save-status"
              className="text-[11px] font-sans text-muted dark:text-zinc-400"
            >
              Saving...
            </span>
          )}
          {saveStatus === "saved" && (
            <span
              data-testid="scratchpad-save-status"
              className="text-[11px] font-sans text-emerald-600 dark:text-emerald-400"
            >
              Saved
            </span>
          )}
          {saveStatus === "error" && (
            <span
              data-testid="scratchpad-save-status"
              className="text-[11px] font-sans text-rose-600 dark:text-rose-400"
            >
              Save failed
            </span>
          )}
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          <Link
            to={normalizedDocId ? `/notes?doc=${encodeURIComponent(normalizedDocId)}` : "/notes"}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-surface-card hover:bg-surface-cream-strong dark:bg-[#24221e] dark:hover:bg-[#2d2a25] text-ink dark:text-zinc-200 border border-hairline dark:border-[#38332c] font-medium transition-colors"
          >
            <Sparkles className="w-3 h-3 text-coral-600 dark:text-coral-400" />
            <span>Study Studio</span>
          </Link>
          <button
            type="button"
            onClick={() => setIsCreateOpen(true)}
            aria-label="Add manual note"
            title="Add manual note"
            className="inline-flex items-center gap-1 px-2 py-1 rounded-md bg-primary hover:bg-primary/90 text-white font-medium shadow-2xs transition-colors cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>Add</span>
          </button>
        </div>
      </div>

      {/* Scrollable 2-Zone Body: Zone 1 (Paper Scratchpad) + Zone 2 (Highlights) */}
      <div className="flex-1 overflow-y-auto px-4 py-3 space-y-4">
        {/* Zone 1: Freeform Paper Scratchpad */}
        <section aria-label="Paper Scratchpad" className="space-y-1.5">
          <textarea
            data-testid="paper-scratchpad-textarea"
            value={scratchpadText}
            onChange={(e) => handleScratchpadChange(e.target.value)}
            onBlur={() => flushPendingSave(true)}
            placeholder="Write freeform notes for this paper..."
            aria-label="Paper scratchpad"
            rows={5}
            className="w-full p-3 rounded-xl bg-white dark:bg-[#1e1d1a] border border-hairline dark:border-[#302c26] focus:border-[#cc785c] outline-none resize-y text-xs font-sans text-ink dark:text-zinc-100 placeholder:text-muted/70 leading-relaxed shadow-2xs transition-colors"
          />
        </section>

        {/* Zone 2: Clean Highlights Section */}
        <section aria-label="Highlights" className="space-y-2.5">
          <div className="flex items-center justify-between gap-2 pt-1 border-t border-hairline/80 dark:border-[#2b2824]">
            <h3 className="text-[11px] font-sans font-semibold uppercase tracking-wider text-muted dark:text-zinc-400 tabular-nums">
              HIGHLIGHTS ({notes.length})
            </h3>
          </div>

          {/* Search highlights input */}
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-muted absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search highlights..."
              aria-label="Search highlights"
              className="w-full pl-8 pr-3 py-1.5 rounded-lg bg-white dark:bg-[#141311] border border-hairline dark:border-[#302c26] focus:border-[#cc785c] outline-none font-sans text-xs text-ink dark:text-zinc-100 placeholder:text-muted/70"
            />
          </div>

          {isLoading ? (
            <div className="space-y-2.5 py-4">
              <div className="h-16 bg-surface-soft/60 dark:bg-[#201e1b] rounded-lg animate-pulse" />
              <div className="h-16 bg-surface-soft/60 dark:bg-[#201e1b] rounded-lg animate-pulse" />
            </div>
          ) : isError ? (
            <div className="text-center py-8 space-y-2">
              <AlertCircle className="w-5 h-5 text-amber-500 mx-auto" />
              <p className="text-muted">Could not load highlights.</p>
              <button
                type="button"
                onClick={() => refetch()}
                className="inline-flex items-center gap-1 px-3 py-1 rounded bg-surface-soft text-primary border border-hairline text-xs cursor-pointer"
              >
                <RefreshCw className="w-3 h-3" />
                <span>Retry</span>
              </button>
            </div>
          ) : notes.length === 0 ? (
            <div className="text-center py-10 space-y-2.5">
              <BookOpen className="w-7 h-7 text-muted/40 mx-auto" />
              <div className="space-y-1">
                <h4 className="font-serif font-medium text-sm text-ink dark:text-zinc-200">
                  {searchQuery.trim() ? "No matching highlights" : "No highlights yet"}
                </h4>
                <p className="text-muted max-w-xs mx-auto text-xs leading-relaxed">
                  {searchQuery.trim()
                    ? "Try a different keyword to filter your saved excerpts."
                    : "Select any passage on the PDF to highlight or attach a quick note."}
                </p>
              </div>
            </div>
          ) : (
            <div className="space-y-2">
              {notes.map((note) => {
                const color: HighlightColor = note.highlight_color || "amber";
                const userTags = filterUserTags(note.tags);
                const isFocused = focusedNoteId === note.id;

                return (
                  <div
                    key={note.id}
                    ref={(el) => {
                      if (el) {
                        noteRefsMap.current.set(note.id, el);
                      } else {
                        noteRefsMap.current.delete(note.id);
                      }
                    }}
                    data-testid={`highlight-row-${note.id}`}
                    className={cn(
                      "group relative flex items-stretch gap-2.5 p-2.5 rounded-lg bg-white dark:bg-[#1f1e1b] border border-hairline/80 dark:border-[#302c26] hover:border-[#d6cfc2] dark:hover:border-[#423c34] transition-all",
                      isFocused && "ring-2 ring-[#cc785c]/60 border-[#cc785c]/50"
                    )}
                  >
                    {/* 2.5px Left Color Bar */}
                    <span
                      data-testid="highlight-color-bar"
                      style={{ width: "2.5px" }}
                      className={cn(
                        "shrink-0 rounded-full",
                        HIGHLIGHT_BAR_COLORS[color] ?? HIGHLIGHT_BAR_COLORS.amber
                      )}
                    />

                    {/* Highlight Content */}
                    <div className="flex-1 min-w-0 space-y-1.5">
                      <p className="font-serif italic text-xs leading-relaxed text-ink dark:text-zinc-100 line-clamp-3">
                        &ldquo;{note.selected_text}&rdquo;
                      </p>

                      {note.user_note && note.user_note.trim().length > 0 && (
                        <p className="font-sans text-xs leading-relaxed text-muted-strong dark:text-zinc-300">
                          {note.user_note}
                        </p>
                      )}

                      {userTags.length > 0 && (
                        <div className="flex flex-wrap items-center gap-1 pt-0.5">
                          <Tag className="w-2.5 h-2.5 text-muted/60 shrink-0" />
                          {userTags.map((tag, idx) => (
                            <span
                              key={`${note.id}-tag-${idx}`}
                              className="px-1.5 py-0.5 rounded text-[10px] font-sans bg-surface-cream-strong/60 dark:bg-[#2c2925] text-muted border border-hairline/40"
                            >
                              #{tag}
                            </span>
                          ))}
                        </div>
                      )}

                      <div className="flex items-center justify-between gap-2 pt-0.5">
                        <div className="flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => handleJumpToPage(note.page_number, note.id)}
                            aria-label={`Jump to page ${note.page_number}`}
                            className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded font-sans tabular-nums text-[10px] font-medium bg-[#f5f1ea] hover:bg-[#ebe4d8] dark:bg-[#282622] dark:hover:bg-[#322f2a] text-primary transition-colors cursor-pointer"
                          >
                            <span>p.{note.page_number}</span>
                            <ArrowUpRight className="w-2.5 h-2.5" />
                          </button>
                          {note.is_source_detached && (
                            <span className="px-1.5 py-0.5 rounded text-[10px] bg-amber-500/10 text-amber-600 dark:text-amber-400 font-sans">
                              Detached
                            </span>
                          )}
                        </div>

                        <div className="flex items-center gap-0.5 opacity-65 group-hover:opacity-100 transition-opacity">
                          <button
                            type="button"
                            onClick={() => setInspectNoteId(note.id)}
                            aria-label="Inspect highlight"
                            title="Inspect highlight"
                            className="p-1 rounded text-muted hover:text-ink dark:hover:text-zinc-100 transition-colors cursor-pointer"
                          >
                            <Eye className="w-3 h-3" />
                          </button>
                          <button
                            type="button"
                            onClick={() => void handleDeleteNote(note.id)}
                            aria-label="Delete highlight"
                            title="Delete"
                            className="p-1 rounded text-muted hover:text-rose-500 transition-colors cursor-pointer"
                          >
                            <Trash2 className="w-3 h-3" />
                          </button>
                        </div>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      </div>

      {/* Create Note Dialog */}
      <CreateNoteDialog
        isOpen={isCreateOpen}
        onClose={() => setIsCreateOpen(false)}
        documentId={normalizedDocId}
        selectedText=""
        pageNumber={1}
        onSubmit={async (payload) => {
          await createMutation.mutateAsync({
            document_id: payload.document_id,
            session_id: sessionId || undefined,
            selected_text: payload.selected_text || "Manual citation",
            page_number: payload.page_number,
            user_note: payload.user_note,
            tags: payload.tags,
          });
        }}
      />

      {/* Note Detail Modal (Frozen Evidence Snapshot Inspection) */}
      <NoteDetailModal
        isOpen={Boolean(inspectNoteId)}
        onClose={() => setInspectNoteId(null)}
        noteId={inspectNoteId}
        onJumpToPage={handleJumpToPage}
      />
    </div>
  );
}
