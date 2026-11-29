"""Synchronize VeriScholar's 6 Golden Eval Suites into Langfuse Cloud Datasets."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
APPS_API_DIR = REPO_ROOT / "apps" / "api"
API_SRC = APPS_API_DIR / "src"
CORE_SRC = REPO_ROOT / "packages" / "core" / "src"
for _path_entry in (REPO_ROOT, APPS_API_DIR, API_SRC, CORE_SRC):
    if str(_path_entry) not in sys.path:
        sys.path.insert(0, str(_path_entry))

from api.services.ai_tracing_service import get_ai_tracing_service  # noqa: E402

from evals.dataset_loader import (  # noqa: E402
    GoldenEvalCase,
    GoldenMultiTurnChain,
    GoldenSuitePack,
    load_golden_suites,
)

LANGFUSE_DATASET_NAMES: dict[str, str] = {
    "reading": "verischolar-reading",
    "notes": "verischolar-notes",
    "graph": "verischolar-graph",
    "writing": "verischolar-writing",
    "memory": "verischolar-memory",
    "qc_faults": "verischolar-qc-faults",
}

_SUITE_DESCRIPTIONS: dict[str, str] = {
    "reading": "Socratic Reading Assistant (/reading) grounded 1P-5P, bilingual, and scope checks.",
    "notes": "Study Studio & Notes Assistant (/notes) misconception, synthesis, lesson, detached.",
    "graph": "Knowledge Graph Agent (/graph) 100-paper needle, alias, multi-hop, isolation checks.",
    "writing": "LaTeX Co-Author (/writing) CLSI healing, BibTeX, multi-file, and consistency.",
    "memory": "Dual-Memory 12-turn continuity chains across all 4 assistant workspaces.",
    "qc_faults": "Langfuse 5-stage QC fault probes across all 13 canonical error categories.",
}


def _build_single_case_item(
    case: GoldenEvalCase,
) -> tuple[str, dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Build (item_id, input, expected_output, metadata) payload for one single-turn case."""
    item_input: dict[str, Any] = {
        "case_id": case.id,
        "suite": case.suite,
        "workspace": case.workspace,
        "category": case.category,
        "title": case.title,
        "model": case.model,
        "language": case.language,
        "prompt": case.prompt,
        "arxiv_ids": list(case.arxiv_ids),
        "paper_titles": list(case.paper_titles),
        "folder_name": case.folder_name,
        "out_of_scope_folder_name": case.out_of_scope_folder_name,
        "smoke": case.smoke,
    }
    expected_output: dict[str, Any] = {
        "expected_facts": list(case.expected_facts),
        "forbidden_claims": list(case.forbidden_claims),
        "expected_citations": list(case.expected_citations),
        "expected_abstain": case.expected_abstain,
        "expected_qc_verdict": case.expected_qc_verdict,
        "expected_qc_error_category": case.expected_qc_error_category,
        "expected_qc_failed_stage": case.expected_qc_failed_stage,
        "human_qc_criteria": case.human_qc_criteria,
    }
    metadata: dict[str, Any] = {
        "suite": case.suite,
        "workspace": case.workspace,
        "category": case.category,
        "model": case.model,
        "language": case.language,
        "smoke": case.smoke,
        "folder_name": case.folder_name,
        "arxiv_ids": list(case.arxiv_ids),
        **dict(case.metadata or {}),
    }
    return case.id, item_input, expected_output, metadata


def _build_memory_turn_item(
    chain: GoldenMultiTurnChain,
    turn_idx: int,
) -> tuple[str, dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Build (item_id, input, expected_output, metadata) for one memory chain turn checkpoint."""
    cp = chain.turns[turn_idx]
    item_input: dict[str, Any] = {
        "case_id": cp.id,
        "chain_id": chain.id,
        "suite": "memory",
        "workspace": chain.workspace,
        "title": f"{chain.title} — Turn {cp.turn_number}",
        "model": chain.model,
        "turn_number": cp.turn_number,
        "total_turns": len(chain.turns),
        "phase": cp.phase,
        "prompt": cp.prompt,
        "arxiv_ids": list(chain.arxiv_ids),
        "paper_titles": list(chain.paper_titles),
        "folder_name": chain.folder_name,
        "draft_title": chain.draft_title,
        "smoke": chain.smoke,
    }
    expected_output: dict[str, Any] = {
        "expected_memory_mode": cp.expected_memory_mode,
        "expected_long_term_digest_used": cp.expected_long_term_digest_used,
        "expected_retained_constraints": list(cp.expected_retained_constraints),
        "forbidden_stale_constraints": list(cp.forbidden_stale_constraints),
        "expected_retained_findings": list(cp.expected_retained_findings),
        "simulated_assistant_answer": cp.simulated_assistant_answer,
        "human_qc_criteria": cp.human_qc_criteria,
    }
    metadata: dict[str, Any] = {
        "suite": "memory",
        "workspace": chain.workspace,
        "chain_id": chain.id,
        "turn_number": cp.turn_number,
        "total_turns": len(chain.turns),
        "phase": cp.phase,
        "model": chain.model,
        "smoke": chain.smoke,
        "expected_memory_mode": cp.expected_memory_mode,
        "expected_long_term_digest_used": cp.expected_long_term_digest_used,
    }
    return cp.id, item_input, expected_output, metadata


def _collect_existing_items(client: Any, dataset_name: str) -> list[Any]:
    """Fetch existing Langfuse dataset items cleanly across real SDK and mocks."""
    try:
        ds = client.get_dataset(dataset_name, fetch_items_page_size=100)
        return list(getattr(ds, "items", []) or [])
    except Exception:
        return []


def _item_is_archived(item: Any) -> bool:
    status = getattr(item, "status", None)
    if status is None:
        return False
    value = getattr(status, "value", status)
    return str(value).upper() == "ARCHIVED"


def sync_golden_datasets_to_langfuse(client: Any, pack: GoldenSuitePack) -> dict[str, int]:
    """Idempotently upsert all suites in `pack` into Langfuse Datasets and archive stale IDs."""
    if client is None:
        raise RuntimeError(
            "Langfuse client is unavailable. Check LANGFUSE_ENABLED, LANGFUSE_HOST, "
            "LANGFUSE_PUBLIC_KEY, and LANGFUSE_SECRET_KEY."
        )

    counts: dict[str, int] = {}
    archived_total = 0

    for suite_key, dataset_name in LANGFUSE_DATASET_NAMES.items():
        if suite_key == "memory":
            payloads = [
                _build_memory_turn_item(chain, idx)
                for chain in pack.memory_chains
                for idx in range(len(chain.turns))
            ]
        else:
            payloads = [_build_single_case_item(case) for case in pack.by_suite(suite_key)]

        if not payloads:
            continue

        desc = _SUITE_DESCRIPTIONS.get(suite_key, f"VeriScholar golden suite: {suite_key}")
        client.create_dataset(
            name=dataset_name,
            description=desc,
            metadata={"suite": suite_key, "source": "apps/api/evals/datasets"},
        )

        existing_items = _collect_existing_items(client, dataset_name)
        desired_ids = {item_id for item_id, _, _, _ in payloads}

        for stale in existing_items:
            stale_id = str(getattr(stale, "id", "") or "")
            if not stale_id or stale_id in desired_ids or _item_is_archived(stale):
                continue
            client.create_dataset_item(
                dataset_name=dataset_name,
                id=stale_id,
                input=getattr(stale, "input", None),
                expected_output=getattr(stale, "expected_output", None),
                metadata=getattr(stale, "metadata", None),
                status="ARCHIVED",
            )
            archived_total += 1

        for item_id, item_input, expected_output, metadata in payloads:
            client.create_dataset_item(
                dataset_name=dataset_name,
                id=item_id,
                input=item_input,
                expected_output=expected_output,
                metadata=metadata,
                status="ACTIVE",
            )

        counts[dataset_name] = len(payloads)

    counts["archived"] = archived_total
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Synchronize VeriScholar golden evaluation suites to Langfuse Cloud Datasets."
    )
    parser.add_argument(
        "--suite",
        default="all",
        choices=[*LANGFUSE_DATASET_NAMES.keys(), "all"],
        help="Suite to synchronize (defaults to all 220 checkpoints).",
    )
    args = parser.parse_args()

    pack = load_golden_suites(args.suite)
    tracing = get_ai_tracing_service()
    counts = sync_golden_datasets_to_langfuse(tracing.client, pack)
    print(f"Synchronized Langfuse datasets: {counts}")


if __name__ == "__main__":
    main()
