import { useEffect, useRef } from "react";
import { computeBoundingBoxStyle, type PdfRotationDeg } from "@/lib/bounding-box-scaler";
import type { BoundingBox } from "@/types/api";
import { cn } from "@/lib/utils";

interface BboxHighlightLayerProps {
  bbox?: BoundingBox | null;
  bboxes?: BoundingBox[] | null;
  lineQuads?: BoundingBox[] | null;
  currentPage: number;
  rotationDeg?: PdfRotationDeg;
  isActive?: boolean;
  label?: string;
  onClear?: () => void;
}

export function BboxHighlightLayer({
  bbox,
  bboxes,
  lineQuads,
  currentPage,
  rotationDeg = 0,
  isActive = true,
  label,
  onClear,
}: BboxHighlightLayerProps) {
  const overlayRef = useRef<HTMLDivElement | null>(null);

  // Collect all boxes that apply to the current page (ignoring synthetic full-page [0,0,1,1] fallbacks)
  const isSyntheticFullPageBox = (b: BoundingBox) =>
    b[0] <= 0.001 && b[1] <= 0.001 && b[2] >= 0.999 && b[3] >= 0.999;

  const pageLineQuads: BoundingBox[] = [];
  if (lineQuads && lineQuads.length > 0) {
    for (const q of lineQuads) {
      if (q && q[4] === currentPage && !isSyntheticFullPageBox(q)) {
        pageLineQuads.push(q);
      }
    }
  }

  let resolvedBoxes: BoundingBox[] = [];

  if (bboxes && bboxes.length > 0) {
    for (const b of bboxes) {
      if (b && b[4] === currentPage && !isSyntheticFullPageBox(b)) {
        resolvedBoxes.push(b);
      }
    }
  } else if (bbox && bbox[4] === currentPage && !isSyntheticFullPageBox(bbox)) {
    resolvedBoxes.push(bbox);
  }

  // Enforce single bounding box invariant (max 1) for coarse chunk citations
  if (resolvedBoxes.length > 1) {
    resolvedBoxes = resolvedBoxes.slice(0, 1);
  }

  const hasVisualTarget = pageLineQuads.length > 0 || resolvedBoxes.length > 0;

  useEffect(() => {
    if (!onClear || !hasVisualTarget) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClear();
      }
    };

    const handlePointerDown = (e: MouseEvent | TouchEvent) => {
      const target = e.target as HTMLElement | null;
      if (!target) return;

      // If clicking inside the overlay or dismiss button, don't trigger outside dismiss
      if (overlayRef.current && overlayRef.current.contains(target)) {
        return;
      }

      // Check coordinates if overlay is pointer-events-none
      const rect = overlayRef.current?.getBoundingClientRect();
      if (rect && "clientX" in e) {
        const isInside =
          e.clientX >= rect.left &&
          e.clientX <= rect.right &&
          e.clientY >= rect.top &&
          e.clientY <= rect.bottom;
        if (isInside) {
          return;
        }
      }

      // If clicking on citation pills/badges or interactive buttons, let their handlers run
      if (
        target.closest("[data-citation-id]") ||
        target.closest("[data-testid='citation-badge']") ||
        target.closest("button")
      ) {
        return;
      }

      // If clicked on canvas or page outside the bounding box, trigger onClear
      if (
        target.closest(".page") ||
        target.closest(".textLayer") ||
        target.closest("canvas") ||
        target.closest("[data-testid='pdf-page-container']") ||
        target.closest("[data-testid='pdf-canvas-container']")
      ) {
        onClear();
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    document.addEventListener("mousedown", handlePointerDown);

    return () => {
      window.removeEventListener("keydown", handleKeyDown);
      document.removeEventListener("mousedown", handlePointerDown);
    };
  }, [onClear, hasVisualTarget]);

  if (!hasVisualTarget) return null;

  // 2D Spatial Line-Quad Mode: crisp Zotero-grade per-line highlight ribbons with zero outer dashed box
  if (pageLineQuads.length > 0) {
    let minX0 = pageLineQuads[0][0];
    let minY0 = pageLineQuads[0][1];
    let maxX1 = pageLineQuads[0][2];
    let maxY1 = pageLineQuads[0][3];
    for (let i = 1; i < pageLineQuads.length; i += 1) {
      const [x0, y0, x1, y1] = pageLineQuads[i];
      if (x0 < minX0) minX0 = x0;
      if (y0 < minY0) minY0 = y0;
      if (x1 > maxX1) maxX1 = x1;
      if (y1 > maxY1) maxY1 = y1;
    }
    const envelopeBox: BoundingBox = [minX0, minY0, maxX1, maxY1, currentPage];
    const firstLineStyle = computeBoundingBoxStyle(pageLineQuads[0], undefined, rotationDeg);

    return (
      <div
        ref={overlayRef}
        role="region"
        data-testid="grounded-bbox-overlay"
        aria-label={label || `Đoạn trích dẫn bằng chứng tại trang ${currentPage}`}
        style={{
          position: "absolute",
          inset: 0,
          border: "none",
          backgroundColor: "transparent",
          pointerEvents: "none",
        }}
        className="z-20"
        data-envelope={envelopeBox.join(",")}
      >
        {pageLineQuads.map((quad, idx) => {
          const quadStyle = computeBoundingBoxStyle(quad, undefined, rotationDeg);
          return (
            <div
              key={`${quad[0]}-${quad[1]}-${quad[2]}-${quad[3]}-${idx}`}
              data-testid="grounded-line-quad"
              style={quadStyle}
              className={cn(
                "absolute pointer-events-none rounded-[3px] transition-colors duration-200",
                "bg-amber-400/28 border-b-[1.5px] border-amber-500/80",
                isActive && "ring-1 ring-amber-400/40"
              )}
            />
          );
        })}
        {onClear && (
          <button
            type="button"
            data-testid="dismiss-bbox-btn"
            onClick={(e) => {
              e.stopPropagation();
              onClear();
            }}
            style={{
              left: `calc(${firstLineStyle.left} + ${firstLineStyle.width})`,
              top: firstLineStyle.top,
              transform: "translate(-35%, -55%)",
            }}
            className="pointer-events-auto absolute w-5 h-5 rounded-full bg-background text-foreground/80 hover:text-foreground hover:bg-muted border border-border shadow-sm flex items-center justify-center text-[11px] z-30 transition-colors cursor-pointer"
            title="Dismiss highlight (Esc)"
            aria-label="Đóng khung trích dẫn"
          >
            ✕
          </button>
        )}
      </div>
    );
  }

  return (
    <>
      {resolvedBoxes.map((box, index) => {
        const style = computeBoundingBoxStyle(box, undefined, rotationDeg);
        return (
          <div
            key={`${box[0]}-${box[1]}-${box[2]}-${box[3]}-${index}`}
            ref={index === 0 ? overlayRef : undefined}
            role="region"
            data-testid="grounded-bbox-overlay"
            aria-label={label || `Đoạn trích dẫn bằng chứng tại trang ${box[4]}`}
            style={{
              ...style,
              border: "2px dashed #f59e0b",
              backgroundColor: "rgba(245, 158, 11, 0.12)",
              borderRadius: "6px",
            }}
            className={cn(
              "absolute pointer-events-none transition-all duration-300 z-20",
              "border-2 border-dashed border-amber-500 bg-amber-500/15 rounded-md",
              isActive &&
                "border-2 border-dashed border-amber-500 bg-amber-500/20 ring-2 ring-amber-400/50 shadow-md animate-pulse"
            )}
          >
            {index === 0 && onClear && (
              <button
                type="button"
                data-testid="dismiss-bbox-btn"
                onClick={(e) => {
                  e.stopPropagation();
                  onClear();
                }}
                className="pointer-events-auto absolute -top-3 -right-3 w-6 h-6 rounded-full bg-background text-foreground/80 hover:text-foreground hover:bg-muted border border-border shadow-sm flex items-center justify-center text-xs z-30 transition-colors cursor-pointer"
                title="Đóng khung trích dẫn (Esc)"
                aria-label="Đóng khung trích dẫn"
              >
                ✕
              </button>
            )}
          </div>
        );
      })}
    </>
  );
}
