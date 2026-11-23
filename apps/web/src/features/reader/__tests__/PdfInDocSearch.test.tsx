import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import type { PDFDocumentProxy, PDFPageProxy } from "pdfjs-dist";
import { ViewportControls } from "../components/ViewportControls";
import { PdfCanvasViewer } from "../components/PdfCanvasViewer";
import { PdfPageCanvas } from "../components/PdfPageCanvas";
import { useReaderStore } from "../stores/useReaderStore";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";
import type { BoundingBox } from "@/types/api";

const mockPageTexts: Record<number, string[]> = {
  1: ["Transformer uses attention mechanism."],
  2: ["Attention is all you need and attention scales."],
};

const { mockGetPage, mockPdfDoc } = vi.hoisted(() => {
  const getPage = vi.fn(async (pageNumber: number) => {
    const strings = mockPageTexts[pageNumber] ?? ["Empty page"];
    return {
      getViewport: vi.fn().mockReturnValue({ width: 600, height: 800, scale: 1.0 }),
      render: vi.fn().mockReturnValue({ promise: Promise.resolve(), cancel: vi.fn() }),
      getTextContent: vi.fn().mockResolvedValue({
        items: strings.map((str) => ({ str })),
        styles: {},
      }),
    } as unknown as PDFPageProxy;
  });

  const pdfDoc = {
    numPages: 2,
    getPage,
  } as unknown as PDFDocumentProxy;

  return { mockGetPage: getPage, mockPdfDoc: pdfDoc };
});

vi.mock("../lib/pdfRenderQueue", () => ({
  pdfRenderQueue: {
    enqueue: vi.fn((_id, _priority, execute) => execute(vi.fn())),
    cancel: vi.fn(),
  },
  getCachedPdfDocument: vi.fn().mockResolvedValue(mockPdfDoc),
  clearCachedPdfDocument: vi.fn(),
  runWhenIdle: vi.fn((cb) => {
    cb();
    return vi.fn();
  }),
}));

vi.mock("../lib/pdfjs-init", () => ({
  pdfjsLib: {
    TextLayer: class {
      private textContentSource: { items?: Array<{ str: string }> };
      private container: HTMLElement;
      constructor(opts: {
        textContentSource: { items?: Array<{ str: string }> };
        container: HTMLElement;
      }) {
        this.textContentSource = opts.textContentSource;
        this.container = opts.container;
      }
      render = vi.fn().mockImplementation(async () => {
        for (const item of this.textContentSource.items ?? []) {
          const span = document.createElement("span");
          span.textContent = item.str;
          this.container.appendChild(span);
        }
      });
    },
  },
}));

class MockIntersectionObserver {
  callback: IntersectionObserverCallback;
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
  takeRecords = vi.fn().mockReturnValue([]);
  root = null;
  rootMargin = "";
  thresholds = [0];
  constructor(callback: IntersectionObserverCallback) {
    this.callback = callback;
  }
}

window.IntersectionObserver = MockIntersectionObserver as unknown as typeof IntersectionObserver;

HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue({
  setTransform: vi.fn(),
  fillRect: vi.fn(),
  drawImage: vi.fn(),
}) as unknown as typeof HTMLCanvasElement.prototype.getContext;

describe("In-PDF Search (Ctrl+F & ViewportControls)", () => {
  beforeEach(async () => {
    vi.clearAllMocks();
    mockGetPage.mockImplementation(async (pageNumber: number) => {
      const strings = mockPageTexts[pageNumber] ?? ["Empty page"];
      return {
        getViewport: vi.fn().mockReturnValue({ width: 600, height: 800, scale: 1.0 }),
        render: vi.fn().mockReturnValue({ promise: Promise.resolve(), cancel: vi.fn() }),
        getTextContent: vi.fn().mockResolvedValue({
          items: strings.map((str) => ({ str })),
          styles: {},
        }),
      } as unknown as PDFPageProxy;
    });
    const { getCachedPdfDocument } = await import("../lib/pdfRenderQueue");
    vi.mocked(getCachedPdfDocument).mockResolvedValue(mockPdfDoc);
    useReaderStore.getState().resetReader();
    useReaderStore.setState({
      activeDocumentId: "doc-search-1",
      openDocumentIds: ["doc-search-1"],
      currentPage: 1,
      totalPages: 2,
    });
    useDashboardStore.getState().setActiveBbox(null);
  });

  it("renders Search button in ViewportControls and triggers onToggleSearch", () => {
    const onToggleSearch = vi.fn();
    render(
      <ViewportControls
        currentPage={1}
        totalPages={2}
        zoomRatio={1}
        onPageChange={vi.fn()}
        onZoomIn={vi.fn()}
        onZoomOut={vi.fn()}
        onResetZoom={vi.fn()}
        onRotate={vi.fn()}
        isSearchOpen={false}
        onToggleSearch={onToggleSearch}
      />
    );

    const searchBtn = screen.getByRole("button", { name: "Search in PDF" });
    expect(searchBtn).toHaveAttribute("title", "Search in PDF (Ctrl+F)");
    fireEvent.click(searchBtn);
    expect(onToggleSearch).toHaveBeenCalledTimes(1);
  });

  it("opens on Ctrl+F, searches across multi-page text content, navigates Next/Prev matches, and closes on Escape without clearing activeBbox", async () => {
    const mockBbox: BoundingBox = [0.1, 0.2, 0.5, 0.4, 1];
    const onClearHighlight = vi.fn();
    useDashboardStore.getState().setActiveBbox(mockBbox);

    render(
      <PdfCanvasViewer
        documentId="doc-search-1"
        fileUrl="/search-test.pdf"
        currentPage={1}
        zoomRatio={1}
        rotationDeg={0}
        activeBbox={mockBbox}
        onClearHighlight={onClearHighlight}
      />
    );

    // Wait for pdfDoc load
    await waitFor(() => {
      expect(screen.queryByTestId("pdf-search-bar")).not.toBeInTheDocument();
    });

    // Open search via Ctrl+F
    act(() => {
      window.dispatchEvent(
        new KeyboardEvent("keydown", { key: "f", ctrlKey: true, cancelable: true })
      );
    });

    const searchBar = await screen.findByTestId("pdf-search-bar");
    expect(searchBar).toBeInTheDocument();

    const input = screen.getByPlaceholderText("Search in PDF...");
    expect(document.activeElement).toBe(input);

    // Type "attention" -> matches 1 on page 1 + 2 on page 2 = 3 matches
    fireEvent.change(input, { target: { value: "attention" } });

    await waitFor(() => {
      expect(screen.getByTestId("pdf-search-counter")).toHaveTextContent("1 / 3");
    });
    expect(screen.getByTestId("pdf-search-counter")).not.toHaveClass("font-mono");
    expect(screen.getByTestId("pdf-search-counter")).toHaveClass("tabular-nums");

    // Next match (Enter or button) -> moves to 2 / 3 on page 2
    fireEvent.keyDown(input, { key: "Enter" });
    await waitFor(() => {
      expect(screen.getByTestId("pdf-search-counter")).toHaveTextContent("2 / 3");
      expect(useReaderStore.getState().currentPage).toBe(2);
    });

    // Next button -> 3 / 3 on page 2
    const nextBtn = screen.getByRole("button", { name: /next match/i });
    fireEvent.click(nextBtn);
    await waitFor(() => {
      expect(screen.getByTestId("pdf-search-counter")).toHaveTextContent("3 / 3");
    });

    // Prev (Shift+Enter) -> 2 / 3, then Prev button -> 1 / 3 on page 1
    fireEvent.keyDown(input, { key: "Enter", shiftKey: true });
    await waitFor(() => {
      expect(screen.getByTestId("pdf-search-counter")).toHaveTextContent("2 / 3");
    });
    const prevBtn = screen.getByRole("button", { name: /previous match/i });
    fireEvent.click(prevBtn);
    await waitFor(() => {
      expect(screen.getByTestId("pdf-search-counter")).toHaveTextContent("1 / 3");
      expect(useReaderStore.getState().currentPage).toBe(1);
    });

    // Non-matching query -> 0 / 0
    fireEvent.change(input, { target: { value: "nonexistent_term_xyz" } });
    await waitFor(() => {
      expect(screen.getByTestId("pdf-search-counter")).toHaveTextContent("0 / 0");
    });

    // Escape closes search bar WITHOUT clearing activeBbox
    act(() => {
      window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    });
    await waitFor(() => {
      expect(screen.queryByTestId("pdf-search-bar")).not.toBeInTheDocument();
    });
    expect(onClearHighlight).not.toHaveBeenCalled();
    expect(useDashboardStore.getState().activeBbox).toEqual(mockBbox);

    // Second Escape clears activeBbox
    act(() => {
      window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    });
    expect(onClearHighlight).toHaveBeenCalledTimes(1);
    expect(useDashboardStore.getState().activeBbox).toBeNull();
  });

  it("PdfPageCanvas applies .pdf-search-highlight after textLayer render and reactively on searchQuery change", async () => {
    const { container, rerender } = render(
      <PdfPageCanvas
        pdfDoc={mockPdfDoc}
        pageNumber={2}
        zoomRatio={1}
        rotationDeg={0}
        activeBbox={null}
        searchQuery="attention"
        isActiveSearchPage={true}
      />
    );

    // Highlight applied immediately after textLayer.render() finishes
    await waitFor(() => {
      const marks = container.querySelectorAll(".textLayer mark.pdf-search-highlight");
      expect(marks.length).toBe(2);
      expect(marks[0].textContent?.toLowerCase()).toBe("attention");
    });

    // Reactive update when searchQuery changes
    rerender(
      <PdfPageCanvas
        pdfDoc={mockPdfDoc}
        pageNumber={2}
        zoomRatio={1}
        rotationDeg={0}
        activeBbox={null}
        searchQuery="scales"
        isActiveSearchPage={true}
      />
    );

    await waitFor(() => {
      const marks = container.querySelectorAll(".textLayer mark.pdf-search-highlight");
      expect(marks.length).toBe(1);
      expect(marks[0].textContent).toBe("scales");
    });

    // Clearing searchQuery removes marks and restores clean span text
    rerender(
      <PdfPageCanvas
        pdfDoc={mockPdfDoc}
        pageNumber={2}
        zoomRatio={1}
        rotationDeg={0}
        activeBbox={null}
        searchQuery=""
        isActiveSearchPage={false}
      />
    );

    await waitFor(() => {
      expect(container.querySelectorAll(".textLayer mark.pdf-search-highlight")).toHaveLength(0);
      const span = container.querySelector(".textLayer span");
      expect(span?.textContent).toBe("Attention is all you need and attention scales.");
    });
  });

  it("waits for new pdfDoc on documentId/fileUrl switch instead of caching stale pdfDoc text under the new documentId", async () => {
    const { getCachedPdfDocument } = await import("../lib/pdfRenderQueue");

    const makeDoc = (pages: Record<number, string[]>) =>
      ({
        numPages: 2,
        getPage: vi.fn(async (pageNumber: number) => {
          const strings = pages[pageNumber] ?? [""];
          return {
            getViewport: vi.fn().mockReturnValue({ width: 600, height: 800, scale: 1.0 }),
            render: vi.fn().mockReturnValue({ promise: Promise.resolve(), cancel: vi.fn() }),
            getTextContent: vi.fn().mockResolvedValue({
              items: strings.map((str) => ({ str })),
              styles: {},
            }),
          } as unknown as PDFPageProxy;
        }),
      }) as unknown as PDFDocumentProxy;

    const docA = makeDoc({
      1: ["Transformer uses attention mechanism."],
      2: ["Attention is all you need and attention scales."],
    });
    const docB = makeDoc({
      1: ["Bidirectional encoder representations from Transformers."],
      2: ["Pre-training uses attention once on page two."],
    });

    let resolveDocB!: (doc: PDFDocumentProxy) => void;
    const docBPromise = new Promise<PDFDocumentProxy>((resolve) => {
      resolveDocB = resolve;
    });

    vi.mocked(getCachedPdfDocument).mockImplementation((url: string) => {
      if (url === "/doc-b.pdf") return docBPromise;
      return Promise.resolve(docA);
    });

    const { rerender } = render(
      <PdfCanvasViewer
        documentId="doc-a"
        fileUrl="/doc-a.pdf"
        currentPage={1}
        zoomRatio={1}
        rotationDeg={0}
        activeBbox={null}
      />
    );

    act(() => {
      window.dispatchEvent(
        new KeyboardEvent("keydown", { key: "f", ctrlKey: true, cancelable: true })
      );
    });

    const input = await screen.findByPlaceholderText("Search in PDF...");
    fireEvent.change(input, { target: { value: "attention" } });

    await waitFor(() => {
      expect(screen.getByTestId("pdf-search-counter")).toHaveTextContent("1 / 3");
    });

    // Switch to doc-b while doc-b PDF load is still pending
    rerender(
      <PdfCanvasViewer
        documentId="doc-b"
        fileUrl="/doc-b.pdf"
        currentPage={1}
        zoomRatio={1}
        rotationDeg={0}
        activeBbox={null}
      />
    );

    // Must clear stale matches and NOT poison cache with docA's 3 matches while docB loads
    await waitFor(() => {
      expect(screen.getByTestId("pdf-search-counter")).toHaveTextContent("0 / 0");
    });

    // Resolve docB (same numPages = 2, only 1 match on page 2)
    await act(async () => {
      resolveDocB(docB);
      await docBPromise;
    });

    await waitFor(() => {
      expect(screen.getByTestId("pdf-search-counter")).toHaveTextContent("1 / 1");
      expect(useReaderStore.getState().currentPage).toBe(2);
    });
  });

  it("does not cache stale pdfDoc text when switching to a document that fails to load and then succeeds on retry", async () => {
    const { getCachedPdfDocument } = await import("../lib/pdfRenderQueue");

    const makeDoc = (pages: Record<number, string[]>) =>
      ({
        numPages: 2,
        getPage: vi.fn(async (pageNumber: number) => {
          const strings = pages[pageNumber] ?? [""];
          return {
            getViewport: vi.fn().mockReturnValue({ width: 600, height: 800, scale: 1.0 }),
            render: vi.fn().mockReturnValue({ promise: Promise.resolve(), cancel: vi.fn() }),
            getTextContent: vi.fn().mockResolvedValue({
              items: strings.map((str) => ({ str })),
              styles: {},
            }),
          } as unknown as PDFPageProxy;
        }),
      }) as unknown as PDFDocumentProxy;

    const docA = makeDoc({
      1: ["Transformer uses attention mechanism."],
      2: ["Attention is all you need and attention scales."],
    });
    const docB = makeDoc({
      1: ["Bidirectional encoder representations from Transformers."],
      2: ["Pre-training uses attention once on page two."],
    });

    let shouldFailDocB = true;
    vi.mocked(getCachedPdfDocument).mockImplementation((url: string) => {
      if (url === "/doc-b-retry.pdf") {
        if (shouldFailDocB) {
          return Promise.reject(new Error("Network error loading doc-b"));
        }
        return Promise.resolve(docB);
      }
      return Promise.resolve(docA);
    });

    const { rerender } = render(
      <PdfCanvasViewer
        documentId="doc-a"
        fileUrl="/doc-a.pdf"
        currentPage={1}
        zoomRatio={1}
        rotationDeg={0}
        activeBbox={null}
      />
    );

    act(() => {
      window.dispatchEvent(
        new KeyboardEvent("keydown", { key: "f", ctrlKey: true, cancelable: true })
      );
    });

    const input = await screen.findByPlaceholderText("Search in PDF...");
    fireEvent.change(input, { target: { value: "attention" } });

    await waitFor(() => {
      expect(screen.getByTestId("pdf-search-counter")).toHaveTextContent("1 / 3");
    });

    // Switch to doc-b which rejects on first attempt
    rerender(
      <PdfCanvasViewer
        documentId="doc-b"
        fileUrl="/doc-b-retry.pdf"
        currentPage={1}
        zoomRatio={1}
        rotationDeg={0}
        activeBbox={null}
      />
    );

    const retryBtn = await screen.findByRole("button", { name: "Thử tải lại" });
    expect(retryBtn).toBeInTheDocument();

    // Retry doc-b load cleanly with matching numPages (2)
    shouldFailDocB = false;
    fireEvent.click(retryBtn);

    await waitFor(() => {
      expect(screen.getByTestId("pdf-search-counter")).toHaveTextContent("1 / 1");
      expect(useReaderStore.getState().currentPage).toBe(2);
    });
  });

  it("preserves nested wrapper spans inside .textLayer when applying and clearing search highlights", async () => {
    const { pdfjsLib } = await import("../lib/pdfjs-init");
    const OrigTextLayer = pdfjsLib.TextLayer;

    pdfjsLib.TextLayer = class {
      private container: HTMLElement;
      constructor(opts: { container: HTMLElement }) {
        this.container = opts.container;
      }
      render = vi.fn().mockImplementation(async () => {
        const parentSpan = document.createElement("span");
        parentSpan.setAttribute("data-testid", "nested-parent-span");
        parentSpan.className = "markedContent";

        const childOne = document.createElement("span");
        childOne.setAttribute("data-testid", "nested-child-1");
        childOne.style.left = "10px";
        childOne.textContent = "Attention ";

        const childTwo = document.createElement("span");
        childTwo.setAttribute("data-testid", "nested-child-2");
        childTwo.style.left = "80px";
        childTwo.textContent = "attention";

        parentSpan.appendChild(childOne);
        parentSpan.appendChild(childTwo);
        this.container.appendChild(parentSpan);
      });
    } as unknown as typeof OrigTextLayer;

    try {
      const { container, rerender } = render(
        <PdfPageCanvas
          pdfDoc={mockPdfDoc}
          pageNumber={1}
          zoomRatio={1}
          rotationDeg={0}
          activeBbox={null}
          searchQuery="attention"
          isActiveSearchPage={true}
        />
      );

      await waitFor(() => {
        const marks = container.querySelectorAll(".textLayer mark.pdf-search-highlight");
        expect(marks.length).toBe(2);
      });

      const parent = screen.getByTestId("nested-parent-span");
      const child1 = screen.getByTestId("nested-child-1");
      const child2 = screen.getByTestId("nested-child-2");
      expect(parent).toContainElement(child1);
      expect(parent).toContainElement(child2);
      expect(child1.style.left).toBe("10px");
      expect(child2.style.left).toBe("80px");
      expect(child1.querySelector("mark.pdf-search-highlight")?.textContent).toBe("Attention");
      expect(child2.querySelector("mark.pdf-search-highlight")?.textContent).toBe("attention");

      // Clearing search restores clean leaf text without destroying child spans
      rerender(
        <PdfPageCanvas
          pdfDoc={mockPdfDoc}
          pageNumber={1}
          zoomRatio={1}
          rotationDeg={0}
          activeBbox={null}
          searchQuery=""
          isActiveSearchPage={false}
        />
      );

      await waitFor(() => {
        expect(container.querySelectorAll(".textLayer mark.pdf-search-highlight")).toHaveLength(0);
      });
      expect(screen.getByTestId("nested-parent-span")).toContainElement(
        screen.getByTestId("nested-child-1")
      );
      expect(screen.getByTestId("nested-parent-span")).toContainElement(
        screen.getByTestId("nested-child-2")
      );
      expect(screen.getByTestId("nested-child-1").textContent).toBe("Attention ");
      expect(screen.getByTestId("nested-child-2").textContent).toBe("attention");
    } finally {
      pdfjsLib.TextLayer = OrigTextLayer;
    }
  });
});
