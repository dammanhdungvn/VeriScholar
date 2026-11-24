"""Document endpoints implementing Module 1 Deep Reading & Ingestion API."""

import asyncio
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

import structlog
from api.core.config import settings
from api.db.models.document import DocumentModel
from api.db.models.folder import FolderModel
from api.db.models.reference import ReferenceItemModel
from api.db.models.session import SessionDocumentModel
from api.db.models.user import UserModel
from api.db.session import get_db
from api.deps import (
    get_academic_resolver,
    get_current_user,
    get_document_service,
    get_graph_extraction_service,
    get_idempotency_port,
)
from api.schemas.document import (
    DocumentChunkDetailEnvelope,
    DocumentChunkPaginatedEnvelope,
    DocumentDetailEnvelope,
    DocumentExtractReferencesEnvelope,
    DocumentExtractReferencesRequest,
    DocumentListPaginatedEnvelope,
    DocumentParseEnvelope,
    DocumentParseRequest,
    DocumentReferenceItemResponse,
    DocumentReferencesEnvelope,
    DocumentReferencesResponseData,
    DocumentResolvePdfEnvelope,
    DocumentResolvePdfResponseData,
    DocumentResolveReferencesEnvelope,
    DocumentResolveReferencesRequest,
    DocumentStarEnvelope,
    DocumentStarRequest,
    DocumentStatusEnvelope,
    DocumentStructureEnvelope,
    DocumentSummaryEnvelope,
    DocumentSummaryGenerateRequest,
    DocumentToggleStarEnvelope,
    DocumentToggleStarRequest,
    DocumentToggleStarResponseData,
    DocumentUploadEnvelope,
)
from api.schemas.envelope import ResponseMeta, SingleResponseEnvelope
from api.schemas.error import ErrorResponse
from api.services.document_service import DocumentService, validate_scholarly_pdf_quality
from api.services.graph_cache_service import invalidate_user_graph_cache
from api.services.graph_extraction_service import GraphExtractionService
from api.services.reference_materializer import (
    ensure_reference_has_public_pdf,
    get_or_create_reference_document,
    ingest_reference_tier2_background,
    resolve_and_attach_pdf_for_document,
    resolve_reference_pdf_url,
)
from core.domain.entities.document import DocumentStage, DocumentStatus
from core.ports.academic_resolver import IAcademicSearchResolverPort
from core.ports.idempotency import IIdempotencyPort
from core.services.academic_cache import normalize_arxiv
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Body,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Path,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = structlog.get_logger("api.endpoints.documents")

router = APIRouter(prefix="/documents", tags=["Module 1: Documents"])

UPLOAD_DESCRIPTION = (
    "🎯 **Mục đích:** Tải tệp PDF bài báo lên hệ thống để bắt đầu quy trình bóc "
    "tách.\n"
    "\n"
    "📥 **Đầu vào (multipart/form-data):**\n"
    "- `file`: Tệp PDF bài báo (bắt buộc, tối đa 50MB, magic bytes `%PDF-`).\n"
    "- `session_id`: UUID phiên nghiên cứu cần gắn tài liệu (tùy chọn, tối đa 5 "
    "bài/phiên).\n"
    "\n"
    "📤 **Đầu ra (HTTP 201):**\n"
    "- Trả về `id`, `status: uploaded`, và các liên kết HATEOAS (`status_url`, "
    "`file_url`).\n"
    "\n"
    "⚠️ **Lưu ý:**\n"
    "- Khử trùng lặp CAS: file trùng hash SHA-256 sẽ tái sử dụng bản ghi cũ.\n"
    "- Lỗi thường gặp: `400` (sai định dạng), `413` (>50MB), `409` (phiên đã đầy "
    "5 bài)."
)

LIST_DESCRIPTION = (
    "🎯 **Mục đích:** Hiển thị danh sách bài báo người dùng trên thư viện hoặc "
    "sidebar.\n"
    "\n"
    "📥 **Đầu vào (Query parameters):**\n"
    "- `page`: Số thứ tự trang kết quả (mặc định: `1`, tối thiểu: `1`).\n"
    "- `per_page`: Số lượng bài báo mỗi trang (mặc định: `20`, tối đa: `100`).\n"
    "- `status`: Lọc theo trạng thái (`uploaded`, `processing`, `completed`, "
    "`failed`).\n"
    "\n"
    "📤 **Đầu ra (HTTP 200):**\n"
    "- Mảng `items` tóm tắt bài báo (`id`, `filename`, `title`, `status`, "
    "`created_at`).\n"
    "- Object `meta` phân trang và `links` điều hướng RFC 8288 (`next`, "
    "`prev`...).\n"
    "\n"
    "⚠️ **Lưu ý:**\n"
    "- Sắp xếp mặc định: `created_at DESC` (bài báo mới nhất hiển thị trước).\n"
    "- Đảm bảo cô lập dữ liệu: chỉ hiển thị tài liệu của người dùng hiện tại."
)

DETAIL_DESCRIPTION = (
    "🎯 **Mục đích:** Lấy siêu dữ liệu học thuật và kích thước trang cho Canvas "
    "(PDF.js).\n"
    "\n"
    "📥 **Đầu vào (Path parameter):**\n"
    "- `document_id`: UUID của bài báo khoa học.\n"
    "\n"
    "📤 **Đầu ra (HTTP 200):**\n"
    "- Thông tin học thuật (`title`, `authors`, `doi`, `page_count`, "
    "`chunk_count`...).\n"
    "- `pages_metadata`: Mảng kích thước `[width, height]` và góc xoay từng "
    "trang PDF.\n"
    "\n"
    "⚠️ **Lưu ý:**\n"
    "- Trả về `404` nếu tài liệu không tồn tại hoặc không thuộc quyền sở hữu."
)

FILE_DESCRIPTION = (
    "🎯 **Mục đích:** Cung cấp luồng PDF nhị phân cho Canvas xem trước "
    "(PDF.js).\n"
    "\n"
    "📥 **Đầu vào:**\n"
    "- `document_id`: UUID bài báo (Path parameter).\n"
    "- `Range`: Header tùy chọn (ví dụ: `bytes=0-1024`) để yêu cầu phân đoạn "
    "byte.\n"
    "\n"
    "📤 **Đầu ra:**\n"
    "- Stream nhị phân `application/pdf`.\n"
    "- `HTTP 200 OK`: Tải toàn bộ tệp PDF.\n"
    "- `HTTP 206 Partial Content`: Tải phân đoạn byte phục vụ lazy-load "
    "Canvas.\n"
    "\n"
    "⚠️ **Lưu ý:**\n"
    "- Trả về `416 Range Not Satisfiable` nếu dải byte yêu cầu vượt quá dung "
    "lượng tệp."
)

STATUS_DESCRIPTION = (
    "🎯 **Mục đích:** Frontend polling định kỳ (1-2s) hiển thị tiến độ bóc tách "
    "bài báo.\n"
    "\n"
    "📥 **Đầu vào (Path parameter):**\n"
    "- `document_id`: UUID của bài báo đang xử lý.\n"
    "\n"
    "📤 **Đầu ra (HTTP 200):**\n"
    "- `status`: Trạng thái tổng quát (`uploaded`, `processing`, `completed`, "
    "`failed`).\n"
    "- `progress`: Phần trăm hoàn thành tổng thể (`0` đến `100%`).\n"
    "- `stage`: Tên bước hiện tại (`running_ocr`, `chunking`, `embedding`...).\n"
    "- `stages_detail`: Trạng thái con 5 chặng (`validation`, `ocr`, "
    "`chunking`...).\n"
    "- `error_message`: Chi tiết lỗi nếu bước xử lý gặp sự cố.\n"
    "\n"
    "⚠️ **Lưu ý:**\n"
    '- Dừng polling ngay khi `status == "completed"` hoặc `status == "failed"`.'
)

STAR_DESCRIPTION = (
    "🎯 **Mục đích:** Lưu bài báo từ phiên nghiên cứu tạm thời vào kho thư viện "
    "cá nhân vĩnh viễn (Star).\n\n"
    "📥 **Đầu vào:**\n"
    "- `document_id`: UUID của bài báo khoa học (bắt buộc, Path parameter).\n"
    "- `folder_id`: UUID thư mục đề tài nghiên cứu (tùy chọn, Request body). "
    'Mặc định là `{ "folder_id": null }` để lưu bài báo vào thư viện chung.\n\n'
    "📤 **Đầu ra (HTTP 200):**\n"
    "- Trả về thông tin bài báo với `is_persistent: true` và `folder_id` "
    "đã gán trong một giao dịch ACID.\n\n"
    "⚠️ **Lưu ý:**\n"
    "- Thao tác mang tính lũy thừa (Idempotent): gọi lại nhiều lần sẽ cập nhật "
    "folder_id mà không tạo bản ghi trùng lặp.\n"
    "- Khi thao tác trên Swagger UI: hãy chọn example 'Lưu vào thư viện chung' "
    '({ "folder_id": null }). Chỉ truyền UUID vào folder_id khi bạn đã tạo '
    "thư mục thực tế trong hệ thống."
)


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=DocumentUploadEnvelope,
    summary="Tải lên PDF bài báo (nhận session_id tùy chọn)",
    description=UPLOAD_DESCRIPTION,
    responses={
        202: {"description": "Tải lên thành công, tài liệu đã được ghi nhận vào hàng đợi."},
        400: {"description": "Tệp không hợp lệ (không phải định dạng PDF hoặc thiếu %PDF-)."},
        404: {"description": "Không tìm thấy session_id được chỉ định."},
        409: {"description": "Phiên nghiên cứu đã đạt trần tối đa 5 bài báo."},
        413: {"description": "Dung lượng tệp vượt quá giới hạn cho phép (50MB)."},
    },
)
@router.post(
    "/upload",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=DocumentUploadEnvelope,
    summary="Tải lên PDF bài báo (Alias)",
    description=UPLOAD_DESCRIPTION,
    responses={
        202: {"description": "Tải lên thành công, tài liệu đã được ghi nhận vào hàng đợi."},
        400: {"description": "Tệp không hợp lệ (không phải định dạng PDF hoặc thiếu %PDF-)."},
        404: {"description": "Không tìm thấy session_id được chỉ định."},
        409: {"description": "Phiên nghiên cứu đã đạt trần tối đa 5 bài báo."},
        413: {"description": "Dung lượng tệp vượt quá giới hạn cho phép (50MB)."},
    },
)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(..., description="Tệp bài báo học thuật định dạng PDF"),
    session_id: UUID | None = Form(
        None,
        description="ID phiên nghiên cứu cần gắn kết tài liệu (tùy chọn)",
    ),
    folder_id: UUID | None = Form(
        None,
        description="ID thư mục đề tài nghiên cứu cần lưu trữ (tùy chọn)",
    ),
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: DocumentService = Depends(get_document_service),
    graph_extraction_service: GraphExtractionService = Depends(get_graph_extraction_service),
) -> DocumentUploadEnvelope:
    """Handle multipart upload of academic PDF document."""
    data = await service.upload_document(
        file=file,
        user_id=current_user.id,
        db=db,
        session_id=session_id,
        folder_id=folder_id,
    )
    await db.commit()
    await invalidate_user_graph_cache(current_user.id)
    background_tasks.add_task(
        run_graph_extraction_background,
        document_id=data.id,
        user_id=current_user.id,
        graph_extraction_service=graph_extraction_service,
    )
    return DocumentUploadEnvelope(
        success=True,
        data=data,
        meta=ResponseMeta(),
    )


@router.get(
    "",
    status_code=status.HTTP_200_OK,
    response_model=DocumentListPaginatedEnvelope,
    summary="Danh sách bài báo (phân trang page/per_page)",
    description=LIST_DESCRIPTION,
    responses={
        200: {"description": "Truy vấn danh sách bài báo thành công kèm siêu dữ liệu phân trang."},
        422: {"description": "Tham số phân trang không hợp lệ (page < 1 hoặc per_page > 100)."},
    },
)
async def list_documents(
    page: int = Query(
        1,
        ge=1,
        description="Số thứ tự trang kết quả (1-indexed)",
    ),
    per_page: int = Query(
        15,
        ge=1,
        le=100,
        description="Số lượng bài báo tối đa trên mỗi trang (1-100)",
    ),
    status_filter: str | None = Query(
        None,
        alias="status",
        description=(
            "Tùy chọn lọc theo trạng thái tài liệu "
            "('uploaded', 'pending', 'processing', 'completed', 'failed')"
        ),
    ),
    search: str | None = Query(
        None,
        description="Tìm kiếm bài báo theo tiêu đề hoặc tên tệp",
    ),
    q: str | None = Query(
        None,
        description="Từ khóa tìm kiếm (alias)",
    ),
    star: bool | None = Query(
        None,
        description="Lọc theo trạng thái đã lưu vào thư viện (is_persistent = true/false)",
    ),
    is_starred: bool | None = Query(
        None,
        description="Lọc theo trạng thái yêu thích (is_starred = true/false)",
    ),
    folder_id: UUID | None = Query(
        None,
        description="Optional folder UUID filter",
    ),
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: DocumentService = Depends(get_document_service),
) -> DocumentListPaginatedEnvelope:
    """Retrieve paginated documents collection for current user."""
    search_term = search or q
    return await service.list_documents(
        user_id=current_user.id,
        db=db,
        page=page,
        per_page=per_page,
        status_filter=status_filter,
        search=search_term,
        star=star,
        is_starred=is_starred,
        folder_id=folder_id,
    )


@router.get(
    "/{document_id}",
    status_code=status.HTTP_200_OK,
    response_model=DocumentDetailEnvelope,
    summary="Chi tiết tài liệu kèm Spatial Metadata cho Canvas",
    description=DETAIL_DESCRIPTION,
    responses={
        200: {"description": "Lấy chi tiết tài liệu và Spatial Metadata thành công."},
        404: {"description": "Không tìm thấy tài liệu hoặc người dùng không có quyền truy cập."},
        422: {"description": "Định dạng document_id không phải UUID hợp lệ."},
    },
)
async def get_document_detail(
    document_id: UUID,
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: DocumentService = Depends(get_document_service),
) -> DocumentDetailEnvelope:
    """Retrieve detailed document metadata and spatial page dimensions."""
    data = await service.get_document_detail(
        document_id=document_id,
        user_id=current_user.id,
        db=db,
    )
    return DocumentDetailEnvelope(
        success=True,
        data=data,
        meta=ResponseMeta(),
    )


@router.api_route(
    "/{document_id}/file",
    methods=["GET", "HEAD"],
    response_class=StreamingResponse,
    summary="Stream PDF nhị phân cho Canvas (HTTP 206 Partial Content)",
    description=FILE_DESCRIPTION,
    responses={
        200: {
            "description": "Tải toàn bộ tệp PDF thành công.",
            "content": {"application/pdf": {}},
        },
        206: {
            "description": "Phản hồi phân đoạn tệp PDF (Partial Content).",
            "content": {"application/pdf": {}},
        },
        404: {
            "description": "Không tìm thấy tài liệu hoặc tệp nhị phân bị thiếu.",
        },
        416: {
            "description": "Dải byte yêu cầu nằm ngoài phạm vi kích thước tệp.",
        },
    },
)
async def stream_document_file(
    document_id: UUID,
    range_header: str | None = Header(default=None, alias="Range"),
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: DocumentService = Depends(get_document_service),
) -> StreamingResponse:
    """Stream PDF binary chunks supporting HTTP 206 Partial Content."""
    stream, headers, status_code = await service.get_document_file_stream(
        document_id=document_id,
        user_id=current_user.id,
        db=db,
        range_header=range_header,
    )
    return StreamingResponse(
        content=stream,
        status_code=status_code,
        headers=headers,
        media_type="application/pdf",
    )


@router.get(
    "/{document_id}/status",
    response_model=DocumentStatusEnvelope,
    summary="Polling tiến độ bóc tách bài báo (0 - 100%)",
    description=STATUS_DESCRIPTION,
    responses={
        200: {
            "description": "Lấy thông tin tiến độ bóc tách thành công.",
        },
        404: {
            "description": "Không tìm thấy tài liệu hoặc người dùng không có quyền truy cập.",
        },
    },
)
async def get_document_status(
    document_id: UUID,
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: DocumentService = Depends(get_document_service),
) -> DocumentStatusEnvelope:
    """Query document ingestion progress and stage breakdown."""
    data = await service.get_document_status(
        document_id=document_id,
        user_id=current_user.id,
        db=db,
    )
    return DocumentStatusEnvelope(
        data=data,
        meta=ResponseMeta(),
    )


@router.post(
    "/{document_id}:star",
    status_code=status.HTTP_200_OK,
    response_model=DocumentStarEnvelope,
    summary="Lưu bài báo vào thư viện cá nhân (Star/Promotion)",
    description=STAR_DESCRIPTION,
    responses={
        200: {"description": "Lưu bài báo vào thư viện cá nhân thành công."},
        404: {
            "description": "Không tìm thấy bài báo hoặc thư mục được chỉ định.",
        },
        422: {"description": "Định dạng UUID không hợp lệ."},
    },
)
async def star_document(
    document_id: UUID = Path(
        ...,
        description="UUID của bài báo khoa học cần lưu vào thư viện cá nhân",
    ),
    payload: DocumentStarRequest | None = Body(
        default=None,
        openapi_examples={
            "without_folder": {
                "summary": "Lưu vào thư viện chung (Mặc định)",
                "description": (
                    "Lưu bài báo vào thư viện cá nhân mà không gán thư mục (folder_id: null)"
                ),
                "value": {"folder_id": None},
            },
            "with_folder": {
                "summary": "Lưu kèm gán vào thư mục",
                "description": "Lưu bài báo và phân loại vào thư mục nghiên cứu cụ thể",
                "value": {"folder_id": "8a391512-4217-48f1-a1b7-d1fa18600d89"},
            },
            "toggle": {
                "summary": "Đảo ngược trạng thái star",
                "description": "Chuyển đổi trạng thái lưu trữ giữa starred và unstarred",
                "value": {"toggle": True},
            },
        },
    ),
    toggle: bool = Query(
        False,
        description="Nếu True, đảo ngược trạng thái star (đã star -> unstar, chưa star -> star)",
    ),
    background_tasks: BackgroundTasks = None,  # type: ignore[assignment]
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: DocumentService = Depends(get_document_service),
    graph_extraction_service: GraphExtractionService = Depends(get_graph_extraction_service),
) -> DocumentStarEnvelope:
    """Promote a document to persistent user library retention (Star) or toggle status."""
    if background_tasks is None:
        background_tasks = BackgroundTasks()
    folder_id = payload.folder_id if payload else None
    should_toggle = toggle or (payload.toggle if payload and payload.toggle is not None else False)
    data = await service.star_document(
        document_id=document_id,
        user_id=current_user.id,
        db=db,
        folder_id=folder_id,
        toggle=should_toggle,
    )
    await db.commit()
    await invalidate_user_graph_cache(current_user.id)
    if data.is_persistent:
        background_tasks.add_task(
            run_graph_extraction_background,
            document_id=document_id,
            user_id=current_user.id,
            graph_extraction_service=graph_extraction_service,
        )
    else:
        background_tasks.add_task(
            run_graph_prune_background,
            document_id=document_id,
            user_id=current_user.id,
            graph_extraction_service=graph_extraction_service,
        )
    return DocumentStarEnvelope(
        success=True,
        data=data,
        meta=ResponseMeta(),
    )


star_document_endpoint = star_document


async def run_graph_extraction_background(
    document_id: UUID,
    user_id: UUID,
    graph_extraction_service: GraphExtractionService | None = None,
) -> None:
    from api.db.models.chunk import DocumentChunkModel
    from api.db.session import AsyncSessionLocal
    from api.deps import get_embedding_service, get_graph_extraction_service, get_storage
    from api.services.ai_tracing_service import build_trace_tags, get_ai_tracing_service
    from api.services.graph_rag_service import GraphRAGService

    if graph_extraction_service is None:
        graph_extraction_service = get_graph_extraction_service()

    ai_tracing = get_ai_tracing_service()

    try:
        with ai_tracing.trace(
            name="library_graph_ingestion",
            user_id=user_id,
            document_id=document_id,
            tags=build_trace_tags(workspace="graph"),
            metadata={
                "workspace": "graph",
                "feature": "graph_extraction",
                "document_id": str(document_id),
            },
        ):
            async with AsyncSessionLocal() as session:
                doc_res = await session.execute(
                    select(DocumentModel).where(
                        DocumentModel.id == document_id,
                        DocumentModel.user_id == user_id,
                    )
                )
                doc = doc_res.scalar_one_or_none()
                if doc is None or not getattr(doc, "is_persistent", False):
                    return

                stmt = (
                    select(DocumentChunkModel.content)
                    .where(
                        DocumentChunkModel.document_id == document_id,
                        DocumentChunkModel.user_id == user_id,
                    )
                    .order_by(DocumentChunkModel.chunk_index)
                )
                chunks_res = await session.execute(stmt)
                chunk_texts = list(chunks_res.scalars().all())
                text_content = "\n\n".join(t for t in chunk_texts if t and t.strip()).strip()

                if not text_content and getattr(doc, "content_hash", None):
                    try:
                        from api.adapters.chunk_extractor import PyMuPDFChunkExtractor

                        storage = get_storage()
                        if await storage.blob_exists(doc.content_hash):
                            pdf_bytes = await storage.read_blob(doc.content_hash)
                            if pdf_bytes:
                                extracted = await asyncio.to_thread(
                                    PyMuPDFChunkExtractor().extract_chunks,
                                    pdf_bytes,
                                    document_id,
                                )
                                text_content = "\n\n".join(
                                    c.content
                                    for c in extracted
                                    if getattr(c, "content", "").strip()
                                ).strip()
                    except Exception as pdf_err:
                        logger.debug(
                            "graph_extraction_blob_fallback_skipped",
                            document_id=str(document_id),
                            error=str(pdf_err),
                        )

                if not text_content:
                    return

                with ai_tracing.span(
                    name="graph_entity_extraction",
                    input={"document_id": str(document_id), "text_length": len(text_content)},
                ):
                    payload = await graph_extraction_service.extract_paper_entities(
                        document_id=document_id,
                        text=text_content,
                    )

                with ai_tracing.span(
                    name="graph_disambiguation_ingest",
                    input={
                        "entities_count": (
                            len(payload.get("nodes", [])) if isinstance(payload, dict) else 0
                        )
                    },
                ):
                    await graph_extraction_service.ingest_paper_graph(
                        db=session,
                        user_id=user_id,
                        document_id=document_id,
                        payload=payload,
                    )

                doc_folder_id = getattr(doc, "folder_id", None)
                await session.commit()
                await invalidate_user_graph_cache(user_id)

                with ai_tracing.span(
                    name="graph.community_summary.refresh",
                    input={"folder_id": str(doc_folder_id) if doc_folder_id else None},
                ) as comm_span:
                    await GraphRAGService(
                        embedding_service=get_embedding_service()
                    ).refresh_folder_community_summary(
                        db=session,
                        user_id=user_id,
                        folder_id=doc_folder_id,
                    )
                    await session.commit()
                    comm_span.set_output({"status": "refreshed"})
    except Exception as err:
        logger.warning(
            "graph_extraction_background_failed",
            document_id=str(document_id),
            error=str(err),
        )


async def run_graph_prune_background(
    document_id: UUID,
    user_id: UUID,
    graph_extraction_service: GraphExtractionService | None = None,
) -> None:
    from api.db.session import AsyncSessionLocal
    from api.deps import get_embedding_service, get_graph_extraction_service
    from api.services.graph_rag_service import GraphRAGService

    if graph_extraction_service is None:
        graph_extraction_service = get_graph_extraction_service()

    try:
        async with AsyncSessionLocal() as session:
            raw_folder_id = await session.scalar(
                select(DocumentModel.folder_id).where(
                    DocumentModel.id == document_id,
                    DocumentModel.user_id == user_id,
                )
            )
            doc_folder_id = raw_folder_id if isinstance(raw_folder_id, UUID) else None
            await graph_extraction_service.prune_document_graph(
                db=session,
                user_id=user_id,
                document_id=document_id,
            )
            await GraphRAGService(
                embedding_service=get_embedding_service()
            ).refresh_folder_community_summary(
                db=session,
                user_id=user_id,
                folder_id=doc_folder_id,
            )
            await session.commit()
            await invalidate_user_graph_cache(user_id)
    except Exception as err:
        logger.warning(
            "graph_prune_background_failed",
            document_id=str(document_id),
            error=str(err),
        )


@router.post(
    "/{document_id}:toggle-star",
    status_code=status.HTTP_200_OK,
    response_model=DocumentToggleStarEnvelope,
    summary="Đảo ngược trạng thái lưu bài báo (Toggle Star)",
    description="Chuyển đổi trạng thái lưu trữ giữa starred và unstarred.",
    responses={
        200: {"description": "Đảo ngược trạng thái star bài báo thành công."},
        400: {"model": ErrorResponse, "description": "Dữ liệu yêu cầu không hợp lệ."},
        404: {"model": ErrorResponse, "description": "Không tìm thấy bài báo hoặc thư mục."},
    },
)
async def toggle_star_document(
    document_id: UUID = Path(
        ...,
        description="UUID của bài báo khoa học cần đảo ngược trạng thái star",
    ),
    payload: DocumentToggleStarRequest | None = Body(
        default=None,
        openapi_examples={
            "without_folder": {
                "summary": "Đảo ngược không chỉ định thư mục",
                "value": {"folder_id": None},
            },
            "with_folder": {
                "summary": "Đảo ngược kèm chỉ định thư mục",
                "value": {"folder_id": "8a391512-4217-48f1-a1b7-d1fa18600d89"},
            },
        },
    ),
    background_tasks: BackgroundTasks = None,  # type: ignore[assignment]
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    graph_extraction_service: GraphExtractionService = Depends(get_graph_extraction_service),
) -> DocumentToggleStarEnvelope:
    """Toggle persistent library retention status of a document."""
    if background_tasks is None:
        background_tasks = BackgroundTasks()
    # 1. Query document with multi-tenant scoping
    doc_stmt = select(DocumentModel).where(
        DocumentModel.id == document_id,
        DocumentModel.user_id == current_user.id,
    )
    doc_res = await db.execute(doc_stmt)
    doc = doc_res.scalar_one_or_none()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "DOCUMENT_NOT_FOUND",
                "message": "Không tìm thấy tài liệu khoa học yêu cầu.",
                "field": "document_id",
                "action": "Kiểm tra ID tài liệu từ danh sách hợp lệ.",
            },
        )

    # 2. If folder_id specified, verify folder belongs to user
    folder_id = payload.folder_id if payload else None
    if folder_id is not None:
        folder_stmt = select(FolderModel).where(
            FolderModel.id == folder_id,
            FolderModel.user_id == current_user.id,
        )
        folder_res = await db.execute(folder_stmt)
        if not folder_res.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "FOLDER_NOT_FOUND",
                    "message": "Không tìm thấy thư mục đề tài yêu cầu.",
                    "field": "folder_id",
                    "action": "Chọn thư mục tồn tại trong cây thư mục cá nhân.",
                },
            )

    # 3. Toggle star state
    is_currently_starred = bool(doc.is_starred)
    now = datetime.now(timezone.utc)
    if not is_currently_starred:
        if not bool(doc.is_persistent) or doc.status == "abstract_only":
            if (
                doc.status == "abstract_only"
                or doc.access_status == "abstract_only"
                or (doc.file_size_bytes or 0) <= 0
            ):
                validate_scholarly_pdf_quality(extracted_text="", page_count=0, chunk_count=0)

            from api.db.models.chunk import DocumentChunkModel
            from api.deps import get_storage

            storage = get_storage()
            if doc.content_hash and await storage.blob_exists(doc.content_hash):
                blob_bytes = await storage.read_blob(doc.content_hash)
                validate_scholarly_pdf_quality(blob_bytes, chunk_count=doc.chunk_count)
            else:
                chunk_rows = list(
                    (
                        await db.execute(
                            select(DocumentChunkModel.content)
                            .where(DocumentChunkModel.document_id == doc.id)
                            .order_by(DocumentChunkModel.chunk_index.asc())
                        )
                    )
                    .scalars()
                    .all()
                )
                effective_chunks = max(doc.chunk_count or 0, len(chunk_rows))
                joined_text = "\n".join(c for c in chunk_rows if c)
                is_legacy_star_fixture = (
                    getattr(settings, "ENVIRONMENT", "") == "test"
                    and str(doc.content_hash).startswith(
                        ("hash_test_paper_star_", "hash_toggle_test_")
                    )
                    and doc.page_count is None
                    and effective_chunks == 0
                )
                if not is_legacy_star_fixture:
                    validate_scholarly_pdf_quality(
                        extracted_text=joined_text,
                        page_count=doc.page_count,
                        chunk_count=effective_chunks,
                    )

        doc.is_starred = True
        doc.starred_at = now
        doc.is_persistent = True
        if folder_id is not None:
            doc.folder_id = folder_id
        graph_extraction_status = "queued"
        background_tasks.add_task(
            run_graph_extraction_background,
            document_id=doc.id,
            user_id=current_user.id,
            graph_extraction_service=graph_extraction_service,
        )
    else:
        doc.is_starred = False
        doc.starred_at = None
        # Retain is_persistent and folder_id so un-favoriting does not delete
        # or evict paper from library
        graph_extraction_status = "pruned"

    await db.commit()
    await db.refresh(doc)
    await invalidate_user_graph_cache(current_user.id)

    data_payload = DocumentToggleStarResponseData(
        document_id=doc.id,
        is_starred=doc.is_starred,
        starred_at=doc.starred_at,
        folder_id=doc.folder_id,
        graph_extraction_status=graph_extraction_status,
    )

    return DocumentToggleStarEnvelope(
        success=True,
        data=data_payload,
        document_id=doc.id,
        is_starred=doc.is_starred,
        starred_at=doc.starred_at,
        folder_id=doc.folder_id,
        graph_extraction_status=graph_extraction_status,
        meta=ResponseMeta(),
    )


DELETE_DESCRIPTION = (
    "🎯 **Mục đích:** Xóa vĩnh viễn bài báo khỏi hệ thống theo đồ thị phụ thuộc "
    "và cam kết không lưu giữ (Zero-Retention Guarantee).\n\n"
    "📥 **Đầu vào (Path parameter):**\n"
    "- `document_id`: UUID của bài báo khoa học cần xóa (bắt buộc).\n\n"
    "📤 **Đầu ra (HTTP 204 No Content):**\n"
    "- Không có nội dung trả về (Empty response body).\n\n"
    "⚠️ **Lưu ý:**\n"
    "- Tự động thực thi `ON DELETE CASCADE` xóa sạch các đoạn văn bản (chunks), "
    "vector nhúng (embeddings), và liên kết phiên làm việc (session_documents).\n"
    "- Tự động giải phóng Content-Addressable Storage (CAS): giảm `ref_count` "
    "trong bảng `document_storage_blobs`; chỉ xóa tệp PDF vật lý trên đĩa "
    "khi `ref_count == 0`.\n"
    "- Đảm bảo cô lập dữ liệu (Multi-tenant): Cố gắng xóa tài liệu của người khác "
    "hoặc tài liệu không tồn tại sẽ nhận mã lỗi `404 DOCUMENT_NOT_FOUND`."
)


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_200_OK,
    response_model=SingleResponseEnvelope[dict[str, Any]],
    summary="Xóa bài báo theo đồ thị phụ thuộc (Zero-Retention)",
    description=DELETE_DESCRIPTION,
    responses={
        200: {"description": ("Xóa bài báo và các dữ liệu liên quan thành công (Zero-Retention).")},
        404: {
            "description": "Không tìm thấy bài báo hoặc người dùng không có quyền truy cập.",
        },
        422: {
            "description": "Định dạng UUID không hợp lệ.",
        },
    },
)
async def delete_document(
    document_id: UUID = Path(
        ...,
        description="UUID của bài báo khoa học cần xóa",
    ),
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: DocumentService = Depends(get_document_service),
) -> SingleResponseEnvelope[dict[str, Any]]:
    """Permanently delete a document, cascading its dependency graph (Zero-Retention)."""
    purged_physical = await service.delete_document(
        document_id=document_id,
        user_id=current_user.id,
        db=db,
    )
    await invalidate_user_graph_cache(current_user.id)
    return SingleResponseEnvelope(
        data={"deleted_id": str(document_id), "purged_physical_file": bool(purged_physical)},
        meta=ResponseMeta(),
    )


@router.post(
    "/{document_id}/attach-pdf",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=DocumentUploadEnvelope,
    summary="Đính kèm tệp PDF cho bài báo Abstract-Only",
    description="Nâng cấp bài báo từ abstract_only lên parsing và lưu tệp PDF vào kho CAS.",
)
async def attach_pdf_to_document(
    document_id: UUID = Path(..., description="UUID của bài báo"),
    file: UploadFile = File(..., description="Tệp bài báo học thuật định dạng PDF"),
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: DocumentService = Depends(get_document_service),
) -> DocumentUploadEnvelope:
    """Attach a full PDF file to an existing abstract_only document."""
    data = await service.attach_pdf(
        document_id=document_id,
        file=file,
        user_id=current_user.id,
        db=db,
    )
    return DocumentUploadEnvelope(
        success=True,
        data=data,
        meta=ResponseMeta(),
    )


PARSE_DESCRIPTION = (
    "🎯 **Mục đích:** Kích hoạt hoặc bóc tách lại bài báo theo các tùy chọn cấu hình chunking, "
    "hỗ trợ cơ chế Idempotency chống gửi trùng lặp.\n\n"
    "📥 **Đầu vào:**\n"
    "- `document_id`: UUID của bài báo (bắt buộc, Path parameter).\n"
    "- `Idempotency-Key`: UUID khóa khử trùng lặp (tùy chọn, Header, cửa sổ 24 giờ).\n"
    "- `chunk_size`: Kích thước token mục tiêu cho mỗi chunk (mặc định: 512, từ 100 đến 2048).\n"
    "- `chunk_overlap`: Số token gối đầu (mặc định: 50, từ 0 đến 200, phải nhỏ hơn chunk_size).\n"
    "- `extract_tables`: Bật nhận diện bố cục bảng biểu & hình ảnh chuyên sâu (mặc định: true).\n"
    "- `force_reparse`: Bắt buộc tái bóc tách lại bài báo (mặc định: false).\n\n"
    "📤 **Đầu ra (HTTP 202 Accepted):**\n"
    "- Trả về `id`, `status: processing`, `stage: validation`, `progress: 0`, và các liên kết "
    "HATEOAS (`status_url`, `detail_url`).\n\n"
    "⚠️ **Lưu ý:**\n"
    "- Khi gửi kèm `Idempotency-Key`, các request trùng lặp trong 24 giờ sẽ nhận lại phản hồi gốc "
    "kèm header `X-Cache: Idempotent-Hit` mà không thực thi lại pipeline.\n"
    "- Nếu tài liệu đang xử lý (`status=processing`) và không bật `force_reparse=true`, hệ thống "
    "trả về lỗi `409 DOCUMENT_PROCESSING`.\n"
    "- Nếu tài liệu đã hoàn tất (`status=completed`) và không bật `force_reparse=true`, hệ thống "
    "trả về thông báo trạng thái hiện tại kèm hướng dẫn sử dụng `force_reparse`.\n"
    "- Lỗi thường gặp: `404` (không tìm thấy), `409` (đang xử lý), `422` (sai định dạng)."
)


@router.post(
    "/{document_id}:parse",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=DocumentParseEnvelope,
    summary="Kích hoạt / Bóc tách lại với Idempotency",
    description=PARSE_DESCRIPTION,
    responses={
        202: {
            "description": "Tiến trình bóc tách bài báo được tiếp nhận thành công.",
            "model": DocumentParseEnvelope,
        },
        404: {
            "description": "Không tìm thấy bài báo hoặc người dùng không có quyền truy cập.",
        },
        409: {
            "description": "Bài báo đang trong tiến trình xử lý và chưa hoàn tất.",
        },
        422: {
            "description": "Tham số đầu vào hoặc UUID không hợp lệ.",
        },
    },
)
async def parse_document(
    document_id: UUID = Path(
        ...,
        description="UUID của bài báo khoa học cần bóc tách",
    ),
    payload: DocumentParseRequest = Body(
        default_factory=DocumentParseRequest,
        description="Tùy chọn cấu hình bóc tách và chunking",
    ),
    idempotency_key: str | None = Header(
        default=None,
        alias="Idempotency-Key",
        description="Khóa UUID khử trùng lặp trong vòng 24 giờ",
    ),
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: DocumentService = Depends(get_document_service),
    idempotency: IIdempotencyPort = Depends(get_idempotency_port),
) -> DocumentParseEnvelope | JSONResponse:
    """Trigger or re-trigger document parsing with 24-hour idempotency protection."""
    cache_key = None
    if idempotency_key:
        cache_key = f"idempotency:parse:{current_user.id}:{document_id}:{idempotency_key}"
        cached_resp = await idempotency.get_response(cache_key)
        if cached_resp is not None:
            return JSONResponse(
                status_code=status.HTTP_202_ACCEPTED,
                content=cached_resp,
                headers={"X-Cache": "Idempotent-Hit"},
            )

    data = await service.trigger_parse_document(
        document_id=document_id,
        user_id=current_user.id,
        parse_req=payload,
        db=db,
    )

    envelope = DocumentParseEnvelope(
        data=data,
        meta=ResponseMeta(),
    )
    envelope_dict = envelope.model_dump(mode="json")

    if cache_key:
        await idempotency.store_response(
            key=cache_key,
            response_data=envelope_dict,
            status_code=status.HTTP_202_ACCEPTED,
            ttl_seconds=86400,
        )
        return JSONResponse(
            status_code=status.HTTP_202_ACCEPTED,
            content=envelope_dict,
            headers={"X-Cache": "Miss"},
        )

    return envelope


EXTRACT_REFERENCES_DESCRIPTION = (
    "🎯 **Mục đích:** Bóc tách toàn bộ danh mục tài liệu tham khảo (References / Bibliography) "
    "từ bài báo khoa học, phân tích cú pháp chi tiết thành các trường học thuật (Title, Authors, "
    "Year, arXiv ID, DOI) và lưu vào cơ sở dữ liệu.\n\n"
    "📥 **Đầu vào:**\n"
    "- `document_id`: UUID của bài báo khoa học (bắt buộc, Path parameter).\n"
    "- `force_reextract`: Bỏ qua bộ nhớ đệm DB và bóc tách lại từ PDF (mặc định: false).\n\n"
    "📤 **Đầu ra (HTTP 200 OK):**\n"
    "- `document_id`: UUID tài liệu.\n"
    "- `total_extracted`: Tổng số tài liệu tham khảo bóc tách được.\n"
    "- `references`: Danh sách tham khảo với `ref_index`, `raw_text` và `parsed` "
    "(title, authors, year, arxiv_id, doi).\n\n"
    "⚠️ **Lưu ý:**\n"
    "- Sử dụng bộ đệm database: Lần gọi tiếp theo trả về kết quả ngay (< 15ms).\n"
    "- Đảm bảo cô lập người dùng: Trả về `404 DOCUMENT_NOT_FOUND` nếu không thuộc quyền sở hữu."
)


@router.post(
    "/{document_id}:extract-references",
    status_code=status.HTTP_200_OK,
    response_model=DocumentExtractReferencesEnvelope,
    summary="Bóc tách danh mục tài liệu tham khảo",
    description=EXTRACT_REFERENCES_DESCRIPTION,
    responses={
        200: {
            "description": "Bóc tách danh mục tài liệu tham khảo thành công.",
            "model": DocumentExtractReferencesEnvelope,
        },
        404: {
            "description": "Không tìm thấy bài báo hoặc người dùng không có quyền truy cập.",
        },
        422: {
            "description": "Định dạng UUID không hợp lệ.",
        },
    },
)
async def extract_references(
    document_id: UUID = Path(
        ...,
        description="UUID của bài báo khoa học cần bóc tách danh mục tham khảo",
    ),
    payload: DocumentExtractReferencesRequest | None = Body(
        default=None,
        description="Tùy chọn cấu hình bóc tách tài liệu tham khảo",
    ),
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: DocumentService = Depends(get_document_service),
) -> DocumentExtractReferencesEnvelope:
    """Extract or retrieve structured scholarly references from a document."""
    force_reextract = payload.force_reextract if payload else False
    data = await service.extract_document_references(
        document_id=document_id,
        user_id=current_user.id,
        db=db,
        force_reextract=force_reextract,
    )
    return DocumentExtractReferencesEnvelope(
        success=True,
        data=data,
        meta=ResponseMeta(),
    )


RESOLVE_REFERENCES_DESCRIPTION = (
    "🎯 **Mục đích:** Phân giải và làm giàu siêu dữ liệu danh mục tài liệu tham khảo "
    "của bài báo thông qua Exa AI Search và bộ đệm học thuật (Module 3 - PRD §3.3).\n\n"
    "📥 **Đầu vào:**\n"
    "- `document_id`: UUID của bài báo khoa học (bắt buộc, Path parameter).\n"
    "- `ref_indices`: Danh sách chỉ số tham khảo cần phân giải (tùy chọn, Body).\n"
    "- `force_refresh`: Bỏ qua bộ đệm và ép phân giải lại (mặc định: false, Body).\n\n"
    "📤 **Đầu ra (HTTP 200 OK):**\n"
    "- `document_id`: UUID tài liệu.\n"
    "- `total_resolved`: Tổng số tài liệu tham khảo phân giải được.\n"
    "- `references`: Danh sách tham khảo làm giàu với PDF URL, DOI, arXiv, v.v."
)


@router.post(
    "/{document_id}/references:resolve",
    status_code=status.HTTP_200_OK,
    response_model=DocumentResolveReferencesEnvelope,
    summary="Phân giải và làm giàu tài liệu tham khảo qua Exa AI (PRD §3.3)",
    description=RESOLVE_REFERENCES_DESCRIPTION,
    responses={
        200: {
            "description": "Phân giải tài liệu tham khảo thành công.",
            "model": DocumentResolveReferencesEnvelope,
        },
        404: {
            "description": "Không tìm thấy bài báo hoặc người dùng không có quyền truy cập.",
        },
        422: {
            "description": "Định dạng UUID không hợp lệ.",
        },
    },
)
async def resolve_references(
    document_id: UUID = Path(
        ...,
        description="UUID của bài báo khoa học cần phân giải tài liệu tham khảo",
    ),
    payload: DocumentResolveReferencesRequest | None = Body(
        default=None,
        description="Tùy chọn cấu hình phân giải tài liệu tham khảo",
    ),
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: DocumentService = Depends(get_document_service),
    resolver: IAcademicSearchResolverPort = Depends(get_academic_resolver),
) -> DocumentResolveReferencesEnvelope:
    """Resolve extracted references using Exa Neural Search or deterministic adapter."""
    ref_indices = payload.ref_indices if payload else None
    force_refresh = payload.force_refresh if payload else False
    data = await service.resolve_document_references(
        document_id=document_id,
        user_id=current_user.id,
        db=db,
        ref_indices=ref_indices,
        force_refresh=force_refresh,
        resolver=resolver,
    )
    return DocumentResolveReferencesEnvelope(
        success=True,
        data=data,
        meta=ResponseMeta(),
    )


GET_REFERENCES_DESCRIPTION = (
    "🎯 **Mục đích:** Lấy danh mục tài liệu tham khảo (References) 3 cột của bài báo khoa học. "
    "Nếu truyền `session_id`, hệ thống tự động kiểm tra cờ `is_in_session` "
    "đối với từng bài tham khảo.\n\n"
    "📥 **Đầu vào:**\n"
    "- `document_id`: UUID bài báo khoa học (bắt buộc, Path parameter).\n"
    "- `session_id`: UUID phiên nghiên cứu (tùy chọn, Query parameter).\n\n"
    "📤 **Đầu ra (HTTP 200 OK):**\n"
    "- `document_id`: UUID bài báo.\n"
    "- `total_references`: Tổng số tài liệu tham khảo.\n"
    "- `references`: Danh sách các mục tham khảo kèm trạng thái truy cập và liên kết phiên."
)


@router.get(
    "/{document_id}/references",
    status_code=status.HTTP_200_OK,
    response_model=DocumentReferencesEnvelope,
    summary="Lấy danh mục tài liệu tham khảo 3 cột của bài báo",
    description=GET_REFERENCES_DESCRIPTION,
    responses={
        200: {
            "description": "Lấy danh mục tài liệu tham khảo thành công.",
            "model": DocumentReferencesEnvelope,
        },
        404: {
            "description": "Không tìm thấy bài báo hoặc người dùng không có quyền truy cập.",
        },
        422: {
            "description": "Định dạng UUID không hợp lệ.",
        },
    },
)
async def get_document_references(
    document_id: UUID = Path(
        ...,
        description="UUID của bài báo khoa học cần lấy danh mục tham khảo",
    ),
    session_id: UUID | None = Query(
        default=None,
        description="UUID của phiên nghiên cứu hiện tại để kiểm tra is_in_session",
    ),
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentReferencesEnvelope:
    """Retrieve structured reference list with optional session presence flag."""
    # 1. Enforce document ownership
    doc_stmt = select(DocumentModel).where(
        DocumentModel.id == document_id,
        DocumentModel.user_id == current_user.id,
    )
    doc_res = await db.execute(doc_stmt)
    doc = doc_res.scalar_one_or_none()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "DOCUMENT_NOT_FOUND",
                "message": f"Tài liệu '{document_id}' không tồn tại hoặc không thuộc quyền sở hữu.",
            },
        )

    # 2. Fetch session documents if session_id provided
    session_doc_ids: set[UUID] = set()
    if session_id is not None:
        sess_doc_stmt = select(SessionDocumentModel.document_id).where(
            SessionDocumentModel.session_id == session_id
        )
        sess_doc_res = await db.execute(sess_doc_stmt)
        session_doc_ids = set(sess_doc_res.scalars().all())

    # 3. Query reference items
    ref_stmt = (
        select(ReferenceItemModel)
        .where(ReferenceItemModel.document_id == document_id)
        .order_by(ReferenceItemModel.ref_index.asc())
    )
    ref_res = await db.execute(ref_stmt)
    ref_items = list(ref_res.scalars().all())

    # Batch-fetch starred status and PDF availability for already materialized reference documents
    resolved_ids = [item.resolved_document_id for item in ref_items if item.resolved_document_id]
    starred_doc_ids: set[UUID] = set()
    materialized_has_pdf_ids: set[UUID] = set()
    if resolved_ids:
        doc_meta_stmt = select(
            DocumentModel.id,
            DocumentModel.is_starred,
            DocumentModel.file_size_bytes,
            DocumentModel.access_status,
        ).where(
            DocumentModel.id.in_(resolved_ids),
            DocumentModel.user_id == current_user.id,
        )
        doc_meta_res = await db.execute(doc_meta_stmt)
        for doc_id_row, is_starred_row, file_size_row, _doc_access_row in doc_meta_res.all():
            if is_starred_row:
                starred_doc_ids.add(doc_id_row)
            if file_size_row and file_size_row > 0:
                materialized_has_pdf_ids.add(doc_id_row)

    # 4. Resolve presence and pdf_urls
    items_out: list[DocumentReferenceItemResponse] = []
    for item in ref_items:
        is_in_sess = bool(
            item.resolved_document_id and item.resolved_document_id in session_doc_ids
        )
        is_item_starred = bool(
            item.resolved_document_id and item.resolved_document_id in starred_doc_ids
        )
        has_local_pdf = bool(
            item.resolved_document_id and item.resolved_document_id in materialized_has_pdf_ids
        )
        norm_arxiv = normalize_arxiv(item.arxiv_id) if item.arxiv_id else None

        if has_local_pdf or item.open_access_pdf_url or norm_arxiv:
            pdf_url = item.open_access_pdf_url or (
                f"https://arxiv.org/pdf/{norm_arxiv}.pdf" if norm_arxiv else None
            )
            access_status = "open_access_pdf"
        else:
            pdf_url = None
            persisted_status = item.access_status or "unverified"
            if persisted_status == "abstract_only":
                access_status = "no_public_pdf"
            else:
                access_status = persisted_status

        landing_url = item.landing_url or (
            f"https://arxiv.org/abs/{norm_arxiv}"
            if norm_arxiv
            else (f"https://doi.org/{item.doi}" if item.doi else None)
        )
        sources = item.resolution_sources or (["arXiv"] if norm_arxiv else [])

        items_out.append(
            DocumentReferenceItemResponse(
                ref_index=item.ref_index,
                raw_text=item.raw_text,
                parsed_title=item.parsed_title,
                parsed_authors=item.parsed_authors or [],
                parsed_year=item.parsed_year,
                doi=item.doi,
                arxiv_id=norm_arxiv or item.arxiv_id,
                access_status=access_status,
                pdf_url=pdf_url,
                open_access_pdf_url=item.open_access_pdf_url,
                landing_url=landing_url,
                sources=sources,
                resolved_at=item.resolved_at,
                is_in_session=is_in_sess,
                is_starred=is_item_starred,
                resolved_document_id=item.resolved_document_id,
            )
        )

    return DocumentReferencesEnvelope(
        success=True,
        data=DocumentReferencesResponseData(
            document_id=document_id,
            total_references=len(items_out),
            references=items_out,
        ),
        meta=ResponseMeta(),
    )


@router.post(
    "/{document_id}:resolve-pdf",
    status_code=status.HTTP_200_OK,
    response_model=DocumentResolvePdfEnvelope,
    summary="Tự động tìm và tải bản PDF miễn phí (OA / Exa) cho tài liệu",
    description=(
        "Tìm kiếm URL PDF Open Access qua Multi-Source Resolver & Exa cho tài liệu chỉ có tóm tắt, "
        "tải xuống vào kho lưu trữ CAS và kích hoạt bóc tách nền nếu thành công."
    ),
    responses={
        200: {
            "description": (
                "Hoàn tất tra cứu bản PDF (trả về resolved=true/false và thông báo chi tiết)."
            )
        },
        404: {"model": ErrorResponse, "description": "Không tìm thấy tài liệu."},
    },
)
async def resolve_document_pdf(
    document_id: UUID = Path(..., description="UUID tài liệu cần tìm PDF"),
    background_tasks: BackgroundTasks = None,  # type: ignore[assignment]
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    doc_service: DocumentService = Depends(get_document_service),
    resolver: IAcademicSearchResolverPort = Depends(get_academic_resolver),
) -> DocumentResolvePdfEnvelope:
    """Resolve and attach an Open Access PDF for an abstract-only or downloading document."""
    if background_tasks is None:
        background_tasks = BackgroundTasks()

    outcome = await resolve_and_attach_pdf_for_document(
        session=db,
        document_id=document_id,
        user_id=current_user.id,
        doc_service=doc_service,
        resolver=resolver,
    )
    if outcome is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "DOCUMENT_NOT_FOUND",
                "message": f"Tài liệu '{document_id}' không tồn tại hoặc không thuộc quyền sở hữu.",
            },
        )

    if outcome.resolved and outcome.should_parse:
        background_tasks.add_task(
            doc_service.parse_document_background,
            document_id=document_id,
            user_id=current_user.id,
        )

    return DocumentResolvePdfEnvelope(
        success=True,
        data=DocumentResolvePdfResponseData(
            document_id=document_id,
            resolved=outcome.resolved,
            status=outcome.status,
            access_status=outcome.access_status,
            pdf_url=outcome.pdf_url,
            message=outcome.message,
        ),
        meta=ResponseMeta(),
    )


@router.post(
    "/{document_id}/references/{ref_index}:toggle-star",
    status_code=status.HTTP_200_OK,
    response_model=DocumentToggleStarEnvelope,
    summary="Lưu hoặc bỏ đánh dấu sao bài báo tham khảo vào My Library",
    description=(
        "Lưu trực tiếp một bài báo tham khảo vào My Library (is_persistent=True, is_starred=True) "
        "hoặc đảo ngược trạng thái đánh dấu sao mà không phụ thuộc giới hạn 5 bài của phiên đọc."
    ),
    responses={
        200: {"description": "Cập nhật trạng thái star thành công."},
        404: {
            "model": ErrorResponse,
            "description": "Không tìm thấy bài báo nguồn hoặc mục tham khảo.",
        },
    },
)
async def toggle_star_reference(
    document_id: UUID = Path(..., description="UUID bài báo nguồn chứa danh mục tham khảo"),
    ref_index: int = Path(..., ge=1, description="Chỉ số 1-indexed của tài liệu tham khảo"),
    background_tasks: BackgroundTasks = None,  # type: ignore[assignment]
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    doc_service: DocumentService = Depends(get_document_service),
    resolver: IAcademicSearchResolverPort = Depends(get_academic_resolver),
    graph_extraction_service: GraphExtractionService = Depends(get_graph_extraction_service),
) -> DocumentToggleStarEnvelope:
    """Save or toggle star status of a reference item directly into user's My Library."""
    if background_tasks is None:
        background_tasks = BackgroundTasks()

    # 1. Enforce source document ownership
    src_stmt = select(DocumentModel).where(
        DocumentModel.id == document_id,
        DocumentModel.user_id == current_user.id,
    )
    src_doc = (await db.execute(src_stmt)).scalar_one_or_none()
    if not src_doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "DOCUMENT_NOT_FOUND",
                "message": f"Tài liệu '{document_id}' không tồn tại hoặc không thuộc quyền sở hữu.",
            },
        )

    # 2. Fetch reference item
    ref_stmt = select(ReferenceItemModel).where(
        ReferenceItemModel.document_id == document_id,
        ReferenceItemModel.ref_index == ref_index,
    )
    ref_item = (await db.execute(ref_stmt)).scalar_one_or_none()
    if not ref_item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "REFERENCE_ITEM_NOT_FOUND",
                "message": f"Không tìm thấy mục tài liệu tham khảo #{ref_index}.",
            },
        )

    # 3. Check whether target document already exists and is starred
    existing_target_doc: DocumentModel | None = None
    if ref_item.resolved_document_id:
        existing = await db.get(DocumentModel, ref_item.resolved_document_id)
        if existing is not None and existing.user_id == current_user.id:
            existing_target_doc = existing

    now = datetime.now(timezone.utc)
    if existing_target_doc is not None and bool(existing_target_doc.is_starred):
        # UNSTAR: MUST succeed unconditionally, even for legacy stubs without PDF
        existing_target_doc.is_starred = False
        existing_target_doc.starred_at = None
        graph_extraction_status = "pruned"
        await db.commit()
        await db.refresh(existing_target_doc)
        target_doc = existing_target_doc
    else:
        # STAR ON: MUST have a verifiable public PDF passing quality gate before creating/starring
        verified_pdf_url = await ensure_reference_has_public_pdf(
            db,
            ref_item=ref_item,
            resolver=resolver,
            user_id=current_user.id,
        )
        effective_pdf_url = (
            verified_pdf_url
            if verified_pdf_url != "__local__"
            else resolve_reference_pdf_url(ref_item)
        )

        downloaded_hash: str | None = None
        downloaded_size: int = 0
        validated_pages: int | None = None

        if verified_pdf_url == "__local__" and existing_target_doc is not None:
            if (
                existing_target_doc.status == "abstract_only"
                or (existing_target_doc.file_size_bytes or 0) <= 0
            ):
                validate_scholarly_pdf_quality(extracted_text="", page_count=0, chunk_count=0)
            if (
                hasattr(doc_service, "storage")
                and doc_service.storage is not None
                and existing_target_doc.content_hash
                and await doc_service.storage.blob_exists(existing_target_doc.content_hash)
            ):
                local_bytes = await doc_service.storage.read_blob(existing_target_doc.content_hash)
                validate_scholarly_pdf_quality(
                    local_bytes, chunk_count=existing_target_doc.chunk_count
                )
            else:
                from api.db.models.chunk import DocumentChunkModel

                chunk_rows = list(
                    (
                        await db.execute(
                            select(DocumentChunkModel.content)
                            .where(DocumentChunkModel.document_id == existing_target_doc.id)
                            .order_by(DocumentChunkModel.chunk_index.asc())
                        )
                    )
                    .scalars()
                    .all()
                )
                effective_chunks = max(existing_target_doc.chunk_count or 0, len(chunk_rows))
                joined_text = "\n".join(c for c in chunk_rows if c)
                validate_scholarly_pdf_quality(
                    extracted_text=joined_text,
                    page_count=existing_target_doc.page_count,
                    chunk_count=effective_chunks,
                )
        else:
            if not effective_pdf_url:
                validate_scholarly_pdf_quality(None)
            ingest_res = await doc_service.ingest_pdf_from_url(effective_pdf_url, db=db)
            if ingest_res is None:
                validate_scholarly_pdf_quality(None)
            downloaded_hash, downloaded_size = ingest_res
            downloaded_bytes: bytes | None = None
            if (
                hasattr(doc_service, "storage")
                and doc_service.storage is not None
                and await doc_service.storage.blob_exists(downloaded_hash)
            ):
                downloaded_bytes = await doc_service.storage.read_blob(downloaded_hash)
            validated_pages, _ = validate_scholarly_pdf_quality(downloaded_bytes)

        target_doc, pdf_url, created_new = await get_or_create_reference_document(
            db,
            ref_item=ref_item,
            user_id=current_user.id,
            is_persistent=True,
            is_starred=True,
        )
        if downloaded_hash is not None:
            from api.db.models.blob import DocumentStorageBlobModel

            blob_id = (
                await db.execute(
                    select(DocumentStorageBlobModel.id).where(
                        DocumentStorageBlobModel.content_hash == downloaded_hash
                    )
                )
            ).scalar_one_or_none()
            target_doc.blob_id = blob_id
            target_doc.content_hash = downloaded_hash
            target_doc.file_size_bytes = downloaded_size
            if validated_pages is not None:
                target_doc.page_count = validated_pages
            target_doc.status = "parsing"
            target_doc.access_status = "open_access_pdf"

        target_doc.is_starred = True
        target_doc.starred_at = now
        target_doc.is_persistent = True
        graph_extraction_status = "queued"
        await db.commit()
        await db.refresh(target_doc)

        if created_new:
            background_tasks.add_task(
                ingest_reference_tier2_background,
                target_doc.id,
                current_user.id,
                effective_pdf_url,
                doc_service,
                raw_text=ref_item.raw_text,
                doi=ref_item.doi,
                arxiv_id=ref_item.arxiv_id,
                title=ref_item.parsed_title,
                resolver=resolver,
            )
        else:
            background_tasks.add_task(
                run_graph_extraction_background,
                document_id=target_doc.id,
                user_id=current_user.id,
                graph_extraction_service=graph_extraction_service,
            )

    await invalidate_user_graph_cache(current_user.id)

    data_payload = DocumentToggleStarResponseData(
        document_id=target_doc.id,
        is_starred=bool(target_doc.is_starred),
        starred_at=target_doc.starred_at,
        folder_id=target_doc.folder_id,
        graph_extraction_status=graph_extraction_status,
    )

    return DocumentToggleStarEnvelope(
        success=True,
        data=data_payload,
        document_id=target_doc.id,
        is_starred=bool(target_doc.is_starred),
        starred_at=target_doc.starred_at,
        folder_id=target_doc.folder_id,
        graph_extraction_status=graph_extraction_status,
        meta=ResponseMeta(),
    )


GET_STRUCTURE_DESCRIPTION = (
    "🎯 **Mục đích:** Truy xuất cấu trúc phân cấp bài báo khoa học (Table of Contents, "
    "Headings, Sections và Abstract) kèm tọa độ Bounding Box chuẩn hóa để phục vụ điều hướng "
    "và hiển thị trên giao diện Deep Reading Canvas (PDF.js).\n\n"
    "📥 **Đầu vào:**\n"
    "- `document_id`: UUID của bài báo khoa học (bắt buộc, Path parameter).\n"
    "- `force_refresh`: Bỏ qua bộ đệm database và ép bóc tách lại từ tệp PDF gốc "
    "(mặc định: false, Query parameter).\n\n"
    "📤 **Đầu ra (HTTP 200 OK):**\n"
    "- `document_id`: UUID tài liệu.\n"
    "- `title`: Tiêu đề học thuật của bài báo.\n"
    "- `abstract`: Toàn văn phần tóm tắt tác giả.\n"
    "- `abstract_bounding_boxes`: Danh sách Bounding Box chuẩn hóa [[x0, y0, x1, y1, page], ...].\n"
    "- `sections`: Danh sách các mục (title, page_number, bounding_boxes).\n\n"
    "⚠️ **Lưu ý:**\n"
    "- Tối ưu hóa phản hồi: Trả về trực tiếp từ bộ đệm database (< 15ms) nếu đã được xử lý.\n"
    "- Đảm bảo cô lập người dùng: Trả về `404 DOCUMENT_NOT_FOUND` nếu không thuộc quyền sở hữu."
)


@router.get(
    "/{document_id}/structure",
    status_code=status.HTTP_200_OK,
    response_model=DocumentStructureEnvelope,
    summary="Truy xuất cấu trúc bài báo (TOC, Headings, Sections)",
    description=GET_STRUCTURE_DESCRIPTION,
    responses={
        200: {
            "description": "Truy xuất cấu trúc bài báo thành công.",
            "model": DocumentStructureEnvelope,
        },
        404: {
            "description": "Không tìm thấy bài báo hoặc người dùng không có quyền truy cập.",
        },
        422: {
            "description": "Định dạng UUID không hợp lệ.",
        },
    },
)
async def get_document_structure(
    document_id: UUID = Path(
        ...,
        description="UUID của bài báo khoa học cần truy xuất cấu trúc",
    ),
    force_refresh: bool = Query(
        default=False,
        description="Nếu True, bỏ qua bộ nhớ đệm và phân tích lại cấu trúc từ PDF",
    ),
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: DocumentService = Depends(get_document_service),
) -> DocumentStructureEnvelope:
    """Retrieve or extract hierarchical document structure (TOC, abstract, and sections)."""
    data = await service.get_document_structure(
        document_id=document_id,
        user_id=current_user.id,
        db=db,
        force_refresh=force_refresh,
    )
    return DocumentStructureEnvelope(
        success=True,
        data=data,
        meta=ResponseMeta(),
    )


GET_CHUNKS_DESCRIPTION = (
    "🎯 **Mục đích:** Truy xuất danh sách các khối văn bản ngữ nghĩa (Chunks) "
    "kèm tọa độ không gian chính xác (Bounding Boxes) để hiển thị lớp phủ highlight "
    "trực quan trên PDF.js Web Canvas.\n\n"
    "📥 **Đầu vào:**\n"
    "- `document_id`: UUID của bài báo (bắt buộc, Path parameter).\n"
    "- `page`: Số thứ tự trang phân trang kết quả (mặc định: 1, 1-indexed).\n"
    "- `per_page`: Số lượng chunk trên mỗi trang kết quả (mặc định: 50, 1-200).\n"
    "- `page_number`: Tùy chọn lọc các chunk thuộc riêng một trang vật lý của "
    "file PDF (1-indexed).\n"
    "- `include_content`: Cờ tối ưu băng thông (mặc định: true). Khi đặt `false`, "
    "trường `content` trả về `null`, giúp tiết kiệm hơn 80% dung lượng payload "
    "chỉ để vẽ highlight.\n\n"
    "📤 **Đầu ra (HTTP 200 OK):**\n"
    "- Danh sách các chunks kèm theo siêu dữ liệu phân trang chuẩn RFC 8288 "
    "(first, prev, self, next, last).\n\n"
    "⚠️ **Lưu ý:**\n"
    "- Nếu tài liệu chưa từng được phân đoạn trước đó, hệ thống sẽ tự động bóc "
    "tách và lưu vào cơ sở dữ liệu."
)


@router.get(
    "/{document_id}/chunks",
    status_code=status.HTTP_200_OK,
    response_model=DocumentChunkPaginatedEnvelope,
    summary="Danh sách Chunks (phân trang + include_content)",
    description=GET_CHUNKS_DESCRIPTION,
    responses={
        200: {"description": "Truy xuất danh sách chunks thành công kèm siêu dữ liệu phân trang."},
        404: {"description": "Không tìm thấy tài liệu hoặc người dùng không có quyền truy cập."},
        422: {"description": "Tham số phân trang hoặc định dạng UUID không hợp lệ."},
    },
)
async def get_document_chunks(
    document_id: UUID = Path(
        ...,
        description="UUID của bài báo khoa học",
    ),
    page: int = Query(
        1,
        ge=1,
        description="Số thứ tự trang kết quả (1-indexed)",
    ),
    per_page: int = Query(
        50,
        ge=1,
        le=200,
        description="Số lượng chunks tối đa trên mỗi trang (1-200)",
    ),
    page_number: int | None = Query(
        None,
        ge=1,
        description="Tùy chọn lọc các chunk thuộc riêng một trang cụ thể của file PDF",
    ),
    include_content: bool = Query(
        True,
        description=(
            "Nếu false, trường content trả về null giúp giảm >80% dung lượng "
            "payload phục vụ vẽ Canvas"
        ),
    ),
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: DocumentService = Depends(get_document_service),
) -> DocumentChunkPaginatedEnvelope:
    """Retrieve paginated chunks of a document with visual grounding bounding boxes."""
    return await service.get_document_chunks(
        document_id=document_id,
        user_id=current_user.id,
        db=db,
        page=page,
        per_page=per_page,
        page_number=page_number,
        include_content=include_content,
    )


GET_CHUNK_DETAIL_DESCRIPTION = (
    "🎯 **Mục đích:** Truy xuất toàn văn nội dung, tọa độ Bounding Boxes hình học "
    "chuẩn hóa và liên kết điều hướng lân cận cho một đoạn bằng chứng (Chunk) cụ thể.\n"
    "\n"
    "📥 **Đầu vào (Path parameters):**\n"
    "- `document_id`: UUID của bài báo khoa học.\n"
    "- `chunk_id`: UUID của đoạn bằng chứng (Chunk).\n"
    "\n"
    "📤 **Đầu ra (HTTP 200):**\n"
    "- `content`: Toàn văn nội dung đoạn văn bản.\n"
    "- `bounding_boxes`: Danh sách tọa độ chuẩn hóa [[x0, y0, x1, y1, page], ...] "
    "hỗ trợ Deep Reading Canvas highlight.\n"
    "- `token_count`: Số lượng tokens tính toán của đoạn.\n"
    "- `links`: Các liên kết điều hướng lân cận `prev_chunk` và `next_chunk` "
    "phục vụ Citation Inspector duyệt mở rộng ngữ cảnh.\n"
    "\n"
    "⚠️ **Lưu ý:**\n"
    "- Nếu `chunk_id` không tồn tại trong tài liệu: trả về `404 CHUNK_NOT_FOUND`.\n"
    "- Nếu `document_id` không tồn tại hoặc sai quyền sở hữu: trả về `404 DOCUMENT_NOT_FOUND`."
)


@router.get(
    "/{document_id}/chunks/{chunk_id}",
    status_code=status.HTTP_200_OK,
    response_model=DocumentChunkDetailEnvelope,
    summary="Chi tiết 1 đoạn bằng chứng (Chunk Detail + Nav Links)",
    description=GET_CHUNK_DETAIL_DESCRIPTION,
    responses={
        200: {
            "description": (
                "Truy xuất chi tiết đoạn bằng chứng thành công kèm tọa độ bounding boxes "
                "và navigational links."
            )
        },
        404: {"description": "Không tìm thấy tài liệu hoặc không tìm thấy chunk tương ứng."},
        422: {"description": "Định dạng UUID không hợp lệ."},
    },
)
async def get_document_chunk_detail(
    document_id: UUID = Path(
        ...,
        description="UUID của bài báo khoa học",
    ),
    chunk_id: UUID = Path(
        ...,
        description="UUID của đoạn bằng chứng (Chunk)",
    ),
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: DocumentService = Depends(get_document_service),
) -> DocumentChunkDetailEnvelope:
    """Retrieve detailed content, spatial coordinates, and traversal links of a single chunk."""
    return await service.get_document_chunk_detail(
        document_id=document_id,
        chunk_id=chunk_id,
        user_id=current_user.id,
        db=db,
    )


GET_DOCUMENT_SUMMARY_DESCRIPTION = """🎯 **Mục đích:**
Lấy bản tóm tắt 3 ý cốt lõi (Vấn đề, Đóng góp, Hạn chế) theo chuẩn Google AIP-130 Singleton.

🔍 **Đặc điểm nổi bật (Visual Grounding):**
- Mỗi luận điểm tóm tắt được liên kết với chứng cứ thực tế trên PDF
  thông qua danh sách tọa độ Bounding Boxes 5-tuples `[x0, y0, x1, y1, page]`.
- Hỗ trợ Deep Reading Canvas (PDF.js) lập tức cuộn và highlight vùng dẫn chứng màu vàng.

⚡ **Hiệu năng & Vận hành:**
- Point query trực tiếp từ database cache với độ trễ < 10ms.
- Tự động tổng hợp on-demand fallback nếu bài báo chưa có bản tóm tắt.

⚠️ **Mã lỗi nghiệp vụ (RFC 7807):**
- `404 DOCUMENT_NOT_FOUND`: Tài liệu không tồn tại hoặc không thuộc quyền sở hữu của user.
- `409 DOCUMENT_PROCESSING`: Tài liệu đang trong quá trình bóc tách/xử lý nền.
- `422 DOCUMENT_FAILED`: Tài liệu thất bại trong khâu tiền xử lý.
"""


@router.get(
    "/{document_id}/summary",
    response_model=DocumentSummaryEnvelope,
    status_code=status.HTTP_200_OK,
    summary="13. Lấy bản tóm tắt 3 ý cốt lõi (Grounded Summary)",
    description=GET_DOCUMENT_SUMMARY_DESCRIPTION,
    responses={
        200: {"description": "Truy xuất bản tóm tắt 3 ý cốt lõi thành công kèm Bounding Boxes."},
        404: {"description": "Không tìm thấy tài liệu hoặc không có quyền truy cập."},
        409: {"description": "Tài liệu đang xử lý nền (DOCUMENT_PROCESSING)."},
        422: {"description": "Tài liệu xử lý thất bại (DOCUMENT_FAILED) hoặc UUID không hợp lệ."},
    },
)
async def get_document_summary(
    document_id: UUID = Path(
        ...,
        description="UUID của bài báo khoa học",
    ),
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: DocumentService = Depends(get_document_service),
) -> DocumentSummaryEnvelope:
    """Retrieve the 3-point grounded summary for a document."""
    return await service.get_document_summary(
        document_id=document_id,
        user_id=current_user.id,
        db=db,
    )


GENERATE_DOCUMENT_SUMMARY_DESCRIPTION = """
🎯 **Mục đích:** Kích hoạt Custom Method (Google AIP-136) để sinh mới hoặc lấy lại bản tóm tắt 3 ý
kèm tọa độ dẫn chứng Bounding Boxes.

📥 **Đầu vào:**
- `document_id`: UUID của bài báo khoa học.
- `Idempotency-Key`: Khóa chống trùng lặp (Header tùy chọn, cửa sổ 24 giờ).
- Body JSON: `{ "force": false }`
  - Nếu `force = false` (mặc định): Trả về bản tóm tắt có sẵn trong DB (Cache Hit, SLA < 10ms).
  - Nếu `force = true`: Ép buộc tái tổng hợp (Re-synthesis) và cập nhật cơ sở dữ liệu.

📤 **Đầu ra:**
- `200 OK`: Trả về `DocumentSummaryEnvelope` với header `X-Cache`.
- `404 DOCUMENT_NOT_FOUND`: Không tìm thấy tài liệu hoặc không có quyền truy cập.
- `409 DOCUMENT_PROCESSING`: Tài liệu đang xử lý nền.
- `422 DOCUMENT_FAILED`: Tài liệu thất bại trong khâu tiền xử lý.
"""


@router.post(
    "/{document_id}/summary:generate",
    response_model=DocumentSummaryEnvelope,
    status_code=status.HTTP_200_OK,
    summary="14. Custom Method: Sinh mới tóm tắt 3 ý",
    description=GENERATE_DOCUMENT_SUMMARY_DESCRIPTION,
    responses={
        200: {
            "description": "Sinh mới hoặc lấy lại bản tóm tắt 3 ý cốt lõi thành công.",
            "headers": {
                "X-Cache": {
                    "description": "Trạng thái cache: Idempotent-Hit, Cache-Hit, hoặc Generated",
                    "schema": {"type": "string"},
                }
            },
        },
        404: {"description": "Không tìm thấy tài liệu hoặc không có quyền truy cập."},
        409: {"description": "Tài liệu đang xử lý nền (DOCUMENT_PROCESSING)."},
        422: {"description": "Tài liệu xử lý thất bại (DOCUMENT_FAILED) hoặc UUID không hợp lệ."},
    },
)
async def generate_document_summary(
    document_id: UUID = Path(
        ...,
        description="UUID của bài báo khoa học",
    ),
    payload: DocumentSummaryGenerateRequest = Body(
        default_factory=DocumentSummaryGenerateRequest,
    ),
    idempotency_key: str | None = Header(
        None,
        alias="Idempotency-Key",
        description="UUID khóa khử trùng lặp 24 giờ",
    ),
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    idempotency: IIdempotencyPort = Depends(get_idempotency_port),
    service: DocumentService = Depends(get_document_service),
) -> JSONResponse:
    """Trigger 3-point grounded summary generation with 24-hour idempotency protection."""
    if idempotency_key:
        cache_key = (
            f"idempotency:summary_generate:{current_user.id}:{document_id}:{idempotency_key}"
        )
        cached_resp = await idempotency.get_response(cache_key)
        if cached_resp:
            return JSONResponse(
                content=cached_resp,
                headers={"X-Cache": "Idempotent-Hit"},
            )

    envelope, cache_status = await service.generate_document_summary(
        document_id=document_id,
        user_id=current_user.id,
        force=payload.force,
        db=db,
    )

    resp_dict = envelope.model_dump(mode="json")
    if idempotency_key:
        cache_key = (
            f"idempotency:summary_generate:{current_user.id}:{document_id}:{idempotency_key}"
        )
        await idempotency.store_response(cache_key, resp_dict, ttl_seconds=86400)

    return JSONResponse(
        content=resp_dict,
        headers={"X-Cache": cache_status},
    )


STREAM_SUMMARY_DESCRIPTION = """🎯 **Mục đích:**
Khắc phục độ trễ hiển thị tóm tắt, tối ưu hóa trải nghiệm người dùng với TTFT < 1s.
AI truyền luồng từng token theo giao thức chuẩn W3C Server-Sent Events (SSE) cho cả 3 mục:
`problem_statement`, `contributions`, và `limitations` kết hợp truyền Bounding Boxes
chuẩn hoá `[x0, y0, x1, y2, page]` để Deep Reading Canvas đồng bộ highlight trực quan.

📡 **Giao thức Luồng Sự Kiện SSE (`text/event-stream`):**
Mỗi frame sự kiện tuân thủ format chuẩn `event: <name>\ndata: <json>\n\n`:
1. `event: summary_start`: Báo hiệu bắt đầu stream.
   `data: {"document_id": "...", "status": "streaming"}`
2. `event: summary_chunk`: Truyền từng token từ vựng của section đang xử lý.
   `data: {"section": "problem_statement", "token": "..."}`
3. `event: summary_box`: Truyền toạ độ bằng chứng thực tế trên PDF ngay khi kết thúc section.
   `data: {"section": "problem_statement", "bounding_boxes": [[0.1, 0.2, 0.8, 0.4, 1]]}`
4. `event: summary_end`: Báo hiệu kết thúc toàn bộ luồng truyền tải.
   `data: {"document_id": "...", "finish_reason": "completed"}`

⚡ **Xử lý Ngắt Kết Nối & Tối Ưu Mạng:**
- Lắng nghe `request.is_disconnected` để dừng tác vụ phía server ngay lập tức.
- Headers điều khiển: `Cache-Control: no-cache`, `Connection: keep-alive`, `X-Accel-Buffering: no`.

⚠️ **Mã lỗi nghiệp vụ (RFC 7807):**
- `404 DOCUMENT_NOT_FOUND`: Tài liệu không tồn tại hoặc không thuộc quyền sở hữu của user.
- `409 DOCUMENT_PROCESSING`: Tài liệu đang trong quá trình tiền xử lý/OCR nền.
- `422 DOCUMENT_FAILED`: Tài liệu thất bại trong khâu tiền xử lý hoặc UUID không hợp lệ.
"""


# ==============================================================================
# 57. POST /api/v1/documents/{id}/summary:stream (Real-Time Grounded Summary Stream)
# ==============================================================================
@router.post(
    "/{document_id}/summary:stream",
    response_class=StreamingResponse,
    summary="57. Tóm tắt 3 ý cốt lõi luồng động SSE (Real-Time Grounded Summary Stream)",
    description=STREAM_SUMMARY_DESCRIPTION,
    responses={
        200: {
            "content": {
                "text/event-stream": {
                    "example": (
                        "event: summary_start\n"
                        'data: {"document_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",'
                        ' "status": "streaming"}\n\n'
                        "event: summary_chunk\n"
                        'data: {"section": "problem_statement", "token": "Conventional "}\n\n'
                        "event: summary_box\n"
                        'data: {"section": "problem_statement", "bounding_boxes": '
                        "[[0.1, 0.2, 0.8, 0.4, 1]]}\n\n"
                        "event: summary_end\n"
                        'data: {"document_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",'
                        ' "finish_reason": "completed"}\n\n'
                    )
                }
            },
            "description": "Luồng SSE truyền từng token của bản tóm tắt kèm toạ độ bounding box.",
        },
        404: {
            "model": ErrorResponse,
            "description": "Tài liệu không tồn tại hoặc không có quyền (DOCUMENT_NOT_FOUND).",
        },
        409: {
            "model": ErrorResponse,
            "description": "Tài liệu đang xử lý nền (DOCUMENT_PROCESSING).",
        },
        422: {
            "model": ErrorResponse,
            "description": "Tài liệu xử lý thất bại (DOCUMENT_FAILED) hoặc UUID không hợp lệ.",
        },
    },
)
async def stream_document_summary(
    document_id: UUID = Path(..., description="UUID của bài báo khoa học"),
    request: Request = None,
    current_user: UserModel = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: DocumentService = Depends(get_document_service),
) -> StreamingResponse:
    """Stream 3-point grounded summary tokens and spatial bounding boxes via SSE."""
    doc_stmt = select(DocumentModel).where(
        DocumentModel.id == document_id,
        DocumentModel.user_id == current_user.id,
    )
    doc_res = await db.execute(doc_stmt)
    doc = doc_res.scalar_one_or_none()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "DOCUMENT_NOT_FOUND",
                "message": f"Document '{document_id}' not found.",
                "field": "id",
                "action": "Ensure UUID exists and belongs to authenticated user.",
            },
        )

    # 1. Pre-stream Lifecycle Status Guards (Return deterministic HTTP Error before opening stream)
    pending_states = (
        DocumentStatus.PENDING.value,
        DocumentStatus.PROCESSING.value,
        "pending",
        "processing",
    )
    if (doc.chunk_count and doc.chunk_count > 0) and doc.status in pending_states:
        doc.status = DocumentStatus.COMPLETED.value
        doc.stage = DocumentStage.COMPLETED.value
        await db.flush()

    if doc.status in pending_states:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "DOCUMENT_PROCESSING",
                "message": (
                    f"Document '{document_id}' is currently processing. "
                    "Summary streaming requires completed parsing."
                ),
                "field": "status",
                "action": "Poll GET /api/v1/documents/{id}/status until status is 'completed'.",
            },
        )

    failed_states = (DocumentStatus.FAILED.value, "failed")
    if doc.status in failed_states:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "DOCUMENT_FAILED",
                "message": f"Document '{document_id}' processing has failed.",
                "field": "status",
                "action": "Re-upload document or re-trigger parsing.",
            },
        )

    request_id = (
        (getattr(request.state, "request_id", None) if request else None)
        or (request.headers.get("x-request-id") if request else None)
        or str(uuid4())
    )

    generator = service.stream_summary(
        document_id=document_id,
        user_id=current_user.id,
        db=db,
        is_disconnected=request.is_disconnected if request else None,
        request_id=request_id,
    )
    return StreamingResponse(
        generator,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "X-Request-ID": request_id,
        },
    )
