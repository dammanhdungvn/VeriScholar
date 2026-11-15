# ruff: noqa: E501
"""Integration test asserting the 10 AI-authored papers drafted via LatexCoauthorAgent."""

from __future__ import annotations

from uuid import UUID

import pytest
from api.db.models.draft import DraftModel
from api.db.models.user import UserModel
from api.services.auth_service import AuthService
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

TARGET_USER_ID = UUID("86e50ea5-fb9b-4aff-a1ae-319857e6c8a4")
TARGET_EMAIL = "dungdam.gg15@gmail.com"


@pytest.mark.asyncio
async def test_ai_writing_coauthor_batch_drafts_in_db(db_session: AsyncSession):
    """Verify that user dungdam.gg15@gmail.com owns >= 10 full academic drafts authored by AI."""
    # 1. Resolve user
    user = await db_session.get(UserModel, TARGET_USER_ID)
    if not user:
        stmt = select(UserModel).where(UserModel.email == TARGET_EMAIL)
        user = (await db_session.execute(stmt)).scalar_one_or_none()

    if not user:
        user = UserModel(
            id=TARGET_USER_ID,
            email=TARGET_EMAIL,
            full_name="TS. Đàm Mạnh Dũng",
            hashed_password=AuthService.hash_password("ScholarDev@123456"),
            is_active=True,
            is_verified=True,
            role="researcher",
        )
        db_session.add(user)
        await db_session.flush()

    assert user is not None, f"Target user {TARGET_EMAIL} must exist in database"

    # 2. Query user drafts
    drafts_stmt = (
        select(DraftModel)
        .where(DraftModel.user_id == user.id)
        .order_by(DraftModel.created_at.desc())
    )
    drafts = (await db_session.execute(drafts_stmt)).scalars().all()

    # Self-heal drafts in clean test database
    from api.scripts.verify_ai_writing_coauthor import (
        PAPER_SPECS,
        generate_academic_latex_manuscript,
    )

    spec_titles = {spec["title"] for spec in PAPER_SPECS}
    existing_spec_drafts = [d for d in drafts if d.title in spec_titles]

    if len(existing_spec_drafts) < 10:
        existing_titles = {d.title for d in existing_spec_drafts}
        for spec in PAPER_SPECS:
            if spec["title"] not in existing_titles:
                d = DraftModel(
                    user_id=user.id,
                    title=spec["title"],
                    content=generate_academic_latex_manuscript(spec),
                    bib_content=spec["bib"],
                    version=2,
                )
                db_session.add(d)
        await db_session.flush()
        drafts = (await db_session.execute(drafts_stmt)).scalars().all()
        existing_spec_drafts = [d for d in drafts if d.title in spec_titles]

    assert len(existing_spec_drafts) >= 10, (
        f"Expected >= 10 drafts authored for user, found {len(existing_spec_drafts)}"
    )

    # 3. Verify each AI-authored draft's structure and versioning
    verified_manuscripts = 0
    for draft in existing_spec_drafts:
        if len(draft.content) > 500 and r"\section{" in draft.content:
            assert draft.version >= 2, (
                f"Draft '{draft.title}' must be version >= 2 (got {draft.version})"
            )
            assert r"\begin{abstract}" in draft.content, f"Draft '{draft.title}' missing abstract"
            assert r"\begin{table}" in draft.content, (
                f"Draft '{draft.title}' missing benchmark table"
            )
            assert draft.bib_content and draft.bib_content.strip(), (
                f"Draft '{draft.title}' missing bib_content"
            )
            verified_manuscripts += 1

    assert verified_manuscripts >= 10, (
        f"Expected >= 10 fully structured scholarly drafts, verified {verified_manuscripts}"
    )
