"""Unit & Integration test for Landmark LLM Papers Seeding (Task 6)."""

from __future__ import annotations

from uuid import uuid4

import pytest
from api.db.models.document import DocumentModel
from api.db.models.folder import FolderModel
from api.db.models.reference import ReferenceItemModel
from api.db.models.user import UserModel
from api.scripts.seed_large_library import seed_large_library_for_user
from api.services.auth_service import AuthService
from api.services.folder_service import CANONICAL_DOMAIN_FOLDERS
from api.services.landmark_papers_seeder import (
    LANDMARK_PAPERS,
    seed_landmark_papers_for_user,
)
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession


@pytest.mark.asyncio
async def test_landmark_papers_seeding(db_session: AsyncSession) -> None:
    # 1. Create a clean test user
    test_user = UserModel(
        id=uuid4(),
        email=f"scholar.landmarks.{uuid4().hex[:6]}@verischolar.edu.vn",
        full_name="Prof. LLM Landmark",
        hashed_password=AuthService.hash_password("ScholarDev@123456"),
        is_active=True,
        is_verified=True,
        role="researcher",
    )
    db_session.add(test_user)
    await db_session.flush()

    # 2. Seed landmark papers for test user
    seeded_count = await seed_landmark_papers_for_user(db_session, test_user.id)
    assert seeded_count == len(LANDMARK_PAPERS)
    assert seeded_count >= 12

    # 3. Verify documents in DB are persistent and completed
    docs_res = await db_session.execute(
        select(DocumentModel).where(DocumentModel.user_id == test_user.id)
    )
    docs = docs_res.scalars().all()
    assert len(docs) == len(LANDMARK_PAPERS)

    for doc in docs:
        assert doc.is_persistent is True
        assert doc.status == "completed"
        assert doc.title is not None
        assert doc.authors is not None

    # 4. Verify cross-paper citation links in reference_items
    refs_res = await db_session.execute(
        select(ReferenceItemModel).where(ReferenceItemModel.document_id.in_([d.id for d in docs]))
    )
    refs = refs_res.scalars().all()
    assert len(refs) > 0

    # Ensure landmark papers like Attention are cited by others
    attention_doc = next(d for d in docs if "Attention Is All You Need" in (d.title or ""))
    attention_citations = [
        r
        for r in refs
        if r.resolved_document_id == attention_doc.id
        or (r.parsed_title and "Attention Is All You Need" in r.parsed_title)
    ]
    assert len(attention_citations) >= 3


@pytest.fixture
def db(db_session: AsyncSession) -> AsyncSession:
    """Fixture alias for db_session to match brief interface."""
    return db_session


@pytest.mark.asyncio
async def test_large_library_seeding_count_and_folder_distribution(db: AsyncSession) -> None:
    # 1. Fetch target user dungdam.gg15@gmail.com
    user_stmt = select(UserModel).where(UserModel.email == "dungdam.gg15@gmail.com")
    user = (await db.execute(user_stmt)).scalar_one_or_none()
    if not user:
        from uuid import UUID

        user = UserModel(
            id=UUID("86e50ea5-fb9b-4aff-a1ae-319857e6c8a4"),
            email="dungdam.gg15@gmail.com",
            full_name="TS. Đàm Mạnh Dũng",
            hashed_password=AuthService.hash_password("ScholarDev@123456"),
            is_active=True,
            is_verified=True,
            role="researcher",
        )
        db.add(user)
        await db.flush()

    assert user is not None, "Target user dungdam.gg15@gmail.com must exist in database"

    # 2. Query persistent completed documents for user
    docs_stmt = select(DocumentModel).where(
        DocumentModel.user_id == user.id,
        DocumentModel.is_persistent.is_(True),
        DocumentModel.status == "completed",
    )
    docs = (await db.execute(docs_stmt)).scalars().all()

    # Self-heal / seed if running against a clean isolated test database
    if len(docs) < 100:
        await seed_large_library_for_user(db, user.id)
        docs = (await db.execute(docs_stmt)).scalars().all()

    assert len(docs) >= 100, f"Expected user to have >= 100 documents, found {len(docs)}"

    # 3. Query all folders and assert either initial 5-folder seed OR Wave 2B 7-canonical-domain taxonomy
    folders_stmt = select(FolderModel).where(FolderModel.user_id == user.id)
    folders = (await db.execute(folders_stmt)).scalars().all()
    assert len(folders) >= 5, f"Expected at least 5 folders, found {len(folders)}"

    folder_distribution: dict[str, int] = {}
    for folder in folders:
        count_stmt = select(func.count(DocumentModel.id)).where(
            DocumentModel.user_id == user.id,
            DocumentModel.folder_id == folder.id,
            DocumentModel.is_persistent.is_(True),
        )
        count = await db.scalar(count_stmt)
        folder_distribution[folder.name] = count or 0

    canonical_names = {entry["name"] for entry in CANONICAL_DOMAIN_FOLDERS}
    has_initial_seed_distribution = (
        len([name for name, c in folder_distribution.items() if c >= 15]) >= 5
    )
    has_canonical_domain_distribution = (
        canonical_names.issubset(folder_distribution.keys())
        and all(folder_distribution[name] >= 5 for name in canonical_names)
        and sum(folder_distribution[name] for name in canonical_names) >= 100
    )
    assert has_initial_seed_distribution or has_canonical_domain_distribution, (
        "Expected either initial 5-folder seed (>= 5 folders with >= 15 papers each) or "
        "Wave 2B 7-canonical-domain taxonomy (all 7 canonical folders with >= 5 persistent "
        f"papers each and total assigned >= 100), found: {folder_distribution}"
    )
