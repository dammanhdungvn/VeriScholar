"""Database models re-export (PostgreSQL 16 + pgvector models)."""

from api.db.models.academic_catalog import AcademicCatalogModel
from api.db.models.assistant_message_feedback import AssistantMessageFeedbackModel
from api.db.models.base import Base, IdentifiableTimestampedModel
from api.db.models.blob import DocumentStorageBlobModel
from api.db.models.chat_attachment import ChatAttachmentModel
from api.db.models.chunk import DocumentChunkModel
from api.db.models.document import DocumentModel
from api.db.models.draft import DraftModel
from api.db.models.draft_asset import DraftAssetModel
from api.db.models.draft_message import DraftMessageModel
from api.db.models.folder import FolderModel
from api.db.models.graph import (
    FolderCommunitySummaryModel,
    GraphEdgeModel,
    GraphNodeModel,
)
from api.db.models.graph_message import GraphMessageModel
from api.db.models.note import ResearchNoteModel
from api.db.models.reference import ReferenceItemModel, ReferenceModel
from api.db.models.scholar_profile import ScholarProfileModel
from api.db.models.session import (
    ResearchSessionModel,
    SessionDocumentModel,
    SessionThreadModel,
    SessionTurnModel,
)
from api.db.models.study import (
    LessonFolderModel,
    PaperScratchpadModel,
    StudyLessonModel,
    StudyMessageModel,
)
from api.db.models.summary import DocumentSummaryModel
from api.db.models.user import UserModel
from api.db.models.user_api_key import UserApiKeyModel
from api.db.models.wiki import WikiPageModel

__all__ = [
    "AcademicCatalogModel",
    "AssistantMessageFeedbackModel",
    "Base",
    "ChatAttachmentModel",
    "IdentifiableTimestampedModel",
    "UserModel",
    "ScholarProfileModel",
    "UserApiKeyModel",
    "DocumentStorageBlobModel",
    "DocumentModel",
    "DocumentChunkModel",
    "DocumentSummaryModel",
    "ReferenceItemModel",
    "ReferenceModel",
    "ResearchSessionModel",
    "SessionDocumentModel",
    "SessionThreadModel",
    "SessionTurnModel",
    "ResearchNoteModel",
    "FolderModel",
    "GraphNodeModel",
    "GraphEdgeModel",
    "FolderCommunitySummaryModel",
    "DraftModel",
    "DraftAssetModel",
    "DraftMessageModel",
    "GraphMessageModel",
    "WikiPageModel",
    "PaperScratchpadModel",
    "LessonFolderModel",
    "StudyLessonModel",
    "StudyMessageModel",
]
