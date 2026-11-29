#!/usr/bin/env python3
"""Pre-Production AI Release Gate Verifier.

Validates:
1. Local `release_gate_receipt.json` integrity digest and >=90% thresholds across all 6 suites.
2. Freshness against current `ai_tree_hash` (any uncommitted AI change invalidates stale receipts).
3. Remote Langfuse Cloud experiment runs across all 6 `verischolar-*` datasets when configured.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
APPS_API_DIR = REPO_ROOT / "apps" / "api"
API_SRC = APPS_API_DIR / "src"
CORE_SRC = REPO_ROOT / "packages" / "core" / "src"
for _path_entry in (REPO_ROOT, APPS_API_DIR, API_SRC, CORE_SRC):
    if str(_path_entry) not in sys.path:
        sys.path.insert(0, str(_path_entry))

from api.core.config import settings  # noqa: E402
from evals.langfuse_dataset_sync import LANGFUSE_DATASET_NAMES  # noqa: E402
from scripts.run_langfuse_release_gate import (  # noqa: E402
    EXPECTED_DATASET_ITEM_COUNTS,
    FUNCTIONAL_SUITES,
    MEMORY_WORKSPACES,
    REQUIRED_SUITES,
    THRESHOLD_ANSWER_RELEVANCE,
    THRESHOLD_FAITHFULNESS,
    THRESHOLD_LANGFUSE_AUDIT_OVERALL,
    THRESHOLD_LANGFUSE_AUDIT_SUITE,
    THRESHOLD_MEMORY_RETENTION,
    THRESHOLD_STRICT_PASS,
    compute_ai_tree_hash,
    compute_receipt_digest,
)


def _validate_receipt_metrics(suite_metrics: Any) -> list[str]:
    """Validate serialized suite_metrics in release_gate_receipt.json against >=90% bars."""
    errors: list[str] = []
    if not isinstance(suite_metrics, dict):
        return ["Receipt missing 'suite_metrics' dictionary."]

    suites = suite_metrics.get("suites")
    if not isinstance(suites, dict):
        return ["Receipt missing 'suite_metrics.suites' dictionary."]

    for suite in REQUIRED_SUITES:
        s_data = suites.get(suite)
        if not isinstance(s_data, dict) or int(s_data.get("total") or 0) <= 0:
            errors.append(f"Receipt suite '{suite}' has 0 checkpoints.")
            continue
        strict = float(s_data.get("strict_pass_rate") or 0.0)
        if strict < THRESHOLD_STRICT_PASS:
            errors.append(
                f"Receipt suite '{suite}' strict_pass_rate={strict:.4f} < {THRESHOLD_STRICT_PASS:.2f}"
            )
        audit_rate = float(s_data.get("langfuse_audit_rate") or 0.0)
        if audit_rate < THRESHOLD_LANGFUSE_AUDIT_SUITE:
            errors.append(
                f"Receipt suite '{suite}' langfuse_audit_rate={audit_rate:.4f} "
                f"< {THRESHOLD_LANGFUSE_AUDIT_SUITE:.2f}"
            )
        if suite in FUNCTIONAL_SUITES:
            avg_f = s_data.get("avg_faithfulness")
            if avg_f is None or float(avg_f) < THRESHOLD_FAITHFULNESS:
                errors.append(
                    f"Receipt suite '{suite}' avg_faithfulness={avg_f} < {THRESHOLD_FAITHFULNESS:.2f}"
                )
            avg_r = s_data.get("avg_answer_relevance")
            if avg_r is None or float(avg_r) < THRESHOLD_ANSWER_RELEVANCE:
                errors.append(
                    f"Receipt suite '{suite}' avg_answer_relevance={avg_r} "
                    f"< {THRESHOLD_ANSWER_RELEVANCE:.2f}"
                )

    mem_workspaces = suite_metrics.get("memory_workspaces")
    if not isinstance(mem_workspaces, dict):
        errors.append("Receipt missing 'suite_metrics.memory_workspaces'.")
    else:
        for ws in MEMORY_WORKSPACES:
            ws_data = mem_workspaces.get(ws)
            if not isinstance(ws_data, dict) or int(ws_data.get("total") or 0) <= 0:
                errors.append(f"Receipt memory workspace '{ws}' has 0 checkpoints.")
                continue
            avg_m = ws_data.get("avg_memory_retention")
            if avg_m is None or float(avg_m) < THRESHOLD_MEMORY_RETENTION:
                errors.append(
                    f"Receipt memory workspace '{ws}' avg_memory_retention={avg_m} "
                    f"< {THRESHOLD_MEMORY_RETENTION:.2f}"
                )

    overall = suite_metrics.get("overall")
    if not isinstance(overall, dict):
        errors.append("Receipt missing 'suite_metrics.overall'.")
    else:
        if (
            overall.get("avg_faithfulness") is None
            or float(overall["avg_faithfulness"]) < THRESHOLD_FAITHFULNESS
        ):
            errors.append(
                f"Receipt overall avg_faithfulness={overall.get('avg_faithfulness')} "
                f"< {THRESHOLD_FAITHFULNESS:.2f}"
            )
        if (
            overall.get("avg_answer_relevance") is None
            or float(overall["avg_answer_relevance"]) < THRESHOLD_ANSWER_RELEVANCE
        ):
            errors.append(
                f"Receipt overall avg_answer_relevance={overall.get('avg_answer_relevance')} "
                f"< {THRESHOLD_ANSWER_RELEVANCE:.2f}"
            )
        if (
            overall.get("avg_memory_retention") is None
            or float(overall["avg_memory_retention"]) < THRESHOLD_MEMORY_RETENTION
        ):
            errors.append(
                f"Receipt overall avg_memory_retention={overall.get('avg_memory_retention')} "
                f"< {THRESHOLD_MEMORY_RETENTION:.2f}"
            )
        if float(overall.get("langfuse_audit_rate") or 0.0) < THRESHOLD_LANGFUSE_AUDIT_OVERALL:
            errors.append(
                f"Receipt overall langfuse_audit_rate={overall.get('langfuse_audit_rate')} "
                f"< {THRESHOLD_LANGFUSE_AUDIT_OVERALL:.2f}"
            )
        if int(overall.get("forbidden_claim_violations") or 0) > 0:
            errors.append(
                "Receipt overall forbidden_claim_violations="
                f"{overall.get('forbidden_claim_violations')} (must be 0)"
            )

    return errors


def _resolve_langfuse_credentials(
    *,
    langfuse_host: str | None,
    public_key: str | None,
    secret_key: str | None,
) -> tuple[str, str, str]:
    host = (
        langfuse_host
        if langfuse_host is not None
        else (os.environ.get("LANGFUSE_HOST") or str(getattr(settings, "LANGFUSE_HOST", "") or ""))
    ).rstrip("/")
    pk = (
        public_key
        if public_key is not None
        else (
            os.environ.get("LANGFUSE_PUBLIC_KEY")
            or str(getattr(settings, "LANGFUSE_PUBLIC_KEY", "") or "")
        )
    )
    sk_default = (
        settings.LANGFUSE_SECRET_KEY.get_secret_value()
        if getattr(settings, "LANGFUSE_SECRET_KEY", None)
        else ""
    )
    sk = (
        secret_key
        if secret_key is not None
        else (os.environ.get("LANGFUSE_SECRET_KEY") or sk_default)
    )
    return host, pk, sk


def _coerce_score_float(raw_val: Any) -> float | None:
    if isinstance(raw_val, bool):
        return 1.0 if raw_val else 0.0
    if isinstance(raw_val, (int, float)):
        return float(raw_val)
    return None


def _validate_remote_experiment_run(
    run: dict[str, Any],
    *,
    suite_key: str,
    dataset_name: str,
    expected_item_count: int,
) -> tuple[list[str], float | None]:
    """Validate remote Langfuse experiment itemCount, metadata, and >=90% gate scores."""
    errs: list[str] = []
    run_label = str(run.get("name") or run.get("id") or "<unknown>")

    raw_count = run.get("itemCount")
    if raw_count is None:
        raw_count = run.get("item_count")
    if raw_count is None or int(raw_count) < expected_item_count:
        errs.append(
            f"Langfuse experiment '{dataset_name}' ({run_label}) itemCount={raw_count} "
            f"< expected {expected_item_count}."
        )

    raw_scores = run.get("scores")
    if not isinstance(raw_scores, list) or not raw_scores:
        errs.append(
            f"Langfuse experiment '{dataset_name}' ({run_label}) has no run-level scores "
            "(unscored runs cannot certify deployment)."
        )
        return errs, None

    score_map: dict[str, float] = {}
    for entry in raw_scores:
        if not isinstance(entry, dict):
            continue
        s_name = str(entry.get("name") or "").strip()
        s_val = _coerce_score_float(entry.get("value"))
        if s_name and s_val is not None:
            score_map[s_name] = s_val

    def _require_min(score_name: str, threshold: float) -> float | None:
        val = score_map.get(score_name)
        if val is None:
            errs.append(
                f"Langfuse experiment '{dataset_name}' ({run_label}) missing score '{score_name}'."
            )
            return None
        if val < threshold:
            errs.append(
                f"Langfuse experiment '{dataset_name}' ({run_label}) {score_name}={val:.4f} "
                f"< {threshold:.2f}."
            )
        return val

    _require_min(f"{suite_key}_strict_pass_rate", THRESHOLD_STRICT_PASS)
    suite_audit_rate = _require_min(
        f"{suite_key}_langfuse_audit_rate", THRESHOLD_LANGFUSE_AUDIT_SUITE
    )

    forbidden_val = score_map.get("forbidden_claim_violations")
    if forbidden_val is None:
        errs.append(
            f"Langfuse experiment '{dataset_name}' ({run_label}) missing score "
            "'forbidden_claim_violations'."
        )
    elif forbidden_val > 0.0:
        errs.append(
            f"Langfuse experiment '{dataset_name}' ({run_label}) "
            f"forbidden_claim_violations={forbidden_val} (must be 0)."
        )

    gate_flag = score_map.get("release_gate_passed")
    if gate_flag is None:
        errs.append(
            f"Langfuse experiment '{dataset_name}' ({run_label}) missing score "
            "'release_gate_passed'."
        )
    elif gate_flag < 1.0:
        errs.append(
            f"Langfuse experiment '{dataset_name}' ({run_label}) "
            f"release_gate_passed={gate_flag} (must be 1.0)."
        )

    if "overall_langfuse_audit_rate" in score_map:
        _require_min("overall_langfuse_audit_rate", THRESHOLD_LANGFUSE_AUDIT_OVERALL)

    if suite_key in FUNCTIONAL_SUITES:
        _require_min(f"{suite_key}_avg_faithfulness", THRESHOLD_FAITHFULNESS)
        _require_min(f"{suite_key}_avg_answer_relevance", THRESHOLD_ANSWER_RELEVANCE)

    if suite_key == "memory":
        _require_min("memory_avg_memory_retention", THRESHOLD_MEMORY_RETENTION)
        for ws in MEMORY_WORKSPACES:
            _require_min(f"memory_{ws}_avg_retention", THRESHOLD_MEMORY_RETENTION)

    return errs, suite_audit_rate


def _fetch_paginated_experiments(
    client: httpx.Client,
    *,
    host: str,
    pk: str,
    sk: str,
    dataset_name: str,
    dataset_id: str,
    from_start: str,
    expected_run_name: str | None,
) -> tuple[list[dict[str, Any]], str | None]:
    """Fetch all experiment runs for a dataset across Langfuse cursor-paginated pages."""
    params: dict[str, Any] = {
        "fromStartTime": from_start,
        "fields": "core,metadata,scores",
        "limit": 50,
    }
    if dataset_id:
        params["datasetId"] = dataset_id
    if expected_run_name:
        params["name"] = expected_run_name

    runs: list[dict[str, Any]] = []
    cursor: str | None = None
    seen_cursors: set[str] = set()

    while True:
        page_params = dict(params)
        if cursor:
            page_params["cursor"] = cursor
        exp_resp = client.get(
            f"{host}/api/public/experiments",
            auth=(pk, sk),
            params=page_params,
        )
        if exp_resp.status_code in {404, 405} and not runs:
            exp_resp = client.get(
                f"{host}/api/public/datasets/{dataset_name}/runs",
                auth=(pk, sk),
            )
            if exp_resp.status_code != 200:
                return (
                    [],
                    f"Langfuse experiment runs lookup for '{dataset_name}' failed: "
                    f"HTTP {exp_resp.status_code}",
                )
            legacy_payload = exp_resp.json()
            legacy_runs = (
                legacy_payload.get("data") if isinstance(legacy_payload, dict) else legacy_payload
            )
            if isinstance(legacy_runs, list):
                runs.extend(r for r in legacy_runs if isinstance(r, dict))
            return runs, None

        if exp_resp.status_code != 200:
            return (
                [],
                f"Langfuse experiment runs lookup for '{dataset_name}' failed: "
                f"HTTP {exp_resp.status_code}",
            )

        runs_payload = exp_resp.json()
        page_runs = runs_payload.get("data") if isinstance(runs_payload, dict) else runs_payload
        if isinstance(page_runs, list):
            runs.extend(r for r in page_runs if isinstance(r, dict))

        meta = runs_payload.get("meta") if isinstance(runs_payload, dict) else None
        next_cursor = (
            (meta.get("cursor") or meta.get("nextCursor")) if isinstance(meta, dict) else None
        )
        if not next_cursor:
            break
        cursor_str = str(next_cursor)
        if cursor_str in seen_cursors:
            break
        seen_cursors.add(cursor_str)
        cursor = cursor_str

    return runs, None


def _verify_langfuse_remote_runs(
    *,
    host: str,
    pk: str,
    sk: str,
    current_ai_hash: str,
    expected_run_name: str | None,
    http_client: httpx.Client | None,
) -> list[str]:
    errors: list[str] = []
    own_client = http_client is None
    client = http_client or httpx.Client(timeout=20.0)
    from_start = (datetime.now(UTC) - timedelta(days=90)).isoformat()
    audit_weighted_pairs: list[tuple[float, int]] = []

    try:
        for suite_key, dataset_name in LANGFUSE_DATASET_NAMES.items():
            ds_resp = client.get(
                f"{host}/api/public/v2/datasets/{dataset_name}",
                auth=(pk, sk),
            )
            if ds_resp.status_code in {404, 405}:
                ds_resp = client.get(
                    f"{host}/api/public/datasets/{dataset_name}",
                    auth=(pk, sk),
                )
            if ds_resp.status_code != 200:
                errors.append(
                    f"Langfuse dataset '{dataset_name}' lookup failed: HTTP {ds_resp.status_code}"
                )
                continue

            ds_payload = ds_resp.json()
            dataset_id = str(ds_payload.get("id") or "")

            runs, fetch_err = _fetch_paginated_experiments(
                client,
                host=host,
                pk=pk,
                sk=sk,
                dataset_name=dataset_name,
                dataset_id=dataset_id,
                from_start=from_start,
                expected_run_name=expected_run_name,
            )
            if fetch_err:
                errors.append(fetch_err)
                continue

            candidates: list[dict[str, Any]] = []
            for run in runs:
                run_name = str(run.get("name") or "")
                run_meta = run.get("metadata") if isinstance(run.get("metadata"), dict) else {}
                run_hash = run_meta.get("ai_tree_hash")
                run_mode = run_meta.get("mode")
                run_suite = run_meta.get("suite")
                if run_mode not in (None, "full"):
                    continue
                if run_suite not in (None, "all"):
                    continue
                if expected_run_name:
                    if run_name == expected_run_name and (
                        run_hash is None or run_hash == current_ai_hash
                    ):
                        candidates.append(run)
                elif run_hash == current_ai_hash:
                    candidates.append(run)

            if not candidates:
                qualifier = (
                    f"run_name={expected_run_name!r}"
                    if expected_run_name
                    else f"ai_tree_hash={current_ai_hash[:12]}"
                )
                errors.append(
                    f"Langfuse dataset '{dataset_name}' missing certified full experiment run "
                    f"matching {qualifier}."
                )
                continue

            expected_count = EXPECTED_DATASET_ITEM_COUNTS[dataset_name]
            passing_audit: float | None = None
            first_candidate_errors: list[str] | None = None
            passed_candidate = False

            for candidate in candidates:
                cand_errs, cand_audit = _validate_remote_experiment_run(
                    candidate,
                    suite_key=suite_key,
                    dataset_name=dataset_name,
                    expected_item_count=expected_count,
                )
                if not cand_errs:
                    passed_candidate = True
                    passing_audit = cand_audit
                    break
                if first_candidate_errors is None:
                    first_candidate_errors = cand_errs

            if not passed_candidate:
                errors.extend(first_candidate_errors or [])
            elif passing_audit is not None:
                audit_weighted_pairs.append((passing_audit, expected_count))

        if len(audit_weighted_pairs) == len(LANGFUSE_DATASET_NAMES):
            total_items = sum(cnt for _, cnt in audit_weighted_pairs)
            if total_items > 0:
                weighted_audit = sum(rate * cnt for rate, cnt in audit_weighted_pairs) / total_items
                if weighted_audit < THRESHOLD_LANGFUSE_AUDIT_OVERALL:
                    errors.append(
                        f"Langfuse weighted overall langfuse_audit_rate={weighted_audit:.4f} "
                        f"< {THRESHOLD_LANGFUSE_AUDIT_OVERALL:.2f}."
                    )
    except Exception as exc:
        errors.append(f"Langfuse remote verification error: {type(exc).__name__}: {exc}")
    finally:
        if own_client:
            client.close()

    return errors


def verify_release_gate(
    repo_root: Path | None = None,
    require_langfuse_remote: bool = True,
    *,
    http_client: httpx.Client | None = None,
    langfuse_host: str | None = None,
    public_key: str | None = None,
    secret_key: str | None = None,
) -> tuple[bool, list[str]]:
    """Verify release gate receipt, AI tree hash freshness, and optional Langfuse Cloud runs."""
    root = (repo_root or REPO_ROOT).resolve()
    current_ai_hash = compute_ai_tree_hash(root)
    receipt_path = root / "apps" / "api" / "evals" / "reports" / "release_gate_receipt.json"

    host, pk, sk = _resolve_langfuse_credentials(
        langfuse_host=langfuse_host,
        public_key=public_key,
        secret_key=secret_key,
    )
    has_langfuse_creds = bool(host and pk and sk)

    errors: list[str] = []
    expected_run_name: str | None = None

    if receipt_path.is_file():
        try:
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        except Exception as exc:
            return False, [f"Failed to parse {receipt_path}: {exc}"]

        if not isinstance(receipt, dict):
            return False, [f"Invalid receipt object in {receipt_path}."]

        if receipt.get("mode") != "full":
            errors.append(f"Receipt mode must be 'full', got {receipt.get('mode')!r}.")
        if receipt.get("gate_passed") is not True:
            errors.append(f"Receipt gate_passed is {receipt.get('gate_passed')!r} (must be True).")
            for f_msg in receipt.get("failures") or []:
                errors.append(f"  - {f_msg}")
        if receipt.get("ai_tree_hash") != current_ai_hash:
            errors.append(
                "AI source tree changed since last certification "
                f"(receipt ai_tree_hash={str(receipt.get('ai_tree_hash'))[:12]} != "
                f"current={current_ai_hash[:12]})."
            )
        expected_digest = compute_receipt_digest(receipt)
        if receipt.get("integrity_digest") != expected_digest:
            errors.append("Receipt integrity_digest mismatch (receipt tampered or corrupted).")

        errors.extend(_validate_receipt_metrics(receipt.get("suite_metrics")))
        expected_run_name = str(receipt.get("run_name") or "").strip() or None
    else:
        if not (require_langfuse_remote and has_langfuse_creds):
            errors.append(
                f"Missing {receipt_path}. Run: "
                "uv run python apps/api/scripts/run_langfuse_release_gate.py "
                "--mode full --verify-langfuse"
            )
            return False, errors

    if require_langfuse_remote and has_langfuse_creds:
        errors.extend(
            _verify_langfuse_remote_runs(
                host=host,
                pk=pk,
                sk=sk,
                current_ai_hash=current_ai_hash,
                expected_run_name=expected_run_name,
                http_client=http_client,
            )
        )

    return len(errors) == 0, errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify >=90% AI Release Gate certification before production rollout."
    )
    parser.add_argument(
        "--skip-remote",
        action="store_true",
        help="Verify local receipt and AI tree hash without querying Langfuse Cloud.",
    )
    args = parser.parse_args(argv)

    ok, errors = verify_release_gate(
        repo_root=REPO_ROOT,
        require_langfuse_remote=not args.skip_remote,
    )
    if ok:
        print("✅ AI Release Gate PASSED (>=90% across all 6 suites + certified ai_tree_hash).")
        return 0

    print("❌ AI Release Gate BLOCKED:", file=sys.stderr)
    for err in errors:
        print(f"   {err}", file=sys.stderr)
    print(
        "\nRun certification:\n"
        "  uv run python apps/api/scripts/run_langfuse_release_gate.py "
        "--mode full --verify-langfuse --save-review-artifacts",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
