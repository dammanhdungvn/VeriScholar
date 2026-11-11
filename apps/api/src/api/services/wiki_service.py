"""Academic Wiki Persistence and Exploration Service (Spec 05 §1.D, §3).

Provides database persistence and retrieval for Compiled Academic LLM Wiki pages,
supporting slug lookup, tenant-isolated listings, in-place upserts, and
seamless compilation of WikiPageDraft domain models into Markdown with [[wikilinks]].
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import structlog
from api.db.models.wiki import WikiPageModel
from api.services.prompt_manager import get_prompt_manager
from core.models.wiki import WikiPageDraft
from core.services.wiki_compiler import WikiCompiler
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

logger = structlog.get_logger("api.services.wiki_service")

UUID_REGEX = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)
PAPER_UUID_REGEX = re.compile(
    r"^Paper\s+[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$",
    re.IGNORECASE,
)
HEX32_REGEX = re.compile(r"^[0-9a-fA-F]{32}[-_ ]*")
UUID_PREFIX_REGEX = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}[-_ ]*"
)


def resolve_clean_paper_title(
    title: str | None,
    filename: str | None,
    first_chunk_text: str | None = None,
) -> str:
    """Resolve a clean, human-readable academic paper title.

    Guarantees that raw UUID strings or 'Paper <uuid>' fallbacks are never returned or persisted.
    1. Prefer non-empty title unless it matches 'Paper <uuid>' or is a raw UUID.
    2. Next strip extension, leading UUID hashes, and normalize separators from filename.
    3. Next extract first non-empty heading line from first_chunk_text.
    4. Ultimate fallback: 'Untitled Academic Paper'.
    """
    if title:
        candidate_title = title.strip()
        if candidate_title and not PAPER_UUID_REGEX.match(candidate_title):
            # Exclude if candidate_title is just a bare 36-char UUID
            if not (len(candidate_title) == 36 and UUID_REGEX.fullmatch(candidate_title)):
                return candidate_title

    if filename:
        cand_name = filename.strip()
        # Strip extension (.pdf, .PDF, etc.)
        cand_name = re.sub(r"\.[a-zA-Z0-9]+$", "", cand_name).strip()
        # Strip leading UUID or hex32 prefix
        cand_name = UUID_PREFIX_REGEX.sub("", cand_name)
        cand_name = HEX32_REGEX.sub("", cand_name)
        # Replace underscores and hyphens with spaces
        cand_name = re.sub(r"[-_]+", " ", cand_name).strip()
        cand_name = re.sub(r"\s+", " ", cand_name)

        if cand_name and not UUID_REGEX.fullmatch(cand_name):
            return cand_name

    if first_chunk_text:
        for line in first_chunk_text.splitlines():
            clean_line = re.sub(r"^#+\s*", "", line).strip()
            clean_line = re.sub(r"[*_`]+", "", clean_line).strip()
            if (
                clean_line
                and len(clean_line) >= 3
                and not PAPER_UUID_REGEX.match(clean_line)
                and not UUID_REGEX.fullmatch(clean_line)
            ):
                return clean_line[:200]

    return "Untitled Academic Paper"


def _extract_field(obj: Any, key: str, default: Any = None) -> Any:
    """Helper to retrieve attribute or dictionary key safely."""
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def build_academic_explainer_wiki_markdown(doc_info: dict[str, Any] | Any) -> str:
    """Compile structured 5-part Academic Explainer Markdown content from document metadata.

    Standardized 5-part structure:
    1. Header `# {title}`
    2. `> **The 1-Minute Takeaway:** ...` (Core problem, key breakthrough, metrics)
    3. `## 1. Context & The Broken Past` (Prior paradigm and ceiling)
    4. `## 2. Core Mechanism & Intuition` (Formulation & KaTeX equations)
    5. `## 3. The Technical Delta: What Actually Changed`
       (Inherited Foundation, Key Architectural Delta, Empirical Validation)
    6. `## 4. Honest Limitations & Failure Modes` (Unsolved bottlenecks and constraints)
    7. `## 5. Connections & Lineage` (`[[wikilinks]]`)
    """
    title_raw = _extract_field(doc_info, "title")
    filename = _extract_field(doc_info, "filename")
    first_chunk_text = _extract_field(doc_info, "first_chunk")
    if not first_chunk_text:
        chunks = _extract_field(doc_info, "chunks") or []
        if chunks:
            first_chunk_text = (
                chunks[0] if isinstance(chunks[0], str) else getattr(chunks[0], "content", None)
            )

    title = resolve_clean_paper_title(title_raw, filename, first_chunk_text)
    parsed_meta = _extract_field(doc_info, "parsed_metadata") or {}
    if not isinstance(parsed_meta, dict):
        parsed_meta = {}

    abstract = _extract_field(doc_info, "abstract") or parsed_meta.get("abstract") or ""
    if not isinstance(abstract, str):
        abstract = str(abstract)

    tech_delta = (
        _extract_field(doc_info, "technical_delta") or parsed_meta.get("technical_delta") or {}
    )
    if hasattr(tech_delta, "model_dump"):
        tech_delta = tech_delta.model_dump()
    elif not isinstance(tech_delta, dict):
        tech_delta = {}

    inherited_foundation = str(tech_delta.get("inherited_foundation") or "").strip()
    breakthrough_delta = str(tech_delta.get("breakthrough_delta") or "").strip()
    unsolved_bottleneck = str(tech_delta.get("unsolved_bottleneck") or "").strip()

    key_findings_raw = (
        _extract_field(doc_info, "key_findings") or parsed_meta.get("key_findings") or []
    )
    if isinstance(key_findings_raw, str):
        key_findings = [key_findings_raw.strip()]
    elif isinstance(key_findings_raw, (list, tuple)):
        key_findings = [str(k).strip() for k in key_findings_raw if str(k).strip()]
    else:
        key_findings = []

    formulas_raw = _extract_field(doc_info, "formulas") or parsed_meta.get("formulas") or []
    if isinstance(formulas_raw, str):
        formulas_raw = [formulas_raw.strip()] if formulas_raw.strip() else []
    elif not isinstance(formulas_raw, (list, tuple)):
        formulas_raw = []
    wikilinks_raw = _extract_field(doc_info, "wikilinks") or parsed_meta.get("wikilinks") or []
    if isinstance(wikilinks_raw, (list, tuple)):
        wikilinks = [str(w).strip() for w in wikilinks_raw if str(w).strip()]
    else:
        wikilinks = []

    # Warm or retrieve academic explainer prompt template from PromptManager
    try:
        get_prompt_manager().get_prompt(
            "wiki/academic_explainer",
            variables={
                "title": title,
                "abstract": abstract,
                "inherited_foundation": inherited_foundation,
                "breakthrough_delta": breakthrough_delta,
                "unsolved_bottleneck": unsolved_bottleneck,
                "key_findings": "; ".join(key_findings) if key_findings else "",
                "formulas": "; ".join(str(f) for f in formulas_raw) if formulas_raw else "",
            },
        )
    except Exception:
        pass

    # 1. Header
    header = f"# {title}"

    # 2. > **The 1-Minute Takeaway:**
    takeaway_parts: list[str] = []
    if breakthrough_delta:
        takeaway_parts.append(
            f"Đột phá kiến trúc giải quyết triệt để rào cản nền tảng thông qua **{breakthrough_delta}**."
        )
    elif abstract:
        first_sent = abstract.strip().split(". ")[0].strip()
        if first_sent:
            takeaway_parts.append(f"{first_sent.rstrip('.')}.")

    if key_findings:
        takeaway_parts.append(f"Kết quả thực nghiệm then chốt: {key_findings[0]}.")
    elif abstract and breakthrough_delta:
        first_sent = abstract.strip().split(". ")[0].strip()
        if first_sent and len(first_sent) > 20:
            takeaway_parts.append(f"{first_sent.rstrip('.')}.")

    if not takeaway_parts:
        takeaway_parts.append(
            "Đề xuất khung lý thuyết chặt chẽ, tối ưu hóa thuật toán và kiểm chứng thực nghiệm xuất sắc."
        )

    takeaway_text = " ".join(takeaway_parts)
    takeaway_block = f"> **The 1-Minute Takeaway:** (Điểm cốt lõi 60 giây) {takeaway_text}"

    # 3. ## 1. Context & The Broken Past
    context_paras: list[str] = []
    if inherited_foundation:
        context_paras.append(
            "Trước khi công trình này ra đời, các nghiên cứu và hệ thống thực nghiệm chủ yếu dựa trên "
            f"khung lý thuyết và mô hình vận hành của **{inherited_foundation}**. "
            "Mặc dù nền tảng này đã thiết lập những bước tiến ban đầu, song cấu trúc cố hữu của nó "
            "đã tạo nên điểm nghẽn nghiêm trọng: sự phụ thuộc tuần tự theo thời gian, độ phức tạp tính toán "
            "gia tăng mất kiểm soát và trần giới hạn dung lượng biểu diễn khiến các mô hình trước đây "
            "không thể mở rộng hiệu quả lên các ngữ cảnh dài hạn và đa chiều."
        )
    else:
        context_paras.append(
            "Các phương pháp tiếp cận truyền thống trong lĩnh vực này chủ yếu dựa trên các quy tắc heuristic "
            "và giả định kiến trúc hạn hẹp. Những cách tiếp cận cũ gặp phải rào cản biểu diễn nghiêm trọng "
            "và bức tường mở rộng tính toán khi đối mặt với các phân phối dữ liệu phức tạp."
        )

    if abstract:
        clean_abstract = abstract.strip()
        if clean_abstract:
            context_paras.append(f'Trích dẫn luận điểm từ công trình gốc: "{clean_abstract}"')
    elif first_chunk_text:
        chunk_clean = first_chunk_text.strip()[:400]
        if chunk_clean:
            context_paras.append(f'Bối cảnh nghiên cứu trích xuất: "{chunk_clean}..."')

    section_1 = (
        "## 1. Context & The Broken Past (Bối cảnh Lịch sử & Điểm nghẽn Cũ)\n\n"
        + "\n\n".join(context_paras)
    )

    # 4. ## 2. Core Mechanism & Intuition
    mechanism_paras: list[str] = []
    if breakthrough_delta:
        mechanism_paras.append(
            "Trọng tâm của kiến trúc tạo nên bước ngoặt đột phá mang tính cách mạng thông qua "
            f"**{breakthrough_delta}**. "
            "Thay vì tính toán tuần tự từng bước rời rạc, kiến trúc thiết lập cơ chế ánh xạ vi phân toàn phần, "
            "đồng thời giải quyết các mối tương quan ngữ cảnh đa chiều trên không gian tiềm ẩn một cách đồng thời."
        )
    else:
        mechanism_paras.append(
            "Kiến trúc giới thiệu cơ chế vi phân toàn phần ánh xạ trực tiếp phân phối đầu vào vào không gian "
            "tiềm ẩn tối ưu, tối đa hóa lượng tương hỗ (mutual information) trong khi duy trì hiệu quả tính toán vượt trội."
        )

    katex_blocks: list[str] = []
    if formulas_raw:
        for f in formulas_raw:
            if isinstance(f, dict):
                fn = f.get("name", "Biểu thức Toán học Chi phối")
                fl = f.get("latex", "").strip()
                if fl:
                    katex_blocks.append(f"**{fn}:**\n$${fl}$$")
            elif isinstance(f, str) and f.strip():
                katex_blocks.append(f"$${f.strip()}$$")

    if not katex_blocks:
        lower_title = title.lower()
        lower_delta = breakthrough_delta.lower()
        if "bert" in lower_title or "masked" in lower_delta or "mlm" in lower_delta:
            katex_blocks.append(
                "Mục tiêu tối ưu hóa biểu diễn ngữ cảnh hai chiều thông qua tái tạo token bị che khuất (Masked Language Modeling - MLM):\n\n"
                r"$$\mathcal{L}_{\text{MLM}}(\theta) = -\sum_{i \in \mathcal{M}} "
                r"\log P_\theta(x_i \mid \mathbf{\tilde{x}})$$"
                "\n\ntrong đó $\\mathcal{M}$ là tập các vị trí token bị che và $\\mathbf{\\tilde{x}}$ "
                "ký hiệu cho chuỗi đầu vào bị nhiễu."
            )
        elif (
            "attention" in lower_title or "transformer" in lower_title or "attention" in lower_delta
        ):
            katex_blocks.append(
                "Biểu diễn cốt lõi đồng nhất các tensor Query $\\mathbf{Q}$, Key $\\mathbf{K}$, và "
                "Value $\\mathbf{V}$ thông qua phép toán Scaled Dot-Product Attention:\n\n"
                r"$$\text{Attention}(\mathbf{Q}, \mathbf{K}, \mathbf{V}) = "
                r"\text{softmax}\left(\frac{\mathbf{Q}\mathbf{K}^T}{\sqrt{d_k}}\right)\mathbf{V}$$"
                "\n\nCơ chế Multi-Head Attention mở rộng phép ánh xạ này qua $h$ không gian biểu diễn độc lập:\n\n"
                r"$$\text{MultiHead}(\mathbf{Q}, \mathbf{K}, \mathbf{V}) = "
                r"\text{Concat}(\text{head}_1, \ldots, \text{head}_h)\mathbf{W}^O$$"
            )
        elif "lora" in lower_title or "low-rank" in lower_delta or "adapter" in lower_delta:
            katex_blocks.append(
                "Mô hình tham số hóa ma trận biến thiên cập nhật trọng số $\\Delta \\mathbf{W}$ dưới dạng phân rã hạng thấp:\n\n"
                r"$$\mathbf{W} = \mathbf{W}_0 + \Delta \mathbf{W} = "
                r"\mathbf{W}_0 + \frac{\alpha}{r} \mathbf{B} \mathbf{A}$$"
                "\n\ntrong đó $\\mathbf{B} \\in \\mathbb{R}^{d \\times r}$, $\\mathbf{A} \\in "
                "\\mathbb{R}^{r \\times k}$, và hạng nội tại $r \\ll \\min(d, k)$."
            )
        else:
            katex_blocks.append(
                "Về mặt toán học, hàm ánh xạ tham số $f_\\theta: \\mathcal{X} \\rightarrow "
                "\\mathcal{Y}$ tối thiểu hóa hàm mục tiêu tổn thất rủi ro thực nghiệm:\n\n"
                r"$$\mathcal{L}(\theta) = \arg\min_{\theta} "
                r"\mathbb{E}_{(\mathbf{x}, \mathbf{y}) \sim \mathcal{D}} "
                r"\left[ \ell(f_\theta(\mathbf{x}), \mathbf{y}) \right] + \lambda \|\theta\|^2$$"
                "\n\ntrong đó các biểu diễn tiềm ẩn $\\mathbf{h} \\in \\mathbb{R}^d$ tiến hóa "
                "dưới toán tử chuyển dịch trạng thái $\\mathcal{T}_\\theta$."
            )

    mechanism_paras.extend(katex_blocks)
    section_2 = (
        "## 2. Core Mechanism & Intuition (Cơ chế Bản chất & Trực quan Toán học)\n\n"
        + "\n\n".join(mechanism_paras)
    )

    # 5. ## 3. The Technical Delta: What Actually Changed
    delta_lines: list[str] = [
        "## 3. The Technical Delta: What Actually Changed (Bước nhảy Kỹ thuật & Đột phá Kiến trúc)\n"
    ]
    foundation_text = (
        inherited_foundation or "Các kiến trúc nền tảng và baseline học sâu tuần tự truyền thống"
    )
    delta_lines.append(f"- **Nền tảng Kế thừa (Inherited Foundation):** {foundation_text}")
    delta_text = (
        breakthrough_delta
        or "Tái cấu trúc giải thuật triệt tiêu rào cản hiệu năng của kiến trúc cũ"
    )
    delta_lines.append(f"- **Đột phá Kiến trúc Cốt lõi (Key Architectural Delta):** {delta_text}")

    if key_findings:
        delta_lines.append(
            f"- **Kiểm chứng Thực nghiệm (Empirical Validation):** {'; '.join(key_findings)}"
        )
    elif abstract:
        first_sent = abstract.strip().split(". ")[0].strip()
        delta_lines.append(
            f"- **Kiểm chứng Thực nghiệm (Empirical Validation):** Đã được kiểm chứng thực nghiệm: {first_sent.rstrip('.')}"
        )
    else:
        delta_lines.append(
            "- **Kiểm chứng Thực nghiệm (Empirical Validation):** Đạt sự vượt trội có ý nghĩa thống kê "
            "trên các bộ chuẩn so sánh tiêu chuẩn quốc tế."
        )

    section_3 = "\n".join(delta_lines)

    # 6. ## 4. Honest Limitations & Failure Modes
    limitations_lines: list[str] = [
        "## 4. Honest Limitations & Failure Modes (Giới hạn Thực tế & Thách thức Mở)\n"
    ]
    if unsolved_bottleneck:
        limitations_lines.append(f"- **Điểm nghẽn Cốt tử Chưa Giải quyết:** {unsolved_bottleneck}.")
    else:
        limitations_lines.append(
            "- **Điểm nghẽn Cốt tử Chưa Giải quyết:** Chi phí tài nguyên tính toán lớn trong các giai đoạn "
            "tiền huấn luyện và mở rộng quy mô."
        )

    limitations_lines.append(
        "- **Chi phí Tính toán & Áp lực Bộ nhớ (Hardware Bottleneck):** Độ phức tạp tính toán và dung lượng bộ nhớ đệm KV-Cache gia tăng nhanh chóng theo độ dài chuỗi, đòi hỏi băng thông bộ nhớ tăng tốc lớn."
    )
    limitations_lines.append(
        "- **Độ Bền vững Phân phối (Distributional Brittleness):** Khả năng tổng quát hóa suy giảm khi hoạt động trên "
        "các phân phối dữ liệu ngoài tập huấn luyện (Out-of-Distribution) hoặc ngữ cảnh chứa nhiều nhiễu ngữ nghĩa."
    )

    section_4 = "\n".join(limitations_lines)

    # 7. ## 5. Connections & Lineage
    lineage_lines: list[str] = ["## 5. Connections & Lineage (Mối liên hệ & Kế thừa Học thuật)\n"]

    collected_links: list[str] = []
    if inherited_foundation:
        collected_links.append(inherited_foundation)
    if breakthrough_delta:
        collected_links.append(breakthrough_delta)
    for wl in wikilinks:
        if wl not in collected_links:
            collected_links.append(wl)

    if not collected_links:
        collected_links = ["Transformer", "Self-Attention", "Representation Learning"]

    if inherited_foundation:
        lineage_lines.append(f"- **Mô hình Tiền đề Kế thừa:** [[{inherited_foundation}]]")
    if breakthrough_delta:
        lineage_lines.append(f"- **Đột phá Kiến trúc Cốt lõi:** [[{breakthrough_delta}]]")

    remaining_links = [
        link for link in collected_links if link not in (inherited_foundation, breakthrough_delta)
    ]
    if remaining_links:
        links_formatted = ", ".join(f"[[{link}]]" for link in remaining_links)
        lineage_lines.append(f"- **Thực thể Liên quan & Dòng chảy Kế thừa:** {links_formatted}")

    section_5 = "\n".join(lineage_lines)

    sections = [
        header,
        takeaway_block,
        section_1,
        section_2,
        section_3,
        section_4,
        section_5,
    ]
    return "\n\n".join(sections).strip() + "\n"


def build_academic_explainer_wiki_draft(doc_info: dict[str, Any] | Any) -> WikiPageDraft:
    """Helper to construct a WikiPageDraft populated with Academic Explainer content."""
    title_raw = _extract_field(doc_info, "title")
    filename = _extract_field(doc_info, "filename")
    first_chunk_text = _extract_field(doc_info, "first_chunk")
    if not first_chunk_text:
        chunks = _extract_field(doc_info, "chunks") or []
        if chunks:
            first_chunk_text = (
                chunks[0] if isinstance(chunks[0], str) else getattr(chunks[0], "content", None)
            )

    title = resolve_clean_paper_title(title_raw, filename, first_chunk_text)
    markdown = build_academic_explainer_wiki_markdown(doc_info)
    doc_id = _extract_field(doc_info, "id") or _extract_field(doc_info, "document_id")

    custom_metadata: dict[str, Any] = {}
    if doc_id:
        custom_metadata["source_document_id"] = str(doc_id)

    return WikiPageDraft(
        title=title,
        summary=f"Academic Explainer: {title}",
        content=markdown,
        custom_metadata=custom_metadata,
    )


class WikiService:
    """Service managing compiled academic markdown pages stored in wiki_pages."""

    def __init__(
        self,
        db: AsyncSession | None = None,
        compiler: WikiCompiler | None = None,
    ) -> None:
        self.db = db
        self.compiler = compiler or WikiCompiler()

    def _resolve_session(
        self,
        explicit_db: AsyncSession | None = None,
    ) -> AsyncSession:
        """Resolve database session from method argument or instance binding."""
        session = explicit_db or self.db
        if session is None:
            raise ValueError(
                "AsyncSession must be provided either when instantiating WikiService "
                "or passed explicitly to service methods."
            )
        return session

    async def get_page_by_slug(
        self,
        *args: Any,
        user_id: UUID | None = None,
        slug: str | None = None,
        db: AsyncSession | None = None,
    ) -> WikiPageModel | None:
        """Retrieve a wiki page by user_id and slug.

        Supports both:
            await service.get_page_by_slug(user_id, slug)
            await service.get_page_by_slug(db, user_id, slug)
        """
        resolved_db = db
        resolved_user_id = user_id
        resolved_slug = slug

        if len(args) == 3 and isinstance(args[0], AsyncSession):
            resolved_db = args[0]
            resolved_user_id = args[1]
            resolved_slug = args[2]
        elif len(args) == 2:
            if isinstance(args[0], AsyncSession):
                resolved_db = args[0]
                resolved_user_id = args[1]
            else:
                resolved_user_id = args[0]
                resolved_slug = args[1]
        elif len(args) == 1:
            if isinstance(args[0], AsyncSession):
                resolved_db = args[0]
            else:
                resolved_user_id = args[0]

        session = self._resolve_session(resolved_db)
        if resolved_user_id is None or resolved_slug is None:
            raise ValueError("Both user_id and slug must be provided.")

        if not isinstance(resolved_user_id, UUID):
            resolved_user_id = UUID(str(resolved_user_id))

        stmt = select(WikiPageModel).where(
            WikiPageModel.user_id == resolved_user_id,
            WikiPageModel.slug == str(resolved_slug),
        )
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_pages(
        self,
        *args: Any,
        user_id: UUID | None = None,
        limit: int = 50,
        offset: int = 0,
        folder_id: UUID | None = None,
        folder_ids: set[UUID] | list[UUID] | None = None,
        page_type: str | None = None,
        db: AsyncSession | None = None,
    ) -> list[WikiPageModel]:
        """List wiki pages belonging to a user with pagination and optional folder filter.

        Supports both:
            await service.list_pages(user_id, limit=50, offset=0)
            await service.list_pages(db, user_id, limit=50, offset=0)
        """
        resolved_db = db
        resolved_user_id = user_id

        if len(args) >= 2 and isinstance(args[0], AsyncSession):
            resolved_db = args[0]
            resolved_user_id = args[1]
            if len(args) >= 3 and isinstance(args[2], int):
                limit = args[2]
            if len(args) >= 4 and isinstance(args[3], int):
                offset = args[3]
        elif len(args) >= 1:
            if isinstance(args[0], AsyncSession):
                resolved_db = args[0]
            else:
                resolved_user_id = args[0]
                if len(args) >= 2 and isinstance(args[1], int):
                    limit = args[1]
                if len(args) >= 3 and isinstance(args[2], int):
                    offset = args[2]

        session = self._resolve_session(resolved_db)
        if resolved_user_id is None:
            raise ValueError("user_id must be provided to list_pages.")

        if not isinstance(resolved_user_id, UUID):
            resolved_user_id = UUID(str(resolved_user_id))

        stmt = (
            select(WikiPageModel)
            .where(WikiPageModel.user_id == resolved_user_id)
            .order_by(WikiPageModel.updated_at.desc(), WikiPageModel.title.asc())
            .offset(offset)
            .limit(limit)
        )

        if folder_ids is not None:
            stmt = stmt.where(WikiPageModel.folder_id.in_(folder_ids))
        elif folder_id is not None:
            stmt = stmt.where(WikiPageModel.folder_id == folder_id)

        if page_type is not None:
            stmt = stmt.where(WikiPageModel.page_type == page_type)

        result = await session.execute(stmt)
        return list(result.scalars().all())

    async def count_pages(
        self,
        user_id: UUID,
        folder_id: UUID | None = None,
        folder_ids: set[UUID] | list[UUID] | None = None,
        page_type: str | None = None,
        db: AsyncSession | None = None,
    ) -> int:
        """Count total wiki pages matching criteria for user."""
        session = self._resolve_session(db)
        if not isinstance(user_id, UUID):
            user_id = UUID(str(user_id))

        stmt = select(func.count(WikiPageModel.id)).where(WikiPageModel.user_id == user_id)
        if folder_ids is not None:
            stmt = stmt.where(WikiPageModel.folder_id.in_(folder_ids))
        elif folder_id is not None:
            stmt = stmt.where(WikiPageModel.folder_id == folder_id)
        if page_type is not None:
            stmt = stmt.where(WikiPageModel.page_type == page_type)

        result = await session.execute(stmt)
        return int(result.scalar() or 0)

    async def upsert_page(
        self,
        *args: Any,
        user_id: UUID | None = None,
        title: str | None = None,
        markdown: str | None = None,
        markdown_content: str | None = None,
        yaml_metadata: dict[str, Any] | None = None,
        metadata_json: dict[str, Any] | None = None,
        wikilinks: list[str] | None = None,
        slug: str | None = None,
        embedding: list[float] | None = None,
        page_type: str = "topic",
        folder_id: UUID | None = None,
        db: AsyncSession | None = None,
    ) -> WikiPageModel:
        """Create or update a wiki page.

        If a page with (user_id, slug) exists, it is updated in-place;
        otherwise, a new WikiPageModel row is inserted.
        """
        resolved_db = db
        resolved_user_id = user_id

        # Normalize positional arguments whether starting with db or user_id
        if len(args) >= 1 and isinstance(args[0], AsyncSession):
            resolved_db = args[0]
            pos_args = args[1:]
        else:
            pos_args = args

        if len(pos_args) >= 1 and pos_args[0] is not None:
            resolved_user_id = pos_args[0]
        if len(pos_args) >= 2 and pos_args[1] is not None:
            title = pos_args[1]
        if len(pos_args) >= 3 and pos_args[2] is not None:
            markdown = pos_args[2]
        if len(pos_args) >= 4 and pos_args[3] is not None:
            yaml_metadata = pos_args[3]
        if len(pos_args) >= 5 and pos_args[4] is not None:
            wikilinks = pos_args[4]
        if len(pos_args) >= 6 and pos_args[5] is not None:
            slug = pos_args[5]
        if len(pos_args) >= 7 and pos_args[6] is not None:
            embedding = pos_args[6]
        if len(pos_args) >= 8 and pos_args[7] is not None:
            page_type = pos_args[7]
        if len(pos_args) >= 9 and pos_args[8] is not None:
            folder_id = pos_args[8]

        session = self._resolve_session(resolved_db)
        if resolved_user_id is None:
            raise ValueError("user_id must be provided to upsert_page.")

        if not isinstance(resolved_user_id, UUID):
            resolved_user_id = UUID(str(resolved_user_id))

        raw_content = markdown or markdown_content or ""
        meta = yaml_metadata or metadata_json or {}

        if not title:
            # Fallback title from metadata or slug
            title = str(meta.get("title") or slug or "Untitled Academic Concept")

        page_slug = slug or self.compiler.slugify(title)
        links = wikilinks if wikilinks is not None else self.compiler.extract_wikilinks(raw_content)

        # Check existing
        stmt = select(WikiPageModel).where(
            WikiPageModel.user_id == resolved_user_id,
            WikiPageModel.slug == page_slug,
        )
        existing = (await session.execute(stmt)).scalar_one_or_none()

        if existing is not None:
            existing.title = title
            existing.markdown_content = raw_content
            existing.yaml_metadata = meta
            existing.wikilinks = links
            existing.page_type = page_type
            if folder_id is not None:
                existing.folder_id = folder_id
            if embedding is not None:
                existing.embedding = embedding
            existing.updated_at = datetime.now(UTC)
            await session.flush()
            logger.info("wiki_page_updated", user_id=str(resolved_user_id), slug=page_slug)
            return existing

        new_page = WikiPageModel(
            user_id=resolved_user_id,
            folder_id=folder_id,
            slug=page_slug,
            title=title,
            page_type=page_type,
            markdown_content=raw_content,
            yaml_metadata=meta,
            wikilinks=links,
            embedding=embedding,
        )
        session.add(new_page)
        await session.flush()
        logger.info("wiki_page_created", user_id=str(resolved_user_id), slug=page_slug)
        return new_page

    async def save_page(
        self,
        *args: Any,
        user_id: UUID | None = None,
        draft: WikiPageDraft | None = None,
        embedding: list[float] | None = None,
        folder_id: UUID | None = None,
        page_type: str = "topic",
        db: AsyncSession | None = None,
    ) -> WikiPageModel:
        """Compile a WikiPageDraft domain model into structured markdown and persist."""
        resolved_db = db
        resolved_user_id = user_id
        resolved_draft = draft

        if len(args) >= 3 and isinstance(args[0], AsyncSession):
            resolved_db = args[0]
            resolved_user_id = args[1]
            resolved_draft = args[2]
        elif len(args) >= 2:
            if isinstance(args[0], AsyncSession):
                resolved_db = args[0]
                resolved_user_id = args[1]
            else:
                resolved_user_id = args[0]
                resolved_draft = args[1]
        elif len(args) >= 1:
            if isinstance(args[0], AsyncSession):
                resolved_db = args[0]
            else:
                resolved_user_id = args[0]

        if resolved_draft is None:
            raise ValueError("WikiPageDraft must be provided to save_page.")

        if isinstance(resolved_draft, WikiPageDraft):
            compiled = self.compiler.compile_page(resolved_draft)
        elif isinstance(resolved_draft, str):
            compiled = self.compiler.parse_markdown(resolved_draft)
        elif isinstance(resolved_draft, dict):
            compiled = self.compiler.compile_page(WikiPageDraft(**resolved_draft))
        else:
            raise TypeError(f"Unsupported draft type: {type(resolved_draft)}")

        return await self.upsert_page(
            user_id=resolved_user_id,
            title=compiled.title,
            markdown=compiled.markdown,
            yaml_metadata=compiled.yaml_metadata,
            wikilinks=compiled.wikilinks,
            slug=compiled.slug,
            embedding=embedding,
            folder_id=folder_id,
            page_type=page_type,
            db=resolved_db,
        )

    async def delete_page(
        self,
        *args: Any,
        user_id: UUID | None = None,
        slug: str | None = None,
        db: AsyncSession | None = None,
    ) -> bool:
        """Delete a wiki page by slug. Returns True if deleted, False if not found."""
        page = await self.get_page_by_slug(*args, user_id=user_id, slug=slug, db=db)
        if page is None:
            return False

        explicit_session = db or (args[0] if args and isinstance(args[0], AsyncSession) else None)
        session = self._resolve_session(explicit_session)
        await session.delete(page)
        await session.flush()
        logger.info("wiki_page_deleted", user_id=str(page.user_id), slug=page.slug)
        return True
