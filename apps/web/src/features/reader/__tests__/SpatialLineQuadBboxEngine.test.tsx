import { render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import { sortTextContentItemsReadingOrder } from "../lib/text-layer-order";
import {
  calculateSelectionBoundingBoxes,
  calculateSelectionBoundingBox,
} from "../lib/selection-bbox";
import { BboxHighlightLayer } from "../components/BboxHighlightLayer";
import type { BoundingBox } from "@/types/api";

describe("2D Spatial Line-Quad Bounding Box Architecture (Attention Is All You Need repro)", () => {
  it("segregates 90-degree rotated arXiv margin watermarks AFTER all body & abstract lines so DOM selection never sweeps up vertical margin stamps", () => {
    const items = [
      // Abstract line 13 (y = 210)
      {
        str: "best models from the literature. We show that",
        transform: [10, 0, 0, 10, 108, 210],
        width: 342,
        height: 10,
      },
      // Vertical 90° CCW arXiv watermark whose baseline y=200 sits right between Abstract lines 13 and 14!
      {
        str: "arXiv:1706.03762v7 [cs.CL] 2 Aug 2023",
        transform: [0, 20, -20, 0, 26, 200],
        width: 360,
        height: 20,
      },
      // Abstract line 14 (y = 198)
      {
        str: "other tasks by applying it successfully to English",
        transform: [10, 0, 0, 10, 108, 198],
        width: 343,
        height: 10,
      },
      // Abstract line 15 (y = 186)
      {
        str: "large and limited training data.",
        transform: [10, 0, 0, 10, 108, 186],
        width: 129,
        height: 10,
      },
    ];

    const sorted = sortTextContentItemsReadingOrder(items, 612);
    expect(sorted.map((i) => i.str)).toEqual([
      "best models from the literature. We show that",
      "other tasks by applying it successfully to English",
      "large and limited training data.",
      "arXiv:1706.03762v7 [cs.CL] 2 Aug 2023",
    ]);
  });

  it("filters out vertical arXiv margin strips and NeurIPS margin line numbers from selection rects so Abstract selection hugs only the Abstract", () => {
    const mockPageEl = {
      getBoundingClientRect: () => ({
        left: 0,
        top: 0,
        right: 600,
        bottom: 800,
        width: 600,
        height: 800,
      }),
      querySelector: () => null,
    } as unknown as HTMLElement;

    const rectsWithContamination = [
      // Abstract lines (left: 135..480, top: 540..576)
      { left: 135, top: 540, right: 480, bottom: 551, width: 345, height: 11 },
      { left: 135, top: 552, right: 480, bottom: 563, width: 345, height: 11 },
      // Stray rotated arXiv stamp (left: 18..39, top: 260..620 — spans upward over Authors!)
      { left: 18, top: 260, right: 39, bottom: 620, width: 21, height: 360 },
      // Stray margin line number '14' on left gutter (left: 42..54, top: 564..575)
      { left: 42, top: 564, right: 54, bottom: 575, width: 12, height: 11 },
      // Short final line of Abstract
      { left: 135, top: 564, right: 265, bottom: 575, width: 130, height: 11 },
    ];

    const mockRange = {
      getClientRects: () => rectsWithContamination as unknown as DOMRectList,
      getBoundingClientRect: () => ({
        left: 18,
        top: 260,
        right: 480,
        bottom: 620,
        width: 462,
        height: 360,
      }),
    } as unknown as Range;

    const lineQuads = calculateSelectionBoundingBoxes(mockRange, mockPageEl, 1, 0);
    expect(lineQuads).toHaveLength(3);
    // Must start at Abstract left margin (135 / 600 = 0.225), NOT arXiv stamp (18 / 600 = 0.03)
    expect(lineQuads[0][0]).toBeCloseTo(0.225, 3);
    expect(lineQuads[0][1]).toBeCloseTo(540 / 800, 3);

    const union = calculateSelectionBoundingBox(mockRange, mockPageEl, 1, 0);
    expect(union).not.toBeNull();
    expect(union![0]).toBeCloseTo(0.225, 3);
    expect(union![1]).toBeCloseTo(540 / 800, 3);
    expect(union![3]).toBeCloseTo(575 / 800, 3);
  });

  it("renders per-line tight highlight quads without a giant outer dashed border when lineQuads are provided", () => {
    const lineQuads: BoundingBox[] = [
      [0.225, 0.675, 0.8, 0.6888, 1],
      [0.225, 0.69, 0.8, 0.7038, 1],
      [0.225, 0.705, 0.4417, 0.7188, 1],
    ];

    render(
      <BboxHighlightLayer
        bbox={[0.225, 0.675, 0.8, 0.7188, 1]}
        lineQuads={lineQuads}
        currentPage={1}
        isActive={true}
      />
    );

    const overlays = screen.getAllByTestId("grounded-bbox-overlay");
    expect(overlays).toHaveLength(1);
    // Outer container must NOT draw a giant dashed border around whitespace
    expect(overlays[0].style.border).not.toContain("dashed");
    expect(overlays[0].className).not.toContain("border-dashed");

    const quads = screen.getAllByTestId("grounded-line-quad");
    expect(quads).toHaveLength(3);
  });
});
