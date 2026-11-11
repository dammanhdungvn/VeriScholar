"""Shared helpers for VeriScholar Antigravity anti-amnesia & auto-learn hooks."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

AGENTS_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = AGENTS_DIR.parent

CORRECTION_PATTERNS = (
    # Vietnamese correction / review / amnesia signals
    r"\bsai\s+(?:rồi|api|model|mô\s*hình|ui|giao\s*diện|logic|schema|hết|cách|luồng|hướng)\b",
    r"\b(?:làm|code|hiểu|lệch|viết)\s+sai\b",
    r"\b(?:nhầm\s+rồi|bị\s+sai|lung\s+tung|bị\s+quên|lại\s+quên)\b",
    r"\bquên\s+(?:mất|mục\s+tiêu|vai\s+trò|quy\s+tắc|luật|pain\s*point|paint\s*point)\b",
    r"\b(?:không|chẳng)\s+(?:còn\s+)?(?:đúng|phù\s*hợp|chính\s*xác|cần\s+nữa)\b",
    r"\b(?:không\s+được\s+(?:dùng|phép)|tuyệt\s+đối\s+không|tuyệt\s+đối\s+cấm)\b",
    r"\bcấm\s+(?:dùng|làm|sửa|xóa|thêm|bịa)\b",
    r"\bđừng\s+(?:dùng|làm|thêm|xóa|bịa|bỏ)\b",
    r"\bphải\s+(?:luôn|nhớ|sửa|dùng|cập\s+nhật|đồng\s+bộ)\b",
    r"\b(?:nhớ\s+lấy|nhớ\s+kỹ|ghi\s+nhớ|tự\s+học|tự\s+động\s+sửa|cập\s+nhật\s+quy\s+tắc|sửa\s+tài\s+liệu)\b",
    r"\b(?:code\s+review|review\s+lại|nhận\s+xét|phản\s+hồi\s+lỗi|/learn)\b",
    # Vietnamese painpoint / product-direction change & superseding signals
    (
        r"\b(?:thay\s+đổi|sửa(?:\s+lại)?|đổi(?:\s+lại)?|cập\s+nhật(?:\s+lại)?|"
        r"bỏ(?:\s+đi)?|gỡ\s+bỏ|xóa\s+bỏ|loại\s+bỏ|bổ\s+sung|chốt\s+lại)\s+"
        r"(?:lại\s+)?(?:cái\s+|các\s+)?(?:pain\s*point|paint\s*point|nỗi\s+đau|"
        r"yêu\s+cầu|mục\s+tiêu|vai\s+trò|quy\s+tắc|luật|luồng|spec|đặc\s+tả|"
        r"tài\s+liệu|north\s+star|handoff)\b"
    ),
    (
        r"\b(?:pain\s*point|paint\s*point|nỗi\s+đau|yêu\s+cầu|quy\s+tắc|"
        r"luật|mục\s+tiêu|north\s+star)\b.{0,80}\b(?:sai|đổi|sửa|bỏ|xóa|thay|"
        r"lỗi\s+thời|không\s+(?:còn\s+)?(?:đúng|phù\s*hợp|cần)|deprecate|supersede)\b"
    ),
    # English correction / review / rule & spec-superseding signals
    (
        r"\b(?:wrong|incorrect|you\s+forgot|forgot\s+the\s+goal|out\s+of\s+sync|"
        r"must\s+always|never\s+use|do\s+not\s+use|stop\s+using|code\s+review|"
        r"review\s+feedback|anti-pattern|rule\s+violation|no\s+longer\s+"
        r"(?:valid|true|relevant|needed|accurate)|supersede|"
        r"replace\s+(?:this|the)\s+(?:pain\s*point|requirement|rule)|"
        r"change\s+(?:the\s+)?(?:pain\s*point|requirement|goal|north\s+star)|"
        r"deprecate\s+(?:this\s+)?(?:pain\s*point|requirement|rule)|"
        r"update\s+(?:the\s+)?(?:docs|north\s+star|spec|handoff|rules?))\b"
    ),
)

_COMPILED_PATTERNS = tuple(re.compile(p, re.IGNORECASE | re.UNICODE) for p in CORRECTION_PATTERNS)


def read_stdin_json() -> dict[str, Any]:
    """Read camelCase hook payload from stdin safely."""
    raw = sys.stdin.read()
    if not raw or not raw.strip():
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def emit_json(payload: dict[str, Any]) -> None:
    """Emit hook JSON output cleanly on stdout."""
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def get_state_file(conversation_id: str | None) -> Path:
    """Resolve isolated state file path without polluting git workspace."""
    base = os.environ.get("VERISCHOLAR_HOOK_STATE_DIR") or str(
        Path(tempfile.gettempdir()) / "verischolar_agent_hooks"
    )
    state_dir = Path(base)
    state_dir.mkdir(parents=True, exist_ok=True)
    raw_id = (conversation_id or "default").strip()
    safe_id = re.sub(r"[^A-Za-z0-9_.-]+", "_", raw_id)[:80] or "default"
    return state_dir / f"{safe_id}.json"


def load_state(conversation_id: str | None) -> dict[str, Any]:
    path = get_state_file(conversation_id)
    if not path.exists():
        return {
            "lastUserInputHash": "",
            "correctionDetected": False,
            "docsUpdatedThisTurn": False,
            "stopContinueCount": 0,
            "editedPathsThisTurn": [],
            "sessionBootstrapped": False,
            "injectedForTurnHash": "",
        }
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return {
        "lastUserInputHash": "",
        "correctionDetected": False,
        "docsUpdatedThisTurn": False,
        "stopContinueCount": 0,
        "editedPathsThisTurn": [],
        "sessionBootstrapped": False,
        "injectedForTurnHash": "",
    }


def save_state(conversation_id: str | None, state: dict[str, Any]) -> None:
    path = get_state_file(conversation_id)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def hash_text(text: str | None) -> str:
    normalized = re.sub(r"\s+", " ", (text or "").strip())
    if not normalized:
        return ""
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def is_correction_feedback(user_input: str | None) -> bool:
    """Detect whether user input contains correction, review, or permanent rule feedback."""
    text = (user_input or "").strip()
    if not text:
        return False
    return any(pattern.search(text) for pattern in _COMPILED_PATTERNS)


def is_tracked_doc_or_rule_path(raw_path: str | None) -> bool:
    """Return True if edited path counts as rule/doc/boundary-test synchronization."""
    if not raw_path:
        return False
    norm = raw_path.replace("\\", "/").strip()
    try:
        resolved = Path(norm).resolve()
        rel = resolved.relative_to(REPO_ROOT.resolve()).as_posix()
    except (OSError, ValueError):
        rel = norm.lstrip("./")

    if rel == "AGENTS.md" or rel.endswith("/AGENTS.md"):
        return True
    if rel == ".agents/ARCHITECTURE_PRINCIPLES.md":
        return True
    if rel.startswith(".agents/skills/") and rel.endswith("SKILL.md"):
        return True
    if rel in ("docs/PRODUCT_NORTH_STAR.md", "docs/HANDOFF.md"):
        return True
    if rel.startswith(("docs/specs/", "docs/PRD/")) and rel.endswith(".md"):
        return True
    if rel in (
        "apps/api/tests/test_architecture_boundary.py",
        "apps/api/tests/test_agent_hooks.py",
    ):
        return True
    return False


def build_session_anchor_message(model_name: str | None = None) -> str:
    """Compose compact product north-star & live handoff anchor for any session/model."""
    handoff_path = REPO_ROOT / "docs" / "HANDOFF.md"
    handoff_excerpt = ""
    if handoff_path.exists():
        lines = handoff_path.read_text(encoding="utf-8").splitlines()
        handoff_excerpt = "\n".join(lines[:38])

    model_info = f" (Model hiện tại: {model_name})" if model_name else ""
    parts = [
        f"[VERISCHOLAR ANTI-AMNESIA ANCHOR{model_info}]",
        "1. Đọc & bám sát docs/PRODUCT_NORTH_STAR.md và docs/HANDOFF.md trước khi sửa code.",
        (
            "2. Triết lý AI: KHÔNG đóng vai giám khảo bắt lỗi paper; "
            "làm Gia sư giải phẫu tri thức + Bản đồ nhân quả + Kỹ sư Sandbox."
        ),
        (
            "3. 4 Mô hình DUY NHẤT: gpt-6-luna (Default), gpt-6.1-terra, "
            "gpt-6.1-sol, gpt-6-astra. Cấm mặc định/quảng bá gpt-4o/Claude."
        ),
        (
            "4. 3 Trợ lý thống nhất Vỏ UI - tách biệt Kiến trúc: /reading (SocraticAssistant), "
            "/graph (GraphAgent: Pure Knowledge Graph Workspace), /writing (LatexCoauthorAgent)."
        ),
        (
            "5. OpenAI Responses API: tools schema PHẲNG "
            "{'type':'function','name':...,'parameters':...} (cấm bọc 'function':{})."
        ),
        (
            "6. Auto-Learn: Khi bị góp ý/sửa sai, tự động sửa lỗi + cập nhật "
            "AGENTS.md / docs/ (Supersede, Don't Append) ngay cuối lượt."
        ),
    ]
    if handoff_excerpt:
        parts.append("\n--- Tóm tắt docs/HANDOFF.md ---\n" + handoff_excerpt)
    return "\n".join(parts)
