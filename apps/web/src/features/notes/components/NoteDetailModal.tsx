import { useState, useEffect } from "react";
import {
  X,
  FileText,
  Quote,
  Tag,
  ArrowUpRight,
  ShieldCheck,
  AlertTriangle,
  Code,
  Layers,
  Pencil,
  Trash2,
  Check,
} from "lucide-react";
import {
  useNoteDetail,
  useUpdateNoteMutation,
  useDeleteNoteMutation,
} from "../hooks/useNotesQuery";
import { ApiError } from "@/lib/api-client";

interface NoteDetailModalProps {
  isOpen: boolean;
  onClose: () => void;
  noteId: string | null;
  onJumpToPage?: (page: number, noteId: string) => void;
  onNoteDeleted?: (noteId: string) => void;
}

export function NoteDetailModal({
  isOpen,
  onClose,
  noteId,
  onJumpToPage,
  onNoteDeleted,
}: NoteDetailModalProps) {
  const { data: noteResponse, isLoading, isError } = useNoteDetail(noteId);
  const note = noteResponse?.data;
  const updateMutation = useUpdateNoteMutation();
  const deleteMutation = useDeleteNoteMutation();

  const [isEditing, setIsEditing] = useState(false);
  const [draftNote, setDraftNote] = useState("");
  const [draftTags, setDraftTags] = useState("");
  const [editError, setEditError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  useEffect(() => {
    setIsEditing(false);
    setEditError(null);
    setConfirmDelete(false);
    setDeleteError(null);
  }, [isOpen, noteId]);

  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen || !noteId) return null;

  const startEditing = () => {
    if (!note) return;
    setDraftNote(note.user_note ?? "");
    setDraftTags((note.tags ?? []).join(", "));
    setEditError(null);
    setConfirmDelete(false);
    setIsEditing(true);
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!note) return;
    setEditError(null);

    const parsedTags = draftTags
      .split(",")
      .map((t) => t.trim())
      .filter(Boolean);
    const etag = noteResponse?.etag ?? `"v${note.version}"`;

    try {
      await updateMutation.mutateAsync({
        noteId: note.id,
        data: {
          user_note: draftNote.trim() || null,
          tags: parsedTags,
        },
        etag,
      });
      setIsEditing(false);
    } catch (err) {
      const status =
        err instanceof ApiError
          ? err.status
          : (err as { status?: number } | null)?.status;
      if (status === 412) {
        setEditError(
          "Version conflict (412): this note was updated elsewhere. Reload or cancel to review the latest version."
        );
      } else {
        setEditError(
          err instanceof Error ? err.message : "Failed to save note updates."
        );
      }
    }
  };

  const handleConfirmDelete = async () => {
    if (!note) return;
    setDeleteError(null);
    try {
      await deleteMutation.mutateAsync(note.id);
      onNoteDeleted?.(note.id);
      onClose();
    } catch (err) {
      setDeleteError(
        err instanceof Error ? err.message : "Failed to delete note."
      );
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Research note details"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-xs animate-in fade-in duration-150 text-xs font-sans"
    >
      <div className="w-full max-w-xl max-h-[85vh] bg-canvas dark:bg-[#1a1917] rounded-xl shadow-2xl border border-hairline dark:border-[#2f2b26] flex flex-col overflow-hidden">
        {/* Header */}
        <div className="h-12 px-5 border-b border-hairline dark:border-[#2f2b26] flex items-center justify-between gap-2 shrink-0 bg-surface-soft/40 dark:bg-[#1f1d1a]">
          <div className="flex items-center gap-2 font-serif font-semibold text-sm text-ink dark:text-zinc-100">
            <FileText className="w-4 h-4 text-coral-600 dark:text-coral-400" />
            <span>Note Details</span>
          </div>
          <div className="flex items-center gap-1.5">
            {note && !isEditing && (
              <>
                <button
                  type="button"
                  onClick={startEditing}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-surface-card dark:bg-[#26231f] border border-hairline dark:border-[#38332c] text-xs font-sans font-medium text-ink dark:text-zinc-200 hover:border-coral-500/60 cursor-pointer"
                >
                  <Pencil className="w-3 h-3" />
                  <span>Edit</span>
                </button>
                {!confirmDelete && (
                  <button
                    type="button"
                    onClick={() => setConfirmDelete(true)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-surface-card dark:bg-[#26231f] border border-hairline dark:border-[#38332c] text-xs font-sans font-medium text-rose-600 dark:text-rose-400 hover:bg-rose-500/10 cursor-pointer"
                  >
                    <Trash2 className="w-3 h-3" />
                    <span>Delete</span>
                  </button>
                )}
              </>
            )}
            <button
              type="button"
              onClick={onClose}
              aria-label="Close note details"
              className="p-1 rounded-md hover:bg-black/5 dark:hover:bg-white/5 text-muted hover:text-ink cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Modal Body */}
        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {isLoading ? (
            <div className="space-y-3 py-10">
              <div className="h-16 rounded-lg bg-surface-soft/60 dark:bg-[#201e1b] animate-pulse" />
              <div className="h-24 rounded-lg bg-surface-soft/60 dark:bg-[#201e1b] animate-pulse" />
            </div>
          ) : isError || !note ? (
            <div className="text-center py-12 text-muted font-sans">
              Unable to load note details.
            </div>
          ) : (
            <>
              {/* Delete Confirmation Strip */}
              {confirmDelete && (
                <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 flex flex-wrap items-center justify-between gap-2">
                  <div className="space-y-0.5">
                    <span className="font-sans font-semibold text-xs text-rose-700 dark:text-rose-300">
                      Delete this note?
                    </span>
                    {deleteError && (
                      <p role="alert" className="text-2xs text-rose-600 dark:text-rose-400">
                        {deleteError}
                      </p>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        setConfirmDelete(false);
                        setDeleteError(null);
                      }}
                      className="px-2.5 py-1 rounded-md text-xs font-sans font-medium text-muted hover:text-ink cursor-pointer"
                    >
                      Cancel
                    </button>
                    <button
                      type="button"
                      onClick={handleConfirmDelete}
                      disabled={deleteMutation.isPending}
                      className="px-3 py-1 rounded-md bg-rose-600 hover:bg-rose-700 text-white text-xs font-sans font-medium disabled:opacity-50 cursor-pointer"
                    >
                      {deleteMutation.isPending ? "Deleting..." : "Confirm Delete"}
                    </button>
                  </div>
                </div>
              )}

              {/* Quotation Section */}
              <div className="p-4 rounded-xl bg-surface-card dark:bg-[#201e1b] border border-hairline dark:border-[#332f29] space-y-2">
                <div className="flex items-center justify-between text-muted text-2xs">
                  <span className="flex items-center gap-1 font-sans font-semibold text-ink dark:text-zinc-200">
                    <Quote className="w-3.5 h-3.5 text-coral-600 dark:text-coral-400" />
                    <span>Original Quote</span>
                  </span>
                  <div className="flex items-center gap-2">
                    {onJumpToPage ? (
                      <button
                        type="button"
                        onClick={() => {
                          onJumpToPage(note.page_number, note.id);
                          onClose();
                        }}
                        className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full font-sans tabular-nums text-3xs bg-coral-500/10 text-coral-700 dark:text-coral-400 border border-coral-500/20 hover:bg-coral-500/20 transition-colors cursor-pointer"
                      >
                        <span>Page {note.page_number}</span>
                        <ArrowUpRight className="w-2.5 h-2.5" />
                      </button>
                    ) : (
                      <span className="inline-flex items-center px-2 py-0.5 rounded-full font-sans tabular-nums text-3xs bg-coral-500/10 text-coral-700 dark:text-coral-400 border border-coral-500/20">
                        Page {note.page_number}
                      </span>
                    )}
                  </div>
                </div>
                <blockquote className="font-serif italic text-xs leading-relaxed text-ink dark:text-zinc-100 pl-2 border-l-2 border-coral-500">
                  &ldquo;{note.selected_text}&rdquo;
                </blockquote>
              </div>

              {/* Edit Form or Read View */}
              {isEditing ? (
                <form
                  onSubmit={handleSaveEdit}
                  className="p-4 rounded-xl bg-surface-card dark:bg-[#201e1b] border border-coral-500/40 space-y-3"
                >
                  {editError && (
                    <div
                      role="alert"
                      className="p-2.5 rounded-lg bg-rose-500/10 border border-rose-500/30 text-2xs font-sans text-rose-700 dark:text-rose-300"
                    >
                      {editError}
                    </div>
                  )}

                  <div className="space-y-1">
                    <label
                      htmlFor="edit-note-memo"
                      className="block text-2xs font-sans font-semibold text-ink dark:text-zinc-200"
                    >
                      Personal Note
                    </label>
                    <textarea
                      id="edit-note-memo"
                      value={draftNote}
                      onChange={(e) => setDraftNote(e.target.value)}
                      rows={3}
                      placeholder="Write your research memo..."
                      className="w-full p-2.5 rounded-lg bg-canvas dark:bg-[#141311] border border-hairline dark:border-[#332f29] focus:border-coral-500 outline-none resize-none font-sans text-xs text-ink dark:text-zinc-100"
                    />
                  </div>

                  <div className="space-y-1">
                    <label
                      htmlFor="edit-note-tags"
                      className="block text-2xs font-sans font-semibold text-ink dark:text-zinc-200"
                    >
                      Tags
                    </label>
                    <input
                      id="edit-note-tags"
                      type="text"
                      value={draftTags}
                      onChange={(e) => setDraftTags(e.target.value)}
                      placeholder="e.g. attention, transformer"
                      className="w-full px-2.5 py-1.5 rounded-lg bg-canvas dark:bg-[#141311] border border-hairline dark:border-[#332f29] focus:border-coral-500 outline-none font-sans text-xs text-ink dark:text-zinc-100"
                    />
                  </div>

                  <div className="flex items-center justify-end gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() => {
                        setIsEditing(false);
                        setEditError(null);
                      }}
                      className="px-3 py-1.5 rounded-lg text-xs font-sans font-medium text-muted hover:text-ink cursor-pointer"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      disabled={updateMutation.isPending}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-coral-500 hover:bg-coral-600 text-white text-xs font-sans font-medium disabled:opacity-50 cursor-pointer"
                    >
                      <Check className="w-3.5 h-3.5" />
                      <span>{updateMutation.isPending ? "Saving..." : "Save Changes"}</span>
                    </button>
                  </div>
                </form>
              ) : (
                <>
                  {/* User Annotation Memo */}
                  {note.user_note && (
                    <div className="p-4 rounded-xl bg-surface-card dark:bg-[#201e1b] border border-hairline dark:border-[#332f29] space-y-1.5">
                      <span className="text-2xs font-sans font-semibold text-ink dark:text-zinc-200 block">
                        Personal Note
                      </span>
                      <p className="font-sans text-xs text-ink dark:text-zinc-200 leading-relaxed whitespace-pre-wrap">
                        {note.user_note}
                      </p>
                    </div>
                  )}

                  {/* Tags Section */}
                  {note.tags && note.tags.length > 0 && (
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <Tag className="w-3.5 h-3.5 text-muted shrink-0" />
                      {note.tags.map((tag) => (
                        <span
                          key={tag}
                          className="px-2 py-0.5 rounded-md font-sans text-3xs bg-surface-soft dark:bg-[#282622] text-ink dark:text-zinc-200 border border-hairline dark:border-[#332f29]"
                        >
                          #{tag}
                        </span>
                      ))}
                    </div>
                  )}
                </>
              )}

              {/* Frozen Evidence Snapshot Section */}
              <div className="p-4 rounded-xl bg-surface-card dark:bg-[#201e1b] border border-hairline dark:border-[#332f29] space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 font-sans font-semibold text-ink dark:text-zinc-200">
                    <ShieldCheck className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
                    <span>Evidence Snapshot</span>
                  </span>
                  {note.is_source_detached ? (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-3xs bg-amber-500/10 text-amber-700 dark:text-amber-400 border border-amber-500/20 font-sans">
                      <AlertTriangle className="w-3 h-3" />
                      <span>Source detached</span>
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-3xs bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border border-emerald-500/20 font-sans">
                      <ShieldCheck className="w-3 h-3" />
                      <span>Verified</span>
                    </span>
                  )}
                </div>

                <p className="text-2xs font-sans text-muted leading-relaxed">
                  Frozen quotation snapshot preserved independently of the source document.
                </p>

                {/* Bounding Box Coordinates */}
                {note.bounding_boxes && note.bounding_boxes.length > 0 && (
                  <div className="p-2.5 rounded-lg bg-surface-soft/60 dark:bg-[#161513] border border-hairline font-mono text-[10px] space-y-1">
                    <div className="flex items-center gap-1 text-muted">
                      <Layers className="w-3 h-3" />
                      <span>Bounding Boxes:</span>
                    </div>
                    {note.bounding_boxes.map((box, idx) => (
                      <div key={idx} className="text-coral-600 dark:text-coral-400">
                        Box #{idx + 1}: [{box.map((n) => (typeof n === "number" ? n.toFixed(3) : n)).join(", ")}]
                      </div>
                    ))}
                  </div>
                )}

                {/* Raw Snapshot JSON viewer */}
                {note.frozen_snapshot && Object.keys(note.frozen_snapshot).length > 0 && (
                  <details className="text-3xs font-sans text-muted">
                    <summary className="cursor-pointer hover:text-ink flex items-center gap-1">
                      <Code className="w-3 h-3" />
                      <span>Raw Snapshot (JSON)</span>
                    </summary>
                    <pre className="mt-2 p-2 rounded bg-black/5 dark:bg-black/40 overflow-x-auto text-[10px] font-mono">
                      {JSON.stringify(note.frozen_snapshot, null, 2)}
                    </pre>
                  </details>
                )}
              </div>

              {/* Metadata Footer */}
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 pt-2 border-t border-hairline dark:border-[#2f2b26] text-2xs text-muted font-sans tabular-nums">
                <div>
                  <span className="block text-3xs">Version</span>
                  <span className="text-ink dark:text-zinc-200 font-semibold">v{note.version}</span>
                </div>
                <div>
                  <span className="block text-3xs">Created</span>
                  <span className="text-ink dark:text-zinc-200">
                    {new Date(note.created_at).toLocaleString()}
                  </span>
                </div>
                <div>
                  <span className="block text-3xs">Updated</span>
                  <span className="text-ink dark:text-zinc-200">
                    {new Date(note.updated_at).toLocaleString()}
                  </span>
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
