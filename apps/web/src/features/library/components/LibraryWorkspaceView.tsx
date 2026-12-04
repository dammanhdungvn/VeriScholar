import { useState, useMemo, useRef, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import {
  Library,
  Search,
  LayoutGrid,
  List as ListIcon,
  Share2,
  Network,
  Plus,
  Star,
  FileText,
  Folder,
  FolderPlus,
  FolderInput,
  ArrowLeft,
  Pencil,
  ChevronLeft,
  ChevronRight,
  BookOpen,
  Trash2,
} from "lucide-react";
import { documentsApi } from "@/features/documents/api/documentsApi";
import {
  useDocumentsList,
  useDeleteDocumentMutation,
} from "@/features/documents/hooks/useDocumentQueries";
import type { DocumentListItem } from "@/types/document";
import { FolderCard } from "./FolderCard";
import { CreateFolderModal } from "./CreateFolderModal";
import { RenameFolderModal } from "./RenameFolderModal";
import { MoveToFolderModal } from "./MoveToFolderModal";
import {
  useFoldersListQuery,
  useDeleteFolderMutation,
} from "../hooks/useFolderQueries";
import type { FolderItem } from "../types";
import { useDocumentIngestion } from "@/features/dashboard/hooks/useDocumentIngestion";
import { DashboardAmbientBackground } from "@/features/dashboard/components/DashboardAmbientBackground";
import { ConfirmModal } from "@/components/shared/ConfirmModal";
import { cn } from "@/lib/utils";

interface LibraryWorkspaceViewProps {
  onSelectDocument?: (doc: DocumentListItem) => void;
}

export type LibraryFilterTab = "all" | "folders";
type ViewLayout = "grid" | "list";

export function LibraryWorkspaceView({ onSelectDocument }: LibraryWorkspaceViewProps) {
  const navigate = useNavigate();
  const [activeTab, setActiveTab] = useState<LibraryFilterTab>("all");
  const [isStarredOnly, setIsStarredOnly] = useState(false);
  const [viewLayout, setViewLayout] = useState<ViewLayout>(() => {
    try {
      const saved = localStorage.getItem("verischolar:library:layout");
      if (saved === "grid" || saved === "list") return saved;
    } catch {}
    return "list";
  });
  const [searchQuery, setSearchQuery] = useState("");
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState<number>(15);
  const [selectedFolderId, setSelectedFolderId] = useState<string | null>(null);

  // Reset pagination on tab, folder, or star filter change
  useEffect(() => {
    setCurrentPage(1);
  }, [activeTab, selectedFolderId, isStarredOnly]);

  // Modals state
  const [isCreateFolderOpen, setIsCreateFolderOpen] = useState(false);
  const [renameFolderTarget, setRenameFolderTarget] = useState<FolderItem | null>(null);
  const [moveDocTarget, setMoveDocTarget] = useState<DocumentListItem | null>(null);
  const [pendingDeleteDoc, setPendingDeleteDoc] = useState<DocumentListItem | null>(null);
  const [pendingDeleteFolder, setPendingDeleteFolder] = useState<FolderItem | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const { ingest } = useDocumentIngestion();

  // Folders list query
  const { data: folders = [], refetch: refetchFolders } = useFoldersListQuery();
  const deleteFolderMutation = useDeleteFolderMutation();

  const {
    data: paginatedData,
    refetch,
  } = useDocumentsList({
    star: true,
    is_starred: activeTab === "all" && isStarredOnly ? true : undefined,
    page: currentPage,
    per_page: pageSize,
    folder_id: activeTab === "folders" && selectedFolderId ? selectedFolderId : undefined,
  });

  const deleteMutation = useDeleteDocumentMutation();

  const rawDocuments = useMemo(() => paginatedData?.data || [], [paginatedData]);
  const meta = paginatedData?.meta;
  const totalPages = meta?.total_pages ?? Math.max(1, Math.ceil((meta?.total ?? rawDocuments.length) / pageSize));

  const selectedFolder = useMemo(
    () => folders.find((f) => f.id === selectedFolderId) || null,
    [folders, selectedFolderId]
  );

  // Filter based on active tab and search query - strict persistence for My Library
  const documents = useMemo(() => {
    let result = rawDocuments.filter((d) =>
      Boolean(d.is_persistent || d.starred_at || d.is_starred || d.folder_id)
    );

    if (activeTab === "all" && isStarredOnly) {
      result = result.filter((d) => Boolean(d.starred_at || d.is_starred));
    } else if (activeTab === "folders" && selectedFolderId) {
      result = result.filter((d) => d.folder_id === selectedFolderId);
    }

    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      result = result.filter(
        (d) =>
          (d.title ? d.title.toLowerCase().includes(q) : false) ||
          d.filename.toLowerCase().includes(q) ||
          (d.authors ? d.authors.some((a) => a.toLowerCase().includes(q)) : false)
      );
    }

    return result;
  }, [rawDocuments, activeTab, isStarredOnly, selectedFolderId, searchQuery]);

  const handleToggleStar = async (doc: DocumentListItem, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await documentsApi.toggleStarDocument(doc.id);
      await refetch();
    } catch (err) {
      console.warn("Failed to toggle star:", err);
    }
  };

  const handleDeleteFolder = (folder: FolderItem) => {
    setPendingDeleteFolder(folder);
  };

  const confirmDeleteFolder = async () => {
    if (!pendingDeleteFolder) return;
    try {
      await deleteFolderMutation.mutateAsync(pendingDeleteFolder.id);
      if (selectedFolderId === pendingDeleteFolder.id) {
        setSelectedFolderId(null);
      }
      setPendingDeleteFolder(null);
    } catch (err) {
      console.warn("Failed to delete folder:", err);
    }
  };

  const handleUploadClick = () => {
    fileInputRef.current?.click();
  };

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      try {
        await documentsApi.uploadDocument(
          file,
          undefined,
          true,
          undefined,
          undefined,
          selectedFolderId || undefined
        );
        refetch();
      } catch (err) {
        console.warn("Direct library upload failed, falling back to ingestion:", err);
        await ingest(file);
        refetch();
      }
    }
  };

  const handleDelete = (docId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    const targetDoc = rawDocuments.find((doc) => doc.id === docId);
    setPendingDeleteDoc(
      targetDoc ?? ({ id: docId, title: "", filename: "" } as DocumentListItem)
    );
  };

  const confirmDeleteDoc = async () => {
    if (!pendingDeleteDoc) return;
    try {
      await deleteMutation.mutateAsync(pendingDeleteDoc.id);
      setPendingDeleteDoc(null);
    } catch (err) {
      console.warn("Failed to delete document:", err);
    }
  };

  const getPageNumbers = (current: number, total: number): (number | "...")[] => {
    if (total <= 7) {
      return Array.from({ length: Math.max(1, total) }, (_, i) => i + 1);
    }
    const pages: (number | "...")[] = [1];
    const start = Math.max(2, current - 1);
    const end = Math.min(total - 1, current + 1);

    if (start > 2) {
      pages.push("...");
    }
    for (let i = start; i <= end; i++) {
      pages.push(i);
    }
    if (end < total - 1) {
      pages.push("...");
    }
    pages.push(total);
    return pages;
  };

  const renderPagination = () => {
    if (documents.length === 0 || (meta?.total ?? 0) === 0) return null;

    return (
      <div
        data-testid="library-pagination-bar"
        className="flex flex-wrap items-center justify-between gap-4 pt-4 border-t border-[#ece8df] dark:border-[#282622]"
      >
        <div className="flex items-center gap-3">
          <span className="text-xs text-muted dark:text-zinc-400 font-sans tabular-nums">
            Page {currentPage} / {totalPages}
          </span>
          <div className="flex items-center gap-1.5 pl-2 border-l border-[#ece8df] dark:border-[#282622]">
            <label htmlFor="library-page-size-select" className="text-xs text-muted dark:text-zinc-400">
              Per page:
            </label>
            <select
              id="library-page-size-select"
              data-testid="page-size-selector"
              aria-label="Items per page"
              value={pageSize}
              onChange={(e) => {
                setPageSize(Number(e.target.value));
                setCurrentPage(1);
              }}
              className="h-7 px-2 text-xs rounded-lg border border-[#e2dcd2] dark:border-[#302d28] bg-white dark:bg-[#201e1a] text-ink dark:text-zinc-200 outline-none focus:border-[#c15f3e] transition-colors cursor-pointer"
            >
              <option value={15}>15</option>
              <option value={30}>30</option>
              <option value={50}>50</option>
              <option value={100}>100</option>
            </select>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            data-testid="library-pagination-prev"
            disabled={currentPage <= 1}
            onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
            className="h-8 px-2.5 rounded-lg border border-[#e2dcd2] dark:border-[#302d28] text-xs font-medium text-ink dark:text-zinc-200 disabled:opacity-40 disabled:cursor-not-allowed hover:bg-[#ece8df] dark:hover:bg-[#282622] transition-colors cursor-pointer flex items-center gap-1"
          >
            <ChevronLeft className="w-3.5 h-3.5" />
            <span>Prev</span>
          </button>

          <div className="flex items-center gap-1">
            {getPageNumbers(currentPage, totalPages).map((p, idx) =>
              p === "..." ? (
                <span
                  key={`ellipsis-${idx}`}
                  className="px-2 text-xs text-muted dark:text-zinc-500"
                >
                  …
                </span>
              ) : (
                <button
                  key={`page-${p}`}
                  type="button"
                  data-testid={`library-page-btn-${p}`}
                  onClick={() => setCurrentPage(p)}
                  className={cn(
                    "min-w-8 h-8 px-2 rounded-lg text-xs font-medium transition-colors cursor-pointer flex items-center justify-center",
                    currentPage === p
                      ? "bg-[#c15f3e] text-white shadow-xs font-semibold"
                      : "border border-[#e2dcd2] dark:border-[#302d28] text-ink dark:text-zinc-300 hover:bg-[#ece8df] dark:hover:bg-[#282622]"
                  )}
                >
                  {p}
                </button>
              )
            )}
          </div>

          <button
            type="button"
            data-testid="library-pagination-next"
            disabled={currentPage >= totalPages}
            onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
            className="h-8 px-2.5 rounded-lg border border-[#e2dcd2] dark:border-[#302d28] text-xs font-medium text-ink dark:text-zinc-200 disabled:opacity-40 disabled:cursor-not-allowed hover:bg-[#ece8df] dark:hover:bg-[#282622] transition-colors cursor-pointer flex items-center gap-1"
          >
            <span>Next</span>
            <ChevronRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    );
  };

  return (
    <div
      data-testid="library-workspace-container"
      className="relative flex-1 flex h-full bg-[#fbf9f5] dark:bg-[#181715] overflow-hidden select-none"
    >
      {/* Cosmic Knowledge Galaxy Ambient Background */}
      <DashboardAmbientBackground isHero={true} />

      {/* Main Workspace Area */}
      <div className="relative z-10 flex-1 flex flex-col h-full min-w-0 overflow-hidden">
        {/* 1. Header Bar */}
        <header className="relative z-10 h-14 px-6 border-b border-[#e6e4dc] dark:border-[#2e2b26]/80 bg-[#faf9f5]/95 dark:bg-[#1c1b18]/90 backdrop-blur-md flex items-center justify-between shrink-0 gap-4">
        {/* Title & Stats */}
        <div className="flex items-center gap-3 shrink-0">
          <div
            data-testid="library-header-badge"
            className="w-8 h-8 rounded-lg bg-[#c15f3e]/15 dark:bg-[#c15f3e]/25 text-[#b85535] dark:text-[#dc8d73] border border-[#c15f3e]/20 dark:border-[#c15f3e]/30 shadow-2xs flex items-center justify-center"
          >
            <Library className="w-4 h-4 stroke-[2]" />
          </div>
          <div className="flex items-center gap-2">
            <h1 className="text-sm font-semibold font-anthropic-serif text-[#1f1e1d] dark:text-zinc-100">
              My Library
            </h1>
            <span className="text-[11px] font-sans tabular-nums px-2 py-0.5 rounded-full bg-[#f4f3ee] dark:bg-[#282622] text-[#5e5d59] dark:text-zinc-400 border border-[#e6e4dc] dark:border-[#33302b]">
              {meta?.total ?? rawDocuments.length}
            </span>
          </div>
        </div>

        {/* Search Bar */}
        <div className="relative flex-1 max-w-md hidden md:block">
          <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-[#87867f] dark:text-zinc-500 pointer-events-none" />
          <input
            type="text"
            placeholder="Search title, author, DOI..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full h-8 pl-8 pr-3 rounded-lg bg-white dark:bg-[#201e1a] border border-[#e6e4dc] dark:border-[#322f2a] text-xs text-[#1f1e1d] dark:text-zinc-100 placeholder:text-[#87867f] dark:placeholder:text-zinc-500 outline-none focus:border-[#c15f3e] transition-colors shadow-[0_1px_2px_rgba(31,30,29,0.03)] dark:shadow-none"
          />
        </div>

        {/* Action Controls */}
        <div className="flex items-center gap-2 shrink-0">
          {/* View Toggle */}
          <div className="flex items-center bg-[#f4f3ee] dark:bg-[#24221e] p-0.5 rounded-lg border border-[#e6e4dc] dark:border-[#302d28]">
            <button
              type="button"
              onClick={() => {
                setViewLayout("grid");
                try {
                  localStorage.setItem("verischolar:library:layout", "grid");
                } catch {}
              }}
              className={cn(
                "p-1 rounded-md transition-colors cursor-pointer",
                viewLayout === "grid"
                  ? "bg-white dark:bg-[#1a1916] text-[#c15f3e] shadow-xs"
                  : "text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-200"
              )}
              aria-label="Grid"
              title="Chế độ xem lưới"
            >
              <LayoutGrid className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={() => {
                setViewLayout("list");
                try {
                  localStorage.setItem("verischolar:library:layout", "list");
                } catch {}
              }}
              className={cn(
                "p-1 rounded-md transition-colors cursor-pointer",
                viewLayout === "list"
                  ? "bg-white dark:bg-[#1a1916] text-[#c15f3e] shadow-xs"
                  : "text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-200"
              )}
              aria-label="List"
              title="Chế độ xem danh sách"
            >
              <ListIcon className="w-3.5 h-3.5" />
            </button>
          </div>

          {/* Explore Knowledge Graph & Wiki */}
          <button
            type="button"
            onClick={() => navigate("/graph")}
            className="h-8 px-2.5 rounded-lg text-xs font-medium flex items-center gap-1.5 border border-[#e2dcd2] dark:border-[#322f2a] bg-white dark:bg-[#201e1a] text-ink dark:text-zinc-200 hover:bg-[#f5f2eb] dark:hover:bg-[#282622] transition-colors cursor-pointer"
            title="Mở Không gian Graph & Wiki"
          >
            <Network className="w-3.5 h-3.5 text-[#c15f3e]" />
            <span className="hidden sm:inline">Graph Hub →</span>
          </button>

          {/* + Upload PDF Button */}
          <button
            type="button"
            onClick={handleUploadClick}
            className="h-8 px-3 rounded-lg text-xs font-medium flex items-center gap-1.5 bg-[#c15f3e] hover:bg-[#a84f32] text-white shadow-xs transition-colors cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5 stroke-[2.5]" />
            <span>Upload PDF</span>
          </button>
          <input
            type="file"
            ref={fileInputRef}
            onChange={handleFileChange}
            accept=".pdf"
            className="hidden"
          />
        </div>
      </header>

      {/* 2. Filter Tabs Ribbon */}
      <div className="relative z-10 px-6 py-2 border-b border-[#e8e4dc]/80 dark:border-[#2e2b26]/80 bg-[#f8f6f0]/95 dark:bg-[#1a1916]/90 backdrop-blur-md flex items-center justify-between shrink-0 overflow-x-auto">
        <div className="flex items-center gap-2 text-xs font-medium">
          {[
            { id: "all" as const, label: "All Papers", icon: Library, count: meta?.total ?? rawDocuments.length },
            { id: "folders" as const, label: "Folders", icon: Folder, count: folders.length },
          ].map(({ id, label, icon: Icon, count }) => (
            <button
              key={id}
              type="button"
              onClick={() => {
                setActiveTab(id);
                if (id !== "folders") {
                  setSelectedFolderId(null);
                }
              }}
              className={cn(
                "px-2.5 py-1.5 rounded-lg flex items-center gap-1.5 transition-all cursor-pointer whitespace-nowrap",
                activeTab === id
                  ? "bg-white dark:bg-[#24221e] text-ink dark:text-zinc-100 font-semibold shadow-xs border border-[#e2dcd2] dark:border-[#33302b]"
                  : "text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-200"
              )}
            >
              <Icon className="w-3.5 h-3.5 stroke-[2]" />
              <span>{label}</span>
              <span className="text-[10px] font-sans tabular-nums px-1.5 py-0.5 rounded-full bg-[#f0eae1] dark:bg-[#2e2b26] text-muted dark:text-zinc-400">
                {count}
              </span>
            </button>
          ))}

          {/* Inline Starred filter toggle within All Papers */}
          {activeTab === "all" && (
            <div className="pl-2 ml-1 border-l border-[#e2dcd2] dark:border-[#33302b]">
              <button
                type="button"
                data-testid="filter-starred-btn"
                onClick={() => {
                  setIsStarredOnly((prev) => !prev);
                  setCurrentPage(1);
                }}
                className={cn(
                  "px-2.5 py-1 rounded-lg border text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer",
                  isStarredOnly
                    ? "bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/30 font-semibold"
                    : "bg-white dark:bg-[#201e1a] text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-200 border-[#e2dcd2] dark:border-[#322f2a]"
                )}
              >
                <Star className={cn("w-3.5 h-3.5", isStarredOnly ? "fill-amber-500 text-amber-500" : "text-muted")} />
                <span>Starred</span>
              </button>
            </div>
          )}
        </div>
      </div>

      {/* 3. Main Body */}
      <div className="relative z-10 flex-1 overflow-y-auto p-6 space-y-6">
        <div className="max-w-7xl mx-auto space-y-6">
          {/* Folders View or All Papers View */}
          {activeTab === "folders" ? (
            !selectedFolderId ? (
              <div className="space-y-4">
                <div className="flex items-center justify-between pb-2">
                  <div>
                    <h2 className="text-sm font-semibold font-anthropic-serif text-ink dark:text-zinc-100">
                      Folders
                    </h2>
                    <p className="text-xs text-muted dark:text-zinc-400">
                      Organize your research papers by project and topic.
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setIsCreateFolderOpen(true)}
                    className="h-8 px-3 rounded-lg text-xs font-medium flex items-center gap-1.5 bg-[#c15f3e] hover:bg-[#a84f32] text-white shadow-xs transition-colors cursor-pointer"
                  >
                    <FolderPlus className="w-3.5 h-3.5" />
                    <span>New Folder</span>
                  </button>
                </div>

                {folders.length === 0 ? (
                  <div className="p-12 text-center rounded-2xl border border-dashed border-[#e2dcd2] dark:border-[#2e2b26] bg-[#f8f6f0]/50 dark:bg-[#1a1916]/50">
                    <Folder className="w-8 h-8 text-muted dark:text-zinc-600 mx-auto mb-2" />
                    <p className="text-sm font-anthropic-serif font-semibold text-ink dark:text-zinc-200">
                      No folders yet
                    </p>
                    <p className="text-xs text-muted dark:text-zinc-400 mt-1 mb-4">
                      Create your first folder to organize your library.
                    </p>
                    <button
                      type="button"
                      onClick={() => setIsCreateFolderOpen(true)}
                      className="h-8 px-3 rounded-lg text-xs font-medium inline-flex items-center gap-1.5 bg-[#c15f3e] hover:bg-[#a84f32] text-white transition-colors cursor-pointer"
                    >
                      <FolderPlus className="w-3.5 h-3.5" />
                      <span>New Folder</span>
                    </button>
                  </div>
                ) : (
                  <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
                    {folders.map((folder) => {
                      const count = folder.document_count ?? rawDocuments.filter((d) => d.folder_id === folder.id).length;
                      return (
                        <FolderCard
                          key={folder.id}
                          folder={folder}
                          paperCount={count}
                          onClick={() => {
                            setSelectedFolderId(folder.id);
                          }}
                          onRename={(f) => setRenameFolderTarget(f)}
                          onDelete={(f) => handleDeleteFolder(f)}
                        />
                      );
                    })}
                  </div>
                )}
              </div>
            ) : (
              <div className="space-y-4">
                {/* Drill-down Header with Breadcrumb */}
                <div className="flex items-center justify-between pb-2 border-b border-[#ece8df] dark:border-[#282622]">
                  <div className="flex items-center gap-3">
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedFolderId(null);
                      }}
                      className="h-8 px-2.5 rounded-lg border border-[#e2dcd2] dark:border-[#322f2a] bg-white dark:bg-[#201e1a] text-xs font-medium text-ink dark:text-zinc-200 hover:bg-[#f5f2eb] dark:hover:bg-[#282622] flex items-center gap-1.5 transition-colors cursor-pointer"
                    >
                      <ArrowLeft className="w-3.5 h-3.5" />
                      <span>Back to Folders</span>
                    </button>
                    <div>
                      <h2 className="text-sm font-semibold font-anthropic-serif text-ink dark:text-zinc-100 flex items-center gap-2">
                        <Folder className="w-4 h-4 text-[#c15f3e]" />
                        <span>{selectedFolder?.name || "Folder"}</span>
                        <span className="text-xs font-normal text-muted dark:text-zinc-400 font-sans tabular-nums">
                          ({meta?.total ?? selectedFolder?.document_count ?? documents.length}{" "}
                          {(meta?.total ?? selectedFolder?.document_count ?? documents.length) === 1 ? "paper" : "papers"})
                        </span>
                      </h2>
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    {selectedFolder && (
                      <>
                        <button
                          type="button"
                          data-testid={`folder-open-graph-${selectedFolder.id}`}
                          onClick={() => navigate(`/graph?folder=${selectedFolder.id}`)}
                          className="h-8 px-2.5 rounded-lg border border-[#e2dcd2] dark:border-[#322f2a] bg-white dark:bg-[#201e1a] text-xs font-medium text-ink dark:text-zinc-200 hover:bg-[#f5f2eb] dark:hover:bg-[#282622] flex items-center gap-1.5 transition-colors cursor-pointer"
                          title="Xem trên Graph ↗"
                        >
                          <Network className="w-3.5 h-3.5 text-[#c15f3e]" />
                          <span>View Graph ↗</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => setRenameFolderTarget(selectedFolder)}
                          className="p-1.5 rounded-lg border border-[#e2dcd2] dark:border-[#322f2a] text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-200 hover:bg-black/5 transition-colors cursor-pointer"
                          title="Đổi tên thư mục"
                        >
                          <Pencil className="w-3.5 h-3.5" />
                        </button>
                      </>
                    )}
                    <button
                      type="button"
                      onClick={handleUploadClick}
                      className="h-8 px-3 rounded-lg text-xs font-medium flex items-center gap-1.5 bg-[#c15f3e] hover:bg-[#a84f32] text-white shadow-xs transition-colors cursor-pointer"
                    >
                      <Plus className="w-3.5 h-3.5 stroke-[2.5]" />
                      <span>Upload PDF</span>
                    </button>
                  </div>
                </div>

                {/* Folder Papers Grid */}
                <DocumentGrid
                  documents={documents}
                  viewLayout={viewLayout}
                  onToggleStar={handleToggleStar}
                  onSelectDocument={onSelectDocument}
                  onMoveFolder={(doc) => setMoveDocTarget(doc)}
                  onDelete={handleDelete}
                  onFocusGraph={(doc) => {
                    navigate(`/graph?focus=${encodeURIComponent(doc.id)}`);
                  }}
                />

                {/* Folder Pagination */}
                {renderPagination()}
              </div>
            )
          ) : (
            <div className="space-y-6">
              <DocumentGrid
                documents={documents}
                viewLayout={viewLayout}
                onToggleStar={handleToggleStar}
                onSelectDocument={onSelectDocument}
                onMoveFolder={(doc) => setMoveDocTarget(doc)}
                onDelete={handleDelete}
                onFocusGraph={(doc) => {
                  navigate(`/graph?focus=${encodeURIComponent(doc.id)}`);
                }}
                emptyTitle={isStarredOnly ? "No starred papers yet" : undefined}
                emptyDescription={
                  isStarredOnly
                    ? "Click the star icon on any paper to add it to your favorites."
                    : undefined
                }
              />

              {/* Pagination Controls */}
              {renderPagination()}
            </div>
          )}
        </div>
      </div>
    </div>

      {/* Create Folder Modal */}
      <CreateFolderModal
        isOpen={isCreateFolderOpen}
        onClose={() => setIsCreateFolderOpen(false)}
        onSuccess={(id) => {
          refetchFolders();
          setSelectedFolderId(id);
        }}
      />

      {/* Rename Folder Modal */}
      <RenameFolderModal
        isOpen={Boolean(renameFolderTarget)}
        folder={renameFolderTarget}
        onClose={() => setRenameFolderTarget(null)}
        onSuccess={() => {
          refetchFolders();
        }}
      />

      {/* Move Document to Folder Modal */}
      {moveDocTarget && (
        <MoveToFolderModal
          isOpen={Boolean(moveDocTarget)}
          documentId={moveDocTarget.id}
          documentTitle={moveDocTarget.title || moveDocTarget.filename}
          currentFolderId={moveDocTarget.folder_id}
          onClose={() => setMoveDocTarget(null)}
          onSuccess={() => {
            refetch();
            refetchFolders();
          }}
        />
      )}

      {/* Confirm Delete Document Modal */}
      <ConfirmModal
        isOpen={Boolean(pendingDeleteDoc)}
        title="Delete Document"
        description={
          pendingDeleteDoc?.title || pendingDeleteDoc?.filename
            ? `Are you sure you want to delete "${pendingDeleteDoc.title || pendingDeleteDoc.filename}" from your library? This action cannot be undone.`
            : "Are you sure you want to delete this document from your library? This action cannot be undone."
        }
        confirmLabel="Delete Document"
        cancelLabel="Cancel"
        isLoading={deleteMutation.isPending}
        onConfirm={confirmDeleteDoc}
        onCancel={() => setPendingDeleteDoc(null)}
      />

      {/* Confirm Delete Folder Modal */}
      <ConfirmModal
        isOpen={Boolean(pendingDeleteFolder)}
        title="Delete Folder"
        description={
          pendingDeleteFolder
            ? `Are you sure you want to delete folder "${pendingDeleteFolder.name}"? Papers inside will remain in All Papers.`
            : ""
        }
        confirmLabel="Delete Folder"
        cancelLabel="Cancel"
        isLoading={deleteFolderMutation.isPending}
        onConfirm={confirmDeleteFolder}
        onCancel={() => setPendingDeleteFolder(null)}
      />
    </div>
  );
}

interface DocumentGridProps {
  documents: DocumentListItem[];
  viewLayout: ViewLayout;
  onToggleStar: (doc: DocumentListItem, e: React.MouseEvent) => void;
  onSelectDocument?: (doc: DocumentListItem) => void;
  onMoveFolder: (doc: DocumentListItem) => void;
  onDelete: (docId: string, e: React.MouseEvent) => void;
  onFocusGraph?: (doc: DocumentListItem) => void;
  focusedDocId?: string | null;
  emptyTitle?: string;
  emptyDescription?: string;
}

function DocumentGrid({
  documents,
  viewLayout,
  onToggleStar,
  onSelectDocument,
  onMoveFolder,
  onDelete,
  onFocusGraph,
  focusedDocId,
  emptyTitle,
  emptyDescription,
}: DocumentGridProps) {
  if (documents.length === 0) {
    return (
      <div className="p-12 text-center rounded-2xl border border-dashed border-[#e2dcd2] dark:border-[#2e2b26] bg-[#f8f6f0]/50 dark:bg-[#1a1916]/50">
        <BookOpen className="w-8 h-8 text-muted dark:text-zinc-600 mx-auto mb-2" />
        <p className="text-sm font-anthropic-serif font-semibold text-ink dark:text-zinc-200">
          {emptyTitle || "No documents found"}
        </p>
        <p className="text-xs text-muted dark:text-zinc-400 mt-1">
          {emptyDescription || "Upload a PDF or refine your search query."}
        </p>
      </div>
    );
  }

  if (viewLayout === "list") {
    return (
      <div className="bg-white/95 dark:bg-[#1f1d1a]/90 backdrop-blur-md rounded-2xl border border-[#e8e4dc]/80 dark:border-[#2a2824]/80 overflow-hidden shadow-2xs">
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-[#ece8df] dark:border-[#2a2824] bg-[#f8f6f0] dark:bg-[#181715] text-muted dark:text-zinc-400 font-medium">
              <th className="py-3 px-4 w-10 text-center">★</th>
              <th className="py-3 px-4">Document</th>
              <th className="py-3 px-4">Authors</th>
              <th className="py-3 px-4">Year</th>
              <th className="py-3 px-4">Status</th>
              <th className="py-3 px-4 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#f0eae1] dark:divide-[#282622]">
            {documents.map((doc) => (
              <tr
                key={doc.id}
                onClick={() => onSelectDocument && onSelectDocument(doc)}
                className="hover:bg-[#fbf9f5] dark:hover:bg-[#252320] transition-colors cursor-pointer group"
              >
                <td className="py-3 px-4 text-center">
                  <button
                    type="button"
                    data-testid={`doc-star-btn-${doc.id}`}
                    title={Boolean(doc.starred_at || doc.is_starred) ? "Bỏ đánh dấu sao" : "Đánh dấu sao"}
                    aria-label={Boolean(doc.starred_at || doc.is_starred) ? "Unstar paper" : "Star paper"}
                    onClick={(e) => onToggleStar(doc, e)}
                    className="p-1 rounded hover:bg-black/5 dark:hover:bg-white/5 cursor-pointer"
                  >
                    <Star
                      className={cn(
                        "w-4 h-4",
                        Boolean(doc.starred_at || doc.is_starred)
                          ? "fill-amber-400 text-amber-500"
                          : "text-muted hover:text-amber-500"
                      )}
                    />
                  </button>
                </td>
                <td className="py-3 px-4 font-medium text-ink dark:text-zinc-200">
                  <div className="flex items-start gap-2.5">
                    <div
                      data-testid={`doc-icon-badge-${doc.id}`}
                      className="w-6 h-6 rounded-md bg-[#c15f3e]/10 dark:bg-[#c15f3e]/20 text-[#c15f3e] dark:text-[#dc8d73] flex items-center justify-center shrink-0"
                    >
                      <FileText className="w-3.5 h-3.5 stroke-[2]" />
                    </div>
                    <span className="break-words leading-relaxed">{doc.title || doc.filename}</span>
                  </div>
                </td>
                <td className="py-3 px-4 text-muted dark:text-zinc-400">
                  {doc.authors && doc.authors.length > 0 ? (
                    <span
                      title={doc.authors.join(", ")}
                      className="line-clamp-1 max-w-[220px]"
                    >
                      {doc.authors.length <= 3
                        ? doc.authors.join(", ")
                        : `${doc.authors[0]} et al.`}
                    </span>
                  ) : (
                    "—"
                  )}
                </td>
                <td className="py-3 px-4 text-muted dark:text-zinc-400 font-sans tabular-nums">
                  {(doc.publication_year ?? doc.year) ? (
                    <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-sans tabular-nums bg-black/5 dark:bg-[#181614] text-zinc-700 dark:text-zinc-300 border border-zinc-200 dark:border-[#282522]">
                      {doc.publication_year ?? doc.year}
                    </span>
                  ) : (
                    "—"
                  )}
                </td>
                <td className="py-3 px-4">
                  <span
                    className={cn(
                      "px-2 py-0.5 rounded-full text-[10px] font-sans capitalize inline-flex items-center gap-1",
                      doc.status === "completed"
                        ? "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border border-emerald-500/20"
                        : doc.status === "failed"
                        ? "bg-rose-500/10 text-rose-700 dark:text-rose-400 border border-rose-500/20"
                        : "bg-amber-500/10 text-amber-700 dark:text-amber-400 border border-amber-500/20"
                    )}
                  >
                    <span
                      className={cn(
                        "w-1.5 h-1.5 rounded-full",
                        doc.status === "completed"
                          ? "bg-emerald-500"
                          : doc.status === "failed"
                          ? "bg-rose-500"
                          : "bg-amber-500 animate-pulse"
                      )}
                    />
                    {doc.status || "completed"}
                  </span>
                </td>
                <td className="py-3 px-4 text-right">
                  <div className="flex items-center justify-end gap-1">
                    <button
                      type="button"
                      data-testid={`doc-graph-btn-${doc.id}`}
                      onClick={(e) => {
                        e.stopPropagation();
                        onFocusGraph?.(doc);
                      }}
                      className={cn(
                        "p-1.5 rounded-lg text-muted hover:text-[#c15f3e] hover:bg-[#c15f3e]/10 cursor-pointer transition-colors",
                        focusedDocId === doc.id && "text-[#c15f3e] bg-[#c15f3e]/10"
                      )}
                      title="Xem trên Graph"
                    >
                      <Share2 className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      data-testid={`doc-move-btn-${doc.id}`}
                      onClick={(e) => {
                        e.stopPropagation();
                        onMoveFolder(doc);
                      }}
                      className="p-1.5 rounded-lg hover:bg-black/5 dark:hover:bg-white/5 text-muted hover:text-ink cursor-pointer transition-colors"
                      title="Chuyển vào thư mục"
                    >
                      <FolderInput className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      data-testid={`doc-delete-btn-${doc.id}`}
                      onClick={(e) => onDelete(doc.id, e)}
                      className="p-1.5 rounded-lg hover:bg-rose-500/10 text-muted hover:text-rose-600 cursor-pointer transition-colors"
                      title="Xóa tài liệu"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }

  // Grid layout
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
      {documents.map((doc) => (
        <div
          key={doc.id}
          onClick={() => onSelectDocument && onSelectDocument(doc)}
          className={cn(
            "group relative bg-white/95 dark:bg-[#1f1d1a]/90 backdrop-blur-md p-4 rounded-2xl border border-[#e8e4dc] dark:border-[#2a2824] hover:border-[#c15f3e]/40 transition-all cursor-pointer shadow-2xs hover:shadow-xs flex flex-col justify-between",
            focusedDocId === doc.id && "ring-2 ring-[#c15f3e] border-[#c15f3e]"
          )}
        >
          <div>
            <div className="flex items-start justify-between gap-2 mb-2">
              <div className="flex items-center gap-1.5 flex-wrap">
                <span className="px-2 py-0.5 rounded-full text-[10px] font-sans tabular-nums bg-black/5 dark:bg-white/5 text-muted">
                  {doc.publication_year || doc.year || "Paper"}
                </span>
                <span
                  className={cn(
                    "px-2 py-0.5 rounded-full text-[10px] font-sans capitalize inline-flex items-center gap-1",
                    doc.status === "completed"
                      ? "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border border-emerald-500/20"
                      : doc.status === "failed"
                      ? "bg-rose-500/10 text-rose-700 dark:text-rose-400 border border-rose-500/20"
                      : "bg-amber-500/10 text-amber-700 dark:text-amber-400 border border-amber-500/20"
                  )}
                >
                  <span
                    className={cn(
                      "w-1.5 h-1.5 rounded-full",
                      doc.status === "completed"
                        ? "bg-emerald-500"
                        : doc.status === "failed"
                        ? "bg-rose-500"
                        : "bg-amber-500 animate-pulse"
                    )}
                  />
                  {doc.status || "completed"}
                </span>
              </div>
              <button
                type="button"
                data-testid={`doc-star-btn-${doc.id}`}
                title={Boolean(doc.starred_at || doc.is_starred) ? "Bỏ đánh dấu sao" : "Đánh dấu sao"}
                aria-label={Boolean(doc.starred_at || doc.is_starred) ? "Unstar paper" : "Star paper"}
                onClick={(e) => onToggleStar(doc, e)}
                className="p-1 rounded hover:bg-black/5 dark:hover:bg-white/5 cursor-pointer"
              >
                <Star
                  className={cn(
                    "w-4 h-4",
                    Boolean(doc.starred_at || doc.is_starred)
                      ? "fill-amber-400 text-amber-500"
                      : "text-muted hover:text-amber-500"
                  )}
                />
              </button>
            </div>

            <h4 className="text-xs font-semibold text-ink dark:text-zinc-100 line-clamp-2 mb-1.5 font-anthropic-serif group-hover:text-[#c15f3e] transition-colors">
              {doc.title || doc.filename}
            </h4>

            {doc.authors && doc.authors.length > 0 ? (
              <p
                className="text-[11px] text-muted dark:text-zinc-400 line-clamp-1 mb-2"
                title={doc.authors.join(", ")}
              >
                {doc.authors.length <= 3
                  ? doc.authors.join(", ")
                  : `${doc.authors[0]} et al.`}
              </p>
            ) : (
              <p className="text-[11px] text-muted/60 dark:text-zinc-500 line-clamp-1 mb-2 italic">
                Unknown authors
              </p>
            )}
          </div>

          <div className="flex items-center justify-between pt-3 border-t border-[#f0eae1] dark:border-[#262420] text-[10px] text-muted dark:text-zinc-500">
            <span className="font-sans tabular-nums">
              {doc.publication_year ? `Est. ${doc.publication_year}` : ""}
            </span>
            <div className="flex items-center gap-1">
              <button
                type="button"
                data-testid={`doc-graph-btn-${doc.id}`}
                onClick={(e) => {
                  e.stopPropagation();
                  onFocusGraph?.(doc);
                }}
                className={cn(
                  "p-1 rounded-lg text-muted hover:text-[#c15f3e] hover:bg-[#c15f3e]/10 cursor-pointer transition-colors",
                  focusedDocId === doc.id && "text-[#c15f3e] bg-[#c15f3e]/10"
                )}
                title="Xem trên Graph"
              >
                <Share2 className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                data-testid={`doc-move-btn-${doc.id}`}
                onClick={(e) => {
                  e.stopPropagation();
                  onMoveFolder(doc);
                }}
                className="p-1 rounded-lg hover:bg-black/5 dark:hover:bg-white/5 text-muted hover:text-ink cursor-pointer transition-colors"
                title="Chuyển vào thư mục"
              >
                <FolderInput className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                data-testid={`doc-delete-btn-${doc.id}`}
                onClick={(e) => onDelete(doc.id, e)}
                className="p-1 rounded-lg hover:bg-rose-500/10 text-muted hover:text-rose-600 cursor-pointer transition-colors"
                title="Xóa tài liệu"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}
