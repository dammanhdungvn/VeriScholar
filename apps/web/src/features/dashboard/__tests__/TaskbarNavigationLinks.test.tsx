import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import { BrowserRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { DashboardTaskbar } from "../components/DashboardTaskbar";
import { PaperProjectsShelf } from "@/features/writing/components/PaperProjectsShelf";
import { draftsApi } from "@/features/writing/api/draftsApi";
import { useAuthStore } from "@/features/auth/stores/useAuthStore";
import { useDashboardStore } from "../stores/useDashboardStore";

vi.mock("@/features/writing/api/draftsApi", () => ({
  draftsApi: {
    listDrafts: vi.fn(),
    createDraft: vi.fn(),
    deleteDraft: vi.fn(),
    updateDraft: vi.fn(),
  },
}));

vi.mock("@/features/dashboard/components/DashboardAmbientBackground", () => ({
  DashboardAmbientBackground: () => <div data-testid="dashboard-ambient-bg" />,
}));

describe("TaskbarNavigationLinks & Router Mouse Semantics", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useDashboardStore.setState({
      sidebarState: "expanded",
    });
    useAuthStore.setState({
      user: {
        id: "usr-456",
        email: "researcher@example.com",
        full_name: "Dr. Alice Turing",
        role: "researcher",
        is_verified: true,
        created_at: "2026-10-26T00:00:00Z",
      },
    });
  });

  describe("DashboardTaskbar Navigation Links", () => {
    it("renders New Session and primary module items as router <a> links with exact hrefs", () => {
      render(
        <BrowserRouter>
          <DashboardTaskbar />
        </BrowserRouter>
      );

      const newSessionLink = screen.getByTestId("new-session-btn");
      expect(newSessionLink.tagName.toLowerCase()).toBe("a");
      expect(newSessionLink).toHaveAttribute("href", "/dashboard");

      const searchLink = screen.getByTestId("nav-search-link");
      expect(searchLink.tagName.toLowerCase()).toBe("a");
      expect(searchLink).toHaveAttribute("href", "/search");

      const libraryLink = screen.getByTestId("nav-library-link");
      expect(libraryLink.tagName.toLowerCase()).toBe("a");
      expect(libraryLink).toHaveAttribute("href", "/library");

      const writingLink = screen.getByTestId("nav-writing-link");
      expect(writingLink.tagName.toLowerCase()).toBe("a");
      expect(writingLink).toHaveAttribute("href", "/writing");

      const graphLink = screen.getByTestId("nav-graph-link");
      expect(graphLink.tagName.toLowerCase()).toBe("a");
      expect(graphLink).toHaveAttribute("href", "/graph");
    });

    it("renders Recents row as an <a> link with computed targetRoute and keeps more-button as sibling", () => {
      const mockSessions = [
        {
          id: "s-reading-1",
          title: "Attention In Transformers",
          workspace_type: "reading",
          document_count: 1,
          is_archived: false,
          created_at: "2026-11-10T00:00:00Z",
          updated_at: "2026-11-10T01:00:00Z",
        },
        {
          id: "s-writing-1",
          title: "Quantum Neural Networks",
          workspace_type: "writing",
          draft_id: "draft-qnn-99",
          is_archived: false,
          created_at: "2026-11-10T00:00:00Z",
          updated_at: "2026-11-10T02:00:00Z",
        },
        {
          id: "s-graph-1",
          title: "Citation Map",
          workspace_type: "graph",
          folder_id: "folder-ai",
          is_archived: false,
          created_at: "2026-11-10T00:00:00Z",
          updated_at: "2026-11-10T03:00:00Z",
        },
      ];

      render(
        <BrowserRouter>
          <DashboardTaskbar sessions={mockSessions as any} />
        </BrowserRouter>
      );

      // 1. Reading session link
      const readingLink = screen.getByRole("link", { name: /Attention In Transformers/i });
      expect(readingLink).toHaveAttribute("href", "/reading/s-reading-1");

      // 2. Writing session link
      const writingLink = screen.getByRole("link", { name: /Quantum Neural Networks/i });
      expect(writingLink).toHaveAttribute("href", "/writing/draft-qnn-99?thread=s-writing-1");

      // 3. Graph session link
      const graphLink = screen.getByRole("link", { name: /Citation Map/i });
      expect(graphLink).toHaveAttribute("href", "/graph?folder=folder-ai&thread=s-graph-1");

      // 4. More-button MUST NOT be a descendant of <a>
      const moreBtn = screen.getByTestId("session-more-btn-s-reading-1");
      expect(readingLink.contains(moreBtn)).toBe(false);
      expect(moreBtn.tagName.toLowerCase()).toBe("button");
    });
  });

  describe("PaperProjectsShelf Link and Mouse Semantics", () => {
    it("renders project card with <a href='/writing/draft-1'> and keeps Delete & Export outside <a>", async () => {
      vi.mocked(draftsApi.listDrafts).mockResolvedValue({
        data: [
          {
            id: "draft-1",
            title: "Scaling Laws for Autoregressive Models",
            content: "\\documentclass{article}",
            format: "latex",
            version: 1,
            created_at: "2026-11-01T10:00:00Z",
            updated_at: "2026-11-08T15:30:00Z",
          },
        ],
        total: 1,
        page: 1,
        per_page: 20,
        total_pages: 1,
      } as any);

      const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false } },
      });

      render(
        <QueryClientProvider client={queryClient}>
          <BrowserRouter>
            <PaperProjectsShelf />
          </BrowserRouter>
        </QueryClientProvider>
      );

      const card = await screen.findByTestId("paper-card-draft-1");
      expect(card).toBeInTheDocument();

      // Card has <a> link pointing to /writing/draft-1
      const link = within(card).getByRole("link", {
        name: /Scaling Laws for Autoregressive Models/i,
      });
      expect(link).toHaveAttribute("href", "/writing/draft-1");

      // Delete & Export buttons must be siblings/outside <a>
      const deleteBtn = screen.getByTestId("delete-paper-draft-1");
      const exportBtn = screen.getByTestId("export-paper-draft-1");

      expect(link.contains(deleteBtn)).toBe(false);
      expect(link.contains(exportBtn)).toBe(false);
    });

    it("suppresses navigation when text is highlighted on paper card", async () => {
      vi.mocked(draftsApi.listDrafts).mockResolvedValue({
        data: [
          {
            id: "draft-1",
            title: "Scaling Laws for Autoregressive Models",
            content: "\\documentclass{article}",
            format: "latex",
            version: 1,
            created_at: "2026-11-01T10:00:00Z",
            updated_at: "2026-11-08T15:30:00Z",
          },
        ],
        total: 1,
        page: 1,
        per_page: 20,
        total_pages: 1,
      } as any);

      const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false } },
      });

      render(
        <QueryClientProvider client={queryClient}>
          <BrowserRouter>
            <PaperProjectsShelf />
          </BrowserRouter>
        </QueryClientProvider>
      );

      const card = await screen.findByTestId("paper-card-draft-1");
      const link = within(card).getByRole("link", {
        name: /Scaling Laws for Autoregressive Models/i,
      });

      // Mock active text selection
      const getSelectionSpy = vi.spyOn(window, "getSelection").mockReturnValue({
        toString: () => "Scaling Laws",
      } as any);

      const clickEvent = new MouseEvent("click", {
        bubbles: true,
        cancelable: true,
      });
      link.dispatchEvent(clickEvent);

      expect(clickEvent.defaultPrevented).toBe(true);
      getSelectionSpy.mockRestore();
    });
  });
});
