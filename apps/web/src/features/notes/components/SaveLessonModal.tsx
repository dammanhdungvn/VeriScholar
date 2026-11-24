import { useEffect, useMemo, useState } from "react";
import { X, BookMarked, FolderPlus, Check, Loader2 } from "lucide-react";
import {
  useLessonFolders,
  useCreateLessonFolder,
  useCreateStudyLesson,
} from "../hooks/useStudyQueries";
import { LESSON_FORMAT_BADGES } from "./NotesLeftPanel";
import type {
  LessonFolderResponse,
  LessonFormatType,
  StudyLessonResponse,
  StudySourceAttribution,
} from "@/types/study";
import { cn } from "@/lib/utils";

export interface SaveLessonModalProps {
  isOpen: boolean;
  onClose: () => void;
  initialTitle?: string;
  initialFormatType?: LessonFormatType;
  initialMarkdownContent?: string;
  initialFolderId?: string | null;
  sourceNoteIds?: string[];
  sourceDocumentIds?: string[];
  sourceAttributions?: StudySourceAttribution[];
  mode?: "save-reply" | "create-blank";
  onSaved: (lesson: StudyLessonResponse) => void;
}

const FORMAT_CHOICES: Array<{ id: LessonFormatType; label: string }> = [
  { id: "80_20_guide", label: "80/20 Study Guide" },
  { id: "literature_matrix", label: "Literature Review Matrix" },
  { id: "math_breakdown", label: "Math & Algorithm Breakdown" },
  { id: "active_recall", label: "Active Recall & Defense Q&A" },
  { id: "research_gaps", label: "Research Gaps & Open Questions" },
  { id: "custom", label: "Custom" },
];

export function SaveLessonModal({
  isOpen,
  onClose,
  initialTitle = "",
  initialFormatType = "80_20_guide",
  initialMarkdownContent = "",
  initialFolderId = null,
  sourceNoteIds = [],
  sourceDocumentIds = [],
  sourceAttributions = [],
  mode = "save-reply",
  onSaved,
}: SaveLessonModalProps) {
  const { data: folders = [] } = useLessonFolders({ enabled: isOpen });
  const createFolderMutation = useCreateLessonFolder();
  const createLessonMutation = useCreateStudyLesson();

  const [title, setTitle] = useState(initialTitle);
  const [formatType, setFormatType] = useState<LessonFormatType>(initialFormatType);
  const [folderId, setFolderId] = useState<string>(initialFolderId ?? "");
  const [markdownContent, setMarkdownContent] = useState(initialMarkdownContent);
  const [isAddingFolder, setIsAddingFolder] = useState(false);
  const [newFolderName, setNewFolderName] = useState("");
  const [createdFolders, setCreatedFolders] = useState<LessonFolderResponse[]>([]);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const availableFolders = useMemo(() => {
    const map = new Map<string, LessonFolderResponse>();
    for (const folder of folders) {
      map.set(folder.id, folder);
    }
    for (const folder of createdFolders) {
      if (!map.has(folder.id)) {
        map.set(folder.id, folder);
      }
    }
    return Array.from(map.values());
  }, [folders, createdFolders]);

  useEffect(() => {
    if (!isOpen) return;
    setTitle(initialTitle);
    setFormatType(initialFormatType);
    setFolderId(initialFolderId ?? "");
    setMarkdownContent(initialMarkdownContent);
    setIsAddingFolder(false);
    setNewFolderName("");
    setCreatedFolders([]);
    setErrorMessage(null);
  }, [
    isOpen,
    initialTitle,
    initialFormatType,
    initialFolderId,
    initialMarkdownContent,
  ]);

  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const handleCreateFolder = async () => {
    const trimmed = newFolderName.trim();
    if (!trimmed || createFolderMutation.isPending) return;
    setErrorMessage(null);
    try {
      const created = await createFolderMutation.mutateAsync({ name: trimmed });
      setCreatedFolders((prev) => [...prev, created]);
      setFolderId(created.id);
      setNewFolderName("");
      setIsAddingFolder(false);
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Could not create folder."
      );
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmedTitle = title.trim();
    if (!trimmedTitle) {
      setErrorMessage("Please enter a title for your study lesson.");
      return;
    }
    setErrorMessage(null);
    try {
      const finalMarkdown =
        mode === "create-blank"
          ? markdownContent.trim() || `# ${trimmedTitle}\n\n`
          : markdownContent || `# ${trimmedTitle}\n\n`;

      const created = await createLessonMutation.mutateAsync({
        title: trimmedTitle,
        folder_id: folderId || null,
        format_type: formatType,
        markdown_content: finalMarkdown,
        source_note_ids: sourceNoteIds,
        source_document_ids: sourceDocumentIds,
        source_attributions: sourceAttributions,
      });
      onSaved(created);
      onClose();
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Failed to save study lesson."
      );
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={
        mode === "create-blank" ? "New Study Lesson" : "Save as Study Lesson"
      }
      data-testid="save-lesson-modal"
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-xs animate-in fade-in duration-150 font-sans"
    >
      <div className="w-full max-w-lg bg-canvas dark:bg-[#1a1917] rounded-2xl shadow-2xl border border-hairline dark:border-[#2f2b26] flex flex-col overflow-hidden">
        {/* Header */}
        <div className="h-12 px-4 border-b border-hairline dark:border-[#2f2b26] flex items-center justify-between">
          <div className="flex items-center gap-2">
            <BookMarked className="w-4 h-4 text-[#cc785c]" />
            <h2 className="font-serif font-semibold text-sm text-ink dark:text-zinc-100">
              {mode === "create-blank"
                ? "New Study Lesson"
                : "Save as Study Lesson"}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="p-1 rounded-md text-muted hover:text-ink dark:hover:text-zinc-200 hover:bg-black/5 dark:hover:bg-white/5 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Form */}
        <form onSubmit={handleSubmit} className="p-4 space-y-4 text-xs">
          {errorMessage && (
            <div
              role="alert"
              className="px-3 py-2 rounded-lg bg-rose-500/10 border border-rose-500/30 text-xs text-rose-700 dark:text-rose-300"
            >
              {errorMessage}
            </div>
          )}

          {/* Lesson Title */}
          <div className="space-y-1">
            <label
              htmlFor="save-lesson-title"
              className="block text-[11px] font-semibold uppercase tracking-wider text-muted dark:text-zinc-400"
            >
              Lesson Title
            </label>
            <input
              id="save-lesson-title"
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Scaled Dot-Product Attention 80/20 Playbook"
              className="w-full px-3 py-2 rounded-lg bg-white dark:bg-[#141311] border border-hairline dark:border-[#332f29] focus:border-[#cc785c] outline-none font-serif text-sm text-ink dark:text-zinc-100"
            />
          </div>

          {/* Format Badge Picker */}
          <div className="space-y-1.5">
            <span className="block text-[11px] font-semibold uppercase tracking-wider text-muted dark:text-zinc-400">
              Format
            </span>
            <div className="flex flex-wrap gap-1.5">
              {FORMAT_CHOICES.map((choice) => {
                const badge = LESSON_FORMAT_BADGES[choice.id];
                const isSelected = formatType === choice.id;
                return (
                  <button
                    key={choice.id}
                    type="button"
                    aria-pressed={isSelected}
                    onClick={() => setFormatType(choice.id)}
                    className={cn(
                      "px-2.5 py-1 rounded-full text-[11px] font-medium border transition-all cursor-pointer",
                      isSelected
                        ? cn(badge.className, "ring-2 ring-[#cc785c]/40")
                        : "bg-white dark:bg-[#1f1e1b] border-hairline dark:border-[#332f29] text-muted hover:text-ink dark:hover:text-zinc-200"
                    )}
                  >
                    {choice.label}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Folder Selector + Inline + New Folder */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <label
                htmlFor="save-lesson-folder"
                className="block text-[11px] font-semibold uppercase tracking-wider text-muted dark:text-zinc-400"
              >
                Folder
              </label>
              <button
                type="button"
                onClick={() => setIsAddingFolder((prev) => !prev)}
                className="inline-flex items-center gap-1 text-[11px] font-medium text-[#cc785c] hover:text-[#b86245] cursor-pointer"
              >
                <FolderPlus className="w-3 h-3" />
                <span>+ New Folder</span>
              </button>
            </div>

            <select
              id="save-lesson-folder"
              value={folderId}
              onChange={(e) => setFolderId(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-white dark:bg-[#141311] border border-hairline dark:border-[#332f29] focus:border-[#cc785c] outline-none text-xs font-sans text-ink dark:text-zinc-100"
            >
              <option value="">Uncategorized</option>
              {availableFolders.map((folder) => (
                <option key={folder.id} value={folder.id}>
                  {folder.name}
                </option>
              ))}
            </select>

            {isAddingFolder && (
              <div className="flex items-center gap-1.5 pt-1">
                <input
                  type="text"
                  value={newFolderName}
                  onChange={(e) => setNewFolderName(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      void handleCreateFolder();
                    }
                  }}
                  placeholder="New folder name..."
                  aria-label="New folder name"
                  className="flex-1 px-2.5 py-1.5 rounded-lg bg-white dark:bg-[#141311] border border-[#cc785c]/60 outline-none text-xs text-ink dark:text-zinc-100"
                />
                <button
                  type="button"
                  onClick={() => void handleCreateFolder()}
                  disabled={!newFolderName.trim() || createFolderMutation.isPending}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-[#cc785c] hover:bg-[#b86245] text-white text-xs font-medium disabled:opacity-50 cursor-pointer"
                >
                  {createFolderMutation.isPending ? (
                    <Loader2 className="w-3 h-3 animate-spin" />
                  ) : (
                    <Check className="w-3 h-3" />
                  )}
                  <span>Create</span>
                </button>
              </div>
            )}
          </div>

          {/* Optional Initial Markdown when creating blank lesson */}
          {mode === "create-blank" && (
            <div className="space-y-1">
              <label
                htmlFor="save-lesson-markdown"
                className="block text-[11px] font-semibold uppercase tracking-wider text-muted dark:text-zinc-400"
              >
                Initial Content (Optional)
              </label>
              <textarea
                id="save-lesson-markdown"
                rows={4}
                value={markdownContent}
                onChange={(e) => setMarkdownContent(e.target.value)}
                placeholder="Write Markdown notes, formulas, or key questions..."
                className="w-full px-3 py-2 rounded-lg bg-white dark:bg-[#141311] border border-hairline dark:border-[#332f29] focus:border-[#cc785c] outline-none resize-y text-xs font-sans text-ink dark:text-zinc-100 leading-relaxed"
              />
            </div>
          )}

          {/* Source Metadata Summary */}
          {mode === "save-reply" &&
            (sourceNoteIds.length > 0 || sourceDocumentIds.length > 0) && (
              <div className="px-3 py-2 rounded-lg bg-surface-soft/50 dark:bg-[#22201d] border border-hairline/70 dark:border-[#302c26] text-[11px] font-sans tabular-nums text-muted dark:text-zinc-400">
                Linked provenance: {sourceNoteIds.length}{" "}
                {sourceNoteIds.length === 1 ? "note" : "notes"} ·{" "}
                {sourceDocumentIds.length}{" "}
                {sourceDocumentIds.length === 1 ? "paper" : "papers"}
              </div>
            )}

          {/* Footer Actions */}
          <div className="flex items-center justify-end gap-2 pt-2 border-t border-hairline dark:border-[#2f2b26]">
            <button
              type="button"
              onClick={onClose}
              className="px-3 py-1.5 rounded-lg text-xs font-medium text-muted hover:text-ink dark:hover:text-zinc-200 hover:bg-black/5 dark:hover:bg-white/5 cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={createLessonMutation.isPending || !title.trim()}
              className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-[#cc785c] hover:bg-[#b86245] text-white text-xs font-medium shadow-xs disabled:opacity-50 cursor-pointer transition-colors"
            >
              {createLessonMutation.isPending && (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              )}
              <span>Save Lesson</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
