import { render, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import type { PDFDocumentProxy, PDFPageProxy } from "pdfjs-dist";
import { PdfPageCanvas } from "../components/PdfPageCanvas";
import { PdfCanvasViewer } from "../components/PdfCanvasViewer";
import { useReaderStore } from "../stores/useReaderStore";

// Mock pdfRenderQueue & getCachedPdfDocument
vi.mock("../lib/pdfRenderQueue", () => ({
  pdfRenderQueue: {
    enqueue: vi.fn((_id, _priority, execute) => execute(vi.fn())),
    cancel: vi.fn(),
  },
  getCachedPdfDocument: vi.fn().mockResolvedValue({
    numPages: 5,
    getPage: vi.fn().mockResolvedValue({
      getViewport: vi.fn().mockReturnValue({ width: 600, height: 800, scale: 1.0 }),
      render: vi.fn().mockReturnValue({ promise: Promise.resolve() }),
      getTextContent: vi.fn().mockResolvedValue({ items: [] }),
    }),
  }),
  clearCachedPdfDocument: vi.fn(),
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
      [{ isIntersecting: true, intersectionRatio: 1.0, target } as IntersectionObserverEntry],
      this as unknown as IntersectionObserver
    );
  });
  unobserve = vi.fn();
  disconnect = vi.fn();
}

describe("PdfPageCanvas Zero-Flicker Double Buffer & Navigation Isolation", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.IntersectionObserver = MockIntersectionObserver as unknown as typeof IntersectionObserver;
    useReaderStore.getState().resetReader();
  });

  it("keeps visible canvas backing bitmap untouched during pending zoom re-render (no white flash)", async () => {
    let resolveSecondRender!: () => void;
    let renderCall = 0;

    const mockPage: Partial<PDFPageProxy> = {
      getViewport: vi.fn(({ scale }: { scale: number }) => ({
        width: 600 * scale,
        height: 800 * scale,
        scale,
      })) as unknown as PDFPageProxy["getViewport"],
      render: vi.fn(() => {
        renderCall += 1;
        if (renderCall === 1) {
          return { promise: Promise.resolve(), cancel: vi.fn() } as unknown as ReturnType<
            PDFPageProxy["render"]
          >;
        }
        return {
          promise: new Promise<void>((res) => {
            resolveSecondRender = res;
          }),
          cancel: vi.fn(),
        } as unknown as ReturnType<PDFPageProxy["render"]>;
      }),
      getTextContent: vi.fn().mockResolvedValue({ items: [], styles: {} }),
    };

    const mockPdfDoc: Partial<PDFDocumentProxy> = {
      getPage: vi.fn().mockResolvedValue(mockPage as PDFPageProxy),
      numPages: 3,
    };

    const mockDrawImage = vi.fn();
    HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue({
      setTransform: vi.fn(),
      drawImage: mockDrawImage,
    }) as unknown as typeof HTMLCanvasElement.prototype.getContext;

    const { container, rerender } = render(
      <PdfPageCanvas
        pdfDoc={mockPdfDoc as PDFDocumentProxy}
        pageNumber={1}
        zoomRatio={1.0}
        rotationDeg={0}
        fallbackDimensions={[600, 800]}
      />
    );

    // Flush initial async render
    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });

    const visibleCanvas = container.querySelector("canvas") as HTMLCanvasElement;
    const widthChanges: number[] = [];
    let currentWidth = visibleCanvas.width;
    Object.defineProperty(visibleCanvas, "width", {
      configurable: true,
      get: () => currentWidth,
      set: (v: number) => {
        currentWidth = v;
        widthChanges.push(v);
      },
    });

    // Trigger zoom 1.0 -> 1.5
    rerender(
      <PdfPageCanvas
        pdfDoc={mockPdfDoc as PDFDocumentProxy}
        pageNumber={1}
        zoomRatio={1.5}
        rotationDeg={0}
        fallbackDimensions={[600, 800]}
      />
    );

    // Synchronously while zoom is adjusting, visible canvas bitmap must NOT be wiped!
    expect(widthChanges).toEqual([]);
    // Yet CSS size scales immediately at 0ms for smooth zoom feedback
    expect(visibleCanvas.style.width).toBe("900px");

    if (resolveSecondRender) {
      await act(async () => {
        resolveSecondRender();
        await Promise.resolve();
      });
    }
  });

  it("never triggers programmatic scrollTo on passive page updates unless explicit navigation occurs", async () => {
    const scrollToMock = vi.fn();
    Element.prototype.scrollTo = scrollToMock;

    const { rerender, unmount } = render(
      <PdfCanvasViewer
        documentId="doc-scroll-1"
        fileUrl="/sample.pdf"
        currentPage={1}
        navigationNonce={0}
        zoomRatio={1.0}
        rotationDeg={0}
        activeBbox={null}
      />
    );

    // Flush async getCachedPdfDocument so scrollContainer & page DOM nodes mount
    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });

    scrollToMock.mockClear();

    // Passive page update (same navigationNonce) must NOT hijack user scroll
    await act(async () => {
      rerender(
        <PdfCanvasViewer
          documentId="doc-scroll-1"
          fileUrl="/sample.pdf"
          currentPage={3}
          navigationNonce={0}
          zoomRatio={1.0}
          rotationDeg={0}
          activeBbox={null}
        />
      );
    });

    expect(scrollToMock).not.toHaveBeenCalled();

    // Explicit navigation (navigationNonce incremented, e.g. thumbnail/outline click) MUST scroll
    await act(async () => {
      rerender(
        <PdfCanvasViewer
          documentId="doc-scroll-1"
          fileUrl="/sample.pdf"
          currentPage={3}
          navigationNonce={1}
          zoomRatio={1.0}
          rotationDeg={0}
          activeBbox={null}
        />
      );
    });

    expect(scrollToMock).toHaveBeenCalled();

    unmount();
  });
});
