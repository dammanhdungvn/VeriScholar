import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import {
  ModelSelectorPopover,
  PRIMARY_MODELS,
  SECONDARY_MODELS,
} from "../ModelSelectorPopover";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";

describe("ModelSelectorPopover Component", () => {
  beforeEach(() => {
    useDashboardStore.setState({
      selectedModel: "gpt-4o-mini",
      reasoningEffort: "light",
      isReasoningEnabled: false,
    });
  });

  it("renders primary OpenAI models immediately when opening the popover", () => {
    expect(PRIMARY_MODELS).toHaveLength(4);
    expect(SECONDARY_MODELS).toHaveLength(4);

    render(<ModelSelectorPopover isOpen={true} onClose={vi.fn()} />);

    // Primary models should be visible
    expect(screen.getByText("GPT-4o mini")).toBeInTheDocument();
    expect(screen.getByText("Fast")).toBeInTheDocument();

    expect(screen.getByText("GPT-4o")).toBeInTheDocument();
    expect(screen.getByText("Flagship")).toBeInTheDocument();

    expect(screen.getByText("o3-mini")).toBeInTheDocument();
    expect(screen.getByText("Reasoning")).toBeInTheDocument();

    expect(screen.getByText("o1")).toBeInTheDocument();
    expect(screen.getByText("Deep Think")).toBeInTheDocument();

    // Secondary models should NOT be visible initially
    expect(screen.queryByText("GPT-4.1")).not.toBeInTheDocument();
    expect(screen.queryByText("GPT-4.1 mini")).not.toBeInTheDocument();
    expect(screen.queryByText("o1-mini")).not.toBeInTheDocument();
    expect(screen.queryByText("GPT-4 Turbo")).not.toBeInTheDocument();
  });

  it("reveals secondary OpenAI models when clicking 'Xem thêm' / 'More models' button", () => {
    render(<ModelSelectorPopover isOpen={true} onClose={vi.fn()} />);

    // Toggle button should exist
    const moreBtn = screen.getByTestId("toggle-more-models-btn");
    expect(moreBtn).toBeInTheDocument();

    // Click to expand
    fireEvent.click(moreBtn);

    // Secondary models should now be visible
    expect(screen.getByText("GPT-4.1")).toBeInTheDocument();
    expect(screen.getByText("New")).toBeInTheDocument();

    expect(screen.getByText("GPT-4.1 mini")).toBeInTheDocument();
    expect(screen.getByText("Balanced")).toBeInTheDocument();

    expect(screen.getByText("o1-mini")).toBeInTheDocument();
    expect(screen.getByText("STEM")).toBeInTheDocument();

    expect(screen.getByText("GPT-4 Turbo")).toBeInTheDocument();
    expect(screen.getByText("Legacy")).toBeInTheDocument();

    // Click again to collapse
    fireEvent.click(moreBtn);
    expect(screen.queryByText("GPT-4.1")).not.toBeInTheDocument();
    expect(screen.queryByText("GPT-4 Turbo")).not.toBeInTheDocument();
  });

  it("updates selectedModel via Zustand store and calls onClose when a model is selected", () => {
    const handleClose = vi.fn();
    render(<ModelSelectorPopover isOpen={true} onClose={handleClose} />);

    const o3MiniOption = screen.getByTestId("model-option-o3-mini");
    fireEvent.click(o3MiniOption);

    // Zustand store should be updated
    expect(useDashboardStore.getState().selectedModel).toBe("o3-mini");
    expect(handleClose).toHaveBeenCalledTimes(1);
  });

  it("supports controlled mode with selectedModel and onSelectModel props", () => {
    const handleSelect = vi.fn();
    const handleClose = vi.fn();

    render(
      <ModelSelectorPopover
        isOpen={true}
        selectedModel="gpt-4o"
        onSelectModel={handleSelect}
        onClose={handleClose}
      />
    );

    const o1Option = screen.getByTestId("model-option-o1");
    fireEvent.click(o1Option);

    expect(handleSelect).toHaveBeenCalledWith("o1");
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
});
