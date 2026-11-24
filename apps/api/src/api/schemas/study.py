"""Pydantic schemas for Study Studio (scratchpads, lesson folders, and study lessons)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

LessonFormatType = Literal[
    "80_20_guide",
    "literature_matrix",
    "math_breakdown",
    "active_recall",
    "research_gaps",
    "custom",
]

SynthesisFormatType = Literal[
    "80_20_guide",
    "literature_matrix",
    "math_breakdown",
    "active_recall",
    "research_gaps",
]

SynthesisDepth = Literal["concise", "balanced", "deep_technical"]
SynthesisLanguage = Literal["auto", "en", "vi"]


def _normalize_id_list(values: list[UUID | str]) -> list[str]:
    """Coerce UUID or string IDs to deduplicated string list preserving order."""
    seen: set[str] = set()
    normalized: list[str] = []
    for item in values:
        text = str(item).strip()
        if text and text not in seen:
            seen.add(text)
            normalized.append(text)
    return normalized


class PaperScratchpadUpdateRequest(BaseModel):
    """Payload to upsert a paper's freeform markdown scratchpad."""

    content: str = Field(
        default="",
        description="Freeform markdown scratchpad content for the document.",
    )


class PaperScratchpadResponse(BaseModel):
    """Response representation of a paper's freeform scratchpad."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID | None = None
    user_id: UUID
    document_id: UUID
    content: str = ""
    created_at: datetime | None = None
    updated_at: datetime | None = None


class LessonFolderCreateRequest(BaseModel):
    """Payload to create a new Study Studio lesson folder."""

    name: str = Field(..., min_length=1, max_length=120)
    display_order: int = Field(default=0, ge=0)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Folder name must not be empty.")
        return cleaned


class LessonFolderUpdateRequest(BaseModel):
    """Payload to rename or reorder a Study Studio lesson folder."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    display_order: int | None = Field(default=None, ge=0)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Folder name must not be empty.")
        return cleaned


class LessonFolderResponse(BaseModel):
    """Response representation of a Study Studio lesson folder."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    name: str
    display_order: int = 0
    lesson_count: int = 0
    created_at: datetime
    updated_at: datetime


class StudyLessonCreateRequest(BaseModel):
    """Payload to create a saved Study Studio lesson."""

    title: str = Field(..., min_length=1, max_length=255)
    folder_id: UUID | None = None
    format_type: LessonFormatType = "custom"
    markdown_content: str = Field(default="")
    source_note_ids: list[str] = Field(default_factory=list)
    source_document_ids: list[str] = Field(default_factory=list)
    source_attributions: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Lesson title must not be empty.")
        return cleaned

    @field_validator("source_note_ids", "source_document_ids", mode="before")
    @classmethod
    def coerce_source_ids(cls, value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, list):
            return _normalize_id_list(value)
        return value


class StudyLessonUpdateRequest(BaseModel):
    """Payload to update a saved Study Studio lesson."""

    title: str | None = Field(default=None, min_length=1, max_length=255)
    folder_id: UUID | None = None
    format_type: LessonFormatType | None = None
    markdown_content: str | None = None
    source_note_ids: list[str] | None = None
    source_document_ids: list[str] | None = None
    source_attributions: list[dict[str, Any]] | None = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Lesson title must not be empty.")
        return cleaned

    @field_validator("source_note_ids", "source_document_ids", mode="before")
    @classmethod
    def coerce_source_ids(cls, value: Any) -> list[str] | None:
        if value is None:
            return None
        if isinstance(value, list):
            return _normalize_id_list(value)
        return value


class StudyLessonResponse(BaseModel):
    """Response representation of a saved Study Studio lesson."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    folder_id: UUID | None = None
    folder_name: str | None = None
    title: str
    format_type: LessonFormatType
    markdown_content: str
    source_note_ids: list[str] = Field(default_factory=list)
    source_document_ids: list[str] = Field(default_factory=list)
    source_attributions: list[dict[str, Any]] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class SynthesisConfigRequest(BaseModel):
    """Structured synthesis configuration for Study Studio Dual-Layer RAG generation."""

    format_type: SynthesisFormatType = "80_20_guide"
    depth: SynthesisDepth = "balanced"
    language: SynthesisLanguage = "auto"
    custom_focus: str | None = Field(default=None, max_length=1000)

    @field_validator("custom_focus")
    @classmethod
    def normalize_custom_focus(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class StudyChatStreamRequest(BaseModel):
    """Payload to stream a Study Assistant response over selected notes and paper chunks."""

    message: str = Field(..., min_length=1, max_length=16000)
    selected_note_ids: list[str] = Field(default_factory=list)
    active_lesson_id: UUID | None = None
    synthesis_config: SynthesisConfigRequest | None = None
    model: str | None = Field(default="gpt-6-luna", max_length=64)
    reasoning_effort: str | None = Field(default=None, max_length=32)

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message must not be empty.")
        return cleaned

    @field_validator("selected_note_ids", mode="before")
    @classmethod
    def coerce_selected_note_ids(cls, value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, list):
            return _normalize_id_list(value)
        return value


class StudyThreadCreateRequest(BaseModel):
    """Payload to create a new Study Studio chat thread."""

    title: str | None = Field(default=None, max_length=255)

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class StudyThreadUpdateRequest(BaseModel):
    """Payload to rename an existing Study Studio chat thread."""

    title: str = Field(..., min_length=1, max_length=255)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Thread title must not be empty.")
        return cleaned


class StudyThreadResponse(BaseModel):
    """Response representation of a Study Studio chat thread."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    title: str
    workspace_type: str = "notes"
    message_count: int = 0
    created_at: datetime
    updated_at: datetime


class StudyMessageResponse(BaseModel):
    """Response representation of a persisted Study Studio chat message."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    thread_id: UUID
    role: Literal["user", "assistant"]
    content: str
    reasoning_trace: str | None = None
    selected_note_ids: list[str] = Field(default_factory=list)
    synthesis_config: dict[str, Any] | None = None
    source_attributions: list[dict[str, Any]] = Field(default_factory=list)
    follow_up_suggestions: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
