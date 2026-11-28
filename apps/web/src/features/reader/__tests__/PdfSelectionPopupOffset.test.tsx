import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, beforeAll } from "vitest";
import { PdfCanvasViewer } from "../components/PdfCanvasViewer";

vi.mock("@/hooks/useTheme", () => ({
  useTheme: () => ({ theme: "dark", isDark: true, toggleTheme: vi.fn() }),
}));

vi.mock("../lib/pdfRenderQueue", () => ({
  getCachedPdfDocument: vi.fn().mockResolvedValue({
    numPages: 3,
    getPage: vi.fn().mockResolvedValue({
      getViewport: () => ({ width: 600, height: 800, scale: 1 }),
      render: () => ({ promise: Promise.resolve(), cancel: vi.fn() }),
      getTextContent: vi.fn().mockResolvedValue({ items: [] }),
    }),
  }),
  clearCachedPdfDocument: vi.fn(),
  pdfRenderQueue: {
    enqueue: vi.fn().mockResolvedValue(undefined),
    cancel: vi.fn(),
  },
}));

describe("PdfCanvasViewer selection popup scroll offset & placement", () => {
  beforeAll(() => {
    if (typeof window !== "undefined" && !("IntersectionObserver" in window)) {
      class MockIntersectionObserver {
        observe = vi.fn();
        unobserve = vi.fn();
        disconnect = vi.fn();
      }
      vi.stubGlobal("IntersectionObserver", MockIntersectionObserver);
    }
  });

  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("accounts for scrollTop and scrollLeft when computing ScholarSelectionMenu coordinates", async () => {
    render(
      <PdfCanvasViewer
        documentId="doc-scroll-1"
        fileUrl="/api/v1/documents/doc-scroll-1/file"
        currentPage={2}
        zoomRatio={1}
        rotationDeg={0}
        activeBbox={null}
      />
    );

    await waitFor(() => {
      expect(document.getElementById("pdf-page-2")).toBeInTheDocument();
    });

    const pageEl = document.getElementById("pdf-page-2")!;
    const scrollContainer = pageEl.closest(".overflow-y-auto") as HTMLElement;
    expect(scrollContainer).toBeTruthy();

    Object.defineProperty(scrollContainer, "scrollTop", { value: 1200, configurable: true });
    Object.defineProperty(scrollContainer, "scrollLeft", { value: 40, configurable: true });
    Object.defineProperty(scrollContainer, "scrollWidth", { value: 1000, configurable: true });
    scrollContainer.getBoundingClientRect = () =>
      ({ left: 100, top: 80, right: 900, bottom: 780, width: 800, height: 700, x: 100, y: 80, toJSON: () => ({}) }) as DOMRect;
    pageEl.getBoundingClientRect = () =>
      ({ left: 150, top: 200, right: 750, bottom: 1000, width: 600, height: 800, x: 150, y: 200, toJSON: () => ({}) }) as DOMRect;

    const textNode = document.createTextNode("Attention Is All You Need selected text");
    pageEl.appendChild(textNode);

    const mockRange = {
      startContainer: textNode,
      endContainer: textNode,
      getBoundingClientRect: () =>
        ({ left: 260, top: 300, right: 460, bottom: 320, width: 200, height: 20, x: 260, y: 300, toJSON: () => ({}) }) as DOMRect,
      getClientRects: () => [],
    } as unknown as Range;

    vi.spyOn(window, "getSelection").mockReturnValue({
      toString: () => "Attention Is All You Need selected text",
      anchorNode: textNode,
      focusNode: textNode,
      rangeCount: 1,
      getRangeAt: () => mockRange,
      removeAllRanges: vi.fn(),
    } as unknown as Selection);

    await act(async () => {
      fireEvent.mouseUp(scrollContainer);
    });

    const menu = screen.getByTestId("scholar-selection-menu");
    // y must include scrollTop (1200) + (rect.top 300 - containerRect.top 80) - 8 = 1412px
    expect(menu.style.top).toBe("1412px");
    // x includes scrollLeft (40) + (260 - 100) + 200/2 = 300px
    expect(menu.style.left).toBe("300px");
  });

  it("triggers selection menu when mouseup fires on document right outside the scroll margin and flips placement near top edge", async () => {
    render(
      <PdfCanvasViewer
        documentId="doc-scroll-2"
        fileUrl="/api/v1/documents/doc-scroll-2/file"
        currentPage={1}
        zoomRatio={1}
        rotationDeg={0}
        activeBbox={null}
      />
    );

    await waitFor(() => {
      expect(document.getElementById("pdf-page-1")).toBeInTheDocument();
    });

    const pageEl = document.getElementById("pdf-page-1")!;
    const scrollContainer = pageEl.closest(".overflow-y-auto") as HTMLElement;
    Object.defineProperty(scrollContainer, "scrollTop", { value: 500, configurable: true });
    Object.defineProperty(scrollContainer, "scrollWidth", { value: 900, configurable: true });
    scrollContainer.getBoundingClientRect = () =>
      ({ left: 50, top: 100, right: 850, bottom: 700, width: 800, height: 600, x: 50, y: 100, toJSON: () => ({}) }) as DOMRect;

    const textNode = document.createTextNode("Near top edge selected text");
    pageEl.appendChild(textNode);

    const mockRange = {
      startContainer: textNode,
      endContainer: textNode,
      getBoundingClientRect: () =>
        // 115 - 100 = 15px from top (< 56px), should flip placement below selection
        ({ left: 200, top: 115, right: 360, bottom: 135, width: 160, height: 20, x: 200, y: 115, toJSON: () => ({}) }) as DOMRect,
      getClientRects: () => [],
    } as unknown as Range;

    vi.spyOn(window, "getSelection").mockReturnValue({
      toString: () => "Near top edge selected text",
      anchorNode: textNode,
      focusNode: textNode,
      rangeCount: 1,
      getRangeAt: () => mockRange,
      removeAllRanges: vi.fn(),
    } as unknown as Selection);

    await act(async () => {
      fireEvent.mouseUp(document.body);
    });

    const menu = screen.getByTestId("scholar-selection-menu");
    // Placed below selection: scrollTop (500) + (rect.bottom 135 - containerTop 100) + 8 = 543px
    expect(menu.style.top).toBe("543px");
    expect(menu.className).not.toContain("-translate-y-full");
  });
});
