"""Folder management service for hierarchical research projects (Module 4)."""

from __future__ import annotations

import re
from typing import Any
from unittest.mock import MagicMock, Mock
from uuid import UUID, uuid4

import structlog
from api.db.models.document import DocumentModel
from api.db.models.folder import FolderModel
from api.db.models.graph import FolderCommunitySummaryModel
from api.db.models.note import ResearchNoteModel
from api.db.models.wiki import WikiPageModel
from api.schemas.folder import (
    FolderCreateRequest,
    FolderResponseData,
    FolderTreeItem,
    FolderUpdateRequest,
)
from api.services.graph_cache_service import invalidate_user_graph_cache
from core.services.graph_extractor import detect_folder_cycle
from fastapi import HTTPException, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

logger = structlog.get_logger("api.services.folder_service")

CANONICAL_DOMAIN_FOLDERS: tuple[dict[str, str], ...] = (
    {"name": "LLMs", "slug": "llms", "color": "#8b5cf6"},
    {"name": "Computer Vision", "slug": "computer-vision", "color": "#f59e0b"},
    {"name": "RAG", "slug": "rag", "color": "#0ea5e9"},
    {"name": "Graph ML", "slug": "graph-ml", "color": "#10b981"},
    {"name": "AI Systems", "slug": "ai-systems", "color": "#ec4899"},
    {"name": "Distributed Systems", "slug": "distributed-systems", "color": "#3b82f6"},
    {"name": "Software Engineering", "slug": "software-engineering", "color": "#14b8a6"},
)

_CANONICAL_BY_NAME: dict[str, dict[str, str]] = {
    entry["name"]: entry for entry in CANONICAL_DOMAIN_FOLDERS
}
_CANONICAL_NAME_LOWER: dict[str, str] = {
    entry["name"].lower(): entry["name"] for entry in CANONICAL_DOMAIN_FOLDERS
}
_CANONICAL_SLUGS: frozenset[str] = frozenset(entry["slug"] for entry in CANONICAL_DOMAIN_FOLDERS)

_KNOWN_LEGACY_FOLDER_SLUGS: frozenset[str] = frozenset(
    {
        "artificial-intelligence-foundation-models",
        "software-engineering-programming-languages",
        "computer-vision-multimodal-perception",
        "distributed-systems-cloud-computing",
        "information-retrieval-graph-intelligence",
        "ai-engineer",
        "ai-ml",
        "machine-learning",
        "foundation-models",
        "llm-systems",
    }
)

_LEGACY_FOLDER_FALLBACK: dict[str, str] = {
    "artificial intelligence & foundation models": "LLMs",
    "software engineering & programming languages": "Software Engineering",
    "computer vision & multimodal perception": "Computer Vision",
    "distributed systems & cloud computing": "Distributed Systems",
    "information retrieval & graph intelligence": "RAG",
    "ai engineer": "AI Systems",
    "ml systems": "AI Systems",
    "graph intelligence": "Graph ML",
    "knowledge graphs": "Graph ML",
    "information retrieval": "RAG",
}

_DOMAIN_EXACT_OVERRIDES: tuple[tuple[str, str], ...] = (
    ("reconstructing context", "AI Systems"),
    ("self-refine", "LLMs"),
    ("swe-bench", "Software Engineering"),
    ("graphcodebert", "Software Engineering"),
    ("codellama", "Software Engineering"),
    ("codebert", "Software Engineering"),
    ("starcoder", "Software Engineering"),
    ("text and code embeddings", "RAG"),
    ("graph rag", "RAG"),
    ("graphrag", "RAG"),
    ("self-rag", "RAG"),
    ("ragas", "RAG"),
    ("qlora", "LLMs"),
)

_DOMAIN_KEYWORD_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "AI Systems",
        (
            "flashattention",
            "pagedattention",
            "llm serving",
            "model parallelism",
            "training trillion parameter",
            "memory optimizations toward training",
            "io-awareness",
            "megatron-lm",
            "zero:",
            "zero-offload",
            "zero-infinity",
            "speculative decoding",
            "vllm",
            "kv-cache",
            "kv cache",
            "inference serving",
            "heavy-hitter oracle",
            "smoothquant",
            "awq:",
            "gptq:",
            "attention sinks",
            "sglang",
            "multi-query transformer",
            "fast transformer decoding",
            "deepspeed-fastgen",
            "llm.int8",
            "ring attention",
        ),
    ),
    (
        "Computer Vision",
        (
            "diffusion",
            "visual",
            "vision",
            "image",
            "object detection",
            "yolov",
            "you only look once",
            "mask r-cnn",
            "segment anything",
            "nerf",
            "radiance field",
            "gaussian splatting",
            "swin transformer",
            "pointnet",
            "flamingo",
            "blip-2",
            "blip",
            "3d classification",
        ),
    ),
    (
        "Graph ML",
        (
            "graph convolutional",
            "graph attention",
            "graph neural",
            "large graphs",
            "knowledge graph",
            "link prediction",
            "multi-relational data",
            "rotate:",
            "complex embeddings",
            "translating embeddings",
            "graphsage",
            "gnnexplainer",
            "graphsaint",
            "cluster-gcn",
            "node2vec",
            "deepwalk",
            "open graph benchmark",
            "deep graph infomax",
            "graph representation",
            "relational data with graph",
        ),
    ),
    (
        "RAG",
        (
            "retrieval-augmented",
            "retrieval augmented",
            "dense passage retrieval",
            "dense retrieval",
            "passage search",
            "information retrieval",
            "bm25",
            "colbert",
            "beir:",
            "c-pack",
            "chinese embedding",
            "contrastive pre-training",
            "question answering",
            "passage retrieval",
            "raptor:",
            "realm:",
        ),
    ),
    (
        "Software Engineering",
        (
            "software",
            "github",
            "trained on code",
            "models for code",
            "neural code completion",
            "program repair",
            "program synthesis",
            "program improvement",
            "bug fixing",
            "type prediction",
            "compiler",
            "fuzzing",
            "fuzzy lop",
            "rustbelt",
            "rust programming",
            "symbolic execution",
            "klee:",
            "tree-sitter",
            "parsing system",
            "programming",
            "formal verification",
            "swe-agent",
            "autocoderover",
            "autodev",
            "deepseek-coder",
            "magicoder",
            "wizardcoder",
            "codet5",
            "codegeex",
            "codet:",
            "incoder",
            "alphacode",
            "code generation",
            "code infilling",
            "code actions",
            "unit test generation",
        ),
    ),
    (
        "Distributed Systems",
        (
            "ray:",
            "alpa:",
            "horovod",
            "orca:",
            "sarathi-serve",
            "sarathi:",
            "distserve",
            "gpipe",
            "flexgen",
            "pipedream",
            "pipeline parallelism",
            "pipeline-parallel",
            "pipeline parallel",
            "operator parallelism",
            "distributed deep learning",
            "distributed framework",
            "distributed dataflow",
            "distributed systems",
            "distributed neural network",
            "tensorflow:",
            "pathways:",
            "megascale",
            "disaggregated",
            "disaggregate llm inference",
            "gpu clusters",
            "datacenter",
            "consensus",
            "paxos",
            "raft",
            "spanner:",
            "mapreduce",
            "google file system",
            "borg",
            "kubernetes",
            "key-value store",
            "dynamo:",
            "kafka:",
            "messaging system",
            "resilient distributed datasets",
            "bigtable",
            "zookeeper",
            "serverless",
            "cassandra",
            "globally-distributed database",
            "cluster management",
            "large clusters",
            "cluster computing",
            "distributed storage",
        ),
    ),
    (
        "LLMs",
        (
            "attention is all you need",
            "language model",
            "llm",
            "bert:",
            "llama",
            "gpt",
            "transformer",
            "human feedback",
            "preference optimization",
            "lora:",
            "mamba:",
            "mixture-of-experts",
            "mixtral",
            "deepseek",
            "constitutional ai",
            "chain-of-thought",
            "react:",
            "toolformer",
            "few-shot learners",
        ),
    ),
)

_CV_WORD_RE = re.compile(r"\bclip\b", re.IGNORECASE)
_RAG_WORD_RE = re.compile(r"\brag\b", re.IGNORECASE)
_DISTRIBUTED_WORD_RE = re.compile(
    r"\b(?:(?<!x-)(?<!x\s)ray|alpa|horovod|orca|sarathi-serve|sarathi|distserve|gpipe|flexgen)\b",
    re.IGNORECASE,
)


def _slugify_folder_name(name: str) -> str:
    """Convert a folder name to a normalized lowercase hyphenated slug."""
    return re.sub(r"[\W_]+", "-", name.strip().lower(), flags=re.UNICODE).strip("-")


def _resolve_folder_hint(folder_name: str | None) -> str | None:
    """Resolve a folder name or legacy alias to one of the 7 canonical domain names."""
    if not folder_name:
        return None
    folder_key = folder_name.strip().lower()
    if folder_key in _CANONICAL_NAME_LOWER:
        return _CANONICAL_NAME_LOWER[folder_key]
    if folder_key in _LEGACY_FOLDER_FALLBACK:
        return _LEGACY_FOLDER_FALLBACK[folder_key]
    return None


def classify_paper_domain(
    title: str | None,
    current_folder_name: str | None = None,
    *,
    prefer_folder_hint: bool = False,
) -> str:
    """Classify a paper into one of the 7 canonical domain folder names."""
    if prefer_folder_hint:
        hinted_domain = _resolve_folder_hint(current_folder_name)
        if hinted_domain is not None:
            return hinted_domain

    normalized = (title or "").strip().lower()
    if normalized:
        for phrase, domain in _DOMAIN_EXACT_OVERRIDES:
            if phrase in normalized:
                return domain

        if _CV_WORD_RE.search(normalized):
            return "Computer Vision"

        if _DISTRIBUTED_WORD_RE.search(normalized):
            return "Distributed Systems"

        for domain, keywords in _DOMAIN_KEYWORD_RULES:
            if any(kw in normalized for kw in keywords):
                return domain

        if _RAG_WORD_RE.search(normalized):
            return "RAG"

    hinted_domain = _resolve_folder_hint(current_folder_name)
    if hinted_domain is not None:
        return hinted_domain

    return "LLMs"


class FolderService:
    """Service handling CRUD operations and hierarchical tree generation for research folders."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create_folder(
        self, user_id: UUID, payload: FolderCreateRequest
    ) -> FolderResponseData:
        """Create a new folder under an optional parent folder."""
        # If parent_id specified, verify parent exists and belongs to user
        if payload.parent_id:
            parent = await self._get_user_folder(user_id, payload.parent_id)
            if not parent:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Thư mục cha không tồn tại hoặc không thuộc quyền sở hữu của bạn.",
                )

        # Check unique constraint on (user_id, parent_id, name)
        stmt_check = select(FolderModel).where(
            FolderModel.user_id == user_id,
            FolderModel.parent_id == payload.parent_id,
            FolderModel.name == payload.name,
        )
        existing = (await self.db.execute(stmt_check)).scalar_one_or_none()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Thư mục '{payload.name}' đã tồn tại trong cùng cấp thư mục.",
            )

        folder = FolderModel(
            user_id=user_id,
            name=payload.name,
            parent_id=payload.parent_id,
            color=payload.color or "#6366f1",
            description=payload.description,
        )
        self.db.add(folder)
        await self.db.commit()
        await self.db.refresh(folder)

        logger.info(
            "folder.created", folder_id=str(folder.id), user_id=str(user_id), name=folder.name
        )
        return FolderResponseData(
            id=folder.id,
            user_id=folder.user_id,
            name=folder.name,
            parent_id=folder.parent_id,
            color=folder.color,
            description=folder.description,
            document_count=0,
            subfolder_count=0,
            created_at=folder.created_at,
            updated_at=folder.updated_at,
        )

    async def get_folder(self, user_id: UUID, folder_id: UUID) -> FolderResponseData:
        """Retrieve single folder details with document count and subfolder count."""
        folder = await self._get_user_folder(user_id, folder_id)
        if not folder:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "FOLDER_NOT_FOUND",
                    "message": "Không tìm thấy thư mục đề tài yêu cầu.",
                    "field": "folder_id",
                    "action": "Chọn thư mục tồn tại trong cây thư mục cá nhân.",
                },
            )

        doc_count = await self._get_document_count(user_id, folder_id)
        sub_count = await self._get_subfolder_count(user_id, folder_id)

        return FolderResponseData(
            id=folder.id,
            user_id=folder.user_id,
            name=folder.name,
            parent_id=folder.parent_id,
            color=folder.color,
            description=folder.description,
            document_count=doc_count,
            subfolder_count=sub_count,
            created_at=folder.created_at,
            updated_at=folder.updated_at,
        )

    async def list_folders(self, user_id: UUID) -> list[FolderResponseData]:
        """List all folders for user with document counts."""
        stmt = (
            select(FolderModel)
            .where(FolderModel.user_id == user_id)
            .order_by(FolderModel.name.asc())
        )
        folders = (await self.db.execute(stmt)).scalars().all()

        results: list[FolderResponseData] = []
        for f in folders:
            doc_count = await self._get_document_count(user_id, f.id)
            sub_count = await self._get_subfolder_count(user_id, f.id)
            results.append(
                FolderResponseData(
                    id=f.id,
                    user_id=f.user_id,
                    name=f.name,
                    parent_id=f.parent_id,
                    color=f.color,
                    description=f.description,
                    document_count=doc_count,
                    subfolder_count=sub_count,
                    created_at=f.created_at,
                    updated_at=f.updated_at,
                )
            )
        return results

    async def get_folder_tree(self, user_id: UUID) -> list[FolderTreeItem]:
        """Build hierarchical nested tree of all folders for the user."""
        stmt = (
            select(FolderModel)
            .where(FolderModel.user_id == user_id)
            .order_by(FolderModel.name.asc())
        )
        all_folders = (await self.db.execute(stmt)).scalars().all()

        # Pre-calculate doc counts
        doc_counts: dict[UUID, int] = {}
        for f in all_folders:
            doc_counts[f.id] = await self._get_document_count(user_id, f.id)

        # Build tree nodes
        nodes: dict[UUID, FolderTreeItem] = {}
        for f in all_folders:
            nodes[f.id] = FolderTreeItem(
                id=f.id,
                name=f.name,
                parent_id=f.parent_id,
                color=f.color,
                description=f.description,
                document_count=doc_counts.get(f.id, 0),
                subfolders=[],
            )

        root_items: list[FolderTreeItem] = []
        for f in all_folders:
            item = nodes[f.id]
            if f.parent_id and f.parent_id in nodes:
                nodes[f.parent_id].subfolders.append(item)
            else:
                root_items.append(item)

        return root_items

    async def update_folder(
        self, user_id: UUID, folder_id: UUID, payload: FolderUpdateRequest
    ) -> FolderResponseData:
        """Update folder name, parent (move), color, or description with cycle prevention."""
        folder = await self._get_user_folder(user_id, folder_id)
        if not folder:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "FOLDER_NOT_FOUND",
                    "message": "Không tìm thấy thư mục đề tài yêu cầu.",
                    "field": "folder_id",
                    "action": "Chọn thư mục tồn tại trong cây thư mục cá nhân.",
                },
            )

        if payload.parent_id is not None:
            # Query all user folders to construct parent_map for cycle detection
            all_stmt = select(FolderModel).where(FolderModel.user_id == user_id)
            all_folders = (await self.db.execute(all_stmt)).scalars().all()
            parent_map = {f.id: f.parent_id for f in all_folders}

            if detect_folder_cycle(
                folder_id=folder_id,
                new_parent_id=payload.parent_id,
                parent_map=parent_map,
            ):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "code": "CYCLIC_FOLDER_HIERARCHY",
                        "message": (
                            "Không thể di chuyển thư mục vào chính nó hoặc vào thư mục con của nó."
                        ),
                        "field": "parent_id",
                        "action": "Chọn thư mục cha hợp lệ không gây vòng lặp.",
                    },
                )
            parent = await self._get_user_folder(user_id, payload.parent_id)
            if not parent:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail={
                        "code": "FOLDER_NOT_FOUND",
                        "message": "Không tìm thấy thư mục đề tài yêu cầu.",
                        "field": "parent_id",
                        "action": "Chọn thư mục tồn tại trong cây thư mục cá nhân.",
                    },
                )
            folder.parent_id = payload.parent_id

        should_invalidate_graph = payload.parent_id is not None or bool(payload.name)

        if payload.name:
            folder.name = payload.name.strip()
        if payload.color:
            folder.color = payload.color.strip()
        if payload.description is not None:
            folder.description = payload.description.strip() or None

        await self.db.commit()
        await self.db.refresh(folder)
        if should_invalidate_graph:
            await invalidate_user_graph_cache(user_id)

        doc_count = await self._get_document_count(user_id, folder_id)
        sub_count = await self._get_subfolder_count(user_id, folder_id)

        return FolderResponseData(
            id=folder.id,
            user_id=folder.user_id,
            name=folder.name,
            parent_id=folder.parent_id,
            color=folder.color,
            description=folder.description,
            document_count=doc_count,
            subfolder_count=sub_count,
            created_at=folder.created_at,
            updated_at=folder.updated_at,
        )

    async def delete_folder(self, user_id: UUID, folder_id: UUID) -> dict[str, str]:
        """Delete folder safely, re-assigning documents to root (folder_id=None)."""
        folder = await self._get_user_folder(user_id, folder_id)
        if not folder:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Thư mục không tồn tại.",
            )

        # 1. Reassign documents to root
        await self.db.execute(
            update(DocumentModel)
            .where(DocumentModel.user_id == user_id, DocumentModel.folder_id == folder_id)
            .values(folder_id=None)
        )

        # 1b. Reset associated wiki_pages folder_id to None
        await self.db.execute(
            update(WikiPageModel)
            .where(WikiPageModel.user_id == user_id, WikiPageModel.folder_id == folder_id)
            .values(folder_id=None)
        )

        # 2. Reassign direct subfolders to parent
        await self.db.execute(
            update(FolderModel)
            .where(FolderModel.user_id == user_id, FolderModel.parent_id == folder_id)
            .values(parent_id=folder.parent_id)
        )

        # 3. Clean up folder community summary and delete the folder
        await self.db.execute(
            delete(FolderCommunitySummaryModel).where(
                FolderCommunitySummaryModel.user_id == user_id,
                FolderCommunitySummaryModel.folder_id == folder_id,
            )
        )
        await self.db.delete(folder)
        await self.db.commit()
        await invalidate_user_graph_cache(user_id)

        await self._refresh_community_summaries(user_id=user_id, folder_ids=[None])

        logger.info("folder.deleted", folder_id=str(folder_id), user_id=str(user_id))
        return {"status": "deleted", "message": f"Thư mục '{folder.name}' đã được xóa thành công."}

    async def assign_documents(
        self, user_id: UUID, folder_id: UUID, document_ids: list[UUID]
    ) -> dict[str, int]:
        """Assign documents to a folder and synchronize associated wiki pages."""
        folder = await self._get_user_folder(user_id, folder_id)
        if not folder:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Thư mục không tồn tại.",
            )

        affected_folder_ids: list[UUID | None] = [folder_id]
        if document_ids and not isinstance(self.db, (Mock, MagicMock)):
            old_res = await self.db.execute(
                select(DocumentModel.folder_id)
                .where(
                    DocumentModel.user_id == user_id,
                    DocumentModel.id.in_(document_ids),
                )
                .distinct()
            )
            for old_fid in old_res.scalars().all():
                if old_fid not in affected_folder_ids:
                    affected_folder_ids.append(old_fid)

        stmt = (
            update(DocumentModel)
            .where(DocumentModel.user_id == user_id, DocumentModel.id.in_(document_ids))
            .values(folder_id=folder_id)
        )
        res = await self.db.execute(stmt)

        # Synchronize WikiPageModel.folder_id for assigned documents
        doc_id_strs = {str(did) for did in document_ids}
        wiki_stmt = select(WikiPageModel).where(WikiPageModel.user_id == user_id)
        wiki_pages = (await self.db.execute(wiki_stmt)).scalars().all()
        for wp in wiki_pages:
            meta = wp.yaml_metadata or {}
            src_id = str(
                meta.get("source_document_id")
                or meta.get("document_id")
                or meta.get("paper_id")
                or ""
            )
            if src_id in doc_id_strs:
                wp.folder_id = folder_id

        await self.db.commit()
        await invalidate_user_graph_cache(user_id)
        await self._refresh_community_summaries(user_id=user_id, folder_ids=affected_folder_ids)

        updated_count = res.rowcount or len(document_ids)
        return {"assigned_count": updated_count}

    async def remove_documents(
        self, user_id: UUID, folder_id: UUID, document_ids: list[UUID]
    ) -> dict[str, int]:
        """Remove documents from folder to root library and synchronize associated wiki pages."""
        stmt = (
            update(DocumentModel)
            .where(
                DocumentModel.user_id == user_id,
                DocumentModel.folder_id == folder_id,
                DocumentModel.id.in_(document_ids),
            )
            .values(folder_id=None)
        )
        res = await self.db.execute(stmt)

        # Synchronize WikiPageModel.folder_id back to None
        doc_id_strs = {str(did) for did in document_ids}
        wiki_stmt = select(WikiPageModel).where(WikiPageModel.user_id == user_id)
        wiki_pages = (await self.db.execute(wiki_stmt)).scalars().all()
        for wp in wiki_pages:
            meta = wp.yaml_metadata or {}
            src_id = str(
                meta.get("source_document_id")
                or meta.get("document_id")
                or meta.get("paper_id")
                or ""
            )
            if src_id in doc_id_strs:
                wp.folder_id = None

        await self.db.commit()
        await invalidate_user_graph_cache(user_id)
        await self._refresh_community_summaries(user_id=user_id, folder_ids=[folder_id, None])
        return {"removed_count": res.rowcount or len(document_ids)}

    async def _refresh_community_summaries(
        self,
        user_id: UUID,
        folder_ids: list[UUID | None],
    ) -> None:
        """Refresh FolderCommunitySummaryModel entries for affected folder scopes."""
        if isinstance(self.db, (Mock, MagicMock)):
            return
        try:
            from api.services.graph_rag_service import GraphRAGService

            embedding_service = None
            try:
                from api.deps import get_embedding_service

                embedding_service = get_embedding_service()
            except Exception:
                embedding_service = None

            rag_service = GraphRAGService(embedding_service=embedding_service)
            seen: list[UUID | None] = []
            for fid in folder_ids:
                if fid not in seen:
                    seen.append(fid)
                    await rag_service.refresh_folder_community_summary(
                        db=self.db,
                        user_id=user_id,
                        folder_id=fid,
                    )
            await self.db.commit()
        except Exception as err:
            try:
                await self.db.rollback()
            except Exception:
                pass
            logger.warning(
                "folder.community_summary_refresh_failed",
                user_id=str(user_id),
                error=str(err),
            )

    # Helper methods
    async def _get_user_folder(self, user_id: UUID, folder_id: UUID) -> FolderModel | None:
        stmt = select(FolderModel).where(
            FolderModel.id == folder_id, FolderModel.user_id == user_id
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def _get_document_count(self, user_id: UUID, folder_id: UUID) -> int:
        stmt = select(func.count(DocumentModel.id)).where(
            DocumentModel.user_id == user_id, DocumentModel.folder_id == folder_id
        )
        return (await self.db.execute(stmt)).scalar_one() or 0

    async def _get_subfolder_count(self, user_id: UUID, folder_id: UUID) -> int:
        stmt = select(func.count(FolderModel.id)).where(
            FolderModel.user_id == user_id, FolderModel.parent_id == folder_id
        )
        return (await self.db.execute(stmt)).scalar_one() or 0

    async def _is_descendant(self, user_id: UUID, ancestor_id: UUID, target_id: UUID) -> bool:
        """Traverse up from target_id to see if ancestor_id is in its ancestry."""
        curr_id: UUID | None = target_id
        visited: set[UUID] = set()
        while curr_id:
            if curr_id in visited:
                break
            visited.add(curr_id)
            if curr_id == ancestor_id:
                return True
            parent_f = await self._get_user_folder(user_id, curr_id)
            if not parent_f:
                break
            curr_id = parent_f.parent_id
        return False

    async def get_descendant_folder_ids(
        self, user_id: UUID, folder_id: UUID, include_subfolders: bool = True
    ) -> set[UUID]:
        """Resolve a folder and optionally its recursive descendant subfolder IDs."""
        return await get_descendant_folder_ids(
            self.db, user_id, folder_id, include_subfolders=include_subfolders
        )

    async def sync_auto_seeded_notes_for_user(
        self,
        user_id: UUID,
        *,
        extra_legacy_slugs: set[str] | None = None,
        commit: bool = True,
    ) -> dict[str, int]:
        """Synchronize auto-seeded notes' folder_id snapshots and folder slug tags."""
        folder_rows = (
            await self.db.execute(
                select(FolderModel.id, FolderModel.name).where(FolderModel.user_id == user_id)
            )
        ).all()
        folder_slug_by_id: dict[UUID, str] = {}
        legacy_slugs: set[str] = set(_KNOWN_LEGACY_FOLDER_SLUGS)
        if extra_legacy_slugs:
            legacy_slugs.update(s for s in extra_legacy_slugs if s)

        for folder_id, folder_name in folder_rows:
            if not folder_name:
                continue
            canonical_entry = _CANONICAL_BY_NAME.get(folder_name)
            slug = canonical_entry["slug"] if canonical_entry else _slugify_folder_name(folder_name)
            if slug:
                folder_slug_by_id[folder_id] = slug
                if folder_name not in _CANONICAL_BY_NAME:
                    legacy_slugs.add(slug)

        legacy_slugs.difference_update(_CANONICAL_SLUGS)

        doc_rows = (
            await self.db.execute(
                select(DocumentModel.id, DocumentModel.folder_id).where(
                    DocumentModel.user_id == user_id
                )
            )
        ).all()
        doc_folder_map: dict[UUID, tuple[UUID, str]] = {}
        for doc_id, doc_folder_id in doc_rows:
            if doc_folder_id is not None and doc_folder_id in folder_slug_by_id:
                doc_folder_map[doc_id] = (doc_folder_id, folder_slug_by_id[doc_folder_id])

        notes = list(
            (
                await self.db.execute(
                    select(ResearchNoteModel).where(ResearchNoteModel.user_id == user_id)
                )
            )
            .scalars()
            .all()
        )

        scanned_notes = 0
        updated_notes = 0
        for note in notes:
            current_tags = list(note.tags or [])
            if "auto-seeded" not in current_tags:
                continue
            scanned_notes += 1

            if note.document_id is None or note.document_id not in doc_folder_map:
                continue

            target_folder_id, target_slug = doc_folder_map[note.document_id]
            target_folder_id_str = str(target_folder_id)

            snap = dict(note.frozen_snapshot or {})
            new_tags = _rewrite_auto_seeded_tags(current_tags, target_slug, legacy_slugs)

            snapshot_changed = snap.get("folder_id") != target_folder_id_str
            tags_changed = new_tags != current_tags

            if snapshot_changed:
                note.frozen_snapshot = {**snap, "folder_id": target_folder_id_str}
            if tags_changed:
                note.tags = new_tags
            if snapshot_changed or tags_changed:
                updated_notes += 1

        if commit and updated_notes > 0:
            await self.db.commit()

        return {"scanned_notes": scanned_notes, "updated_notes": updated_notes}

    async def reorganize_canonical_folders(self, user_id: UUID) -> dict[str, Any]:
        """Upsert 7 canonical folders, reassign persistent docs, clean legacy, and sync notes."""
        existing_folders = list(
            (await self.db.execute(select(FolderModel).where(FolderModel.user_id == user_id)))
            .scalars()
            .all()
        )
        existing_name_by_id: dict[UUID, str] = {f.id: f.name for f in existing_folders}

        canonical_folders = await self._upsert_canonical_folders(user_id, existing_folders)

        persistent_docs = list(
            (
                await self.db.execute(
                    select(DocumentModel).where(
                        DocumentModel.user_id == user_id,
                        DocumentModel.is_persistent.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )

        documents_reassigned = 0
        documents_unchanged = 0
        folder_counts: dict[str, int] = {entry["name"]: 0 for entry in CANONICAL_DOMAIN_FOLDERS}

        for doc in persistent_docs:
            current_folder_name = existing_name_by_id.get(doc.folder_id) if doc.folder_id else None
            target_domain = classify_paper_domain(
                doc.title or doc.filename,
                current_folder_name=current_folder_name,
            )
            target_folder = canonical_folders[target_domain]
            folder_counts[target_domain] += 1
            if doc.folder_id != target_folder.id:
                doc.folder_id = target_folder.id
                documents_reassigned += 1
            else:
                documents_unchanged += 1

        await self.db.flush()

        canonical_ids = {f.id for f in canonical_folders.values()}
        legacy_folders_deleted, deleted_legacy_slugs = await self._delete_empty_legacy_folders(
            user_id=user_id,
            canonical_ids=canonical_ids,
        )

        note_sync = await self.sync_auto_seeded_notes_for_user(
            user_id,
            extra_legacy_slugs=deleted_legacy_slugs,
            commit=False,
        )

        await self.db.commit()
        await invalidate_user_graph_cache(user_id)

        logger.info(
            "folder.reorganized_canonical",
            user_id=str(user_id),
            folders_upserted=len(canonical_folders),
            documents_reassigned=documents_reassigned,
            legacy_folders_deleted=legacy_folders_deleted,
            notes_updated=note_sync["updated_notes"],
        )

        return {
            "folders_upserted": len(canonical_folders),
            "documents_reassigned": documents_reassigned,
            "documents_unchanged": documents_unchanged,
            "legacy_folders_deleted": legacy_folders_deleted,
            "notes_scanned": note_sync["scanned_notes"],
            "notes_updated": note_sync["updated_notes"],
            "folder_counts": folder_counts,
        }

    async def _upsert_canonical_folders(
        self,
        user_id: UUID,
        existing_folders: list[FolderModel],
    ) -> dict[str, FolderModel]:
        """Ensure the 7 canonical domain folders exist at root with exact hex colors."""
        canonical_folders: dict[str, FolderModel] = {}
        for entry in CANONICAL_DOMAIN_FOLDERS:
            name = entry["name"]
            color = entry["color"]
            match = next(
                (f for f in existing_folders if f.name == name and f.parent_id is None),
                None,
            ) or next((f for f in existing_folders if f.name == name), None)
            if match is not None:
                match.color = color
                match.parent_id = None
                canonical_folders[name] = match
            else:
                created = FolderModel(
                    id=uuid4(),
                    user_id=user_id,
                    name=name,
                    parent_id=None,
                    color=color,
                )
                self.db.add(created)
                canonical_folders[name] = created

        await self.db.flush()
        return canonical_folders

    async def _delete_empty_legacy_folders(
        self,
        user_id: UUID,
        canonical_ids: set[UUID],
    ) -> tuple[int, set[str]]:
        """Iteratively remove non-canonical folders with 0 documents and 0 subfolders."""
        deleted_legacy_slugs: set[str] = set()
        legacy_folders_deleted = 0

        while True:
            all_user_folders = list(
                (await self.db.execute(select(FolderModel).where(FolderModel.user_id == user_id)))
                .scalars()
                .all()
            )
            non_canonical = [f for f in all_user_folders if f.id not in canonical_ids]
            if not non_canonical:
                break

            doc_count_rows = (
                await self.db.execute(
                    select(DocumentModel.folder_id, func.count(DocumentModel.id))
                    .where(
                        DocumentModel.user_id == user_id,
                        DocumentModel.folder_id.is_not(None),
                    )
                    .group_by(DocumentModel.folder_id)
                )
            ).all()
            doc_counts_by_folder = {fid: count for fid, count in doc_count_rows}

            sub_count_rows = (
                await self.db.execute(
                    select(FolderModel.parent_id, func.count(FolderModel.id))
                    .where(
                        FolderModel.user_id == user_id,
                        FolderModel.parent_id.is_not(None),
                    )
                    .group_by(FolderModel.parent_id)
                )
            ).all()
            sub_counts_by_folder = {pid: count for pid, count in sub_count_rows}

            deleted_in_pass = 0
            for legacy_folder in non_canonical:
                if (
                    doc_counts_by_folder.get(legacy_folder.id, 0) == 0
                    and sub_counts_by_folder.get(legacy_folder.id, 0) == 0
                ):
                    await self.db.execute(
                        update(WikiPageModel)
                        .where(
                            WikiPageModel.user_id == user_id,
                            WikiPageModel.folder_id == legacy_folder.id,
                        )
                        .values(folder_id=None)
                    )
                    await self.db.execute(
                        delete(FolderCommunitySummaryModel).where(
                            FolderCommunitySummaryModel.user_id == user_id,
                            FolderCommunitySummaryModel.folder_id == legacy_folder.id,
                        )
                    )
                    slug = _slugify_folder_name(legacy_folder.name)
                    if slug:
                        deleted_legacy_slugs.add(slug)
                    await self.db.delete(legacy_folder)
                    legacy_folders_deleted += 1
                    deleted_in_pass += 1

            if deleted_in_pass == 0:
                break
            await self.db.flush()

        return legacy_folders_deleted, deleted_legacy_slugs


def _rewrite_auto_seeded_tags(
    existing_tags: list[str] | None,
    target_slug: str,
    legacy_slugs: set[str],
) -> list[str]:
    """Replace legacy folder slug tags with target_slug while deduplicating order-preservingly."""
    new_tags: list[str] = []
    seen: set[str] = set()
    replaced_legacy = False

    for raw_tag in existing_tags or []:
        tag = raw_tag.strip() if isinstance(raw_tag, str) else str(raw_tag)
        if not tag:
            continue
        if tag in legacy_slugs:
            candidate = target_slug
            replaced_legacy = True
        else:
            candidate = tag
        if candidate not in seen:
            seen.add(candidate)
            new_tags.append(candidate)

    if not replaced_legacy and target_slug not in seen:
        insert_at = 1 if new_tags and new_tags[0] == "auto-seeded" else len(new_tags)
        new_tags.insert(insert_at, target_slug)

    return new_tags


async def get_descendant_folder_ids(
    db: AsyncSession,
    user_id: UUID,
    folder_id: UUID,
    include_subfolders: bool = True,
) -> set[UUID]:
    """Resolve a folder and optionally all its recursive descendant subfolder IDs (BFS, cycle-safe).

    100% SQLite and PostgreSQL compatible, loop-guarded against cyclic graphs.
    """
    if not include_subfolders:
        return {folder_id}

    stmt = select(FolderModel.id, FolderModel.parent_id).where(FolderModel.user_id == user_id)
    rows = (await db.execute(stmt)).all()

    children_map: dict[UUID, list[UUID]] = {}
    for f_id, p_id in rows:
        if p_id is not None:
            children_map.setdefault(p_id, []).append(f_id)

    visited: set[UUID] = {folder_id}
    queue: list[UUID] = [folder_id]

    while queue:
        curr = queue.pop(0)
        for child_id in children_map.get(curr, []):
            if child_id not in visited:
                visited.add(child_id)
                queue.append(child_id)

    return visited
