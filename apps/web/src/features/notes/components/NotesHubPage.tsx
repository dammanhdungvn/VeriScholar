import { useState, useMemo, useCallback, useEffect, useRef } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { BookOpen, Sparkles, X } from "lucide-react";
import { useNotesList, useCreateNoteMutation } from "../hooks/useNotesQuery";
import {
  STUDY_QUERY_KEYS,
  useLessonFolders,
  useStudyLessons,
  useStudyThreads,
  useStudyThreadMessages,
  useCreateStudyThread,
  useUpdateStudyThread,
  useDeleteStudyThread,
  useUpdateStudyLesson,
} from "../hooks/useStudyQueries";
import { studyApi } from "../api/studyApi";
import { useAllPersistentDocuments } from "@/features/documents/hooks/useDocumentQueries";
import { draftsApi } from "@/features/writing/api/draftsApi";
import { sessionsApi } from "@/features/sessions/api/sessionsApi";
import { MobileDashboardHeader } from "@/features/dashboard/components/MobileDashboardHeader";
import {
  useDashboardStore,
  type ReasoningEffortLevel,
} from "@/features/dashboard/stores/useDashboardStore";
import { useReaderStore } from "@/features/reader/stores/useReaderStore";
import { NotesLeftPanel } from "./NotesLeftPanel";
import {
  StudyAssistantPane,
  type StudyChatMessage,
} from "./StudyAssistantPane";
import { LessonDocumentPane } from "./LessonDocumentPane";
import { SaveLessonModal } from "./SaveLessonModal";
import { CreateNoteDialog } from "./CreateNoteDialog";
import type { PaperOption } from "./PaperCombobox";
import type { NoteListItemResponse } from "@/types/note";
import type {
  LessonFormatType,
  StudyLessonResponse,
  StudyMessageResponse,
  StudySourceAttribution,
  SynthesisConfigRequest,
} from "@/types/study";
import { cn } from "@/lib/utils";

const SPLIT_RATIO_STORAGE_KEY = "verischolar.notes.splitRatio";
const DEFAULT_SPLIT_RATIO = 42;
const MIN_SPLIT_RATIO = 28;
const MAX_SPLIT_RATIO = 72;
const NOTES_PER_PAGE = 300;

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
    localStorage.setItem(
      SPLIT_RATIO_STORAGE_KEY,
      String(Math.round(value * 10) / 10)
    );
  } catch {
    // Ignore storage failures
  }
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

function exportMarkdownFile(title: string, markdown: string): void {
  const blob = new Blob([markdown || `# ${title}\n`], {
    type: "text/markdown;charset=utf-8",
  });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `${slugifyFilename(title)}.md`;
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);
  URL.revokeObjectURL(url);
}

function extractHeadingTitle(markdown: string): string {
  const match = markdown.match(/^#{1,3}\s+(.+)$/m);
  if (match && match[1].trim()) {
    return match[1].trim().replace(/[*_`]/g, "").slice(0, 120);
  }
  const firstLine = markdown
    .split("\n")
    .map((line) => line.trim())
    .find((line) => line.length > 0);
  if (firstLine) {
    return firstLine.replace(/[#*_`]/g, "").slice(0, 80);
  }
  return "Study Synthesis Lesson";
}

function resolveLessonFormat(
  config: SynthesisConfigRequest | Record<string, unknown> | null | undefined
): LessonFormatType {
  const raw =
    config && typeof config === "object" && "format_type" in config
      ? config.format_type
      : null;
  if (
    raw === "80_20_guide" ||
    raw === "literature_matrix" ||
    raw === "math_breakdown" ||
    raw === "active_recall" ||
    raw === "research_gaps" ||
    raw === "custom"
  ) {
    return raw;
  }
  return "80_20_guide";
}

function mapServerMessageToChat(msg: StudyMessageResponse): StudyChatMessage {
  return {
    id: msg.id,
    role: msg.role,
    content: msg.content,
    reasoning_trace: msg.reasoning_trace,
    selected_note_ids: msg.selected_note_ids ?? [],
    synthesis_config: msg.synthesis_config ?? null,
    source_attributions: msg.source_attributions ?? [],
    follow_up_suggestions: msg.follow_up_suggestions ?? [],
    created_at: msg.created_at,
    isStreaming: false,
  };
}

interface SaveModalDraftState {
  isOpen: boolean;
  mode: "save-reply" | "create-blank";
  title: string;
  formatType: LessonFormatType;
  markdownContent: string;
  sourceNoteIds: string[];
  sourceDocumentIds: string[];
  sourceAttributions: StudySourceAttribution[];
}

const INITIAL_SAVE_MODAL_STATE: SaveModalDraftState = {
  isOpen: false,
  mode: "save-reply",
  title: "",
  formatType: "80_20_guide",
  markdownContent: "",
  sourceNoteIds: [],
  sourceDocumentIds: [],
  sourceAttributions: [],
};

export function NotesHubPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const toggleSidebar = useDashboardStore((s) => s.toggleSidebar);

  const folderFilter = searchParams.get("folder") ?? "";
  const docFilter = searchParams.get("doc") ?? "";
  const urlTagFilter = searchParams.get("tag") ?? "";
  const urlThreadId = searchParams.get("thread");

  // Resizable split layout (42% left / 58% right default)
  const [splitRatio, setSplitRatio] = useState<number>(readStoredSplitRatio);
  const [isDraggingSplit, setIsDraggingSplit] = useState(false);
  const splitContainerRef = useRef<HTMLDivElement | null>(null);
  const dragRafRef = useRef<number | null>(null);
  const latestRatioRef = useRef<number>(splitRatio);
  latestRatioRef.current = splitRatio;

  // Left panel tabs & note selection
  const [activeLeftTab, setActiveLeftTab] = useState<"notes" | "lessons">("notes");
  const [selectedNoteIds, setSelectedNoteIds] = useState<Set<string>>(() => new Set());

  // Right panel workspace state (hoisted here so switching Document <-> Study Assistant preserves thread & messages!)
  const [activeLessonId, setActiveLessonId] = useState<string | null>(null);
  const [rightPaneMode, setRightPaneMode] = useState<"assistant" | "document">("assistant");
  const [revisingLessonId, setRevisingLessonId] = useState<string | null>(null);

  // Study Assistant conversation state (local & isolated from /reading useDashboardStore)
  const [activeThreadId, setActiveThreadId] = useState<string | null>(urlThreadId);
  const prevUrlThreadIdRef = useRef<string | null | undefined>(urlThreadId);

  useEffect(() => {
    if (urlThreadId !== prevUrlThreadIdRef.current) {
      prevUrlThreadIdRef.current = urlThreadId;
      activeThreadIdRef.current = urlThreadId ?? null;
      setActiveThreadId(urlThreadId ?? null);
      if (urlThreadId) {
        setRightPaneMode("assistant");
      }
    }
  }, [urlThreadId]);

  const syncThreadUrlParam = useCallback(
    (nextThreadId: string | null) => {
      prevUrlThreadIdRef.current = nextThreadId;
      setSearchParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          if (nextThreadId) {
            next.set("thread", nextThreadId);
          } else {
            next.delete("thread");
          }
          return next;
        },
        { replace: true }
      );
    },
    [setSearchParams]
  );
  const [messagesByThread, setMessagesByThread] = useState<
    Record<string, StudyChatMessage[]>
  >({});
  const [streamingThreadId, setStreamingThreadId] = useState<string | null>(null);
  const [streamError, setStreamError] = useState<string | null>(null);
  const [selectedModel, setSelectedModel] = useState<string>("gpt-6-luna");
  const [reasoningEffort, setReasoningEffort] =
    useState<ReasoningEffortLevel>("medium");
  const [synthesisConfig, setSynthesisConfig] = useState<SynthesisConfigRequest>({
    format_type: "80_20_guide",
    depth: "balanced",
    language: "auto",
    custom_focus: "",
  });

  const abortControllerRef = useRef<AbortController | null>(null);
  const activeThreadIdRef = useRef<string | null>(activeThreadId);
  activeThreadIdRef.current = activeThreadId;
  const activeLessonIdRef = useRef<string | null>(activeLessonId);
  activeLessonIdRef.current = activeLessonId;

  // Modals
  const [isCreateNoteOpen, setIsCreateNoteOpen] = useState(false);
  const [saveLessonModal, setSaveLessonModal] = useState<SaveModalDraftState>(
    INITIAL_SAVE_MODAL_STATE
  );

  // Queries & Mutations
  const { data: allPersistentDocs = [] } = useAllPersistentDocuments();
  const { data: notesRes, isLoading: isNotesLoading } = useNotesList({
    folder_id: folderFilter || undefined,
    document_id: docFilter || undefined,
    tag: urlTagFilter || undefined,
    page: 1,
    per_page: NOTES_PER_PAGE,
  });
  const createNoteMutation = useCreateNoteMutation();

  const { data: lessonFolders = [] } = useLessonFolders();
  const { data: lessons = [] } = useStudyLessons();
  const { data: threads = [], isLoading: isLoadingThreads } = useStudyThreads();
  const { data: serverThreadMessages, isLoading: isLoadingMessages } =
    useStudyThreadMessages(activeThreadId, {
      enabled: Boolean(activeThreadId) && streamingThreadId !== activeThreadId,
    });

  const createThreadMutation = useCreateStudyThread();
  const updateThreadMutation = useUpdateStudyThread();
  const deleteThreadMutation = useDeleteStudyThread();
  const updateLessonMutation = useUpdateStudyLesson();

  const notes: NoteListItemResponse[] = useMemo(
    () => notesRes?.data ?? [],
    [notesRes]
  );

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

  const paperTitleById = useMemo(() => {
    const map = new Map<string, string>();
    for (const p of paperOptions) {
      map.set(p.id, p.title);
    }
    return map;
  }, [paperOptions]);

  const activeLesson = useMemo<StudyLessonResponse | null>(() => {
    if (!activeLessonId) return null;
    return lessons.find((l) => l.id === activeLessonId) ?? null;
  }, [lessons, activeLessonId]);

  const revisingLesson = useMemo<StudyLessonResponse | null>(() => {
    if (!revisingLessonId) return null;
    return lessons.find((l) => l.id === revisingLessonId) ?? null;
  }, [lessons, revisingLessonId]);

  // Sync persisted messages from backend into local thread map when switching threads
  useEffect(() => {
    if (!activeThreadId || !serverThreadMessages) return;
    if (streamingThreadId === activeThreadId) return;

    setMessagesByThread((prev) => {
      const existing = prev[activeThreadId];
      if (existing && existing.some((m) => m.isStreaming)) {
        return prev;
      }
      if (existing && existing.length >= serverThreadMessages.length) {
        return prev;
      }
      return {
        ...prev,
        [activeThreadId]: serverThreadMessages.map(mapServerMessageToChat),
      };
    });
  }, [activeThreadId, serverThreadMessages, streamingThreadId]);

  // Clean up any active SSE stream on unmount
  useEffect(() => {
    return () => {
      abortControllerRef.current?.abort();
    };
  }, []);

  // Split-divider pointer drag listeners with clean unmount cleanup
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

  const selectedPaperCount = useMemo(() => {
    if (selectedNoteIds.size === 0) return 0;
    const docs = new Set<string>();
    for (const note of notes) {
      if (selectedNoteIds.has(note.id)) {
        docs.add(note.document_id || `standalone-${note.id}`);
      }
    }
    return docs.size;
  }, [notes, selectedNoteIds]);

  const activeMessages = useMemo<StudyChatMessage[]>(() => {
    if (!activeThreadId) return [];
    return messagesByThread[activeThreadId] ?? [];
  }, [activeThreadId, messagesByThread]);

  const handleToggleNoteSelect = useCallback((noteId: string) => {
    setSelectedNoteIds((prev) => {
      const next = new Set(prev);
      if (next.has(noteId)) next.delete(noteId);
      else next.add(noteId);
      return next;
    });
  }, []);

  const handleTogglePaperSelect = useCallback((paperNoteIds: string[]) => {
    if (paperNoteIds.length === 0) return;
    setSelectedNoteIds((prev) => {
      const next = new Set(prev);
      const allSelected = paperNoteIds.every((id) => next.has(id));
      if (allSelected) {
        for (const id of paperNoteIds) next.delete(id);
      } else {
        for (const id of paperNoteIds) next.add(id);
      }
      return next;
    });
  }, []);

  const handleClearSelection = useCallback(() => {
    setSelectedNoteIds(new Set());
  }, []);

  const handleNoteDeleted = useCallback((noteId: string) => {
    setSelectedNoteIds((prev) => {
      if (!prev.has(noteId)) return prev;
      const next = new Set(prev);
      next.delete(noteId);
      return next;
    });
  }, []);

  const handleSelectLesson = useCallback((lessonId: string) => {
    setActiveLessonId(lessonId);
    setRightPaneMode("document");
  }, []);

  const handleLessonDeleted = useCallback((lessonId: string) => {
    if (activeLessonIdRef.current === lessonId) {
      setRightPaneMode("assistant");
    }
    setActiveLessonId((prev) => (prev === lessonId ? null : prev));
    setRevisingLessonId((prev) => (prev === lessonId ? null : prev));
  }, []);

  const handleReviseWithAI = useCallback((lesson: StudyLessonResponse) => {
    setActiveLessonId(lesson.id);
    setRevisingLessonId(lesson.id);
    setRightPaneMode("assistant");
  }, []);

  const handleNewThread = useCallback(() => {
    abortControllerRef.current?.abort();
    setStreamingThreadId(null);
    setStreamError(null);
    activeThreadIdRef.current = null;
    setActiveThreadId(null);
    syncThreadUrlParam(null);
  }, [syncThreadUrlParam]);

  const handleSelectThread = useCallback(
    (threadId: string) => {
      setStreamError(null);
      activeThreadIdRef.current = threadId;
      setActiveThreadId(threadId);
      setRightPaneMode("assistant");
      syncThreadUrlParam(threadId);
    },
    [syncThreadUrlParam]
  );

  const handleRenameThread = useCallback(
    async (threadId: string, newTitle: string) => {
      await updateThreadMutation.mutateAsync({
        threadId,
        data: { title: newTitle },
      });
    },
    [updateThreadMutation]
  );

  const handleDeleteThread = useCallback(
    async (threadId: string) => {
      await deleteThreadMutation.mutateAsync(threadId);
      setMessagesByThread((prev) => {
        const next = { ...prev };
        delete next[threadId];
        return next;
      });
      if (activeThreadIdRef.current === threadId) {
        activeThreadIdRef.current = null;
        setActiveThreadId(null);
        syncThreadUrlParam(null);
      }
    },
    [deleteThreadMutation, syncThreadUrlParam]
  );

  const handleArchiveThread = useCallback(
    async (threadId: string) => {
      if (typeof sessionsApi.batchArchiveSessions === "function") {
        await sessionsApi.batchArchiveSessions([threadId], true);
      }
      void queryClient.invalidateQueries({ queryKey: ["study"] });
      void queryClient.invalidateQueries({ queryKey: ["sessions"] });
      if (activeThreadIdRef.current === threadId) {
        activeThreadIdRef.current = null;
        setActiveThreadId(null);
        syncThreadUrlParam(null);
      }
    },
    [queryClient, syncThreadUrlParam]
  );

  const handleStopStreaming = useCallback(() => {
    abortControllerRef.current?.abort();
    setStreamingThreadId(null);
    const tid = activeThreadIdRef.current;
    if (tid) {
      setMessagesByThread((prev) => ({
        ...prev,
        [tid]: (prev[tid] ?? []).map((m) =>
          m.isStreaming ? { ...m, isStreaming: false } : m
        ),
      }));
    }
  }, []);

  const handleSendMessage = useCallback(
    async (
      messageText: string,
      explicitSynthesisConfig: SynthesisConfigRequest | null = null
    ) => {
      if (streamingThreadId) return;
      setStreamError(null);

      let targetThreadId = activeThreadIdRef.current;
      try {
        if (!targetThreadId) {
          const created = await createThreadMutation.mutateAsync({});
          targetThreadId = created.id;
          activeThreadIdRef.current = created.id;
          setActiveThreadId(created.id);
          syncThreadUrlParam(created.id);
        }
      } catch (err) {
        setStreamError(
          err instanceof Error ? err.message : "Failed to create study thread."
        );
        return;
      }

      const selectedIdsArray = Array.from(selectedNoteIds);
      const nowIso = new Date().toISOString();
      const userMsgId = `local-user-${Date.now()}`;
      const assistantMsgId = `local-assistant-${Date.now() + 1}`;

      const userMsg: StudyChatMessage = {
        id: userMsgId,
        clientKey: userMsgId,
        role: "user",
        content: messageText,
        reasoning_trace: null,
        selected_note_ids: selectedIdsArray,
        synthesis_config: explicitSynthesisConfig,
        source_attributions: [],
        follow_up_suggestions: [],
        created_at: nowIso,
      };

      const placeholderAssistant: StudyChatMessage = {
        id: assistantMsgId,
        clientKey: assistantMsgId,
        role: "assistant",
        content: "",
        reasoning_trace: null,
        selected_note_ids: selectedIdsArray,
        synthesis_config: explicitSynthesisConfig,
        source_attributions: [],
        follow_up_suggestions: [],
        created_at: nowIso,
        isStreaming: true,
        thinkingStage: "Retrieving grounded notes & paper chunks...",
      };

      const tid = targetThreadId;
      setMessagesByThread((prev) => ({
        ...prev,
        [tid]: [...(prev[tid] ?? []), userMsg, placeholderAssistant],
      }));

      const controller = new AbortController();
      abortControllerRef.current = controller;
      setStreamingThreadId(tid);

      let accumulatedContent = "";
      let accumulatedThinking = "";
      const streamStartMs = Date.now();

      try {
        await studyApi.streamThreadMessage(
          tid,
          {
            message: messageText,
            selected_note_ids: selectedIdsArray,
            active_lesson_id: revisingLessonId ?? null,
            synthesis_config: explicitSynthesisConfig,
            model: selectedModel,
            reasoning_effort: reasoningEffort,
          },
          {
            signal: controller.signal,
            onThinking: (ev) => {
              if (ev.stage === "reasoning") {
                if (ev.content) {
                  accumulatedThinking += ev.content;
                }
                setMessagesByThread((prev) => ({
                  ...prev,
                  [tid]: (prev[tid] ?? []).map((m) =>
                    m.id === assistantMsgId
                      ? {
                          ...m,
                          reasoning_trace: accumulatedThinking || m.reasoning_trace,
                        }
                      : m
                  ),
                }));
              } else {
                setMessagesByThread((prev) => ({
                  ...prev,
                  [tid]: (prev[tid] ?? []).map((m) =>
                    m.id === assistantMsgId
                      ? {
                          ...m,
                          thinkingStage: ev.content || ev.stage || m.thinkingStage,
                        }
                      : m
                  ),
                }));
              }
            },
            onTimelineItem: (tlItem) => {
              if (!tlItem || (!tlItem.id && !tlItem.title)) return;
              setMessagesByThread((prev) => ({
                ...prev,
                [tid]: (prev[tid] ?? []).map((m) => {
                  if (m.id !== assistantMsgId) return m;
                  const current = m.timeline_events ? [...m.timeline_events] : [];
                  const existingIdx = current.findIndex((e) => e.id === tlItem.id);
                  if (existingIdx >= 0) {
                    current[existingIdx] = { ...current[existingIdx], ...tlItem };
                  } else {
                    current.push(tlItem);
                  }
                  current.sort((a, b) => (a.seq ?? 0) - (b.seq ?? 0));
                  return { ...m, timeline_events: current };
                }),
              }));
            },
            onToken: (ev) => {
              const delta = ev.token ?? "";
              if (delta) {
                accumulatedContent += delta;
              } else if (ev.content) {
                accumulatedContent = ev.content;
              }
              setMessagesByThread((prev) => ({
                ...prev,
                [tid]: (prev[tid] ?? []).map((m) =>
                  m.id === assistantMsgId
                    ? { ...m, content: accumulatedContent }
                    : m
                ),
              }));
            },
            onCitations: (ev) => {
              const attrs =
                ev.source_attributions?.length > 0
                  ? ev.source_attributions
                  : ev.citations ?? [];
              setMessagesByThread((prev) => ({
                ...prev,
                [tid]: (prev[tid] ?? []).map((m) =>
                  m.id === assistantMsgId
                    ? { ...m, source_attributions: attrs }
                    : m
                ),
              }));
            },
            onTitle: () => {
              void queryClient.invalidateQueries({
                queryKey: STUDY_QUERY_KEYS.threads(),
              });
              void queryClient.invalidateQueries({ queryKey: ["sessions"] });
              void queryClient.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
            },
            onDone: (ev) => {
              const finalContent = ev.content || accumulatedContent;
              const finalAttrs =
                ev.source_attributions?.length > 0
                  ? ev.source_attributions
                  : ev.citations ?? [];
              setMessagesByThread((prev) => ({
                ...prev,
                [tid]: (prev[tid] ?? []).map((m) =>
                  m.id === assistantMsgId
                    ? {
                        ...m,
                        id: ev.message_id || assistantMsgId,
                        content: finalContent,
                        reasoning_trace:
                          ev.reasoning_trace ?? (accumulatedThinking || m.reasoning_trace),
                        source_attributions:
                          finalAttrs.length > 0 ? finalAttrs : m.source_attributions,
                        follow_up_suggestions: ev.follow_up_suggestions ?? [],
                        isStreaming: false,
                        thinkingStage: null,
                        worked_seconds:
                          m.timeline_events && m.timeline_events.length > 0
                            ? Math.max(1, Math.round((Date.now() - streamStartMs) / 1000))
                            : m.worked_seconds,
                      }
                    : m
                ),
              }));
              setStreamingThreadId((curr) => (curr === tid ? null : curr));
              void queryClient.invalidateQueries({
                queryKey: STUDY_QUERY_KEYS.threads(),
              });
              void queryClient.invalidateQueries({
                queryKey: STUDY_QUERY_KEYS.threadMessages(tid),
              });
              void queryClient.invalidateQueries({ queryKey: ["sessions"] });
              void queryClient.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
            },
            onFollowUps: (ev) => {
              const validFollowUps = Array.isArray(ev.follow_up_suggestions)
                ? ev.follow_up_suggestions.filter(
                    (s): s is string => typeof s === "string" && s.trim().length > 0
                  )
                : [];
              if (validFollowUps.length === 0) return;
              const targetMsgId = ev.message_id || assistantMsgId;
              setMessagesByThread((prev) => ({
                ...prev,
                [tid]: (prev[tid] ?? []).map((m) =>
                  m.id === targetMsgId || m.id === assistantMsgId
                    ? { ...m, follow_up_suggestions: validFollowUps }
                    : m
                ),
              }));
            },
            onError: (err) => {
              const msg =
                err instanceof Error
                  ? err.message
                  : err.message || "Study Assistant stream failed.";
              setStreamError(msg);
            },
          }
        );
      } catch (err) {
        if (controller.signal.aborted) {
          return;
        }
        setStreamError(
          err instanceof Error ? err.message : "Study Assistant stream failed."
        );
      } finally {
        setStreamingThreadId((prev) => (prev === tid ? null : prev));
        setMessagesByThread((prev) => ({
          ...prev,
          [tid]: (prev[tid] ?? []).map((m) =>
            m.isStreaming ? { ...m, isStreaming: false } : m
          ),
        }));
      }
    },
    [
      streamingThreadId,
      createThreadMutation,
      selectedNoteIds,
      revisingLessonId,
      selectedModel,
      reasoningEffort,
      queryClient,
      syncThreadUrlParam,
    ]
  );

  const handleOpenSaveReplyModal = useCallback(
    (msg: StudyChatMessage) => {
      const noteIds =
        msg.selected_note_ids.length > 0
          ? msg.selected_note_ids
          : Array.from(selectedNoteIds);
      const docIdSet = new Set<string>();
      for (const attr of msg.source_attributions) {
        if (attr.document_id) docIdSet.add(attr.document_id);
      }
      for (const note of notes) {
        if (noteIds.includes(note.id) && note.document_id) {
          docIdSet.add(note.document_id);
        }
      }

      setSaveLessonModal({
        isOpen: true,
        mode: "save-reply",
        title: extractHeadingTitle(msg.content),
        formatType: resolveLessonFormat(msg.synthesis_config),
        markdownContent: msg.content,
        sourceNoteIds: noteIds,
        sourceDocumentIds: Array.from(docIdSet),
        sourceAttributions: msg.source_attributions,
      });
    },
    [notes, selectedNoteIds]
  );

  const handleOpenCreateBlankLesson = useCallback(() => {
    setSaveLessonModal({
      isOpen: true,
      mode: "create-blank",
      title: "",
      formatType: "80_20_guide",
      markdownContent: "",
      sourceNoteIds: [],
      sourceDocumentIds: [],
      sourceAttributions: [],
    });
  }, []);

  const handleUpdateRevisingLesson = useCallback(
    async (lesson: StudyLessonResponse, msg: StudyChatMessage): Promise<boolean> => {
      setStreamError(null);
      try {
        await updateLessonMutation.mutateAsync({
          lessonId: lesson.id,
          data: {
            markdown_content: msg.content,
            source_attributions:
              msg.source_attributions.length > 0
                ? msg.source_attributions
                : lesson.source_attributions,
          },
        });
        return true;
      } catch (err) {
        setStreamError(
          err instanceof Error ? err.message : "Failed to update study lesson."
        );
        return false;
      }
    },
    [updateLessonMutation]
  );

  const createWritingDraft = useCallback(
    async (title: string, markdown: string) => {
      const created = await draftsApi.createDraft({
        title: title.trim() || "Study Lesson Draft",
        format: "latex",
        content: convertMarkdownToLatexStarter(title, markdown),
      });
      navigate(`/writing/${created.id}`);
    },
    [navigate]
  );

  const handleSendToWriting = useCallback(
    async (title: string, markdown: string): Promise<boolean> => {
      setStreamError(null);
      try {
        await createWritingDraft(title, markdown);
        return true;
      } catch (err) {
        setStreamError(
          err instanceof Error ? err.message : "Failed to create writing draft."
        );
        return false;
      }
    },
    [createWritingDraft]
  );

  const handleOpenInReading = useCallback(
    async (note: NoteListItemResponse) => {
      const page = note.page_number || 1;
      if (note.document_id) {
        const reader = useReaderStore.getState();
        reader.addOpenDocument(note.document_id, true);
        reader.setActiveCitation(
          note.id,
          note.bounding_boxes?.[0] ?? null,
          page
        );
      }

      const params = new URLSearchParams();
      if (note.document_id) params.set("doc", note.document_id);
      params.set("page", String(page));
      params.set("note", note.id);
      params.set("tab", "notes");

      if (note.session_id) {
        navigate(`/reading/${encodeURIComponent(note.session_id)}?${params.toString()}`);
        return;
      }

      if (note.document_id) {
        try {
          const existing = await sessionsApi.listSessions({
            document_id: note.document_id,
            workspace_type: "reading",
          });
          const matchedSessionId = existing.data?.[0]?.id;
          if (matchedSessionId) {
            navigate(
              `/reading/${encodeURIComponent(matchedSessionId)}?${params.toString()}`
            );
            return;
          }
          const created = await sessionsApi.createSession({
            title:
              note.document_title ||
              paperTitleById.get(note.document_id) ||
              "Reading Session",
            initial_document_ids: [note.document_id],
          });
          navigate(
            `/reading/${encodeURIComponent(created.data.id)}?${params.toString()}`
          );
          return;
        } catch {
          // Fallback to direct /reading query route
        }
      }

      navigate(`/reading?${params.toString()}`);
    },
    [navigate, paperTitleById]
  );

  const handleOpenPaperInReading = useCallback(
    (
      documentId: string,
      pageNumber = 1,
      attribution?: StudySourceAttribution
    ) => {
      const reader = useReaderStore.getState();
      reader.addOpenDocument(documentId, true);
      reader.setActiveCitation(
        attribution?.note_id || attribution?.chunk_id || documentId,
        attribution?.bounding_boxes?.[0] ?? null,
        pageNumber
      );

      const params = new URLSearchParams();
      params.set("doc", documentId);
      params.set("page", String(pageNumber));
      navigate(`/reading?${params.toString()}`);
    },
    [navigate]
  );

  const handleDividerPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    e.preventDefault();
    setIsDraggingSplit(true);
  };

  const handleDividerKeyDown = (e: React.KeyboardEvent<HTMLDivElement>) => {
    let nextRatio: number | null = null;
    if (e.key === "ArrowRight") nextRatio = clampSplitRatio(splitRatio + 2);
    else if (e.key === "ArrowLeft") nextRatio = clampSplitRatio(splitRatio - 2);
    else if (e.key === "Home") nextRatio = MIN_SPLIT_RATIO;
    else if (e.key === "End") nextRatio = MAX_SPLIT_RATIO;

    if (nextRatio !== null) {
      e.preventDefault();
      latestRatioRef.current = nextRatio;
      setSplitRatio(nextRatio);
      persistSplitRatio(nextRatio);
    }
  };

  const handleDividerDoubleClick = () => {
    latestRatioRef.current = DEFAULT_SPLIT_RATIO;
    setSplitRatio(DEFAULT_SPLIT_RATIO);
    persistSplitRatio(DEFAULT_SPLIT_RATIO);
  };

  const showDocumentSwitcher = Boolean(activeLesson);

  return (
    <div className="flex flex-col h-full w-full bg-canvas dark:bg-[#161513] overflow-hidden font-sans">
      <MobileDashboardHeader onToggleSidebar={toggleSidebar} />

      <div
        ref={splitContainerRef}
        className="flex-1 flex flex-col lg:flex-row min-h-0 overflow-hidden"
      >
        {/* Left Panel (42% default): Notes | Lessons */}
        <section
          role="region"
          aria-label="Research Notes Collection"
          style={{ width: `${splitRatio}%` }}
          className="h-1/2 lg:h-full shrink-0 flex flex-col min-w-0 max-lg:!w-full"
        >
          <NotesLeftPanel
            activeTab={activeLeftTab}
            onTabChange={setActiveLeftTab}
            notes={notes}
            selectedNoteIds={selectedNoteIds}
            onToggleNoteSelect={handleToggleNoteSelect}
            onTogglePaperSelect={handleTogglePaperSelect}
            onOpenCreateNote={() => setIsCreateNoteOpen(true)}
            activeLessonId={activeLessonId}
            onSelectLesson={handleSelectLesson}
            onOpenCreateLesson={handleOpenCreateBlankLesson}
            onOpenInReading={(note) => void handleOpenInReading(note)}
            onSendLessonToWriting={(lesson) => {
              void handleSendToWriting(lesson.title, lesson.markdown_content);
            }}
            onExportLessonMarkdown={(lesson) =>
              exportMarkdownFile(lesson.title, lesson.markdown_content)
            }
            onLessonDeleted={handleLessonDeleted}
            onNoteDeleted={handleNoteDeleted}
            isLoadingNotes={isNotesLoading}
          />
        </section>

        {/* Resizable Split Divider */}
        <div
          role="separator"
          aria-orientation="vertical"
          aria-label="Resize Notes and Study Studio panels"
          aria-valuemin={MIN_SPLIT_RATIO}
          aria-valuemax={MAX_SPLIT_RATIO}
          aria-valuenow={Math.round(splitRatio)}
          tabIndex={0}
          onPointerDown={handleDividerPointerDown}
          onKeyDown={handleDividerKeyDown}
          onDoubleClick={handleDividerDoubleClick}
          className={cn(
            "hidden lg:flex w-1.5 shrink-0 cursor-col-resize items-center justify-center bg-transparent hover:bg-[#cc785c]/20 transition-colors focus:outline-none focus:bg-[#cc785c]/30",
            isDraggingSplit && "bg-[#cc785c]/35"
          )}
        >
          <div className="w-px h-8 rounded-full bg-hairline dark:bg-[#38332c]" />
        </div>

        {/* Right Panel (58% default): Study Assistant immediately, or Document | Study Assistant switcher when a lesson is active */}
        <section
          role="region"
          aria-label="Study Studio Workspace"
          className="flex-1 flex flex-col min-w-0 min-h-0 overflow-hidden"
        >
          {showDocumentSwitcher && activeLesson && (
            <div
              data-testid="right-pane-mode-switcher"
              className="h-10 px-4 border-b border-hairline dark:border-[#2b2824] bg-surface-soft/50 dark:bg-[#191816] flex items-center justify-between gap-2 shrink-0"
            >
              <div className="inline-flex items-center p-0.5 rounded-lg bg-[#efeae1] dark:bg-[#24221e] border border-hairline/80 dark:border-[#332f29]">
                <button
                  type="button"
                  aria-pressed={rightPaneMode === "document"}
                  onClick={() => setRightPaneMode("document")}
                  className={cn(
                    "inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium transition-all cursor-pointer",
                    rightPaneMode === "document"
                      ? "bg-white dark:bg-[#312d27] text-ink dark:text-zinc-100 shadow-2xs"
                      : "text-muted hover:text-ink dark:hover:text-zinc-200"
                  )}
                >
                  <BookOpen className="w-3.5 h-3.5 text-[#cc785c]" />
                  <span>Document</span>
                </button>
                <button
                  type="button"
                  aria-pressed={rightPaneMode === "assistant"}
                  onClick={() => setRightPaneMode("assistant")}
                  className={cn(
                    "inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium transition-all cursor-pointer",
                    rightPaneMode === "assistant"
                      ? "bg-white dark:bg-[#312d27] text-ink dark:text-zinc-100 shadow-2xs"
                      : "text-muted hover:text-ink dark:hover:text-zinc-200"
                  )}
                >
                  <Sparkles className="w-3.5 h-3.5 text-[#cc785c]" />
                  <span>Study Assistant</span>
                </button>
              </div>

              <button
                type="button"
                onClick={() => {
                  setActiveLessonId(null);
                  setRightPaneMode("assistant");
                }}
                aria-label="Close active lesson"
                className="p-1 rounded-md text-muted hover:text-ink dark:hover:text-zinc-200 hover:bg-black/5 dark:hover:bg-white/5 cursor-pointer"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          )}

          <div className="flex-1 min-h-0 overflow-hidden">
            {showDocumentSwitcher &&
            activeLesson &&
            rightPaneMode === "document" ? (
              <LessonDocumentPane
                lesson={activeLesson}
                folders={lessonFolders}
                paperTitleById={paperTitleById}
                onReviseWithAI={handleReviseWithAI}
                onSendToWriting={(lesson) =>
                  createWritingDraft(lesson.title, lesson.markdown_content)
                }
                onExportMarkdown={(lesson) =>
                  exportMarkdownFile(lesson.title, lesson.markdown_content)
                }
                onDeleted={handleLessonDeleted}
                onOpenPaperInReading={handleOpenPaperInReading}
              />
            ) : (
              <StudyAssistantPane
                threads={threads}
                activeThreadId={activeThreadId}
                messages={activeMessages}
                isLoadingThreads={isLoadingThreads}
                isLoadingMessages={isLoadingMessages}
                isStreaming={Boolean(streamingThreadId)}
                streamError={streamError}
                selectedNoteCount={selectedNoteIds.size}
                selectedPaperCount={selectedPaperCount}
                revisingLesson={revisingLesson}
                selectedModel={selectedModel}
                reasoningEffort={reasoningEffort}
                synthesisConfig={synthesisConfig}
                onSelectModel={setSelectedModel}
                onChangeReasoningEffort={setReasoningEffort}
                onChangeSynthesisConfig={setSynthesisConfig}
                onSendMessage={(msg, cfg) => void handleSendMessage(msg, cfg)}
                onStopStreaming={handleStopStreaming}
                onNewThread={handleNewThread}
                onSelectThread={handleSelectThread}
                onRenameThread={handleRenameThread}
                onArchiveThread={handleArchiveThread}
                onDeleteThread={handleDeleteThread}
                onClearSelection={handleClearSelection}
                onDetachRevisingLesson={() => setRevisingLessonId(null)}
                onSaveMessageAsLesson={handleOpenSaveReplyModal}
                onUpdateRevisingLesson={handleUpdateRevisingLesson}
                onSendToWriting={handleSendToWriting}
                onCitationNavigate={handleOpenPaperInReading}
                onDismissError={() => setStreamError(null)}
              />
            )}
          </div>
        </section>
      </div>

      {/* Create Note Dialog */}
      <CreateNoteDialog
        isOpen={isCreateNoteOpen}
        onClose={() => setIsCreateNoteOpen(false)}
        papers={paperOptions}
        onSubmit={async (payload) => {
          await createNoteMutation.mutateAsync({
            document_id: payload.document_id ?? null,
            selected_text: payload.selected_text,
            page_number: payload.page_number,
            bounding_boxes: payload.bounding_boxes ?? [],
            user_note: payload.user_note,
            tags: payload.tags,
          });
        }}
      />

      {/* Save as Lesson / Create Blank Lesson Modal */}
      <SaveLessonModal
        isOpen={saveLessonModal.isOpen}
        onClose={() => setSaveLessonModal(INITIAL_SAVE_MODAL_STATE)}
        mode={saveLessonModal.mode}
        initialTitle={saveLessonModal.title}
        initialFormatType={saveLessonModal.formatType}
        initialMarkdownContent={saveLessonModal.markdownContent}
        sourceNoteIds={saveLessonModal.sourceNoteIds}
        sourceDocumentIds={saveLessonModal.sourceDocumentIds}
        sourceAttributions={saveLessonModal.sourceAttributions}
        onSaved={(created) => {
          setActiveLessonId(created.id);
          if (saveLessonModal.mode === "create-blank") {
            setActiveLeftTab("lessons");
            setRightPaneMode("document");
          }
        }}
      />
    </div>
  );
}
