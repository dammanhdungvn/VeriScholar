import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, waitFor, act } from "@testing-library/react";
import type { PDFDocumentProxy, PDFPageProxy } from "pdfjs-dist";
import { PdfPageCanvas, resolveEffectiveDpr } from "../PdfPageCanvas";

vi.mock("../../lib/pdfRenderQueue", () => ({
  pdfRenderQueue: {
    enqueue: vi.fn((_id, _priority, execute) => execute(vi.fn())),
    cancel: vi.fn(),
  },
  runWhenIdle: vi.fn((cb) => {
    cb();
    return vi.fn();
  }),
}));

vi.mock("../../lib/pdfjs-init", () => ({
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

describe("PdfPageCanvas browser zoom-out stability", () => {
  const originalDprDescriptor = Object.getOwnPropertyDescriptor(window, "devicePixelRatio");
  const originalMatchMedia = window.matchMedia;
  const originalIntersectionObserver = window.IntersectionObserver;
  const originalGetContext = HTMLCanvasElement.prototype.getContext;

  const setDevicePixelRatio = (value: number) => {
    Object.defineProperty(window, "devicePixelRatio", {
      configurable: true,
      writable: true,
      value,
    });
  };

  beforeEach(() => {
    vi.clearAllMocks();
    window.IntersectionObserver =
      MockIntersectionObserver as unknown as typeof IntersectionObserver;
  });

  afterEach(() => {
    if (originalDprDescriptor) {
      Object.defineProperty(window, "devicePixelRatio", originalDprDescriptor);
    } else {
      delete (window as unknown as { devicePixelRatio?: number }).devicePixelRatio;
    }
    window.matchMedia = originalMatchMedia;
    window.IntersectionObserver = originalIntersectionObserver;
    HTMLCanvasElement.prototype.getContext = originalGetContext;
  });

  it("clamps dpr floor to 1 when browser is zoomed out (<100%) and cap to 2", () => {
    expect(resolveEffectiveDpr(0.7)).toBe(1);
    expect(resolveEffectiveDpr(0.5)).toBe(1);
    expect(resolveEffectiveDpr(undefined)).toBe(1);
    expect(resolveEffectiveDpr(1.5)).toBe(1.5);
    expect(resolveEffectiveDpr(3)).toBe(2);
  });

  it("pre-fills white canvas, uses PDF.js native transform, and keeps bg-white on .page in dark mode", async () => {
    setDevicePixelRatio(0.7);

    const callOrder: string[] = [];
    let fillStyleAtFillRect: string | undefined;
    let currentFillStyle = "";

    const mockCtx = {
      setTransform: vi.fn(() => {
        callOrder.push("setTransform");
      }),
      fillRect: vi.fn(() => {
        fillStyleAtFillRect = currentFillStyle;
        callOrder.push("fillRect");
      }),
      drawImage: vi.fn(),
      get fillStyle() {
        return currentFillStyle;
      },
      set fillStyle(val: string) {
        currentFillStyle = val;
      },
    };

    HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue(
      mockCtx
    ) as unknown as typeof HTMLCanvasElement.prototype.getContext;

    const mockRender = vi.fn(() => {
      callOrder.push("page.render");
      return {
        promise: Promise.resolve(),
        cancel: vi.fn(),
      };
    });

    const mockPage: Partial<PDFPageProxy> = {
      getViewport: vi.fn(({ scale }: { scale: number }) => ({
        width: 600 * scale,
        height: 800 * scale,
        scale,
      })) as unknown as PDFPageProxy["getViewport"],
      render: mockRender as unknown as PDFPageProxy["render"],
      getTextContent: vi.fn().mockResolvedValue({ items: [], styles: {} }),
    };

    const mockPdfDoc: Partial<PDFDocumentProxy> = {
      getPage: vi.fn().mockResolvedValue(mockPage as PDFPageProxy),
      numPages: 1,
    };

    const { container, unmount } = render(
      <PdfPageCanvas
        pdfDoc={mockPdfDoc as PDFDocumentProxy}
        pageNumber={1}
        zoomRatio={1}
        rotationDeg={0}
        colorTheme="dark"
      />
    );

    await waitFor(() => {
      expect(mockRender).toHaveBeenCalledTimes(1);
    });

    const canvas = container.querySelector("canvas") as HTMLCanvasElement;
    expect(canvas.width).toBe(600);
    expect(canvas.height).toBe(800);

    expect(mockCtx.setTransform).toHaveBeenCalledWith(1, 0, 0, 1, 0, 0);
    expect(fillStyleAtFillRect).toBe("#ffffff");
    expect(mockCtx.fillRect).toHaveBeenCalledWith(0, 0, 600, 800);
    expect(callOrder.slice(0, 3)).toEqual(["setTransform", "fillRect", "page.render"]);

    expect(mockRender).toHaveBeenCalledWith(
      expect.objectContaining({
        canvasContext: mockCtx,
        canvas: expect.any(HTMLCanvasElement),
        transform: undefined,
      })
    );

    const pageEl = container.querySelector(".page") as HTMLElement;
    expect(pageEl).toHaveClass("bg-[#171614]");
    expect(canvas.className).toContain("invert-[0.92]");

    unmount();

    // Verify native PDF.js transform when effective dpr === 1.5
    setDevicePixelRatio(1.5);
    mockRender.mockClear();

    const { container: containerHiDpi } = render(
      <PdfPageCanvas
        pdfDoc={mockPdfDoc as PDFDocumentProxy}
        pageNumber={1}
        zoomRatio={1}
        rotationDeg={0}
        colorTheme="dark"
      />
    );

    await waitFor(() => {
      expect(mockRender).toHaveBeenCalledTimes(1);
    });

    const hiDpiCanvas = containerHiDpi.querySelector("canvas") as HTMLCanvasElement;
    expect(hiDpiCanvas.width).toBe(900);
    expect(hiDpiCanvas.height).toBe(1200);
    expect(mockRender).toHaveBeenCalledWith(
      expect.objectContaining({
        transform: [1.5, 0, 0, 1.5, 0, 0],
      })
    );
  });

  it("re-renders when window.devicePixelRatio changes via matchMedia resolution event", async () => {
    setDevicePixelRatio(1);

    const activeMediaListeners = new Map<string, Set<() => void>>();
    window.matchMedia = vi.fn((query: string) => {
      const queryListeners = new Set<() => void>();
      activeMediaListeners.set(query, queryListeners);
      return {
        matches: true,
        media: query,
        onchange: null,
        addListener: vi.fn(),
        removeListener: vi.fn(),
        addEventListener: vi.fn((event: string, cb: () => void) => {
          if (event === "change") {
            queryListeners.add(cb);
          }
        }),
        removeEventListener: vi.fn((event: string, cb: () => void) => {
          if (event === "change") {
            queryListeners.delete(cb);
          }
        }),
        dispatchEvent: vi.fn(),
      };
    }) as unknown as typeof window.matchMedia;

    const mockCtx = {
      setTransform: vi.fn(),
      fillRect: vi.fn(),
      drawImage: vi.fn(),
      fillStyle: "",
    };

    HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue(
      mockCtx
    ) as unknown as typeof HTMLCanvasElement.prototype.getContext;

    const mockRender = vi.fn(() => ({
      promise: Promise.resolve(),
      cancel: vi.fn(),
    }));

    const mockPage: Partial<PDFPageProxy> = {
      getViewport: vi.fn(({ scale }: { scale: number }) => ({
        width: 600 * scale,
        height: 800 * scale,
        scale,
      })) as unknown as PDFPageProxy["getViewport"],
      render: mockRender as unknown as PDFPageProxy["render"],
      getTextContent: vi.fn().mockResolvedValue({ items: [], styles: {} }),
    };

    const mockPdfDoc: Partial<PDFDocumentProxy> = {
      getPage: vi.fn().mockResolvedValue(mockPage as PDFPageProxy),
      numPages: 1,
    };

    render(
      <PdfPageCanvas
        pdfDoc={mockPdfDoc as PDFDocumentProxy}
        pageNumber={1}
        zoomRatio={1}
        rotationDeg={0}
      />
    );

    await waitFor(() => {
      expect(mockRender).toHaveBeenCalledTimes(1);
    });
    expect(mockRender).toHaveBeenLastCalledWith(
      expect.objectContaining({
        transform: undefined,
      })
    );

    await act(async () => {
      setDevicePixelRatio(1.5);
      const initialListeners = Array.from(activeMediaListeners.get("(resolution: 1dppx)") ?? []);
      initialListeners.forEach((cb) => cb());
    });

    await waitFor(() => {
      expect(mockRender).toHaveBeenCalledTimes(2);
    });

    expect(mockRender).toHaveBeenLastCalledWith(
      expect.objectContaining({
        transform: [1.5, 0, 0, 1.5, 0, 0],
      })
    );
  });
});
