"""Tests for Antigravity Anti-Amnesia & Auto-Learn Lifecycle Hooks (.agents/hooks.json)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
AGENTS_DIR = ROOT_DIR / ".agents"
HOOKS_JSON = AGENTS_DIR / "hooks.json"
HOOKS_DIR = AGENTS_DIR / "hooks"


def _run_hook(
    script_rel_path: str,
    payload: dict[str, Any] | str,
    state_dir: Path,
) -> tuple[int, dict[str, Any], str]:
    """Execute a hook command from .agents/ working directory with JSON stdin."""
    env = os.environ.copy()
    env["VERISCHOLAR_HOOK_STATE_DIR"] = str(state_dir)
    stdin_text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    cmd = script_rel_path.split()
    proc = subprocess.run(
        cmd,
        cwd=str(AGENTS_DIR),
        input=stdin_text,
        text=True,
        capture_output=True,
        env=env,
        timeout=10,
        check=False,
    )
    parsed: dict[str, Any] = {}
    if proc.stdout.strip():
        parsed = json.loads(proc.stdout)
    return proc.returncode, parsed, proc.stderr


def test_hooks_json_schema_and_executables():
    """Validates .agents/hooks.json adheres to Antigravity hooks.md contract."""
    assert HOOKS_JSON.exists(), ".agents/hooks.json is missing"
    raw = HOOKS_JSON.read_text(encoding="utf-8")
    assert "/home/" not in raw and "/Users/" not in raw, (
        ".agents/hooks.json must not embed personal home paths"
    )

    config = json.loads(raw)
    assert isinstance(config, dict) and config, "hooks.json must define at least one named hook"

    seen_events: set[str] = set()
    for hook_name, hook_spec in config.items():
        assert isinstance(hook_spec, dict), f"Hook '{hook_name}' must be an object"
        for event in ("SessionStart", "PreInvocation", "Stop"):
            handlers = hook_spec.get(event)
            if handlers is None:
                continue
            seen_events.add(event)
            assert isinstance(handlers, list) and handlers, f"{hook_name}.{event} must be a list"
            for handler in handlers:
                assert isinstance(handler, dict)
                cmd = handler.get("command", "")
                assert "./hooks/" in cmd, f"{event} must use relative ./hooks/ path: {cmd}"
                script_name = Path(cmd.split()[-1]).name
                script_path = HOOKS_DIR / script_name
                assert script_path.exists(), f"Missing hook script: {script_path}"
                assert os.access(script_path, os.X_OK), (
                    f"Hook script must be executable: {script_path}"
                )

        post_groups = hook_spec.get("PostToolUse")
        if post_groups is not None:
            seen_events.add("PostToolUse")
            assert isinstance(post_groups, list) and post_groups
            for group in post_groups:
                assert "matcher" in group and "hooks" in group
                for handler in group["hooks"]:
                    cmd = handler.get("command", "")
                    assert "./hooks/" in cmd
                    script_name = Path(cmd.split()[-1]).name
                    script_path = HOOKS_DIR / script_name
                    assert script_path.exists()
                    assert os.access(script_path, os.X_OK)

    assert {"SessionStart", "PreInvocation", "PostToolUse", "Stop"}.issubset(seen_events), (
        f"Missing lifecycle events; got {seen_events}"
    )


def test_session_start_injects_north_star_and_handoff(tmp_path: Path):
    """SessionStart hook must inject compact product covenant, models, and handoff summary."""
    rc, out, err = _run_hook(
        f"{sys.executable} ./hooks/session_start.py",
        {
            "conversationId": "conv-session-1",
            "workspacePaths": [str(ROOT_DIR)],
            "modelName": "gpt-6.1-sol",
            "lastUserInput": "",
        },
        tmp_path,
    )
    assert rc == 0, f"Hook failed: {err}"
    steps = out.get("injectSteps", [])
    assert len(steps) == 1
    msg = steps[0]["systemMessage"]["systemMessage"]
    assert "PRODUCT_NORTH_STAR.md" in msg
    assert "HANDOFF.md" in msg
    assert "gpt-6-luna" in msg
    assert "GraphAgent" in msg
    assert "LatexCoauthorAgent" in msg


def test_session_start_handles_malformed_stdin_gracefully(tmp_path: Path):
    """Hook must never crash on invalid JSON stdin."""
    rc, out, _ = _run_hook(
        f"{sys.executable} ./hooks/session_start.py",
        "{not valid json",
        tmp_path,
    )
    assert rc == 0
    assert isinstance(out, dict)


def test_pre_invocation_normal_question_does_not_flag_correction(tmp_path: Path):
    """Normal research questions must not trigger false-positive correction stop blocking."""
    # First simulate SessionStart already ran
    _run_hook(
        f"{sys.executable} ./hooks/session_start.py",
        {
            "conversationId": "conv-normal",
            "workspacePaths": [str(ROOT_DIR)],
            "modelName": "gpt-6-luna",
        },
        tmp_path,
    )

    for q in (
        "Giải thích ý nghĩa hình học của hàm mất mát trong Attention Is All You Need.",
        "Bài báo này giải quyết bài toán gì và vì sao lại loại bỏ mạng RNN?",
    ):
        rc, out, _ = _run_hook(
            f"{sys.executable} ./hooks/pre_invocation.py",
            {
                "conversationId": "conv-normal",
                "invocationNum": 0,
                "modelName": "gpt-6-luna",
                "lastUserInput": q,
            },
            tmp_path,
        )
        assert rc == 0
        assert out.get("injectSteps", []) == [], f"Unexpected injection for normal query: {q}"

        rc_stop, stop_out, _ = _run_hook(
            f"{sys.executable} ./hooks/stop_guard.py",
            {
                "conversationId": "conv-normal",
                "terminationReason": "NO_TOOL_CALL",
                "lastUserInput": q,
            },
            tmp_path,
        )
        assert rc_stop == 0
        assert stop_out == {}


def test_correction_turn_enforces_doc_sync_once_and_allows_after_edit(tmp_path: Path):
    """Correction/review feedback injects auto-learn directive, blocks Stop once if docs unsynced, then allows Stop."""
    conv_id = "conv-correction"
    correction_prompt = (
        "Sai rồi! GraphAgent vẫn dùng schema function lồng nhau nên bị lỗi 400, "
        "nhớ sửa code và cập nhật quy tắc để sau không lặp lại."
    )

    # 1. PreInvocation detects correction (also bootstraps if SessionStart hadn't run)
    rc, out, _ = _run_hook(
        f"{sys.executable} ./hooks/pre_invocation.py",
        {
            "conversationId": conv_id,
            "invocationNum": 0,
            "modelName": "gpt-6-astra",
            "lastUserInput": correction_prompt,
        },
        tmp_path,
    )
    assert rc == 0
    steps = out.get("injectSteps", [])
    assert steps, "Correction feedback must inject auto-learn system directive"
    combined = "\n".join(s["systemMessage"]["systemMessage"] for s in steps)
    assert "AUTO-LEARN" in combined

    # 2. Second PreInvocation within same turn must not spam duplicate directive
    rc2, out2, _ = _run_hook(
        f"{sys.executable} ./hooks/pre_invocation.py",
        {
            "conversationId": conv_id,
            "invocationNum": 1,
            "modelName": "gpt-6-astra",
            "lastUserInput": correction_prompt,
        },
        tmp_path,
    )
    assert rc2 == 0
    assert out2.get("injectSteps", []) == []

    # 3. AI only edits application code without updating AGENTS.md / docs/
    rc_post1, post_out1, _ = _run_hook(
        f"{sys.executable} ./hooks/post_tool_use.py",
        {
            "conversationId": conv_id,
            "toolCall": {
                "name": "edit_file",
                "args": {
                    "Path": str(
                        ROOT_DIR / "apps" / "api" / "src" / "api" / "agents" / "graph_agent.py"
                    )
                },
            },
            "lastUserInput": correction_prompt,
        },
        tmp_path,
    )
    assert rc_post1 == 0
    assert post_out1 == {}

    # 4. Stop guard blocks premature completion on first attempt
    rc_stop1, stop1, _ = _run_hook(
        f"{sys.executable} ./hooks/stop_guard.py",
        {
            "conversationId": conv_id,
            "terminationReason": "NO_TOOL_CALL",
            "lastUserInput": correction_prompt,
        },
        tmp_path,
    )
    assert rc_stop1 == 0
    assert stop1.get("decision") == "continue"
    assert "AUTO-LEARN" in stop1.get("reason", "")

    # 5. Now AI syncs .agents/AGENTS.md (or docs/HANDOFF.md)
    rc_post2, post_out2, _ = _run_hook(
        f"{sys.executable} ./hooks/post_tool_use.py",
        {
            "conversationId": conv_id,
            "toolCall": {
                "name": "edit_file",
                "args": {"Path": str(ROOT_DIR / ".agents" / "AGENTS.md")},
            },
            "lastUserInput": correction_prompt,
        },
        tmp_path,
    )
    assert rc_post2 == 0
    assert post_out2 == {}

    # 6. Stop guard now permits completion
    rc_stop2, stop2, _ = _run_hook(
        f"{sys.executable} ./hooks/stop_guard.py",
        {
            "conversationId": conv_id,
            "terminationReason": "NO_TOOL_CALL",
            "lastUserInput": correction_prompt,
        },
        tmp_path,
    )
    assert rc_stop2 == 0
    assert stop2 == {}


def test_stop_guard_never_loops_infinitely_or_blocks_cancel(tmp_path: Path):
    """Stop guard caps retries at 1 per correction turn and never blocks USER_CANCELED/ERROR."""
    conv_id = "conv-loop-cap"
    prompt = "Code bị quên mục tiêu rồi, phải sửa ngay và ghi nhớ quy tắc!"

    _run_hook(
        f"{sys.executable} ./hooks/pre_invocation.py",
        {
            "conversationId": conv_id,
            "invocationNum": 0,
            "modelName": "gpt-6-luna",
            "lastUserInput": prompt,
        },
        tmp_path,
    )

    # First Stop -> continue
    _, stop1, _ = _run_hook(
        f"{sys.executable} ./hooks/stop_guard.py",
        {"conversationId": conv_id, "terminationReason": "NO_TOOL_CALL", "lastUserInput": prompt},
        tmp_path,
    )
    assert stop1.get("decision") == "continue"

    # Second Stop without doc edit -> must allow stop (anti-loop cap)
    _, stop2, _ = _run_hook(
        f"{sys.executable} ./hooks/stop_guard.py",
        {"conversationId": conv_id, "terminationReason": "NO_TOOL_CALL", "lastUserInput": prompt},
        tmp_path,
    )
    assert stop2 == {}

    # Next turn resets state cleanly and USER_CANCELED never blocks
    new_prompt = "Lỗi tiếp theo: sai schema tool ở LatexCoauthorAgent"
    _run_hook(
        f"{sys.executable} ./hooks/pre_invocation.py",
        {
            "conversationId": conv_id,
            "invocationNum": 0,
            "modelName": "gpt-6-luna",
            "lastUserInput": new_prompt,
        },
        tmp_path,
    )
    _, cancel_out, _ = _run_hook(
        f"{sys.executable} ./hooks/stop_guard.py",
        {
            "conversationId": conv_id,
            "terminationReason": "USER_CANCELED",
            "lastUserInput": new_prompt,
        },
        tmp_path,
    )
    assert cancel_out == {}


def test_pre_invocation_reanchors_on_mid_session_model_switch(tmp_path: Path):
    """Switching modelName mid-session must re-inject the Product North Star & Handoff anchor once."""
    conv_id = "conv-model-switch"
    _run_hook(
        f"{sys.executable} ./hooks/session_start.py",
        {"conversationId": conv_id, "workspacePaths": [str(ROOT_DIR)], "modelName": "gpt-6-luna"},
        tmp_path,
    )

    # Same model -> no duplicate anchor
    rc1, out1, _ = _run_hook(
        f"{sys.executable} ./hooks/pre_invocation.py",
        {
            "conversationId": conv_id,
            "invocationNum": 0,
            "modelName": "gpt-6-luna",
            "lastUserInput": "Tóm tắt phương pháp bài báo này giúp mình",
        },
        tmp_path,
    )
    assert rc1 == 0
    assert out1.get("injectSteps", []) == []

    # Mid-session switch to another model -> re-anchors automatically once
    rc2, out2, _ = _run_hook(
        f"{sys.executable} ./hooks/pre_invocation.py",
        {
            "conversationId": conv_id,
            "invocationNum": 0,
            "modelName": "gpt-6-astra",
            "lastUserInput": "Kiểm tra lại code graph_agent.py giúp mình",
        },
        tmp_path,
    )
    assert rc2 == 0
    steps = out2.get("injectSteps", [])
    assert len(steps) == 1
    assert "VERISCHOLAR ANTI-AMNESIA ANCHOR" in steps[0]["systemMessage"]["systemMessage"]
    assert "gpt-6-astra" in steps[0]["systemMessage"]["systemMessage"]

    # Next call with the new model does not repeat the anchor
    rc3, out3, _ = _run_hook(
        f"{sys.executable} ./hooks/pre_invocation.py",
        {
            "conversationId": conv_id,
            "invocationNum": 1,
            "modelName": "gpt-6-astra",
            "lastUserInput": "Kiểm tra lại code graph_agent.py giúp mình",
        },
        tmp_path,
    )
    assert rc3 == 0
    assert out3.get("injectSteps", []) == []


def test_post_tool_use_supports_ide_tool_variants_and_direct_shebang(tmp_path: Path):
    """Supports TargetFile (IDE replace_file_content) and executable python3 ./hooks/... invocation."""
    conv_id = "conv-ide-tools"
    rc_post, out_post, err_post = _run_hook(
        "./hooks/post_tool_use.py",
        {
            "conversationId": conv_id,
            "toolCall": {
                "name": "replace_file_content",
                "args": {"TargetFile": str(ROOT_DIR / "docs" / "PRODUCT_NORTH_STAR.md")},
            },
            "lastUserInput": "Sai rồi, cập nhật north star!",
        },
        tmp_path,
    )
    assert rc_post == 0, f"Direct shebang execution failed: {err_post}"
    assert out_post == {}

    _, stop_out, _ = _run_hook(
        "python3 ./hooks/stop_guard.py",
        {
            "conversationId": conv_id,
            "terminationReason": "NO_TOOL_CALL",
            "lastUserInput": "Sai rồi, cập nhật north star!",
        },
        tmp_path,
    )
    assert stop_out == {}


def test_painpoint_invalidation_and_supersede_triggers_auto_doc_sync(tmp_path: Path):
    """Changing or invalidating a painpoint must trigger doc-sync directive and stop guard."""
    for idx, prompt in enumerate(
        (
            "Thay đổi painpoint P1.3 đi vì cách làm này không còn đúng nữa.",
            "Bỏ paintpoint đó đi, yêu cầu này lỗi thời rồi, thay bằng luồng mới.",
            "Cập nhật lại mục tiêu trong north star và spec cho đúng hướng mới.",
        )
    ):
        conv_id = f"conv-painpoint-{idx}"
        rc, pre_out, _ = _run_hook(
            f"{sys.executable} ./hooks/pre_invocation.py",
            {
                "conversationId": conv_id,
                "invocationNum": 0,
                "modelName": "gpt-6-luna",
                "lastUserInput": prompt,
            },
            tmp_path,
        )
        assert rc == 0
        steps = pre_out.get("injectSteps", [])
        combined = "\n".join(s["systemMessage"]["systemMessage"] for s in steps)
        assert "AUTO-LEARN" in combined, f"Failed to detect painpoint change in: {prompt}"

        # Without updating PRODUCT_NORTH_STAR / docs, Stop must block once
        _, stop1, _ = _run_hook(
            f"{sys.executable} ./hooks/stop_guard.py",
            {
                "conversationId": conv_id,
                "terminationReason": "NO_TOOL_CALL",
                "lastUserInput": prompt,
            },
            tmp_path,
        )
        assert stop1.get("decision") == "continue"

        # After superseding docs/PRODUCT_NORTH_STAR.md, Stop allows completion
        _run_hook(
            f"{sys.executable} ./hooks/post_tool_use.py",
            {
                "conversationId": conv_id,
                "toolCall": {
                    "name": "edit_file",
                    "args": {"Path": str(ROOT_DIR / "docs" / "PRODUCT_NORTH_STAR.md")},
                },
                "lastUserInput": prompt,
            },
            tmp_path,
        )
        _, stop2, _ = _run_hook(
            f"{sys.executable} ./hooks/stop_guard.py",
            {
                "conversationId": conv_id,
                "terminationReason": "NO_TOOL_CALL",
                "lastUserInput": prompt,
            },
            tmp_path,
        )
        assert stop2 == {}
