import { useEffect, useRef, useState, memo } from "react";
import type { PDFDocumentProxy, PDFPageProxy } from "pdfjs-dist";
import { pdfjsLib } from "../lib/pdfjs-init";
import { pdfRenderQueue, runWhenIdle } from "../lib/pdfRenderQueue";
import { sortTextContentItemsReadingOrder } from "../lib/text-layer-order";
import { BboxHighlightLayer } from "./BboxHighlightLayer";
import {
  computeBoundingBoxStyle,
  rotateNormalizedBox,
  type PdfRotationDeg,
} from "@/lib/bounding-box-scaler";
import type { BoundingBox } from "@/types/api";
import type { HighlightColor } from "@/types/note";
import type { ReaderColorTheme, ReadingMode } from "../stores/useReaderStore";
import { cn } from "@/lib/utils";

export interface PdfHighlightItem {
  id: string;
  page_number: number;
  bounding_boxes?: BoundingBox[];
  highlight_color?: HighlightColor;
  selected_text?: string;
  user_note?: string | null;
}

export interface HighlightAnchorRect {
  left: number;
  top: number;
  width: number;
  height: number;
  pageNumber: number;
}

const PERSISTENT_HIGHLIGHT_STYLES: Record<HighlightColor, string> = {
  amber: "bg-amber-400/25 hover:bg-amber-400/40 border-b-2 border-amber-500/75",
  emerald: "bg-emerald-400/25 hover:bg-emerald-400/40 border-b-2 border-emerald-500/75",
  sky: "bg-sky-400/25 hover:bg-sky-400/40 border-b-2 border-sky-500/75",
  rose: "bg-rose-400/25 hover:bg-rose-400/40 border-b-2 border-rose-500/75",
};

function computeHighlightAnchorRect(
  el: HTMLElement,
  box: BoundingBox,
  pageNumber: number,
  rotationDeg: PdfRotationDeg = 0
): HighlightAnchorRect {
  const elRect = el.getBoundingClientRect();
  if (elRect.width > 0 && elRect.height > 0) {
    return {
      left: elRect.left,
      top: elRect.top,
      width: elRect.width,
      height: elRect.height,
      pageNumber,
    };
  }
  const pageRect = el.parentElement?.getBoundingClientRect();
  if (pageRect && pageRect.width > 0 && pageRect.height > 0) {
    const rotated = rotateNormalizedBox(box, rotationDeg);
    return {
      left: pageRect.left + rotated[0] * pageRect.width,
      top: pageRect.top + rotated[1] * pageRect.height,
      width: (rotated[2] - rotated[0]) * pageRect.width,
      height: (rotated[3] - rotated[1]) * pageRect.height,
      pageNumber,
    };
  }
  return {
    left: elRect.left,
    top: elRect.top,
    width: elRect.width,
    height: elRect.height,
    pageNumber,
  };
}

/**
 * Clamp devicePixelRatio to [1, 2] so browser zoom-out (<100%, where DPR < 1)
 * never shrinks the backing bitmap below CSS size while capping memory on ultra-HiDPI displays.
 */
export function resolveEffectiveDpr(devicePixelRatio?: number): number {
  return Math.max(1, Math.min(devicePixelRatio || 1, 2));
}

/**
 * Highlights case-insensitive matches inside PDF.js `.textLayer` spans without mutating
 * selection geometry or leaking HTML, preserving original span text in `dataset.origText`.
 */
function applyTextLayerSearchHighlights(container: HTMLElement, query: string): void {
  const needle = query.trim().toLowerCase();
  const spans = container.querySelectorAll<HTMLSpanElement>("span");

  spans.forEach((span) => {
    if (span.querySelector("span")) {
      return;
    }
    if (span.dataset.origText === undefined) {
      span.dataset.origText = span.textContent ?? "";
    }
    const orig = span.dataset.origText;

    if (!needle) {
      if (span.querySelector("mark.pdf-search-highlight") || span.textContent !== orig) {
        span.textContent = orig;
      }
      return;
    }

    const haystack = orig.toLowerCase();
    let idx = haystack.indexOf(needle);
    if (idx === -1) {
      if (span.querySelector("mark.pdf-search-highlight") || span.textContent !== orig) {
        span.textContent = orig;
      }
      return;
    }

    const fragment = document.createDocumentFragment();
    let cursor = 0;
    while (idx !== -1) {
      if (idx > cursor) {
        fragment.appendChild(document.createTextNode(orig.slice(cursor, idx)));
      }
      const mark = document.createElement("mark");
      mark.className = "pdf-search-highlight";
      mark.textContent = orig.slice(idx, idx + needle.length);
      fragment.appendChild(mark);
      cursor = idx + needle.length;
      idx = haystack.indexOf(needle, cursor);
    }
    if (cursor < orig.length) {
      fragment.appendChild(document.createTextNode(orig.slice(cursor)));
    }
    span.replaceChildren(fragment);
  });
}

interface PdfPageCanvasProps {
  pdfDoc?: PDFDocumentProxy | null;
  pageNumber: number;
  zoomRatio: number;
  rotationDeg: 0 | 90 | 180 | 270;
  activeBbox?: BoundingBox | null;
  activeBboxes?: BoundingBox[] | null;
  activeLineQuads?: BoundingBox[] | null;
  onClearHighlight?: () => void;
  colorTheme?: ReaderColorTheme;
  isCurrentPage?: boolean;
  onPageVisible?: (pageNumber: number) => void;
  fallbackDimensions?: [number, number];
  readingMode?: ReadingMode;
  positionInSpread?: "left" | "right" | "single";
  currentPageNumber?: number;
  scrollRoot?: HTMLElement | null;
  searchQuery?: string;
  isActiveSearchPage?: boolean;
  highlights?: PdfHighlightItem[];
  onHighlightClick?: (noteId: string, anchorRect?: HighlightAnchorRect) => void;
}

export const PdfPageCanvas = memo(function PdfPageCanvas({
  pdfDoc = null,
  pageNumber,
  zoomRatio,
  rotationDeg,
  activeBbox = null,
  activeBboxes,
  activeLineQuads,
  onClearHighlight,
  colorTheme = "default",
  isCurrentPage = false,
  onPageVisible,
  fallbackDimensions,
  readingMode = "continuous",
  positionInSpread = "single",
  currentPageNumber,
  scrollRoot = null,
  searchQuery = "",
  isActiveSearchPage = false,
  highlights = [],
  onHighlightClick,
}: PdfPageCanvasProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const textLayerRef = useRef<HTMLDivElement>(null);
  const searchQueryRef = useRef(searchQuery);
  searchQueryRef.current = searchQuery;

  const [isRendered, setIsRendered] = useState(false);
  const [isVisible, setIsVisible] = useState(false);
  const [baseSize, setBaseSize] = useState<{ width: number; height: number } | null>(null);
  const [renderZoom, setRenderZoom] = useState<number>(zoomRatio);
  const [devicePixelRatio, setDevicePixelRatio] = useState<number>(() =>
    typeof window !== "undefined" ? resolveEffectiveDpr(window.devicePixelRatio) : 1
  );

  // Track live browser zoom / display DPR changes via matchMedia + debounced resize fallback
  useEffect(() => {
    if (typeof window === "undefined") return;

    let removeMediaListener: (() => void) | null = null;
    let resizeTimer: ReturnType<typeof setTimeout> | null = null;

    const updateDpr = () => {
      const next = resolveEffectiveDpr(window.devicePixelRatio);
      setDevicePixelRatio((prev) => (prev === next ? prev : next));
    };

    const subscribeMatchMedia = () => {
      if (removeMediaListener) {
        removeMediaListener();
        removeMediaListener = null;
      }
      if (typeof window.matchMedia !== "function") return;
      const mq = window.matchMedia(`(resolution: ${window.devicePixelRatio}dppx)`);
      if (!mq) return;
      const handleChange = () => {
        updateDpr();
        subscribeMatchMedia();
      };
      if (typeof mq.addEventListener === "function") {
        mq.addEventListener("change", handleChange);
        removeMediaListener = () => mq.removeEventListener("change", handleChange);
      } else if (typeof mq.addListener === "function") {
        mq.addListener(handleChange);
        removeMediaListener = () => mq.removeListener(handleChange);
      }
    };

    subscribeMatchMedia();

    const handleResize = () => {
      if (resizeTimer) clearTimeout(resizeTimer);
      resizeTimer = setTimeout(() => {
        updateDpr();
        subscribeMatchMedia();
      }, 150);
    };

    window.addEventListener("resize", handleResize);

    return () => {
      if (removeMediaListener) removeMediaListener();
      if (resizeTimer) clearTimeout(resizeTimer);
      window.removeEventListener("resize", handleResize);
    };
  }, []);

  const isRenderedRef = useRef(isRendered);
  isRenderedRef.current = isRendered;
  const hasRenderedOnceRef = useRef(false);

  // Refs for tracking priority dynamically without re-triggering render hook on scroll
  const isCurrentPageRef = useRef(isCurrentPage);
  isCurrentPageRef.current = isCurrentPage;
  const currentPageNumberRef = useRef(currentPageNumber);
  currentPageNumberRef.current = currentPageNumber;

  // Reset rendered flags when PDF document instance changes
  useEffect(() => {
    hasRenderedOnceRef.current = false;
    setIsRendered(false);
    setBaseSize(null);
  }, [pdfDoc, pageNumber]);

  // Debounce heavy PDF.js rasterization on rapid zoom changes while keeping instant CSS scaling
  useEffect(() => {
    if (!hasRenderedOnceRef.current) {
      setRenderZoom(zoomRatio);
      return;
    }
    const timer = setTimeout(() => {
      setRenderZoom(zoomRatio);
    }, 130);
    return () => clearTimeout(timer);
  }, [zoomRatio]);

  // 1. Render Lookahead Observer: high-velocity 2200px lookahead buffer (stable: never tears down on isRendered)
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const renderObserver = new IntersectionObserver(
      (entries) => {
        const [entry] = entries;
        if (entry.isIntersecting) {
          setIsVisible(true);
        } else if (!isRenderedRef.current) {
          setIsVisible(false);
        } else if (
          !isCurrentPageRef.current &&
          currentPageNumberRef.current !== undefined &&
          Math.abs(pageNumber - currentPageNumberRef.current) > 7
        ) {
          // Reclaim high-DPI GPU canvas backing store for pages far outside reading window
          const c = canvasRef.current;
          if (c) {
            c.width = 1;
            c.height = 1;
          }
          hasRenderedOnceRef.current = false;
          setIsRendered(false);
          setIsVisible(false);
        }
      },
      {
        root: scrollRoot ?? null,
        rootMargin: "2200px 0px 2200px 0px",
        threshold: 0,
      }
    );

    renderObserver.observe(el);
    return () => renderObserver.disconnect();
  }, [pageNumber, scrollRoot]);

  // 2. Active Page Visibility Observer (used only when non-continuous caller supplies onPageVisible)
  useEffect(() => {
    const el = containerRef.current;
    if (!el || !onPageVisible) return;

    const pageObserver = new IntersectionObserver(
      (entries) => {
        const [entry] = entries;
        if (entry.isIntersecting && entry.intersectionRatio >= 0.55) {
          onPageVisible(pageNumber);
        }
      },
      {
        root: scrollRoot ?? null,
        threshold: [0.55],
      }
    );

    pageObserver.observe(el);
    return () => pageObserver.disconnect();
  }, [pageNumber, onPageVisible, scrollRoot]);

  const effectiveDpr = devicePixelRatio;

  // Unique task id for queue coordination
  const taskId = `page-${pageNumber}-z${renderZoom}-r${rotationDeg}-d${effectiveDpr}`;

  // Dynamically reprioritize waiting queue entries during fast scroll without cancelling active renders
  useEffect(() => {
    if (!isVisible || isRendered) return;
    const nextPriority = isCurrentPage
      ? 0
      : Math.abs(pageNumber - (currentPageNumber || pageNumber));
    pdfRenderQueue.updatePriority?.(taskId, nextPriority);
  }, [isCurrentPage, currentPageNumber, pageNumber, isVisible, isRendered, taskId]);

  // 3. Render PDF Page on HTML5 Canvas via Concurrency-Controlled Render Queue & Offscreen Double Buffer
  useEffect(() => {
    if (!pdfDoc || !isVisible) {
      pdfRenderQueue.cancel(taskId);
      return;
    }

    let isCancelled = false;
    let cancelIdle: (() => void) | null = null;
    const priority = isCurrentPageRef.current
      ? 0
      : Math.abs(pageNumber - (currentPageNumberRef.current || pageNumber));

    const executeRender = async (setCancelHandler: (cancel: () => void) => void) => {
      try {
        const page: PDFPageProxy = await pdfDoc.getPage(pageNumber);
        if (isCancelled) return;

        const unrotatedViewport = page.getViewport({ scale: 1, rotation: 0 });
        if (unrotatedViewport?.width > 0 && unrotatedViewport?.height > 0) {
          setBaseSize((prev) =>
            prev &&
            Math.abs(prev.width - unrotatedViewport.width) < 0.5 &&
            Math.abs(prev.height - unrotatedViewport.height) < 0.5
              ? prev
              : { width: unrotatedViewport.width, height: unrotatedViewport.height }
          );
        }

        const viewport = page.getViewport({
          scale: renderZoom,
          rotation: rotationDeg,
        });

        const scaledWidth = Math.floor(viewport.width);
        const scaledHeight = Math.floor(viewport.height);

        const canvas = canvasRef.current;
        if (!canvas || isCancelled) return;

        const visibleCtx = canvas.getContext("2d", { alpha: false });
        if (!visibleCtx) return;

        // Retina / High-DPI screen sharp scaling (clamped to [1, 2])
        const dpr = effectiveDpr;
        const targetCanvasWidth = Math.floor(scaledWidth * dpr);
        const targetCanvasHeight = Math.floor(scaledHeight * dpr);

        const canDoubleBuffer =
          typeof document !== "undefined" &&
          typeof visibleCtx.drawImage === "function";

        let targetCanvas: HTMLCanvasElement = canvas;
        let targetCtx: CanvasRenderingContext2D = visibleCtx;
        let offscreenCanvas: HTMLCanvasElement | null = null;

        if (canDoubleBuffer) {
          offscreenCanvas = document.createElement("canvas");
          offscreenCanvas.width = targetCanvasWidth;
          offscreenCanvas.height = targetCanvasHeight;
          const offCtx = offscreenCanvas.getContext("2d", { alpha: false });
          if (offCtx) {
            targetCanvas = offscreenCanvas;
            targetCtx = offCtx;
          } else {
            offscreenCanvas = null;
          }
        }

        if (!offscreenCanvas) {
          if (canvas.width !== targetCanvasWidth || canvas.height !== targetCanvasHeight) {
            canvas.width = targetCanvasWidth;
            canvas.height = targetCanvasHeight;
          }
        }

        // Reset canvas transform to identity and pre-fill white so { alpha: false } never
        // leaves unpainted black pixels (which invert to solid white bands in Dark Mode).
        targetCtx.setTransform(1, 0, 0, 1, 0, 0);
        if (typeof targetCtx.fillRect === "function") {
          targetCtx.fillStyle = "#ffffff";
          targetCtx.fillRect(0, 0, targetCanvasWidth, targetCanvasHeight);
        }

        const transform = dpr !== 1 ? [dpr, 0, 0, dpr, 0, 0] : undefined;
        const renderTask = page.render({
          canvasContext: targetCtx,
          viewport: viewport,
          canvas: targetCanvas,
          transform,
        });
        setCancelHandler(() => {
          try {
            renderTask.cancel();
          } catch {
            // ignore
          }
        });

        await renderTask.promise;
        if (isCancelled) return;

        // Atomic swap from completed offscreen buffer -> zero white wipe flash
        if (offscreenCanvas && canvasRef.current === canvas) {
          if (canvas.width !== targetCanvasWidth || canvas.height !== targetCanvasHeight) {
            canvas.width = targetCanvasWidth;
            canvas.height = targetCanvasHeight;
          }
          visibleCtx.setTransform(1, 0, 0, 1, 0, 0);
          visibleCtx.drawImage(offscreenCanvas, 0, 0);
        }

        hasRenderedOnceRef.current = true;
        setIsRendered(true);

        // Defer PDF Text Layer rendering to idle time to guarantee 60fps scrolling
        cancelIdle = runWhenIdle(async () => {
          if (isCancelled || !textLayerRef.current) return;
          try {
            textLayerRef.current.innerHTML = "";
            textLayerRef.current.style.width = `${scaledWidth}px`;
            textLayerRef.current.style.height = `${scaledHeight}px`;
            textLayerRef.current.style.setProperty("--scale-factor", `${viewport.scale}`);
            textLayerRef.current.style.setProperty("--total-scale-factor", `${viewport.scale}`);
            textLayerRef.current.style.setProperty("--user-unit", "1");

            const textContent = await page.getTextContent();
            if (!isCancelled && textLayerRef.current) {
              const orderedTextContent = {
                ...textContent,
                items: sortTextContentItemsReadingOrder(
                  textContent.items as Array<{
                    str?: string;
                    transform?: number[];
                    width?: number;
                    height?: number;
                  }>,
                  unrotatedViewport.width
                ) as typeof textContent.items,
              };
              const textLayer = new pdfjsLib.TextLayer({
                textContentSource: orderedTextContent,
                container: textLayerRef.current,
                viewport: viewport,
              });
              await textLayer.render();
              if (!isCancelled && textLayerRef.current) {
                // Isolate rotated vertical margin watermarks (e.g. arXiv:1706.03762v7) so dragging
                // body paragraphs never sweeps vertical margin text into window.getSelection()
                textLayerRef.current.querySelectorAll<HTMLSpanElement>("span").forEach((span) => {
                  const tf = span.style.transform || "";
                  if (tf.includes("rotate(")) {
                    span.dataset.marginWatermark = "true";
                    span.style.userSelect = "none";
                    span.style.pointerEvents = "none";
                  }
                });
                if (!textLayerRef.current.querySelector(".endOfContent")) {
                  const endOfContent = document.createElement("div");
                  endOfContent.className = "endOfContent";
                  textLayerRef.current.appendChild(endOfContent);
                }
                applyTextLayerSearchHighlights(textLayerRef.current, searchQueryRef.current);
              }
            }
          } catch {
            // Text layer failure is non-fatal
          }
        }, 120);
      } catch (err: unknown) {
        if ((err as { name?: string })?.name !== "RenderingCancelledException") {
          console.warn(`[PDF.js] Failed to render page ${pageNumber}:`, err);
        }
      }
    };

    pdfRenderQueue.enqueue(taskId, priority, executeRender).catch((err: unknown) => {
      if ((err as { name?: string })?.name !== "RenderingCancelledException") {
        console.warn(`[PDF.js] Queue error page ${pageNumber}:`, err);
      }
    });

    return () => {
      isCancelled = true;
      if (cancelIdle) cancelIdle();
      pdfRenderQueue.cancel(taskId);
    };
  }, [pdfDoc, pageNumber, renderZoom, rotationDeg, isVisible, effectiveDpr, taskId]);

  // Lock PDF.js textLayer selection during active drag so dragging past footnotes
  // or margins does not snap upward into earlier DOM spans.
  useEffect(() => {
    const textLayerEl = textLayerRef.current;
    if (!textLayerEl || typeof window === "undefined") return;

    let isPointerDown = false;

    const handleMouseDown = () => {
      isPointerDown = true;
      textLayerEl.classList.add("selecting");
      textLayerEl.querySelector(".endOfContent")?.classList.add("active");
    };

    const clearSelecting = () => {
      isPointerDown = false;
      textLayerEl.classList.remove("selecting");
      textLayerEl.querySelector(".endOfContent")?.classList.remove("active");
    };

    const handleSelectionChange = () => {
      if (isPointerDown) return;
      const sel = window.getSelection();
      if (!sel || sel.isCollapsed) {
        clearSelecting();
      }
    };

    textLayerEl.addEventListener("mousedown", handleMouseDown);
    window.addEventListener("mouseup", clearSelecting);
    window.addEventListener("blur", clearSelecting);
    document.addEventListener("selectionchange", handleSelectionChange);

    return () => {
      textLayerEl.removeEventListener("mousedown", handleMouseDown);
      window.removeEventListener("mouseup", clearSelecting);
      window.removeEventListener("blur", clearSelecting);
      document.removeEventListener("selectionchange", handleSelectionChange);
      clearSelecting();
    };
  }, []);

  // Re-apply search highlights reactively when searchQuery changes or page finishes rendering
  useEffect(() => {
    if (!textLayerRef.current) return;
    applyTextLayerSearchHighlights(textLayerRef.current, searchQuery);
  }, [searchQuery, isRendered]);

  // Compute CSS display box synchronously from unrotated baseSize + rotationDeg + zoomRatio
  // so rotating swaps width/height immediately with zero overlay aspect-ratio stretch
  const unrotatedWidth = baseSize?.width ?? fallbackDimensions?.[0] ?? 595;
  const unrotatedHeight = baseSize?.height ?? fallbackDimensions?.[1] ?? 842;
  const isQuarterTurn = rotationDeg % 180 === 90;
  const aspectWidth = isQuarterTurn ? unrotatedHeight : unrotatedWidth;
  const aspectHeight = isQuarterTurn ? unrotatedWidth : unrotatedHeight;
  const containerWidth = Math.floor(aspectWidth * zoomRatio);
  const containerHeight = Math.floor(aspectHeight * zoomRatio);

  // Filter styles applied strictly to the PDF bitmap <canvas> (never the wrapper,
  // avoiding GPU offscreen filter layer explosion and preserving true highlight colors)
  const themeFilterClass = {
    default: "",
    dark: "invert-[0.92] hue-rotate-180 contrast-[1.12] brightness-[0.96]",
    sepia: "sepia-[0.35] contrast-[1.05] brightness-[0.98]",
    contrast: "contrast-[1.28] brightness-[0.96]",
  }[colorTheme];

  const pageSheetBgClass = {
    default: "bg-white",
    dark: "bg-[#171614]",
    sepia: "bg-[#f5eedc]",
    contrast: "bg-white",
  }[colorTheme];

  return (
    <div
      ref={containerRef}
      id={`pdf-page-${pageNumber}`}
      data-page-number={pageNumber}
      className={cn(
        "relative flex flex-col items-center select-none [contain:layout_paint] shrink-0",
        readingMode === "two-page" ? "mx-0 my-0" : "mx-auto my-0",
        positionInSpread === "left" && "shadow-[2px_0_10px_rgba(0,0,0,0.08)]",
        positionInSpread === "right" && "shadow-[-2px_0_10px_rgba(0,0,0,0.08)]",
        isActiveSearchPage && "pdf-search-page-active"
      )}
      style={{
        width: `${containerWidth}px`,
        minHeight: `${containerHeight}px`,
      }}
    >
      {/* Main Page Container */}
      <div
        onClick={(e) => {
          if (!onHighlightClick || highlights.length === 0) return;
          const selected =
            typeof window !== "undefined" ? window.getSelection()?.toString().trim() : "";
          if (selected) return;

          const rect = e.currentTarget.getBoundingClientRect();
          if (rect.width <= 0 || rect.height <= 0) return;
          const nx = (e.clientX - rect.left) / rect.width;
          const ny = (e.clientY - rect.top) / rect.height;

          for (const hl of highlights) {
            let matchedRotatedBox: BoundingBox | null = null;
            for (const b of hl.bounding_boxes || []) {
              if (
                Array.isArray(b) &&
                b.length >= 4 &&
                (b[4] ?? hl.page_number) === pageNumber
              ) {
                const rotated = rotateNormalizedBox(b, rotationDeg);
                if (
                  nx >= rotated[0] &&
                  nx <= rotated[2] &&
                  ny >= rotated[1] &&
                  ny <= rotated[3]
                ) {
                  matchedRotatedBox = rotated;
                  break;
                }
              }
            }
            if (matchedRotatedBox) {
              const anchorRect: HighlightAnchorRect = {
                left: rect.left + matchedRotatedBox[0] * rect.width,
                top: rect.top + matchedRotatedBox[1] * rect.height,
                width: (matchedRotatedBox[2] - matchedRotatedBox[0]) * rect.width,
                height: (matchedRotatedBox[3] - matchedRotatedBox[1]) * rect.height,
                pageNumber,
              };
              onHighlightClick(hl.id, anchorRect);
              break;
            }
          }
        }}
        className={cn(
          "page relative overflow-hidden select-none sm:shadow-[0_2px_14px_rgba(0,0,0,0.06),0_1px_3px_rgba(0,0,0,0.03)] dark:sm:shadow-[0_4px_24px_rgba(0,0,0,0.5)] border-y sm:border border-[#ded8cc] dark:border-[#2f2b26] sm:rounded-xs transition-colors duration-150 shrink-0",
          pageSheetBgClass,
          positionInSpread === "left" && "rounded-r-none border-r-[#dfd8cc] dark:border-r-[#24211d]",
          positionInSpread === "right" && "rounded-l-none border-l-0"
        )}
        style={{
          width: `${containerWidth}px`,
          height: `${containerHeight}px`,
        }}
      >
        {!isRendered && (
          <div
            aria-hidden="true"
            className="absolute inset-0 flex items-center justify-center pointer-events-none select-none"
          >
            <span className="text-[11px] font-sans tabular-nums text-muted/40 dark:text-zinc-600">
              Page {pageNumber}
            </span>
          </div>
        )}

        {/* HTML5 PDF.js Canvas */}
        <canvas
          ref={canvasRef}
          className={cn(
            "absolute inset-0 block pointer-events-none transition-opacity duration-100",
            themeFilterClass,
            isRendered ? "opacity-100" : "opacity-0"
          )}
          style={{
            width: `${containerWidth}px`,
            height: `${containerHeight}px`,
          }}
        />

        {/* Persistent Saved Highlight Overlays (behind .textLayer so drag-selection is unobstructed) */}
        {highlights.map((hl) => {
          const color: HighlightColor = hl.highlight_color || "amber";
          const pageBoxes = (hl.bounding_boxes || []).filter(
            (b) =>
              Array.isArray(b) &&
              b.length >= 4 &&
              (b[4] ?? hl.page_number) === pageNumber
          );
          return pageBoxes.map((box, idx) => (
            <div
              key={`${hl.id}-${idx}`}
              role="button"
              tabIndex={0}
              data-testid="pdf-persistent-highlight"
              data-highlight-color={color}
              aria-label={hl.selected_text || `Saved highlight on page ${pageNumber}`}
              title={hl.user_note || hl.selected_text || "Saved highlight"}
              style={computeBoundingBoxStyle(box, undefined, rotationDeg)}
              onClick={(e) => {
                const selected =
                  typeof window !== "undefined" ? window.getSelection()?.toString().trim() : "";
                if (selected) return;
                e.stopPropagation();
                onHighlightClick?.(
                  hl.id,
                  computeHighlightAnchorRect(e.currentTarget, box, pageNumber, rotationDeg)
                );
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  e.stopPropagation();
                  onHighlightClick?.(
                    hl.id,
                    computeHighlightAnchorRect(e.currentTarget, box, pageNumber, rotationDeg)
                  );
                }
              }}
              className={cn(
                "absolute z-[1] rounded-[2px] pointer-events-none transition-colors",
                PERSISTENT_HIGHLIGHT_STYLES[color] ?? PERSISTENT_HIGHLIGHT_STYLES.amber
              )}
            />
          ));
        })}

        {/* PDF.js Text Layer: Transparent selectable text layer above canvas & highlight underlay */}
        <div
          ref={textLayerRef}
          className="textLayer absolute inset-0 z-[2] select-none overflow-hidden opacity-100"
          style={{
            width: `${containerWidth}px`,
            height: `${containerHeight}px`,
          }}
        />

        {/* Spatial BoundingBox Highlight Layer for Visual Evidence Grounding */}
        <BboxHighlightLayer
          bbox={activeBbox}
          bboxes={activeBboxes}
          lineQuads={activeLineQuads}
          currentPage={pageNumber}
          rotationDeg={rotationDeg}
          onClear={onClearHighlight}
        />
      </div>
    </div>
  );
});
