/**
 * TypeScript Interfaces and Types for Academic Writing & LaTeX Compilation (Module 2).
 */
import type { FeedbackSummary } from "@/features/feedback/api/feedbackApi";
import type {
  QueuedQuoteItem,
  SourceAttributionItem,
} from "@/components/shared/chat";
import type { UploadedAttachmentItem } from "@/features/attachments/api/attachmentsApi";

export type DraftFormat = "latex" | "markdown";

export interface Draft {
  id: string;
  user_id: string;
  title: string;
  content: string;
  bib_content?: string | null;
  format: DraftFormat;
  template?: string | null;
  source_session_id?: string | null;
  pdf_preview_url?: string | null;
  previous_snapshot?: {
    content?: string;
    bib_content?: string;
    version?: number;
    saved_at?: string;
    files?: Record<string, string | null>;
    undo?: {
      content?: string;
      bib_content?: string;
      version?: number;
      saved_at?: string;
      files?: Record<string, string | null>;
    } | null;
    redo?: {
      content?: string;
      bib_content?: string;
      version?: number;
      saved_at?: string;
      files?: Record<string, string | null>;
    } | null;
  } | null;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface CreateDraftRequest {
  title?: string;
  content?: string;
  bib_content?: string;
  format?: DraftFormat;
}

export interface UpdateDraftRequest {
  title?: string;
  content?: string;
  bib_content?: string | null;
  format?: DraftFormat;
  version?: number;
}

export interface LatexSyntaxError {
  line: number;
  column: number;
  rule: string;
  message: string;
  suggested_fix?: string | null;
}

export interface CompileDraftResponse {
  draft_id: string;
  success: boolean;
  pdf_preview_url?: string | null;
  errors: LatexSyntaxError[];
  logs: string;
  retries_attempted: number;
}

export interface SyncTexForwardResult {
  page: number;
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface SyncTexInverseResult {
  file: string;
  line: number;
  col: number;
}

export type WorkspaceMode =
  | "tri-pane" // [Code Editor] | [PDF Preview] | [AI Assistant]
  | "dual-code" // [Code Editor] | [PDF Preview]
  | "dual-ai" // [PDF Preview] | [AI Assistant]
  | "zen-pdf" // [PDF Preview 100%]
  | "zen-code"; // [Code Editor 100%]

export interface DraftAssistRequest {
  prompt: string;
  pre_context?: string;
  target_selection?: string;
  post_context?: string;
  cursor_position?: number;
}

export interface DraftAssistResponse {
  draft_id: string;
  prompt: string;
  original_text?: string | null;
  suggested_text: string;
  explanation?: string | null;
  confidence_score: number;
  suggested_at: string;
}

// =============================================================================
// Asset Management Types (/drafts/{id}/assets)
// =============================================================================

export type DraftAssetType =
  | "image"
  | "bibtex"
  | "table"
  | "dataset"
  | "supplementary"
  | "style"
  | "archive";

export interface CreateDraftAssetRequest {
  asset_type?: DraftAssetType;
  filename: string;
  content_base64?: string;
  caption?: string;
  latex_label?: string;
}

export interface DraftAsset {
  id: string;
  draft_id: string;
  asset_type: string;
  filename: string;
  file_size_bytes: number;
  storage_url?: string | null;
  caption?: string | null;
  latex_label?: string | null;
  created_at: string;
  created_items?: DraftAsset[];
}

export interface DraftAssetListResponse {
  draft_id: string;
  items: DraftAsset[];
  total: number;
}

// =============================================================================
// Execution Timeline & Agent Workspace Types
// =============================================================================

export type TimelineGroup = "explore" | "execute";

export type TimelineKind =
  | "read"
  | "search"
  | "list"
  | "create"
  | "edit"
  | "delete"
  | "command"
  | "compile"
  | "inspect_log"
  | "search_bib"
  | "library";

export interface TimelineEventItem {
  id: string;
  seq?: number;
  group?: TimelineGroup;
  kind: TimelineKind;
  status: "running" | "done" | "error";
  title: string;
  file_path?: string;
  start_line?: number;
  end_line?: number;
  command?: string;
  output?: string;
  exit_code?: number;
  matches_count?: number;
  duration_ms?: number;
}

// =============================================================================
// Multi-Thread Chat Types (/drafts/{id}/threads)
// =============================================================================

export interface DraftThreadResponse {
  id: string;
  title: string;
  workspace_type: "writing" | string;
  draft_id?: string | null;
  created_at: string;
  updated_at: string;
  message_count?: number;
}

export interface DraftMessageItem {
  id: string;
  thread_id?: string | null;
  role: "user" | "assistant" | "system" | string;
  content: string;
  tool_calls?: any;
  compile_attempts?: number;
  reasoning_trace?: string | null;
  timeline_events?: TimelineEventItem[] | null;
  thought_duration_seconds?: number | null;
  thoughtDurationSeconds?: number;
  worked_seconds?: number | null;
  workedSeconds?: number;
  source_attributions?: SourceAttributionItem[] | null;
  follow_up_suggestions?: string[] | null;
  quotes_metadata?: QueuedQuoteItem[] | null;
  attachments_metadata?: UploadedAttachmentItem[] | null;
  created_at: string;
  feedback?: FeedbackSummary | null;
}

// =============================================================================
// Workspace Multi-File IDE Types (/drafts/{id}/files...)
// =============================================================================

export interface WorkspaceFileNode {
  path: string;
  name: string;
  type: "file" | "directory";
  size?: number;
  is_text?: boolean;
  is_build_artifact?: boolean;
  updated_at?: string;
  children?: WorkspaceFileNode[] | null;
}

export interface WorkspaceFileContent {
  path: string;
  content: string;
  total_lines: number;
  size?: number;
  version?: number | null;
}

export interface WorkspaceSyncEvent {
  created_files?: string[];
  updated_files?: string[];
  deleted_files?: string[];
}

export interface WorkspaceSkillMetadata {
  name: string;
  command: string;
  description: string;
  category: string;
  always_on?: boolean;
  source?: "builtin" | "workspace";
}





