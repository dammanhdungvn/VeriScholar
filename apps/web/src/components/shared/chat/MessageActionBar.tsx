import { useEffect, useRef, useState } from "react";
import { AlertCircle, Check, Copy, ThumbsDown, ThumbsUp, X } from "lucide-react";
import {
  feedbackApi,
  type FeedbackRating,
  type FeedbackSummary,
  type FeedbackTargetType,
} from "@/features/feedback/api/feedbackApi";
import { stripCitationMarkupForCopy } from "./copy-utils";
import { FeedbackModal, type FeedbackModalSubmitPayload } from "./FeedbackModal";
import { cn } from "@/lib/utils";

const UNPERSISTED_CLIENT_MESSAGE_ID_RE =
  /^(?:asst|assistant|user|temp|err|error|local|streaming)-/i;

/**
 * Returns true when a message ID is empty/whitespace or uses an ephemeral client-side
 * prefix for an unpersisted/aborted/errored bubble rather than a backend-persisted ID.
 */
export function isUnpersistedClientMessageId(messageId: string): boolean {
  const trimmed = messageId.trim();
  if (!trimmed) return true;
  return UNPERSISTED_CLIENT_MESSAGE_ID_RE.test(trimmed);
}

export interface MessageActionBarProps {
  messageId: string;
  content: string;
  targetType?: FeedbackTargetType;
  canRate?: boolean;
  initialFeedback?: FeedbackSummary | null;
  enableRetryOnDislike?: boolean;
  onCopyMessage?: (cleanedText: string, messageId: string) => void;
  onFeedbackChange?: (messageId: string, feedback: FeedbackSummary | null) => void;
  onRetryWithFeedback?: (
    category: string | null,
    details: string | null
  ) => void | Promise<void>;
  extraActions?: React.ReactNode;
  className?: string;
}

/**
 * Shared assistant message toolbar providing clean citation-free Copy,
 * Like/Dislike stateful feedback toggling, FeedbackModal workflow, and non-blocking error toast.
 */
export function MessageActionBar({
  messageId,
  content,
  targetType,
  canRate,
  initialFeedback = null,
  enableRetryOnDislike = true,
  onCopyMessage,
  onFeedbackChange,
  onRetryWithFeedback,
  extraActions,
  className,
}: MessageActionBarProps) {
  const ratingEnabled =
    Boolean(targetType) && (canRate ?? !isUnpersistedClientMessageId(messageId));
  const [copied, setCopied] = useState(false);
  const [feedback, setFeedback] = useState<FeedbackSummary | null>(
    initialFeedback ?? null
  );
  const initialFeedbackKey = `${messageId}:${initialFeedback?.rating ?? ""}:${initialFeedback?.category ?? ""}:${initialFeedback?.details ?? ""}:${initialFeedback?.updated_at ?? ""}`;
  const [prevInitialFeedbackKey, setPrevInitialFeedbackKey] =
    useState(initialFeedbackKey);
  if (initialFeedbackKey !== prevInitialFeedbackKey) {
    setPrevInitialFeedbackKey(initialFeedbackKey);
    setFeedback(initialFeedback ?? null);
  }
  const [modalRating, setModalRating] = useState<FeedbackRating | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorToast, setErrorToast] = useState<string | null>(null);

  const copyTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const toastTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current) clearTimeout(copyTimerRef.current);
      if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
    };
  }, []);

  const showErrorToast = (message: string) => {
    if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
    setErrorToast(message);
    toastTimerRef.current = setTimeout(() => {
      setErrorToast(null);
    }, 4500);
  };

  const handleCopy = () => {
    const cleaned = stripCitationMarkupForCopy(content);
    if (navigator?.clipboard?.writeText) {
      navigator.clipboard.writeText(cleaned).catch(() => {});
    }
    setCopied(true);
    onCopyMessage?.(cleaned, messageId);
    if (copyTimerRef.current) clearTimeout(copyTimerRef.current);
    copyTimerRef.current = setTimeout(() => setCopied(false), 2000);
  };

  const handleThumbClick = async (rating: FeedbackRating) => {
    if (!targetType || !ratingEnabled || isSubmitting) return;

    if (feedback?.rating === rating) {
      setIsSubmitting(true);
      try {
        await feedbackApi.deleteFeedback(targetType, messageId);
        setFeedback(null);
        onFeedbackChange?.(messageId, null);
      } catch (err) {
        const msg =
          err instanceof Error && err.message
            ? err.message
            : "Could not remove feedback. Please try again.";
        showErrorToast(msg);
      } finally {
        setIsSubmitting(false);
      }
      return;
    }

    setModalRating(rating);
  };

  const handleModalSubmit = async (payload: FeedbackModalSubmitPayload) => {
    if (!targetType || !ratingEnabled || isSubmitting) return;
    setIsSubmitting(true);
    let submitSucceeded = false;
    try {
      const saved = await feedbackApi.submitFeedback(targetType, messageId, {
        rating: payload.rating,
        category: payload.category,
        details: payload.details,
      });
      setFeedback(saved);
      onFeedbackChange?.(messageId, saved);
      setModalRating(null);
      submitSucceeded = true;
    } catch (err) {
      const msg =
        err instanceof Error && err.message
          ? err.message
          : "Could not submit feedback. Please try again.";
      setModalRating(null);
      showErrorToast(msg);
    } finally {
      setIsSubmitting(false);
    }

    if (
      submitSucceeded &&
      payload.retry &&
      payload.rating === "negative" &&
      onRetryWithFeedback
    ) {
      try {
        await onRetryWithFeedback(payload.category, payload.details);
      } catch (err) {
        const retryMsg =
          err instanceof Error && err.message
            ? err.message
            : "Could not retry response. Please try again.";
        showErrorToast(retryMsg);
      }
    }
  };

  const isPositiveActive = feedback?.rating === "positive";
  const isNegativeActive = feedback?.rating === "negative";

  return (
    <div className={cn("flex flex-col gap-1.5 pt-1 animate-in fade-in duration-200", className)}>
      <div className="flex items-center gap-1.5 text-muted dark:text-zinc-500 text-xs">
        <button
          type="button"
          data-testid={`copy-msg-btn-${messageId}`}
          onClick={handleCopy}
          title="Copy"
          aria-label="Copy"
          className="p-1.5 rounded-lg hover:bg-white dark:hover:bg-[#252320] border border-transparent hover:border-[#e5dfd4] dark:hover:border-[#38332c] hover:text-ink dark:hover:text-zinc-200 transition-all cursor-pointer"
        >
          {copied ? (
            <Check className="w-3.5 h-3.5 text-emerald-500" />
          ) : (
            <Copy className="w-3.5 h-3.5" />
          )}
        </button>

        {ratingEnabled && (
          <>
            <button
              type="button"
              data-testid={`like-msg-btn-${messageId}`}
              onClick={() => void handleThumbClick("positive")}
              disabled={isSubmitting}
              title="Like"
              aria-label="Like"
              aria-pressed={isPositiveActive}
              className={cn(
                "p-1.5 rounded-lg border transition-all cursor-pointer disabled:opacity-50",
                isPositiveActive
                  ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-600 dark:text-emerald-400"
                  : "border-transparent hover:bg-white dark:hover:bg-[#252320] hover:border-[#e5dfd4] dark:hover:border-[#38332c] hover:text-ink dark:hover:text-zinc-200"
              )}
            >
              <ThumbsUp className="w-3.5 h-3.5" />
            </button>

            <button
              type="button"
              data-testid={`dislike-msg-btn-${messageId}`}
              onClick={() => void handleThumbClick("negative")}
              disabled={isSubmitting}
              title="Dislike"
              aria-label="Dislike"
              aria-pressed={isNegativeActive}
              className={cn(
                "p-1.5 rounded-lg border transition-all cursor-pointer disabled:opacity-50",
                isNegativeActive
                  ? "bg-rose-500/10 border-rose-500/30 text-rose-600 dark:text-rose-400"
                  : "border-transparent hover:bg-white dark:hover:bg-[#252320] hover:border-[#e5dfd4] dark:hover:border-[#38332c] hover:text-ink dark:hover:text-zinc-200"
              )}
            >
              <ThumbsDown className="w-3.5 h-3.5" />
            </button>
          </>
        )}

        {extraActions}
      </div>

      {errorToast && (
        <div
          data-testid="feedback-error-toast"
          role="status"
          className="inline-flex items-center gap-2 self-start px-2.5 py-1.5 rounded-lg border border-rose-300 dark:border-rose-800 bg-rose-50/95 dark:bg-rose-950/90 text-rose-800 dark:text-rose-200 text-[11px] shadow-xs"
        >
          <AlertCircle className="w-3.5 h-3.5 shrink-0 text-rose-600 dark:text-rose-400" />
          <span>{errorToast}</span>
          <button
            type="button"
            onClick={() => setErrorToast(null)}
            aria-label="Dismiss feedback error"
            className="p-0.5 rounded hover:bg-black/5 dark:hover:bg-white/10 cursor-pointer"
          >
            <X className="w-3 h-3" />
          </button>
        </div>
      )}

      {ratingEnabled && modalRating !== null && (
        <FeedbackModal
          isOpen={true}
          rating={modalRating}
          enableRetryOnDislike={enableRetryOnDislike}
          initialCategory={
            feedback?.rating === modalRating ? (feedback.category ?? null) : null
          }
          initialDetails={
            feedback?.rating === modalRating ? (feedback.details ?? null) : null
          }
          isSubmitting={isSubmitting}
          onClose={() => setModalRating(null)}
          onSubmit={handleModalSubmit}
        />
      )}
    </div>
  );
}
