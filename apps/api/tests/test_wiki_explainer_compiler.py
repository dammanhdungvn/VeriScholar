from __future__ import annotations

from uuid import uuid4

import pytest
import pytest_asyncio
from api.db.models.chunk import DocumentChunkModel
from api.db.models.document import DocumentModel
from api.db.models.user import UserModel
from api.services.auth_service import AuthService
from api.services.wiki_service import build_academic_explainer_wiki_markdown
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


@pytest_asyncio.fixture
async def current_user(auth_headers: dict[str, str], db_session: AsyncSession) -> UserModel:
    """Resolve UserModel for current test auth session."""
    token = auth_headers["Authorization"].split(" ")[1]
    claims = AuthService.decode_token(token)
    user_id = claims["sub"]
    user = await db_session.get(UserModel, user_id)
    assert user is not None
    return user


def test_build_academic_explainer_wiki_markdown_structure():
    doc_info = {
        "title": "BERT: Pre-training of Deep Bidirectional Transformers",
        "year": 2018,
        "abstract": "We introduce a new language representation model called BERT...",
        "technical_delta": {
            "inherited_foundation": "Transformer encoder",
            "breakthrough_delta": "Masked Language Modeling (MLM)",
            "unsolved_bottleneck": "Pre-training compute expense",
        },
        "key_findings": ["Outperformed prior models on 11 NLP tasks, achieving 80.5% on GLUE."],
    }

    markdown = build_academic_explainer_wiki_markdown(doc_info)

    assert "> **The 1-Minute Takeaway:**" in markdown
    assert "## 1. Context & The Broken Past" in markdown
    assert "## 2. Core Mechanism & Intuition" in markdown
    assert "## 3. The Technical Delta" in markdown
    assert "## 4. Honest Limitations & Failure Modes" in markdown
    assert "Masked Language Modeling (MLM)" in markdown


def test_build_academic_explainer_wiki_markdown_katex_and_lineage():
    doc_info = {
        "title": "Attention Is All You Need",
        "year": 2017,
        "abstract": "The dominant sequence transduction models are based on complex recurrent networks.",
        "technical_delta": {
            "inherited_foundation": "Recurrent neural networks and Seq2Seq",
            "breakthrough_delta": "Multi-Head Self-Attention",
            "unsolved_bottleneck": "O(N^2) memory footprint on long sequences",
        },
        "key_findings": ["28.4 BLEU on WMT 2014 English-to-German, setting a new SOTA."],
    }

    markdown = build_academic_explainer_wiki_markdown(doc_info)

    # KaTeX equations in Section 2
    assert "$$" in markdown
    assert "## 5. Connections & Lineage" in markdown
    assert "[[" in markdown and "]]" in markdown


def test_build_academic_explainer_wiki_markdown_fallbacks():
    # Test with minimal doc info, missing technical delta and abstract
    doc_info = {
        "title": "A Minimal Paper Title",
        "first_chunk": "This is raw first chunk text from a newly uploaded PDF document.",
    }

    markdown = build_academic_explainer_wiki_markdown(doc_info)

    assert "# A Minimal Paper Title" in markdown
    assert "> **The 1-Minute Takeaway:**" in markdown
    assert "## 1. Context & The Broken Past" in markdown
    assert "## 2. Core Mechanism & Intuition" in markdown
    assert "## 3. The Technical Delta" in markdown
    assert "## 4. Honest Limitations & Failure Modes" in markdown
    assert "## 5. Connections & Lineage" in markdown


@pytest.mark.asyncio
async def test_compile_all_wiki_pages_generates_academic_explainer(
    async_client: AsyncClient,
    auth_headers: dict[str, str],
    current_user: UserModel,
    db_session: AsyncSession,
):
    """Verify POST /api/v1/library/wiki:compile produces 5-part explainer rather than raw chunks."""
    doc = DocumentModel(
        id=uuid4(),
        user_id=current_user.id,
        filename="bert_paper.pdf",
        title="BERT: Pre-training of Deep Bidirectional Transformers",
        publication_year=2018,
        content_hash="mock-bert-hash-1234567890abcdef",
        file_size_bytes=10240,
        page_count=16,
        status="completed",
        is_persistent=True,
        parsed_metadata={
            "abstract": "We introduce BERT for deep bidirectional representations.",
            "technical_delta": {
                "inherited_foundation": "Transformer encoder",
                "breakthrough_delta": "Masked Language Modeling (MLM)",
                "unsolved_bottleneck": "High pre-training compute cost",
            },
            "key_findings": ["Achieves 80.5% average score on GLUE benchmark."],
        },
    )
    db_session.add(doc)
    await db_session.flush()

    chunk = DocumentChunkModel(
        id=uuid4(),
        user_id=current_user.id,
        document_id=doc.id,
        chunk_index=0,
        page_number=1,
        content="Raw first chunk of text from BERT paper that should NOT be dumped as bare placeholder.",
    )
    db_session.add(chunk)
    await db_session.commit()

    resp = await async_client.post("/api/v1/library/wiki:compile", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["total"] >= 1

    page = next(
        p
        for p in data["pages"]
        if p["slug"] == "bert-pre-training-of-deep-bidirectional-transformers"
    )
    assert page["page_type"] == "paper"
    content = page["markdown_content"]

    # Verify 5-part academic explainer structure
    assert "> **The 1-Minute Takeaway:**" in content
    assert "## 1. Context & The Broken Past" in content
    assert "## 2. Core Mechanism & Intuition" in content
    assert "## 3. The Technical Delta: What Actually Changed" in content
    assert "## 4. Honest Limitations & Failure Modes" in content
    assert "## 5. Connections & Lineage" in content
    assert "Masked Language Modeling (MLM)" in content
    assert "Transformer encoder" in content
    assert "Raw first chunk of text" not in content
    assert "Nội dung chính" not in content

    # Verify compiled markdown starts cleanly with # <title> without orphan plain-text line
    assert f"Academic Explainer: {page['title']}" not in content
    body = content.split("---\n\n", 1)[-1] if "---\n\n" in content else content
    assert body.strip().startswith(f"# {page['title']}")


def test_build_academic_explainer_wiki_markdown_string_formula():
    """Verify formulas provided as a string are normalized rather than character-iterated."""
    doc_info = {
        "title": "Energy Mass Equivalence",
        "formulas": r"E = mc^2",
    }
    markdown = build_academic_explainer_wiki_markdown(doc_info)
    assert r"$$E = mc^2$$" in markdown
    assert "$$E$$" not in markdown
