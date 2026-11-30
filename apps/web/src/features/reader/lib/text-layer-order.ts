export interface PositionedTextItem {
  str?: string;
  transform?: number[];
  width?: number;
  height?: number;
}

interface IndexedItem<T> {
  item: T;
  index: number;
  x: number;
  y: number;
  width: number;
}

const LINE_BUCKET_PT = 4;
const TWO_COLUMN_MIN_ITEMS = 6;
const LEFT_BAND_X_RATIO = 0.45;
const COLUMN_SPLIT_X_RATIO = 0.48;
const HEADER_FOOTER_MARGIN_PT = 12;

export function isRotatedTextItem(item: PositionedTextItem): boolean {
  const transform = item.transform;
  if (!Array.isArray(transform) || transform.length < 6) {
    return false;
  }
  const [a, b, c, d] = transform;
  if (
    typeof a !== "number" ||
    typeof b !== "number" ||
    typeof c !== "number" ||
    typeof d !== "number"
  ) {
    return false;
  }
  // Standard horizontal/italic text keeps |b| ~ 0 and |a| > 0; 90°/270° rotated stamps
  // (e.g. vertical arXiv:1706.03762v7 margin watermarks) have |b| > |a| * 0.45.
  return Math.abs(b) > Math.max(1e-4, Math.abs(a) * 0.45) && Math.abs(c) > Math.max(1e-4, Math.abs(d) * 0.45);
}

function extractCoords(item: PositionedTextItem): { x: number; y: number; width: number } | null {
  const transform = item.transform;
  if (!Array.isArray(transform) || transform.length < 6) {
    return null;
  }
  const x = transform[4];
  const y = transform[5];
  if (typeof x !== "number" || typeof y !== "number" || !Number.isFinite(x) || !Number.isFinite(y)) {
    return null;
  }
  const width =
    typeof item.width === "number" && Number.isFinite(item.width) && item.width >= 0
      ? item.width
      : 0;
  return { x, y, width };
}

function compareVisualOrder<T>(a: IndexedItem<T>, b: IndexedItem<T>): number {
  const lineA = Math.round(-a.y / LINE_BUCKET_PT);
  const lineB = Math.round(-b.y / LINE_BUCKET_PT);
  if (lineA !== lineB) {
    return lineA - lineB;
  }
  if (a.x !== b.x) {
    return a.x - b.x;
  }
  return a.index - b.index;
}

/**
 * Reorders PDF.js textContent items from raw PDF/LaTeX stream order into
 * column-aware visual reading order (top-to-bottom, left-to-right).
 *
 * In PDF user-space coordinates, `transform[4]` is horizontal `x` (left-to-right)
 * and `transform[5]` is vertical `y` (bottom-to-top, higher `y` = visually higher).
 */
export function sortTextContentItemsReadingOrder<T extends PositionedTextItem>(
  items: T[],
  pageWidth: number
): T[] {
  if (!Array.isArray(items) || items.length <= 1) {
    return Array.isArray(items) ? [...items] : [];
  }

  const positioned: IndexedItem<T>[] = [];
  const rotatedWatermarks: IndexedItem<T>[] = [];
  const unpositioned: T[] = [];

  for (let i = 0; i < items.length; i += 1) {
    const item = items[i];
    const coords = extractCoords(item);
    if (coords) {
      const entry: IndexedItem<T> = {
        item,
        index: i,
        x: coords.x,
        y: coords.y,
        width: coords.width,
      };
      if (isRotatedTextItem(item)) {
        rotatedWatermarks.push(entry);
      } else {
        positioned.push(entry);
      }
    } else {
      unpositioned.push(item);
    }
  }

  rotatedWatermarks.sort(compareVisualOrder);

  if (positioned.length < 2) {
    return [
      ...positioned.map((e) => e.item),
      ...rotatedWatermarks.map((e) => e.item),
      ...unpositioned,
    ];
  }

  const hasValidPageWidth = typeof pageWidth === "number" && Number.isFinite(pageWidth) && pageWidth > 0;

  if (hasValidPageWidth) {
    const leftBandMaxX = pageWidth * LEFT_BAND_X_RATIO;
    const columnSplitX = pageWidth * COLUMN_SPLIT_X_RATIO;

    const leftBand: IndexedItem<T>[] = [];
    const rightBand: IndexedItem<T>[] = [];

    for (const entry of positioned) {
      const hasVisibleText = entry.item.str === undefined || entry.item.str.trim().length > 0;
      if (!hasVisibleText) continue;

      if (entry.x < leftBandMaxX && entry.width < columnSplitX) {
        leftBand.push(entry);
      } else if (entry.x >= columnSplitX) {
        rightBand.push(entry);
      }
    }

    if (leftBand.length >= TWO_COLUMN_MIN_ITEMS && rightBand.length >= TWO_COLUMN_MIN_ITEMS) {
      let maxRightColY = -Infinity;
      let minRightY = Infinity;
      for (const entry of rightBand) {
        if (entry.y > maxRightColY) maxRightColY = entry.y;
        if (entry.y < minRightY) minRightY = entry.y;
      }

      let minLeftY = Infinity;
      for (const entry of leftBand) {
        if (entry.y < minLeftY) minLeftY = entry.y;
      }

      const topHeaderThreshold = maxRightColY + HEADER_FOOTER_MARGIN_PT;
      const bottomFootnoteThreshold = Math.min(minLeftY, minRightY) - HEADER_FOOTER_MARGIN_PT;

      const topHeaders: IndexedItem<T>[] = [];
      const leftCol: IndexedItem<T>[] = [];
      const rightCol: IndexedItem<T>[] = [];
      const bottomFootnotes: IndexedItem<T>[] = [];

      for (const entry of positioned) {
        if (entry.y > topHeaderThreshold) {
          topHeaders.push(entry);
        } else if (entry.y < bottomFootnoteThreshold) {
          bottomFootnotes.push(entry);
        } else if (entry.x < columnSplitX) {
          leftCol.push(entry);
        } else {
          rightCol.push(entry);
        }
      }

      topHeaders.sort(compareVisualOrder);
      leftCol.sort(compareVisualOrder);
      rightCol.sort(compareVisualOrder);
      bottomFootnotes.sort(compareVisualOrder);

      return [
        ...topHeaders.map((e) => e.item),
        ...leftCol.map((e) => e.item),
        ...rightCol.map((e) => e.item),
        ...bottomFootnotes.map((e) => e.item),
        ...rotatedWatermarks.map((e) => e.item),
        ...unpositioned,
      ];
    }
  }

  positioned.sort(compareVisualOrder);
  return [
    ...positioned.map((e) => e.item),
    ...rotatedWatermarks.map((e) => e.item),
    ...unpositioned,
  ];
}
