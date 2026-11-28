import { useState } from "react";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import { ThumbsDown, ThumbsUp } from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
} from "@/components/ui/dialog";
import type {
  FeedbackCategory,
  FeedbackRating,
} from "@/features/feedback/api/feedbackApi";
import { cn } from "@/lib/utils";

export interface FeedbackModalSubmitPayload {
  rating: FeedbackRating;
  category: string | null;
  details: string | null;
  retry: boolean;
}

export interface FeedbackModalProps {
  isOpen: boolean;
  rating: FeedbackRating;
  enableRetryOnDislike?: boolean;
  initialCategory?: string | null;
  initialDetails?: string | null;
  isSubmitting?: boolean;
  onClose: () => void;
  onSubmit: (payload: FeedbackModalSubmitPayload) => void | Promise<void>;
}

interface FeedbackCategoryOption {
  value: FeedbackCategory;
  label: string;
}

const POSITIVE_FEEDBACK_OPTIONS: readonly FeedbackCategoryOption[] = [
  { value: "helpful_response", label: "Helpful response" },
  { value: "accurate_information", label: "Accurate information" },
  { value: "comprehensive_answer", label: "Comprehensive answer" },
  { value: "well_formatted", label: "Well formatted" },
] as const;

const NEGATIVE_FEEDBACK_OPTIONS: readonly FeedbackCategoryOption[] = [
  { value: "incorrect_information", label: "Incorrect information" },
  { value: "unhelpful_response", label: "Unhelpful response" },
  { value: "incomplete_answer", label: "Incomplete answer" },
  { value: "inappropriate_content", label: "Inappropriate content" },
  { value: "poor_formatting", label: "Poor formatting" },
] as const;

const MAX_FEEDBACK_DETAILS_LENGTH = 1000;

function FeedbackModalBody({
  rating,
  enableRetryOnDislike,
  initialCategory,
  initialDetails,
  isSubmitting,
  onClose,
  onSubmit,
}: {
  rating: FeedbackRating;
  enableRetryOnDislike: boolean;
  initialCategory: string | null;
  initialDetails: string | null;
  isSubmitting: boolean;
  onClose: () => void;
  onSubmit: (payload: FeedbackModalSubmitPayload) => void | Promise<void>;
}) {
  const [selectedCategory, setSelectedCategory] = useState<string | null>(
    initialCategory
  );
  const [details, setDetails] = useState<string>(initialDetails ?? "");

  const isPositive = rating === "positive";
  const heading = isPositive ? "What did you like?" : "What went wrong?";
  const options = isPositive
    ? POSITIVE_FEEDBACK_OPTIONS
    : NEGATIVE_FEEDBACK_OPTIONS;
  const showRetryButton = !isPositive && enableRetryOnDislike;

  const submitPayload = (retry: boolean) => {
    const trimmedDetails = details.trim();
    void onSubmit({
      rating,
      category: selectedCategory ?? null,
      details: trimmedDetails ? trimmedDetails : null,
      retry,
    });
  };

  return (
    <DialogContent
      aria-describedby={undefined}
      data-testid="feedback-modal"
      className="sm:max-w-md bg-white dark:bg-[#1e1d1a] border border-[#e5dfd4] dark:border-[#332f28] text-ink dark:text-zinc-100 rounded-xl shadow-2xl p-5 font-sans gap-4"
    >
      <DialogHeader>
        <div className="flex items-center gap-2.5 pr-6">
          <div
            className={cn(
              "w-7 h-7 rounded-lg flex items-center justify-center shrink-0 border",
              isPositive
                ? "bg-emerald-500/10 border-emerald-500/20 text-emerald-600 dark:text-emerald-400"
                : "bg-rose-500/10 border-rose-500/20 text-rose-600 dark:text-rose-400"
            )}
          >
            {isPositive ? (
              <ThumbsUp className="w-3.5 h-3.5" />
            ) : (
              <ThumbsDown className="w-3.5 h-3.5" />
            )}
          </div>
          <DialogPrimitive.Title asChild>
            <h2 className="font-serif font-semibold text-base text-ink dark:text-zinc-100">
              {heading}
            </h2>
          </DialogPrimitive.Title>
        </div>
        <DialogPrimitive.Description className="sr-only">
          Share optional details to help improve assistant responses.
        </DialogPrimitive.Description>
      </DialogHeader>

      <div className="space-y-4">
        <div role="radiogroup" aria-label={heading} className="space-y-1.5">
          {options.map((option) => {
            const isSelected = selectedCategory === option.value;
            return (
              <label
                key={option.value}
                className={cn(
                  "flex items-center gap-2.5 px-3 py-2 rounded-lg border text-xs cursor-pointer transition-colors select-none",
                  isSelected
                    ? "bg-[#f6efe6] dark:bg-[#2a251f] border-[#cc785c]/60 text-ink dark:text-zinc-100 font-medium"
                    : "bg-[#faf8f4] dark:bg-[#252320] border-[#e6dfd8] dark:border-[#332f28] text-body dark:text-zinc-300 hover:bg-[#f4efe6] dark:hover:bg-[#2b2824]"
                )}
              >
                <input
                  type="radio"
                  name="feedback-category"
                  value={option.value}
                  checked={isSelected}
                  disabled={isSubmitting}
                  onChange={() => setSelectedCategory(option.value)}
                  className="h-3.5 w-3.5 accent-[#cc785c] cursor-pointer"
                />
                <span>{option.label}</span>
              </label>
            );
          })}
        </div>

        <div className="space-y-1">
          <textarea
            value={details}
            onChange={(e) => setDetails(e.target.value)}
            maxLength={MAX_FEEDBACK_DETAILS_LENGTH}
            rows={3}
            disabled={isSubmitting}
            placeholder="Tell us more about your feedback..."
            className="w-full resize-none rounded-lg border border-[#e6dfd8] dark:border-[#332f28] bg-[#faf8f4] dark:bg-[#171614] px-3 py-2 text-xs text-ink dark:text-zinc-100 placeholder:text-muted dark:placeholder:text-zinc-500 focus:outline-none focus:border-[#cc785c] dark:focus:border-[#cc785c] transition-colors"
          />
          <div className="flex justify-end text-[10px] font-sans tabular-nums text-muted dark:text-zinc-500">
            {details.length}/{MAX_FEEDBACK_DETAILS_LENGTH}
          </div>
        </div>
      </div>

      <DialogFooter className="pt-1 flex-row justify-end gap-2 sm:space-x-0">
        <button
          type="button"
          onClick={onClose}
          disabled={isSubmitting}
          className="px-3 py-1.5 rounded-lg text-xs font-medium border border-[#e5dfd4] dark:border-[#38332c] bg-transparent hover:bg-[#f4efe6] dark:hover:bg-[#2a2723] text-muted dark:text-zinc-300 transition-colors cursor-pointer disabled:opacity-50"
        >
          Cancel
        </button>
        <button
          type="button"
          onClick={() => submitPayload(false)}
          disabled={isSubmitting}
          className={cn(
            "px-3.5 py-1.5 rounded-lg text-xs font-medium transition-colors cursor-pointer disabled:opacity-50",
            showRetryButton
              ? "border border-[#e5dfd4] dark:border-[#38332c] bg-[#faf8f4] dark:bg-[#252320] hover:bg-[#efe9de] dark:hover:bg-[#2f2c28] text-ink dark:text-zinc-100"
              : "bg-[#cc785c] hover:bg-[#b8674d] text-white shadow-xs"
          )}
        >
          Submit
        </button>
        {showRetryButton && (
          <button
            type="button"
            onClick={() => submitPayload(true)}
            disabled={isSubmitting}
            className="px-3.5 py-1.5 rounded-lg text-xs font-medium bg-[#cc785c] hover:bg-[#b8674d] text-white shadow-xs transition-colors cursor-pointer disabled:opacity-50"
          >
            Submit &amp; Retry
          </button>
        )}
      </DialogFooter>
    </DialogContent>
  );
}

/**
 * Clean dark/light feedback modal matching alphaXiv's radio-category + optional comment flow.
 */
export function FeedbackModal({
  isOpen,
  rating,
  enableRetryOnDislike = true,
  initialCategory = null,
  initialDetails = null,
  isSubmitting = false,
  onClose,
  onSubmit,
}: FeedbackModalProps) {
  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open && !isSubmitting) {
          onClose();
        }
      }}
    >
      {isOpen && (
        <FeedbackModalBody
          key={`${rating}-${initialCategory ?? ""}-${initialDetails ?? ""}`}
          rating={rating}
          enableRetryOnDislike={enableRetryOnDislike}
          initialCategory={initialCategory}
          initialDetails={initialDetails}
          isSubmitting={isSubmitting}
          onClose={onClose}
          onSubmit={onSubmit}
        />
      )}
    </Dialog>
  );
}
