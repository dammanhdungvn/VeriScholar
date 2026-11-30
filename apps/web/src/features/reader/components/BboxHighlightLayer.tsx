import { useEffect, useRef } from "react";
import { computeBoundingBoxStyle, type PdfRotationDeg } from "@/lib/bounding-box-scaler";
import type { BoundingBox } from "@/types/api";
import { cn } from "@/lib/utils";

interface BboxHighlightLayerProps {
  bbox?: BoundingBox | null;
  bboxes?: BoundingBox[] | null;
  currentPage: number;
  rotationDeg?: PdfRotationDeg;
  isActive?: boolean;
  label?: string;
  onClear?: () => void;
}

export function BboxHighlightLayer({
  bbox,
  bboxes,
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

  // Enforce single bounding box invariant (max 1) to eliminate visual clutter
  if (resolvedBoxes.length > 1) {
    resolvedBoxes = resolvedBoxes.slice(0, 1);
  }

  useEffect(() => {
    if (!onClear || resolvedBoxes.length === 0) return;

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
  }, [onClear, resolvedBoxes.length]);

  if (resolvedBoxes.length === 0) return null;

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
