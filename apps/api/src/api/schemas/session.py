"""Pydantic schemas for research sessions (Module 1)."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from api.schemas.envelope import PaginatedResponseEnvelope, SingleResponseEnvelope
from api.services.feedback_service import FeedbackContextPayload, FeedbackSummary
from core.domain.value_objects.reasoning_effort import ReasoningEffortLevel
from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator


class ViewportStateSchema(BaseModel):
    """Schema representing the viewport scroll, zoom, and active page."""

    model_config = ConfigDict(from_attributes=True)

    page: int = Field(default=1, ge=1, description="1-indexed active PDF page")
    zoom_ratio: float = Field(default=1.0, gt=0.0, description="Visual zoom scale factor")
    scroll_top: float = Field(
        default=0.0, ge=0.0, description="Vertical scroll offset position in pixels"
    )


class SessionDocumentItem(BaseModel):
    """Embedded document metadata item within a session response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str | None = None
    filename: str
    status: str
    file_size_bytes: int
    added_at: datetime
    display_order: int


WorkspaceType = Literal["reading", "writing", "graph", "notes"]


class SessionCreateRequest(BaseModel):
    """Payload for creating a new research session."""

    title: str | None = Field(
        default=None,
        max_length=255,
        description=(
            "Tiêu đề phiên nghiên cứu (tùy chọn). Nếu không truyền, hệ thống tự động "
            "đặt tên theo bài báo đầu tiên hoặc thời gian khởi tạo."
        ),
        examples=["Nghiên cứu Kiến trúc Attention & Transformer"],
    )
    initial_document_ids: list[UUID] = Field(
        default_factory=list,
        description="Danh sách tài liệu ban đầu nạp vào phiên (tối đa 5 bài)",
        examples=[["c7a2e8c5-9231-419b-a0eb-4a1796d8e05c"]],
    )
    workspace_type: WorkspaceType = Field(
        default="reading",
        description=(
            "Không gian làm việc: reading (đọc bài báo), writing (viết bản thảo), "
            "graph (khám phá đồ thị)"
        ),
    )
    draft_id: UUID | None = Field(
        default=None,
        description="UUID bản thảo gắn kèm khi workspace_type=writing",
    )
    folder_id: UUID | None = Field(
        default=None,
        description="UUID thư mục đề tài gắn kèm khi workspace_type=graph",
    )

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str | None) -> str | None:
        """Strip and validate title non-empty if provided."""
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Title must not be empty or contain only whitespace")
        if len(cleaned) > 255:
            raise ValueError("Title must not exceed 255 characters")
        return cleaned


class SessionResponseData(BaseModel):
    """Schema for research session response payload."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    document_ids: list[UUID]
    active_document_id: UUID | None
    viewport_state: ViewportStateSchema
    active_tab: str
    is_archived: bool
    version: int
    message_count: int = 0
    workspace_type: WorkspaceType = "reading"
    draft_id: UUID | None = None
    folder_id: UUID | None = None
    target_route: str | None = None
    documents: list[SessionDocumentItem] | None = None
    warnings: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class SessionSingleEnvelope(SingleResponseEnvelope[SessionResponseData]):
    """Standard API envelope wrapping a single research session."""

    pass


class SessionHistoryItem(BaseModel):
    """Item for Sidebar History list."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    document_count: int
    paper_count: int = 0
    note_count: int = 0
    thread_count: int = 0
    active_tab: str
    is_archived: bool
    version: int = 1
    workspace_type: WorkspaceType = "reading"
    draft_id: UUID | None = None
    folder_id: UUID | None = None
    target_route: str | None = None
    message_count: int = 0
    draft_title: str | None = None
    folder_name: str | None = None
    created_at: datetime
    updated_at: datetime


class SessionHistoryEnvelope(PaginatedResponseEnvelope[SessionHistoryItem]):
    """Paginated collection envelope for session sidebar history."""

    pass


class SessionThreadCreateRequest(BaseModel):
    """Payload for creating a new sub-thread inside a Reading Project."""

    title: str | None = Field(default=None, max_length=255)

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        if len(cleaned) > 255:
            raise ValueError("Title must not exceed 255 characters")
        return cleaned


class SessionThreadUpdateRequest(BaseModel):
    """Payload for renaming an existing sub-thread inside a Reading Project."""

    title: str = Field(..., min_length=1, max_length=255)

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Title must not be empty or contain only whitespace")
        if len(cleaned) > 255:
            raise ValueError("Title must not exceed 255 characters")
        return cleaned


class SessionThreadItem(BaseModel):
    """Schema for a conversation sub-thread within a Reading Project or Hub."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    session_id: UUID
    title: str
    turn_count: int = 0
    last_message_preview: str | None = None
    is_archived: bool = False
    version: int = 1
    target_route: str | None = None
    created_at: datetime
    updated_at: datetime


class SessionThreadSingleEnvelope(SingleResponseEnvelope[SessionThreadItem]):
    """Standard API envelope wrapping a single session sub-thread."""

    pass


class SessionThreadListEnvelope(SingleResponseEnvelope[list[SessionThreadItem]]):
    """Standard API envelope wrapping a list of session sub-threads."""

    pass


class SessionHubProjectItem(BaseModel):
    """Top-level Project item for /sessions/hub with nested sub-threads."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_type: WorkspaceType
    title: str
    draft_id: UUID | None = None
    folder_id: UUID | None = None
    paper_count: int = 0
    note_count: int = 0
    thread_count: int = 0
    is_archived: bool = False
    version: int = 1
    paper_titles: list[str] = Field(default_factory=list)
    target_route: str | None = None
    updated_at: datetime
    threads: list[SessionThreadItem] = Field(default_factory=list)


class SessionHubEnvelope(PaginatedResponseEnvelope[SessionHubProjectItem]):
    """Paginated collection envelope for /sessions/hub Project -> Sub-threads view."""

    pass


class SessionTranslateRequest(BaseModel):
    """Request payload for translating selected academic text in a Reading Project."""

    text: str = Field(..., min_length=1, max_length=8000)
    target_language: str = Field(default="Vietnamese", min_length=2, max_length=64)
    source_context: str | None = None


class SessionTranslateResponse(BaseModel):
    """Response payload for academic selection translation."""

    translated_text: str
    target_language: str
    model: str


class SessionTranslateEnvelope(SingleResponseEnvelope[SessionTranslateResponse]):
    """Standard API envelope wrapping a selection translation response."""

    pass


class SessionBatchDeleteRequest(BaseModel):
    """Payload for batch deleting research sessions."""

    ids: list[UUID] = Field(
        ...,
        min_length=1,
        max_length=200,
        description="Danh sách UUID các phiên cần xóa",
    )


class SessionBatchArchiveRequest(BaseModel):
    """Payload for batch archiving or unarchiving research sessions."""

    ids: list[UUID] = Field(
        ...,
        min_length=1,
        max_length=200,
        description="Danh sách UUID các phiên cần lưu trữ hoặc hoàn tác",
    )
    is_archived: bool = Field(
        default=True,
        description="Trạng thái lưu trữ mong muốn: True (lưu trữ) hoặc False (hoàn tác lưu trữ)",
    )


class SessionBatchActionResponse(BaseModel):
    """Response payload for session batch operations."""

    model_config = ConfigDict(from_attributes=True)

    affected_count: int
    ids: list[UUID]


class SessionBatchActionEnvelope(SingleResponseEnvelope[SessionBatchActionResponse]):
    """Standard API envelope for session batch actions."""

    pass


class SessionUpdateMetadataRequest(BaseModel):
    """Payload for updating session metadata (title) with OCC."""

    title: str = Field(..., min_length=1, max_length=255, description="Tiêu đề phiên nghiên cứu")

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Title must not be empty or contain only whitespace")
        if len(cleaned) > 255:
            raise ValueError("Title must not exceed 255 characters")
        return cleaned


class SessionUpdateViewportRequest(BaseModel):
    """Payload for saving active viewport state and active tab with OCC."""

    active_document_id: UUID | None = Field(
        None, description="Tài liệu đang mở trên Canvas PDF Viewer"
    )
    viewport_state: ViewportStateSchema = Field(
        ..., description="Vị trí cuộn trang, trang hiện tại, tỉ lệ zoom"
    )
    active_tab: Literal["chat", "notes", "summary", "graph", "draft"] = Field(
        "chat", description="Tab đang kích hoạt trên thanh công cụ"
    )


class SessionAddDocumentRequest(BaseModel):
    """Payload for adding a document into an existing session."""

    source_type: Literal["document_id", "url", "paper"] = Field(
        ...,
        description=(
            "Phương thức nạp tài liệu: document_id (thư viện), url (tải về), "
            "hoặc paper (kết quả tìm kiếm)"
        ),
    )
    document_id: UUID | None = Field(None, description="UUID bài báo trong thư viện cá nhân")
    url: str | None = Field(None, description="Đường dẫn URL bài báo trực tuyến (arXiv, PubMed)")
    title: str | None = Field(None, max_length=255, description="Tiêu đề tùy chọn khi nạp qua URL")
    paper_metadata: dict | None = Field(
        None,
        description=(
            "Siêu dữ liệu bài báo từ Paper Search "
            "(title, authors, publication_year, doi, arxiv_id, abstract, pdf_url, venue)"
        ),
    )

    @field_validator("url")
    @classmethod
    def validate_url_scheme(cls, v: str | None) -> str | None:
        if v is not None:
            cleaned = v.strip()
            if not cleaned.startswith(("http://", "https://")):
                raise ValueError("URL must start with http:// or https://")
            return cleaned
        return None


class CitationItemSchema(BaseModel):
    """Schema for citation reference with bounding box."""

    model_config = ConfigDict(from_attributes=True)

    citation_id: str
    document_id: UUID
    document_title: str
    page_number: int
    bounding_boxes: list[list[float]] = Field(default_factory=list)
    score: float = 1.0
    snippet: str | None = None
    concept_name: str | None = None


class SessionTurnItem(BaseModel):
    """Schema for a single chat turn in research session."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    session_id: UUID
    thread_id: UUID | None = None
    question: str
    answer: str
    citations: list[CitationItemSchema] = Field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    latency_ms: int = 0
    finish_reason: str = "stop"
    quotes_metadata: list[dict[str, Any]] | None = None
    attachments_metadata: list[dict[str, Any]] | None = None
    follow_up_suggestions: list[str] | None = None
    created_at: datetime
    feedback: FeedbackSummary | None = None


class SessionTurnListEnvelope(PaginatedResponseEnvelope[SessionTurnItem]):
    """Paginated collection envelope for session chat history."""

    pass


class SessionChatMessageRequest(BaseModel):
    """Request payload for sending question and streaming response in session."""

    question: str = Field(
        ...,
        validation_alias=AliasChoices("question", "message", "content"),
        min_length=1,
        max_length=4000,
        description="Nội dung câu hỏi",
    )
    thread_id: UUID | None = Field(
        default=None,
        description="Optional sub-thread UUID within a Reading Project session.",
    )
    stream: bool = Field(True, description="Kích hoạt truyền dòng Server-Sent Events (SSE)")
    scope: Literal["multi_paper", "single_paper"] = Field(
        "multi_paper",
        description="Phạm vi tra cứu: toàn bộ bài báo trong phiên hoặc đào sâu 1 bài",
    )
    focused_document_id: UUID | None = Field(
        None, description="UUID bài báo trọng tâm khi scope=single_paper"
    )
    enable_thinking: bool = Field(
        False, description="Kích hoạt cơ chế suy luận phản biện chuyên sâu (Thinking Mode)"
    )
    model: str | None = Field(
        default=None,
        description="Mô hình LLM tùy chọn (OpenAI models: gpt-4o, gpt-4o-mini, o3-mini, o1,...)",
    )
    reasoning_effort: ReasoningEffortLevel | None = Field(
        default="medium",
        description=(
            "Mức độ suy luận độc lập với nhà cung cấp (off, low, medium, high, light, extra_high)"
        ),
    )
    interactive_response: dict[str, Any] | None = Field(
        default=None,
        description="Dữ liệu phản hồi tùy chọn (persona_id, quiz) khi chọn thẻ AT-CoT",
    )
    feedback_context: FeedbackContextPayload | None = Field(
        default=None,
        description=(
            "Ngữ cảnh phản hồi tiêu cực tùy chọn để hướng dẫn thử lại ở mức system prompt "
            "(không lưu vào câu hỏi người dùng)"
        ),
    )
    attachment_ids: list[UUID] = Field(
        default_factory=list,
        description="Optional list of private chat image attachment IDs for this turn.",
    )
    quotes: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Optional list of quoted context items attached to this turn.",
    )


class SessionIngestReferencesRequest(BaseModel):
    """Payload for ingesting open-access references into session documents (PRD §3.3)."""

    model_config = ConfigDict(extra="ignore")

    document_id: UUID = Field(
        ...,
        description="Source document containing extracted references",
    )
    ref_index: int | None = Field(
        default=None,
        description="Single 1-indexed reference index to ingest (< 500ms Tier 1)",
    )
    selected_ref_indices: list[int] | None = Field(
        default=None,
        description="List of 1-indexed reference indices to ingest into the active session",
    )


class IngestedReferenceItem(BaseModel):
    """Metadata of an ingested reference paper."""

    ref_index: int
    document_id: UUID
    title: str
    authors: list[str] = Field(default_factory=list)
    open_access_pdf_url: str | None = None
    display_order: int


class SessionIngestReferencesResponseData(BaseModel):
    """Response payload returned when references are ingested into a session."""

    session_id: UUID
    total_ingested: int
    session_document_count: int
    ingested_documents: list[IngestedReferenceItem]


class SessionIngestReferencesEnvelope(SingleResponseEnvelope[SessionIngestReferencesResponseData]):
    """Top-level single resource envelope for session reference ingestion."""


class SessionReferenceIngestResponseData(BaseModel):
    """Response payload for 2-tier reference ingestion into session."""

    session_id: UUID = Field(description="Session identifier")
    document_id: UUID = Field(description="Ingested document identifier")
    session_document_id: str | None = Field(
        default=None, description="Session document junction identifier"
    )
    title: str = Field(description="Document title")
    status: str = Field(description="Ingestion status: parsing | abstract_only | ready")
    access_status: str = Field(
        description="Access status: open_access_pdf | paywalled | abstract_only"
    )
    ref_index: int = Field(description="Reference index in source bibliography")
    fallback_reason: str | None = Field(
        default=None, description="Fallback reason if paywalled or degraded"
    )
    total_documents_in_session: int | None = Field(
        default=None, description="Total documents currently in session"
    )
    ingested_documents: list[dict[str, Any]] = Field(
        default_factory=list, description="List of ingested items for backwards compatibility"
    )


class SessionReferenceIngestEnvelope(SingleResponseEnvelope[SessionReferenceIngestResponseData]):
    """Top-level envelope for 2-tier reference ingestion."""
