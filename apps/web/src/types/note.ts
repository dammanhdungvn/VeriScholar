/**
 * Smart Research Notes & Knowledge Digest Type Contracts
 * Synchronized 1-1 with FastAPI OpenAPI schemas (api.schemas.note)
 * Zero 'any' policy strictly enforced.
 */

import type { BoundingBox } from "./api";

export type HighlightColor = "amber" | "emerald" | "sky" | "rose";

export type NoteSynthesisMode =
  | "concept_lesson"
  | "literature_review"
  | "research_gap"
  | "active_recall_quiz"
  | "lab_brief"
  | "study_guide"
  | "active_recall";

export interface CreateNoteRequest {
  document_id?: string | null;
  session_id?: string | null;
  chunk_id?: string | null;
  selected_text: string;
  bounding_boxes?: BoundingBox[];
  page_number?: number;
  highlight_color?: HighlightColor;
  user_note?: string | null;
  tags?: string[];
}

export interface UpdateNoteRequest {
  user_note?: string | null;
  tags?: string[] | null;
  highlight_color?: HighlightColor;
}

export interface NoteResponse {
  id: string;
  document_id?: string | null;
  session_id?: string | null;
  session_title?: string | null;
  folder_id?: string | null;
  folder_name?: string | null;
  chunk_id?: string | null;
  selected_text: string;
  bounding_boxes: BoundingBox[];
  page_number: number;
  highlight_color?: HighlightColor;
  user_note?: string | null;
  tags: string[];
  frozen_snapshot: Record<string, unknown>;
  is_source_detached: boolean;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface NoteListItemResponse {
  id: string;
  document_id?: string | null;
  document_title?: string | null;
  session_id?: string | null;
  session_title?: string | null;
  selected_text: string;
  bounding_boxes?: BoundingBox[];
  page_number: number;
  highlight_color?: HighlightColor;
  user_note?: string | null;
  tags: string[];
  folder_id?: string | null;
  folder_name?: string | null;
  is_source_detached: boolean;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface RefineNoteRequest {
  selected_text: string;
  draft_note: string;
  language?: string;
}

export interface RefineNoteResponse {
  refined_note: string;
  model: string;
}

export interface SynthesizeNotesRequest {
  note_ids: string[];
  mode?: NoteSynthesisMode;
  language?: string;
  target_title?: string | null;
  model?: string | null;
  reasoning_effort?: string | null;
}

export interface InteractiveBadgeResponse {
  badge_id: string;
  note_id: string;
  document_id?: string | null;
  citation_label: string;
  page_number: number;
  bounding_boxes: BoundingBox[];
  quote_text: string;
  is_source_detached: boolean;
}

export interface NoteSynthesisResponse {
  id: string;
  title: string;
  mode: string;
  language: string;
  markdown_content: string;
  interactive_badges: InteractiveBadgeResponse[];
  source_note_ids: string[];
  created_at: string;
  updated_at: string;
}

export interface AutoSeedNotesRequest {
  folder_id?: string | null;
  max_notes_per_paper?: number;
  skip_papers_with_notes?: boolean;
}

export interface AutoSeedNotesResponse {
  created_count: number;
  skipped_papers: number;
  processed_papers: number;
}
