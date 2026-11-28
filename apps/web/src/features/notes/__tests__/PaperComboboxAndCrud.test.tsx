import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { PaperCombobox, type PaperOption } from "../components/PaperCombobox";
import { CreateNoteDialog } from "../components/CreateNoteDialog";
import { NoteDetailModal } from "../components/NoteDetailModal";
import { useAllPersistentDocuments } from "@/features/documents/hooks/useDocumentQueries";
import { notesApi } from "../api/notesApi";
import { documentsApi } from "@/features/documents/api/documentsApi";
import { ApiError } from "@/lib/api-client";
import { appRoutes } from "@/app/routes";

vi.mock("../api/notesApi", () => ({
  notesApi: {
    listNotes: vi.fn(),
    synthesizeNotes: vi.fn(),
    createNote: vi.fn(),
    getNoteDetail: vi.fn(),
    updateNote: vi.fn(),
    deleteNote: vi.fn(),
    autoSeedNotes: vi.fn(),
  },
}));

vi.mock("@/features/documents/api/documentsApi", () => ({
  documentsApi: {
    listDocuments: vi.fn(),
  },
}));

function renderWithClient(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  return render(<QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>);
}

function AllDocsProbe() {
  const { data = [], isSuccess } = useAllPersistentDocuments();
  return (
    <div>
      <span data-testid="all-docs-status">{isSuccess ? "loaded" : "loading"}</span>
      <span data-testid="all-docs-count">{data.length}</span>
      <span data-testid="all-docs-ids">{data.map((d) => d.id).join(",")}</span>
    </div>
  );
}

function DashboardLocationProbe() {
  const loc = useLocation();
  return <div data-testid="dashboard-loc">{`${loc.pathname}${loc.search}`}</div>;
}

describe("PaperCombobox, CreateNoteDialog standalone, NoteDetailModal OCC CRUD & /reading redirect", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("PaperCombobox filters 105+ papers, deduplicates IDs, disambiguates duplicate titles with year, supports keyboard nav, and clears to All Papers", () => {
    const papers: PaperOption[] = [
      { id: "dup-1", title: "Neural Scaling Laws", year: 2017 },
      { id: "dup-1", title: "Neural Scaling Laws", year: 2017 }, // duplicate ID
      { id: "dup-2", title: "Neural Scaling Laws", year: 2020 }, // duplicate title, different year
      ...Array.from({ length: 105 }, (_, idx) => ({
        id: `paper-${idx + 1}`,
        title: `Research Paper ${idx + 1}`,
        year: 2020 + (idx % 5),
      })),
    ];

    const onChange = vi.fn();
    render(
      <PaperCombobox
        papers={papers}
        value=""
        onChange={onChange}
        ariaLabel="Filter by paper"
      />
    );

    const trigger = screen.getByRole("combobox", { name: "Filter by paper" });
    expect(trigger).toHaveAttribute("aria-expanded", "false");

    // Open dropdown
    fireEvent.click(trigger);
    expect(trigger).toHaveAttribute("aria-expanded", "true");

    // Deduplicated count = 107 (2 unique dup-* + 105 paper-*)
    const listbox = screen.getByRole("listbox");
    expect(within(listbox).getByText("Neural Scaling Laws (2017)")).toBeInTheDocument();
    expect(within(listbox).getByText("Neural Scaling Laws (2020)")).toBeInTheDocument();
    expect(within(listbox).getAllByText(/Neural Scaling Laws \(2017\)/)).toHaveLength(1);

    // Search filters 105+ papers
    const searchInput = screen.getByPlaceholderText(/Search papers/i);
    fireEvent.change(searchInput, { target: { value: "Research Paper 104" } });
    expect(within(listbox).getByText(/Research Paper 104/)).toBeInTheDocument();
    expect(within(listbox).queryByText("Research Paper 1")).not.toBeInTheDocument();

    // Keyboard navigation: ArrowDown + Enter selects highlighted option
    fireEvent.keyDown(searchInput, { key: "ArrowDown" });
    fireEvent.keyDown(searchInput, { key: "Enter" });
    expect(onChange).toHaveBeenCalledWith("paper-104");
    expect(trigger).toHaveAttribute("aria-expanded", "false");

    // Escape closes dropdown without calling onChange again
    fireEvent.click(trigger);
    expect(trigger).toHaveAttribute("aria-expanded", "true");
    fireEvent.keyDown(screen.getByPlaceholderText(/Search papers/i), { key: "Escape" });
    expect(trigger).toHaveAttribute("aria-expanded", "false");
    expect(onChange).toHaveBeenCalledTimes(1);
  });

  it("PaperCombobox resets selection back to All Papers", () => {
    const onChange = vi.fn();
    render(
      <PaperCombobox
        papers={[
          { id: "doc-1", title: "Attention Is All You Need", year: 2017 },
          { id: "doc-2", title: "Mamba", year: 2023 },
        ]}
        value="doc-1"
        onChange={onChange}
        ariaLabel="Filter by paper"
      />
    );

    const trigger = screen.getByRole("combobox", { name: "Filter by paper" });
    expect(trigger).toHaveTextContent("Attention Is All You Need");

    fireEvent.click(trigger);
    fireEvent.click(screen.getByRole("option", { name: /All Papers/i }));
    expect(onChange).toHaveBeenCalledWith("");
  });

  it("useAllPersistentDocuments fetches all pages in parallel and deduplicates by id", async () => {
    vi.mocked(documentsApi.listDocuments).mockImplementation(async (params) => {
      if (params?.page === 2) {
        return {
          data: [
            {
              id: "doc-2",
              filename: "dup.pdf",
              title: "Paper Two Duplicate",
              status: "completed",
              is_persistent: true,
              created_at: "2026-11-02T00:00:00Z",
            },
            {
              id: "doc-3",
              filename: "p3.pdf",
              title: "Paper Three",
              status: "completed",
              is_persistent: true,
              created_at: "2026-11-03T00:00:00Z",
            },
          ],
          meta: { total: 3, page: 2, per_page: 100, total_pages: 2, request_id: "r2", timestamp: "" },
          links: { first: "", prev: null, self: "", next: null, last: "" },
        };
      }
      return {
        data: [
          {
            id: "doc-1",
            filename: "p1.pdf",
            title: "Paper One",
            status: "completed",
            is_persistent: true,
            created_at: "2026-11-01T00:00:00Z",
          },
          {
            id: "doc-2",
            filename: "p2.pdf",
            title: "Paper Two",
            status: "completed",
            is_persistent: true,
            created_at: "2026-11-02T00:00:00Z",
          },
        ],
        meta: { total: 3, page: 1, per_page: 100, total_pages: 2, request_id: "r1", timestamp: "" },
        links: { first: "", prev: null, self: "", next: null, last: "" },
      };
    });

    renderWithClient(<AllDocsProbe />);

    await waitFor(() => {
      expect(screen.getByTestId("all-docs-status")).toHaveTextContent("loaded");
    });
    expect(documentsApi.listDocuments).toHaveBeenCalledWith({
      page: 1,
      per_page: 100,
      star: true,
    });
    expect(documentsApi.listDocuments).toHaveBeenCalledWith({
      page: 2,
      per_page: 100,
      star: true,
    });
    expect(screen.getByTestId("all-docs-count")).toHaveTextContent("3");
    expect(screen.getByTestId("all-docs-ids")).toHaveTextContent("doc-1,doc-2,doc-3");
  });

  it("CreateNoteDialog standalone mode accepts quote, paper, page, note, tags and submits", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    const onClose = vi.fn();

    render(
      <CreateNoteDialog
        isOpen={true}
        onClose={onClose}
        papers={[
          { id: "doc-1", title: "Attention Is All You Need", year: 2017 },
          { id: "doc-2", title: "Mamba", year: 2023 },
        ]}
        onSubmit={onSubmit}
      />
    );

    const dialog = screen.getByRole("dialog");
    const quoteInput = within(dialog).getByLabelText(/Quote/i);
    fireEvent.change(quoteInput, { target: { value: "Multi-head attention attends to subspaces." } });

    const paperTrigger = within(dialog).getByRole("combobox");
    fireEvent.click(paperTrigger);
    fireEvent.click(screen.getByRole("option", { name: /Mamba/i }));

    const pageInput = within(dialog).getByLabelText(/Page/i);
    fireEvent.change(pageInput, { target: { value: "5" } });

    const noteInput = within(dialog).getByLabelText(/Personal Note/i);
    fireEvent.change(noteInput, { target: { value: "Key insight for method section" } });

    const tagsInput = within(dialog).getByLabelText(/Tags/i);
    fireEvent.change(tagsInput, { target: { value: "architecture, attention" } });

    fireEvent.click(within(dialog).getByRole("button", { name: /Save Note/i }));

    await waitFor(() => {
      expect(onSubmit).toHaveBeenCalledWith({
        document_id: "doc-2",
        selected_text: "Multi-head attention attends to subspaces.",
        page_number: 5,
        bounding_boxes: [],
        user_note: "Key insight for method section",
        tags: ["architecture", "attention"],
      });
      expect(onClose).toHaveBeenCalled();
    });
  });

  it("NoteDetailModal supports OCC edit, surfaces 412 conflict without closing, and confirms delete", async () => {
    vi.mocked(notesApi.getNoteDetail).mockResolvedValue({
      data: {
        id: "note-99",
        document_id: "doc-1",
        selected_text: "Residual connections ease optimization.",
        bounding_boxes: [],
        page_number: 3,
        user_note: "Original memo",
        tags: ["resnet", "optimization"],
        frozen_snapshot: { page: 3 },
        is_source_detached: false,
        version: 3,
        created_at: "2026-11-20T10:00:00Z",
        updated_at: "2026-11-20T10:00:00Z",
      },
      headers: new Headers({ ETag: '"v3"' }),
      etag: '"v3"',
    });

    vi.mocked(notesApi.updateNote).mockRejectedValueOnce(
      new ApiError("Version conflict (412): note updated elsewhere", "CONFLICT", null, null, 412)
    );

    const onClose = vi.fn();
    const onNoteDeleted = vi.fn();

    renderWithClient(
      <NoteDetailModal
        isOpen={true}
        onClose={onClose}
        noteId="note-99"
        onNoteDeleted={onNoteDeleted}
      />
    );

    expect(await screen.findByText(/Residual connections ease optimization/i)).toBeInTheDocument();

    // Enter Edit mode
    fireEvent.click(screen.getByRole("button", { name: /^Edit$/i }));
    const memoArea = screen.getByLabelText(/Personal Note/i);
    const tagsField = screen.getByLabelText(/^Tags$/i);

    fireEvent.change(memoArea, { target: { value: "Edited memo" } });
    fireEvent.change(tagsField, { target: { value: "resnet, deep" } });

    // Submit -> triggers 412 OCC conflict
    fireEvent.click(screen.getByRole("button", { name: /Save Changes/i }));

    await waitFor(() => {
      expect(notesApi.updateNote).toHaveBeenCalledWith(
        "note-99",
        { user_note: "Edited memo", tags: ["resnet", "deep"] },
        '"v3"'
      );
    });

    // Inline error surfaced, modal stays open, edits preserved
    expect(await screen.findByRole("alert")).toHaveTextContent(/412|conflict/i);
    expect(onClose).not.toHaveBeenCalled();
    expect(screen.getByLabelText(/Personal Note/i)).toHaveValue("Edited memo");

    // Successful update on retry
    vi.mocked(notesApi.updateNote).mockResolvedValueOnce({
      data: {
        id: "note-99",
        document_id: "doc-1",
        selected_text: "Residual connections ease optimization.",
        bounding_boxes: [],
        page_number: 3,
        user_note: "Edited memo",
        tags: ["resnet", "deep"],
        frozen_snapshot: { page: 3 },
        is_source_detached: false,
        version: 4,
        created_at: "2026-11-20T10:00:00Z",
        updated_at: "2026-11-20T10:05:00Z",
      },
      headers: new Headers({ ETag: '"v4"' }),
      etag: '"v4"',
    });

    fireEvent.click(screen.getByRole("button", { name: /Save Changes/i }));
    await waitFor(() => {
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
      expect(screen.queryByRole("button", { name: /Save Changes/i })).not.toBeInTheDocument();
    });

    // Delete confirmation
    vi.mocked(notesApi.deleteNote).mockResolvedValueOnce(undefined);
    fireEvent.click(screen.getByRole("button", { name: /^Delete$/i }));
    expect(screen.getByText(/Delete this note\?/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Confirm Delete/i }));

    await waitFor(() => {
      expect(notesApi.deleteNote).toHaveBeenCalledWith("note-99");
      expect(onNoteDeleted).toHaveBeenCalledWith("note-99");
      expect(onClose).toHaveBeenCalled();
    });
  });

  it("preserves query string when /reading redirects to /dashboard", () => {
    const appLayoutRoute = appRoutes.find((r) => Array.isArray(r.children));
    const readingRoute = appLayoutRoute?.children?.find((r) => r.path === "/reading");
    expect(readingRoute).toBeDefined();

    render(
      <MemoryRouter initialEntries={["/reading?doc=doc-1&page=4"]}>
        <Routes>
          <Route path="/reading" element={readingRoute!.element} />
          <Route path="/dashboard" element={<DashboardLocationProbe />} />
        </Routes>
      </MemoryRouter>
    );

    expect(screen.getByTestId("dashboard-loc")).toHaveTextContent(
      "/dashboard?doc=doc-1&page=4"
    );
  });
});
