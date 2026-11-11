"""Unit & Integration test for Landmark LLM Papers Seeding (Task 6)."""

from __future__ import annotations

import re
from uuid import uuid4

import pytest
from api.db.models.document import DocumentModel
from api.db.models.folder import FolderModel
from api.db.models.reference import ReferenceItemModel
from api.db.models.user import UserModel
from api.scripts.seed_large_library import seed_large_library_for_user
from api.services.auth_service import AuthService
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


def test_landmark_wiki_pages_formula_integrity() -> None:
    """Verify that landmark wiki pages have zero 922233 expansions, no ASCII control chars, and pristine KaTeX math."""
    from api.services.landmark_wiki_data import LANDMARK_WIKI_PAGES

    assert len(LANDMARK_WIKI_PAGES) >= 15

    for page in LANDMARK_WIKI_PAGES:
        slug = page.get("slug", "")
        content = page.get("markdown_content", "")

        # 1. Zero occurrences of 922233 and control characters
        assert "922233" not in content, f"Page '{slug}' contains unescaped PID '922233'"
        assert "\x07" not in content, f"Page '{slug}' contains bell character \\x07"
        assert "\x08" not in content, f"Page '{slug}' contains backspace character \\x08"
        assert "\x0c" not in content, f"Page '{slug}' contains formfeed character \\x0c"

        # 2. No broken tokens from unescaped backslashes
        assert " rac{" not in content, f"Page '{slug}' contains broken \\frac as ' rac{{'"
        assert "\x0crac{" not in content, f"Page '{slug}' contains broken \\frac with formfeed"
        assert " ext{" not in content, f"Page '{slug}' contains tab-corrupted \\text as ' ext{{'"
        assert not re.search(r"[\s\x00-\x1f]ext\{", content), (
            f"Page '{slug}' contains \\text with control/space corruption"
        )
        assert not re.search(r"(?<!\\r)ight\)", content), (
            f"Page '{slug}' contains carriage-return corrupted \\right as 'ight)'"
        )
        assert not re.search(r"(?<!\\r)ight\]", content), (
            f"Page '{slug}' contains carriage-return corrupted \\right as 'ight]'"
        )

        # 3. Balanced $$ delimiters
        math_delimiters = content.count("$$")
        assert math_delimiters % 2 == 0, (
            f"Page '{slug}' has unbalanced $$ display math delimiters: count={math_delimiters}"
        )

    # 4. Check specific canonical formulas and math variables
    page_map = {p["slug"]: p["markdown_content"] for p in LANDMARK_WIKI_PAGES}

    # Attention Is All You Need
    attn_md = page_map["attention-is-all-you-need"]
    assert (
        r"\text{Attention}(Q, K, V) = \text{softmax}\left(\frac{QK^T}{\sqrt{d_k}}\right)V"
        in attn_md
    )
    assert "$$" in attn_md

    # Scaled Dot-Product Attention: $Q$, $K$, $V$, $d_k$
    sdpa_md = page_map["scaled-dot-product-attention"]
    assert "$Q$" in sdpa_md
    assert "$K$" in sdpa_md
    assert "$V$" in sdpa_md
    assert "$d_k$" in sdpa_md
    assert r"\frac{QK^T}{\sqrt{d_k}}" in sdpa_md

    # Multi-Head Attention: \text{MultiHead}, \text{head}_i
    mha_md = page_map["multi-head-attention"]
    assert r"\text{MultiHead}(Q, K, V)" in mha_md
    assert r"\text{head}_i" in mha_md

    # LoRA: $W_0$, $\Delta W$, $\frac{\alpha}{r}$, $B$, $A$
    lora_md = page_map["lora"]
    assert r"W_0" in lora_md
    assert r"\Delta W" in lora_md
    assert r"\frac{\alpha}{r}" in lora_md
    assert r"B \cdot A" in lora_md

    # ReAct: \text{Thought} \rightarrow \text{Action}
    react_md = page_map["react"]
    assert r"\text{Thought} \rightarrow \text{Action}" in react_md

    # DPO: \mathcal{L}_{\text{DPO}}, \pi_\theta, \pi_{\text{ref}}, \beta
    dpo_md = page_map["direct-preference-optimization"]
    assert r"\mathcal{L}_{\text{DPO}}" in dpo_md
    assert r"\pi_\theta" in dpo_md
    assert r"\pi_{\text{ref}}" in dpo_md
    assert r"\beta" in dpo_md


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

    # 3. Query all folders and assert at least 5 folders with >= 15 papers each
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

    valid_folders = [name for name, c in folder_distribution.items() if c >= 15]
    assert len(valid_folders) >= 5, (
        f"Expected at least 5 folders with >= 15 papers each, found: {folder_distribution}"
    )
