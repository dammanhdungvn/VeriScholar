#!/usr/bin/env python3
"""Antigravity PostToolUse hook: tracks rule/doc/boundary synchronization edits per turn."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _common import (
    emit_json,
    hash_text,
    is_correction_feedback,
    is_tracked_doc_or_rule_path,
    load_state,
    read_stdin_json,
    save_state,
)

DOC_EDIT_TOOLS = {
    "edit_file",
    "write_file",
    "replace_file_content",
    "multi_replace_file_content",
    "write_to_file",
}


def main() -> None:
    payload = read_stdin_json()
    conv_id = payload.get("conversationId")
    tool_call = payload.get("toolCall") or {}
    tool_name = (tool_call.get("name") or "").strip().lower()
    args = tool_call.get("args") or {}

    if tool_name in DOC_EDIT_TOOLS:
        target_path = (
            args.get("Path")
            or args.get("path")
            or args.get("TargetFile")
            or args.get("target_file")
            or ""
        )
        if is_tracked_doc_or_rule_path(target_path):
            state = load_state(conv_id)
            last_input = payload.get("lastUserInput") or ""
            turn_hash = hash_text(last_input)
            if turn_hash and not state.get("lastUserInputHash"):
                state["lastUserInputHash"] = turn_hash
                state["correctionDetected"] = is_correction_feedback(last_input)
            state["docsUpdatedThisTurn"] = True
            edited = list(state.get("editedPathsThisTurn") or [])
            if target_path not in edited:
                edited.append(target_path)
            state["editedPathsThisTurn"] = edited
            save_state(conv_id, state)

    emit_json({})


if __name__ == "__main__":
    try:
        main()
    except Exception:
        emit_json({})
