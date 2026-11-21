import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { FeedbackModal } from "../FeedbackModal";

describe("FeedbackModal", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders positive modal with 'What did you like?', exact 4 options, Cancel and Submit (no Submit & Retry)", () => {
    const onSubmit = vi.fn();
    const onClose = vi.fn();

    render(
      <FeedbackModal
        isOpen={true}
        rating="positive"
        enableRetryOnDislike={true}
        onClose={onClose}
        onSubmit={onSubmit}
      />
    );

    expect(
      screen.getByRole("heading", { name: "What did you like?" })
    ).toBeInTheDocument();

    const expectedOptions = [
      "Helpful response",
      "Accurate information",
      "Comprehensive answer",
      "Well formatted",
    ];
    const radios = screen.getAllByRole("radio");
    expect(radios).toHaveLength(4);
    for (const label of expectedOptions) {
      expect(screen.getByRole("radio", { name: label })).toBeInTheDocument();
    }

    const textarea = screen.getByPlaceholderText(
      "Tell us more about your feedback..."
    ) as HTMLTextAreaElement;
    expect(textarea).toBeInTheDocument();
    expect(textarea.maxLength).toBe(1000);

    expect(screen.getByRole("button", { name: "Cancel" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Submit" })).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Submit & Retry" })
    ).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("radio", { name: "Accurate information" }));
    fireEvent.change(textarea, { target: { value: "Clear derivation steps." } });
    fireEvent.click(screen.getByRole("button", { name: "Submit" }));

    expect(onSubmit).toHaveBeenCalledTimes(1);
    expect(onSubmit).toHaveBeenCalledWith({
      rating: "positive",
      category: "accurate_information",
      details: "Clear derivation steps.",
      retry: false,
    });

    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("renders negative modal with enableRetryOnDislike={true}, 'What went wrong?', exact 5 options, and both Submit (retry=false) and Submit & Retry (retry=true)", () => {
    const onSubmit = vi.fn();

    render(
      <FeedbackModal
        isOpen={true}
        rating="negative"
        enableRetryOnDislike={true}
        onClose={vi.fn()}
        onSubmit={onSubmit}
      />
    );

    expect(
      screen.getByRole("heading", { name: "What went wrong?" })
    ).toBeInTheDocument();

    const expectedOptions = [
      "Incorrect information",
      "Unhelpful response",
      "Incomplete answer",
      "Inappropriate content",
      "Poor formatting",
    ];
    const radios = screen.getAllByRole("radio");
    expect(radios).toHaveLength(5);
    for (const label of expectedOptions) {
      expect(screen.getByRole("radio", { name: label })).toBeInTheDocument();
    }

    const submitBtn = screen.getByRole("button", { name: "Submit" });
    const retryBtn = screen.getByRole("button", { name: "Submit & Retry" });
    expect(submitBtn).toBeInTheDocument();
    expect(retryBtn).toBeInTheDocument();

    fireEvent.click(screen.getByRole("radio", { name: "Incomplete answer" }));
    const textarea = screen.getByPlaceholderText(
      "Tell us more about your feedback..."
    );
    fireEvent.change(textarea, { target: { value: "Missing ablation details." } });

    fireEvent.click(submitBtn);
    expect(onSubmit).toHaveBeenLastCalledWith({
      rating: "negative",
      category: "incomplete_answer",
      details: "Missing ablation details.",
      retry: false,
    });

    fireEvent.click(retryBtn);
    expect(onSubmit).toHaveBeenLastCalledWith({
      rating: "negative",
      category: "incomplete_answer",
      details: "Missing ablation details.",
      retry: true,
    });
  });

  it("renders Submit ONLY and hides Submit & Retry when enableRetryOnDislike={false}", () => {
    const onSubmit = vi.fn();

    render(
      <FeedbackModal
        isOpen={true}
        rating="negative"
        enableRetryOnDislike={false}
        onClose={vi.fn()}
        onSubmit={onSubmit}
      />
    );

    expect(
      screen.getByRole("heading", { name: "What went wrong?" })
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Submit" })).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Submit & Retry" })
    ).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("radio", { name: "Poor formatting" }));
    fireEvent.click(screen.getByRole("button", { name: "Submit" }));

    expect(onSubmit).toHaveBeenCalledWith({
      rating: "negative",
      category: "poor_formatting",
      details: null,
      retry: false,
    });
  });
});
