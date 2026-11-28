"""Pydantic v2 schemas for Research Notes."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

HighlightColor = Literal["amber", "emerald", "sky", "rose"]


class CreateNoteRequest(BaseModel):
    """Payload for saving an academic quotation and personal memo to notebook."""

    model_config = ConfigDict(extra="forbid")

    document_id: UUID | None = Field(
        default=None,
        description="Optional UUID of the source document.",
    )
    chunk_id: UUID | None = Field(
        default=None,
        description="Optional UUID of the matching document chunk.",
    )
    session_id: UUID | None = Field(
        default=None,
        description="Optional UUID of the reading project session.",
    )
    selected_text: str = Field(
        ...,
        min_length=1,
        description="Exact quote or text selected from the PDF.",
        examples=["Attention(Q, K, V) = softmax(QK^T / sqrt(d_k))V"],
    )
    bounding_boxes: list[list[float | int]] = Field(
        default_factory=list,
        description="Normalized coordinates [ymin, xmin, ymax, xmax, page] on PDF canvas.",
        examples=[[[0.21, 0.52, 0.79, 0.58, 4]]],
    )
    page_number: int = Field(
        default=1,
        ge=1,
        description="Page number in the PDF where the quotation appears.",
    )
    user_note: str | None = Field(
        default=None,
        description="Optional personal memo or reflection written by the researcher.",
        examples=["Công thức cốt lõi cần dùng cho phần phương pháp."],
    )
    tags: list[str] = Field(
        default_factory=list,
        description="Semantic or academic category tags.",
        examples=[["methodology", "core-formula"]],
    )
    highlight_color: HighlightColor | None = Field(
        default="amber",
        description="Highlight color swatch token (amber, emerald, sky, rose).",
    )


class UpdateNoteRequest(BaseModel):
    """Payload for modifying a note's personal memo, tags, or highlight color (OCC protected)."""

    model_config = ConfigDict(extra="forbid")

    user_note: str | None = Field(
        default=None,
        description="Updated personal memo.",
    )
    tags: list[str] | None = Field(
        default=None,
        description="Updated tags list.",
    )
    highlight_color: HighlightColor | None = Field(
        default=None,
        description="Updated highlight color swatch token (amber, emerald, sky, rose).",
    )
    session_id: UUID | None = Field(
        default=None,
        description="Optional updated reading project session UUID.",
    )


class NoteResponse(BaseModel):
    """Single note response data model."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID | None = None
    chunk_id: UUID | None = None
    session_id: UUID | None = None
    session_title: str | None = None
    folder_id: UUID | None = None
    folder_name: str | None = None
    highlight_color: str = "amber"
    selected_text: str
    bounding_boxes: list[list[float | int]] = Field(default_factory=list)
    page_number: int
    user_note: str | None = None
    tags: list[str] = Field(default_factory=list)
    frozen_snapshot: dict[str, Any] = Field(default_factory=dict)
    is_source_detached: bool = False
    version: int = 1
    created_at: datetime
    updated_at: datetime


class NoteListItemResponse(BaseModel):
    """Item in paginated notes list."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID | None = None
    document_title: str | None = None
    session_id: UUID | None = None
    session_title: str | None = None
    folder_id: UUID | None = None
    folder_name: str | None = None
    highlight_color: str = "amber"
    selected_text: str
    bounding_boxes: list[list[float | int]] = Field(default_factory=list)
    page_number: int
    user_note: str | None = None
    tags: list[str] = Field(default_factory=list)
    is_source_detached: bool = False
    version: int = 1
    created_at: datetime
    updated_at: datetime


class RefineNoteRequest(BaseModel):
    """Payload for polishing a rough researcher note while preserving language and claims."""

    model_config = ConfigDict(extra="forbid")

    selected_text: str = Field(
        default="",
        description="Quoted excerpt from the paper providing context for the note.",
    )
    draft_note: str = Field(
        ...,
        min_length=1,
        max_length=8000,
        description="Rough personal note or reflection to refine.",
    )
    language: str | None = Field(
        default=None,
        max_length=32,
        description="Optional language override; defaults to preserving the draft note's language.",
    )


class RefineNoteResponse(BaseModel):
    """Polished researcher note returned by POST /api/v1/notes:refine."""

    refined_note: str
    model: str = "gpt-6-luna"


NoteSynthesisMode = Literal[
    "concept_lesson",
    "literature_review",
    "research_gap",
    "active_recall_quiz",
    "lab_brief",
    "study_guide",
    "active_recall",
]


class SynthesizeNotesRequest(BaseModel):
    """Payload for synthesizing selected research notes into structured study artifacts."""

    model_config = ConfigDict(extra="forbid")

    note_ids: list[UUID] = Field(..., min_length=1, max_length=50)
    mode: NoteSynthesisMode = Field(default="concept_lesson")
    language: str = Field(default="vi", min_length=2, max_length=16)
    target_title: str | None = Field(default=None, max_length=300)
    model: str | None = Field(default=None, max_length=100)
    reasoning_effort: str | None = Field(default=None, max_length=32)


class InteractiveBadgeResponse(BaseModel):
    """Interactive citation badge linking synthesized claims to frozen PDF evidence."""

    badge_id: str
    note_id: UUID
    document_id: UUID | None = None
    citation_label: str
    page_number: int = 1
    bounding_boxes: list[list[float | int]] = Field(default_factory=list)
    quote_text: str
    is_source_detached: bool = False


class NoteSynthesisResponse(BaseModel):
    """Synthesized knowledge digest and interactive citation badges."""

    id: UUID
    title: str
    mode: str
    language: str
    markdown_content: str
    interactive_badges: list[InteractiveBadgeResponse] = Field(default_factory=list)
    source_note_ids: list[UUID] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class AutoSeedNotesRequest(BaseModel):
    """Payload for seeding grounded research notes from persistent paper chunks."""

    model_config = ConfigDict(extra="forbid")

    folder_id: UUID | None = Field(
        default=None,
        description="Optional folder UUID to scope auto-seeding (includes subfolders).",
    )
    max_notes_per_paper: int = Field(
        default=2,
        ge=1,
        le=3,
        description="Maximum number of grounded excerpts to seed per paper (1-3).",
    )
    skip_papers_with_notes: bool = Field(
        default=True,
        description="Skip papers that already have at least one note in the user's notebook.",
    )


class AutoSeedNotesResponse(BaseModel):
    """Summary counts returned by POST /api/v1/notes:auto-seed."""

    created_count: int
    skipped_papers: int
    processed_papers: int
