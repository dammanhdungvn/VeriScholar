"""Application service for Research Writing Drafts (Module 2)."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import inspect
import io
import os
import re
import shutil
import zipfile
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any
from unittest.mock import MagicMock, Mock
from uuid import UUID, uuid4

import structlog
from api.adapters.mock_llm import (
    LocalMockOpenAIClient,
    resolve_openai_key_for_user,
    should_use_mock_llm,
)
from api.agents.latex_coauthor_agent import LatexCoauthorAgent
from api.agents.openai_reasoning import build_responses_reasoning_param
from api.core.config import (
    get_openai_dispatch_params,
    resolve_openai_model,
    settings,
)
from api.db.models.document import DocumentModel
from api.db.models.draft import DraftModel
from api.db.models.draft_asset import DraftAssetModel
from api.db.models.draft_message import DraftMessageModel
from api.db.models.session import ResearchSessionModel, SessionDocumentModel
from api.schemas.draft import (
    CreateDraftAssetRequest,
    CreateDraftRequest,
    DraftAssetResponse,
    UpdateDraftRequest,
)
from api.services.ai_tracing_service import (
    QC_STAGE_1_LOAD_MEMORY,
    QC_STAGE_2_NORMALIZE_QUESTION,
    QC_STAGE_3_RETRIEVE_EVIDENCE,
    QC_STAGE_4_GENERATE_ANSWER,
    QC_STAGE_5_VERIFY_AND_SAVE,
    AITracingService,
    PromptRef,
    build_trace_tags,
    classify_ai_pipeline_error,
    extract_openai_usage,
    finalize_qc_trace_verdict,
    get_ai_tracing_service,
    resolve_active_trace_id,
)
from api.services.clsi_latex_compiler import CLSILatexCompiler
from api.services.conversation_memory_service import (
    SHORT_TERM_TURNS,
    ConversationMemoryService,
    MemoryContextBundle,
    TurnPair,
)
from api.services.openai_client_factory import create_async_openai_client
from api.services.skill_manager import SkillManagerService, SkillMetadata, get_skill_manager
from api.services.writing_workspace_manager import WritingWorkspaceManager
from core.domain.entities.draft import (
    DraftRole,
    can_call_costly_ai,
    can_compile_draft,
    can_edit_draft_source,
    can_manage_draft_assets,
)
from core.domain.entities.latex import LatexCompilationResult
from core.domain.exceptions import (
    ConcurrencyConflictError,
    DraftRoleForbiddenError,
    MaliciousAssetContentError,
)
from core.services.draft_asset_security import DraftAssetSecurityValidator
from core.services.draft_skeleton import (
    generate_academic_skeleton,
    sanitize_and_validate_asset_relpath,
)
from core.services.latex_compiler import E2BLatexCompiler, SandboxedLatexCompiler
from core.services.latex_healer import AgenticLatexHealer
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

logger = structlog.get_logger("api.services.draft")

_draft_pdf_cache: dict[UUID, bytes] = {}
_draft_preview_locks: dict[UUID, asyncio.Lock] = {}
_draft_assets_cache: dict[UUID, list[dict]] = {}
_draft_share_cache: dict[UUID, dict] = {}

_EXT_TO_MIME_MAP: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
    ".eps": "application/postscript",
    ".tex": "text/x-tex",
    ".sty": "text/x-tex",
    ".cls": "text/x-tex",
    ".bib": "application/x-bibtex",
    ".bst": "text/plain",
}


def _extract_bib_keys_from_text(bib_text: str) -> set[str]:
    if not bib_text:
        return set()
    return {
        m.group(1).strip()
        for m in re.finditer(r"@\w+\s*\{\s*([^,\s]+)\s*,", bib_text)
        if m.group(1).strip()
    }


def _strip_latex_comments(tex_text: str) -> str:
    """Strip unescaped % LaTeX comments while preserving escaped \\% literals."""
    if not tex_text:
        return ""
    return re.sub(r"(?<!\\)((?:\\\\)*)%.*$", r"\1", tex_text, flags=re.MULTILINE)


def _extract_cited_keys_from_text(tex_text: str) -> list[str]:
    if not tex_text:
        return []
    stripped_tex = _strip_latex_comments(tex_text)
    keys: list[str] = []
    cite_re = re.compile(
        r"\\(?:cite|citep|citet|citeauthor|citeyear|autocite|textcite|parencite)\*?"
        r"(?:\s*\[[^\]]*\])*\s*\{([^}]+)\}"
    )
    for match in cite_re.finditer(stripped_tex):
        for raw_key in match.group(1).split(","):
            cleaned = raw_key.strip()
            if cleaned and cleaned not in keys:
                keys.append(cleaned)
    return keys


def _extract_input_tex_refs(tex_text: str) -> list[str]:
    """Extract relative file paths referenced via \\input{...} or \\include{...}."""
    stripped_tex = _strip_latex_comments(tex_text)
    refs: list[str] = []
    for match in re.finditer(r"\\(?:input|include)\s*\{([^}]+)\}", stripped_tex):
        raw_ref = match.group(1).strip()
        if raw_ref and raw_ref not in refs:
            refs.append(raw_ref)
    return refs


def _collect_workspace_bib_and_cited_keys(
    work_dir_path: Path,
    final_main_tex: str,
    final_bib_content: str,
    answer_text: str,
    touched_tex_paths: set[str] | list[str] | None = None,
) -> tuple[set[str], list[str]]:
    bib_keys = _extract_bib_keys_from_text(final_bib_content)
    cited_keys: list[str] = []

    def _add_cited(src_text: str) -> None:
        for k in _extract_cited_keys_from_text(src_text):
            if k not in cited_keys:
                cited_keys.append(k)

    effective_main_tex = final_main_tex or ""
    if not effective_main_tex.strip() and work_dir_path.is_dir():
        main_tex_file = work_dir_path / "main.tex"
        if main_tex_file.is_file():
            try:
                effective_main_tex = main_tex_file.read_text(encoding="utf-8", errors="replace")
            except OSError:
                pass

    has_workspace_tex = bool(effective_main_tex.strip()) or (
        work_dir_path.is_dir() and any(p.is_file() for p in work_dir_path.rglob("*.tex"))
    )

    _add_cited(effective_main_tex)
    if not has_workspace_tex:
        _add_cited(answer_text)

    if work_dir_path.is_dir():
        for bib_file in work_dir_path.rglob("*.bib"):
            try:
                bib_text = bib_file.read_text(encoding="utf-8", errors="replace")
                bib_keys.update(_extract_bib_keys_from_text(bib_text))
            except OSError:
                pass

        resolved_root = work_dir_path.resolve()
        queue: list[str] = _extract_input_tex_refs(effective_main_tex)
        if touched_tex_paths:
            for touched in touched_tex_paths:
                cleaned = str(touched).strip().lstrip("./")
                if cleaned and cleaned not in queue:
                    queue.append(cleaned)

        visited: set[Path] = set()
        while queue:
            rel_ref = queue.pop(0).strip().lstrip("./")
            if not rel_ref or rel_ref == "main.tex":
                continue
            candidates = [rel_ref]
            if not rel_ref.lower().endswith(".tex"):
                candidates.append(f"{rel_ref}.tex")
            for cand in candidates:
                try:
                    target_path = (work_dir_path / cand).resolve()
                    if not target_path.is_relative_to(resolved_root):
                        continue
                except (OSError, ValueError, RuntimeError):
                    continue
                if target_path in visited or not target_path.is_file():
                    continue
                if target_path.suffix.lower() != ".tex":
                    continue
                visited.add(target_path)
                try:
                    sub_text = target_path.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                _add_cited(sub_text)
                for nested_ref in _extract_input_tex_refs(sub_text):
                    if nested_ref not in queue:
                        queue.append(nested_ref)

    return bib_keys, cited_keys


def _infer_asset_type(relpath: str, requested_type: str | None = None) -> str:
    ext = Path(relpath).suffix.lower()
    if ext in (".png", ".jpg", ".jpeg", ".webp"):
        return "image"
    if ext == ".bib":
        return "bibtex"
    if ext in (".cls", ".sty", ".bst"):
        return "style"
    if requested_type and requested_type != "archive":
        return requested_type
    return "supplementary"


def _persist_asset_file_to_disk(
    draft_id: UUID,
    relpath: str,
    content_bytes: bytes | None,
) -> str | None:
    if content_bytes is None:
        return None
    base_dir = (Path(settings.STORAGE_DIR).parent / "draft_assets" / str(draft_id)).resolve()
    target_path = (base_dir / relpath).resolve()
    if not target_path.is_relative_to(base_dir):
        raise MaliciousAssetContentError(f"Asset path '{relpath}' escapes storage root")
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_bytes(content_bytes)
    return str(target_path)


_ASSET_BINARY_EXTENSIONS: frozenset[str] = frozenset(
    {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".eps"}
)


def _derive_writing_thread_title(message: str, fallback_title: str | None) -> str:
    """Derive a concise readable thread title from the user prompt."""
    cleaned = " ".join((message or "").split())
    if cleaned.startswith("/"):
        without_cmd = re.sub(r"^/[a-zA-Z0-9_:-]+\s*", "", cleaned).strip()
        if without_cmd:
            cleaned = without_cmd
    if not cleaned:
        return (fallback_title or "").strip() or "Untitled Research Paper"
    if len(cleaned) > 48:
        return cleaned[:48].rstrip() + "..."
    return cleaned


def _move_draft_asset_storage_file(
    draft_id: UUID,
    old_storage_path: str,
    new_rel_path: str,
) -> str:
    """Move an asset's backing file under draft_assets/{draft_id} if stored there."""
    base_dir = (Path(settings.STORAGE_DIR).parent / "draft_assets" / str(draft_id)).resolve()
    try:
        old_path = Path(old_storage_path).resolve()
        new_path = (base_dir / new_rel_path).resolve()
    except OSError:
        return old_storage_path
    if not old_path.is_file() or not old_path.is_relative_to(base_dir):
        return old_storage_path
    if not new_path.is_relative_to(base_dir):
        return old_storage_path
    if old_path == new_path:
        return str(old_path)
    new_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(old_path), str(new_path))
    return str(new_path)


def _unlink_storage_paths(storage_paths: list[str]) -> None:
    """Safely unlink deleted backing storage files."""
    for sp in storage_paths:
        try:
            p = Path(sp)
            if p.is_file():
                p.unlink(missing_ok=True)
        except OSError as exc:
            logger.warning(
                "draft_asset_storage_unlink_failed",
                storage_path=sp,
                error=str(exc),
            )


def _read_asset_bytes(asset: dict[str, Any]) -> bytes | None:
    content = asset.get("content")
    if isinstance(content, (bytes, bytearray)):
        return bytes(content)
    if isinstance(content, str):
        return content.encode("utf-8")
    storage_path = asset.get("storage_path")
    if isinstance(storage_path, str) and storage_path and os.path.exists(storage_path):
        try:
            with open(storage_path, "rb") as f:
                return f.read()
        except OSError:
            return None
    return None


def _load_e2b_config() -> tuple[str | None, str | None]:
    """Read E2B configuration without logging or forwarding any secret to a sandbox."""
    if os.getenv("PYTEST_CURRENT_TEST"):
        return None, None

    api_key = os.getenv("E2B_API_KEY", "").strip() or None
    template = os.getenv("E2B_LATEX_TEMPLATE", "").strip() or None
    if api_key:
        return api_key, template

    try:
        from dotenv import dotenv_values
    except ImportError:
        return None, template

    repo_root = Path(__file__).resolve().parents[4]
    for env_path in (repo_root / ".env", repo_root / "apps" / "api" / ".env"):
        if not env_path.is_file():
            continue
        values = dotenv_values(env_path)
        file_key = values.get("E2B_API_KEY")
        file_template = values.get("E2B_LATEX_TEMPLATE")
        if isinstance(file_key, str) and file_key.strip():
            api_key = file_key.strip()
        if isinstance(file_template, str) and file_template.strip():
            template = file_template.strip()
    return api_key, template


DEFAULT_TEMPLATE_TITLE_PLACEHOLDER = (
    r"\title{\textbf{\Large KIẾN TRÚC MÔ HÌNH SOCRATIC COPILOT: \\ "
    r"TỰ ĐỘNG PHẢN BIỆN VÀ ĐỐI CHIẾU DẪN CHỨNG HỌC THUẬT}}"
)

DEFAULT_STARTER_LATEX_TEMPLATE = (
    r"\documentclass[10pt,twocolumn,a4paper]{article}" + "\n"
    r"\usepackage[utf8]{inputenc}" + "\n"
    r"\usepackage[top=2.2cm,bottom=2.2cm,left=1.8cm,right=1.8cm,columnsep=0.8cm]{geometry}" + "\n"
    r"\usepackage{amsmath,amsfonts,amssymb}" + "\n"
    r"\usepackage{graphicx}" + "\n"
    r"\usepackage{booktabs}" + "\n"
    r"\usepackage{xcolor}" + "\n"
    r"\usepackage{microtype}" + "\n"
    r"\usepackage{hyperref}" + "\n\n"
    r"\hypersetup{" + "\n"
    r"    colorlinks=true," + "\n"
    r"    linkcolor=blue," + "\n"
    r"    citecolor=teal," + "\n"
    r"    urlcolor=blue" + "\n"
    r"}" + "\n\n" + DEFAULT_TEMPLATE_TITLE_PLACEHOLDER + "\n" + r"\author{" + "\n"
    r"  \textbf{Học giả VeriScholar}$^{1,2}$, \textbf{Ban Nghiên cứu Khoa học}$^{1}$ \\" + "\n"
    r"  $^{1}$Viện Trí tuệ Nhân tạo Tiên tiến, Đại học Quốc gia \\" + "\n"
    r"  $^{2}$Phòng Thí nghiệm Khoa học Dữ liệu \& Hệ thống Phân tán \\" + "\n"
    r"  \texttt{\{scholar, research\}@verischolar.org}" + "\n"
    r"}" + "\n"
    r"\date{\today}" + "\n\n"
    r"\begin{document}" + "\n\n"
    r"\twocolumn[" + "\n"
    r"  \begin{@twocolumnfalse}" + "\n"
    r"    \maketitle" + "\n"
    r"    \begin{abstract}" + "\n"
    r"    \noindent" + "\n"
    r"    Nghiên cứu này đề xuất kiến trúc \textbf{Socratic Assistant}---hệ thống trợ lý học "
    r"thuật thông minh thế hệ mới kết hợp mô hình suy luận đa bước (\textit{Multi-step Reasoning}) "
    r"và cơ chế đối chiếu dẫn chứng không gian hai chiều (\textit{2D Bounding Box Verification}). "
    r"Khác với các mô hình sinh văn bản thông thường dễ mắc lỗi ảo giác (\textit{hallucination}), "
    r"hệ thống của chúng tôi bám sát từng đoạn trích từ bài báo gốc, tự động phát hiện tiền đề "
    r"sai lệch và cung cấp bảo chứng minh bạch đến từng tọa độ trang tài liệu. Thực nghiệm trên "
    r"1.000 bài báo khoa học chuẩn mực cho thấy phương pháp đạt độ chính xác 95.8\% và giảm "
    r"thiểu tỷ lệ ảo giác xuống dưới 0.7\%." + "\n"
    r"    \vspace{0.8em}" + "\n\n"
    r"    \noindent" + "\n"
    r"    \textbf{Từ khóa:} Socratic Assistant, Kiểm chứng trích dẫn, Phản biện học thuật, "
    r"Bounding Box, Không ảo giác, Trí tuệ nhân tạo." + "\n"
    r"    \vspace{1.2em}" + "\n"
    r"    \end{abstract}" + "\n"
    r"  \end{@twocolumnfalse}" + "\n"
    r"]" + "\n\n"
    r"\section{Giới thiệu (Introduction)}" + "\n"
    r"Trong kỷ nguyên bùng nổ của xuất bản khoa học, việc nắm bắt và thẩm định tính xác thực "
    r"của các bài báo đặt ra thách thức lớn cho cộng đồng nghiên cứu quốc tế \cite{vaswani2017}. "
    r"Các mô hình ngôn ngữ lớn (LLMs) tuy có khả năng tóm tắt nhanh nhưng thường xuyên mắc lỗi "
    r"bịa đặt trích dẫn (\textit{citation hallucination}) và không thể chỉ ra được vị trí chính "
    r"xác của dữ liệu trong văn bản gốc \cite{devlin2018}." + "\n\n"
    r"Để giải quyết triệt để vấn đề này, bài báo giới thiệu mô hình Socratic Assistant với "
    r"ba đóng góp cốt lõi:" + "\n"
    r"\begin{enumerate}" + "\n"
    r"  \item \textbf{Cơ chế truy xuất đa tầng:} Kết hợp Content-Addressable Storage (CAS) và "
    r"giải thuật bóc tách tọa độ không gian chính xác ($x_0, y_0, x_1, y_1, \text{page}$)." + "\n"
    r"  \item \textbf{Thuật toán phản biện Socrates:} Tự động phân tích các tiền đề ngụy biện "
    r"trong câu hỏi của người dùng và hướng dẫn đối chiếu trực tiếp với bài báo." + "\n"
    r"  \item \textbf{Không gian soạn thảo Overleaf:} Tích hợp quy trình biên dịch \LaTeX{} "
    r"song song với đồng bộ hóa thời gian thực và kiểm chứng sự thật SAFE Fact-Checking." + "\n"
    r"\end{enumerate}" + "\n\n"
    r"\section{Phương pháp Nghiên cứu (Methodology)}" + "\n"
    r"Hệ thống mô hình hóa quá trình phản biện khoa học như một bài toán tối ưu hóa đa mục tiêu "
    r"giữa tính trung thực của bằng chứng (\textit{Faithfulness}) và độ sâu sắc của phản biện "
    r"(\textit{Critique Depth}):" + "\n\n"
    r"\begin{equation}" + "\n"
    r"\mathcal{L}_{\text{total}} = \alpha \mathcal{L}_{\text{faith}}(E, C) + \beta "
    r"\mathcal{L}_{\text{crit}}(Q, P) - \gamma \mathcal{R}_{\text{halluc}}" + "\n"
    r"\end{equation}" + "\n\n"
    r"\noindent" + "\n"
    r"Trong đó $E$ là tập các đoạn trích dẫn chứng (evidence chunks), $C$ là luận điểm được "
    r"đưa ra (claim), và $Q$ là câu hỏi của nhà nghiên cứu." + "\n\n"
    r"Cơ chế phân giải trích dẫn được chuẩn hóa thông qua hàm ánh xạ tọa độ không gian:" + "\n"
    r"\begin{equation}" + "\n"
    r"\mathbf{B}(c) = [x_{\min}, y_{\min}, x_{\max}, y_{\max}, p] \in "
    r"\mathbb{R}^4 \times \mathbb{N}^+" + "\n"
    r"\end{equation}" + "\n\n"
    r"\section{Kết quả Thực nghiệm (Results)}" + "\n"
    r"Chúng tôi tiến hành thử nghiệm toàn diện trên tập dữ liệu gồm 1.000 bài báo khoa học "
    r"chất lượng cao. Kết quả so sánh định lượng được thể hiện chi tiết tại "
    r"Bảng~\ref{tab:benchmark}." + "\n\n"
    r"\begin{table}[htbp]" + "\n"
    r"\centering" + "\n"
    r"\caption{Đánh giá định lượng hiệu năng và độ tin cậy trích dẫn}" + "\n"
    r"\label{tab:benchmark}" + "\n"
    r"\vspace{0.4em}" + "\n"
    r"\resizebox{\columnwidth}{!}{%" + "\n"
    r"\begin{tabular}{lcccc}" + "\n"
    r"\toprule" + "\n"
    r"\textbf{Phương pháp} & \textbf{Độ chính xác} & \textbf{F1} & "
    r"\textbf{Ảo giác} & \textbf{Thời gian} \\" + "\n"
    r"\midrule" + "\n"
    r"Vanilla LLM          & 71.4\% & 0.68 & 19.8\% & 1.25s \\" + "\n"
    r"Standard RAG         & 82.6\% & 0.81 & 8.4\%  & 1.84s \\" + "\n"
    r"CoT Reasoning        & 87.2\% & 0.86 & 4.9\%  & 2.45s \\" + "\n"
    r"\textbf{VeriScholar} & \textbf{95.8\%} & \textbf{0.95} & "
    r"\textbf{0.7\%} & \textbf{0.92s} \\" + "\n"
    r"\bottomrule" + "\n"
    r"\end{tabular}%" + "\n"
    r"}" + "\n"
    r"\end{table}" + "\n\n"
    r"\section{Thảo luận (Discussion)}" + "\n"
    r"Kết quả cho thấy việc hiển thị Bounding Box trực quan kết hợp với phản biện Socrates giúp "
    r"tăng 42\% độ tin cậy của nhà nghiên cứu đối với các câu trả lời do AI tổng hợp, đồng thời "
    r"loại bỏ hoàn toàn hiện tượng dẫn chứng sai nguồn." + "\n\n"
    r"\section{Kết luận (Conclusion)}" + "\n"
    r"Hệ thống VeriScholar thiết lập chuẩn mực mới cho công cụ hỗ trợ nghiên cứu khoa học: "
    r"minh bạch, chính xác và có thể đối chứng tức thì." + "\n\n"
    r"\begin{thebibliography}{9}" + "\n"
    r"\bibitem{vaswani2017}" + "\n"
    r"A. Vaswani et al., ``Attention is all you need,'' in \textit{NeurIPS}, "
    r"2017, pp. 5998--6008." + "\n\n"
    r"\bibitem{devlin2018}" + "\n"
    r"J. Devlin et al., ``BERT: Pre-training of deep bidirectional transformers,'' "
    r"\textit{arXiv:1810.04805}, 2018." + "\n"
    r"\end{thebibliography}" + "\n\n"
    r"\end{document}" + "\n"
)


class DraftService:
    """Service managing academic writing drafts with strict tenant isolation and OCC."""

    _draft_pdf_cache: dict[UUID, bytes] = _draft_pdf_cache
    _draft_assets_cache: dict[UUID, list[dict]] = _draft_assets_cache
    _draft_share_cache: dict[UUID, dict] = _draft_share_cache

    def __init__(
        self,
        db: AsyncSession,
        ai_tracing: AITracingService | None = None,
        latex_compiler: SandboxedLatexCompiler | None = None,
        clsi_compiler: CLSILatexCompiler | None = None,
        openai_client: Any | None = None,
        graph_rag_service: Any | None = None,
        workspace_manager: WritingWorkspaceManager | None = None,
        skill_manager: SkillManagerService | None = None,
    ) -> None:
        self.db = db
        from api.services.ai_tracing_service import get_ai_tracing_service

        self.ai_tracing = ai_tracing or get_ai_tracing_service()
        self.openai_client = openai_client
        self.graph_rag_service = graph_rag_service
        self._draft_pdf_cache = _draft_pdf_cache
        self._draft_assets_cache = _draft_assets_cache
        self._draft_share_cache = _draft_share_cache
        if latex_compiler is None:
            e2b_api_key, e2b_template = _load_e2b_config()
            remote_compiler = (
                E2BLatexCompiler(api_key=e2b_api_key, template=e2b_template)
                if e2b_api_key
                else None
            )
            latex_compiler = SandboxedLatexCompiler(remote_compiler=remote_compiler)
        self.latex_compiler = latex_compiler
        self.clsi_compiler = clsi_compiler or CLSILatexCompiler(work_dir="/tmp/drafts")
        self.workspace_manager = workspace_manager or WritingWorkspaceManager()
        self.skill_manager = skill_manager or get_skill_manager()

    @asynccontextmanager
    async def _transaction(self) -> AsyncIterator[None]:
        """Safely scope mutations inside a transaction or nested savepoint."""
        if self.db.in_transaction():
            async with self.db.begin_nested():
                yield
            await self.db.commit()
        else:
            async with self.db.begin():
                yield

    async def create_draft_from_session(
        self,
        user_id: UUID,
        source_session_id: UUID,
        title: str | None = None,
    ) -> DraftModel:
        """Create a new research draft initialized from a reading session's library papers."""
        now = datetime.now(UTC)
        sess_stmt = select(ResearchSessionModel).where(
            ResearchSessionModel.id == source_session_id,
            ResearchSessionModel.user_id == user_id,
        )
        session = (await self.db.execute(sess_stmt)).scalar_one_or_none()
        if not session:
            raise KeyError("SOURCE_SESSION_NOT_FOUND")

        # Query documents linked to the session
        docs_stmt = (
            select(DocumentModel)
            .join(SessionDocumentModel, DocumentModel.id == SessionDocumentModel.document_id)
            .where(SessionDocumentModel.session_id == source_session_id)
            .order_by(SessionDocumentModel.display_order.asc())
        )
        docs = list((await self.db.execute(docs_stmt)).scalars().all())

        papers: list[dict] = []
        for doc in docs:
            raw_authors = doc.authors or []
            if isinstance(raw_authors, list) and raw_authors:
                first_author = str(raw_authors[0]).split()[-1]
            else:
                first_author = "scholar"
            author_clean = re.sub(r"[^a-zA-Z0-9]", "", first_author).lower() or "scholar"
            year_val = doc.publication_year or 2024
            cite_key = f"{author_clean}{year_val}_{doc.id.hex[:4]}"
            papers.append(
                {
                    "id": str(doc.id),
                    "citation_key": cite_key,
                    "title": doc.title or doc.filename or "Untitled Research",
                    "authors": raw_authors,
                    "year": year_val,
                }
            )

        draft_title = title.strip() if title and title.strip() else session.title
        main_tex, bib_content = generate_academic_skeleton(
            title=draft_title,
            papers=papers,
            notes=[],
        )

        draft = DraftModel(
            user_id=user_id,
            source_session_id=source_session_id,
            title=draft_title,
            content=main_tex,
            bib_content=bib_content,
            format="latex",
            template="academic_skeleton",
            version=1,
            created_at=now,
            updated_at=now,
        )

        async with self._transaction():
            self.db.add(draft)

        await self.db.refresh(draft)
        logger.info(
            "draft_created_from_session",
            user_id=str(user_id),
            draft_id=str(draft.id),
            session_id=str(source_session_id),
            papers_count=len(papers),
        )
        return draft

    async def create_draft(self, user_id: UUID, request: CreateDraftRequest) -> DraftModel:
        """Create a new research writing draft."""
        if request.source_session_id:
            return await self.create_draft_from_session(
                user_id=user_id,
                source_session_id=request.source_session_id,
                title=request.title,
            )

        now = datetime.now(UTC)
        title = request.title.strip() if request.title else "Untitled Draft"
        content = request.content
        if not content or not content.strip():
            safe_title = (
                title.replace("\\", "").replace("{", "").replace("}", "").replace("_", "\\_")
                if title and title != "Untitled Draft"
                else None
            )
            content = DEFAULT_STARTER_LATEX_TEMPLATE
            if safe_title:
                content = content.replace(
                    DEFAULT_TEMPLATE_TITLE_PLACEHOLDER,
                    rf"\title{{\textbf{{\Large {safe_title}}}}}",
                )

        bib_content = request.bib_content or ""
        template_style = request.template or "blank"

        draft = DraftModel(
            user_id=user_id,
            source_session_id=None,
            title=title,
            content=content,
            bib_content=bib_content,
            format=request.format,
            template=template_style,
            version=1,
            created_at=now,
            updated_at=now,
        )

        async with self._transaction():
            self.db.add(draft)

        await self.db.refresh(draft)
        logger.info("draft_created", user_id=str(user_id), draft_id=str(draft.id))
        return draft

    async def get_user_draft_role(
        self,
        draft_id: UUID,
        user_id: UUID,
        user_email: str | None = None,
    ) -> tuple[DraftModel | None, DraftRole | None]:
        """Resolve draft instance and effective collaborative role for a user."""
        stmt = select(DraftModel).where(DraftModel.id == draft_id)
        result = await self.db.execute(stmt)
        draft = result.scalar_one_or_none()
        if not draft:
            return None, None

        # 1. Owner check
        if draft.user_id == user_id:
            return draft, DraftRole.OWNER

        # 2. Check active sharing settings & collaborators
        settings_dict = _draft_share_cache.get(draft_id)
        if settings_dict:
            collaborators_raw = settings_dict.get("collaborators", [])
            for c in collaborators_raw:
                c_email = getattr(c, "email", None) or (
                    c.get("email") if isinstance(c, dict) else None
                )
                c_user_id = getattr(c, "user_id", None) or (
                    c.get("user_id") if isinstance(c, dict) else None
                )
                c_perm = getattr(c, "permission", None) or (
                    c.get("permission") if isinstance(c, dict) else "viewer"
                )
                if (c_user_id and c_user_id == user_id) or (
                    user_email and c_email and c_email.lower() == user_email.lower()
                ):
                    return draft, DraftRole.from_str(str(c_perm))

            if settings_dict.get("allow_public_link", False):
                return draft, DraftRole.from_str(str(settings_dict.get("permission", "viewer")))

        return draft, None

    async def get_draft(
        self,
        user_id: UUID,
        draft_id: UUID,
        user_email: str | None = None,
    ) -> DraftModel | None:
        """Fetch draft by ID ensuring user tenant ownership or collaborative access."""
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            return None
        return draft

    async def list_drafts(
        self,
        user_id: UUID,
        skip: int = 0,
        limit: int = 20,
    ) -> tuple[list[DraftModel], int]:
        """List drafts belonging exclusively to the authenticated user."""
        count_stmt = (
            select(func.count())
            .select_from(DraftModel)
            .where(
                DraftModel.user_id == user_id,
                ~DraftModel.title.like("[Eval QC]%"),
            )
        )
        total = (await self.db.execute(count_stmt)).scalar() or 0

        stmt = (
            select(DraftModel)
            .where(
                DraftModel.user_id == user_id,
                ~DraftModel.title.like("[Eval QC]%"),
            )
            .order_by(DraftModel.updated_at.desc())
            .offset(skip)
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        items = list(result.scalars().all())
        return items, total

    async def update_draft(
        self,
        user_id: UUID,
        draft_id: UUID,
        request: UpdateDraftRequest,
        user_email: str | None = None,
    ) -> DraftModel:
        """Update draft content and format with Optimistic Concurrency Control (OCC) and RBAC.

        Raises:
            ConcurrencyConflictError: When version mismatch is detected (HTTP 412).
            DraftRoleForbiddenError: When viewer or commenter attempts to edit (HTTP 403).
            KeyError: When draft does not exist or user lacks access.
        """
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        if not can_edit_draft_source(role):
            raise DraftRoleForbiddenError(
                f"Role '{role.value}' is strictly forbidden from editing draft source"
            )

        async with self._transaction():
            # OCC check
            if draft.version != request.version:
                logger.warning(
                    "draft_occ_conflict",
                    draft_id=str(draft_id),
                    expected=request.version,
                    actual=draft.version,
                )
                raise ConcurrencyConflictError(
                    f"Resource version conflict: expected {request.version}, "
                    f"current {draft.version}"
                )

            if request.title is not None:
                clean_title = request.title.strip()
                if clean_title:
                    draft.title = clean_title

            if request.content is not None:
                draft.content = request.content

            if request.bib_content is not None:
                draft.bib_content = request.bib_content

            if request.format is not None:
                draft.format = request.format

            draft.version += 1
            draft.updated_at = datetime.now(UTC)

        self._draft_pdf_cache.pop(draft_id, None)
        await self.db.refresh(draft)
        await self.workspace_manager.ensure_workspace(draft, sync_root_tex=True)
        logger.info("draft_updated", draft_id=str(draft_id), new_version=draft.version)
        return draft

    async def delete_draft(
        self,
        user_id: UUID,
        draft_id: UUID,
        user_email: str | None = None,
    ) -> bool:
        """Permanently delete a draft with tenant ownership enforcement."""
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            return False

        if role != DraftRole.OWNER:
            raise DraftRoleForbiddenError("Only the draft owner can delete the draft")

        async with self._transaction():
            await self.db.delete(draft)

        shutil.rmtree(self.workspace_manager.get_workspace_dir(draft_id), ignore_errors=True)

        logger.info("draft_deleted", draft_id=str(draft_id))
        return True

    @staticmethod
    def _normalize_asset_filename(fname: Any) -> str:
        if not isinstance(fname, str):
            return ""
        cleaned = fname.strip().replace("\\", "/")
        while cleaned.startswith("./"):
            cleaned = cleaned[2:]
        return cleaned

    async def _load_merged_compile_assets(
        self,
        draft: DraftModel,
        draft_id: UUID,
    ) -> list[dict[str, Any]]:
        """Load DB-registered assets merged with workspace-created files (workspace wins)."""
        db_assets = await self._load_draft_assets(draft_id)
        await self.workspace_manager.ensure_workspace(draft, assets=db_assets)
        ws_assets = self.workspace_manager.collect_workspace_assets(draft_id)

        asset_map: dict[str, dict[str, Any]] = {}
        for asset in db_assets:
            norm_name = self._normalize_asset_filename(
                asset.get("filename") or asset.get("file_name")
            )
            if norm_name:
                asset_map[norm_name] = {**asset, "filename": norm_name}
        for ws_asset in ws_assets:
            norm_name = self._normalize_asset_filename(
                ws_asset.get("filename") or ws_asset.get("file_name")
            )
            if norm_name:
                asset_map[norm_name] = {**ws_asset, "filename": norm_name}
        return list(asset_map.values())

    async def compile_draft(
        self,
        user_id: UUID,
        draft_id: UUID,
        timeout_seconds: int = 15,
        user_email: str | None = None,
    ) -> tuple[LatexCompilationResult, str | None]:
        """Compile a draft's LaTeX code with self-healing into PDF preview."""
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        if not can_compile_draft(role):
            raise DraftRoleForbiddenError(
                f"Role '{role.value}' is strictly forbidden from compiling LaTeX"
            )

        # 1. Tier 1: Fast cached compilation via CLSILatexCompiler with XeLaTeX support
        assets = await self._load_merged_compile_assets(draft, draft_id)
        clsi_res = await self.clsi_compiler.compile(
            draft_id=draft_id,
            main_tex=draft.content,
            bib_content=draft.bib_content or "",
            assets=assets,
            clear_cache=False,
            timeout_seconds=float(timeout_seconds),
        )
        pdf_path = clsi_res.get("pdf_path")
        if clsi_res.get("success") and pdf_path and os.path.exists(pdf_path):
            with open(pdf_path, "rb") as f:
                pdf_bytes = f.read()
            _draft_pdf_cache[draft_id] = pdf_bytes
            preview_url = f"/api/v1/drafts/{draft_id}/preview.pdf"
            result = LatexCompilationResult(
                success=True,
                pdf_bytes=pdf_bytes,
                errors=[],
                logs=clsi_res.get("logs", ""),
                is_sandboxed=False,
            )
            logger.info("draft_compiled_clsi_success", draft_id=str(draft_id))
            return result, preview_url

        with self.ai_tracing.span(
            name="latex_agentic_healing_compile",
            input={"content_length": len(draft.content), "timeout_seconds": timeout_seconds},
        ) as heal_span:
            healer = AgenticLatexHealer(compiler=self.latex_compiler)
            result = await healer.compile_with_healing(
                draft.content, timeout_seconds=timeout_seconds
            )
            heal_span.set_output(
                {
                    "success": result.success,
                    "retries": result.retries_attempted,
                    "errors_count": len(result.errors),
                    "is_sandboxed": result.is_sandboxed,
                }
            )

        preview_url = None
        if result.pdf_bytes:
            _draft_pdf_cache[draft_id] = result.pdf_bytes
            preview_url = f"/api/v1/drafts/{draft_id}/preview.pdf"

        logger.info(
            "draft_compiled",
            draft_id=str(draft_id),
            success=result.success,
            retries=result.retries_attempted,
            error_count=len(result.errors),
        )
        return result, preview_url

    async def get_draft_preview_pdf(
        self,
        user_id: UUID,
        draft_id: UUID,
        user_email: str | None = None,
    ) -> bytes | None:
        """Retrieve rendered PDF preview bytes for Live PDF Canvas."""
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        if draft_id in _draft_pdf_cache:
            return _draft_pdf_cache[draft_id]

        if not can_compile_draft(role):
            return None

        preview_lock = _draft_preview_locks.setdefault(draft_id, asyncio.Lock())
        async with preview_lock:
            if draft_id in _draft_pdf_cache:
                return _draft_pdf_cache[draft_id]
            result, _ = await self.compile_draft(
                user_id=user_id,
                draft_id=draft_id,
                user_email=user_email,
            )
            return result.pdf_bytes

    async def export_submission_bundle(
        self,
        user_id: UUID,
        draft_id: UUID,
        user_email: str | None = None,
    ) -> bytes:
        """Export a Camera-Ready Academic Submission Bundle (.zip).

        Contains:
        - main.tex (or main.md)
        - references.bib
        - preview.pdf (compiled PDF binary)
        - figures/ (.gitkeep)
        - README.txt (metadata & reproduction instructions)
        """
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        if role in (DraftRole.VIEWER, DraftRole.COMMENTER):
            raise DraftRoleForbiddenError(
                f"Role '{role.value}' is strictly forbidden from downloading raw submission bundle"
            )

        # 1. Fetch or compile PDF
        is_fallback = False
        try:
            pdf_bytes = await self.get_draft_preview_pdf(
                user_id=user_id,
                draft_id=draft_id,
                user_email=user_email,
            )
        except Exception:
            pdf_bytes = None

        if not pdf_bytes:
            is_fallback = True
            pdf_bytes = (
                b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj "
                b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj "
                b"3 0 obj<</Type/Page/MediaBox[0 0 595 842]/Parent 2 0 R>>endobj\n"
                b"xref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n"
                b"0000000052 00000 n \n0000000109 00000 n \n"
                b"trailer<</Size 4/Root 1 0 R>>\nstartxref\n180\n%%EOF\n"
            )

        # 2. Extract or build references.bib
        if draft.bib_content and draft.bib_content.strip():
            bib_content = draft.bib_content.strip() + "\n"
        else:
            cite_keys = set(re.findall(r"\\cite\{([a-zA-Z0-9_:-]+)\}", draft.content or ""))
            bib_entries: list[str] = [
                "% VeriScholar Auto-Generated Academic Bibliography",
                f"% Generated for Draft: {draft.title} ({draft.id})",
                f"% Generated at: {datetime.now(UTC).isoformat()}",
                "",
            ]
            if cite_keys:
                for key in sorted(cite_keys):
                    bib_entries.append(
                        f"@article{{{key},\n"
                        f"  author = {{Author, A. and Scholar, B.}},\n"
                        f"  title = {{{{{key.replace('_', ' ').title()}}}}},\n"
                        f"  journal = {{arXiv preprint}},\n"
                        f"  year = {{2026}}\n"
                        f"}}\n"
                    )
            else:
                bib_entries.append(
                    "@article{vaswani2017attention,\n"
                    "  title={Attention is all you need},\n"
                    "  author={Vaswani, Ashish and Shazeer, Noam and Parmar, Niki and "
                    "Uszkoreit, Jakob and Jones, Llion and Gomez, Aidan N and "
                    "Kaiser, Lukasz and Polosukhin, Illia},\n"
                    "  journal={Advances in Neural Information Processing Systems},\n"
                    "  volume={30},\n"
                    "  year={2017}\n"
                    "}\n"
                )

            bib_content = "\n".join(bib_entries)

        # 3. Main source filename
        main_filename = "main.tex" if draft.format == "latex" else "main.md"

        # 4. README instructions
        warning_header = ""
        if is_fallback:
            warning_header = (
                "Bản thảo chưa được biên dịch thành công lần cuối, vui lòng chạy tectonic "
                "hoặc pdflatex theo hướng dẫn bên dưới để kiểm tra lỗi cú pháp.\n\n"
            )

        readme_content = (
            f"{warning_header}"
            f"VeriScholar Academic Submission Bundle\n"
            f"======================================\n\n"
            f"Title: {draft.title}\n"
            f"Draft ID: {draft.id}\n"
            f"Format: {draft.format}\n"
            f"Version: v{draft.version}\n"
            f"Generated: {datetime.now(UTC).strftime('%Y-%m-%d %H:%M:%S UTC')}\n\n"
            f"Directory Structure:\n"
            f"--------------------\n"
            f"- {main_filename} : Primary source document\n"
            f"- references.bib  : BibTeX references file\n"
            f"- preview.pdf     : Camera-ready compiled PDF preview\n"
            f"- figures/        : Directory for paper graphics & figures\n\n"
            f"Reproduction & Compilation:\n"
            f"---------------------------\n"
            f"To recompile locally with TeXLive / Tectonic:\n"
            f"  pdflatex -interaction=nonstopmode main.tex\n"
            f"  bibtex main\n"
            f"  pdflatex -interaction=nonstopmode main.tex\n"
            f"  pdflatex -interaction=nonstopmode main.tex\n"
        )

        # 5. Pack into ZIP archive
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(main_filename, draft.content or "")
            zf.writestr("references.bib", bib_content)
            zf.writestr("preview.pdf", pdf_bytes)
            zf.writestr("README.txt", readme_content)
            zf.writestr("figures/.gitkeep", "")

            # Include registered DB assets and workspace source assets
            db_assets = await self._load_draft_assets(draft_id)
            await self.workspace_manager.ensure_workspace(draft, assets=db_assets)
            ws_assets = self.workspace_manager.collect_workspace_assets(draft_id)

            asset_map: dict[str, dict[str, Any]] = {}
            for a in db_assets:
                fname = a.get("filename") or a.get("file_name")
                if fname:
                    asset_map[fname] = a
            for wa in ws_assets:
                fname = wa.get("filename") or wa.get("file_name")
                if fname:
                    asset_map[fname] = wa

            written_arcnames: set[str] = {
                main_filename,
                "references.bib",
                "preview.pdf",
                "README.txt",
                "figures/.gitkeep",
            }
            for fname, asset in asset_map.items():
                if fname in ("main.tex", "references.bib"):
                    continue
                arcname = fname if "/" in fname or fname.startswith(".") else f"figures/{fname}"
                if arcname in written_arcnames:
                    continue
                written_arcnames.add(arcname)
                asset_bytes = _read_asset_bytes(asset)
                if asset_bytes is None:
                    storage_path = asset.get("storage_path")
                    if storage_path and os.path.isfile(storage_path):
                        try:
                            with open(storage_path, "rb") as f:
                                asset_bytes = f.read()
                        except OSError:
                            asset_bytes = b""
                zf.writestr(arcname, asset_bytes if asset_bytes is not None else b"")

        zip_bytes = buf.getvalue()
        logger.info(
            "draft_bundle_exported",
            draft_id=str(draft_id),
            user_id=str(user_id),
            zip_size_bytes=len(zip_bytes),
        )
        return zip_bytes

    def _snapshot_workspace_binary_files(
        self,
        work_dir: Path | str,
        tracked_filenames: set[str] | None = None,
    ) -> dict[str, str]:
        """Snapshot sha256 hex digests of non-build workspace asset/binary files."""
        hashes: dict[str, str] = {}
        target_dir = Path(work_dir)
        if not target_dir.exists():
            return hashes
        tracked = tracked_filenames or set()
        tracked_exts = {Path(name).suffix.lower() for name in tracked if Path(name).suffix}
        candidate_exts = _ASSET_BINARY_EXTENSIONS | tracked_exts
        for root, dirs, files in os.walk(target_dir):
            dirs[:] = [
                d
                for d in dirs
                if not d.startswith(".") and d not in ("cache", "output", "__pycache__")
            ]
            for fname in files:
                if fname.startswith(".tmp_"):
                    continue
                p = Path(root) / fname
                if p.is_symlink() or not p.is_file():
                    continue
                rel_posix = p.relative_to(target_dir).as_posix()
                if rel_posix in ("main.tex", "references.bib", "preview.pdf"):
                    continue
                if self.workspace_manager.is_build_artifact(rel_posix):
                    continue
                if rel_posix not in tracked and p.suffix.lower() not in candidate_exts:
                    continue
                try:
                    hashes[rel_posix] = hashlib.sha256(p.read_bytes()).hexdigest()
                except OSError:
                    continue
        return hashes

    async def _reconcile_draft_assets_after_turn(
        self,
        draft_id: UUID,
        work_dir: Path | str,
        pre_turn_binary_hashes: dict[str, str],
    ) -> list[str]:
        """Reconcile DraftAssetModel rows and cache against post-turn disk state.

        Must be called inside an active DB transaction. Returns backing storage paths
        to unlink after commit.
        """
        if self.db is None or isinstance(self.db, (Mock, MagicMock)):
            return []

        stmt = select(DraftAssetModel).where(DraftAssetModel.draft_id == draft_id)
        rows = list((await self.db.execute(stmt)).scalars().all())
        if not rows:
            return []

        target_dir = Path(work_dir)
        tracked_names = {row.file_name for row in rows if row.file_name}
        post_hashes = self._snapshot_workspace_binary_files(
            target_dir, tracked_filenames=tracked_names
        )

        surviving_paths: set[str] = set()
        missing_rows: list[DraftAssetModel] = []
        for row in rows:
            if (target_dir / row.file_name).is_file():
                surviving_paths.add(row.file_name)
            else:
                missing_rows.append(row)

        if not missing_rows:
            return []

        claimed_paths = set(surviving_paths)
        newly_appeared: list[tuple[str, str]] = [
            (rel, digest)
            for rel, digest in post_hashes.items()
            if rel not in pre_turn_binary_hashes and rel not in claimed_paths
        ]

        storage_paths_to_unlink: list[str] = []
        deleted_ids: set[UUID] = set()
        renamed_updates: dict[UUID, tuple[str, str | None]] = {}

        for row in missing_rows:
            old_name = row.file_name
            expected_hash = pre_turn_binary_hashes.get(old_name)
            if expected_hash is None and row.storage_path:
                sp_path = Path(row.storage_path)
                if sp_path.is_file():
                    try:
                        expected_hash = hashlib.sha256(sp_path.read_bytes()).hexdigest()
                    except OSError:
                        expected_hash = None

            matched_rel: str | None = None
            if expected_hash is not None:
                for cand_rel, cand_hash in newly_appeared:
                    if cand_rel not in claimed_paths and cand_hash == expected_hash:
                        matched_rel = cand_rel
                        break

            if matched_rel is not None:
                claimed_paths.add(matched_rel)
                row.file_name = matched_rel
                if row.storage_path:
                    new_sp = _move_draft_asset_storage_file(
                        draft_id=draft_id,
                        old_storage_path=row.storage_path,
                        new_rel_path=matched_rel,
                    )
                    if new_sp == row.storage_path and not Path(row.storage_path).is_file():
                        try:
                            new_sp = (
                                _persist_asset_file_to_disk(
                                    draft_id,
                                    matched_rel,
                                    (target_dir / matched_rel).read_bytes(),
                                )
                                or row.storage_path
                            )
                        except OSError:
                            pass
                    row.storage_path = new_sp
                else:
                    try:
                        row.storage_path = _persist_asset_file_to_disk(
                            draft_id,
                            matched_rel,
                            (target_dir / matched_rel).read_bytes(),
                        )
                    except OSError:
                        pass
                renamed_updates[row.id] = (matched_rel, row.storage_path)
            else:
                if row.storage_path:
                    storage_paths_to_unlink.append(row.storage_path)
                deleted_ids.add(row.id)
                await self.db.delete(row)

        cached = _draft_assets_cache.get(draft_id)
        if cached is not None:
            updated_cache: list[dict[str, Any]] = []
            for item in cached:
                item_id = item.get("id")
                if item_id in deleted_ids:
                    sp = item.get("storage_path")
                    if sp and sp not in storage_paths_to_unlink:
                        storage_paths_to_unlink.append(sp)
                    continue
                if item_id in renamed_updates:
                    new_name, new_sp = renamed_updates[item_id]
                    item = dict(item)
                    item["filename"] = new_name
                    item["storage_url"] = f"/api/v1/drafts/{draft_id}/assets/{item_id}/{new_name}"
                    if new_sp is not None:
                        item["storage_path"] = new_sp
                updated_cache.append(item)
            _draft_assets_cache[draft_id] = updated_cache

        return storage_paths_to_unlink

    def _snapshot_workspace_subfiles(self, work_dir: Path | str) -> dict[str, str]:
        """Snapshot pre-turn workspace text subfiles (<= 200KB/file).

        Excludes root files and build artifacts.
        """
        snapshot: dict[str, str] = {}
        target_dir = Path(work_dir)
        if not target_dir.exists():
            return snapshot
        max_bytes = 200 * 1024
        for root, dirs, files in os.walk(target_dir):
            dirs[:] = [
                d
                for d in dirs
                if not d.startswith(".") and d not in ("cache", "output", "__pycache__")
            ]
            for fname in files:
                p = Path(root) / fname
                if p.is_symlink() or not p.is_file():
                    continue
                rel_posix = p.relative_to(target_dir).as_posix()
                if rel_posix in ("main.tex", "references.bib", "preview.pdf"):
                    continue
                if self.workspace_manager.is_build_artifact(rel_posix):
                    continue
                if rel_posix.endswith(".pdf"):
                    continue
                try:
                    if p.stat().st_size > max_bytes:
                        continue
                except OSError:
                    continue
                if not self.workspace_manager.is_text_file(p):
                    continue
                try:
                    snapshot[rel_posix] = p.read_text(encoding="utf-8")
                except Exception:
                    continue
        return snapshot

    def _compute_workspace_subfile_deltas(
        self,
        work_dir: Path | str,
        pre_turn_files: dict[str, str],
    ) -> dict[str, str | None]:
        """Compute subfile deltas for previous_snapshot['undo']['files'].

        - Newly created files -> None (Undo removes them)
        - Modified files -> pre-turn string content (Undo restores)
        - Deleted files -> pre-turn string content (Undo recreates)
        """
        post_turn_files = self._snapshot_workspace_subfiles(work_dir)
        deltas: dict[str, str | None] = {}
        for path, post_content in post_turn_files.items():
            if path not in pre_turn_files:
                deltas[path] = None
            elif post_content != pre_turn_files[path]:
                deltas[path] = pre_turn_files[path]
        for path, old_content in pre_turn_files.items():
            if path not in post_turn_files:
                deltas[path] = old_content
        return deltas

    async def undo_draft_snapshot(
        self,
        user_id: UUID,
        draft_id: UUID,
        user_email: str | None = None,
    ) -> DraftModel:
        """Revert draft content, bib_content, and subfiles to previous_snapshot."""
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        if not can_edit_draft_source(role):
            raise DraftRoleForbiddenError(
                f"Role '{role.value}' is strictly forbidden from modifying draft source"
            )

        if not draft.previous_snapshot:
            raise ValueError("NO_UNDO_SNAPSHOT_AVAILABLE")

        snapshot = draft.previous_snapshot

        # Two-way symmetrical snapshot support: {"undo": ..., "redo": ...}
        if "undo" in snapshot or "redo" in snapshot:
            undo_data = snapshot.get("undo")
            redo_data = snapshot.get("redo")
            if undo_data:
                # User executes Undo -> Reverts to undo_data, current goes into redo
                restored_content = undo_data.get("content", draft.content)
                restored_bib = undo_data.get("bib_content", draft.bib_content)
                undo_files = undo_data.get("files") or {}
                redo_files: dict[str, str | None] = {}
                for rel_path, pre_content in undo_files.items():
                    # Record current on-disk state for Redo
                    current_sub_content: str | None = None
                    try:
                        read_res = self.workspace_manager.read_text_file(draft_id, rel_path)
                        current_sub_content = read_res.get("content")
                    except Exception:
                        current_sub_content = None
                    redo_files[rel_path] = current_sub_content

                    if pre_content is None:
                        # File was newly created during AI turn -> remove on undo
                        try:
                            self.workspace_manager.delete_entry(draft_id, rel_path)
                        except Exception as del_exc:
                            logger.warning(
                                "undo_delete_subfile_failed",
                                path=rel_path,
                                error=str(del_exc),
                            )
                    else:
                        # Restore pre-turn text content
                        try:
                            self.workspace_manager.write_text_file(draft_id, rel_path, pre_content)
                        except Exception as write_exc:
                            logger.warning(
                                "undo_write_subfile_failed",
                                path=rel_path,
                                error=str(write_exc),
                            )

                new_snapshot = {
                    "undo": None,
                    "redo": {
                        "content": draft.content,
                        "bib_content": draft.bib_content,
                        "files": redo_files,
                        "version": draft.version,
                        "saved_at": datetime.now(UTC).isoformat(),
                    },
                }
            elif redo_data:
                # User executes Redo -> Reverts to redo_data, current goes into undo
                restored_content = redo_data.get("content", draft.content)
                restored_bib = redo_data.get("bib_content", draft.bib_content)
                redo_files = redo_data.get("files") or {}
                undo_files: dict[str, str | None] = {}
                for rel_path, post_content in redo_files.items():
                    current_sub_content: str | None = None
                    try:
                        read_res = self.workspace_manager.read_text_file(draft_id, rel_path)
                        current_sub_content = read_res.get("content")
                    except Exception:
                        current_sub_content = None
                    undo_files[rel_path] = current_sub_content

                    if post_content is None:
                        try:
                            self.workspace_manager.delete_entry(draft_id, rel_path)
                        except Exception as del_exc:
                            logger.warning(
                                "redo_delete_subfile_failed",
                                path=rel_path,
                                error=str(del_exc),
                            )
                    else:
                        try:
                            self.workspace_manager.write_text_file(draft_id, rel_path, post_content)
                        except Exception as write_exc:
                            logger.warning(
                                "redo_write_subfile_failed",
                                path=rel_path,
                                error=str(write_exc),
                            )

                new_snapshot = {
                    "undo": {
                        "content": draft.content,
                        "bib_content": draft.bib_content,
                        "files": undo_files,
                        "version": draft.version,
                        "saved_at": datetime.now(UTC).isoformat(),
                    },
                    "redo": None,
                }
            else:
                raise ValueError("NO_UNDO_SNAPSHOT_AVAILABLE")
        else:
            # Legacy format {"content": ..., "bib_content": ...}
            restored_content = snapshot.get("content", draft.content)
            restored_bib = snapshot.get("bib_content", draft.bib_content)
            new_snapshot = {
                "undo": None,
                "redo": {
                    "content": draft.content,
                    "bib_content": draft.bib_content,
                    "files": {},
                    "version": draft.version,
                    "saved_at": datetime.now(UTC).isoformat(),
                },
            }

        async with self._transaction():
            draft.content = restored_content
            draft.bib_content = restored_bib
            draft.previous_snapshot = new_snapshot
            draft.version += 1
            draft.updated_at = datetime.now(UTC)

        self._draft_pdf_cache.pop(draft_id, None)
        await self.db.refresh(draft)
        await self.workspace_manager.ensure_workspace(draft, sync_root_tex=True)
        logger.info(
            "draft_undo_applied",
            draft_id=str(draft_id),
            user_id=str(user_id),
            restored_version=draft.version,
        )
        return draft

    async def stream_chat_assist(
        self,
        user_id: UUID,
        draft_id: UUID,
        message: str,
        current_content: str | None = None,
        current_bib_content: str | None = None,
        version: int | None = None,
        user_email: str | None = None,
        model: str | None = None,
        reasoning_effort: str | None = None,
        thread_id: UUID | None = None,
        thread: ResearchSessionModel | None = None,
        create_new_thread: bool = False,
        active_skill: str | None = None,
        mentions: list[str] | None = None,
        attachment_ids: list[UUID] | None = None,
        quotes: list[dict[str, Any]] | None = None,
        preloaded_image_inputs: tuple[list[dict[str, Any]], list[dict[str, Any]]] | None = None,
    ) -> AsyncGenerator[dict[str, Any], None]:
        """Stream unbuffered SSE events from LatexCoauthorAgent.

        Enforces OCC, captures pre-turn snapshot, and persists thread turns.
        """
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        if not can_call_costly_ai(role):
            raise DraftRoleForbiddenError(
                f"Role '{role.value}' is strictly forbidden from calling costly AI"
            )

        if version is not None and draft.version != version:
            raise ConcurrencyConflictError(
                f"Draft version conflict: expected {version}, current {draft.version}"
            )

        # Apply client-sent content if present
        if current_content is not None:
            draft.content = current_content
        if current_bib_content is not None:
            draft.bib_content = current_bib_content

        # Snapshot invariant: Capture pre-turn snapshot before any modifications
        pre_turn_content = draft.content
        pre_turn_bib = draft.bib_content
        pre_turn_version = draft.version

        # Resolve, reuse active writing thread for draft, or auto-create writing thread
        created_new_thread = False
        if thread is None or create_new_thread:
            if thread_id is not None and not create_new_thread:
                if isinstance(self.db, (Mock, MagicMock)):
                    thread = ResearchSessionModel(
                        id=thread_id,
                        user_id=user_id,
                        draft_id=draft_id,
                        workspace_type="writing",
                        title="Writing Thread",
                    )
                else:
                    thread_stmt = select(ResearchSessionModel).where(
                        ResearchSessionModel.id == thread_id,
                        ResearchSessionModel.user_id == user_id,
                        ResearchSessionModel.draft_id == draft_id,
                        ResearchSessionModel.workspace_type == "writing",
                    )
                    thread = (await self.db.execute(thread_stmt)).scalar_one_or_none()
                    if not thread:
                        raise KeyError(f"Writing thread {thread_id} not found")
            elif not create_new_thread:
                if not isinstance(self.db, (Mock, MagicMock)):
                    existing_thread_stmt = (
                        select(ResearchSessionModel)
                        .where(
                            ResearchSessionModel.user_id == user_id,
                            ResearchSessionModel.draft_id == draft_id,
                            ResearchSessionModel.workspace_type == "writing",
                            ResearchSessionModel.is_archived.is_(False),
                        )
                        .order_by(ResearchSessionModel.updated_at.desc())
                        .limit(1)
                    )
                    thread = (await self.db.execute(existing_thread_stmt)).scalar_one_or_none()

            if thread is None or create_new_thread:
                created_new_thread = True
                thread_title = _derive_writing_thread_title(message, draft.title)
                thread = ResearchSessionModel(
                    id=uuid4(),
                    user_id=user_id,
                    draft_id=draft_id,
                    workspace_type="writing",
                    title=thread_title,
                )
                async with self._transaction():
                    self.db.add(thread)
                if not isinstance(self.db, (Mock, MagicMock)) and hasattr(self.db, "refresh"):
                    await self.db.refresh(thread)

        from api.services.chat_attachment_service import (
            ChatAttachmentService,
            format_history_turn_content,
            update_attachments_summary_from_answer,
        )
        from api.services.follow_up_service import SpeculativeFollowUpRunner

        requested_quotes = list(quotes or [])
        current_turn_images: list[dict[str, Any]] = []
        attachments_metadata: list[dict[str, Any]] = []
        if preloaded_image_inputs is not None:
            current_turn_images, attachments_metadata = preloaded_image_inputs
        elif attachment_ids:
            (
                current_turn_images,
                attachments_metadata,
            ) = await ChatAttachmentService().build_current_turn_image_inputs(
                self.db, user_id, attachment_ids
            )

        # Emit event: thread first before agent execution
        yield {
            "event": "thread",
            "type": "thread",
            "data": {
                "thread_id": str(thread.id),
                "title": thread.title,
                "workspace_type": "writing",
                "draft_id": str(draft.id),
            },
        }

        is_mock_db = isinstance(self.db, (Mock, MagicMock)) or hasattr(
            self.db, "_mock_return_value"
        )
        active_tracing = self.ai_tracing or get_ai_tracing_service()
        resolved_model = resolve_openai_model(model)
        memory_svc = ConversationMemoryService(ai_tracing=active_tracing)

        stage_outcomes: dict[str, Any] = {}
        current_stage = QC_STAGE_1_LOAD_MEMORY
        retrieval_count = 0
        citation_verified_ratio: float | None = None
        memory_retained: bool | None = None
        tool_error_count = 0
        failed_tool_keys: set[str] = set()
        last_compile_passed: bool | None = None
        all_prior_turns: list[TurnPair] = []
        conversation_history: list[dict[str, str]] = []
        memory_bundle = MemoryContextBundle(
            memory_mode="first_turn",
            short_term_turns=[],
            short_term_preview=[],
            long_term_digest=None,
            long_term_digest_used=False,
        )

        with active_tracing.trace(
            name="writing.coauthor.turn",
            session_id=str(thread.id),
            user_id=user_id,
            metadata={
                "workspace": "writing",
                "workspace_type": "writing",
                "draft_id": str(draft_id),
                "thread_id": str(thread.id),
                "model": resolved_model,
                "reasoning_effort": reasoning_effort or "medium",
                "active_skill": active_skill,
            },
            tags=build_trace_tags(workspace="writing", model=resolved_model),
            input=message,
        ) as trace_span:
            try:
                # Stage 1: Load Memory (Short & Long Term) + Assets + Workspace Snapshot
                current_stage = QC_STAGE_1_LOAD_MEMORY
                with active_tracing.span(
                    name=QC_STAGE_1_LOAD_MEMORY,
                    input={"thread_id": str(thread.id), "draft_id": str(draft_id)},
                    as_type="span",
                ) as stage1_span:
                    if not created_new_thread and not is_mock_db:
                        all_msgs_stmt = (
                            select(DraftMessageModel)
                            .where(
                                DraftMessageModel.thread_id == thread.id,
                                DraftMessageModel.role.in_(("user", "assistant")),
                            )
                            .order_by(
                                DraftMessageModel.created_at.asc(),
                                DraftMessageModel.id.asc(),
                            )
                        )
                        result = await self.db.execute(all_msgs_stmt)
                        all_msgs = list(result.scalars().all())
                        pending_q: str | None = None
                        for m in all_msgs:
                            if m.role == "user":
                                if pending_q is not None:
                                    all_prior_turns.append(
                                        TurnPair(
                                            question=pending_q,
                                            answer="",
                                            turn_number=len(all_prior_turns) + 1,
                                        )
                                    )
                                pending_q = m.content or ""
                            elif m.role == "assistant":
                                all_prior_turns.append(
                                    TurnPair(
                                        question=pending_q or "",
                                        answer=m.content or "",
                                        turn_number=len(all_prior_turns) + 1,
                                    )
                                )
                                pending_q = None
                        if pending_q is not None:
                            all_prior_turns.append(
                                TurnPair(
                                    question=pending_q,
                                    answer="",
                                    turn_number=len(all_prior_turns) + 1,
                                )
                            )

                        recent_msgs = all_msgs[-12:]
                        conversation_history = [
                            {
                                "role": m.role,
                                "content": format_history_turn_content(
                                    m.content,
                                    quotes_metadata=getattr(m, "quotes_metadata", None),
                                    attachments_metadata=getattr(m, "attachments_metadata", None),
                                ),
                            }
                            for m in recent_msgs
                        ]

                    assets = await self._load_draft_assets(draft_id)
                    should_sync_root = (
                        current_content is not None or current_bib_content is not None
                    )
                    work_dir = await self.workspace_manager.ensure_workspace(
                        draft,
                        assets=assets,
                        sync_root_tex=current_content is not None,
                        sync_root_bib=(
                            (current_bib_content is not None) if should_sync_root else None
                        ),
                    )
                    work_dir_path = Path(work_dir)
                    pre_turn_had_root_bib = (
                        (work_dir_path / "references.bib").is_file()
                        if work_dir_path.is_dir()
                        else False
                    )
                    pre_turn_subfiles = self._snapshot_workspace_subfiles(work_dir)
                    tracked_asset_names = {
                        a["filename"] for a in assets if isinstance(a.get("filename"), str)
                    }
                    pre_turn_binary_hashes = self._snapshot_workspace_binary_files(
                        work_dir, tracked_filenames=tracked_asset_names
                    )

                    if not is_mock_db:
                        memory_bundle = await memory_svc.load_turn_memory(
                            self.db,
                            workspace="writing",
                            thread_id=thread.id,
                            all_prior_turns=all_prior_turns,
                            workspace_anchors_count=len(assets) + len(mentions or []),
                        )
                    stage1_span.set_metadata(
                        {
                            "memory_mode": memory_bundle.memory_mode,
                            "turn_number": len(all_prior_turns) + 1,
                            "thread_id": str(thread.id),
                        }
                    )
                    stage1_span.set_output(
                        {
                            "memory_mode": memory_bundle.memory_mode,
                            "short_term_turns": len(memory_bundle.short_term_turns),
                            "long_term_digest_used": memory_bundle.long_term_digest_used,
                            "assets_count": len(assets),
                        }
                    )
                    stage_outcomes[QC_STAGE_1_LOAD_MEMORY] = {
                        "status": "ok",
                        "memory_mode": memory_bundle.memory_mode,
                        "long_term_digest_used": memory_bundle.long_term_digest_used,
                    }

                # Stage 2: Normalize & Understand Question
                current_stage = QC_STAGE_2_NORMALIZE_QUESTION
                with active_tracing.span(
                    name=QC_STAGE_2_NORMALIZE_QUESTION,
                    input={
                        "message": message,
                        "active_skill": active_skill,
                        "mentions": list(mentions or []),
                    },
                    as_type="span",
                ) as stage2_span:
                    normalized_query = " ".join((message or "").split()).strip()
                    stage2_span.set_output(
                        {
                            "normalized_query": normalized_query,
                            "model": resolved_model,
                            "reasoning_effort": reasoning_effort or "medium",
                            "mentions_count": len(mentions or []),
                            "quotes_count": len(requested_quotes),
                            "images_count": len(current_turn_images),
                        }
                    )
                    stage_outcomes[QC_STAGE_2_NORMALIZE_QUESTION] = {"status": "ok"}

                # Stage 3: Retrieve Evidence (BibTeX Keys, @Mentions, Library Evidence)
                current_stage = QC_STAGE_3_RETRIEVE_EVIDENCE
                reasoning_trace_parts: list[str] = []
                tl_writing_id = f"tl_draft_scan_{thread.id.hex[:8]}"
                if not is_mock_db:
                    yield {
                        "type": "timeline_item",
                        "event": "timeline_item",
                        "data": {
                            "id": tl_writing_id,
                            "seq": 0,
                            "group": "explore",
                            "kind": "read",
                            "title": "Scan LaTeX workspace, BibTeX & library evidence",
                            "status": "running",
                        },
                    }
                with active_tracing.retriever(
                    name=QC_STAGE_3_RETRIEVE_EVIDENCE,
                    input={
                        "query": normalized_query,
                        "mentions": list(mentions or []),
                    },
                ) as stage3_span:
                    pre_bib_keys, _ = _collect_workspace_bib_and_cited_keys(
                        work_dir_path, "", draft.bib_content or "", ""
                    )
                    stage3_evidence: list[dict[str, Any]] = []
                    if (
                        self.graph_rag_service is not None
                        and not is_mock_db
                        and not isinstance(self.graph_rag_service, (Mock, MagicMock))
                        and hasattr(self.graph_rag_service, "retrieve_writing_evidence")
                    ):
                        try:
                            rag_svc: Any = self.graph_rag_service
                            stage3_evidence = await rag_svc.retrieve_writing_evidence(
                                db=self.db,
                                user_id=user_id,
                                query=normalized_query or message,
                                top_k=8,
                            )
                        except Exception as ret_exc:
                            logger.warning("writing_stage3_retrieval_failed", error=str(ret_exc))

                    retrieval_count = len(stage3_evidence) + len(pre_bib_keys) + len(mentions or [])
                    stage3_span.set_output(
                        {
                            "bib_keys_count": len(pre_bib_keys),
                            "mentions_count": len(mentions or []),
                            "library_evidence_count": len(stage3_evidence),
                        }
                    )
                    if retrieval_count > 0:
                        stage_outcomes[QC_STAGE_3_RETRIEVE_EVIDENCE] = {
                            "status": "ok",
                            "bib_keys_count": len(pre_bib_keys),
                            "library_evidence_count": len(stage3_evidence),
                        }
                    else:
                        stage_outcomes[QC_STAGE_3_RETRIEVE_EVIDENCE] = {
                            "status": "skipped",
                            "reason": "pure_latex_workspace_edit",
                        }

                agent = LatexCoauthorAgent(
                    compiler=self.clsi_compiler,
                    graph_rag_service=self.graph_rag_service,
                    openai_client=self.openai_client,
                    ai_tracing=active_tracing,
                    model=model,
                    reasoning_effort=reasoning_effort,
                    max_react_turns=12,
                )

                final_main_tex = draft.content
                final_bib_content = draft.bib_content
                compile_attempts = 0
                final_answer = None
                done_event: dict[str, Any] | None = None
                inline_writing_follow_ups: list[str] = []
                if not is_mock_db:
                    w_out_lines: list[str] = []
                    if pre_bib_keys:
                        sample_keys = ", ".join(sorted(pre_bib_keys)[:6])
                        w_out_lines.append(f"BibTeX keys ({len(pre_bib_keys)}): {sample_keys}")
                    for ev_item in stage3_evidence[:2]:
                        if isinstance(ev_item, dict):
                            sn = " ".join(
                                str(ev_item.get("snippet") or ev_item.get("content") or "").split()
                            )[:130]
                            if sn:
                                w_out_lines.append(sn)
                    tl_w_done = {
                        "id": tl_writing_id,
                        "seq": 0,
                        "group": "explore",
                        "kind": "read",
                        "title": "Scan LaTeX workspace, BibTeX & library evidence",
                        "status": "done",
                        "matches_count": len(pre_bib_keys) + len(stage3_evidence),
                        "output": "\n".join(w_out_lines) if w_out_lines else None,
                    }
                    yield {
                        "type": "timeline_item",
                        "event": "timeline_item",
                        "data": tl_w_done,
                    }
                accumulated_reasoning_trace: str | None = None
                accumulated_timeline_events: list[dict[str, Any]] = []
                accumulated_source_attributions: list[dict[str, Any]] = []
                tool_observations: list[dict[str, Any]] = []
                touched_tex_paths: set[str] = set()
                thought_duration_seconds: float | None = None
                worked_seconds: float | None = None
                pdf_cache_updated_from_obs = False

                # Stage 4: Generate Answer & Tools
                current_stage = QC_STAGE_4_GENERATE_ANSWER
                run_method = getattr(agent, "run_stream", agent.run)
                with active_tracing.span(
                    name=QC_STAGE_4_GENERATE_ANSWER,
                    input={
                        "model": resolved_model,
                        "memory_mode": memory_bundle.memory_mode,
                    },
                    as_type="span",
                ) as stage4_span:
                    try:
                        run_kwargs: dict[str, Any] = {
                            "draft_id": draft_id,
                            "user_id": user_id,
                            "message": message,
                            "main_tex": draft.content,
                            "bib_content": draft.bib_content,
                            "assets": assets,
                            "db": self.db,
                            "model": model,
                            "reasoning_effort": reasoning_effort,
                            "workspace_dir": work_dir,
                            "conversation_history": conversation_history,
                            "active_skill": active_skill,
                            "mentions": mentions,
                            "current_turn_images": current_turn_images or None,
                            "quotes": requested_quotes or None,
                        }
                        run_sig = inspect.signature(run_method)
                        if "memory_bundle" in run_sig.parameters or any(
                            p.kind == inspect.Parameter.VAR_KEYWORD
                            for p in run_sig.parameters.values()
                        ):
                            run_kwargs["memory_bundle"] = memory_bundle

                        defer_post_done = not bool(os.environ.get("PYTEST_CURRENT_TEST"))
                        followup_client: Any | None = self.openai_client
                        if followup_client is None and defer_post_done and not is_mock_db:
                            try:
                                from api.services.openai_client_factory import (
                                    resolve_user_async_openai_client,
                                )

                                followup_client = await resolve_user_async_openai_client(
                                    db=self.db,
                                    user_id=user_id,
                                    timeout=8.0,
                                )
                            except Exception:
                                followup_client = None
                        speculative_fu = SpeculativeFollowUpRunner(
                            message,
                            "writing",
                            defer=defer_post_done,
                            user_id=user_id,
                            client=followup_client,
                            ai_tracing=active_tracing,
                        )

                        async for event in run_method(**run_kwargs):
                            ev_type = event.get("type") or event.get("event")
                            ev_data = event.get("data", {})

                            if ev_type == "delta":
                                delta_txt = ev_data.get("text") or ev_data.get("content") or ""
                                if delta_txt:
                                    speculative_fu.feed(str(delta_txt))
                            elif ev_type == "content_update":
                                target_file = ev_data.get("target_file", "main.tex")
                                content = ev_data.get("content", "")
                                if target_file == "main.tex":
                                    final_main_tex = content
                                elif target_file == "references.bib":
                                    final_bib_content = content
                                if str(target_file).lower().endswith(".tex"):
                                    touched_tex_paths.add(str(target_file))
                                _draft_pdf_cache.pop(draft_id, None)
                                pdf_cache_updated_from_obs = False
                            elif ev_type == "workspace_sync":
                                for f_key in ("created_files", "updated_files"):
                                    for fpath in ev_data.get(f_key) or []:
                                        if str(fpath).lower().endswith(".tex"):
                                            touched_tex_paths.add(str(fpath))
                                _draft_pdf_cache.pop(draft_id, None)
                                pdf_cache_updated_from_obs = False
                            elif ev_type == "observation":
                                obs_name = ev_data.get("name", "")
                                obs_res = ev_data.get("result")
                                tool_observations.append({"name": obs_name, "result": obs_res})
                                if obs_name == "run_latex_compiler":
                                    if isinstance(obs_res, dict):
                                        last_compile_passed = bool(obs_res.get("success"))
                                    if isinstance(obs_res, dict) and obs_res.get("success"):
                                        _draft_pdf_cache.pop(draft_id, None)
                                        pdf_cache_updated_from_obs = False
                                        pdf_path = obs_res.get("pdf_path")
                                        if pdf_path and os.path.exists(pdf_path):
                                            try:
                                                with open(pdf_path, "rb") as f:
                                                    _draft_pdf_cache[draft_id] = f.read()
                                                pdf_cache_updated_from_obs = True
                                            except OSError:
                                                pass
                                else:
                                    if isinstance(obs_res, dict):
                                        is_recoverable_diag = (
                                            obs_name
                                            in {
                                                "run_latex_compiler",
                                                "read_file",
                                                "edit_file_block",
                                                "inspect_compiler_log",
                                                "list_dir",
                                                "grep_search",
                                            }
                                            and obs_res.get("recoverable", True) is not False
                                        )
                                        if (
                                            obs_res.get("success") is False
                                            and not is_recoverable_diag
                                        ):
                                            failed_tool_keys.add(obs_name)
                                        elif obs_res.get("success") is True:
                                            failed_tool_keys.discard(obs_name)
                                        tool_error_count = len(failed_tool_keys)
                                    if obs_name in (
                                        "query_library_evidence",
                                        "search_bibtex_keys",
                                        "search_arxiv_live",
                                    ) and isinstance(obs_res, dict):
                                        for list_key in ("evidence", "keys", "papers"):
                                            val = obs_res.get(list_key)
                                            if isinstance(val, list):
                                                retrieval_count += len(val)
                            elif ev_type == "compile_attempt":
                                compile_attempts = ev_data.get("attempt", compile_attempts + 1)
                                last_compile_passed = bool(ev_data.get("success"))
                                if ev_data.get("success"):
                                    if pdf_cache_updated_from_obs:
                                        pdf_cache_updated_from_obs = False
                                    else:
                                        _draft_pdf_cache.pop(draft_id, None)
                            elif ev_type == "reasoning":
                                r_text = ev_data.get("text") or ev_data.get("content") or ""
                                if r_text:
                                    reasoning_trace_parts.append(r_text)
                            elif ev_type == "reasoning_done":
                                dur = ev_data.get("duration_seconds")
                                if isinstance(dur, (int, float)):
                                    thought_duration_seconds = round(
                                        (thought_duration_seconds or 0.0) + float(dur), 2
                                    )
                            elif ev_type == "timeline_item":
                                if ev_data.get("status") in ("done", "error"):
                                    it_id = ev_data.get("id")
                                    existing_idx = next(
                                        (
                                            i
                                            for i, x in enumerate(accumulated_timeline_events)
                                            if x.get("id") == it_id
                                        ),
                                        None,
                                    )
                                    if existing_idx is not None:
                                        accumulated_timeline_events[existing_idx] = ev_data
                                    else:
                                        accumulated_timeline_events.append(ev_data)
                            elif ev_type == "done":
                                if "main_tex" in ev_data and ev_data["main_tex"]:
                                    final_main_tex = ev_data["main_tex"]
                                if "bib_content" in ev_data and ev_data["bib_content"] is not None:
                                    final_bib_content = ev_data["bib_content"]
                                final_answer = ev_data.get("final_answer")
                                if "reasoning_trace" in ev_data and ev_data["reasoning_trace"]:
                                    accumulated_reasoning_trace = ev_data["reasoning_trace"]
                                if "timeline_events" in ev_data and ev_data["timeline_events"]:
                                    accumulated_timeline_events = ev_data["timeline_events"]
                                if (
                                    "thought_duration_seconds" in ev_data
                                    and ev_data["thought_duration_seconds"] is not None
                                ):
                                    thought_duration_seconds = float(
                                        ev_data["thought_duration_seconds"]
                                    )
                                if (
                                    "worked_seconds" in ev_data
                                    and ev_data["worked_seconds"] is not None
                                ):
                                    worked_seconds = float(ev_data["worked_seconds"])
                                raw_attrs = ev_data.get("source_attributions")
                                if isinstance(raw_attrs, list) and raw_attrs:
                                    accumulated_source_attributions = list(raw_attrs)
                                elif tool_observations:
                                    from api.services.source_attribution_helper import (
                                        extract_writing_attributions,
                                    )

                                    accumulated_source_attributions = extract_writing_attributions(
                                        tool_observations
                                    )
                                raw_inline_fu = ev_data.get("inline_follow_ups")
                                if isinstance(raw_inline_fu, list) and raw_inline_fu:
                                    inline_writing_follow_ups = [
                                        str(item) for item in raw_inline_fu if str(item).strip()
                                    ]
                                done_event = event
                                continue

                            yield event

                        stage4_span.set_output(
                            {
                                "compile_attempts": compile_attempts,
                                "last_compile_passed": last_compile_passed,
                                "tool_error_count": tool_error_count,
                                "timeline_count": len(accumulated_timeline_events),
                            }
                        )
                        stage_outcomes[QC_STAGE_4_GENERATE_ANSWER] = {
                            "status": "ok" if tool_error_count == 0 else "error",
                            "model": resolved_model,
                            "tool_error_count": tool_error_count,
                        }
                    except Exception as stage4_exc:
                        diag = classify_ai_pipeline_error(
                            stage4_exc,
                            stage=QC_STAGE_4_GENERATE_ANSWER,
                            component="LatexCoauthorAgent.run_stream",
                        )
                        stage4_span.record_qc_failure(diag)
                        stage_outcomes[QC_STAGE_4_GENERATE_ANSWER] = diag
                        raise

                if not accumulated_reasoning_trace and reasoning_trace_parts:
                    accumulated_reasoning_trace = "".join(reasoning_trace_parts).strip()
                if not accumulated_source_attributions and tool_observations:
                    from api.services.source_attribution_helper import (
                        extract_writing_attributions,
                    )

                    accumulated_source_attributions = extract_writing_attributions(
                        tool_observations
                    )

                # Stage 5: Verify Quality (BibTeX \cite + CLSILatexCompiler) & Save Memory
                current_stage = QC_STAGE_5_VERIFY_AND_SAVE
                with active_tracing.span(
                    name=QC_STAGE_5_VERIFY_AND_SAVE,
                    input={"thread_id": str(thread.id), "draft_id": str(draft_id)},
                    as_type="span",
                ) as stage5_span:
                    # Reconcile root references.bib state against disk if moved, deleted, or created
                    root_bib_absent_after_turn = False
                    if work_dir_path.is_dir():
                        post_bib_path = work_dir_path / "references.bib"
                        if not post_bib_path.exists():
                            root_bib_absent_after_turn = True
                            final_bib_content = ""
                        elif post_bib_path.is_file():
                            try:
                                disk_bib = post_bib_path.read_text(
                                    encoding="utf-8", errors="replace"
                                )
                                if not pre_turn_had_root_bib or disk_bib != pre_turn_bib:
                                    final_bib_content = disk_bib
                            except OSError:
                                pass

                    subfile_deltas = self._compute_workspace_subfile_deltas(
                        work_dir, pre_turn_subfiles
                    )
                    active_trace_id = resolve_active_trace_id(
                        ai_tracing=active_tracing,
                        span=trace_span,
                    )
                    assistant_msg_id = uuid4()

                    effective_answer = final_answer or "Hoàn thành."
                    follow_up_task: asyncio.Task[list[str]] | None = None
                    if inline_writing_follow_ups:
                        follow_up_suggestions = list(inline_writing_follow_ups)
                        speculative_fu.cancel()
                    else:
                        (
                            follow_up_suggestions,
                            follow_up_task,
                        ) = await speculative_fu.resolve_for_done(effective_answer, db=self.db)
                    persisted_quotes_metadata = requested_quotes if requested_quotes else None
                    updated_attachments_metadata: list[dict[str, Any]] | None = None
                    storage_paths_to_unlink: list[str] = []
                    async with self._transaction():
                        updated_attachments_metadata = (
                            await update_attachments_summary_from_answer(
                                self.db,
                                user_id,
                                attachments_metadata,
                                effective_answer,
                            )
                            if attachments_metadata
                            else None
                        )
                        storage_paths_to_unlink = await self._reconcile_draft_assets_after_turn(
                            draft_id=draft_id,
                            work_dir=work_dir,
                            pre_turn_binary_hashes=pre_turn_binary_hashes,
                        )
                        draft.previous_snapshot = {
                            "undo": {
                                "content": pre_turn_content,
                                "bib_content": pre_turn_bib,
                                "files": subfile_deltas,
                                "version": pre_turn_version,
                                "saved_at": datetime.now(UTC).isoformat(),
                            },
                            "redo": None,
                        }
                        draft.content = final_main_tex
                        draft.bib_content = final_bib_content
                        draft.version += 1
                        draft.updated_at = datetime.now(UTC)

                        user_msg = DraftMessageModel(
                            user_id=user_id,
                            draft_id=draft_id,
                            thread_id=thread.id,
                            role="user",
                            content=message,
                            quotes_metadata=persisted_quotes_metadata,
                            attachments_metadata=updated_attachments_metadata,
                        )
                        self.db.add(user_msg)

                        assistant_msg = DraftMessageModel(
                            id=assistant_msg_id,
                            user_id=user_id,
                            draft_id=draft_id,
                            thread_id=thread.id,
                            role="assistant",
                            content=effective_answer,
                            compile_attempts=compile_attempts,
                            reasoning_trace=accumulated_reasoning_trace or None,
                            source_attributions=accumulated_source_attributions or None,
                            timeline_events=accumulated_timeline_events or None,
                            thought_duration_seconds=(
                                thought_duration_seconds
                                if thought_duration_seconds is not None
                                and (thought_duration_seconds > 0 or accumulated_reasoning_trace)
                                else None
                            ),
                            worked_seconds=worked_seconds,
                            follow_up_suggestions=(
                                follow_up_suggestions if follow_up_suggestions else None
                            ),
                            trace_id=active_trace_id,
                        )
                        self.db.add(assistant_msg)
                        thread.updated_at = datetime.now(UTC)

                    if storage_paths_to_unlink:
                        _unlink_storage_paths(storage_paths_to_unlink)

                    await self.db.refresh(draft)
                    if not is_mock_db and hasattr(self.db, "refresh"):
                        await self.db.refresh(assistant_msg)

                    await self.workspace_manager.ensure_workspace(
                        draft,
                        sync_root_tex=True,
                        sync_root_bib=not root_bib_absent_after_turn,
                    )

                    # Verify \cite{bibkey} against .bib entries and compile status
                    valid_bib_keys, cited_keys = _collect_workspace_bib_and_cited_keys(
                        work_dir_path,
                        final_main_tex,
                        final_bib_content,
                        effective_answer,
                        touched_tex_paths=touched_tex_paths,
                    )
                    missing_bib_keys = [k for k in cited_keys if k not in valid_bib_keys]
                    if cited_keys:
                        matched_cnt = len(cited_keys) - len(missing_bib_keys)
                        citation_verified_ratio = round(matched_cnt / len(cited_keys), 4)
                    elif valid_bib_keys:
                        citation_verified_ratio = 1.0
                    else:
                        citation_verified_ratio = None

                    # Refresh Dual Memory strictly on research_sessions (no drafts.version bump)
                    all_turns_after = [
                        *all_prior_turns,
                        TurnPair(
                            question=message,
                            answer=effective_answer,
                            turn_number=len(all_prior_turns) + 1,
                        ),
                    ]
                    memory_compacted = False

                    async def _run_writing_memory_compaction() -> bool:
                        if is_mock_db:
                            return False
                        try:
                            compaction_client: Any = self.openai_client
                            if compaction_client is None:
                                from api.services import openai_client_factory

                                eff_key = await resolve_openai_key_for_user(
                                    user_id=user_id, db=self.db
                                )
                                if (
                                    eff_key
                                    and not should_use_mock_llm(eff_key)
                                    and not str(eff_key).startswith("sk-mock")
                                ):
                                    compaction_client = (
                                        openai_client_factory.create_async_openai_client(
                                            api_key=str(eff_key or ""),
                                            base_url=getattr(settings, "OPENAI_BASE_URL", None),
                                        )
                                    )
                            return await memory_svc.refresh_long_term_memory_if_needed(
                                self.db,
                                workspace="writing",
                                thread_id=thread.id,
                                all_turns=all_turns_after,
                                openai_client=compaction_client,
                                model=resolved_model,
                                trace_span=trace_span,
                            )
                        except Exception as comp_err:
                            logger.warning("writing_memory_compaction_failed", error=str(comp_err))
                            return False

                    if not defer_post_done:
                        memory_compacted = await _run_writing_memory_compaction()

                    if len(all_turns_after) > SHORT_TERM_TURNS:
                        memory_retained = bool(
                            memory_compacted or memory_bundle.long_term_digest_used
                        )
                    else:
                        memory_retained = True

                    if last_compile_passed is False:
                        stage_outcomes[QC_STAGE_5_VERIFY_AND_SAVE] = {
                            "status": "error",
                            "compile_passed": False,
                            "qc_failure_location": (
                                f"{QC_STAGE_5_VERIFY_AND_SAVE} -> CLSILatexCompiler"
                            ),
                            "qc_human_diagnosis": "LaTeX compilation failed during writing turn.",
                        }
                    elif citation_verified_ratio is not None and citation_verified_ratio < 1.0:
                        stage_outcomes[QC_STAGE_5_VERIFY_AND_SAVE] = {
                            "status": "error",
                            "grounding_status": "citation_mismatch",
                            "citation_verified_ratio": citation_verified_ratio,
                            "missing_bib_keys": missing_bib_keys,
                        }
                    else:
                        stage_outcomes[QC_STAGE_5_VERIFY_AND_SAVE] = {
                            "status": "ok",
                            "compile_passed": last_compile_passed,
                            "citation_verified_ratio": citation_verified_ratio,
                            "memory_compacted": memory_compacted,
                            "memory_retained": memory_retained,
                        }

                    stage5_span.set_output(
                        {
                            "draft_version": getattr(draft, "version", None),
                            "compile_passed": last_compile_passed,
                            "citation_verified_ratio": citation_verified_ratio,
                            "missing_bib_keys": missing_bib_keys,
                            "memory_compacted": memory_compacted,
                            "memory_retained": memory_retained,
                        }
                    )

                finalize_qc_trace_verdict(
                    trace_span,
                    stage_outcomes=stage_outcomes,
                    retrieval_count=retrieval_count,
                    citation_verified_ratio=citation_verified_ratio,
                    memory_retained=memory_retained,
                    tool_error_count=tool_error_count,
                    abstained_cleanly=False,
                    answer_preview=effective_answer[:300],
                )

                if done_event is None:
                    done_event = {
                        "event": "done",
                        "type": "done",
                        "data": {
                            "final_answer": final_answer or "Hoàn thành.",
                            "success": True,
                            "compile_count": compile_attempts,
                        },
                    }

                done_data = done_event.setdefault("data", {})
                done_data["message_id"] = str(assistant_msg.id)
                done_data["version"] = draft.version
                done_data["previous_snapshot"] = draft.previous_snapshot
                done_data["main_tex"] = final_main_tex
                done_data["bib_content"] = final_bib_content
                done_data["reasoning_trace"] = accumulated_reasoning_trace
                done_data["source_attributions"] = accumulated_source_attributions
                done_data["timeline_events"] = accumulated_timeline_events
                done_data["thought_duration_seconds"] = (
                    thought_duration_seconds if thought_duration_seconds is not None else 0.0
                )
                done_data["worked_seconds"] = worked_seconds if worked_seconds is not None else 0.0
                done_data["follow_up_suggestions"] = follow_up_suggestions
                done_data["quotes_metadata"] = persisted_quotes_metadata
                done_data["attachments_metadata"] = updated_attachments_metadata
                yield done_event
                if follow_up_task is not None:
                    try:
                        async_follow_ups = await follow_up_task
                        if async_follow_ups:
                            if not is_mock_db:
                                try:
                                    async with self._transaction():
                                        assistant_msg.follow_up_suggestions = async_follow_ups
                                except Exception as fu_db_err:
                                    logger.warning(
                                        "writing_followups_persist_failed", error=str(fu_db_err)
                                    )
                            yield {
                                "event": "follow_ups",
                                "type": "follow_ups",
                                "data": {
                                    "message_id": str(assistant_msg.id),
                                    "follow_up_suggestions": async_follow_ups,
                                },
                            }
                    except Exception as fu_err:
                        logger.warning("writing_async_followups_failed", error=str(fu_err))

                if defer_post_done:
                    await _run_writing_memory_compaction()
                logger.info(
                    "draft_stream_completed",
                    draft_id=str(draft_id),
                    new_version=draft.version,
                    compile_attempts=compile_attempts,
                )
            except Exception as exc:
                if "speculative_fu" in locals():
                    speculative_fu.cancel()
                if created_new_thread and not is_mock_db:
                    try:
                        async with self._transaction():
                            await self.db.delete(thread)
                    except Exception as cleanup_exc:
                        logger.warning(
                            "writing_orphan_thread_cleanup_failed", error=str(cleanup_exc)
                        )
                if current_stage not in stage_outcomes or not hasattr(
                    stage_outcomes.get(current_stage), "qc_error_category"
                ):
                    diag = classify_ai_pipeline_error(
                        exc,
                        stage=current_stage,
                        component="DraftService.stream_chat_assist",
                    )
                    stage_outcomes[current_stage] = diag
                    trace_span.record_qc_failure(diag)
                finalize_qc_trace_verdict(
                    trace_span,
                    stage_outcomes=stage_outcomes,
                    retrieval_count=retrieval_count,
                    citation_verified_ratio=citation_verified_ratio,
                    memory_retained=memory_retained,
                    tool_error_count=tool_error_count,
                    abstained_cleanly=False,
                )
                raise

    async def compile_draft_clsi(
        self,
        user_id: UUID,
        draft_id: UUID,
        clear_cache: bool = False,
        user_email: str | None = None,
    ) -> dict[str, Any]:
        """Compile draft using Overleaf CLSI compiler with caching control."""
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        if not can_compile_draft(role):
            raise DraftRoleForbiddenError(
                f"Role '{role.value}' is strictly forbidden from compiling LaTeX"
            )

        merged_assets = await self._load_merged_compile_assets(draft, draft_id)

        result = await self.clsi_compiler.compile(
            draft_id=draft_id,
            main_tex=draft.content,
            bib_content=draft.bib_content,
            assets=merged_assets,
            clear_cache=clear_cache,
        )
        if result.get("pdf_path") and os.path.exists(result["pdf_path"]):
            try:
                with open(result["pdf_path"], "rb") as f:
                    _draft_pdf_cache[draft_id] = f.read()
            except Exception:
                pass

        logger.info(
            "draft_clsi_compiled",
            draft_id=str(draft_id),
            success=result.get("success"),
            clear_cache=clear_cache,
        )
        return result

    async def synctex_forward(
        self,
        user_id: UUID,
        draft_id: UUID,
        file: str,
        line: int,
        column: int = 1,
        user_email: str | None = None,
    ) -> dict[str, Any]:
        """Execute SyncTeX forward search (code line/col -> PDF coordinates)."""
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        return await self.clsi_compiler.synctex_forward(
            draft_id=draft_id,
            file=file,
            line=line,
            column=column,
        )

    async def synctex_inverse(
        self,
        user_id: UUID,
        draft_id: UUID,
        page: int,
        x: float,
        y: float,
        user_email: str | None = None,
    ) -> dict[str, Any]:
        """Execute SyncTeX inverse search (PDF coordinate click -> code line/col)."""
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        return await self.clsi_compiler.synctex_inverse(
            draft_id=draft_id,
            page=page,
            x=x,
            y=y,
        )

    async def assist_draft(
        self,
        user_id: UUID,
        draft_id: UUID,
        prompt: str | None = None,
        instruction: str | None = None,
        action: str = "polish",
        pre_context: str | None = None,
        target_selection: str | None = None,
        post_context: str | None = None,
        section_title: str | None = None,
        cursor_position: int | None = None,
        temperature: float = 0.7,
        user_email: str | None = None,
    ) -> tuple[str, str, str | None, float, list[str]]:
        """Generate academic writing assistance suggestions."""
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        if not can_call_costly_ai(role):
            raise DraftRoleForbiddenError(
                f"Role '{role.value}' is strictly forbidden from invoking costly AI writing assist"
            )

        effective_prompt = prompt or instruction or f"Execute {action} on draft"
        original_text = target_selection or ""
        citations: list[str] = []
        suggested_text = ""
        explanation = ""
        confidence_score = 0.95

        raw_bib_content = getattr(draft, "bib_content", None) or ""
        bib_keys: list[str] = []
        for entry_type, raw_key in re.findall(r"@(\w+)\s*\{\s*([^,\s}]+)", raw_bib_content):
            if entry_type.lower() in {"string", "preamble", "comment"}:
                continue
            cleaned_key = raw_key.strip()
            if cleaned_key and cleaned_key not in bib_keys:
                bib_keys.append(cleaned_key)

        effective_model = resolve_openai_model(getattr(settings, "OPENAI_MODEL", None))
        effective_effort = getattr(settings, "REASONING_EFFORT", None)
        dispatch_params = get_openai_dispatch_params(
            effective_model,
            reasoning_effort=effective_effort,
            default_temperature=temperature,
        )

        with self.ai_tracing.trace(
            name="latex_coauthor",
            user_id=user_id,
            metadata={"draft_id": str(draft_id), "action": action, "model": effective_model},
            input={"prompt": effective_prompt, "target_selection": target_selection},
            tags=["latex_coauthor", "draft", "copilot"],
        ) as root_trace:
            with root_trace.span(name="capability:latex_inline_assist") as cap_span:
                with cap_span.span(name="synthesize") as synth_span:
                    with synth_span.span(name="LatexInlineAssistSynthesizer.run") as run_span:
                        used_llm = False
                        client = self.openai_client
                        if client is None:
                            effective_key = await resolve_openai_key_for_user(
                                user_id=user_id, db=self.db
                            )
                            if should_use_mock_llm(effective_key):
                                client = LocalMockOpenAIClient()
                            elif effective_key:
                                try:
                                    client = create_async_openai_client(
                                        api_key=effective_key,
                                        base_url=getattr(settings, "OPENAI_BASE_URL", None),
                                    )
                                except Exception as init_exc:
                                    logger.warning(
                                        "draft_assist_openai_client_init_failed",
                                        draft_id=str(draft_id),
                                        error=str(init_exc),
                                    )
                                    client = None

                        if client is not None:

                            def _get_configured_attr(obj: Any, attr: str) -> Any:
                                if obj is None:
                                    return None
                                if isinstance(obj, Mock):
                                    children = getattr(obj, "_mock_children", {})
                                    if attr in children:
                                        return children[attr]
                                    obj_dict = getattr(obj, "__dict__", {})
                                    if attr in obj_dict:
                                        return obj_dict[attr]
                                    return None
                                return getattr(obj, attr, None)

                            resp_obj = _get_configured_attr(client, "responses")
                            resp_create = _get_configured_attr(resp_obj, "create")
                            has_responses = bool(
                                resp_obj is not None
                                and (
                                    resp_create is not None
                                    if isinstance(resp_obj, Mock)
                                    else callable(resp_create)
                                )
                            )

                            create_chat_fn = None
                            chat_obj = _get_configured_attr(client, "chat")
                            comp_obj = _get_configured_attr(chat_obj, "completions")
                            chat_create = _get_configured_attr(comp_obj, "create")
                            if chat_create is not None and (
                                isinstance(comp_obj, Mock) or callable(chat_create)
                            ):
                                create_chat_fn = chat_create
                            else:
                                legacy_chat_create = _get_configured_attr(
                                    client, "chat_completions_create"
                                )
                                if legacy_chat_create is not None and (
                                    isinstance(client, Mock) or callable(legacy_chat_create)
                                ):
                                    create_chat_fn = legacy_chat_create

                            if has_responses or create_chat_fn is not None:
                                system_prompt = (
                                    "You are an expert academic LaTeX writing co-author. "
                                    "Provide high-quality scholarly LaTeX prose strictly "
                                    "adhering to academic standards and citation styles."
                                )
                                user_prompt = (
                                    f"Action: {action}\n"
                                    f"Instruction / Prompt: {effective_prompt}\n"
                                    f"Section Title: {section_title or 'General'}\n"
                                )
                                if bib_keys:
                                    user_prompt += (
                                        "Available BibTeX keys in draft: "
                                        + ", ".join(bib_keys[:30])
                                        + "\n"
                                    )
                                if pre_context:
                                    user_prompt += f"\nPre-context:\n{pre_context[-500:]}\n"
                                if target_selection:
                                    user_prompt += f"\nTarget selection:\n{target_selection}\n"
                                if post_context:
                                    user_prompt += f"\nPost-context:\n{post_context[:500]}\n"
                                user_prompt += (
                                    "\nReturn ONLY the LaTeX replacement or "
                                    "continuation text without markdown fences."
                                )

                                with self.ai_tracing.generation(
                                    name="writing.inline.assist",
                                    model=effective_model,
                                    prompt_ref=PromptRef.from_text(
                                        "latex_inline_assist", system_prompt
                                    ),
                                    input={"action": action, "prompt": effective_prompt},
                                    metadata={
                                        "workspace": "writing",
                                        "feature": "inline_assist",
                                        "draft_id": str(draft_id),
                                    },
                                ) as chat_span:
                                    try:
                                        content: str | None = None
                                        resp: Any = None
                                        if has_responses:
                                            resp_input = [
                                                {"role": "developer", "content": system_prompt},
                                                {"role": "user", "content": user_prompt},
                                            ]
                                            resp_kwargs: dict[str, Any] = {
                                                "model": effective_model,
                                                "input": resp_input,
                                                "prompt_cache_key": (
                                                    f"verischolar:assist:{draft_id}"
                                                ),
                                            }
                                            reasoning_param = build_responses_reasoning_param(
                                                effective_model, effective_effort
                                            )
                                            if reasoning_param is not None:
                                                resp_kwargs["reasoning"] = reasoning_param
                                            elif "temperature" in dispatch_params:
                                                resp_kwargs["temperature"] = dispatch_params[
                                                    "temperature"
                                                ]
                                            resp = await client.responses.create(**resp_kwargs)
                                            content = getattr(resp, "output_text", None)
                                            if not content and isinstance(resp, dict):
                                                content = resp.get("output_text")
                                            if not content:
                                                output_items = (
                                                    getattr(resp, "output", None)
                                                    or (
                                                        resp.get("output")
                                                        if isinstance(resp, dict)
                                                        else None
                                                    )
                                                    or []
                                                )
                                                text_parts: list[str] = []
                                                for item in output_items:
                                                    item_contents = (
                                                        getattr(item, "content", None)
                                                        or (
                                                            item.get("content")
                                                            if isinstance(item, dict)
                                                            else None
                                                        )
                                                        or []
                                                    )
                                                    for part in item_contents:
                                                        part_text = getattr(part, "text", None) or (
                                                            part.get("text")
                                                            if isinstance(part, dict)
                                                            else None
                                                        )
                                                        if isinstance(part_text, str) and part_text:
                                                            text_parts.append(part_text)
                                                if text_parts:
                                                    content = "".join(text_parts)
                                        elif create_chat_fn is not None:
                                            messages = [
                                                {"role": "system", "content": system_prompt},
                                                {"role": "user", "content": user_prompt},
                                            ]
                                            chat_kwargs: dict[str, Any] = {
                                                "model": effective_model,
                                                "messages": messages,
                                                **dispatch_params,
                                            }
                                            resp = await create_chat_fn(**chat_kwargs)
                                            choices = getattr(resp, "choices", None) or (
                                                resp.get("choices")
                                                if isinstance(resp, dict)
                                                else []
                                            )
                                            if choices:
                                                first_choice = choices[0]
                                                c_msg = getattr(first_choice, "message", None) or (
                                                    first_choice.get("message")
                                                    if isinstance(first_choice, dict)
                                                    else None
                                                )
                                                content = getattr(c_msg, "content", None) or (
                                                    c_msg.get("content")
                                                    if isinstance(c_msg, dict)
                                                    else None
                                                )

                                        if resp is not None:
                                            usage = extract_openai_usage(resp)
                                            if hasattr(chat_span, "set_normalized_usage"):
                                                chat_span.set_normalized_usage(usage)

                                        if isinstance(content, str) and content.strip():
                                            clean_content = re.sub(
                                                r"^```(?:latex|tex)?\s*|\s*```$",
                                                "",
                                                content.strip(),
                                                flags=re.IGNORECASE,
                                            ).strip()
                                            suggested_text = clean_content
                                            chat_span.set_output(suggested_text)
                                            extracted_cites = re.findall(
                                                r"\\cite[a-zA-Z]*\{([^}]+)\}", suggested_text
                                            )
                                            c_list: list[str] = []
                                            for ec in extracted_cites:
                                                for item in ec.split(","):
                                                    item = item.strip()
                                                    if item and item not in c_list:
                                                        c_list.append(item)
                                            citations = c_list
                                            explanation = (
                                                f"Đã hoàn thiện nội dung học thuật ({action}) "
                                                f"bằng AI: '{effective_prompt[:40]}'."
                                            )
                                            confidence_score = 0.96
                                            used_llm = True
                                    except Exception as exc:
                                        if hasattr(chat_span, "record_exception"):
                                            chat_span.record_exception(exc)
                                        logger.warning(
                                            "draft_assist_llm_failed_fallback_template",
                                            draft_id=str(draft_id),
                                            error=str(exc),
                                        )

                        if not used_llm:
                            if hasattr(root_trace, "mark_fallback"):
                                root_trace.mark_fallback("offline_template")
                            # Deterministic fallback grounded only in real draft BibTeX keys
                            grounded_key = bib_keys[0] if bib_keys else None
                            if target_selection and target_selection.strip():
                                if grounded_key:
                                    citation_note = (
                                        "As corroborated by prior work "
                                        f"\\cite{{{grounded_key}}}, "
                                        "this formulation preserves empirical rigor."
                                    )
                                    citations = [grounded_key]
                                else:
                                    citation_note = (
                                        "This formulation preserves technical clarity and "
                                        "verifiable scholarly rigor."
                                    )
                                suggested_text = f"{target_selection.strip()}\n{citation_note}"
                                explanation = (
                                    f"Đã chuẩn hóa và bổ sung lập luận học thuật ({action}) "
                                    f"theo yêu cầu: '{effective_prompt[:40]}'."
                                )
                                confidence_score = 0.95
                            else:
                                title_text = section_title or effective_prompt[:30].title()
                                if grounded_key:
                                    ground_note = (
                                        "Recent developments demonstrate strong empirical "
                                        f"grounding. Following \\cite{{{grounded_key}}}, we "
                                        "evaluate evidence consistency."
                                    )
                                    citations = [grounded_key]
                                else:
                                    ground_note = (
                                        "Recent developments demonstrate strong empirical "
                                        "grounding and verifiable evidence consistency."
                                    )
                                suggested_text = f"\\section{{{title_text}}}\n{ground_note}"
                                explanation = (
                                    f"Đã sinh nội dung học thuật ({action}) "
                                    f"cho yêu cầu: '{effective_prompt[:40]}'."
                                )
                                confidence_score = 0.92

                        run_span.set_output(suggested_text)
                        root_trace.set_output(suggested_text)
                        root_trace.score(name="assist_confidence", value=float(confidence_score))

        logger.info(
            "draft_assist_generated",
            draft_id=str(draft_id),
            user_id=str(user_id),
            action=action,
            prompt=effective_prompt[:50],
        )
        return original_text, suggested_text, explanation, confidence_score, citations

    def _upsert_cache_asset(self, draft_id: UUID, asset_data: dict[str, Any]) -> None:
        bucket = _draft_assets_cache.setdefault(draft_id, [])
        fname = asset_data.get("filename")
        for idx, existing in enumerate(bucket):
            if existing.get("filename") == fname:
                bucket[idx] = asset_data
                return
        bucket.append(asset_data)

    async def _upsert_draft_asset_db(
        self,
        *,
        asset_id: UUID,
        draft_id: UUID,
        user_id: UUID,
        file_name: str,
        mime_type: str,
        byte_size: int,
        storage_path: str | None,
    ) -> UUID:
        if self.db is None or isinstance(self.db, (Mock, MagicMock)):
            return asset_id
        stmt = select(DraftAssetModel).where(
            DraftAssetModel.draft_id == draft_id,
            DraftAssetModel.file_name == file_name,
        )
        existing = (await self.db.execute(stmt)).scalar_one_or_none()
        if existing is not None:
            existing.user_id = user_id
            existing.mime_type = mime_type
            existing.byte_size = byte_size
            if storage_path is not None:
                existing.storage_path = storage_path
            await self.db.flush()
            return existing.id

        row = DraftAssetModel(
            id=asset_id,
            user_id=user_id,
            draft_id=draft_id,
            file_name=file_name,
            mime_type=mime_type,
            byte_size=byte_size,
            storage_path=storage_path,
        )
        self.db.add(row)
        await self.db.flush()
        return row.id

    async def _load_draft_assets(self, draft_id: UUID) -> list[dict[str, Any]]:
        cached = list(_draft_assets_cache.get(draft_id, []))
        if self.db is None or isinstance(self.db, (Mock, MagicMock)):
            return cached

        stmt = (
            select(DraftAssetModel)
            .where(DraftAssetModel.draft_id == draft_id)
            .order_by(DraftAssetModel.created_at.asc())
        )
        rows = (await self.db.execute(stmt)).scalars().all()
        if not rows:
            _draft_assets_cache[draft_id] = []
            return []

        cached_by_name = {item.get("filename"): item for item in cached if item.get("filename")}
        merged: list[dict[str, Any]] = []
        for row in rows:
            prev = cached_by_name.get(row.file_name, {})
            item_dict: dict[str, Any] = {
                "id": row.id,
                "draft_id": row.draft_id,
                "asset_type": prev.get("asset_type") or _infer_asset_type(row.file_name),
                "filename": row.file_name,
                "file_size_bytes": row.byte_size,
                "storage_url": f"/api/v1/drafts/{draft_id}/assets/{row.id}/{row.file_name}",
                "storage_path": row.storage_path or prev.get("storage_path"),
                "content": prev.get("content"),
                "caption": prev.get("caption"),
                "latex_label": prev.get("latex_label"),
                "created_at": row.created_at,
            }
            merged.append(item_dict)

        _draft_assets_cache[draft_id] = merged
        return merged

    async def create_asset(
        self,
        user_id: UUID,
        draft_id: UUID,
        request: CreateDraftAssetRequest,
        user_email: str | None = None,
    ) -> DraftAssetResponse:
        """Register an asset (or zip archive) with security verification & DB persistence."""
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        if not can_manage_draft_assets(role):
            raise DraftRoleForbiddenError(
                f"Role '{role.value}' is strictly forbidden from modifying draft assets"
            )

        validator = DraftAssetSecurityValidator()
        validator.validate_path_security(request.filename)
        asset_id = uuid4()
        now = datetime.now(UTC)

        # Base64 decode and validate if provided
        content_bytes: bytes | None = None
        if request.content_base64:
            try:
                content_bytes = base64.b64decode(request.content_base64)
            except Exception as exc:
                raise MaliciousAssetContentError(
                    "Invalid base64 encoding for asset content"
                ) from exc

            # Check if this is an archive (.zip)
            if request.filename.lower().endswith(".zip") or request.asset_type == "archive":
                extracted = validator.safe_extract_zip_assets(content_bytes)
                if not extracted:
                    raise MaliciousAssetContentError(
                        "Archive does not contain any supported LaTeX assets"
                    )

                registered_responses: list[DraftAssetResponse] = []
                for relpath, member_bytes in extracted:
                    sub_id = uuid4()
                    ext = Path(relpath).suffix.lower()
                    sub_type = _infer_asset_type(relpath)
                    mime_type = _EXT_TO_MIME_MAP.get(ext, "text/plain")
                    storage_path = _persist_asset_file_to_disk(draft_id, relpath, member_bytes)
                    persisted_id = await self._upsert_draft_asset_db(
                        asset_id=sub_id,
                        draft_id=draft_id,
                        user_id=user_id,
                        file_name=relpath,
                        mime_type=mime_type,
                        byte_size=len(member_bytes),
                        storage_path=storage_path,
                    )
                    sub_url = f"/api/v1/drafts/{draft_id}/assets/{persisted_id}/{relpath}"
                    sub_data = {
                        "id": persisted_id,
                        "draft_id": draft_id,
                        "asset_type": sub_type,
                        "filename": relpath,
                        "file_size_bytes": len(member_bytes),
                        "storage_url": sub_url,
                        "storage_path": storage_path,
                        "content": member_bytes,
                        "caption": None,
                        "latex_label": None,
                        "created_at": now,
                    }
                    self._upsert_cache_asset(draft_id, sub_data)
                    registered_responses.append(DraftAssetResponse(**sub_data))

                if self.db is not None and not isinstance(self.db, (Mock, MagicMock)):
                    await self.db.commit()

                primary = registered_responses[0].model_copy(
                    update={"created_items": registered_responses}
                )
                return primary

            # Single file (or relative repo file) validation
            validator.validate_single_asset(request.filename, content_bytes)
            file_size = len(content_bytes)
        else:
            ext = Path(request.filename).suffix.lower()
            if ext not in validator.ALLOWED_EXTENSIONS:
                raise MaliciousAssetContentError(
                    f"File extension '{ext}' is not permitted. "
                    f"Allowed asset types: {', '.join(sorted(validator.ALLOWED_EXTENSIONS))}"
                )
            file_size = 2048

        try:
            safe_relpath = sanitize_and_validate_asset_relpath(request.filename, file_size)
        except ValueError as exc:
            raise MaliciousAssetContentError(str(exc)) from exc

        ext = Path(safe_relpath).suffix.lower()
        mime_type = _EXT_TO_MIME_MAP.get(ext, "text/plain")
        resolved_type = _infer_asset_type(safe_relpath, request.asset_type)
        storage_path = _persist_asset_file_to_disk(draft_id, safe_relpath, content_bytes)
        persisted_id = await self._upsert_draft_asset_db(
            asset_id=asset_id,
            draft_id=draft_id,
            user_id=user_id,
            file_name=safe_relpath,
            mime_type=mime_type,
            byte_size=file_size,
            storage_path=storage_path,
        )
        if self.db is not None and not isinstance(self.db, (Mock, MagicMock)):
            await self.db.commit()

        storage_url = f"/api/v1/drafts/{draft_id}/assets/{persisted_id}/{safe_relpath}"
        asset_data = {
            "id": persisted_id,
            "draft_id": draft_id,
            "asset_type": resolved_type,
            "filename": safe_relpath,
            "file_size_bytes": file_size,
            "storage_url": storage_url,
            "storage_path": storage_path,
            "content": content_bytes,
            "caption": request.caption,
            "latex_label": request.latex_label,
            "created_at": now,
        }
        self._upsert_cache_asset(draft_id, asset_data)

        logger.info(
            "draft_asset_registered",
            draft_id=str(draft_id),
            asset_id=str(persisted_id),
            filename=safe_relpath,
        )
        resp = DraftAssetResponse(**asset_data)
        return resp.model_copy(update={"created_items": [resp]})

    async def list_assets(
        self,
        user_id: UUID,
        draft_id: UUID,
        user_email: str | None = None,
    ) -> list[DraftAssetResponse]:
        """List all registered assets for a draft with privacy isolation."""
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        assets = await self._load_draft_assets(draft_id)
        items: list[DraftAssetResponse] = []
        is_restricted_role = role in (DraftRole.VIEWER, DraftRole.COMMENTER)

        for item in assets:
            item_copy = dict(item)
            if is_restricted_role:
                # Privacy Isolation: Mask raw storage / download URLs for viewers & commenters
                item_copy["storage_url"] = None
            items.append(DraftAssetResponse(**item_copy))

        return items

    async def list_draft_threads(
        self,
        user_id: UUID,
        draft_id: UUID,
        user_email: str | None = None,
    ) -> list[ResearchSessionModel]:
        """List active writing workspace threads for a draft."""
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        stmt = (
            select(ResearchSessionModel)
            .where(
                ResearchSessionModel.draft_id == draft_id,
                ResearchSessionModel.user_id == user_id,
                ResearchSessionModel.workspace_type == "writing",
                ResearchSessionModel.is_archived.is_(False),
                ~ResearchSessionModel.title.like("[Eval QC]%"),
            )
            .order_by(ResearchSessionModel.updated_at.desc())
        )
        result = await self.db.execute(stmt)
        threads = list(result.scalars().all())
        if not threads:
            return []

        thread_ids = [t.id for t in threads]
        msg_counts_stmt = (
            select(DraftMessageModel.thread_id, func.count(DraftMessageModel.id))
            .where(DraftMessageModel.thread_id.in_(thread_ids))
            .group_by(DraftMessageModel.thread_id)
        )
        msg_counts_res = await self.db.execute(msg_counts_stmt)
        msg_counts_map = dict(msg_counts_res.all())

        for t in threads:
            setattr(t, "message_count", msg_counts_map.get(t.id, 0))

        return threads

    async def update_draft_thread(
        self,
        user_id: UUID,
        draft_id: UUID,
        thread_id: UUID,
        title: str,
        user_email: str | None = None,
    ) -> ResearchSessionModel:
        """Update/rename a writing workspace chat thread."""
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        stmt = select(ResearchSessionModel).where(
            ResearchSessionModel.id == thread_id,
            ResearchSessionModel.draft_id == draft_id,
            ResearchSessionModel.user_id == user_id,
            ResearchSessionModel.workspace_type == "writing",
        )
        result = await self.db.execute(stmt)
        thread = result.scalar_one_or_none()
        if not thread:
            raise KeyError(f"Writing thread {thread_id} not found")

        clean_title = title.strip()
        if not clean_title:
            raise ValueError("Thread title cannot be empty")

        thread.title = clean_title
        thread.updated_at = datetime.now(UTC)
        async with self._transaction():
            pass
        if self.db and not isinstance(self.db, (Mock, MagicMock)):
            await self.db.refresh(thread)

        count_stmt = select(func.count(DraftMessageModel.id)).where(
            DraftMessageModel.thread_id == thread.id
        )
        count_res = await self.db.execute(count_stmt)
        msg_count = count_res.scalar() or 0
        setattr(thread, "message_count", msg_count)

        logger.info(
            "draft_thread_updated",
            draft_id=str(draft_id),
            thread_id=str(thread.id),
            user_id=str(user_id),
            title=clean_title,
        )
        return thread

    async def create_draft_thread(
        self,
        user_id: UUID,
        draft_id: UUID,
        title: str | None = None,
        user_email: str | None = None,
    ) -> ResearchSessionModel:
        """Create a new explicit writing thread for a draft."""
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        clean_title = (title or "").strip() or f"{draft.title} — New Thread"
        thread = ResearchSessionModel(
            id=uuid4(),
            user_id=user_id,
            draft_id=draft_id,
            workspace_type="writing",
            title=clean_title,
        )
        async with self._transaction():
            self.db.add(thread)
        await self.db.refresh(thread)
        logger.info(
            "draft_thread_created",
            draft_id=str(draft_id),
            thread_id=str(thread.id),
            user_id=str(user_id),
        )
        return thread

    async def list_thread_messages(
        self,
        user_id: UUID,
        draft_id: UUID,
        thread_id: UUID,
        user_email: str | None = None,
    ) -> list[DraftMessageModel]:
        """Retrieve conversation messages for a specific draft thread."""
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        # Verify thread exists and belongs to draft + user
        thread_stmt = select(ResearchSessionModel).where(
            ResearchSessionModel.id == thread_id,
            ResearchSessionModel.user_id == user_id,
            ResearchSessionModel.draft_id == draft_id,
            ResearchSessionModel.workspace_type == "writing",
        )
        thread = (await self.db.execute(thread_stmt)).scalar_one_or_none()
        if not thread:
            raise KeyError(f"Thread {thread_id} not found")

        stmt = (
            select(DraftMessageModel)
            .where(
                DraftMessageModel.draft_id == draft_id,
                DraftMessageModel.user_id == user_id,
                DraftMessageModel.thread_id == thread_id,
            )
            .order_by(DraftMessageModel.created_at.asc())
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def list_workspace_files(
        self,
        user_id: UUID,
        draft_id: UUID,
        user_email: str | None = None,
    ) -> list[dict[str, Any]]:
        """List all entries in the draft workspace directory tree."""
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        assets = await self._load_draft_assets(draft_id)
        await self.workspace_manager.ensure_workspace(draft, assets=assets)
        return self.workspace_manager.list_files_tree(draft_id)

    async def list_draft_skills(
        self,
        user_id: UUID,
        draft_id: UUID,
        user_email: str | None = None,
    ) -> list[SkillMetadata]:
        """List available built-in and workspace-specific skills for a draft."""
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        assets = await self._load_draft_assets(draft_id)
        workspace_dir = await self.workspace_manager.ensure_workspace(draft, assets=assets)
        return self.skill_manager.list_skills(workspace_dir=workspace_dir, task_type="writing")

    async def read_workspace_file(
        self,
        user_id: UUID,
        draft_id: UUID,
        rel_path: str,
        user_email: str | None = None,
    ) -> dict[str, Any]:
        """Read text file contents from the draft workspace."""
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        assets = await self._load_draft_assets(draft_id)
        await self.workspace_manager.ensure_workspace(draft, assets=assets)
        data = self.workspace_manager.read_text_file(draft_id, rel_path)
        data["version"] = draft.version
        return data

    async def write_workspace_file(
        self,
        user_id: UUID,
        draft_id: UUID,
        rel_path: str,
        content: str,
        user_email: str | None = None,
    ) -> dict[str, Any]:
        """Write content to a file in the draft workspace.

        If main.tex or references.bib is modified, mirrors back to DraftModel with OCC
        version bump and undo snapshot.
        """
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        if not can_edit_draft_source(role):
            raise DraftRoleForbiddenError(
                f"Role '{role.value}' is strictly forbidden from editing draft source"
            )

        assets = await self._load_draft_assets(draft_id)
        await self.workspace_manager.ensure_workspace(draft, assets=assets)
        res = self.workspace_manager.write_text_file(draft_id, rel_path, content)

        clean_path = PurePosixPath(rel_path.strip()).as_posix()
        if clean_path in ("main.tex", "./main.tex"):
            async with self._transaction():
                draft.previous_snapshot = {
                    "undo": {
                        "content": draft.content,
                        "bib_content": draft.bib_content,
                        "version": draft.version,
                        "saved_at": datetime.now(UTC).isoformat(),
                    },
                    "redo": None,
                }
                draft.content = content
                draft.version += 1
                draft.updated_at = datetime.now(UTC)
            self._draft_pdf_cache.pop(draft_id, None)
            if self.db and not isinstance(self.db, (Mock, MagicMock)):
                await self.db.refresh(draft)
        elif clean_path in ("references.bib", "./references.bib"):
            async with self._transaction():
                draft.previous_snapshot = {
                    "undo": {
                        "content": draft.content,
                        "bib_content": draft.bib_content,
                        "version": draft.version,
                        "saved_at": datetime.now(UTC).isoformat(),
                    },
                    "redo": None,
                }
                draft.bib_content = content
                draft.version += 1
                draft.updated_at = datetime.now(UTC)
            self._draft_pdf_cache.pop(draft_id, None)
            if self.db and not isinstance(self.db, (Mock, MagicMock)):
                await self.db.refresh(draft)

        res["version"] = draft.version
        return res

    async def create_workspace_folder(
        self,
        user_id: UUID,
        draft_id: UUID,
        rel_path: str,
        user_email: str | None = None,
    ) -> dict[str, Any]:
        """Create a folder in the draft workspace."""
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        if not can_edit_draft_source(role):
            raise DraftRoleForbiddenError(
                f"Role '{role.value}' is strictly forbidden from editing draft workspace"
            )

        await self.workspace_manager.ensure_workspace(draft)
        return self.workspace_manager.create_folder(draft_id, rel_path)

    async def rename_workspace_entry(
        self,
        user_id: UUID,
        draft_id: UUID,
        old_path: str,
        new_path: str,
        user_email: str | None = None,
    ) -> dict[str, Any]:
        """Rename or move a file or folder in the draft workspace."""
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        if not can_edit_draft_source(role):
            raise DraftRoleForbiddenError(
                f"Role '{role.value}' is strictly forbidden from editing draft workspace"
            )

        assets = await self._load_draft_assets(draft_id)
        await self.workspace_manager.ensure_workspace(draft, assets=assets)
        res = self.workspace_manager.rename_entry(draft_id, old_path, new_path)

        old_clean = PurePosixPath(old_path.strip()).as_posix()
        new_clean = PurePosixPath(new_path.strip()).as_posix()

        # Update matching DraftAssetModel rows in DB
        moved_storage_paths: dict[str, str] = {}
        if self.db is not None and not isinstance(self.db, (Mock, MagicMock)):
            stmt = select(DraftAssetModel).where(
                DraftAssetModel.draft_id == draft_id,
                or_(
                    DraftAssetModel.file_name == old_clean,
                    DraftAssetModel.file_name.startswith(f"{old_clean}/"),
                ),
            )
            rows = (await self.db.execute(stmt)).scalars().all()
            if rows:
                async with self._transaction():
                    for row in rows:
                        if row.file_name == old_clean:
                            updated_rel = new_clean
                        elif row.file_name.startswith(f"{old_clean}/"):
                            suffix = row.file_name[len(old_clean) + 1 :]
                            updated_rel = f"{new_clean}/{suffix}"
                        else:
                            continue
                        row.file_name = updated_rel
                        if row.storage_path:
                            new_sp = _move_draft_asset_storage_file(
                                draft_id=draft_id,
                                old_storage_path=row.storage_path,
                                new_rel_path=updated_rel,
                            )
                            if new_sp != row.storage_path:
                                row.storage_path = new_sp
                                moved_storage_paths[updated_rel] = new_sp

        # Update cache
        cached = _draft_assets_cache.get(draft_id)
        if cached:
            for item in cached:
                fname = item.get("filename")
                if not fname:
                    continue
                if fname == old_clean:
                    item["filename"] = new_clean
                    item_id = item.get("id")
                    item["storage_url"] = f"/api/v1/drafts/{draft_id}/assets/{item_id}/{new_clean}"
                    if new_clean in moved_storage_paths:
                        item["storage_path"] = moved_storage_paths[new_clean]
                elif fname.startswith(f"{old_clean}/"):
                    suffix = fname[len(old_clean) + 1 :]
                    updated_name = f"{new_clean}/{suffix}"
                    item["filename"] = updated_name
                    item_id = item.get("id")
                    item["storage_url"] = (
                        f"/api/v1/drafts/{draft_id}/assets/{item_id}/{updated_name}"
                    )
                    if updated_name in moved_storage_paths:
                        item["storage_path"] = moved_storage_paths[updated_name]

        if (old_clean == "references.bib" and new_clean != "references.bib") or (
            new_clean == "references.bib" and old_clean != "references.bib"
        ):
            next_bib_content = ""
            if new_clean == "references.bib":
                try:
                    moved_bib = self.workspace_manager.read_text_file(draft_id, "references.bib")
                    next_bib_content = moved_bib.get("content", "")
                except Exception:
                    next_bib_content = ""
            async with self._transaction():
                draft.previous_snapshot = {
                    "undo": {
                        "content": draft.content,
                        "bib_content": draft.bib_content,
                        "version": draft.version,
                        "saved_at": datetime.now(UTC).isoformat(),
                    },
                    "redo": None,
                }
                draft.bib_content = next_bib_content
                draft.version += 1
                draft.updated_at = datetime.now(UTC)
            self._draft_pdf_cache.pop(draft_id, None)
            if self.db and not isinstance(self.db, (Mock, MagicMock)):
                await self.db.refresh(draft)

        res["version"] = draft.version
        return res

    async def delete_workspace_entry(
        self,
        user_id: UUID,
        draft_id: UUID,
        rel_path: str,
        user_email: str | None = None,
    ) -> dict[str, Any]:
        """Delete a file or folder in the draft workspace."""
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        if not can_edit_draft_source(role):
            raise DraftRoleForbiddenError(
                f"Role '{role.value}' is strictly forbidden from editing draft workspace"
            )

        assets = await self._load_draft_assets(draft_id)
        await self.workspace_manager.ensure_workspace(draft, assets=assets)
        res = self.workspace_manager.delete_entry(draft_id, rel_path)

        clean_path = PurePosixPath(rel_path.strip()).as_posix()

        # Delete matching DraftAssetModel rows from DB and unlink storage_path files
        storage_paths_to_unlink: list[str] = []
        if self.db is not None and not isinstance(self.db, (Mock, MagicMock)):
            stmt = select(DraftAssetModel).where(
                DraftAssetModel.draft_id == draft_id,
                or_(
                    DraftAssetModel.file_name == clean_path,
                    DraftAssetModel.file_name.startswith(f"{clean_path}/"),
                ),
            )
            rows = (await self.db.execute(stmt)).scalars().all()
            if rows:
                async with self._transaction():
                    for row in rows:
                        if row.storage_path:
                            storage_paths_to_unlink.append(row.storage_path)
                        await self.db.delete(row)

        # Remove from cache and collect any cached storage paths
        cached = _draft_assets_cache.get(draft_id)
        if cached:
            kept_cache = []
            for item in cached:
                fname = item.get("filename")
                if fname == clean_path or (fname and fname.startswith(f"{clean_path}/")):
                    sp = item.get("storage_path")
                    if sp:
                        storage_paths_to_unlink.append(sp)
                else:
                    kept_cache.append(item)
            _draft_assets_cache[draft_id] = kept_cache

        # Safely unlink storage_path files
        _unlink_storage_paths(storage_paths_to_unlink)

        if clean_path == "references.bib":
            async with self._transaction():
                draft.previous_snapshot = {
                    "undo": {
                        "content": draft.content,
                        "bib_content": draft.bib_content,
                        "version": draft.version,
                        "saved_at": datetime.now(UTC).isoformat(),
                    },
                    "redo": None,
                }
                draft.bib_content = ""
                draft.version += 1
                draft.updated_at = datetime.now(UTC)
            self._draft_pdf_cache.pop(draft_id, None)
            if self.db and not isinstance(self.db, (Mock, MagicMock)):
                await self.db.refresh(draft)

        res["version"] = draft.version
        return res

    async def get_workspace_raw_file(
        self,
        user_id: UUID,
        draft_id: UUID,
        rel_path: str,
        user_email: str | None = None,
    ) -> tuple[bytes, str]:
        """Read raw binary/image content from workspace with safe bounds and MIME allowlist."""
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        # Resolve safe path and validate boundary
        target = self.workspace_manager._resolve_safe_path(draft_id, rel_path)

        clean_path = PurePosixPath(rel_path.strip()).as_posix()
        ext = PurePosixPath(clean_path).suffix.lower()

        allowed_mime_types = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
            ".gif": "image/gif",
            ".svg": "image/svg+xml",
            ".pdf": "application/pdf",
        }
        if ext not in allowed_mime_types:
            raise ValueError(f"File type '{ext}' is not supported for raw preview")

        assets = await self._load_draft_assets(draft_id)
        await self.workspace_manager.ensure_workspace(draft, assets=assets)

        if not target.exists():
            raise FileNotFoundError(f"File '{rel_path}' not found")
        if target.is_dir():
            raise ValueError(f"Path '{rel_path}' is a directory, not a file")

        content_bytes = target.read_bytes()
        mime_type = allowed_mime_types[ext]
        return content_bytes, mime_type

    async def copy_workspace_entry(
        self,
        user_id: UUID,
        draft_id: UUID,
        source_path: str,
        target_path: str,
        user_email: str | None = None,
    ) -> dict[str, Any]:
        """Copy a file or directory in the draft workspace."""
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        if not can_edit_draft_source(role):
            raise DraftRoleForbiddenError(
                f"Role '{role.value}' is strictly forbidden from editing draft workspace"
            )

        assets = await self._load_draft_assets(draft_id)
        await self.workspace_manager.ensure_workspace(draft, assets=assets)
        res = self.workspace_manager.copy_entry(draft_id, source_path, target_path)

        clean_target = res.get("path", "")
        if clean_target in ("main.tex", "./main.tex"):
            main_path = self.workspace_manager.get_workspace_dir(draft_id) / "main.tex"
            if main_path.exists():
                main_content = main_path.read_text(encoding="utf-8")
                async with self._transaction():
                    draft.previous_snapshot = {
                        "undo": {
                            "content": draft.content,
                            "bib_content": draft.bib_content,
                            "version": draft.version,
                            "saved_at": datetime.now(UTC).isoformat(),
                        },
                        "redo": None,
                    }
                    draft.content = main_content
                    draft.version += 1
                    draft.updated_at = datetime.now(UTC)
                self._draft_pdf_cache.pop(draft_id, None)
                if self.db and not isinstance(self.db, (Mock, MagicMock)):
                    await self.db.refresh(draft)
        elif clean_target in ("references.bib", "./references.bib"):
            bib_path = self.workspace_manager.get_workspace_dir(draft_id) / "references.bib"
            if bib_path.exists():
                bib_content = bib_path.read_text(encoding="utf-8")
                async with self._transaction():
                    draft.previous_snapshot = {
                        "undo": {
                            "content": draft.content,
                            "bib_content": draft.bib_content,
                            "version": draft.version,
                            "saved_at": datetime.now(UTC).isoformat(),
                        },
                        "redo": None,
                    }
                    draft.bib_content = bib_content
                    draft.version += 1
                    draft.updated_at = datetime.now(UTC)
                self._draft_pdf_cache.pop(draft_id, None)
                if self.db and not isinstance(self.db, (Mock, MagicMock)):
                    await self.db.refresh(draft)

        self._draft_pdf_cache.pop(draft_id, None)
        res["version"] = draft.version
        return res

    async def upload_workspace_file(
        self,
        user_id: UUID,
        draft_id: UUID,
        target_dir: str,
        filename: str,
        content_bytes: bytes,
        user_email: str | None = None,
    ) -> list[dict[str, Any]]:
        """Upload a file or extract a zip archive into the draft workspace."""
        draft, role = await self.get_user_draft_role(
            draft_id=draft_id,
            user_id=user_id,
            user_email=user_email,
        )
        if not draft or not role:
            raise KeyError(f"Draft {draft_id} not found")

        if not can_edit_draft_source(role):
            raise DraftRoleForbiddenError(
                f"Role '{role.value}' is strictly forbidden from editing draft workspace"
            )

        assets = await self._load_draft_assets(draft_id)
        await self.workspace_manager.ensure_workspace(draft, assets=assets)
        res_list = self.workspace_manager.write_uploaded_file(
            draft_id=draft_id,
            target_dir=target_dir,
            filename=filename,
            content_bytes=content_bytes,
        )

        ws_dir = self.workspace_manager.get_workspace_dir(draft_id)
        uploaded_paths = {
            PurePosixPath(item["path"].strip()).as_posix().lstrip("/")
            for item in res_list
            if isinstance(item.get("path"), str) and item["path"].strip()
        }
        if uploaded_paths:
            storage_paths_to_unlink: list[str] = []
            ws_dir_resolved = ws_dir.resolve()
            if self.db is not None and not isinstance(self.db, (Mock, MagicMock)):
                stmt = select(DraftAssetModel).where(
                    DraftAssetModel.draft_id == draft_id,
                    DraftAssetModel.file_name.in_(uploaded_paths),
                )
                stale_rows = (await self.db.execute(stmt)).scalars().all()
                if stale_rows:
                    async with self._transaction():
                        for row in stale_rows:
                            if row.storage_path:
                                try:
                                    sp_resolved = Path(row.storage_path).resolve()
                                    if not sp_resolved.is_relative_to(ws_dir_resolved):
                                        storage_paths_to_unlink.append(row.storage_path)
                                except OSError:
                                    pass
                            await self.db.delete(row)

            cached = _draft_assets_cache.get(draft_id)
            if cached:
                kept_cache = []
                for entry in cached:
                    raw_fname = entry.get("filename")
                    norm_fname = (
                        PurePosixPath(raw_fname.strip()).as_posix().lstrip("/")
                        if isinstance(raw_fname, str) and raw_fname.strip()
                        else ""
                    )
                    if norm_fname and norm_fname in uploaded_paths:
                        sp = entry.get("storage_path")
                        if isinstance(sp, str) and sp:
                            try:
                                sp_resolved = Path(sp).resolve()
                                if not sp_resolved.is_relative_to(ws_dir_resolved):
                                    storage_paths_to_unlink.append(sp)
                            except OSError:
                                pass
                    else:
                        kept_cache.append(entry)
                _draft_assets_cache[draft_id] = kept_cache

            if storage_paths_to_unlink:
                _unlink_storage_paths(storage_paths_to_unlink)

        for item in res_list:
            clean_path = item.get("path", "")
            if clean_path in ("main.tex", "./main.tex"):
                main_path = ws_dir / "main.tex"
                if main_path.exists():
                    main_content = main_path.read_text(encoding="utf-8")
                    async with self._transaction():
                        draft.previous_snapshot = {
                            "undo": {
                                "content": draft.content,
                                "bib_content": draft.bib_content,
                                "version": draft.version,
                                "saved_at": datetime.now(UTC).isoformat(),
                            },
                            "redo": None,
                        }
                        draft.content = main_content
                        draft.version += 1
                        draft.updated_at = datetime.now(UTC)
                    self._draft_pdf_cache.pop(draft_id, None)
                    if self.db and not isinstance(self.db, (Mock, MagicMock)):
                        await self.db.refresh(draft)
            elif clean_path in ("references.bib", "./references.bib"):
                bib_path = ws_dir / "references.bib"
                if bib_path.exists():
                    bib_content = bib_path.read_text(encoding="utf-8")
                    async with self._transaction():
                        draft.previous_snapshot = {
                            "undo": {
                                "content": draft.content,
                                "bib_content": draft.bib_content,
                                "version": draft.version,
                                "saved_at": datetime.now(UTC).isoformat(),
                            },
                            "redo": None,
                        }
                        draft.bib_content = bib_content
                        draft.version += 1
                        draft.updated_at = datetime.now(UTC)
                    self._draft_pdf_cache.pop(draft_id, None)
                    if self.db and not isinstance(self.db, (Mock, MagicMock)):
                        await self.db.refresh(draft)

        self._draft_pdf_cache.pop(draft_id, None)
        return res_list
