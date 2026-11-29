"""Tier-1 deterministic tests for Langfuse Cloud dataset sync, run_experiment runner, and >=90% release gate."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import httpx
import pytest
from api.services.ai_tracing_service import (
    QC_STAGE_1_LOAD_MEMORY,
    QC_STAGE_2_NORMALIZE_QUESTION,
    QC_STAGE_3_RETRIEVE_EVIDENCE,
    QC_STAGE_4_GENERATE_ANSWER,
    QC_STAGE_5_VERIFY_AND_SAVE,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
APPS_API_DIR = REPO_ROOT / "apps" / "api"
for p in (REPO_ROOT, APPS_API_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


def test_sync_golden_datasets_upserts_76_items_and_archives_stale_ids() -> None:
    from evals.dataset_loader import load_golden_suites
    from evals.langfuse_dataset_sync import (
        LANGFUSE_DATASET_NAMES,
        sync_golden_datasets_to_langfuse,
    )

    pack = load_golden_suites("all")
    assert pack.total_checkpoints == 76

    created_datasets: list[dict[str, object]] = []
    upserted_items: list[dict[str, object]] = []

    stale_item = SimpleNamespace(
        id="READ-OBSOLETE-99",
        dataset_name="verischolar-reading",
        status="ACTIVE",
        input={"prompt": "old"},
        expected_output={"expected_facts": []},
        metadata={"suite": "reading"},
    )
    already_archived = SimpleNamespace(
        id="READ-ALREADY-ARCHIVED-01",
        dataset_name="verischolar-reading",
        status="ARCHIVED",
        input={"prompt": "older"},
        expected_output={},
        metadata={},
    )

    fake_client = MagicMock()

    def _create_dataset(**kwargs: object) -> SimpleNamespace:
        created_datasets.append(kwargs)
        return SimpleNamespace(id=f"ds-{kwargs['name']}", name=kwargs["name"])

    def _get_dataset(name: str, **kwargs: object) -> SimpleNamespace:
        items = [stale_item, already_archived] if name == "verischolar-reading" else []
        return SimpleNamespace(id=f"ds-{name}", name=name, items=items)

    def _create_dataset_item(**kwargs: object) -> SimpleNamespace:
        upserted_items.append(kwargs)
        return SimpleNamespace(id=kwargs.get("id"), dataset_name=kwargs.get("dataset_name"))

    fake_client.create_dataset.side_effect = _create_dataset
    fake_client.get_dataset.side_effect = _get_dataset
    fake_client.create_dataset_item.side_effect = _create_dataset_item

    counts = sync_golden_datasets_to_langfuse(fake_client, pack)

    assert len(created_datasets) == 6
    assert {d["name"] for d in created_datasets} == set(LANGFUSE_DATASET_NAMES.values())
    assert counts["verischolar-reading"] == 7
    assert counts["verischolar-notes"] == 7
    assert counts["verischolar-graph"] == 7
    assert counts["verischolar-writing"] == 6
    assert counts["verischolar-memory"] == 36
    assert counts["verischolar-qc-faults"] == 13
    assert counts["archived"] == 1

    active_calls = [c for c in upserted_items if c.get("status") != "ARCHIVED"]
    archived_calls = [c for c in upserted_items if c.get("status") == "ARCHIVED"]
    assert len(active_calls) == 76
    assert [c["id"] for c in archived_calls] == ["READ-OBSOLETE-99"]

    memory_items = [c for c in active_calls if c["dataset_name"] == "verischolar-memory"]
    assert len(memory_items) == 36
    sample_mem = memory_items[0]
    assert "chain_id" in sample_mem["metadata"]
    assert "turn_number" in sample_mem["metadata"]
    assert "phase" in sample_mem["metadata"]


def _make_passing_report():
    from scripts.run_4ai_live_eval import (
        CaseEvalResult,
        EvalRunReport,
        LangfuseAuditResult,
        LLMJudgeResult,
    )

    results: list[CaseEvalResult] = []
    for suite in ("reading", "notes", "graph", "writing"):
        for idx in range(10):
            results.append(
                CaseEvalResult(
                    case_id=f"{suite.upper()}-{idx:02d}",
                    suite=suite,
                    workspace=suite,
                    title=f"Case {idx}",
                    model="gpt-6-luna",
                    status="PASS",
                    trace_id=f"trace-{suite}-{idx}",
                    session_id=f"sess-{suite}-{idx}",
                    judge=LLMJudgeResult(
                        faithfulness=0.95,
                        answer_relevance=0.96,
                        memory_retention=None,
                        verdict="PASS",
                        rationale="Grounded.",
                    ),
                    langfuse_audit=LangfuseAuditResult(
                        trace_id=f"trace-{suite}-{idx}",
                        session_id=f"sess-{suite}-{idx}",
                        passed=True,
                        qc_verdict="PASS",
                    ),
                )
            )

    for ws in ("reading", "notes", "graph", "writing"):
        for turn in range(1, 13):
            cid = f"MEM-{ws.upper()}-{turn:02d}"
            results.append(
                CaseEvalResult(
                    case_id=cid,
                    suite="memory",
                    workspace=ws,
                    title=f"Mem {ws} T{turn}",
                    model="gpt-6-luna",
                    status="PASS",
                    turn_number=turn,
                    trace_id=f"trace-{cid}",
                    session_id=f"sess-mem-{ws}",
                    judge=LLMJudgeResult(
                        faithfulness=0.94,
                        answer_relevance=0.95,
                        memory_retention=0.95,
                        verdict="PASS",
                        rationale="Retained.",
                    ),
                    langfuse_audit=LangfuseAuditResult(
                        trace_id=f"trace-{cid}",
                        session_id=f"sess-mem-{ws}",
                        passed=True,
                        qc_verdict="PASS",
                    ),
                )
            )

    for idx in range(10):
        cid = f"QC-PROBE-{idx:02d}"
        results.append(
            CaseEvalResult(
                case_id=cid,
                suite="qc_faults",
                workspace="qc_faults",
                title=f"Probe {idx}",
                model="gpt-6-luna",
                status="PASS",
                trace_id=f"trace-{cid}",
                session_id=f"sess-{cid}",
                langfuse_audit=LangfuseAuditResult(
                    trace_id=f"trace-{cid}",
                    session_id=f"sess-{cid}",
                    passed=True,
                    qc_verdict="FAIL",
                ),
            )
        )

    return EvalRunReport(
        run_timestamp="2026-11-29T00:00:00Z",
        user_email="eval-user@example.org",
        suite="all",
        total_checkpoints=len(results),
        passed_count=len(results),
        warn_count=0,
        failed_count=0,
        results=results,
    )


def test_evaluate_release_thresholds_enforces_90_percent_on_every_suite_and_axis() -> None:
    from scripts.run_langfuse_release_gate import evaluate_release_thresholds

    passing = _make_passing_report()
    ok, failures = evaluate_release_thresholds(passing)
    assert ok is True
    assert failures == []

    # 1. Single suite strict_pass_rate drops to 0.89 (e.g., graph 8/10 -> 0.80, or 89/100)
    low_strict = _make_passing_report()
    for r in low_strict.results:
        if r.case_id == "GRAPH-00":
            r.status = "WARN"
            assert r.judge is not None
            r.judge.verdict = "WARN"
        if r.case_id == "GRAPH-01":
            r.status = "WARN"
            assert r.judge is not None
            r.judge.verdict = "WARN"
    ok_strict, fail_strict = evaluate_release_thresholds(low_strict)
    assert ok_strict is False
    assert any("graph" in msg.lower() and "strict_pass" in msg.lower() for msg in fail_strict)

    # 2. Single suite faithfulness drops to 0.89
    low_faith = _make_passing_report()
    for r in low_faith.results:
        if r.suite == "notes" and r.judge is not None:
            r.judge.faithfulness = 0.89
    ok_faith, fail_faith = evaluate_release_thresholds(low_faith)
    assert ok_faith is False
    assert any("notes" in msg.lower() and "faithfulness" in msg.lower() for msg in fail_faith)

    # 3. Single suite answer_relevance drops to 0.89
    low_rel = _make_passing_report()
    for r in low_rel.results:
        if r.suite == "reading" and r.judge is not None:
            r.judge.answer_relevance = 0.89
    ok_rel, fail_rel = evaluate_release_thresholds(low_rel)
    assert ok_rel is False
    assert any("reading" in msg.lower() and "answer_relevance" in msg.lower() for msg in fail_rel)

    # 4. Single memory workspace retention drops to 0.89
    low_mem = _make_passing_report()
    for r in low_mem.results:
        if r.suite == "memory" and r.workspace == "writing" and r.judge is not None:
            r.judge.memory_retention = 0.89
    ok_mem, fail_mem = evaluate_release_thresholds(low_mem)
    assert ok_mem is False
    assert any("writing" in msg.lower() and "memory_retention" in msg.lower() for msg in fail_mem)

    # 5. Langfuse overall audit drops below 0.95 (e.g., 10% failed across reading -> 90/98? No, fail 6 items overall)
    low_lf = _make_passing_report()
    failed_count = 0
    for r in low_lf.results:
        if r.suite == "reading" and failed_count < 6:
            assert r.langfuse_audit is not None
            r.langfuse_audit.passed = False
            failed_count += 1
    ok_lf, fail_lf = evaluate_release_thresholds(low_lf)
    assert ok_lf is False
    assert any("langfuse" in msg.lower() for msg in fail_lf)

    # 6. Forbidden claim violation > 0
    bad_claim = _make_passing_report()
    assert bad_claim.results[0].judge is not None
    bad_claim.results[0].judge.violated_forbidden_claims = ["41.8 BLEU on EN-DE"]
    ok_claim, fail_claim = evaluate_release_thresholds(bad_claim)
    assert ok_claim is False
    assert any("forbidden" in msg.lower() for msg in fail_claim)


def test_smoke_mode_writes_separate_artifacts_without_clobbering_full_receipt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from scripts.run_4ai_live_eval import CaseEvalResult, LangfuseAuditResult, LLMJudgeResult
    from scripts.run_langfuse_release_gate import run_langfuse_release_gate

    reports_dir = tmp_path / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    receipt_sentinel = {"sentinel": "full-release-certified", "gate_passed": True}
    latest_json_sentinel = '{"sentinel": "keep-latest-json"}'
    latest_md_sentinel = "# Keep Latest Full Eval\n"

    receipt_path = reports_dir / "release_gate_receipt.json"
    latest_json_path = reports_dir / "latest_4ai_eval.json"
    latest_md_path = reports_dir / "latest_4ai_eval.md"
    receipt_path.write_text(json.dumps(receipt_sentinel), encoding="utf-8")
    latest_json_path.write_text(latest_json_sentinel, encoding="utf-8")
    latest_md_path.write_text(latest_md_sentinel, encoding="utf-8")

    class _FakeDatasetItem:
        def __init__(self, item_id: str, ds_name: str, input_data: dict[str, object]) -> None:
            self.id = item_id
            self.dataset_name = ds_name
            self.dataset_id = f"ds-{ds_name}"
            self.input = input_data
            self.expected_output = {}
            self.metadata = {}

    class _FakeLangfuse:
        def __init__(self) -> None:
            self.datasets: dict[str, list[_FakeDatasetItem]] = {}

        def create_dataset(self, *, name: str, **kwargs: object) -> SimpleNamespace:
            self.datasets.setdefault(name, [])
            return SimpleNamespace(id=f"ds-{name}", name=name)

        def create_dataset_item(
            self,
            *,
            dataset_name: str,
            id: str,
            input: object = None,
            expected_output: object = None,
            metadata: object = None,
            status: str | None = None,
        ) -> SimpleNamespace:
            if status != "ARCHIVED":
                items = self.datasets.setdefault(dataset_name, [])
                items.append(_FakeDatasetItem(id, dataset_name, dict(input or {})))
            return SimpleNamespace(id=id, dataset_name=dataset_name)

        def get_dataset(self, name: str, **kwargs: object) -> SimpleNamespace:
            return SimpleNamespace(
                id=f"ds-{name}",
                name=name,
                items=list(self.datasets.get(name, [])),
            )

        def run_experiment(
            self,
            *,
            name: str,
            run_name: str | None = None,
            data: list[Any],
            task: Any,
            evaluators: list[Any] | None = None,
            run_evaluators: list[Any] | None = None,
            max_concurrency: int = 6,
            metadata: dict[str, Any] | None = None,
            **kwargs: object,
        ) -> SimpleNamespace:
            import asyncio

            async def _exec() -> list[SimpleNamespace]:
                out: list[SimpleNamespace] = []
                for it in data:
                    res = await task(item=it)
                    evals: list[Any] = []
                    for ev in evaluators or []:
                        r = ev(
                            input=it.input,
                            output=res,
                            expected_output=it.expected_output,
                            metadata=it.metadata,
                        )
                        if isinstance(r, list):
                            evals.extend(r)
                        elif r is not None:
                            evals.append(r)
                    out.append(
                        SimpleNamespace(
                            item=it,
                            output=res,
                            evaluations=evals,
                            trace_id="trace-smoke-1",
                            experiment_id=f"exp-{run_name}",
                        )
                    )
                for reval in run_evaluators or []:
                    rv = reval(item_results=out)
                    if asyncio.iscoroutine(rv):
                        await rv
                return out

            item_results = asyncio.run(_exec())
            return SimpleNamespace(
                name=name,
                run_name=run_name,
                item_results=item_results,
                run_evaluations=[],
                experiment_id=f"exp-{run_name}",
                experiment_url="https://langfuse.example/exp",
            )

        def flush(self) -> None:
            return None

    fake_lf = _FakeLangfuse()
    fake_tracing = MagicMock()
    fake_tracing.client = fake_lf
    fake_tracing.flush = MagicMock()
    fake_tracing.record_online_scores = MagicMock()

    async def _fake_exec_case(
        case: Any, **kwargs: object
    ) -> tuple[CaseEvalResult, dict[str, Any] | None]:
        res = CaseEvalResult(
            case_id=case.id,
            suite=case.suite,
            workspace=case.workspace,
            title=case.title,
            model=case.model,
            status="PASS",
            trace_id=f"trace-{case.id}",
            session_id=f"sess-{case.id}",
            judge=LLMJudgeResult(
                faithfulness=1.0,
                answer_relevance=1.0,
                memory_retention=None,
                verdict="PASS",
                rationale="Smoke OK.",
            )
            if case.suite != "qc_faults"
            else None,
            langfuse_audit=LangfuseAuditResult(
                trace_id=f"trace-{case.id}",
                session_id=f"sess-{case.id}",
                passed=True,
                qc_verdict=case.expected_qc_verdict,
            ),
        )
        return res, None

    async def _fake_init_chain(chain: Any, **kwargs: object) -> SimpleNamespace:
        return SimpleNamespace(chain=chain, thread_id=uuid4(), cleanup_targets=[])

    async def _fake_exec_turn(
        ctx: Any, cp: Any, **kwargs: object
    ) -> tuple[CaseEvalResult, dict[str, Any] | None]:
        res = CaseEvalResult(
            case_id=cp.id,
            suite="memory",
            workspace=ctx.chain.workspace,
            title=f"{ctx.chain.title} — Turn {cp.turn_number}",
            model=ctx.chain.model,
            status="PASS",
            turn_number=cp.turn_number,
            trace_id=f"trace-{cp.id}",
            session_id=str(ctx.thread_id),
            judge=LLMJudgeResult(
                faithfulness=1.0,
                answer_relevance=1.0,
                memory_retention=1.0,
                verdict="PASS",
                rationale="Memory OK.",
            ),
            langfuse_audit=LangfuseAuditResult(
                trace_id=f"trace-{cp.id}",
                session_id=str(ctx.thread_id),
                passed=True,
                qc_verdict="PASS",
            ),
        )
        return res, None

    async def _fake_cleanup_chain(*args: object, **kwargs: object) -> None:
        return None

    monkeypatch.setattr(
        "scripts.run_langfuse_release_gate.get_ai_tracing_service", lambda: fake_tracing
    )
    monkeypatch.setattr(
        "scripts.run_langfuse_release_gate.create_async_openai_client",
        lambda **kw: MagicMock(close=AsyncMock()),
    )
    monkeypatch.setattr(
        "scripts.run_langfuse_release_gate.load_live_corpus_lookup",
        AsyncMock(return_value=MagicMock()),
    )
    monkeypatch.setattr(
        "scripts.run_langfuse_release_gate.execute_single_eval_case", _fake_exec_case
    )
    monkeypatch.setattr(
        "scripts.run_langfuse_release_gate.init_memory_chain_context", _fake_init_chain
    )
    monkeypatch.setattr(
        "scripts.run_langfuse_release_gate.execute_memory_chain_turn", _fake_exec_turn
    )
    monkeypatch.setattr(
        "scripts.run_langfuse_release_gate.cleanup_memory_chain_context", _fake_cleanup_chain
    )

    outcome = run_langfuse_release_gate(
        mode="smoke",
        suite="all",
        reports_dir=reports_dir,
        verify_langfuse=False,
        sync_datasets=True,
    )

    assert outcome.report.total_checkpoints == 15
    assert (reports_dir / "smoke_4ai_eval.json").is_file()
    assert (reports_dir / "smoke_4ai_eval.md").is_file()
    # Must NOT clobber full artifacts or receipt
    assert json.loads(receipt_path.read_text(encoding="utf-8")) == receipt_sentinel
    assert latest_json_path.read_text(encoding="utf-8") == latest_json_sentinel
    assert latest_md_path.read_text(encoding="utf-8") == latest_md_sentinel


def test_compute_ai_tree_hash_changes_on_uncommitted_ai_service_modification(
    tmp_path: Path,
) -> None:
    from scripts.run_langfuse_release_gate import compute_ai_tree_hash

    repo = tmp_path / "repo"
    (repo / "apps" / "api" / "src" / "api" / "services").mkdir(parents=True)
    (repo / "apps" / "api" / "src" / "api" / "agents").mkdir(parents=True)
    (repo / "apps" / "api" / "src" / "api" / "v1" / "endpoints").mkdir(parents=True)
    (repo / "apps" / "web" / "src").mkdir(parents=True)

    svc_file = repo / "apps" / "api" / "src" / "api" / "services" / "session_chat_service.py"
    agent_file = repo / "apps" / "api" / "src" / "api" / "agents" / "graph_agent.py"
    endpoint_file = repo / "apps" / "api" / "src" / "api" / "v1" / "endpoints" / "library.py"
    css_file = repo / "apps" / "web" / "src" / "index.css"

    svc_file.write_text("def retrieve(): return 1\n", encoding="utf-8")
    agent_file.write_text("SYSTEM = 'v1'\n", encoding="utf-8")
    endpoint_file.write_text("def route(): return 'ok'\n", encoding="utf-8")
    css_file.write_text("body { color: #111; }\n", encoding="utf-8")

    import os

    clean_git_env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    subprocess.run(["git", "init"], cwd=repo, env=clean_git_env, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "ci@example.org"], cwd=repo, env=clean_git_env, check=True
    )
    subprocess.run(["git", "config", "user.name", "CI"], cwd=repo, env=clean_git_env, check=True)
    subprocess.run(
        ["git", "add", "."], cwd=repo, env=clean_git_env, check=True, capture_output=True
    )
    subprocess.run(
        ["git", "commit", "-m", "init"],
        cwd=repo,
        env=clean_git_env,
        check=True,
        capture_output=True,
    )

    baseline_hash = compute_ai_tree_hash(repo)
    assert len(baseline_hash) == 64

    # Non-AI CSS edit must leave ai_tree_hash unchanged
    css_file.write_text("body { color: #222; }\n", encoding="utf-8")
    assert compute_ai_tree_hash(repo) == baseline_hash

    # Uncommitted AI service edit must change ai_tree_hash
    svc_file.write_text("def retrieve(): return 2\n", encoding="utf-8")
    after_svc_hash = compute_ai_tree_hash(repo)
    assert after_svc_hash != baseline_hash

    # Untracked new AI agent file must also change ai_tree_hash
    new_agent = repo / "apps" / "api" / "src" / "api" / "agents" / "new_helper.py"
    new_agent.write_text("def helper(): return True\n", encoding="utf-8")
    after_untracked_hash = compute_ai_tree_hash(repo)
    assert after_untracked_hash != after_svc_hash


def test_audit_observations_v2_prefers_canonical_turn_root_under_experiment_wrapper() -> None:
    from scripts.run_4ai_live_eval import audit_observations_v2

    trace_id = "trace-exp-wrap-01"
    session_id = "sess-exp-wrap-01"
    exp_run_id = "obs-exp-run"
    exp_task_id = "obs-exp-task"
    turn_root_id = "obs-turn-root"

    observations: list[dict[str, object]] = [
        {
            "id": exp_run_id,
            "traceId": trace_id,
            "parentObservationId": None,
            "isRootObservation": True,
            "type": "SPAN",
            "name": "experiment-item-run",
            "level": "DEFAULT",
            "startTime": "2026-11-29T00:00:00.000Z",
            "endTime": "2026-11-29T00:00:04.000Z",
            "input": json.dumps({"case_id": "READ-1P-01"}),
            "output": json.dumps({"status": "PASS"}),
            "metadata": {"experiment_name": "verischolar-reading"},
        },
        {
            "id": exp_task_id,
            "traceId": trace_id,
            "parentObservationId": exp_run_id,
            "isRootObservation": False,
            "type": "SPAN",
            "name": "experiment-item-task",
            "level": "DEFAULT",
            "startTime": "2026-11-29T00:00:00.005Z",
            "endTime": "2026-11-29T00:00:03.900Z",
            "input": json.dumps({"case_id": "READ-1P-01"}),
            "output": json.dumps({"status": "PASS"}),
            "metadata": {"experiment_run_name": "rc-abc123-full"},
        },
        {
            "id": turn_root_id,
            "traceId": trace_id,
            "parentObservationId": exp_task_id,
            "isRootObservation": False,
            "type": "CHAIN",
            "name": "reading.chat.turn",
            "level": "DEFAULT",
            "sessionId": session_id,
            "startTime": "2026-11-29T00:00:00.010Z",
            "endTime": "2026-11-29T00:00:03.800Z",
            "input": json.dumps("What BLEU score does Transformer achieve?"),
            "output": json.dumps(
                {
                    "qc_verdict": "PASS",
                    "qc_passed": 1.0,
                    "retrieval_chunk_count": 4,
                    "tool_error_count": 0,
                    "memory_retained": True,
                }
            ),
            "metadata": {"session_id": session_id, "qc_verdict": "PASS"},
        },
        {
            "id": "obs-s1",
            "traceId": trace_id,
            "parentObservationId": turn_root_id,
            "isRootObservation": False,
            "type": "SPAN",
            "name": QC_STAGE_1_LOAD_MEMORY,
            "level": "DEFAULT",
            "sessionId": session_id,
            "startTime": "2026-11-29T00:00:00.020Z",
            "endTime": "2026-11-29T00:00:00.080Z",
            "input": json.dumps({"thread_id": session_id}),
            "output": json.dumps({"memory_mode": "first_turn", "long_term_digest_used": False}),
            "metadata": {"session_id": session_id},
        },
        {
            "id": "obs-s2",
            "traceId": trace_id,
            "parentObservationId": turn_root_id,
            "isRootObservation": False,
            "type": "SPAN",
            "name": QC_STAGE_2_NORMALIZE_QUESTION,
            "level": "DEFAULT",
            "sessionId": session_id,
            "startTime": "2026-11-29T00:00:00.090Z",
            "endTime": "2026-11-29T00:00:00.250Z",
            "input": json.dumps({"question": "What BLEU score?"}),
            "output": json.dumps({"condensed_query": "Transformer WMT14 BLEU"}),
            "metadata": {"session_id": session_id},
        },
        {
            "id": "obs-s3",
            "traceId": trace_id,
            "parentObservationId": turn_root_id,
            "isRootObservation": False,
            "type": "RETRIEVER",
            "name": QC_STAGE_3_RETRIEVE_EVIDENCE,
            "level": "DEFAULT",
            "sessionId": session_id,
            "startTime": "2026-11-29T00:00:00.260Z",
            "endTime": "2026-11-29T00:00:00.600Z",
            "input": json.dumps({"query": "Transformer WMT14 BLEU"}),
            "output": json.dumps({"chunks_count": 4}),
            "metadata": {"session_id": session_id},
        },
        {
            "id": "obs-s4",
            "traceId": trace_id,
            "parentObservationId": turn_root_id,
            "isRootObservation": False,
            "type": "SPAN",
            "name": QC_STAGE_4_GENERATE_ANSWER,
            "level": "DEFAULT",
            "sessionId": session_id,
            "startTime": "2026-11-29T00:00:00.610Z",
            "endTime": "2026-11-29T00:00:03.500Z",
            "input": json.dumps({"model": "gpt-6-luna"}),
            "output": json.dumps({"answer_chars": 320}),
            "metadata": {"session_id": session_id},
        },
        {
            "id": "obs-s5",
            "traceId": trace_id,
            "parentObservationId": turn_root_id,
            "isRootObservation": False,
            "type": "SPAN",
            "name": QC_STAGE_5_VERIFY_AND_SAVE,
            "level": "DEFAULT",
            "sessionId": session_id,
            "startTime": "2026-11-29T00:00:03.510Z",
            "endTime": "2026-11-29T00:00:03.780Z",
            "input": json.dumps({"thread_id": session_id}),
            "output": json.dumps({"persisted": True, "memory_retained": True}),
            "metadata": {"session_id": session_id},
        },
    ]

    res = audit_observations_v2(
        observations,
        trace_id=trace_id,
        session_id=session_id,
        expected_memory_mode="first_turn",
        expected_long_term_digest_used=False,
        expected_qc_verdict="PASS",
        expected_root_name="reading.chat.turn",
    )
    assert res.passed is True
    assert res.root_name == "reading.chat.turn"
    assert res.missing_stages == []
    assert res.qc_verdict == "PASS"
    assert res.session_id_matched is True


@pytest.mark.asyncio
async def test_writing_judge_evidence_hydrates_before_and_after_main_tex(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from scripts.run_4ai_live_eval import _run_writing_turn

    before_tex = "\\documentclass{article}\n\\begin{document}\n$\\bfmath{Q}$\n\\end{document}\n"
    after_tex = "\\documentclass{article}\n\\begin{document}\n$\\mathbf{Q}$\n\\end{document}\n"
    bib_text = (
        "@inproceedings{vaswani2017attention, title={Attention Is All You Need}, year={2017}}"
    )

    draft_id = uuid4()
    user = SimpleNamespace(id=uuid4(), email="eval@example.org")
    thread = SimpleNamespace(id=uuid4())

    fake_draft_before = SimpleNamespace(id=draft_id, content=before_tex, bib_content=bib_text)
    fake_db = MagicMock()
    fake_db.get = AsyncMock(return_value=fake_draft_before)

    async def _fake_stream(*args: object, **kwargs: object):
        yield {
            "type": "content_update",
            "data": {"target_file": "main.tex", "content": after_tex},
        }
        yield {
            "type": "observation",
            "data": {
                "name": "run_latex_compiler",
                "result": {
                    "success": True,
                    "diagnostics": [],
                    "logs": "Output written on main.pdf",
                },
            },
        }
        yield {
            "type": "done",
            "data": {
                "final_answer": "Replaced \\bfmath with \\mathbf and compiled cleanly.",
                "main_tex": after_tex,
                "bib_content": bib_text,
            },
        }

    fake_draft_svc = MagicMock()
    fake_draft_svc.stream_chat_assist = _fake_stream
    monkeypatch.setattr("scripts.run_4ai_live_eval.DraftService", lambda **kw: fake_draft_svc)

    out = await _run_writing_turn(
        db=fake_db,
        user=user,
        draft_id=draft_id,
        thread=thread,
        prompt="Fix \\bfmath in main.tex.",
        model="gpt-6-luna",
        ai_tracing=MagicMock(),
    )

    ev = out["evidence_summary"]
    assert "[Before main.tex]" in ev
    assert "\\bfmath{Q}" in ev
    assert "[After main.tex]" in ev
    assert "\\mathbf{Q}" in ev
    assert "[references.bib]" in ev
    assert "[Compiler Diagnostics]" in ev


def test_verify_ai_release_gate_checks_receipt_tree_hash_and_remote_langfuse(
    tmp_path: Path,
) -> None:
    from scripts.run_langfuse_release_gate import (
        EXPECTED_DATASET_ITEM_COUNTS,
        compute_ai_tree_hash,
        compute_receipt_digest,
        compute_suite_metrics,
    )

    from scripts.verify_ai_release_gate import verify_release_gate

    repo = tmp_path / "repo"
    (repo / "apps" / "api" / "src" / "api" / "services").mkdir(parents=True)
    (repo / "apps" / "api" / "src" / "api" / "agents").mkdir(parents=True)
    (repo / "apps" / "api" / "src" / "api" / "v1" / "endpoints").mkdir(parents=True)
    reports_dir = repo / "apps" / "api" / "evals" / "reports"
    reports_dir.mkdir(parents=True)

    (repo / "apps" / "api" / "src" / "api" / "services" / "s.py").write_text(
        "x = 1\n", encoding="utf-8"
    )
    ai_hash = compute_ai_tree_hash(repo)
    report = _make_passing_report()
    suite_metrics = compute_suite_metrics(report)

    receipt_payload: dict[str, object] = {
        "schema_version": 1,
        "run_name": "rc-deadbee-full",
        "git_sha": "deadbeef",
        "ai_tree_hash": ai_hash,
        "mode": "full",
        "run_timestamp": "2026-11-29T00:00:00Z",
        "gate_passed": True,
        "suite_metrics": suite_metrics,
    }
    receipt_payload["integrity_digest"] = compute_receipt_digest(receipt_payload)
    (reports_dir / "release_gate_receipt.json").write_text(
        json.dumps(receipt_payload), encoding="utf-8"
    )

    # Local check passes
    ok_local, errs_local = verify_release_gate(repo_root=repo, require_langfuse_remote=False)
    assert ok_local is True
    assert errs_local == []

    # Remote Langfuse check passes when all 6 datasets have matching experiment run
    def _handler_ok(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if "/api/public/v2/datasets/" in path:
            ds_name = path.rsplit("/", 1)[-1]
            return httpx.Response(200, json={"id": f"id-{ds_name}", "name": ds_name})
        if "/api/public/experiments" in path:
            ds_id = request.url.params.get("datasetId", "")
            ds_name = ds_id.removeprefix("id-")
            suite_key = ds_name.removeprefix("verischolar-").replace("-", "_")
            scores: list[dict[str, Any]] = [
                {"name": f"{suite_key}_strict_pass_rate", "value": 0.95},
                {"name": f"{suite_key}_langfuse_audit_rate", "value": 0.96},
                {"name": "forbidden_claim_violations", "value": 0.0},
                {"name": "release_gate_passed", "value": 1.0},
                {"name": "overall_langfuse_audit_rate", "value": 0.97},
            ]
            if suite_key != "qc_faults":
                scores.extend(
                    [
                        {"name": f"{suite_key}_avg_faithfulness", "value": 0.96},
                        {"name": f"{suite_key}_avg_answer_relevance", "value": 0.95},
                    ]
                )
            if suite_key == "memory":
                scores.extend(
                    [
                        {"name": "memory_avg_memory_retention", "value": 0.95},
                        {"name": "memory_reading_avg_retention", "value": 0.95},
                        {"name": "memory_notes_avg_retention", "value": 0.95},
                        {"name": "memory_graph_avg_retention", "value": 0.95},
                        {"name": "memory_writing_avg_retention", "value": 0.95},
                    ]
                )
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": f"exp-{ds_id}",
                            "name": "rc-deadbee-full",
                            "datasetId": ds_id,
                            "itemCount": EXPECTED_DATASET_ITEM_COUNTS[ds_name],
                            "metadata": {
                                "ai_tree_hash": ai_hash,
                                "mode": "full",
                                "suite": "all",
                            },
                            "scores": scores,
                        }
                    ],
                    "meta": {"cursor": None},
                },
            )
        return httpx.Response(404, json={"error": "not found"})

    with httpx.Client(transport=httpx.MockTransport(_handler_ok)) as mock_http:
        ok_remote, errs_remote = verify_release_gate(
            repo_root=repo,
            require_langfuse_remote=True,
            http_client=mock_http,
            langfuse_host="https://langfuse.example",
            public_key="pk-test",
            secret_key="sk-test",
        )
    assert ok_remote is True
    assert errs_remote == []

    # Dirty AI file invalidates receipt immediately
    (repo / "apps" / "api" / "src" / "api" / "services" / "s.py").write_text(
        "x = 2\n", encoding="utf-8"
    )
    ok_dirty, errs_dirty = verify_release_gate(repo_root=repo, require_langfuse_remote=False)
    assert ok_dirty is False
    assert any("ai_tree_hash" in e for e in errs_dirty)


@pytest.mark.asyncio
async def test_prepare_notes_case_fixtures_isolates_detached_clones_and_cleans_ephemeral_rows() -> (
    None
):
    from api.db.models.note import ResearchNoteModel
    from api.db.models.study import StudyLessonModel
    from evals.dataset_loader import GoldenEvalCase
    from scripts.run_4ai_live_eval import (
        _CorpusLookup,
        cleanup_notes_case_fixtures,
        prepare_notes_case_fixtures,
    )

    user_id = uuid4()
    doc_id = uuid4()
    persistent_note_id = uuid4()
    persistent_doc = SimpleNamespace(
        id=doc_id,
        title="Denoising Diffusion Probabilistic Models",
        authors=["Ho, Jonathan"],
        publication_year=2020,
    )
    persistent_note = SimpleNamespace(
        id=persistent_note_id,
        user_id=user_id,
        document_id=doc_id,
        highlight_color="amber",
        selected_text="epsilon_theta(x_t, t)",
        bounding_boxes=[],
        page_number=4,
        user_note="DDPM note epsilon_theta(x_t, t)",
        tags=["diffusion"],
        frozen_snapshot={},
        is_source_detached=False,
    )
    lookup = _CorpusLookup(
        user=SimpleNamespace(id=user_id, email="eval@example.org"),
        docs_by_arxiv={"2006.11239": persistent_doc},
        docs_by_title={},
        folders_by_name={},
        notes=[persistent_note],
        drafts_by_title={},
        docs_by_id={doc_id: persistent_doc},
    )

    added_objs: list[object] = []
    executed_stmts: list[object] = []
    mock_db = MagicMock()
    mock_db.add = MagicMock(side_effect=added_objs.append)
    mock_db.commit = AsyncMock()
    mock_db.rollback = AsyncMock()
    mock_db.execute = AsyncMock(side_effect=lambda stmt: executed_stmts.append(stmt))

    # 1. Detached note case must clone instead of mutating persistent_note
    detached_case = GoldenEvalCase(
        id="NOTES-DETACHED-01",
        suite="notes",
        workspace="notes",
        category="detached_snapshot",
        title="Detached DDPM note",
        model="gpt-6-luna",
        arxiv_ids=["2006.11239"],
        paper_titles=["Denoising Diffusion Probabilistic Models"],
        prompt="Verify detached DDPM note.",
        expected_facts=["epsilon_theta(x_t, t)"],
        human_qc_criteria="Clone only.",
        note_fixture={"is_source_detached": True, "note_match_substr": "epsilon_theta(x_t, t)"},
    )
    (
        sel_ids,
        notes_for_turn,
        active_lesson_id,
        active_lesson,
        _synth,
        temp_note_ids,
        temp_lesson_ids,
    ) = await prepare_notes_case_fixtures(mock_db, lookup, detached_case)

    assert len(temp_note_ids) == 1
    assert temp_note_ids[0] != persistent_note_id
    assert sel_ids == [str(temp_note_ids[0])]
    assert isinstance(notes_for_turn[0], ResearchNoteModel)
    assert notes_for_turn[0].is_source_detached is True
    assert notes_for_turn[0].document_id is None
    assert (
        notes_for_turn[0].frozen_snapshot["document_title"]
        == "Denoising Diffusion Probabilistic Models"
    )
    # Persistent note remained untouched
    assert persistent_note.is_source_detached is False
    assert persistent_note.document_id == doc_id
    assert active_lesson_id is None
    assert active_lesson is None
    assert temp_lesson_ids == []

    # 2. Ephemeral synthetic note + ephemeral lesson provisioning + cleanup
    added_objs.clear()
    ephemeral_case = GoldenEvalCase(
        id="NOTES-LESSON-02",
        suite="notes",
        workspace="notes",
        category="study_lesson",
        title="Ephemeral note & lesson",
        model="gpt-6-luna",
        arxiv_ids=["2006.11239"],
        prompt="Update lesson.",
        expected_facts=["updated"],
        human_qc_criteria="Clean delete.",
        note_fixture={
            "ephemeral_synthetic_note": True,
            "page_number": 1,
            "selected_text": "quote",
            "user_note": "flawed memo",
        },
        lesson_fixture={
            "ephemeral_lesson": True,
            "title": "[Eval Temp] Lesson",
            "format_type": "literature_matrix",
            "markdown_content": "| M |\n| - |",
        },
    )
    (
        _sel2,
        _notes2,
        lesson_id2,
        lesson2,
        _synth2,
        t_notes2,
        t_lessons2,
    ) = await prepare_notes_case_fixtures(mock_db, lookup, ephemeral_case)

    assert len(t_notes2) == 1
    assert len(t_lessons2) == 1
    assert lesson_id2 == t_lessons2[0]
    assert isinstance(lesson2, StudyLessonModel)

    await cleanup_notes_case_fixtures(mock_db, t_notes2, t_lessons2)
    assert len(executed_stmts) == 2


def test_verify_release_gate_without_local_receipt_enforces_remote_scores_counts_and_pagination(
    tmp_path: Path,
) -> None:
    from scripts.run_langfuse_release_gate import (
        EXPECTED_DATASET_ITEM_COUNTS,
        compute_ai_tree_hash,
    )

    from scripts.verify_ai_release_gate import verify_release_gate

    repo = tmp_path / "repo"
    (repo / "apps" / "api" / "src" / "api" / "services").mkdir(parents=True)
    (repo / "apps" / "api" / "src" / "api" / "services" / "s.py").write_text(
        "x = 1\n", encoding="utf-8"
    )
    (repo / "apps" / "api" / "evals" / "reports").mkdir(parents=True)
    # Deliberately NO local release_gate_receipt.json
    ai_hash = compute_ai_tree_hash(repo)

    def _scores_for(
        ds_name: str, overrides: dict[str, float] | None = None
    ) -> list[dict[str, Any]]:
        suite_key = ds_name.removeprefix("verischolar-").replace("-", "_")
        values: dict[str, float] = {
            f"{suite_key}_strict_pass_rate": 0.95,
            f"{suite_key}_langfuse_audit_rate": 0.96,
            "forbidden_claim_violations": 0.0,
            "release_gate_passed": 1.0,
            "overall_langfuse_audit_rate": 0.97,
        }
        if suite_key != "qc_faults":
            values[f"{suite_key}_avg_faithfulness"] = 0.96
            values[f"{suite_key}_avg_answer_relevance"] = 0.95
        if suite_key == "memory":
            values["memory_avg_memory_retention"] = 0.95
            for ws in ("reading", "notes", "graph", "writing"):
                values[f"memory_{ws}_avg_retention"] = 0.95
        if overrides:
            values.update(overrides)
        return [{"name": k, "value": v} for k, v in values.items()]

    def _run_remote(handler: Any) -> tuple[bool, list[str]]:
        with httpx.Client(transport=httpx.MockTransport(handler)) as mock_http:
            return verify_release_gate(
                repo_root=repo,
                require_langfuse_remote=True,
                http_client=mock_http,
                langfuse_host="https://langfuse.example",
                public_key="pk-test",
                secret_key="sk-test",
            )

    # 1. Remote run with < 90% strict_pass_rate and release_gate_passed=0.0 must FAIL
    def _handler_low_score(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if "/api/public/v2/datasets/" in path:
            ds_name = path.rsplit("/", 1)[-1]
            return httpx.Response(200, json={"id": f"id-{ds_name}", "name": ds_name})
        if "/api/public/experiments" in path:
            ds_name = request.url.params.get("datasetId", "").removeprefix("id-")
            overrides = (
                {"reading_strict_pass_rate": 0.85, "release_gate_passed": 0.0}
                if ds_name == "verischolar-reading"
                else None
            )
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": f"exp-{ds_name}",
                            "name": "rc-bad-full",
                            "datasetId": f"id-{ds_name}",
                            "itemCount": EXPECTED_DATASET_ITEM_COUNTS[ds_name],
                            "metadata": {
                                "ai_tree_hash": ai_hash,
                                "mode": "full",
                                "suite": "all",
                            },
                            "scores": _scores_for(ds_name, overrides),
                        }
                    ],
                    "meta": {"cursor": None},
                },
            )
        return httpx.Response(404)

    ok_low, errs_low = _run_remote(_handler_low_score)
    assert ok_low is False
    assert any("reading_strict_pass_rate" in e for e in errs_low)
    assert any("release_gate_passed" in e for e in errs_low)

    # 2. Unscored run (scores=[]) must FAIL
    def _handler_unscored(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if "/api/public/v2/datasets/" in path:
            ds_name = path.rsplit("/", 1)[-1]
            return httpx.Response(200, json={"id": f"id-{ds_name}", "name": ds_name})
        if "/api/public/experiments" in path:
            ds_name = request.url.params.get("datasetId", "").removeprefix("id-")
            scores = [] if ds_name == "verischolar-notes" else _scores_for(ds_name)
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": f"exp-{ds_name}",
                            "name": "rc-unscored-full",
                            "datasetId": f"id-{ds_name}",
                            "itemCount": EXPECTED_DATASET_ITEM_COUNTS[ds_name],
                            "metadata": {"ai_tree_hash": ai_hash, "mode": "full", "suite": "all"},
                            "scores": scores,
                        }
                    ],
                    "meta": {"cursor": None},
                },
            )
        return httpx.Response(404)

    ok_unscored, errs_unscored = _run_remote(_handler_unscored)
    assert ok_unscored is False
    assert any("no run-level scores" in e for e in errs_unscored)

    # 3. Partial dataset itemCount (5 < 7) must FAIL
    def _handler_partial_count(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if "/api/public/v2/datasets/" in path:
            ds_name = path.rsplit("/", 1)[-1]
            return httpx.Response(200, json={"id": f"id-{ds_name}", "name": ds_name})
        if "/api/public/experiments" in path:
            ds_name = request.url.params.get("datasetId", "").removeprefix("id-")
            item_count = (
                5 if ds_name == "verischolar-reading" else EXPECTED_DATASET_ITEM_COUNTS[ds_name]
            )
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": f"exp-{ds_name}",
                            "name": "rc-partial-full",
                            "datasetId": f"id-{ds_name}",
                            "itemCount": item_count,
                            "metadata": {"ai_tree_hash": ai_hash, "mode": "full", "suite": "all"},
                            "scores": _scores_for(ds_name),
                        }
                    ],
                    "meta": {"cursor": None},
                },
            )
        return httpx.Response(404)

    ok_partial, errs_partial = _run_remote(_handler_partial_count)
    assert ok_partial is False
    assert any("itemCount=5 < expected 7" in e for e in errs_partial)

    # 4. Cursor pagination across >1 page finds passing certified run on page 2 and PASSES
    def _handler_paginated_ok(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if "/api/public/v2/datasets/" in path:
            ds_name = path.rsplit("/", 1)[-1]
            return httpx.Response(200, json={"id": f"id-{ds_name}", "name": ds_name})
        if "/api/public/experiments" in path:
            ds_name = request.url.params.get("datasetId", "").removeprefix("id-")
            cursor = request.url.params.get("cursor")
            if cursor is None:
                return httpx.Response(
                    200,
                    json={
                        "data": [
                            {
                                "id": f"exp-smoke-{ds_name}",
                                "name": "rc-smoke-1",
                                "datasetId": f"id-{ds_name}",
                                "itemCount": 5,
                                "metadata": {"ai_tree_hash": ai_hash, "mode": "smoke"},
                                "scores": [],
                            }
                        ],
                        "meta": {"cursor": "page-2-token"},
                    },
                )
            if cursor == "page-2-token":
                return httpx.Response(
                    200,
                    json={
                        "data": [
                            {
                                "id": f"exp-full-{ds_name}",
                                "name": "rc-certified-full",
                                "datasetId": f"id-{ds_name}",
                                "itemCount": EXPECTED_DATASET_ITEM_COUNTS[ds_name],
                                "metadata": {
                                    "ai_tree_hash": ai_hash,
                                    "mode": "full",
                                    "suite": "all",
                                },
                                "scores": _scores_for(ds_name),
                            }
                        ],
                        "meta": {"cursor": None},
                    },
                )
        return httpx.Response(404)

    ok_page, errs_page = _run_remote(_handler_paginated_ok)
    assert ok_page is True, errs_page
    assert errs_page == []


def test_missing_or_crashed_checkpoints_are_synthesized_as_fail_in_denominator(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio

    from evals.dataset_loader import load_golden_suites
    from scripts.run_4ai_live_eval import (
        CaseEvalResult,
        LangfuseAuditResult,
        execute_single_eval_case,
    )
    from scripts.run_langfuse_release_gate import (
        assemble_ordered_results,
        run_langfuse_release_gate,
    )

    # 1. Direct unit check of assemble_ordered_results fail-closed synthesis
    pass_a = CaseEvalResult(
        case_id="QC-A",
        suite="qc_faults",
        workspace="reading",
        title="Case A",
        model="gpt-6-luna",
        status="PASS",
    )
    assembled = assemble_ordered_results(
        ["QC-A", "QC-MISSING"],
        {
            "QC-A": ("qc_faults", "reading", "Case A", "gpt-6-luna", None),
            "QC-MISSING": ("qc_faults", "notes", "Case Missing", "gpt-6-luna", None),
        },
        {"QC-A": pass_a},
    )
    assert len(assembled) == 2
    assert assembled[0].status == "PASS"
    assert assembled[1].case_id == "QC-MISSING"
    assert assembled[1].status == "FAIL"
    assert assembled[1].failure_reason

    # 2. run_langfuse_release_gate preserves 13/13 qc_faults denominator when 1 item is missing
    #    from remote dataset AND 1 item crashes inside task (swallowed by SDK gather)
    qc_cases = load_golden_suites("qc_faults").cases
    assert len(qc_cases) == 13
    crashed_case_id = qc_cases[1].id

    class _FakeDatasetItem:
        def __init__(self, item_id: str, ds_name: str, input_data: dict[str, object]) -> None:
            self.id = item_id
            self.dataset_name = ds_name
            self.dataset_id = f"ds-{ds_name}"
            self.input = input_data
            self.expected_output = {}
            self.metadata = {}

    class _FakeLangfuse:
        def __init__(self) -> None:
            self.created_scores: list[dict[str, Any]] = []
            # Omit qc_cases[0] to simulate incomplete remote dataset under --skip-sync
            self._qc_items = [
                _FakeDatasetItem(c.id, "verischolar-qc-faults", {"case_id": c.id})
                for c in qc_cases[1:]
            ]

        def get_dataset(self, name: str, **kwargs: object) -> SimpleNamespace:
            return SimpleNamespace(id=f"ds-{name}", name=name, items=list(self._qc_items))

        def run_experiment(
            self,
            *,
            name: str,
            run_name: str | None = None,
            data: list[Any],
            task: Any,
            evaluators: list[Any] | None = None,
            run_evaluators: list[Any] | None = None,
            **kwargs: object,
        ) -> SimpleNamespace:
            async def _exec() -> list[SimpleNamespace]:
                out: list[SimpleNamespace] = []
                for it in data:
                    try:
                        res = await task(item=it)
                        out.append(
                            SimpleNamespace(
                                item=it,
                                output=res,
                                evaluations=[],
                                trace_id="t-1",
                                experiment_id="exp-qc-1",
                            )
                        )
                    except Exception:
                        # Mimic Langfuse SDK gather(..., return_exceptions=True) swallowing errors
                        continue
                for reval in run_evaluators or []:
                    rv = reval(item_results=out)
                    if asyncio.iscoroutine(rv):
                        await rv
                return out

            return SimpleNamespace(
                name=name,
                run_name=run_name,
                item_results=asyncio.run(_exec()),
                run_evaluations=[],
                experiment_id="exp-qc-1",
            )

        def create_score(self, **kwargs: object) -> None:
            self.created_scores.append(dict(kwargs))

        def flush(self) -> None:
            return None

    fake_lf = _FakeLangfuse()
    fake_tracing = MagicMock()
    fake_tracing.client = fake_lf
    fake_tracing.flush = MagicMock()

    async def _exec_with_crash(
        case: Any, **kwargs: object
    ) -> tuple[CaseEvalResult, dict[str, Any] | None]:
        if case.id == crashed_case_id:
            raise RuntimeError("unhandled runner crash")
        return (
            CaseEvalResult(
                case_id=case.id,
                suite="qc_faults",
                workspace=case.workspace,
                title=case.title,
                model=case.model,
                status="PASS",
                langfuse_audit=LangfuseAuditResult(
                    trace_id=f"t-{case.id}",
                    session_id=f"s-{case.id}",
                    passed=True,
                    qc_verdict=case.expected_qc_verdict,
                ),
            ),
            None,
        )

    monkeypatch.setattr(
        "scripts.run_langfuse_release_gate.get_ai_tracing_service", lambda: fake_tracing
    )
    monkeypatch.setattr(
        "scripts.run_langfuse_release_gate.create_async_openai_client",
        lambda **kw: MagicMock(close=AsyncMock()),
    )
    monkeypatch.setattr(
        "scripts.run_langfuse_release_gate.load_live_corpus_lookup",
        AsyncMock(return_value=MagicMock()),
    )
    monkeypatch.setattr(
        "scripts.run_langfuse_release_gate.execute_single_eval_case", _exec_with_crash
    )

    outcome = run_langfuse_release_gate(
        mode="full",
        suite="qc_faults",
        reports_dir=tmp_path / "reports",
        verify_langfuse=False,
        sync_datasets=False,
    )
    assert outcome.report.total_checkpoints == 13
    assert outcome.suite_metrics["suites"]["qc_faults"]["total"] == 13
    assert outcome.report.failed_count == 2
    assert outcome.gate_passed is False
    by_id = {r.case_id: r for r in outcome.report.results}
    assert by_id[qc_cases[0].id].status == "FAIL"
    assert by_id[crashed_case_id].status == "FAIL"

    # 3. Real execute_single_eval_case catches AsyncSessionLocal() DB errors cleanly
    reading_case = load_golden_suites("reading").cases[0]

    def _broken_session_factory() -> Any:
        raise RuntimeError("db connection lost")

    monkeypatch.setattr("scripts.run_4ai_live_eval.AsyncSessionLocal", _broken_session_factory)
    fail_res, audit_kw = asyncio.run(
        execute_single_eval_case(
            reading_case,
            lookup=MagicMock(),
            ai_tracing=MagicMock(),
            judge_client=MagicMock(),
            model_override=None,
            save_review_artifacts=False,
        )
    )
    assert fail_res.status == "FAIL"
    assert "db connection lost" in (fail_res.failure_reason or "")
    assert audit_kw is None


def test_partial_suite_full_mode_writes_suite_artifact_without_clobbering_receipt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio

    from scripts.run_4ai_live_eval import CaseEvalResult, LangfuseAuditResult, LLMJudgeResult
    from scripts.run_langfuse_release_gate import run_langfuse_release_gate

    reports_dir = tmp_path / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    receipt_sentinel = {"sentinel": "certified-all-suites", "gate_passed": True}
    latest_json_sentinel = '{"sentinel": "keep-latest-json"}'
    latest_md_sentinel = "# Keep Latest Full Eval\n"
    (reports_dir / "release_gate_receipt.json").write_text(
        json.dumps(receipt_sentinel), encoding="utf-8"
    )
    (reports_dir / "latest_4ai_eval.json").write_text(latest_json_sentinel, encoding="utf-8")
    (reports_dir / "latest_4ai_eval.md").write_text(latest_md_sentinel, encoding="utf-8")

    class _FakeDatasetItem:
        def __init__(self, item_id: str, ds_name: str, input_data: dict[str, object]) -> None:
            self.id = item_id
            self.dataset_name = ds_name
            self.dataset_id = f"ds-{ds_name}"
            self.input = input_data
            self.expected_output = {}
            self.metadata = {}

    class _FakeLangfuse:
        def __init__(self) -> None:
            self.datasets: dict[str, list[_FakeDatasetItem]] = {}
            self.created_scores: list[dict[str, Any]] = []

        def create_dataset(self, *, name: str, **kwargs: object) -> SimpleNamespace:
            self.datasets.setdefault(name, [])
            return SimpleNamespace(id=f"ds-{name}", name=name)

        def create_dataset_item(
            self,
            *,
            dataset_name: str,
            id: str,
            input: object = None,
            status: str | None = None,
            **kwargs: object,
        ) -> SimpleNamespace:
            if status != "ARCHIVED":
                self.datasets.setdefault(dataset_name, []).append(
                    _FakeDatasetItem(id, dataset_name, dict(input or {}))
                )
            return SimpleNamespace(id=id, dataset_name=dataset_name)

        def get_dataset(self, name: str, **kwargs: object) -> SimpleNamespace:
            return SimpleNamespace(
                id=f"ds-{name}", name=name, items=list(self.datasets.get(name, []))
            )

        def run_experiment(
            self,
            *,
            name: str,
            run_name: str | None = None,
            data: list[Any],
            task: Any,
            run_evaluators: list[Any] | None = None,
            **kwargs: object,
        ) -> SimpleNamespace:
            async def _exec() -> list[SimpleNamespace]:
                out = [
                    SimpleNamespace(
                        item=it,
                        output=await task(item=it),
                        evaluations=[],
                        trace_id=f"tr-{it.id}",
                        experiment_id="exp-reading-partial",
                    )
                    for it in data
                ]
                for reval in run_evaluators or []:
                    rv = reval(item_results=out)
                    if asyncio.iscoroutine(rv):
                        await rv
                return out

            return SimpleNamespace(
                name=name,
                run_name=run_name,
                item_results=asyncio.run(_exec()),
                run_evaluations=[],
                experiment_id="exp-reading-partial",
            )

        def create_score(self, **kwargs: object) -> None:
            self.created_scores.append(dict(kwargs))

        def flush(self) -> None:
            return None

    fake_lf = _FakeLangfuse()
    fake_tracing = MagicMock()
    fake_tracing.client = fake_lf
    fake_tracing.flush = MagicMock()

    async def _fake_exec_reading(
        case: Any, **kwargs: object
    ) -> tuple[CaseEvalResult, dict[str, Any] | None]:
        return (
            CaseEvalResult(
                case_id=case.id,
                suite=case.suite,
                workspace=case.workspace,
                title=case.title,
                model=case.model,
                status="PASS",
                judge=LLMJudgeResult(
                    faithfulness=1.0,
                    answer_relevance=1.0,
                    memory_retention=None,
                    verdict="PASS",
                    rationale="Reading OK.",
                ),
                langfuse_audit=LangfuseAuditResult(
                    trace_id=f"tr-{case.id}",
                    session_id=f"sess-{case.id}",
                    passed=True,
                    qc_verdict="PASS",
                ),
            ),
            None,
        )

    monkeypatch.setattr(
        "scripts.run_langfuse_release_gate.get_ai_tracing_service", lambda: fake_tracing
    )
    monkeypatch.setattr(
        "scripts.run_langfuse_release_gate.create_async_openai_client",
        lambda **kw: MagicMock(close=AsyncMock()),
    )
    monkeypatch.setattr(
        "scripts.run_langfuse_release_gate.load_live_corpus_lookup",
        AsyncMock(return_value=MagicMock()),
    )
    monkeypatch.setattr(
        "scripts.run_langfuse_release_gate.execute_single_eval_case", _fake_exec_reading
    )

    outcome = run_langfuse_release_gate(
        mode="full",
        suite="reading",
        reports_dir=reports_dir,
        verify_langfuse=False,
        sync_datasets=True,
    )

    assert outcome.gate_passed is True
    assert outcome.receipt_path is None
    assert (reports_dir / "suite_reading_4ai_eval.json").is_file()
    assert (reports_dir / "suite_reading_4ai_eval.md").is_file()
    # Must NOT overwrite certified full artifacts or receipt
    assert json.loads((reports_dir / "release_gate_receipt.json").read_text()) == receipt_sentinel
    assert (reports_dir / "latest_4ai_eval.json").read_text() == latest_json_sentinel
    assert (reports_dir / "latest_4ai_eval.md").read_text() == latest_md_sentinel
    # Authoritative post-audit reading scores were posted without full-release certification flags
    posted = {s["name"]: s["value"] for s in fake_lf.created_scores}
    assert posted["reading_strict_pass_rate"] == 1.0
    assert posted["reading_langfuse_audit_rate"] == 1.0
    assert posted["reading_avg_faithfulness"] == 1.0
    assert posted["reading_avg_answer_relevance"] == 1.0
    assert posted["forbidden_claim_violations"] == 0.0
    assert "overall_langfuse_audit_rate" not in posted
    assert "release_gate_passed" not in posted


def test_case_id_filter_runs_only_selected_cases_and_isolates_artifacts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio

    from scripts.run_4ai_live_eval import CaseEvalResult, LangfuseAuditResult, LLMJudgeResult
    from scripts.run_langfuse_release_gate import run_langfuse_release_gate

    reports_dir = tmp_path / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    receipt_sentinel = {"sentinel": "keep-receipt", "gate_passed": True}
    latest_json_sentinel = '{"sentinel": "keep-latest"}'
    smoke_json_sentinel = '{"sentinel": "keep-smoke"}'
    (reports_dir / "release_gate_receipt.json").write_text(
        json.dumps(receipt_sentinel), encoding="utf-8"
    )
    (reports_dir / "latest_4ai_eval.json").write_text(latest_json_sentinel, encoding="utf-8")
    (reports_dir / "smoke_4ai_eval.json").write_text(smoke_json_sentinel, encoding="utf-8")

    class _FakeDatasetItem:
        def __init__(self, item_id: str, ds_name: str, input_data: dict[str, object]) -> None:
            self.id = item_id
            self.dataset_name = ds_name
            self.input = input_data
            self.expected_output = {}
            self.metadata = {}

    class _FakeLangfuse:
        def __init__(self) -> None:
            self.datasets: dict[str, list[_FakeDatasetItem]] = {}
            self.created_scores: list[dict[str, Any]] = []

        def create_dataset(self, *, name: str, **kwargs: object) -> SimpleNamespace:
            self.datasets.setdefault(name, [])
            return SimpleNamespace(id=f"ds-{name}", name=name)

        def create_dataset_item(
            self,
            *,
            dataset_name: str,
            id: str,
            input: object = None,
            status: str | None = None,
            **kwargs: object,
        ) -> SimpleNamespace:
            if status != "ARCHIVED":
                self.datasets.setdefault(dataset_name, []).append(
                    _FakeDatasetItem(id, dataset_name, dict(input or {}))
                )
            return SimpleNamespace(id=id, dataset_name=dataset_name)

        def get_dataset(self, name: str, **kwargs: object) -> SimpleNamespace:
            return SimpleNamespace(
                id=f"ds-{name}", name=name, items=list(self.datasets.get(name, []))
            )

        def run_experiment(
            self,
            *,
            name: str,
            run_name: str | None = None,
            data: list[Any],
            task: Any,
            run_evaluators: list[Any] | None = None,
            **kwargs: object,
        ) -> SimpleNamespace:
            async def _exec() -> list[SimpleNamespace]:
                out = [
                    SimpleNamespace(
                        item=it,
                        output=await task(item=it),
                        evaluations=[],
                        trace_id=f"tr-{it.id}",
                        experiment_id=f"exp-{name}",
                    )
                    for it in data
                ]
                for reval in run_evaluators or []:
                    rv = reval(item_results=out)
                    if asyncio.iscoroutine(rv):
                        await rv
                return out

            return SimpleNamespace(
                name=name,
                run_name=run_name,
                item_results=asyncio.run(_exec()),
                run_evaluations=[],
                experiment_id=f"exp-{name}",
            )

        def create_score(self, **kwargs: object) -> None:
            self.created_scores.append(dict(kwargs))

        def flush(self) -> None:
            return None

    fake_lf = _FakeLangfuse()
    fake_tracing = MagicMock()
    fake_tracing.client = fake_lf
    fake_tracing.flush = MagicMock()
    executed_ids: list[str] = []

    async def _fake_exec_single(
        case: Any, **kwargs: object
    ) -> tuple[CaseEvalResult, dict[str, Any] | None]:
        executed_ids.append(case.id)
        return (
            CaseEvalResult(
                case_id=case.id,
                suite=case.suite,
                workspace=case.workspace,
                title=case.title,
                model=case.model,
                status="PASS",
                judge=LLMJudgeResult(
                    faithfulness=1.0,
                    answer_relevance=1.0,
                    memory_retention=None,
                    verdict="PASS",
                    rationale="OK.",
                ),
                langfuse_audit=LangfuseAuditResult(
                    trace_id=f"tr-{case.id}",
                    session_id=f"sess-{case.id}",
                    passed=True,
                    qc_verdict="PASS",
                ),
            ),
            None,
        )

    monkeypatch.setattr(
        "scripts.run_langfuse_release_gate.get_ai_tracing_service", lambda: fake_tracing
    )
    monkeypatch.setattr(
        "scripts.run_langfuse_release_gate.create_async_openai_client",
        lambda **kw: MagicMock(close=AsyncMock()),
    )
    monkeypatch.setattr(
        "scripts.run_langfuse_release_gate.load_live_corpus_lookup",
        AsyncMock(return_value=MagicMock()),
    )
    monkeypatch.setattr(
        "scripts.run_langfuse_release_gate.execute_single_eval_case", _fake_exec_single
    )

    outcome = run_langfuse_release_gate(
        mode="full",
        suite="reading",
        case_ids={"READ-5P-01", "READ-3P-01"},
        reports_dir=reports_dir,
        verify_langfuse=False,
        sync_datasets=True,
    )

    assert set(executed_ids) == {"READ-3P-01", "READ-5P-01"}
    assert outcome.report.total_checkpoints == 2
    assert outcome.gate_passed is True
    assert outcome.receipt_path is None
    assert (reports_dir / "case_filter_4ai_eval.json").is_file()
    assert (reports_dir / "case_filter_4ai_eval.md").is_file()
    assert not (reports_dir / "suite_reading_4ai_eval.json").exists()
    assert json.loads((reports_dir / "release_gate_receipt.json").read_text()) == receipt_sentinel
    assert (reports_dir / "latest_4ai_eval.json").read_text() == latest_json_sentinel
    assert (reports_dir / "smoke_4ai_eval.json").read_text() == smoke_json_sentinel
    assert fake_lf.created_scores == []
