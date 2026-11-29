#!/usr/bin/env python3
"""Langfuse Cloud Dataset Experiment Runner & >=90% Pre-Production AI Release Gate.

Usage:
    uv run python apps/api/scripts/run_langfuse_release_gate.py --mode smoke
    uv run python apps/api/scripts/run_langfuse_release_gate.py \
        --mode full --verify-langfuse --save-review-artifacts
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import httpx
from langfuse import Evaluation

REPO_ROOT = Path(__file__).resolve().parents[3]
APPS_API_DIR = REPO_ROOT / "apps" / "api"
API_SRC = APPS_API_DIR / "src"
CORE_SRC = REPO_ROOT / "packages" / "core" / "src"
for _path_entry in (REPO_ROOT, APPS_API_DIR, API_SRC, CORE_SRC):
    if str(_path_entry) not in sys.path:
        sys.path.insert(0, str(_path_entry))

from api.db.session import engine  # noqa: E402
from api.services.ai_tracing_service import get_ai_tracing_service  # noqa: E402
from api.services.openai_client_factory import (  # noqa: E402
    close_shared_openai_clients,
    create_async_openai_client,
)
from evals.dataset_loader import (  # noqa: E402
    ALLOWED_GPT6_MODELS,
    GoldenEvalCase,
    GoldenMemoryTurnCheckpoint,
    GoldenMultiTurnChain,
    load_golden_suites,
)
from evals.langfuse_dataset_sync import (  # noqa: E402
    LANGFUSE_DATASET_NAMES,
    sync_golden_datasets_to_langfuse,
)
from scripts.run_4ai_live_eval import (  # noqa: E402
    DEFAULT_USER_EMAIL,
    REPORTS_DIR,
    CaseEvalResult,
    EvalRunReport,
    audit_pending_traces_v2,
    cleanup_eval_qc_artifacts_for_user,
    cleanup_memory_chain_context,
    execute_memory_chain_turn,
    execute_single_eval_case,
    init_memory_chain_context,
    load_live_corpus_lookup,
    render_eval_report_markdown,
)

AI_IMPACTING_PATHS: tuple[str, ...] = (
    "apps/api/src/api/agents",
    "apps/api/src/api/services",
    "apps/api/src/api/v1/endpoints/library.py",
    "apps/api/src/api/v1/endpoints/drafts.py",
    "apps/api/src/api/v1/endpoints/sessions.py",
    "apps/api/src/api/v1/endpoints/study.py",
)

REQUIRED_SUITES: tuple[str, ...] = (
    "reading",
    "notes",
    "graph",
    "writing",
    "memory",
    "qc_faults",
)
FUNCTIONAL_SUITES: tuple[str, ...] = ("reading", "notes", "graph", "writing", "memory")
MEMORY_WORKSPACES: tuple[str, ...] = ("reading", "notes", "graph", "writing")

EXPECTED_DATASET_ITEM_COUNTS: dict[str, int] = {
    "verischolar-reading": 40,
    "verischolar-notes": 32,
    "verischolar-graph": 40,
    "verischolar-writing": 32,
    "verischolar-memory": 60,
    "verischolar-qc-faults": 16,
}

THRESHOLD_STRICT_PASS = 0.90
THRESHOLD_FAITHFULNESS = 0.90
THRESHOLD_ANSWER_RELEVANCE = 0.90
THRESHOLD_MEMORY_RETENTION = 0.90
THRESHOLD_LANGFUSE_AUDIT_OVERALL = 0.95
THRESHOLD_LANGFUSE_AUDIT_SUITE = 0.90


@dataclass
class ReleaseGateRunOutcome:
    """Structured outcome returned by `run_langfuse_release_gate`."""

    mode: Literal["smoke", "full"]
    run_name: str
    git_sha: str
    ai_tree_hash: str
    report: EvalRunReport
    gate_passed: bool
    failures: list[str]
    suite_metrics: dict[str, Any]
    experiment_ids: dict[str, str]
    receipt_path: Path | None = None


def _git_output(repo_root: Path, args: list[str]) -> str:
    try:
        res = subprocess.run(
            ["git", *args],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0:
            return res.stdout.strip()
    except Exception:
        pass
    return ""


def _should_skip_tree_file(path: Path) -> bool:
    if "__pycache__" in path.parts:
        return True
    if path.suffix in {".pyc", ".pyo"} or path.name == ".DS_Store":
        return True
    return False


def compute_ai_tree_hash(repo_root: Path | None = None) -> str:
    """Compute deterministic SHA-256 over git blob hashes and working-tree bytes of AI paths."""
    root = (repo_root or REPO_ROOT).resolve()

    git_blobs: dict[str, str] = {}
    if (root / ".git").exists():
        raw_tree = _git_output(root, ["ls-tree", "-r", "HEAD", "--", *AI_IMPACTING_PATHS])
        for line in raw_tree.splitlines():
            if not line.strip() or "\t" not in line:
                continue
            meta_part, rel_path = line.split("\t", 1)
            meta_tokens = meta_part.split()
            if len(meta_tokens) >= 3:
                git_blobs[rel_path.strip()] = meta_tokens[2].strip()

    disk_hashes: dict[str, str] = {}
    for rel_str in AI_IMPACTING_PATHS:
        target = root / rel_str
        if not target.exists():
            continue
        if target.is_file():
            if not _should_skip_tree_file(target):
                rel_posix = target.relative_to(root).as_posix()
                disk_hashes[rel_posix] = hashlib.sha256(target.read_bytes()).hexdigest()
        elif target.is_dir():
            for child in sorted(target.rglob("*")):
                if child.is_file() and not _should_skip_tree_file(child):
                    rel_posix = child.relative_to(root).as_posix()
                    disk_hashes[rel_posix] = hashlib.sha256(child.read_bytes()).hexdigest()

    all_paths = sorted(set(git_blobs.keys()) | set(disk_hashes.keys()))
    hasher = hashlib.sha256()
    for rel_path in all_paths:
        blob_hex = git_blobs.get(rel_path, "UNTRACKED")
        disk_hex = disk_hashes.get(rel_path, "MISSING")
        hasher.update(f"{rel_path}|{blob_hex}|{disk_hex}\n".encode("utf-8"))
    return hasher.hexdigest()


def compute_receipt_digest(payload: dict[str, Any]) -> str:
    """Compute deterministic SHA-256 digest over core release receipt certification fields."""
    canonical = {
        "ai_tree_hash": payload.get("ai_tree_hash"),
        "run_name": payload.get("run_name"),
        "mode": payload.get("mode"),
        "gate_passed": bool(payload.get("gate_passed")),
        "suite_metrics": payload.get("suite_metrics", {}),
    }
    serialized = json.dumps(
        canonical,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _safe_avg(values: list[float]) -> float | None:
    if not values:
        return None
    return round(sum(values) / len(values), 6)


def compute_suite_metrics(report: EvalRunReport) -> dict[str, Any]:
    """Aggregate per-suite, per-memory-workspace, and overall quality metrics."""
    per_suite: dict[str, dict[str, Any]] = {}
    all_faith: list[float] = []
    all_rel: list[float] = []
    all_mem: list[float] = []
    all_audits: list[bool] = []
    forbidden_violations: list[dict[str, Any]] = []

    for suite in REQUIRED_SUITES:
        items = [r for r in report.results if r.suite == suite]
        total = len(items)
        pass_cnt = sum(1 for r in items if r.status == "PASS")
        warn_cnt = sum(1 for r in items if r.status == "WARN")
        fail_cnt = sum(1 for r in items if r.status == "FAIL")

        suite_faith: list[float] = []
        suite_rel: list[float] = []
        suite_mem: list[float] = []
        suite_audits: list[bool] = []

        for r in items:
            audit_ok = bool(r.langfuse_audit and r.langfuse_audit.passed)
            suite_audits.append(audit_ok)
            all_audits.append(audit_ok)

            if r.judge is not None:
                if r.judge.violated_forbidden_claims:
                    forbidden_violations.append(
                        {
                            "case_id": r.case_id,
                            "suite": r.suite,
                            "claims": list(r.judge.violated_forbidden_claims),
                        }
                    )
                suite_faith.append(float(r.judge.faithfulness))
                suite_rel.append(float(r.judge.answer_relevance))
                all_faith.append(float(r.judge.faithfulness))
                all_rel.append(float(r.judge.answer_relevance))
                if r.suite == "memory" and r.judge.memory_retention is not None:
                    suite_mem.append(float(r.judge.memory_retention))
                    all_mem.append(float(r.judge.memory_retention))
            elif suite in FUNCTIONAL_SUITES:
                suite_faith.append(0.0)
                suite_rel.append(0.0)
                all_faith.append(0.0)
                all_rel.append(0.0)
                if r.suite == "memory":
                    suite_mem.append(0.0)
                    all_mem.append(0.0)

        per_suite[suite] = {
            "total": total,
            "passed": pass_cnt,
            "warn": warn_cnt,
            "failed": fail_cnt,
            "strict_pass_rate": round(pass_cnt / total, 6) if total else 0.0,
            "avg_faithfulness": _safe_avg(suite_faith),
            "avg_answer_relevance": _safe_avg(suite_rel),
            "avg_memory_retention": _safe_avg(suite_mem) if suite == "memory" else None,
            "langfuse_audit_rate": (
                round(sum(1 for ok in suite_audits if ok) / len(suite_audits), 6)
                if suite_audits
                else 0.0
            ),
        }

    memory_workspaces: dict[str, dict[str, Any]] = {}
    for ws in MEMORY_WORKSPACES:
        ws_items = [r for r in report.results if r.suite == "memory" and r.workspace == ws]
        ws_scores: list[float] = []
        for r in ws_items:
            if r.judge is not None:
                if r.judge.memory_retention is not None:
                    ws_scores.append(float(r.judge.memory_retention))
            else:
                ws_scores.append(0.0)
        ws_pass = sum(1 for r in ws_items if r.status == "PASS")
        memory_workspaces[ws] = {
            "total": len(ws_items),
            "passed": ws_pass,
            "strict_pass_rate": round(ws_pass / len(ws_items), 6) if ws_items else 0.0,
            "avg_memory_retention": _safe_avg(ws_scores),
        }

    overall_total = len(report.results)
    overall_pass = sum(1 for r in report.results if r.status == "PASS")
    return {
        "overall": {
            "total": overall_total,
            "passed": overall_pass,
            "strict_pass_rate": round(overall_pass / overall_total, 6) if overall_total else 0.0,
            "avg_faithfulness": _safe_avg(all_faith),
            "avg_answer_relevance": _safe_avg(all_rel),
            "avg_memory_retention": _safe_avg(all_mem),
            "langfuse_audit_rate": (
                round(sum(1 for ok in all_audits if ok) / len(all_audits), 6) if all_audits else 0.0
            ),
            "forbidden_claim_violations": len(forbidden_violations),
        },
        "suites": per_suite,
        "memory_workspaces": memory_workspaces,
        "forbidden_claim_details": forbidden_violations,
    }


def evaluate_release_thresholds(
    report: EvalRunReport,
    *,
    required_suites: tuple[str, ...] = REQUIRED_SUITES,
) -> tuple[bool, list[str]]:
    """Enforce >=90% thresholds across every suite, quality axis, memory workspace, and audit."""
    metrics = compute_suite_metrics(report)
    failures: list[str] = []

    suites = metrics["suites"]
    for suite in required_suites:
        s_data = suites[suite]
        if s_data["total"] == 0:
            failures.append(f"suite '{suite}' has 0 checkpoints (missing from evaluation report)")
            continue
        if s_data["strict_pass_rate"] < THRESHOLD_STRICT_PASS:
            failures.append(
                f"suite '{suite}' strict_pass_rate={s_data['strict_pass_rate']:.4f} "
                f"< {THRESHOLD_STRICT_PASS:.2f}"
            )
        if s_data["langfuse_audit_rate"] < THRESHOLD_LANGFUSE_AUDIT_SUITE:
            failures.append(
                f"suite '{suite}' langfuse_audit_rate={s_data['langfuse_audit_rate']:.4f} "
                f"< {THRESHOLD_LANGFUSE_AUDIT_SUITE:.2f}"
            )
        if suite in FUNCTIONAL_SUITES:
            avg_f = s_data["avg_faithfulness"]
            if avg_f is None or avg_f < THRESHOLD_FAITHFULNESS:
                failures.append(
                    f"suite '{suite}' avg_faithfulness={avg_f} < {THRESHOLD_FAITHFULNESS:.2f}"
                )
            avg_r = s_data["avg_answer_relevance"]
            if avg_r is None or avg_r < THRESHOLD_ANSWER_RELEVANCE:
                failures.append(
                    f"suite '{suite}' avg_answer_relevance={avg_r} "
                    f"< {THRESHOLD_ANSWER_RELEVANCE:.2f}"
                )

    if "memory" in required_suites:
        for ws in MEMORY_WORKSPACES:
            ws_data = metrics["memory_workspaces"][ws]
            if ws_data["total"] == 0:
                failures.append(f"memory workspace '{ws}' has 0 checkpoints")
                continue
            avg_m = ws_data["avg_memory_retention"]
            if avg_m is None or avg_m < THRESHOLD_MEMORY_RETENTION:
                failures.append(
                    f"memory workspace '{ws}' avg_memory_retention={avg_m} "
                    f"< {THRESHOLD_MEMORY_RETENTION:.2f}"
                )

    overall = metrics["overall"]
    if any(s in FUNCTIONAL_SUITES for s in required_suites):
        if (
            overall["avg_faithfulness"] is None
            or overall["avg_faithfulness"] < THRESHOLD_FAITHFULNESS
        ):
            failures.append(
                f"overall avg_faithfulness={overall['avg_faithfulness']} "
                f"< {THRESHOLD_FAITHFULNESS:.2f}"
            )
        if (
            overall["avg_answer_relevance"] is None
            or overall["avg_answer_relevance"] < THRESHOLD_ANSWER_RELEVANCE
        ):
            failures.append(
                f"overall avg_answer_relevance={overall['avg_answer_relevance']} "
                f"< {THRESHOLD_ANSWER_RELEVANCE:.2f}"
            )
    if "memory" in required_suites and (
        overall["avg_memory_retention"] is None
        or overall["avg_memory_retention"] < THRESHOLD_MEMORY_RETENTION
    ):
        failures.append(
            f"overall avg_memory_retention={overall['avg_memory_retention']} "
            f"< {THRESHOLD_MEMORY_RETENTION:.2f}"
        )
    if (
        len(required_suites) == len(REQUIRED_SUITES)
        and overall["langfuse_audit_rate"] < THRESHOLD_LANGFUSE_AUDIT_OVERALL
    ):
        failures.append(
            f"overall langfuse_audit_rate={overall['langfuse_audit_rate']:.4f} "
            f"< {THRESHOLD_LANGFUSE_AUDIT_OVERALL:.2f}"
        )
    if overall["forbidden_claim_violations"] > 0:
        bad_ids = [d["case_id"] for d in metrics["forbidden_claim_details"]]
        failures.append(
            f"forbidden_claim_violations={overall['forbidden_claim_violations']} "
            f"in {bad_ids} (must be 0)"
        )

    return len(failures) == 0, failures


def _serialize_case_result(res: CaseEvalResult) -> dict[str, Any]:
    return {
        "case_id": res.case_id,
        "suite": res.suite,
        "workspace": res.workspace,
        "model": res.model,
        "status": res.status,
        "turn_number": res.turn_number,
        "session_id": res.session_id,
        "trace_id": res.trace_id,
        "latency_ms": res.latency_ms,
        "retrieval_count": res.retrieval_count,
        "answer_preview": res.answer_preview,
        "judge": res.judge.model_dump() if res.judge else None,
        "langfuse_audit": res.langfuse_audit.model_dump() if res.langfuse_audit else None,
        "failure_reason": res.failure_reason,
    }


def _item_evaluator(
    *,
    input: Any,
    output: Any,
    expected_output: Any = None,
    metadata: dict[str, Any] | None = None,
    **kwargs: Any,
) -> list[Evaluation]:
    if not isinstance(output, dict):
        return [
            Evaluation(name="judge_strict_pass", value=0.0, comment="Missing structured output"),
            Evaluation(name="judge_acceptable", value=0.0, comment="Missing structured output"),
        ]

    status = str(output.get("status") or "FAIL")
    judge = output.get("judge") or {}
    evals: list[Evaluation] = [
        Evaluation(
            name="judge_strict_pass",
            value=1.0 if status == "PASS" else 0.0,
            comment=output.get("failure_reason") or "PASS",
        ),
        Evaluation(
            name="judge_acceptable",
            value=1.0 if status in {"PASS", "WARN"} else 0.0,
            comment=status,
        ),
    ]
    if isinstance(judge, dict) and judge:
        if judge.get("faithfulness") is not None:
            evals.append(Evaluation(name="judge_faithfulness", value=float(judge["faithfulness"])))
        if judge.get("answer_relevance") is not None:
            evals.append(
                Evaluation(name="judge_answer_relevance", value=float(judge["answer_relevance"]))
            )
        if judge.get("memory_retention") is not None:
            evals.append(
                Evaluation(name="judge_memory_retention", value=float(judge["memory_retention"]))
            )
        violations = judge.get("violated_forbidden_claims") or []
        evals.append(
            Evaluation(
                name="forbidden_claim_violations",
                value=float(len(violations)),
                comment=", ".join(str(v) for v in violations) if violations else "clean",
            )
        )
    lf_audit = output.get("langfuse_audit")
    if isinstance(lf_audit, dict) and "passed" in lf_audit:
        evals.append(
            Evaluation(
                name="langfuse_trace_audit_passed",
                value=1.0 if lf_audit.get("passed") else 0.0,
            )
        )
    return evals


def assemble_ordered_results(
    ordered_ids: list[str],
    checkpoint_meta_by_id: dict[str, tuple[str, str, str, str, int | None]],
    results_by_id: dict[str, CaseEvalResult],
) -> list[CaseEvalResult]:
    """Assemble ordered results, synthesizing explicit FAIL records for missing/crashed items."""
    ordered: list[CaseEvalResult] = []
    for cid in ordered_ids:
        if cid in results_by_id:
            ordered.append(results_by_id[cid])
        else:
            s_name, ws_name, title_str, model_str, turn_num = checkpoint_meta_by_id[cid]
            ordered.append(
                CaseEvalResult(
                    case_id=cid,
                    suite=s_name,
                    workspace=ws_name,
                    title=title_str,
                    model=model_str,
                    status="FAIL",
                    turn_number=turn_num,
                    failure_reason=(
                        "Checkpoint skipped or crashed before producing a result "
                        "(missing from experiment outputs)."
                    ),
                )
            )
    return ordered


def _publish_experiment_gate_scores(
    lf_client: Any,
    *,
    experiment_ids: dict[str, str],
    suite_metrics: dict[str, Any],
    gate_passed: bool,
    certifies_full_release: bool,
) -> None:
    """Publish authoritative post-audit release-gate scores onto each Langfuse experiment run."""
    if not hasattr(lf_client, "create_score"):
        return

    forbidden_by_suite: dict[str, int] = {}
    for detail in suite_metrics.get("forbidden_claim_details") or []:
        s_key = str(detail.get("suite") or "")
        forbidden_by_suite[s_key] = forbidden_by_suite.get(s_key, 0) + len(
            detail.get("claims") or []
        )

    overall_audit = float(suite_metrics["overall"]["langfuse_audit_rate"])
    posted_any = False

    for suite_key, exp_id in experiment_ids.items():
        s_data = suite_metrics["suites"].get(suite_key)
        if not s_data:
            continue
        scores_to_post: list[tuple[str, float]] = [
            (f"{suite_key}_strict_pass_rate", float(s_data["strict_pass_rate"])),
            (f"{suite_key}_langfuse_audit_rate", float(s_data["langfuse_audit_rate"])),
            ("forbidden_claim_violations", float(forbidden_by_suite.get(suite_key, 0))),
        ]
        if suite_key in FUNCTIONAL_SUITES:
            if s_data.get("avg_faithfulness") is not None:
                scores_to_post.append(
                    (f"{suite_key}_avg_faithfulness", float(s_data["avg_faithfulness"]))
                )
            if s_data.get("avg_answer_relevance") is not None:
                scores_to_post.append(
                    (f"{suite_key}_avg_answer_relevance", float(s_data["avg_answer_relevance"]))
                )
        if suite_key == "memory":
            if s_data.get("avg_memory_retention") is not None:
                scores_to_post.append(
                    ("memory_avg_memory_retention", float(s_data["avg_memory_retention"]))
                )
            for ws in MEMORY_WORKSPACES:
                ws_data = suite_metrics["memory_workspaces"].get(ws) or {}
                if ws_data.get("avg_memory_retention") is not None:
                    scores_to_post.append(
                        (f"memory_{ws}_avg_retention", float(ws_data["avg_memory_retention"]))
                    )
        if certifies_full_release:
            scores_to_post.append(("overall_langfuse_audit_rate", overall_audit))
            scores_to_post.append(("release_gate_passed", 1.0 if gate_passed else 0.0))

        for score_name, score_val in scores_to_post:
            try:
                lf_client.create_score(
                    dataset_run_id=exp_id,
                    name=score_name,
                    value=score_val,
                    data_type="NUMERIC",
                )
                posted_any = True
            except Exception:
                pass

    if posted_any and hasattr(lf_client, "flush"):
        try:
            lf_client.flush()
        except Exception:
            pass


def _make_suite_run_evaluator(
    suite_key: str,
    cleanup_loop_fn: Callable[[], Any],
    *,
    override_outputs: list[dict[str, Any]] | None = None,
    emit_scores: bool = True,
    expected_total: int | None = None,
    defer_canonical_scores: bool = False,
) -> Callable[..., Any]:
    async def _run_evaluator(*, item_results: list[Any], **kwargs: Any) -> list[Evaluation]:
        try:
            if not emit_scores:
                return []
            outputs = (
                override_outputs
                if override_outputs is not None
                else [
                    getattr(ir, "output", None)
                    for ir in item_results
                    if isinstance(getattr(ir, "output", None), dict)
                ]
            )
            if not outputs and not expected_total:
                return []

            total = max(len(outputs), int(expected_total or 0))
            strict_pass = (
                sum(1 for o in outputs if o.get("status") == "PASS") / total if total else 0.0
            )
            if defer_canonical_scores:
                return [
                    Evaluation(
                        name=f"pre_audit_{suite_key}_strict_pass_rate",
                        value=round(strict_pass, 6),
                        comment=(
                            f"{sum(1 for o in outputs if o.get('status') == 'PASS')}/{total} PASS"
                        ),
                    )
                ]

            evals: list[Evaluation] = [
                Evaluation(
                    name=f"{suite_key}_strict_pass_rate",
                    value=round(strict_pass, 6),
                    comment=f"{sum(1 for o in outputs if o.get('status') == 'PASS')}/{total} PASS",
                )
            ]
            faith_vals = [
                float(o["judge"]["faithfulness"])
                for o in outputs
                if isinstance(o.get("judge"), dict) and o["judge"].get("faithfulness") is not None
            ]
            rel_vals = [
                float(o["judge"]["answer_relevance"])
                for o in outputs
                if isinstance(o.get("judge"), dict)
                and o["judge"].get("answer_relevance") is not None
            ]
            mem_vals = [
                float(o["judge"]["memory_retention"])
                for o in outputs
                if isinstance(o.get("judge"), dict)
                and o["judge"].get("memory_retention") is not None
            ]
            if faith_vals:
                evals.append(
                    Evaluation(
                        name=f"{suite_key}_avg_faithfulness",
                        value=round(sum(faith_vals) / len(faith_vals), 6),
                    )
                )
            if rel_vals:
                evals.append(
                    Evaluation(
                        name=f"{suite_key}_avg_answer_relevance",
                        value=round(sum(rel_vals) / len(rel_vals), 6),
                    )
                )
            if mem_vals:
                evals.append(
                    Evaluation(
                        name=f"{suite_key}_avg_memory_retention",
                        value=round(sum(mem_vals) / len(mem_vals), 6),
                    )
                )
            return evals
        finally:
            await cleanup_loop_fn()

    return _run_evaluator


async def _run_coro_and_dispose(coro: Any) -> Any:
    try:
        return await coro
    finally:
        try:
            await engine.dispose()
        except Exception:
            pass


def _get_item_id(item: Any) -> str:
    if isinstance(item, dict):
        inp = item.get("input") if isinstance(item.get("input"), dict) else {}
        return str(item.get("id") or inp.get("case_id") or "")
    inp = getattr(item, "input", None)
    inp_id = inp.get("case_id") if isinstance(inp, dict) else None
    return str(getattr(item, "id", None) or inp_id or "")


def _is_archived_dataset_item(item: Any) -> bool:
    if isinstance(item, dict):
        return str(item.get("status") or "").upper() == "ARCHIVED"
    status = getattr(item, "status", None)
    val = getattr(status, "value", status)
    return str(val or "").upper() == "ARCHIVED"


def run_langfuse_release_gate(
    *,
    email: str = DEFAULT_USER_EMAIL,
    suite: str = "all",
    mode: Literal["smoke", "full"] = "smoke",
    max_concurrency: int = 6,
    run_name: str | None = None,
    sync_datasets: bool = True,
    verify_langfuse: bool | None = None,
    save_review_artifacts: bool = False,
    model_override: str | None = None,
    reports_dir: Path | None = None,
    case_ids: set[str] | list[str] | tuple[str, ...] | None = None,
) -> ReleaseGateRunOutcome:
    """Execute golden evaluation via `Langfuse.run_experiment` and write scorecard/receipt."""
    normalized_case_ids: set[str] = {
        str(cid).strip() for cid in (case_ids or ()) if str(cid).strip()
    }
    effective_verify_langfuse = (
        True if (verify_langfuse is None and mode == "full") else bool(verify_langfuse)
    )
    out_dir = reports_dir or REPORTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    git_sha = _git_output(REPO_ROOT, ["rev-parse", "HEAD"]) or "unknown"
    git_short = _git_output(REPO_ROOT, ["rev-parse", "--short", "HEAD"]) or "local"
    ai_tree_hash = compute_ai_tree_hash(REPO_ROOT)
    resolved_run_name = run_name or f"rc-{git_short}-{mode}"

    full_pack = load_golden_suites("all")
    target_pack = load_golden_suites(suite, smoke_only=(mode == "smoke"))

    tracing = get_ai_tracing_service()
    lf_client = getattr(tracing, "client", None)
    if lf_client is None:
        raise RuntimeError(
            "Langfuse client is unavailable. Set LANGFUSE_ENABLED=true, LANGFUSE_HOST, "
            "LANGFUSE_PUBLIC_KEY, and LANGFUSE_SECRET_KEY to run Langfuse experiments."
        )

    if sync_datasets:
        sync_golden_datasets_to_langfuse(lf_client, full_pack)

    selected_suites = list(REQUIRED_SUITES) if suite == "all" else [suite]
    if save_review_artifacts:
        asyncio.run(
            _run_coro_and_dispose(cleanup_eval_qc_artifacts_for_user(email, set(selected_suites)))
        )

    lookup = asyncio.run(_run_coro_and_dispose(load_live_corpus_lookup(email)))

    loop_judge_clients: dict[int, Any] = {}

    def _get_loop_judge_client() -> Any:
        loop_id = id(asyncio.get_running_loop())
        jc = loop_judge_clients.get(loop_id)
        if jc is None:
            jc = create_async_openai_client(timeout=90.0, max_retries=3, use_pool=False)
            loop_judge_clients[loop_id] = jc
        return jc

    async def _cleanup_loop_resources() -> None:
        loop_id = id(asyncio.get_running_loop())
        jc = loop_judge_clients.pop(loop_id, None)
        if jc is not None and hasattr(jc, "close"):
            try:
                await jc.close()
            except Exception:
                pass
        try:
            await close_shared_openai_clients()
        except Exception:
            pass
        try:
            await engine.dispose()
        except Exception:
            pass

    results_by_id: dict[str, CaseEvalResult] = {}
    audit_kwargs_by_id: dict[str, dict[str, Any]] = {}
    experiment_ids: dict[str, str] = {}
    ordered_ids: list[str] = []
    checkpoint_meta_by_id: dict[str, tuple[str, str, str, str, int | None]] = {}

    exp_metadata = {
        "git_sha": git_sha,
        "ai_tree_hash": ai_tree_hash,
        "mode": mode,
        "suite": suite,
    }

    for suite_key in selected_suites:
        if suite_key == "memory":
            continue
        suite_cases = target_pack.by_suite(suite_key)
        if normalized_case_ids:
            suite_cases = [c for c in suite_cases if c.id in normalized_case_ids]
        if not suite_cases:
            continue
        cases_by_id: dict[str, GoldenEvalCase] = {c.id: c for c in suite_cases}
        for c in suite_cases:
            ordered_ids.append(c.id)
            checkpoint_meta_by_id[c.id] = (
                c.suite,
                c.workspace,
                c.title,
                model_override or c.model,
                None,
            )
        dataset_name = LANGFUSE_DATASET_NAMES[suite_key]
        ds = lf_client.get_dataset(dataset_name, fetch_items_page_size=100)
        ds_items_by_id = {
            _get_item_id(it): it
            for it in (getattr(ds, "items", None) or [])
            if not _is_archived_dataset_item(it)
        }
        selected_items = [ds_items_by_id[c.id] for c in suite_cases if c.id in ds_items_by_id]
        if not selected_items:
            continue

        async def _single_task(
            *,
            item: Any,
            _cases: dict[str, GoldenEvalCase] = cases_by_id,
            **kwargs: Any,
        ) -> dict[str, Any]:
            cid = _get_item_id(item)
            case = _cases[cid]
            res, audit_kw = await execute_single_eval_case(
                case,
                lookup=lookup,
                ai_tracing=tracing,
                judge_client=_get_loop_judge_client(),
                model_override=model_override,
                save_review_artifacts=save_review_artifacts,
            )
            results_by_id[cid] = res
            if audit_kw:
                audit_kwargs_by_id[cid] = audit_kw
            print(
                f"[gate:{mode}] {res.case_id} ({res.suite}/{res.model}) -> {res.status} "
                f"[{res.latency_ms or 0:.0f}ms]",
                flush=True,
            )
            return _serialize_case_result(res)

        exp_res = lf_client.run_experiment(
            name=f"verischolar-{suite_key}-release-gate",
            run_name=resolved_run_name,
            description=f"VeriScholar {suite_key} ({mode}) pre-deploy experiment",
            data=selected_items,
            task=_single_task,
            evaluators=[_item_evaluator],
            run_evaluators=[
                _make_suite_run_evaluator(
                    suite_key,
                    _cleanup_loop_resources,
                    emit_scores=not bool(normalized_case_ids),
                    expected_total=len(suite_cases),
                    defer_canonical_scores=(mode == "full"),
                )
            ],
            max_concurrency=max_concurrency,
            metadata=exp_metadata,
        )
        exp_id = getattr(exp_res, "experiment_id", None)
        if exp_id:
            experiment_ids[suite_key] = str(exp_id)

    if "memory" in selected_suites and target_pack.memory_chains:
        chains = [
            ch
            for ch in target_pack.memory_chains
            if not normalized_case_ids
            or ch.id in normalized_case_ids
            or any(cp.id in normalized_case_ids for cp in ch.turns)
        ]
    else:
        chains = []
    if "memory" in selected_suites and chains:
        dataset_name = LANGFUSE_DATASET_NAMES["memory"]
        ds = lf_client.get_dataset(dataset_name, fetch_items_page_size=100)
        ds_items_by_id = {
            _get_item_id(it): it
            for it in (getattr(ds, "items", None) or [])
            if not _is_archived_dataset_item(it)
        }

        chain_contexts: dict[str, Any] = {}
        turn_lookup: dict[str, tuple[GoldenMultiTurnChain, GoldenMemoryTurnCheckpoint]] = {}
        max_turns = 0
        total_memory_checkpoints = 0
        for ch in chains:
            max_turns = max(max_turns, len(ch.turns))
            for cp in ch.turns:
                total_memory_checkpoints += 1
                ordered_ids.append(cp.id)
                checkpoint_meta_by_id[cp.id] = (
                    "memory",
                    ch.workspace,
                    f"{ch.title} — Turn {cp.turn_number}",
                    model_override or ch.model,
                    cp.turn_number,
                )
                turn_lookup[cp.id] = (ch, cp)

        async def _init_all_chains() -> None:
            for ch in chains:
                chain_contexts[ch.id] = await init_memory_chain_context(
                    ch,
                    lookup=lookup,
                    model_override=model_override,
                )

        async def _cleanup_all_chains() -> None:
            for ctx in chain_contexts.values():
                await cleanup_memory_chain_context(
                    ctx,
                    save_review_artifacts=save_review_artifacts,
                )

        asyncio.run(_run_coro_and_dispose(_init_all_chains()))
        mem_outputs: list[dict[str, Any]] = []
        try:
            for turn_num in range(1, max_turns + 1):
                wave_items = [
                    ds_items_by_id[ch.turns[turn_num - 1].id]
                    for ch in chains
                    if turn_num <= len(ch.turns) and ch.turns[turn_num - 1].id in ds_items_by_id
                ]
                if not wave_items:
                    continue

                async def _memory_task(*, item: Any, **kwargs: Any) -> dict[str, Any]:
                    cp_id = _get_item_id(item)
                    ch, cp = turn_lookup[cp_id]
                    ctx = chain_contexts[ch.id]
                    res, audit_kw = await execute_memory_chain_turn(
                        ctx,
                        cp,
                        ai_tracing=tracing,
                        judge_client=_get_loop_judge_client(),
                    )
                    results_by_id[cp_id] = res
                    if audit_kw:
                        audit_kwargs_by_id[cp_id] = audit_kw
                    serialized = _serialize_case_result(res)
                    mem_outputs.append(serialized)
                    print(
                        f"[gate:{mode}] {res.case_id} ({res.workspace}/T{cp.turn_number}) "
                        f"-> {res.status} [{res.latency_ms or 0:.0f}ms]",
                        flush=True,
                    )
                    return serialized

                is_final_wave = turn_num == max_turns
                wave_run_eval = _make_suite_run_evaluator(
                    "memory",
                    _cleanup_loop_resources,
                    override_outputs=mem_outputs if is_final_wave else None,
                    emit_scores=is_final_wave and not bool(normalized_case_ids),
                    expected_total=total_memory_checkpoints,
                    defer_canonical_scores=(mode == "full"),
                )
                exp_res = lf_client.run_experiment(
                    name="verischolar-memory-release-gate",
                    run_name=resolved_run_name,
                    description=f"VeriScholar memory ({mode}) 12-turn continuity experiment",
                    data=wave_items,
                    task=_memory_task,
                    evaluators=[_item_evaluator],
                    run_evaluators=[wave_run_eval],
                    max_concurrency=max_concurrency,
                    metadata=exp_metadata,
                )
                exp_id = getattr(exp_res, "experiment_id", None)
                if exp_id:
                    experiment_ids["memory"] = str(exp_id)
        finally:
            asyncio.run(_run_coro_and_dispose(_cleanup_all_chains()))

    ordered_results = assemble_ordered_results(
        ordered_ids,
        checkpoint_meta_by_id,
        results_by_id,
    )

    tracing.flush()
    if effective_verify_langfuse:
        pending_audits: list[tuple[int, dict[str, Any]]] = []
        for idx, res in enumerate(ordered_results):
            if res.langfuse_audit is None and res.case_id in audit_kwargs_by_id:
                kw = audit_kwargs_by_id[res.case_id]
                if kw.get("trace_id"):
                    pending_audits.append((idx, kw))
        if pending_audits:
            print(
                f"[gate:{mode}] Flushing and waiting 6s before auditing "
                f"{len(pending_audits)} Langfuse traces...",
                flush=True,
            )
            time.sleep(6.0)
            tracing.flush()
            with httpx.Client(timeout=20.0) as lf_http:
                audit_pending_traces_v2(
                    results=ordered_results,
                    pending_audits=pending_audits,
                    http_client=lf_http,
                )
            for idx, _kw in pending_audits:
                audited_res = ordered_results[idx]
                if audited_res.trace_id and audited_res.langfuse_audit is not None:
                    tracing.record_online_scores(
                        {
                            "langfuse_trace_audit_passed": (
                                1.0 if audited_res.langfuse_audit.passed else 0.0
                            )
                        },
                        trace_id=audited_res.trace_id,
                        session_id=audited_res.session_id,
                        metadata={"case_id": audited_res.case_id},
                    )
            tracing.flush()

    report = EvalRunReport(
        run_timestamp=datetime.now(UTC).isoformat(),
        user_email=email,
        suite=suite,
        total_checkpoints=len(ordered_results),
        passed_count=sum(1 for r in ordered_results if r.status == "PASS"),
        warn_count=sum(1 for r in ordered_results if r.status == "WARN"),
        failed_count=sum(1 for r in ordered_results if r.status == "FAIL"),
        results=ordered_results,
    )

    suite_metrics = compute_suite_metrics(report)
    if normalized_case_ids:
        executed_suites = tuple(dict.fromkeys(r.suite for r in ordered_results))
        eval_suites = executed_suites or (REQUIRED_SUITES if suite == "all" else (suite,))
    else:
        eval_suites = REQUIRED_SUITES if suite == "all" else (suite,)
    gate_passed, failures = evaluate_release_thresholds(report, required_suites=eval_suites)
    certifies_full_release = mode == "full" and suite == "all" and not normalized_case_ids

    if mode == "full" and not normalized_case_ids:
        _publish_experiment_gate_scores(
            lf_client,
            experiment_ids=experiment_ids,
            suite_metrics=suite_metrics,
            gate_passed=gate_passed,
            certifies_full_release=certifies_full_release,
        )

    receipt_path: Path | None = None
    if normalized_case_ids:
        (out_dir / "case_filter_4ai_eval.json").write_text(
            report.model_dump_json(indent=2), encoding="utf-8"
        )
        (out_dir / "case_filter_4ai_eval.md").write_text(
            render_eval_report_markdown(report), encoding="utf-8"
        )
    elif mode == "smoke":
        (out_dir / "smoke_4ai_eval.json").write_text(
            report.model_dump_json(indent=2), encoding="utf-8"
        )
        (out_dir / "smoke_4ai_eval.md").write_text(
            render_eval_report_markdown(report), encoding="utf-8"
        )
    elif suite != "all":
        (out_dir / f"suite_{suite}_4ai_eval.json").write_text(
            report.model_dump_json(indent=2), encoding="utf-8"
        )
        (out_dir / f"suite_{suite}_4ai_eval.md").write_text(
            render_eval_report_markdown(report), encoding="utf-8"
        )
    else:
        (out_dir / "latest_4ai_eval.json").write_text(
            report.model_dump_json(indent=2), encoding="utf-8"
        )
        (out_dir / "latest_4ai_eval.md").write_text(
            render_eval_report_markdown(report), encoding="utf-8"
        )
        receipt_payload: dict[str, Any] = {
            "schema_version": 1,
            "run_name": resolved_run_name,
            "git_sha": git_sha,
            "ai_tree_hash": ai_tree_hash,
            "mode": "full",
            "run_timestamp": report.run_timestamp,
            "user_email": email,
            "gate_passed": gate_passed,
            "failures": failures,
            "suite_metrics": suite_metrics,
            "experiment_ids": experiment_ids,
            "langfuse_dataset_names": LANGFUSE_DATASET_NAMES,
        }
        receipt_payload["integrity_digest"] = compute_receipt_digest(receipt_payload)
        receipt_path = out_dir / "release_gate_receipt.json"
        receipt_path.write_text(
            json.dumps(receipt_payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    return ReleaseGateRunOutcome(
        mode=mode,
        run_name=resolved_run_name,
        git_sha=git_sha,
        ai_tree_hash=ai_tree_hash,
        report=report,
        gate_passed=gate_passed,
        failures=failures,
        suite_metrics=suite_metrics,
        experiment_ids=experiment_ids,
        receipt_path=receipt_path,
    )


def _print_summary(outcome: ReleaseGateRunOutcome) -> None:
    overall = outcome.suite_metrics["overall"]
    print("\n=== VeriScholar Langfuse Release Gate Summary ===")
    print(f"Mode        : {outcome.mode}")
    print(f"Run Name    : {outcome.run_name}")
    print(f"AI Tree Hash: {outcome.ai_tree_hash}")
    print(
        f"Checkpoints : {outcome.report.total_checkpoints} | "
        f"PASS={outcome.report.passed_count} | "
        f"WARN={outcome.report.warn_count} | "
        f"FAIL={outcome.report.failed_count}"
    )
    print(
        f"Overall     : strict_pass={overall['strict_pass_rate']:.2%}, "
        f"faithfulness={overall['avg_faithfulness']}, "
        f"relevance={overall['avg_answer_relevance']}, "
        f"memory={overall['avg_memory_retention']}, "
        f"langfuse_audit={overall['langfuse_audit_rate']:.2%}, "
        f"forbidden_claims={overall['forbidden_claim_violations']}"
    )
    for suite_name, s_data in outcome.suite_metrics["suites"].items():
        if s_data["total"] == 0:
            continue
        print(
            f"  - {suite_name:10s}: {s_data['passed']}/{s_data['total']} PASS "
            f"({s_data['strict_pass_rate']:.2%}) | faith={s_data['avg_faithfulness']} | "
            f"rel={s_data['avg_answer_relevance']} | audit={s_data['langfuse_audit_rate']:.2%}"
        )
    if outcome.mode == "full":
        print(f"Gate Passed : {outcome.gate_passed}")
        if outcome.failures:
            print("Threshold Failures:")
            for msg in outcome.failures:
                print(f"  * {msg}")
        if outcome.receipt_path is not None:
            print(f"Receipt     : {outcome.receipt_path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run Langfuse Cloud Dataset Experiments and certify >=90% AI Release Gate."
    )
    parser.add_argument("--email", default=DEFAULT_USER_EMAIL, help="Target seeded user email.")
    parser.add_argument(
        "--suite",
        default="all",
        choices=[*REQUIRED_SUITES, "all"],
        help="Evaluation suite scope (full release gate requires 'all').",
    )
    parser.add_argument(
        "--mode",
        default="smoke",
        choices=["smoke", "full"],
        help="Execution mode: 'smoke' (~45 checkpoints) or 'full' (220 checkpoints + receipt).",
    )
    parser.add_argument(
        "--max-concurrency",
        type=int,
        default=6,
        help="Bounded concurrent single cases / chains inside run_experiment (default: 6).",
    )
    parser.add_argument("--run-name", default=None, help="Optional Langfuse experiment run name.")
    parser.add_argument(
        "--skip-sync",
        action="store_true",
        help="Skip syncing local golden JSON datasets to Langfuse Cloud before running.",
    )
    parser.add_argument(
        "--verify-langfuse",
        action="store_true",
        help="Audit traces against Langfuse /api/public/v2/observations after experiment run.",
    )
    parser.add_argument(
        "--save-review-artifacts",
        action="store_true",
        help="Keep [Eval QC] sessions/threads in DB for manual UI inspection.",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Optional GPT-6 model override.",
    )
    parser.add_argument(
        "--reports-dir",
        default=None,
        help="Optional output directory override for eval reports and release receipt.",
    )
    parser.add_argument(
        "--case-id",
        action="append",
        default=[],
        help=(
            "Optional comma-separated or repeated case IDs / memory chain IDs to filter execution."
        ),
    )
    args = parser.parse_args(argv)
    if args.model is not None and args.model not in ALLOWED_GPT6_MODELS:
        raise SystemExit(
            f"Unsupported model {args.model!r}. Allowed: {sorted(ALLOWED_GPT6_MODELS)}"
        )

    parsed_case_ids: set[str] = set()
    for raw in args.case_id or []:
        for tok in str(raw).split(","):
            if tok.strip():
                parsed_case_ids.add(tok.strip())

    outcome = run_langfuse_release_gate(
        email=args.email,
        suite=args.suite,
        mode=args.mode,
        max_concurrency=max(1, int(args.max_concurrency)),
        run_name=args.run_name,
        sync_datasets=not args.skip_sync,
        verify_langfuse=True if (args.verify_langfuse or args.mode == "full") else False,
        save_review_artifacts=bool(args.save_review_artifacts),
        model_override=args.model,
        reports_dir=Path(args.reports_dir) if args.reports_dir else None,
        case_ids=parsed_case_ids or None,
    )
    _print_summary(outcome)
    if (outcome.mode == "full" or parsed_case_ids) and not outcome.gate_passed:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
