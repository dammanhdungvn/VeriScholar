/**
 * Research Sessions & Dual-Pane Workspace Type Contracts
 * Synchronized 1-1 with FastAPI OpenAPI schemas (api.schemas.session)
 * Zero 'any' policy strictly enforced.
 */

import type { BoundingBox } from "./api";
import type {
  FeedbackContextPayload,
  FeedbackSummary,
} from "@/features/feedback/api/feedbackApi";
import type { QueuedQuoteItem } from "@/components/shared/chat/QuoteChipsBar";
import type { UploadedAttachmentItem } from "@/features/attachments/api/attachmentsApi";

export interface ViewportStateSchema {
  page: number;
  zoom_ratio: number;
  scroll_top: number;
}

export interface SessionDocumentItem {
  id: string;
  title?: string | null;
  filename: string;
  status: string;
  file_size_bytes: number;
  added_at: string;
  display_order: number;
}

export type WorkspaceType = "reading" | "writing" | "graph" | "notes";

export interface SessionCreateRequest {
  title?: string | null;
  initial_document_ids?: string[];
  workspace_type?: WorkspaceType;
  draft_id?: string | null;
  folder_id?: string | null;
}

export interface SessionResponseData {
  id: string;
  title: string;
  document_ids: string[];
  active_document_id?: string | null;
  viewport_state: ViewportStateSchema;
  active_tab: string;
  is_archived: boolean;
  version: number;
  message_count?: number;
  workspace_type?: WorkspaceType;
  draft_id?: string | null;
  folder_id?: string | null;
  target_route?: string;
  documents?: SessionDocumentItem[] | null;
  warnings?: string[];
  created_at: string;
  updated_at: string;
}

export interface SessionHistoryItem {
  id: string;
  title: string;
  document_count: number;
  paper_count?: number;
  note_count?: number;
  thread_count?: number;
  active_tab: string;
  is_archived: boolean;
  version?: number;
  workspace_type?: WorkspaceType;
  draft_id?: string | null;
  folder_id?: string | null;
  target_route?: string;
  message_count?: number;
  draft_title?: string | null;
  folder_name?: string | null;
  created_at: string;
  updated_at: string;
}

export interface SessionThreadItem {
  id: string;
  session_id: string;
  title: string;
  turn_count: number;
  last_message_preview?: string | null;
  is_archived?: boolean;
  version?: number;
  target_route?: string | null;
  created_at: string;
  updated_at: string;
}

export interface SessionHubProjectItem {
  id: string;
  workspace_type: WorkspaceType;
  title: string;
  draft_id?: string | null;
  folder_id?: string | null;
  paper_count: number;
  note_count: number;
  thread_count: number;
  is_archived: boolean;
  version?: number;
  paper_titles?: string[];
  target_route?: string | null;
  updated_at: string;
  threads: SessionThreadItem[];
}

export interface SessionTranslateRequest {
  text: string;
  target_language?: string;
  source_context?: string | null;
}

export interface SessionTranslateResponse {
  translated_text: string;
  target_language: string;
  model: string;
}

export interface SessionBatchDeleteRequest {
  ids: string[];
}

export interface SessionBatchArchiveRequest {
  ids: string[];
  is_archived?: boolean;
}

export interface SessionBatchActionResponse {
  affected_count: number;
  ids: string[];
}

export interface SessionUpdateMetadataRequest {
  title: string;
}

export type SessionActiveTab = "chat" | "notes" | "summary" | "graph" | "draft";

export interface SessionUpdateViewportRequest {
  active_document_id?: string | null;
  viewport_state: ViewportStateSchema;
  active_tab?: SessionActiveTab;
}

export interface SessionAddDocumentRequest {
  source_type: "document_id" | "url" | "paper";
  document_id?: string | null;
  url?: string | null;
  title?: string | null;
  paper_metadata?: Record<string, unknown> | null;
}

export interface CitationItemSchema {
  citation_id: string;
  document_id: string;
  document_title: string;
  page_number: number;
  bounding_boxes: BoundingBox[];
  score?: number;
  snippet?: string;
  concept_name?: string;
}

export interface SessionTurnItem {
  id: string;
  session_id: string;
  thread_id?: string | null;
  question: string;
  answer: string;
  citations: CitationItemSchema[];
  prompt_tokens?: number;
  completion_tokens?: number;
  total_tokens?: number;
  latency_ms?: number;
  finish_reason?: string;
  created_at: string;
  feedback?: FeedbackSummary | null;
  follow_up_suggestions?: string[] | null;
  quotes_metadata?: QueuedQuoteItem[] | null;
  attachments_metadata?: UploadedAttachmentItem[] | null;
}

export interface SessionChatMessageRequest {
  question: string;
  thread_id?: string | null;
  stream?: boolean;
  scope?: "multi_paper" | "single_paper";
  focused_document_id?: string | null;
  enable_thinking?: boolean;
  interactive_response?: Record<string, unknown> | null;
  model?: string | null;
  reasoning_effort?: string | null;
  feedback_context?: FeedbackContextPayload | null;
  quotes?: QueuedQuoteItem[] | null;
  attachment_ids?: string[] | null;
}

export type {
  SessionIngestResponse,
  CitationGraphData,
  CitationGraphNode,
  CitationGraphEdge,
} from "@/features/reader/types/reference";
