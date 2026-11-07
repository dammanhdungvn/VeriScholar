import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, beforeEach, vi } from "vitest";
import {
  ModelSelectorPopover,
  FLAGSHIP_MODELS,
  getModelDisplayName,
} from "../ModelSelectorPopover";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";

describe("ModelSelectorPopover with Flagship Models", () => {
  beforeEach(() => {
    useDashboardStore.setState({
      selectedModel: "gpt-6-luna",
      isReasoningEnabled: false,
      reasoningEffort: "light",
    });
  });

  it("exports FLAGSHIP_MODELS with exactly the 4 authorized models", () => {
    expect(FLAGSHIP_MODELS).toHaveLength(4);
    const ids = FLAGSHIP_MODELS.map((m) => m.id);
    expect(ids).toEqual([
      "gpt-6-luna",
      "gpt-6.1-terra",
      "gpt-6.1-sol",
      "gpt-6-astra",
    ]);

    const luna = FLAGSHIP_MODELS.find((m) => m.id === "gpt-6-luna");
    expect(luna?.badge).toBe("Default • Efficient");
    expect(luna?.pricing).toBe("$0.1 / $0.5 MTok");
    expect(luna?.contextWindow).toBe("1.05M");
    expect(luna?.cutoff).toBe("May 18, 2026");

    const terra = FLAGSHIP_MODELS.find((m) => m.id === "gpt-6.1-terra");
    expect(terra?.badge).toBe("Writing & Visual");
    expect(terra?.pricing).toBe("$1 / $5 MTok");
    expect(terra?.contextWindow).toBe("1.05M");

    const sol = FLAGSHIP_MODELS.find((m) => m.id === "gpt-6.1-sol");
    expect(sol?.badge).toBe("Near-Astra");
    expect(sol?.pricing).toBe("$2 / $10 MTok");
    expect(sol?.contextWindow).toBe("1.05M");

    const astra = FLAGSHIP_MODELS.find((m) => m.id === "gpt-6-astra");
    expect(astra?.badge).toBe("Flagship Frontier");
    expect(astra?.pricing).toBe("$10 / $50 MTok");
    expect(astra?.contextWindow).toBe("1.05M");
  });

  it("renders the 4 flagship models and defaults to gpt-6-luna", () => {
    render(<ModelSelectorPopover isOpen={true} onClose={() => {}} />);
    expect(screen.getByText("GPT-6 Luna")).toBeInTheDocument();
    expect(screen.getByText("GPT-6.1 Terra")).toBeInTheDocument();
    expect(screen.getByText("GPT-6.1 Sol")).toBeInTheDocument();
    expect(screen.getByText("GPT-6 Astra")).toBeInTheDocument();

    // Badges
    expect(screen.getByText("Default • Efficient")).toBeInTheDocument();
    expect(screen.getByText("Writing & Visual")).toBeInTheDocument();
    expect(screen.getByText("Near-Astra")).toBeInTheDocument();
    expect(screen.getByText("Flagship Frontier")).toBeInTheDocument();

    // Check pricing & context specs are displayed
    expect(screen.getByText(/\$0\.1 \/ \$0\.5 MTok/)).toBeInTheDocument();
    expect(screen.getByText(/\$10 \/ \$50 MTok/)).toBeInTheDocument();
  });

  it("automatically activates reasoning when selecting GPT-6.1 Sol or GPT-6 Astra", () => {
    render(<ModelSelectorPopover isOpen={true} onClose={() => {}} />);

    // Select GPT-6.1 Sol
    const solBtn = screen.getByRole("button", { name: /GPT-6.1 Sol/i });
    fireEvent.click(solBtn);
    expect(useDashboardStore.getState().selectedModel).toBe("gpt-6.1-sol");
    expect(useDashboardStore.getState().isReasoningEnabled).toBe(true);
    expect(useDashboardStore.getState().reasoningEffort).toBe("medium");

    // Manually disable reasoning to verify Astra also auto-activates
    useDashboardStore.setState({ isReasoningEnabled: false, reasoningEffort: "light" });
    const astraBtn = screen.getByRole("button", { name: /GPT-6 Astra/i });
    fireEvent.click(astraBtn);
    expect(useDashboardStore.getState().selectedModel).toBe("gpt-6-astra");
    expect(useDashboardStore.getState().isReasoningEnabled).toBe(true);
    expect(useDashboardStore.getState().reasoningEffort).toBe("medium");
  });

  it("does not force reasoning when selecting GPT-6 Luna or GPT-6.1 Terra", () => {
    useDashboardStore.setState({ isReasoningEnabled: false, reasoningEffort: "light" });
    render(<ModelSelectorPopover isOpen={true} onClose={() => {}} />);

    const lunaBtn = screen.getByRole("button", { name: /GPT-6 Luna/i });
    fireEvent.click(lunaBtn);
    expect(useDashboardStore.getState().selectedModel).toBe("gpt-6-luna");
    expect(useDashboardStore.getState().isReasoningEnabled).toBe(false);

    const terraBtn = screen.getByRole("button", { name: /GPT-6.1 Terra/i });
    fireEvent.click(terraBtn);
    expect(useDashboardStore.getState().selectedModel).toBe("gpt-6.1-terra");
    expect(useDashboardStore.getState().isReasoningEnabled).toBe(false);
  });

  it("getModelDisplayName correctly returns flagship display names", () => {
    expect(getModelDisplayName("gpt-6-luna")).toBe("GPT-6 Luna");
    expect(getModelDisplayName("gpt-6.1-terra")).toBe("GPT-6.1 Terra");
    expect(getModelDisplayName("gpt-6.1-sol")).toBe("GPT-6.1 Sol");
    expect(getModelDisplayName("gpt-6-astra")).toBe("GPT-6 Astra");
    expect(getModelDisplayName("custom-model")).toBe("custom-model");
  });

  it("supports controlled mode with selectedModel and onSelectModel props", () => {
    const handleSelect = vi.fn();
    const handleClose = vi.fn();

    render(
      <ModelSelectorPopover
        isOpen={true}
        selectedModel="gpt-6-luna"
        onSelectModel={handleSelect}
        onClose={handleClose}
      />
    );

    const astraOption = screen.getByTestId("model-option-gpt-6-astra");
    fireEvent.click(astraOption);

    expect(handleSelect).toHaveBeenCalledWith("gpt-6-astra");
    expect(handleClose).toHaveBeenCalledTimes(1);
  });

  it("closes on Escape key press", () => {
    const handleClose = vi.fn();
    render(<ModelSelectorPopover isOpen={true} onClose={handleClose} />);

    fireEvent.keyDown(document, { key: "Escape" });
    expect(handleClose).toHaveBeenCalledTimes(1);
  });

  it("does not render when isOpen is false", () => {
    render(<ModelSelectorPopover isOpen={false} onClose={vi.fn()} />);
    expect(screen.queryByTestId("model-selector-popover")).not.toBeInTheDocument();
  });

  it("renders with scrollable max height and z-50 to prevent clipping", () => {
    render(<ModelSelectorPopover isOpen={true} onClose={vi.fn()} />);
    const popover = screen.getByTestId("model-selector-popover");
    expect(popover).toHaveClass("z-50");
    expect(popover.className).toContain("max-h-[min(480px,calc(100vh-140px))]");
    expect(popover).toHaveClass("overflow-y-auto");
  });

  it("preserves existing reasoning effort setting when switching to another reasoning model", () => {
    useDashboardStore.setState({
      selectedModel: "gpt-6.1-sol",
      isReasoningEnabled: true,
      reasoningEffort: "high",
    });

    render(<ModelSelectorPopover isOpen={true} onClose={vi.fn()} />);
    const astraBtn = screen.getByRole("button", { name: /GPT-6 Astra/i });
    fireEvent.click(astraBtn);

    expect(useDashboardStore.getState().selectedModel).toBe("gpt-6-astra");
    expect(useDashboardStore.getState().isReasoningEnabled).toBe(true);
    expect(useDashboardStore.getState().reasoningEffort).toBe("high");
  });

  it("store reset() restores selectedModel to gpt-6-luna", () => {
    useDashboardStore.setState({ selectedModel: "gpt-6-astra" });
    expect(useDashboardStore.getState().selectedModel).toBe("gpt-6-astra");

    useDashboardStore.getState().reset();
    expect(useDashboardStore.getState().selectedModel).toBe("gpt-6-luna");
  });
});
