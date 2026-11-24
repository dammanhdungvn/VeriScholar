import type { BoundingBox, PageDimensions } from "@/types/api";

export type PdfRotationDeg = 0 | 90 | 180 | 270;

export interface ComputedBoxStyle {
  left: string;
  top: string;
  width: string;
  height: string;
}

function normalizeRotationDeg(rotationDeg?: PdfRotationDeg): PdfRotationDeg {
  const normalized = (((rotationDeg ?? 0) % 360) + 360) % 360;
  if (normalized === 90 || normalized === 180 || normalized === 270) {
    return normalized;
  }
  return 0;
}

function roundCoord(value: number): number {
  return Number(Math.max(0, Math.min(1, value)).toFixed(6));
}

function clampNormalizedBox(bbox: BoundingBox): BoundingBox {
  const [rawX0, rawY0, rawX1, rawY1, page] = bbox;
  const x0 = Math.max(0, Math.min(rawX0, 1));
  const y0 = Math.max(0, Math.min(rawY0, 1));
  const x1 = Math.max(x0, Math.min(rawX1, 1));
  const y1 = Math.max(y0, Math.min(rawY1, 1));
  return [x0, y0, x1, y1, page];
}

/**
 * Transforms a canonical 0° normalized bounding box [x0, y0, x1, y1, page]
 * into the display coordinate space of a PDF page rotated clockwise by `rotationDeg`.
 */
export function rotateNormalizedBox(
  bbox: BoundingBox,
  rotationDeg: PdfRotationDeg = 0
): BoundingBox {
  const [x0, y0, x1, y1, page] = clampNormalizedBox(bbox);
  const deg = normalizeRotationDeg(rotationDeg);

  switch (deg) {
    case 90:
      return [roundCoord(1 - y1), roundCoord(x0), roundCoord(1 - y0), roundCoord(x1), page];
    case 180:
      return [roundCoord(1 - x1), roundCoord(1 - y1), roundCoord(1 - x0), roundCoord(1 - y0), page];
    case 270:
      return [roundCoord(y0), roundCoord(1 - x1), roundCoord(y1), roundCoord(1 - x0), page];
    default:
      return [roundCoord(x0), roundCoord(y0), roundCoord(x1), roundCoord(y1), page];
  }
}

/**
 * Inverse transform of `rotateNormalizedBox`: maps a display-space normalized
 * bounding box captured on a `rotationDeg`-rotated page back into canonical 0° space.
 */
export function unrotateNormalizedBox(
  bbox: BoundingBox,
  rotationDeg: PdfRotationDeg = 0
): BoundingBox {
  const deg = normalizeRotationDeg(rotationDeg);
  const inverseDeg: PdfRotationDeg =
    deg === 90 ? 270 : deg === 180 ? 180 : deg === 270 ? 90 : 0;
  return rotateNormalizedBox(bbox, inverseDeg);
}

/**
 * Dynamic Viewport Matrix Scaling:
 * Converts canonical 0° normalized coordinate [x0, y0, x1, y1, page] into
 * rotation-aware percentage CSS styles.
 * Ensures 100% invariant alignment under zoom, rotation, split-pane resize, and responsive layouts.
 */
export function computeBoundingBoxStyle(
  bbox: BoundingBox,
  _dimensions?: PageDimensions,
  rotationDeg: PdfRotationDeg = 0
): ComputedBoxStyle {
  const [clampedX0, clampedY0, clampedX1, clampedY1] = rotateNormalizedBox(bbox, rotationDeg);

  return {
    left: `${(clampedX0 * 100).toFixed(4)}%`,
    top: `${(clampedY0 * 100).toFixed(4)}%`,
    width: `${((clampedX1 - clampedX0) * 100).toFixed(4)}%`,
    height: `${((clampedY1 - clampedY0) * 100).toFixed(4)}%`,
  };
}
