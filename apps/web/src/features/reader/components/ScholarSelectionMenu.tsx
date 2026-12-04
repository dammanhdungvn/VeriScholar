import { useState, useRef, useEffect, useLayoutEffect, useCallback } from "react";
import {
  BookmarkPlus,
  Copy,
  Check,
  MessageSquarePlus,
  Languages,
  Sparkles,
  Loader2,
  Highlighter,
  GripHorizontal,
} from "lucide-react";
import type { BoundingBox } from "@/types/api";
import {
  notesApi,
  type HighlightColor,
  type RefineNoteRequest,
  type RefineNoteResponse,
} from "@/features/notes/api/notesApi";
import { cn } from "@/lib/utils";

export const TRANSLATE_LANG_STORAGE_KEY = "verischolar_translate_lang";

export const TRANSLATE_LANGUAGES = [
  "English",
  "Vietnamese",
  "中文",
  "日本語",
  "한국어",
  "Deutsch",
  "Français",
  "Español",
  "Русский",
] as const;

export const HIGHLIGHT_SWATCHES: {
  color: HighlightColor;
  label: string;
  dotClass: string;
}[] = [
  { color: "amber", label: "Amber", dotClass: "bg-amber-400" },
  { color: "emerald", label: "Emerald", dotClass: "bg-emerald-400" },
  { color: "sky", label: "Sky", dotClass: "bg-sky-400" },
  { color: "rose", label: "Rose", dotClass: "bg-rose-400" },
];

export interface SaveHighlightOrNotePayload {
  selectedText: string;
  pageNumber: number;
  bbox?: BoundingBox | null;
  bboxes?: BoundingBox[] | null;
  highlightColor: HighlightColor;
  userNote: string;
  tags: string[];
}

export interface ScholarSelectionMenuProps {
  selectedText: string;
  coord: { x: number; y: number } | null;
  placement?: "top" | "bottom";
  pageNumber: number;
  bbox?: BoundingBox | null;
  bboxes?: BoundingBox[] | null;
  documentTitle?: string;
  onAddToNote: (
    selectedText: string,
    pageNumber: number,
    bbox?: BoundingBox | null,
    bboxes?: BoundingBox[] | null
  ) => void;
  onAddToChat?: (
    selectedText: string,
    pageNumber: number,
    bbox?: BoundingBox | null,
    bboxes?: BoundingBox[] | null
  ) => void;
  onAskChat?: (prompt: string) => void;
  onTranslate?: (selectedText: string, targetLanguage: string) => Promise<string>;
  onSaveHighlightOrNote?: (payload: SaveHighlightOrNotePayload) => Promise<void> | void;
  onRefineNote?: (payload: RefineNoteRequest) => Promise<RefineNoteResponse>;
  onClearSelection: () => void;
}

export function ScholarSelectionMenu({
  selectedText,
  coord,
  placement = "top",
  pageNumber,
  bbox,
  bboxes,
  onAddToNote,
  onAddToChat,
  onAskChat,
  onTranslate,
  onSaveHighlightOrNote,
  onRefineNote,
  onClearSelection,
}: ScholarSelectionMenuProps) {
  const [copiedRaw, setCopiedRaw] = useState(false);
  const [copiedTranslation, setCopiedTranslation] = useState(false);
  const [activePopover, setActivePopover] = useState<"translate" | "note" | null>(null);

  // Translate popover state
  const [langSearch, setLangSearch] = useState("");
  const [targetLang, setTargetLang] = useState<string>(() => {
    if (typeof window === "undefined") return "Vietnamese";
    try {
      return localStorage.getItem(TRANSLATE_LANG_STORAGE_KEY) || "Vietnamese";
    } catch {
      return "Vietnamese";
    }
  });
  const [isTranslating, setIsTranslating] = useState(false);
  const [translatedText, setTranslatedText] = useState<string | null>(null);
  const [translationError, setTranslationError] = useState<string | null>(null);

  // Note & Highlight popover state
  const [selectedColor, setSelectedColor] = useState<HighlightColor>("amber");
  const [draftNote, setDraftNote] = useState("");
  const [tagsInput, setTagsInput] = useState("");
  const [isRefining, setIsRefining] = useState(false);
  const [refinedPreview, setRefinedPreview] = useState<string | null>(null);
  const [refineError, setRefineError] = useState<string | null>(null);
  const [noteError, setNoteError] = useState<string | null>(null);
  const [isSavingNote, setIsSavingNote] = useState(false);

  const timeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const translationRequestSeqRef = useRef<number>(0);

  // Adaptive viewport clamping + drag & resize state (must stay ABOVE any early return to satisfy Rules of Hooks)
  const menuRef = useRef<HTMLDivElement | null>(null);
  const prevCoordKeyRef = useRef<string | null>(null);
  const [dragOffset, setDragOffset] = useState<{ dx: number; dy: number }>({ dx: 0, dy: 0 });
  const [clampOffset, setClampOffset] = useState<{ dx: number; dy: number }>({ dx: 0, dy: 0 });
  const [popoverSize, setPopoverSize] = useState<{ width: number; height: number | null }>({
    width: 320,
    height: null,
  });
  const [isDraggingPopover, setIsDraggingPopover] = useState(false);

  useEffect(() => {
    return () => {
      if (timeoutRef.current) {
        clearTimeout(timeoutRef.current);
      }
    };
  }, []);

  useEffect(() => {
    translationRequestSeqRef.current += 1;
    setActivePopover(null);
    setLangSearch("");
    setIsTranslating(false);
    setTranslatedText(null);
    setTranslationError(null);
    setDraftNote("");
    setTagsInput("");
    setIsRefining(false);
    setRefinedPreview(null);
    setRefineError(null);
    setNoteError(null);
  }, [selectedText]);

  const recomputeClamp = useCallback(() => {
    const el = menuRef.current;
    if (!el) return;
    const parent = el.offsetParent as HTMLElement | null;
    if (!parent) return;
    const pRect = parent.getBoundingClientRect();
    const eRect = el.getBoundingClientRect();
    if (pRect.width <= 0 || pRect.height <= 0 || eRect.width <= 0 || eRect.height <= 0) return;

    const margin = 8;
    let deltaX = 0;
    let deltaY = 0;

    if (eRect.left < pRect.left + margin) {
      deltaX += pRect.left + margin - eRect.left;
    } else if (eRect.right > pRect.right - margin) {
      deltaX -= eRect.right - (pRect.right - margin);
    }

    if (eRect.top < pRect.top + margin) {
      deltaY += pRect.top + margin - eRect.top;
    } else if (eRect.bottom > pRect.bottom - margin) {
      deltaY -= eRect.bottom - (pRect.bottom - margin);
    }

    if (Math.abs(deltaX) > 0.5 || Math.abs(deltaY) > 0.5) {
      setClampOffset((prev) => ({
        dx: prev.dx + deltaX,
        dy: prev.dy + deltaY,
      }));
    }
  }, []);

  useLayoutEffect(() => {
    if (!selectedText || !coord) {
      prevCoordKeyRef.current = null;
      return;
    }
    const coordKey = `${coord.x}:${coord.y}`;
    if (prevCoordKeyRef.current !== coordKey) {
      prevCoordKeyRef.current = coordKey;
      setDragOffset({ dx: 0, dy: 0 });
      setClampOffset({ dx: 0, dy: 0 });
      return;
    }
    recomputeClamp();
  }, [
    selectedText,
    coord,
    activePopover,
    translatedText,
    isTranslating,
    translationError,
    popoverSize.width,
    popoverSize.height,
    recomputeClamp,
  ]);

  useEffect(() => {
    const el = menuRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => {
      recomputeClamp();
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, [selectedText, coord, activePopover, recomputeClamp]);

  if (!selectedText || !coord) return null;

  const copyToClipboard = async (text: string): Promise<boolean> => {
    try {
      if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
        await navigator.clipboard.writeText(text);
        return true;
      }
      throw new Error("Clipboard API unavailable");
    } catch {
      try {
        const textArea = document.createElement("textarea");
        textArea.value = text;
        textArea.style.position = "fixed";
        textArea.style.left = "-9999px";
        textArea.style.top = "-9999px";
        document.body.appendChild(textArea);
        textArea.focus();
        textArea.select();
        const success = document.execCommand("copy");
        document.body.removeChild(textArea);
        return success;
      } catch (fallbackErr) {
        console.warn("Clipboard copy failed:", fallbackErr);
        return false;
      }
    }
  };

  const handleCopyRaw = async () => {
    const success = await copyToClipboard(selectedText);
    if (success) {
      setCopiedRaw(true);
      if (timeoutRef.current) clearTimeout(timeoutRef.current);
      timeoutRef.current = setTimeout(() => {
        setCopiedRaw(false);
        onClearSelection();
      }, 1500);
    }
  };

  const handleAskAiAction = () => {
    const lineQuads = bboxes && bboxes.length > 0 ? bboxes : bbox ? [bbox] : null;
    if (onAddToChat) {
      onAddToChat(selectedText, pageNumber, bbox ?? null, lineQuads);
      onClearSelection();
    } else if (onAskChat) {
      const prompt = `Explain the meaning and key argument of this excerpt (Page ${pageNumber}):\n\n"${selectedText}"`;
      onAskChat(prompt);
      onClearSelection();
    }
  };

  const handleSelectLanguage = async (lang: string) => {
    const requestSeq = ++translationRequestSeqRef.current;
    setTargetLang(lang);
    try {
      localStorage.setItem(TRANSLATE_LANG_STORAGE_KEY, lang);
    } catch {
      // Ignore storage failures
    }
    setTranslatedText(null);
    setTranslationError(null);

    if (!onTranslate) {
      setTranslationError("Translation service is unavailable.");
      setIsTranslating(false);
      return;
    }

    setIsTranslating(true);
    try {
      const result = await onTranslate(selectedText, lang);
      if (translationRequestSeqRef.current !== requestSeq) return;
      setTranslatedText(result);
    } catch (err) {
      if (translationRequestSeqRef.current !== requestSeq) return;
      setTranslationError(
        err instanceof Error ? err.message : "Failed to translate excerpt."
      );
    } finally {
      if (translationRequestSeqRef.current === requestSeq) {
        setIsTranslating(false);
      }
    }
  };

  const handleCopyTranslation = async () => {
    if (!translatedText) return;
    const success = await copyToClipboard(translatedText);
    if (success) {
      setCopiedTranslation(true);
      if (timeoutRef.current) clearTimeout(timeoutRef.current);
      timeoutRef.current = setTimeout(() => {
        setCopiedTranslation(false);
      }, 1500);
    }
  };

  const resolvedSaveBboxes =
    bboxes && bboxes.length > 0 ? bboxes : bbox ? [bbox] : null;

  const handleSaveTranslationToNote = async () => {
    if (!translatedText || isSavingNote) return;
    setIsSavingNote(true);
    setTranslationError(null);
    try {
      if (onSaveHighlightOrNote) {
        await onSaveHighlightOrNote({
          selectedText,
          pageNumber,
          bbox: bbox ?? null,
          bboxes: resolvedSaveBboxes,
          highlightColor: selectedColor,
          userNote: `[${targetLang}] ${translatedText}`,
          tags: ["translation"],
        });
      } else {
        onAddToNote(selectedText, pageNumber, bbox ?? null);
      }
      setActivePopover(null);
      onClearSelection();
    } catch (err) {
      setTranslationError(
        err instanceof Error ? err.message : "Could not save translation to note."
      );
    } finally {
      setIsSavingNote(false);
    }
  };

  const parseTags = (raw: string): string[] =>
    raw
      .split(",")
      .map((t) => t.trim().replace(/^#/, ""))
      .filter(Boolean);

  const handleQuickHighlight = async () => {
    if (isSavingNote) return;
    setIsSavingNote(true);
    setNoteError(null);
    try {
      if (onSaveHighlightOrNote) {
        await onSaveHighlightOrNote({
          selectedText,
          pageNumber,
          bbox: bbox ?? null,
          bboxes: resolvedSaveBboxes,
          highlightColor: selectedColor,
          userNote: "",
          tags: [],
        });
      } else {
        onAddToNote(selectedText, pageNumber, bbox ?? null);
      }
      setActivePopover(null);
      onClearSelection();
    } catch (err) {
      setNoteError(
        err instanceof Error ? err.message : "Could not save highlight."
      );
    } finally {
      setIsSavingNote(false);
    }
  };

  const handleSaveNote = async () => {
    if (isSavingNote) return;
    const tags = parseTags(tagsInput);
    const trimmedNote = draftNote.trim();
    setIsSavingNote(true);
    setNoteError(null);
    try {
      if (onSaveHighlightOrNote) {
        await onSaveHighlightOrNote({
          selectedText,
          pageNumber,
          bbox: bbox ?? null,
          bboxes: resolvedSaveBboxes,
          highlightColor: selectedColor,
          userNote: trimmedNote,
          tags,
        });
      } else {
        onAddToNote(selectedText, pageNumber, bbox ?? null);
      }
      setDraftNote("");
      setTagsInput("");
      setRefinedPreview(null);
      setActivePopover(null);
      onClearSelection();
    } catch (err) {
      setNoteError(err instanceof Error ? err.message : "Could not save note.");
    } finally {
      setIsSavingNote(false);
    }
  };

  const handleRefine = async () => {
    if (draftNote.trim().length < 8 || isRefining) return;
    setIsRefining(true);
    setRefineError(null);
    try {
      const refineFn = onRefineNote ?? notesApi.refineNote.bind(notesApi);
      const res = await refineFn({
        selected_text: selectedText,
        draft_note: draftNote.trim(),
      });
      setRefinedPreview(res.refined_note);
    } catch (err) {
      setRefineError(
        err instanceof Error ? err.message : "Could not refine note."
      );
    } finally {
      setIsRefining(false);
    }
  };

  const filteredLanguages = TRANSLATE_LANGUAGES.filter((lang) =>
    lang.toLowerCase().includes(langSearch.trim().toLowerCase())
  );

  const handleDragStart = (e: React.PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    if ((e.target as HTMLElement).closest("button, input, textarea")) return;
    e.preventDefault();
    e.stopPropagation();

    const startX = e.clientX;
    const startY = e.clientY;
    const initialDx = dragOffset.dx;
    const initialDy = dragOffset.dy;
    const el = menuRef.current;
    const parent = el?.offsetParent as HTMLElement | null;
    const startElRect = el?.getBoundingClientRect();
    const parentRect = parent?.getBoundingClientRect();
    const margin = 8;

    setIsDraggingPopover(true);

    const onMove = (moveEv: PointerEvent) => {
      let nextDeltaX = moveEv.clientX - startX;
      let nextDeltaY = moveEv.clientY - startY;

      if (startElRect && parentRect && parentRect.width > 0 && parentRect.height > 0) {
        const minDeltaX = parentRect.left + margin - startElRect.left;
        const maxDeltaX = parentRect.right - margin - startElRect.right;
        const minDeltaY = parentRect.top + margin - startElRect.top;
        const maxDeltaY = parentRect.bottom - margin - startElRect.bottom;
        if (minDeltaX <= maxDeltaX) {
          nextDeltaX = Math.min(maxDeltaX, Math.max(minDeltaX, nextDeltaX));
        }
        if (minDeltaY <= maxDeltaY) {
          nextDeltaY = Math.min(maxDeltaY, Math.max(minDeltaY, nextDeltaY));
        }
      }

      setDragOffset({
        dx: initialDx + nextDeltaX,
        dy: initialDy + nextDeltaY,
      });
    };

    const swallowMouseUp = (mouseEv: MouseEvent) => {
      mouseEv.stopPropagation();
    };

    const onUp = () => {
      setIsDraggingPopover(false);
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      window.removeEventListener("pointercancel", onUp);
      setTimeout(() => {
        document.removeEventListener("mouseup", swallowMouseUp, true);
      }, 0);
    };

    document.addEventListener("mouseup", swallowMouseUp, true);
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    window.addEventListener("pointercancel", onUp);
  };

  const handleResizeStart = (e: React.PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    e.preventDefault();
    e.stopPropagation();

    const startX = e.clientX;
    const startY = e.clientY;
    const popoverEl = e.currentTarget.parentElement as HTMLElement | null;
    const startRect = popoverEl?.getBoundingClientRect();
    const parent = menuRef.current?.offsetParent as HTMLElement | null;
    const parentRect = parent?.getBoundingClientRect();

    const startW = startRect?.width || popoverSize.width;
    const startH = startRect?.height || popoverSize.height || 320;
    const maxW = parentRect && parentRect.width > 0 ? Math.max(280, parentRect.width - 24) : 640;
    const maxH = parentRect && parentRect.height > 0 ? Math.max(240, parentRect.height - 64) : 600;

    const onMove = (moveEv: PointerEvent) => {
      const nextW = Math.round(Math.min(maxW, Math.max(260, startW + (moveEv.clientX - startX))));
      const nextH = Math.round(Math.min(maxH, Math.max(200, startH + (moveEv.clientY - startY))));
      setPopoverSize({ width: nextW, height: nextH });
    };

    const swallowMouseUp = (mouseEv: MouseEvent) => {
      mouseEv.stopPropagation();
    };

    const onUp = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      window.removeEventListener("pointercancel", onUp);
      setTimeout(() => {
        document.removeEventListener("mouseup", swallowMouseUp, true);
      }, 0);
    };

    document.addEventListener("mouseup", swallowMouseUp, true);
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    window.addEventListener("pointercancel", onUp);
  };

  return (
    <div
      ref={menuRef}
      data-testid="scholar-selection-menu"
      style={{
        left: coord.x + dragOffset.dx + clampOffset.dx,
        top: coord.y + dragOffset.dy + clampOffset.dy,
      }}
      onMouseDown={(e) => e.stopPropagation()}
      onMouseUp={(e) => e.stopPropagation()}
      className={cn(
        "absolute z-40 -translate-x-1/2 flex flex-col items-center select-none",
        placement === "bottom" ? "" : "-translate-y-full mb-2",
        isDraggingPopover && "cursor-grabbing"
      )}
    >
      {/* Primary Floating Selection Pill */}
      <div className="flex items-center shadow-xl rounded-lg bg-[#1a1917] text-zinc-100 p-1 gap-1 text-xs border border-white/10 backdrop-blur-md animate-in fade-in zoom-in-95 duration-150">
        {/* 1. Ask AI */}
        <button
          type="button"
          data-testid="selection-add-chat-btn"
          onClick={handleAskAiAction}
          title="Ask AI about this excerpt"
          className="flex items-center gap-1.5 px-2.5 py-1 rounded hover:bg-white/15 text-zinc-200 hover:text-white transition-colors cursor-pointer"
        >
          <MessageSquarePlus className="w-3.5 h-3.5 text-coral-400" />
          <span className="font-medium">Ask AI</span>
        </button>

        <div className="w-[1px] h-3.5 bg-white/15 my-auto" />

        {/* 2. Note */}
        <button
          type="button"
          data-testid="selection-add-note-btn"
          onClick={() =>
            setActivePopover((prev) => (prev === "note" ? null : "note"))
          }
          title="Highlight or save a note"
          className={cn(
            "flex items-center gap-1.5 px-2.5 py-1 rounded transition-colors cursor-pointer",
            activePopover === "note"
              ? "bg-white/20 text-white"
              : "hover:bg-white/15 text-zinc-200 hover:text-white"
          )}
        >
          <BookmarkPlus className="w-3.5 h-3.5 text-amber-400" />
          <span className="font-medium">Note</span>
        </button>

        <div className="w-[1px] h-3.5 bg-white/15 my-auto" />

        {/* 3. Translate */}
        <button
          type="button"
          data-testid="selection-translate-btn"
          onClick={() =>
            setActivePopover((prev) =>
              prev === "translate" ? null : "translate"
            )
          }
          title="Translate excerpt"
          className={cn(
            "flex items-center gap-1.5 px-2.5 py-1 rounded transition-colors cursor-pointer",
            activePopover === "translate"
              ? "bg-white/20 text-white"
              : "hover:bg-white/15 text-zinc-200 hover:text-white"
          )}
        >
          <Languages className="w-3.5 h-3.5 text-sky-400" />
          <span className="font-medium">Translate</span>
        </button>

        <div className="w-[1px] h-3.5 bg-white/15 my-auto" />

        {/* 4. Copy */}
        <button
          type="button"
          data-testid="selection-copy-raw-btn"
          onClick={handleCopyRaw}
          title="Copy selected text"
          className="flex items-center gap-1.5 px-2 py-1 rounded hover:bg-white/15 text-zinc-200 hover:text-white transition-colors cursor-pointer"
        >
          {copiedRaw ? (
            <>
              <Check className="w-3.5 h-3.5 text-emerald-400" />
              <span className="text-emerald-400 font-medium">Copied</span>
            </>
          ) : (
            <>
              <Copy className="w-3.5 h-3.5 text-zinc-400" />
              <span className="font-medium">Copy</span>
            </>
          )}
        </button>
      </div>

      {/* Inline Translate Popover (Adaptive, Draggable & Resizable within PDF Pane) */}
      {activePopover === "translate" && (
        <div
          data-testid="selection-translate-popover"
          style={{
            width: `${popoverSize.width}px`,
            ...(popoverSize.height ? { height: `${popoverSize.height}px` } : {}),
          }}
          className="relative mt-1.5 max-w-[calc(100vw-24px)] max-h-[min(72vh,calc(100vh-140px))] rounded-xl bg-white dark:bg-[#201e1b] border border-[#e5dfd4] dark:border-[#38332c] shadow-2xl p-3 text-xs text-ink dark:text-zinc-100 flex flex-col gap-2.5 overflow-hidden"
        >
          <div
            data-testid="translate-popover-drag-handle"
            onPointerDown={handleDragStart}
            title="Kéo để di chuyển trong vùng PDF"
            className="flex items-center justify-between gap-2 cursor-grab active:cursor-grabbing shrink-0 select-none pb-1 border-b border-hairline/50 dark:border-[#2e2b26]"
          >
            <div className="flex items-center gap-1.5">
              <GripHorizontal className="w-3.5 h-3.5 text-muted/70" />
              <span className="font-semibold text-xs">Translate Excerpt</span>
            </div>
            <button
              type="button"
              data-testid="translate-popover-close"
              onClick={() => setActivePopover(null)}
              aria-label="Close translate popover"
              className="w-5 h-5 rounded flex items-center justify-center text-muted hover:text-ink dark:hover:text-zinc-100 hover:bg-black/5 dark:hover:bg-white/10 cursor-pointer"
            >
              ✕
            </button>
          </div>

          <input
            type="text"
            value={langSearch}
            onChange={(e) => setLangSearch(e.target.value)}
            placeholder="Search languages..."
            className="w-full shrink-0 px-2.5 py-1.5 rounded-lg bg-canvas dark:bg-[#161513] border border-hairline dark:border-[#332f29] text-xs outline-none focus:border-primary"
          />

          <div className="flex flex-wrap gap-1 max-h-24 overflow-y-auto shrink-0">
            {filteredLanguages.map((lang) => (
              <button
                key={lang}
                type="button"
                onClick={() => void handleSelectLanguage(lang)}
                className={cn(
                  "px-2 py-1 rounded-md text-[11px] font-medium border transition-colors cursor-pointer",
                  targetLang === lang && (isTranslating || translatedText)
                    ? "bg-primary text-white border-primary"
                    : "bg-surface-soft dark:bg-[#282521] border-hairline dark:border-[#38332c] hover:border-primary/60 text-ink dark:text-zinc-200"
                )}
              >
                {lang}
              </button>
            ))}
          </div>

          {isTranslating && (
            <div className="flex items-center gap-2 p-2.5 rounded-lg bg-surface-soft/70 dark:bg-[#26231f] text-muted text-[11px] shrink-0">
              <Loader2 className="w-3.5 h-3.5 animate-spin text-primary shrink-0" />
              <span>Translating to {targetLang}...</span>
            </div>
          )}

          {translationError && (
            <div className="p-2 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-600 dark:text-rose-400 text-[11px] shrink-0">
              {translationError}
            </div>
          )}

          {translatedText && !isTranslating && (
            <div className="flex-1 min-h-0 flex flex-col gap-2 p-2.5 rounded-lg bg-surface-soft/80 dark:bg-[#26231f] border border-hairline dark:border-[#38332c]">
              <div
                className={cn(
                  "flex-1 min-h-0 overflow-y-auto pr-1 scrollbar-thin",
                  !popoverSize.height && "max-h-64"
                )}
              >
                <p className="text-xs leading-relaxed text-ink dark:text-zinc-100 select-text whitespace-pre-wrap">
                  {translatedText}
                </p>
              </div>
              <div className="flex items-center justify-end gap-1.5 pt-1.5 border-t border-hairline/60 dark:border-[#332f29] shrink-0">
                <button
                  type="button"
                  onClick={() => void handleCopyTranslation()}
                  className="inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] font-medium bg-white dark:bg-[#1a1917] border border-hairline dark:border-[#38332c] hover:border-primary/50 cursor-pointer"
                >
                  {copiedTranslation ? (
                    <>
                      <Check className="w-3 h-3 text-emerald-500" />
                      <span>Copied</span>
                    </>
                  ) : (
                    <>
                      <Copy className="w-3 h-3" />
                      <span>Copy</span>
                    </>
                  )}
                </button>
                <button
                  type="button"
                  onClick={() => void handleSaveTranslationToNote()}
                  className="inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] font-medium bg-primary text-white hover:bg-primary/90 cursor-pointer"
                >
                  <BookmarkPlus className="w-3 h-3" />
                  <span>Save to Note</span>
                </button>
              </div>
            </div>
          )}

          {/* Bottom-Right Resize Handle */}
          <div
            data-testid="translate-popover-resize-handle"
            onPointerDown={handleResizeStart}
            title="Kéo góc để thay đổi kích thước"
            className="absolute bottom-0.5 right-0.5 w-4 h-4 cursor-nwse-resize flex items-end justify-end p-0.5 text-muted/60 hover:text-primary transition-colors select-none"
          >
            <svg viewBox="0 0 10 10" className="w-2.5 h-2.5 fill-none stroke-current" strokeWidth="1.5">
              <path d="M9 3L3 9M9 6.5L6.5 9" strokeLinecap="round" />
            </svg>
          </div>
        </div>
      )}

      {/* Inline Note & Highlight Popover */}
      {activePopover === "note" && (
        <div
          data-testid="selection-note-popover"
          className="mt-1.5 w-80 rounded-xl bg-white dark:bg-[#201e1b] border border-[#e5dfd4] dark:border-[#38332c] shadow-2xl p-3 text-xs text-ink dark:text-zinc-100 space-y-2.5"
        >
          {/* Header: 4 Color Swatches + 1-click Highlight + Close */}
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5">
              {HIGHLIGHT_SWATCHES.map((swatch) => (
                <button
                  key={swatch.color}
                  type="button"
                  data-testid={`highlight-swatch-${swatch.color}`}
                  aria-label={`${swatch.label} highlight`}
                  aria-pressed={selectedColor === swatch.color}
                  onClick={() => setSelectedColor(swatch.color)}
                  className={cn(
                    "w-5 h-5 rounded-full transition-transform cursor-pointer border border-black/10 dark:border-white/20",
                    swatch.dotClass,
                    selectedColor === swatch.color
                      ? "ring-2 ring-offset-2 ring-ink dark:ring-white dark:ring-offset-[#201e1b] scale-110"
                      : "opacity-75 hover:opacity-100"
                  )}
                />
              ))}
            </div>

            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => void handleQuickHighlight()}
                disabled={isSavingNote}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-[11px] font-medium bg-amber-500/15 hover:bg-amber-500/25 text-amber-800 dark:text-amber-300 border border-amber-500/30 transition-colors cursor-pointer disabled:opacity-50"
              >
                <Highlighter className="w-3 h-3" />
                <span>Highlight</span>
              </button>
              <button
                type="button"
                data-testid="note-popover-close"
                onClick={() => setActivePopover(null)}
                aria-label="Close note popover"
                className="w-5 h-5 rounded flex items-center justify-center text-muted hover:text-ink dark:hover:text-zinc-100 hover:bg-black/5 dark:hover:bg-white/10 cursor-pointer"
              >
                ✕
              </button>
            </div>
          </div>

          <textarea
            value={draftNote}
            onChange={(e) => setDraftNote(e.target.value)}
            placeholder="Write your note or key takeaway..."
            rows={3}
            className="w-full p-2 rounded-lg bg-canvas dark:bg-[#161513] border border-hairline dark:border-[#332f29] text-xs outline-none focus:border-primary resize-none"
          />

          {/* Human-in-the-Loop Refined Preview */}
          {refinedPreview && (
            <div
              data-testid="note-refine-preview"
              className="p-2.5 rounded-lg bg-primary/5 dark:bg-primary/10 border border-primary/30 space-y-2"
            >
              <div className="flex items-center gap-1 text-[11px] font-semibold text-primary">
                <Sparkles className="w-3 h-3" />
                <span>Refined Suggestion</span>
              </div>
              <p className="text-xs leading-relaxed text-ink dark:text-zinc-100">
                {refinedPreview}
              </p>
              <div className="flex items-center justify-end gap-1.5">
                <button
                  type="button"
                  onClick={() => setRefinedPreview(null)}
                  className="px-2 py-1 rounded text-[11px] text-muted hover:text-ink dark:hover:text-zinc-200 hover:bg-black/5 dark:hover:bg-white/10 cursor-pointer"
                >
                  Discard
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setDraftNote(refinedPreview);
                    setRefinedPreview(null);
                  }}
                  className="px-2.5 py-1 rounded text-[11px] font-medium bg-primary text-white hover:bg-primary/90 cursor-pointer"
                >
                  Accept
                </button>
              </div>
            </div>
          )}

          {refineError && (
            <div className="p-2 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-600 dark:text-rose-400 text-[11px]">
              {refineError}
            </div>
          )}

          {noteError && (
            <div
              data-testid="note-save-error"
              className="p-2 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-600 dark:text-rose-400 text-[11px]"
            >
              {noteError}
            </div>
          )}

          <input
            type="text"
            value={tagsInput}
            onChange={(e) => setTagsInput(e.target.value)}
            placeholder="Tags (comma-separated)..."
            className="w-full px-2.5 py-1.5 rounded-lg bg-canvas dark:bg-[#161513] border border-hairline dark:border-[#332f29] text-xs outline-none focus:border-primary"
          />

          <div className="flex items-center justify-between gap-2 pt-1">
            <button
              type="button"
              onClick={() => void handleRefine()}
              disabled={draftNote.trim().length < 8 || isRefining}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-[11px] font-medium bg-surface-soft dark:bg-[#282521] border border-hairline dark:border-[#38332c] hover:border-primary/50 text-ink dark:text-zinc-200 disabled:opacity-40 disabled:pointer-events-none cursor-pointer"
            >
              {isRefining ? (
                <Loader2 className="w-3 h-3 animate-spin" />
              ) : (
                <Sparkles className="w-3 h-3 text-primary" />
              )}
              <span>Refine</span>
            </button>

            <button
              type="button"
              onClick={() => void handleSaveNote()}
              disabled={isSavingNote}
              className="inline-flex items-center gap-1 px-3 py-1 rounded-md text-[11px] font-medium bg-primary text-white hover:bg-primary/90 disabled:opacity-50 cursor-pointer"
            >
              <span>Save</span>
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
