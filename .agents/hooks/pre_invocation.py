#!/usr/bin/env python3
"""Antigravity PreInvocation hook: ensures session anchor + detects correction feedback."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _common import (
    build_session_anchor_message,
    emit_json,
    hash_text,
    is_correction_feedback,
    load_state,
    read_stdin_json,
    save_state,
)

AUTO_LEARN_DIRECTIVE = (
    "[AUTO-LEARN & DOC-SYNC ACTIVE]: Phản hồi của người dùng có chứa chỉnh sửa, review kỹ thuật "
    "hoặc nhắc quy tắc. Ngoài việc sửa lỗi trực tiếp, BẮT BUỘC tự động (không chờ /learn): "
    "(1) Ghi 1 dòng ngắn gọn 'Cấm X -> Phải Y' vào AGENTS.md (hoặc apps/api/AGENTS.md / "
    "apps/web/AGENTS.md) theo nguyên tắc 'Supersede, Don't Append' (xóa dòng cũ sai nếu có); "
    "(2) Cập nhật docs/PRODUCT_NORTH_STAR.md hoặc docs/HANDOFF.md nếu liên quan kiến trúc; "
    "(3) Báo ngắn gọn ở cuối câu trả lời tên các file quy tắc/tài liệu vừa tự động đồng bộ."
)


def main() -> None:
    payload = read_stdin_json()
    conv_id = payload.get("conversationId")
    last_input = payload.get("lastUserInput") or ""
    model_name = payload.get("modelName")

    state = load_state(conv_id)
    turn_hash = hash_text(last_input)
    inject_steps: list[dict[str, object]] = []

    if turn_hash != state.get("lastUserInputHash", ""):
        state["lastUserInputHash"] = turn_hash
        state["correctionDetected"] = is_correction_feedback(last_input)
        state["docsUpdatedThisTurn"] = False
        state["stopContinueCount"] = 0
        state["editedPathsThisTurn"] = []
        state["injectedForTurnHash"] = ""

    prev_model = (state.get("lastModelName") or "").strip()
    curr_model = (str(model_name) if model_name else "").strip()
    model_switched = bool(
        state.get("sessionBootstrapped", False)
        and curr_model
        and prev_model
        and curr_model != prev_model
    )

    if not state.get("sessionBootstrapped", False) or model_switched:
        inject_steps.append(
            {
                "systemMessage": {
                    "systemMessage": build_session_anchor_message(model_name=model_name),
                }
            }
        )
        state["sessionBootstrapped"] = True

    if curr_model:
        state["lastModelName"] = curr_model

    if state.get("correctionDetected", False) and state.get("injectedForTurnHash", "") != turn_hash:
        inject_steps.append(
            {
                "systemMessage": {
                    "systemMessage": AUTO_LEARN_DIRECTIVE,
                }
            }
        )
        state["injectedForTurnHash"] = turn_hash

    save_state(conv_id, state)
    emit_json({"injectSteps": inject_steps})


if __name__ == "__main__":
    try:
        main()
    except Exception:
        emit_json({"injectSteps": []})
