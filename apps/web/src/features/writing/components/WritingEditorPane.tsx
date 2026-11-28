import { useState, useRef, useMemo, useEffect } from "react";
import {
  AlertTriangle,
  Wand2,
  Copy,
  Check,
  FileCode,
  Bold,
  Italic,
  Table as TableIcon,
  List as ListIcon,
  ListOrdered,
  Heading,
  BookMarked,
  X,
  PanelLeftOpen,
  FileText,
  Image as ImageIcon,
  Loader2,
} from "lucide-react";
import { useShallow } from "zustand/react/shallow";
import { draftsApi } from "../api/draftsApi";
import { useWritingStore } from "../stores/useWritingStore";
import { buildSelectionContextBuffer } from "../lib/contextBuffer";
import {
  buildCiteKeyFromPaper,
  buildBibtexEntryFromPaper,
  upsertBibtexEntry,
  insertCitationCommandIntoTex,
} from "../lib/bibtexUtils";
import {
  CitationPickerPopover,
  type CitationPickerPaper,
} from "./CitationPickerPopover";
import { WritingSelectionPopover } from "./WritingSelectionPopover";
import {
  formatWritingQuoteSourceLabel,
  type QueuedQuoteItem,
} from "@/components/shared/chat";
import { cn } from "@/lib/utils";

interface WritingEditorPaneProps {
  onSelectionAddToChat?: (
    contextBuffer: string,
    quote?: QueuedQuoteItem,
    options?: { askAi?: boolean }
  ) => void;
  scrollToLine?: number | null;
  onSave?: () => Promise<void> | void;
}

function getFileIcon(filename: string) {
  const ext = filename.split(".").pop()?.toLowerCase() || "";
  if (filename.startsWith(".") && !filename.includes("/", 1)) {
    return <FileCode className="w-3.5 h-3.5 text-amber-500 shrink-0" />;
  }
  if (["png", "jpg", "jpeg", "webp", "eps", "pdf"].includes(ext)) {
    return <ImageIcon className="w-3.5 h-3.5 text-sky-500 shrink-0" />;
  }
  if (ext === "bib") {
    return <BookMarked className="w-3.5 h-3.5 text-emerald-500 shrink-0" />;
  }
  if (ext === "tex") {
    return <FileCode className="w-3.5 h-3.5 text-coral-600 shrink-0" />;
  }
  if (ext === "sty" || ext === "cls") {
    return <FileCode className="w-3.5 h-3.5 text-purple-500 shrink-0" />;
  }
  if (ext === "md" || ext === "txt") {
    return <FileText className="w-3.5 h-3.5 text-blue-500 shrink-0" />;
  }
  return <FileCode className="w-3.5 h-3.5 text-zinc-500 shrink-0" />;
}

export function WritingEditorPane({
  onSelectionAddToChat,
  scrollToLine,
  onSave,
}: WritingEditorPaneProps) {
  const {
    activeDraftId,
    editorContent,
    editorBibContent,
    fileContents,
    setWorkspaceFileContent,
    activeFile,
    setActiveFile,
    openFiles,
    closeWorkspaceTab,
    dirtyFiles,
    diskModifiedFiles,
    reloadWorkspaceFileFromDisk,
    keepLocalWorkspaceFile,
    pendingScrollTarget,
    clearPendingScrollTarget,
    isFileTreeOpen,
    toggleFileTree,
    lastCompileResult,
    storeSelectionRange,
    setSelectionRange: setStoreSelectionRange,
  } = useWritingStore(
    useShallow((s) => ({
      activeDraftId: s.activeDraftId,
      editorContent: s.editorContent,
      editorBibContent: s.editorBibContent,
      fileContents: s.fileContents,
      setWorkspaceFileContent: s.setWorkspaceFileContent,
      activeFile: s.activeFile,
      setActiveFile: s.setActiveFile,
      openFiles: s.openFiles,
      closeWorkspaceTab: s.closeWorkspaceTab,
      dirtyFiles: s.dirtyFiles,
      diskModifiedFiles: s.diskModifiedFiles,
      reloadWorkspaceFileFromDisk: s.reloadWorkspaceFileFromDisk,
      keepLocalWorkspaceFile: s.keepLocalWorkspaceFile,
      pendingScrollTarget: s.pendingScrollTarget,
      clearPendingScrollTarget: s.clearPendingScrollTarget,
      isFileTreeOpen: s.isFileTreeOpen,
      toggleFileTree: s.toggleFileTree,
      lastCompileResult: s.lastCompileResult,
      storeSelectionRange: s.selectionRange,
      setSelectionRange: s.setSelectionRange,
    }))
  );

  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const editorBodyRef = useRef<HTMLDivElement>(null);
  const citeButtonRef = useRef<HTMLButtonElement>(null);
  const [isCitePickerOpen, setIsCitePickerOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const [isCopiedCompileLog, setIsCopiedCompileLog] = useState(false);
  const [selectedText, setSelectedText] = useState("");
  const [selectionRange, setSelectionRange] = useState<{
    start: number;
    end: number;
  } | null>(null);
  const [popoverPos, setPopoverPos] = useState<{
    top: number;
    left: number;
  } | null>(null);

  const isImage = /\.(png|jpg|jpeg|webp|gif|svg)$/i.test(activeFile);
  const isBinaryNonImage =
    !isImage &&
    /\.(pdf|eps|zip|tar|gz|bin|exe|dll|so|dylib|pb|onnx|pt|pth|pkl|h5|npy|npz)$/i.test(
      activeFile
    );

  const [imageBlobUrl, setImageBlobUrl] = useState<string | null>(null);
  const [imageLoading, setImageLoading] = useState(false);
  const [imageError, setImageError] = useState<string | null>(null);

  useEffect(() => {
    if (!isImage || !activeDraftId) {
      setImageBlobUrl(null);
      setImageLoading(false);
      setImageError(null);
      return;
    }

    let isMounted = true;
    let localUrl: string | null = null;
    setImageLoading(true);
    setImageError(null);

    draftsApi
      .getWorkspaceRawBlob(activeDraftId, activeFile)
      .then((blob) => {
        if (!isMounted) return;
        localUrl = URL.createObjectURL(blob);
        setImageBlobUrl(localUrl);
        setImageLoading(false);
      })
      .catch((err) => {
        if (!isMounted) return;
        console.error("Failed to load image blob:", err);
        setImageError("Failed to load image preview.");
        setImageLoading(false);
      });

    return () => {
      isMounted = false;
      if (localUrl) {
        URL.revokeObjectURL(localUrl);
      }
    };
  }, [activeDraftId, activeFile, isImage]);

  const currentContent =
    fileContents[activeFile] ??
    (activeFile === "main.tex"
      ? editorContent
      : activeFile === "references.bib"
      ? editorBibContent
      : "");

  const lineCount = useMemo(() => {
    return currentContent.split("\n").length;
  }, [currentContent]);

  const jumpToLine = (targetLine: number) => {
    if (!textareaRef.current) return;
    const lines = currentContent.split("\n");
    let charIndex = 0;
    for (let i = 0; i < Math.min(targetLine - 1, lines.length); i++) {
      charIndex += lines[i].length + 1;
    }
    textareaRef.current.focus();
    textareaRef.current.setSelectionRange(
      charIndex,
      charIndex + (lines[targetLine - 1]?.length || 0)
    );
    const lineHeightPx = 20;
    textareaRef.current.scrollTop = Math.max(0, (targetLine - 4) * lineHeightPx);
  };

  // Jump to specific line when requested by pendingScrollTarget
  useEffect(() => {
    const isContentLoaded =
      fileContents[activeFile] !== undefined ||
      activeFile === "main.tex" ||
      activeFile === "references.bib";
    if (
      pendingScrollTarget &&
      pendingScrollTarget.path === activeFile &&
      isContentLoaded
    ) {
      jumpToLine(pendingScrollTarget.line);
      clearPendingScrollTarget();
    }
  }, [pendingScrollTarget, activeFile, fileContents, currentContent, clearPendingScrollTarget]);

  // Jump to specific line when requested by Outline or SyncTeX inverse
  useEffect(() => {
    if (scrollToLine) {
      jumpToLine(scrollToLine);
    }
  }, [scrollToLine, currentContent]);

  // Handle Tab key and Ctrl/Cmd+S in textarea
  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
      e.preventDefault();
      onSave?.();
      return;
    }
    if (e.key === "Tab") {
      e.preventDefault();
      const target = e.currentTarget;
      const start = target.selectionStart;
      const end = target.selectionEnd;

      const newContent =
        currentContent.substring(0, start) + "  " + currentContent.substring(end);
      setWorkspaceFileContent(activeFile, newContent);

      setTimeout(() => {
        target.selectionStart = target.selectionEnd = start + 2;
        setStoreSelectionRange({ start: start + 2, end: start + 2 });
      }, 0);
    }
  };

  const handleSelect = () => {
    if (!textareaRef.current) return;
    const start = textareaRef.current.selectionStart;
    const end = textareaRef.current.selectionEnd;
    setStoreSelectionRange({ start, end });
    if (start !== end && end - start >= 2) {
      setSelectedText(currentContent.substring(start, end).trim());
      setSelectionRange({ start, end });
    } else {
      setSelectedText("");
      setSelectionRange(null);
      setPopoverPos(null);
    }
  };

  const handleTextareaMouseUp = (e: React.MouseEvent<HTMLTextAreaElement>) => {
    handleSelect();
    if (!editorBodyRef.current) return;
    const bodyRect = editorBodyRef.current.getBoundingClientRect();
    const relX = Math.max(
      120,
      Math.min(bodyRect.width - 120, e.clientX - bodyRect.left)
    );
    const relY = Math.max(40, e.clientY - bodyRect.top);
    setPopoverPos({ top: relY, left: relX });
  };

  const handleTextareaKeyUp = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    handleSelect();
    if (
      e.shiftKey &&
      (e.key === "ArrowLeft" ||
        e.key === "ArrowRight" ||
        e.key === "ArrowUp" ||
        e.key === "ArrowDown")
    ) {
      if (!editorBodyRef.current) return;
      const bodyRect = editorBodyRef.current.getBoundingClientRect();
      setPopoverPos({ top: 80, left: bodyRect.width / 2 });
    }
  };

  const handleCopy = () => {
    navigator.clipboard.writeText(currentContent);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  // Helper for inserting formatting snippets around cursor or selection
  const handleInsertFormat = (
    prefix: string,
    suffix: string = "",
    placeholder: string = "văn bản"
  ) => {
    if (!textareaRef.current) return;
    const start = textareaRef.current.selectionStart;
    const end = textareaRef.current.selectionEnd;
    const selected = currentContent.substring(start, end);
    const replacement = `${prefix}${selected || placeholder}${suffix}`;
    const newContent =
      currentContent.substring(0, start) + replacement + currentContent.substring(end);
    setWorkspaceFileContent(activeFile, newContent);

    setTimeout(() => {
      if (textareaRef.current) {
        textareaRef.current.focus();
        textareaRef.current.selectionStart = start + prefix.length;
        textareaRef.current.selectionEnd =
          start + prefix.length + (selected ? selected.length : placeholder.length);
      }
    }, 10);
  };

  const handleInsertCitationFromPaper = (paper: CitationPickerPaper) => {
    const citeKey = buildCiteKeyFromPaper(paper);
    const bibEntry = buildBibtexEntryFromPaper(paper, citeKey);

    const latestState = useWritingStore.getState();
    const currentBib =
      latestState.fileContents["references.bib"] ??
      latestState.editorBibContent ??
      "";
    const { bibContent: nextBib, inserted } = upsertBibtexEntry(
      currentBib,
      citeKey,
      bibEntry
    );
    if (inserted) {
      setWorkspaceFileContent("references.bib", nextBib);
    }

    const activeRange = textareaRef.current
      ? {
          start: textareaRef.current.selectionStart,
          end: textareaRef.current.selectionEnd,
        }
      : storeSelectionRange;

    const { texContent, nextCursor } = insertCitationCommandIntoTex(
      currentContent,
      citeKey,
      activeRange
    );
    setWorkspaceFileContent(activeFile, texContent);
    setStoreSelectionRange({ start: nextCursor, end: nextCursor });
    setIsCitePickerOpen(false);

    setTimeout(() => {
      if (textareaRef.current) {
        textareaRef.current.focus();
        textareaRef.current.setSelectionRange(nextCursor, nextCursor);
      }
    }, 0);
  };

  useEffect(() => {
    setIsCitePickerOpen(false);
  }, [activeFile]);

  const handleAddToChatClick = (askAi = false) => {
    if (!onSelectionAddToChat) return;

    let start = selectionRange?.start ?? -1;
    let end = selectionRange?.end ?? -1;
    if (start === -1 || start === end) {
      start = currentContent.indexOf(selectedText);
      end = start !== -1 ? start + selectedText.length : 0;
    }

    const lineStart =
      start >= 0 ? currentContent.slice(0, start).split("\n").length : 1;
    const rawEndSlice =
      end > start
        ? currentContent.slice(0, end)
        : currentContent.slice(0, Math.max(0, start));
    let lineEnd = rawEndSlice.split("\n").length;
    if (end > start && currentContent[end - 1] === "\n" && lineEnd > lineStart) {
      lineEnd -= 1;
    }
    lineEnd = Math.max(lineStart, lineEnd);

    const quoteItem: QueuedQuoteItem = {
      id: `wq-${Date.now()}-${activeFile}-${lineStart}-${lineEnd}`,
      text: selectedText,
      sourceLabel: formatWritingQuoteSourceLabel(activeFile, lineStart, lineEnd),
      filePath: activeFile,
      lineStart,
      lineEnd,
    };

    let contextBuffer =
      start !== -1
        ? buildSelectionContextBuffer(currentContent, start, end)
        : `<target_selection>\n${selectedText}\n</target_selection>`;

    if (askAi) {
      contextBuffer = `${contextBuffer}\n\nPlease review, analyze, or explain this selected section.`;
    }

    onSelectionAddToChat(contextBuffer, quoteItem, { askAi });
  };

  const errors = lastCompileResult?.errors || [];

  return (
    <div className="flex-1 flex flex-col h-full bg-[#ffffff] dark:bg-[#1a1917] border-r border-[#e8e4dc] dark:border-[#2e2b26] overflow-hidden relative">
      {/* 1. File Tabs Strip & Copy */}
      <div className="h-9 px-2 sm:px-3 border-b border-[#ece8df] dark:border-[#2a2824] bg-[#f7f5f0] dark:bg-[#1e1c19] flex items-center justify-between text-xs select-none shrink-0 overflow-x-auto">
        <div className="flex items-center gap-1 min-w-0">
          {!isFileTreeOpen && (
            <button
              type="button"
              data-testid="unhide-sidebar-btn"
              onClick={toggleFileTree}
              className="p-1 mr-1 rounded hover:bg-[#eae4d9] dark:hover:bg-[#282622] text-[#c15f3e] transition-colors cursor-pointer shrink-0"
              title="Hiện danh sách tệp"
            >
              <PanelLeftOpen className="w-4 h-4" />
            </button>
          )}

          {openFiles.map((file) => {
            const isActive = activeFile === file;
            const isMain = file === "main.tex";
            const isBib = file === "references.bib";
            const safePath = file.replace(/[/.]/g, "-");
            const isDirty = Boolean(dirtyFiles[file]);
            const tabTestId = isMain
              ? "editor-tab-main"
              : isBib
              ? "editor-tab-bib"
              : `editor-tab-${safePath}`;

            return (
              <div
                key={file}
                data-testid={tabTestId}
                onClick={() => setActiveFile(file)}
                className={cn(
                  "px-2.5 py-1 rounded-t-lg font-sans text-xs flex items-center gap-1.5 transition-colors cursor-pointer border-t-2 shrink-0 group",
                  isActive
                    ? isMain
                      ? "bg-white dark:bg-[#1a1917] text-coral-600 dark:text-coral-400 font-semibold border-coral-500 shadow-2xs"
                      : isBib
                      ? "bg-white dark:bg-[#1a1917] text-emerald-600 dark:text-emerald-400 font-semibold border-emerald-500 shadow-2xs"
                      : "bg-white dark:bg-[#1a1917] text-ink dark:text-zinc-100 font-semibold border-stone-500 shadow-2xs"
                    : "text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-200 border-transparent hover:bg-[#eee8dd] dark:hover:bg-[#252320]"
                )}
              >
                {isMain ? (
                  <FileCode className="w-3.5 h-3.5 text-coral-600 dark:text-coral-400 shrink-0" />
                ) : isBib ? (
                  <BookMarked className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400 shrink-0" />
                ) : (
                  getFileIcon(file)
                )}
                <span className="truncate max-w-[120px]">{file.split("/").pop()}</span>
                {isDirty && (
                  <span
                    data-testid={`tab-dirty-${safePath}`}
                    className="text-amber-500 font-bold px-0.5 text-xs shrink-0"
                    title="Chưa lưu"
                  >
                    •
                  </span>
                )}
                <button
                  type="button"
                  data-testid={`close-tab-${file}`}
                  onClick={(e) => {
                    e.stopPropagation();
                    closeWorkspaceTab(file);
                  }}
                  className="p-0.5 rounded hover:bg-rose-500/15 hover:text-rose-500 text-zinc-400 dark:text-zinc-500 transition-colors cursor-pointer ml-0.5"
                  title={`Đóng ${file}`}
                >
                  <X className="w-3 h-3" />
                </button>
              </div>
            );
          })}
        </div>

        {/* Right side: Copy */}
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleCopy}
            className="p-1 rounded hover:bg-[#ece8df] dark:hover:bg-[#282623] text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-100 transition-colors cursor-pointer"
            title="Sao chép toàn bộ code"
          >
            {copied ? (
              <Check className="w-3.5 h-3.5 text-emerald-500" />
            ) : (
              <Copy className="w-3.5 h-3.5" />
            )}
          </button>
        </div>
      </div>

      {/* Non-destructive Disk Modification Banner */}
      {Boolean(diskModifiedFiles[activeFile]) && (
        <div
          data-testid="disk-modified-banner"
          className="px-3 py-1.5 bg-amber-500/15 dark:bg-amber-950/40 border-b border-amber-500/30 text-amber-900 dark:text-amber-200 text-xs flex items-center justify-between shrink-0"
        >
          <div className="flex items-center gap-1.5 font-medium">
            <AlertTriangle className="w-3.5 h-3.5 text-amber-600 shrink-0" />
            <span>Updated on disk — Reload / Keep mine</span>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              data-testid="reload-disk-file-btn"
              onClick={() => {
                if (activeDraftId) {
                  reloadWorkspaceFileFromDisk(activeDraftId, activeFile);
                }
              }}
              className="px-2 py-0.5 bg-amber-600 hover:bg-amber-700 text-white rounded text-[11px] font-medium transition-colors cursor-pointer"
            >
              Reload
            </button>
            <button
              type="button"
              data-testid="keep-mine-file-btn"
              onClick={() => keepLocalWorkspaceFile(activeFile)}
              className="px-2 py-0.5 bg-stone-200 hover:bg-stone-300 dark:bg-stone-700 dark:hover:bg-stone-600 text-stone-800 dark:text-stone-200 rounded text-[11px] font-medium transition-colors cursor-pointer"
            >
              Keep mine
            </button>
          </div>
        </div>
      )}

      {/* 2. Overleaf-style Rich Formatting Toolbar - only on .tex files */}
      {activeFile.endsWith(".tex") && (
        <div className="relative shrink-0">
          <div className="h-8 px-3 border-b border-[#ece8df] dark:border-[#2a2824] bg-[#fbf9f5] dark:bg-[#1c1b18] flex items-center justify-between text-xs text-muted dark:text-zinc-400 select-none overflow-x-auto">
            <div className="flex items-center gap-1">
              {/* Bold */}
              <button
                type="button"
                data-testid="format-bold-btn"
                onClick={() => handleInsertFormat("\\textbf{", "}", "văn bản in đậm")}
                className="p-1 rounded hover:bg-[#eae4d9] dark:hover:bg-[#252320] text-ink dark:text-zinc-200 cursor-pointer"
                title="Định dạng in đậm \\textbf{...}"
              >
                <Bold className="w-3.5 h-3.5" />
              </button>

              {/* Italic */}
              <button
                type="button"
                onClick={() =>
                  handleInsertFormat("\\textit{", "}", "văn bản in nghiêng")
                }
                className="p-1 rounded hover:bg-[#eae4d9] dark:hover:bg-[#252320] text-ink dark:text-zinc-200 cursor-pointer"
                title="Định dạng in nghiêng \\textit{...}"
              >
                <Italic className="w-3.5 h-3.5" />
              </button>

              {/* Table */}
              <button
                type="button"
                onClick={() =>
                  handleInsertFormat(
                    "\\begin{table}[h]\n\\centering\n\\begin{tabular}{|c|c|}\n\\hline\n",
                    "\n\\hline\n\\end{tabular}\n\\caption{Tiêu đề bảng}\n\\label{tab:sample}\n\\end{table}",
                    "Cột 1 & Cột 2 \\\\"
                  )
                }
                className="p-1 rounded hover:bg-[#eae4d9] dark:hover:bg-[#252320] text-ink dark:text-zinc-200 cursor-pointer"
                title="Chèn bảng \\begin{table}"
              >
                <TableIcon className="w-3.5 h-3.5" />
              </button>

              {/* Unordered List */}
              <button
                type="button"
                onClick={() =>
                  handleInsertFormat(
                    "\\begin{itemize}\n  \\item ",
                    "\n\\end{itemize}",
                    "mục danh sách"
                  )
                }
                className="p-1 rounded hover:bg-[#eae4d9] dark:hover:bg-[#252320] text-ink dark:text-zinc-200 cursor-pointer"
                title="Chèn danh sách \\begin{itemize}"
              >
                <ListIcon className="w-3.5 h-3.5" />
              </button>

              {/* Ordered List */}
              <button
                type="button"
                onClick={() =>
                  handleInsertFormat(
                    "\\begin{enumerate}\n  \\item ",
                    "\n\\end{enumerate}",
                    "mục số thứ tự"
                  )
                }
                className="p-1 rounded hover:bg-[#eae4d9] dark:hover:bg-[#252320] text-ink dark:text-zinc-200 cursor-pointer"
                title="Chèn danh sách số \\begin{enumerate}"
              >
                <ListOrdered className="w-3.5 h-3.5" />
              </button>

              {/* Heading / Section */}
              <button
                type="button"
                onClick={() => handleInsertFormat("\\section{", "}", "Tiêu đề mục mới")}
                className="p-1 rounded hover:bg-[#eae4d9] dark:hover:bg-[#252320] text-ink dark:text-zinc-200 cursor-pointer"
                title="Chèn đề mục \\section{...}"
              >
                <Heading className="w-3.5 h-3.5" />
              </button>

              <div className="w-px h-4 bg-[#e4ded4] dark:bg-[#2e2b26] mx-1 shrink-0" />

              {/* Insert Citation */}
              <button
                ref={citeButtonRef}
                type="button"
                data-testid="insert-cite-btn"
                aria-expanded={isCitePickerOpen}
                aria-haspopup="dialog"
                onClick={() => setIsCitePickerOpen((prev) => !prev)}
                className={cn(
                  "px-2 py-0.5 rounded flex items-center gap-1 font-sans text-xs font-medium transition-colors cursor-pointer shrink-0",
                  isCitePickerOpen
                    ? "bg-coral-500/15 text-coral-700 dark:text-coral-300"
                    : "hover:bg-[#eae4d9] dark:hover:bg-[#252320] text-ink dark:text-zinc-200"
                )}
                title="Insert citation from library"
              >
                <BookMarked className="w-3.5 h-3.5 text-coral-600 dark:text-coral-400 shrink-0" />
                <span>Cite</span>
              </button>
            </div>
          </div>

          {isCitePickerOpen && (
            <CitationPickerPopover
              triggerRef={citeButtonRef}
              onSelectPaper={handleInsertCitationFromPaper}
              onClose={() => {
                setIsCitePickerOpen(false);
                textareaRef.current?.focus();
              }}
            />
          )}
        </div>
      )}

      {/* 3. Editor Body: Image Viewer / Binary Notice / Code View */}
      {isImage ? (
        <div
          data-testid="image-asset-viewer"
          className="flex-1 flex flex-col items-center justify-center p-6 bg-[#fbf9f5] dark:bg-[#1a1917] overflow-auto select-none"
        >
          <div className="mb-4 px-3 py-1 rounded-full bg-black/5 dark:bg-white/10 text-xs font-sans text-ink dark:text-zinc-200 border border-black/10 dark:border-white/10">
            {activeFile.split("/").pop()}
          </div>
          {imageLoading ? (
            <div className="flex items-center gap-2 text-xs text-muted">
              <Loader2 className="w-4 h-4 animate-spin" />
              <span>Loading image preview...</span>
            </div>
          ) : imageError ? (
            <div className="text-xs text-rose-500">{imageError}</div>
          ) : imageBlobUrl ? (
            <div className="max-w-full max-h-full flex items-center justify-center p-2 rounded-lg bg-white dark:bg-[#201e1a] border border-[#e5dfd4] dark:border-[#38342e] shadow-xs">
              <img
                src={imageBlobUrl}
                alt={activeFile}
                className="max-h-[70vh] max-w-full object-contain rounded"
              />
            </div>
          ) : null}
        </div>
      ) : isBinaryNonImage ? (
        <div
          data-testid="binary-asset-notice"
          className="flex-1 flex flex-col items-center justify-center p-6 text-center bg-[#fbf9f5] dark:bg-[#1a1917] text-muted dark:text-zinc-400 select-none"
        >
          <FileCode className="w-10 h-10 mb-3 text-zinc-400 opacity-60" />
          <div className="mb-1 font-sans text-xs font-semibold text-ink dark:text-zinc-200">
            {activeFile.split("/").pop()}
          </div>
          <p className="text-xs max-w-sm">
            This binary file cannot be edited directly in the text editor.
          </p>
        </div>
      ) : (
        <div
          ref={editorBodyRef}
          className="flex-1 flex overflow-hidden relative font-mono text-xs"
        >
          {/* Floating Context Selection Toolbar */}
          <WritingSelectionPopover
            selectedText={selectedText}
            position={popoverPos || { top: 60, left: 240 }}
            isOpen={Boolean(selectedText && selectedText.length >= 2)}
            onAddToChat={() => handleAddToChatClick(false)}
            onAskAi={() => handleAddToChatClick(true)}
          />

          {/* Line numbers gutter */}
          <div className="w-12 py-3 bg-[#f7f5f0] dark:bg-[#161513] border-r border-[#ece8df] dark:border-[#2a2824] select-none text-right pr-2 text-zinc-400 dark:text-zinc-600 overflow-hidden leading-5">
            {Array.from({ length: lineCount }).map((_, i) => {
              const lineNum = i + 1;
              const hasError = errors.some((e) => e.line === lineNum);
              return (
                <div
                  key={lineNum}
                  onClick={() => hasError && jumpToLine(lineNum)}
                  className={cn(
                    "h-5 flex items-center justify-end gap-1 cursor-default",
                    hasError &&
                      "text-rose-500 font-bold bg-rose-500/15 cursor-pointer hover:bg-rose-500/25 px-0.5 rounded-xs"
                  )}
                  title={
                    hasError
                      ? `Lỗi biên dịch tại dòng ${lineNum}. Nhấn để nhảy tới dòng này.`
                      : undefined
                  }
                  data-testid={hasError ? `gutter-error-line-${lineNum}` : undefined}
                >
                  {hasError && (
                    <span className="w-1.5 h-1.5 rounded-full bg-rose-500 inline-block animate-pulse shrink-0" />
                  )}
                  <span>{lineNum}</span>
                </div>
              );
            })}
          </div>

          {/* Textarea */}
          <textarea
            ref={textareaRef}
            data-testid="writing-editor-textarea"
            aria-label="Soạn thảo mã nguồn LaTeX"
            value={currentContent}
            onChange={(e) => setWorkspaceFileContent(activeFile, e.target.value)}
            onKeyDown={handleKeyDown}
            onKeyUp={handleTextareaKeyUp}
            onMouseUp={handleTextareaMouseUp}
            onClick={handleSelect}
            onSelect={handleSelect}
            spellCheck={false}
            className="flex-1 p-3 bg-transparent text-ink dark:text-zinc-200 outline-none resize-none leading-5 overflow-auto font-mono text-xs selection:bg-coral-500/20"
          />
        </div>
      )}

      {/* Compile Diagnostics / Errors Panel */}
      {errors.length > 0 && (
        <div className="max-h-44 border-t border-rose-500/30 bg-rose-500/5 p-3 overflow-y-auto text-xs shrink-0 select-text">
          <div className="flex items-center justify-between gap-2 mb-1.5">
            <div className="flex items-center gap-1.5 font-semibold text-rose-700 dark:text-rose-400">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>Phát hiện {errors.length} cảnh báo cú pháp / lỗi biên dịch:</span>
            </div>
            <button
              type="button"
              data-testid="copy-compile-log-btn"
              onClick={(e) => {
                e.stopPropagation();
                const text =
                  lastCompileResult?.logs ||
                  errors
                    .map(
                      (err) =>
                        `Dòng ${err.line}, Cột ${err.column} [${err.rule}]: ${err.message}${
                          err.suggested_fix ? ` (Gợi ý: ${err.suggested_fix})` : ""
                        }`
                    )
                    .join("\n");
                if (navigator?.clipboard?.writeText && text) {
                  navigator.clipboard.writeText(text).catch(() => {});
                }
                setIsCopiedCompileLog(true);
                setTimeout(() => setIsCopiedCompileLog(false), 2000);
              }}
              title="Copy compile log"
              className="p-1 rounded text-rose-600 dark:text-rose-400 hover:bg-rose-500/15 transition-colors cursor-pointer flex items-center gap-1 text-[11px] font-sans shrink-0"
            >
              {isCopiedCompileLog ? (
                <>
                  <Check className="w-3.5 h-3.5 text-emerald-500" />
                  <span className="text-emerald-600 dark:text-emerald-400">Copied</span>
                </>
              ) : (
                <>
                  <Copy className="w-3.5 h-3.5" />
                  <span>Copy</span>
                </>
              )}
            </button>
          </div>
          <div className="space-y-1.5 font-mono text-[11px] select-text">
            {errors.map((err, idx) => (
              <div
                key={idx}
                onClick={() => jumpToLine(err.line)}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") jumpToLine(err.line);
                }}
                className="p-1.5 bg-white/80 dark:bg-[#201e1a] rounded border border-rose-500/20 text-rose-800 dark:text-rose-300 cursor-pointer hover:bg-rose-500/10 transition-colors"
                title="Nhấn để cuộn đến dòng này trong trình soạn thảo"
                data-testid={`error-item-${err.line}`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-bold">
                    Dòng {err.line}, Cột {err.column} [{err.rule}]
                  </span>
                </div>
                <div className="mt-0.5 text-zinc-700 dark:text-zinc-300">
                  {err.message}
                </div>
                {err.suggested_fix && (
                  <div className="mt-1 flex items-center gap-1 text-emerald-700 dark:text-emerald-400">
                    <Wand2 className="w-3 h-3" />
                    <span>
                      Gợi ý sửa: <code>{err.suggested_fix}</code>
                    </span>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
