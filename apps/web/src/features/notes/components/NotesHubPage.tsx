import { useState, useMemo, useCallback, useEffect, useRef } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  StickyNote,
  Search,
  Sparkles,
  Copy,
  Check,
  PenTool,
  ExternalLink,
  BookOpen,
  AlertCircle,
  RefreshCw,
  ChevronDown,
  ChevronRight,
  Quote,
  Tag,
  X,
  Plus,
  Download,
  Wand2,
  FolderOpen,
  FileText,
  Loader2,
  SlidersHorizontal,
  ArrowUpRight,
  Eye,
} from "lucide-react";
import {
  useNotesList,
  useSynthesizeNotesMutation,
  useCreateNoteMutation,
  useUpdateNoteMutation,
  useAutoSeedNotesMutation,
} from "../hooks/useNotesQuery";
import { notesApi, type HighlightColor } from "../api/notesApi";
import { useFoldersListQuery } from "@/features/library/hooks/useFolderQueries";
import { useAllPersistentDocuments } from "@/features/documents/hooks/useDocumentQueries";
import { draftsApi } from "@/features/writing/api/draftsApi";
import { sessionsApi } from "@/features/sessions/api/sessionsApi";
import { MobileDashboardHeader } from "@/features/dashboard/components/MobileDashboardHeader";
import {
  useDashboardStore,
  type ReasoningEffortLevel,
} from "@/features/dashboard/stores/useDashboardStore";
import { useReaderStore } from "@/features/reader/stores/useReaderStore";
import { ReasoningPopover } from "@/features/dashboard/components/ReasoningPopover";
import { AcademicMarkdownRenderer } from "@/components/shared/AcademicMarkdownRenderer";
import {
  ModelSelectorPopover,
  getModelDisplayName,
} from "@/components/shared/ModelSelectorPopover";
import { HIGHLIGHT_SWATCHES } from "@/features/reader/components/ScholarSelectionMenu";
import { ApiError } from "@/lib/api-client";
import { PaperCombobox, type PaperOption } from "./PaperCombobox";
import { CreateNoteDialog } from "./CreateNoteDialog";
import { NoteDetailModal } from "./NoteDetailModal";
import type { BoundingBox } from "@/types/api";
import type { CitationBadgeData } from "@/types/dashboard";
import type {
  InteractiveBadgeResponse,
  NoteListItemResponse,
  NoteSynthesisMode,
  NoteSynthesisResponse,
} from "@/types/note";
import { cn } from "@/lib/utils";

const SPLIT_RATIO_STORAGE_KEY = "verischolar.notes.splitRatio";
const LAST_SYNTHESIS_STORAGE_KEY = "verischolar.notes.lastSynthesis";
const DEFAULT_SPLIT_RATIO = 44;
const MIN_SPLIT_RATIO = 28;
const MAX_SPLIT_RATIO = 72;
const NOTES_PER_PAGE = 300;
const STANDALONE_PROJECT_KEY = "standalone";
const STANDALONE_PROJECT_TITLE = "Standalone / Library Notes";

const CARD_ACCENT_BORDER: Record<HighlightColor, string> = {
  amber: "border-l-4 border-l-amber-400",
  emerald: "border-l-4 border-l-emerald-400",
  sky: "border-l-4 border-l-sky-400",
  rose: "border-l-4 border-l-rose-400",
};

function clampSplitRatio(value: number): number {
  if (!Number.isFinite(value)) return DEFAULT_SPLIT_RATIO;
  return Math.min(MAX_SPLIT_RATIO, Math.max(MIN_SPLIT_RATIO, value));
}

function readStoredSplitRatio(): number {
  try {
    const raw = localStorage.getItem(SPLIT_RATIO_STORAGE_KEY);
    if (!raw) return DEFAULT_SPLIT_RATIO;
    return clampSplitRatio(parseFloat(raw));
  } catch {
    return DEFAULT_SPLIT_RATIO;
  }
}

function persistSplitRatio(value: number): void {
  try {
    localStorage.setItem(SPLIT_RATIO_STORAGE_KEY, String(Math.round(value * 10) / 10));
  } catch {
    // Ignore storage failures
  }
}

function readStoredSynthesis(): NoteSynthesisResponse | null {
  try {
    const raw = sessionStorage.getItem(LAST_SYNTHESIS_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as NoteSynthesisResponse;
    if (parsed && typeof parsed.markdown_content === "string") {
      return parsed;
    }
    return null;
  } catch {
    return null;
  }
}

function slugifyFilename(value: string): string {
  const slug = value
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return slug || "synthesized-notes";
}

interface SynthesisModeOption {
  id: NoteSynthesisMode;
  label: string;
  description: string;
}

const SYNTHESIS_MODES: SynthesisModeOption[] = [
  {
    id: "concept_lesson",
    label: "Study Guide",
    description:
      "Structured conceptual breakdown with step-by-step explanations and formula intuition.",
  },
  {
    id: "literature_review",
    label: "Literature Review",
    description:
      "Comparative synthesis of methodologies, baselines, and empirical findings across papers.",
  },
  {
    id: "research_gap",
    label: "Research Gaps",
    description:
      "Critical analysis of unresolved limitations, contradictions, and open future directions.",
  },
  {
    id: "active_recall_quiz",
    label: "Active Recall",
    description:
      "Self-testing flashcards and Socratic Q&A prompts grounded in your highlights.",
  },
  {
    id: "lab_brief",
    label: "Lab Brief",
    description:
      "Actionable implementation checklist, hyperparameters, and reproduction notes.",
  },
];

function getReasoningLabel(effort: ReasoningEffortLevel): string {
  switch (effort) {
    case "light":
    case "off":
      return "Light";
    case "low":
    case "medium":
      return "Medium";
    case "high":
      return "High";
    case "extra_high":
      return "Extra High";
    default:
      return "Medium";
  }
}

type MarkdownBlockSegment =
  | { kind: "markdown"; content: string }
  | { kind: "details"; summary: string; body: string };

function splitMarkdownWithDetails(rawMarkdown: string): MarkdownBlockSegment[] {
  const detailsRegex = /<details>\s*<summary>([\s\S]*?)<\/summary>([\s\S]*?)<\/details>/gi;
  const segments: MarkdownBlockSegment[] = [];
  let lastIndex = 0;

  for (const match of rawMarkdown.matchAll(detailsRegex)) {
    const matchIndex = match.index ?? 0;
    if (matchIndex > lastIndex) {
      const textBefore = rawMarkdown.slice(lastIndex, matchIndex).trim();
      if (textBefore) {
        segments.push({ kind: "markdown", content: textBefore });
      }
    }
    segments.push({
      kind: "details",
      summary: (match[1] ?? "Show answer").trim(),
      body: (match[2] ?? "").trim(),
    });
    lastIndex = matchIndex + match[0].length;
  }

  if (lastIndex < rawMarkdown.length) {
    const tail = rawMarkdown.slice(lastIndex).trim();
    if (tail) {
      segments.push({ kind: "markdown", content: tail });
    }
  }

  return segments.length > 0 ? segments : [{ kind: "markdown", content: rawMarkdown }];
}

function replaceBadgeTokensWithCitations(
  markdown: string,
  badges: InteractiveBadgeResponse[]
): string {
  return markdown.replace(/\[Badge:(\d+)\]/gi, (_full, numStr: string) => {
    const idx = parseInt(numStr, 10) - 1;
    const badge = idx >= 0 && idx < badges.length ? badges[idx] : undefined;
    const label = badge?.citation_label || `[${numStr}]`;
    return `[Cite:${numStr}|${label}]`;
  });
}

function escapeLatexText(value: string): string {
  return value.replace(/([%&#_])/g, "\\$1");
}

function convertMarkdownToLatexStarter(title: string, markdown: string): string {
  const safeTitle = escapeLatexText(title.trim() || "Synthesized Draft");
  const lines = markdown
    .replace(/<details>\s*<summary>([\s\S]*?)<\/summary>([\s\S]*?)<\/details>/gi, "$1\n\n$2")
    .split("\n");

  const convertedLines = lines.map((line) => {
    const h1 = line.match(/^#\s+(.+)$/);
    if (h1) return `\\section{${escapeLatexText(h1[1].trim())}}`;
    const h2 = line.match(/^##\s+(.+)$/);
    if (h2) return `\\subsection{${escapeLatexText(h2[1].trim())}}`;
    const h3 = line.match(/^###\s+(.+)$/);
    if (h3) return `\\subsubsection{${escapeLatexText(h3[1].trim())}}`;
    return line.replace(/\[Badge:(\d+)\]/gi, "\\cite{note$1}");
  });

  return [
    "\\documentclass{article}",
    "\\usepackage[utf8]{inputenc}",
    "\\usepackage{amsmath,amssymb}",
    `\\title{${safeTitle}}`,
    "\\begin{document}",
    "\\maketitle",
    "",
    convertedLines.join("\n"),
    "",
    "\\end{document}",
  ].join("\n");
}

function parseSearchQuery(raw: string): { tag?: string; q?: string } {
  const trimmed = raw.trim();
  if (!trimmed) return {};
  if (trimmed.startsWith("#")) {
    const tag = trimmed.slice(1).trim();
    return tag ? { tag } : {};
  }
  return { q: trimmed };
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
  const inputRef = useRef<HTMLInputElement>(null);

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
      className="rounded border-hairline text-coral-600 focus:ring-coral-500 cursor-pointer shrink-0"
    />
  );
}

interface PaperGroup {
  paperKey: string;
  documentId: string | null;
  title: string;
  notes: NoteListItemResponse[];
  noteIds: string[];
}

interface ProjectGroup {
  projectKey: string;
  sessionId: string | null;
  title: string;
  papers: PaperGroup[];
  noteIds: string[];
  latestUpdatedAt: string;
}

export function NotesHubPage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();

  const toggleSidebar = useDashboardStore((s) => s.toggleSidebar);

  const projectFilter = searchParams.get("session") ?? "";
  const folderFilter = searchParams.get("folder") ?? "";
  const docFilter = searchParams.get("doc") ?? "";
  const urlTagFilter = searchParams.get("tag") ?? "";

  const [searchInput, setSearchInput] = useState(() =>
    urlTagFilter ? `#${urlTagFilter}` : ""
  );
  const [debouncedSearch, setDebouncedSearch] = useState(() =>
    urlTagFilter ? `#${urlTagFilter}` : ""
  );
  const lastWrittenTagRef = useRef<string>(urlTagFilter);
  const urlTagFilterRef = useRef<string>(urlTagFilter);
  urlTagFilterRef.current = urlTagFilter;

  const [page, setPage] = useState(1);

  const [splitRatio, setSplitRatio] = useState<number>(readStoredSplitRatio);
  const [isDraggingSplit, setIsDraggingSplit] = useState(false);
  const splitContainerRef = useRef<HTMLDivElement>(null);
  const dragRafRef = useRef<number | null>(null);
  const latestRatioRef = useRef<number>(splitRatio);
  latestRatioRef.current = splitRatio;

  // Accordion collapse state (default all expanded)
  const [collapsedProjects, setCollapsedProjects] = useState<Set<string>>(new Set());
  const [collapsedPapers, setCollapsedPapers] = useState<Set<string>>(new Set());

  // Selection & contextual right pane state
  const [selectedNoteIds, setSelectedNoteIds] = useState<string[]>([]);
  const [activeInspectedNoteId, setActiveInspectedNoteId] = useState<string | null>(null);
  const [isSynthesisPinned, setIsSynthesisPinned] = useState(false);

  // Local controlled Synthesis state (isolated from /reading useDashboardStore)
  const [mode, setMode] = useState<NoteSynthesisMode>("concept_lesson");
  const [language, setLanguage] = useState<"en" | "vi">("vi");
  const [customTitle, setCustomTitle] = useState("");
  const [synthesisModel, setSynthesisModel] = useState<string>("gpt-6-luna");
  const [synthesisReasoningEffort, setSynthesisReasoningEffort] =
    useState<ReasoningEffortLevel>("medium");
  const [isModelPopoverOpen, setIsModelPopoverOpen] = useState(false);
  const [isReasoningPopoverOpen, setIsReasoningPopoverOpen] = useState(false);
  const [synthesisResult, setSynthesisResult] = useState<NoteSynthesisResponse | null>(
    readStoredSynthesis
  );
  const [activeBadgeId, setActiveBadgeId] = useState<string | null>(null);
  const [copiedMarkdown, setCopiedMarkdown] = useState(false);
  const [isSendingToWriting, setIsSendingToWriting] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [seedFeedback, setSeedFeedback] = useState<string | null>(null);

  // Inline Note Inspector & Editor state
  const [inspectorDraftNote, setInspectorDraftNote] = useState("");
  const [inspectorDraftTags, setInspectorDraftTags] = useState("");
  const [inspectorColor, setInspectorColor] = useState<HighlightColor>("amber");
  const [inspectorRefinedPreview, setInspectorRefinedPreview] = useState<string | null>(null);
  const [isRefiningInspector, setIsRefiningInspector] = useState(false);
  const [inspectorError, setInspectorError] = useState<string | null>(null);
  const [inspectorSavedNotice, setInspectorSavedNotice] = useState(false);
  const [isOpeningSession, setIsOpeningSession] = useState(false);

  const activeInspectedNoteIdRef = useRef<string | null>(activeInspectedNoteId);
  activeInspectedNoteIdRef.current = activeInspectedNoteId;
  const lastSyncedNoteIdRef = useRef<string | null>(null);
  const inspectorEditGenRef = useRef(0);
  const inspectorSyncedEditGenRef = useRef(0);
  const refineRequestSeqRef = useRef(0);
  const saveRequestSeqRef = useRef(0);

  // Modals
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [snapshotModalNoteId, setSnapshotModalNoteId] = useState<string | null>(null);

  const updateFilterParam = useCallback(
    (key: "session" | "folder" | "doc" | "tag", value: string) => {
      setSearchParams((prev) => {
        const next = new URLSearchParams(prev);
        if (value.trim()) {
          next.set(key, value);
        } else {
          next.delete(key);
        }
        return next;
      });
    },
    [setSearchParams]
  );

  // Sync external ?tag= changes (browser Back/Forward or link navigation)
  useEffect(() => {
    if (urlTagFilter === lastWrittenTagRef.current) return;
    lastWrittenTagRef.current = urlTagFilter;
    const synced = urlTagFilter ? `#${urlTagFilter}` : "";
    setSearchInput(synced);
    setDebouncedSearch(synced);
  }, [urlTagFilter]);

  // 250ms debounce for unified search box (#tag vs free-text q)
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedSearch(searchInput);
      const parsed = parseSearchQuery(searchInput);
      const nextTag = parsed.tag ?? "";
      if (nextTag !== urlTagFilterRef.current) {
        lastWrittenTagRef.current = nextTag;
        updateFilterParam("tag", nextTag);
      }
    }, 250);
    return () => window.clearTimeout(timer);
  }, [searchInput, updateFilterParam]);

  // Reset pagination to page 1 whenever filters or search query change
  useEffect(() => {
    setPage(1);
  }, [projectFilter, folderFilter, docFilter, urlTagFilter, debouncedSearch]);

  // Persist last synthesis across route switches
  useEffect(() => {
    if (!synthesisResult) return;
    try {
      sessionStorage.setItem(
        LAST_SYNTHESIS_STORAGE_KEY,
        JSON.stringify(synthesisResult)
      );
    } catch {
      // Ignore storage failures
    }
  }, [synthesisResult]);

  // Manage split-divider drag listeners cleanly via state + effect cleanup
  useEffect(() => {
    if (!isDraggingSplit) return;
    const prevCursor = document.body.style.cursor;
    const prevUserSelect = document.body.style.userSelect;
    document.body.style.cursor = "col-resize";
    document.body.style.userSelect = "none";

    const updateFromClientX = (clientX: number) => {
      const container = splitContainerRef.current;
      if (!container) return;
      const rect = container.getBoundingClientRect();
      if (rect.width <= 0) return;
      const pct = ((clientX - rect.left) / rect.width) * 100;
      const clamped = clampSplitRatio(pct);
      latestRatioRef.current = clamped;
      setSplitRatio(clamped);
    };

    const handlePointerMove = (moveEvent: PointerEvent) => {
      if (dragRafRef.current !== null) {
        cancelAnimationFrame(dragRafRef.current);
      }
      dragRafRef.current = requestAnimationFrame(() => {
        updateFromClientX(moveEvent.clientX);
        dragRafRef.current = null;
      });
    };

    const handlePointerEnd = () => {
      if (dragRafRef.current !== null) {
        cancelAnimationFrame(dragRafRef.current);
        dragRafRef.current = null;
      }
      persistSplitRatio(latestRatioRef.current);
      setIsDraggingSplit(false);
    };

    window.addEventListener("pointermove", handlePointerMove);
    window.addEventListener("pointerup", handlePointerEnd);
    window.addEventListener("pointercancel", handlePointerEnd);

    return () => {
      document.body.style.cursor = prevCursor;
      document.body.style.userSelect = prevUserSelect;
      if (dragRafRef.current !== null) {
        cancelAnimationFrame(dragRafRef.current);
        dragRafRef.current = null;
      }
      window.removeEventListener("pointermove", handlePointerMove);
      window.removeEventListener("pointerup", handlePointerEnd);
      window.removeEventListener("pointercancel", handlePointerEnd);
    };
  }, [isDraggingSplit]);

  const parsedSearch = useMemo(
    () => parseSearchQuery(debouncedSearch),
    [debouncedSearch]
  );
  const activeTagFilter =
    parsedSearch.tag ??
    (debouncedSearch.trim() ? undefined : urlTagFilter.trim() || undefined);
  const activeSearchQ = parsedSearch.q;

  const { data: folders = [] } = useFoldersListQuery();
  const { data: allPersistentDocs = [] } = useAllPersistentDocuments();
  const {
    data: notesRes,
    isLoading: isNotesLoading,
    isError: isNotesError,
    refetch: refetchNotes,
  } = useNotesList({
    folder_id: folderFilter || undefined,
    document_id: docFilter || undefined,
    tag: activeTagFilter,
    q: activeSearchQ,
    page,
    per_page: NOTES_PER_PAGE,
  });

  const synthesizeMutation = useSynthesizeNotesMutation();
  const createNoteMutation = useCreateNoteMutation();
  const updateNoteMutation = useUpdateNoteMutation();
  const autoSeedMutation = useAutoSeedNotesMutation();

  const notes: NoteListItemResponse[] = useMemo(() => notesRes?.data ?? [], [notesRes]);
  const totalNotes = notesRes?.meta?.total ?? notes.length;
  const totalPages =
    notesRes?.meta?.total_pages ?? Math.max(1, Math.ceil(totalNotes / NOTES_PER_PAGE));

  const paperOptions = useMemo<PaperOption[]>(() => {
    const map = new Map<string, PaperOption>();
    for (const doc of allPersistentDocs) {
      map.set(doc.id, {
        id: doc.id,
        title: doc.title || doc.filename,
        year: doc.publication_year ?? doc.year ?? null,
        authors: doc.authors ?? null,
      });
    }
    for (const note of notes) {
      if (note.document_id && !map.has(note.document_id)) {
        map.set(note.document_id, {
          id: note.document_id,
          title: note.document_title || "Untitled Paper",
        });
      }
    }
    return Array.from(map.values());
  }, [allPersistentDocs, notes]);

  const docTitleById = useMemo(() => {
    const map = new Map<string, string>();
    for (const p of paperOptions) {
      map.set(p.id, p.title);
    }
    return map;
  }, [paperOptions]);

  // Unique Reading Projects discovered from fetched notes (for All Projects dropdown)
  const projectOptions = useMemo(() => {
    const map = new Map<string, string>();
    let hasStandalone = false;
    for (const note of notes) {
      if (note.session_id) {
        if (!map.has(note.session_id)) {
          map.set(note.session_id, note.session_title || "Untitled Project");
        }
      } else {
        hasStandalone = true;
      }
    }
    const items = Array.from(map.entries())
      .map(([id, title]) => ({ id, title }))
      .sort((a, b) => a.title.localeCompare(b.title));
    return { items, hasStandalone };
  }, [notes]);

  // Apply project filter client-side so All Projects dropdown retains every project option
  const visibleNotes = useMemo(() => {
    if (!projectFilter) return notes;
    if (projectFilter === STANDALONE_PROJECT_KEY) {
      return notes.filter((n) => !n.session_id);
    }
    return notes.filter((n) => n.session_id === projectFilter);
  }, [notes, projectFilter]);

  const visibleNoteIdSet = useMemo(
    () => new Set(visibleNotes.map((n) => n.id)),
    [visibleNotes]
  );

  // Prune hidden selections when project/visibility filters hide previously selected notes
  useEffect(() => {
    if (isNotesLoading || !notesRes) return;
    setSelectedNoteIds((prev) => {
      if (prev.length === 0) return prev;
      const filtered = prev.filter((id) => visibleNoteIdSet.has(id));
      return filtered.length === prev.length ? prev : filtered;
    });
  }, [visibleNoteIdSet, isNotesLoading, notesRes]);

  // Hierarchical Grouping: Reading Project -> Paper -> Note Cards
  const projectGroups = useMemo<ProjectGroup[]>(() => {
    const projectMap = new Map<
      string,
      {
        projectKey: string;
        sessionId: string | null;
        title: string;
        latestUpdatedAt: string;
        paperMap: Map<string, PaperGroup>;
        noteIds: string[];
      }
    >();

    for (const note of visibleNotes) {
      const projectKey = note.session_id || STANDALONE_PROJECT_KEY;
      const projectTitle = note.session_id
        ? note.session_title || "Untitled Project"
        : STANDALONE_PROJECT_TITLE;

      let project = projectMap.get(projectKey);
      if (!project) {
        project = {
          projectKey,
          sessionId: note.session_id ?? null,
          title: projectTitle,
          latestUpdatedAt: note.updated_at || "",
          paperMap: new Map<string, PaperGroup>(),
          noteIds: [],
        };
        projectMap.set(projectKey, project);
      }

      if (note.updated_at && note.updated_at > project.latestUpdatedAt) {
        project.latestUpdatedAt = note.updated_at;
      }
      project.noteIds.push(note.id);

      const paperKey = `${projectKey}::${note.document_id || "detached"}`;
      const paperTitle =
        note.document_title ||
        (note.document_id ? docTitleById.get(note.document_id) : undefined) ||
        "General Notes";

      let paper = project.paperMap.get(paperKey);
      if (!paper) {
        paper = {
          paperKey,
          documentId: note.document_id ?? null,
          title: paperTitle,
          notes: [],
          noteIds: [],
        };
        project.paperMap.set(paperKey, paper);
      }
      paper.notes.push(note);
      paper.noteIds.push(note.id);
    }

    const groups: ProjectGroup[] = Array.from(projectMap.values()).map((p) => ({
      projectKey: p.projectKey,
      sessionId: p.sessionId,
      title: p.title,
      papers: Array.from(p.paperMap.values()),
      noteIds: p.noteIds,
      latestUpdatedAt: p.latestUpdatedAt,
    }));

    groups.sort((a, b) => {
      if (a.projectKey === STANDALONE_PROJECT_KEY) return 1;
      if (b.projectKey === STANDALONE_PROJECT_KEY) return -1;
      return b.latestUpdatedAt.localeCompare(a.latestUpdatedAt);
    });

    return groups;
  }, [visibleNotes, docTitleById]);

  const activeInspectedNote = useMemo(() => {
    if (!activeInspectedNoteId) return null;
    return notes.find((n) => n.id === activeInspectedNoteId) ?? null;
  }, [notes, activeInspectedNoteId]);

  // Sync inspector fields when switching active inspected note; preserve saved notice & concurrent edits across same-note refetches
  useEffect(() => {
    if (!activeInspectedNote) {
      lastSyncedNoteIdRef.current = null;
      return;
    }
    const isNewNote = activeInspectedNote.id !== lastSyncedNoteIdRef.current;
    if (isNewNote) {
      lastSyncedNoteIdRef.current = activeInspectedNote.id;
      inspectorEditGenRef.current = 0;
      inspectorSyncedEditGenRef.current = 0;
      setInspectorDraftNote(activeInspectedNote.user_note ?? "");
      setInspectorDraftTags((activeInspectedNote.tags ?? []).join(", "));
      setInspectorColor(activeInspectedNote.highlight_color || "amber");
      setInspectorRefinedPreview(null);
      setInspectorError(null);
      setInspectorSavedNotice(false);
      setIsRefiningInspector(false);
      return;
    }
    // Same note refetched (e.g. version bump after Save): only sync fields if user has no unsaved edits
    if (inspectorEditGenRef.current === inspectorSyncedEditGenRef.current) {
      setInspectorDraftNote(activeInspectedNote.user_note ?? "");
      setInspectorDraftTags((activeInspectedNote.tags ?? []).join(", "));
      setInspectorColor(activeInspectedNote.highlight_color || "amber");
    }
  }, [activeInspectedNote]);

  const selectedSet = useMemo(() => new Set(selectedNoteIds), [selectedNoteIds]);

  const toggleNoteSelection = (noteId: string) => {
    setSelectedNoteIds((prev) =>
      prev.includes(noteId) ? prev.filter((id) => id !== noteId) : [...prev, noteId]
    );
  };

  const toggleGroupSelection = (groupNoteIds: string[]) => {
    if (groupNoteIds.length === 0) return;
    setSelectedNoteIds((prev) => {
      const prevSet = new Set(prev);
      const allSelected = groupNoteIds.every((id) => prevSet.has(id));
      if (allSelected) {
        const removeSet = new Set(groupNoteIds);
        return prev.filter((id) => !removeSet.has(id));
      }
      const next = [...prev];
      for (const id of groupNoteIds) {
        if (!prevSet.has(id)) {
          next.push(id);
        }
      }
      return next;
    });
  };

  const handleSelectVisible = () => {
    setSelectedNoteIds(visibleNotes.map((n) => n.id));
  };

  const handleClearSelection = () => {
    setSelectedNoteIds([]);
    setIsSynthesisPinned(false);
  };

  const toggleProjectCollapsed = (projectKey: string) => {
    setCollapsedProjects((prev) => {
      const next = new Set(prev);
      if (next.has(projectKey)) next.delete(projectKey);
      else next.add(projectKey);
      return next;
    });
  };

  const togglePaperCollapsed = (paperKey: string) => {
    setCollapsedPapers((prev) => {
      const next = new Set(prev);
      if (next.has(paperKey)) next.delete(paperKey);
      else next.add(paperKey);
      return next;
    });
  };

  const handleInspectNoteCard = (noteId: string) => {
    if (noteId !== activeInspectedNoteId) {
      refineRequestSeqRef.current += 1;
      saveRequestSeqRef.current += 1;
      setIsRefiningInspector(false);
    }
    setActiveInspectedNoteId(noteId);
    setIsSynthesisPinned(false);
  };

  const handleDividerPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    e.preventDefault();
    if (!splitContainerRef.current) return;
    setIsDraggingSplit(true);
  };

  const handleDividerDoubleClick = () => {
    setSplitRatio(DEFAULT_SPLIT_RATIO);
    persistSplitRatio(DEFAULT_SPLIT_RATIO);
  };

  const handleDividerKeyDown = (e: React.KeyboardEvent<HTMLDivElement>) => {
    let next: number | null = null;
    if (e.key === "ArrowRight") {
      next = clampSplitRatio(splitRatio + 2);
    } else if (e.key === "ArrowLeft") {
      next = clampSplitRatio(splitRatio - 2);
    } else if (e.key === "Home") {
      next = MIN_SPLIT_RATIO;
    } else if (e.key === "End") {
      next = MAX_SPLIT_RATIO;
    }
    if (next !== null) {
      e.preventDefault();
      setSplitRatio(next);
      persistSplitRatio(next);
    }
  };

  const handleAutoGenerateNotes = async () => {
    setActionError(null);
    setSeedFeedback(null);
    try {
      const result = await autoSeedMutation.mutateAsync({
        folder_id: folderFilter || null,
      });
      if (result.created_count > 0) {
        setSeedFeedback(
          `Generated ${result.created_count} notes across ${result.processed_papers} papers.`
        );
      } else {
        setSeedFeedback(
          `No new notes generated (${result.skipped_papers} papers already have notes).`
        );
      }
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "Failed to auto-generate notes."
      );
    }
  };

  const handleRefineInspectorNote = async () => {
    if (!activeInspectedNote || inspectorDraftNote.trim().length === 0 || isRefiningInspector) {
      return;
    }
    const targetNote = activeInspectedNote;
    const targetNoteId = targetNote.id;
    const seq = ++refineRequestSeqRef.current;

    setInspectorError(null);
    setIsRefiningInspector(true);
    try {
      const res = await notesApi.refineNote({
        selected_text: targetNote.selected_text,
        draft_note: inspectorDraftNote.trim(),
      });
      if (
        activeInspectedNoteIdRef.current !== targetNoteId ||
        refineRequestSeqRef.current !== seq
      ) {
        return;
      }
      setInspectorRefinedPreview(res.refined_note);
    } catch (err) {
      if (
        activeInspectedNoteIdRef.current !== targetNoteId ||
        refineRequestSeqRef.current !== seq
      ) {
        return;
      }
      setInspectorError(err instanceof Error ? err.message : "Could not refine note.");
    } finally {
      if (
        activeInspectedNoteIdRef.current === targetNoteId &&
        refineRequestSeqRef.current === seq
      ) {
        setIsRefiningInspector(false);
      }
    }
  };

  const handleSaveInspectorNote = async () => {
    if (!activeInspectedNote || updateNoteMutation.isPending) return;
    const targetNote = activeInspectedNote;
    const targetNoteId = targetNote.id;
    const seq = ++saveRequestSeqRef.current;
    const startEditGen = inspectorEditGenRef.current;

    setInspectorError(null);
    setInspectorSavedNotice(false);
    const parsedTags = inspectorDraftTags
      .split(",")
      .map((t) => t.trim())
      .filter(Boolean);

    try {
      await updateNoteMutation.mutateAsync({
        noteId: targetNoteId,
        data: {
          user_note: inspectorDraftNote.trim() || null,
          tags: parsedTags,
          highlight_color: inspectorColor,
        },
        etag: `"v${targetNote.version}"`,
      });
      if (
        activeInspectedNoteIdRef.current !== targetNoteId ||
        saveRequestSeqRef.current !== seq
      ) {
        return;
      }
      if (inspectorEditGenRef.current === startEditGen) {
        inspectorSyncedEditGenRef.current = startEditGen;
      }
      setInspectorRefinedPreview(null);
      setInspectorSavedNotice(true);
    } catch (err) {
      if (
        activeInspectedNoteIdRef.current !== targetNoteId ||
        saveRequestSeqRef.current !== seq
      ) {
        return;
      }
      const status =
        err instanceof ApiError
          ? err.status
          : (err as { status?: number } | null)?.status;
      if (status === 412) {
        setInspectorError(
          "Version conflict (412): this note was updated elsewhere. Refresh to review the latest version."
        );
      } else {
        setInspectorError(
          err instanceof Error ? err.message : "Failed to save note changes."
        );
      }
    }
  };

  const handleOpenInSession = async (note: NoteListItemResponse) => {
    if (isOpeningSession) return;
    setInspectorError(null);

    const buildReadingUrl = (sessionId: string) => {
      const params = new URLSearchParams();
      if (note.document_id) params.set("doc", note.document_id);
      params.set("page", String(note.page_number || 1));
      params.set("note", note.id);
      params.set("tab", "notes");
      return `/reading/${sessionId}?${params.toString()}`;
    };

    if (note.session_id) {
      navigate(buildReadingUrl(note.session_id));
      return;
    }

    setIsOpeningSession(true);
    try {
      if (note.document_id) {
        const existing = await sessionsApi.listSessions({
          document_id: note.document_id,
          workspace_type: "reading",
        });
        if (existing.data && existing.data.length > 0) {
          navigate(buildReadingUrl(existing.data[0].id));
          return;
        }
      }
      const created = await sessionsApi.createSession({
        title:
          note.document_title ||
          (note.document_id ? docTitleById.get(note.document_id) : undefined) ||
          "Reading Project",
        initial_document_ids: note.document_id ? [note.document_id] : [],
      });
      navigate(buildReadingUrl(created.data.id));
    } catch (err) {
      setInspectorError(
        err instanceof Error ? err.message : "Could not open reading session."
      );
    } finally {
      setIsOpeningSession(false);
    }
  };

  const handleSynthesize = async () => {
    if (selectedNoteIds.length === 0) return;
    setActionError(null);
    setActiveBadgeId(null);
    try {
      const result = await synthesizeMutation.mutateAsync({
        note_ids: selectedNoteIds,
        mode,
        language,
        target_title: customTitle.trim() || null,
        model: synthesisModel || "gpt-6-luna",
        reasoning_effort: synthesisReasoningEffort,
      });
      setSynthesisResult(result);
      setIsSynthesisPinned(true);
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Failed to synthesize selected notes.";
      setActionError(message);
    }
  };

  const handleCopyMarkdown = async () => {
    if (!synthesisResult?.markdown_content) return;
    try {
      await navigator.clipboard?.writeText(synthesisResult.markdown_content);
      setCopiedMarkdown(true);
      setTimeout(() => setCopiedMarkdown(false), 1800);
    } catch {
      setActionError("Unable to copy markdown to clipboard.");
    }
  };

  const handleExportMarkdown = () => {
    if (!synthesisResult?.markdown_content) return;
    try {
      const blob = new Blob([synthesisResult.markdown_content], {
        type: "text/markdown;charset=utf-8",
      });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `${slugifyFilename(synthesisResult.title || "notes-synthesis")}.md`;
      document.body.appendChild(anchor);
      anchor.click();
      document.body.removeChild(anchor);
      URL.revokeObjectURL(url);
    } catch {
      setActionError("Unable to export markdown file.");
    }
  };

  const handleSendToWriting = async () => {
    if (!synthesisResult) return;
    setActionError(null);
    setIsSendingToWriting(true);
    try {
      const title = synthesisResult.title || "Synthesized Draft";
      const latexContent = convertMarkdownToLatexStarter(
        title,
        synthesisResult.markdown_content
      );
      const draft = await draftsApi.createDraft({
        title,
        format: "latex",
        content: latexContent,
      });
      navigate(`/writing/${draft.id}`);
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Failed to create draft in Writing workspace.";
      setActionError(message);
    } finally {
      setIsSendingToWriting(false);
    }
  };

  const prefillReaderStore = (
    documentId: string,
    pageNumber: number,
    citationId?: string,
    boundingBoxes?: BoundingBox[]
  ) => {
    const readerState = useReaderStore.getState();
    readerState.setOpenDocumentIds([documentId]);
    readerState.setActiveDocumentId(documentId);
    readerState.navigateToPage(pageNumber);
    if (citationId && boundingBoxes && boundingBoxes.length > 0) {
      readerState.setActiveCitation(
        citationId,
        boundingBoxes[0] ?? null,
        pageNumber,
        boundingBoxes
      );
    }
  };

  const mappedCitations: CitationBadgeData[] = useMemo(() => {
    if (!synthesisResult) return [];
    return synthesisResult.interactive_badges.map((badge, index) => {
      const docTitle =
        (badge.document_id ? docTitleById.get(badge.document_id) : undefined) ||
        "Research Source";
      return {
        citation_id: `cit_${index + 1}`,
        document_id: badge.document_id ?? undefined,
        paper_title: docTitle,
        document_title: docTitle,
        page_number: badge.page_number,
        bbox: badge.bounding_boxes?.[0],
        bounding_boxes: badge.bounding_boxes,
        snippet: badge.quote_text,
        concept_name: badge.citation_label,
      };
    });
  }, [synthesisResult, docTitleById]);

  const activeBadge: InteractiveBadgeResponse | null = useMemo(() => {
    if (!synthesisResult || !activeBadgeId) return null;
    return (
      synthesisResult.interactive_badges.find((b) => b.badge_id === activeBadgeId) ?? null
    );
  }, [synthesisResult, activeBadgeId]);

  const handleInlineCitationClick = (
    _citation: CitationBadgeData | null | string,
    citId?: string
  ) => {
    if (!synthesisResult) return;
    const numMatch = citId?.match(/(\d+)/);
    if (numMatch) {
      const idx = parseInt(numMatch[1], 10) - 1;
      const badge = synthesisResult.interactive_badges[idx];
      if (badge) {
        setActiveBadgeId(badge.badge_id);
        return;
      }
    }
    if (synthesisResult.interactive_badges[0]) {
      setActiveBadgeId(synthesisResult.interactive_badges[0].badge_id);
    }
  };

  const renderedSegments = useMemo(() => {
    if (!synthesisResult) return [];
    const withCitations = replaceBadgeTokensWithCitations(
      synthesisResult.markdown_content,
      synthesisResult.interactive_badges
    );
    return splitMarkdownWithDetails(withCitations);
  }, [synthesisResult]);

  const activeModeConfig = useMemo(
    () => SYNTHESIS_MODES.find((m) => m.id === mode) ?? SYNTHESIS_MODES[0],
    [mode]
  );

  // Right Pane State Machine:
  // State B: selectedNoteIds.length >= 1 (or pinned synthesis artifact open)
  // State A: selectedNoteIds.length === 0 && !isSynthesisPinned
  const isSynthesisMode = selectedNoteIds.length >= 1 || (isSynthesisPinned && Boolean(synthesisResult));

  return (
    <div className="h-screen w-full flex flex-col bg-canvas dark:bg-[#181715] text-ink dark:text-[#f3f2ef] overflow-hidden font-sans">
      <MobileDashboardHeader
        onToggleSidebar={toggleSidebar}
        onNewSession={() => navigate("/dashboard")}
      />

      {/* Top Hub Header */}
      <header className="h-14 px-5 border-b border-hairline dark:border-[#2a2723] bg-surface-soft/40 dark:bg-[#1b1a17] flex items-center justify-between gap-4 shrink-0">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="w-8 h-8 rounded-lg bg-coral-500/10 text-coral-600 dark:text-coral-400 flex items-center justify-center shrink-0">
            <StickyNote className="w-4 h-4" />
          </div>
          <div className="min-w-0">
            <h1 className="font-serif font-semibold text-base text-ink dark:text-zinc-100 truncate">
              Notes
            </h1>
            <p className="text-2xs font-sans tabular-nums text-muted dark:text-zinc-400 truncate">
              {totalNotes} notes · {selectedNoteIds.length} selected
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={handleAutoGenerateNotes}
            disabled={autoSeedMutation.isPending}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-surface-card dark:bg-[#23211d] hover:bg-surface-cream-strong dark:hover:bg-[#2c2924] border border-hairline dark:border-[#38332c] text-xs font-sans font-medium text-ink dark:text-zinc-200 transition-colors cursor-pointer disabled:opacity-50"
          >
            <Wand2 className="w-3.5 h-3.5 text-coral-500" />
            <span>
              {autoSeedMutation.isPending ? "Generating..." : "Auto-Generate Notes"}
            </span>
          </button>

          <button
            type="button"
            onClick={() => setIsCreateOpen(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-coral-500 hover:bg-coral-600 text-white text-xs font-sans font-semibold shadow-2xs transition-colors cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>New Note</span>
          </button>
        </div>
      </header>

      {/* Framed Resizable Split Workspace */}
      <div
        ref={splitContainerRef}
        className="flex-1 min-h-0 bg-[#ebe6dd] dark:bg-[#0c0b0a] md:p-1.5 flex flex-col lg:flex-row gap-1.5 lg:gap-0 overflow-hidden"
      >
        {/* Left Column: Cross-Project Filters & Hierarchical Notes */}
        <section
          aria-label="Research Notes Collection"
          style={{ width: `${splitRatio}%` }}
          className="max-lg:!w-full shrink-0 rounded-xl border border-hairline dark:border-[#2a2723] bg-canvas dark:bg-[#181715] flex flex-col min-h-0 overflow-hidden"
        >
          {/* Concise Filter Bar */}
          <div className="p-3.5 border-b border-hairline dark:border-[#2a2723] bg-surface-soft/20 dark:bg-[#1a1916] space-y-2.5 shrink-0">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <select
                aria-label="Filter by project"
                value={projectFilter}
                onChange={(e) => updateFilterParam("session", e.target.value)}
                className="w-full px-2.5 py-1.5 rounded-lg bg-canvas dark:bg-[#141311] border border-hairline dark:border-[#332f29] text-xs font-sans text-ink dark:text-zinc-100 outline-none focus:border-coral-500"
              >
                <option value="">All Projects</option>
                {projectOptions.items.map((proj) => (
                  <option key={proj.id} value={proj.id}>
                    {proj.title}
                  </option>
                ))}
                {(projectOptions.hasStandalone || projectFilter === STANDALONE_PROJECT_KEY) && (
                  <option value={STANDALONE_PROJECT_KEY}>
                    {STANDALONE_PROJECT_TITLE}
                  </option>
                )}
              </select>

              <select
                aria-label="Filter by folder"
                value={folderFilter}
                onChange={(e) => updateFilterParam("folder", e.target.value)}
                className="w-full px-2.5 py-1.5 rounded-lg bg-canvas dark:bg-[#141311] border border-hairline dark:border-[#332f29] text-xs font-sans text-ink dark:text-zinc-100 outline-none focus:border-coral-500"
              >
                <option value="">All Folders</option>
                {folders.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name}
                  </option>
                ))}
              </select>

              <PaperCombobox
                papers={paperOptions}
                value={docFilter}
                onChange={(val) => updateFilterParam("doc", val)}
                ariaLabel="Filter by paper"
                placeholder="All Papers"
                emptyLabel="All Papers"
              />
            </div>

            <div className="flex items-center gap-2">
              <div className="relative flex-1">
                <Search className="w-3.5 h-3.5 text-muted absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  type="text"
                  aria-label="Search notes, quotes, or tags"
                  value={searchInput}
                  onChange={(e) => setSearchInput(e.target.value)}
                  placeholder="Search notes, quotes, or #tags..."
                  className="w-full pl-8 pr-7 py-1.5 rounded-lg bg-canvas dark:bg-[#141311] border border-hairline dark:border-[#332f29] text-xs font-sans text-ink dark:text-zinc-100 outline-none focus:border-coral-500"
                />
                {searchInput && (
                  <button
                    type="button"
                    aria-label="Clear search"
                    onClick={() => setSearchInput("")}
                    className="absolute right-2 top-1/2 -translate-y-1/2 text-muted hover:text-ink cursor-pointer"
                  >
                    <X className="w-3 h-3" />
                  </button>
                )}
              </div>

              <button
                type="button"
                onClick={handleSelectVisible}
                disabled={visibleNotes.length === 0}
                className="px-2.5 py-1.5 rounded-lg text-xs font-sans font-medium bg-surface-card dark:bg-[#23211d] hover:bg-surface-cream-strong dark:hover:bg-[#2c2924] border border-hairline dark:border-[#38332c] text-ink dark:text-zinc-200 transition-colors cursor-pointer disabled:opacity-40"
              >
                Select Visible
              </button>
              <button
                type="button"
                onClick={handleClearSelection}
                disabled={selectedNoteIds.length === 0}
                className="px-2.5 py-1.5 rounded-lg text-xs font-sans font-medium text-muted hover:text-ink dark:hover:text-zinc-200 hover:bg-surface-soft dark:hover:bg-[#24221e] transition-colors cursor-pointer disabled:opacity-40"
              >
                Clear
              </button>
            </div>

            {seedFeedback && (
              <div className="px-3 py-2 rounded-lg bg-emerald-500/10 border border-emerald-500/25 text-2xs font-sans text-emerald-700 dark:text-emerald-300 flex items-center justify-between gap-2">
                <span>{seedFeedback}</span>
                <button
                  type="button"
                  aria-label="Dismiss seed feedback"
                  onClick={() => setSeedFeedback(null)}
                  className="text-emerald-700/70 hover:text-emerald-700 cursor-pointer"
                >
                  <X className="w-3 h-3" />
                </button>
              </div>
            )}
          </div>

          {/* Hierarchical Project -> Paper -> Note Cards */}
          <div className="flex-1 overflow-y-auto p-3.5 space-y-3">
            {isNotesLoading ? (
              <div className="space-y-2.5 py-4">
                <div className="h-24 rounded-xl bg-surface-soft/60 dark:bg-[#211f1b] animate-pulse" />
                <div className="h-24 rounded-xl bg-surface-soft/60 dark:bg-[#211f1b] animate-pulse" />
              </div>
            ) : isNotesError ? (
              <div className="text-center py-12 space-y-2">
                <AlertCircle className="w-6 h-6 text-amber-500 mx-auto" />
                <p className="text-xs font-sans text-muted">Failed to load research notes.</p>
                <button
                  type="button"
                  onClick={() => refetchNotes()}
                  className="inline-flex items-center gap-1 px-3 py-1 rounded-lg bg-surface-soft border border-hairline text-xs font-sans font-medium text-ink dark:text-zinc-200 cursor-pointer"
                >
                  <RefreshCw className="w-3 h-3" />
                  <span>Retry</span>
                </button>
              </div>
            ) : projectGroups.length === 0 ? (
              <div className="text-center py-14 space-y-2">
                <BookOpen className="w-8 h-8 text-muted/40 mx-auto" />
                <p className="font-serif text-sm font-medium text-ink dark:text-zinc-200">
                  No matching notes found
                </p>
                <p className="text-xs font-sans text-muted max-w-xs mx-auto">
                  Highlight excerpts while reading a paper, click Auto-Generate Notes, or create a manual note.
                </p>
              </div>
            ) : (
              projectGroups.map((project) => {
                const isProjectCollapsed = collapsedProjects.has(project.projectKey);
                const selectedInProjectCount = project.noteIds.filter((id) =>
                  selectedSet.has(id)
                ).length;
                const isProjectChecked =
                  project.noteIds.length > 0 &&
                  selectedInProjectCount === project.noteIds.length;
                const isProjectIndeterminate =
                  selectedInProjectCount > 0 &&
                  selectedInProjectCount < project.noteIds.length;

                return (
                  <div
                    key={project.projectKey}
                    data-testid={`project-group-${project.projectKey}`}
                    className="rounded-xl border border-hairline dark:border-[#2f2b26] bg-surface-soft/20 dark:bg-[#1b1a17] overflow-hidden"
                  >
                    {/* Project Accordion Header */}
                    <div className="px-3 py-2.5 bg-surface-soft/50 dark:bg-[#22201c] border-b border-hairline/70 dark:border-[#2f2b26] flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2 min-w-0 flex-1">
                        <TriStateCheckbox
                          checked={isProjectChecked}
                          indeterminate={isProjectIndeterminate}
                          onChange={() => toggleGroupSelection(project.noteIds)}
                          ariaLabel={`Select all notes in project ${project.title}`}
                        />
                        <button
                          type="button"
                          onClick={() => toggleProjectCollapsed(project.projectKey)}
                          aria-expanded={!isProjectCollapsed}
                          className="flex items-center gap-1.5 min-w-0 flex-1 text-left cursor-pointer"
                        >
                          {isProjectCollapsed ? (
                            <ChevronRight className="w-3.5 h-3.5 text-muted shrink-0" />
                          ) : (
                            <ChevronDown className="w-3.5 h-3.5 text-muted shrink-0" />
                          )}
                          <FolderOpen className="w-3.5 h-3.5 text-coral-600 dark:text-coral-400 shrink-0" />
                          <span className="font-sans font-semibold text-xs text-ink dark:text-zinc-100 truncate">
                            {project.title}
                          </span>
                        </button>
                      </div>
                      <span className="text-3xs font-sans tabular-nums text-muted shrink-0 px-1.5 py-0.5 rounded bg-canvas dark:bg-[#181715] border border-hairline/60 dark:border-[#332f29]">
                        {project.noteIds.length}
                      </span>
                    </div>

                    {/* Paper Sub-groups */}
                    {!isProjectCollapsed && (
                      <div className="p-2.5 space-y-2.5">
                        {project.papers.map((paper) => {
                          const isPaperCollapsed = collapsedPapers.has(paper.paperKey);
                          const selectedInPaperCount = paper.noteIds.filter((id) =>
                            selectedSet.has(id)
                          ).length;
                          const isPaperChecked =
                            paper.noteIds.length > 0 &&
                            selectedInPaperCount === paper.noteIds.length;
                          const isPaperIndeterminate =
                            selectedInPaperCount > 0 &&
                            selectedInPaperCount < paper.noteIds.length;

                          return (
                            <div
                              key={paper.paperKey}
                              data-testid={`paper-group-${paper.paperKey}`}
                              className="space-y-1.5"
                            >
                              {/* Paper Header */}
                              <div className="px-2 py-1 rounded-lg bg-surface-soft/40 dark:bg-[#211f1b] flex items-center justify-between gap-2">
                                <div className="flex items-center gap-2 min-w-0 flex-1">
                                  <TriStateCheckbox
                                    checked={isPaperChecked}
                                    indeterminate={isPaperIndeterminate}
                                    onChange={() => toggleGroupSelection(paper.noteIds)}
                                    ariaLabel={`Select all notes in paper ${paper.title}`}
                                  />
                                  <button
                                    type="button"
                                    onClick={() => togglePaperCollapsed(paper.paperKey)}
                                    aria-expanded={!isPaperCollapsed}
                                    className="flex items-center gap-1.5 min-w-0 flex-1 text-left cursor-pointer"
                                  >
                                    {isPaperCollapsed ? (
                                      <ChevronRight className="w-3 h-3 text-muted shrink-0" />
                                    ) : (
                                      <ChevronDown className="w-3 h-3 text-muted shrink-0" />
                                    )}
                                    <FileText className="w-3 h-3 text-muted shrink-0" />
                                    <span className="font-sans font-medium text-2xs text-ink dark:text-zinc-200 truncate">
                                      {paper.title}
                                    </span>
                                  </button>
                                </div>
                                <span className="text-3xs font-sans tabular-nums text-muted shrink-0">
                                  {paper.notes.length}
                                </span>
                              </div>

                              {/* Note Cards inside Paper */}
                              {!isPaperCollapsed && (
                                <div className="pl-3 space-y-2">
                                  {paper.notes.map((note) => {
                                    const isSelected = selectedSet.has(note.id);
                                    const isInspected = activeInspectedNoteId === note.id;
                                    const color: HighlightColor = note.highlight_color || "amber";

                                    return (
                                      <div
                                        key={note.id}
                                        data-testid={`hub-note-card-${note.id}`}
                                        onClick={() => handleInspectNoteCard(note.id)}
                                        className={cn(
                                          "p-3 rounded-xl border transition-all space-y-1.5 cursor-pointer",
                                          CARD_ACCENT_BORDER[color] ?? CARD_ACCENT_BORDER.amber,
                                          isSelected
                                            ? "bg-white dark:bg-[#24211c] border-coral-500 shadow-xs"
                                            : isInspected
                                            ? "bg-white dark:bg-[#24211c] border-coral-500/70 ring-1 ring-coral-500/30"
                                            : "bg-surface-card dark:bg-[#1f1e1b] border-hairline dark:border-[#332f29] hover:border-coral-500/40"
                                        )}
                                      >
                                        <div className="flex items-start gap-2.5">
                                          <input
                                            type="checkbox"
                                            checked={isSelected}
                                            onChange={() => toggleNoteSelection(note.id)}
                                            onClick={(e) => e.stopPropagation()}
                                            aria-label={`Select note from ${paper.title}`}
                                            className="mt-0.5 rounded border-hairline text-coral-600 focus:ring-coral-500 cursor-pointer"
                                          />
                                          <div className="flex-1 min-w-0 space-y-1.5">
                                            <div className="flex items-center justify-between gap-2">
                                              <div className="flex flex-wrap items-center gap-1.5 text-2xs min-w-0">
                                                <span className="px-1.5 py-0.5 rounded-full font-sans tabular-nums text-3xs bg-coral-500/10 text-coral-700 dark:text-coral-400">
                                                  p.{note.page_number}
                                                </span>
                                                {note.is_source_detached && (
                                                  <span className="px-1.5 py-0.5 rounded text-3xs bg-amber-500/10 text-amber-600 dark:text-amber-400 font-sans font-medium">
                                                    Source detached
                                                  </span>
                                                )}
                                              </div>
                                            </div>

                                            <div className="flex items-start gap-1.5">
                                              <Quote className="w-3 h-3 text-coral-500 shrink-0 mt-1" />
                                              <p className="font-serif italic text-xs text-ink dark:text-zinc-100 leading-relaxed line-clamp-3">
                                                &ldquo;{note.selected_text}&rdquo;
                                              </p>
                                            </div>

                                            {note.user_note && (
                                              <p className="text-xs font-sans text-muted dark:text-zinc-300 bg-surface-soft/50 dark:bg-[#252320] px-2.5 py-1.5 rounded-lg border border-hairline/50 dark:border-[#2f2b26] line-clamp-2">
                                                {note.user_note}
                                              </p>
                                            )}

                                            {note.tags && note.tags.length > 0 && (
                                              <div className="flex flex-wrap items-center gap-1 pt-0.5">
                                                <Tag className="w-2.5 h-2.5 text-muted/60 shrink-0" />
                                                {note.tags.map((tag) => (
                                                  <span
                                                    key={tag}
                                                    className="px-1.5 py-0.5 rounded text-3xs font-sans bg-surface-cream-strong/50 dark:bg-[#2c2925] text-muted border border-hairline/40"
                                                  >
                                                    #{tag}
                                                  </span>
                                                ))}
                                              </div>
                                            )}
                                          </div>
                                        </div>
                                      </div>
                                    );
                                  })}
                                </div>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>

          {totalPages > 1 && (
            <div className="px-3.5 py-2.5 border-t border-hairline dark:border-[#2a2723] bg-surface-soft/20 dark:bg-[#1a1916] flex items-center justify-between gap-2 shrink-0">
              <button
                type="button"
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                disabled={page <= 1}
                className="px-2.5 py-1 rounded-lg bg-surface-card dark:bg-[#23211d] hover:bg-surface-cream-strong dark:hover:bg-[#2c2924] border border-hairline dark:border-[#38332c] text-xs font-sans font-medium text-ink dark:text-zinc-200 transition-colors cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
              >
                Prev
              </button>
              <span className="text-xs font-sans tabular-nums text-muted dark:text-zinc-400">
                Page {page} of {totalPages}
              </span>
              <button
                type="button"
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                disabled={page >= totalPages}
                className="px-2.5 py-1 rounded-lg bg-surface-card dark:bg-[#23211d] hover:bg-surface-cream-strong dark:hover:bg-[#2c2924] border border-hairline dark:border-[#38332c] text-xs font-sans font-medium text-ink dark:text-zinc-200 transition-colors cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
              >
                Next
              </button>
            </div>
          )}
        </section>

        {/* Draggable Split Divider */}
        <div
          role="separator"
          aria-orientation="vertical"
          aria-label="Resize notes and synthesis panels"
          aria-valuenow={Math.round(splitRatio)}
          aria-valuemin={MIN_SPLIT_RATIO}
          aria-valuemax={MAX_SPLIT_RATIO}
          tabIndex={0}
          onPointerDown={handleDividerPointerDown}
          onDoubleClick={handleDividerDoubleClick}
          onKeyDown={handleDividerKeyDown}
          className="hidden lg:flex w-2 shrink-0 cursor-col-resize items-center justify-center group focus:outline-none select-none"
          title="Drag to resize or double-click to reset"
        >
          <div className="w-0.5 h-10 rounded-full bg-hairline dark:bg-[#332f29] group-hover:bg-coral-500/70 group-focus:bg-coral-500 transition-colors" />
        </div>

        {/* Right Column: Context-Aware Inspector (State A) vs Cross-Paper Synthesis (State B) */}
        <section
          aria-label="Knowledge Synthesis Workspace"
          className="flex-1 min-w-0 rounded-xl border border-hairline dark:border-[#2a2723] flex flex-col min-h-0 overflow-hidden bg-canvas dark:bg-[#181715]"
        >
          {isSynthesisMode ? (
            <>
              {/* State B: Synthesis Controls Bar */}
              <div className="p-3.5 border-b border-hairline dark:border-[#2a2723] bg-surface-soft/30 dark:bg-[#1b1a17] space-y-2.5 shrink-0">
                {/* 5 Academic Modes */}
                <div className="space-y-1.5">
                  <div className="flex flex-wrap items-center gap-1.5">
                    {SYNTHESIS_MODES.map((m) => {
                      const active = mode === m.id;
                      return (
                        <button
                          key={m.id}
                          type="button"
                          onClick={() => setMode(m.id)}
                          className={cn(
                            "px-2.5 py-1 rounded-lg text-xs font-sans font-medium transition-colors cursor-pointer",
                            active
                              ? "bg-coral-500 text-white shadow-2xs"
                              : "bg-surface-card dark:bg-[#23211d] text-muted hover:text-ink dark:text-zinc-300 dark:hover:text-zinc-100 border border-hairline dark:border-[#332f29]"
                          )}
                        >
                          {m.label}
                        </button>
                      );
                    })}
                  </div>
                  <p className="text-2xs font-sans text-muted dark:text-zinc-400">
                    {activeModeConfig.description}
                  </p>
                </div>

                {/* Title, Language, Controlled Model + ReasoningPopover, and Synthesize CTA */}
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    type="text"
                    aria-label="Custom synthesis title"
                    value={customTitle}
                    onChange={(e) => setCustomTitle(e.target.value)}
                    placeholder="Optional custom title..."
                    className="flex-1 min-w-[160px] px-2.5 py-1.5 rounded-lg bg-canvas dark:bg-[#141311] border border-hairline dark:border-[#332f29] text-xs font-sans text-ink dark:text-zinc-100 outline-none focus:border-coral-500"
                  />

                  <select
                    aria-label="Synthesis language"
                    value={language}
                    onChange={(e) => setLanguage(e.target.value === "vi" ? "vi" : "en")}
                    className="px-2.5 py-1.5 rounded-lg bg-canvas dark:bg-[#141311] border border-hairline dark:border-[#332f29] text-xs font-sans text-ink dark:text-zinc-100 outline-none focus:border-coral-500"
                  >
                    <option value="en">English</option>
                    <option value="vi">Vietnamese</option>
                  </select>

                  {/* Controlled GPT-6 Model Selector */}
                  <div className="relative">
                    <button
                      type="button"
                      data-testid="notes-model-selector-btn"
                      onClick={() => {
                        setIsReasoningPopoverOpen(false);
                        setIsModelPopoverOpen((prev) => !prev);
                      }}
                      className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-surface-card dark:bg-[#23211d] border border-hairline dark:border-[#332f29] text-xs font-sans font-medium text-ink dark:text-zinc-200 hover:border-coral-500/60 transition-colors cursor-pointer"
                    >
                      <span>{getModelDisplayName(synthesisModel)}</span>
                      <ChevronDown className="w-3.5 h-3.5 text-muted" />
                    </button>
                    <ModelSelectorPopover
                      isOpen={isModelPopoverOpen}
                      onClose={() => setIsModelPopoverOpen(false)}
                      selectedModel={synthesisModel}
                      onSelectModel={setSynthesisModel}
                      position="bottom"
                      align="right"
                    />
                  </div>

                  {/* Controlled ReasoningPopover Trigger */}
                  <div className="relative">
                    <button
                      type="button"
                      data-testid="notes-reasoning-btn"
                      onClick={() => {
                        setIsModelPopoverOpen(false);
                        setIsReasoningPopoverOpen((prev) => !prev);
                      }}
                      className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-surface-card dark:bg-[#23211d] border border-hairline dark:border-[#332f29] text-xs font-sans font-medium text-ink dark:text-zinc-200 hover:border-coral-500/60 transition-colors cursor-pointer"
                    >
                      <SlidersHorizontal className="w-3.5 h-3.5 text-coral-500" />
                      <span>{getReasoningLabel(synthesisReasoningEffort)}</span>
                    </button>
                    <ReasoningPopover
                      isOpen={isReasoningPopoverOpen}
                      onClose={() => setIsReasoningPopoverOpen(false)}
                      position="bottom"
                      align="right"
                      value={synthesisReasoningEffort}
                      onChange={setSynthesisReasoningEffort}
                      onReset={() => setSynthesisReasoningEffort("light")}
                      selectedModel={synthesisModel}
                      onSelectModel={setSynthesisModel}
                    />
                  </div>

                  <button
                    type="button"
                    onClick={handleSynthesize}
                    disabled={selectedNoteIds.length === 0 || synthesizeMutation.isPending}
                    className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-coral-500 hover:bg-coral-600 text-white text-xs font-sans font-semibold shadow-2xs transition-colors cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    <Sparkles className="w-3.5 h-3.5" />
                    <span>
                      {synthesizeMutation.isPending
                        ? "Synthesizing..."
                        : `Synthesize (${selectedNoteIds.length})`}
                    </span>
                  </button>
                </div>

                {/* Output Strip (shown once generated) */}
                {synthesisResult && (
                  <div className="flex items-center justify-between gap-2 pt-2 border-t border-hairline/60 dark:border-[#2a2723]">
                    <span className="text-2xs font-sans font-medium text-muted truncate">
                      {synthesisResult.title}
                    </span>
                    <div className="flex items-center gap-2 shrink-0">
                      <button
                        type="button"
                        onClick={handleCopyMarkdown}
                        className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-surface-card dark:bg-[#23211d] border border-hairline dark:border-[#332f29] text-xs font-sans font-medium text-ink dark:text-zinc-200 hover:bg-surface-cream-strong dark:hover:bg-[#2d2924] transition-colors cursor-pointer"
                      >
                        {copiedMarkdown ? (
                          <Check className="w-3.5 h-3.5 text-emerald-500" />
                        ) : (
                          <Copy className="w-3.5 h-3.5" />
                        )}
                        <span>{copiedMarkdown ? "Copied" : "Copy Markdown"}</span>
                      </button>

                      <button
                        type="button"
                        onClick={handleExportMarkdown}
                        className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-surface-card dark:bg-[#23211d] border border-hairline dark:border-[#332f29] text-xs font-sans font-medium text-ink dark:text-zinc-200 hover:bg-surface-cream-strong dark:hover:bg-[#2d2924] transition-colors cursor-pointer"
                      >
                        <Download className="w-3.5 h-3.5" />
                        <span>Export .md</span>
                      </button>

                      <button
                        type="button"
                        onClick={handleSendToWriting}
                        disabled={isSendingToWriting}
                        className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-ink dark:bg-zinc-100 text-canvas dark:text-zinc-900 text-xs font-sans font-semibold hover:opacity-90 transition-opacity cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
                      >
                        <PenTool className="w-3.5 h-3.5" />
                        <span>{isSendingToWriting ? "Creating Draft..." : "Send to Writing"}</span>
                      </button>
                    </div>
                  </div>
                )}
              </div>

              {/* Synthesis Output Body */}
              <div className="flex-1 overflow-y-auto p-5 space-y-4">
                {actionError && (
                  <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs font-sans text-rose-700 dark:text-rose-300 flex items-center gap-2">
                    <AlertCircle className="w-4 h-4 shrink-0" />
                    <span>{actionError}</span>
                  </div>
                )}

                {synthesizeMutation.isPending ? (
                  <div className="space-y-3 py-8">
                    <div className="h-6 w-1/2 rounded-lg bg-surface-soft/70 dark:bg-[#22201c] animate-pulse" />
                    <div className="h-28 rounded-xl bg-surface-soft/70 dark:bg-[#22201c] animate-pulse" />
                    <div className="h-20 rounded-xl bg-surface-soft/70 dark:bg-[#22201c] animate-pulse" />
                  </div>
                ) : !synthesisResult ? (
                  <div className="h-full min-h-[240px] flex flex-col items-center justify-center text-center space-y-2.5 py-12">
                    <Sparkles className="w-8 h-8 text-coral-500/50" />
                    <h2 className="font-serif text-base font-medium text-ink dark:text-zinc-100">
                      Cross-Paper Knowledge Synthesis
                    </h2>
                    <p className="text-xs font-sans text-muted max-w-md leading-relaxed">
                      Choose a synthesis mode, model, and reasoning effort above, then click Synthesize ({selectedNoteIds.length}) to generate a grounded digest.
                    </p>
                  </div>
                ) : (
                  <>
                    <div className="space-y-3">
                      {renderedSegments.map((seg, idx) =>
                        seg.kind === "details" ? (
                          <details
                            key={idx}
                            className="rounded-xl border border-hairline dark:border-[#332f29] bg-surface-card dark:bg-[#1f1e1b] p-3"
                          >
                            <summary className="cursor-pointer font-sans font-medium text-xs text-coral-700 dark:text-coral-400 select-none">
                              {seg.summary}
                            </summary>
                            <div className="mt-2.5 pt-2.5 border-t border-hairline/60 dark:border-[#2f2b26]">
                              <AcademicMarkdownRenderer
                                content={seg.body}
                                citations={mappedCitations}
                                onCitationClick={handleInlineCitationClick}
                              />
                            </div>
                          </details>
                        ) : (
                          <AcademicMarkdownRenderer
                            key={idx}
                            content={seg.content}
                            citations={mappedCitations}
                            onCitationClick={handleInlineCitationClick}
                          />
                        )
                      )}
                    </div>

                    {/* Interactive Source Badges Strip */}
                    {synthesisResult.interactive_badges.length > 0 && (
                      <div className="pt-3 border-t border-hairline dark:border-[#2a2723] space-y-2.5">
                        <div className="text-2xs font-sans font-semibold uppercase tracking-wider text-muted">
                          Grounded Evidence Sources
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {synthesisResult.interactive_badges.map((badge) => {
                            const isActive = activeBadgeId === badge.badge_id;
                            return (
                              <button
                                key={badge.badge_id}
                                type="button"
                                data-testid={`interactive-badge-${badge.badge_id}`}
                                onClick={() =>
                                  setActiveBadgeId(isActive ? null : badge.badge_id)
                                }
                                className={cn(
                                  "inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-sans font-medium border transition-colors cursor-pointer",
                                  isActive
                                    ? "bg-coral-500/15 border-coral-500 text-coral-700 dark:text-coral-300"
                                    : "bg-surface-card dark:bg-[#211f1b] border-hairline dark:border-[#332f29] text-ink dark:text-zinc-200 hover:border-coral-500/60"
                                )}
                              >
                                <span className="font-sans font-semibold text-coral-600 dark:text-coral-400">
                                  {badge.citation_label}
                                </span>
                                <span className="font-sans tabular-nums text-muted">
                                  p.{badge.page_number}
                                </span>
                              </button>
                            );
                          })}
                        </div>

                        {/* Compact Evidence Inspection Panel */}
                        {activeBadge && (
                          <div
                            data-testid="badge-evidence-panel"
                            className="p-3.5 rounded-xl bg-surface-soft/60 dark:bg-[#211f1b] border border-hairline dark:border-[#332f29] space-y-2"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <div className="flex items-center gap-2 text-xs font-sans font-medium text-ink dark:text-zinc-100">
                                <span className="font-sans text-coral-600 dark:text-coral-400 font-semibold">
                                  {activeBadge.citation_label}
                                </span>
                                <span>
                                  {activeBadge.document_id
                                    ? docTitleById.get(activeBadge.document_id) ||
                                      "Source Document"
                                    : "Detached Source"}
                                </span>
                                <span className="px-1.5 py-0.5 rounded bg-canvas dark:bg-[#181715] font-sans tabular-nums text-3xs text-muted border border-hairline">
                                  Page {activeBadge.page_number}
                                </span>
                              </div>
                              <button
                                type="button"
                                aria-label="Close evidence panel"
                                onClick={() => setActiveBadgeId(null)}
                                className="p-1 rounded text-muted hover:text-ink dark:hover:text-zinc-200 cursor-pointer"
                              >
                                <X className="w-3.5 h-3.5" />
                              </button>
                            </div>

                            <blockquote className="text-xs font-serif italic text-ink dark:text-zinc-200 leading-relaxed pl-3 border-l-2 border-coral-500/60">
                              &ldquo;{activeBadge.quote_text}&rdquo;
                            </blockquote>

                            <div className="flex items-center justify-between pt-1">
                              {activeBadge.is_source_detached && (
                                <span className="text-2xs font-sans text-amber-600 dark:text-amber-400 font-medium">
                                  Source detached
                                </span>
                              )}
                              {activeBadge.document_id && !activeBadge.is_source_detached && (
                                <Link
                                  to={`/dashboard?doc=${encodeURIComponent(
                                    activeBadge.document_id
                                  )}&page=${activeBadge.page_number}`}
                                  onClick={() => {
                                    if (!activeBadge.document_id) return;
                                    prefillReaderStore(
                                      activeBadge.document_id,
                                      activeBadge.page_number,
                                      activeBadge.badge_id,
                                      activeBadge.bounding_boxes
                                    );
                                  }}
                                  className="inline-flex items-center gap-1 text-xs font-sans font-medium text-coral-600 dark:text-coral-400 hover:underline ml-auto"
                                >
                                  <span>Open in Reader</span>
                                  <ExternalLink className="w-3 h-3" />
                                </Link>
                              )}
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </>
                )}
              </div>
            </>
          ) : activeInspectedNote ? (
            /* State A (Active Note): Inline Note Inspector & Editor */
            <div
              data-testid="note-inspector-pane"
              className="flex-1 flex flex-col min-h-0 overflow-hidden"
            >
              {/* Inspector Header */}
              <div className="px-5 py-3.5 border-b border-hairline dark:border-[#2a2723] bg-surface-soft/30 dark:bg-[#1b1a17] flex flex-wrap items-center justify-between gap-2 shrink-0">
                <div className="flex flex-wrap items-center gap-2 min-w-0">
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-surface-card dark:bg-[#23211d] border border-hairline dark:border-[#332f29] text-2xs font-sans font-medium text-ink dark:text-zinc-200">
                    <FolderOpen className="w-3 h-3 text-coral-500" />
                    <span>
                      {activeInspectedNote.session_title || STANDALONE_PROJECT_TITLE}
                    </span>
                  </span>
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-surface-card dark:bg-[#23211d] border border-hairline dark:border-[#332f29] text-2xs font-sans font-medium text-ink dark:text-zinc-200 max-w-[260px] truncate">
                    <FileText className="w-3 h-3 text-muted shrink-0" />
                    <span className="truncate">
                      {activeInspectedNote.document_title ||
                        (activeInspectedNote.document_id
                          ? docTitleById.get(activeInspectedNote.document_id)
                          : undefined) ||
                        "General Notes"}
                    </span>
                  </span>
                  <span className="px-2 py-0.5 rounded-full font-sans tabular-nums text-2xs font-semibold bg-coral-500/10 text-coral-700 dark:text-coral-400">
                    Page {activeInspectedNote.page_number}
                  </span>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    onClick={() => setSnapshotModalNoteId(activeInspectedNote.id)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-surface-card dark:bg-[#23211d] border border-hairline dark:border-[#332f29] text-xs font-sans font-medium text-muted hover:text-ink dark:hover:text-zinc-100 transition-colors cursor-pointer"
                  >
                    <Eye className="w-3.5 h-3.5" />
                    <span>Snapshot</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => void handleOpenInSession(activeInspectedNote)}
                    disabled={isOpeningSession}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-coral-500 hover:bg-coral-600 text-white text-xs font-sans font-semibold shadow-2xs transition-colors cursor-pointer disabled:opacity-50"
                  >
                    {isOpeningSession ? (
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    ) : (
                      <ArrowUpRight className="w-3.5 h-3.5" />
                    )}
                    <span>Open in Session</span>
                  </button>
                </div>
              </div>

              {/* Inspector Body */}
              <div className="flex-1 overflow-y-auto p-5 space-y-4">
                {inspectorError && (
                  <div
                    role="alert"
                    className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs font-sans text-rose-700 dark:text-rose-300 flex items-center gap-2"
                  >
                    <AlertCircle className="w-4 h-4 shrink-0" />
                    <span>{inspectorError}</span>
                  </div>
                )}

                {inspectorSavedNotice && (
                  <div className="p-2.5 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-xs font-sans text-emerald-700 dark:text-emerald-300 flex items-center gap-2">
                    <Check className="w-4 h-4 shrink-0" />
                    <span>Note saved.</span>
                  </div>
                )}

                {/* Highlight Color Swatches */}
                <div className="flex items-center justify-between">
                  <span className="text-2xs font-sans font-semibold uppercase tracking-wider text-muted">
                    Highlight Color
                  </span>
                  <div className="flex items-center gap-2">
                    {HIGHLIGHT_SWATCHES.map((swatch) => (
                      <button
                        key={swatch.color}
                        type="button"
                        onClick={() => {
                          inspectorEditGenRef.current += 1;
                          setInspectorColor(swatch.color);
                          setInspectorSavedNotice(false);
                        }}
                        aria-label={`Set ${swatch.label} highlight`}
                        className={cn(
                          "w-4 h-4 rounded-full transition-transform cursor-pointer",
                          swatch.dotClass,
                          inspectorColor === swatch.color
                            ? "ring-2 ring-offset-2 ring-ink dark:ring-white scale-110"
                            : "opacity-55 hover:opacity-100"
                        )}
                      />
                    ))}
                  </div>
                </div>

                {/* Full Quote */}
                <div
                  className={cn(
                    "p-4 rounded-xl bg-surface-card dark:bg-[#1f1e1b] border border-hairline dark:border-[#332f29] space-y-2",
                    CARD_ACCENT_BORDER[inspectorColor] ?? CARD_ACCENT_BORDER.amber
                  )}
                >
                  <div className="flex items-center gap-1.5 text-2xs font-sans font-semibold text-muted">
                    <Quote className="w-3.5 h-3.5 text-coral-500" />
                    <span>Selected Excerpt</span>
                  </div>
                  <blockquote className="font-serif italic text-sm text-ink dark:text-zinc-100 leading-relaxed">
                    &ldquo;{activeInspectedNote.selected_text}&rdquo;
                  </blockquote>
                </div>

                {/* Personal Note Editor + Refine */}
                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <label
                      htmlFor="inspector-personal-note"
                      className="text-xs font-sans font-semibold text-ink dark:text-zinc-200"
                    >
                      Personal Note
                    </label>
                    <button
                      type="button"
                      onClick={() => void handleRefineInspectorNote()}
                      disabled={
                        inspectorDraftNote.trim().length === 0 || isRefiningInspector
                      }
                      className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-surface-card dark:bg-[#23211d] border border-hairline dark:border-[#38332c] hover:border-coral-500/60 text-xs font-sans font-medium text-ink dark:text-zinc-200 transition-colors cursor-pointer disabled:opacity-40"
                    >
                      {isRefiningInspector ? (
                        <Loader2 className="w-3.5 h-3.5 animate-spin text-coral-500" />
                      ) : (
                        <Sparkles className="w-3.5 h-3.5 text-coral-500" />
                      )}
                      <span>Refine</span>
                    </button>
                  </div>

                  <textarea
                    id="inspector-personal-note"
                    value={inspectorDraftNote}
                    onChange={(e) => {
                      inspectorEditGenRef.current += 1;
                      setInspectorDraftNote(e.target.value);
                      setInspectorSavedNotice(false);
                    }}
                    rows={5}
                    placeholder="Write your research memo, derivation notes, or synthesis cues..."
                    className="w-full p-3 rounded-xl bg-surface-card dark:bg-[#141311] border border-hairline dark:border-[#332f29] focus:border-coral-500 outline-none resize-y font-sans text-xs text-ink dark:text-zinc-100 leading-relaxed"
                  />

                  {/* Inline Human-in-the-Loop Refine Preview */}
                  {inspectorRefinedPreview && (
                    <div
                      data-testid="inspector-refine-preview"
                      className="p-3.5 rounded-xl bg-coral-500/5 border border-coral-500/30 space-y-2.5"
                    >
                      <div className="text-2xs font-sans font-semibold text-coral-700 dark:text-coral-400">
                        Refined Suggestion
                      </div>
                      <p className="text-xs font-sans text-ink dark:text-zinc-100 leading-relaxed whitespace-pre-wrap">
                        {inspectorRefinedPreview}
                      </p>
                      <div className="flex items-center justify-end gap-2">
                        <button
                          type="button"
                          onClick={() => setInspectorRefinedPreview(null)}
                          className="px-2.5 py-1 rounded-lg text-xs font-sans font-medium text-muted hover:text-ink cursor-pointer"
                        >
                          Discard
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            inspectorEditGenRef.current += 1;
                            setInspectorDraftNote(inspectorRefinedPreview);
                            setInspectorRefinedPreview(null);
                            setInspectorSavedNotice(false);
                          }}
                          className="px-3 py-1 rounded-lg bg-coral-500 hover:bg-coral-600 text-white text-xs font-sans font-semibold cursor-pointer"
                        >
                          Accept
                        </button>
                      </div>
                    </div>
                  )}
                </div>

                {/* Tags Input */}
                <div className="space-y-1.5">
                  <label
                    htmlFor="inspector-tags"
                    className="text-xs font-sans font-semibold text-ink dark:text-zinc-200 block"
                  >
                    Tags
                  </label>
                  <input
                    id="inspector-tags"
                    type="text"
                    value={inspectorDraftTags}
                    onChange={(e) => {
                      inspectorEditGenRef.current += 1;
                      setInspectorDraftTags(e.target.value);
                      setInspectorSavedNotice(false);
                    }}
                    placeholder="Comma-separated tags: attention, transformer..."
                    className="w-full px-3 py-2 rounded-xl bg-surface-card dark:bg-[#141311] border border-hairline dark:border-[#332f29] focus:border-coral-500 outline-none font-sans text-xs text-ink dark:text-zinc-100"
                  />
                </div>

                <div className="flex items-center justify-end gap-2 pt-2 border-t border-hairline dark:border-[#2a2723]">
                  <button
                    type="button"
                    onClick={() => void handleSaveInspectorNote()}
                    disabled={updateNoteMutation.isPending}
                    className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-ink dark:bg-zinc-100 text-canvas dark:text-zinc-900 text-xs font-sans font-semibold hover:opacity-90 transition-opacity cursor-pointer disabled:opacity-50"
                  >
                    <Check className="w-3.5 h-3.5" />
                    <span>{updateNoteMutation.isPending ? "Saving..." : "Save"}</span>
                  </button>
                </div>
              </div>
            </div>
          ) : (
            /* State A (Empty Guidance): 0 notes checked, no note inspected */
            <div className="flex-1 flex flex-col items-center justify-center text-center p-8 space-y-3">
              <div className="w-11 h-11 rounded-2xl bg-coral-500/10 text-coral-600 dark:text-coral-400 flex items-center justify-center">
                <StickyNote className="w-5 h-5" />
              </div>
              <h2 className="font-serif text-base font-medium text-ink dark:text-zinc-100">
                Note Inspector &amp; Synthesis
              </h2>
              <p className="text-xs font-sans text-muted max-w-md leading-relaxed">
                Select a note on the left to inspect and refine it, or check 1+ notes to synthesize across papers.
              </p>
            </div>
          )}
        </section>
      </div>

      {/* Standalone Create Note Dialog */}
      <CreateNoteDialog
        isOpen={isCreateOpen}
        onClose={() => setIsCreateOpen(false)}
        documentId={docFilter || undefined}
        papers={paperOptions}
        onSubmit={async (payload) => {
          await createNoteMutation.mutateAsync({
            document_id: payload.document_id,
            selected_text: payload.selected_text,
            page_number: payload.page_number,
            bounding_boxes: payload.bounding_boxes,
            user_note: payload.user_note,
            tags: payload.tags,
          });
        }}
      />

      {/* Note Detail & Snapshot Modal */}
      <NoteDetailModal
        isOpen={Boolean(snapshotModalNoteId)}
        onClose={() => setSnapshotModalNoteId(null)}
        noteId={snapshotModalNoteId}
        onNoteDeleted={(deletedId) => {
          setSelectedNoteIds((prev) => prev.filter((id) => id !== deletedId));
          if (activeInspectedNoteId === deletedId) {
            setActiveInspectedNoteId(null);
          }
        }}
      />
    </div>
  );
}
