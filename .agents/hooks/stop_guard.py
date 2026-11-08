#!/usr/bin/env python3
"""Antigravity Stop hook: blocks premature finish once if correction feedback lacked doc sync."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _common import (
    emit_json,
    hash_text,
    is_correction_feedback,
    load_state,
    read_stdin_json,
    save_state,
)

STOP_REASON = (
    "AUTO-LEARN STOP GUARD: Bạn vừa nhận phản hồi sửa lỗi / review kỹ thuật từ người dùng "
    "nhưng chưa cập nhật quy tắc chống tái phạm hoặc đồng bộ tài liệu trong lượt này. "
    "Hãy: (1) Ghi/thay thế quy tắc ngắn gọn (Cấm X -> Phải Y) vào AGENTS.md (hoặc "
    "apps/api/AGENTS.md / apps/web/AGENTS.md / docs/PRODUCT_NORTH_STAR.md); "
    "(2) Nếu chỉ sửa lỗi cục bộ, tối thiểu cập nhật trạng thái vào docs/HANDOFF.md; "
    "(3) Nêu ngắn tên file vừa cập nhật cho người dùng."
)


def main() -> None:
    payload = read_stdin_json()
    conv_id = payload.get("conversationId")
    term_reason = (payload.get("terminationReason") or "NO_TOOL_CALL").strip()
    last_input = payload.get("lastUserInput") or ""

    if term_reason not in ("", "NO_TOOL_CALL"):
        emit_json({})
        return

    state = load_state(conv_id)
    turn_hash = hash_text(last_input)

    if turn_hash and turn_hash != state.get("lastUserInputHash", ""):
        state["lastUserInputHash"] = turn_hash
        state["correctionDetected"] = is_correction_feedback(last_input)
        state["docsUpdatedThisTurn"] = False
        state["stopContinueCount"] = 0

    if (
        state.get("correctionDetected", False)
        and not state.get("docsUpdatedThisTurn", False)
        and int(state.get("stopContinueCount", 0)) < 1
    ):
        state["stopContinueCount"] = int(state.get("stopContinueCount", 0)) + 1
        save_state(conv_id, state)
        emit_json({"decision": "continue", "reason": STOP_REASON})
        return

    emit_json({})


if __name__ == "__main__":
    try:
        main()
    except Exception:
        emit_json({})
