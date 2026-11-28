import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { AddDocumentModal } from "../components/AddDocumentModal";
import { documentsApi } from "@/features/documents/api/documentsApi";
import type { DocumentListItem } from "@/types/document";

function makeDoc(index: number, title?: string): DocumentListItem {
  return {
    id: `doc-${index}`,
    title: title ?? `Scholarly Paper #${index}`,
    filename: `paper-${index}.pdf`,
    status: "completed",
    is_persistent: true,
    created_at: "2026-11-23T00:00:00Z",
    updated_at: "2026-11-23T00:00:00Z",
  } as DocumentListItem;
}

describe("AddDocumentModal Server-Side Pagination & Total Count", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("fetches page 1 with per_page=25, displays total count '101 papers', navigates to page 2, and resets to page 1 on search", async () => {
    const page1Docs = Array.from({ length: 25 }, (_, i) => makeDoc(i + 1));
    const page2Docs = Array.from({ length: 25 }, (_, i) => makeDoc(i + 26));
    const searchDocs = [makeDoc(200, "Attention Is All You Need")];

    const listSpy = vi
      .spyOn(documentsApi, "listDocuments")
      .mockImplementation(async (params = {}) => {
        if (params.search === "Attention") {
          return {
            data: searchDocs,
            meta: {
              total: 1,
              page: params.page ?? 1,
              per_page: params.per_page ?? 25,
              total_pages: 1,
              request_id: "req-search",
              timestamp: "2026-11-23T00:00:00Z",
            },
            links: { first: "", prev: null, self: "", next: null, last: "" },
          };
        }
        if (params.page === 2) {
          return {
            data: page2Docs,
            meta: {
              total: 101,
              page: 2,
              per_page: 25,
              total_pages: 5,
              request_id: "req-p2",
              timestamp: "2026-11-23T00:00:00Z",
            },
            links: { first: "", prev: null, self: "", next: null, last: "" },
          };
        }
        return {
          data: page1Docs,
          meta: {
            total: 101,
            page: 1,
            per_page: 25,
            total_pages: 5,
            request_id: "req-p1",
            timestamp: "2026-11-23T00:00:00Z",
          },
          links: { first: "", prev: null, self: "", next: null, last: "" },
        };
      });

    render(
      <AddDocumentModal
        isOpen={true}
        onClose={vi.fn()}
        availableLibraryDocs={[]}
        currentDocumentIds={[]}
        onAddByDocumentId={vi.fn()}
        onAddByUrl={vi.fn()}
      />
    );

    // 1. Calls listDocuments with page: 1, per_page: 25, star: true, search: undefined
    await waitFor(() => {
      expect(listSpy).toHaveBeenCalledWith({
        star: true,
        page: 1,
        per_page: 25,
        search: undefined,
      });
    });

    // 2. Renders total count badge "101 papers" with font-sans tabular-nums
    const totalCountBadge = await screen.findByTestId("library-total-count");
    expect(totalCountBadge).toHaveTextContent("101 papers");
    expect(totalCountBadge.className).toContain("font-sans");
    expect(totalCountBadge.className).toContain("tabular-nums");

    // Renders pagination controls for 5 pages
    const pageIndicator = screen.getByTestId("library-page-indicator");
    expect(pageIndicator).toHaveTextContent("Page 1 of 5");
    expect(pageIndicator.className).toContain("tabular-nums");

    const prevBtn = screen.getByTestId("library-page-prev");
    const nextBtn = screen.getByTestId("library-page-next");
    expect(prevBtn).toBeDisabled();
    expect(nextBtn).not.toBeDisabled();
    expect(screen.getByText("Scholarly Paper #1")).toBeInTheDocument();

    // 3. Clicking Next advances to page 2
    fireEvent.click(nextBtn);

    await waitFor(() => {
      expect(listSpy).toHaveBeenCalledWith({
        star: true,
        page: 2,
        per_page: 25,
        search: undefined,
      });
    });

    await waitFor(() => {
      expect(screen.getByTestId("library-page-indicator")).toHaveTextContent("Page 2 of 5");
      expect(screen.getByText("Scholarly Paper #26")).toBeInTheDocument();
    });

    // 4. Typing a search query resets page back to 1
    const searchInput = screen.getByTestId("library-modal-search-input");
    fireEvent.change(searchInput, { target: { value: "Attention" } });

    await waitFor(() => {
      expect(listSpy).toHaveBeenCalledWith({
        star: true,
        page: 1,
        per_page: 25,
        search: "Attention",
      });
    });

    await waitFor(() => {
      expect(screen.getByTestId("library-total-count")).toHaveTextContent("1 paper");
      expect(screen.getByText("Attention Is All You Need")).toBeInTheDocument();
      expect(screen.queryByTestId("library-page-indicator")).toBeNull();
    });
  });

  it("does not silently drop paginated server rows with identical titles", async () => {
    vi.spyOn(documentsApi, "listDocuments").mockResolvedValue({
      data: [
        makeDoc(1, "Deep Residual Learning"),
        makeDoc(2, "Deep Residual Learning"),
      ],
      meta: {
        total: 2,
        page: 1,
        per_page: 25,
        total_pages: 1,
        request_id: "req-dup",
        timestamp: "2026-11-23T00:00:00Z",
      },
      links: { first: "", prev: null, self: "", next: null, last: "" },
    });

    render(
      <AddDocumentModal
        isOpen={true}
        onClose={vi.fn()}
        availableLibraryDocs={[]}
        currentDocumentIds={[]}
        onAddByDocumentId={vi.fn()}
        onAddByUrl={vi.fn()}
      />
    );

    await waitFor(() => {
      expect(screen.getByTestId("library-total-count")).toHaveTextContent("2 papers");
    });

    const cards = screen.getAllByText("Deep Residual Learning");
    expect(cards).toHaveLength(2);
  });
});
