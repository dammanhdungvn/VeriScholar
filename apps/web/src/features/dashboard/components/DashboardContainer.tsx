import { useState, useEffect, useRef, useCallback } from "react";
import { useParams, useNavigate, useSearchParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { findPrecedingUserPrompt } from "@/components/shared/chat";
import type { ChatMessage } from "@/types/dashboard";
import { DASHBOARD_QUERY_KEYS } from "../hooks/useDashboardQueries";
import { DashboardTaskbar } from "./DashboardTaskbar";
import { LibraryWorkspaceView } from "@/features/library/components/LibraryWorkspaceView";
import { DashboardAmbientBackground } from "./DashboardAmbientBackground";
import { HeroUploadDropzone } from "./HeroUploadDropzone";
import { UnifiedHeroWorkspace } from "./UnifiedHeroWorkspace";
import { DashboardWorkspace } from "./DashboardWorkspace";
import { MobileDashboardHeader } from "./MobileDashboardHeader";
import { discoveryApi, type ScholarlyPaper } from "@/features/discovery/api/discoveryApi";
import { useDashboardStore } from "../stores/useDashboardStore";
import { useWorkspaceStore } from "../stores/useWorkspaceStore";
import { useDashboardSessions } from "../hooks/useDashboardSessions";
import { useStreamingChat } from "../hooks/useStreamingChat";
import { useDocumentIngestion } from "../hooks/useDocumentIngestion";
import { DashboardErrorBoundary } from "@/components/ui/DashboardErrorBoundary";
import { RestoreArchivedModal } from "@/features/sessions/components/RestoreArchivedModal";
import { useRestoreArchivedSessionMutation, useSessionDetail, SESSION_QUERY_KEYS } from "@/features/sessions/hooks/useSessionsQuery";
import { useReaderStore } from "@/features/reader/stores/useReaderStore";
import { DocumentLibraryModal } from "@/features/documents/components/DocumentLibraryModal";
import { documentsApi } from "@/features/documents/api/documentsApi";
import { sessionsApi } from "@/features/sessions/api/sessionsApi";
import type { DocumentListItem } from "@/types/document";

export function DashboardContainer({ hideTaskbar = false }: { hideTaskbar?: boolean } = {}) {
  const queryClient = useQueryClient();
  const { sessionId: routeSessionId } = useParams<{ sessionId?: string }>();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const deepLinkDocId = searchParams.get("doc")?.trim() || null;
  const deepLinkPageRaw = searchParams.get("page");
  const parsedDeepLinkPage = Math.max(1, Number.parseInt(deepLinkPageRaw || "1", 10) || 1);
  const urlThreadId = searchParams.get("thread")?.trim() || null;

  const appMode = useDashboardStore((s) => s.appMode);
  const setAppMode = useDashboardStore((s) => s.setAppMode);
  const activeSessionId = useDashboardStore((s) => s.activeSessionId);
  const setActiveSessionId = useDashboardStore((s) => s.setActiveSessionId);
  const setActiveBbox = useDashboardStore((s) => s.setActiveBbox);
  const toggleSidebar = useDashboardStore((s) => s.toggleSidebar);

  const isStandby = useWorkspaceStore((s) => s.isStandby);
  const activeDocumentId = useWorkspaceStore((s) => s.activeDocumentId);
  const documentTitle = useWorkspaceStore((s) => s.documentTitle);
  const documentStatus = useWorkspaceStore((s) => s.documentStatus);
  const initNewStandbyChat = useWorkspaceStore((s) => s.initNewStandbyChat);
  const setSession = useWorkspaceStore((s) => s.setSession);
  const setDocument = useWorkspaceStore((s) => s.setDocument);
  const setStatus = useWorkspaceStore((s) => s.setStatus);
  const resetWorkspace = useWorkspaceStore((s) => s.resetWorkspace);

  const { ingest } = useDocumentIngestion();

  const {
    sessions,
    activeSession,
    selectSession,
    createSession,
    deleteSession,
    updateTitle,
  } = useDashboardSessions();

  const effectiveSessionId = routeSessionId || activeSessionId;

  const {
    messages,
    inputText,
    setInputText,
    isGenerating,
    sendMessage,
    stopGeneration,
    resetChat,
    loadExistingSession,
    replaceMessages,
    updateMessageFeedback,
  } = useStreamingChat({
    activeSessionId: effectiveSessionId,
    onSessionCreated: (newId) => {
      queryClient.invalidateQueries({ queryKey: DASHBOARD_QUERY_KEYS.allSessions });
      queryClient.invalidateQueries({ queryKey: SESSION_QUERY_KEYS.all });
      selectSession(newId);
      navigate(`/reading/${newId}`, { replace: true });
    },
  });

  const handleRetryWithFeedback = useCallback(
    async (
      message: ChatMessage,
      category: string | null,
      details: string | null
    ) => {
      const precedingQuestion = findPrecedingUserPrompt(messages, message.id);
      if (!precedingQuestion) return;
      await sendMessage(precedingQuestion, undefined, effectiveSessionId, {
        category: category ?? null,
        details: details ?? null,
        reference_message_id: message.turn_id || message.id,
      });
    },
    [messages, sendMessage, effectiveSessionId]
  );

  // Query session detail when routeSessionId is present
  const { data: sessionDetailRes } = useSessionDetail(routeSessionId);

  // Track currently loaded session ID to guarantee messages are fetched on route changes
  const loadedSessionIdRef = useRef<string | null>(null);
  const loadedThreadIdRef = useRef<string | null>(null);
  const hydratedDeepLinkRef = useRef<string | null>(null);

  // Sync routeSessionId or deep-link ?doc=&page= with active session/reader state
  useEffect(() => {
    if (routeSessionId) {
      hydratedDeepLinkRef.current = null;
      if (
        loadedSessionIdRef.current !== routeSessionId ||
        loadedThreadIdRef.current !== urlThreadId
      ) {
        const isSameSession = loadedSessionIdRef.current === routeSessionId;
        loadedSessionIdRef.current = routeSessionId;
        loadedThreadIdRef.current = urlThreadId;
        selectSession(routeSessionId);
        setSession(routeSessionId);
        setStatus("completed", 100);
        // Do not reload old thread messages when clearing ?thread= into Lazy Draft
        // or while actively streaming a first message into a newly bound thread.
        if (!(isSameSession && (urlThreadId === null || isGenerating))) {
          loadExistingSession(routeSessionId, urlThreadId);
        }
      }
      return;
    }

    loadedSessionIdRef.current = null;
    loadedThreadIdRef.current = null;
    if (activeSessionId) {
      setActiveSessionId(undefined);
    }

    if (deepLinkDocId) {
      const deepLinkKey = `${deepLinkDocId}:${parsedDeepLinkPage}`;
      if (hydratedDeepLinkRef.current !== deepLinkKey) {
        hydratedDeepLinkRef.current = deepLinkKey;
        const readerState = useReaderStore.getState();
        readerState.setOpenDocumentIds([deepLinkDocId]);
        readerState.setActiveDocumentId(deepLinkDocId);
        readerState.navigateToPage(parsedDeepLinkPage);
        setSession(null);
        setStatus("completed", 100);
        const existingTitle =
          useWorkspaceStore.getState().activeDocumentId === deepLinkDocId
            ? useWorkspaceStore.getState().documentTitle
            : null;
        setDocument(deepLinkDocId, existingTitle || "Source Document");
      }
      return;
    }

    hydratedDeepLinkRef.current = null;
    initNewStandbyChat();
    setActiveBbox(null);
    resetChat();
  }, [
    routeSessionId,
    urlThreadId,
    deepLinkDocId,
    parsedDeepLinkPage,
    activeSessionId,
    isGenerating,
    selectSession,
    setSession,
    setDocument,
    setStatus,
    loadExistingSession,
    initNewStandbyChat,
    setActiveSessionId,
    setActiveBbox,
    resetChat,
  ]);

  // Fetch document title & resolve existing Reading session for ?doc= deep-link hydration
  const resolvedDeepLinkSessionRef = useRef<string | null>(null);
  useEffect(() => {
    if (routeSessionId || !deepLinkDocId) return;
    let cancelled = false;

    if (
      resolvedDeepLinkSessionRef.current !== deepLinkDocId &&
      typeof sessionsApi?.listSessions === "function"
    ) {
      Promise.resolve(
        sessionsApi.listSessions({
          document_id: deepLinkDocId,
          workspace_type: "reading",
        })
      )
        .then(async (res) => {
          if (cancelled) return;
          let targetSessionId = res?.data?.[0]?.id;
          if (
            !targetSessionId &&
            Array.isArray(res?.data) &&
            typeof sessionsApi?.createSession === "function"
          ) {
            try {
              const created = await sessionsApi.createSession({
                initial_document_ids: [deepLinkDocId],
                workspace_type: "reading",
              });
              targetSessionId = created?.data?.id;
              if (targetSessionId) {
                queryClient.invalidateQueries({ queryKey: DASHBOARD_QUERY_KEYS.allSessions });
                queryClient.invalidateQueries({ queryKey: SESSION_QUERY_KEYS.all });
              }
            } catch {
              // Keep standalone ?doc= viewer if session creation fails
            }
          }
          if (!cancelled && targetSessionId) {
            resolvedDeepLinkSessionRef.current = deepLinkDocId;
            const currentSearch = searchParams.toString();
            const suffix = currentSearch ? `?${currentSearch}` : "";
            navigate(`/reading/${encodeURIComponent(targetSessionId)}${suffix}`, {
              replace: true,
            });
          }
        })
        .catch(() => {
          // Keep standalone ?doc= viewer when offline or unmocked
        });
    }

    if (typeof documentsApi.getDocumentDetail !== "function") {
      return () => {
        cancelled = true;
      };
    }
    Promise.resolve(documentsApi.getDocumentDetail(deepLinkDocId))
      .then((detail) => {
        if (cancelled) return;
        const resolvedTitle = detail?.title || detail?.filename;
        if (resolvedTitle) {
          setDocument(deepLinkDocId, resolvedTitle);
        }
      })
      .catch(() => {
        // Keep graceful fallback title when offline or mocked
      });
    return () => {
      cancelled = true;
    };
  }, [routeSessionId, deepLinkDocId, searchParams, navigate, setDocument]);

  // Synchronize document details when session details are loaded from API
  const syncedSessionIdRef = useRef<string | null>(null);
  const appliedSessionDeepLinkRef = useRef<string | null>(null);

  useEffect(() => {
    if (sessionDetailRes?.data) {
      const detail = sessionDetailRes.data;
      const docIds = detail.document_ids || [];
      const readerState = useReaderStore.getState();
      const deepLinkKey =
        deepLinkDocId || deepLinkPageRaw
          ? `${detail.id}:${deepLinkDocId ?? ""}:${deepLinkPageRaw ?? ""}`
          : null;
      const shouldApplySessionDeepLink = Boolean(
        deepLinkKey && appliedSessionDeepLinkRef.current !== deepLinkKey
      );

      if (docIds.length > 0) {
        readerState.setOpenDocumentIds(docIds);
        const isFirstSessionSync = syncedSessionIdRef.current !== detail.id;
        const currentReaderActive = useReaderStore.getState().activeDocumentId;
        const activeDocId =
          shouldApplySessionDeepLink && deepLinkDocId && docIds.includes(deepLinkDocId)
            ? deepLinkDocId
            : !isFirstSessionSync && currentReaderActive && docIds.includes(currentReaderActive)
            ? currentReaderActive
            : detail.active_document_id && docIds.includes(detail.active_document_id)
            ? detail.active_document_id
            : docIds[0];

        const matchedDoc = detail.documents?.find((d) => d.id === activeDocId);
        const title = matchedDoc?.title || detail.title;
        if (useWorkspaceStore.getState().activeDocumentId !== activeDocId) {
          setDocument(activeDocId, title);
        }
        if (useReaderStore.getState().activeDocumentId !== activeDocId) {
          useReaderStore.getState().setActiveDocumentId(activeDocId);
        }

        if (shouldApplySessionDeepLink && deepLinkPageRaw) {
          useReaderStore.getState().navigateToPage(parsedDeepLinkPage);
        }

        if (isFirstSessionSync) {
          syncedSessionIdRef.current = detail.id;
          if (!deepLinkPageRaw) {
            const savedPage = detail.viewport_state?.page;
            if (savedPage && savedPage > 1 && useReaderStore.getState().currentPage <= 1) {
              useReaderStore.getState().navigateToPage(savedPage);
            }
          }
        }
        if (shouldApplySessionDeepLink) {
          appliedSessionDeepLinkRef.current = deepLinkKey;
        }
      } else {
        syncedSessionIdRef.current = detail.id;
        if (shouldApplySessionDeepLink && deepLinkPageRaw) {
          useReaderStore.getState().navigateToPage(parsedDeepLinkPage);
          appliedSessionDeepLinkRef.current = deepLinkKey;
        }
        useReaderStore.getState().setOpenDocumentIds([]);
        useReaderStore.getState().setActiveDocumentId(null);
        useWorkspaceStore.getState().setDocument(null, "");
      }
    }
  }, [sessionDetailRes?.data, setDocument, deepLinkDocId, deepLinkPageRaw, parsedDeepLinkPage]);

  // Synchronize document details if activeSession from cached list has documents
  useEffect(() => {
    if (activeSession && (!effectiveSessionId || activeSession.id === effectiveSessionId)) {
      const docIds = activeSession.document_ids;
      if (docIds && docIds.length > 0) {
        useReaderStore.getState().setOpenDocumentIds(docIds);
        const currentActive = useReaderStore.getState().activeDocumentId;
        const targetDocId =
          currentActive && docIds.includes(currentActive) ? currentActive : docIds[0];
        if (useWorkspaceStore.getState().activeDocumentId !== targetDocId) {
          setDocument(targetDocId, activeSession.title);
        }
      } else if (docIds?.length === 0) {
        useReaderStore.getState().setOpenDocumentIds([]);
        useReaderStore.getState().setActiveDocumentId(null);
        useWorkspaceStore.getState().setDocument(null, "");
      }
    }
  }, [activeSession, effectiveSessionId, setDocument]);

  /**
   * BẤT BIẾN 1 (Zero DB Junk):
   * Bấm "Đoạn chat mới" chỉ chuyển trạng thái Client sang Standby,
   * TUYỆT ĐỐI KHÔNG gọi API POST /api/v1/sessions khi chưa có tài liệu.
   */
  const handleNewSession = () => {
    setAppMode("chat");
    initNewStandbyChat();
    setActiveSessionId(undefined);
    setActiveBbox(null);
    resetChat();
    resetWorkspace(); // Reset pending upload and document status
    useWorkspaceStore.getState().resetWorkspace();
    useReaderStore.getState().resetReader();
    navigate("/dashboard");
  };

  const [isRestoreOpen, setIsRestoreOpen] = useState(false);
  const [isLibraryOpen, setIsLibraryOpen] = useState(false);
  const restoreArchivedMutation = useRestoreArchivedSessionMutation();

  const handleSelectDocumentFromLibrary = async (doc: DocumentListItem) => {
    setIsLibraryOpen(false);
    const targetTitle = doc.title || doc.filename;

    if (effectiveSessionId) {
      try {
        await sessionsApi.addDocumentToSession(effectiveSessionId, {
          source_type: "document_id",
          document_id: doc.id,
        });
      } catch {
        // ignore if already present
      }
      const currentOpen = useReaderStore.getState().openDocumentIds;
      if (!currentOpen.includes(doc.id)) {
        useReaderStore.getState().setOpenDocumentIds([...currentOpen, doc.id]);
      }
      setDocument(doc.id, targetTitle);
      setStatus("completed", 100);
    } else {
      // Standby mode: initialize new session with document
      const newSession = await createSession(`Nghiên cứu: ${targetTitle}`);
      try {
        await sessionsApi.addDocumentToSession(newSession.id, {
          source_type: "document_id",
          document_id: doc.id,
        });
      } catch {
        // ignore
      }
      useReaderStore.getState().setOpenDocumentIds([doc.id]);
      setDocument(doc.id, targetTitle);
      selectSession(newSession.id);
      navigate(`/reading/${newSession.id}`, { replace: true });
      setStatus("completed", 100);
      loadExistingSession(newSession.id);
    }
  };

  const handleRestoreArchived = async (file: File) => {
    if (effectiveSessionId) {
      await restoreArchivedMutation.mutateAsync({ sessionId: effectiveSessionId, file });
      loadExistingSession(effectiveSessionId);
    }
  };

  const handleSelectSession = (sessionId: string) => {
    setAppMode("chat");
    navigate(`/reading/${sessionId}`);
    selectSession(sessionId);
    setSession(sessionId);
    setStatus("completed", 100);
    loadExistingSession(sessionId);
  };

  /**
   * Bắt đầu luồng Ingestion tự động:
   * Upload CAS blob -> Tạo Session hợp lệ -> Trigger Parse & Embed -> Polling -> Workspace Active
   */
  const handleFileUpload = async (file: File) => {
    // If routeSessionId is not present, we are in Standby Hero -> always create a fresh session!
    const targetSessionIdToPass = routeSessionId || undefined;
    try {
      const result = await ingest(
        file,
        (createdSessionId) => {
          selectSession(createdSessionId);
          queryClient.invalidateQueries({ queryKey: DASHBOARD_QUERY_KEYS.allSessions });
          queryClient.invalidateQueries({ queryKey: SESSION_QUERY_KEYS.all });
        },
        targetSessionIdToPass
      );
      if (result?.sessionId) {
        queryClient.invalidateQueries({ queryKey: DASHBOARD_QUERY_KEYS.allSessions });
        queryClient.invalidateQueries({ queryKey: SESSION_QUERY_KEYS.all });
        selectSession(result.sessionId);
        setSession(result.sessionId);
        setStatus("completed", 100);
        useReaderStore.getState().setOpenDocumentIds([result.documentId]);
        navigate(`/reading/${result.sessionId}`, { replace: true });
        loadExistingSession(result.sessionId);
      }
    } catch {
      if (!routeSessionId) {
        navigate("/dashboard", { replace: true });
      }
    }
  };

  const handleSendChatWithFiles = async (prompt: string, files: File[]) => {
    if (files.length === 0) {
      if (prompt) sendMessage(prompt);
      return;
    }

    const trimmedPrompt = prompt.trim();
    // If routeSessionId is not present, we are in Standby Hero -> always create a fresh session!
    const targetSessionIdToPass = routeSessionId || undefined;

    try {
      // 1. Ingest first file to create/attach to research session
      const firstResult = await ingest(
        files[0],
        (createdSessionId) => {
          selectSession(createdSessionId);
          queryClient.invalidateQueries({ queryKey: DASHBOARD_QUERY_KEYS.allSessions });
          queryClient.invalidateQueries({ queryKey: SESSION_QUERY_KEYS.all });
        },
        targetSessionIdToPass
      );

      if (!firstResult?.sessionId) {
        return;
      }

      const targetSessionId = firstResult.sessionId;
      queryClient.invalidateQueries({ queryKey: DASHBOARD_QUERY_KEYS.allSessions });
      queryClient.invalidateQueries({ queryKey: SESSION_QUERY_KEYS.all });

      const allDocIds: string[] = [firstResult.documentId];

      // 2. Upload any additional staged files (files 1..N) into the same session
      if (files.length > 1) {
        for (let i = 1; i < files.length; i++) {
          try {
            const uploadedDoc = await documentsApi.uploadDocument(files[i], targetSessionId, true);
            if (uploadedDoc?.id) {
              allDocIds.push(uploadedDoc.id);
            }
          } catch (err) {
            console.warn(`Failed to upload auxiliary file ${files[i].name}:`, err);
          }
        }
      }

      // 3. Register all uploaded documents so all tabs are visible
      useReaderStore.getState().setOpenDocumentIds(allDocIds);

      // 4. Update session state and navigation
      selectSession(targetSessionId);
      setSession(targetSessionId);
      setStatus("completed", 100);
      navigate(`/reading/${targetSessionId}`, { replace: true });

      // 5. If user provided a prompt alongside files, dispatch it directly to targetSessionId
      if (trimmedPrompt) {
        await sendMessage(trimmedPrompt, undefined, targetSessionId);
      }
    } catch {
      if (!routeSessionId) {
        navigate("/dashboard", { replace: true });
      }
    }
  };

  /**
   * Khởi tạo phiên đọc tức thì từ kết quả bài báo khoa học (Zero-to-Reading)
   */
  const handleOpenPaper = async (paper: ScholarlyPaper) => {
    try {
      const res = await discoveryApi.openReading({
        title: paper.title,
        authors: paper.authors,
        publication_year: paper.publication_year,
        doi: paper.doi,
        arxiv_id: paper.arxiv_id,
        abstract: paper.abstract,
        pdf_url: paper.pdf_url,
      });
      if (res?.session_id) {
        selectSession(res.session_id);
        navigate(`/reading/${res.session_id}`, { replace: true });
        loadExistingSession(res.session_id);
      }
    } catch {
      if (!effectiveSessionId) {
        navigate("/dashboard", { replace: true });
      }
    }
  };

  const isProcessing =
    documentStatus === "uploading" ||
    documentStatus === "validating" ||
    documentStatus === "parsing";

  const showStandbyHero =
    isProcessing ||
    documentStatus === "error" ||
    (!routeSessionId && isStandby);



  return (
    <div className="h-full w-full flex bg-canvas dark:bg-[#181715] text-ink dark:text-[#f3f2ef] overflow-clip">
      {/* 1. Collapsible Left Taskbar / Sidebar (Rendered if not nested in AppLayout) */}
      {!hideTaskbar && (
        <DashboardTaskbar
          sessions={sessions}
          activeSessionId={effectiveSessionId}
          onSelectSession={handleSelectSession}
          onNewSession={handleNewSession}
          onOpenLibrary={() => navigate("/library")}
          onRenameSession={async (sessionId, newTitle) => {
            const target = sessions.find((s) => s.id === sessionId);
            await updateTitle(sessionId, newTitle, target?.version ?? 1);
          }}
          onDeleteSession={async (sessionId) => {
            await deleteSession(sessionId);
          }}
        />
      )}

      {/* 2. Center Canvas Area */}
      <div className="flex-1 flex flex-col h-full overflow-clip relative min-w-0">
        {/* Sticky Mobile Dashboard Header (< 768px) */}
        <MobileDashboardHeader
          onToggleSidebar={toggleSidebar}
          onNewSession={handleNewSession}
        />

        {/* Dynamic Academic Ambient Background */}
        <DashboardAmbientBackground
          isHero={appMode === "chat" && showStandbyHero}
        />

        {/* Expired / Archived Session Re-activation Alert Banner */}
        {activeSession?.is_archived && (
          <div className="h-9 px-4 bg-amber-500/10 border-b border-amber-500/20 flex items-center justify-between text-xs text-amber-700 dark:text-amber-400 shrink-0 select-none">
            <span>Phiên nghiên cứu này đã hết hạn lưu trữ (30 ngày).</span>
            <button
              type="button"
              onClick={() => setIsRestoreOpen(true)}
              className="px-2.5 py-0.5 rounded bg-amber-500 hover:bg-amber-600 text-white font-medium text-[11px] transition-colors cursor-pointer"
            >
              Restore PDF
            </button>
          </div>
        )}

        {/* View Switcher based on AppMode, Standby State & Workspace with Error Boundary */}
        <DashboardErrorBoundary onReset={resetChat}>
          {appMode === "library" ? (
            <LibraryWorkspaceView
              onSelectDocument={(doc) => {
                handleSelectDocumentFromLibrary(doc);
                setAppMode("chat");
              }}
            />
          ) : isProcessing || documentStatus === "error" ? (
            <div className="flex-1 flex items-center justify-center p-4">
              <HeroUploadDropzone onIngest={handleFileUpload} />
            </div>
          ) : showStandbyHero ? (
            <UnifiedHeroWorkspace
              inputText={inputText}
              onChangeText={setInputText}
              onSendChat={(text, options) =>
                sendMessage(text, options?.images ? { images: options.images } : undefined)
              }
              onSendChatWithFiles={handleSendChatWithFiles}
              onIngestFile={handleFileUpload}
              onOpenPaper={handleOpenPaper}
              onOpenFullSearch={(q) =>
                navigate(q?.trim() ? `/search?q=${encodeURIComponent(q.trim())}` : "/search")
              }
              isGenerating={isGenerating}
            />
          ) : (
            <DashboardWorkspace
              messages={messages}
              inputText={inputText}
              onChangeText={setInputText}
              onSend={sendMessage}
              isGenerating={isGenerating}
              onStopGeneration={stopGeneration}
              onUploadFile={handleFileUpload}
              onResetChat={resetChat}
              onThreadMessagesSync={replaceMessages}
              onFeedbackChange={updateMessageFeedback}
              onRetryWithFeedback={handleRetryWithFeedback}
              sessionId={activeSession?.id || effectiveSessionId}
              sessionTitle={activeSession?.title || (documentTitle ? `Nghiên cứu: ${documentTitle}` : undefined)}
              sessionVersion={activeSession?.version}
              documentCount={activeSession?.document_ids?.length ?? 1}
              createdAt={activeSession?.created_at}
              onDeletedSession={handleNewSession}
            />
          )}
        </DashboardErrorBoundary>

        {/* Restore Archived Session Modal */}
        <RestoreArchivedModal
          isOpen={isRestoreOpen}
          onClose={() => setIsRestoreOpen(false)}
          sessionId={effectiveSessionId || ""}
          onRestore={handleRestoreArchived}
        />

        {/* Document Library Modal */}
        <DocumentLibraryModal
          isOpen={isLibraryOpen}
          onClose={() => setIsLibraryOpen(false)}
          onSelectDocument={handleSelectDocumentFromLibrary}
          activeDocumentId={activeDocumentId}
        />
      </div>
    </div>
  );
}
