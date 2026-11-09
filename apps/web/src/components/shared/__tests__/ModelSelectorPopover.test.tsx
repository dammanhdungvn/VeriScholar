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
    expect(luna?.badge).toBe("Default");
    expect(luna?.description).toBe("Most efficient for general research & synthesis");

    const terra = FLAGSHIP_MODELS.find((m) => m.id === "gpt-6.1-terra");
    expect(terra?.badge).toBe("Writing");
    expect(terra?.description).toBe("Fast multimodal & academic drafting");

    const sol = FLAGSHIP_MODELS.find((m) => m.id === "gpt-6.1-sol");
    expect(sol?.badge).toBe("Reasoning");
    expect(sol?.description).toBe("Complex proofs, math & causal derivation");

    const astra = FLAGSHIP_MODELS.find((m) => m.id === "gpt-6-astra");
    expect(astra?.badge).toBe("Frontier");
    expect(astra?.description).toBe("Deep exhaustive frontier reasoning");
  });

  it("renders the 4 flagship models and defaults to gpt-6-luna with active checkmark", () => {
    render(<ModelSelectorPopover isOpen={true} onClose={() => {}} />);
    expect(screen.getByText("AI Models")).toBeInTheDocument();
    expect(screen.getByText("GPT-6 Luna")).toBeInTheDocument();
    expect(screen.getByText("GPT-6.1 Terra")).toBeInTheDocument();
    expect(screen.getByText("GPT-6.1 Sol")).toBeInTheDocument();
    expect(screen.getByText("GPT-6 Astra")).toBeInTheDocument();

    // Badges
    expect(screen.getByText("Default")).toBeInTheDocument();
    expect(screen.getByText("Writing")).toBeInTheDocument();
    expect(screen.getByText("Reasoning")).toBeInTheDocument();
    expect(screen.getByText("Frontier")).toBeInTheDocument();

    // Active model checkmark is present
    expect(screen.getByTestId("active-model-check")).toBeInTheDocument();

    // Radical minimalism: no pricing or context clutter in DOM
    expect(screen.queryByText(/\$0\.1 \/ \$0\.5 MTok/)).toBeNull();
    expect(screen.queryByText(/1\.05M ctx/)).toBeNull();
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
