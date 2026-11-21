import { apiClient } from "@/lib/api-client";

export type FeedbackTargetType =
  | "session_turn"
  | "graph_message"
  | "draft_message";

export type FeedbackRating = "positive" | "negative";

export type PositiveFeedbackCategory =
  | "helpful_response"
  | "accurate_information"
  | "comprehensive_answer"
  | "well_formatted";

export type NegativeFeedbackCategory =
  | "incorrect_information"
  | "unhelpful_response"
  | "incomplete_answer"
  | "inappropriate_content"
  | "poor_formatting";

export type FeedbackCategory =
  | PositiveFeedbackCategory
  | NegativeFeedbackCategory;

export interface FeedbackSummary {
  rating: FeedbackRating;
  category?: string | null;
  details?: string | null;
  updated_at: string;
}

export interface FeedbackUpsertPayload {
  rating: FeedbackRating;
  category?: string | null;
  details?: string | null;
}

export interface FeedbackContextPayload {
  category?: string | null;
  details?: string | null;
  reference_message_id?: string | null;
}

export const feedbackApi = {
  /**
   * PUT /api/v1/feedback/{target_type}/{target_id}
   * Create or update positive/negative feedback on an assistant message.
   */
  async submitFeedback(
    targetType: FeedbackTargetType,
    targetId: string,
    payload: FeedbackUpsertPayload
  ): Promise<FeedbackSummary> {
    return apiClient<FeedbackSummary>(
      `/feedback/${encodeURIComponent(targetType)}/${encodeURIComponent(targetId)}`,
      {
        method: "PUT",
        body: JSON.stringify({
          rating: payload.rating,
          category: payload.category ?? null,
          details: payload.details ?? null,
        }),
      }
    );
  },

  /**
   * DELETE /api/v1/feedback/{target_type}/{target_id}
   * Idempotently remove feedback on an assistant message.
   */
  async deleteFeedback(
    targetType: FeedbackTargetType,
    targetId: string
  ): Promise<void> {
    return apiClient<void>(
      `/feedback/${encodeURIComponent(targetType)}/${encodeURIComponent(targetId)}`,
      {
        method: "DELETE",
      }
    );
  },
};
