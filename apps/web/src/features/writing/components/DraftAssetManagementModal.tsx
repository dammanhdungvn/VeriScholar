import { useState, useEffect, useRef } from "react";
import {
  X,
  UploadCloud,
  Image as ImageIcon,
  FileText,
  BookOpen,
  FolderOpen,
  FolderUp,
  Copy,
  Check,
  Loader2,
  AlertCircle,
} from "lucide-react";
import { draftsApi } from "../api/draftsApi";
import type { DraftAsset, CreateDraftAssetRequest } from "../types";
import { useWritingStore } from "../stores/useWritingStore";
import {
  formatBytes,
  generateLatexSnippet,
  validateRepoUploadFiles,
  type RepoUploadEntry,
} from "../lib/assetUtils";
import { cn } from "@/lib/utils";

interface DraftAssetManagementModalProps {
  isOpen?: boolean;
  onClose?: () => void;
  draftId?: string;
  onInsertLatex?: (snippet: string) => void;
}

type FilterCategory = "all" | "image" | "tex" | "bibtex" | "other";

function inferAssetType(filename: string): CreateDraftAssetRequest["asset_type"] {
  const lower = filename.toLowerCase();
  if (lower.endsWith(".zip")) return "archive";
  if (
    lower.endsWith(".png") ||
    lower.endsWith(".jpg") ||
    lower.endsWith(".jpeg") ||
    lower.endsWith(".webp")
  ) {
    return "image";
  }
  if (lower.endsWith(".bib")) return "bibtex";
  if (lower.endsWith(".cls") || lower.endsWith(".sty") || lower.endsWith(".bst")) {
    return "style";
  }
  return "supplementary";
}

function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = reader.result as string;
      const base64 = result.includes(",") ? result.split(",")[1] : result;
      resolve(base64);
    };
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

async function readAllDirectoryEntries(
  dirReader: FileSystemDirectoryReader
): Promise<FileSystemEntry[]> {
  const entries: FileSystemEntry[] = [];
  while (true) {
    const batch = await new Promise<FileSystemEntry[]>((resolve, reject) => {
      dirReader.readEntries(resolve, reject);
    });
    if (batch.length === 0) break;
    entries.push(...batch);
  }
  return entries;
}

async function walkFileSystemEntry(entry: FileSystemEntry): Promise<RepoUploadEntry[]> {
  if (entry.isFile) {
    const fileEntry = entry as FileSystemFileEntry;
    const file = await new Promise<File>((resolve, reject) => {
      fileEntry.file(resolve, reject);
    });
    const relpath = entry.fullPath.replace(/^\/+/, "") || file.name;
    return [{ file, relpath }];
  }
  if (entry.isDirectory) {
    const dirEntry = entry as FileSystemDirectoryEntry;
    const childEntries = await readAllDirectoryEntries(dirEntry.createReader());
    const nested = await Promise.all(childEntries.map(walkFileSystemEntry));
    return nested.flat();
  }
  return [];
}

async function collectDroppedEntries(dataTransfer: DataTransfer): Promise<RepoUploadEntry[]> {
  const items = Array.from(dataTransfer.items || []);
  const fsEntries = items
    .map((item) => item.webkitGetAsEntry?.())
    .filter((entry): entry is FileSystemEntry => Boolean(entry));

  if (fsEntries.length > 0) {
    const collected = await Promise.all(fsEntries.map(walkFileSystemEntry));
    return collected.flat();
  }

  return Array.from(dataTransfer.files || []).map((file) => ({
    file,
    relpath: (file as File & { webkitRelativePath?: string }).webkitRelativePath || file.name,
  }));
}

export function DraftAssetManagementModal({
  isOpen: propIsOpen,
  onClose: propOnClose,
  draftId: propDraftId,
}: DraftAssetManagementModalProps) {
  const {
    activeDraftId,
    isAssetModalOpen,
    closeAssetModal,
    bumpAssetsVersion,
  } = useWritingStore();

  const isOpen = propIsOpen ?? isAssetModalOpen;
  const onClose = propOnClose ?? closeAssetModal;
  const effectiveDraftId = propDraftId ?? activeDraftId;

  const [assets, setAssets] = useState<DraftAsset[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [filterCategory, setFilterCategory] = useState<FilterCategory>("all");
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const folderInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!isOpen || !effectiveDraftId) return;

    let isMounted = true;
    async function loadAssets() {
      setIsLoading(true);
      setErrorMessage(null);
      try {
        const res = await draftsApi.listAssets(effectiveDraftId!);
        if (isMounted) {
          setAssets(res.items || []);
        }
      } catch (err) {
        if (isMounted) {
          console.error("Failed to list draft assets:", err);
          setErrorMessage("Không thể tải danh sách tệp dự án. Vui lòng thử lại.");
        }
      } finally {
        if (isMounted) {
          setIsLoading(false);
        }
      }
    }

    loadAssets();
    return () => {
      isMounted = false;
    };
  }, [isOpen, effectiveDraftId]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && isOpen) {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const mergeUploadedAssets = (responses: DraftAsset[]) => {
    const flattened: DraftAsset[] = [];
    for (const res of responses) {
      if (res.created_items && res.created_items.length > 0) {
        flattened.push(...res.created_items);
      } else {
        flattened.push(res);
      }
    }
    setAssets((prev) => {
      const byFilename = new Map(prev.map((item) => [item.filename, item]));
      for (const item of flattened) {
        byFilename.set(item.filename, item);
      }
      return Array.from(byFilename.values());
    });
  };

  const handleUploadEntries = async (rawEntries: RepoUploadEntry[]) => {
    if (!effectiveDraftId) {
      setErrorMessage("Vui lòng chọn hoặc lưu bản thảo trước khi tải tài nguyên lên.");
      return;
    }

    const { accepted, rejected } = validateRepoUploadFiles(rawEntries);
    if (rejected.length > 0) {
      const preview = rejected
        .slice(0, 3)
        .map((r) => `${r.relpath} (${r.reason})`)
        .join("; ");
      const suffix = rejected.length > 3 ? ` và ${rejected.length - 3} tệp khác` : "";
      setErrorMessage(`Từ chối tải lên vì chứa tệp không được LaTeX hỗ trợ: ${preview}${suffix}.`);
      return;
    }

    if (accepted.length === 0) {
      setErrorMessage("Không tìm thấy tệp LaTeX hợp lệ trong lựa chọn của bạn.");
      return;
    }

    setIsUploading(true);
    setErrorMessage(null);
    try {
      const uploadedItems: DraftAsset[] = [];
      const chunkSize = 4;
      for (let i = 0; i < accepted.length; i += chunkSize) {
        const chunk = accepted.slice(i, i + chunkSize);
        const batchResults = await Promise.all(
          chunk.map(async ({ file, relpath }) => {
            const base64 = await fileToBase64(file);
            const assetType = inferAssetType(relpath);
            const payload: CreateDraftAssetRequest = {
              asset_type: assetType,
              filename: relpath,
              content_base64: base64,
            };
            return draftsApi.createAsset(effectiveDraftId, payload);
          })
        );
        uploadedItems.push(...batchResults);
      }

      mergeUploadedAssets(uploadedItems);
      bumpAssetsVersion();
    } catch (err) {
      console.error("Failed to upload draft assets:", err);
      const errDetail =
        (err as { response?: { data?: { error?: { message?: string } } } })?.response?.data?.error
          ?.message || "Tải lên thất bại. Vui lòng kiểm tra định dạng hoặc giới hạn dung lượng (tối đa 10MB).";
      setErrorMessage(errDetail);
    } finally {
      setIsUploading(false);
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const fileList = e.target.files;
    if (fileList && fileList.length > 0) {
      const entries: RepoUploadEntry[] = Array.from(fileList).map((file) => ({
        file,
        relpath: (file as File & { webkitRelativePath?: string }).webkitRelativePath || file.name,
      }));
      void handleUploadEntries(entries);
    }
    e.target.value = "";
  };

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = async (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    const entries = await collectDroppedEntries(e.dataTransfer);
    if (entries.length > 0) {
      await handleUploadEntries(entries);
    }
  };

  const handleCopyText = async (key: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      // Fallback ignored in jsdom
    }
    setCopiedKey(key);
    setTimeout(() => setCopiedKey(null), 1800);
  };

  const filteredAssets = assets.filter((asset) => {
    if (filterCategory === "all") return true;
    const ext = asset.filename.split(".").pop()?.toLowerCase() || "";
    if (filterCategory === "image") {
      return ["png", "jpg", "jpeg", "webp", "eps"].includes(ext) || asset.asset_type === "image";
    }
    if (filterCategory === "tex") {
      return ext === "tex";
    }
    if (filterCategory === "bibtex") {
      return ext === "bib" || asset.asset_type === "bibtex";
    }
    if (filterCategory === "other") {
      return ["cls", "sty", "bst", "pdf"].includes(ext);
    }
    return true;
  });

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-xs animate-in fade-in duration-150"
      role="dialog"
      aria-modal="true"
      aria-label="Quản lý tệp & thư mục dự án LaTeX"
      data-testid="draft-assets-modal"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="w-full max-w-2xl bg-[#fbfaf8] dark:bg-[#191816] border border-[#dad4c8] dark:border-[#32302c] rounded-2xl shadow-xl overflow-hidden flex flex-col max-h-[85vh] animate-in zoom-in-95 duration-150">
        {/* Header */}
        <div className="px-5 py-3.5 border-b border-[#dad4c8] dark:border-[#32302c] flex items-center justify-between bg-[#fbf9f5] dark:bg-[#1f1e1b]">
          <div className="flex items-center gap-2.5">
            <div className="w-7 h-7 rounded-lg bg-[#f3eae5] dark:bg-[#2a2320] flex items-center justify-center text-[#c15f3e]">
              <FolderOpen className="w-4 h-4" />
            </div>
            <h2 className="text-sm font-semibold font-sans text-ink dark:text-zinc-100">
              Project Files & Assets
            </h2>
            {assets.length > 0 && (
              <span className="text-[11px] font-mono px-2 py-0.5 rounded-full bg-[#ece8df] dark:bg-[#2a2723] text-muted dark:text-zinc-400">
                {assets.length} tệp
              </span>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            className="w-7 h-7 rounded-lg flex items-center justify-center text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-100 hover:bg-[#ece8df] dark:hover:bg-[#2a2723] transition-colors cursor-pointer"
            title="Đóng"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {errorMessage && (
            <div className="flex items-start gap-2.5 px-3.5 py-2.5 rounded-xl bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-900/50 text-red-700 dark:text-red-300 text-xs font-sans">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span className="flex-1 leading-relaxed">{errorMessage}</span>
              <button
                type="button"
                onClick={() => setErrorMessage(null)}
                className="text-red-500 hover:text-red-700 cursor-pointer"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          )}

          {/* Upload Dropzone + Folder Picker */}
          <div
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={(e) => void handleDrop(e)}
            data-testid="asset-dropzone"
            className={cn(
              "relative rounded-xl border-2 border-dashed transition-all p-5 flex flex-col items-center justify-center text-center",
              isDragging
                ? "border-[#c15f3e] bg-[#f8f3f0] dark:bg-[#2a201c]"
                : "border-[#dad4c8] dark:border-[#32302c] hover:border-[#c15f3e]/60 bg-[#fdfcfa] dark:bg-[#1d1c19]"
            )}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".png,.jpg,.jpeg,.webp,.pdf,.eps,.bib,.cls,.sty,.tex,.bst,.zip"
              multiple
              onChange={handleFileChange}
              className="sr-only"
              data-testid="asset-file-input"
              aria-label="Chọn tệp hoặc gói .zip tải lên"
            />
            <input
              ref={folderInputRef}
              type="file"
              multiple
              {...({ webkitdirectory: "", directory: "" } as Record<string, string>)}
              onChange={handleFileChange}
              className="sr-only"
              data-testid="asset-folder-input"
              aria-label="Chọn thư mục dự án tải lên"
            />

            <div className="w-10 h-10 rounded-full bg-[#f3eae5] dark:bg-[#2a2320] flex items-center justify-center text-[#c15f3e] mb-2.5">
              {isUploading ? (
                <Loader2 className="w-5 h-5 animate-spin" />
              ) : (
                <UploadCloud className="w-5 h-5" />
              )}
            </div>
            <p className="text-xs font-medium text-ink dark:text-zinc-200 mb-2">
              {isUploading
                ? "Đang kiểm tra bảo mật & lưu tài nguyên vào dự án..."
                : "Kéo thả tệp, thư mục hoặc gói nén .zip vào đây"}
            </p>
            <div className="flex flex-wrap items-center justify-center gap-2 mb-2">
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                disabled={isUploading}
                className="px-3 py-1.5 rounded-lg text-xs font-medium bg-[#ece8df] hover:bg-[#e2ddd1] dark:bg-[#2a2723] dark:hover:bg-[#34302b] text-ink dark:text-zinc-200 transition-colors cursor-pointer disabled:opacity-50"
              >
                Select Files / .zip
              </button>
              <button
                type="button"
                onClick={() => folderInputRef.current?.click()}
                disabled={isUploading}
                className="px-3 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 bg-[#ece8df] hover:bg-[#e2ddd1] dark:bg-[#2a2723] dark:hover:bg-[#34302b] text-ink dark:text-zinc-200 transition-colors cursor-pointer disabled:opacity-50"
                title="Chọn cả thư mục — hệ thống sẽ kiểm tra từng tệp bên trong"
              >
                <FolderUp className="w-3.5 h-3.5 text-[#c15f3e]" />
                <span>Select Folder</span>
              </button>
            </div>
            <p className="text-[11px] text-muted dark:text-zinc-500">
              Chỉ hỗ trợ tệp LaTeX hợp lệ (.tex, .bib, .cls, .sty, .bst, .png, .jpg, .webp, .pdf, .eps) và .zip giải nén tự động.
            </p>
          </div>

          {/* Filter Bar & Asset List */}
          {assets.length > 0 && (
            <>
              <div className="flex items-center justify-between gap-2 border-b border-[#ece8df] dark:border-[#2a2824] pb-2">
                <div className="flex items-center gap-1 flex-wrap">
                  {(
                    [
                      { id: "all", label: "All" },
                      { id: "image", label: "Images" },
                      { id: "tex", label: "LaTeX (.tex)" },
                      { id: "bibtex", label: "BibTeX" },
                      { id: "other", label: "Styles & PDF" },
                    ] as const
                  ).map((tab) => (
                    <button
                      key={tab.id}
                      type="button"
                      onClick={() => setFilterCategory(tab.id)}
                      className={cn(
                        "px-2.5 py-1 rounded-md text-[11px] font-medium transition-colors cursor-pointer",
                        filterCategory === tab.id
                          ? "bg-[#ece8df] dark:bg-[#2a2723] text-ink dark:text-zinc-100"
                          : "text-muted dark:text-zinc-400 hover:text-ink dark:hover:text-zinc-200"
                      )}
                    >
                      {tab.label}
                    </button>
                  ))}
                </div>
                <span className="text-[11px] text-muted dark:text-zinc-500 font-sans">
                  {filteredAssets.length} / {assets.length} tệp
                </span>
              </div>

              {isLoading ? (
                <div className="py-10 flex items-center justify-center gap-2 text-xs text-muted dark:text-zinc-400">
                  <Loader2 className="w-4 h-4 animate-spin text-[#c15f3e]" />
                  <span>Đang tải danh sách tệp dự án...</span>
                </div>
              ) : (
                <div className="space-y-2" data-testid="asset-list-container">
                  {filteredAssets.map((asset) => {
                    const ext = asset.filename.split(".").pop()?.toLowerCase() || "";
                    const isImg =
                      ["png", "jpg", "jpeg", "webp", "eps"].includes(ext) ||
                      asset.asset_type === "image";
                    const isBib = ext === "bib" || asset.asset_type === "bibtex";
                    const isCopiedPath = copiedKey === `path:${asset.id}`;
                    const isCopiedSnippet = copiedKey === `latex:${asset.id}`;

                    return (
                      <div
                        key={asset.id}
                        data-testid="asset-item-card"
                        className="group p-3 rounded-xl bg-white dark:bg-[#21201d] border border-[#e6e1d8] dark:border-[#32302c] hover:border-[#c15f3e]/40 transition-all flex items-center justify-between gap-3"
                      >
                        <div className="flex items-center gap-3 min-w-0">
                          <div className="w-8 h-8 rounded-lg bg-[#fbf9f5] dark:bg-[#2a2723] border border-[#ece8df] dark:border-[#35322e] flex items-center justify-center shrink-0">
                            {isImg ? (
                              <ImageIcon className="w-4 h-4 text-[#c15f3e]" />
                            ) : isBib ? (
                              <BookOpen className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
                            ) : (
                              <FileText className="w-4 h-4 text-sky-600 dark:text-sky-400" />
                            )}
                          </div>
                          <div className="min-w-0">
                            <div className="flex items-center gap-2">
                              <span className="text-xs font-mono font-medium text-ink dark:text-zinc-100 truncate">
                                {asset.filename}
                              </span>
                              <span className="text-[10px] font-mono text-muted dark:text-zinc-500 shrink-0">
                                {formatBytes(asset.file_size_bytes)}
                              </span>
                            </div>
                          </div>
                        </div>

                        <div className="flex items-center gap-1.5 shrink-0">
                          <button
                            type="button"
                            onClick={() => void handleCopyText(`path:${asset.id}`, asset.filename)}
                            className="px-2.5 py-1.5 rounded-lg text-[11px] font-medium border border-[#dad4c8] dark:border-[#3a3834] text-ink dark:text-zinc-300 hover:bg-[#f2efe8] dark:hover:bg-[#2a2723] transition-colors flex items-center gap-1.5 cursor-pointer"
                            title="Sao chép đường dẫn tương đối để tự chèn khi cần"
                          >
                            {isCopiedPath ? (
                              <>
                                <Check className="w-3 h-3 text-emerald-600 dark:text-emerald-400" />
                                <span className="text-emerald-600 dark:text-emerald-400">Copied</span>
                              </>
                            ) : (
                              <>
                                <Copy className="w-3 h-3 text-muted dark:text-zinc-400" />
                                <span>Copy path</span>
                              </>
                            )}
                          </button>

                          <button
                            type="button"
                            data-testid="copy-latex-btn"
                            onClick={() =>
                              void handleCopyText(`latex:${asset.id}`, generateLatexSnippet(asset))
                            }
                            className="px-2.5 py-1.5 rounded-lg text-[11px] font-medium border border-[#dad4c8] dark:border-[#3a3834] text-ink dark:text-zinc-300 hover:bg-[#f2efe8] dark:hover:bg-[#2a2723] transition-colors flex items-center gap-1.5 cursor-pointer"
                            title="Sao chép đoạn mã gợi ý LaTeX vào clipboard"
                          >
                            {isCopiedSnippet ? (
                              <>
                                <Check className="w-3 h-3 text-emerald-600 dark:text-emerald-400" />
                                <span className="text-emerald-600 dark:text-emerald-400">Copied</span>
                              </>
                            ) : (
                              <>
                                <Copy className="w-3 h-3 text-muted dark:text-zinc-400" />
                                <span>Copy LaTeX</span>
                              </>
                            )}
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </>
          )}
        </div>

        {/* Footer */}
        <div className="px-5 py-3 border-t border-[#dad4c8] dark:border-[#32302c] bg-[#fbf9f5] dark:bg-[#1f1e1b] flex items-center justify-between text-[11px] text-muted dark:text-zinc-500">
          <span>Cấu trúc thư mục dự án được bảo toàn để biên dịch LaTeX trực tiếp.</span>
          <button
            type="button"
            onClick={onClose}
            className="px-3 py-1 rounded-md border border-[#dad4c8] dark:border-[#32302c] text-ink dark:text-zinc-300 hover:bg-[#ece8df] dark:hover:bg-[#2a2723] font-medium transition-colors cursor-pointer"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
