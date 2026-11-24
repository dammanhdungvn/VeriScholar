import { useState, useMemo, useRef, useEffect } from "react";
import { Link } from "react-router-dom";
import { Search, Plus, BookOpen, AlertCircle, RefreshCw, Sparkles } from "lucide-react";
import {
  useNotesList,
  useCreateNoteMutation,
  useUpdateNoteMutation,
  useDeleteNoteMutation,
} from "../hooks/useNotesQuery";
import type { HighlightColor } from "../api/notesApi";
import { NoteCard } from "./NoteCard";
import { CreateNoteDialog } from "./CreateNoteDialog";
import { NoteDetailModal } from "./NoteDetailModal";
import { useReaderStore } from "@/features/reader/stores/useReaderStore";

interface NotesPanelContainerProps {
  documentId?: string | null;
  sessionId?: string | null;
  sessionDocumentIds?: string[];
  focusedNoteId?: string | null;
}

export function NotesPanelContainer({
  documentId,
  sessionId,
  sessionDocumentIds,
  focusedNoteId,
}: NotesPanelContainerProps) {
  const [searchTag, setSearchTag] = useState("");
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [inspectNoteId, setInspectNoteId] = useState<string | null>(null);

  const {
    data: notesData,
    isLoading,
    isError,
    refetch,
  } = useNotesList({
    session_id: sessionId || undefined,
    document_id: !sessionId ? (documentId || undefined) : undefined,
    tag: searchTag.trim() || undefined,
    per_page: 200,
  });

  const createMutation = useCreateNoteMutation();
  const updateMutation = useUpdateNoteMutation();
  const deleteMutation = useDeleteNoteMutation();

  const setActiveCitation = useReaderStore((s) => s.setActiveCitation);

  const noteRefsMap = useRef<Map<string, HTMLDivElement>>(new Map());

  const notes = useMemo(() => {
    const raw = notesData?.data || [];
    if (!sessionId) {
      return raw;
    }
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
  }, [notesData, sessionId, sessionDocumentIds]);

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

  const handleUpdateNote = async (
    noteId: string,
    updatedNote: string,
    tags: string[],
    version: number,
    highlightColor?: HighlightColor
  ) => {
    await updateMutation.mutateAsync({
      noteId,
      data: {
        user_note: updatedNote,
        tags,
        ...(highlightColor ? { highlight_color: highlightColor } : {}),
      },
      etag: `v${version}`,
    });
  };

  const handleDeleteNote = async (noteId: string) => {
    await deleteMutation.mutateAsync(noteId);
  };

  return (
    <div
      role="region"
      aria-label="Session Notes"
      className="flex-1 flex flex-col h-full bg-canvas dark:bg-[#181715] overflow-hidden text-xs"
    >
      {/* Top Action Bar */}
      <div className="h-11 px-4 border-b border-hairline dark:border-[#2b2824] flex items-center justify-between gap-2 shrink-0 bg-surface-soft/40 dark:bg-[#1a1917]">
        {/* Search by tag */}
        <div className="flex-1 relative max-w-xs">
          <Search className="w-3.5 h-3.5 text-muted absolute left-2.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={searchTag}
            onChange={(e) => setSearchTag(e.target.value)}
            placeholder="Filter by tag..."
            className="w-full pl-8 pr-3 py-1 rounded-md bg-canvas dark:bg-[#141311] border border-hairline focus:border-primary outline-none font-sans text-[11px]"
          />
        </div>

        {/* Action Buttons */}
        <div className="flex items-center gap-1.5">
          <Link
            to={documentId ? `/notes?doc=${encodeURIComponent(documentId)}` : "/notes"}
            className="flex items-center gap-1 px-2.5 py-1 rounded-md bg-surface-card hover:bg-surface-cream-strong dark:bg-[#24221e] dark:hover:bg-[#2d2a25] text-ink dark:text-zinc-200 border border-hairline dark:border-[#38332c] font-medium transition-colors"
          >
            <Sparkles className="w-3 h-3 text-coral-600 dark:text-coral-400" />
            <span>Study Hub</span>
          </Link>
          <button
            type="button"
            onClick={() => setIsCreateOpen(true)}
            className="flex items-center gap-1 px-2.5 py-1 rounded-md bg-primary hover:bg-primary/90 text-white font-medium shadow-2xs transition-colors cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>Add</span>
          </button>
        </div>
      </div>

      {/* Main Body */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {/* 5 UI States for Notes */}
        {isLoading ? (
          <div className="space-y-3 py-6">
            <div className="h-20 bg-surface-soft/60 dark:bg-[#201e1b] rounded-lg animate-pulse" />
            <div className="h-20 bg-surface-soft/60 dark:bg-[#201e1b] rounded-lg animate-pulse" />
          </div>
        ) : isError ? (
          <div className="text-center py-12 space-y-2">
            <AlertCircle className="w-6 h-6 text-amber-500 mx-auto" />
            <p className="text-muted">Could not load notes.</p>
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
          <div className="text-center py-16 space-y-3">
            <BookOpen className="w-8 h-8 text-muted/40 mx-auto" />
            <div className="space-y-1">
              <h4 className="font-serif font-medium text-sm text-ink dark:text-zinc-200">
                No notes in this reading session yet
              </h4>
              <p className="text-muted max-w-xs mx-auto text-xs">
                Select any passage on the PDF and click &ldquo;Note&rdquo; to highlight or save your takeaways.
              </p>
            </div>
            <button
              type="button"
              onClick={() => setIsCreateOpen(true)}
              className="px-3.5 py-1.5 rounded-md bg-surface-cream-strong hover:bg-surface-card text-ink font-medium border border-hairline cursor-pointer"
            >
              Create Manual Note
            </button>
          </div>
        ) : (
          <div className="space-y-3">
            {notes.map((note) => (
              <div
                key={note.id}
                ref={(el) => {
                  if (el) {
                    noteRefsMap.current.set(note.id, el);
                  } else {
                    noteRefsMap.current.delete(note.id);
                  }
                }}
              >
                <NoteCard
                  note={note}
                  onJumpToPage={handleJumpToPage}
                  onUpdateNote={handleUpdateNote}
                  onDeleteNote={handleDeleteNote}
                  onInspectNote={(id) => setInspectNoteId(id)}
                  isHighlighted={focusedNoteId === note.id}
                />
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Create Note Dialog */}
      <CreateNoteDialog
        isOpen={isCreateOpen}
        onClose={() => setIsCreateOpen(false)}
        documentId={documentId}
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
