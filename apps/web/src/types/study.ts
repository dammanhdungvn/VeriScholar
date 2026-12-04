/**
 * Study Studio Type Contracts (Paper Scratchpads, Lesson Folders, Study Lessons, Study Threads & SSE)
 * Synchronized 1-1 with FastAPI OpenAPI schemas (api.schemas.study & api.services.study_assistant_service).
 * Zero 'any' policy strictly enforced.
 */

import type { BoundingBox } from "./api";
import type { TimelineEventItem } from "@/components/shared/chat/ExecutionTimeline";

export type LessonFormatType =
  | "80_20_guide"
  | "literature_matrix"
  | "math_breakdown"
  | "active_recall"
  | "research_gaps"
  | "custom";

export type SynthesisFormatType =
  | "80_20_guide"
  | "literature_matrix"
  | "math_breakdown"
  | "active_recall"
  | "research_gaps";

export type SynthesisDepth = "concise" | "balanced" | "deep_technical";

export type SynthesisLanguage = "auto" | "en" | "vi";

export interface StudySourceAttribution {
  index?: number;
  chunk_id?: string | null;
  document_id?: string | null;
  document_title?: string | null;
  page_number?: number | null;
  bounding_boxes?: BoundingBox[];
  snippet?: string | null;
  score?: number | null;
  source_type?: string | null;
  note_id?: string | null;
  citation_label?: string | null;
  quote_text?: string | null;
  is_source_detached?: boolean;
}

// ============================================================================
// Paper Scratchpads
// ============================================================================

export interface PaperScratchpadUpdateRequest {
  content: string;
}

export interface PaperScratchpadResponse {
  id: string | null;
  user_id: string;
  document_id: string;
  content: string;
  created_at: string | null;
  updated_at: string | null;
}

// ============================================================================
// Lesson Folders
// ============================================================================

export interface LessonFolderCreateRequest {
  name: string;
  display_order?: number;
}

export interface LessonFolderUpdateRequest {
  name?: string | null;
  display_order?: number | null;
}

export interface LessonFolderResponse {
  id: string;
  user_id: string;
  name: string;
  display_order: number;
  lesson_count: number;
  created_at: string;
  updated_at: string;
}

// ============================================================================
// Study Lessons
// ============================================================================

export interface ListStudyLessonsParams {
  folder_id?: string;
  format_type?: LessonFormatType;
  q?: string;
}

export interface StudyLessonCreateRequest {
  title: string;
  folder_id?: string | null;
  format_type?: LessonFormatType;
  markdown_content?: string;
  source_note_ids?: string[];
  source_document_ids?: string[];
  source_attributions?: StudySourceAttribution[];
}

export interface StudyLessonUpdateRequest {
  title?: string | null;
  folder_id?: string | null;
  format_type?: LessonFormatType | null;
  markdown_content?: string | null;
  source_note_ids?: string[] | null;
  source_document_ids?: string[] | null;
  source_attributions?: StudySourceAttribution[] | null;
}

export interface StudyLessonResponse {
  id: string;
  user_id: string;
  folder_id: string | null;
  folder_name: string | null;
  title: string;
  format_type: LessonFormatType;
  markdown_content: string;
  source_note_ids: string[];
  source_document_ids: string[];
  source_attributions: StudySourceAttribution[];
  created_at: string;
  updated_at: string;
}

// ============================================================================
// Study Assistant Threads & Dual-Layer RAG Streaming
// ============================================================================

export interface SynthesisConfigRequest {
  format_type?: SynthesisFormatType;
  depth?: SynthesisDepth;
  language?: SynthesisLanguage;
  custom_focus?: string | null;
}

export interface StudyChatStreamRequest {
  message: string;
  selected_note_ids?: string[];
  active_lesson_id?: string | null;
  synthesis_config?: SynthesisConfigRequest | null;
  model?: string | null;
  reasoning_effort?: string | null;
}

export interface StudyThreadCreateRequest {
  title?: string | null;
}

export interface StudyThreadUpdateRequest {
  title: string;
}

export interface StudyThreadResponse {
  id: string;
  user_id: string;
  title: string;
  workspace_type: string;
  message_count: number;
  created_at: string;
  updated_at: string;
}

export interface StudyMessageResponse {
  id: string;
  user_id: string;
  thread_id: string;
  role: "user" | "assistant";
  content: string;
  reasoning_trace: string | null;
  selected_note_ids: string[];
  synthesis_config: SynthesisConfigRequest | Record<string, unknown> | null;
  source_attributions: StudySourceAttribution[];
  follow_up_suggestions: string[];
  created_at: string;
  updated_at: string;
}

export interface StudyStreamThinkingEvent {
  stage: string;
  content: string;
}

export interface StudyStreamTokenEvent {
  token: string;
  content: string;
}

export interface StudyStreamCitationsEvent {
  citations: StudySourceAttribution[];
  source_attributions: StudySourceAttribution[];
}

export interface StudyStreamTitleEvent {
  thread_id: string;
  title: string;
}

export interface StudyStreamDoneEvent {
  thread_id: string;
  message_id: string;
  content: string;
  reasoning_trace: string | null;
  citations: StudySourceAttribution[];
  source_attributions: StudySourceAttribution[];
  follow_up_suggestions: string[];
  title: string;
  model: string;
}

export interface StudyStreamErrorEvent {
  code: string;
  message: string;
}

export interface StudyStreamFollowUpsEvent {
  message_id?: string;
  follow_up_suggestions?: string[];
}

export interface StudyStreamCallbacks {
  onThinking?: (event: StudyStreamThinkingEvent) => void;
  onTimelineItem?: (event: TimelineEventItem) => void;
  onToken?: (event: StudyStreamTokenEvent) => void;
  onCitations?: (event: StudyStreamCitationsEvent) => void;
  onTitle?: (event: StudyStreamTitleEvent) => void;
  onDone?: (event: StudyStreamDoneEvent) => void;
  onFollowUps?: (event: StudyStreamFollowUpsEvent) => void;
  onError?: (event: StudyStreamErrorEvent | Error) => void;
  signal?: AbortSignal;
}
