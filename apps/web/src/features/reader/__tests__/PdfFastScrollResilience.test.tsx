import { render, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import type { PDFDocumentProxy, PDFPageProxy } from "pdfjs-dist";
import { PdfPageCanvas } from "../components/PdfPageCanvas";
import { pdfRenderQueue } from "../lib/pdfRenderQueue";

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
      [{ isIntersecting: true, intersectionRatio: 1.0, target } as IntersectionObserverEntry],
      this as unknown as IntersectionObserver
    );
  });
  unobserve = vi.fn();
  disconnect = vi.fn();
}

describe("PdfPageCanvas fast-scroll GPU resilience & first-render double-buffering", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.IntersectionObserver = MockIntersectionObserver as unknown as typeof IntersectionObserver;
  });

  it("double-buffers even the FIRST render onto an offscreen canvas so fast scrolling never exposes a half-painted canvas, and avoids forcing 30 simultaneous will-change GPU layers", async () => {
    let resolveRender!: () => void;

    const mockPage: Partial<PDFPageProxy> = {
      getViewport: vi.fn(({ scale }: { scale: number }) => ({
        width: 600 * scale,
        height: 800 * scale,
        scale,
      })) as unknown as PDFPageProxy["getViewport"],
      render: vi.fn(() => ({
        promise: new Promise<void>((res) => {
          resolveRender = res;
        }),
        cancel: vi.fn(),
      })) as unknown as PDFPageProxy["render"],
      getTextContent: vi.fn().mockResolvedValue({ items: [], styles: {} }),
    };

    const mockPdfDoc: Partial<PDFDocumentProxy> = {
      getPage: vi.fn().mockResolvedValue(mockPage as PDFPageProxy),
      numPages: 30,
    };

    const contexts = new WeakMap<HTMLCanvasElement, Record<string, unknown>>();
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockImplementation(function (
      this: HTMLCanvasElement
    ) {
      let ctx = contexts.get(this);
      if (!ctx) {
        ctx = {
          canvas: this,
          setTransform: vi.fn(),
          fillRect: vi.fn(),
          drawImage: vi.fn(),
        };
        contexts.set(this, ctx);
      }
      return ctx as unknown as RenderingContext;
    });

    const { container } = render(
      <PdfPageCanvas
        pdfDoc={mockPdfDoc as PDFDocumentProxy}
        pageNumber={9}
        zoomRatio={1.0}
        rotationDeg={0}
        colorTheme="dark"
        fallbackDimensions={[600, 800]}
      />
    );

    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });

    const pageWrapper = container.querySelector("#pdf-page-9") as HTMLElement;
    expect(pageWrapper.className).not.toContain("will-change:transform");

    const visibleCanvas = container.querySelector("canvas") as HTMLCanvasElement;
    // Render target passed to PDF.js on FIRST render must be an offscreen canvas, NOT the visible DOM canvas!
    const renderArg = vi.mocked(mockPage.render!).mock.calls[0]?.[0] as {
      canvas?: HTMLCanvasElement;
    };
    expect(renderArg.canvas).toBeDefined();
    expect(renderArg.canvas).not.toBe(visibleCanvas);

    // Complete offscreen render -> swaps atomically via visibleCtx.drawImage
    await act(async () => {
      resolveRender();
      await Promise.resolve();
      await Promise.resolve();
    });

    const visibleCtx = contexts.get(visibleCanvas) as { drawImage: ReturnType<typeof vi.fn> };
    expect(visibleCtx.drawImage).toHaveBeenCalledTimes(1);
  });

  it("reprioritizes queued pages dynamically via pdfRenderQueue.updatePriority so the destination page renders before intermediate scrolled-past pages", async () => {
    const executionOrder: string[] = [];
    const gates: Array<() => void> = [];

    const makeBlockingTask = (label: string) => () =>
      new Promise<void>((res) => {
        executionOrder.push(label);
        gates.push(res);
      });

    // Fill the 3 concurrent slots with pages 1, 2, 3
    const p1 = pdfRenderQueue.enqueue("test-p1", 0, makeBlockingTask("p1"));
    const p2 = pdfRenderQueue.enqueue("test-p2", 1, makeBlockingTask("p2"));
    const p3 = pdfRenderQueue.enqueue("test-p3", 2, makeBlockingTask("p3"));

    // Queue intermediate page 4 (priority 3) and far page 10 (initially priority 9)
    const p4 = pdfRenderQueue.enqueue("test-p4", 3, async () => {
      executionOrder.push("p4");
    });
    const p10 = pdfRenderQueue.enqueue("test-p10", 9, async () => {
      executionOrder.push("p10");
    });

    // User flings scroll directly to page 10 -> updatePriority promotes test-p10 to 0!
    pdfRenderQueue.updatePriority("test-p10", 0);
    pdfRenderQueue.updatePriority("test-p4", 6);

    // Release slots
    gates.forEach((g) => g());
    await Promise.all([p1, p2, p3, p4, p10]);

    // p10 MUST execute BEFORE p4!
    expect(executionOrder.indexOf("p10")).toBeLessThan(executionOrder.indexOf("p4"));
  });
});
