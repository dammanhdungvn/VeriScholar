import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { ConfirmModal } from "../ConfirmModal";

describe("ConfirmModal", () => {
  it("renders nothing when closed", () => {
    render(
      <ConfirmModal
        isOpen={false}
        title="Delete Document"
        description="Are you sure?"
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
      />
    );
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("renders styled confirmation dialog, invokes onConfirm and onCancel, and handles Escape key", () => {
    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    render(
      <ConfirmModal
        isOpen={true}
        title="Delete Research Session"
        description='Are you sure you want to delete session "Attention Is All You Need"? This action cannot be undone.'
        confirmLabel="Delete Session"
        cancelLabel="Cancel"
        onConfirm={onConfirm}
        onCancel={onCancel}
      />
    );

    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(screen.getByText("Delete Research Session")).toBeInTheDocument();

    const confirmBtn = screen.getByRole("button", { name: "Delete Session" });
    expect(confirmBtn.className).toContain("bg-rose-600");
    fireEvent.click(confirmBtn);
    expect(onConfirm).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onCancel).toHaveBeenCalledTimes(1);

    fireEvent.keyDown(window, { key: "Escape" });
    expect(onCancel).toHaveBeenCalledTimes(2);
  });

  it("disables buttons and ignores Escape while isLoading is true", () => {
    const onCancel = vi.fn();
    render(
      <ConfirmModal
        isOpen={true}
        title="Delete Document"
        description="Confirm deletion"
        confirmLabel="Delete Document"
        isLoading={true}
        onConfirm={vi.fn()}
        onCancel={onCancel}
      />
    );

    expect(screen.getByRole("button", { name: /Delete Document/i })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Cancel" })).toBeDisabled();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(onCancel).not.toHaveBeenCalled();
  });
});
