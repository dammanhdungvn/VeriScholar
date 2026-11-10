"""Academic Knowledge Graph Endpoints (Module 5 / Cognitive GraphRAG).

Provides:
- GET /api/v1/graph/documents/{document_id}/technical-delta: 3-Second Technical Delta
"""

from __future__ import annotations

from uuid import UUID

import structlog
from api.db.models.document import DocumentModel
from api.db.models.user import UserModel
from api.db.session import get_db
from api.deps import get_current_user, get_technical_delta_service
from api.services.technical_delta_service import (
    TechnicalDeltaResponse,
    TechnicalDeltaService,
)
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = structlog.get_logger("api.endpoints.graph")

router = APIRouter(prefix="/graph", tags=["graph"])


@router.get(
    "/documents/{document_id}/technical-delta",
    response_model=TechnicalDeltaResponse,
    summary="Get 3-Second Technical Delta and 1-Hop Epistemic Lineage",
    description=(
        "Retrieves the 3-point technical delta (inherited foundation, breakthrough delta, "
        "unsolved bottleneck) and 1-hop epistemic ancestors/descendants for a document. "
        "Returns in <10ms if cached in parsed_metadata; otherwise extracts via gpt-6-luna lazily."
    ),
)
async def get_document_technical_delta(
    document_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = Depends(get_current_user),
    service: TechnicalDeltaService = Depends(get_technical_delta_service),
) -> TechnicalDeltaResponse:
    """Retrieve 3-Second Technical Delta and 1-hop lineage for document."""
    doc_stmt = select(DocumentModel).where(
        DocumentModel.id == document_id,
        DocumentModel.user_id == current_user.id,
    )
    doc_res = await db.execute(doc_stmt)
    doc = doc_res.scalar_one_or_none()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    delta_data = await service.get_technical_delta_for_document(doc, db=db)
    return TechnicalDeltaResponse(**delta_data)
