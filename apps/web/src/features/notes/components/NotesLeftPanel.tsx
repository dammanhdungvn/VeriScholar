import { useState, useMemo, useRef, useEffect, useCallback } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Search,
  Plus,
  ChevronDown,
  ChevronRight,
  FileText,
  Folder,
  FolderOpen,
  FolderPlus,
  Sparkles,
  Check,
  X,
  ArrowUpRight,
  Trash2,
  Pencil,
  MoreVertical,
  Download,
  PenTool,
  FolderInput,
  Tag,
  Loader2,
  BookOpen,
  Layers,
} from "lucide-react";
import {
  useUpdateNoteMutation,
  useDeleteNoteMutation,
} from "../hooks/useNotesQuery";
import { notesApi } from "../api/notesApi";
import {
  useLessonFolders,
  useCreateLessonFolder,
  useUpdateLessonFolder,
  useDeleteLessonFolder,
  useStudyLessons,
  useUpdateStudyLesson,
  useDeleteStudyLesson,
} from "../hooks/useStudyQueries";
import { useFoldersListQuery } from "@/features/library/hooks/useFolderQueries";
import { draftsApi } from "@/features/writing/api/draftsApi";
import { ApiError } from "@/lib/api-client";
import type { HighlightColor, NoteListItemResponse } from "@/types/note";
import type {
  LessonFolderResponse,
  LessonFormatType,
  StudyLessonResponse,
} from "@/types/study";
import { cn } from "@/lib/utils";

export interface NotesLeftPanelProps {
  activeTab: "notes" | "lessons";
  onTabChange: (tab: "notes" | "lessons") => void;
  notes: NoteListItemResponse[];
  selectedNoteIds: Set<string>;
  onToggleNoteSelect: (id: string) => void;
  onTogglePaperSelect: (noteIds: string[]) => void;
  onOpenCreateNote: () => void;
  activeLessonId: string | null;
  onSelectLesson: (lessonId: string) => void;
  onOpenCreateLesson: () => void;
  onOpenInReading?: (note: NoteListItemResponse) => void;
  onSendLessonToWriting?: (lesson: StudyLessonResponse) => void | Promise<void>;
  onExportLessonMarkdown?: (lesson: StudyLessonResponse) => void;
  onLessonDeleted?: (lessonId: string) => void;
  onNoteDeleted?: (noteId: string) => void;
  isLoadingNotes?: boolean;
}

const HIGHLIGHT_BAR_COLORS: Record<HighlightColor, string> = {
  amber: "bg-amber-400",
  emerald: "bg-emerald-400",
  sky: "bg-sky-400",
  rose: "bg-rose-400",
};

export interface LessonFormatBadgeStyle {
  label: string;
  className: string;
}

export const LESSON_FORMAT_BADGES: Record<LessonFormatType, LessonFormatBadgeStyle> = {
  "80_20_guide": {
    label: "80/20 Guide",
    className:
      "bg-[#cc785c]/12 text-[#b86245] dark:bg-[#cc785c]/20 dark:text-[#e6a187] border-[#cc785c]/25",
  },
  literature_matrix: {
    label: "Matrix",
    className:
      "bg-emerald-500/10 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300 border-emerald-500/25",
  },
  math_breakdown: {
    label: "Math",
    className:
      "bg-amber-500/10 text-amber-700 dark:bg-amber-500/15 dark:text-amber-300 border-amber-500/25",
  },
  active_recall: {
    label: "Active Recall",
    className:
      "bg-sky-500/10 text-sky-700 dark:bg-sky-500/15 dark:text-sky-300 border-sky-500/25",
  },
  research_gaps: {
    label: "Research Gaps",
    className:
      "bg-rose-500/10 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300 border-rose-500/25",
  },
  custom: {
    label: "Custom",
    className:
      "bg-zinc-500/10 text-zinc-700 dark:bg-zinc-500/15 dark:text-zinc-300 border-zinc-500/25",
  },
};

const UNCATEGORIZED_FOLDER_KEY = "__uncategorized__";

interface PaperNoteGroup {
  key: string;
  documentId: string | null;
  paperTitle: string;
  folderId: string | null;
  folderName: string | null;
  notes: NoteListItemResponse[];
}

function filterUserTags(tags: string[] | null | undefined): string[] {
  if (!Array.isArray(tags)) return [];
  return tags.filter((tag) => {
    const normalized = tag.trim().toLowerCase();
    return (
      normalized.length > 0 &&
      normalized !== "auto-seeded" &&
      normalized !== "#auto-seeded"
    );
  });
}

function buildReadingHref(note: NoteListItemResponse): string {
  const params = new URLSearchParams();
  if (note.document_id) params.set("doc", note.document_id);
  params.set("page", String(note.page_number || 1));
  params.set("note", note.id);
  params.set("tab", "notes");
  if (note.session_id) {
    return `/reading/${encodeURIComponent(note.session_id)}?${params.toString()}`;
  }
  return `/reading?${params.toString()}`;
}

function formatRelativeTime(isoString: string | null | undefined): string {
  if (!isoString) return "Recently";
  const timestamp = Date.parse(isoString);
  if (Number.isNaN(timestamp)) return "Recently";
  const diffSeconds = Math.max(0, Math.floor((Date.now() - timestamp) / 1000));
  if (diffSeconds < 60) return "Just now";
  const diffMinutes = Math.floor(diffSeconds / 60);
  if (diffMinutes < 60) return `${diffMinutes}m ago`;
  const diffHours = Math.floor(diffMinutes / 60);
  if (diffHours < 24) return `${diffHours}h ago`;
  const diffDays = Math.floor(diffHours / 24);
  if (diffDays < 7) return `${diffDays}d ago`;
  return new Date(timestamp).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
  });
}

function getLessonPaperCount(lesson: StudyLessonResponse): number {
  if (lesson.source_document_ids && lesson.source_document_ids.length > 0) {
    return new Set(lesson.source_document_ids.filter(Boolean)).size;
  }
  if (lesson.source_attributions && lesson.source_attributions.length > 0) {
    const uniqueDocs = new Set(
      lesson.source_attributions
        .map((attr) => attr.document_id)
        .filter((id): id is string => Boolean(id))
    );
    return uniqueDocs.size;
  }
  return 0;
}

function slugifyFilename(value: string): string {
  const slug = value
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return slug || "study-lesson";
}

function escapeLatexText(value: string): string {
  return value.replace(/([%&#_])/g, "\\$1");
}

function convertMarkdownToLatexStarter(title: string, markdown: string): string {
  const safeTitle = escapeLatexText(title.trim() || "Study Lesson Draft");
  const lines = markdown
    .replace(
      /<details>\s*<summary>([\s\S]*?)<\/summary>([\s\S]*?)<\/details>/gi,
      "$1\n\n$2"
    )
    .split("\n");

  const body = lines
    .map((line) => {
      const h1 = line.match(/^#\s+(.+)$/);
      if (h1) return `\\section{${escapeLatexText(h1[1].trim())}}`;
      const h2 = line.match(/^##\s+(.+)$/);
      if (h2) return `\\subsection{${escapeLatexText(h2[1].trim())}}`;
      const h3 = line.match(/^###\s+(.+)$/);
      if (h3) return `\\subsubsection{${escapeLatexText(h3[1].trim())}}`;
      return line;
    })
    .join("\n");

  return [
    "\\documentclass{article}",
    "\\usepackage[utf8]{inputenc}",
    "\\usepackage{amsmath,amssymb}",
    `\\title{${safeTitle}}`,
    "\\begin{document}",
    "\\maketitle",
    "",
    body,
    "",
    "\\end{document}",
  ].join("\n");
}

function exportLessonAsMarkdown(lesson: StudyLessonResponse): void {
  const blob = new Blob([lesson.markdown_content || `# ${lesson.title}\n`], {
    type: "text/markdown;charset=utf-8",
  });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `${slugifyFilename(lesson.title)}.md`;
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);
  URL.revokeObjectURL(url);
}

interface TriStateCheckboxProps {
  checked: boolean;
  indeterminate: boolean;
  onChange: () => void;
  ariaLabel: string;
}

function TriStateCheckbox({
  checked,
  indeterminate,
  onChange,
  ariaLabel,
}: TriStateCheckboxProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (inputRef.current) {
      inputRef.current.indeterminate = indeterminate;
    }
  }, [indeterminate]);

  return (
    <input
      ref={inputRef}
      type="checkbox"
      checked={checked}
      onChange={onChange}
      onClick={(e) => e.stopPropagation()}
      aria-label={ariaLabel}
      className="h-3.5 w-3.5 rounded border-hairline accent-[#cc785c] cursor-pointer shrink-0"
    />
  );
}

export function NotesLeftPanel({
  activeTab,
  onTabChange,
  notes,
  selectedNoteIds,
  onToggleNoteSelect,
  onTogglePaperSelect,
  onOpenCreateNote,
  activeLessonId,
  onSelectLesson,
  onOpenCreateLesson,
  onOpenInReading,
  onSendLessonToWriting,
  onExportLessonMarkdown,
  onLessonDeleted,
  onNoteDeleted,
  isLoadingNotes = false,
}: NotesLeftPanelProps) {
  const navigate = useNavigate();

  // Queries
  const { data: domainFolders = [] } = useFoldersListQuery();
  const { data: lessonFolders = [], isLoading: isLoadingLessonFolders } =
    useLessonFolders();
  const { data: lessons = [], isLoading: isLoadingLessons } = useStudyLessons();

  // Note mutations
  const updateNoteMutation = useUpdateNoteMutation();
  const deleteNoteMutation = useDeleteNoteMutation();

  // Lesson & Lesson Folder mutations
  const createLessonFolderMutation = useCreateLessonFolder();
  const updateLessonFolderMutation = useUpdateLessonFolder();
  const deleteLessonFolderMutation = useDeleteLessonFolder();
  const updateLessonMutation = useUpdateStudyLesson();
  const deleteLessonMutation = useDeleteStudyLesson();

  // Notes tab state
  const [noteSearch, setNoteSearch] = useState("");
  const [selectedDomainFolderId, setSelectedDomainFolderId] = useState("");
  const [collapsedPaperKeys, setCollapsedPaperKeys] = useState<Set<string>>(
    () => new Set()
  );
  const [expandedNoteId, setExpandedNoteId] = useState<string | null>(null);
  const [draftNote, setDraftNote] = useState("");
  const [refinedPreview, setRefinedPreview] = useState<string | null>(null);
  const [isRefining, setIsRefining] = useState(false);
  const [noteActionError, setNoteActionError] = useState<string | null>(null);

  // Lessons tab state
  const [lessonSearch, setLessonSearch] = useState("");
  const [collapsedLessonFolderKeys, setCollapsedLessonFolderKeys] = useState<
    Set<string>
  >(() => new Set());
  const [isCreatingFolder, setIsCreatingFolder] = useState(false);
  const [newFolderName, setNewFolderName] = useState("");
  const [renamingFolderId, setRenamingFolderId] = useState<string | null>(null);
  const [renameFolderValue, setRenameFolderValue] = useState("");
  const [openMenuLessonId, setOpenMenuLessonId] = useState<string | null>(null);
  const [moveMenuLessonId, setMoveMenuLessonId] = useState<string | null>(null);
  const [renamingLessonId, setRenamingLessonId] = useState<string | null>(null);
  const [renameLessonValue, setRenameLessonValue] = useState("");
  const [lessonActionError, setLessonActionError] = useState<string | null>(null);
  const [sendingLessonId, setSendingLessonId] = useState<string | null>(null);

  const openMenuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!openMenuLessonId) return;
    const handlePointerDown = (event: MouseEvent) => {
      if (
        openMenuRef.current &&
        !openMenuRef.current.contains(event.target as Node)
      ) {
        setOpenMenuLessonId(null);
        setMoveMenuLessonId(null);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpenMenuLessonId(null);
        setMoveMenuLessonId(null);
      }
    };
    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [openMenuLessonId]);

  // Collapse inline editor if expanded note was removed
  useEffect(() => {
    if (expandedNoteId && !notes.some((n) => n.id === expandedNoteId)) {
      setExpandedNoteId(null);
      setRefinedPreview(null);
      setNoteActionError(null);
    }
  }, [expandedNoteId, notes]);

  // Domain folder lookup & filter options
  const domainFolderNameById = useMemo(() => {
    const map = new Map<string, string>();
    for (const folder of domainFolders) {
      map.set(folder.id, folder.name);
    }
    for (const note of notes) {
      if (note.folder_id && note.folder_name && !map.has(note.folder_id)) {
        map.set(note.folder_id, note.folder_name);
      }
    }
    return map;
  }, [domainFolders, notes]);

  const domainFolderOptions = useMemo(() => {
    const entries = Array.from(domainFolderNameById.entries()).map(
      ([id, name]) => ({ id, name })
    );
    entries.sort((a, b) => a.name.localeCompare(b.name));
    return entries;
  }, [domainFolderNameById]);

  const hasUncategorizedNotes = useMemo(
    () => notes.some((n) => !n.folder_id),
    [notes]
  );

  // Filtered Notes & Flat Paper-First Grouping
  const paperGroups = useMemo<PaperNoteGroup[]>(() => {
    const needle = noteSearch.trim().toLowerCase();
    const filtered = notes.filter((note) => {
      if (selectedDomainFolderId === UNCATEGORIZED_FOLDER_KEY) {
        if (note.folder_id) return false;
      } else if (selectedDomainFolderId) {
        if (note.folder_id !== selectedDomainFolderId) return false;
      }

      if (!needle) return true;
      const folderName =
        note.folder_name ||
        (note.folder_id ? domainFolderNameById.get(note.folder_id) : "") ||
        "";
      const quoteMatch = (note.selected_text || "").toLowerCase().includes(needle);
      const memoMatch = (note.user_note || "").toLowerCase().includes(needle);
      const paperMatch = (note.document_title || "").toLowerCase().includes(needle);
      const folderMatch = folderName.toLowerCase().includes(needle);
      const tagMatch = filterUserTags(note.tags).some((tag) =>
        tag.toLowerCase().includes(needle)
      );
      return quoteMatch || memoMatch || paperMatch || folderMatch || tagMatch;
    });

    const groupsMap = new Map<string, PaperNoteGroup>();
    for (const note of filtered) {
      const key = note.document_id || "standalone";
      const existing = groupsMap.get(key);
      const resolvedFolderName =
        note.folder_name ||
        (note.folder_id ? domainFolderNameById.get(note.folder_id) ?? null : null);

      if (existing) {
        existing.notes.push(note);
        if (!existing.folderName && resolvedFolderName) {
          existing.folderName = resolvedFolderName;
          existing.folderId = note.folder_id ?? null;
        }
      } else {
        groupsMap.set(key, {
          key,
          documentId: note.document_id ?? null,
          paperTitle:
            note.document_title?.trim() ||
            (note.document_id ? "Untitled Paper" : "Standalone Notes"),
          folderId: note.folder_id ?? null,
          folderName: resolvedFolderName,
          notes: [note],
        });
      }
    }

    return Array.from(groupsMap.values());
  }, [notes, noteSearch, selectedDomainFolderId, domainFolderNameById]);

  const togglePaperCollapse = useCallback((paperKey: string) => {
    setCollapsedPaperKeys((prev) => {
      const next = new Set(prev);
      if (next.has(paperKey)) {
        next.delete(paperKey);
      } else {
        next.add(paperKey);
      }
      return next;
    });
  }, []);

  const handleToggleExpandNote = (note: NoteListItemResponse) => {
    if (expandedNoteId === note.id) {
      setExpandedNoteId(null);
      setRefinedPreview(null);
      setNoteActionError(null);
      return;
    }
    setExpandedNoteId(note.id);
    setDraftNote(note.user_note ?? "");
    setRefinedPreview(null);
    setNoteActionError(null);
  };

  const handleRefineNote = async (note: NoteListItemResponse) => {
    const trimmed = draftNote.trim();
    if (!trimmed || isRefining) return;
    setIsRefining(true);
    setNoteActionError(null);
    try {
      const res = await notesApi.refineNote({
        selected_text: note.selected_text,
        draft_note: trimmed,
      });
      setRefinedPreview(res.refined_note);
    } catch (err) {
      setNoteActionError(
        err instanceof Error ? err.message : "Could not refine note."
      );
    } finally {
      setIsRefining(false);
    }
  };

  const handleSaveNote = async (note: NoteListItemResponse) => {
    setNoteActionError(null);
    try {
      await updateNoteMutation.mutateAsync({
        noteId: note.id,
        data: {
          user_note: draftNote.trim() || null,
        },
        etag: `"v${note.version}"`,
      });
      setRefinedPreview(null);
    } catch (err) {
      const status =
        err instanceof ApiError
          ? err.status
          : (err as { status?: number } | null)?.status;
      if (status === 412) {
        setNoteActionError(
          "Version conflict (412): this note was updated elsewhere. Refresh to review the latest version."
        );
      } else {
        setNoteActionError(
          err instanceof Error ? err.message : "Failed to save note."
        );
      }
    }
  };

  const handleDeleteNote = async (noteId: string) => {
    setNoteActionError(null);
    try {
      await deleteNoteMutation.mutateAsync(noteId);
      setExpandedNoteId((prev) => (prev === noteId ? null : prev));
      setRefinedPreview(null);
      onNoteDeleted?.(noteId);
    } catch (err) {
      setNoteActionError(
        err instanceof Error ? err.message : "Failed to delete note."
      );
    }
  };

  // Lessons Tab Filtering & Grouping
  const sortedLessonFolders = useMemo(
    () =>
      [...lessonFolders].sort((a, b) => {
        if (a.display_order !== b.display_order) {
          return a.display_order - b.display_order;
        }
        return a.name.localeCompare(b.name);
      }),
    [lessonFolders]
  );

  const filteredLessons = useMemo(() => {
    const needle = lessonSearch.trim().toLowerCase();
    if (!needle) return lessons;
    return lessons.filter((lesson) => {
      const formatLabel =
        LESSON_FORMAT_BADGES[lesson.format_type]?.label.toLowerCase() ?? "";
      return (
        lesson.title.toLowerCase().includes(needle) ||
        (lesson.folder_name || "").toLowerCase().includes(needle) ||
        formatLabel.includes(needle) ||
        (lesson.markdown_content || "").toLowerCase().includes(needle)
      );
    });
  }, [lessons, lessonSearch]);

  const lessonsByFolderId = useMemo(() => {
    const knownFolderIds = new Set(sortedLessonFolders.map((f) => f.id));
    const map = new Map<string, StudyLessonResponse[]>();
    const uncategorized: StudyLessonResponse[] = [];

    for (const folder of sortedLessonFolders) {
      map.set(folder.id, []);
    }

    for (const lesson of filteredLessons) {
      if (lesson.folder_id && knownFolderIds.has(lesson.folder_id)) {
        const bucket = map.get(lesson.folder_id);
        if (bucket) bucket.push(lesson);
      } else {
        uncategorized.push(lesson);
      }
    }

    return { map, uncategorized };
  }, [sortedLessonFolders, filteredLessons]);

  const toggleLessonFolderCollapse = useCallback((folderKey: string) => {
    setCollapsedLessonFolderKeys((prev) => {
      const next = new Set(prev);
      if (next.has(folderKey)) {
        next.delete(folderKey);
      } else {
        next.add(folderKey);
      }
      return next;
    });
  }, []);

  const handleCreateFolderSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = newFolderName.trim();
    if (!trimmed || createLessonFolderMutation.isPending) return;
    setLessonActionError(null);
    try {
      await createLessonFolderMutation.mutateAsync({ name: trimmed });
      setNewFolderName("");
      setIsCreatingFolder(false);
    } catch (err) {
      setLessonActionError(
        err instanceof Error ? err.message : "Could not create folder."
      );
    }
  };

  const handleRenameFolderSubmit = async (folder: LessonFolderResponse) => {
    const trimmed = renameFolderValue.trim();
    if (!trimmed || trimmed === folder.name) {
      setRenamingFolderId(null);
      return;
    }
    setLessonActionError(null);
    try {
      await updateLessonFolderMutation.mutateAsync({
        folderId: folder.id,
        data: { name: trimmed },
      });
      setRenamingFolderId(null);
    } catch (err) {
      setLessonActionError(
        err instanceof Error ? err.message : "Could not rename folder."
      );
    }
  };

  const handleDeleteFolder = async (folderId: string) => {
    setLessonActionError(null);
    try {
      await deleteLessonFolderMutation.mutateAsync(folderId);
    } catch (err) {
      setLessonActionError(
        err instanceof Error ? err.message : "Could not delete folder."
      );
    }
  };

  const handleRenameLessonSubmit = async (lesson: StudyLessonResponse) => {
    const trimmed = renameLessonValue.trim();
    if (!trimmed || trimmed === lesson.title) {
      setRenamingLessonId(null);
      return;
    }
    setLessonActionError(null);
    try {
      await updateLessonMutation.mutateAsync({
        lessonId: lesson.id,
        data: { title: trimmed },
      });
      setRenamingLessonId(null);
    } catch (err) {
      setLessonActionError(
        err instanceof Error ? err.message : "Could not rename lesson."
      );
    }
  };

  const handleMoveLessonToFolder = async (
    lessonId: string,
    targetFolderId: string | null
  ) => {
    setLessonActionError(null);
    setOpenMenuLessonId(null);
    setMoveMenuLessonId(null);
    try {
      await updateLessonMutation.mutateAsync({
        lessonId,
        data: { folder_id: targetFolderId },
      });
    } catch (err) {
      setLessonActionError(
        err instanceof Error ? err.message : "Could not move lesson."
      );
    }
  };

  const handleExportLesson = (lesson: StudyLessonResponse) => {
    setOpenMenuLessonId(null);
    setMoveMenuLessonId(null);
    if (onExportLessonMarkdown) {
      onExportLessonMarkdown(lesson);
      return;
    }
    try {
      exportLessonAsMarkdown(lesson);
    } catch {
      setLessonActionError("Unable to export markdown file.");
    }
  };

  const handleSendLessonToWriting = async (lesson: StudyLessonResponse) => {
    setOpenMenuLessonId(null);
    setMoveMenuLessonId(null);
    setLessonActionError(null);
    if (onSendLessonToWriting) {
      await onSendLessonToWriting(lesson);
      return;
    }
    setSendingLessonId(lesson.id);
    try {
      const latexContent = convertMarkdownToLatexStarter(
        lesson.title,
        lesson.markdown_content
      );
      const draft = await draftsApi.createDraft({
        title: lesson.title,
        format: "latex",
        content: latexContent,
      });
      navigate(`/writing/${draft.id}`);
    } catch (err) {
      setLessonActionError(
        err instanceof Error
          ? err.message
          : "Failed to send lesson to Writing workspace."
      );
    } finally {
      setSendingLessonId(null);
    }
  };

  const handleDeleteLesson = async (lessonId: string) => {
    setOpenMenuLessonId(null);
    setMoveMenuLessonId(null);
    setLessonActionError(null);
    try {
      await deleteLessonMutation.mutateAsync(lessonId);
      onLessonDeleted?.(lessonId);
    } catch (err) {
      setLessonActionError(
        err instanceof Error ? err.message : "Could not delete lesson."
      );
    }
  };

  const renderLessonCard = (lesson: StudyLessonResponse) => {
    const badge =
      LESSON_FORMAT_BADGES[lesson.format_type] ?? LESSON_FORMAT_BADGES.custom;
    const isActive = activeLessonId === lesson.id;
    const isMenuOpen = openMenuLessonId === lesson.id;
    const isMoveOpen = moveMenuLessonId === lesson.id;
    const isRenaming = renamingLessonId === lesson.id;
    const paperCount = getLessonPaperCount(lesson);

    return (
      <div
        key={lesson.id}
        data-testid={`lesson-card-${lesson.id}`}
        role="button"
        tabIndex={0}
        onClick={() => {
          if (!isRenaming) onSelectLesson(lesson.id);
        }}
        onKeyDown={(e) => {
          if (isRenaming) return;
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            onSelectLesson(lesson.id);
          }
        }}
        className={cn(
          "group relative p-2.5 rounded-lg border transition-all cursor-pointer text-left",
          isActive
            ? "bg-[#cc785c]/8 dark:bg-[#cc785c]/15 border-[#cc785c]/50 shadow-2xs"
            : "bg-white dark:bg-[#1f1e1b] border-hairline/80 dark:border-[#302c26] hover:border-[#d6cfc2] dark:hover:border-[#423c34]"
        )}
      >
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0 flex-1 space-y-1">
            <div className="flex items-center gap-1.5 flex-wrap">
              <span
                className={cn(
                  "inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-sans font-medium border leading-none",
                  badge.className
                )}
              >
                {badge.label}
              </span>
            </div>

            {isRenaming ? (
              <div
                className="flex items-center gap-1 pt-0.5"
                onClick={(e) => e.stopPropagation()}
              >
                <input
                  type="text"
                  value={renameLessonValue}
                  onChange={(e) => setRenameLessonValue(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      void handleRenameLessonSubmit(lesson);
                    } else if (e.key === "Escape") {
                      setRenamingLessonId(null);
                    }
                  }}
                  aria-label="Rename lesson title"
                  autoFocus
                  className="flex-1 min-w-0 px-2 py-0.5 rounded bg-canvas dark:bg-[#141311] border border-[#cc785c] text-xs font-serif text-ink dark:text-zinc-100 outline-none"
                />
                <button
                  type="button"
                  onClick={() => void handleRenameLessonSubmit(lesson)}
                  aria-label="Save lesson title"
                  className="p-1 rounded bg-[#cc785c] text-white hover:bg-[#b86245] cursor-pointer"
                >
                  <Check className="w-3 h-3" />
                </button>
                <button
                  type="button"
                  onClick={() => setRenamingLessonId(null)}
                  aria-label="Cancel rename"
                  className="p-1 rounded text-muted hover:text-ink cursor-pointer"
                >
                  <X className="w-3 h-3" />
                </button>
              </div>
            ) : (
              <h4 className="font-serif font-medium text-[13px] leading-snug text-ink dark:text-zinc-100 line-clamp-2">
                {lesson.title}
              </h4>
            )}

            <p className="text-[11px] font-sans tabular-nums text-muted dark:text-zinc-400 truncate">
              {paperCount} {paperCount === 1 ? "paper" : "papers"} &middot;{" "}
              {formatRelativeTime(lesson.updated_at)}
            </p>
          </div>

          {/* Lesson ⋮ Actions Menu */}
          <div
            ref={isMenuOpen ? openMenuRef : null}
            className="relative shrink-0"
            onClick={(e) => e.stopPropagation()}
          >
            <button
              type="button"
              onClick={() => {
                setOpenMenuLessonId((prev) =>
                  prev === lesson.id ? null : lesson.id
                );
                setMoveMenuLessonId(null);
              }}
              aria-label={`Lesson actions for ${lesson.title}`}
              aria-haspopup="menu"
              aria-expanded={isMenuOpen}
              className={cn(
                "p-1 rounded-md text-muted hover:text-ink hover:bg-black/5 dark:hover:bg-white/5 transition-opacity cursor-pointer",
                isMenuOpen ? "opacity-100" : "opacity-60 group-hover:opacity-100"
              )}
            >
              <MoreVertical className="w-3.5 h-3.5" />
            </button>

            {isMenuOpen && (
              <div
                role="menu"
                aria-label={`Actions for ${lesson.title}`}
                className="absolute right-0 top-7 z-30 w-44 rounded-lg bg-white dark:bg-[#23211e] border border-hairline dark:border-[#38332c] shadow-lg py-1 text-xs font-sans"
              >
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setOpenMenuLessonId(null);
                    setRenameLessonValue(lesson.title);
                    setRenamingLessonId(lesson.id);
                  }}
                  className="w-full px-3 py-1.5 text-left flex items-center gap-2 text-ink dark:text-zinc-200 hover:bg-surface-soft dark:hover:bg-[#2e2b26] cursor-pointer"
                >
                  <Pencil className="w-3.5 h-3.5 text-muted" />
                  <span>Rename</span>
                </button>

                <button
                  type="button"
                  role="menuitem"
                  onClick={() =>
                    setMoveMenuLessonId((prev) =>
                      prev === lesson.id ? null : lesson.id
                    )
                  }
                  className="w-full px-3 py-1.5 text-left flex items-center justify-between gap-2 text-ink dark:text-zinc-200 hover:bg-surface-soft dark:hover:bg-[#2e2b26] cursor-pointer"
                >
                  <span className="flex items-center gap-2">
                    <FolderInput className="w-3.5 h-3.5 text-muted" />
                    <span>Move to Folder</span>
                  </span>
                  <ChevronRight
                    className={cn(
                      "w-3 h-3 text-muted transition-transform",
                      isMoveOpen && "rotate-90"
                    )}
                  />
                </button>

                {isMoveOpen && (
                  <div className="mx-2 my-1 pl-2 border-l border-hairline dark:border-[#38332c] space-y-0.5 max-h-36 overflow-y-auto">
                    <button
                      type="button"
                      onClick={() => void handleMoveLessonToFolder(lesson.id, null)}
                      className={cn(
                        "w-full px-2 py-1 rounded text-left text-[11px] flex items-center justify-between hover:bg-surface-soft dark:hover:bg-[#2e2b26] cursor-pointer",
                        lesson.folder_id === null
                          ? "font-semibold text-[#cc785c]"
                          : "text-muted-strong dark:text-zinc-300"
                      )}
                    >
                      <span className="truncate">Uncategorized</span>
                      {lesson.folder_id === null && <Check className="w-3 h-3 shrink-0" />}
                    </button>
                    {sortedLessonFolders.map((folder) => (
                      <button
                        key={folder.id}
                        type="button"
                        onClick={() =>
                          void handleMoveLessonToFolder(lesson.id, folder.id)
                        }
                        className={cn(
                          "w-full px-2 py-1 rounded text-left text-[11px] flex items-center justify-between hover:bg-surface-soft dark:hover:bg-[#2e2b26] cursor-pointer",
                          lesson.folder_id === folder.id
                            ? "font-semibold text-[#cc785c]"
                            : "text-muted-strong dark:text-zinc-300"
                        )}
                      >
                        <span className="truncate">{folder.name}</span>
                        {lesson.folder_id === folder.id && (
                          <Check className="w-3 h-3 shrink-0" />
                        )}
                      </button>
                    ))}
                  </div>
                )}

                <button
                  type="button"
                  role="menuitem"
                  onClick={() => handleExportLesson(lesson)}
                  className="w-full px-3 py-1.5 text-left flex items-center gap-2 text-ink dark:text-zinc-200 hover:bg-surface-soft dark:hover:bg-[#2e2b26] cursor-pointer"
                >
                  <Download className="w-3.5 h-3.5 text-muted" />
                  <span>Export .md</span>
                </button>

                <button
                  type="button"
                  role="menuitem"
                  disabled={sendingLessonId === lesson.id}
                  onClick={() => void handleSendLessonToWriting(lesson)}
                  className="w-full px-3 py-1.5 text-left flex items-center gap-2 text-ink dark:text-zinc-200 hover:bg-surface-soft dark:hover:bg-[#2e2b26] disabled:opacity-50 cursor-pointer"
                >
                  <PenTool className="w-3.5 h-3.5 text-muted" />
                  <span>Send to Writing</span>
                </button>

                <div className="my-1 border-t border-hairline dark:border-[#38332c]" />

                <button
                  type="button"
                  role="menuitem"
                  onClick={() => void handleDeleteLesson(lesson.id)}
                  className="w-full px-3 py-1.5 text-left flex items-center gap-2 text-rose-600 dark:text-rose-400 hover:bg-rose-500/10 cursor-pointer"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  <span>Delete</span>
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
    );
  };

  return (
    <aside
      aria-label="Study Studio Left Panel"
      className="flex flex-col h-full bg-canvas dark:bg-[#181715] border-r border-hairline dark:border-[#2b2824] overflow-hidden font-sans text-xs"
    >
      {/* Top Segmented Switch + Contextual + New CTA */}
      <div className="px-3.5 py-2.5 border-b border-hairline dark:border-[#2b2824] flex items-center justify-between gap-2 shrink-0 bg-surface-soft/40 dark:bg-[#1a1917]">
        <div
          role="tablist"
          aria-label="Study Studio sections"
          className="inline-flex items-center p-0.5 rounded-lg bg-[#efeae1] dark:bg-[#24221e] border border-hairline/80 dark:border-[#332f29]"
        >
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "notes"}
            onClick={() => onTabChange("notes")}
            className={cn(
              "px-2.5 py-1 rounded-md text-xs font-sans font-medium tabular-nums transition-all cursor-pointer",
              activeTab === "notes"
                ? "bg-white dark:bg-[#312d27] text-ink dark:text-zinc-100 shadow-2xs"
                : "text-muted hover:text-ink dark:hover:text-zinc-200"
            )}
          >
            Notes ({notes.length})
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "lessons"}
            onClick={() => onTabChange("lessons")}
            className={cn(
              "px-2.5 py-1 rounded-md text-xs font-sans font-medium tabular-nums transition-all cursor-pointer",
              activeTab === "lessons"
                ? "bg-white dark:bg-[#312d27] text-ink dark:text-zinc-100 shadow-2xs"
                : "text-muted hover:text-ink dark:hover:text-zinc-200"
            )}
          >
            Lessons ({lessons.length})
          </button>
        </div>

        <button
          type="button"
          onClick={activeTab === "notes" ? onOpenCreateNote : onOpenCreateLesson}
          aria-label={activeTab === "notes" ? "New Note" : "New Lesson"}
          title={activeTab === "notes" ? "New Note" : "New Lesson"}
          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-[#cc785c] hover:bg-[#b86245] text-white text-xs font-sans font-medium shadow-2xs transition-colors cursor-pointer shrink-0"
        >
          <Plus className="w-3.5 h-3.5" />
          <span>New</span>
        </button>
      </div>

      {/* ================================================================= */}
      {/* NOTES TAB (Raw Evidence — Paper-First Flat Groups + Inline Editor) */}
      {/* ================================================================= */}
      {activeTab === "notes" && (
        <div
          role="tabpanel"
          aria-label="Notes"
          className="flex-1 flex flex-col min-h-0 overflow-hidden"
        >
          {/* Compact Search + Domain Folder Filter */}
          <div className="px-3.5 py-2.5 border-b border-hairline/70 dark:border-[#2b2824] flex items-center gap-2 shrink-0 bg-canvas dark:bg-[#181715]">
            <div className="relative flex-1 min-w-0">
              <Search className="w-3.5 h-3.5 text-muted absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="text"
                value={noteSearch}
                onChange={(e) => setNoteSearch(e.target.value)}
                placeholder="Search notes & quotes..."
                aria-label="Search notes and quotes"
                className="w-full pl-8 pr-2.5 py-1.5 rounded-lg bg-white dark:bg-[#141311] border border-hairline dark:border-[#302c26] focus:border-[#cc785c] outline-none text-xs font-sans text-ink dark:text-zinc-100 placeholder:text-muted/70"
              />
            </div>

            <select
              value={selectedDomainFolderId}
              onChange={(e) => setSelectedDomainFolderId(e.target.value)}
              aria-label="Filter by domain folder"
              className="max-w-[140px] px-2 py-1.5 rounded-lg bg-white dark:bg-[#141311] border border-hairline dark:border-[#302c26] focus:border-[#cc785c] outline-none text-xs font-sans text-ink dark:text-zinc-200 cursor-pointer shrink-0"
            >
              <option value="">All Folders</option>
              {domainFolderOptions.map((folder) => (
                <option key={folder.id} value={folder.id}>
                  {folder.name}
                </option>
              ))}
              {hasUncategorizedNotes && (
                <option value={UNCATEGORIZED_FOLDER_KEY}>Uncategorized</option>
              )}
            </select>
          </div>

          {/* Paper-First Collapsible Groups */}
          <div className="flex-1 overflow-y-auto px-3 py-3 space-y-3">
            {isLoadingNotes ? (
              <div className="space-y-2.5 py-2">
                <div className="h-20 rounded-xl bg-surface-soft/70 dark:bg-[#201e1b] animate-pulse" />
                <div className="h-20 rounded-xl bg-surface-soft/70 dark:bg-[#201e1b] animate-pulse" />
              </div>
            ) : paperGroups.length === 0 ? (
              <div className="text-center py-12 px-4 space-y-2.5">
                <BookOpen className="w-7 h-7 text-muted/40 mx-auto" />
                <div className="space-y-1">
                  <h3 className="font-serif font-medium text-sm text-ink dark:text-zinc-200">
                    {noteSearch.trim() || selectedDomainFolderId
                      ? "No matching notes"
                      : "No research notes yet"}
                  </h3>
                  <p className="text-xs text-muted max-w-xs mx-auto leading-relaxed">
                    {noteSearch.trim() || selectedDomainFolderId
                      ? "Try adjusting your search query or Domain Folder filter."
                      : "Highlight passages while reading papers or create a manual note to build your evidence library."}
                  </p>
                </div>
              </div>
            ) : (
              paperGroups.map((group) => {
                const isCollapsed = collapsedPaperKeys.has(group.key);
                const groupNoteIds = group.notes.map((n) => n.id);
                const selectedInGroupCount = groupNoteIds.filter((id) =>
                  selectedNoteIds.has(id)
                ).length;
                const allSelected =
                  groupNoteIds.length > 0 &&
                  selectedInGroupCount === groupNoteIds.length;
                const someSelected =
                  selectedInGroupCount > 0 &&
                  selectedInGroupCount < groupNoteIds.length;

                return (
                  <section
                    key={group.key}
                    data-testid={`paper-group-${group.key}`}
                    className="rounded-xl bg-surface-soft/45 dark:bg-[#1c1b18] border border-hairline/80 dark:border-[#2d2924] overflow-hidden"
                  >
                    {/* Paper Header Row */}
                    <div
                      onClick={() => togglePaperCollapse(group.key)}
                      className="px-2.5 py-2 flex items-center gap-2 cursor-pointer hover:bg-surface-soft/80 dark:hover:bg-[#24221e] transition-colors select-none"
                    >
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          togglePaperCollapse(group.key);
                        }}
                        aria-label={
                          isCollapsed
                            ? `Expand ${group.paperTitle}`
                            : `Collapse ${group.paperTitle}`
                        }
                        className="p-0.5 text-muted hover:text-ink cursor-pointer shrink-0"
                      >
                        {isCollapsed ? (
                          <ChevronRight className="w-3.5 h-3.5" />
                        ) : (
                          <ChevronDown className="w-3.5 h-3.5" />
                        )}
                      </button>

                      <TriStateCheckbox
                        checked={allSelected}
                        indeterminate={someSelected}
                        onChange={() => onTogglePaperSelect(groupNoteIds)}
                        ariaLabel={`Select all notes in ${group.paperTitle}`}
                      />

                      <FileText className="w-3.5 h-3.5 text-[#cc785c] shrink-0" />

                      <span className="flex-1 min-w-0 font-serif font-medium text-xs text-ink dark:text-zinc-100 truncate">
                        {group.paperTitle}
                      </span>

                      {group.folderName && (
                        <span className="px-1.5 py-0.5 rounded-md text-[10px] font-sans bg-[#efeae1] dark:bg-[#2a2722] text-muted-strong dark:text-zinc-300 border border-hairline/60 dark:border-[#38332c] truncate max-w-[110px] shrink-0">
                          {group.folderName}
                        </span>
                      )}

                      <span className="px-1.5 py-0.5 rounded-full text-[10px] font-sans font-medium tabular-nums bg-white dark:bg-[#262420] text-muted dark:text-zinc-400 border border-hairline/60 dark:border-[#38332c] shrink-0">
                        {group.notes.length}
                      </span>
                    </div>

                    {/* Note Rows */}
                    {!isCollapsed && (
                      <div className="px-2 pb-2 space-y-1.5">
                        {group.notes.map((note) => {
                          const isSelected = selectedNoteIds.has(note.id);
                          const isExpanded = expandedNoteId === note.id;
                          const accentColor: HighlightColor =
                            note.highlight_color || "amber";
                          const userTags = filterUserTags(note.tags);

                          return (
                            <article
                              key={note.id}
                              data-testid={`note-row-${note.id}`}
                              className={cn(
                                "rounded-lg bg-white dark:bg-[#1f1e1b] border transition-all",
                                isExpanded
                                  ? "border-[#cc785c]/60 shadow-xs"
                                  : isSelected
                                    ? "border-[#cc785c]/45 bg-[#cc785c]/[0.03]"
                                    : "border-hairline/75 dark:border-[#302c26] hover:border-[#d6cfc2] dark:hover:border-[#423c34]"
                              )}
                            >
                              {/* Clickable Note Summary Row */}
                              <div
                                data-testid={`note-row-body-${note.id}`}
                                role="button"
                                tabIndex={0}
                                aria-expanded={isExpanded}
                                onClick={() => handleToggleExpandNote(note)}
                                onKeyDown={(e) => {
                                  if (e.key === "Enter" || e.key === " ") {
                                    e.preventDefault();
                                    handleToggleExpandNote(note);
                                  }
                                }}
                                className="flex items-stretch gap-2 p-2.5 cursor-pointer"
                              >
                                <div className="pt-0.5 shrink-0">
                                  <input
                                    type="checkbox"
                                    data-testid={`note-checkbox-${note.id}`}
                                    checked={isSelected}
                                    onChange={() => onToggleNoteSelect(note.id)}
                                    onClick={(e) => e.stopPropagation()}
                                    aria-label={`Select note from ${group.paperTitle}`}
                                    className="h-3.5 w-3.5 rounded border-hairline accent-[#cc785c] cursor-pointer"
                                  />
                                </div>

                                {/* Read-only 2.5px Left Accent Bar */}
                                <span
                                  data-testid="note-accent-bar"
                                  style={{ width: "2.5px" }}
                                  className={cn(
                                    "shrink-0 rounded-full",
                                    HIGHLIGHT_BAR_COLORS[accentColor] ??
                                      HIGHLIGHT_BAR_COLORS.amber
                                  )}
                                />

                                <div className="flex-1 min-w-0 space-y-1.5">
                                  <p
                                    className={cn(
                                      "font-serif italic text-xs leading-relaxed text-ink dark:text-zinc-100",
                                      isExpanded ? "line-clamp-5" : "line-clamp-2"
                                    )}
                                  >
                                    &ldquo;{note.selected_text}&rdquo;
                                  </p>

                                  {!isExpanded &&
                                    note.user_note &&
                                    note.user_note.trim().length > 0 && (
                                      <p className="font-sans text-xs leading-relaxed text-muted-strong dark:text-zinc-300 line-clamp-2">
                                        {note.user_note}
                                      </p>
                                    )}

                                  <div className="flex items-center flex-wrap gap-1.5 pt-0.5">
                                    <span className="inline-flex items-center px-1.5 py-0.5 rounded font-sans tabular-nums text-[10px] font-medium bg-[#f5f1ea] dark:bg-[#282622] text-muted-strong dark:text-zinc-300 border border-hairline/50 dark:border-[#38332c]">
                                      p.{note.page_number}
                                    </span>

                                    {note.is_source_detached && (
                                      <span className="px-1.5 py-0.5 rounded text-[10px] font-sans bg-amber-500/10 text-amber-700 dark:text-amber-400">
                                        Detached
                                      </span>
                                    )}

                                    {userTags.length > 0 && (
                                      <div
                                        data-testid="note-tags-row"
                                        className="flex flex-wrap items-center gap-1"
                                      >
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
                                  </div>
                                </div>
                              </div>

                              {/* Inline Accordion Editor */}
                              {isExpanded && (
                                <div
                                  data-testid={`inline-note-editor-${note.id}`}
                                  onClick={(e) => e.stopPropagation()}
                                  className="px-3 pb-3 pt-2 border-t border-hairline/70 dark:border-[#2e2a25] space-y-2.5 bg-surface-soft/30 dark:bg-[#1a1916] rounded-b-lg"
                                >
                                  <div className="space-y-1">
                                    <label
                                      htmlFor={`inline-note-textarea-${note.id}`}
                                      className="block text-[11px] font-sans font-medium text-muted-strong dark:text-zinc-300"
                                    >
                                      Personal Note
                                    </label>
                                    <textarea
                                      id={`inline-note-textarea-${note.id}`}
                                      value={draftNote}
                                      onChange={(e) => setDraftNote(e.target.value)}
                                      rows={3}
                                      placeholder="Write your reflection or takeaway..."
                                      className="w-full p-2 rounded-lg bg-white dark:bg-[#141311] border border-hairline dark:border-[#332f29] focus:border-[#cc785c] outline-none resize-y text-xs font-sans text-ink dark:text-zinc-100 leading-relaxed"
                                    />
                                  </div>

                                  {refinedPreview !== null && (
                                    <div
                                      data-testid="inline-refine-preview"
                                      className="p-2.5 rounded-lg bg-[#cc785c]/8 dark:bg-[#cc785c]/15 border border-[#cc785c]/35 space-y-2"
                                    >
                                      <p className="text-xs font-sans text-ink dark:text-zinc-100 leading-relaxed whitespace-pre-wrap">
                                        {refinedPreview}
                                      </p>
                                      <div className="flex items-center justify-end gap-1.5">
                                        <button
                                          type="button"
                                          onClick={() => setRefinedPreview(null)}
                                          className="px-2 py-1 rounded-md text-[11px] font-sans font-medium text-muted hover:text-ink dark:hover:text-zinc-200 cursor-pointer"
                                        >
                                          Discard
                                        </button>
                                        <button
                                          type="button"
                                          onClick={() => {
                                            setDraftNote(refinedPreview);
                                            setRefinedPreview(null);
                                          }}
                                          className="px-2.5 py-1 rounded-md text-[11px] font-sans font-medium bg-[#cc785c] hover:bg-[#b86245] text-white cursor-pointer"
                                        >
                                          Accept
                                        </button>
                                      </div>
                                    </div>
                                  )}

                                  {noteActionError && (
                                    <div
                                      role="alert"
                                      className="p-2 rounded-md bg-rose-500/10 border border-rose-500/30 text-[11px] font-sans text-rose-700 dark:text-rose-300"
                                    >
                                      {noteActionError}
                                    </div>
                                  )}

                                  <div className="flex items-center justify-between gap-2 flex-wrap pt-0.5">
                                    <div className="flex items-center gap-1.5">
                                      <button
                                        type="button"
                                        onClick={() => void handleRefineNote(note)}
                                        disabled={!draftNote.trim() || isRefining}
                                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-[11px] font-sans font-medium bg-white dark:bg-[#262420] border border-hairline dark:border-[#38332c] text-ink dark:text-zinc-200 hover:border-[#cc785c]/60 disabled:opacity-40 cursor-pointer transition-colors"
                                      >
                                        {isRefining ? (
                                          <Loader2 className="w-3 h-3 animate-spin" />
                                        ) : (
                                          <Sparkles className="w-3 h-3 text-[#cc785c]" />
                                        )}
                                        <span>Refine</span>
                                      </button>

                                      <Link
                                        to={buildReadingHref(note)}
                                        onClick={(e) => {
                                          if (onOpenInReading) {
                                            e.preventDefault();
                                            onOpenInReading(note);
                                          }
                                        }}
                                        className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-sans font-medium text-muted-strong dark:text-zinc-300 hover:text-[#cc785c] transition-colors"
                                      >
                                        <span>Open in Reading</span>
                                        <ArrowUpRight className="w-3 h-3" />
                                      </Link>
                                    </div>

                                    <div className="flex items-center gap-1.5">
                                      <button
                                        type="button"
                                        onClick={() => void handleDeleteNote(note.id)}
                                        disabled={deleteNoteMutation.isPending}
                                        className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-sans font-medium text-rose-600 dark:text-rose-400 hover:bg-rose-500/10 disabled:opacity-40 cursor-pointer transition-colors"
                                      >
                                        <Trash2 className="w-3 h-3" />
                                        <span>Delete</span>
                                      </button>

                                      <button
                                        type="button"
                                        onClick={() => void handleSaveNote(note)}
                                        disabled={updateNoteMutation.isPending}
                                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-[11px] font-sans font-medium bg-[#cc785c] hover:bg-[#b86245] text-white disabled:opacity-40 cursor-pointer transition-colors"
                                      >
                                        <Check className="w-3 h-3" />
                                        <span>
                                          {updateNoteMutation.isPending
                                            ? "Saving..."
                                            : "Save"}
                                        </span>
                                      </button>
                                    </div>
                                  </div>
                                </div>
                              )}
                            </article>
                          );
                        })}
                      </div>
                    )}
                  </section>
                );
              })
            )}
          </div>
        </div>
      )}

      {/* ================================================================= */}
      {/* LESSONS TAB (Synthesized Knowledge — Folder Tree + Format Badges) */}
      {/* ================================================================= */}
      {activeTab === "lessons" && (
        <div
          role="tabpanel"
          aria-label="Lessons"
          className="flex-1 flex flex-col min-h-0 overflow-hidden"
        >
          {/* Search Lessons + + Folder Button */}
          <div className="px-3.5 py-2.5 border-b border-hairline/70 dark:border-[#2b2824] space-y-2 shrink-0 bg-canvas dark:bg-[#181715]">
            <div className="flex items-center gap-2">
              <div className="relative flex-1 min-w-0">
                <Search className="w-3.5 h-3.5 text-muted absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  type="text"
                  value={lessonSearch}
                  onChange={(e) => setLessonSearch(e.target.value)}
                  placeholder="Search lessons..."
                  aria-label="Search lessons"
                  className="w-full pl-8 pr-2.5 py-1.5 rounded-lg bg-white dark:bg-[#141311] border border-hairline dark:border-[#302c26] focus:border-[#cc785c] outline-none text-xs font-sans text-ink dark:text-zinc-100 placeholder:text-muted/70"
                />
              </div>

              <button
                type="button"
                onClick={() => {
                  setIsCreatingFolder((prev) => !prev);
                  setNewFolderName("");
                  setLessonActionError(null);
                }}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-white dark:bg-[#23211d] border border-hairline dark:border-[#332f29] hover:border-[#cc785c]/60 text-xs font-sans font-medium text-ink dark:text-zinc-200 cursor-pointer shrink-0 transition-colors"
              >
                <FolderPlus className="w-3.5 h-3.5 text-[#cc785c]" />
                <span>+ Folder</span>
              </button>
            </div>

            {/* Inline Folder Creation Input */}
            {isCreatingFolder && (
              <form
                onSubmit={(e) => void handleCreateFolderSubmit(e)}
                className="flex items-center gap-1.5"
              >
                <input
                  type="text"
                  value={newFolderName}
                  onChange={(e) => setNewFolderName(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Escape") {
                      setIsCreatingFolder(false);
                      setNewFolderName("");
                    }
                  }}
                  placeholder="Folder name..."
                  aria-label="New folder name"
                  autoFocus
                  className="flex-1 min-w-0 px-2.5 py-1 rounded-lg bg-white dark:bg-[#141311] border border-[#cc785c]/60 outline-none text-xs font-sans text-ink dark:text-zinc-100 placeholder:text-muted/70"
                />
                <button
                  type="submit"
                  disabled={
                    !newFolderName.trim() || createLessonFolderMutation.isPending
                  }
                  className="px-2.5 py-1 rounded-lg bg-[#cc785c] hover:bg-[#b86245] text-white text-xs font-sans font-medium disabled:opacity-40 cursor-pointer"
                >
                  Create
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setIsCreatingFolder(false);
                    setNewFolderName("");
                  }}
                  aria-label="Cancel folder creation"
                  className="p-1 rounded-lg text-muted hover:text-ink cursor-pointer"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </form>
            )}

            {lessonActionError && (
              <div
                role="alert"
                className="p-2 rounded-lg bg-rose-500/10 border border-rose-500/30 text-[11px] font-sans text-rose-700 dark:text-rose-300"
              >
                {lessonActionError}
              </div>
            )}
          </div>

          {/* Collapsible Folder Sections */}
          <div className="flex-1 overflow-y-auto px-3 py-3 space-y-3">
            {isLoadingLessons || isLoadingLessonFolders ? (
              <div className="space-y-2.5 py-2">
                <div className="h-16 rounded-xl bg-surface-soft/70 dark:bg-[#201e1b] animate-pulse" />
                <div className="h-16 rounded-xl bg-surface-soft/70 dark:bg-[#201e1b] animate-pulse" />
              </div>
            ) : (
              <>
                {sortedLessonFolders.map((folder) => {
                  const folderLessons = lessonsByFolderId.map.get(folder.id) ?? [];
                  if (lessonSearch.trim() && folderLessons.length === 0) {
                    return null;
                  }
                  const isCollapsed = collapsedLessonFolderKeys.has(folder.id);
                  const isRenaming = renamingFolderId === folder.id;

                  return (
                    <section
                      key={folder.id}
                      data-testid={`lesson-folder-${folder.id}`}
                      className="rounded-xl bg-surface-soft/45 dark:bg-[#1c1b18] border border-hairline/80 dark:border-[#2d2924]"
                    >
                      <div
                        onClick={() => {
                          if (!isRenaming) toggleLessonFolderCollapse(folder.id);
                        }}
                        className="group/folder px-2.5 py-2 flex items-center gap-2 cursor-pointer hover:bg-surface-soft/80 dark:hover:bg-[#24221e] transition-colors rounded-t-xl select-none"
                      >
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            toggleLessonFolderCollapse(folder.id);
                          }}
                          aria-label={
                            isCollapsed
                              ? `Expand folder ${folder.name}`
                              : `Collapse folder ${folder.name}`
                          }
                          className="p-0.5 text-muted hover:text-ink cursor-pointer shrink-0"
                        >
                          {isCollapsed ? (
                            <ChevronRight className="w-3.5 h-3.5" />
                          ) : (
                            <ChevronDown className="w-3.5 h-3.5" />
                          )}
                        </button>

                        {isCollapsed ? (
                          <Folder className="w-3.5 h-3.5 text-[#cc785c] shrink-0" />
                        ) : (
                          <FolderOpen className="w-3.5 h-3.5 text-[#cc785c] shrink-0" />
                        )}

                        {isRenaming ? (
                          <div
                            className="flex-1 flex items-center gap-1 min-w-0"
                            onClick={(e) => e.stopPropagation()}
                          >
                            <input
                              type="text"
                              value={renameFolderValue}
                              onChange={(e) => setRenameFolderValue(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === "Enter") {
                                  e.preventDefault();
                                  void handleRenameFolderSubmit(folder);
                                } else if (e.key === "Escape") {
                                  setRenamingFolderId(null);
                                }
                              }}
                              aria-label={`Rename folder ${folder.name} input`}
                              autoFocus
                              className="flex-1 min-w-0 px-2 py-0.5 rounded bg-white dark:bg-[#141311] border border-[#cc785c] text-xs font-sans text-ink dark:text-zinc-100 outline-none"
                            />
                            <button
                              type="button"
                              onClick={() => void handleRenameFolderSubmit(folder)}
                              aria-label="Save folder name"
                              className="p-1 rounded bg-[#cc785c] text-white cursor-pointer"
                            >
                              <Check className="w-3 h-3" />
                            </button>
                            <button
                              type="button"
                              onClick={() => setRenamingFolderId(null)}
                              aria-label="Cancel folder rename"
                              className="p-1 rounded text-muted hover:text-ink cursor-pointer"
                            >
                              <X className="w-3 h-3" />
                            </button>
                          </div>
                        ) : (
                          <>
                            <span className="flex-1 min-w-0 font-sans font-semibold text-xs text-ink dark:text-zinc-100 truncate">
                              {folder.name}
                            </span>

                            <div
                              className="flex items-center gap-0.5 opacity-60 sm:opacity-0 group-hover/folder:opacity-100 focus-within:opacity-100 transition-opacity"
                              onClick={(e) => e.stopPropagation()}
                            >
                              <button
                                type="button"
                                onClick={() => {
                                  setRenameFolderValue(folder.name);
                                  setRenamingFolderId(folder.id);
                                }}
                                aria-label={`Rename folder ${folder.name}`}
                                title="Rename folder"
                                className="p-1 rounded text-muted hover:text-ink hover:bg-black/5 dark:hover:bg-white/5 cursor-pointer"
                              >
                                <Pencil className="w-3 h-3" />
                              </button>
                              <button
                                type="button"
                                onClick={() => void handleDeleteFolder(folder.id)}
                                aria-label={`Delete folder ${folder.name}`}
                                title="Delete folder"
                                className="p-1 rounded text-muted hover:text-rose-500 hover:bg-rose-500/10 cursor-pointer"
                              >
                                <Trash2 className="w-3 h-3" />
                              </button>
                            </div>

                            <span className="px-1.5 py-0.5 rounded-full text-[10px] font-sans font-medium tabular-nums bg-white dark:bg-[#262420] text-muted dark:text-zinc-400 border border-hairline/60 dark:border-[#38332c] shrink-0">
                              {folderLessons.length}
                            </span>
                          </>
                        )}
                      </div>

                      {!isCollapsed && (
                        <div className="px-2 pb-2 space-y-1.5">
                          {folderLessons.length === 0 ? (
                            <p className="px-2 py-2 text-[11px] font-sans text-muted/80 italic">
                              No lessons in this folder yet.
                            </p>
                          ) : (
                            folderLessons.map(renderLessonCard)
                          )}
                        </div>
                      )}
                    </section>
                  );
                })}

                {/* Implicit Uncategorized Group */}
                {(!lessonSearch.trim() ||
                  lessonsByFolderId.uncategorized.length > 0) && (
                  <section
                    data-testid="lesson-folder-uncategorized"
                    className="rounded-xl bg-surface-soft/45 dark:bg-[#1c1b18] border border-hairline/80 dark:border-[#2d2924]"
                  >
                    <div
                      onClick={() =>
                        toggleLessonFolderCollapse(UNCATEGORIZED_FOLDER_KEY)
                      }
                      className="px-2.5 py-2 flex items-center gap-2 cursor-pointer hover:bg-surface-soft/80 dark:hover:bg-[#24221e] transition-colors rounded-t-xl select-none"
                    >
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          toggleLessonFolderCollapse(UNCATEGORIZED_FOLDER_KEY);
                        }}
                        aria-label={
                          collapsedLessonFolderKeys.has(UNCATEGORIZED_FOLDER_KEY)
                            ? "Expand Uncategorized"
                            : "Collapse Uncategorized"
                        }
                        className="p-0.5 text-muted hover:text-ink cursor-pointer shrink-0"
                      >
                        {collapsedLessonFolderKeys.has(UNCATEGORIZED_FOLDER_KEY) ? (
                          <ChevronRight className="w-3.5 h-3.5" />
                        ) : (
                          <ChevronDown className="w-3.5 h-3.5" />
                        )}
                      </button>

                      <Layers className="w-3.5 h-3.5 text-muted shrink-0" />

                      <span className="flex-1 min-w-0 font-sans font-semibold text-xs text-ink dark:text-zinc-200 truncate">
                        Uncategorized
                      </span>

                      <span className="px-1.5 py-0.5 rounded-full text-[10px] font-sans font-medium tabular-nums bg-white dark:bg-[#262420] text-muted dark:text-zinc-400 border border-hairline/60 dark:border-[#38332c] shrink-0">
                        {lessonsByFolderId.uncategorized.length}
                      </span>
                    </div>

                    {!collapsedLessonFolderKeys.has(UNCATEGORIZED_FOLDER_KEY) && (
                      <div className="px-2 pb-2 space-y-1.5">
                        {lessonsByFolderId.uncategorized.length === 0 ? (
                          <p className="px-2 py-2 text-[11px] font-sans text-muted/80 italic">
                            Saved lessons without a folder appear here.
                          </p>
                        ) : (
                          lessonsByFolderId.uncategorized.map(renderLessonCard)
                        )}
                      </div>
                    )}
                  </section>
                )}

                {lessonSearch.trim() && filteredLessons.length === 0 && (
                  <div className="text-center py-10 px-4 space-y-1.5">
                    <h3 className="font-serif font-medium text-sm text-ink dark:text-zinc-200">
                      No matching lessons
                    </h3>
                    <p className="text-xs text-muted">
                      Try a different title, format, or keyword.
                    </p>
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      )}
    </aside>
  );
}
