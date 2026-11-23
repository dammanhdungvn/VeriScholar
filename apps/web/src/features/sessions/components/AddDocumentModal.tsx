import { useState, useMemo, useRef, useEffect } from "react";
import { X, Plus, Link, Library, FileText, UploadCloud, Loader2, AlertCircle, Search } from "lucide-react";
import type { DocumentListItem } from "@/types/document";
import { documentsApi } from "@/features/documents/api/documentsApi";
import { discoveryApi, type ScholarlyPaper } from "@/features/discovery/api/discoveryApi";
import { cn } from "@/lib/utils";

interface AddDocumentModalProps {
  isOpen: boolean;
  onClose: () => void;
  availableLibraryDocs: DocumentListItem[];
  currentDocumentIds: string[];
  onAddByDocumentId: (documentId: string) => Promise<void>;
  onAddByUrl: (url: string, title?: string) => Promise<void>;
  onAddByFile?: (file: File) => Promise<void>;
  onAddByPaper?: (paper: ScholarlyPaper) => Promise<void>;
}

export function AddDocumentModal({
  isOpen,
  onClose,
  availableLibraryDocs,
  currentDocumentIds,
  onAddByDocumentId,
  onAddByUrl,
  onAddByFile,
  onAddByPaper,
}: AddDocumentModalProps) {
  const [tab, setTab] = useState<"library" | "search" | "upload" | "url">("library");
  const [url, setUrl] = useState("");
  const [urlTitle, setUrlTitle] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [libSearch, setLibSearch] = useState("");
  const [libraryPage, setLibraryPage] = useState(1);
  const [libraryTotal, setLibraryTotal] = useState(0);
  const [libraryTotalPages, setLibraryTotalPages] = useState(1);
  const [remoteLibraryDocs, setRemoteLibraryDocs] = useState<DocumentListItem[] | null>(null);
  const [isLoadingLibrary, setIsLoadingLibrary] = useState(false);

  const LIBRARY_PER_PAGE = 25;

  const [paperQuery, setPaperQuery] = useState("");
  const [paperResults, setPaperResults] = useState<ScholarlyPaper[]>([]);
  const [isSearchingPapers, setIsSearchingPapers] = useState(false);
  const [hasSearchedPapers, setHasSearchedPapers] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [submittingPaperKey, setSubmittingPaperKey] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen) {
      setLibraryPage(1);
    }
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen || tab !== "library") return;
    let cancelled = false;
    const timer = window.setTimeout(async () => {
      setIsLoadingLibrary(true);
      try {
        const res = await documentsApi.listDocuments({
          star: true,
          page: libraryPage,
          per_page: LIBRARY_PER_PAGE,
          search: libSearch.trim() || undefined,
        });
        if (!cancelled && Array.isArray(res?.data)) {
          setRemoteLibraryDocs(res.data);
          setLibraryTotal(res.meta?.total ?? res.data.length);
          setLibraryTotalPages(Math.max(1, res.meta?.total_pages ?? 1));
        }
      } catch {
        // Fallback silently to availableLibraryDocs passed via props
      } finally {
        if (!cancelled) setIsLoadingLibrary(false);
      }
    }, 180);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [isOpen, tab, libSearch, libraryPage]);

  const selectableDocs = useMemo(() => {
    if (remoteLibraryDocs !== null) {
      return remoteLibraryDocs.filter(
        (doc) => !currentDocumentIds.includes(doc.id) && (doc as any).is_persistent !== false
      );
    }
    const raw = availableLibraryDocs ?? [];
    const queryLower = libSearch.trim().toLowerCase();
    const notOpened = raw.filter((doc) => {
      if (currentDocumentIds.includes(doc.id) || (doc as any).is_persistent === false) {
        return false;
      }
      if (!queryLower) return true;
      const haystack = `${doc.title || ""} ${doc.filename || ""}`.toLowerCase();
      return haystack.includes(queryLower);
    });
    const seen = new Set<string>();
    const deduplicated: DocumentListItem[] = [];
    for (const doc of notOpened) {
      const norm = (doc.title || doc.filename || "")
        .trim()
        .toLowerCase()
        .replace(/\.pdf$/i, "");
      if (norm && !seen.has(norm)) {
        seen.add(norm);
        deduplicated.push(doc);
      }
    }
    return deduplicated;
  }, [remoteLibraryDocs, availableLibraryDocs, currentDocumentIds, libSearch]);

  const displayLibraryTotal = remoteLibraryDocs !== null ? libraryTotal : selectableDocs.length;

  if (!isOpen) return null;

  const handlePaperSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    const q = paperQuery.trim();
    if (!q) return;
    setIsSearchingPapers(true);
    setSearchError(null);
    setHasSearchedPapers(true);
    try {
      const results = await discoveryApi.search(q, 15);
      setPaperResults(Array.isArray(results) ? results : []);
    } catch (err) {
      setSearchError(err instanceof Error ? err.message : "Tìm kiếm bài báo thất bại.");
      setPaperResults([]);
    } finally {
      setIsSearchingPapers(false);
    }
  };

  const handleSelectPaper = async (paper: ScholarlyPaper, key: string) => {
    setSubmittingPaperKey(key);
    setIsSubmitting(true);
    setSearchError(null);
    try {
      if (onAddByPaper) {
        await onAddByPaper(paper);
      } else {
        const targetUrl =
          paper.pdf_url ||
          (paper.arxiv_id ? `https://arxiv.org/pdf/${paper.arxiv_id}.pdf` : "") ||
          (paper.doi ? `https://doi.org/${paper.doi}` : "");
        if (!targetUrl) {
          throw new Error("Bài báo chưa có đường dẫn PDF hoặc DOI hợp lệ.");
        }
        await onAddByUrl(targetUrl, paper.title);
      }
      onClose();
    } catch (err) {
      setSearchError(err instanceof Error ? err.message : "Không thể thêm bài báo vào phiên.");
    } finally {
      setSubmittingPaperKey(null);
      setIsSubmitting(false);
    }
  };

  const handleSelectDoc = async (docId: string) => {
    setIsSubmitting(true);
    try {
      await onAddByDocumentId(docId);
      onClose();
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleUrlSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!url.trim()) return;
    setIsSubmitting(true);
    try {
      await onAddByUrl(url.trim(), urlTitle.trim() || undefined);
      setUrl("");
      setUrlTitle("");
      onClose();
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleFileUpload = async (file: File) => {
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setUploadError("Vui lòng chọn tệp định dạng PDF (.pdf).");
      return;
    }
    setIsSubmitting(true);
    setUploadError(null);
    try {
      if (onAddByFile) {
        await onAddByFile(file);
      }
      onClose();
    } catch (err) {
      console.error("Failed to upload document to session:", err);
      setUploadError(err instanceof Error ? err.message : "Tải lên bài báo thất bại.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Nạp bài báo vào phiên nghiên cứu"
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-xs animate-in fade-in duration-150"
    >
      <div className="w-full max-w-xl bg-canvas dark:bg-[#1a1917] rounded-lg shadow-2xl border border-hairline dark:border-[#2f2b26] flex flex-col overflow-hidden text-xs">
        {/* Header */}
        <div className="h-12 px-4 border-b border-hairline dark:border-[#2f2b26] flex items-center justify-between">
          <div className="flex items-center gap-2 font-serif font-semibold text-xs text-ink dark:text-zinc-100">
            <Plus className="w-4 h-4 text-primary" />
            <span aria-hidden="true">Thêm tài liệu ({currentDocumentIds.length}/5)</span>
            <span className="sr-only">Nạp bài báo vào phiên ({currentDocumentIds.length} / 5)</span>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng hộp thoại"
            className="p-1 rounded hover:bg-black/5 dark:hover:bg-white/5 text-muted hover:text-ink"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Tab switch */}
        <div className="flex border-b border-hairline dark:border-[#2f2b26] bg-surface-soft/40 dark:bg-[#1d1b18]">
          <button
            type="button"
            onClick={() => setTab("library")}
            className={cn(
              "flex-1 py-2.5 flex items-center justify-center gap-1.5 font-medium border-b-2 transition-colors",
              tab === "library"
                ? "border-primary text-primary bg-canvas dark:bg-[#1a1917]"
                : "border-transparent text-muted hover:text-ink"
            )}
          >
            <Library className="w-3.5 h-3.5" />
            <span>Thư viện</span>
          </button>

          <button
            type="button"
            onClick={() => setTab("search")}
            className={cn(
              "flex-1 py-2.5 flex items-center justify-center gap-1.5 font-medium border-b-2 transition-colors",
              tab === "search"
                ? "border-primary text-primary bg-canvas dark:bg-[#1a1917]"
                : "border-transparent text-muted hover:text-ink"
            )}
          >
            <Search className="w-3.5 h-3.5" />
            <span>Tìm bài báo</span>
          </button>

          <button
            type="button"
            onClick={() => setTab("upload")}
            className={cn(
              "flex-1 py-2.5 flex items-center justify-center gap-1.5 font-medium border-b-2 transition-colors",
              tab === "upload"
                ? "border-primary text-primary bg-canvas dark:bg-[#1a1917]"
                : "border-transparent text-muted hover:text-ink"
            )}
          >
            <UploadCloud className="w-3.5 h-3.5" />
            <span>Tải lên PDF</span>
          </button>

          <button
            type="button"
            onClick={() => setTab("url")}
            className={cn(
              "flex-1 py-2.5 flex items-center justify-center gap-1.5 font-medium border-b-2 transition-colors",
              tab === "url"
                ? "border-primary text-primary bg-canvas dark:bg-[#1a1917]"
                : "border-transparent text-muted hover:text-ink"
            )}
          >
            <Link className="w-3.5 h-3.5" />
            <span>Đường dẫn (URL)</span>
          </button>
        </div>

        {/* Body */}
        <div className="p-4 max-h-96 overflow-y-auto">
          {tab === "library" ? (
            <div className="space-y-3">
              <div className="flex items-center gap-2">
                <div className="relative flex-1">
                  <Search className="w-3.5 h-3.5 text-muted absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                  <input
                    type="text"
                    value={libSearch}
                    onChange={(e) => {
                      setLibSearch(e.target.value);
                      setLibraryPage(1);
                    }}
                    data-testid="library-modal-search-input"
                    placeholder="Tìm nhanh bài báo trong thư viện..."
                    className="w-full pl-8 pr-8 py-1.5 rounded-md bg-canvas dark:bg-[#141311] border border-hairline dark:border-[#2e2a25] focus:border-primary outline-none text-xs"
                  />
                  {isLoadingLibrary && (
                    <Loader2 className="w-3.5 h-3.5 text-muted animate-spin absolute right-2.5 top-1/2 -translate-y-1/2" />
                  )}
                </div>
                <span
                  data-testid="library-total-count"
                  className="px-2 py-1.5 rounded-md bg-surface-soft/60 dark:bg-[#141311] border border-hairline dark:border-[#2e2a25] text-[11px] text-muted font-sans tabular-nums shrink-0"
                >
                  {displayLibraryTotal} {displayLibraryTotal === 1 ? "paper" : "papers"}
                </span>
              </div>

              {selectableDocs.length === 0 ? (
                <div className="text-center py-10 text-muted space-y-2">
                  <FileText className="w-6 h-6 mx-auto text-muted/50" />
                  <p>
                    {libSearch.trim()
                      ? "Không tìm thấy bài báo nào khớp từ khóa trong thư viện."
                      : "Không có bài báo nào khả dụng trong thư viện để nạp thêm."}
                  </p>
                </div>
              ) : (
                <div className="space-y-1.5">
                  {selectableDocs.map((doc) => (
                    <div
                      key={doc.id}
                      onClick={() => !isSubmitting && handleSelectDoc(doc.id)}
                      className="p-2.5 rounded-md border border-hairline dark:border-[#2e2a25] hover:bg-surface-soft dark:hover:bg-[#252320] flex items-center justify-between cursor-pointer transition-colors group"
                    >
                      <div className="truncate pr-2">
                        <h5 className="font-serif font-medium text-ink dark:text-zinc-200 group-hover:text-primary transition-colors truncate">
                          {doc.title || doc.filename}
                        </h5>
                        <span className="text-[10px] font-sans text-muted">
                          Trạng thái: {doc.status}
                        </span>
                      </div>
                      <button
                        type="button"
                        disabled={isSubmitting}
                        className="px-2 py-1 rounded bg-primary text-white font-medium text-[11px] shrink-0"
                      >
                        Chọn
                      </button>
                    </div>
                  ))}
                </div>
              )}

              {libraryTotalPages > 1 && (
                <div className="pt-2 border-t border-hairline dark:border-[#2e2a25] flex items-center justify-between text-xs font-sans">
                  <button
                    type="button"
                    data-testid="library-page-prev"
                    disabled={libraryPage <= 1 || isLoadingLibrary}
                    onClick={() => setLibraryPage((prev) => Math.max(1, prev - 1))}
                    className="px-2.5 py-1 rounded-md border border-hairline dark:border-[#2e2a25] hover:bg-surface-soft dark:hover:bg-[#252320] text-ink dark:text-zinc-200 disabled:opacity-40 disabled:pointer-events-none transition-colors cursor-pointer font-sans"
                  >
                    Prev
                  </button>
                  <span
                    data-testid="library-page-indicator"
                    className="text-[11px] text-muted font-sans tabular-nums"
                  >
                    Page {libraryPage} of {libraryTotalPages}
                  </span>
                  <button
                    type="button"
                    data-testid="library-page-next"
                    disabled={libraryPage >= libraryTotalPages || isLoadingLibrary}
                    onClick={() =>
                      setLibraryPage((prev) => Math.min(libraryTotalPages, prev + 1))
                    }
                    className="px-2.5 py-1 rounded-md border border-hairline dark:border-[#2e2a25] hover:bg-surface-soft dark:hover:bg-[#252320] text-ink dark:text-zinc-200 disabled:opacity-40 disabled:pointer-events-none transition-colors cursor-pointer font-sans"
                  >
                    Next
                  </button>
                </div>
              )}
            </div>
          ) : tab === "search" ? (
            <div className="space-y-3">
              <form onSubmit={handlePaperSearch} className="flex gap-2">
                <div className="relative flex-1">
                  <Search className="w-3.5 h-3.5 text-muted absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                  <input
                    type="text"
                    value={paperQuery}
                    onChange={(e) => setPaperQuery(e.target.value)}
                    data-testid="paper-modal-search-input"
                    placeholder="Nhập tên bài báo, tác giả, arXiv ID hoặc từ khóa..."
                    className="w-full pl-8 pr-3 py-1.5 rounded-md bg-canvas dark:bg-[#141311] border border-hairline dark:border-[#2e2a25] focus:border-primary outline-none text-xs"
                  />
                </div>
                <button
                  type="submit"
                  disabled={isSearchingPapers || !paperQuery.trim()}
                  className="px-3 py-1.5 rounded-md bg-primary hover:bg-primary/90 text-white font-medium disabled:opacity-50 shrink-0 flex items-center gap-1.5"
                >
                  {isSearchingPapers && <Loader2 className="w-3 h-3 animate-spin" />}
                  <span>Tìm kiếm</span>
                </button>
              </form>

              {searchError && (
                <div className="p-2.5 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-700 dark:text-rose-300 flex items-center gap-2 text-xs">
                  <AlertCircle className="w-4 h-4 shrink-0" />
                  <span>{searchError}</span>
                </div>
              )}

              {isSearchingPapers ? (
                <div className="text-center py-10 text-muted space-y-2">
                  <Loader2 className="w-6 h-6 mx-auto text-primary animate-spin" />
                  <p>Đang tìm kiếm bài báo từ kho học thuật...</p>
                </div>
              ) : paperResults.length === 0 ? (
                <div className="text-center py-10 text-muted space-y-2">
                  <Search className="w-6 h-6 mx-auto text-muted/50" />
                  <p>
                    {hasSearchedPapers
                      ? "Không tìm thấy bài báo phù hợp. Hãy thử từ khóa khác."
                      : "Nhập tiêu đề, arXiv ID hoặc chủ đề để tìm và thêm thẳng vào phiên đọc."}
                  </p>
                </div>
              ) : (
                <div className="space-y-2">
                  {paperResults.map((paper, idx) => {
                    const key = paper.doi || paper.arxiv_id || `${paper.title}-${idx}`;
                    const hasOpenPdf = paper.access_status === "open_access_pdf" || Boolean(paper.pdf_url);
                    const authorsLabel =
                      Array.isArray(paper.authors) && paper.authors.length > 0
                        ? paper.authors.slice(0, 3).join(", ") +
                          (paper.authors.length > 3 ? " et al." : "")
                        : "Không rõ tác giả";
                    return (
                      <div
                        key={key}
                        className="p-2.5 rounded-md border border-hairline dark:border-[#2e2a25] bg-surface-soft/20 dark:bg-[#161513] flex items-start justify-between gap-3"
                      >
                        <div className="min-w-0 flex-1 space-y-1">
                          <h5 className="font-serif font-medium text-ink dark:text-zinc-100 leading-snug">
                            {paper.title}
                          </h5>
                          <div className="flex flex-wrap items-center gap-1.5 text-[10px] text-muted">
                            <span className="truncate max-w-[230px]">{authorsLabel}</span>
                            {paper.publication_year && <span>• {paper.publication_year}</span>}
                            {paper.venue && (
                              <span className="truncate max-w-[140px]">• {paper.venue}</span>
                            )}
                            <span
                              className={cn(
                                "px-1.5 py-0.5 rounded font-medium",
                                hasOpenPdf
                                  ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                                  : "bg-amber-500/15 text-amber-700 dark:text-amber-300"
                              )}
                            >
                              {hasOpenPdf ? "PDF miễn phí" : "Tóm tắt"}
                            </span>
                          </div>
                        </div>
                        <button
                          type="button"
                          disabled={isSubmitting}
                          onClick={() => handleSelectPaper(paper, key)}
                          className="px-2.5 py-1.5 rounded bg-primary hover:bg-primary/90 text-white font-medium text-[11px] shrink-0 disabled:opacity-50 flex items-center gap-1"
                        >
                          {submittingPaperKey === key && (
                            <Loader2 className="w-3 h-3 animate-spin" />
                          )}
                          <span>Thêm vào phiên</span>
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          ) : tab === "upload" ? (
            <div className="space-y-3">
              {uploadError && (
                <div className="p-2.5 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-700 dark:text-rose-300 flex items-center gap-2 text-xs">
                  <AlertCircle className="w-4 h-4 shrink-0" />
                  <span>{uploadError}</span>
                </div>
              )}

              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setIsDragging(true);
                }}
                onDragLeave={(e) => {
                  e.preventDefault();
                  setIsDragging(false);
                }}
                onDrop={(e) => {
                  e.preventDefault();
                  setIsDragging(false);
                  if (e.dataTransfer.files?.[0]) {
                    handleFileUpload(e.dataTransfer.files[0]);
                  }
                }}
                onClick={() => fileInputRef.current?.click()}
                className={cn(
                  "p-8 rounded-xl border-2 border-dashed transition-all flex flex-col items-center justify-center text-center cursor-pointer select-none",
                  isDragging
                    ? "border-primary bg-primary/10"
                    : "border-hairline dark:border-[#2f2b26] hover:border-primary/50 bg-surface-soft/30 dark:bg-[#141311]"
                )}
              >
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".pdf,application/pdf"
                  data-testid="session-pdf-file-input"
                  className="hidden"
                  onChange={(e) => {
                    if (e.target.files?.[0]) {
                      handleFileUpload(e.target.files[0]);
                      e.target.value = "";
                    }
                  }}
                />
                {isSubmitting ? (
                  <div className="flex flex-col items-center space-y-2 py-2">
                    <Loader2 className="w-8 h-8 text-primary animate-spin" />
                    <span className="font-medium text-ink dark:text-zinc-200">
                      Đang tải và nạp bài báo vào phiên...
                    </span>
                  </div>
                ) : (
                  <div className="flex flex-col items-center space-y-1.5">
                    <div className="w-10 h-10 rounded-full bg-primary/10 flex items-center justify-center text-primary mb-1">
                      <UploadCloud className="w-5 h-5" />
                    </div>
                    <div className="font-medium text-ink dark:text-zinc-200">
                      Kéo thả tệp PDF vào đây, hoặc{" "}
                      <span className="text-primary underline">chọn từ máy tính</span>
                    </div>
                    <p className="text-[11px] text-muted dark:text-zinc-400">
                      Chỉ hỗ trợ tệp định dạng .pdf (tối đa 50MB)
                    </p>
                  </div>
                )}
              </div>
            </div>
          ) : (
            <form onSubmit={handleUrlSubmit} className="space-y-3">
              <div className="space-y-1">
                <label className="block text-[11px] font-medium text-ink dark:text-zinc-200">
                  Đường dẫn tệp PDF bài báo (arXiv, PubMed, ACM, IEEE...)
                </label>
                <input
                  type="url"
                  required
                  value={url}
                  onChange={(e) => setUrl(e.target.value)}
                  placeholder="https://arxiv.org/pdf/1706.03762.pdf"
                  className="w-full px-3 py-2 rounded-md bg-canvas dark:bg-[#141311] border border-hairline focus:border-primary outline-none font-sans text-xs"
                />
              </div>

              <div className="space-y-1">
                <label className="block text-[11px] font-medium text-ink dark:text-zinc-200">
                  Tiêu đề bài báo (Tùy chọn)
                </label>
                <input
                  type="text"
                  value={urlTitle}
                  onChange={(e) => setUrlTitle(e.target.value)}
                  placeholder="ví dụ: Attention Is All You Need"
                  className="w-full px-3 py-2 rounded-md bg-canvas dark:bg-[#141311] border border-hairline focus:border-primary outline-none font-sans text-xs"
                />
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={onClose}
                  className="px-3 py-1.5 rounded-md hover:bg-black/5 text-muted"
                >
                  Hủy
                </button>
                <button
                  type="submit"
                  disabled={isSubmitting || !url.trim()}
                  className="px-3.5 py-1.5 rounded-md bg-primary hover:bg-primary/90 text-white font-medium disabled:opacity-50"
                >
                  {isSubmitting ? "Đang nạp..." : "Nạp bài báo"}
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
