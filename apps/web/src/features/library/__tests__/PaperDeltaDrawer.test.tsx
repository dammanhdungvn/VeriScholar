import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { PaperDeltaDrawer } from "../components/PaperDeltaDrawer";
import { libraryApi } from "../api/libraryApi";

describe("PaperDeltaDrawer", () => {
  const mockDelta = {
    document_id: "doc-1",
    title: "Attention Is All You Need",
    authors: ["Ashish Vaswani", "Noam Shazeer"],
    publication_year: 2017,
    technical_delta: {
      inherited_foundation: "Recurrent seq2seq alignment",
      breakthrough_delta: "Pure self-attention without recurrence",
      unsolved_bottleneck: "O(N^2) memory complexity",
    },
    ancestors: [
      { id: "anc-1", title: "Neural Machine Translation", relation: "EXTENDS" },
    ],
    descendants: [
      { id: "desc-1", title: "FlashAttention", relation: "SOLVES" },
    ],
  };

  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders the 3 golden delta cards cleanly", () => {
    render(
      <PaperDeltaDrawer
        isOpen={true}
        onClose={() => {}}
        data={mockDelta}
        onOpenDossier={() => {}}
      />
    );
    expect(screen.getByText(/Inherited Foundation/i)).toBeDefined();
    expect(screen.getByText(/Breakthrough Delta/i)).toBeDefined();
    expect(screen.getByText(/Unsolved Vulnerability/i)).toBeDefined();
    expect(
      screen.getByText(/Pure self-attention without recurrence/i)
    ).toBeDefined();
    expect(screen.getByText(/Recurrent seq2seq alignment/i)).toBeDefined();
    expect(screen.getByText(/O\(N\^2\) memory complexity/i)).toBeDefined();
  });

  it("renders paper header details including authors, year badge, and citations count", () => {
    render(
      <PaperDeltaDrawer
        isOpen={true}
        onClose={() => {}}
        data={mockDelta}
        citationsCount={42}
        onOpenDossier={() => {}}
      />
    );
    expect(screen.getByText("Attention Is All You Need")).toBeDefined();
    expect(screen.getByText(/Ashish Vaswani, Noam Shazeer/i)).toBeDefined();
    expect(screen.getByText("2017")).toBeDefined();
    expect(screen.getByText(/42 citations/i)).toBeDefined();
  });

  it("renders 1-hop lineage ancestors and descendants", () => {
    render(
      <PaperDeltaDrawer
        isOpen={true}
        onClose={() => {}}
        data={mockDelta}
        onOpenDossier={() => {}}
      />
    );
    expect(screen.getByText(/Neural Machine Translation/i)).toBeDefined();
    expect(screen.getByText(/EXTENDS/i)).toBeDefined();
    expect(screen.getByText(/FlashAttention/i)).toBeDefined();
    expect(screen.getByText(/SOLVES/i)).toBeDefined();
  });

  it("triggers action button callbacks: reader, studio, dossier, and close", () => {
    const handleClose = vi.fn();
    const handleOpenReader = vi.fn();
    const handleOpenStudio = vi.fn();
    const handleOpenDossier = vi.fn();

    render(
      <PaperDeltaDrawer
        isOpen={true}
        onClose={handleClose}
        data={mockDelta}
        onOpenReader={handleOpenReader}
        onOpenStudio={handleOpenStudio}
        onOpenDossier={handleOpenDossier}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: /Open in Reader/i }));
    expect(handleOpenReader).toHaveBeenCalledWith("doc-1");

    fireEvent.click(screen.getByRole("button", { name: /Open Studio/i }));
    expect(handleOpenStudio).toHaveBeenCalledWith("doc-1");

    fireEvent.click(
      screen.getByRole("button", { name: /Synthesize Cluster Dossier/i })
    );
    expect(handleOpenDossier).toHaveBeenCalledWith("doc-1", "Attention Is All You Need");

    fireEvent.click(screen.getByRole("button", { name: /Close drawer/i }));
    expect(handleClose).toHaveBeenCalledTimes(1);
  });

  it("fetches delta from API when documentId is provided without data", async () => {
    const getDeltaSpy = vi.spyOn(libraryApi, "getTechnicalDelta").mockResolvedValue(mockDelta);

    render(
      <PaperDeltaDrawer
        isOpen={true}
        onClose={() => {}}
        documentId="doc-1"
        onOpenDossier={() => {}}
      />
    );

    await waitFor(() => {
      expect(getDeltaSpy).toHaveBeenCalledWith("doc-1");
      expect(screen.getByText("Attention Is All You Need")).toBeDefined();
    });
  });

  it("returns null or stays hidden when isOpen is false", () => {
    const { container } = render(
      <PaperDeltaDrawer
        isOpen={false}
        onClose={() => {}}
        data={mockDelta}
        onOpenDossier={() => {}}
      />
    );
    expect(container.firstChild).toBeNull();
  });
});
