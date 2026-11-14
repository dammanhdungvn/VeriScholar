import { useEffect, useState, useMemo, useRef } from "react";
import {
  X,
  ExternalLink,
  BookMarked,
  RefreshCw,
  AlertTriangle,
  Plus,
  Search,
  Trash2,
  ChevronLeft,
  ChevronRight,
  FileText,
  Star,
  CheckCircle2,
  ArrowUpRight,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { AccessStatusBadge } from "@/components/ui/AccessStatusBadge";
import type { ResolvedReferenceCard, SessionIngestResponse } from "../types/reference";
import type { DocumentReferenceItem } from "@/types/document";
import { documentsApi } from "@/features/documents/api/documentsApi";
import { sessionsApi } from "@/features/sessions/api/sessionsApi";
import { useReaderStore } from "../stores/useReaderStore";

function mapApiReferenceItems(refs: DocumentReferenceItem[]): ResolvedReferenceCard[] {
  return refs.map((r) => ({
    ref_index: r.ref_index,
    raw_text: r.raw_text,
    title: r.parsed_title || r.raw_text,
    parsed_title: r.parsed_title,
    authors: r.parsed_authors || [],
    parsed_authors: r.parsed_authors,
    year: r.parsed_year,
    parsed_year: r.parsed_year,
    doi: r.doi,
    arxiv_id: r.arxiv_id,
    access_status: r.access_status,
    open_access_pdf_url: r.pdf_url,
    pdf_url: r.pdf_url,
    landing_url:
      r.landing_url ||
      (r.arxiv_id
        ? `https://arxiv.org/abs/${r.arxiv_id}`
        : r.doi
        ? `https://doi.org/${r.doi}`
        : null),
    is_in_session: r.is_in_session,
    is_ingested: r.is_in_session,
    is_starred: Boolean(r.is_starred),
    resolved_document_id: r.resolved_document_id,
    sources: r.arxiv_id ? ["arXiv"] : r.doi ? ["Crossref"] : ["Scholar"],
  }));
}

export interface SmartReferenceDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  documentId: string;
  sessionId?: string | null;
  currentDocCount?: number;
  openDocumentIds?: string[];
  references?: ResolvedReferenceCard[];
  isLoading?: boolean;
  onReextract?: () => Promise<void>;
  onIngestSuccess?: (response: SessionIngestResponse) => void;
}

export function SmartReferenceDrawer({
  isOpen,
  onClose,
  documentId,
  sessionId,
  currentDocCount: propCurrentDocCount,
  openDocumentIds: propOpenDocumentIds,
  references: propReferences,
  isLoading: propIsLoading = false,
  onReextract,
  onIngestSuccess,
}: SmartReferenceDrawerProps) {
  // Store fallback for document count and open tabs
  const storeOpenDocIds = useReaderStore((s) => s.openDocumentIds);
  const addOpenDocument = useReaderStore((s) => s.addOpenDocument);
  const removeOpenDocument = useReaderStore((s) => s.removeOpenDocument);
  const setActiveDocumentId = useReaderStore((s) => s.setActiveDocumentId);

  const effectiveOpenIds = propOpenDocumentIds ?? storeOpenDocIds;
  const currentDocCount = propCurrentDocCount ?? (effectiveOpenIds.length || 1);
  const isCapacityExceeded = currentDocCount >= 5;
  const remainingCapacity = Math.max(0, 5 - currentDocCount);

  // Local state
  const [fetchedReferences, setFetchedReferences] = useState<ResolvedReferenceCard[]>([]);
  const [sessionReferenceState, setSessionReferenceState] = useState<
    Map<number, { is_in_session: boolean; resolved_document_id?: string | null }>
  >(new Map());
  const [starredOverrides, setStarredOverrides] = useState<Map<number, boolean>>(new Map());
  const [ingestingIndices, setIngestingIndices] = useState<Set<number>>(new Set());
  const [removingIndices, setRemovingIndices] = useState<Set<number>>(new Set());
  const [starringIndices, setStarringIndices] = useState<Set<number>>(new Set());

  const [isFetching, setIsFetching] = useState(false);
  const [isReextracting, setIsReextracting] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [pageSize, setPageSize] = useState<number>(10);
  const [currentPage, setCurrentPage] = useState<number>(1);
  const [ingestError, setIngestError] = useState<string | null>(null);
  const [ingestFeedback, setIngestFeedback] = useState<{
    type: "success" | "warning";
    text: string;
  } | null>(null);

  // Reset pagination on search query or page size change
  useEffect(() => {
    setCurrentPage(1);
  }, [searchQuery, pageSize]);

  // Prefer enriched live backend records when available, falling back to propReferences
  const baseReferences =
    fetchedReferences.length > 0
      ? fetchedReferences
      : propReferences && propReferences.length > 0
      ? propReferences
      : [];

  const hasPropRefsRef = useRef(Boolean(propReferences && propReferences.length > 0));
  hasPropRefsRef.current = Boolean(propReferences && propReferences.length > 0);
  const lastDocumentIdRef = useRef<string>(documentId);

  // Hydrate live reference statuses (is_in_session, is_starred) when drawer opens
  useEffect(() => {
    if (lastDocumentIdRef.current !== documentId) {
      lastDocumentIdRef.current = documentId;
      setFetchedReferences([]);
      setSessionReferenceState(new Map());
      setStarredOverrides(new Map());
    }

    if (!isOpen || !documentId) {
      setIsFetching(false);
      return;
    }

    let isMounted = true;
    if (!hasPropRefsRef.current) {
      setIsFetching(true);
    }
    setIngestError(null);

    const refsPromise = documentsApi.getReferences?.(documentId, sessionId);
    if (!refsPromise || typeof refsPromise.then !== "function") {
      setIsFetching(false);
      return () => {
        isMounted = false;
      };
    }

    refsPromise
      .then((res) => {
        if (!isMounted) return;
        if (res && res.references) {
          setFetchedReferences(mapApiReferenceItems(res.references));
        } else if (!hasPropRefsRef.current) {
          setFetchedReferences([]);
        }
      })
      .catch(() => {
        if (hasPropRefsRef.current) return;
        const fallbackPromise = documentsApi.resolveReferences?.(documentId);
        if (!fallbackPromise || typeof fallbackPromise.then !== "function") {
          return;
        }
        return fallbackPromise.then((data) => {
          if (isMounted) {
            setFetchedReferences(data);
          }
        });
      })
      .catch((err) => {
        if (isMounted && !hasPropRefsRef.current) {
          setFetchedReferences([]);
          setIngestError(
            err instanceof Error ? err.message : "Không thể tải danh mục tham khảo"
          );
        }
      })
      .finally(() => {
        if (isMounted) {
          setIsFetching(false);
        }
      });

    return () => {
      isMounted = false;
    };
  }, [isOpen, documentId, sessionId]);

  // Handle escape key
  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  // Filtered references
  const filteredReferences = useMemo(() => {
    if (!searchQuery.trim()) return baseReferences;
    const q = searchQuery.toLowerCase();
    return baseReferences.filter((r) => {
      const title = (r.parsed_title || r.title || r.raw_text || "").toLowerCase();
      const raw = (r.raw_text || "").toLowerCase();
      const authors = (r.parsed_authors || r.authors || []).join(" ").toLowerCase();
      const arxiv = (r.arxiv_id || "").toLowerCase();
      const doi = (r.doi || "").toLowerCase();
      return (
        title.includes(q) ||
        raw.includes(q) ||
        authors.includes(q) ||
        arxiv.includes(q) ||
        doi.includes(q)
      );
    });
  }, [baseReferences, searchQuery]);

  // Paginated references
  const totalItems = filteredReferences.length;
  const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));
  const safeCurrentPage = Math.min(currentPage, totalPages);
  const startIndex = (safeCurrentPage - 1) * pageSize;
  const endIndex = Math.min(startIndex + pageSize, totalItems);
  const paginatedReferences = filteredReferences.slice(startIndex, endIndex);

  if (!isOpen) return null;

  const handleReextractClick = async () => {
    if (isReextracting || isFetching) return;
    setIsReextracting(true);
    setIngestError(null);
    setIngestFeedback(null);
    try {
      if (onReextract) {
        await onReextract();
      } else {
        const fresh = await documentsApi.getReferences(documentId, sessionId);
        if (fresh && fresh.references) {
          setFetchedReferences(mapApiReferenceItems(fresh.references));
        }
      }
      setIngestFeedback({
        type: "success",
        text: "Đã cập nhật danh sách tài liệu tham khảo.",
      });
    } catch (err) {
      setIngestError(err instanceof Error ? err.message : "Bóc tách lại thất bại");
    } finally {
      setIsReextracting(false);
    }
  };

  const handleIngest = async (refIndex: number) => {
    if (isCapacityExceeded || ingestingIndices.has(refIndex)) return;

    setIngestingIndices((prev) => new Set(prev).add(refIndex));
    setIngestError(null);
    setIngestFeedback(null);

    try {
      let targetDocId: string;
      let targetTitle = `Tham khảo [${refIndex}]`;
      let accessStatusResult: string | undefined;
      let statusResult: string | undefined;

      if (sessionId) {
        const response = await sessionsApi.ingestReference(
          sessionId,
          documentId,
          refIndex
        );
        targetDocId = response.document_id;
        targetTitle = response.title || targetTitle;
        accessStatusResult = response.access_status;
        statusResult = response.status;
        onIngestSuccess?.(response);
      } else {
        targetDocId = `doc-ingested-${refIndex}`;
        const found = baseReferences.find((r) => r.ref_index === refIndex);
        if (found?.title || found?.parsed_title) {
          targetTitle = found.parsed_title || found.title || targetTitle;
        }
        accessStatusResult = found?.access_status;
        onIngestSuccess?.({
          session_id: "default-session",
          ingested_documents: [
            {
              id: targetDocId,
              title: targetTitle,
              filename: `reference_${refIndex}.pdf`,
            },
          ],
          total_documents_in_session: currentDocCount + 1,
          document_id: targetDocId,
          status: statusResult,
          access_status: accessStatusResult,
          ref_index: refIndex,
        });
      }

      setSessionReferenceState((prev) => {
        const next = new Map(prev);
        next.set(refIndex, { is_in_session: true, resolved_document_id: targetDocId });
        return next;
      });

      addOpenDocument(targetDocId, false);

      const isAbstractOnlyOutcome =
        accessStatusResult === "paywalled" ||
        accessStatusResult === "abstract_only" ||
        statusResult === "abstract_only";
      setIngestFeedback(
        isAbstractOnlyOutcome
          ? {
              type: "warning",
              text: `Đã thêm "${targetTitle}" vào phiên đọc (chỉ có tóm tắt - chưa có PDF miễn phí). Bạn có thể tiếp tục chọn bài khác hoặc nhấn "Mở tab".`,
            }
          : {
              type: "success",
              text: `Đã thêm "${targetTitle}" vào phiên đọc và đang chuẩn bị bản PDF. Bạn có thể tiếp tục chọn bài khác hoặc nhấn "Mở tab".`,
            }
      );
    } catch (err) {
      setIngestError(
        err instanceof Error ? err.message : "Nạp tài liệu thất bại do lỗi hệ thống"
      );
    } finally {
      setIngestingIndices((prev) => {
        const next = new Set(prev);
        next.delete(refIndex);
        return next;
      });
    }
  };

  const handleRemove = async (ref: ResolvedReferenceCard) => {
    const refIndex = ref.ref_index;
    if (removingIndices.has(refIndex)) return;

    const dynamicState = sessionReferenceState.get(refIndex);
    const targetDocId = dynamicState?.resolved_document_id ?? ref.resolved_document_id;

    setRemovingIndices((prev) => new Set(prev).add(refIndex));
    setIngestError(null);

    try {
      if (sessionId && targetDocId) {
        await sessionsApi.removeDocumentFromSession(sessionId, targetDocId);
      }

      setSessionReferenceState((prev) => {
        const next = new Map(prev);
        next.set(refIndex, { is_in_session: false, resolved_document_id: null });
        return next;
      });

      if (targetDocId) {
        removeOpenDocument(targetDocId);
      }
    } catch (err) {
      setIngestError(
        err instanceof Error ? err.message : "Gỡ tài liệu thất bại do lỗi hệ thống"
      );
    } finally {
      setRemovingIndices((prev) => {
        const next = new Set(prev);
        next.delete(refIndex);
        return next;
      });
    }
  };

  const handleToggleStar = async (ref: ResolvedReferenceCard) => {
    const refIndex = ref.ref_index;
    if (!documentId || starringIndices.has(refIndex)) return;

    const currentStarred =
      starredOverrides.get(refIndex) ?? Boolean(ref.is_starred);
    const nextStarred = !currentStarred;

    setStarringIndices((prev) => new Set(prev).add(refIndex));
    setStarredOverrides((prev) => {
      const next = new Map(prev);
      next.set(refIndex, nextStarred);
      return next;
    });
    setIngestError(null);

    try {
      const result = await documentsApi.toggleReferenceStar(documentId, refIndex);
      if (result) {
        setStarredOverrides((prev) => {
          const next = new Map(prev);
          next.set(refIndex, Boolean(result.is_starred));
          return next;
        });
      }
    } catch (err) {
      setStarredOverrides((prev) => {
        const next = new Map(prev);
        next.set(refIndex, currentStarred);
        return next;
      });
      setIngestError(
        err instanceof Error ? err.message : "Không thể lưu bài báo vào My Library"
      );
    } finally {
      setStarringIndices((prev) => {
        const next = new Set(prev);
        next.delete(refIndex);
        return next;
      });
    }
  };

  const isLoading = (propIsLoading || isFetching) && baseReferences.length === 0;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Smart Reference Card Drawer"
      data-testid="smart-reference-drawer"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      className="fixed inset-0 z-50 flex items-center justify-center p-4 sm:p-6 bg-black/60 backdrop-blur-xs animate-in fade-in duration-150"
    >
      <div className="w-full max-w-6xl max-h-[88vh] bg-canvas dark:bg-[#181715] rounded-xl shadow-2xl border border-hairline dark:border-[#2f2b26] flex flex-col overflow-hidden text-ink dark:text-zinc-100">
        {/* Drawer Header */}
        <div className="h-14 px-6 border-b border-hairline dark:border-[#2f2b26] flex items-center justify-between shrink-0 bg-surface-cream/50 dark:bg-[#1d1b18]">
          <div className="flex items-center gap-2.5">
            <div className="p-1.5 rounded-lg bg-primary/10 text-primary">
              <BookMarked className="w-4 h-4" />
            </div>
            <div>
              <h3 className="font-serif font-bold text-sm leading-tight text-ink dark:text-zinc-100">
                <span aria-hidden="true">Tài liệu tham khảo</span>
                <span className="sr-only">Tài liệu Tham khảo & Đọc Sâu (PRD §3.3)</span>
              </h3>
            </div>
            <span className="ml-1.5 px-2.5 py-0.5 rounded-full text-xs font-mono font-semibold tabular-nums bg-zinc-200/70 dark:bg-zinc-800 text-zinc-700 dark:text-zinc-300">
              {baseReferences.length} bài
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleReextractClick}
              disabled={isReextracting || isLoading}
              aria-label="Bóc tách lại danh mục tham khảo"
              title="Phân giải lại danh mục tham khảo qua Exa & Nguồn học thuật"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-hairline dark:border-[#38332c] hover:bg-black/5 dark:hover:bg-white/5 text-muted hover:text-ink text-xs transition-colors cursor-pointer disabled:opacity-40"
            >
              <RefreshCw
                className={`w-3.5 h-3.5 text-primary ${
                  isReextracting ? "animate-spin" : ""
                }`}
              />
              <span className="hidden sm:inline font-medium">
                {isReextracting ? "Đang phân giải..." : "Phân giải lại"}
              </span>
            </button>

            <button
              type="button"
              onClick={onClose}
              data-testid="close-drawer-btn"
              aria-label="Đóng danh mục tham khảo"
              title="Đóng danh mục tham khảo"
              className="p-1.5 rounded-md hover:bg-black/5 dark:hover:bg-white/5 text-muted hover:text-ink cursor-pointer transition-colors"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Filter bar */}
        <div className="px-6 py-3 border-b border-hairline/80 dark:border-[#282522] bg-[#fbf9f5] dark:bg-[#1a1917] flex items-center justify-between gap-4 shrink-0">
          <div className="relative flex-1 max-w-xl">
            <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-muted pointer-events-none" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Lọc theo tiêu đề, tác giả, arXiv, DOI..."
              aria-label="Tìm kiếm trong danh mục tham khảo"
              className="w-full h-8 pl-8.5 pr-8 text-xs rounded-lg border border-[#e5dfd4] dark:border-[#38332c] bg-white dark:bg-[#201e1b] outline-none focus:border-primary text-ink dark:text-zinc-100 placeholder:text-muted transition-colors"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery("")}
                aria-label="Xóa từ khóa lọc"
                title="Xóa từ khóa tìm kiếm"
                className="absolute right-2 top-1/2 -translate-y-1/2 p-0.5 rounded text-muted hover:text-ink cursor-pointer"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          <div className="flex items-center gap-2 text-xs text-muted shrink-0">
            <span>
              Đang mở:{" "}
              <strong className="text-ink dark:text-zinc-100 font-semibold font-mono tabular-nums">
                {currentDocCount}/5
              </strong>
            </span>
          </div>
        </div>

        {/* Table Content (My Library Aesthetic) */}
        <div className="flex-1 overflow-y-auto p-4 sm:p-5 bg-[#f7f4ee]/40 dark:bg-[#141311]/40">
          {isLoading ? (
            <div className="text-center py-16 text-muted font-mono animate-pulse text-xs space-y-2">
              <RefreshCw className="w-5 h-5 mx-auto animate-spin text-primary" />
              <p>Resolving academic references with Free-First OA resolver & Exa...</p>
            </div>
          ) : filteredReferences.length === 0 ? (
            <div className="text-center py-16 text-muted text-xs">
              {searchQuery
                ? "No references matching search query."
                : "No references extracted for this document."}
            </div>
          ) : (
            <div className="bg-white/95 dark:bg-[#1f1d1a]/90 backdrop-blur-md rounded-2xl border border-[#e8e4dc]/80 dark:border-[#2a2824]/80 overflow-hidden shadow-2xs">
              <table
                className="table-fixed w-full text-left text-xs border-collapse"
                aria-label="Academic references data table"
              >
                <thead>
                  <tr className="border-b border-[#ece8df] dark:border-[#2a2824] bg-[#f8f6f0] dark:bg-[#181715] text-muted dark:text-zinc-400 font-medium">
                    <th scope="col" className="py-3 px-3 w-11 text-center">
                      ★
                    </th>
                    <th scope="col" className="py-3 px-4 text-left">
                      Document
                    </th>
                    <th scope="col" className="py-3 px-4 text-left w-[200px] lg:w-[224px]">
                      Authors
                    </th>
                    <th scope="col" className="py-3 px-3 text-center w-[76px]">
                      Year
                    </th>
                    <th scope="col" className="py-3 px-3 text-center w-[144px]">
                      Status
                    </th>
                    <th scope="col" className="py-3 px-4 text-right w-[152px]">
                      Actions
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#f0eae1] dark:divide-[#282622]">
                  {paginatedReferences.map((ref) => {
                    const dynamicState = sessionReferenceState.get(ref.ref_index);
                    const isInSession =
                      dynamicState !== undefined
                        ? dynamicState.is_in_session
                        : Boolean(
                            ref.is_in_session ||
                            ref.is_ingested ||
                            (ref.resolved_document_id &&
                              effectiveOpenIds.includes(ref.resolved_document_id))
                          );

                    const isStarred =
                      starredOverrides.get(ref.ref_index) ?? Boolean(ref.is_starred);
                    const isStarringThis = starringIndices.has(ref.ref_index);
                    const isIngestingThis = ingestingIndices.has(ref.ref_index);
                    const isRemovingThis = removingIndices.has(ref.ref_index);

                    const title =
                      ref.parsed_title || ref.title || ref.raw_text || `Reference [${ref.ref_index}]`;
                    const authors = ref.parsed_authors || ref.authors || [];
                    const year = ref.parsed_year || ref.year;

                    const arxivUrl = ref.arxiv_id
                      ? `https://arxiv.org/abs/${ref.arxiv_id}`
                      : null;
                    const doiUrl = ref.doi ? `https://doi.org/${ref.doi}` : null;
                    const pdfUrl = ref.pdf_url || ref.open_access_pdf_url || null;
                    const targetUrl =
                      ref.landing_url || pdfUrl || arxivUrl || doiUrl || "#";

                    const isOpenAccess =
                      ref.access_status === "open_access_pdf" || Boolean(pdfUrl) || Boolean(ref.arxiv_id);

                    // Standardized access status keyword
                    const badgeStatus = isInSession
                      ? "in_session"
                      : isOpenAccess
                      ? "open_access_pdf"
                      : ref.access_status === "paywalled"
                      ? "paywalled"
                      : ref.access_status === "abstract_only"
                      ? "abstract_only"
                      : "unverified";

                    return (
                      <tr
                        key={ref.ref_index}
                        data-testid={`ref-row-${ref.ref_index}`}
                        className={cn(
                          "transition-colors group",
                          isInSession
                            ? "bg-indigo-500/[0.04] dark:bg-indigo-500/[0.06] hover:bg-indigo-500/[0.07]"
                            : "hover:bg-[#fbf9f5] dark:hover:bg-[#252320]"
                        )}
                      >
                        {/* Column 0: Star -> Save directly to My Library */}
                        <td className="py-3 px-3 text-center align-middle">
                          <button
                            type="button"
                            data-testid={`ref-star-btn-${ref.ref_index}`}
                            disabled={isStarringThis}
                            onClick={() => handleToggleStar(ref)}
                            title={isStarred ? "Bỏ đánh dấu sao" : "Lưu vào My Library"}
                            aria-label={isStarred ? "Bỏ đánh dấu sao" : "Lưu vào My Library"}
                            className="p-1 rounded-md hover:bg-black/5 dark:hover:bg-white/5 cursor-pointer transition-colors disabled:opacity-50"
                          >
                            <Star
                              className={cn(
                                "w-4 h-4 transition-colors",
                                isStarred
                                  ? "fill-amber-400 text-amber-500"
                                  : "text-muted hover:text-amber-500"
                              )}
                            />
                          </button>
                        </td>

                        {/* Column 1: Document (Icon + Index + Single-line Title + Identifier Pill) */}
                        <td className="py-3 px-4 font-medium text-ink dark:text-zinc-200 align-middle">
                          <div className="flex items-center gap-2.5 min-w-0">
                            <div
                              data-testid={`ref-doc-icon-${ref.ref_index}`}
                              className="w-6 h-6 rounded-md bg-[#c15f3e]/10 dark:bg-[#c15f3e]/20 text-[#c15f3e] dark:text-[#dc8d73] flex items-center justify-center shrink-0"
                            >
                              <FileText className="w-3.5 h-3.5 stroke-[2]" />
                            </div>
                            <span
                              data-testid={`ref-index-${ref.ref_index}`}
                              className="w-8 shrink-0 text-right font-mono text-[11px] font-medium tabular-nums text-muted"
                            >
                              [{ref.ref_index}]
                            </span>
                            <div className="min-w-0 flex-1 flex items-center gap-2">
                              <span
                                className="truncate font-medium text-xs text-ink dark:text-zinc-200 leading-normal"
                                title={title}
                              >
                                {title}
                              </span>
                              {ref.arxiv_id && (
                                <span className="shrink-0 text-[10px] font-mono text-muted dark:text-zinc-400 px-1.5 py-0.5 rounded bg-black/[0.04] dark:bg-white/[0.05]">
                                  arXiv: {ref.arxiv_id}
                                </span>
                              )}
                              {!ref.arxiv_id && ref.doi && (
                                <span
                                  className="shrink-0 hidden xl:inline-block max-w-[130px] truncate text-[10px] font-mono text-muted dark:text-zinc-400 px-1.5 py-0.5 rounded bg-black/[0.04] dark:bg-white/[0.05]"
                                  title={`DOI: ${ref.doi}`}
                                >
                                  DOI: {ref.doi}
                                </span>
                              )}
                            </div>
                          </div>
                        </td>

                        {/* Column 2: Authors */}
                        <td className="py-3 px-4 text-muted dark:text-zinc-400 align-middle">
                          {authors.length > 0 ? (
                            <p
                              title={authors.join(", ")}
                              className="truncate text-xs font-sans text-muted dark:text-zinc-400"
                            >
                              {authors.length <= 2
                                ? authors.join(", ")
                                : `${authors[0]} et al.`}
                            </p>
                          ) : (
                            <span className="text-muted dark:text-zinc-500">—</span>
                          )}
                        </td>

                        {/* Column 3: Year */}
                        <td className="py-3 px-3 text-center align-middle font-mono">
                          {year ? (
                            <span className="inline-flex items-center justify-center min-w-[50px] px-2 py-0.5 rounded text-xs font-mono tabular-nums bg-black/5 dark:bg-[#181614] text-zinc-700 dark:text-zinc-300 border border-zinc-200 dark:border-[#282522]">
                              {year}
                            </span>
                          ) : (
                            <span className="text-muted dark:text-zinc-500">—</span>
                          )}
                        </td>

                        {/* Column 4: Standardized Status Badge */}
                        <td className="py-3 px-3 text-center align-middle">
                          <div className="inline-flex justify-center">
                            <AccessStatusBadge
                              status={badgeStatus}
                              className="min-w-[116px] justify-center whitespace-nowrap"
                            />
                          </div>
                        </td>

                        {/* Column 5: Actions */}
                        <td className="py-3 px-4 text-right align-middle">
                          <div className="inline-flex items-center justify-end gap-1.5">
                            {isInSession ? (
                              <>
                                {(dynamicState?.resolved_document_id ?? ref.resolved_document_id) && (
                                  <button
                                    type="button"
                                    data-testid={`open-ref-tab-btn-${ref.ref_index}`}
                                    onClick={() => {
                                      const tabDocId =
                                        dynamicState?.resolved_document_id ??
                                        ref.resolved_document_id;
                                      if (tabDocId) {
                                        addOpenDocument(tabDocId);
                                        setActiveDocumentId(tabDocId);
                                        onClose();
                                      }
                                    }}
                                    aria-label="Mở tab bài báo này"
                                    title="Mở tab bài báo này để đọc"
                                    className="inline-flex items-center justify-center w-7 h-7 rounded-lg border border-[#e2dcd2] dark:border-[#33302b] bg-white dark:bg-[#23201c] hover:bg-black/5 dark:hover:bg-white/5 text-ink dark:text-zinc-200 transition-colors cursor-pointer shrink-0"
                                  >
                                    <ArrowUpRight className="w-3.5 h-3.5" />
                                  </button>
                                )}
                                <button
                                  type="button"
                                  data-action="remove"
                                  data-testid={`remove-ref-btn-${ref.ref_index}`}
                                  disabled={isRemovingThis}
                                  onClick={() => handleRemove(ref)}
                                  aria-label="Remove reference from session"
                                  className="inline-flex items-center justify-center gap-1.5 min-w-[86px] h-7 px-2.5 rounded-lg border border-red-200 dark:border-red-900/60 bg-red-50/50 hover:bg-red-100 dark:bg-red-950/30 dark:hover:bg-red-900/40 text-red-700 dark:text-red-300 text-xs font-medium whitespace-nowrap transition-colors cursor-pointer disabled:opacity-50"
                                  title="Gỡ bài báo khỏi phiên đọc"
                                >
                                  {isRemovingThis ? (
                                    <RefreshCw className="w-3 h-3 animate-spin" />
                                  ) : (
                                    <Trash2 className="w-3 h-3 text-red-500" />
                                  )}
                                  <span>Remove</span>
                                </button>
                              </>
                            ) : (
                              <button
                                type="button"
                                data-action="ingest"
                                data-testid={`ingest-ref-btn-${ref.ref_index}`}
                                disabled={isCapacityExceeded || isIngestingThis}
                                aria-label="Ingest reference into session"
                                title={
                                  isCapacityExceeded
                                    ? "Phiên đọc đã đạt giới hạn tối đa 5 bài báo"
                                    : "Nạp bài báo vào phiên đọc hiện tại"
                                }
                                onClick={() => handleIngest(ref.ref_index)}
                                className={cn(
                                  "inline-flex items-center justify-center gap-1.5 min-w-[86px] h-7 px-2.5 rounded-lg text-xs font-medium whitespace-nowrap transition-colors cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed",
                                  isOpenAccess
                                    ? "bg-[#c15f3e] hover:bg-[#a94f32] text-white shadow-2xs"
                                    : "bg-zinc-100 dark:bg-zinc-800 text-zinc-700 dark:text-zinc-300 hover:bg-zinc-200 dark:hover:bg-zinc-700 border border-[#e2dcd2] dark:border-[#33302b]"
                                )}
                              >
                                {isIngestingThis ? (
                                  <>
                                    <RefreshCw className="w-3 h-3 animate-spin" />
                                    <span>Ingesting...</span>
                                  </>
                                ) : (
                                  <>
                                    <Plus className="w-3 h-3" />
                                    <span>Ingest</span>
                                  </>
                                )}
                              </button>
                            )}

                            {targetUrl !== "#" ? (
                              <a
                                href={targetUrl}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="h-7 w-7 rounded-lg border border-[#e2dcd2] dark:border-[#33302b] text-muted hover:text-ink hover:bg-black/5 dark:hover:bg-white/5 flex items-center justify-center transition-colors cursor-pointer shrink-0"
                                title="Mở liên kết ngoài trong tab mới"
                              >
                                <ExternalLink className="w-3 h-3" />
                              </a>
                            ) : (
                              <span
                                data-testid="external-link-spacer"
                                aria-hidden="true"
                                className="h-7 w-7 shrink-0 inline-block"
                              />
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Unified Footer: Alerts, Pagination, Capacity & Close */}
        <div className="px-6 py-3 border-t border-hairline dark:border-[#2f2b26] bg-[#fbf9f5] dark:bg-[#1a1917] space-y-2.5 shrink-0">
          {/* Warning Banner if capacity exceeded */}
          {isCapacityExceeded && (
            <div
              role="alert"
              data-testid="capacity-warning-banner"
              className="p-2.5 rounded-lg bg-amber-50 dark:bg-amber-950/40 border border-amber-300 dark:border-amber-700/60 text-amber-900 dark:text-amber-200 text-xs flex items-center gap-2.5 animate-in fade-in"
            >
              <AlertTriangle className="w-4 h-4 shrink-0 text-amber-600 dark:text-amber-400" />
              <span className="leading-snug">
                Phiên đọc đã đạt giới hạn tối đa 5 bài báo. Vui lòng đóng bớt một bài báo trên thanh Tab trước khi nạp thêm.
              </span>
            </div>
          )}

          {/* Ingestion error alert */}
          {ingestError && (
            <div
              role="alert"
              className="p-2.5 rounded-lg bg-red-50 dark:bg-red-950/40 border border-red-300 dark:border-red-800 text-red-800 dark:text-red-300 text-xs flex items-center gap-2"
            >
              <AlertTriangle className="w-4 h-4 shrink-0 text-red-600" />
              <span>{ingestError}</span>
            </div>
          )}

          {/* Ingestion / resolution feedback banner */}
          {ingestFeedback && (
            <div
              role="status"
              className={cn(
                "p-2.5 rounded-lg border text-xs flex items-center gap-2",
                ingestFeedback.type === "success"
                  ? "bg-emerald-50 dark:bg-emerald-950/40 border-emerald-300 dark:border-emerald-800 text-emerald-800 dark:text-emerald-200"
                  : "bg-amber-50 dark:bg-amber-950/40 border-amber-300 dark:border-amber-800 text-amber-800 dark:text-amber-200"
              )}
            >
              {ingestFeedback.type === "success" ? (
                <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
              ) : (
                <AlertTriangle className="w-4 h-4 shrink-0 text-amber-600 dark:text-amber-400" />
              )}
              <span>{ingestFeedback.text}</span>
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3">
            {/* Left: Pagination summary + Page size + Session capacity */}
            <div className="flex flex-wrap items-center gap-3 text-xs text-muted dark:text-zinc-400">
              {filteredReferences.length > 0 && (
                <>
                  <span data-testid="ref-pagination-info" className="tabular-nums">
                    Showing <strong className="text-ink dark:text-zinc-200 font-mono">{startIndex + 1}</strong> to{" "}
                    <strong className="text-ink dark:text-zinc-200 font-mono">{endIndex}</strong> of{" "}
                    <strong className="text-ink dark:text-zinc-200 font-mono">{totalItems}</strong> references
                  </span>

                  <div className="flex items-center gap-1.5">
                    <span className="text-[11px]">Show:</span>
                    <select
                      aria-label="Rows per page"
                      value={pageSize}
                      onChange={(e) => setPageSize(Number(e.target.value))}
                      className="h-7 px-2 rounded-lg bg-white dark:bg-[#201e1a] border border-[#e2dcd2] dark:border-[#302d28] text-xs font-medium text-ink dark:text-zinc-200 outline-none cursor-pointer font-mono"
                    >
                      <option value={10}>10</option>
                      <option value={15}>15</option>
                      <option value={20}>20</option>
                    </select>
                  </div>

                  <span aria-hidden="true" className="text-hairline dark:text-[#33302b]">|</span>
                </>
              )}

              <span data-testid="session-capacity-info" className="tabular-nums">
                Còn trống:{" "}
                <strong className="text-ink dark:text-zinc-100 font-mono font-semibold">
                  {remainingCapacity}/5
                </strong>
              </span>
            </div>

            {/* Right: Pagination controls + Close button */}
            <div className="flex items-center gap-2 ml-auto">
              {filteredReferences.length > 0 && (
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    data-testid="ref-pagination-prev"
                    title="Trang trước"
                    disabled={safeCurrentPage <= 1}
                    onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                    className="h-7 px-2.5 rounded-lg border border-[#e2dcd2] dark:border-[#302d28] text-xs font-medium text-ink dark:text-zinc-200 disabled:opacity-40 disabled:cursor-not-allowed hover:bg-[#ece8df] dark:hover:bg-[#282622] transition-colors cursor-pointer flex items-center gap-1"
                  >
                    <ChevronLeft className="w-3.5 h-3.5" />
                    <span>Prev</span>
                  </button>

                  <span className="px-2 text-xs font-mono tabular-nums text-muted dark:text-zinc-400">
                    Page {safeCurrentPage} of {totalPages}
                  </span>

                  <button
                    type="button"
                    data-testid="ref-pagination-next"
                    title="Trang sau"
                    disabled={safeCurrentPage >= totalPages}
                    onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
                    className="h-7 px-2.5 rounded-lg border border-[#e2dcd2] dark:border-[#302d28] text-xs font-medium text-ink dark:text-zinc-200 disabled:opacity-40 disabled:cursor-not-allowed hover:bg-[#ece8df] dark:hover:bg-[#282622] transition-colors cursor-pointer flex items-center gap-1"
                  >
                    <span>Next</span>
                    <ChevronRight className="w-3.5 h-3.5" />
                  </button>
                </div>
              )}

              <button
                type="button"
                data-testid="close-drawer-footer-btn"
                onClick={onClose}
                className="h-7 px-3 rounded-lg border border-hairline dark:border-[#38332c] hover:bg-black/5 dark:hover:bg-white/5 text-muted hover:text-ink text-xs font-medium transition-colors cursor-pointer"
              >
                Đóng
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
