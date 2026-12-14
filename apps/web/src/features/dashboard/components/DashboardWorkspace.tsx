import { useState, useRef, useEffect, useMemo, useCallback } from "react";
import { useSearchParams, useNavigate } from "react-router-dom";
import {
  Sparkles,
  BookMarked,
  BookmarkPlus,
  Check,
  ListTree,
  Quote,
  MessageSquare,
  User,
  Square,
  ExternalLink,
  PanelLeft,
  FileText,
  Minimize2,
  X,
  AlertCircle,
  CheckCircle2,
  Info,
  NotebookPen,
} from "lucide-react";
import type { ChatMessage } from "@/types/dashboard";
import type { FeedbackSummary } from "@/features/feedback/api/feedbackApi";
import {
  AttachmentChipsBar,
  ContextualRecentChats,
  UnifiedReasoningTrace,
  findPrecedingUserPrompt,
  FollowUpSuggestionsBar,
  formatReadingQuoteSourceLabel,
  MessageActionBar,
  normalizeQuotesMetadata,
  QuoteChipsBar,
  stripCitationMarkupForCopy,
  WorkspaceThreadSwitcher,
  type QueuedQuoteItem,
  type RecentChatItem,
  type WorkspaceThread,
} from "@/components/shared/chat";
import { normalizeAttachmentsMetadata } from "@/features/attachments/api/attachmentsApi";
import type { BoundingBox } from "@/types/api";
import { useDashboardStore } from "../stores/useDashboardStore";
import {
  useWorkspaceStore,
  MIN_SPLIT_RATIO,
  MAX_SPLIT_RATIO,
  DEFAULT_SPLIT_RATIO,
  MIN_PDF_PANEL_WIDTH_PX,
  MIN_CHAT_PANEL_WIDTH_PX,
} from "../stores/useWorkspaceStore";
import { useReaderStore } from "@/features/reader/stores/useReaderStore";
import {
  deriveShortPaperLabel,
  getSessionPaperMeta,
} from "@/features/reader/utils/paperColorPalette";
import { AcademicMarkdownRenderer } from "@/components/shared/AcademicMarkdownRenderer";
import { TypingWaveIndicator } from "@/components/shared/TypingWaveIndicator";
import { DocumentGroundedSummaryCard } from "./DocumentGroundedSummaryCard";
import { PresuppositionBanner } from "./PresuppositionBanner";
import { DashboardChatInputBox } from "./DashboardChatInputBox";
import { DocumentTabBar } from "@/features/reader/components/DocumentTabBar";
import { ViewportControls } from "@/features/reader/components/ViewportControls";
import { PdfCanvasViewer } from "@/features/reader/components/PdfCanvasViewer";
import { AbstractOnlyViewer } from "@/features/reader/components/AbstractOnlyViewer";
import { DocumentStructureSheet } from "@/features/reader/components/DocumentStructureSheet";
import { DocumentChunksSheet } from "@/features/reader/components/DocumentChunksSheet";
import { ReferenceListModal } from "@/features/reader/components/ReferenceListModal";
import { NotesPanelContainer } from "@/features/notes/components/NotesPanelContainer";
import { CreateNoteDialog } from "@/features/notes/components/CreateNoteDialog";
import { AddDocumentModal } from "@/features/sessions/components/AddDocumentModal";
import { SessionSettingsModal } from "@/features/sessions/components/SessionSettingsModal";
import { sessionsApi, type SessionThreadItem } from "@/features/sessions/api/sessionsApi";
import { ParseConfigModal } from "@/features/documents/components/ParseConfigModal";
import { StarDocumentModal } from "@/features/documents/components/StarDocumentModal";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  useDocumentsList,
  useDocumentDetail,
  useDocumentStatusQuery,
  useDocumentStructure,
  useDocumentReferences,
  useDocumentSummary,
  useDeleteDocumentMutation,
  DOCUMENT_QUERY_KEYS,
} from "@/features/documents/hooks/useDocumentQueries";
import {
  useAddSessionDocumentMutation,
  useUpdateSessionViewportMutation,
  useSessionDetail,
  useUpdateSessionMetadataMutation,
  useDeleteSessionMutation,
} from "@/features/sessions/hooks/useSessionsQuery";
import {
  useNotesList,
  useCreateNoteMutation,
  useUpdateNoteMutation,
  useDeleteNoteMutation,
} from "@/features/notes/hooks/useNotesQuery";
import { notesApi } from "@/features/notes/api/notesApi";
import { documentsApi, type DocumentSummaryResponse } from "@/features/documents/api/documentsApi";
import { discoveryApi, type ScholarlyPaper } from "@/features/discovery/api/discoveryApi";
import { computeBoundingBoxStyle } from "@/lib/bounding-box-scaler";
import { mapSessionTurnsToChatMessages } from "../hooks/useStreamingChat";
import type { DocumentListItem } from "@/types/document";
import { cn } from "@/lib/utils";

export const READING_STARTER_PROMPTS: ReadonlyArray<{ label: string; prompt: string }> = [
  {
    label: "Summarize Paper",
    prompt:
      "Tóm tắt súc tích bài báo này bằng tiếng Việt gồm mục tiêu, phương pháp cốt lõi và kết quả thực nghiệm chính, kèm trích dẫn vị trí gốc trong bài.",
  },
  {
    label: "Key Contributions",
    prompt:
      "Phân tích các đóng góp cốt lõi và điểm đột phá của bài báo này bằng tiếng Việt, đối chiếu số liệu thực nghiệm và gắn trích dẫn chính xác.",
  },
  {
    label: "Methodology & Formulas",
    prompt:
      "Giải phẫu chi tiết kiến trúc mô hình và các công thức toán học trọng tâm của bài báo bằng tiếng Việt, kèm trích dẫn trực tiếp tới từng phần trong PDF.",
  },
  {
    label: "Limitations & Gaps",
    prompt:
      "Chỉ ra các hạn chế chính, thách thức kỹ thuật và hướng nghiên cứu mở của bài báo này bằng tiếng Việt, có trích dẫn căn cứ từ nội dung bài.",
  },
];

interface DashboardWorkspaceProps {
  messages: ChatMessage[];
  inputText: string;
  onChangeText: (text: string) => void;
  onSend: (
    text?: string,
    options?: { quotes?: QueuedQuoteItem[]; images?: File[]; threadId?: string | null }
  ) => void | Promise<void>;
  isGenerating: boolean;
  onStopGeneration: () => void;
  onUploadFile?: (file: File) => void;
  onResetChat: () => void;
  onThreadMessagesSync?: (messages: ChatMessage[]) => void;
  onFeedbackChange?: (messageId: string, feedback: FeedbackSummary | null) => void;
  onRetryWithFeedback?: (
    message: ChatMessage,
    category: string | null,
    details: string | null
  ) => void | Promise<void>;
  summary?: DocumentSummaryResponse | null;
  sessionId?: string;
  sessionTitle?: string;
  sessionVersion?: number;
  documentCount?: number;
  createdAt?: string;
  onDeletedSession?: () => void;
  initialAssistantOpen?: boolean;
}



export function DashboardWorkspace({
  messages = [],
  inputText = "",
  onChangeText = () => {},
  onSend = () => {},
  isGenerating = false,
  onStopGeneration = () => {},
  onUploadFile,
  onResetChat = () => {},
  onThreadMessagesSync,
  onFeedbackChange,
  onRetryWithFeedback,
  summary = null,
  sessionId,
  sessionTitle,
  sessionVersion: initialSessionVersion,
  documentCount = 1,
  createdAt = new Date().toISOString(),
  onDeletedSession,
  initialAssistantOpen = true,
}: Partial<DashboardWorkspaceProps> = {}) {
  const navigate = useNavigate();
  const [isAssistantOpen, setIsAssistantOpen] = useState(initialAssistantOpen);
  // Store States
  const activeBboxStore = useDashboardStore((s) => s.activeBbox);
  const activeLineQuadsStore = useDashboardStore((s) => s.activeLineQuads);
  const setActiveBboxStore = useDashboardStore((s) => s.setActiveBbox);
  const toggleSidebar = useDashboardStore((s) => s.toggleSidebar);
  const chatScopeMode = useDashboardStore((s) => s.chatScopeMode);
  const setChatScopeMode = useDashboardStore((s) => s.setChatScopeMode);
  const activeSessionId = useWorkspaceStore((s) => s.activeSessionId);
  const workspaceDocId = useWorkspaceStore((s) => s.activeDocumentId);
  const workspaceDocTitle = useWorkspaceStore((s) => s.documentTitle);
  const activeRightTab = useWorkspaceStore((s) => s.activeRightTab);
  const setActiveRightTab = useWorkspaceStore((s) => s.setActiveRightTab);
  const setDocument = useWorkspaceStore((s) => s.setDocument);

  // Module 1: Resizable Split-Pane, Zen Focus Modes & Multi-Quote Queue
  const splitRatio = useWorkspaceStore((s) => s.splitRatio);
  const setSplitRatio = useWorkspaceStore((s) => s.setSplitRatio);
  const zenMode = useWorkspaceStore((s) => s.zenMode);
  const setZenMode = useWorkspaceStore((s) => s.setZenMode);
  const queuedQuotes = useWorkspaceStore((s) => s.queuedQuotes);
  const addQueuedQuote = useWorkspaceStore((s) => s.addQueuedQuote);
  const removeQueuedQuote = useWorkspaceStore((s) => s.removeQueuedQuote);
  const clearQueuedQuotes = useWorkspaceStore((s) => s.clearQueuedQuotes);

  const workspaceContainerRef = useRef<HTMLDivElement>(null);
  const paperReaderSectionRef = useRef<HTMLElement>(null);
  const assistantPaneSectionRef = useRef<HTMLElement>(null);
  const liveSplitRatioRef = useRef<number>(splitRatio);
  const rafSplitIdRef = useRef<number | null>(null);
  const [isDraggingSplit, setIsDraggingSplit] = useState(false);

  useEffect(() => {
    if (!isDraggingSplit) {
      liveSplitRatioRef.current = splitRatio;
    }
  }, [splitRatio, isDraggingSplit]);

  // Drag handlers for Resizable Split-Pane (60fps direct CSS var mutation via rAF)
  const handleDividerPointerDown = (e: React.PointerEvent) => {
    e.preventDefault();
    liveSplitRatioRef.current = splitRatio;
    setIsDraggingSplit(true);
  };

  useEffect(() => {
    if (!isDraggingSplit) return;

    const prevCursor = document.body.style.cursor;
    const prevUserSelect = document.body.style.userSelect;
    document.body.style.cursor = "col-resize";
    document.body.style.userSelect = "none";
    if (paperReaderSectionRef.current) {
      paperReaderSectionRef.current.style.pointerEvents = "none";
    }
    if (assistantPaneSectionRef.current) {
      assistantPaneSectionRef.current.style.pointerEvents = "none";
    }

    const applyRatioToDom = (ratio: number) => {
      paperReaderSectionRef.current?.style.setProperty("--split-ratio", `${ratio}%`);
      assistantPaneSectionRef.current?.style.setProperty("--split-ratio-right", `${100 - ratio}%`);
    };

    const handlePointerMove = (e: PointerEvent) => {
      if (!workspaceContainerRef.current) return;
      const rect = workspaceContainerRef.current.getBoundingClientRect();
      const totalWidth = rect.width;
      if (totalWidth <= 0) return;

      const currentX = e.clientX - rect.left;
      const rawRatio = (currentX / totalWidth) * 100;

      // Enforce both pixel minimums (PDF >= 400px, Chat >= 360px) and percentage bounds [35%, 65%]
      const minPdfRatio = Math.max(MIN_SPLIT_RATIO, (MIN_PDF_PANEL_WIDTH_PX / totalWidth) * 100);
      const maxPdfRatio = Math.min(
        MAX_SPLIT_RATIO,
        ((totalWidth - MIN_CHAT_PANEL_WIDTH_PX) / totalWidth) * 100
      );

      const effectiveMin = Math.min(DEFAULT_SPLIT_RATIO, minPdfRatio);
      const effectiveMax = Math.max(DEFAULT_SPLIT_RATIO, maxPdfRatio);

      const clampedRatio = Math.max(effectiveMin, Math.min(effectiveMax, rawRatio));
      const nextRatio = Math.round(clampedRatio * 10) / 10;
      liveSplitRatioRef.current = nextRatio;

      if (typeof window !== "undefined" && typeof window.requestAnimationFrame === "function") {
        if (rafSplitIdRef.current !== null) {
          window.cancelAnimationFrame(rafSplitIdRef.current);
        }
        rafSplitIdRef.current = window.requestAnimationFrame(() => {
          applyRatioToDom(liveSplitRatioRef.current);
          rafSplitIdRef.current = null;
        });
      } else {
        applyRatioToDom(nextRatio);
      }
    };

    const handlePointerUp = () => {
      if (rafSplitIdRef.current !== null && typeof window !== "undefined") {
        window.cancelAnimationFrame(rafSplitIdRef.current);
        rafSplitIdRef.current = null;
      }
      setSplitRatio(liveSplitRatioRef.current);
      setIsDraggingSplit(false);
    };

    window.addEventListener("pointermove", handlePointerMove);
    window.addEventListener("pointerup", handlePointerUp);
    window.addEventListener("pointercancel", handlePointerUp);
    return () => {
      window.removeEventListener("pointermove", handlePointerMove);
      window.removeEventListener("pointerup", handlePointerUp);
      window.removeEventListener("pointercancel", handlePointerUp);
      if (rafSplitIdRef.current !== null && typeof window !== "undefined") {
        window.cancelAnimationFrame(rafSplitIdRef.current);
        rafSplitIdRef.current = null;
      }
      document.body.style.cursor = prevCursor;
      document.body.style.userSelect = prevUserSelect;
      if (paperReaderSectionRef.current) {
        paperReaderSectionRef.current.style.pointerEvents = "";
      }
      if (assistantPaneSectionRef.current) {
        assistantPaneSectionRef.current.style.pointerEvents = "";
      }
    };
  }, [isDraggingSplit, setSplitRatio]);

  const handleDividerKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowLeft") {
      e.preventDefault();
      setSplitRatio(Math.max(MIN_SPLIT_RATIO, splitRatio - 2));
    } else if (e.key === "ArrowRight") {
      e.preventDefault();
      setSplitRatio(Math.min(MAX_SPLIT_RATIO, splitRatio + 2));
    } else if (e.key === "Home" || e.key === "Enter") {
      e.preventDefault();
      setSplitRatio(DEFAULT_SPLIT_RATIO);
    }
  };

  // Exit Zen Reading Mode with Escape key
  useEffect(() => {
    if (zenMode === "none") return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setZenMode("none");
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [zenMode, setZenMode]);

  // Responsive mobile/tablet view switcher state
  const [mobileActiveView, setMobileActiveView] = useState<"reader" | "workspace">("reader");

  // On mobile screens, automatically switch to reader view when a citation or bbox is selected
  const prevBboxRef = useRef(activeBboxStore);
  useEffect(() => {
    if (activeBboxStore && activeBboxStore !== prevBboxRef.current) {
      prevBboxRef.current = activeBboxStore;
      const raf = requestAnimationFrame(() => {
        setMobileActiveView("reader");
      });
      return () => cancelAnimationFrame(raf);
    }
    prevBboxRef.current = activeBboxStore;
  }, [activeBboxStore]);

  const effectiveSessionId = sessionId || activeSessionId || "";

  const readerDocId = useReaderStore((s) => s.activeDocumentId);
  const openDocumentIds = useReaderStore((s) => s.openDocumentIds);
  const setActiveDocumentId = useReaderStore((s) => s.setActiveDocumentId);
  const addOpenDocument = useReaderStore((s) => s.addOpenDocument);
  const removeOpenDocument = useReaderStore((s) => s.removeOpenDocument);
  const zoomRatio = useReaderStore((s) => s.zoomRatio);
  const zoomIn = useReaderStore((s) => s.zoomIn);
  const zoomOut = useReaderStore((s) => s.zoomOut);
  const resetZoom = useReaderStore((s) => s.resetZoom);
  const currentPage = useReaderStore((s) => s.currentPage);
  const pageNavigationNonce = useReaderStore((s) => s.pageNavigationNonce);
  const totalPages = useReaderStore((s) => s.totalPages);
  const setCurrentPage = useReaderStore((s) => s.setCurrentPage);
  const navigateToPage = useReaderStore((s) => s.navigateToPage);
  const setTotalPages = useReaderStore((s) => s.setTotalPages);
  const rotationDeg = useReaderStore((s) => s.rotationDeg);
  const rotateClockwise = useReaderStore((s) => s.rotateClockwise);
  const activeBboxReader = useReaderStore((s) => s.activeBbox);
  const activeBboxesReader = useReaderStore((s) => s.activeBboxes);
  const setActiveCitation = useReaderStore((s) => s.setActiveCitation);

  // Active Bbox Synchronization
  const activeBbox = activeBboxStore || activeBboxReader;

  // Clear stale bounding box whenever switching Reading sessions
  const prevBboxSessionRef = useRef<string | null>(null);
  useEffect(() => {
    if (prevBboxSessionRef.current !== null && prevBboxSessionRef.current !== effectiveSessionId) {
      setActiveBboxStore(null);
      setActiveCitation(null, null);
    }
    prevBboxSessionRef.current = effectiveSessionId;
  }, [effectiveSessionId, setActiveBboxStore, setActiveCitation]);

  // Local Modal States
  const [isAddDocOpen, setIsAddDocOpen] = useState(false);
  const [isCreateNoteOpen, setIsCreateNoteOpen] = useState(false);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [isPdfSearchOpen, setIsPdfSearchOpen] = useState(false);
  const [savedNoteMessageIds, setSavedNoteMessageIds] = useState<Record<string, boolean>>({});
  const [savingNoteMessageId, setSavingNoteMessageId] = useState<string | null>(null);
  const [noteInitialText, setNoteInitialText] = useState("");
  const [notePageNumber, setNotePageNumber] = useState(1);
  const [focusedNoteId, setFocusedNoteId] = useState<string | null>(null);
  const [isStructureSheetOpen, setIsStructureSheetOpen] = useState(false);
  const [isChunksSheetOpen, setIsChunksSheetOpen] = useState(false);
  const [searchParams, setSearchParams] = useSearchParams();
  const isRefModalOpen = searchParams.get("view") === "references";
  const deepLinkDocId = searchParams.get("doc")?.trim() || null;
  const deepLinkPageRaw = searchParams.get("page");
  const deepLinkNoteId = searchParams.get("note")?.trim() || null;
  const deepLinkTab = searchParams.get("tab")?.trim() || null;

  const appliedDeepLinkUiRef = useRef<string | null>(null);
  const appliedDeepLinkDocRef = useRef<string | null>(null);

  useEffect(() => {
    const hasUiParams = Boolean(deepLinkPageRaw || deepLinkNoteId || deepLinkTab);
    if (!hasUiParams) return;
    const key = `${effectiveSessionId}:${deepLinkPageRaw ?? ""}:${deepLinkNoteId ?? ""}:${deepLinkTab ?? ""}`;
    if (appliedDeepLinkUiRef.current === key) return;
    appliedDeepLinkUiRef.current = key;

    if (
      deepLinkTab === "notes" ||
      deepLinkTab === "chat" ||
      deepLinkTab === "summary" ||
      deepLinkTab === "structure" ||
      deepLinkTab === "references"
    ) {
      setActiveRightTab(deepLinkTab);
      setIsAssistantOpen(true);
      setMobileActiveView("workspace");
    } else if (deepLinkNoteId) {
      setActiveRightTab("notes");
      setIsAssistantOpen(true);
      setMobileActiveView("workspace");
    }

    if (deepLinkNoteId) {
      setFocusedNoteId(deepLinkNoteId);
    }

    if (deepLinkPageRaw) {
      const targetPage = Math.max(1, Number.parseInt(deepLinkPageRaw, 10) || 1);
      navigateToPage(targetPage);
    }
  }, [
    effectiveSessionId,
    deepLinkPageRaw,
    deepLinkNoteId,
    deepLinkTab,
    setActiveRightTab,
    navigateToPage,
  ]);

  const handleOpenReferences = useCallback(() => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      next.set("view", "references");
      return next;
    });
  }, [setSearchParams]);

  const handleCloseReferences = useCallback(() => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      next.delete("view");
      return next;
    });
  }, [setSearchParams]);

  // Session Mutations
  const updateTitleMutation = useUpdateSessionMetadataMutation();
  const deleteMutation = useDeleteSessionMutation();

  const handleUpdateTitle = async (newTitle: string, version: number) => {
    if (!sessionId) return;
    await updateTitleMutation.mutateAsync({
      sessionId,
      title: newTitle,
      etag: `v${version}`,
    });
  };

  const handleDeleteSession = async () => {
    if (!sessionId) return;
    await deleteMutation.mutateAsync(sessionId);
    onDeletedSession?.();
  };

  // Real-Time Grounded Summary Stream State
  const [isStreamingSummary, setIsStreamingSummary] = useState(false);
  const [streamedSummary, setStreamedSummary] = useState<DocumentSummaryResponse | null>(null);
  const [workspaceToast, setWorkspaceToast] = useState<{
    type: "success" | "warning" | "error" | "info";
    message: string;
  } | null>(null);
  const toastTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const showToast = useCallback(
    (type: "success" | "warning" | "error" | "info", message: string) => {
      if (toastTimerRef.current) {
        clearTimeout(toastTimerRef.current);
      }
      setWorkspaceToast({ type, message });
      toastTimerRef.current = setTimeout(() => {
        setWorkspaceToast(null);
      }, 5000);
    },
    []
  );

  useEffect(() => {
    return () => {
      if (toastTimerRef.current) {
        clearTimeout(toastTimerRef.current);
      }
    };
  }, []);

  const bboxRef = useRef<HTMLDivElement | null>(null);
  const chatScrollRef = useRef<HTMLDivElement | null>(null);
  const [composerFocusTrigger, setComposerFocusTrigger] = useState(0);

  const handleSelectFollowUp = useCallback(
    (suggestion: string) => {
      onChangeText(suggestion);
      setComposerFocusTrigger((n) => n + 1);
    },
    [onChangeText]
  );

  // TanStack Queries & Mutations
  const { data: documentsData, isLoading: isLoadingDocs } = useDocumentsList();
  const activeDocumentId = readerDocId || workspaceDocId;
  const { data: documentDetail, isLoading: isLoadingDocDetail } = useDocumentDetail(activeDocumentId);
  const { data: documentStructure } = useDocumentStructure(activeDocumentId);
  const { data: documentReferences } = useDocumentReferences(activeDocumentId);
  const { data: liveSummary } = useDocumentSummary(
    activeRightTab === "summary" ? activeDocumentId : null
  );
  const { data: sessionDetail } = useSessionDetail(activeSessionId);

  const deleteDocMutation = useDeleteDocumentMutation();
  const addSessionDocMutation = useAddSessionDocumentMutation();
  const createNoteMutation = useCreateNoteMutation();
  const updateNoteMutation = useUpdateNoteMutation();
  const deleteNoteMutation = useDeleteNoteMutation();

  const { data: activeDocNotesData } = useNotesList(
    {
      session_id: effectiveSessionId || undefined,
      document_id:
        activeDocumentId && activeDocumentId !== "doc-default"
          ? activeDocumentId
          : undefined,
      per_page: 200,
    },
    {
      enabled: Boolean(
        effectiveSessionId &&
          activeDocumentId &&
          activeDocumentId !== "doc-default"
      ),
    }
  );

  const activeDocHighlights = useMemo(() => {
    const items = activeDocNotesData?.data || [];
    return items
      .filter(
        (n) =>
          Array.isArray(n.bounding_boxes) &&
          n.bounding_boxes.length > 0 &&
          (!n.document_id || n.document_id === activeDocumentId) &&
          (!effectiveSessionId || !n.session_id || n.session_id === effectiveSessionId)
      )
      .map((n) => ({
        id: n.id,
        page_number: n.page_number,
        bounding_boxes: n.bounding_boxes,
        highlight_color: n.highlight_color || "amber",
        selected_text: n.selected_text,
        user_note: n.user_note,
      }));
  }, [activeDocNotesData?.data, activeDocumentId, effectiveSessionId]);

  const currentDocTitle =
    documentDetail?.title ||
    workspaceDocTitle ||
    "Tài liệu nghiên cứu";

  // Effective Documents List for Multi-Paper Tab Bar
  const effectiveOpenIds = useMemo(() => {
    if (openDocumentIds.length > 0) return openDocumentIds;
    if (activeDocumentId && activeDocumentId !== "doc-default") return [activeDocumentId];
    return [];
  }, [openDocumentIds, activeDocumentId]);

  useEffect(() => {
    if (!deepLinkDocId) return;
    const key = `${effectiveSessionId}:${deepLinkDocId}:${deepLinkPageRaw ?? ""}`;
    if (appliedDeepLinkDocRef.current === key) return;
    if (effectiveOpenIds.includes(deepLinkDocId)) {
      appliedDeepLinkDocRef.current = key;
      if (activeDocumentId !== deepLinkDocId) {
        setActiveDocumentId(deepLinkDocId);
        setDocument(deepLinkDocId, null);
      }
      if (deepLinkPageRaw) {
        const targetPage = Math.max(1, Number.parseInt(deepLinkPageRaw, 10) || 1);
        navigateToPage(targetPage);
      }
    }
  }, [
    effectiveSessionId,
    deepLinkDocId,
    deepLinkPageRaw,
    effectiveOpenIds,
    activeDocumentId,
    setActiveDocumentId,
    setDocument,
    navigateToPage,
  ]);

  const effectiveDocuments: DocumentListItem[] = useMemo(() => {
    if (effectiveOpenIds.length === 0) return [];
    const docMap = new Map<string, DocumentListItem>();

    for (const doc of documentsData?.data || []) {
      docMap.set(doc.id, doc);
    }

    for (const sDoc of sessionDetail?.data?.documents || []) {
      const existing = docMap.get(sDoc.id);
      docMap.set(sDoc.id, {
        ...(existing || {}),
        id: sDoc.id,
        filename: sDoc.filename || existing?.filename || "paper.pdf",
        title: sDoc.title ?? existing?.title ?? null,
        status: sDoc.status || existing?.status || "completed",
        file_size_bytes: sDoc.file_size_bytes ?? existing?.file_size_bytes,
        is_persistent: existing?.is_persistent ?? false,
        created_at: sDoc.added_at || existing?.created_at || new Date().toISOString(),
      });
    }

    if (documentDetail?.id) {
      const existing = docMap.get(documentDetail.id);
      docMap.set(documentDetail.id, {
        ...(existing || {}),
        id: documentDetail.id,
        filename: documentDetail.filename || existing?.filename || "paper.pdf",
        title: documentDetail.title ?? existing?.title ?? null,
        authors: documentDetail.authors ?? existing?.authors ?? null,
        publication_year: documentDetail.publication_year ?? existing?.publication_year ?? null,
        status: documentDetail.status || existing?.status || "completed",
        file_size_bytes: documentDetail.file_size_bytes ?? existing?.file_size_bytes,
        page_count: documentDetail.page_count ?? existing?.page_count,
        is_persistent: documentDetail.is_persistent ?? existing?.is_persistent ?? false,
        created_at: documentDetail.created_at || existing?.created_at || new Date().toISOString(),
      });
    }

    if (docMap.size > 0) {
      return Array.from(docMap.values());
    }

    if (workspaceDocId && workspaceDocId !== "doc-default") {
      return [
        {
          id: workspaceDocId,
          filename: `${currentDocTitle}.pdf`,
          title: currentDocTitle,
          status: "completed",
          is_persistent: true,
          created_at: new Date().toISOString(),
        },
      ];
    }
    return [];
  }, [effectiveOpenIds.length, documentsData, sessionDetail?.data?.documents, documentDetail, workspaceDocId, currentDocTitle]);

  const sessionPaperMeta = useMemo(
    () => getSessionPaperMeta(effectiveOpenIds, effectiveDocuments),
    [effectiveOpenIds, effectiveDocuments]
  );

  // Page Sync when activeBbox changes
  useEffect(() => {
    if (activeBbox && activeBbox[4]) {
      setCurrentPage(activeBbox[4]);
    }
  }, [activeBbox, setCurrentPage]);

  // Scroll active Bbox into view locally inside viewer container
  useEffect(() => {
    if (activeBbox && activeBbox[4] && bboxRef.current) {
      const container = bboxRef.current.closest<HTMLElement>(".overflow-auto, .overflow-y-auto");
      if (container && typeof container.scrollTo === "function") {
        const containerRect = container.getBoundingClientRect();
        const bboxRect = bboxRef.current.getBoundingClientRect();
        const relativeTop = bboxRect.top - containerRect.top + container.scrollTop;
        const targetScrollTop = relativeTop - container.clientHeight / 2 + bboxRect.height / 2;
        container.scrollTo({ top: Math.max(0, targetScrollTop), behavior: "smooth" });
      }
    }
  }, [activeBbox]);

  // Auto-scroll chat stream
  useEffect(() => {
    if (chatScrollRef.current) {
      chatScrollRef.current.scrollTop = chatScrollRef.current.scrollHeight;
    }
  }, [messages, isGenerating]);

  // Sync page count from document detail (and reset stale page counts for abstract_only docs)
  useEffect(() => {
    if (documentDetail?.page_count && documentDetail.page_count > 0) {
      setTotalPages(documentDetail.page_count);
    } else if (
      documentDetail &&
      (documentDetail.status === "abstract_only" ||
        documentDetail.access_status === "abstract_only" ||
        documentDetail.access_status === "paywalled" ||
        documentDetail.file_size_bytes === 0)
    ) {
      setCurrentPage(1);
      setTotalPages(0);
    }
  }, [
    documentDetail?.id,
    documentDetail?.page_count,
    documentDetail?.status,
    documentDetail?.access_status,
    documentDetail?.file_size_bytes,
    setCurrentPage,
    setTotalPages,
  ]);

  const handleSelectDoc = (docId: string) => {
    setCurrentPage(1);
    setTotalPages(0);
    setActiveDocumentId(docId);
  };

  const handleCloseDoc = async (docId: string) => {
    if (effectiveOpenIds.length <= 1) {
      showToast("info", "Phiên đọc cần giữ lại ít nhất 1 bài báo.");
      return;
    }
    removeOpenDocument(docId);
    if (activeDocumentId === docId) {
      const remaining = openDocumentIds.filter((id) => id !== docId);
      if (remaining.length > 0) {
        setActiveDocumentId(remaining[0]);
        setDocument(remaining[0], null);
      } else {
        setActiveDocumentId("");
        setDocument("", null);
      }
    }
    if (effectiveSessionId && docId !== "doc-default") {
      try {
        await sessionsApi.removeDocumentFromSession(effectiveSessionId, docId);
      } catch (err) {
        console.error("Failed to remove document from session:", err);
      }
    }
  };

  const handleDeleteDoc = async (docId: string) => {
    if (effectiveOpenIds.length <= 1) {
      showToast("info", "Phiên đọc cần giữ lại ít nhất 1 bài báo.");
      return;
    }
    if (docId === "doc-default") {
      removeOpenDocument(docId);
      return;
    }
    await deleteDocMutation.mutateAsync(docId);
    removeOpenDocument(docId);
    if (activeDocumentId === docId) {
      const remaining = openDocumentIds.filter((id) => id !== docId);
      if (remaining.length > 0) {
        setActiveDocumentId(remaining[0]);
        setDocument(remaining[0], null);
      } else {
        setActiveDocumentId("");
        setDocument("", null);
      }
    }
    queryClient.invalidateQueries({ queryKey: DOCUMENT_QUERY_KEYS.lists() });
  };

  const [isParseConfigOpen, setIsParseConfigOpen] = useState(false);
  const [isStarModalOpen, setIsStarModalOpen] = useState(false);
  const [starTargetDoc, setStarTargetDoc] = useState<{ id: string; title: string; isStarred: boolean } | null>(null);

  const handleToggleStar = async (docId: string) => {
    const doc = effectiveDocuments.find((d) => d.id === docId);
    setStarTargetDoc({
      id: docId,
      title: doc?.title || doc?.filename || currentDocTitle,
      isStarred: Boolean(doc?.is_persistent),
    });
    setIsStarModalOpen(true);
  };

  const handleOpenParseConfig = () => {
    if (!activeDocumentId || activeDocumentId === "doc-default") return;
    setIsParseConfigOpen(true);
  };

  const handleReextractReferences = async () => {
    if (!activeDocumentId || activeDocumentId === "doc-default") return;
    try {
      if (typeof documentsApi.resolveReferences === "function") {
        await documentsApi.resolveReferences(activeDocumentId, { forceRefresh: true });
      } else {
        await documentsApi.extractReferences(activeDocumentId, true);
      }
      queryClient.invalidateQueries({ queryKey: DOCUMENT_QUERY_KEYS.references(activeDocumentId) });
      showToast("success", "Đã phân giải lại danh sách tài liệu tham khảo.");
    } catch (err) {
      const msg =
        err instanceof Error
          ? err.message
          : "Không thể phân giải lại tài liệu tham khảo.";
      showToast("error", msg);
      throw err;
    }
  };

  const handleAddByDocumentId = async (docId: string) => {
    if (activeSessionId) {
      await addSessionDocMutation.mutateAsync({
        sessionId: activeSessionId,
        data: { source_type: "document_id", document_id: docId },
      });
    }
    addOpenDocument(docId);
    setActiveDocumentId(docId);
  };

  const handleAddByUrl = async (url: string, title?: string) => {
    if (activeSessionId) {
      const res = await addSessionDocMutation.mutateAsync({
        sessionId: activeSessionId,
        data: { source_type: "url", url, title },
      });
      const docs = res?.documents || [];
      const addedDoc = docs[docs.length - 1];
      if (addedDoc?.id) {
        addOpenDocument(addedDoc.id);
        setActiveDocumentId(addedDoc.id);
      }
      queryClient.invalidateQueries({ queryKey: DOCUMENT_QUERY_KEYS.lists() });
    }
  };

  const handleAddByPaper = async (paper: ScholarlyPaper) => {
    const resolvedUrl =
      paper.pdf_url ||
      (paper.arxiv_id ? `https://arxiv.org/pdf/${paper.arxiv_id}.pdf` : undefined) ||
      (paper.doi ? `https://doi.org/${paper.doi}` : undefined);

    if (activeSessionId) {
      const res = await addSessionDocMutation.mutateAsync({
        sessionId: activeSessionId,
        data: {
          source_type: "paper",
          url: resolvedUrl,
          title: paper.title,
          paper_metadata: paper as unknown as Record<string, unknown>,
        },
      });
      const docs = res?.documents || [];
      const targetTitle = paper.title.trim().toLowerCase();
      const addedDoc =
        docs.find((d) => (d.title || "").trim().toLowerCase() === targetTitle) ||
        docs[docs.length - 1];
      if (addedDoc?.id) {
        addOpenDocument(addedDoc.id);
        setActiveDocumentId(addedDoc.id);
      }
      queryClient.invalidateQueries({ queryKey: DOCUMENT_QUERY_KEYS.lists() });
    } else {
      const res = await discoveryApi.openReading(paper);
      if (res?.session_id) {
        navigate(`/reading/${res.session_id}`);
      }
    }
  };

  const handleAddByFile = async (file: File) => {
    const uploaded = await documentsApi.uploadDocument(file, activeSessionId || undefined);
    if (uploaded?.id) {
      addOpenDocument(uploaded.id);
      setActiveDocumentId(uploaded.id);
      queryClient.invalidateQueries({ queryKey: DOCUMENT_QUERY_KEYS.lists() });
      if (activeSessionId) {
        queryClient.invalidateQueries({ queryKey: ["sessions", activeSessionId, "documents"] });
      }
    }
  };

  const handleAddToNote = (
    selectedText: string,
    pageNumber: number,
    bbox?: BoundingBox | null,
    bboxes?: BoundingBox[] | null
  ) => {
    setNoteInitialText(selectedText);
    setNotePageNumber(pageNumber);
    if (bbox) {
      setActiveBboxStore(bbox, bboxes ?? null);
      setActiveCitation(null, bbox, pageNumber);
    }
    setIsCreateNoteOpen(true);
  };

  const handleAddToChat = (
    selectedText: string,
    pageNumber: number,
    bbox?: BoundingBox | null,
    bboxes?: BoundingBox[] | null
  ) => {
    setActiveRightTab("chat");
    setMobileActiveView("workspace");
    setIsAssistantOpen(true);
    addQueuedQuote({
      text: selectedText,
      sourceLabel: formatReadingQuoteSourceLabel(
        currentDocTitle,
        pageNumber,
        documentDetail?.filename
      ),
      documentId: activeDocumentId ?? null,
      pageNumber,
      bbox: bbox ?? null,
      bboxes: bboxes ?? null,
      documentTitle: currentDocTitle,
    });
    if (bbox) {
      setActiveBboxStore(bbox, bboxes ?? null);
      setActiveCitation(null, bbox, pageNumber);
    }
  };

  const handleQuoteClick = useCallback(
    (quote: QueuedQuoteItem) => {
      if (
        quote.documentId &&
        quote.documentId !== activeDocumentId &&
        (effectiveOpenIds.length === 0 || effectiveOpenIds.includes(quote.documentId))
      ) {
        setTotalPages(0);
        setActiveDocumentId(quote.documentId);
        setDocument(quote.documentId, null);
      }
      if (quote.bbox) {
        setActiveBboxStore(quote.bbox, quote.bboxes ?? null);
        setActiveCitation(null, quote.bbox, quote.pageNumber ?? quote.bbox[4]);
        navigateToPage(quote.pageNumber ?? quote.bbox[4]);
      } else if (quote.pageNumber) {
        setActiveBboxStore(null, null);
        setActiveCitation(null, null, quote.pageNumber);
        navigateToPage(quote.pageNumber);
      }
      setMobileActiveView("reader");
    },
    [
      activeDocumentId,
      effectiveOpenIds,
      setTotalPages,
      setActiveDocumentId,
      setDocument,
      setActiveBboxStore,
      setActiveCitation,
      navigateToPage,
    ]
  );

  const handleCreateNoteSubmit = async (payload: {
    document_id?: string | null;
    selected_text: string;
    page_number: number;
    user_note?: string;
    tags?: string[];
  }) => {
    await createNoteMutation.mutateAsync({
      document_id:
        activeDocumentId && activeDocumentId !== "doc-default"
          ? activeDocumentId
          : undefined,
      session_id: effectiveSessionId || undefined,
      selected_text: payload.selected_text || "Trích dẫn nghiên cứu",
      page_number: payload.page_number,
      user_note: payload.user_note,
      tags: payload.tags,
    });
    setIsCreateNoteOpen(false);
  };

  const handleSaveAnswerToNotes = async (message: ChatMessage) => {
    const msgKey = message.turn_id || message.id;
    if (savingNoteMessageId === msgKey) return;

    const cleanedAnswer = stripCitationMarkupForCopy(message.content).trim();
    const firstCitation = message.citations?.[0];
    const rawSnippet =
      firstCitation?.snippet?.trim() ||
      firstCitation?.content?.trim() ||
      "";
    const selectedText =
      (rawSnippet || cleanedAnswer).slice(0, 500) || "AI Research Insight";
    const userNote = cleanedAnswer.slice(0, 500) || undefined;
    const targetDocId =
      firstCitation?.document_id ||
      firstCitation?.paper_id ||
      (activeDocumentId && activeDocumentId !== "doc-default"
        ? activeDocumentId
        : undefined);
    const targetPage =
      firstCitation?.page_number ||
      firstCitation?.page ||
      firstCitation?.bbox?.[4] ||
      currentPage ||
      1;

    setSavingNoteMessageId(msgKey);
    try {
      await createNoteMutation.mutateAsync({
        document_id: targetDocId || undefined,
        selected_text: selectedText,
        page_number: targetPage,
        user_note: userNote,
        tags: ["ai-insight"],
      });
      setSavedNoteMessageIds((prev) => ({ ...prev, [msgKey]: true }));
      showToast("success", "Saved to Notes");
    } catch {
      showToast("error", "Could not save note. Please try again.");
    } finally {
      setSavingNoteMessageId(null);
    }
  };

  // Compute percentage box styling for active bounding box
  const bboxStyle = useMemo(() => {
    if (!activeBbox) return null;
    return computeBoundingBoxStyle(activeBbox);
  }, [activeBbox]);

  const displayTitle = currentDocTitle;

  const isRealDocument = Boolean(
    activeDocumentId &&
    activeDocumentId !== "doc-default"
  );

  const activeDocId = activeDocumentId || effectiveOpenIds[0] || "";
  const isActiveDocPersistent = Boolean(
    effectiveDocuments.find((d) => d.id === activeDocId)?.is_persistent
  );

  const activeSummary =
    streamedSummary ||
    liveSummary ||
    (isRealDocument ? null : summary || null);

  const queryClient = useQueryClient();
  const sessionDetailQuery = useSessionDetail(activeSessionId);
  const updateViewportMutation = useUpdateSessionViewportMutation();
  const sessionVersion = sessionDetailQuery.data?.data.version ?? initialSessionVersion;

  const canFetchPaperSessions = Boolean(
    isAssistantOpen &&
      isRealDocument &&
      activeDocumentId &&
      typeof sessionsApi?.listSessions === "function"
  );

  const { data: paperSessionsResult, isLoading: isLoadingPaperSessions } = useQuery({
    queryKey: [
      "sessions",
      "list",
      { document_id: activeDocumentId, workspace_type: "reading", per_page: 10 },
    ],
    queryFn: () =>
      sessionsApi.listSessions({
        document_id: activeDocumentId!,
        workspace_type: "reading",
        per_page: 10,
      }),
    enabled: canFetchPaperSessions,
    staleTime: 1000 * 30,
  });

  const recentPaperChats: RecentChatItem[] = useMemo(
    () =>
      (paperSessionsResult?.data || []).map((s) => ({
        id: s.id,
        title: s.title,
        updatedAt: s.updated_at,
        messageCount: s.message_count,
      })),
    [paperSessionsResult?.data]
  );

  const paperThreads: WorkspaceThread[] = useMemo(
    () =>
      (paperSessionsResult?.data || []).map((s) => ({
        id: s.id,
        title: s.title,
        updatedAt: s.updated_at,
        messageCount: s.message_count,
        workspaceType: s.workspace_type,
      })),
    [paperSessionsResult?.data]
  );

  // Reading Sub-Threads State & Switcher (Project -> Sub-threads hierarchy)
  const urlThreadId = searchParams.get("thread")?.trim() || null;
  const [activeThreadId, setActiveThreadId] = useState<string | null>(urlThreadId);
  const [isDraftNewThread, setIsDraftNewThread] = useState(false);
  const isDraftNewThreadRef = useRef(false);
  const creatingThreadPromiseRef = useRef<Promise<string | null> | null>(null);
  const isWorkspaceSendingRef = useRef(false);
  const [readingThreads, setReadingThreads] = useState<SessionThreadItem[]>([]);
  const [threadMessages, setThreadMessages] = useState<ChatMessage[] | null>(null);

  const prevSessionIdRef = useRef<string>(effectiveSessionId);
  useEffect(() => {
    if (prevSessionIdRef.current !== effectiveSessionId) {
      prevSessionIdRef.current = effectiveSessionId;
      isDraftNewThreadRef.current = false;
      setIsDraftNewThread(false);
      setActiveThreadId(urlThreadId);
      setReadingThreads([]);
      setThreadMessages(null);
      useDashboardStore.getState().setActiveReadingThreadId(urlThreadId);
    }
  }, [effectiveSessionId, urlThreadId]);

  useEffect(() => {
    useDashboardStore.getState().setActiveReadingThreadId(activeThreadId);
  }, [activeThreadId]);

  useEffect(() => {
    if (urlThreadId && urlThreadId !== activeThreadId && !isDraftNewThread) {
      setActiveThreadId(urlThreadId);
    }
  }, [urlThreadId, activeThreadId, isDraftNewThread]);

  const canFetchReadingThreads = Boolean(
    isAssistantOpen &&
      effectiveSessionId &&
      typeof sessionsApi?.listSessionThreads === "function"
  );

  const { data: fetchedReadingThreads } = useQuery({
    queryKey: ["sessions", effectiveSessionId, "threads"],
    queryFn: async () => {
      const res = await sessionsApi.listSessionThreads(effectiveSessionId);
      if (Array.isArray(res)) return res;
      return (res as unknown as { data?: SessionThreadItem[] })?.data ?? [];
    },
    enabled: canFetchReadingThreads,
    staleTime: 1000 * 30,
  });

  useEffect(() => {
    if (fetchedReadingThreads && fetchedReadingThreads.length > 0) {
      setReadingThreads((prev) => {
        const fetchedIds = new Set(fetchedReadingThreads.map((t) => t.id));
        const localOnly = prev.filter((t) => !fetchedIds.has(t.id));
        return [...localOnly, ...fetchedReadingThreads];
      });
      if (!activeThreadId && !isDraftNewThread) {
        setActiveThreadId(urlThreadId || fetchedReadingThreads[0].id);
      }
    }
  }, [fetchedReadingThreads, activeThreadId, urlThreadId, isDraftNewThread]);

  const handleSelectReadingThread = useCallback(
    async (nextThreadId: string) => {
      if (!nextThreadId) return;
      isDraftNewThreadRef.current = false;
      setIsDraftNewThread(false);
      setActiveRightTab("chat");
      setIsAssistantOpen(true);
      setMobileActiveView("workspace");
      setActiveThreadId(nextThreadId);
      useDashboardStore.getState().setActiveReadingThreadId(nextThreadId);
      setSearchParams((prev) => {
        const next = new URLSearchParams(prev);
        next.set("thread", nextThreadId);
        return next;
      });
      if (effectiveSessionId && typeof sessionsApi?.listSessionMessages === "function") {
        try {
          const res = await sessionsApi.listSessionMessages(effectiveSessionId, {
            thread_id: nextThreadId,
          });
          if (res?.data && Array.isArray(res.data)) {
            const mapped = mapSessionTurnsToChatMessages(res.data);
            if (onThreadMessagesSync) {
              onThreadMessagesSync(mapped);
              setThreadMessages(null);
            } else {
              setThreadMessages(mapped);
            }
          }
        } catch {
          // Keep existing messages if fetch fails or is unmocked
        }
      }
    },
    [effectiveSessionId, onThreadMessagesSync, setActiveRightTab, setSearchParams]
  );

  const handleCreateReadingThread = useCallback(() => {
    if (isGenerating) {
      onStopGeneration();
    }
    setActiveRightTab("chat");
    setIsAssistantOpen(true);
    setMobileActiveView("workspace");
    isDraftNewThreadRef.current = true;
    setIsDraftNewThread(true);
    setActiveThreadId(null);
    useDashboardStore.getState().setActiveReadingThreadId(null);
    if (!effectiveSessionId) {
      onResetChat();
    }
    if (onThreadMessagesSync) {
      onThreadMessagesSync([]);
      setThreadMessages(null);
    } else {
      setThreadMessages([]);
    }
    setSearchParams(
      (prev) => {
        if (!prev.has("thread")) return prev;
        const next = new URLSearchParams(prev);
        next.delete("thread");
        return next;
      },
      { replace: true }
    );
    setComposerFocusTrigger((n) => n + 1);
  }, [
    isGenerating,
    onStopGeneration,
    effectiveSessionId,
    onResetChat,
    onThreadMessagesSync,
    setActiveRightTab,
    setSearchParams,
  ]);

  const handleWorkspaceSend = useCallback(
    async (
      text?: string,
      options?: { quotes?: QueuedQuoteItem[]; images?: File[]; threadId?: string | null }
    ) => {
      if (isGenerating || isWorkspaceSendingRef.current) return;
      isWorkspaceSendingRef.current = true;
      try {
      let resolvedThreadId: string | null | undefined = options?.threadId ?? activeThreadId;
      const isInLazyDraft = isDraftNewThreadRef.current || isDraftNewThread;

      if (
        isInLazyDraft &&
        effectiveSessionId &&
        typeof sessionsApi?.createSessionThread === "function"
      ) {
        try {
          let pending = creatingThreadPromiseRef.current;
          if (!pending) {
            pending = sessionsApi
              .createSessionThread(effectiveSessionId)
              .then((res) => {
                const created =
                  (res as unknown as { data?: SessionThreadItem })?.data ??
                  (res as SessionThreadItem);
                if (created?.id) {
                  setReadingThreads((prev) => [
                    created,
                    ...prev.filter((t) => t.id !== created.id),
                  ]);
                  return created.id;
                }
                return null;
              })
              .finally(() => {
                creatingThreadPromiseRef.current = null;
              });
            creatingThreadPromiseRef.current = pending;
          }
          const createdId = await pending;
          if (!createdId) {
            showToast("error", "Could not start a new conversation. Please try again.");
            return;
          }
          resolvedThreadId = createdId;
          isDraftNewThreadRef.current = false;
          setIsDraftNewThread(false);
          setActiveThreadId(createdId);
          useDashboardStore.getState().setActiveReadingThreadId(createdId);
          setThreadMessages(null);
          queryClient.invalidateQueries({
            queryKey: ["sessions", effectiveSessionId, "threads"],
          });
        } catch (err) {
          console.error("Failed to lazily create reading sub-thread:", err);
          showToast("error", "Could not start a new conversation. Please try again.");
          return;
        }
      } else if (isInLazyDraft) {
        isDraftNewThreadRef.current = false;
        setIsDraftNewThread(false);
        setThreadMessages(null);
      }

      const sendOptions =
        resolvedThreadId || options?.quotes || options?.images
          ? {
              ...(options ?? {}),
              ...(resolvedThreadId ? { threadId: resolvedThreadId } : {}),
            }
          : undefined;

      // Invoke onSend before mutating URL ?thread= so streaming starts cleanly
      // before DashboardContainer observes the query-param transition.
      const sendPromise = sendOptions ? onSend(text, sendOptions) : onSend(text);

      if (resolvedThreadId && urlThreadId !== resolvedThreadId) {
        setSearchParams(
          (prev) => {
            if (prev.get("thread") === resolvedThreadId) return prev;
            const next = new URLSearchParams(prev);
            next.set("thread", resolvedThreadId);
            return next;
          },
          { replace: true }
        );
      }

      await sendPromise;
      if (effectiveSessionId) {
        queryClient.invalidateQueries({
          queryKey: ["sessions", effectiveSessionId, "threads"],
        });
      }
      } finally {
        isWorkspaceSendingRef.current = false;
      }
    },
    [
      isGenerating,
      activeThreadId,
      isDraftNewThread,
      effectiveSessionId,
      urlThreadId,
      onSend,
      queryClient,
      setSearchParams,
      showToast,
    ]
  );

  const handleRenameReadingThread = useCallback(
    async (threadId: string, newTitle: string) => {
      if (!effectiveSessionId || typeof sessionsApi?.updateSessionThread !== "function") return;
      try {
        const res = await sessionsApi.updateSessionThread(effectiveSessionId, threadId, newTitle);
        const updated =
          (res as unknown as { data?: SessionThreadItem })?.data ?? (res as SessionThreadItem);
        setReadingThreads((prev) =>
          prev.map((t) => (t.id === threadId ? { ...t, title: updated?.title || newTitle } : t))
        );
        queryClient.invalidateQueries({
          queryKey: ["sessions", effectiveSessionId, "threads"],
        });
      } catch (err) {
        console.error("Failed to rename reading sub-thread:", err);
      }
    },
    [effectiveSessionId, queryClient]
  );

  const handleDeleteReadingThread = useCallback(
    async (threadId: string) => {
      if (!effectiveSessionId || typeof sessionsApi?.deleteSessionThread !== "function") return;
      try {
        await sessionsApi.deleteSessionThread(effectiveSessionId, threadId);
        const remaining = readingThreads.filter((t) => t.id !== threadId);
        setReadingThreads(remaining);

        if (activeThreadId === threadId || urlThreadId === threadId) {
          const nextId = remaining[0]?.id ?? null;
          setActiveThreadId(nextId);
          setSearchParams((prev) => {
            const next = new URLSearchParams(prev);
            if (nextId) {
              next.set("thread", nextId);
            } else {
              next.delete("thread");
            }
            return next;
          });

          let nextMessages: ChatMessage[] = [];
          if (nextId && typeof sessionsApi?.listSessionMessages === "function") {
            try {
              const res = await sessionsApi.listSessionMessages(effectiveSessionId, {
                thread_id: nextId,
              });
              if (res?.data && Array.isArray(res.data)) {
                nextMessages = mapSessionTurnsToChatMessages(res.data);
              }
            } catch {
              nextMessages = [];
            }
          }

          if (onThreadMessagesSync) {
            onThreadMessagesSync(nextMessages);
            setThreadMessages(null);
          } else {
            setThreadMessages(nextMessages);
          }
        }

        queryClient.invalidateQueries({
          queryKey: ["sessions", effectiveSessionId, "threads"],
        });
      } catch (err) {
        console.error("Failed to delete reading sub-thread:", err);
      }
    },
    [
      effectiveSessionId,
      readingThreads,
      activeThreadId,
      urlThreadId,
      setSearchParams,
      onThreadMessagesSync,
      queryClient,
    ]
  );

  const handleHighlightClick = useCallback((noteId: string) => {
    setFocusedNoteId(noteId);
  }, []);

  const recentEmptyStateChats: RecentChatItem[] = useMemo(() => {
    if (readingThreads.length > 0) {
      return readingThreads.map((t) => ({
        id: t.id,
        title: t.title,
        updatedAt: t.updated_at,
        messageCount: t.turn_count,
      }));
    }
    return recentPaperChats;
  }, [readingThreads, recentPaperChats]);

  const displayedMessages = useMemo(
    () => (isDraftNewThread ? [] : threadMessages ?? messages),
    [isDraftNewThread, messages, threadMessages]
  );

  const isResolvingDocument = Boolean(
    isLoadingDocs ||
    isLoadingDocDetail ||
    sessionDetailQuery.isLoading
  );

  const isDocumentBusy = Boolean(
    isRealDocument &&
      documentDetail?.status &&
      ["downloading", "parsing", "processing", "uploaded", "pending"].includes(
        documentDetail.status
      )
  );
  const { data: polledDocStatus } = useDocumentStatusQuery(
    isRealDocument ? activeDocumentId : null,
    isDocumentBusy
  );
  const lastNotifiedStatusRef = useRef<string | null>(null);

  useEffect(() => {
    lastNotifiedStatusRef.current = null;
  }, [activeDocumentId]);

  useEffect(() => {
    const status = polledDocStatus?.status;
    if (!activeDocumentId || !status) return;
    if (
      status === "completed" ||
      status === "ready" ||
      status === "abstract_only" ||
      status === "failed"
    ) {
      const transitionKey = `${activeDocumentId}:${status}`;
      if (lastNotifiedStatusRef.current !== transitionKey) {
        lastNotifiedStatusRef.current = transitionKey;
        queryClient.invalidateQueries({ queryKey: DOCUMENT_QUERY_KEYS.detail(activeDocumentId) });
        queryClient.invalidateQueries({ queryKey: DOCUMENT_QUERY_KEYS.list() });
        if (activeSessionId) {
          queryClient.invalidateQueries({ queryKey: ["sessions", activeSessionId] });
        }
        if (status === "completed" || status === "ready") {
          showToast("success", "Đã xử lý xong bản PDF và sẵn sàng để đọc.");
        } else if (status === "abstract_only") {
          showToast(
            "warning",
            "Không tìm thấy bản PDF miễn phí. Tài liệu được chuyển sang chế độ Tóm tắt."
          );
        } else if (status === "failed") {
          showToast(
            "error",
            polledDocStatus?.error_message || "Xử lý PDF thất bại. Vui lòng thử tải tệp PDF thủ công."
          );
        }
      }
    }
  }, [
    polledDocStatus?.status,
    polledDocStatus?.error_message,
    activeDocumentId,
    activeSessionId,
    queryClient,
    showToast,
  ]);

  const [isGeneratingSummary, setIsGeneratingSummary] = useState(false);

  const handleRegenerateSummary = async () => {
    if (!activeDocumentId || activeDocumentId === "doc-default") return;
    setIsGeneratingSummary(true);
    try {
      await documentsApi.generateSummary(activeDocumentId, true);
      queryClient.invalidateQueries({ queryKey: DOCUMENT_QUERY_KEYS.summary(activeDocumentId) });
    } catch (err) {
      console.warn("Failed to regenerate summary:", err);
    } finally {
      setIsGeneratingSummary(false);
    }
  };

  const handleStreamSummary = async () => {
    if (!activeDocumentId || activeDocumentId === "doc-default") return;
    setIsStreamingSummary(true);
    setStreamedSummary({
      document_id: activeDocumentId,
      problem_statement: { text: "", bounding_boxes: [] },
      contributions: { text: "", bounding_boxes: [] },
      limitations: { text: "", bounding_boxes: [] },
    });
    try {
      await documentsApi.streamSummary(activeDocumentId, {
        onStart() {
          setIsStreamingSummary(true);
        },
        onChunk(chunk) {
          setStreamedSummary((prev) => {
            if (!prev) return prev;
            const sec = chunk.section;
            return {
              ...prev,
              [sec]: {
                ...prev[sec],
                text: (prev[sec]?.text || "") + chunk.token,
              },
            };
          });
        },
        onBox(box) {
          setStreamedSummary((prev) => {
            if (!prev) return prev;
            const sec = box.section;
            return {
              ...prev,
              [sec]: {
                ...prev[sec],
                bounding_boxes: box.bounding_boxes as [number, number, number, number, number][],
              },
            };
          });
        },
        onEnd() {
          setIsStreamingSummary(false);
          queryClient.invalidateQueries({ queryKey: DOCUMENT_QUERY_KEYS.summary(activeDocumentId) });
        },
        onError(err) {
          console.error("Stream summary error:", err);
          setIsStreamingSummary(false);
        },
      });
    } catch (err) {
      console.error("Failed to stream summary:", err);
      setIsStreamingSummary(false);
    }
  };

  // Debounced Viewport OCC auto-save (RFC 9110 If-Match)
  const lastSavedViewportRef = useRef<{ page: number; zoom: number; tab: string; docId: string } | null>(null);

  useEffect(() => {
    if (
      !activeSessionId ||
      !activeDocumentId ||
      activeDocumentId === "doc-default" ||
      sessionDetailQuery.isLoading ||
      sessionVersion === undefined ||
      !Number.isFinite(sessionVersion)
    ) {
      return;
    }
    const sessionDocs = sessionDetail?.data?.documents;
    if (sessionDocs && !sessionDocs.some((d) => d.id === activeDocumentId)) return;

    const currentTab = (activeRightTab === "chat" || activeRightTab === "notes" || activeRightTab === "summary")
      ? activeRightTab
      : "chat";

    if (
      lastSavedViewportRef.current &&
      lastSavedViewportRef.current.page === currentPage &&
      lastSavedViewportRef.current.zoom === zoomRatio &&
      lastSavedViewportRef.current.tab === currentTab &&
      lastSavedViewportRef.current.docId === activeDocumentId
    ) {
      return;
    }

    const timer = setTimeout(() => {
      lastSavedViewportRef.current = {
        page: currentPage,
        zoom: zoomRatio,
        tab: currentTab,
        docId: activeDocumentId,
      };

      updateViewportMutation.mutate({
        sessionId: activeSessionId,
        etag: `v${sessionVersion}`,
        data: {
          active_document_id: activeDocumentId,
          active_tab: currentTab,
          viewport_state: {
            page: currentPage,
            zoom_ratio: zoomRatio,
            scroll_top: 0,
          },
        },
      });
    }, 1500);

    return () => clearTimeout(timer);
  }, [activeSessionId, activeDocumentId, currentPage, zoomRatio, activeRightTab, sessionVersion, sessionDetailQuery.isLoading, updateViewportMutation, sessionDetail?.data?.documents]);

  return (
    <div
      ref={workspaceContainerRef}
      data-testid="dashboard-workspace-root"
      className={cn(
        "flex-1 flex flex-col md:flex-row h-screen overflow-hidden overflow-x-hidden bg-[#faf9f5] dark:bg-[#181715] select-text relative",
        isDraggingSplit && "select-none cursor-col-resize"
      )}
    >
      {/* Floating workspace notification banner */}
      {workspaceToast && (
        <div
          data-testid="workspace-toast-banner"
          role="status"
          className={cn(
            "fixed top-4 right-4 z-[80] max-w-md px-3.5 py-2.5 rounded-xl border shadow-lg text-xs flex items-center gap-2.5 backdrop-blur-md transition-all",
            workspaceToast.type === "success" &&
              "bg-emerald-50/95 dark:bg-emerald-950/90 border-emerald-300 dark:border-emerald-800 text-emerald-900 dark:text-emerald-100",
            workspaceToast.type === "warning" &&
              "bg-amber-50/95 dark:bg-amber-950/90 border-amber-300 dark:border-amber-800 text-amber-900 dark:text-amber-100",
            workspaceToast.type === "error" &&
              "bg-red-50/95 dark:bg-red-950/90 border-red-300 dark:border-red-800 text-red-900 dark:text-red-100",
            workspaceToast.type === "info" &&
              "bg-white/95 dark:bg-[#23201c]/95 border-[#e2dcd2] dark:border-[#38332c] text-ink dark:text-zinc-100"
          )}
        >
          {workspaceToast.type === "success" ? (
            <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
          ) : workspaceToast.type === "info" ? (
            <Info className="w-4 h-4 shrink-0 text-primary" />
          ) : (
            <AlertCircle
              className={cn(
                "w-4 h-4 shrink-0",
                workspaceToast.type === "error" ? "text-red-600" : "text-amber-600"
              )}
            />
          )}
          <span className="flex-1 leading-snug">{workspaceToast.message}</span>
          <button
            type="button"
            onClick={() => setWorkspaceToast(null)}
            aria-label="Đóng thông báo"
            title="Đóng thông báo"
            className="p-0.5 rounded hover:bg-black/5 dark:hover:bg-white/10 text-muted hover:text-ink cursor-pointer"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}
      {/* Mobile Top Navigation & Segmented View Switcher (Visible only on < md screens) */}
      <div className="md:hidden h-12 px-3 border-b border-[#e6dfd8] dark:border-[#2a2824] bg-white/80 dark:bg-[#181715]/80 backdrop-blur-md flex items-center justify-between shrink-0 select-none z-10">
        {/* Left: Mobile Sidebar Menu Toggle & Title */}
        <div className="flex items-center gap-2 min-w-0">
          <button
            type="button"
            onClick={toggleSidebar}
            aria-label="Mở danh sách phiên nghiên cứu"
            title="Mở menu phiên nghiên cứu"
            className="p-1.5 rounded-lg hover:bg-surface-soft dark:hover:bg-[#252320] text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-100 transition-colors cursor-pointer min-h-[44px] min-w-[44px] flex items-center justify-center"
          >
            <PanelLeft className="w-5 h-5 text-coral-600 dark:text-coral-400" />
          </button>
          <span className="text-xs font-serif font-medium text-ink dark:text-zinc-200 truncate max-w-[130px] sm:max-w-[220px]">
            {displayTitle}
          </span>
        </div>

        {/* Center/Right: Segmented Switcher Pill [ 📄 Xem Bài Báo ] [ 💬 Socratic Assistant ] */}
        <div className="inline-flex p-0.5 rounded-lg bg-[#eee9df] dark:bg-[#24221f] text-xs font-medium border border-hairline/60">
          <button
            type="button"
            onClick={() => setMobileActiveView("reader")}
            aria-label="Chuyển sang chế độ xem tài liệu PDF"
            className={cn(
              "inline-flex items-center justify-center gap-1.5 px-3 py-1.5 min-h-[44px] rounded-md transition-all cursor-pointer text-xs font-medium select-none",
              mobileActiveView === "reader"
                ? "bg-white dark:bg-[#322f2b] text-primary dark:text-coral-400 font-semibold shadow-xs"
                : "text-muted hover:text-ink dark:text-zinc-400"
            )}
          >
            <FileText className="w-3.5 h-3.5" />
            <span>Document</span>
          </button>
          <button
            type="button"
            onClick={() => setMobileActiveView("workspace")}
            aria-label="Switch to assistant and notes view"
            className={cn(
              "inline-flex items-center justify-center gap-1.5 px-3 py-1.5 min-h-[44px] rounded-md transition-all cursor-pointer text-xs font-medium select-none",
              mobileActiveView === "workspace"
                ? "bg-white dark:bg-[#322f2b] text-primary dark:text-coral-400 font-semibold shadow-xs"
                : "text-muted hover:text-ink dark:text-zinc-400"
            )}
          >
            <MessageSquare className="w-3.5 h-3.5" />
            <span>Assistant</span>
          </button>
        </div>
      </div>

      {/* ========================================================================= */}
      {/* 1. LEFT PANE: MULTI-PAPER DEEP READER CANVAS (1 - 5 PAPERS)              */}
      {/* ========================================================================= */}
      <section
        ref={paperReaderSectionRef}
        data-testid="paper-reader-container"
        style={
          !isAssistantOpen || zenMode === "pdf"
            ? { width: "100%" }
            : zenMode === "workspace"
            ? { display: "none" }
            : ({
                "--split-ratio": `${splitRatio}%`,
              } as React.CSSProperties)
        }
        className={cn(
          "flex flex-col h-full overflow-hidden",
          !isDraggingSplit && "transition-[width] duration-75",
          isAssistantOpen && zenMode === "none" && "w-full md:w-[var(--split-ratio)] md:min-w-[320px] border-b-0 md:border-r border-[#e6dfd8] dark:border-[#2a2824] bg-[#faf8f4] dark:bg-[#1c1b18]",
          (!isAssistantOpen || zenMode === "pdf") && "w-full md:w-full border-r-0 bg-[#faf8f4] dark:bg-[#1c1b18]",
          zenMode === "workspace" && "hidden md:hidden",
          zenMode === "pdf" && "w-full",
          mobileActiveView === "reader" ? "flex" : "hidden md:flex"
        )}
      >
        {/* Multi-Paper Tab Bar (Desktop / Tablet only; mobile uses header & switcher) */}
        <div className="hidden md:block">
          <DocumentTabBar
            documents={effectiveDocuments}
            openDocumentIds={effectiveOpenIds}
            activeDocumentId={activeDocumentId || effectiveOpenIds[0] || null}
            onSelectDocument={handleSelectDoc}
            onCloseDocument={handleCloseDoc}
            onAddDocument={() => setIsAddDocOpen(true)}
            onToggleStar={handleToggleStar}
            onDeleteDocument={handleDeleteDoc}
          />
        </div>

        {/* Viewport & Navigation Controls */}
        <ViewportControls
          currentPage={currentPage}
          totalPages={totalPages}
          zoomRatio={zoomRatio}
          onPageChange={navigateToPage}
          onZoomIn={zoomIn}
          onZoomOut={zoomOut}
          onResetZoom={resetZoom}
          onRotate={rotateClockwise}
          isBookmarked={isActiveDocPersistent}
          onToggleBookmark={() => {
            if (activeDocId) handleToggleStar(activeDocId);
          }}
          onOpenReferences={isRealDocument ? handleOpenReferences : undefined}
          onOpenNotes={() => {
            if (!isAssistantOpen) setIsAssistantOpen(true);
            setActiveRightTab("notes");
          }}
          isSearchOpen={isPdfSearchOpen}
          onToggleSearch={() => setIsPdfSearchOpen((prev) => !prev)}
        />

        {/* Dynamic PDF Canvas Viewport Area */}
        {isRealDocument && activeDocumentId && !documentDetail && isLoadingDocDetail ? (
          <div className="flex-1 flex flex-col items-center justify-center p-8 text-muted text-xs space-y-2 bg-[#faf8f4] dark:bg-[#141311]">
            <div className="w-6 h-6 border-2 border-primary/30 border-t-primary rounded-full animate-spin" />
            <span>Đang tải thông tin bài báo...</span>
          </div>
        ) : isRealDocument &&
          activeDocumentId &&
          documentDetail &&
          (documentDetail.access_status === "abstract_only" ||
            documentDetail.access_status === "paywalled" ||
            documentDetail.status === "abstract_only" ||
            documentDetail.status === "downloading" ||
            documentDetail.file_size_bytes === 0) ? (
          <AbstractOnlyViewer
            document={documentDetail}
            onNotify={(type, msg) => showToast(type, msg)}
            onPdfAttached={() => {
              queryClient.invalidateQueries({ queryKey: DOCUMENT_QUERY_KEYS.detail(activeDocumentId) });
              queryClient.invalidateQueries({ queryKey: DOCUMENT_QUERY_KEYS.list() });
              if (activeSessionId) {
                queryClient.invalidateQueries({ queryKey: ["sessions", activeSessionId] });
              }
            }}
          />
        ) : isRealDocument && activeDocumentId ? (
          <PdfCanvasViewer
            documentId={activeDocumentId}
            documentDetail={documentDetail}
            fileUrl={documentsApi.getDocumentFileUrl(activeDocumentId)}
            currentPage={currentPage}
            navigationNonce={pageNavigationNonce}
            zoomRatio={zoomRatio}
            rotationDeg={rotationDeg}
            activeBbox={activeBbox}
            activeBboxes={activeBboxesReader}
            activeLineQuads={activeLineQuadsStore}
            onPageCountDetected={setTotalPages}
            onClearHighlight={() => {
              setActiveBboxStore(null, null);
              setActiveCitation(null, null);
            }}
            onAddToNote={handleAddToNote}
            onAddToChat={handleAddToChat}
            onAskChat={(prompt) => {
              setActiveRightTab("chat");
              onChangeText(prompt);
              setMobileActiveView("workspace");
            }}
            onTranslate={
              effectiveSessionId && typeof sessionsApi?.translateSelection === "function"
                ? async (text, targetLanguage) => {
                    const res = await sessionsApi.translateSelection(
                      effectiveSessionId,
                      {
                        text,
                        target_language: targetLanguage,
                      }
                    );
                    return res.translated_text;
                  }
                : undefined
            }
            onSaveHighlightOrNote={async ({
              selectedText,
              pageNumber,
              bbox,
              bboxes,
              highlightColor,
              userNote,
              tags,
            }) => {
              const resolvedBoundingBoxes =
                bboxes && bboxes.length > 0 ? bboxes : bbox ? [bbox] : undefined;
              await createNoteMutation.mutateAsync({
                document_id:
                  activeDocumentId && activeDocumentId !== "doc-default"
                    ? activeDocumentId
                    : undefined,
                session_id: effectiveSessionId || undefined,
                selected_text: selectedText,
                bounding_boxes: resolvedBoundingBoxes,
                page_number: pageNumber,
                highlight_color: highlightColor,
                user_note: userNote || undefined,
                tags,
              });
              showToast("success", userNote ? "Saved to Notes" : "Highlight saved");
            }}
            onRefineNote={(payload) => notesApi.refineNote(payload)}
            highlights={activeDocHighlights}
            onHighlightClick={handleHighlightClick}
            onUpdateHighlight={async (noteId, content, color) => {
              const existing = (activeDocNotesData?.data || []).find((n) => n.id === noteId);
              const version = existing?.version ?? 1;
              const tags = existing?.tags ?? [];
              await updateNoteMutation.mutateAsync({
                noteId,
                data: {
                  user_note: content,
                  tags,
                  highlight_color: color,
                },
                etag: `v${version}`,
              });
              showToast("success", "Highlight updated");
            }}
            onDeleteHighlight={async (noteId) => {
              await deleteNoteMutation.mutateAsync(noteId);
              showToast("success", "Highlight deleted");
            }}
            isSearchOpen={isPdfSearchOpen}
            onSearchOpenChange={setIsPdfSearchOpen}
          />
        ) : isResolvingDocument || (bboxStyle && activeBbox) ? (
          <div className="flex-1 overflow-auto p-4 sm:p-6 scrollbar-none flex justify-center bg-[#eae5db]/60 dark:bg-[#141311]">
            <div
              style={{
                transform: `scale(${zoomRatio}) rotate(${rotationDeg}deg)`,
                transformOrigin: "top center",
              }}
              className="w-full max-w-2xl min-h-[780px] bg-white dark:bg-[#1a1917] rounded-sm border border-[#e5dfd4] dark:border-[#2f2b26] p-6 sm:p-8 shadow-sm transition-transform duration-150 relative text-[#141413] dark:text-[#ded8cc]"
            >
              {/* Dynamic Grounded Bounding Box Overlay */}
              {bboxStyle && activeBbox && (
                <div
                  ref={bboxRef}
                  data-testid="grounded-bbox-overlay"
                  style={{
                    left: bboxStyle.left,
                    top: bboxStyle.top,
                    width: bboxStyle.width,
                    height: bboxStyle.height,
                  }}
                  className="absolute z-20 pointer-events-none rounded-md border-2 border-[#cc785c] bg-[#cc785c]/10 shadow-[0_0_12px_rgba(204,120,92,0.35)] animate-in fade-in zoom-in-95 duration-250"
                />
              )}

              {/* Clean Studio Paper Loading State (No Mock Text) */}
              <div className="space-y-6 animate-pulse select-none" data-testid="paper-loading-skeleton">
                <header className="text-center pb-5 border-b border-[#e5e1d8] dark:border-[#353027] space-y-2">
                  <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-primary/10 dark:bg-primary/20 text-primary text-xs font-medium font-sans">
                    <span className="w-2 h-2 rounded-full bg-primary animate-ping" />
                    <span>Đang nạp tài liệu...</span>
                  </div>
                  <h2 className="font-serif font-bold text-base sm:text-lg text-[#11100f] dark:text-[#fbf9f5] leading-snug line-clamp-2">
                    {displayTitle}
                  </h2>
                  <p className="text-2xs font-sans tabular-nums text-ink-muted dark:text-zinc-400">
                    Trang {currentPage}
                  </p>
                </header>

                {/* Abstract Skeleton Box */}
                <div className="p-4 rounded-lg bg-[#faf8f4] dark:bg-[#181715] border border-[#e5dfd4] dark:border-[#332e26] space-y-2.5">
                  <div className="h-3 w-1/4 bg-zinc-300 dark:bg-zinc-700 rounded" />
                  <div className="h-2.5 w-full bg-zinc-200 dark:bg-zinc-800 rounded" />
                  <div className="h-2.5 w-5/6 bg-zinc-200 dark:bg-zinc-800 rounded" />
                  <div className="h-2.5 w-4/6 bg-zinc-200 dark:bg-zinc-800 rounded" />
                </div>

                {/* 2-Column Scholarly Skeleton */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div className="space-y-3">
                    <div className="h-3.5 w-2/5 bg-zinc-300 dark:bg-zinc-700 rounded" />
                    <div className="h-2.5 w-full bg-zinc-200 dark:bg-zinc-800 rounded" />
                    <div className="h-2.5 w-11/12 bg-zinc-200 dark:bg-zinc-800 rounded" />
                    <div className="h-2.5 w-4/5 bg-zinc-200 dark:bg-zinc-800 rounded" />
                    <div className="h-2.5 w-full bg-zinc-200 dark:bg-zinc-800 rounded" />
                  </div>
                  <div className="space-y-3">
                    <div className="h-3.5 w-1/2 bg-zinc-300 dark:bg-zinc-700 rounded" />
                    <div className="h-2.5 w-full bg-zinc-200 dark:bg-zinc-800 rounded" />
                    <div className="h-2.5 w-5/6 bg-zinc-200 dark:bg-zinc-800 rounded" />
                    <div className="h-10 w-full bg-[#f4efe6] dark:bg-[#22201d] rounded border border-[#e5dfd4]/60 dark:border-[#332e26]" />
                    <div className="h-2.5 w-3/4 bg-zinc-200 dark:bg-zinc-800 rounded" />
                  </div>
                </div>
              </div>
            </div>
          </div>
        ) : (
          /* Empty State: No document uploaded or selected yet */
          <div className="flex-1 flex flex-col items-center justify-center p-8 bg-[#faf8f4] dark:bg-[#141311] text-center select-none">
            <div className="w-16 h-16 rounded-2xl bg-[#f0eae1] dark:bg-[#252320] border border-[#d8d0c5] dark:border-[#38332c] flex items-center justify-center text-primary mb-4 shadow-sm">
              <BookMarked className="w-8 h-8" />
            </div>
            <h3 className="font-serif font-semibold text-base text-ink dark:text-zinc-100 mb-1">
              Chưa có tài liệu nghiên cứu nào
            </h3>
            <p className="text-xs text-muted max-w-sm mb-5 leading-relaxed font-sans">
              Tải lên tệp PDF bài báo khoa học để hệ thống trích xuất tọa độ Bounding Box và kích hoạt đối thoại Socratic.
            </p>
            <button
              type="button"
              onClick={() => setIsAddDocOpen(true)}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-medium bg-primary text-white hover:bg-primary/90 transition-colors shadow-xs cursor-pointer"
            >
              <span>+ Tải lên tài liệu PDF</span>
            </button>
          </div>
        )}

        {/* Structure Sheet Drawer */}
        <DocumentStructureSheet
          structure={documentStructure}
          isOpen={isStructureSheetOpen}
          onClose={() => setIsStructureSheetOpen(false)}
          onNavigatePage={(page) => setCurrentPage(page)}
        />

        {/* Chunks Sheet Drawer */}
        <DocumentChunksSheet
          documentId={isRealDocument ? activeDocumentId : null}
          isOpen={isChunksSheetOpen}
          onClose={() => setIsChunksSheetOpen(false)}
          onNavigatePage={(page) => setCurrentPage(page)}
          onHighlightBbox={(bbox) => {
            setActiveBboxStore(bbox);
            if (bbox[4]) setCurrentPage(bbox[4]);
            setMobileActiveView("reader");
          }}
        />
      </section>

      {/* Draggable Divider (Tablet & Desktop, Hidden in Zen Modes, Mobile and when Assistant is closed) */}
      {zenMode === "none" && isAssistantOpen && (
        <div
          role="separator"
          tabIndex={0}
          data-testid="split-pane-divider"
          aria-orientation="vertical"
          aria-valuenow={Math.round(splitRatio)}
          aria-valuemin={MIN_SPLIT_RATIO}
          aria-valuemax={MAX_SPLIT_RATIO}
          aria-label="Kéo để điều chỉnh kích thước hai khung làm việc"
          onPointerDown={handleDividerPointerDown}
          onDoubleClick={() => setSplitRatio(DEFAULT_SPLIT_RATIO)}
          onKeyDown={handleDividerKeyDown}
          className={cn(
            "hidden md:flex w-2 -mx-1 z-30 cursor-col-resize items-center justify-center select-none hover:bg-primary/25 active:bg-primary/40 transition-colors focus:outline-none focus:ring-1 focus:ring-primary/40",
            isDraggingSplit && "bg-primary/30"
          )}
        >
          <div className="w-[3px] h-8 rounded-full bg-[#d0c8b9] dark:bg-[#3b362e] group-hover:bg-primary transition-all pointer-events-none" />
        </div>
      )}

      {/* ========================================================================= */}
      {/* 2. RIGHT PANE: SOCRATIC COPILOT, SMART NOTES, SUMMARY & KNOWLEDGE DIGEST */}
      {/* ========================================================================= */}
      <section
        ref={assistantPaneSectionRef}
        data-testid="assistant-pane-container"
        style={
          !isAssistantOpen || zenMode === "pdf"
            ? { display: "none" }
            : zenMode === "workspace"
            ? { width: "100%" }
            : ({
                "--split-ratio-right": `${100 - splitRatio}%`,
              } as React.CSSProperties)
        }
        className={cn(
          "flex flex-col h-full bg-[#faf9f5] dark:bg-[#181715] overflow-hidden relative",
          !isDraggingSplit && "transition-[width] duration-75",
          (!isAssistantOpen || zenMode === "pdf") && "hidden md:hidden",
          isAssistantOpen && zenMode === "none" && "w-full md:w-[var(--split-ratio-right)] md:min-w-[320px]",
          zenMode === "workspace" && "w-full",
          mobileActiveView === "workspace" ? "flex" : "hidden md:flex"
        )}
      >
        {/* Floating Zen Mode Restore Button */}
        {zenMode !== "none" && (
          <div className="absolute top-2 right-4 z-40 animate-in fade-in slide-in-from-top-2">
            <button
              type="button"
              data-testid="zen-exit-pill"
              onClick={() => setZenMode("none")}
              aria-label="Restore split view"
              title="Restore Split (Esc)"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-[#1b1a18]/90 dark:bg-white/90 text-white dark:text-[#181715] text-xs font-medium shadow-lg backdrop-blur-md hover:scale-105 active:scale-95 transition-all cursor-pointer"
            >
              <Minimize2 className="w-3 h-3" />
              <span>Restore Split (Esc)</span>
            </button>
          </div>
        )}
        {/* Assistant Header (Clean Minimalist Header) */}
        <header
          data-testid="assistant-header"
          className="h-11 px-3 bg-white/80 dark:bg-[#1c1b18]/80 backdrop-blur-sm border-b border-[#e6dfd8] dark:border-[#2a2824] flex items-center justify-between select-none shrink-0 relative z-30 gap-2"
        >
          <div className="flex items-center gap-2 shrink-0">
            <div className="w-6 h-6 rounded-lg bg-[#cc785c]/15 text-[#cc785c] flex items-center justify-center">
              {activeRightTab === "notes" ? (
                <NotebookPen className="w-3.5 h-3.5" />
              ) : activeRightTab === "structure" ? (
                <ListTree className="w-3.5 h-3.5" />
              ) : activeRightTab === "references" ? (
                <Quote className="w-3.5 h-3.5" />
              ) : (
                <Sparkles className="w-3.5 h-3.5" />
              )}
            </div>
            <h2 className="font-serif font-bold text-xs sm:text-sm text-ink dark:text-[#f3f2ef] leading-tight">
              {activeRightTab === "notes"
                ? "Notes"
                : activeRightTab === "structure"
                ? "Structure"
                : activeRightTab === "references"
                ? "References"
                : "Assistant"}
            </h2>
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            <div className="inline-flex items-center rounded-lg border border-[#e5dfd4] dark:border-[#38332c] bg-[#f5f1ea]/80 dark:bg-[#201e1b] p-0.5">
              <button
                type="button"
                data-testid="reading-tab-chat-btn"
                onClick={() => setActiveRightTab("chat")}
                className={cn(
                  "px-2 py-0.5 rounded-md text-[11px] font-sans font-medium transition-colors cursor-pointer",
                  activeRightTab !== "notes"
                    ? "bg-white dark:bg-[#2c2925] text-ink dark:text-zinc-100 shadow-2xs"
                    : "text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-200"
                )}
              >
                Chat
              </button>
              <button
                type="button"
                data-testid="reading-tab-notes-btn"
                onClick={() => setActiveRightTab("notes")}
                className={cn(
                  "px-2 py-0.5 rounded-md text-[11px] font-sans font-medium transition-colors cursor-pointer",
                  activeRightTab === "notes"
                    ? "bg-white dark:bg-[#2c2925] text-ink dark:text-zinc-100 shadow-2xs"
                    : "text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-200"
                )}
              >
                Notes
              </button>
            </div>

            <button
              type="button"
              data-testid="reading-new-thread-btn"
              onClick={() => {
                handleCreateReadingThread();
              }}
              className="inline-flex items-center justify-center h-7 px-2 rounded-lg border border-[#e5dfd4] dark:border-[#38332c] bg-white/90 dark:bg-[#252320] hover:bg-coral-500/10 hover:border-coral-500/40 text-xs font-sans font-medium text-coral-600 dark:text-coral-400 transition-colors cursor-pointer shrink-0"
            >
              <span>+ New Chat</span>
            </button>

            <WorkspaceThreadSwitcher
              threads={
                readingThreads.length > 0
                  ? readingThreads.map((t) => ({
                      id: t.id,
                      title: t.title,
                      updatedAt: t.updated_at,
                      messageCount: t.turn_count,
                      workspaceType: "reading",
                    }))
                  : paperThreads
              }
              activeThreadId={
                isDraftNewThread ? null : activeThreadId || effectiveSessionId || null
              }
              onSelectThread={(threadId) => {
                if (readingThreads.some((t) => t.id === threadId)) {
                  void handleSelectReadingThread(threadId);
                } else if (threadId && threadId !== effectiveSessionId) {
                  navigate(`/reading/${threadId}`);
                }
              }}
              onNewThread={handleCreateReadingThread}
              onRenameThread={handleRenameReadingThread}
              onDeleteThread={handleDeleteReadingThread}
              isLoading={isLoadingPaperSessions}
              newThreadLabel="New Conversation"
              placeholder="Chat History"
              triggerVariant="icon"
              popoverAlign="right"
            />

            {/* Close Panel Button (✕) */}
            <button
              type="button"
              data-testid="close-assistant-btn"
              onClick={() => {
                setIsAssistantOpen(false);
                setMobileActiveView("reader");
              }}
              aria-label="Close panel"
              title="Close (✕)"
              className="inline-flex items-center justify-center w-7 h-7 rounded-lg border border-[#e5dfd4] dark:border-[#38332c] bg-white/80 dark:bg-[#252320] hover:bg-[#f5f1ea] dark:hover:bg-[#2e2b26] text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-100 transition-colors cursor-pointer shadow-2xs"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        </header>

        {/* TAB 1: SOCRATIC COPILOT CHAT STREAM */}
        {activeRightTab === "chat" && (
          <>
            <div
              ref={chatScrollRef}
              data-testid="chat-scroll-container"
              className="flex-1 overflow-y-auto overflow-x-hidden px-3 sm:px-5 py-5 space-y-6 scrollbar-none"
            >
              {/* Socratic Welcome & Empty State when no messages */}
              {displayedMessages.length === 0 && (
                <div
                  data-testid="chat-empty-state"
                  className="flex-1 flex flex-col items-center justify-center text-center py-10 px-4 select-none space-y-4 max-w-md mx-auto my-auto animate-in fade-in duration-200"
                >
                  <div className="w-12 h-12 rounded-2xl bg-[#cc785c]/10 text-[#cc785c] flex items-center justify-center border border-[#cc785c]/20 shadow-xs">
                    <Sparkles className="w-6 h-6" />
                  </div>

                  <div className="space-y-1.5">
                    <h3 className="font-serif font-semibold text-sm sm:text-base text-ink dark:text-zinc-100">
                      Socratic Reading Companion
                    </h3>
                    <p className="text-xs text-muted dark:text-zinc-400 leading-relaxed font-sans">
                      {isRealDocument
                        ? `Grounded in "${displayTitle}" and the loaded papers and highlights of this Reading Project. Ask a question or choose a prompt below.`
                        : "Grounded in the loaded papers and highlights of this Reading Project. Upload a PDF paper to activate bounding-box citations."}
                    </p>
                  </div>

                  {!isRealDocument && (
                    <button
                      type="button"
                      onClick={() => setIsAddDocOpen(true)}
                      className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-lg text-xs font-medium bg-[#cc785c]/10 text-[#cc785c] hover:bg-[#cc785c]/20 border border-[#cc785c]/20 transition-colors cursor-pointer shadow-2xs"
                    >
                      <FileText className="w-3.5 h-3.5" />
                      <span>+ Upload PDF Paper</span>
                    </button>
                  )}

                  {/* Empty state hint chips grid */}
                  <div className="w-full pt-3 grid grid-cols-1 sm:grid-cols-2 gap-2 text-left relative z-0 pointer-events-auto">
                    {READING_STARTER_PROMPTS.map((item, idx) => (
                      <button
                        key={idx}
                        type="button"
                        data-testid={`empty-hint-chip-${idx}`}
                        disabled={isGenerating}
                        onClick={() => {
                          onChangeText(item.prompt);
                          void handleWorkspaceSend(item.prompt);
                        }}
                        className="flex items-center gap-2 p-2.5 rounded-xl border border-[#e5dfd4] dark:border-[#38332c] bg-white dark:bg-[#201e1a] hover:border-coral-500/60 hover:bg-coral-500/5 transition-all cursor-pointer shadow-2xs text-left group active:scale-95 select-none disabled:opacity-50 disabled:cursor-not-allowed"
                      >
                        <Sparkles className="w-3.5 h-3.5 text-coral-600 dark:text-coral-400 shrink-0" />
                        <span className="text-xs font-semibold text-ink dark:text-zinc-200 group-hover:text-coral-600 dark:group-hover:text-coral-400">
                          {item.label}
                        </span>
                      </button>
                    ))}
                  </div>

                  <ContextualRecentChats
                    items={recentEmptyStateChats}
                    activeChatId={
                      readingThreads.length > 0
                        ? activeThreadId
                        : effectiveSessionId || null
                    }
                    maxItems={3}
                    onSelect={(id) => {
                      if (readingThreads.some((t) => t.id === id)) {
                        void handleSelectReadingThread(id);
                      } else {
                        navigate(`/reading/${id}`);
                      }
                    }}
                  />
                </div>
              )}

              {/* Chat Messages Stream */}
              {displayedMessages.map((message, msgIdx) => {
                const isUser = message.role === "user";

                if (isUser) {
                  const bubbleQuotes = normalizeQuotesMetadata(
                    message.quotes ?? message.quotes_metadata
                  );
                  const bubbleAttachments = normalizeAttachmentsMetadata(
                    message.attachments ?? message.attachments_metadata
                  );
                  return (
                    <div key={message.id} className="flex justify-end">
                      <div
                        data-testid={`user-bubble-${message.id}`}
                        className="max-w-[90%] sm:max-w-[85%] px-4 py-3 rounded-2xl rounded-tr-xs bg-white dark:bg-[#252320] border border-[#e8e4dc] dark:border-[#38332c] text-ink dark:text-zinc-100 text-xs sm:text-sm font-anthropic-sans shadow-xs"
                      >
                        <div className="flex items-center gap-1.5 text-3xs font-sans text-ink-muted dark:text-zinc-400 mb-1">
                          <User className="w-3 h-3 text-[#cc785c]" />
                          <span className="font-medium">Học giả</span>
                        </div>
                        {bubbleAttachments && bubbleAttachments.length > 0 && (
                          <AttachmentChipsBar
                            variant="bubble"
                            attachments={bubbleAttachments}
                            className="mb-2"
                          />
                        )}
                        {bubbleQuotes && bubbleQuotes.length > 0 && (
                          <QuoteChipsBar
                            quotes={bubbleQuotes}
                            variant="bubble"
                            onQuoteClick={handleQuoteClick}
                            className="mb-2"
                          />
                        )}
                        <div className="leading-relaxed whitespace-pre-wrap">{message.content}</div>
                      </div>
                    </div>
                  );
                }

                return (
                  <div key={message.id} className="flex gap-2.5 sm:gap-3 w-full">
                    <div className="w-7 h-7 rounded-xl bg-[#cc785c]/10 border border-[#cc785c]/20 text-[#cc785c] flex items-center justify-center shrink-0 mt-1 shadow-2xs">
                      <Sparkles className="w-3.5 h-3.5" />
                    </div>

                    <div className="flex-1 space-y-2.5 min-w-0">
                      <div className="text-3xs font-sans font-medium text-ink-muted dark:text-zinc-500 flex items-center gap-2">
                        <span className="font-semibold text-ink dark:text-zinc-300 font-anthropic-sans">
                          Socratic
                        </span>
                      </div>

                      {/* Presupposition Alert */}
                      {message.presupposition_alert && (
                        <PresuppositionBanner alert={message.presupposition_alert} />
                      )}

                      {/* Unified Reasoning & Evidence Execution Trace */}
                      {((message.timeline_events && message.timeline_events.length > 0) ||
                        Boolean(message.thought && message.thought.trim())) && (
                        <UnifiedReasoningTrace
                          thought={message.thought || ""}
                          timelineEvents={message.timeline_events}
                          isStreaming={Boolean(message.is_streaming)}
                          hasAnswerStarted={Boolean(message.content && message.content.length > 0)}
                          workedSeconds={message.worked_seconds}
                          durationSeconds={message.thought_duration_seconds}
                        />
                      )}

                      {/* Minimal waiting indicator before first timeline item / thought / token */}
                      {message.is_streaming &&
                        !message.content &&
                        !message.thought &&
                        (!message.timeline_events || message.timeline_events.length === 0) && (
                          <div className="py-1">
                            <TypingWaveIndicator />
                          </div>
                        )}

                      {/* Formatted Assistant Body with Inline Citations */}
                      <AcademicMarkdownRenderer
                        content={message.content}
                        isStreaming={message.is_streaming}
                        citations={message.citations}
                        documentMetaById={sessionPaperMeta}
                        isMultiPaper={effectiveOpenIds.length >= 2}
                        onCitationClick={(citationOrId, maybeCitId) => {
                          const citId = typeof citationOrId === "string" ? citationOrId : (maybeCitId || "");
                          let matched = typeof citationOrId === "object" ? citationOrId : null;
                          if (!matched && message.citations && message.citations.length > 0) {
                            matched = message.citations.find(
                              (c) => c.citation_id === citId || c.citation_id === `cit_${citId}`
                            ) || null;
                            if (!matched && citId) {
                              const numericPart = citId.replace(/\D/g, "");
                              if (numericPart) {
                                const idx = parseInt(numericPart, 10) - 1;
                                if (!isNaN(idx) && message.citations[idx]) {
                                  matched = message.citations[idx];
                                }
                              }
                            }
                            if (!matched && message.citations.length === 1) {
                              matched = message.citations[0];
                            }
                          }
                          const targetCitId = (matched as unknown as Record<string, unknown> | null)?.citation_id as string || citId;
                          const currentActiveCitId = useReaderStore.getState().activeCitationId;

                          // Toggle off if clicking the currently active citation
                          if (
                            currentActiveCitId &&
                            (currentActiveCitId === targetCitId ||
                              currentActiveCitId === citId ||
                              currentActiveCitId === `cit_${citId}` ||
                              `cit_${currentActiveCitId}` === targetCitId)
                          ) {
                            setActiveBboxStore(null);
                            setActiveCitation(null, null);
                            return;
                          }

                          if (matched) {
                            const raw = matched as unknown as Record<string, unknown>;
                            const docId = (raw.document_id || raw.paper_id) as string | undefined;
                            const pageNum = (raw.page_number || raw.page) as number | undefined;
                            const bboxes = (raw.bounding_boxes || (raw.bbox ? [raw.bbox] : [])) as BoundingBox[];
                            const primaryBox = (bboxes[0] || raw.bbox || null) as BoundingBox | null;
                            const resolvedPage = pageNum || primaryBox?.[4] || 1;

                            if (docId && docId !== activeDocumentId && effectiveOpenIds.includes(docId)) {
                              setTotalPages(0);
                              setActiveDocumentId(docId);
                            }

                            if (primaryBox || bboxes.length > 0) {
                              setActiveBboxStore(primaryBox);
                              setActiveCitation(targetCitId, primaryBox, resolvedPage, primaryBox ? [primaryBox] : null);
                              setCurrentPage(resolvedPage);
                              useReaderStore.getState().setCurrentPage(resolvedPage);
                              setMobileActiveView("reader");
                            } else if (resolvedPage) {
                              setActiveCitation(targetCitId, null, resolvedPage, null);
                              setCurrentPage(resolvedPage);
                              useReaderStore.getState().setCurrentPage(resolvedPage);
                              setMobileActiveView("reader");
                            }
                          }
                        }}
                      />

                      {/* Action Toolbar */}
                      {!message.is_streaming && Boolean(message.content) && (() => {
                        const msgKey = message.turn_id || message.id;
                        const isSavedToNotes = Boolean(savedNoteMessageIds[msgKey]);
                        const isSavingToNotes = savingNoteMessageId === msgKey;
                        return (
                          <MessageActionBar
                            messageId={msgKey}
                            content={message.content}
                            targetType="session_turn"
                            initialFeedback={message.feedback ?? null}
                            enableRetryOnDislike={true}
                            onFeedbackChange={onFeedbackChange}
                            onRetryWithFeedback={async (category, details) => {
                              if (onRetryWithFeedback) {
                                await onRetryWithFeedback(message, category, details);
                                return;
                              }
                              const precedingPrompt = findPrecedingUserPrompt(
                                displayedMessages,
                                message.id
                              );
                              if (precedingPrompt) {
                                void handleWorkspaceSend(precedingPrompt);
                              }
                            }}
                            extraActions={
                              <button
                                type="button"
                                data-testid="save-answer-to-notes-btn"
                                onClick={() => void handleSaveAnswerToNotes(message)}
                                disabled={isSavingToNotes}
                                title={isSavedToNotes ? "Saved to Notes" : "Save to Notes"}
                                aria-label={isSavedToNotes ? "Saved to Notes" : "Save to Notes"}
                                className={cn(
                                  "inline-flex items-center gap-1 px-1.5 py-1 rounded-lg border transition-all cursor-pointer disabled:opacity-50",
                                  isSavedToNotes
                                    ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-600 dark:text-emerald-400"
                                    : "border-transparent hover:bg-white dark:hover:bg-[#252320] hover:border-[#e5dfd4] dark:hover:border-[#38332c] hover:text-ink dark:hover:text-zinc-200"
                                )}
                              >
                                {isSavedToNotes ? (
                                  <Check className="w-3.5 h-3.5" />
                                ) : (
                                  <BookmarkPlus className="w-3.5 h-3.5" />
                                )}
                                <span className="text-[11px] font-sans font-medium">
                                  {isSavedToNotes ? "Saved to Notes" : "Save to Notes"}
                                </span>
                              </button>
                            }
                          />
                        );
                      })()}

                      {/* Dynamic Follow-up Suggestions (fill-only on latest non-streaming assistant message) */}
                      {msgIdx === displayedMessages.length - 1 &&
                        !message.is_streaming &&
                        !isGenerating &&
                        (message.followUpSuggestions ?? message.follow_up_suggestions)?.length ? (
                        <FollowUpSuggestionsBar
                          suggestions={message.followUpSuggestions ?? message.follow_up_suggestions}
                          onSelectSuggestion={handleSelectFollowUp}
                        />
                      ) : null}
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Bottom-Docked Input Bar */}
            <div
              data-testid="chat-composer-container"
              className="shrink-0 pb-4 pt-2 px-3 bg-gradient-to-t from-[#faf9f5] via-[#faf9f5]/90 to-transparent dark:from-[#181715] dark:via-[#181715]/90 z-10 overflow-visible max-w-full"
            >
              {isGenerating && (
                <div className="flex justify-center mb-2">
                  <button
                    type="button"
                    onClick={onStopGeneration}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-white dark:bg-[#252320] border border-[#e5dfd4] dark:border-zinc-700/60 text-ink dark:text-zinc-200 text-xs font-sans shadow-xs hover:bg-[#f4efe6] dark:hover:bg-[#2e2a25] transition-colors cursor-pointer"
                  >
                    <Square className="w-3 h-3 fill-current text-[#cc785c]" />
                    <span>Stop</span>
                  </button>
                </div>
              )}

              <DashboardChatInputBox
                inputText={inputText}
                onChangeText={onChangeText}
                onSend={(text, options) => {
                  void handleWorkspaceSend(text, options);
                }}
                isGenerating={isGenerating}
                onUploadFile={onUploadFile}
                focusTrigger={composerFocusTrigger}
                queuedQuotes={queuedQuotes}
                onRemoveQuote={removeQueuedQuote}
                onClearQuotes={clearQueuedQuotes}
                onQuoteClick={handleQuoteClick}
                leftToolbarSlot={
                  effectiveOpenIds.length >= 2 ? (
                    <button
                      type="button"
                      data-testid="reading-scope-pill"
                      onClick={() =>
                        setChatScopeMode(
                          chatScopeMode === "multi_paper" ? "single_paper" : "multi_paper"
                        )
                      }
                      aria-pressed={chatScopeMode === "single_paper"}
                      title={
                        chatScopeMode === "multi_paper"
                          ? "Querying across all open papers — click to focus active paper only"
                          : "Focused on active paper only — click to query all open papers"
                      }
                      className={cn(
                        "inline-flex items-center gap-1.5 h-7 px-2.5 rounded-full text-xs font-sans font-medium border transition-colors cursor-pointer select-none max-w-[180px] truncate",
                        chatScopeMode === "single_paper"
                          ? "bg-coral-500/12 border-coral-500/40 text-coral-700 dark:text-coral-300"
                          : "bg-black/[0.04] dark:bg-white/[0.06] border-transparent text-muted dark:text-zinc-300 hover:bg-black/[0.08] dark:hover:bg-white/[0.1] hover:text-ink dark:hover:text-zinc-100"
                      )}
                    >
                      <FileText className="w-3 h-3 shrink-0 opacity-75" />
                      <span className="truncate">
                        {chatScopeMode === "multi_paper"
                          ? `All ${effectiveOpenIds.length} Papers`
                          : `Active: ${
                              (activeDocumentId && sessionPaperMeta[activeDocumentId]?.shortLabel) ||
                              deriveShortPaperLabel(documentDetail?.title, documentDetail?.filename) ||
                              "Current Paper"
                            }`}
                      </span>
                    </button>
                  ) : undefined
                }
              />
            </div>
          </>
        )}

        {/* TAB 2: SMART NOTES & AI SYNTHESIS */}
        {activeRightTab === "notes" && (
          <NotesPanelContainer
            documentId={
              activeDocumentId && activeDocumentId !== "doc-default"
                ? activeDocumentId
                : null
            }
            sessionId={effectiveSessionId || null}
            sessionDocumentIds={effectiveOpenIds}
            focusedNoteId={focusedNoteId}
          />
        )}

        {/* TAB 3: GROUNDED 3-POINT SUMMARY */}
        {activeRightTab === "summary" && (
          <div className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-4 scrollbar-none">
            <div className="flex items-center justify-between pb-2 border-b border-hairline dark:border-[#2f2b26]">
              <div className="flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-primary" />
                <h3 className="font-serif font-bold text-sm text-ink dark:text-zinc-100">
                  3 Luận Điểm Cốt Lõi
                </h3>
              </div>
              {isRealDocument && (
                <button
                  type="button"
                  onClick={handleRegenerateSummary}
                  disabled={isGeneratingSummary}
                  className="px-2.5 py-1 rounded bg-surface-soft hover:bg-surface-cream-strong border border-hairline text-xs text-primary font-medium transition-colors disabled:opacity-50 cursor-pointer"
                >
                  {isGeneratingSummary ? "Đang tạo lại..." : "Tạo lại tóm tắt"}
                </button>
              )}
            </div>
            <DocumentGroundedSummaryCard
              summary={activeSummary}
              paperTitle={displayTitle}
              isGenerating={isGeneratingSummary}
              isStreaming={isStreamingSummary}
              onGenerateSummary={handleRegenerateSummary}
              onStreamSummary={handleStreamSummary}
            />
          </div>
        )}

        {/* TAB 4: DOCUMENT STRUCTURE (TOC) */}
        {activeRightTab === "structure" && (
          <div className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-4 scrollbar-none text-xs">
            <div className="flex items-center justify-between pb-3 border-b border-hairline dark:border-[#2f2b26]">
              <div className="flex items-center gap-2">
                <ListTree className="w-4 h-4 text-primary" />
                <h3 className="font-serif font-bold text-sm text-ink dark:text-zinc-100">
                  Cấu trúc &amp; Phân mục bài báo
                </h3>
              </div>
              {isRealDocument && (
                <button
                  type="button"
                  onClick={handleOpenParseConfig}
                  className="px-2.5 py-1 rounded bg-surface-soft hover:bg-surface-cream-strong border border-hairline text-xs text-primary font-medium transition-colors cursor-pointer"
                >
                  Cấu hình bóc tách
                </button>
              )}
            </div>

            {documentStructure?.abstract && (
              <div className="p-3.5 rounded-md bg-surface-soft dark:bg-[#201e1b] border border-hairline dark:border-[#2e2a24]">
                <h4 className="font-sans font-semibold text-primary uppercase text-[10px] tracking-wider mb-1">
                  Tóm tắt nghiên cứu (Abstract)
                </h4>
                <p className="text-muted leading-relaxed font-serif text-[11px]">
                  {documentStructure.abstract}
                </p>
              </div>
            )}

            <div className="space-y-2">
              <h4 className="text-[10px] uppercase font-sans tracking-wider text-muted font-semibold">
                Danh sách các phần mục
              </h4>

              {(!documentStructure?.sections || documentStructure.sections.length === 0) ? (
                <div className="p-6 text-center text-muted border border-dashed border-hairline rounded-md space-y-2">
                  <p>Chưa phát hiện phân mục tự động cho bài báo này.</p>
                  {isRealDocument && (
                    <button
                      type="button"
                      onClick={handleOpenParseConfig}
                      className="px-3 py-1.5 rounded-md bg-surface-soft hover:bg-surface-cream-strong border border-hairline text-primary font-medium text-xs cursor-pointer"
                    >
                      Cấu hình bóc tách cấu trúc
                    </button>
                  )}
                </div>
              ) : (
                <div className="space-y-1">
                  {documentStructure.sections.map((sec, idx) => (
                    <button
                      key={idx}
                      type="button"
                      onClick={() => navigateToPage(sec.page_number)}
                      className="w-full text-left p-2.5 rounded-md hover:bg-surface-cream-strong dark:hover:bg-[#24221f] border border-hairline dark:border-[#2b2722] flex items-center justify-between group transition-colors"
                    >
                      <span className="font-sans text-xs text-ink dark:text-zinc-200 group-hover:text-primary transition-colors font-medium truncate pr-2">
                        {sec.title}
                      </span>
                      <span className="text-[10px] font-sans tabular-nums text-muted shrink-0">
                        Trang {sec.page_number}
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {/* TAB 5: EXTRACTED REFERENCES */}
        {activeRightTab === "references" && (
          <div className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-3 scrollbar-none text-xs">
            <div className="flex items-center justify-between pb-3 border-b border-hairline dark:border-[#2f2b26]">
              <div className="flex items-center gap-2">
                <Quote className="w-4 h-4 text-primary" />
                <h3 className="font-serif font-bold text-sm text-ink dark:text-zinc-100">
                  Tài liệu tham khảo ({(documentReferences?.references || []).length})
                </h3>
              </div>
            </div>

            {(!documentReferences?.references || documentReferences.references.length === 0) ? (
              <div className="p-8 text-center text-muted border border-dashed border-hairline rounded-md">
                Chưa có tài liệu tham khảo nào được trích xuất.
              </div>
            ) : (
              documentReferences.references.map((ref: any) => {
                const parsed = ref.parsed || {};
                const parsedTitle = ref.parsed_title || parsed.title;
                const arxivId = ref.arxiv_id || parsed.arxiv_id;
                const doi = ref.doi || parsed.doi;
                const authors = ref.parsed_authors || parsed.authors;
                const year = ref.parsed_year || parsed.year;
                const arxivUrl = arxivId ? `https://arxiv.org/abs/${arxivId}` : null;
                const doiUrl = doi ? `https://doi.org/${doi}` : null;

                return (
                  <div
                    key={ref.ref_index}
                    className="p-3 rounded-md bg-surface-soft/60 dark:bg-[#22201d] border border-hairline dark:border-[#302c26] space-y-1.5"
                  >
                    <div className="flex items-start gap-2">
                      <span className="inline-flex items-center justify-center w-5 h-5 rounded bg-primary/10 text-primary font-sans tabular-nums text-[11px] font-semibold shrink-0">
                        [{ref.ref_index}]
                      </span>
                      <h5 className="flex-1 font-serif font-medium text-ink dark:text-zinc-100 text-xs leading-snug">
                        {parsedTitle || ref.raw_text}
                      </h5>
                    </div>

                    {authors && authors.length > 0 && (
                      <p className="text-[11px] text-muted font-sans pl-7">
                        {authors.join(", ")} {year ? `(${year})` : ""}
                      </p>
                    )}

                    <div className="flex items-center gap-3 pl-7 pt-1">
                      {arxivUrl && (
                        <a
                          href={arxivUrl}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 text-[11px] text-primary hover:underline font-sans tabular-nums"
                        >
                          <span>arXiv:{arxivId}</span>
                          <ExternalLink className="w-2.5 h-2.5" />
                        </a>
                      )}
                      {doiUrl && (
                        <a
                          href={doiUrl}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 text-[11px] text-teal-600 dark:text-teal-400 hover:underline font-sans tabular-nums"
                        >
                          <span>DOI:{doi}</span>
                          <ExternalLink className="w-2.5 h-2.5" />
                        </a>
                      )}
                    </div>
                  </div>
                );
              })
            )}
          </div>
        )}
      </section>

      {/* ========================================================================= */}
      {/* 3. MODALS & AUXILIARY DIALOGS                                             */}
      {/* ========================================================================= */}
      <AddDocumentModal
        isOpen={isAddDocOpen}
        onClose={() => setIsAddDocOpen(false)}
        availableLibraryDocs={documentsData?.data || []}
        currentDocumentIds={effectiveOpenIds}
        onAddByDocumentId={handleAddByDocumentId}
        onAddByUrl={handleAddByUrl}
        onAddByFile={handleAddByFile}
        onAddByPaper={handleAddByPaper}
      />

      <CreateNoteDialog
        isOpen={isCreateNoteOpen}
        onClose={() => setIsCreateNoteOpen(false)}
        documentId={
          activeDocumentId && activeDocumentId !== "doc-default"
            ? activeDocumentId
            : undefined
        }
        selectedText={noteInitialText}
        pageNumber={notePageNumber}
        onSubmit={handleCreateNoteSubmit}
      />

      <ReferenceListModal
        isOpen={isRefModalOpen}
        onClose={handleCloseReferences}
        references={documentReferences?.references || []}
        onReextract={handleReextractReferences}
        onIngestSuccess={() => {
          queryClient.invalidateQueries({ queryKey: DOCUMENT_QUERY_KEYS.lists() });
          if (activeDocumentId && activeDocumentId !== "doc-default") {
            queryClient.invalidateQueries({ queryKey: DOCUMENT_QUERY_KEYS.references(activeDocumentId) });
          }
          if (activeSessionId) {
            queryClient.invalidateQueries({ queryKey: ["sessions", activeSessionId] });
          }
        }}
        documentId={activeDocumentId && activeDocumentId !== "doc-default" ? activeDocumentId : ""}
        sessionId={activeSessionId}
      />

      {/* Parse Configuration Modal */}
      {activeDocumentId && activeDocumentId !== "doc-default" && (
        <ParseConfigModal
          isOpen={isParseConfigOpen}
          onClose={() => setIsParseConfigOpen(false)}
          documentId={activeDocumentId}
          documentTitle={currentDocTitle}
        />
      )}

      {/* Star Document with Folder Selection Modal */}
      {starTargetDoc && (
        <StarDocumentModal
          isOpen={isStarModalOpen}
          onClose={() => {
            setIsStarModalOpen(false);
            setStarTargetDoc(null);
          }}
          documentId={starTargetDoc.id}
          documentTitle={starTargetDoc.title}
          isStarred={starTargetDoc.isStarred}
        />
      )}

      {/* Session Settings Modal */}
      {effectiveSessionId && (
        <SessionSettingsModal
          isOpen={isSettingsOpen}
          onClose={() => setIsSettingsOpen(false)}
          sessionId={effectiveSessionId}
          currentTitle={sessionTitle || currentDocTitle || "Phiên nghiên cứu"}
          version={sessionVersion ?? 1}
          documentCount={documentCount}
          createdAt={createdAt}
          onUpdateTitle={handleUpdateTitle}
          onDeleteSession={handleDeleteSession}
        />
      )}
    </div>
  );
}
