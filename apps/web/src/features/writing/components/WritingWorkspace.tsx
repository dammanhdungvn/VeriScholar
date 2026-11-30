import { useEffect, useCallback, useState, useRef, useContext } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { QueryClientContext } from "@tanstack/react-query";
import { WritingHeaderBar } from "./WritingHeaderBar";
import { WritingEditorPane } from "./WritingEditorPane";
import { WritingPreviewPane } from "./WritingPreviewPane";
import { WritingAssistantPane } from "./WritingAssistantPane";
import { WritingSidebar } from "./WritingSidebar";
import { DashboardTaskbar } from "@/features/dashboard/components/DashboardTaskbar";
import { DraftAssetManagementModal } from "./DraftAssetManagementModal";
import { useShallow } from "zustand/react/shallow";
import { useWritingStore } from "../stores/useWritingStore";
import { draftsApi } from "../api/draftsApi";
import { cn } from "@/lib/utils";
import { X } from "lucide-react";
import type { SessionItem } from "@/types/dashboard";
import type { Draft } from "../types";
import type { QueuedQuoteItem } from "@/components/shared/chat";

interface WritingWorkspaceProps {
  sessions?: SessionItem[];
  hideTaskbar?: boolean;
}

export function WritingWorkspace({ sessions, hideTaskbar = true }: WritingWorkspaceProps = {}) {
  const {
    activeDraftId,
    activeThreadId,
    setActiveThreadId,
    draft,
    editorTitle,
    editorContent,
    editorBibContent,
    fileContents,
    dirtyFiles,
    fetchWorkspaceFiles,
    openWorkspaceFile,
    applyWorkspaceSync,
    workspaceMode,
    mobileActiveTab,
    setMobileActiveTab,
    isDirty,
    isSaving,
    markSaved,
    setSaving,
    isCompiling,
    setCompiling,
    setCompileResult,
    previewPdfBlobUrl,
    setPreviewPdfBlobUrl,
    setWorkspaceMode,
    setAssistantPrompt,
    isFileTreeOpen,
    setFileTreeOpen,
    toggleFileTree,
    openAssetModal,
  } = useWritingStore(
    useShallow((s) => ({
      activeDraftId: s.activeDraftId,
      activeThreadId: s.activeThreadId,
      setActiveThreadId: s.setActiveThreadId,
      draft: s.draft,
      editorTitle: s.editorTitle,
      editorContent: s.editorContent,
      editorBibContent: s.editorBibContent,
      fileContents: s.fileContents,
      dirtyFiles: s.dirtyFiles,
      fetchWorkspaceFiles: s.fetchWorkspaceFiles,
      openWorkspaceFile: s.openWorkspaceFile,
      applyWorkspaceSync: s.applyWorkspaceSync,
      workspaceMode: s.workspaceMode,
      mobileActiveTab: s.mobileActiveTab,
      setMobileActiveTab: s.setMobileActiveTab,
      isDirty: s.isDirty,
      isSaving: s.isSaving,
      markSaved: s.markSaved,
      setSaving: s.setSaving,
      isCompiling: s.isCompiling,
      setCompiling: s.setCompiling,
      setCompileResult: s.setCompileResult,
      previewPdfBlobUrl: s.previewPdfBlobUrl,
      setPreviewPdfBlobUrl: s.setPreviewPdfBlobUrl,
      setWorkspaceMode: s.setWorkspaceMode,
      setAssistantPrompt: s.setAssistantPrompt,
      isFileTreeOpen: s.isFileTreeOpen,
      setFileTreeOpen: s.setFileTreeOpen,
      toggleFileTree: s.toggleFileTree,
      openAssetModal: s.openAssetModal,
    }))
  );

  const navigate = useNavigate();
  const queryClient = useContext(QueryClientContext);
  const [searchParams, setSearchParams] = useSearchParams();
  const urlThreadId = searchParams.get("thread");

  // Sync URL ?thread= to activeThreadId in store without reverting optimistic thread creation
  const prevUrlThreadIdRef = useRef<string | null | undefined>(undefined);
  useEffect(() => {
    if (urlThreadId !== prevUrlThreadIdRef.current) {
      prevUrlThreadIdRef.current = urlThreadId;
      setActiveThreadId(urlThreadId ?? null);
      if (urlThreadId) {
        setIsAssistantOpen(true);
        if (useWritingStore.getState().workspaceMode === "dual-code") {
          setWorkspaceMode("tri-pane");
        }
      }
    } else if (urlThreadId && activeThreadId !== urlThreadId) {
      setActiveThreadId(urlThreadId);
      setIsAssistantOpen(true);
    }
  }, [urlThreadId, activeThreadId, setActiveThreadId, setWorkspaceMode]);

  // Handler for thread change from assistant pane
  const handleSelectThread = useCallback(
    (newThreadId: string | null) => {
      prevUrlThreadIdRef.current = newThreadId;
      setActiveThreadId(newThreadId);
      const nextParams = new URLSearchParams(searchParams);
      if (newThreadId) {
        nextParams.set("thread", newThreadId);
      } else {
        nextParams.delete("thread");
      }
      setSearchParams(nextParams, { replace: true });

      queryClient?.invalidateQueries({ queryKey: ["sessions"] });
      queryClient?.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
      queryClient?.invalidateQueries({ queryKey: ["sessions", "list"] });
    },
    [searchParams, setSearchParams, setActiveThreadId, queryClient]
  );

  // Load workspace files tree on mount
  useEffect(() => {
    if (activeDraftId && fetchWorkspaceFiles) {
      fetchWorkspaceFiles(activeDraftId);
    }
  }, [activeDraftId, fetchWorkspaceFiles]);

  // Overleaf-style draggable splitters & navigation
  const [sidebarWidth, setSidebarWidth] = useState(240);
  const [isDraggingSidebar, setIsDraggingSidebar] = useState(false);
  const [editorRatio, setEditorRatio] = useState(50);
  const [isDraggingEditor, setIsDraggingEditor] = useState(false);
  const [targetScrollLine, setTargetScrollLine] = useState<number | null>(null);
  const [isAssistantOpen, setIsAssistantOpen] = useState(() => Boolean(urlThreadId));
  const [assistantWidth, setAssistantWidth] = useState(420);
  const [isDraggingAssistant, setIsDraggingAssistant] = useState(false);
  const [pendingMention, setPendingMention] = useState<{ path: string; isDir?: boolean; nonce: number } | null>(null);
  const mainWorkspaceRef = useRef<HTMLDivElement>(null);
  const workspaceContainerRef = useRef<HTMLDivElement>(null);
  const panesCanvasRef = useRef<HTMLDivElement>(null);
  const sidebarContainerRef = useRef<HTMLDivElement>(null);
  const editorColumnRef = useRef<HTMLDivElement>(null);
  const previewColumnRef = useRef<HTMLDivElement>(null);
  const assistantDrawerRef = useRef<HTMLDivElement>(null);
  const liveSidebarWidthRef = useRef<number>(sidebarWidth);
  const liveEditorRatioRef = useRef<number>(editorRatio);
  const liveAssistantWidthRef = useRef<number>(assistantWidth);
  const dragRafIdRef = useRef<number | null>(null);
  const autoCollapsedFileTreeRef = useRef(false);
  const prevIsAssistantOpenRef = useRef(false);

  // Sync assistant drawer state with mode & mobile tab
  useEffect(() => {
    if (workspaceMode === "tri-pane" || workspaceMode === "dual-ai" || mobileActiveTab === "assistant") {
      setIsAssistantOpen(true);
    } else if (workspaceMode === "dual-code" || workspaceMode === "zen-pdf" || workspaceMode === "zen-code") {
      if (workspaceMode === "dual-code" && urlThreadId) {
        return;
      }
      setIsAssistantOpen(false);
    }
  }, [workspaceMode, mobileActiveTab, urlThreadId]);

  // Adaptive 4-pane auto-fit: on medium desktop (768..1439px), auto-collapse Files when AI Assistant opens
  // and restore it on close unless the user manually re-opened Files while AI Assistant was open.
  useEffect(() => {
    const wasAssistantOpen = prevIsAssistantOpenRef.current;
    prevIsAssistantOpenRef.current = isAssistantOpen;

    if (!wasAssistantOpen && isAssistantOpen) {
      const viewportWidth = typeof window !== "undefined" ? window.innerWidth : 1440;
      if (viewportWidth >= 768 && viewportWidth < 1440 && isFileTreeOpen) {
        autoCollapsedFileTreeRef.current = true;
        setFileTreeOpen(false);
      }
      return;
    }

    if (isAssistantOpen && isFileTreeOpen && autoCollapsedFileTreeRef.current) {
      autoCollapsedFileTreeRef.current = false;
      return;
    }

    if (wasAssistantOpen && !isAssistantOpen && autoCollapsedFileTreeRef.current) {
      autoCollapsedFileTreeRef.current = false;
      setFileTreeOpen(true);
    }
  }, [isAssistantOpen, isFileTreeOpen, setFileTreeOpen]);

  // Drag handler for Sidebar Width relative to workspace container (60fps DOM update via rAF)
  useEffect(() => {
    if (!isDraggingSidebar) return;
    liveSidebarWidthRef.current = sidebarWidth;
    const prevCursor = document.body.style.cursor;
    const prevUserSelect = document.body.style.userSelect;
    document.body.style.cursor = "col-resize";
    document.body.style.userSelect = "none";

    const handlePointerMove = (e: PointerEvent) => {
      const container = panesCanvasRef.current ?? workspaceContainerRef.current;
      if (!container) return;
      const rect = container.getBoundingClientRect();
      const currentX = e.clientX - rect.left;
      const newWidth = Math.max(160, Math.min(420, currentX));
      liveSidebarWidthRef.current = newWidth;
      if (dragRafIdRef.current !== null) cancelAnimationFrame(dragRafIdRef.current);
      dragRafIdRef.current = requestAnimationFrame(() => {
        if (sidebarContainerRef.current) {
          sidebarContainerRef.current.style.width = `${liveSidebarWidthRef.current}px`;
        }
        dragRafIdRef.current = null;
      });
    };
    const handlePointerUp = () => {
      if (dragRafIdRef.current !== null) {
        cancelAnimationFrame(dragRafIdRef.current);
        dragRafIdRef.current = null;
      }
      setSidebarWidth(liveSidebarWidthRef.current);
      setIsDraggingSidebar(false);
    };

    window.addEventListener("pointermove", handlePointerMove);
    window.addEventListener("pointerup", handlePointerUp);
    window.addEventListener("pointercancel", handlePointerUp);
    return () => {
      document.body.style.cursor = prevCursor;
      document.body.style.userSelect = prevUserSelect;
      if (dragRafIdRef.current !== null) {
        cancelAnimationFrame(dragRafIdRef.current);
        dragRafIdRef.current = null;
      }
      window.removeEventListener("pointermove", handlePointerMove);
      window.removeEventListener("pointerup", handlePointerUp);
      window.removeEventListener("pointercancel", handlePointerUp);
    };
  }, [isDraggingSidebar]);

  // Drag handler for Editor / Preview split ratio (60fps DOM update via rAF)
  useEffect(() => {
    if (!isDraggingEditor) return;
    liveEditorRatioRef.current = editorRatio;
    const prevCursor = document.body.style.cursor;
    const prevUserSelect = document.body.style.userSelect;
    document.body.style.cursor = "col-resize";
    document.body.style.userSelect = "none";

    const handlePointerMove = (e: PointerEvent) => {
      if (!mainWorkspaceRef.current) return;
      const rect = mainWorkspaceRef.current.getBoundingClientRect();
      const currentX = e.clientX - rect.left;
      const totalWidth = rect.width;
      if (totalWidth <= 0) return;
      const ratio = Math.round(Math.max(25, Math.min(75, (currentX / totalWidth) * 100)));
      liveEditorRatioRef.current = ratio;
      if (dragRafIdRef.current !== null) cancelAnimationFrame(dragRafIdRef.current);
      dragRafIdRef.current = requestAnimationFrame(() => {
        if (editorColumnRef.current) {
          editorColumnRef.current.style.flex = `${liveEditorRatioRef.current} 1 0%`;
        }
        if (previewColumnRef.current) {
          previewColumnRef.current.style.flex = `${100 - liveEditorRatioRef.current} 1 0%`;
        }
        dragRafIdRef.current = null;
      });
    };
    const handlePointerUp = () => {
      if (dragRafIdRef.current !== null) {
        cancelAnimationFrame(dragRafIdRef.current);
        dragRafIdRef.current = null;
      }
      setEditorRatio(liveEditorRatioRef.current);
      setIsDraggingEditor(false);
    };

    window.addEventListener("pointermove", handlePointerMove);
    window.addEventListener("pointerup", handlePointerUp);
    window.addEventListener("pointercancel", handlePointerUp);
    return () => {
      document.body.style.cursor = prevCursor;
      document.body.style.userSelect = prevUserSelect;
      if (dragRafIdRef.current !== null) {
        cancelAnimationFrame(dragRafIdRef.current);
        dragRafIdRef.current = null;
      }
      window.removeEventListener("pointermove", handlePointerMove);
      window.removeEventListener("pointerup", handlePointerUp);
      window.removeEventListener("pointercancel", handlePointerUp);
    };
  }, [isDraggingEditor]);

  // Drag handler for Assistant Drawer Width (60fps DOM update via rAF)
  useEffect(() => {
    if (!isDraggingAssistant) return;
    liveAssistantWidthRef.current = assistantWidth;
    const prevCursor = document.body.style.cursor;
    const prevUserSelect = document.body.style.userSelect;
    document.body.style.cursor = "col-resize";
    document.body.style.userSelect = "none";
    if (assistantDrawerRef.current) {
      assistantDrawerRef.current.style.pointerEvents = "none";
    }

    const handlePointerMove = (e: PointerEvent) => {
      const containerRect =
        panesCanvasRef.current?.getBoundingClientRect() ??
        workspaceContainerRef.current?.getBoundingClientRect();
      const hasMeasuredContainer = Boolean(containerRect && containerRect.width > 0);
      const containerWidth = hasMeasuredContainer ? containerRect!.width : window.innerWidth;
      const rightEdge = hasMeasuredContainer ? containerRect!.right : window.innerWidth;
      const currentX = rightEdge - e.clientX;
      const maxWidth = Math.min(640, Math.floor(containerWidth * 0.48));
      const newWidth = Math.max(320, Math.min(maxWidth, currentX));
      liveAssistantWidthRef.current = newWidth;
      if (dragRafIdRef.current !== null) cancelAnimationFrame(dragRafIdRef.current);
      dragRafIdRef.current = requestAnimationFrame(() => {
        if (assistantDrawerRef.current) {
          assistantDrawerRef.current.style.width = `${liveAssistantWidthRef.current}px`;
        }
        dragRafIdRef.current = null;
      });
    };
    const handlePointerUp = () => {
      if (dragRafIdRef.current !== null) {
        cancelAnimationFrame(dragRafIdRef.current);
        dragRafIdRef.current = null;
      }
      setAssistantWidth(liveAssistantWidthRef.current);
      setIsDraggingAssistant(false);
    };

    window.addEventListener("pointermove", handlePointerMove);
    window.addEventListener("pointerup", handlePointerUp);
    window.addEventListener("pointercancel", handlePointerUp);
    return () => {
      document.body.style.cursor = prevCursor;
      document.body.style.userSelect = prevUserSelect;
      if (assistantDrawerRef.current) {
        assistantDrawerRef.current.style.pointerEvents = "";
      }
      if (dragRafIdRef.current !== null) {
        cancelAnimationFrame(dragRafIdRef.current);
        dragRafIdRef.current = null;
      }
      window.removeEventListener("pointermove", handlePointerMove);
      window.removeEventListener("pointerup", handlePointerUp);
      window.removeEventListener("pointercancel", handlePointerUp);
    };
  }, [isDraggingAssistant]);

  // Save handler with OCC version tracking and multi-file flush
  const handleSave = useCallback(async () => {
    const state = useWritingStore.getState();
    const currentDraftId = state.activeDraftId ?? activeDraftId;
    const currentDraft = state.draft ?? draft;
    if (!currentDraftId || !currentDraft) return;

    try {
      setSaving(true);

      // Snapshot which dirty paths (and their exact content strings!) are being saved
      const flushedSnapshot: Record<string, string> = {};

      const currentMain = state.fileContents["main.tex"] ?? state.editorContent;
      const currentBib = state.fileContents["references.bib"] ?? state.editorBibContent;
      const currentTitle = state.editorTitle ?? currentDraft.title;

      const isMainDirty =
        Boolean(state.dirtyFiles["main.tex"]) ||
        currentMain !== currentDraft.content;
      const isBibDirty =
        Boolean(state.dirtyFiles["references.bib"]) ||
        currentBib !== (currentDraft.bib_content ?? "");
      const isTitleDirty = currentTitle !== currentDraft.title;
      const isRootDirty = isMainDirty || isBibDirty || isTitleDirty;

      if (isMainDirty) {
        flushedSnapshot["main.tex"] = currentMain;
      }
      if (isBibDirty) {
        flushedSnapshot["references.bib"] = currentBib;
      }

      for (const [filePath, isFileDirty] of Object.entries(state.dirtyFiles)) {
        if (
          isFileDirty &&
          filePath !== "main.tex" &&
          filePath !== "references.bib"
        ) {
          flushedSnapshot[filePath] = state.fileContents[filePath] ?? "";
        }
      }

      let updated: Draft | null = null;
      if (isRootDirty) {
        try {
          updated = await draftsApi.updateDraft(currentDraftId, {
            title: currentTitle,
            content: flushedSnapshot["main.tex"] ?? currentMain,
            bib_content: flushedSnapshot["references.bib"] ?? currentBib,
            format: currentDraft.format,
            version: currentDraft.version,
          });
        } catch (rootErr) {
          const errStatus = (rootErr as { status?: number })?.status;
          const errMsg = rootErr instanceof Error ? rootErr.message : String(rootErr);
          const isVersionConflict =
            errStatus === 409 ||
            errStatus === 412 ||
            /version conflict/i.test(errMsg);
          if (isVersionConflict && typeof draftsApi.getDraft === "function") {
            const freshDraft = await draftsApi.getDraft(currentDraftId);
            if (freshDraft && typeof freshDraft.version === "number") {
              useWritingStore.getState().syncDraftVersion(freshDraft.version);
              updated = await draftsApi.updateDraft(currentDraftId, {
                title: currentTitle,
                content: flushedSnapshot["main.tex"] ?? currentMain,
                bib_content: flushedSnapshot["references.bib"] ?? currentBib,
                format: currentDraft.format,
                version: freshDraft.version,
              });
            } else {
              throw rootErr;
            }
          } else {
            throw rootErr;
          }
        }
      }

      // Save any other dirty workspace files
      let latestSubfileVersion: number | undefined = undefined;
      for (const [filePath, contentToSave] of Object.entries(flushedSnapshot)) {
        if (
          filePath !== "main.tex" &&
          filePath !== "references.bib" &&
          draftsApi.saveWorkspaceFileContent
        ) {
          const fileRes = await draftsApi.saveWorkspaceFileContent(
            currentDraftId,
            filePath,
            contentToSave
          );
          const maybeVer = (fileRes as unknown as { version?: number })?.version;
          if (typeof maybeVer === "number") {
            latestSubfileVersion =
              latestSubfileVersion !== undefined
                ? Math.max(latestSubfileVersion, maybeVer)
                : maybeVer;
          }
        }
      }

      // Only call markSaved(updated) AFTER BOTH updateDraft AND all saveWorkspaceFileContent calls settle!
      if (updated) {
        markSaved(
          latestSubfileVersion !== undefined && latestSubfileVersion > updated.version
            ? { ...updated, version: latestSubfileVersion }
            : updated
        );
      } else if (latestSubfileVersion !== undefined) {
        useWritingStore.getState().syncDraftVersion(latestSubfileVersion);
      }

      // When updating dirtyFiles at completion, only clear a path p if
      // state.fileContents[p] === flushedSnapshot[p] (or editorContent/editorBibContent for root)
      // and recompute isDirty = Object.values(nextDirty).some(Boolean)
      useWritingStore.setState((s) => {
        const nextDirty = { ...s.dirtyFiles };
        for (const [p, flushedContent] of Object.entries(flushedSnapshot)) {
          let currentContent: string;
          if (p === "main.tex") {
            currentContent = s.fileContents["main.tex"] ?? s.editorContent;
          } else if (p === "references.bib") {
            currentContent = s.fileContents["references.bib"] ?? s.editorBibContent;
          } else {
            currentContent = s.fileContents[p] ?? "";
          }

          if (currentContent === flushedContent) {
            delete nextDirty[p];
          }
        }

        const isAnyDirty = Object.values(nextDirty).some(Boolean);
        return {
          dirtyFiles: nextDirty,
          isDirty: isAnyDirty,
          isSaving: false,
        };
      });
    } catch (err) {
      console.error("Save draft failed:", err);
      lastFailedSaveSignatureRef.current = `${currentDraftId}:${currentDraft.version}:${editorTitle}:${editorContent.length}:${editorBibContent.length}`;
    } finally {
      setSaving(false);
    }
  }, [
    activeDraftId,
    activeThreadId,
    setActiveThreadId,
    draft,
    editorTitle,
    editorContent,
    editorBibContent,
    fileContents,
    dirtyFiles,
    isDirty,
    markSaved,
    setSaving,
  ]);

  // Debounced auto-save (2000ms) when draft is modified
  const lastFailedSaveSignatureRef = useRef<string | null>(null);
  useEffect(() => {
    if (!isDirty || isSaving || !activeDraftId || !draft) return;
    const currentSignature = `${activeDraftId}:${draft.version}:${editorTitle}:${editorContent.length}:${editorBibContent.length}`;
    if (lastFailedSaveSignatureRef.current === currentSignature) return;

    const timer = setTimeout(() => {
      handleSave();
    }, 2000);

    return () => clearTimeout(timer);
  }, [isDirty, isSaving, activeDraftId, draft, editorTitle, editorContent, editorBibContent, handleSave]);

  // Clear cache and compile clean
  const handleClearCacheRecompile = useCallback(async () => {
    if (!activeDraftId) return;
    try {
      if (isDirty) {
        await handleSave();
      }
      setCompiling(true);
      const result = await draftsApi.recompileClearCache(activeDraftId);
      setCompileResult(result);

      if (result.success) {
        const blob = await draftsApi.getPreviewPdfBlob(activeDraftId);
        const url = URL.createObjectURL(blob);
        setPreviewPdfBlobUrl(url);
        if (typeof window !== "undefined" && window.innerWidth < 768) {
          setMobileActiveTab("preview");
        }
      }
    } catch (err) {
      const message = err instanceof Error ? err.message : "Compile request failed.";
      setCompileResult({
        draft_id: activeDraftId,
        success: false,
        errors: [{ line: 0, column: 0, rule: "request", message }],
        logs: message,
        retries_attempted: 0,
      });
    } finally {
      setCompiling(false);
    }
  }, [
    activeDraftId,
    isDirty,
    handleSave,
    setCompiling,
    setCompileResult,
    setPreviewPdfBlobUrl,
    setMobileActiveTab,
  ]);

  // Compile draft with sandbox self-healing
  const handleCompile = useCallback(async () => {
    if (!activeDraftId) return;
    try {
      // First save content if dirty
      if (isDirty) {
        await handleSave();
      }

      setCompiling(true);
      const result = await draftsApi.compileDraft(activeDraftId);
      setCompileResult(result);

      if (result.success) {
        // Fetch fresh preview blob
        const blob = await draftsApi.getPreviewPdfBlob(activeDraftId);
        const url = URL.createObjectURL(blob);
        setPreviewPdfBlobUrl(url);
        if (typeof window !== "undefined" && window.innerWidth < 768) {
          setMobileActiveTab("preview");
        }
      }
    } catch (err) {
      const message = err instanceof Error ? err.message : "Compile request failed.";
      setCompileResult({
        draft_id: activeDraftId,
        success: false,
        errors: [{ line: 0, column: 0, rule: "request", message }],
        logs: message,
        retries_attempted: 0,
      });
    } finally {
      setCompiling(false);
    }
  }, [
    activeDraftId,
    isDirty,
    handleSave,
    setCompiling,
    setCompileResult,
    setPreviewPdfBlobUrl,
    setMobileActiveTab,
  ]);

  // Auto-compile on initial mount if preview is not loaded and content is present
  const hasAutoCompiledRef = useRef<string | null>(null);
  useEffect(() => {
    if (!activeDraftId) return;

    if (!previewPdfBlobUrl && !isCompiling && hasAutoCompiledRef.current !== activeDraftId && editorContent?.trim()) {
      hasAutoCompiledRef.current = activeDraftId;
      handleCompile();
    }
  }, [
    activeDraftId,
    previewPdfBlobUrl,
    isCompiling,
    editorContent,
    handleCompile,
  ]);

  // Export Camera-Ready Academic Submission Bundle (.zip)
  const handleExportBundle = useCallback(async () => {
    if (!activeDraftId) return;
    try {
      const blob = await draftsApi.exportBundle(activeDraftId);
      const downloadUrl = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = downloadUrl;
      link.download = `draft_${activeDraftId.replace(/-/g, "").slice(0, 8)}_bundle.zip`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(downloadUrl);
    } catch (err) {
      console.error("Export submission bundle failed:", err);
    }
  }, [activeDraftId]);

  // Keyboard shortcut Ctrl+S / ⌘S for saving
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === "s") {
        e.preventDefault();
        handleSave();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [handleSave]);

  const showCode =
    workspaceMode === "tri-pane" ||
    workspaceMode === "dual-code" ||
    workspaceMode === "dual-ai" ||
    workspaceMode === "zen-code";

  const showPdf =
    workspaceMode === "tri-pane" ||
    workspaceMode === "dual-code" ||
    workspaceMode === "zen-pdf";

  // Handler for forwarding surrounding context buffer / structured quote to AI Assistant Chat
  const handleSelectionAddToChat = useCallback(
    (
      contextBuffer: string,
      quote?: QueuedQuoteItem,
      options?: { askAi?: boolean }
    ) => {
      setIsAssistantOpen(true);
      if (quote) {
        useWritingStore.getState().addQueuedQuote(quote);
        if (options?.askAi && !useWritingStore.getState().assistantPrompt.trim()) {
          setAssistantPrompt("Please review, analyze, or explain this selected section.");
        }
      } else {
        setAssistantPrompt(contextBuffer);
      }
    },
    [setAssistantPrompt]
  );

  const closeAssistantDrawer = useCallback(() => {
    setIsAssistantOpen(false);
    if (
      mobileActiveTab === "assistant" ||
      (typeof window !== "undefined" && window.innerWidth < 768)
    ) {
      setMobileActiveTab("editor");
    }
    if (workspaceMode === "tri-pane" || workspaceMode === "dual-ai") {
      setWorkspaceMode("dual-code");
    }
  }, [mobileActiveTab, setMobileActiveTab, workspaceMode, setWorkspaceMode]);

  return (
    <div className="flex h-screen w-full overflow-hidden bg-canvas dark:bg-[#181715] text-ink dark:text-[#f3f2ef]">
      {/* 1. Left Navigation Taskbar (Optional if not wrapped in AppLayout) */}
      {!hideTaskbar && (
        <DashboardTaskbar
          sessions={sessions}
          onSelectSession={(id) => navigate(`/reading/${id}`)}
          onNewSession={() => navigate("/dashboard")}
        />
      )}

      {/* 2. Main Writing Area */}
      <div
        ref={workspaceContainerRef}
        className="flex-1 flex flex-col h-screen overflow-hidden relative min-w-0"
      >
        {/* Header Bar with Controls */}
        <WritingHeaderBar
          onSave={handleSave}
          onCompile={handleCompile}
          onExportBundle={handleExportBundle}
          isAssistantOpen={isAssistantOpen}
          onToggleAssistant={() => {
            if (isAssistantOpen) {
              closeAssistantDrawer();
            } else {
              setIsAssistantOpen(true);
              if (typeof window !== "undefined" && window.innerWidth < 768) {
                setMobileActiveTab("assistant");
              }
            }
          }}
        />

        {/* Workspace Adaptive Grid / Flex */}
        <div
          ref={panesCanvasRef}
          data-testid="writing-panes-canvas"
          className="flex-1 flex overflow-hidden relative min-w-0 bg-[#ebe6dd] dark:bg-[#0c0b0a] md:p-1.5"
        >
          {/* Collapsible Overleaf-style Sidebar (File Tree & Outline) */}
          {isFileTreeOpen && (
            <>
              {/* Mobile backdrop */}
              <div
                data-testid="mobile-sidebar-backdrop"
                onClick={toggleFileTree}
                className="md:hidden fixed inset-0 bg-black/50 backdrop-blur-2xs z-40 transition-opacity animate-in fade-in"
              />

              {/* Unified Sidebar Container: Drawer on mobile, framed resizable card on desktop */}
              <div
                ref={sidebarContainerRef}
                data-testid="sidebar-container"
                style={{ width: `${sidebarWidth}px` }}
                className="fixed inset-y-0 left-0 z-50 w-72 max-w-[85vw] h-full shadow-2xl md:relative md:inset-auto md:z-auto md:shadow-none md:h-full shrink-0 overflow-hidden bg-[#fbf9f5] dark:bg-[#161513] border-r border-[#e5dfd4] dark:border-[#2a2824] md:rounded-xl md:border md:border-[#dfd9ce] md:dark:border-[#2a2824] flex flex-col animate-in slide-in-from-left duration-200 md:animate-none"
              >
                {/* Mobile Drawer Header with Close Button */}
                <div className="md:hidden h-11 px-3 border-b border-[#e5dfd4] dark:border-[#2a2824] flex items-center justify-between bg-[#f4eee5] dark:bg-[#1e1c19] text-xs font-semibold shrink-0">
                  <span className="font-serif">Files & Paper Outline</span>
                  <button
                    type="button"
                    data-testid="close-mobile-sidebar-btn"
                    onClick={toggleFileTree}
                    className="p-1 rounded hover:bg-black/5 dark:hover:bg-white/5 text-muted hover:text-ink cursor-pointer"
                    title="Collapse file tree"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>

                {/* Sidebar Content */}
                <div className="flex-1 overflow-hidden">
                  <WritingSidebar
                    onSelectOutlineItem={(line) => {
                      setTargetScrollLine(line);
                      if (typeof window !== "undefined" && window.innerWidth < 768) {
                        setMobileActiveTab("editor");
                        toggleFileTree();
                      }
                    }}
                    onUploadAsset={(targetDir) => {
                      if (typeof window !== "undefined" && window.innerWidth < 768) {
                        toggleFileTree();
                      }
                      openAssetModal(targetDir);
                    }}
                    onAddToChat={(path, isDir) => {
                      setPendingMention({ path, isDir, nonce: Date.now() });
                      setIsAssistantOpen(true);
                      if (typeof window !== "undefined" && window.innerWidth < 768) {
                        setMobileActiveTab("assistant");
                      }
                    }}
                  />
                </div>
              </div>

              {/* Draggable Resizable Splitter 1: Sidebar | Workspace (Desktop only) */}
              <div
                data-testid="sidebar-resizable-splitter"
                onPointerDown={(e) => {
                  e.preventDefault();
                  setIsDraggingSidebar(true);
                }}
                title="Drag to resize file tree"
                className={cn(
                  "hidden md:flex w-2 shrink-0 bg-transparent hover:bg-coral-500/15 cursor-col-resize relative items-center justify-center select-none touch-none group transition-colors z-10",
                  isDraggingSidebar && "bg-coral-500/15"
                )}
              >
                <div
                  className={cn(
                    "w-[3px] h-8 group-hover:h-12 rounded-full bg-[#d3cbc0] dark:bg-[#383530] group-hover:bg-coral-500 transition-all",
                    isDraggingSidebar && "h-12 bg-coral-500"
                  )}
                />
              </div>
            </>
          )}

          {/* Main Work Columns (Editor | Preview) */}
          <div
            ref={mainWorkspaceRef}
            className="flex-1 flex overflow-hidden relative min-w-0 h-full w-full"
          >
            {/* Column 1: Code & Text Editor */}
            {showCode && (
              <div
                ref={editorColumnRef}
                data-testid="editor-pane-card"
                style={showPdf ? { flex: `${editorRatio} 1 0%` } : undefined}
                className={cn(
                  "flex-col relative min-w-0 h-full md:rounded-xl md:border md:border-[#dfd9ce] md:dark:border-[#2a2824] bg-[#fbf9f5] dark:bg-[#161513] overflow-hidden",
                  mobileActiveTab === "editor" ? "flex w-full" : "hidden md:flex",
                  !showPdf && "flex-1"
                )}
              >
                <WritingEditorPane
                  scrollToLine={targetScrollLine}
                  onSave={handleSave}
                  onSelectionAddToChat={(buffer, quote, options) => {
                    handleSelectionAddToChat(buffer, quote, options);
                    if (typeof window !== "undefined" && window.innerWidth < 768) {
                      setMobileActiveTab("assistant");
                    }
                  }}
                />
              </div>
            )}

            {/* Draggable Resizable Splitter 2: Editor | Preview (Desktop only) */}
            {showCode && showPdf && (
              <div
                data-testid="editor-preview-splitter"
                onPointerDown={(e) => {
                  e.preventDefault();
                  setIsDraggingEditor(true);
                }}
                title="Drag to resize editor and preview split"
                className={cn(
                  "hidden md:flex w-2 shrink-0 bg-transparent hover:bg-coral-500/15 cursor-col-resize relative items-center justify-center select-none touch-none group transition-colors z-10",
                  isDraggingEditor && "bg-coral-500/15"
                )}
              >
                <div
                  className={cn(
                    "w-[3px] h-8 group-hover:h-12 rounded-full bg-[#d3cbc0] dark:bg-[#383530] group-hover:bg-coral-500 transition-all",
                    isDraggingEditor && "h-12 bg-coral-500"
                  )}
                />
              </div>
            )}

            {/* Column 2: Live Compiled PDF Preview */}
            {showPdf && (
              <div
                ref={previewColumnRef}
                data-testid="preview-pane-card"
                style={showCode ? { flex: `${100 - editorRatio} 1 0%` } : undefined}
                className={cn(
                  "flex-col relative min-w-0 h-full md:rounded-xl md:border md:border-[#dfd9ce] md:dark:border-[#2a2824] bg-[#fbf9f5] dark:bg-[#161513] overflow-hidden",
                  mobileActiveTab === "preview" ? "flex w-full" : "hidden md:flex",
                  !showCode && "flex-1"
                )}
              >
                <WritingPreviewPane
                  onRecompile={handleCompile}
                  onRecompileClearCache={handleClearCacheRecompile}
                  onNavigateToLine={(line) => setTargetScrollLine(line)}
                  showDoAnything={false}
                />
              </div>
            )}
          </div>

          {/* Socratic Assistant: docked inline framed card on desktop (md+), slide-over drawer on mobile */}
          {isAssistantOpen && (
            <>
              <div
                data-testid="writing-assistant-backdrop"
                onClick={closeAssistantDrawer}
                className="fixed inset-0 bg-black/20 z-40 md:hidden backdrop-blur-2xs transition-opacity animate-in fade-in"
              />
              {/* Draggable Resizable Splitter 3: Workspace | AI Assistant (Desktop only) */}
              <div
                data-testid="assistant-resize-handle"
                onPointerDown={(e) => {
                  e.preventDefault();
                  setIsDraggingAssistant(true);
                }}
                className={cn(
                  "hidden md:flex w-2 shrink-0 bg-transparent hover:bg-coral-500/15 cursor-col-resize relative items-center justify-center select-none touch-none group transition-colors z-10",
                  isDraggingAssistant && "bg-coral-500/15"
                )}
                title="Drag to resize AI Assistant"
              >
                <div
                  className={cn(
                    "w-[3px] h-8 group-hover:h-12 rounded-full bg-[#d3cbc0] dark:bg-[#383530] group-hover:bg-coral-500 transition-all",
                    isDraggingAssistant && "h-12 bg-coral-500"
                  )}
                />
              </div>
              <div
                ref={assistantDrawerRef}
                data-testid="writing-assistant-drawer"
                style={{ width: `${assistantWidth}px` }}
                className="fixed inset-y-0 right-0 max-w-[95vw] shadow-2xl z-40 md:relative md:inset-auto md:z-auto md:shadow-none md:h-full md:max-w-[48%] shrink-0 md:rounded-xl md:border md:border-[#dfd9ce] md:dark:border-[#2a2824] bg-[#fbf9f5] dark:bg-[#161513] border-l border-[#ece8df] dark:border-[#2a2824] overflow-hidden flex flex-col animate-in slide-in-from-right duration-200 md:animate-none"
              >
                <WritingAssistantPane
                  key={activeDraftId ?? "draft"}
                  threadId={activeThreadId}
                  pendingExternalMention={pendingMention}
                  onSelectThread={handleSelectThread}
                  onOpenWorkspaceFile={(filePath, line) => {
                    openWorkspaceFile(filePath, line);
                  }}
                  onWorkspaceSync={(sync) => {
                    if (activeDraftId) {
                      applyWorkspaceSync(activeDraftId, sync);
                    }
                  }}
                  onClose={closeAssistantDrawer}
                />
              </div>
            </>
          )}
        </div>
      </div>

      {/* Academic Asset Management Modal (.png, .pdf, .bib, .cls, .sty) */}
      <DraftAssetManagementModal />
    </div>
  );
}
