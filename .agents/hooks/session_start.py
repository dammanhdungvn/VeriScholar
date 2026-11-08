#!/usr/bin/env python3
"""Antigravity SessionStart hook: anchors Product North Star, 3 AI roles & live HANDOFF."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _common import build_session_anchor_message, emit_json, load_state, read_stdin_json, save_state


def main() -> None:
    payload = read_stdin_json()
    conv_id = payload.get("conversationId")
    model_name = payload.get("modelName")

    if conv_id:
        state = load_state(conv_id)
        state["sessionBootstrapped"] = True
        if model_name:
            state["lastModelName"] = str(model_name)
        save_state(conv_id, state)

    anchor = build_session_anchor_message(model_name=model_name)
    emit_json(
        {
            "injectSteps": [
                {
                    "systemMessage": {
                        "systemMessage": anchor,
                    }
                }
            ]
        }
    )


if __name__ == "__main__":
    try:
        main()
    except Exception:
        emit_json({})
