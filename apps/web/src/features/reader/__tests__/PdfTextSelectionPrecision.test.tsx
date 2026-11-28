import { render, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import type { PDFDocumentProxy, PDFPageProxy } from "pdfjs-dist";
import { sortTextContentItemsReadingOrder } from "../lib/text-layer-order";
import { PdfPageCanvas } from "../components/PdfPageCanvas";

const { capturedTextContentSources } = vi.hoisted(() => ({
  capturedTextContentSources: [] as Array<{ items?: Array<{ str?: string }> }>,
}));

vi.mock("../lib/pdfRenderQueue", () => ({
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
      private textContentSource: { items?: Array<{ str?: string }> };
      private container: HTMLElement;
      constructor(opts: {
        textContentSource: { items?: Array<{ str?: string }> };
        container: HTMLElement;
      }) {
        this.textContentSource = opts.textContentSource;
        this.container = opts.container;
        capturedTextContentSources.push(opts.textContentSource);
      }
      render = vi.fn().mockImplementation(async () => {
        for (const item of this.textContentSource.items ?? []) {
          const span = document.createElement("span");
          span.textContent = item.str ?? "";
          this.container.appendChild(span);
        }
      });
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

interface MockTextItem {
  str: string;
  transform: number[];
  width?: number;
  height?: number;
}

function makeItem(str: string, x: number, y: number, width = 120, height = 10): MockTextItem {
  return {
    str,
    transform: [1, 0, 0, 1, x, y],
    width,
    height,
  };
}

describe("PDF.js Text Selection Precision (Reading Order & endOfContent Lock)", () => {
  beforeEach(() => {
    capturedTextContentSources.length = 0;
  });

  it("test_sortTextContentItemsReadingOrder_places_bottom_footnote_after_abstract", () => {
    // Raw LaTeX PDF stream order where bottom footnote appears BEFORE Abstract and Title
    const rawItems: MockTextItem[] = [
      makeItem("*Equal contribution", 72, 120, 220),
      makeItem("Abstract", 260, 650, 80),
      makeItem("Attention Is All You Need", 140, 750, 320),
    ];

    const sorted = sortTextContentItemsReadingOrder(rawItems, 612);

    expect(sorted.map((item) => item.str)).toEqual([
      "Attention Is All You Need",
      "Abstract",
      "*Equal contribution",
    ]);
    // Must not mutate original array
    expect(rawItems.map((item) => item.str)).toEqual([
      "*Equal contribution",
      "Abstract",
      "Attention Is All You Need",
    ]);
  });

  it("test_sortTextContentItemsReadingOrder_preserves_two_column_order", () => {
    const pageWidth = 612;
    const rawItems: MockTextItem[] = [
      // Bottom full-width footnote emitted early in stream
      makeItem("*Equal contribution. Listing order is random.", 72, 80, 440),
      // Interleaved right and left column items out of visual order
      makeItem("R2", 320, 560, 200),
      makeItem("L3", 72, 540, 200),
      makeItem("R1", 320, 580, 200),
      makeItem("L1", 72, 580, 200),
      makeItem("R5", 320, 500, 200),
      makeItem("L6", 72, 480, 200),
      makeItem("R4", 320, 520, 200),
      makeItem("L2", 72, 560, 200),
      makeItem("R6", 320, 480, 200),
      makeItem("L4", 72, 520, 200),
      makeItem("R3", 320, 540, 200),
      makeItem("L5", 72, 500, 200),
      // Full-width top header emitted last in stream
      makeItem("Two-Column Paper Title", 72, 740, 460),
    ];

    const sorted = sortTextContentItemsReadingOrder(rawItems, pageWidth);

    expect(sorted.map((item) => item.str)).toEqual([
      "Two-Column Paper Title",
      "L1",
      "L2",
      "L3",
      "L4",
      "L5",
      "L6",
      "R1",
      "R2",
      "R3",
      "R4",
      "R5",
      "R6",
      "*Equal contribution. Listing order is random.",
    ]);
  });

  it("groups superscripts within 4pt vertical bucket on the same line left-to-right and handles missing transforms safely", () => {
    const sameLineItems: MockTextItem[] = [
      makeItem("1", 195, 701.5, 6),
      makeItem("Ashish Vaswani", 72, 700, 120),
    ];
    expect(sortTextContentItemsReadingOrder(sameLineItems, 612).map((i) => i.str)).toEqual([
      "Ashish Vaswani",
      "1",
    ]);

    const noTransformItems = [{ str: "First" }, { str: "Second" }];
    expect(sortTextContentItemsReadingOrder(noTransformItems, 612).map((i) => i.str)).toEqual([
      "First",
      "Second",
    ]);
  });

  it("test_pdf_page_canvas_appends_endOfContent_and_toggles_selecting_class", async () => {
    const rawItems = [
      makeItem("*Equal contribution", 72, 120, 220),
      makeItem("Abstract", 260, 650, 80),
      makeItem("Title", 200, 750, 180),
    ];

    const mockPage: Partial<PDFPageProxy> = {
      getViewport: vi.fn(({ scale }: { scale: number }) => ({
        width: 612 * scale,
        height: 792 * scale,
        scale,
      })) as unknown as PDFPageProxy["getViewport"],
      render: vi.fn().mockReturnValue({
        promise: Promise.resolve(),
        cancel: vi.fn(),
      }),
      getTextContent: vi.fn().mockResolvedValue({
        items: rawItems,
        styles: {},
      }),
    };

    const mockPdfDoc: Partial<PDFDocumentProxy> = {
      getPage: vi.fn().mockResolvedValue(mockPage as PDFPageProxy),
      numPages: 1,
    };

    const { container, unmount } = render(
      <PdfPageCanvas
        pdfDoc={mockPdfDoc as PDFDocumentProxy}
        pageNumber={1}
        zoomRatio={1.0}
        rotationDeg={0}
      />
    );

    const textLayer = container.querySelector(".textLayer") as HTMLElement;
    expect(textLayer).not.toBeNull();
    expect(textLayer.className).toContain("select-none");
    expect(textLayer.className).not.toContain("select-text");

    await waitFor(() => {
      expect(textLayer.querySelector(".endOfContent")).not.toBeNull();
    });

    // Verify TextLayer received visual-reading-order items
    expect(capturedTextContentSources.length).toBeGreaterThan(0);
    expect(
      capturedTextContentSources[capturedTextContentSources.length - 1].items?.map((i) => i.str)
    ).toEqual(["Title", "Abstract", "*Equal contribution"]);

    const endOfContent = textLayer.querySelector(".endOfContent") as HTMLElement;
    expect(textLayer.classList.contains("selecting")).toBe(false);
    expect(endOfContent.classList.contains("active")).toBe(false);

    // Mousedown on .textLayer activates selection lock
    fireEvent.mouseDown(textLayer);
    expect(textLayer.classList.contains("selecting")).toBe(true);
    expect(endOfContent.classList.contains("active")).toBe(true);

    // Mouseup on window releases selection lock
    fireEvent.mouseUp(window);
    expect(textLayer.classList.contains("selecting")).toBe(false);
    expect(endOfContent.classList.contains("active")).toBe(false);

    // Collapsed selectionchange removes lock if somehow active while not dragging
    textLayer.classList.add("selecting");
    endOfContent.classList.add("active");
    const selSpy = vi.spyOn(window, "getSelection").mockReturnValue({
      isCollapsed: true,
      toString: () => "",
    } as unknown as Selection);
    fireEvent(document, new Event("selectionchange"));
    expect(textLayer.classList.contains("selecting")).toBe(false);
    expect(endOfContent.classList.contains("active")).toBe(false);
    selSpy.mockRestore();

    unmount();
  });

  it("emits optional anchorRect as 2nd argument to onHighlightClick on page hit-test and overlay click", () => {
    const onHighlightClick = vi.fn();

    const { container } = render(
      <PdfPageCanvas
        pageNumber={2}
        zoomRatio={1.0}
        rotationDeg={0}
        fallbackDimensions={[600, 800]}
        highlights={[
          {
            id: "hl-42",
            page_number: 2,
            bounding_boxes: [[0.1, 0.25, 0.6, 0.35, 2]],
            highlight_color: "sky",
            selected_text: "Attention mechanism",
          },
        ]}
        onHighlightClick={onHighlightClick}
      />
    );

    const pageEl = container.querySelector(".page") as HTMLElement;
    vi.spyOn(pageEl, "getBoundingClientRect").mockReturnValue({
      left: 100,
      top: 50,
      width: 600,
      height: 800,
      right: 700,
      bottom: 850,
      x: 100,
      y: 50,
      toJSON: () => ({}),
    });

    // Click inside bbox on page container (nx = (220 - 100) / 600 = 0.2, ny = (290 - 50) / 800 = 0.3)
    fireEvent.click(pageEl, { clientX: 220, clientY: 290 });
    expect(onHighlightClick).toHaveBeenCalledTimes(1);
    const [pageClickId, pageClickRect] = onHighlightClick.mock.calls[0];
    expect(pageClickId).toBe("hl-42");
    expect(pageClickRect.left).toBeCloseTo(160, 5);
    expect(pageClickRect.top).toBeCloseTo(250, 5);
    expect(pageClickRect.width).toBeCloseTo(300, 5);
    expect(pageClickRect.height).toBeCloseTo(80, 5);
    expect(pageClickRect.pageNumber).toBe(2);

    // Click directly on highlight overlay element
    onHighlightClick.mockClear();
    const overlayEl = container.querySelector('[data-testid="pdf-persistent-highlight"]') as HTMLElement;
    vi.spyOn(overlayEl, "getBoundingClientRect").mockReturnValue({
      left: 160,
      top: 250,
      width: 300,
      height: 80,
      right: 460,
      bottom: 330,
      x: 160,
      y: 250,
      toJSON: () => ({}),
    });
    fireEvent.click(overlayEl);
    expect(onHighlightClick).toHaveBeenCalledWith("hl-42", {
      left: 160,
      top: 250,
      width: 300,
      height: 80,
      pageNumber: 2,
    });
  });
});
