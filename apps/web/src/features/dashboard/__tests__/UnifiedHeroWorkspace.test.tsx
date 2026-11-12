import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { MemoryRouter, useLocation } from "react-router-dom";
import { UnifiedHeroWorkspace } from "../components/UnifiedHeroWorkspace";
import { discoveryApi } from "@/features/discovery/api/discoveryApi";

function renderWithRouter(ui: React.ReactElement, initialEntries: string[] = ["/dashboard"]) {
  return render(<MemoryRouter initialEntries={initialEntries}>{ui}</MemoryRouter>);
}

describe("UnifiedHeroWorkspace Component", () => {
  it("renders centered heading, mode switchers, topic chips, and upload trigger", () => {
    renderWithRouter(
      <UnifiedHeroWorkspace
        inputText=""
        onChangeText={vi.fn()}
        onSendChat={vi.fn()}
        onIngestFile={vi.fn()}
        onOpenPaper={vi.fn()}
      />
    );

    expect(screen.getByRole("heading", { name: "Workspace" })).toBeInTheDocument();
    expect(screen.getByText(/Paper Search/i)).toBeInTheDocument();
    expect(screen.getByText(/Research/i)).toBeInTheDocument();
    expect(screen.getByText(/Attention Mechanism/i)).toBeInTheDocument();
    // Standalone dropzone is removed (Rule Item 9)
    expect(screen.queryByText(/Kéo thả tệp PDF bài báo vào đây/i)).not.toBeInTheDocument();
    expect(screen.queryByTestId("toggle-reasoning-btn")).not.toBeInTheDocument();
    expect(screen.queryByTestId("model-selector-btn")).not.toBeInTheDocument();
  });

  it("renders workspace logo horizontally aligned with the Workspace title", () => {
    const { container } = renderWithRouter(
      <UnifiedHeroWorkspace
        inputText=""
        onChangeText={vi.fn()}
        onSendChat={vi.fn()}
        onIngestFile={vi.fn()}
        onOpenPaper={vi.fn()}
      />
    );
    const titleContainer = container.querySelector(".workspace-header-title");
    expect(titleContainer).not.toBeNull();
    expect(titleContainer).toHaveClass("flex-row");
  });

  it("switches to chat mode and renders reasoning control button", () => {
    renderWithRouter(
      <UnifiedHeroWorkspace
        inputText=""
        onChangeText={vi.fn()}
        onSendChat={vi.fn()}
        onIngestFile={vi.fn()}
        onOpenPaper={vi.fn()}
      />
    );

    const chatModeBtn = screen.getByText(/Research/i);
    fireEvent.click(chatModeBtn);

    expect(
      screen.getByPlaceholderText(/How can I help you|Ask research questions/i)
    ).toBeInTheDocument();
    expect(screen.getByTestId("toggle-reasoning-btn")).toBeInTheDocument();
    expect(screen.getByTestId("model-selector-btn")).toBeInTheDocument();
  });

  it("executes search when topic chip is clicked and displays result cards", async () => {
    vi.spyOn(discoveryApi, "search").mockResolvedValue([
      {
        title: "Attention Is All You Need",
        authors: ["Vaswani et al."],
        publication_year: 2017,
        venue: "NeurIPS",
        access_status: "open_access_pdf",
        pdf_url: "https://arxiv.org/pdf/1706.03762.pdf",
      },
    ]);

    const onOpenPaper = vi.fn();
    renderWithRouter(
      <UnifiedHeroWorkspace
        inputText=""
        onChangeText={vi.fn()}
        onSendChat={vi.fn()}
        onIngestFile={vi.fn()}
        onOpenPaper={onOpenPaper}
      />
    );

    const chip = screen.getByText(/Attention Mechanism/i);
    fireEvent.click(chip);

    await waitFor(() => {
      expect(screen.getByText(/Attention Is All You Need/i)).toBeInTheDocument();
      expect(screen.getByText("OPEN ACCESS")).toBeInTheDocument();
    });

    const openReadingBtn = screen.getByText(/Deep Read|Đọc sâu/i);
    fireEvent.click(openReadingBtn);

    expect(onOpenPaper).toHaveBeenCalledWith(
      expect.objectContaining({ title: "Attention Is All You Need" })
    );
  });

  it("renders search results inside horizontal snap carousel track with scrollbar-none and card dimensions", async () => {
    vi.spyOn(discoveryApi, "search").mockResolvedValue([
      {
        title: "Paper 1",
        authors: ["Author 1"],
        publication_year: 2024,
        access_status: "open_access_pdf",
      },
      {
        title: "Paper 2",
        authors: ["Author 2"],
        publication_year: 2024,
        access_status: "open_access_pdf",
      },
    ]);

    renderWithRouter(
      <UnifiedHeroWorkspace
        inputText="Transformer"
        onChangeText={vi.fn()}
        onSendChat={vi.fn()}
        onIngestFile={vi.fn()}
        onOpenPaper={vi.fn()}
      />
    );

    const searchInput = screen.getByPlaceholderText(/Search papers|Search academic papers/i);
    fireEvent.keyDown(searchInput, { key: "Enter", code: "Enter" });

    await waitFor(() => {
      expect(screen.getByTestId("scholarly-carousel-track")).toBeInTheDocument();
    });

    const carouselTrack = screen.getByTestId("scholarly-carousel-track");
    expect(carouselTrack).toHaveClass("overflow-x-auto", "scrollbar-none", "snap-x", "snap-mandatory");

    // Check that cards are wrapped in snap-start items
    const cardItems = screen.getAllByTestId("scholarly-carousel-item");
    expect(cardItems).toHaveLength(2);
    expect(cardItems[0]).toHaveClass("shrink-0", "snap-start");
  });

  it("renders carousel navigation chevrons and triggers smooth scrolling", async () => {
    vi.spyOn(discoveryApi, "search").mockResolvedValue([
      {
        title: "Paper 1",
        authors: ["Author 1"],
        publication_year: 2024,
        access_status: "open_access_pdf",
      },
      {
        title: "Paper 2",
        authors: ["Author 2"],
        publication_year: 2024,
        access_status: "open_access_pdf",
      },
    ]);

    renderWithRouter(
      <UnifiedHeroWorkspace
        inputText="Transformer"
        onChangeText={vi.fn()}
        onSendChat={vi.fn()}
        onIngestFile={vi.fn()}
        onOpenPaper={vi.fn()}
      />
    );

    const searchInput = screen.getByPlaceholderText(/Search papers|Search academic papers/i);
    fireEvent.keyDown(searchInput, { key: "Enter", code: "Enter" });

    await waitFor(() => {
      expect(screen.getByTestId("scholarly-carousel-track")).toBeInTheDocument();
    });

    const carouselTrack = screen.getByTestId("scholarly-carousel-track");
    const scrollByMock = vi.fn();
    carouselTrack.scrollBy = scrollByMock;

    // Simulate track overflow where scrolling right is available
    Object.defineProperty(carouselTrack, "scrollLeft", { configurable: true, value: 0 });
    Object.defineProperty(carouselTrack, "clientWidth", { configurable: true, value: 400 });
    Object.defineProperty(carouselTrack, "scrollWidth", { configurable: true, value: 1200 });

    fireEvent.scroll(carouselTrack);

    await waitFor(() => {
      expect(screen.getByTestId("carousel-next-btn")).toBeInTheDocument();
    });
    expect(screen.queryByTestId("carousel-prev-btn")).not.toBeInTheDocument();

    // Click next button
    fireEvent.click(screen.getByTestId("carousel-next-btn"));
    expect(scrollByMock).toHaveBeenCalledWith({ left: 380, behavior: "smooth" });

    // Now simulate being scrolled to middle where both left and right are available
    Object.defineProperty(carouselTrack, "scrollLeft", { configurable: true, value: 380 });
    fireEvent.scroll(carouselTrack);

    await waitFor(() => {
      expect(screen.getByTestId("carousel-prev-btn")).toBeInTheDocument();
      expect(screen.getByTestId("carousel-next-btn")).toBeInTheDocument();
    });

    // Click prev button
    fireEvent.click(screen.getByTestId("carousel-prev-btn"));
    expect(scrollByMock).toHaveBeenCalledWith({ left: -380, behavior: "smooth" });
  });

  it("renders scholarly skeleton list while search is pending and hides dropzone", async () => {
    let resolveSearch: (val: any) => void;
    const searchPromise = new Promise((resolve) => {
      resolveSearch = resolve;
    });
    vi.spyOn(discoveryApi, "search").mockReturnValue(searchPromise as any);

    renderWithRouter(
      <UnifiedHeroWorkspace
        inputText="Attention"
        onChangeText={vi.fn()}
        onSendChat={vi.fn()}
        onIngestFile={vi.fn()}
        onOpenPaper={vi.fn()}
      />
    );

    const searchInput = screen.getByPlaceholderText(/Search papers|Search academic papers/i);
    fireEvent.keyDown(searchInput, { key: "Enter", code: "Enter" });

    // Skeleton list is rendered with data-testid="scholarly-skeleton-list"
    expect(screen.getByTestId("scholarly-skeleton-list")).toBeInTheDocument();
    // Dropzone is hidden while searching
    expect(screen.queryByText(/Kéo thả tệp PDF/i)).not.toBeInTheDocument();

    // Resolve search
    resolveSearch!([
      {
        title: "Attention Is All You Need",
        authors: ["Ashish Vaswani"],
        publication_year: 2017,
        access_status: "open_access_pdf",
      },
    ]);

    await waitFor(() => {
      expect(screen.queryByTestId("scholarly-skeleton-list")).not.toBeInTheDocument();
      expect(screen.getByText(/Attention Is All You Need/i)).toBeInTheDocument();
    });
  });

  it("toggles between all papers and peer-reviewed papers using the pill filter", async () => {
    vi.spyOn(discoveryApi, "search").mockResolvedValue([
      {
        title: "Paper One (Peer Reviewed)",
        authors: ["Author A"],
        publication_year: 2023,
        access_status: "open_access_pdf",
        is_peer_reviewed: true,
      },
      {
        title: "Paper Two (Preprint)",
        authors: ["Author B"],
        publication_year: 2024,
        access_status: "open_access_pdf",
        is_peer_reviewed: false,
      },
    ]);

    renderWithRouter(
      <UnifiedHeroWorkspace
        inputText="Transformers"
        onChangeText={vi.fn()}
        onSendChat={vi.fn()}
        onIngestFile={vi.fn()}
        onOpenPaper={vi.fn()}
      />
    );

    const searchInput = screen.getByPlaceholderText(/Search papers|Search academic papers/i);
    fireEvent.keyDown(searchInput, { key: "Enter", code: "Enter" });

    await waitFor(() => {
      expect(screen.getByText("Paper One (Peer Reviewed)")).toBeInTheDocument();
      expect(screen.getByText("Paper Two (Preprint)")).toBeInTheDocument();
    });

    // Pill filter buttons
    const peerReviewedBtn = screen.getByTestId("filter-peer-reviewed-btn");
    expect(peerReviewedBtn).toHaveTextContent(/(?:Peer-Reviewed|Đã bình duyệt)\s*\(1\)/i);
    const allBtn = screen.getByTestId("filter-all-btn");
    expect(allBtn).toHaveTextContent(/(?:All|Tất cả)\s*\(2\)/i);

    // Switch to peer-reviewed
    fireEvent.click(peerReviewedBtn);

    expect(screen.getByText("Paper One (Peer Reviewed)")).toBeInTheDocument();
    expect(screen.queryByText("Paper Two (Preprint)")).not.toBeInTheDocument();

    // Switch back to all
    fireEvent.click(allBtn);

    expect(screen.getByText("Paper One (Peer Reviewed)")).toBeInTheDocument();
    expect(screen.getByText("Paper Two (Preprint)")).toBeInTheDocument();
  });

  describe("URL Guardrail & Empty State Handling", () => {
    it("blocks untrusted URL without calling search API and displays polite notice", async () => {
      const searchSpy = vi.spyOn(discoveryApi, "search");

      renderWithRouter(
        <UnifiedHeroWorkspace
          inputText="https://pornhub.com/video"
          onChangeText={vi.fn()}
          onSendChat={vi.fn()}
          onIngestFile={vi.fn()}
          onOpenPaper={vi.fn()}
        />
      );

      const searchInput = screen.getByPlaceholderText(/Search papers|Search academic papers/i);
      fireEvent.keyDown(searchInput, { key: "Enter", code: "Enter" });

      expect(searchSpy).not.toHaveBeenCalled();
      expect(
        screen.getByText(
          /Hệ thống chỉ hỗ trợ liên kết từ các cổng học thuật uy tín/i
        )
      ).toBeInTheDocument();
    });

    it("extracts identifier from arXiv URL and passes ID to search API", async () => {
      const searchSpy = vi
        .spyOn(discoveryApi, "search")
        .mockResolvedValue([]);

      renderWithRouter(
        <UnifiedHeroWorkspace
          inputText="https://arxiv.org/abs/2305.18290"
          onChangeText={vi.fn()}
          onSendChat={vi.fn()}
          onIngestFile={vi.fn()}
          onOpenPaper={vi.fn()}
        />
      );

      const searchInput = screen.getByPlaceholderText(/Search papers|Search academic papers/i);
      fireEvent.keyDown(searchInput, { key: "Enter", code: "Enter" });

      expect(searchSpy).toHaveBeenCalledWith("2305.18290", 8);
    });

    it("extracts identifier from DOI URL and passes DOI to search API", async () => {
      const searchSpy = vi
        .spyOn(discoveryApi, "search")
        .mockResolvedValue([]);

      renderWithRouter(
        <UnifiedHeroWorkspace
          inputText="https://doi.org/10.1145/3805774"
          onChangeText={vi.fn()}
          onSendChat={vi.fn()}
          onIngestFile={vi.fn()}
          onOpenPaper={vi.fn()}
        />
      );

      const searchInput = screen.getByPlaceholderText(/Search papers|Search academic papers/i);
      fireEvent.keyDown(searchInput, { key: "Enter", code: "Enter" });

      expect(searchSpy).toHaveBeenCalledWith("10.1145/3805774", 8);
    });

    it("displays empty state with reset button when search returns 0 results and resets on click", async () => {
      vi.spyOn(discoveryApi, "search").mockResolvedValue([]);
      const onChangeText = vi.fn();

      renderWithRouter(
        <UnifiedHeroWorkspace
          inputText="Unknown Query 12345"
          onChangeText={onChangeText}
          onSendChat={vi.fn()}
          onIngestFile={vi.fn()}
          onOpenPaper={vi.fn()}
        />
      );

      const searchInput = screen.getByPlaceholderText(/Search papers|Search academic papers/i);
      fireEvent.keyDown(searchInput, { key: "Enter", code: "Enter" });

      await waitFor(() => {
        expect(
          screen.getByText("No papers found matching your query.")
        ).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Reset" })).toBeInTheDocument();
      });

      // Click "Reset"
      const resetBtn = screen.getByRole("button", { name: "Reset" });
      fireEvent.click(resetBtn);

      await waitFor(() => {
        expect(
          screen.queryByText("No papers found matching your query.")
        ).not.toBeInTheDocument();
        expect(screen.getByText(/Attention Mechanism/i)).toBeInTheDocument();
      });
      expect(onChangeText).toHaveBeenCalledWith("");
    });

    it("toggles between Cards view and List view for search results", async () => {
      vi.spyOn(discoveryApi, "search").mockResolvedValue([
        {
          title: "Graph Neural Networks in Action",
          authors: ["Kipf et al."],
          publication_year: 2022,
          venue: "ICLR",
          access_status: "open_access_pdf",
          pdf_url: "https://arxiv.org/pdf/2201.00001.pdf",
          citation_count: 320,
          abstract: "A survey of graph neural networks and node representation learning.",
        },
      ]);

      const onOpenPaper = vi.fn();
      renderWithRouter(
        <UnifiedHeroWorkspace
          inputText=""
          onChangeText={vi.fn()}
          onSendChat={vi.fn()}
          onIngestFile={vi.fn()}
          onOpenPaper={onOpenPaper}
        />
      );

      const chip = screen.getByText(/Graph Neural Networks/i);
      fireEvent.click(chip);

      await waitFor(() => {
        expect(screen.getByTestId("scholarly-carousel-track")).toBeInTheDocument();
        expect(screen.getByTestId("view-cards-btn")).toBeInTheDocument();
        expect(screen.getByTestId("view-list-btn")).toBeInTheDocument();
      });

      // Switch to List view
      fireEvent.click(screen.getByTestId("view-list-btn"));

      await waitFor(() => {
        expect(screen.getByTestId("scholarly-list-track")).toBeInTheDocument();
        expect(screen.getByTestId("scholarly-list-item")).toBeInTheDocument();
        expect(screen.getByText("Graph Neural Networks in Action")).toBeInTheDocument();
        expect(screen.getByText(/320 citations/i)).toBeInTheDocument();
        expect(screen.getByText("OPEN ACCESS")).toBeInTheDocument();
      });

      // Click Deep Read button in list view
      fireEvent.click(screen.getByTestId("list-item-deep-read-btn"));
      expect(onOpenPaper).toHaveBeenCalledWith(
        expect.objectContaining({ title: "Graph Neural Networks in Action" })
      );

      // Switch back to Cards view
      fireEvent.click(screen.getByTestId("view-cards-btn"));
      await waitFor(() => {
        expect(screen.getByTestId("scholarly-carousel-track")).toBeInTheDocument();
        expect(screen.queryByTestId("scholarly-list-track")).not.toBeInTheDocument();
      });
    });

    it("automatically syncs search query from URL params and executes search on mount", async () => {
      const searchSpy = vi.spyOn(discoveryApi, "search").mockResolvedValue([
        {
          title: "Graph RAG Paper",
          authors: ["Darren Edge et al."],
          publication_year: 2024,
          venue: "arXiv",
          doi: null,
          arxiv_id: "2404.16130",
          abstract: "Graph RAG paper abstract.",
          access_status: "open_access_pdf",
          pdf_url: "https://arxiv.org/pdf/2404.16130.pdf",
          is_peer_reviewed: false,
        },
      ]);

      const onChangeText = vi.fn();
      renderWithRouter(
        <UnifiedHeroWorkspace
          inputText=""
          onChangeText={onChangeText}
          onSendChat={vi.fn()}
          onIngestFile={vi.fn()}
          onOpenPaper={vi.fn()}
        />,
        ["/dashboard?tab=search&q=Graph+RAG"]
      );

      await waitFor(() => {
        expect(searchSpy).toHaveBeenCalledWith("Graph RAG", 8);
        expect(screen.getByText("Graph RAG Paper")).toBeInTheDocument();
        expect(onChangeText).toHaveBeenCalledWith("Graph RAG");
      });
    });

    it("updates URL search params when switching tabs", async () => {
      let currentLocation = { search: "" };
      function LocationTracker() {
        const loc = useLocation();
        currentLocation = loc;
        return null;
      }

      render(
        <MemoryRouter initialEntries={["/dashboard?tab=search&q=Attention"]}>
          <LocationTracker />
          <UnifiedHeroWorkspace
            inputText="Attention"
            onChangeText={vi.fn()}
            onSendChat={vi.fn()}
            onIngestFile={vi.fn()}
            onOpenPaper={vi.fn()}
          />
        </MemoryRouter>
      );

      const researchBtn = screen.getByText(/Research/i);
      fireEvent.click(researchBtn);

      await waitFor(() => {
        expect(currentLocation.search).toContain("tab=research");
        expect(currentLocation.search).not.toContain("q=Attention");
      });

      const paperSearchBtn = screen.getByText(/Paper Search/i);
      fireEvent.click(paperSearchBtn);

      await waitFor(() => {
        expect(currentLocation.search).toContain("tab=search");
      });
    });
  });
});
