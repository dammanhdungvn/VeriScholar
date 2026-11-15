import { useState, useMemo, useEffect } from "react";
import {
  FileCode,
  Folder,
  FolderOpen,
  ChevronRight,
  ChevronDown,
  Upload,
  ListTree,
  FilePlus,
  FolderPlus,
  PanelLeftClose,
  Hash,
  BookMarked,
  Image as ImageIcon,
  FileText,
  Trash2,
  Edit2,
} from "lucide-react";
import { useWritingStore } from "../stores/useWritingStore";
import { draftsApi } from "../api/draftsApi";
import type { DraftAsset, WorkspaceFileNode } from "../types";
import { buildRepoTree, type RepoTreeNode } from "../lib/assetUtils";
import { cn } from "@/lib/utils";

interface OutlineItem {
  id: string;
  type: "section" | "subsection" | "subsubsection";
  title: string;
  line: number;
  index: number;
}

interface WritingSidebarProps {
  onSelectOutlineItem?: (line: number, title: string) => void;
  onUploadAsset?: () => void;
}

function getFileIcon(filename: string) {
  const ext = filename.split(".").pop()?.toLowerCase() || "";
  if (filename.startsWith(".") && !filename.includes("/", 1)) {
    return <FileCode className="w-3.5 h-3.5 text-amber-500 shrink-0" />;
  }
  if (["png", "jpg", "jpeg", "webp", "eps", "pdf"].includes(ext)) {
    return <ImageIcon className="w-3.5 h-3.5 text-sky-500 shrink-0" />;
  }
  if (ext === "bib") {
    return <BookMarked className="w-3.5 h-3.5 text-emerald-500 shrink-0" />;
  }
  if (ext === "tex") {
    return <FileCode className="w-3.5 h-3.5 text-coral-600 shrink-0" />;
  }
  if (ext === "sty" || ext === "cls") {
    return <FileCode className="w-3.5 h-3.5 text-purple-500 shrink-0" />;
  }
  if (ext === "md" || ext === "txt") {
    return <FileText className="w-3.5 h-3.5 text-blue-500 shrink-0" />;
  }
  return <FileCode className="w-3.5 h-3.5 text-zinc-500 shrink-0" />;
}

export function WritingSidebar({
  onSelectOutlineItem,
  onUploadAsset,
}: WritingSidebarProps) {
  const {
    activeDraftId,
    editorContent,
    activeSidebarTab,
    setActiveSidebarTab,
    openAssetModal,
    toggleFileTree,
    activeFile,
    setActiveFile,
    openWorkspaceFile,
    deleteWorkspaceFile,
    renameWorkspaceFile,
    workspaceFiles,
    fetchWorkspaceFiles,
    dirtyFiles,
    assetsVersion,
  } = useWritingStore();

  const [assets, setAssets] = useState<DraftAsset[]>([]);
  const [collapsedDirs, setCollapsedDirs] = useState<Set<string>>(new Set());

  // Fetch draft assets when activeDraftId or assetsVersion changes
  useEffect(() => {
    let isMounted = true;
    if (!activeDraftId) return;

    async function loadAssets() {
      try {
        const res = await draftsApi.listAssets(activeDraftId!);
        if (isMounted && res?.items) {
          setAssets(res.items);
        }
      } catch {
        // Ignore assets fetch error
      }
    }

    loadAssets();
    return () => {
      isMounted = false;
    };
  }, [activeDraftId, assetsVersion]);

  const repoTree = useMemo(() => buildRepoTree(assets), [assets]);

  const toggleDir = (dirPath: string) => {
    setCollapsedDirs((prev) => {
      const next = new Set(prev);
      if (next.has(dirPath)) next.delete(dirPath);
      else next.add(dirPath);
      return next;
    });
  };

  const handleAddNewFile = async () => {
    const fileName = window.prompt(
      "Nhập tên tệp mới (ví dụ: chapters/method.tex, appendix.tex):",
      "section1.tex"
    );
    if (fileName && fileName.trim()) {
      const trimmed = fileName.trim();
      if (activeDraftId && draftsApi.saveWorkspaceFileContent) {
        try {
          await draftsApi.saveWorkspaceFileContent(activeDraftId, trimmed, "");
        } catch (err) {
          console.error("Failed to save new workspace file:", err);
        }
      }
      useWritingStore.setState((s) => ({
        fileContents: {
          ...s.fileContents,
          [trimmed]: s.fileContents[trimmed] ?? "",
        },
      }));
      await openWorkspaceFile(trimmed);
      if (activeDraftId) {
        await fetchWorkspaceFiles(activeDraftId);
      }
    }
  };

  const handleAddNewFolder = async () => {
    const folderName = window.prompt(
      "Nhập tên thư mục mới (ví dụ: chapters, appendix):",
      "chapters"
    );
    if (folderName && folderName.trim()) {
      const trimmed = folderName.trim();
      if (activeDraftId && draftsApi.createWorkspaceFolder) {
        try {
          await draftsApi.createWorkspaceFolder(activeDraftId, trimmed);
        } catch (err) {
          console.error("Failed to create workspace folder:", err);
        }
      }
      if (activeDraftId) {
        await fetchWorkspaceFiles(activeDraftId);
      }
    }
  };

  const handleDeleteFile = async (e: React.MouseEvent, path: string) => {
    e.stopPropagation();
    if (path === "main.tex") return;
    if (
      typeof window.confirm === "function" &&
      !window.confirm(`Bạn có chắc muốn xóa ${path}?`)
    ) {
      return;
    }
    if (activeDraftId && draftsApi.deleteWorkspaceEntry) {
      try {
        await draftsApi.deleteWorkspaceEntry(activeDraftId, path);
        deleteWorkspaceFile(path);
        fetchWorkspaceFiles(activeDraftId);
      } catch (err) {
        console.error("Failed to delete file:", err);
      }
    } else {
      deleteWorkspaceFile(path);
    }
  };

  const handleRenameFile = async (e: React.MouseEvent, oldPath: string) => {
    e.stopPropagation();
    if (oldPath === "main.tex") return;
    const newPath = window.prompt(`Đổi tên tệp (đường dẫn mới):`, oldPath);
    if (!newPath || !newPath.trim() || newPath.trim() === oldPath) return;
    const trimmed = newPath.trim();
    if (activeDraftId && draftsApi.renameWorkspaceEntry) {
      try {
        await draftsApi.renameWorkspaceEntry(activeDraftId, oldPath, trimmed);
        renameWorkspaceFile(oldPath, trimmed);
        fetchWorkspaceFiles(activeDraftId);
      } catch (err) {
        console.error("Failed to rename file:", err);
      }
    } else {
      renameWorkspaceFile(oldPath, trimmed);
    }
  };

  const renderWorkspaceNodes = (
    nodes: WorkspaceFileNode[],
    depth = 0
  ): React.ReactNode => {
    return nodes.map((node) => {
      const isDir = node.type === "directory" || Boolean(node.children);
      const safePath = node.path.replace(/[/.]/g, "-");

      if (isDir) {
        const isExpanded = !collapsedDirs.has(node.path);
        return (
          <div key={node.path}>
            <div className="flex items-center group/folder rounded-md hover:bg-[#f0ebe0] dark:hover:bg-[#262420] transition-colors">
              <button
                type="button"
                data-testid={`repo-folder-${safePath}`}
                onClick={() => toggleDir(node.path)}
                style={{ paddingLeft: `${8 + depth * 12}px` }}
                className="flex-1 pr-2 py-1 flex items-center gap-1.5 text-left text-ink/90 dark:text-zinc-300 transition-colors cursor-pointer"
                title={`Thư mục ${node.path}`}
              >
                {isExpanded ? (
                  <ChevronDown className="w-3 h-3 text-zinc-400 shrink-0" />
                ) : (
                  <ChevronRight className="w-3 h-3 text-zinc-400 shrink-0" />
                )}
                {isExpanded ? (
                  <FolderOpen className="w-3.5 h-3.5 text-[#c15f3e] shrink-0" />
                ) : (
                  <Folder className="w-3.5 h-3.5 text-[#c15f3e] shrink-0" />
                )}
                <span className="truncate text-[11px] font-medium">{node.name}</span>
              </button>
            </div>
            {isExpanded && node.children && node.children.length > 0 && (
              <div className="space-y-0.5">
                {renderWorkspaceNodes(node.children, depth + 1)}
              </div>
            )}
          </div>
        );
      }

      const isMain = node.path === "main.tex";
      const isBib = node.path === "references.bib";
      const isActive = activeFile === node.path;
      const isDirty = Boolean(dirtyFiles[node.path]);

      const testId = isMain
        ? "file-main-tex"
        : isBib
        ? "file-references-bib"
        : `file-${safePath}`;

      return (
        <div
          key={node.path}
          className={cn(
            "w-full pr-1.5 py-1 rounded-md flex items-center gap-1.5 text-left transition-colors group/file cursor-pointer",
            isActive
              ? "bg-stone-500/10 text-ink dark:text-zinc-100 font-semibold"
              : "text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-200 hover:bg-[#f0ebe0] dark:hover:bg-[#262420]"
          )}
          style={{ paddingLeft: `${8 + depth * 12}px` }}
          onClick={() => openWorkspaceFile(node.path)}
          data-testid={testId}
          title={node.path}
        >
          {getFileIcon(node.name)}
          <span className="truncate flex-1 text-[11px]">{node.name}</span>

          {isDirty && (
            <span
              data-testid={`dirty-indicator-${safePath}`}
              className="text-amber-500 font-bold px-1 text-xs shrink-0"
              title="Có thay đổi chưa lưu"
            >
              •
            </span>
          )}

          {isMain && (
            <span className="text-[10px] font-sans px-1 rounded bg-zinc-200/60 dark:bg-zinc-800 text-zinc-600 dark:text-zinc-400">
              Main
            </span>
          )}

          {isBib && (
            <span className="text-[10px] font-sans px-1 rounded bg-emerald-100/60 dark:bg-emerald-950 text-emerald-700 dark:text-emerald-300">
              Bib
            </span>
          )}

          {/* Rename & Delete actions on non-main.tex entries */}
          {!isMain && (
            <div className="hidden group-hover/file:flex items-center gap-0.5 ml-auto shrink-0">
              <button
                type="button"
                data-testid={`rename-file-${safePath}`}
                onClick={(e) => handleRenameFile(e, node.path)}
                className="p-0.5 hover:text-ink dark:hover:text-zinc-100 text-zinc-400 cursor-pointer"
                title="Đổi tên"
              >
                <Edit2 className="w-3 h-3" />
              </button>
              <button
                type="button"
                data-testid={`delete-file-${safePath}`}
                onClick={(e) => handleDeleteFile(e, node.path)}
                className="p-0.5 hover:text-rose-500 text-zinc-400 cursor-pointer"
                title="Xóa tệp"
              >
                <Trash2 className="w-3 h-3" />
              </button>
            </div>
          )}
        </div>
      );
    });
  };

  const renderRepoNodes = (
    nodes: RepoTreeNode[],
    depth = 0
  ): React.ReactNode => {
    return nodes.map((node) => {
      if (node.isDir) {
        const isExpanded = !collapsedDirs.has(node.path);
        const testIdSlug = node.path.replace(/[^a-zA-Z0-9_-]/g, "-");
        return (
          <div key={node.path}>
            <button
              type="button"
              data-testid={`repo-folder-${testIdSlug}`}
              onClick={() => toggleDir(node.path)}
              style={{ paddingLeft: `${8 + depth * 12}px` }}
              className="w-full pr-2 py-1 rounded-md flex items-center gap-1.5 text-left text-ink/90 dark:text-zinc-300 hover:bg-[#f0ebe0] dark:hover:bg-[#262420] transition-colors cursor-pointer"
              title={`Thư mục ${node.path}`}
            >
              {isExpanded ? (
                <ChevronDown className="w-3 h-3 text-zinc-400 shrink-0" />
              ) : (
                <ChevronRight className="w-3 h-3 text-zinc-400 shrink-0" />
              )}
              {isExpanded ? (
                <FolderOpen className="w-3.5 h-3.5 text-[#c15f3e] shrink-0" />
              ) : (
                <Folder className="w-3.5 h-3.5 text-[#c15f3e] shrink-0" />
              )}
              <span className="truncate text-[11px] font-medium">{node.name}</span>
            </button>
            {isExpanded && node.children.length > 0 && (
              <div className="space-y-0.5">
                {renderRepoNodes(node.children, depth + 1)}
              </div>
            )}
          </div>
        );
      }

      const asset = node.asset;
      const ext = node.name.split(".").pop()?.toLowerCase() || "";
      const isImg =
        ["png", "jpg", "jpeg", "webp", "eps"].includes(ext) ||
        asset?.asset_type === "image";
      const isBib = ext === "bib" || asset?.asset_type === "bibtex";

      return (
        <div
          key={asset?.id || node.path}
          data-testid={asset ? `asset-${asset.id}` : `asset-path-${node.path}`}
          style={{ paddingLeft: `${8 + depth * 12}px` }}
          className="w-full pr-2 py-1 rounded-md flex items-center gap-2 text-left text-muted dark:text-zinc-400 hover:bg-[#f0ebe0] dark:hover:bg-[#262420] transition-colors"
          title={node.path}
        >
          {isImg ? (
            <ImageIcon className="w-3.5 h-3.5 text-sky-500 shrink-0" />
          ) : isBib ? (
            <BookMarked className="w-3.5 h-3.5 text-emerald-500 shrink-0" />
          ) : (
            <FileCode className="w-3.5 h-3.5 text-amber-600 dark:text-amber-400 shrink-0" />
          )}
          <span className="truncate flex-1 text-[11px]">{node.name}</span>
        </div>
      );
    });
  };

  // Parse sections, subsections, subsubsections from editorContent
  const outlineItems = useMemo<OutlineItem[]>(() => {
    if (!editorContent) return [];

    const lines = editorContent.split("\n");
    const items: OutlineItem[] = [];

    const regex = /\\(section|subsection|subsubsection)\*?\{([^}]+)\}/;

    let charCount = 0;
    lines.forEach((lineText, lineIdx) => {
      const match = lineText.match(regex);
      if (match) {
        items.push({
          id: `outline-${lineIdx}-${match[2]}`,
          type: match[1] as "section" | "subsection" | "subsubsection",
          title: match[2].trim(),
          line: lineIdx + 1,
          index: charCount,
        });
      }
      charCount += lineText.length + 1; // +1 for newline
    });

    return items;
  }, [editorContent]);

  return (
    <div
      data-testid="writing-sidebar"
      className="h-full flex flex-col bg-[#fdfcf9] dark:bg-[#1a1917] border-r border-[#e8e4dc] dark:border-[#2e2b26] select-none text-xs overflow-hidden"
    >
      {/* 1. Header Tabs: Files / Outline + Collapse Button */}
      <div className="h-10 px-2 border-b border-[#ece8df] dark:border-[#2a2824] bg-[#f7f5f0] dark:bg-[#1e1c19] flex items-center justify-between shrink-0 gap-1">
        <div className="flex items-center gap-1 flex-1">
          <button
            type="button"
            data-testid="sidebar-tab-files"
            onClick={() => setActiveSidebarTab("files")}
            className={cn(
              "flex-1 py-1 px-2 rounded-md font-medium text-xs flex items-center justify-center gap-1.5 transition-colors cursor-pointer",
              activeSidebarTab === "files"
                ? "bg-white dark:bg-[#282622] text-[#c15f3e] shadow-2xs font-semibold"
                : "text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-200"
            )}
          >
            <Folder className="w-3.5 h-3.5" />
            <span>Files</span>
          </button>

          <button
            type="button"
            data-testid="sidebar-tab-outline"
            onClick={() => setActiveSidebarTab("outline")}
            className={cn(
              "flex-1 py-1 px-2 rounded-md font-medium text-xs flex items-center justify-center gap-1.5 transition-colors cursor-pointer",
              activeSidebarTab === "outline"
                ? "bg-white dark:bg-[#282622] text-[#c15f3e] shadow-2xs font-semibold"
                : "text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-200"
            )}
          >
            <ListTree className="w-3.5 h-3.5" />
            <span>Outline</span>
            {outlineItems.length > 0 && (
              <span className="px-1.5 py-0.2 rounded-full text-[10px] font-mono bg-stone-500/10 text-ink dark:text-zinc-200">
                {outlineItems.length}
              </span>
            )}
          </button>
        </div>

        {/* Collapse button */}
        <button
          type="button"
          data-testid="sidebar-collapse-btn"
          onClick={toggleFileTree}
          className="p-1.5 rounded-md hover:bg-[#eae4d9] dark:hover:bg-[#282622] text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-200 transition-colors cursor-pointer shrink-0"
          title="Ẩn thanh tệp"
        >
          <PanelLeftClose className="w-4 h-4" />
        </button>
      </div>

      {/* 2. File Tree Tab View */}
      {activeSidebarTab === "files" && (
        <div className="flex-1 flex flex-col overflow-hidden">
          {/* Action buttons toolbar: + File, + Folder, Upload */}
          <div className="p-2 border-b border-[#ece8df] dark:border-[#2a2824] flex items-center gap-1 text-[11px] text-muted dark:text-zinc-400">
            <button
              type="button"
              data-testid="sidebar-new-file-btn"
              onClick={handleAddNewFile}
              className="p-1 rounded hover:bg-[#eae4d9] dark:hover:bg-[#282622] text-ink dark:text-zinc-200 flex items-center gap-1 cursor-pointer transition-colors"
              title="Thêm tệp mới"
            >
              <FilePlus className="w-3.5 h-3.5 text-[#c15f3e]" />
              <span>+ File</span>
            </button>

            <button
              type="button"
              data-testid="sidebar-new-folder-btn"
              onClick={handleAddNewFolder}
              className="p-1 rounded hover:bg-[#eae4d9] dark:hover:bg-[#282622] text-ink dark:text-zinc-200 flex items-center gap-1 cursor-pointer transition-colors"
              title="Thêm thư mục mới"
            >
              <FolderPlus className="w-3.5 h-3.5 text-[#c15f3e]" />
              <span>+ Folder</span>
            </button>

            <button
              type="button"
              data-testid="sidebar-upload-btn"
              onClick={() => {
                if (onUploadAsset) onUploadAsset();
                else openAssetModal();
              }}
              className="p-1 rounded hover:bg-[#eae4d9] dark:hover:bg-[#282622] text-ink dark:text-zinc-200 flex items-center gap-1 cursor-pointer transition-colors ml-auto"
              title="Tải tài nguyên lên (.bib, .png, .sty)"
            >
              <Upload className="w-3.5 h-3.5 text-[#c15f3e]" />
              <span>Upload</span>
            </button>
          </div>

          {/* File Tree List */}
          <div className="flex-1 overflow-y-auto p-2 space-y-1 font-mono text-xs">
            {workspaceFiles && workspaceFiles.length > 0 ? (
              renderWorkspaceNodes(workspaceFiles)
            ) : (
              <>
                {/* Fallback default files when workspaceFiles not yet loaded */}
                <button
                  type="button"
                  data-testid="file-main-tex"
                  onClick={() => setActiveFile("main.tex")}
                  className={cn(
                    "w-full px-2 py-1.5 rounded-lg flex items-center gap-2 text-left transition-colors cursor-pointer",
                    activeFile === "main.tex"
                      ? "bg-stone-500/10 text-ink dark:text-zinc-100 font-semibold"
                      : "text-ink dark:text-zinc-200 hover:bg-[#f0ebe0] dark:hover:bg-[#262420]"
                  )}
                >
                  <FileCode className="w-3.5 h-3.5 text-[#c15f3e] shrink-0" />
                  <span className="truncate flex-1">main.tex</span>
                  <span className="text-[10px] font-sans px-1 rounded bg-zinc-200/60 dark:bg-zinc-800 text-zinc-600 dark:text-zinc-400">
                    Main
                  </span>
                </button>

                <button
                  type="button"
                  data-testid="file-references-bib"
                  onClick={() => setActiveFile("references.bib")}
                  className={cn(
                    "w-full px-2 py-1.5 rounded-lg flex items-center gap-2 text-left transition-colors cursor-pointer",
                    activeFile === "references.bib"
                      ? "bg-stone-500/10 text-ink dark:text-zinc-100 font-semibold"
                      : "text-ink dark:text-zinc-200 hover:bg-[#f0ebe0] dark:hover:bg-[#262420]"
                  )}
                >
                  <BookMarked className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400 shrink-0" />
                  <span className="truncate flex-1">references.bib</span>
                  <span className="text-[10px] font-sans px-1 rounded bg-emerald-100/60 dark:bg-emerald-950 text-emerald-700 dark:text-emerald-300">
                    Bib
                  </span>
                </button>

                {/* Hierarchical Repo Tree for uploaded files & folders */}
                {repoTree.length > 0 && (
                  <div className="pt-2 space-y-0.5">
                    <div className="px-2 pb-1 text-[10px] font-sans font-semibold uppercase tracking-wider text-zinc-400">
                      Project Resources ({assets.length})
                    </div>
                    {renderRepoNodes(repoTree)}
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      )}

      {/* 3. Outline Tab View */}
      {activeSidebarTab === "outline" && (
        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {outlineItems.length === 0 ? (
            <div className="p-4 text-center text-muted dark:text-zinc-500 text-xs">
              <Hash className="w-6 h-6 mx-auto mb-1.5 text-zinc-400 opacity-60" />
              <p>No sections found in document.</p>
              <p className="text-[11px] text-zinc-400 mt-1">
                Add \section&#123;...&#125; to build the outline tree.
              </p>
            </div>
          ) : (
            outlineItems.map((item) => (
              <button
                key={item.id}
                type="button"
                data-testid={`outline-item-${item.line}`}
                onClick={() => onSelectOutlineItem?.(item.line, item.title)}
                className={cn(
                  "w-full py-1.5 px-2 rounded-lg text-left flex items-start gap-1.5 hover:bg-[#f0ebe0] dark:hover:bg-[#262420] transition-colors cursor-pointer group",
                  item.type === "section" &&
                    "font-semibold text-ink dark:text-zinc-100",
                  item.type === "subsection" &&
                    "pl-5 text-muted dark:text-zinc-300 text-[11px]",
                  item.type === "subsubsection" &&
                    "pl-8 text-muted/80 dark:text-zinc-400 text-[10px]"
                )}
                title={`Dòng ${item.line}`}
              >
                <span className="text-[10px] font-mono text-[#c15f3e] opacity-60 group-hover:opacity-100 pt-0.5">
                  L{item.line}
                </span>
                <span className="truncate flex-1 group-hover:underline">
                  {item.title}
                </span>
              </button>
            ))
          )}
        </div>
      )}
    </div>
  );
}
