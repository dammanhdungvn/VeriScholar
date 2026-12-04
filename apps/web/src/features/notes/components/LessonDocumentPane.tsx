import { useEffect, useMemo, useRef, useState } from "react";
import {
  Sparkles,
  Download,
  PenTool,
  Trash2,
  Eye,
  Pencil,
  Check,
  FileText,
  Folder,
  Loader2,
  AlertCircle,
  ChevronDown,
  ChevronRight,
} from "lucide-react";
import { AcademicMarkdownRenderer } from "@/components/shared/AcademicMarkdownRenderer";
import { LESSON_FORMAT_BADGES } from "./NotesLeftPanel";
import {
  useUpdateStudyLesson,
  useDeleteStudyLesson,
} from "../hooks/useStudyQueries";
import type { CitationBadgeData } from "@/types/dashboard";
import type {
  LessonFolderResponse,
  StudyLessonResponse,
  StudySourceAttribution,
} from "@/types/study";
import { cn } from "@/lib/utils";

export interface LessonDocumentPaneProps {
  lesson: StudyLessonResponse;
  folders: LessonFolderResponse[];
  paperTitleById: Map<string, string>;
  onReviseWithAI: (lesson: StudyLessonResponse) => void;
  onSendToWriting: (lesson: StudyLessonResponse) => Promise<void> | void;
  onExportMarkdown: (lesson: StudyLessonResponse) => void;
  onDeleted: (lessonId: string) => void;
  onOpenPaperInReading: (
    documentId: string,
    page?: number,
    attribution?: StudySourceAttribution
  ) => void;
}

export function LessonDocumentPane({
  lesson,
  folders,
  paperTitleById,
  onReviseWithAI,
  onSendToWriting,
  onExportMarkdown,
  onDeleted,
  onOpenPaperInReading,
}: LessonDocumentPaneProps) {
  const updateLessonMutation = useUpdateStudyLesson();
  const deleteLessonMutation = useDeleteStudyLesson();

  const [viewMode, setViewMode] = useState<"preview" | "edit">("preview");
  const [draftTitle, setDraftTitle] = useState(lesson.title);
  const [draftContent, setDraftContent] = useState(lesson.markdown_content);
  const [saveNotice, setSaveNotice] = useState<"idle" | "saved" | "error">("idle");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isSendingToWriting, setIsSendingToWriting] = useState(false);
  const [isSourcesOpen, setIsSourcesOpen] = useState(false);

  const lastLessonIdRef = useRef<string>(lesson.id);
  const isDirtyRef = useRef<boolean>(false);

  useEffect(() => {
    if (lastLessonIdRef.current !== lesson.id) {
      lastLessonIdRef.current = lesson.id;
      isDirtyRef.current = false;
      setDraftTitle(lesson.title);
      setDraftContent(lesson.markdown_content);
      setViewMode("preview");
      setSaveNotice("idle");
      setErrorMessage(null);
      return;
    }
    if (!isDirtyRef.current) {
      setDraftTitle(lesson.title);
      setDraftContent(lesson.markdown_content);
    }
  }, [lesson.id, lesson.title, lesson.markdown_content]);

  const formatBadge =
    LESSON_FORMAT_BADGES[lesson.format_type] ?? LESSON_FORMAT_BADGES.custom;

  const mappedCitations = useMemo<CitationBadgeData[]>(
    () =>
      (lesson.source_attributions ?? []).map((attr, idx) => {
        const num = attr.index ?? idx + 1;
        return {
          citation_id: `cit_${num}`,
          document_id: attr.document_id ?? undefined,
          paper_id: attr.document_id ?? undefined,
          paper_title:
            attr.document_title ||
            (attr.document_id ? paperTitleById.get(attr.document_id) : undefined) ||
            "Source Paper",
          document_title:
            attr.document_title ||
            (attr.document_id ? paperTitleById.get(attr.document_id) : undefined) ||
            "Source Paper",
          page: attr.page_number ?? 1,
          page_number: attr.page_number ?? 1,
          bbox: attr.bounding_boxes?.[0],
          bounding_boxes: attr.bounding_boxes,
          snippet: attr.snippet || attr.quote_text || undefined,
          concept_name: attr.citation_label || `[${num}]`,
        };
      }),
    [lesson.source_attributions, paperTitleById]
  );

  const sourcePapers = useMemo(() => {
    const map = new Map<string, { documentId: string; title: string; page: number }>();
    for (const attr of lesson.source_attributions ?? []) {
      if (attr.document_id && !map.has(attr.document_id)) {
        map.set(attr.document_id, {
          documentId: attr.document_id,
          title:
            attr.document_title ||
            paperTitleById.get(attr.document_id) ||
            "Source Paper",
          page: attr.page_number ?? 1,
        });
      }
    }
    for (const docId of lesson.source_document_ids ?? []) {
      if (docId && !map.has(docId)) {
        map.set(docId, {
          documentId: docId,
          title: paperTitleById.get(docId) || "Source Paper",
          page: 1,
        });
      }
    }
    return Array.from(map.values());
  }, [lesson.source_attributions, lesson.source_document_ids, paperTitleById]);

  const hasUnsavedChanges =
    draftTitle.trim() !== lesson.title || draftContent !== lesson.markdown_content;

  const handleSave = async () => {
    const trimmedTitle = draftTitle.trim() || lesson.title;
    setErrorMessage(null);
    try {
      await updateLessonMutation.mutateAsync({
        lessonId: lesson.id,
        data: {
          title: trimmedTitle,
          markdown_content: draftContent,
        },
      });
      isDirtyRef.current = false;
      setSaveNotice("saved");
    } catch (err) {
      setSaveNotice("error");
      setErrorMessage(
        err instanceof Error ? err.message : "Failed to save lesson."
      );
    }
  };

  const handleTitleBlur = async () => {
    const trimmed = draftTitle.trim();
    if (!trimmed) {
      setDraftTitle(lesson.title);
      return;
    }
    if (trimmed === lesson.title) return;
    setErrorMessage(null);
    try {
      await updateLessonMutation.mutateAsync({
        lessonId: lesson.id,
        data: { title: trimmed },
      });
      isDirtyRef.current = draftContent !== lesson.markdown_content;
      setSaveNotice("saved");
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Failed to rename lesson."
      );
    }
  };

  const handleFolderMove = async (nextFolderId: string) => {
    setErrorMessage(null);
    try {
      await updateLessonMutation.mutateAsync({
        lessonId: lesson.id,
        data: { folder_id: nextFolderId || null },
      });
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Failed to move lesson."
      );
    }
  };

  const handleDelete = async () => {
    setErrorMessage(null);
    try {
      await deleteLessonMutation.mutateAsync(lesson.id);
      onDeleted(lesson.id);
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Failed to delete lesson."
      );
    }
  };

  const handleSendWriting = async () => {
    setIsSendingToWriting(true);
    setErrorMessage(null);
    try {
      await onSendToWriting({
        ...lesson,
        title: draftTitle.trim() || lesson.title,
        markdown_content: draftContent,
      });
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Could not create writing draft."
      );
    } finally {
      setIsSendingToWriting(false);
    }
  };

  return (
    <div
      data-testid="lesson-document-pane"
      className="flex flex-col h-full bg-canvas dark:bg-[#161513] overflow-hidden font-sans text-xs"
    >
      {/* Top Document Controls & Metadata Bar */}
      <div className="px-5 py-3 border-b border-hairline dark:border-[#2b2824] bg-surface-soft/35 dark:bg-[#1a1917] space-y-2.5 shrink-0">
        {/* Editable Serif Title + Format Badge */}
        <div className="flex items-center gap-2.5">
          <input
            type="text"
            aria-label="Lesson title"
            value={draftTitle}
            onChange={(e) => {
              isDirtyRef.current = true;
              setSaveNotice("idle");
              setDraftTitle(e.target.value);
            }}
            onBlur={() => void handleTitleBlur()}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.currentTarget.blur();
              }
            }}
            className="flex-1 min-w-0 bg-transparent border border-transparent hover:border-hairline focus:border-[#cc785c] focus:bg-white dark:focus:bg-[#141311] rounded-lg px-2 py-1 -ml-2 font-serif font-semibold text-base sm:text-lg text-ink dark:text-zinc-100 outline-none transition-colors"
          />

          <span
            className={cn(
              "inline-flex items-center px-2 py-0.5 rounded-full border text-[11px] font-medium shrink-0",
              formatBadge.className
            )}
          >
            {formatBadge.label}
          </span>
        </div>

        {/* Action Toolbar: Folder Move, Preview | Edit, Revise with AI, Export, Writing, Delete */}
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <div className="flex items-center gap-2 flex-wrap">
            {/* Folder Move Dropdown */}
            <div className="inline-flex items-center gap-1.5 px-2 py-1 rounded-lg bg-white dark:bg-[#22201d] border border-hairline dark:border-[#34302a]">
              <Folder className="w-3 h-3 text-muted shrink-0" />
              <select
                aria-label="Move lesson to folder"
                value={lesson.folder_id ?? ""}
                onChange={(e) => void handleFolderMove(e.target.value)}
                disabled={updateLessonMutation.isPending}
                className="bg-transparent text-xs font-sans text-ink dark:text-zinc-200 outline-none cursor-pointer"
              >
                <option value="">Uncategorized</option>
                {folders.map((folder) => (
                  <option key={folder.id} value={folder.id}>
                    {folder.name}
                  </option>
                ))}
              </select>
            </div>

            {/* Preview | Edit Segmented Toggle */}
            <div className="inline-flex items-center p-0.5 rounded-lg bg-[#efeae1] dark:bg-[#24221e] border border-hairline/80 dark:border-[#332f29]">
              <button
                type="button"
                aria-pressed={viewMode === "preview"}
                onClick={() => setViewMode("preview")}
                className={cn(
                  "inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-[11px] font-medium transition-all cursor-pointer",
                  viewMode === "preview"
                    ? "bg-white dark:bg-[#312d27] text-ink dark:text-zinc-100 shadow-2xs"
                    : "text-muted hover:text-ink dark:hover:text-zinc-200"
                )}
              >
                <Eye className="w-3 h-3" />
                <span>Preview</span>
              </button>
              <button
                type="button"
                aria-pressed={viewMode === "edit"}
                onClick={() => setViewMode("edit")}
                className={cn(
                  "inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-[11px] font-medium transition-all cursor-pointer",
                  viewMode === "edit"
                    ? "bg-white dark:bg-[#312d27] text-ink dark:text-zinc-100 shadow-2xs"
                    : "text-muted hover:text-ink dark:hover:text-zinc-200"
                )}
              >
                <Pencil className="w-3 h-3" />
                <span>Edit</span>
              </button>
            </div>

            {saveNotice === "saved" && !hasUnsavedChanges && (
              <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-600 dark:text-emerald-400">
                <Check className="w-3 h-3" />
                <span>Saved</span>
              </span>
            )}
          </div>

          <div className="flex items-center gap-1">
            <button
              type="button"
              aria-label="Revise with AI"
              title="Revise with AI"
              onClick={() =>
                onReviseWithAI({
                  ...lesson,
                  title: draftTitle.trim() || lesson.title,
                  markdown_content: draftContent,
                })
              }
              className="w-7 h-7 rounded-lg bg-[#cc785c] hover:bg-[#b86245] text-white flex items-center justify-center shadow-2xs transition-colors cursor-pointer"
            >
              <Sparkles className="w-3.5 h-3.5" />
            </button>

            <button
              type="button"
              aria-label="Export .md"
              title="Export .md"
              onClick={() =>
                onExportMarkdown({
                  ...lesson,
                  title: draftTitle.trim() || lesson.title,
                  markdown_content: draftContent,
                })
              }
              className="w-7 h-7 rounded-lg bg-white dark:bg-[#22201d] border border-hairline dark:border-[#34302a] hover:border-[#cc785c]/50 text-ink dark:text-zinc-200 flex items-center justify-center transition-colors cursor-pointer"
            >
              <Download className="w-3.5 h-3.5" />
            </button>

            <button
              type="button"
              aria-label="Send to Writing"
              title="Send to Writing"
              onClick={() => void handleSendWriting()}
              disabled={isSendingToWriting}
              className="w-7 h-7 rounded-lg bg-white dark:bg-[#22201d] border border-hairline dark:border-[#34302a] hover:border-[#cc785c]/50 text-ink dark:text-zinc-200 flex items-center justify-center disabled:opacity-50 transition-colors cursor-pointer"
            >
              {isSendingToWriting ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <PenTool className="w-3.5 h-3.5" />
              )}
            </button>

            <button
              type="button"
              onClick={() => void handleDelete()}
              disabled={deleteLessonMutation.isPending}
              aria-label="Delete lesson"
              title="Delete lesson"
              className="w-7 h-7 rounded-lg text-rose-600 dark:text-rose-400 hover:bg-rose-500/10 flex items-center justify-center disabled:opacity-50 transition-colors cursor-pointer"
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        {/* Collapsible Source Papers Drawer (closed by default to keep workspace tidy) */}
        {sourcePapers.length > 0 && (
          <div
            data-testid="lesson-source-papers-strip"
            className="pt-1.5 border-t border-hairline/60 dark:border-[#2c2823]"
          >
            <button
              type="button"
              aria-expanded={isSourcesOpen}
              onClick={() => setIsSourcesOpen((prev) => !prev)}
              className="w-full flex items-center justify-between gap-2 py-1 text-[11px] font-medium text-muted dark:text-zinc-400 hover:text-ink dark:hover:text-zinc-200 transition-colors cursor-pointer"
            >
              <span className="inline-flex items-center gap-1.5">
                <FileText className="w-3 h-3 text-[#cc785c]" />
                <span>Sources ({sourcePapers.length})</span>
              </span>
              {isSourcesOpen ? (
                <ChevronDown className="w-3.5 h-3.5" />
              ) : (
                <ChevronRight className="w-3.5 h-3.5" />
              )}
            </button>

            {isSourcesOpen && (
              <div className="flex items-center flex-wrap gap-1.5 pt-1.5 pb-0.5">
                {sourcePapers.map((paper) => (
                  <button
                    key={paper.documentId}
                    type="button"
                    onClick={() => onOpenPaperInReading(paper.documentId, paper.page)}
                    className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-sans bg-white dark:bg-[#22201d] border border-hairline dark:border-[#34302a] text-muted-strong dark:text-zinc-300 hover:border-[#cc785c] hover:text-[#cc785c] transition-colors cursor-pointer"
                  >
                    <FileText className="w-3 h-3 shrink-0" />
                    <span className="truncate max-w-[200px]">{paper.title}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Error Banner */}
      {errorMessage && (
        <div
          role="alert"
          className="mx-5 mt-3 px-3 py-2 rounded-lg bg-rose-500/10 border border-rose-500/30 flex items-center gap-2 text-xs text-rose-700 dark:text-rose-300 shrink-0"
        >
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{errorMessage}</span>
        </div>
      )}

      {/* Document Body: Preview vs Edit */}
      {viewMode === "preview" ? (
        <div className="flex-1 overflow-y-auto px-6 py-5">
          <div className="max-w-3xl mx-auto">
            {draftContent.trim() ? (
              <AcademicMarkdownRenderer
                content={draftContent}
                citations={mappedCitations}
                onCitationClick={(cit) => {
                  if (!cit || typeof cit === "string") return;
                  const docId = cit.document_id || cit.paper_id;
                  if (!docId) return;
                  const page = cit.page ?? cit.page_number ?? 1;
                  const matchingAttr = (lesson.source_attributions ?? []).find(
                    (a) =>
                      a.document_id === docId && (a.page_number ?? 1) === page
                  );
                  onOpenPaperInReading(docId, page, matchingAttr);
                }}
              />
            ) : (
              <p className="text-xs text-muted italic">
                This lesson has no content yet. Switch to Edit or click Revise with AI to populate it.
              </p>
            )}
          </div>
        </div>
      ) : (
        <div className="flex-1 flex flex-col min-h-0 px-5 py-4 gap-3">
          <textarea
            aria-label="Lesson markdown editor"
            value={draftContent}
            onChange={(e) => {
              isDirtyRef.current = true;
              setSaveNotice("idle");
              setDraftContent(e.target.value);
            }}
            onKeyDown={(e) => {
              if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "s") {
                e.preventDefault();
                void handleSave();
              }
            }}
            placeholder="Write or refine your study lesson in Markdown..."
            className="flex-1 w-full p-4 rounded-xl bg-white dark:bg-[#141311] border border-hairline dark:border-[#332f29] focus:border-[#cc785c] outline-none resize-none text-xs sm:text-sm font-sans text-ink dark:text-zinc-100 leading-relaxed"
          />

          <div className="flex items-center justify-between gap-2 shrink-0">
            <span className="text-[11px] font-sans text-muted dark:text-zinc-400">
              {hasUnsavedChanges
                ? "Unsaved edits"
                : saveNotice === "saved"
                  ? "All changes saved"
                  : "Up to date"}
            </span>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => {
                  setDraftTitle(lesson.title);
                  setDraftContent(lesson.markdown_content);
                  isDirtyRef.current = false;
                  setViewMode("preview");
                }}
                className="px-3 py-1.5 rounded-lg text-xs font-medium text-muted hover:text-ink dark:hover:text-zinc-200 hover:bg-black/5 dark:hover:bg-white/5 cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void handleSave()}
                disabled={updateLessonMutation.isPending || !hasUnsavedChanges}
                className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-[#cc785c] hover:bg-[#b86245] text-white text-xs font-medium shadow-xs disabled:opacity-40 cursor-pointer transition-colors"
              >
                {updateLessonMutation.isPending ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Check className="w-3.5 h-3.5" />
                )}
                <span>Save Changes</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
