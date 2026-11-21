import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import {
  TooltipProvider,
  Tooltip,
  TooltipTrigger,
  TooltipContent,
  ActionTooltip,
} from "../tooltip";

describe("Radix Tooltip & ActionTooltip", () => {
  it("renders ActionTooltip standalone in Vitest without requiring an outer TooltipProvider", () => {
    render(
      <ActionTooltip label="Chat History" side="bottom">
        <button type="button" aria-label="Chat History">
          History
        </button>
      </ActionTooltip>
    );

    const btn = screen.getByRole("button", { name: "Chat History" });
    expect(btn).toBeInTheDocument();
    expect(btn).not.toHaveAttribute("title");
  });

  it("displays tooltip content on focus/hover via Radix Tooltip primitives", async () => {
    render(
      <ActionTooltip label="Undo AI changes" side="bottom" delayDuration={0}>
        <button type="button" aria-label="Undo AI changes">
          UndoIcon
        </button>
      </ActionTooltip>
    );

    const btn = screen.getByRole("button", { name: "Undo AI changes" });
    fireEvent.focus(btn);

    const tooltips = await screen.findAllByRole("tooltip");
    expect(tooltips.length).toBeGreaterThan(0);
    expect(tooltips[0]).toHaveTextContent("Undo AI changes");
  });

  it("exports TooltipProvider, Tooltip, TooltipTrigger, TooltipContent with clean styling", async () => {
    render(
      <TooltipProvider delayDuration={0}>
        <Tooltip defaultOpen>
          <TooltipTrigger asChild>
            <button type="button" aria-label="Trigger">
              Trigger
            </button>
          </TooltipTrigger>
          <TooltipContent data-testid="custom-tooltip-content">
            Tooltip Label
          </TooltipContent>
        </Tooltip>
      </TooltipProvider>
    );

    const content = await screen.findByTestId("custom-tooltip-content");
    expect(content).toBeInTheDocument();
    expect(content).toHaveTextContent("Tooltip Label");
    expect(content.className).toContain("rounded-md");
    expect(content.className).toContain("z-50");
  });
});
