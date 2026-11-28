"""Pydantic v2 schemas for Research Writing Drafts."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from api.services.feedback_service import FeedbackSummary
from core.domain.value_objects.reasoning_effort import ReasoningEffortLevel
from pydantic import BaseModel, ConfigDict, Field


class CreateDraftRequest(BaseModel):
    """Payload for creating a new research writing draft."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(
        default="Untitled Draft",
        min_length=1,
        max_length=255,
        description="Title or topic of the draft.",
        examples=["A Survey of Transformer Architectures"],
    )
    content: str = Field(
        default="",
        description="Initial LaTeX or Markdown text body.",
        examples=["\\section{Introduction}\nDeep learning has revolutionized NLP."],
    )
    bib_content: str | None = Field(
        default=None,
        description="Initial BibTeX bibliography content.",
    )
    format: Literal["latex", "markdown"] = Field(
        default="latex",
        description="Source markup format.",
    )
    template: str | None = Field(
        default=None,
        description="Template style (e.g. 'academic_skeleton', 'blank').",
    )
    source_session_id: UUID | None = Field(
        default=None,
        description="Optional research session ID to initialize skeleton from reading papers.",
    )


class UpdateDraftRequest(BaseModel):
    """Payload for updating a research writing draft (OCC protected)."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(
        default=None,
        min_length=1,
        max_length=255,
        description="Updated title of the draft.",
    )
    content: str | None = Field(
        default=None,
        description="Updated text body.",
    )
    bib_content: str | None = Field(
        default=None,
        description="Updated BibTeX bibliography.",
    )
    format: Literal["latex", "markdown"] | None = Field(
        default=None,
        description="Updated format.",
    )
    version: int | None = Field(
        default=None,
        ge=1,
        description=(
            "Expected current version for optimistic concurrency control (OCC). "
            "Optional if If-Match header is provided."
        ),
        examples=[1],
    )


class DraftResponse(BaseModel):
    """Public representation of a research draft."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    title: str
    content: str
    bib_content: str = ""
    format: str
    template: str | None = None
    source_session_id: UUID | None = None
    pdf_preview_url: str | None = None
    previous_snapshot: dict | None = None
    version: int
    created_at: datetime
    updated_at: datetime


class DraftListResponse(BaseModel):
    """Paginated or listed collection of drafts."""

    items: list[DraftResponse]
    total: int


class LatexSyntaxErrorResponse(BaseModel):
    """Schema representing a LaTeX syntax/linter error."""

    model_config = ConfigDict(from_attributes=True)

    line: int
    column: int
    rule: str
    message: str
    suggested_fix: str | None = None


class CompileDraftResponse(BaseModel):
    """Response returned upon compiling a draft."""

    model_config = ConfigDict(from_attributes=True)

    draft_id: UUID
    success: bool
    pdf_preview_url: str | None = None
    errors: list[LatexSyntaxErrorResponse] = Field(default_factory=list)
    logs: str = ""
    retries_attempted: int = 0
    is_sandboxed: bool = False


# ==============================================================================
# AI Writing Assistant Schemas (/drafts/{id}/assist)
# ==============================================================================


class DraftAssistRequest(BaseModel):
    """Payload to request AI writing assistance on a draft."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["expand", "summarize", "polish", "continue", "cite", "critique"] = Field(
        default="polish",
        description="Type of AI writing assistance requested",
    )
    instruction: str | None = Field(
        default=None,
        description="Optional custom prompt or guideline for the assistant",
    )
    prompt: str | None = Field(
        default=None,
        description="Alias or direct prompt for writing assist",
    )
    target_selection: str | None = Field(
        default=None,
        description="Specific highlighted text passage in the draft to transform",
    )
    pre_context: str | None = Field(
        default=None,
        description="Surrounding text context immediately preceding the selection.",
    )
    post_context: str | None = Field(
        default=None,
        description="Surrounding text context immediately following the selection.",
    )
    section_title: str | None = Field(
        default=None,
        description="Target section context (e.g. 'Methodology', 'Results')",
    )
    cursor_position: int | None = Field(
        default=None,
        ge=0,
        description="Current character index position of cursor.",
    )
    temperature: float = Field(
        default=0.7,
        ge=0.0,
        le=1.0,
        description="Sampling temperature for creative balance",
    )


class DraftAssistResponse(BaseModel):
    """Response returned from AI writing assistance."""

    model_config = ConfigDict(from_attributes=True)

    draft_id: UUID
    action: str = "polish"
    prompt: str = ""
    generated_text: str = Field(
        default="", description="AI synthesized text or replacement snippet"
    )
    suggested_text: str = Field(default="", description="Alias for generated text for review UI")
    original_text: str | None = None
    explanation: str | None = None
    confidence_score: float = 0.95
    suggested_citations: list[str] = Field(
        default_factory=list,
        description="Relevant academic citation keys suggested for this content",
    )
    diff_preview: str | None = Field(
        default=None,
        description="Optional unified diff between target selection and generated text",
    )
    suggested_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


# ==============================================================================
# Assets Management Schemas (/drafts/{id}/assets)
# ==============================================================================


class CreateDraftAssetRequest(BaseModel):
    """Payload to register or upload a draft asset."""

    model_config = ConfigDict(extra="forbid")

    asset_type: Literal[
        "image", "bibtex", "table", "dataset", "supplementary", "style", "archive"
    ] = Field(
        default="image",
        description="Type of asset (image, bibtex, table, dataset, supplementary, style, archive)",
    )
    filename: str = Field(
        min_length=1,
        max_length=255,
        description="Name of the file asset",
        examples=["figure1_architecture.png", "references.bib", "custom.cls"],
    )
    content_base64: str | None = Field(
        default=None,
        description="Base64-encoded file content if uploaded inline",
    )
    caption: str | None = Field(
        default=None,
        description="Optional figure or table caption",
    )
    latex_label: str | None = Field(
        default=None,
        description="LaTeX label for referencing (e.g. 'fig:arch', 'tab:metrics')",
    )


class DraftAssetResponse(BaseModel):
    """Representation of an uploaded draft asset."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    draft_id: UUID
    asset_type: str
    filename: str
    file_size_bytes: int
    storage_url: str | None = None
    caption: str | None = None
    latex_label: str | None = None
    created_at: datetime
    created_items: list[DraftAssetResponse] = Field(default_factory=list)


class DraftAssetListResponse(BaseModel):
    """List of assets associated with a draft."""

    model_config = ConfigDict(from_attributes=True)

    draft_id: UUID
    items: list[DraftAssetResponse]
    total: int


# ==============================================================================
# Overleaf CLSI, SyncTeX & Streaming Chat Schemas
# ==============================================================================


class DraftChatStreamRequest(BaseModel):
    """Payload to initiate unbuffered SSE writing agent interaction."""

    model_config = ConfigDict(extra="forbid")

    prompt: str | None = Field(
        default=None,
        description="User instruction or prompt for the writing agent.",
    )
    message: str | None = Field(
        default=None,
        description="Alias for prompt.",
    )
    current_content: str | None = Field(
        default=None,
        description="Client-side latest draft LaTeX text.",
    )
    current_bib_content: str | None = Field(
        default=None,
        description="Client-side latest BibTeX bibliography text.",
    )
    version: int | None = Field(
        default=None,
        ge=1,
        description="Draft version for concurrency check.",
    )
    model: str | None = Field(
        default=None,
        description="Optional LLM model override (e.g. gpt-4o, gpt-4o-mini).",
    )
    reasoning_effort: ReasoningEffortLevel | None = Field(
        default="medium",
        description="Reasoning effort level (off, low, medium, high, light, extra_high).",
    )
    thread_id: UUID | None = Field(
        default=None,
        description="Optional ID of existing writing session/thread.",
    )
    create_new_thread: bool = Field(
        default=False,
        description="Force creating a fresh writing thread even if an active thread exists.",
    )
    active_skill: str | None = Field(
        default=None,
        max_length=128,
        description="Active skill identifier to execute or load.",
    )
    mentions: list[str] = Field(
        default_factory=list,
        max_length=32,
        description="Referenced relative file/folder paths.",
    )
    attachment_ids: list[UUID] = Field(
        default_factory=list,
        description="Optional list of private chat image attachment IDs for this turn.",
    )
    quotes: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Optional list of quoted context items attached to this turn.",
    )


class DraftThreadCreateRequest(BaseModel):
    """Payload to create an explicit writing workspace chat thread."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(
        default=None,
        description="Optional title for the writing thread.",
    )


class DraftThreadUpdateRequest(BaseModel):
    """Payload to update an explicit writing workspace chat thread."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(
        min_length=1,
        max_length=255,
        description="Updated title for the writing thread.",
    )


class DraftThreadResponse(BaseModel):
    """Public representation of a writing workspace chat thread."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    workspace_type: str = "writing"
    draft_id: UUID | None = None
    created_at: datetime
    updated_at: datetime
    message_count: int = 0


class DraftMessageItem(BaseModel):
    """Item representation of a persisted Writing Agent conversation turn."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    thread_id: UUID | None = None
    role: str
    content: str
    tool_calls: dict | list | None = None
    compile_attempts: int = 0
    reasoning_trace: str | None = None
    source_attributions: list[dict[str, Any]] | None = None
    timeline_events: list[dict[str, Any]] | None = None
    thought_duration_seconds: float | None = None
    worked_seconds: float | None = None
    quotes_metadata: list[dict[str, Any]] | None = None
    attachments_metadata: list[dict[str, Any]] | None = None
    follow_up_suggestions: list[str] | None = None
    created_at: datetime
    feedback: FeedbackSummary | None = None


class DraftSyncTexForwardRequest(BaseModel):
    """Payload to navigate from source code line/column to PDF page coordinates."""

    model_config = ConfigDict(extra="forbid")

    file: str = Field(
        default="main.tex",
        description="Source file name (default 'main.tex').",
    )
    line: int = Field(
        ge=1,
        description="Line number in LaTeX source code.",
    )
    column: int = Field(
        default=1,
        ge=1,
        description="Column number in LaTeX source code.",
    )


class DraftSyncTexForwardResponse(BaseModel):
    """PDF coordinates returned by forward SyncTeX search."""

    model_config = ConfigDict(from_attributes=True)

    page: int
    h: float
    v: float
    width: float
    height: float


class DraftSyncTexInverseRequest(BaseModel):
    """Payload to navigate from PDF point click to source code line/column."""

    model_config = ConfigDict(extra="forbid")

    page: int = Field(
        ge=1,
        description="PDF page number (1-indexed).",
    )
    x: float = Field(
        description="Horizontal coordinate on the PDF page.",
    )
    y: float = Field(
        description="Vertical coordinate on the PDF page.",
    )


class DraftSyncTexInverseResponse(BaseModel):
    """Source file and line returned by inverse SyncTeX search."""

    model_config = ConfigDict(from_attributes=True)

    file: str
    line: int
    column: int


class DraftCompileClearCacheResponse(BaseModel):
    """Response returned upon clearing compilation cache and recompiling."""

    model_config = ConfigDict(from_attributes=True)

    draft_id: UUID
    cache_cleared: bool = True
    success: bool
    pdf_preview_url: str | None = None
    logs: str = ""
    diagnostics: list[dict] = Field(default_factory=list)


class WorkspaceFileNodeSchema(BaseModel):
    """File or folder node in the draft workspace directory tree."""

    model_config = ConfigDict(from_attributes=True)

    path: str = Field(description="Relative path of file or folder within workspace.")
    name: str = Field(description="Name of the file or folder.")
    type: Literal["file", "directory"] = Field(description="Node type.")
    size: int = Field(default=0, ge=0, description="Size in bytes (0 for directories).")
    is_text: bool = Field(default=True, description="Whether file is editable text.")
    is_build_artifact: bool = Field(
        default=False,
        description="Whether file is a compiler build/cache artifact.",
    )
    updated_at: str | datetime = Field(description="ISO 8601 timestamp of last modification.")
    children: list[WorkspaceFileNodeSchema] | None = Field(
        default=None,
        description="Optional nested children.",
    )


class WorkspaceFileContentResponse(BaseModel):
    """Content and metadata for a workspace file."""

    model_config = ConfigDict(from_attributes=True)

    path: str = Field(description="Relative path of the file.")
    content: str = Field(description="Text content of the file.")
    total_lines: int = Field(ge=0, description="Total line count in the file.")
    size: int = Field(ge=0, description="Size in bytes.")
    version: int | None = Field(default=None, description="Draft OCC version if mirrored.")


class WorkspaceFileWriteRequest(BaseModel):
    """Payload to write or overwrite a text file in the draft workspace."""

    model_config = ConfigDict(extra="forbid")

    path: str = Field(description="Relative path of the target file.")
    content: str = Field(description="Full text content to write.")


class WorkspaceMkdirRequest(BaseModel):
    """Payload to create a directory in the draft workspace."""

    model_config = ConfigDict(extra="forbid")

    path: str = Field(description="Relative path of the directory to create.")


class WorkspaceRenameRequest(BaseModel):
    """Payload to rename or move a file or folder in the draft workspace."""

    model_config = ConfigDict(extra="forbid")

    old_path: str = Field(description="Current relative path of the file or directory.")
    new_path: str = Field(description="New relative path of the file or directory.")


class WorkspaceCopyRequest(BaseModel):
    """Payload to copy a file or folder in the draft workspace."""

    model_config = ConfigDict(extra="forbid")

    source_path: str = Field(description="Source relative path of the file or directory.")
    target_path: str = Field(description="Target relative path of the file or directory.")


class SkillMetadataResponse(BaseModel):
    """Public representation of an available writing or workflow skill."""

    model_config = ConfigDict(from_attributes=True)

    name: str = Field(description="Skill identifier name.")
    command: str = Field(description="Slash command triggering skill (e.g. /brainstorming).")
    description: str = Field(description="Summary of skill purpose and guidance.")
    category: str = Field(description="Skill category (e.g. workflow, typography, workspace).")
    always_on: bool = Field(
        default=False,
        description="Whether skill is permanently active in system prompt.",
    )
    source: Literal["builtin", "workspace"] = Field(
        default="builtin",
        description="Origin of skill definition.",
    )
