import React, { useState, useRef } from "react";
import { Upload, ExternalLink, Loader2, AlertCircle, Search, CheckCircle2 } from "lucide-react";
import { documentsApi } from "@/features/documents/api/documentsApi";
import type { DocumentDetailResponseData } from "@/types/document";
import { cn } from "@/lib/utils";

interface AbstractOnlyViewerProps {
  document: DocumentDetailResponseData;
  onPdfAttached?: () => void;
  onNotify?: (type: "success" | "warning" | "error" | "info", message: string) => void;
}

export function AbstractOnlyViewer({
  document,
  onPdfAttached,
  onNotify,
}: AbstractOnlyViewerProps) {
  const [isUploading, setIsUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [isResolvingPdf, setIsResolvingPdf] = useState(false);
  const [resolveFeedback, setResolveFeedback] = useState<{
    type: "success" | "warning" | "error";
    text: string;
  } | null>(null);
  const [isDragOver, setIsDragOver] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const isBackgroundDownloading =
    document.status === "downloading" ||
    ((document.status === "processing" || document.status === "parsing") &&
      document.file_size_bytes === 0);

  const isImportingOrProcessing =
    isBackgroundDownloading || isResolvingPdf || isUploading;

  const importStageIndex = isUploading
    ? 1
    : document.status === "parsing" || document.status === "processing"
      ? 1
      : 0;

  const importProgressValue = isUploading
    ? 48
    : document.status === "parsing" || document.status === "processing"
      ? 72
      : isResolvingPdf
        ? 28
        : 36;

  const importStatusMessage = isUploading
    ? "Đang tải lên và xử lý..."
    : document.status === "parsing" || document.status === "processing"
      ? "Đang trích xuất nội dung và lập chỉ mục tài liệu... Hệ thống sẽ tự mở trình đọc ngay khi hoàn tất."
      : isResolvingPdf
        ? "Đang tự động tìm và tải bản PDF từ nguồn mở (arXiv / OpenAlex / Exa)..."
        : "Đang tự động tìm và tải bản PDF từ nguồn mở (OA / Exa)... Hệ thống sẽ tự mở trình đọc ngay khi hoàn tất.";

  const importStages = [
    "Tìm & tải bản PDF",
    "Trích xuất bố cục & văn bản",
    "Lập chỉ mục tìm kiếm",
  ];

  const title = document.title || document.filename;
  const authorsText = document.authors && document.authors.length > 0 ? document.authors.join(", ") : null;
  const publicationYear = document.publication_year;
  const abstractText =
    document.abstract ||
    document.parsed_metadata?.abstract ||
    "Chưa có thông tin tóm tắt cho bài báo này.";

  // DOI URL resolution
  const doiUrl = document.doi
    ? document.doi.startsWith("http")
      ? document.doi
      : `https://doi.org/${document.doi}`
    : null;

  // arXiv URL resolution
  const arxivId = document.parsed_metadata?.arxiv_id;
  const arxivUrl = arxivId ? `https://arxiv.org/abs/${arxivId}` : null;

  const handleProcessFile = async (file: File) => {
    if (file.type !== "application/pdf" && !file.name.toLowerCase().endsWith(".pdf")) {
      setUploadError("Vui lòng chọn tệp định dạng PDF.");
      return;
    }

    setUploadError(null);
    setResolveFeedback(null);
    setIsUploading(true);

    try {
      await documentsApi.attachPdf(document.id, file);
      const okMsg = "Đã đính kèm bản PDF đầy đủ và bắt đầu xử lý tài liệu.";
      setResolveFeedback({ type: "success", text: okMsg });
      onNotify?.("success", okMsg);
      onPdfAttached?.();
    } catch (err: unknown) {
      const message =
        err instanceof Error
          ? err.message
          : "Không thể tải lên tệp PDF. Vui lòng thử lại.";
      setUploadError(message);
      onNotify?.("error", message);
    } finally {
      setIsUploading(false);
    }
  };

  const handleAutoResolvePdf = async () => {
    if (isResolvingPdf || isUploading) return;
    setIsResolvingPdf(true);
    setUploadError(null);
    setResolveFeedback(null);

    try {
      const res = await documentsApi.resolveDocumentPdf(document.id);
      if (res.resolved) {
        const msg =
          res.message || "Đã tìm thấy và tải xuống bản PDF miễn phí. Hệ thống đang xử lý tài liệu.";
        setResolveFeedback({ type: "success", text: msg });
        onNotify?.("success", msg);
        onPdfAttached?.();
      } else {
        const msg =
          res.message ||
          "Không tìm thấy bản PDF Open Access miễn phí. Bạn có thể tải tệp PDF thủ công.";
        setResolveFeedback({ type: "warning", text: msg });
        onNotify?.("warning", msg);
      }
    } catch (err: unknown) {
      const message =
        err instanceof Error
          ? err.message
          : "Không thể tự động tìm bản PDF miễn phí lúc này.";
      setResolveFeedback({ type: "error", text: message });
      onNotify?.("error", message);
    } finally {
      setIsResolvingPdf(false);
    }
  };

  const handleFileInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      handleProcessFile(file);
    }
    // Reset input value to allow selecting the same file again if needed
    e.target.value = "";
  };

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragOver(true);
  };

  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragOver(false);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragOver(false);

    const file = e.dataTransfer.files?.[0];
    if (file) {
      handleProcessFile(file);
    }
  };

  return (
    <div className="flex-1 w-full h-full overflow-y-auto bg-[#faf8f4] dark:bg-[#141311] p-6 sm:p-10 flex justify-center">
      <div className="w-full max-w-3xl flex flex-col space-y-8 my-auto py-6">
        {/* Academic Metadata Header */}
        <header className="space-y-4 border-b border-zinc-200/80 dark:border-zinc-800 pb-6">
          <div className="flex items-center gap-2">
            <span className="text-zinc-600 dark:text-zinc-400 bg-zinc-100 dark:bg-zinc-800 text-xs font-medium px-2 py-0.5 rounded">
              Tóm tắt
            </span>
            {document.parsed_metadata?.venue && (
              <span className="text-zinc-500 dark:text-zinc-400 text-xs truncate max-w-md">
                {document.parsed_metadata.venue}
              </span>
            )}
          </div>

          <h2 className="font-serif font-medium text-xl sm:text-2xl text-zinc-900 dark:text-zinc-100 tracking-tight leading-snug">
            {title}
          </h2>

          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-zinc-600 dark:text-zinc-400">
            {authorsText && <span>{authorsText}</span>}
            {authorsText && publicationYear && <span>•</span>}
            {publicationYear && <span>{publicationYear}</span>}
          </div>

          {/* External Citation Links */}
          {(doiUrl || arxivUrl) && (
            <div className="flex items-center gap-3 pt-1">
              {doiUrl && (
                <a
                  href={doiUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 text-xs text-primary dark:text-primary-foreground/80 hover:underline"
                >
                  <ExternalLink className="w-3.5 h-3.5" />
                  <span>DOI</span>
                </a>
              )}
              {arxivUrl && (
                <a
                  href={arxivUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 text-xs text-primary dark:text-primary-foreground/80 hover:underline"
                >
                  <ExternalLink className="w-3.5 h-3.5" />
                  <span>arXiv</span>
                </a>
              )}
            </div>
          )}
        </header>

        {/* Abstract Content Block */}
        <section className="space-y-3">
          {isImportingOrProcessing && (
            <div
              data-testid="pdf-import-progress"
              role="status"
              className="rounded-xl border border-[#c15f3e]/30 dark:border-[#c15f3e]/40 bg-[#c15f3e]/5 dark:bg-[#c15f3e]/10 p-4 space-y-3"
            >
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-2.5 min-w-0">
                  <Loader2 className="w-4 h-4 animate-spin shrink-0 text-[#c15f3e]" />
                  <span className="text-xs font-medium text-ink dark:text-zinc-100">
                    {importStatusMessage}
                  </span>
                </div>
                <span className="text-[11px] font-mono tabular-nums text-[#c15f3e] shrink-0">
                  {importProgressValue}%
                </span>
              </div>

              <div
                role="progressbar"
                aria-label="Tiến trình nhập bản PDF"
                aria-valuenow={importProgressValue}
                aria-valuemin={0}
                aria-valuemax={100}
                className="h-1.5 w-full rounded-full bg-black/10 dark:bg-white/10 overflow-hidden"
              >
                <div
                  className="h-full rounded-full bg-gradient-to-r from-[#c15f3e] to-amber-500 transition-all duration-500 animate-pulse"
                  style={{ width: `${importProgressValue}%` }}
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 pt-0.5">
                {importStages.map((stageLabel, idx) => {
                  const isDone = idx < importStageIndex;
                  const isActive = idx === importStageIndex;
                  return (
                    <div
                      key={stageLabel}
                      className={cn(
                        "flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[11px] border",
                        isActive
                          ? "border-[#c15f3e]/40 bg-white/80 dark:bg-[#1f1d1a] text-ink dark:text-zinc-100 font-medium"
                          : isDone
                            ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
                            : "border-black/5 dark:border-white/5 bg-black/[0.02] dark:bg-white/[0.02] text-zinc-500 dark:text-zinc-400"
                      )}
                    >
                      {isDone ? (
                        <CheckCircle2 className="w-3 h-3 shrink-0 text-emerald-500" />
                      ) : isActive ? (
                        <Loader2 className="w-3 h-3 shrink-0 animate-spin text-[#c15f3e]" />
                      ) : (
                        <span className="w-1.5 h-1.5 rounded-full bg-zinc-400/60 shrink-0 ml-0.5" />
                      )}
                      <span className="truncate">{stageLabel}</span>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-xs font-medium uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
              Tóm tắt bài báo
            </h3>
            {!isImportingOrProcessing && (
              <button
                type="button"
                onClick={handleAutoResolvePdf}
                disabled={isResolvingPdf || isUploading}
                title="Tự động tra cứu bản PDF miễn phí từ arXiv, OpenAlex hoặc Exa"
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-[#c15f3e] hover:bg-[#a94f32] text-white shadow-2xs transition-colors cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
              >
                <Search className="w-3.5 h-3.5" />
                <span>Tự động tìm bản PDF miễn phí</span>
              </button>
            )}
          </div>

          {resolveFeedback && (
            <div
              role="status"
              className={cn(
                "flex items-center gap-2 p-3 rounded-lg border text-xs",
                resolveFeedback.type === "success" &&
                  "bg-emerald-50/80 dark:bg-emerald-950/30 border-emerald-300 dark:border-emerald-800 text-emerald-800 dark:text-emerald-200",
                resolveFeedback.type === "warning" &&
                  "bg-amber-50/80 dark:bg-amber-950/30 border-amber-300 dark:border-amber-800 text-amber-800 dark:text-amber-200",
                resolveFeedback.type === "error" &&
                  "bg-red-50/80 dark:bg-red-950/30 border-red-300 dark:border-red-800 text-red-800 dark:text-red-200"
              )}
            >
              {resolveFeedback.type === "success" ? (
                <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
              ) : (
                <AlertCircle className="w-4 h-4 shrink-0" />
              )}
              <span>{resolveFeedback.text}</span>
            </div>
          )}

          <div className="text-ink/80 dark:text-zinc-300 leading-relaxed font-sans text-sm bg-white dark:bg-[#1a1917] p-6 rounded-lg border border-zinc-200/60 dark:border-zinc-800/80 shadow-sm whitespace-pre-line">
            {abstractText}
          </div>
        </section>

        {/* Attachment Upload Area — hidden while PDF is actively importing/downloading/uploading */}
        {!isImportingOrProcessing && (
          <section className="space-y-3">
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,application/pdf"
              className="hidden"
              data-testid="pdf-upload-input"
              onChange={handleFileInputChange}
              disabled={isUploading}
            />

            <div
              data-testid="pdf-dropzone"
              onClick={() => !isUploading && fileInputRef.current?.click()}
              onDragOver={handleDragOver}
              onDragLeave={handleDragLeave}
              onDrop={handleDrop}
              className={cn(
                "border-2 border-dashed rounded-lg p-6 sm:p-8 text-center transition-colors cursor-pointer flex flex-col items-center justify-center space-y-3",
                isDragOver
                  ? "border-primary bg-primary/5 dark:bg-primary/10"
                  : "border-zinc-300 dark:border-zinc-700 bg-white/50 dark:bg-[#1a1917]/50 hover:border-zinc-400 dark:hover:border-zinc-500",
                isUploading && "pointer-events-none opacity-80"
              )}
            >
              <div className="w-10 h-10 rounded-full bg-zinc-100 dark:bg-zinc-800 flex items-center justify-center text-zinc-600 dark:text-zinc-300">
                <Upload className="w-5 h-5" />
              </div>
              <div className="space-y-1">
                <p className="text-sm font-medium text-zinc-800 dark:text-zinc-200">
                  Đính kèm bản PDF đầy đủ
                </p>
                <p className="text-xs text-zinc-500 dark:text-zinc-400">
                  Kéo thả hoặc nhấn để chọn tệp PDF
                </p>
              </div>
            </div>

            {uploadError && (
              <div className="flex items-center gap-2 text-xs text-amber-600 dark:text-amber-500 pt-1">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{uploadError}</span>
              </div>
            )}
          </section>
        )}
      </div>
    </div>
  );
}
