import { useState, useRef, useEffect, useLayoutEffect, useMemo, useCallback } from "react";
import type { PDFDocumentProxy } from "pdfjs-dist";
import {
  AlertCircle,
  RefreshCw,
  Eye,
  ChevronLeft,
  ChevronRight,
  Search,
  ChevronUp,
  ChevronDown,
  X,
} from "lucide-react";
import { getCachedPdfDocument, clearCachedPdfDocument } from "../lib/pdfRenderQueue";
import {
  PdfPageCanvas,
  type PdfHighlightItem,
  type HighlightAnchorRect,
} from "./PdfPageCanvas";
import { HighlightNotePopover } from "./HighlightNotePopover";
import { PdfThumbnailSidebar } from "./PdfThumbnailSidebar";
import {
  ScholarSelectionMenu,
  type SaveHighlightOrNotePayload,
} from "./ScholarSelectionMenu";
import type { RefineNoteRequest, RefineNoteResponse } from "@/features/notes/api/notesApi";
import type { HighlightColor } from "@/types/note";
import { calculateSelectionBoundingBoxes } from "../lib/selection-bbox";
import { useReaderStore } from "../stores/useReaderStore";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";
import { useTheme } from "@/hooks/useTheme";
import type { BoundingBox } from "@/types/api";
import type { DocumentDetailResponseData } from "@/types/document";
import { cn } from "@/lib/utils";

interface PdfCanvasViewerProps {
  documentId: string;
  documentDetail?: DocumentDetailResponseData | null;
  fileUrl: string;
  currentPage: number;
  navigationNonce?: number;
  zoomRatio: number;
  rotationDeg: 0 | 90 | 180 | 270;
  activeBbox: BoundingBox | null;
  activeBboxes?: BoundingBox[] | null;
  activeLineQuads?: BoundingBox[] | null;
  isLoading?: boolean;
  onPageCountDetected?: (count: number) => void;
  onClearHighlight?: () => void;
  onAddToNote?: (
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
  highlights?: PdfHighlightItem[];
  onHighlightClick?: (noteId: string, anchorRect?: HighlightAnchorRect) => void;
  onUpdateHighlight?: (
    noteId: string,
    content: string,
    color: HighlightColor
  ) => Promise<void>;
  onDeleteHighlight?: (noteId: string) => Promise<void>;
  isSearchOpen?: boolean;
  onSearchOpenChange?: (open: boolean) => void;
}

export const BASE_PDF_RENDER_SCALE = 1.44;

export function PdfCanvasViewer({
  documentId,
  documentDetail,
  fileUrl,
  currentPage,
  navigationNonce,
  zoomRatio,
  rotationDeg,
  activeBbox,
  activeBboxes,
  activeLineQuads,
  isLoading: isExternalLoading = false,
  onPageCountDetected,
  onClearHighlight,
  onAddToNote,
  onAddToChat,
  onAskChat,
  onTranslate,
  onSaveHighlightOrNote,
  onRefineNote,
  highlights = [],
  onHighlightClick,
  onUpdateHighlight,
  onDeleteHighlight,
  isSearchOpen: propIsSearchOpen,
  onSearchOpenChange,
}: PdfCanvasViewerProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [scrollContainer, setScrollContainer] = useState<HTMLDivElement | null>(null);

  const setContainerRefs = useCallback((el: HTMLDivElement | null) => {
    containerRef.current = el;
    setScrollContainer(el);
  }, []);

  const [pdfDoc, setPdfDoc] = useState<PDFDocumentProxy | null>(null);
  const [loadedUrl, setLoadedUrl] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [retryKey, setRetryKey] = useState<number>(0);
  const isLoadingPdf = loadedUrl !== fileUrl && !loadError;

  // Track whether currentPage was updated by IntersectionObserver scroll or programmatic click
  const lastScrolledByObserverRef = useRef<number | null>(currentPage);

  // Track active user scrolling to prevent any programmatic auto-scroll hijacking
  const isUserScrollingRef = useRef(false);
  const userScrollTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const scrollRafRef = useRef<number | null>(null);
  const isProgrammaticScrollRef = useRef(false);
  const programmaticScrollTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Store & Theme States
  const { theme } = useTheme();
  const isDark = theme === "dark";
  const readingMode = useReaderStore((s) => s.readingMode);
  const colorTheme = isDark ? "dark" : "default";
  const isThumbnailsOpen = useReaderStore((s) => s.isThumbnailsOpen);
  const setIsThumbnailsOpen = useReaderStore((s) => s.setIsThumbnailsOpen);
  const setCurrentPage = useReaderStore((s) => s.setCurrentPage);
  const navigateToPage = useReaderStore((s) => s.navigateToPage);
  const storeNavigationNonce = useReaderStore((s) => s.pageNavigationNonce);
  const effectiveNavigationNonce =
    navigationNonce !== undefined ? navigationNonce : storeNavigationNonce;
  const prevNavigationNonceRef = useRef<number>(effectiveNavigationNonce);
  const storeActiveBboxes = useReaderStore((s) => s.activeBboxes);
  const storeActiveLineQuads = useDashboardStore((s) => s.activeLineQuads);
  const effectiveBboxes = activeBboxes !== undefined ? activeBboxes : storeActiveBboxes;
  const effectiveLineQuads =
    activeLineQuads !== undefined ? activeLineQuads : storeActiveLineQuads;

  // In-PDF Search (Ctrl+F) state
  const [localIsSearchOpen, setLocalIsSearchOpen] = useState(false);
  const isSearchOpen =
    propIsSearchOpen !== undefined ? propIsSearchOpen : localIsSearchOpen;
  const isSearchOpenRef = useRef(isSearchOpen);
  isSearchOpenRef.current = isSearchOpen;
  const onSearchOpenChangeRef = useRef(onSearchOpenChange);
  onSearchOpenChangeRef.current = onSearchOpenChange;
  const propIsSearchOpenRef = useRef(propIsSearchOpen);
  propIsSearchOpenRef.current = propIsSearchOpen;

  const setSearchOpen = useCallback((next: boolean) => {
    if (propIsSearchOpenRef.current === undefined) {
      setLocalIsSearchOpen(next);
    }
    onSearchOpenChangeRef.current?.(next);
  }, []);

  const [searchQuery, setSearchQuery] = useState("");
  const [searchMatches, setSearchMatches] = useState<
    Array<{ pageNumber: number; matchIndexOnPage: number }>
  >([]);
  const [activeMatchIdx, setActiveMatchIdx] = useState(0);
  const pageTextCacheRef = useRef<Map<string, string[]>>(new Map());
  const searchInputRef = useRef<HTMLInputElement | null>(null);
  const currentPageRef = useRef(currentPage);
  currentPageRef.current = currentPage;
  const activeBboxRef = useRef(activeBbox);
  activeBboxRef.current = activeBbox;

  // Text selection state
  const [selectedText, setSelectedText] = useState("");
  const [selectionCoord, setSelectionCoord] = useState<{ x: number; y: number } | null>(null);
  const [selectionPlacement, setSelectionPlacement] = useState<"top" | "bottom">("top");
  const [selectionPage, setSelectionPage] = useState<number>(currentPage);
  const [selectionBbox, setSelectionBbox] = useState<BoundingBox | null>(null);
  const [selectionBboxes, setSelectionBboxes] = useState<BoundingBox[]>([]);

  // Anchored HighlightNotePopover state (opened when clicking a saved highlight with empty selection)
  const [activeHighlightPopover, setActiveHighlightPopover] = useState<{
    id: string;
    anchorRect: HighlightAnchorRect;
  } | null>(null);
  const activeHighlightPopoverRef = useRef(activeHighlightPopover);
  activeHighlightPopoverRef.current = activeHighlightPopover;

  const activeHighlightItem = useMemo(() => {
    if (!activeHighlightPopover) return null;
    return highlights.find((hl) => hl.id === activeHighlightPopover.id) ?? null;
  }, [activeHighlightPopover, highlights]);

  useEffect(() => {
    setActiveHighlightPopover(null);
  }, [documentId, rotationDeg, zoomRatio]);

  useEffect(() => {
    if (selectedText) {
      setActiveHighlightPopover(null);
    }
  }, [selectedText]);

  const handlePageHighlightClick = useCallback(
    (noteId: string, anchorRect?: HighlightAnchorRect) => {
      const selected =
        typeof window !== "undefined" ? window.getSelection()?.toString().trim() ?? "" : "";
      if (selected !== "") return;

      onHighlightClick?.(noteId, anchorRect);
      if (anchorRect) {
        setActiveHighlightPopover({ id: noteId, anchorRect });
      }
    },
    [onHighlightClick]
  );

  // Floating Pagination HUD Auto-hide states (5s inactive timer)
  const [isHudVisible, setIsHudVisible] = useState(true);
  const hudTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const isHudHoveredRef = useRef(false);

  const resetHudTimer = useCallback(() => {
    setIsHudVisible(true);
    if (hudTimerRef.current) {
      clearTimeout(hudTimerRef.current);
      hudTimerRef.current = null;
    }
    if (!isHudHoveredRef.current) {
      hudTimerRef.current = setTimeout(() => {
        setIsHudVisible(false);
      }, 5000);
    }
  }, []);

  // Automatic reset when currentPage or readingMode changes
  useEffect(() => {
    resetHudTimer();
    return () => {
      if (hudTimerRef.current) {
        clearTimeout(hudTimerRef.current);
        hudTimerRef.current = null;
      }
    };
  }, [currentPage, readingMode, resetHudTimer]);

  const handleHudMouseEnter = useCallback(() => {
    isHudHoveredRef.current = true;
    if (hudTimerRef.current) {
      clearTimeout(hudTimerRef.current);
      hudTimerRef.current = null;
    }
    setIsHudVisible(true);
  }, []);

  const handleHudMouseLeave = useCallback(() => {
    isHudHoveredRef.current = false;
    resetHudTimer();
  }, [resetHudTimer]);

  // 1. Load PDF Document via cached PDF.js loader with 12s timeout guard & CacheStorage 0ms reload
  useEffect(() => {
    let isCancelled = false;

    // CacheStorage 0ms instant reload warmup check
    if (typeof window !== "undefined" && "caches" in window) {
      window.caches
        .open("verischolar-pdfs-v1")
        .then((cache) => cache.match(fileUrl))
        .catch(() => null);
    }

    // 12s timeout guard to eliminate infinite hanging loading skeleton
    const timeoutId = window.setTimeout(() => {
      if (isCancelled) return;
      console.warn("[PDF.js] Load timeout exceeded (12s) for:", fileUrl);
      setPdfDoc(null);
      setLoadError(
        "Đã quá thời gian nạp tài liệu PDF (12s). Vui lòng thử tải lại hoặc kiểm tra kết nối mạng."
      );
      setLoadedUrl(fileUrl);
    }, 12000);

    getCachedPdfDocument(fileUrl)
      .then((doc) => {
        if (isCancelled) return;
        window.clearTimeout(timeoutId);
        setPdfDoc(doc);
        setLoadedUrl(fileUrl);
        setLoadError(null);
        if (onPageCountDetected) {
          onPageCountDetected(doc.numPages);
        }
      })
      .catch((err: unknown) => {
        if (isCancelled) return;
        window.clearTimeout(timeoutId);
        console.error("[PDF.js] Failed to load document:", err);
        setPdfDoc(null);
        setLoadError(
          err instanceof Error
            ? err.message
            : "Không thể tải tệp PDF bài báo. Vui lòng kiểm tra lại kết nối mạng hoặc thử lại."
        );
        setLoadedUrl(fileUrl);
      });

    return () => {
      isCancelled = true;
      window.clearTimeout(timeoutId);
    };
  }, [fileUrl, onPageCountDetected, retryKey]);

  // Total pages from PDF document or metadata fallback
  const totalPages = pdfDoc?.numPages || documentDetail?.page_count || 1;

  // Active scroll tracking: identify the page occupying the reading viewport
  const updateCurrentPageFromScroll = useCallback(() => {
    if (isProgrammaticScrollRef.current) {
      return;
    }
    if (!scrollContainer || readingMode !== "continuous" || totalPages <= 1) {
      return;
    }

    const containerRect = scrollContainer.getBoundingClientRect();
    if (containerRect.height <= 0) return;

    // Reading anchor: 30% from the top of the container
    const readingAnchorY = containerRect.top + Math.min(200, containerRect.height * 0.3);

    let bestPage = 1;
    let maxVisibleHeight = -1;

    for (let p = 1; p <= totalPages; p++) {
      const pageEl = document.getElementById(`pdf-page-${p}`);
      if (!pageEl) continue;
      const r = pageEl.getBoundingClientRect();

      // Check if page covers the reading anchor
      if (r.top <= readingAnchorY && r.bottom >= readingAnchorY) {
        bestPage = p;
        break;
      }

      // Fallback: page with the largest visible overlap
      const vTop = Math.max(r.top, containerRect.top);
      const vBottom = Math.min(r.bottom, containerRect.bottom);
      const vHeight = Math.max(0, vBottom - vTop);
      if (vHeight > maxVisibleHeight) {
        maxVisibleHeight = vHeight;
        bestPage = p;
      }
    }

    if (bestPage > 0 && bestPage !== lastScrolledByObserverRef.current) {
      lastScrolledByObserverRef.current = bestPage;
      setCurrentPage(bestPage);
    }
  }, [scrollContainer, readingMode, totalPages, setCurrentPage]);

  const handleContainerScroll = useCallback(() => {
    isUserScrollingRef.current = true;
    if (userScrollTimeoutRef.current) {
      clearTimeout(userScrollTimeoutRef.current);
    }
    userScrollTimeoutRef.current = setTimeout(() => {
      isUserScrollingRef.current = false;
      updateCurrentPageFromScroll();
    }, 400);

    if (scrollRafRef.current === null) {
      scrollRafRef.current = requestAnimationFrame(() => {
        scrollRafRef.current = null;
        updateCurrentPageFromScroll();
      });
    }
  }, [updateCurrentPageFromScroll]);

  // Focus search input when search bar opens
  useEffect(() => {
    if (isSearchOpen && searchInputRef.current) {
      searchInputRef.current.focus();
      searchInputRef.current.select();
    }
  }, [isSearchOpen]);

  // Execute case-insensitive in-PDF search across all pages with per-document text cache
  useEffect(() => {
    const trimmed = searchQuery.trim();
    if (!pdfDoc || loadedUrl !== fileUrl || loadError || !trimmed) {
      setSearchMatches([]);
      setActiveMatchIdx(0);
      return;
    }

    let cancelled = false;
    const needle = trimmed.toLowerCase();
    const cacheKey = `${documentId}::${fileUrl}`;

    const runSearch = async () => {
      let pagesText = pageTextCacheRef.current.get(cacheKey);
      if (!pagesText || pagesText.length !== pdfDoc.numPages) {
        const collected: string[] = [];
        for (let p = 1; p <= pdfDoc.numPages; p++) {
          if (cancelled) return;
          try {
            const page = await pdfDoc.getPage(p);
            const textContent = await page.getTextContent();
            const pageStr = (textContent.items as Array<{ str?: string }>)
              .map((item) => item.str ?? "")
              .join(" ");
            collected.push(pageStr);
          } catch {
            collected.push("");
          }
        }
        if (cancelled) return;
        pagesText = collected;
        pageTextCacheRef.current.set(cacheKey, pagesText);
      }

      const matches: Array<{ pageNumber: number; matchIndexOnPage: number }> = [];
      for (let idx = 0; idx < pagesText.length; idx++) {
        const haystack = pagesText[idx].toLowerCase();
        let pos = 0;
        let matchIndexOnPage = 0;
        while (pos <= haystack.length - needle.length) {
          const found = haystack.indexOf(needle, pos);
          if (found === -1) break;
          matches.push({ pageNumber: idx + 1, matchIndexOnPage });
          matchIndexOnPage += 1;
          pos = found + Math.max(1, needle.length);
        }
      }

      if (cancelled) return;
      setSearchMatches(matches);
      setActiveMatchIdx(0);
      if (matches.length > 0 && matches[0].pageNumber !== currentPageRef.current) {
        navigateToPage(matches[0].pageNumber);
      }
    };

    void runSearch();

    return () => {
      cancelled = true;
    };
  }, [pdfDoc, loadedUrl, fileUrl, loadError, documentId, searchQuery, navigateToPage]);

  const jumpToMatch = useCallback(
    (nextIndex: number) => {
      if (searchMatches.length === 0) return;
      const wrapped =
        ((nextIndex % searchMatches.length) + searchMatches.length) %
        searchMatches.length;
      setActiveMatchIdx(wrapped);
      const match = searchMatches[wrapped];
      if (match) {
        navigateToPage(match.pageNumber);
      }
    },
    [searchMatches, navigateToPage]
  );

  const activeSearchPageNumber =
    searchMatches.length > 0 ? (searchMatches[activeMatchIdx]?.pageNumber ?? null) : null;

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "f") {
        e.preventDefault();
        setSearchOpen(true);
        searchInputRef.current?.focus();
        searchInputRef.current?.select();
        return;
      }
      if (e.key === "Escape") {
        if (activeHighlightPopoverRef.current) {
          e.preventDefault();
          e.stopPropagation();
          e.stopImmediatePropagation();
          setActiveHighlightPopover(null);
          return;
        }
        if (isSearchOpenRef.current) {
          e.preventDefault();
          e.stopPropagation();
          e.stopImmediatePropagation();
          setSearchOpen(false);
          return;
        }
        if (activeBboxRef.current || useDashboardStore.getState().activeBbox) {
          e.stopPropagation();
          e.stopImmediatePropagation();
        }
        onClearHighlight?.();
        useDashboardStore.getState().setActiveBbox(null);
      }
    };
    window.addEventListener("keydown", handleKeyDown, { capture: true });
    return () => {
      window.removeEventListener("keydown", handleKeyDown, { capture: true });
      if (scrollRafRef.current !== null) {
        cancelAnimationFrame(scrollRafRef.current);
      }
      if (userScrollTimeoutRef.current) {
        clearTimeout(userScrollTimeoutRef.current);
      }
      if (programmaticScrollTimeoutRef.current) {
        clearTimeout(programmaticScrollTimeoutRef.current);
      }
    };
  }, [onClearHighlight, setSearchOpen]);

  // 2. Handle Text Selection in PDF Text Layer with Normalized BoundingBox Calculation
  const handleMouseUp = useCallback(
    (event?: MouseEvent | React.MouseEvent) => {
      if (
        event?.target instanceof Element &&
        event.target.closest('[data-testid="scholar-selection-menu"]')
      ) {
        return;
      }

      const container = containerRef.current;
      const selection = window.getSelection();
      const text = selection?.toString().trim();

      if (text && text.length > 2 && selection && selection.rangeCount > 0 && container) {
        const anchorInside = selection.anchorNode
          ? container.contains(selection.anchorNode)
          : false;
        const focusInside = selection.focusNode
          ? container.contains(selection.focusNode)
          : false;

        if (!anchorInside && !focusInside) {
          setSelectedText("");
          setSelectionCoord(null);
          setSelectionBbox(null);
          setSelectionBboxes([]);
          setSelectionPlacement("top");
          return;
        }

        const range = selection.getRangeAt(0);
        const rect = range?.getBoundingClientRect();
        const containerRect = container.getBoundingClientRect();

        if (rect && containerRect && (rect.width > 0 || rect.height > 0)) {
          // Find which page the selection is on by traversing up
          let node: Node | null = range?.startContainer ?? null;
          let detectedPage = currentPage;
          let matchedPageEl: HTMLElement | null = null;

          while (node && node !== container) {
            if (node instanceof HTMLElement && node.dataset?.pageNumber) {
              detectedPage = Number(node.dataset.pageNumber);
              matchedPageEl = node;
              break;
            }
            node = node.parentNode;
          }

          const targetPageEl =
            matchedPageEl || document.getElementById(`pdf-page-${detectedPage}`);

          // Calculate per-line tight canonical 0° BoundingBoxes plus outer union for Ask AI
          let calculatedBboxes: BoundingBox[] = [];
          let calculatedBbox: BoundingBox | null = null;
          if (targetPageEl && range) {
            calculatedBboxes = calculateSelectionBoundingBoxes(
              range,
              targetPageEl,
              detectedPage,
              rotationDeg
            );
            if (calculatedBboxes.length > 0) {
              let minX0 = calculatedBboxes[0][0];
              let minY0 = calculatedBboxes[0][1];
              let maxX1 = calculatedBboxes[0][2];
              let maxY1 = calculatedBboxes[0][3];
              for (let i = 1; i < calculatedBboxes.length; i += 1) {
                const [x0, y0, x1, y1] = calculatedBboxes[i];
                if (x0 < minX0) minX0 = x0;
                if (y0 < minY0) minY0 = y0;
                if (x1 > maxX1) maxX1 = x1;
                if (y1 > maxY1) maxY1 = y1;
              }
              calculatedBbox = [
                Number(minX0.toFixed(4)),
                Number(minY0.toFixed(4)),
                Number(maxX1.toFixed(4)),
                Number(maxY1.toFixed(4)),
                calculatedBboxes[0][4],
              ];
            }
          }

          const scrollLeft = container.scrollLeft || 0;
          const scrollTop = container.scrollTop || 0;
          const rawX = rect.left - containerRect.left + scrollLeft + rect.width / 2;
          const maxScrollWidth = container.scrollWidth || containerRect.width;
          const minPadding = Math.min(120, maxScrollWidth / 2);
          const clampedX = Math.min(
            Math.max(rawX, minPadding),
            Math.max(minPadding, maxScrollWidth - minPadding)
          );
          const placeBelow = rect.top - containerRect.top < 56;
          const y = placeBelow
            ? rect.bottom - containerRect.top + scrollTop + 8
            : rect.top - containerRect.top + scrollTop - 8;

          setSelectedText(text);
          setSelectionPage(detectedPage);
          setSelectionBbox(calculatedBbox);
          setSelectionBboxes(calculatedBboxes);
          setSelectionPlacement(placeBelow ? "bottom" : "top");
          setSelectionCoord({
            x: clampedX,
            y,
          });
          return;
        }
      }

      setSelectedText("");
      setSelectionCoord(null);
      setSelectionBbox(null);
      setSelectionBboxes([]);
      setSelectionPlacement("top");
    },
    [currentPage, rotationDeg]
  );

  useEffect(() => {
    const onDocumentMouseUp = (event: MouseEvent) => {
      const container = containerRef.current;
      if (!container) return;
      if (event.target instanceof Node && container.contains(event.target)) {
        return;
      }

      const selection = window.getSelection();
      const text = selection?.toString().trim();
      const insidePdf = Boolean(
        selection &&
          ((selection.anchorNode && container.contains(selection.anchorNode)) ||
            (selection.focusNode && container.contains(selection.focusNode)))
      );

      if (text && text.length > 2 && insidePdf) {
        handleMouseUp(event);
      } else {
        setSelectedText("");
        setSelectionCoord(null);
        setSelectionBbox(null);
        setSelectionBboxes([]);
        setSelectionPlacement("top");
      }
    };

    document.addEventListener("mouseup", onDocumentMouseUp);
    return () => document.removeEventListener("mouseup", onDocumentMouseUp);
  }, [handleMouseUp]);

  const handleClearSelection = () => {
    setSelectedText("");
    setSelectionCoord(null);
    setSelectionBbox(null);
    setSelectionBboxes([]);
    window.getSelection()?.removeAllRanges();
  };

  // Track last scrolled bbox key to prevent continuous jumping when user scrolls
  const lastScrolledBboxKeyRef = useRef<string | null>(null);

  // 3. Scroll to Target Page ONLY on programmatic jumps or citation clicks
  // (Never interrupt natural user scrolling velocity)
  useEffect(() => {
    // A. Citation Highlight Clicked: Scroll into view and center on bounding box ONCE
    // Wait until the target PDF document for fileUrl has actually loaded so cross-paper tab switches
    // never scroll the previous paper's DOM and prematurely lock lastScrolledBboxKeyRef!
    if (activeBbox && activeBbox[4]) {
      const isTargetDocReady = pdfDoc !== null && loadedUrl === fileUrl;
      const bboxKey = `${documentId}:${fileUrl}:${effectiveNavigationNonce}:${activeBbox[0]}-${activeBbox[1]}-${activeBbox[2]}-${activeBbox[3]}-${activeBbox[4]}`;
      const pageNum = activeBbox[4];

      if (!isTargetDocReady) {
        return;
      }

      const pageEl = document.getElementById(`pdf-page-${pageNum}`);

      if (lastScrolledBboxKeyRef.current === bboxKey) {
        return;
      }

      if (pageEl && scrollContainer) {
        lastScrolledBboxKeyRef.current = bboxKey;
        isProgrammaticScrollRef.current = true;
        if (programmaticScrollTimeoutRef.current) {
          clearTimeout(programmaticScrollTimeoutRef.current);
        }
        programmaticScrollTimeoutRef.current = setTimeout(() => {
          isProgrammaticScrollRef.current = false;
        }, 800);

        const bboxOverlay = pageEl.querySelector<HTMLElement>('[data-testid="grounded-bbox-overlay"]');
        const target = bboxOverlay || pageEl;

        const containerRect = scrollContainer.getBoundingClientRect();
        const targetRect = target.getBoundingClientRect();
        if (containerRect.height > 0 && targetRect.height > 0) {
          const relativeTop = targetRect.top - containerRect.top + scrollContainer.scrollTop;
          const centeredTop = Math.max(
            0,
            relativeTop - containerRect.height / 2 + targetRect.height / 2
          );

          if (typeof scrollContainer.scrollTo === "function") {
            scrollContainer.scrollTo({ top: centeredTop, behavior: "smooth" });
          } else {
            scrollContainer.scrollTop = centeredTop;
          }
        }
      }
      return;
    } else {
      lastScrolledBboxKeyRef.current = null;
    }

    const navTriggered = prevNavigationNonceRef.current !== effectiveNavigationNonce;
    prevNavigationNonceRef.current = effectiveNavigationNonce;

    // B. User is actively scrolling (unless explicit navigation button/thumbnail was clicked): DO NOT hijack scroll!
    if (isUserScrollingRef.current && !navTriggered) {
      lastScrolledByObserverRef.current = currentPage;
      return;
    }

    // C. In continuous mode, passive currentPage changes (scroll observer or late sync) MUST NOT hijack scroll!
    if (readingMode === "continuous" && !navTriggered) {
      lastScrolledByObserverRef.current = currentPage;
      return;
    }

    // D. Page updated naturally without explicit navigation: DO NOT hijack scroll
    if (!navTriggered && lastScrolledByObserverRef.current === currentPage) {
      return;
    }

    // E. Explicit programmatic jump (e.g. clicked thumbnail, pagination controls, outline, or single/two-page switch)
    const pageEl = document.getElementById(`pdf-page-${currentPage}`);
    if (pageEl && scrollContainer) {
      lastScrolledByObserverRef.current = currentPage;
      isProgrammaticScrollRef.current = true;
      if (programmaticScrollTimeoutRef.current) {
        clearTimeout(programmaticScrollTimeoutRef.current);
      }
      programmaticScrollTimeoutRef.current = setTimeout(() => {
        isProgrammaticScrollRef.current = false;
      }, 800);

      const containerRect = scrollContainer.getBoundingClientRect();
      const pageRect = pageEl.getBoundingClientRect();
      const relativeTop = pageRect.top - containerRect.top + scrollContainer.scrollTop;
      const targetTop = Math.max(0, relativeTop - 16);
      if (typeof scrollContainer.scrollTo === "function") {
        scrollContainer.scrollTo({ top: targetTop, behavior: "smooth" });
      } else {
        scrollContainer.scrollTop = targetTop;
      }
    }
  }, [currentPage, effectiveNavigationNonce, activeBbox, readingMode, pdfDoc, loadedUrl, fileUrl, documentId, scrollContainer]);

  // Listen for global scholar:focus-bbox event for cross-component Visual Grounding
  useEffect(() => {
    const handleFocusBbox = (e: Event) => {
      const customEvent = e as CustomEvent<{
        documentId?: string;
        pageNumber?: number;
        boundingBoxes?: BoundingBox[];
      }>;
      const { documentId: targetDocId, pageNumber, boundingBoxes } = customEvent.detail || {};
      if (targetDocId && targetDocId !== documentId) {
        useReaderStore.getState().setActiveDocumentId(targetDocId);
      }
      if (pageNumber && pageNumber !== currentPage) {
        navigateToPage(pageNumber);
      }
      if (boundingBoxes && boundingBoxes.length > 0) {
        useDashboardStore.getState().setActiveBbox(boundingBoxes[0]);
      }
    };

    window.addEventListener("scholar:focus-bbox", handleFocusBbox);
    return () => {
      window.removeEventListener("scholar:focus-bbox", handleFocusBbox);
    };
  }, [documentId, currentPage, navigateToPage]);

  // Metadata dimensions lookup map
  const pageDimensionsMap = useMemo(() => {
    const map = new Map<number, [number, number]>();
    documentDetail?.pages_metadata?.forEach((pm) => {
      map.set(pm.page_number, pm.dimensions);
    });
    return map;
  }, [documentDetail?.pages_metadata]);

  // Track container width for responsive scaling (measured purely from PDF container, never window.innerWidth)
  const [containerWidth, setContainerWidth] = useState<number>(0);

  useEffect(() => {
    if (!scrollContainer) return;

    const measureWidth = () => {
      const clientW = scrollContainer.clientWidth;
      if (clientW > 0) {
        setContainerWidth((prev) => (Math.abs(prev - clientW) >= 1 ? clientW : prev));
      }
    };

    // Immediate initial measurement of container clientWidth when mounted
    measureWidth();

    if (typeof ResizeObserver === "undefined") {
      return;
    }

    let rafId: number | null = null;
    let debounceTimer: ReturnType<typeof setTimeout> | null = null;

    const ro = new ResizeObserver((entries) => {
      const entry = entries[0];
      if (!entry) return;
      const newWidth = Math.round(entry.contentRect.width || scrollContainer.clientWidth);
      if (newWidth <= 0) return;

      if (debounceTimer) clearTimeout(debounceTimer);
      if (rafId) cancelAnimationFrame(rafId);

      // Debounce slightly (60ms) combined with requestAnimationFrame to avoid canvas thrash while dragging split-panes
      debounceTimer = setTimeout(() => {
        rafId = requestAnimationFrame(() => {
          setContainerWidth((prev) => (Math.abs(prev - newWidth) >= 1 ? newWidth : prev));
        });
      }, 60);
    });

    ro.observe(scrollContainer);
    return () => {
      ro.disconnect();
      if (debounceTimer) clearTimeout(debounceTimer);
      if (rafId) cancelAnimationFrame(rafId);
    };
  }, [scrollContainer, pdfDoc]);

  // Dynamic Fit-to-Width Base Scale:
  // Dynamically computes the exact scale ensuring the PDF page fills available panel width
  // Edge-to-Edge without huge empty bars on sides, and without right-edge clipping.
  const fitWidthBaseScale = useMemo(() => {
    // Use fixed reference width (page 1 or first available page) so fitWidthBaseScale never shifts while scrolling
    const standardWidth =
      pageDimensionsMap.get(1)?.[0] ||
      pageDimensionsMap.values().next().value?.[0] ||
      595.32;
    // Measured width of the PDF container; fallback to scrollContainer clientWidth or standard fallback
    const effectiveWidth =
      containerWidth > 0
        ? containerWidth
        : (scrollContainer?.clientWidth || (typeof window !== "undefined" ? (window.innerWidth < 768 ? window.innerWidth : window.innerWidth * 0.5) : 595.32));

    // Full screen edge-to-edge on mobile (< 640px) with 0 padding; 20px on desktop (>= 640px)
    // Edge-to-Edge display eliminates huge black bars
    const padding = effectiveWidth < 640 ? 0 : 20;
    const available = Math.max(220, effectiveWidth - padding);
    return Number((available / standardWidth).toFixed(3));
  }, [containerWidth, pageDimensionsMap, scrollContainer]);

  // Responsive Effective Zoom:
  // - Default is always fitWidthBaseScale (page auto-scales 100% to fit container width)
  // - When user clicks Zoom (+/-), zoomRatio scales proportionally relative to fit width
  const effectiveZoom = useMemo(() => {
    return Number((zoomRatio * fitWidthBaseScale).toFixed(3));
  }, [fitWidthBaseScale, zoomRatio]);

  // Preserve scroll focal point smoothly when zoom changes so viewport doesn't drift
  const prevZoomRef = useRef<number>(effectiveZoom);
  useLayoutEffect(() => {
    const prevZoom = prevZoomRef.current;
    prevZoomRef.current = effectiveZoom;
    if (!scrollContainer || prevZoom <= 0 || Math.abs(prevZoom - effectiveZoom) < 0.001) {
      return;
    }
    if (scrollContainer.scrollTop > 0 && scrollContainer.clientHeight > 0) {
      const ratio = effectiveZoom / prevZoom;
      const focalY = scrollContainer.scrollTop + scrollContainer.clientHeight / 2;
      const nextTop = Math.max(0, focalY * ratio - scrollContainer.clientHeight / 2);
      scrollContainer.scrollTop = nextTop;
    }
  }, [effectiveZoom, scrollContainer]);

  // Two-page spread zoom: fits both pages comfortably side by side without clipping
  const twoPageZoom = useMemo(() => {
    return Number((zoomRatio * fitWidthBaseScale * 0.49).toFixed(3));
  }, [fitWidthBaseScale, zoomRatio]);

  // Pages array for rendering
  const pagesToRender = useMemo(() => {
    if (readingMode === "continuous") {
      return Array.from({ length: totalPages }, (_, i) => i + 1);
    }
    if (readingMode === "two-page") {
      const first = currentPage % 2 === 0 ? currentPage - 1 : currentPage;
      const second = first + 1;
      return second <= totalPages ? [first, second] : [first];
    }
    // Single page mode
    return [currentPage];
  }, [readingMode, totalPages, currentPage]);

  const handlePageVisible = useCallback(
    (pageNum: number) => {
      if (readingMode === "continuous") {
        lastScrolledByObserverRef.current = pageNum;
        setCurrentPage(pageNum);
      }
    },
    [readingMode, setCurrentPage]
  );

  // Loading Screen
  if (isExternalLoading || (isLoadingPdf && !pdfDoc)) {
    return (
      <div className="flex-1 flex flex-col items-center justify-center p-8 bg-[#faf8f4] dark:bg-[#161513] select-none">
        <div className="w-16 h-20 bg-surface-cream-strong/70 dark:bg-[#252320] rounded-lg shadow-sm border border-hairline animate-pulse mb-4 flex items-center justify-center">
          <Eye className="w-6 h-6 text-primary/40 animate-bounce" />
        </div>
        <h4 className="text-xs font-serif font-semibold text-ink dark:text-zinc-200 mb-1">
          Đang nạp bài báo khoa học...
        </h4>
        <p className="text-[11px] text-muted font-sans tabular-nums animate-pulse">
          Trang {currentPage} • Phân giải cao & trích xuất tầng văn bản (PDF.js Engine)
        </p>
      </div>
    );
  }

  // Error Screen with Retry
  if (loadError) {
    return (
      <div className="flex-1 flex flex-col items-center justify-center p-8 text-center bg-[#faf8f4] dark:bg-[#161513]">
        <AlertCircle className="w-10 h-10 text-amber-600 dark:text-amber-500 mb-3" />
        <h4 className="text-sm font-serif font-semibold text-ink dark:text-zinc-100 mb-1">
          Không thể kết xuất tài liệu PDF
        </h4>
        <p className="text-xs text-muted max-w-sm mb-4 leading-relaxed font-sans">
          {loadError}
        </p>
        <button
          type="button"
          onClick={() => {
            clearCachedPdfDocument(fileUrl);
            setLoadError(null);
            setLoadedUrl(null);
            setPdfDoc(null);
            setRetryKey((prev) => prev + 1);
          }}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium bg-primary text-white hover:bg-primary/90 transition-colors shadow-xs cursor-pointer"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          <span>Thử tải lại</span>
        </button>
      </div>
    );
  }

  const containerThemeBg = {
    default: "bg-[#f2efe9] dark:bg-[#121110]",
    dark: "bg-[#0b0a0a]",
    sepia: "bg-[#ece2d0] dark:bg-[#1a1714]",
    contrast: "bg-[#ded8cc] dark:bg-[#080808]",
  }[colorTheme];

  return (
    <div className="flex-1 flex w-full h-full overflow-hidden relative select-none">
      {/* Floating In-PDF Search Bar (Ctrl+F) */}
      {isSearchOpen && (
        <div
          data-testid="pdf-search-bar"
          className="absolute top-3 right-3 z-40 flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl bg-white/95 dark:bg-[#201e1b]/95 backdrop-blur-md border border-[#e2ded6] dark:border-[#38332c] shadow-lg text-xs select-none"
        >
          <Search className="w-3.5 h-3.5 text-muted shrink-0" />
          <input
            ref={searchInputRef}
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                jumpToMatch(e.shiftKey ? activeMatchIdx - 1 : activeMatchIdx + 1);
              } else if (e.key === "Escape") {
                e.preventDefault();
                e.stopPropagation();
                setSearchOpen(false);
              }
            }}
            placeholder="Search in PDF..."
            aria-label="Search in PDF"
            className="w-40 sm:w-48 bg-transparent text-xs text-ink dark:text-zinc-100 placeholder:text-muted/70 focus:outline-none font-sans"
          />
          <span
            data-testid="pdf-search-counter"
            className="font-sans tabular-nums text-[11px] text-muted dark:text-zinc-400 px-1 min-w-[38px] text-center"
          >
            {searchMatches.length > 0
              ? `${activeMatchIdx + 1} / ${searchMatches.length}`
              : "0 / 0"}
          </span>
          <button
            type="button"
            onClick={() => jumpToMatch(activeMatchIdx - 1)}
            disabled={searchMatches.length === 0}
            aria-label="Previous match"
            title="Previous match (Shift+Enter)"
            className="p-1 rounded-md hover:bg-surface-soft dark:hover:bg-[#2a2723] disabled:opacity-30 disabled:pointer-events-none text-ink dark:text-zinc-200 cursor-pointer"
          >
            <ChevronUp className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            onClick={() => jumpToMatch(activeMatchIdx + 1)}
            disabled={searchMatches.length === 0}
            aria-label="Next match"
            title="Next match (Enter)"
            className="p-1 rounded-md hover:bg-surface-soft dark:hover:bg-[#2a2723] disabled:opacity-30 disabled:pointer-events-none text-ink dark:text-zinc-200 cursor-pointer"
          >
            <ChevronDown className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            onClick={() => setSearchOpen(false)}
            aria-label="Close PDF search"
            title="Close (Esc)"
            className="p-1 rounded-md hover:bg-surface-soft dark:hover:bg-[#2a2723] text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-200 cursor-pointer"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* 1. Left Thumbnail Sidebar Drawer */}
      <PdfThumbnailSidebar
        isOpen={isThumbnailsOpen}
        onClose={() => setIsThumbnailsOpen(false)}
        totalPages={totalPages}
        currentPage={currentPage}
        onSelectPage={(pageNum) => {
          lastScrolledByObserverRef.current = null; // Programmatic jump
          navigateToPage(pageNum);
          if (readingMode === "continuous" && scrollContainer) {
            const el = document.getElementById(`pdf-page-${pageNum}`);
            if (el) {
              const containerRect = scrollContainer.getBoundingClientRect();
              const pageRect = el.getBoundingClientRect();
              const targetTop = Math.max(
                0,
                pageRect.top - containerRect.top + scrollContainer.scrollTop - 16
              );
              if (typeof scrollContainer.scrollTo === "function") {
                scrollContainer.scrollTo({ top: targetTop, behavior: "smooth" });
              } else {
                scrollContainer.scrollTop = targetTop;
              }
            }
          }
        }}
        activeCitationPage={activeBbox ? activeBbox[4] : null}
        documentTitle={documentDetail?.title || documentDetail?.filename}
        pdfDoc={pdfDoc}
      />

      {/* 2. Main PDF Scroll Canvas Area */}
      <div
        ref={setContainerRefs}
        onScroll={handleContainerScroll}
        onMouseUp={handleMouseUp}
        onMouseMove={resetHudTimer}
        className={cn(
          "flex-1 relative overflow-y-auto overflow-x-auto px-0 sm:px-2.5 py-0 sm:py-4 transition-colors duration-200 [contain:layout_style] [overflow-anchor:none]",
          effectiveZoom > 1.0
            ? "paper-scrollbar"
            : "scrollbar-none [scrollbar-width:none] [&::-webkit-scrollbar]:hidden",
          containerThemeBg
        )}
      >
        {/* Scholar Floating Selection Menu */}
        {selectedText && selectionCoord && (
          <ScholarSelectionMenu
            selectedText={selectedText}
            coord={selectionCoord}
            placement={selectionPlacement}
            pageNumber={selectionPage}
            bbox={selectionBbox}
            bboxes={selectionBboxes}
            documentTitle={documentDetail?.title || documentDetail?.filename}
            onAddToNote={(text, page, bbox, bboxes) => {
              if (onAddToNote) onAddToNote(text, page, bbox, bboxes);
            }}
            onAddToChat={onAddToChat}
            onAskChat={onAskChat}
            onTranslate={onTranslate}
            onSaveHighlightOrNote={onSaveHighlightOrNote}
            onRefineNote={onRefineNote}
            onClearSelection={handleClearSelection}
          />
        )}

        {/* Anchored HighlightNotePopover */}
        {activeHighlightItem && activeHighlightPopover && (
          <HighlightNotePopover
            highlight={activeHighlightItem}
            anchorRect={activeHighlightPopover.anchorRect}
            onClose={() => setActiveHighlightPopover(null)}
            onSave={async (noteId, content, color) => {
              await onUpdateHighlight?.(noteId, content, color);
            }}
            onRefine={async (_noteId, draft) => {
              if (!onRefineNote) return draft;
              const res = await onRefineNote({
                selected_text: activeHighlightItem.selected_text ?? "",
                draft_note: draft,
              });
              return res.refined_note;
            }}
            onAskAI={(text, pageNum) => {
              setActiveHighlightPopover(null);
              if (onAddToChat) {
                onAddToChat(
                  text,
                  pageNum,
                  activeHighlightItem.bounding_boxes?.[0] ?? null
                );
              } else if (onAskChat) {
                onAskChat(
                  `Explain the meaning and key argument of this excerpt (Page ${pageNum}):\n\n"${text}"`
                );
              }
            }}
            onDelete={async (noteId) => {
              await onDeleteHighlight?.(noteId);
              setActiveHighlightPopover(null);
            }}
          />
        )}

        {/* Pages Container: Stack for Continuous, Side-by-Side Book for Two-Page, Centered for Single */}
        <div
          className={cn(
            "min-w-fit w-fit mx-auto pb-16 flex flex-col items-center",
            readingMode === "continuous" && "gap-2 sm:gap-3",
            readingMode === "single" && "justify-center min-h-[calc(100vh-140px)]",
            readingMode === "two-page" && "gap-2"
          )}
        >
          {readingMode === "two-page" ? (
            <div className="flex flex-row items-start justify-center gap-0 max-w-full overflow-x-auto shadow-md rounded-xs">
              {pagesToRender.map((pageNum, idx) => (
                <PdfPageCanvas
                  key={`${documentId}-page-${pageNum}`}
                  pdfDoc={pdfDoc}
                  pageNumber={pageNum}
                  zoomRatio={twoPageZoom}
                  rotationDeg={rotationDeg}
                  activeBbox={activeBbox}
                  activeBboxes={effectiveBboxes}
                  activeLineQuads={effectiveLineQuads}
                  onClearHighlight={onClearHighlight}
                  colorTheme={colorTheme}
                  isCurrentPage={pageNum === currentPage}
                  onPageVisible={undefined}
                  fallbackDimensions={pageDimensionsMap.get(pageNum)}
                  readingMode="two-page"
                  positionInSpread={idx === 0 ? "left" : "right"}
                  currentPageNumber={currentPage}
                  scrollRoot={scrollContainer}
                  searchQuery={isSearchOpen ? searchQuery : ""}
                  isActiveSearchPage={isSearchOpen && activeSearchPageNumber === pageNum}
                  highlights={highlights}
                  onHighlightClick={handlePageHighlightClick}
                />
              ))}
            </div>
          ) : (
            pagesToRender.map((pageNum) => (
              <PdfPageCanvas
                key={`${documentId}-page-${pageNum}`}
                pdfDoc={pdfDoc}
                pageNumber={pageNum}
                zoomRatio={effectiveZoom}
                rotationDeg={rotationDeg}
                activeBbox={activeBbox}
                activeBboxes={effectiveBboxes}
                activeLineQuads={effectiveLineQuads}
                onClearHighlight={onClearHighlight}
                colorTheme={colorTheme}
                isCurrentPage={pageNum === currentPage}
                currentPageNumber={currentPage}
                onPageVisible={readingMode === "continuous" ? undefined : handlePageVisible}
                fallbackDimensions={pageDimensionsMap.get(pageNum)}
                readingMode={readingMode}
                positionInSpread="single"
                scrollRoot={scrollContainer}
                searchQuery={isSearchOpen ? searchQuery : ""}
                isActiveSearchPage={isSearchOpen && activeSearchPageNumber === pageNum}
                highlights={highlights}
                onHighlightClick={handlePageHighlightClick}
              />
            ))
          )}

          {/* Floating Navigation HUD for Single Page Mode */}
          {readingMode === "single" && totalPages > 1 && (
            <div
              data-testid="floating-pagination-hud"
              onMouseEnter={handleHudMouseEnter}
              onMouseLeave={handleHudMouseLeave}
              className={cn(
                "sticky bottom-4 z-20 mt-6 inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-white/95 dark:bg-[#201e1b]/95 backdrop-blur-md border border-[#e2ded6] dark:border-[#38332c] shadow-lg select-none text-xs transition-all duration-300 ease-out",
                isHudVisible
                  ? "opacity-100 translate-y-0 pointer-events-auto"
                  : "opacity-0 translate-y-2 pointer-events-none"
              )}
            >
              <button
                type="button"
                onClick={() => navigateToPage(currentPage - 1)}
                disabled={currentPage <= 1}
                title="Trang trước (Page Up)"
                className="p-1 rounded-full hover:bg-zinc-100 dark:hover:bg-zinc-800 disabled:opacity-30 disabled:pointer-events-none transition-colors cursor-pointer text-ink dark:text-zinc-200"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>
              <span className="font-sans tabular-nums font-medium text-ink dark:text-zinc-200 text-xs px-1">
                Trang {currentPage} / {totalPages}
              </span>
              <button
                type="button"
                onClick={() => navigateToPage(currentPage + 1)}
                disabled={currentPage >= totalPages}
                title="Trang tiếp theo (Page Down)"
                className="p-1 rounded-full hover:bg-zinc-100 dark:hover:bg-zinc-800 disabled:opacity-30 disabled:pointer-events-none transition-colors cursor-pointer text-ink dark:text-zinc-200"
              >
                <ChevronRight className="w-4 h-4" />
              </button>
            </div>
          )}

          {/* Floating Navigation HUD for Two-Page Spread Mode */}
          {readingMode === "two-page" && totalPages > 1 && (
            <div
              data-testid="floating-pagination-hud"
              onMouseEnter={handleHudMouseEnter}
              onMouseLeave={handleHudMouseLeave}
              className={cn(
                "sticky bottom-4 z-20 mt-6 inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-white/95 dark:bg-[#201e1b]/95 backdrop-blur-md border border-[#e2ded6] dark:border-[#38332c] shadow-lg select-none text-xs transition-all duration-300 ease-out",
                isHudVisible
                  ? "opacity-100 translate-y-0 pointer-events-auto"
                  : "opacity-0 translate-y-2 pointer-events-none"
              )}
            >
              <button
                type="button"
                onClick={() => navigateToPage(Math.max(1, currentPage - 2))}
                disabled={currentPage <= 1}
                title="Hai trang trước"
                className="p-1 rounded-full hover:bg-zinc-100 dark:hover:bg-zinc-800 disabled:opacity-30 disabled:pointer-events-none transition-colors cursor-pointer text-ink dark:text-zinc-200"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>
              <span className="font-sans tabular-nums font-medium text-ink dark:text-zinc-200 text-xs px-1">
                Trang {pagesToRender[0]}{pagesToRender[1] ? ` - ${pagesToRender[1]}` : ""} / {totalPages}
              </span>
              <button
                type="button"
                onClick={() => navigateToPage(Math.min(totalPages, currentPage + 2))}
                disabled={currentPage >= totalPages - 1}
                title="Hai trang tiếp theo"
                className="p-1 rounded-full hover:bg-zinc-100 dark:hover:bg-zinc-800 disabled:opacity-30 disabled:pointer-events-none transition-colors cursor-pointer text-ink dark:text-zinc-200"
              >
                <ChevronRight className="w-4 h-4" />
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
