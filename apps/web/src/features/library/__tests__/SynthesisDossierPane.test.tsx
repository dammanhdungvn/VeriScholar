import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import { SynthesisDossierPane, TradeOffMatrixTable } from "../components/SynthesisDossierPane";
import { libraryApi } from "../api/libraryApi";

describe("SynthesisDossierPane", () => {
  const mockDossier = {
    cluster_id: "cluster-transformer",
    topic_name: "Attention Mechanisms & Foundation Models",
    synthesis_narrative_markdown: "# Evolution of Attention\nSelf-attention replaced recurrence via $O(N^2)$ dot-products.",
    trade_off_matrix: [
      {
        paper_title: "Attention Is All You Need",
        year: 2017,
        core_mechanism: "Scaled Dot-Product Self-Attention",
        primary_advantage: "Full parallelization across sequence length",
        major_limitation: "O(N^2) memory complexity ceiling",
      },
      {
        paper_title: "FlashAttention",
        year: 2022,
        core_mechanism: "Tiled SRAM exact IO-aware attention",
        primary_advantage: "2-4x speedup, sub-quadratic IO overhead",
        major_limitation: "Single-GPU SRAM cache boundaries",
      },
    ],
    open_frontiers: [
      "Sub-quadratic associative recall without precision degradation",
      "Exact long-context retrieval across multi-million token sequences",
    ],
  };

  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders the living synthesis narrative, trade-off matrix, and open frontiers", () => {
    render(
      <SynthesisDossierPane
        isOpen={true}
        onClose={() => {}}
        data={mockDossier}
      />
    );

    // Header & narrative
    expect(screen.getByText("Attention Mechanisms & Foundation Models")).toBeDefined();
    expect(screen.getByText(/Evolution of Attention/i)).toBeDefined();

    // Trade-off matrix
    expect(screen.getByText("Attention Is All You Need")).toBeDefined();
    expect(screen.getByText("Scaled Dot-Product Self-Attention")).toBeDefined();
    expect(screen.getByText("FlashAttention")).toBeDefined();
    expect(screen.getByText("Tiled SRAM exact IO-aware attention")).toBeDefined();
    expect(screen.getByText("O(N^2) memory complexity ceiling")).toBeDefined();

    // Open Frontiers
    expect(screen.getByText(/Sub-quadratic associative recall/i)).toBeDefined();
    expect(screen.getByText(/Exact long-context retrieval/i)).toBeDefined();
  });

  it("copies academic synthesis narrative and matrix to clipboard", async () => {
    const writeTextMock = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, {
      clipboard: {
        writeText: writeTextMock,
      },
    });

    render(
      <SynthesisDossierPane
        isOpen={true}
        onClose={() => {}}
        data={mockDossier}
      />
    );

    const copyBtn = screen.getByRole("button", { name: /Copy Academic Synthesis/i });
    fireEvent.click(copyBtn);

    expect(writeTextMock).toHaveBeenCalled();
    const copiedText = writeTextMock.mock.calls[0][0];
    expect(copiedText).toContain("# Evolution of Attention");
    expect(copiedText).toContain("Attention Is All You Need");

    await waitFor(() => {
      expect(screen.getByText(/Copied/i)).toBeDefined();
    });
  });

  it("renders TradeOffMatrixTable standalone cleanly", () => {
    render(<TradeOffMatrixTable matrix={mockDossier.trade_off_matrix} />);
    expect(screen.getByText("Attention Is All You Need")).toBeDefined();
    expect(screen.getByText("2017")).toBeDefined();
    expect(screen.getByText("FlashAttention")).toBeDefined();
    expect(screen.getByText("2022")).toBeDefined();
  });

  it("fetches cluster synthesis when data prop is not passed", async () => {
    const synthesizeSpy = vi.spyOn(libraryApi, "synthesizeCluster").mockResolvedValue(mockDossier);

    render(
      <SynthesisDossierPane
        isOpen={true}
        onClose={() => {}}
        clusterId="cluster-transformer"
        topicName="Attention Mechanisms & Foundation Models"
        documentIds={["doc-1", "doc-2"]}
      />
    );

    await waitFor(() => {
      expect(synthesizeSpy).toHaveBeenCalledWith({
        cluster_id: "cluster-transformer",
        topic_name: "Attention Mechanisms & Foundation Models",
        document_ids: ["doc-1", "doc-2"],
        folder_id: undefined,
      });
      expect(screen.getByText("Attention Is All You Need")).toBeDefined();
    });
  });

  it("returns null when isOpen is false", () => {
    const { container } = render(
      <SynthesisDossierPane
        isOpen={false}
        onClose={() => {}}
        data={mockDossier}
      />
    );
    expect(container.firstChild).toBeNull();
  });

  it("clears previous dossier content and displays loading state when cluster changes", async () => {
    let resolveSecondCall: (val: any) => void;
    const secondCallPromise = new Promise((resolve) => {
      resolveSecondCall = resolve;
    });

    vi.spyOn(libraryApi, "synthesizeCluster").mockImplementation(async (payload) => {
      if (payload.cluster_id === "cluster-diffusion-uncached") {
        return secondCallPromise as any;
      }
      return mockDossier;
    });

    const { rerender } = render(
      <SynthesisDossierPane
        isOpen={true}
        onClose={() => {}}
        clusterId="cluster-transformer"
        topicName="Attention Mechanisms & Foundation Models"
        documentIds={["doc-1", "doc-2"]}
      />
    );

    await waitFor(() => {
      expect(screen.getByText("Attention Is All You Need")).toBeDefined();
    });

    // Switch cluster
    rerender(
      <SynthesisDossierPane
        isOpen={true}
        onClose={() => {}}
        clusterId="cluster-diffusion-uncached"
        topicName="Diffusion Generative Models"
        documentIds={["doc-3"]}
      />
    );

    // Stale content must be cleared and loading spinner shown
    expect(screen.getByText(/Generating living cluster synthesis/i)).toBeDefined();
    expect(screen.queryByText("Attention Is All You Need")).toBeNull();

    await act(async () => {
      resolveSecondCall!({
        cluster_id: "cluster-diffusion-uncached",
        topic_name: "Diffusion Generative Models",
        synthesis_narrative_markdown: "# Diffusion Review\nScore-based generative models.",
        trade_off_matrix: [
          {
            paper_title: "DDPM",
            year: 2020,
            core_mechanism: "Denoising Diffusion Probabilistic Models",
            primary_advantage: "High sample quality",
            major_limitation: "Slow sampling steps",
          },
        ],
        open_frontiers: ["Fast sampling ODEs"],
      });
    });

    await waitFor(() => {
      expect(screen.getByText("DDPM")).toBeDefined();
      expect(screen.getByText("High sample quality")).toBeDefined();
    });
  });
});
