import { unrotateNormalizedBox, type PdfRotationDeg } from "@/lib/bounding-box-scaler";
import type { BoundingBox } from "@/types/api";

interface RectLike {
  left: number;
  top: number;
  right: number;
  bottom: number;
  width: number;
  height: number;
}

interface CanonicalFragment {
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}

function filterCanonicalWrapperRects(fragments: CanonicalFragment[]): CanonicalFragment[] {
  if (fragments.length <= 1) {
    return fragments;
  }

  const sortedHeights = fragments
    .map((f) => f.y1 - f.y0)
    .sort((a, b) => a - b);
  const medianHeight = sortedHeights[Math.floor(sortedHeights.length / 2)] || 0;
  const enclosureEps = 0.004;

  // Step 1: Remove full-page wrappers, multi-line enclosing wrappers, and tall vertical margin stamps
  const step1 = fragments.filter((frag, idx) => {
    const width = frag.x1 - frag.x0;
    const height = frag.y1 - frag.y0;

    const coversMostOfPage = width > 0.85 && height > 0.5;
    if (coversMostOfPage) {
      return false;
    }

    // Reject vertical rotated margin stamps (e.g. arXiv:1706.03762v7 on left/right margin)
    const isNarrowVerticalStrip =
      width < 0.08 &&
      ((medianHeight > 0 && height > medianHeight * 2.4) || height > width * 3.5);
    if (isNarrowVerticalStrip) {
      return false;
    }

    if (medianHeight > 0 && height > medianHeight * 2.5) {
      let enclosedCount = 0;
      for (let j = 0; j < fragments.length; j += 1) {
        if (j === idx) continue;
        const other = fragments[j];
        const otherHeight = other.y1 - other.y0;
        if (
          other.x0 >= frag.x0 - enclosureEps &&
          other.x1 <= frag.x1 + enclosureEps &&
          other.y0 >= frag.y0 - enclosureEps &&
          other.y1 <= frag.y1 + enclosureEps &&
          otherHeight < height * 0.65
        ) {
          enclosedCount += 1;
          if (enclosedCount >= 2) {
            return false;
          }
        }
      }
    }

    return true;
  });

  const candidates = step1.length > 0 ? step1 : fragments;
  if (candidates.length < 3) {
    return candidates;
  }

  // Step 2: 2D Spatial Corridor filter — discard tiny disconnected gutter/margin glyphs
  // (e.g. NeurIPS/ICLR review line numbers on the far-left/right margin) when body lines form a clear corridor
  const substantial = candidates.filter((f) => f.x1 - f.x0 >= 0.08);
  if (substantial.length >= 2) {
    const corridorX0 = Math.min(...substantial.map((f) => f.x0));
    const corridorX1 = Math.max(...substantial.map((f) => f.x1));
    const corridorFiltered = candidates.filter((f) => {
      const w = f.x1 - f.x0;
      if (w >= 0.05) return true;
      return f.x1 >= corridorX0 - 0.035 && f.x0 <= corridorX1 + 0.035;
    });
    if (corridorFiltered.length > 0) {
      return corridorFiltered;
    }
  }

  return candidates;
}

function isSameVisualLine(a: CanonicalFragment, b: CanonicalFragment): boolean {
  const heightA = Math.max(a.y1 - a.y0, 1e-6);
  const heightB = Math.max(b.y1 - b.y0, 1e-6);
  const overlapY = Math.min(a.y1, b.y1) - Math.max(a.y0, b.y0);
  const minHeight = Math.min(heightA, heightB);
  if (overlapY >= minHeight * 0.5) {
    return true;
  }
  const centerA = (a.y0 + a.y1) / 2;
  const centerB = (b.y0 + b.y1) / 2;
  return Math.abs(centerA - centerB) <= Math.max(heightA, heightB) * 0.45;
}

/**
 * Calculates per-line tight normalized BoundingBoxes [x0, y0, x1, y1, page]
 * in canonical 0° page space for a text selection relative to the target PDF page.
 *
 * Filters degenerate (< 1px) and giant wrapper rects, unrotates display rects back
 * to canonical 0° space, and merges fragments sharing the same visual line while
 * keeping short first/last lines tight.
 */
export function calculateSelectionBoundingBoxes(
  range: Range,
  targetPageEl: HTMLElement,
  detectedPage: number,
  rotationDeg: PdfRotationDeg = 0
): BoundingBox[] {
  if (!range || !targetPageEl) {
    return [];
  }

  const innerPage =
    targetPageEl.querySelector<HTMLElement>(".textLayer")?.parentElement ||
    targetPageEl.querySelector<HTMLElement>("canvas")?.parentElement ||
    targetPageEl;

  const pageRect = innerPage.getBoundingClientRect();
  if (pageRect.width <= 0 || pageRect.height <= 0) {
    return [];
  }

  const normalizedPage = Math.max(1, detectedPage);

  // Extract valid individual line rects from range, filtering degenerate < 1px fragments
  let workingRects: RectLike[] = Array.from(range.getClientRects?.() ?? []).filter(
    (r) => r.width >= 1 && r.height >= 1
  );

  if (workingRects.length === 0) {
    const bounding = range.getBoundingClientRect?.();
    if (!bounding || (bounding.width <= 0 && bounding.height <= 0)) {
      return [];
    }
    workingRects = [bounding];
  }

  // Normalize relative to display pageRect, clip to [0..1], and unrotate into canonical 0° space
  const rawCanonicalFragments: CanonicalFragment[] = [];
  for (const rect of workingRects) {
    const rawX0 = (rect.left - pageRect.left) / pageRect.width;
    const rawY0 = (rect.top - pageRect.top) / pageRect.height;
    const rawX1 = (rect.right - pageRect.left) / pageRect.width;
    const rawY1 = (rect.bottom - pageRect.top) / pageRect.height;

    const clampedX0 = Math.max(0, Math.min(1, rawX0));
    const clampedY0 = Math.max(0, Math.min(1, rawY0));
    const clampedX1 = Math.max(clampedX0, Math.min(1, rawX1));
    const clampedY1 = Math.max(clampedY0, Math.min(1, rawY1));

    if (clampedX1 - clampedX0 <= 1e-6 || clampedY1 - clampedY0 <= 1e-6) {
      continue;
    }

    const [cx0, cy0, cx1, cy1] = unrotateNormalizedBox(
      [clampedX0, clampedY0, clampedX1, clampedY1, normalizedPage],
      rotationDeg
    );

    if (cx1 - cx0 > 1e-6 && cy1 - cy0 > 1e-6) {
      rawCanonicalFragments.push({ x0: cx0, y0: cy0, x1: cx1, y1: cy1 });
    }
  }

  const canonicalFragments = filterCanonicalWrapperRects(rawCanonicalFragments);

  if (canonicalFragments.length === 0) {
    return [];
  }

  // Group fragments into visual horizontal lines in canonical 0° space
  const sortedByY = [...canonicalFragments].sort((a, b) =>
    Math.abs(a.y0 - b.y0) > 1e-5 ? a.y0 - b.y0 : a.x0 - b.x0
  );

  const lineGroups: Array<{ band: CanonicalFragment; items: CanonicalFragment[] }> = [];
  for (const frag of sortedByY) {
    let matchedGroup: { band: CanonicalFragment; items: CanonicalFragment[] } | null = null;
    for (const group of lineGroups) {
      if (isSameVisualLine(group.band, frag)) {
        matchedGroup = group;
        break;
      }
    }
    if (matchedGroup) {
      matchedGroup.items.push(frag);
      matchedGroup.band = {
        x0: Math.min(matchedGroup.band.x0, frag.x0),
        y0: Math.min(matchedGroup.band.y0, frag.y0),
        x1: Math.max(matchedGroup.band.x1, frag.x1),
        y1: Math.max(matchedGroup.band.y1, frag.y1),
      };
    } else {
      lineGroups.push({ band: { ...frag }, items: [frag] });
    }
  }

  // Within each visual line, merge horizontally adjacent fragments without bridging wide column gutters
  const mergedLines: CanonicalFragment[] = [];
  for (const group of lineGroups) {
    const byX = [...group.items].sort((a, b) => a.x0 - b.x0);
    let current = { ...byX[0] };

    for (let i = 1; i < byX.length; i += 1) {
      const next = byX[i];
      const avgHeight = ((current.y1 - current.y0) + (next.y1 - next.y0)) / 2;
      const maxHorizontalGap = Math.max(0.04, avgHeight * 2.0);
      if (next.x0 - current.x1 <= maxHorizontalGap) {
        current = {
          x0: Math.min(current.x0, next.x0),
          y0: Math.min(current.y0, next.y0),
          x1: Math.max(current.x1, next.x1),
          y1: Math.max(current.y1, next.y1),
        };
      } else {
        mergedLines.push(current);
        current = { ...next };
      }
    }
    mergedLines.push(current);
  }

  mergedLines.sort((a, b) => (Math.abs(a.y0 - b.y0) > 1e-4 ? a.y0 - b.y0 : a.x0 - b.x0));

  return mergedLines.map((line) => {
    const x0 = Number(Math.max(0, Math.min(1, line.x0)).toFixed(4));
    const y0 = Number(Math.max(0, Math.min(1, line.y0)).toFixed(4));
    const x1 = Number(Math.max(x0, Math.min(1, line.x1)).toFixed(4));
    const y1 = Number(Math.max(y0, Math.min(1, line.y1)).toFixed(4));
    return [x0, y0, x1, y1, normalizedPage];
  });
}

/**
 * Backwards-compatible helper returning the outer union BoundingBox
 * of all per-line tight selection rects (or null if none).
 */
export function calculateSelectionBoundingBox(
  range: Range,
  targetPageEl: HTMLElement,
  detectedPage: number,
  rotationDeg: PdfRotationDeg = 0
): BoundingBox | null {
  const boxes = calculateSelectionBoundingBoxes(
    range,
    targetPageEl,
    detectedPage,
    rotationDeg
  );
  if (boxes.length === 0) {
    return null;
  }

  let minX0 = boxes[0][0];
  let minY0 = boxes[0][1];
  let maxX1 = boxes[0][2];
  let maxY1 = boxes[0][3];

  for (let i = 1; i < boxes.length; i += 1) {
    const [x0, y0, x1, y1] = boxes[i];
    if (x0 < minX0) minX0 = x0;
    if (y0 < minY0) minY0 = y0;
    if (x1 > maxX1) maxX1 = x1;
    if (y1 > maxY1) maxY1 = y1;
  }

  return [
    Number(minX0.toFixed(4)),
    Number(minY0.toFixed(4)),
    Number(maxX1.toFixed(4)),
    Number(maxY1.toFixed(4)),
    boxes[0][4],
  ];
}
