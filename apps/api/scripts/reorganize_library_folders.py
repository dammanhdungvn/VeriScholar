#!/usr/bin/env python3
"""Reorganize a user's persistent library into the 7 canonical domain folders and sync notes.

Usage:
    uv run python apps/api/scripts/reorganize_library_folders.py
    uv run python apps/api/scripts/reorganize_library_folders.py --dry-run
    uv run python apps/api/scripts/reorganize_library_folders.py --email user@example.com
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections import Counter
from pathlib import Path
from typing import Any

# Ensure monorepo api and core packages are on sys.path when executed directly
REPO_ROOT = Path(__file__).resolve().parents[3]
API_SRC = REPO_ROOT / "apps" / "api" / "src"
CORE_SRC = REPO_ROOT / "packages" / "core" / "src"
for path_entry in (API_SRC, CORE_SRC):
    if str(path_entry) not in sys.path:
        sys.path.insert(0, str(path_entry))

from api.db.models.document import DocumentModel  # noqa: E402
from api.db.models.folder import FolderModel  # noqa: E402
from api.db.models.note import ResearchNoteModel  # noqa: E402
from api.db.models.user import UserModel  # noqa: E402
from api.db.session import AsyncSessionLocal  # noqa: E402
from api.services.folder_service import (  # noqa: E402
    CANONICAL_DOMAIN_FOLDERS,
    FolderService,
    classify_paper_domain,
)
from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

DEFAULT_USER_EMAIL = "dungdam.gg15@gmail.com"


async def _preview_reorganization(db: AsyncSession, user: UserModel) -> dict[str, Any]:
    """Compute a non-mutating preview of the 7-domain reorganization for dry runs."""
    folders = list(
        (await db.execute(select(FolderModel).where(FolderModel.user_id == user.id)))
        .scalars()
        .all()
    )
    folder_name_by_id = {f.id: f.name for f in folders}
    canonical_names = {entry["name"] for entry in CANONICAL_DOMAIN_FOLDERS}

    persistent_docs = list(
        (
            await db.execute(
                select(DocumentModel).where(
                    DocumentModel.user_id == user.id,
                    DocumentModel.is_persistent.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )

    domain_counts: Counter[str] = Counter()
    reassigned = 0
    for doc in persistent_docs:
        current_name = folder_name_by_id.get(doc.folder_id) if doc.folder_id else None
        target_domain = classify_paper_domain(
            doc.title or doc.filename, current_folder_name=current_name
        )
        domain_counts[target_domain] += 1
        if current_name != target_domain:
            reassigned += 1

    notes = list(
        (await db.execute(select(ResearchNoteModel).where(ResearchNoteModel.user_id == user.id)))
        .scalars()
        .all()
    )
    auto_seeded_notes = [n for n in notes if "auto-seeded" in (n.tags or [])]
    legacy_folders = [f.name for f in folders if f.name not in canonical_names]

    return {
        "dry_run": True,
        "user_email": user.email,
        "user_id": str(user.id),
        "persistent_documents": len(persistent_docs),
        "documents_to_reassign": reassigned,
        "legacy_folders": legacy_folders,
        "auto_seeded_notes": len(auto_seeded_notes),
        "projected_domain_counts": dict(domain_counts),
    }


async def run_reorganization(
    *,
    email: str = DEFAULT_USER_EMAIL,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Execute or preview the canonical 7-domain reorganization for the target user."""
    async with AsyncSessionLocal() as session:
        user = (
            await session.execute(select(UserModel).where(UserModel.email == email))
        ).scalar_one_or_none()
        if user is None:
            raise ValueError(f"User with email {email!r} not found.")

        if dry_run:
            return await _preview_reorganization(session, user)

        service = FolderService(session)
        result = await service.reorganize_canonical_folders(user.id)
        return {
            "dry_run": False,
            "user_email": user.email,
            "user_id": str(user.id),
            **result,
        }


async def main() -> None:
    """CLI entrypoint for canonical library folder reorganization."""
    parser = argparse.ArgumentParser(
        description="Reorganize user's library into 7 canonical domain folders and sync notes."
    )
    parser.add_argument(
        "--email",
        default=DEFAULT_USER_EMAIL,
        help=f"Target user email (default: {DEFAULT_USER_EMAIL}).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview projected reorganization without modifying the database.",
    )
    args = parser.parse_args()

    summary = await run_reorganization(email=args.email, dry_run=args.dry_run)
    print(summary)


if __name__ == "__main__":
    asyncio.run(main())
