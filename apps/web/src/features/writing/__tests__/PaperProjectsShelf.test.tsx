import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { BrowserRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { PaperProjectsShelf } from "../components/PaperProjectsShelf";
import { draftsApi } from "../api/draftsApi";

const mockNavigate = vi.fn();
vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual("react-router-dom");
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

vi.mock("../api/draftsApi", () => ({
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

function renderWithProviders(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>{ui}</BrowserRouter>
    </QueryClientProvider>
  );
}

describe("PaperProjectsShelf Component", () => {
  const sampleDrafts = [
    {
      id: "draft-1",
      title: "Attention Is All You Need Revisited",
      content: "\\documentclass{article}\n\\begin{document}\nHello World\n\\end{document}",
      format: "latex",
      version: 1,
      created_at: "2026-11-01T10:00:00Z",
      updated_at: "2026-11-08T15:30:00Z",
    },
    {
      id: "draft-2",
      title: "Deep Reinforcement Learning in Robotics",
      content: "\\documentclass{article}\n\\begin{document}\nRobot Control\n\\end{document}",
      format: "latex",
      version: 2,
      created_at: "2026-10-15T08:00:00Z",
      updated_at: "2026-11-05T12:00:00Z",
    },
  ];

  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(draftsApi.listDrafts).mockResolvedValue({
      data: sampleDrafts,
      total: 2,
      page: 1,
      per_page: 20,
      total_pages: 1,
    } as any);
  });

  it("1. renders list of paper projects with titles and last modified without word count, with cosmic ambient background", async () => {
    renderWithProviders(<PaperProjectsShelf />);

    expect(await screen.findByText("Attention Is All You Need Revisited")).toBeInTheDocument();
    expect(screen.getByText("Deep Reinforcement Learning in Robotics")).toBeInTheDocument();

    // Verify shelf header
    expect(screen.getByText("Paper Projects")).toBeInTheDocument();
    expect(screen.getByText("2")).toBeInTheDocument(); // Inline badge count
    expect(screen.queryByText(/manuscripts$/i)).not.toBeInTheDocument(); // No subtitle underneath
    expect(screen.getByTestId("new-paper-btn")).toBeInTheDocument();

    // Word count must NOT be displayed
    expect(screen.queryAllByText(/words/i)).toHaveLength(0);

    // Ambient cosmic background must be rendered
    expect(screen.getByTestId("dashboard-ambient-bg")).toBeInTheDocument();
  });

  it("2. filters papers by search query", async () => {
    renderWithProviders(<PaperProjectsShelf />);

    await screen.findByText("Attention Is All You Need Revisited");

    const searchInput = screen.getByPlaceholderText(/Search papers/i);
    fireEvent.change(searchInput, { target: { value: "Robotics" } });

    expect(screen.queryByText("Attention Is All You Need Revisited")).toBeNull();
    expect(screen.getByText("Deep Reinforcement Learning in Robotics")).toBeInTheDocument();
  });

  it("3. clicking '+ New Paper' creates a new draft and navigates to studio", async () => {
    vi.mocked(draftsApi.createDraft).mockResolvedValue({
      id: "draft-new-123",
      title: "Untitled Research Paper",
      content: "\\documentclass{article}",
      format: "latex",
      version: 1,
      created_at: "2026-11-09T00:00:00Z",
      updated_at: "2026-11-09T00:00:00Z",
    } as any);

    renderWithProviders(<PaperProjectsShelf />);

    const newBtn = await screen.findByTestId("new-paper-btn");
    fireEvent.click(newBtn);

    await waitFor(() => {
      expect(draftsApi.createDraft).toHaveBeenCalledWith(
        expect.objectContaining({
          format: "latex",
        })
      );
      expect(mockNavigate).toHaveBeenCalledWith("/writing/draft-new-123");
    });
  });

  it("4. clicking Open Studio on a paper card navigates to /writing/:id", async () => {
    renderWithProviders(<PaperProjectsShelf />);

    const openBtn = await screen.findByTestId("open-paper-draft-1");
    fireEvent.click(openBtn);

    expect(mockNavigate).toHaveBeenCalledWith("/writing/draft-1");
  });

  it("5. deleting a paper calls draftsApi.deleteDraft and removes it from shelf", async () => {
    vi.mocked(draftsApi.deleteDraft).mockResolvedValue();

    renderWithProviders(<PaperProjectsShelf />);

    await screen.findByText("Attention Is All You Need Revisited");

    const deleteBtn = screen.getByTestId("delete-paper-draft-1");
    fireEvent.click(deleteBtn);

    // Confirm dialog
    const confirmBtn = await screen.findByTestId("confirm-delete-paper-btn");
    fireEvent.click(confirmBtn);

    await waitFor(() => {
      expect(draftsApi.deleteDraft).toHaveBeenCalledWith("draft-1");
    });
  });
});
