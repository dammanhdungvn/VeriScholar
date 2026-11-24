import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import type { PDFDocumentProxy, PDFPageProxy } from "pdfjs-dist";
import {
  rotateNormalizedBox,
  unrotateNormalizedBox,
  computeBoundingBoxStyle,
  type PdfRotationDeg,
} from "@/lib/bounding-box-scaler";
import {
  calculateSelectionBoundingBoxes,
  calculateSelectionBoundingBox,
} from "../lib/selection-bbox";
import { PdfPageCanvas } from "../components/PdfPageCanvas";
import { PdfCanvasViewer } from "../components/PdfCanvasViewer";
import type { BoundingBox } from "@/types/api";

const { sortReadingOrderSpy } = vi.hoisted(() => ({
  sortReadingOrderSpy: vi.fn((items: unknown[], _pageWidth: number) => items),
}));

vi.mock("../lib/text-layer-order", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../lib/text-layer-order")>();
  return {
    ...actual,
    sortTextContentItemsReadingOrder: (
      items: Parameters<typeof actual.sortTextContentItemsReadingOrder>[0],
      pageWidth: number
    ) => {
      sortReadingOrderSpy(items, pageWidth);
      return actual.sortTextContentItemsReadingOrder(items, pageWidth);
    },
  };
});

vi.mock("@/hooks/useTheme", () => ({
  useTheme: () => ({ theme: "light", isDark: false, toggleTheme: vi.fn() }),
}));

vi.mock("../lib/pdfRenderQueue", () => ({
  getCachedPdfDocument: vi.fn().mockResolvedValue({
    numPages: 1,
    getPage: vi.fn().mockResolvedValue({
      getViewport: vi.fn(({ scale, rotation = 0 }: { scale: number; rotation?: number }) => {
        const swapped = rotation % 180 === 90;
        return {
          width: (swapped ? 800 : 600) * scale,
          height: (swapped ? 600 : 800) * scale,
          scale,
        };
      }),
      render: vi.fn().mockReturnValue({ promise: Promise.resolve(), cancel: vi.fn() }),
      getTextContent: vi.fn().mockResolvedValue({ items: [], styles: {} }),
    }),
  }),
  clearCachedPdfDocument: vi.fn(),
  pdfRenderQueue: {
    enqueue: vi.fn((_id, _priority, execute) => execute(vi.fn())),
    cancel: vi.fn(),
  },
  runWhenIdle: vi.fn((cb) => {
    cb();
    return vi.fn();
  }),
}));

vi.mock("../lib/pdfjs-init", () => ({
  pdfjsLib: {
    TextLayer: class {
      render = vi.fn().mockResolvedValue(undefined);
    },
  },
}));

class MockIntersectionObserver {
  callback: IntersectionObserverCallback;
  constructor(callback: IntersectionObserverCallback) {
    this.callback = callback;
  }
  observe = vi.fn((target: Element) => {
    this.callback(
      [
        {
          isIntersecting: true,
          intersectionRatio: 1.0,
          target,
        } as IntersectionObserverEntry,
      ],
      this as unknown as IntersectionObserver
    );
  });
  unobserve = vi.fn();
  disconnect = vi.fn();
}

window.IntersectionObserver =
  MockIntersectionObserver as unknown as typeof IntersectionObserver;

HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue({
  setTransform: vi.fn(),
  fillRect: vi.fn(),
  drawImage: vi.fn(),
}) as unknown as typeof HTMLCanvasElement.prototype.getContext;

describe("Wave 4.5 Task 1: Rotation-Aware & Per-Line Tight Bounding Box Engine", () => {
  beforeEach(() => {
    sortReadingOrderSpy.mockClear();
  });

  it("test_rotate_and_unrotate_normalized_box_exact_inverses", () => {
    const canonical: BoundingBox = [0.1765, 0.7542, 0.824, 0.8683, 1];

    const expectedByRotation: Record<PdfRotationDeg, BoundingBox> = {
      0: [0.1765, 0.7542, 0.824, 0.8683, 1],
      90: [0.1317, 0.1765, 0.2458, 0.824, 1],
      180: [0.176, 0.1317, 0.8235, 0.2458, 1],
      270: [0.7542, 0.176, 0.8683, 0.8235, 1],
    };

    ([0, 90, 180, 270] as PdfRotationDeg[]).forEach((deg) => {
      const rotated = rotateNormalizedBox(canonical, deg);
      const expected = expectedByRotation[deg];
      expect(rotated[0]).toBeCloseTo(expected[0], 4);
      expect(rotated[1]).toBeCloseTo(expected[1], 4);
      expect(rotated[2]).toBeCloseTo(expected[2], 4);
      expect(rotated[3]).toBeCloseTo(expected[3], 4);
      expect(rotated[4]).toBe(1);

      const roundTripped = unrotateNormalizedBox(rotated, deg);
      expect(Math.abs(roundTripped[0] - canonical[0])).toBeLessThan(1e-4);
      expect(Math.abs(roundTripped[1] - canonical[1])).toBeLessThan(1e-4);
      expect(Math.abs(roundTripped[2] - canonical[2])).toBeLessThan(1e-4);
      expect(Math.abs(roundTripped[3] - canonical[3])).toBeLessThan(1e-4);
      expect(roundTripped[4]).toBe(canonical[4]);
    });

    const style90 = computeBoundingBoxStyle(canonical, undefined, 90);
    expect(style90).toEqual({
      left: "13.1700%",
      top: "17.6500%",
      width: "11.4100%",
      height: "64.7500%",
    });
  });

  it("test_calculateSelectionBoundingBoxes_merges_same_line_and_keeps_short_last_line_tight", () => {
    const mockPageEl = {
      getBoundingClientRect: () => ({
        left: 0,
        top: 0,
        right: 1000,
        bottom: 1000,
        width: 1000,
        height: 1000,
      }),
      querySelector: () => null,
    } as unknown as HTMLElement;

    // Line 1 split into 2 adjacent spans (100..250 and 255..500),
    // Line 2 is a shorter last line (100..220),
    // plus a degenerate 0.5px rect and a giant wrapper rect covering the entire page
    const mockRects = [
      { left: 0, top: 0, right: 1000, bottom: 1000, width: 1000, height: 1000 },
      { left: 100, top: 200, right: 250, bottom: 220, width: 150, height: 20 },
      { left: 255, top: 201, right: 500, bottom: 220, width: 245, height: 19 },
      { left: 250, top: 200, right: 250.4, bottom: 220, width: 0.4, height: 20 },
      { left: 100, top: 230, right: 220, bottom: 250, width: 120, height: 20 },
    ];

    const mockRange = {
      getClientRects: () => mockRects as unknown as DOMRectList,
      getBoundingClientRect: () => ({
        left: 100,
        top: 200,
        right: 500,
        bottom: 250,
        width: 400,
        height: 50,
      }),
    } as unknown as Range;

    const boxes = calculateSelectionBoundingBoxes(mockRange, mockPageEl, 3, 0);
    expect(boxes).toHaveLength(2);
    expect(boxes[0]).toEqual([0.1, 0.2, 0.5, 0.22, 3]);
    expect(boxes[1]).toEqual([0.1, 0.23, 0.22, 0.25, 3]);
    expect(boxes[1][2]).toBeLessThan(boxes[0][2]);

    // Backwards-compatible union helper
    const union = calculateSelectionBoundingBox(mockRange, mockPageEl, 3, 0);
    expect(union).toEqual([0.1, 0.2, 0.5, 0.25, 3]);

    // Rotated 90° capture unrotates cleanly back to canonical 0°
    // Canonical [0.1765, 0.7542, 0.8240, 0.8683] rotated 90° is [0.1317, 0.1765, 0.2458, 0.8240]
    const rotatedPageEl = {
      getBoundingClientRect: () => ({
        left: 0,
        top: 0,
        right: 1000,
        bottom: 1000,
        width: 1000,
        height: 1000,
      }),
      querySelector: () => null,
    } as unknown as HTMLElement;

    const rotatedRange = {
      getClientRects: () =>
        [
          {
            left: 131.7,
            top: 176.5,
            right: 245.8,
            bottom: 824.0,
            width: 114.1,
            height: 647.5,
          },
        ] as unknown as DOMRectList,
      getBoundingClientRect: () => ({
        left: 131.7,
        top: 176.5,
        right: 245.8,
        bottom: 824.0,
        width: 114.1,
        height: 647.5,
      }),
    } as unknown as Range;

    const canonicalBoxes = calculateSelectionBoundingBoxes(rotatedRange, rotatedPageEl, 1, 90);
    expect(canonicalBoxes).toHaveLength(1);
    expect(canonicalBoxes[0][0]).toBeCloseTo(0.1765, 4);
    expect(canonicalBoxes[0][1]).toBeCloseTo(0.7542, 4);
    expect(canonicalBoxes[0][2]).toBeCloseTo(0.824, 4);
    expect(canonicalBoxes[0][3]).toBeCloseTo(0.8683, 4);
    expect(canonicalBoxes[0][4]).toBe(1);
  });

  it("filters vertical multi-line wrapper rects on 90° rotated pages and keeps tight canonical per-line boxes", () => {
    const rotatedPageEl = {
      getBoundingClientRect: () => ({
        left: 0,
        top: 0,
        right: 1000,
        bottom: 1000,
        width: 1000,
        height: 1000,
      }),
      querySelector: () => null,
    } as unknown as HTMLElement;

    // On a 90° rotated page (x' = 1 - y, y' = x):
    // - Canonical line 1 (y: 0.20..0.22): spans x: 0.10..0.30 & x: 0.31..0.60 -> x': 780..800, y': 100..300 & 310..600
    // - Canonical line 2 (y: 0.24..0.26): short span x: 0.10..0.25 -> x': 740..760, y': 100..250
    // - Vertical multi-line wrapper enclosing both lines -> x': 740..800 (width 60), y': 100..600 (height 500)
    const rotatedMultiLineRects = [
      { left: 740, top: 100, right: 800, bottom: 600, width: 60, height: 500 },
      { left: 780, top: 100, right: 800, bottom: 300, width: 20, height: 200 },
      { left: 780, top: 310, right: 800, bottom: 600, width: 20, height: 290 },
      { left: 740, top: 100, right: 760, bottom: 250, width: 20, height: 150 },
    ];

    const rotatedRange = {
      getClientRects: () => rotatedMultiLineRects as unknown as DOMRectList,
      getBoundingClientRect: () => ({
        left: 740,
        top: 100,
        right: 800,
        bottom: 600,
        width: 60,
        height: 500,
      }),
    } as unknown as Range;

    const boxes = calculateSelectionBoundingBoxes(rotatedRange, rotatedPageEl, 2, 90);
    expect(boxes).toHaveLength(2);
    expect(boxes[0]).toEqual([0.1, 0.2, 0.6, 0.22, 2]);
    expect(boxes[1]).toEqual([0.1, 0.24, 0.25, 0.26, 2]);
    expect(boxes[1][2]).toBeLessThan(boxes[0][2]);
  });

  it("test_pdf_page_canvas_and_bbox_layer_apply_rotationDeg_to_overlays_and_hit_testing", async () => {
    const canonicalBox: BoundingBox = [0.1765, 0.7542, 0.824, 0.8683, 1];
    const onHighlightClick = vi.fn();

    const mockPage: Partial<PDFPageProxy> = {
      getViewport: vi.fn(({ scale, rotation = 0 }: { scale: number; rotation?: number }) => {
        const swapped = rotation % 180 === 90;
        return {
          width: (swapped ? 800 : 600) * scale,
          height: (swapped ? 600 : 800) * scale,
          scale,
        };
      }) as unknown as PDFPageProxy["getViewport"],
      render: vi.fn().mockReturnValue({
        promise: Promise.resolve(),
        cancel: vi.fn(),
      }),
      getTextContent: vi.fn().mockResolvedValue({
        items: [
          { str: "Line A", transform: [1, 0, 0, 1, 72, 700], width: 100, height: 10 },
          { str: "Line B", transform: [1, 0, 0, 1, 72, 680], width: 100, height: 10 },
        ],
        styles: {},
      }),
    };

    const mockPdfDoc: Partial<PDFDocumentProxy> = {
      getPage: vi.fn().mockResolvedValue(mockPage as PDFPageProxy),
      numPages: 1,
    };

    const { container, rerender } = render(
      <PdfPageCanvas
        pdfDoc={mockPdfDoc as PDFDocumentProxy}
        pageNumber={1}
        zoomRatio={1.0}
        rotationDeg={90}
        fallbackDimensions={[600, 800]}
        activeBbox={canonicalBox}
        highlights={[
          {
            id: "hl-rot-1",
            page_number: 1,
            bounding_boxes: [canonicalBox],
            highlight_color: "amber",
            selected_text: "Rotated highlight test",
          },
        ]}
        onHighlightClick={onHighlightClick}
      />
    );

    // Synchronous dimension swap at 90°: 600x800 -> 800x600 immediately
    const pageEl = container.querySelector(".page") as HTMLElement;
    expect(pageEl.style.width).toBe("800px");
    expect(pageEl.style.height).toBe("600px");

    // Persistent highlight overlay uses 90° rotated percentages (jsdom strips trailing zeros)
    const persistentOverlay = screen.getByTestId("pdf-persistent-highlight");
    expect(persistentOverlay.style.left).toMatch(/%$/);
    expect(parseFloat(persistentOverlay.style.left)).toBeCloseTo(13.17, 4);
    expect(parseFloat(persistentOverlay.style.top)).toBeCloseTo(17.65, 4);
    expect(parseFloat(persistentOverlay.style.width)).toBeCloseTo(11.41, 4);
    expect(parseFloat(persistentOverlay.style.height)).toBeCloseTo(64.75, 4);

    // Active citation BboxHighlightLayer overlay uses 90° rotated percentages
    const citationOverlay = screen.getByTestId("grounded-bbox-overlay");
    expect(citationOverlay.style.left).toMatch(/%$/);
    expect(parseFloat(citationOverlay.style.left)).toBeCloseTo(13.17, 4);
    expect(parseFloat(citationOverlay.style.top)).toBeCloseTo(17.65, 4);
    expect(parseFloat(citationOverlay.style.width)).toBeCloseTo(11.41, 4);
    expect(parseFloat(citationOverlay.style.height)).toBeCloseTo(64.75, 4);

    // Hit-testing on rotated page container
    vi.spyOn(pageEl, "getBoundingClientRect").mockReturnValue({
      left: 0,
      top: 0,
      width: 800,
      height: 600,
      right: 800,
      bottom: 600,
      x: 0,
      y: 0,
      toJSON: () => ({}),
    });

    // Click at old unrotated center (nx=0.5, ny=0.81) -> should NOT hit at 90°
    fireEvent.click(pageEl, { clientX: 400, clientY: 486 });
    expect(onHighlightClick).not.toHaveBeenCalled();

    // Click inside 90° rotated box (nx=0.18 in [0.1317, 0.2458], ny=0.50 in [0.1765, 0.8240])
    fireEvent.click(pageEl, { clientX: 0.18 * 800, clientY: 0.5 * 600 });
    expect(onHighlightClick).toHaveBeenCalledTimes(1);
    const [clickedId, anchorRect] = onHighlightClick.mock.calls[0];
    expect(clickedId).toBe("hl-rot-1");
    expect(anchorRect.left).toBeCloseTo(0.1317 * 800, 1);
    expect(anchorRect.top).toBeCloseTo(0.1765 * 600, 1);

    // Ensure reading-order sort received unrotated width (600), not rotated width (800)
    await waitFor(() => {
      expect(sortReadingOrderSpy).toHaveBeenCalled();
    });
    expect(sortReadingOrderSpy.mock.calls[0][1]).toBe(600);

    // Now rerender at 180°
    onHighlightClick.mockClear();
    rerender(
      <PdfPageCanvas
        pdfDoc={mockPdfDoc as PDFDocumentProxy}
        pageNumber={1}
        zoomRatio={1.0}
        rotationDeg={180}
        fallbackDimensions={[600, 800]}
        activeBbox={canonicalBox}
        highlights={[
          {
            id: "hl-rot-1",
            page_number: 1,
            bounding_boxes: [canonicalBox],
            highlight_color: "amber",
            selected_text: "Rotated highlight test",
          },
        ]}
        onHighlightClick={onHighlightClick}
      />
    );

    expect(pageEl.style.width).toBe("600px");
    expect(pageEl.style.height).toBe("800px");

    const persistent180 = screen.getByTestId("pdf-persistent-highlight");
    expect(parseFloat(persistent180.style.left)).toBeCloseTo(17.6, 4);
    expect(parseFloat(persistent180.style.top)).toBeCloseTo(13.17, 4);
    expect(parseFloat(persistent180.style.width)).toBeCloseTo(64.75, 4);
    expect(parseFloat(persistent180.style.height)).toBeCloseTo(11.41, 4);

    const citation180 = screen.getByTestId("grounded-bbox-overlay");
    expect(parseFloat(citation180.style.left)).toBeCloseTo(17.6, 4);
    expect(parseFloat(citation180.style.top)).toBeCloseTo(13.17, 4);
    expect(parseFloat(citation180.style.width)).toBeCloseTo(64.75, 4);
    expect(parseFloat(citation180.style.height)).toBeCloseTo(11.41, 4);

    // Hit-testing at 180°
    vi.spyOn(pageEl, "getBoundingClientRect").mockReturnValue({
      left: 0,
      top: 0,
      width: 600,
      height: 800,
      right: 600,
      bottom: 800,
      x: 0,
      y: 0,
      toJSON: () => ({}),
    });
    fireEvent.click(pageEl, { clientX: 0.5 * 600, clientY: 0.19 * 800 });
    expect(onHighlightClick).toHaveBeenCalledTimes(1);
    expect(onHighlightClick.mock.calls[0][0]).toBe("hl-rot-1");
  });

  it("dismisses activeHighlightPopover when rotationDeg or zoomRatio changes in PdfCanvasViewer", async () => {
    const highlights = [
      {
        id: "hl-pop-1",
        page_number: 1,
        bounding_boxes: [[0.1, 0.2, 0.6, 0.3, 1] as BoundingBox],
        highlight_color: "amber" as const,
        selected_text: "Highlight for popover dismissal test",
        user_note: "Note body",
      },
    ];

    const { rerender } = render(
      <PdfCanvasViewer
        documentId="doc-pop-rot"
        fileUrl="/api/v1/documents/doc-pop-rot/file"
        currentPage={1}
        zoomRatio={1.0}
        rotationDeg={0}
        activeBbox={null}
        highlights={highlights}
      />
    );

    const overlay = await screen.findByTestId("pdf-persistent-highlight");
    fireEvent.click(overlay);
    expect(await screen.findByTestId("highlight-note-popover")).toBeInTheDocument();

    // Rotate 90° -> popover must dismiss
    await act(async () => {
      rerender(
        <PdfCanvasViewer
          documentId="doc-pop-rot"
          fileUrl="/api/v1/documents/doc-pop-rot/file"
          currentPage={1}
          zoomRatio={1.0}
          rotationDeg={90}
          activeBbox={null}
          highlights={highlights}
        />
      );
    });
    expect(screen.queryByTestId("highlight-note-popover")).not.toBeInTheDocument();

    // Re-open popover, then change zoomRatio -> popover must dismiss
    fireEvent.click(screen.getByTestId("pdf-persistent-highlight"));
    expect(await screen.findByTestId("highlight-note-popover")).toBeInTheDocument();

    await act(async () => {
      rerender(
        <PdfCanvasViewer
          documentId="doc-pop-rot"
          fileUrl="/api/v1/documents/doc-pop-rot/file"
          currentPage={1}
          zoomRatio={1.25}
          rotationDeg={90}
          activeBbox={null}
          highlights={highlights}
        />
      );
    });
    expect(screen.queryByTestId("highlight-note-popover")).not.toBeInTheDocument();
  });

  it("passes all per-line tight bounding boxes when saving a multi-line highlight in PdfCanvasViewer", async () => {
    const onSaveHighlightOrNote = vi.fn().mockResolvedValue(undefined);

    const { container } = render(
      <PdfCanvasViewer
        documentId="doc-multi-save"
        fileUrl="/api/v1/documents/doc-multi-save/file"
        currentPage={1}
        zoomRatio={1.0}
        rotationDeg={0}
        activeBbox={null}
        onSaveHighlightOrNote={onSaveHighlightOrNote}
      />
    );

    const pageEl = await waitFor(() => {
      const el = container.querySelector("#pdf-page-1 .page") as HTMLElement | null;
      expect(el).not.toBeNull();
      return el as HTMLElement;
    });

    vi.spyOn(pageEl, "getBoundingClientRect").mockReturnValue({
      left: 0,
      top: 0,
      width: 1000,
      height: 1000,
      right: 1000,
      bottom: 1000,
      x: 0,
      y: 0,
      toJSON: () => ({}),
    });

    const textLayer = pageEl.querySelector(".textLayer") as HTMLElement;
    const textNode = document.createTextNode("Multi-line selection across two lines");
    textLayer.appendChild(textNode);

    const mockRange = {
      startContainer: textNode,
      getClientRects: () =>
        [
          { left: 100, top: 200, right: 250, bottom: 220, width: 150, height: 20 },
          { left: 255, top: 200, right: 500, bottom: 220, width: 245, height: 20 },
          { left: 100, top: 230, right: 220, bottom: 250, width: 120, height: 20 },
        ] as unknown as DOMRectList,
      getBoundingClientRect: () => ({
        left: 100,
        top: 200,
        right: 500,
        bottom: 250,
        width: 400,
        height: 50,
      }),
    } as unknown as Range;

    const getSelectionSpy = vi.spyOn(window, "getSelection").mockReturnValue({
      toString: () => "Multi-line selection across two lines",
      rangeCount: 1,
      anchorNode: textNode,
      focusNode: textNode,
      getRangeAt: () => mockRange,
      removeAllRanges: vi.fn(),
    } as unknown as Selection);

    fireEvent.mouseUp(pageEl);

    const noteBtn = await screen.findByTestId("selection-add-note-btn");
    fireEvent.click(noteBtn);

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /^Highlight$/i }));
    });

    expect(onSaveHighlightOrNote).toHaveBeenCalledWith(
      expect.objectContaining({
        pageNumber: 1,
        bbox: [0.1, 0.2, 0.5, 0.25, 1],
        bboxes: [
          [0.1, 0.2, 0.5, 0.22, 1],
          [0.1, 0.23, 0.22, 0.25, 1],
        ],
      })
    );

    getSelectionSpy.mockRestore();
  });
});
