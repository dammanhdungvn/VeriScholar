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
  X,
} from "lucide-react";
import { useShallow } from "zustand/react/shallow";
import { useWritingStore } from "../stores/useWritingStore";
import { draftsApi } from "../api/draftsApi";
import type { DraftAsset, WorkspaceFileNode } from "../types";
import { buildRepoTree, generateLatexSnippet, type RepoTreeNode } from "../lib/assetUtils";
import { collectDroppedEntries, uploadWorkspaceEntries } from "../lib/dropUploadUtils";
import { normalizeWorkspaceTree } from "../lib/workspaceTreeUtils";
import { ExplorerContextMenu, type ContextMenuTarget } from "./ExplorerContextMenu";
import { DeleteConfirmModal, MoveEntryModal } from "./ExplorerActionModals";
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
  onUploadAsset?: (targetDir?: string) => void;
  onAddToChat?: (path: string, isDir: boolean) => void;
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

function collectAllDirs(nodes: WorkspaceFileNode[]): string[] {
  const dirs: string[] = [];
  function traverse(items: WorkspaceFileNode[]) {
    for (const item of items) {
      if (item.type === "directory" || Boolean(item.children)) {
        dirs.push(item.path);
        if (item.children) traverse(item.children);
      }
    }
  }
  traverse(nodes);
  return dirs;
}

function collectAllPaths(nodes: WorkspaceFileNode[]): Set<string> {
  const paths = new Set<string>();
  function traverse(items: WorkspaceFileNode[]) {
    for (const item of items) {
      paths.add(item.path);
      if (item.children) traverse(item.children);
    }
  }
  traverse(nodes);
  return paths;
}

function getNextSiblingCopyPath(
  sourcePath: string,
  existingPaths: Set<string>
): string {
  const cleanSource = sourcePath.replace(/\/+$/, "");
  let candidate = `${cleanSource} copy`;
  let counter = 2;
  while (existingPaths.has(candidate)) {
    candidate = `${cleanSource} copy ${counter}`;
    counter += 1;
  }
  return candidate;
}

export function WritingSidebar({
  onSelectOutlineItem,
  onUploadAsset,
  onAddToChat,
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
    fileContents,
    fetchWorkspaceFiles,
    dirtyFiles,
    assetsVersion,
  } = useWritingStore(
    useShallow((s) => ({
      activeDraftId: s.activeDraftId,
      editorContent: s.editorContent,
      activeSidebarTab: s.activeSidebarTab,
      setActiveSidebarTab: s.setActiveSidebarTab,
      openAssetModal: s.openAssetModal,
      toggleFileTree: s.toggleFileTree,
      activeFile: s.activeFile,
      setActiveFile: s.setActiveFile,
      openWorkspaceFile: s.openWorkspaceFile,
      deleteWorkspaceFile: s.deleteWorkspaceFile,
      renameWorkspaceFile: s.renameWorkspaceFile,
      workspaceFiles: s.workspaceFiles,
      fileContents: s.fileContents,
      fetchWorkspaceFiles: s.fetchWorkspaceFiles,
      dirtyFiles: s.dirtyFiles,
      assetsVersion: s.assetsVersion,
    }))
  );

  const [assets, setAssets] = useState<DraftAsset[]>([]);
  const [collapsedDirs, setCollapsedDirs] = useState<Set<string>>(new Set());

  // IDE Action Modals & Context Menu State
  const [contextMenu, setContextMenu] = useState<{
    x: number;
    y: number;
    target: ContextMenuTarget | null;
  } | null>(null);

  const [deleteModal, setDeleteModal] = useState<{
    path: string;
    isDir: boolean;
  } | null>(null);

  const [moveModal, setMoveModal] = useState<{
    path: string;
    isDir: boolean;
  } | null>(null);

  const [clipboard, setClipboard] = useState<{
    path: string;
    isDir: boolean;
    operation: "cut" | "copy";
  } | null>(null);

  const [inlineInputState, setInlineInputState] = useState<{
    type: "new-file" | "new-folder" | "rename";
    parentDir: string;
    targetPath?: string;
    initialValue: string;
  } | null>(null);

  const [inlineInputValue, setInlineInputValue] = useState("");
  const [dragOverDir, setDragOverDir] = useState<string | null>(null);
  const [feedbackMessage, setFeedbackMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const reportExplorerError = (fallback: string, err: unknown) => {
    const detail = err instanceof Error ? err.message : typeof err === "string" ? err : "";
    setErrorMessage(detail ? `${fallback}: ${detail}` : fallback);
  };

  useEffect(() => {
    if (!feedbackMessage) return;
    const timer = setTimeout(() => setFeedbackMessage(null), 4000);
    return () => clearTimeout(timer);
  }, [feedbackMessage]);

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
  const normalizedWorkspaceFiles = useMemo(
    () => normalizeWorkspaceTree(workspaceFiles || []),
    [workspaceFiles]
  );
  const availableDirs = useMemo(
    () => collectAllDirs(normalizedWorkspaceFiles),
    [normalizedWorkspaceFiles]
  );
  const existingPaths = useMemo(
    () => collectAllPaths(normalizedWorkspaceFiles),
    [normalizedWorkspaceFiles]
  );

  const toggleDir = (dirPath: string) => {
    setCollapsedDirs((prev) => {
      const next = new Set(prev);
      if (next.has(dirPath)) next.delete(dirPath);
      else next.add(dirPath);
      return next;
    });
  };

  const expandDirectoryChain = (dirPath: string) => {
    if (!dirPath) return;
    const parts = dirPath.split("/").filter(Boolean);
    if (parts.length === 0) return;
    setCollapsedDirs((prev) => {
      const next = new Set(prev);
      let current = "";
      for (const part of parts) {
        current = current ? `${current}/${part}` : part;
        next.delete(current);
      }
      return next;
    });
  };

  const handleScopedDragOver = (e: React.DragEvent, targetDir: string) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.dataTransfer) {
      try {
        const hasFiles = Array.from(e.dataTransfer.types || []).includes("Files");
        e.dataTransfer.dropEffect = hasFiles ? "copy" : "move";
      } catch {
        // Ignore restricted/synthetic DataTransfer in test environments
      }
    }
    setDragOverDir(targetDir);
  };

  const handleScopedDragLeave = (e: React.DragEvent, targetDir: string) => {
    e.preventDefault();
    e.stopPropagation();
    if (!e.currentTarget.contains(e.relatedTarget as Node | null) && dragOverDir === targetDir) {
      setDragOverDir(null);
    }
  };

  const handleStartNewFile = (parentDir: string = "") => {
    expandDirectoryChain(parentDir);
    setInlineInputState({
      type: "new-file",
      parentDir,
      initialValue: "",
    });
    setInlineInputValue("");
  };

  const handleStartNewFolder = (parentDir: string = "") => {
    expandDirectoryChain(parentDir);
    setInlineInputState({
      type: "new-folder",
      parentDir,
      initialValue: "",
    });
    setInlineInputValue("");
  };

  const handleStartRename = (path: string, _isDir?: boolean) => {
    if (path === "main.tex") return;
    const name = path.split("/").pop() || path;
    setInlineInputState({
      type: "rename",
      parentDir: "",
      targetPath: path,
      initialValue: name,
    });
    setInlineInputValue(name);
  };

  const commitInlineInput = async () => {
    if (!inlineInputState || !inlineInputValue.trim() || !activeDraftId) {
      setInlineInputState(null);
      return;
    }
    const val = inlineInputValue.trim();
    const { type, parentDir, targetPath } = inlineInputState;
    setInlineInputState(null);

    try {
      setErrorMessage(null);
      if (type === "new-file" || type === "new-folder") {
        if (val.includes("\\")) {
          setErrorMessage("Invalid path: parent traversal ('..') is not allowed.");
          return;
        }
        const normalizedVal = val
          .replace(/^\/+|\/+$/g, "")
          .replace(/\/+/g, "/")
          .trim();
        if (!normalizedVal) return;
        const segments = normalizedVal.split("/").map((seg) => seg.trim());
        if (segments.some((seg) => !seg || seg === ".." || seg === ".")) {
          setErrorMessage("Invalid path: parent traversal ('..') or '.' segments are not allowed.");
          return;
        }
        const cleanVal = segments.join("/");
        const cleanParent = parentDir
          .trim()
          .replace(/^\/+|\/+$/g, "")
          .replace(/\/+/g, "/");
        const fullPath = cleanParent ? `${cleanParent}/${cleanVal}` : cleanVal;

        if (type === "new-file") {
          if (typeof draftsApi.saveWorkspaceFileContent === "function") {
            const savedRes = await draftsApi.saveWorkspaceFileContent(activeDraftId, fullPath, "");
            useWritingStore.getState().syncDraftVersion((savedRes as unknown as { version?: number })?.version);
          }
          useWritingStore.setState((s) => ({
            fileContents: {
              ...s.fileContents,
              [fullPath]: s.fileContents[fullPath] ?? "",
            },
          }));
          const parentChain = fullPath.includes("/")
            ? fullPath.slice(0, fullPath.lastIndexOf("/"))
            : "";
          expandDirectoryChain(parentChain);
          await openWorkspaceFile(fullPath);
          await fetchWorkspaceFiles(activeDraftId);
        } else {
          if (typeof draftsApi.createWorkspaceFolder === "function") {
            await draftsApi.createWorkspaceFolder(activeDraftId, fullPath);
          }
          expandDirectoryChain(fullPath);
          await fetchWorkspaceFiles(activeDraftId);
        }
      } else if (type === "rename" && targetPath) {
        const parent = targetPath.includes("/")
          ? targetPath.substring(0, targetPath.lastIndexOf("/"))
          : "";
        const newPath = val.includes("/") ? val : (parent ? `${parent}/${val}` : val);
        if (newPath !== targetPath) {
          if (typeof draftsApi.renameWorkspaceEntry === "function") {
            const renRes = await draftsApi.renameWorkspaceEntry(activeDraftId, targetPath, newPath);
            useWritingStore.getState().syncDraftVersion((renRes as unknown as { version?: number })?.version);
          }
          renameWorkspaceFile(targetPath, newPath);
          await fetchWorkspaceFiles(activeDraftId);
        }
      }
    } catch (err) {
      reportExplorerError("Failed to update workspace entry", err);
    }
  };

  const handlePaste = async (targetDir: string) => {
    if (!clipboard || !activeDraftId) return;

    if (
      clipboard.isDir &&
      (targetDir === clipboard.path || targetDir.startsWith(`${clipboard.path}/`))
    ) {
      setErrorMessage(
        `Cannot paste folder "${clipboard.path}" into itself or a subfolder.`
      );
      return;
    }

    const baseName = clipboard.path.split("/").pop() || clipboard.path;
    const rawNewPath = targetDir ? `${targetDir}/${baseName}` : baseName;
    const newPath =
      clipboard.operation === "copy" && clipboard.isDir && rawNewPath === clipboard.path
        ? getNextSiblingCopyPath(clipboard.path, existingPaths)
        : rawNewPath;

    try {
      setErrorMessage(null);
      if (clipboard.operation === "copy") {
        if (typeof draftsApi.copyWorkspaceEntry === "function") {
          await draftsApi.copyWorkspaceEntry(activeDraftId, clipboard.path, newPath);
        }
        expandDirectoryChain(targetDir);
        await fetchWorkspaceFiles(activeDraftId);
        setFeedbackMessage(`Copied to ${newPath}`);
      } else {
        if (newPath !== clipboard.path) {
          if (typeof draftsApi.renameWorkspaceEntry === "function") {
            await draftsApi.renameWorkspaceEntry(activeDraftId, clipboard.path, newPath);
          }
          renameWorkspaceFile(clipboard.path, newPath);
          expandDirectoryChain(targetDir);
          await fetchWorkspaceFiles(activeDraftId);
          setFeedbackMessage(`Moved to ${newPath}`);
        }
        setClipboard(null);
      }
    } catch (err) {
      reportExplorerError("Failed to paste workspace entry", err);
    }
  };

  const handleDuplicate = async (path: string, isDir: boolean) => {
    if (!activeDraftId) return;
    const targetPath = isDir ? getNextSiblingCopyPath(path, existingPaths) : path;
    try {
      setErrorMessage(null);
      if (typeof draftsApi.copyWorkspaceEntry === "function") {
        await draftsApi.copyWorkspaceEntry(activeDraftId, path, targetPath);
      }
      const parentDir = path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : "";
      expandDirectoryChain(parentDir);
      await fetchWorkspaceFiles(activeDraftId);
      setFeedbackMessage(`Duplicated ${path}`);
    } catch (err) {
      reportExplorerError("Failed to duplicate entry", err);
    }
  };

  const handleCopyLatexSnippet = (path: string) => {
    const leafName = path.split("/").pop() || path;
    const snippet = generateLatexSnippet({
      id: path,
      draft_id: activeDraftId || "",
      asset_type: "supplementary",
      filename: path,
      file_size_bytes: 0,
      storage_url: "",
      created_at: "",
    });
    if (navigator.clipboard?.writeText) {
      void Promise.resolve(navigator.clipboard.writeText(snippet)).catch(() => {});
    }
    setFeedbackMessage(`Copied LaTeX snippet for ${leafName}`);
  };

  const handleCollapseAll = () => {
    setCollapsedDirs(new Set(availableDirs));
  };

  const handleDropOnDir = async (e: React.DragEvent, targetDir: string) => {
    e.preventDefault();
    e.stopPropagation();
    setDragOverDir(null);

    const internalData =
      typeof e.dataTransfer?.getData === "function"
        ? e.dataTransfer.getData("application/x-verischolar-path")
        : "";

    // 1. External OS file / folder drop upload
    const hasExternalDrop =
      !internalData &&
      Boolean(
        (e.dataTransfer?.items && e.dataTransfer.items.length > 0) ||
          (e.dataTransfer?.files && e.dataTransfer.files.length > 0)
      );

    if (hasExternalDrop) {
      if (!activeDraftId || typeof draftsApi.uploadWorkspaceFile !== "function") return;
      try {
        setErrorMessage(null);
        const entries = await collectDroppedEntries(e.dataTransfer);
        if (entries.length === 0) return;

        const { uploaded, rejected } = await uploadWorkspaceEntries(
          activeDraftId,
          entries,
          targetDir
        );
        if (rejected.length > 0) {
          const preview = rejected
            .slice(0, 3)
            .map((r) => `${r.relpath} (${r.reason})`)
            .join("; ");
          const suffix = rejected.length > 3 ? ` and ${rejected.length - 3} more` : "";
          setErrorMessage(`Upload rejected: ${preview}${suffix}`);
          return;
        }
        if (uploaded.length === 0) {
          setFeedbackMessage("No supported LaTeX files found in drop.");
          return;
        }

        expandDirectoryChain(targetDir);
        await fetchWorkspaceFiles(activeDraftId);
        setFeedbackMessage(
          targetDir ? `Uploaded to ${targetDir}/` : "Uploaded to workspace root"
        );
      } catch (err) {
        reportExplorerError("Failed to upload file", err);
      }
      return;
    }

    // 2. Internal Drag-and-Drop move
    const data = internalData;
    if (!data || !activeDraftId) return;

    try {
      setErrorMessage(null);
      const { path: sourcePath, isDir } = JSON.parse(data);
      if (!sourcePath) return;

      const baseName = sourcePath.split("/").pop()!;
      const newPath = targetDir ? `${targetDir}/${baseName}` : baseName;

      // Loop guard & no-op check:
      if (newPath === sourcePath) return;
      if (isDir && (targetDir === sourcePath || targetDir.startsWith(sourcePath + "/"))) {
        setErrorMessage(`Cannot move folder "${sourcePath}" into itself or a subfolder.`);
        return;
      }

      if (typeof draftsApi.renameWorkspaceEntry === "function") {
        await draftsApi.renameWorkspaceEntry(activeDraftId, sourcePath, newPath);
      }
      renameWorkspaceFile(sourcePath, newPath);
      expandDirectoryChain(targetDir);
      await fetchWorkspaceFiles(activeDraftId);
      setFeedbackMessage(`Moved to ${newPath}`);
    } catch (err) {
      reportExplorerError("Failed to move dropped entry", err);
    }
  };

  const handleDownloadFile = async (path: string) => {
    if (!activeDraftId) return;
    const leafName = path.split("/").pop() || path;
    const ext = leafName.includes(".")
      ? leafName.split(".").pop()?.toLowerCase() || ""
      : "";
    const isBinary = ["png", "jpg", "jpeg", "pdf", "svg", "gif", "webp"].includes(ext);

    let objectUrl: string | null = null;
    try {
      setErrorMessage(null);
      let blob: Blob;
      if (isBinary) {
        blob = await draftsApi.getWorkspaceRawBlob(activeDraftId, path);
      } else {
        const cached = fileContents?.[path];
        let content = cached;
        if (content === undefined) {
          const res = await draftsApi.getWorkspaceFileContent(activeDraftId, path);
          content = res.content;
        }
        blob = new Blob([content], { type: "text/plain;charset=utf-8" });
      }

      objectUrl = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = objectUrl;
      link.download = leafName;
      document.body.appendChild(link);
      try {
        link.click();
      } finally {
        link.remove();
      }
      setFeedbackMessage(`Downloaded ${leafName}`);
    } catch (err) {
      reportExplorerError("Failed to download file", err);
    } finally {
      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
    }
  };

  const handleRowContextMenu = (
    e: React.MouseEvent,
    target: ContextMenuTarget | null
  ) => {
    e.preventDefault();
    e.stopPropagation();
    setContextMenu({
      x: e.clientX,
      y: e.clientY,
      target,
    });
  };

  const handleRowKeyDown = (
    e: React.KeyboardEvent,
    path: string,
    isDir: boolean
  ) => {
    const targetTag = (e.target as HTMLElement | null)?.tagName;
    if (targetTag === "INPUT" || targetTag === "TEXTAREA") {
      return;
    }

    if (e.key === "F2" && path !== "main.tex") {
      e.preventDefault();
      handleStartRename(path, isDir);
    } else if (e.key === "Delete" && path !== "main.tex") {
      e.preventDefault();
      setDeleteModal({ path, isDir });
    }
  };

  const renderWorkspaceNodes = (
    nodes: WorkspaceFileNode[],
    depth = 0
  ): React.ReactNode => {
    return nodes.map((node) => {
      const isDir = node.type === "directory" || Boolean(node.children);
      const safePath = node.path.replace(/[/.]/g, "-");
      const isCut = clipboard?.operation === "cut" && clipboard.path === node.path;
      const isRenamingThis =
        inlineInputState?.type === "rename" && inlineInputState.targetPath === node.path;

      if (isDir) {
        const isCreatingInThis =
          inlineInputState &&
          (inlineInputState.type === "new-file" || inlineInputState.type === "new-folder") &&
          inlineInputState.parentDir === node.path;
        const isExpanded = !collapsedDirs.has(node.path) || Boolean(isCreatingInThis);
        const isDragOver = dragOverDir === node.path;

        return (
          <div
            key={node.path}
            data-testid={`folder-subtree-${safePath}`}
            onDragOver={(e) => handleScopedDragOver(e, node.path)}
            onDragLeave={(e) => handleScopedDragLeave(e, node.path)}
            onDragEnd={() => setDragOverDir(null)}
            onDrop={(e) => handleDropOnDir(e, node.path)}
            className={cn(
              "rounded-md transition-colors",
              isDragOver && "bg-coral-500/10 ring-1 ring-inset ring-coral-500/40"
            )}
          >
            <div
              data-testid={`repo-folder-${safePath}`}
              draggable
              onDragStart={(e) => {
                e.dataTransfer.setData(
                  "application/x-verischolar-path",
                  JSON.stringify({ path: node.path, isDir: true })
                );
                e.dataTransfer.effectAllowed = "move";
              }}
              onContextMenu={(e) =>
                handleRowContextMenu(e, {
                  path: node.path,
                  name: node.name,
                  isDir: true,
                })
              }
              tabIndex={0}
              onKeyDown={(e) => handleRowKeyDown(e, node.path, true)}
              className={cn(
                "flex items-center group/folder rounded-md hover:bg-[#f0ebe0] dark:hover:bg-[#262420] transition-colors outline-none",
                isDragOver && "bg-coral-500/20 ring-1 ring-coral-500",
                isCut && "opacity-40"
              )}
            >
              <button
                type="button"
                onClick={() => toggleDir(node.path)}
                className="flex-1 pl-2 pr-2 py-1 flex items-center gap-1.5 text-left text-ink/90 dark:text-zinc-300 transition-colors cursor-pointer min-w-0"
                title={`Folder ${node.path}`}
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
                {isRenamingThis ? (
                  <input
                    type="text"
                    autoFocus
                    data-testid="explorer-inline-input"
                    value={inlineInputValue}
                    onClick={(e) => e.stopPropagation()}
                    onChange={(e) => setInlineInputValue(e.target.value)}
                    onKeyDown={(e) => {
                      e.stopPropagation();
                      if (e.key === "Enter") {
                        e.preventDefault();
                        commitInlineInput();
                      } else if (e.key === "Escape") {
                        e.preventDefault();
                        setInlineInputState(null);
                      }
                    }}
                    className="flex-1 px-1 py-0.5 text-xs bg-white dark:bg-[#1f1d1a] text-ink dark:text-zinc-100 border border-coral-500 rounded outline-none font-sans"
                  />
                ) : (
                  <span className="truncate text-[11px] font-medium">{node.name}</span>
                )}
              </button>

              <div className="hidden group-hover/folder:flex items-center gap-0.5 pr-1.5 shrink-0">
                <button
                  type="button"
                  title="New File"
                  onClick={(e) => {
                    e.stopPropagation();
                    handleStartNewFile(node.path);
                  }}
                  className="p-0.5 hover:text-ink dark:hover:text-zinc-100 text-zinc-400 cursor-pointer"
                >
                  <FilePlus className="w-3 h-3" />
                </button>
                <button
                  type="button"
                  title="New Folder"
                  onClick={(e) => {
                    e.stopPropagation();
                    handleStartNewFolder(node.path);
                  }}
                  className="p-0.5 hover:text-ink dark:hover:text-zinc-100 text-zinc-400 cursor-pointer"
                >
                  <FolderPlus className="w-3 h-3" />
                </button>
                <button
                  type="button"
                  data-testid={`rename-folder-${safePath}`}
                  onClick={(e) => {
                    e.stopPropagation();
                    handleStartRename(node.path, true);
                  }}
                  className="p-0.5 hover:text-ink dark:hover:text-zinc-100 text-zinc-400 cursor-pointer"
                  title="Rename (F2)"
                >
                  <Edit2 className="w-3 h-3" />
                </button>
                <button
                  type="button"
                  data-testid={`delete-folder-${safePath}`}
                  onClick={(e) => {
                    e.stopPropagation();
                    setDeleteModal({ path: node.path, isDir: true });
                  }}
                  className="p-0.5 hover:text-rose-500 text-zinc-400 cursor-pointer"
                  title="Delete"
                >
                  <Trash2 className="w-3 h-3" />
                </button>
              </div>
            </div>

            {isExpanded && (
              <div
                data-testid={`folder-children-${safePath}`}
                className="ml-[14px] pl-1.5 py-0.5 border-l border-stone-300/80 dark:border-zinc-700/80 space-y-0.5"
              >
                {isCreatingInThis && (
                  <div
                    data-testid="inline-input-row"
                    className="pl-2 pr-2 py-1 bg-coral-500/10 border-b border-coral-500/30 flex items-center gap-1.5 animate-in fade-in rounded-r"
                  >
                    {inlineInputState.type === "new-folder" ? (
                      <Folder className="w-3.5 h-3.5 text-coral-600 shrink-0" />
                    ) : (
                      <FileCode className="w-3.5 h-3.5 text-coral-600 shrink-0" />
                    )}
                    <input
                      type="text"
                      autoFocus
                      data-testid="explorer-inline-input"
                      value={inlineInputValue}
                      onChange={(e) => setInlineInputValue(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") {
                          e.preventDefault();
                          commitInlineInput();
                        } else if (e.key === "Escape") {
                          e.preventDefault();
                          setInlineInputState(null);
                        }
                      }}
                      className="flex-1 px-1.5 py-0.5 text-xs bg-white dark:bg-[#1f1d1a] text-ink dark:text-zinc-100 border border-coral-500 rounded outline-none font-sans"
                      placeholder={
                        inlineInputState.type === "new-folder"
                          ? "folder-name"
                          : "filename.tex"
                      }
                    />
                  </div>
                )}
                {node.children && node.children.length > 0 ? (
                  renderWorkspaceNodes(node.children, depth + 1)
                ) : !isCreatingInThis ? (
                  <div
                    data-testid={`folder-empty-${safePath}`}
                    className="px-2 py-0.5 text-[11px] italic text-zinc-400 dark:text-zinc-500 select-none"
                  >
                    Empty folder
                  </div>
                ) : null}
              </div>
            )}
          </div>
        );
      }

      const isMain = node.path === "main.tex";
      const isBib = node.path === "references.bib";
      const isActive = activeFile === node.path;
      const isDirty = Boolean(dirtyFiles[node.path]);
      const parentDir = node.path.includes("/")
        ? node.path.slice(0, node.path.lastIndexOf("/"))
        : "";

      const testId = isMain
        ? "file-main-tex"
        : isBib
        ? "file-references-bib"
        : `file-${safePath}`;

      return (
        <div
          key={node.path}
          draggable={!isMain}
          onDragStart={(e) => {
            if (isMain) {
              e.preventDefault();
              return;
            }
            e.dataTransfer.setData(
              "application/x-verischolar-path",
              JSON.stringify({ path: node.path, isDir: false })
            );
            e.dataTransfer.effectAllowed = "move";
          }}
          onDragOver={(e) => handleScopedDragOver(e, parentDir)}
          onDragLeave={(e) => handleScopedDragLeave(e, parentDir)}
          onDragEnd={() => setDragOverDir(null)}
          onDrop={(e) => handleDropOnDir(e, parentDir)}
          onContextMenu={(e) =>
            handleRowContextMenu(e, {
              path: node.path,
              name: node.name,
              isDir: false,
            })
          }
          tabIndex={0}
          onKeyDown={(e) => handleRowKeyDown(e, node.path, false)}
          className={cn(
            "w-full pl-2 pr-1.5 py-1 rounded-md flex items-center gap-1.5 text-left transition-colors group/file cursor-pointer outline-none",
            isActive
              ? "bg-stone-500/10 text-ink dark:text-zinc-100 font-semibold"
              : "text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-200 hover:bg-[#f0ebe0] dark:hover:bg-[#262420]",
            isCut && "opacity-40"
          )}
          onClick={() => openWorkspaceFile(node.path)}
          data-testid={testId}
          title={node.path}
        >
          <span
            data-testid="file-chevron-spacer"
            className="w-3 shrink-0"
            aria-hidden="true"
          />
          {getFileIcon(node.name)}
          {isRenamingThis ? (
            <input
              type="text"
              autoFocus
              data-testid="explorer-inline-input"
              value={inlineInputValue}
              onClick={(e) => e.stopPropagation()}
              onChange={(e) => setInlineInputValue(e.target.value)}
              onKeyDown={(e) => {
                e.stopPropagation();
                if (e.key === "Enter") {
                  e.preventDefault();
                  commitInlineInput();
                } else if (e.key === "Escape") {
                  e.preventDefault();
                  setInlineInputState(null);
                }
              }}
              className="flex-1 px-1 py-0.5 text-xs bg-white dark:bg-[#1f1d1a] text-ink dark:text-zinc-100 border border-coral-500 rounded outline-none font-sans"
            />
          ) : (
            <span className="truncate flex-1 text-[11px]">{node.name}</span>
          )}

          {isDirty && (
            <span
              data-testid={`dirty-indicator-${safePath}`}
              className="text-amber-500 font-bold px-1 text-xs shrink-0"
              title="Unsaved changes"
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

          {/* Quick Rename & Delete actions on hover */}
          {!isMain && (
            <div className="hidden group-hover/file:flex items-center gap-0.5 ml-auto shrink-0">
              <button
                type="button"
                data-testid={`rename-file-${safePath}`}
                onClick={(e) => {
                  e.stopPropagation();
                  handleStartRename(node.path, false);
                }}
                className="p-0.5 hover:text-ink dark:hover:text-zinc-100 text-zinc-400 cursor-pointer"
                title="Rename (F2)"
              >
                <Edit2 className="w-3 h-3" />
              </button>
              <button
                type="button"
                data-testid={`delete-file-${safePath}`}
                onClick={(e) => {
                  e.stopPropagation();
                  setDeleteModal({ path: node.path, isDir: false });
                }}
                className="p-0.5 hover:text-rose-500 text-zinc-400 cursor-pointer"
                title="Delete"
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
              title={`Folder ${node.path}`}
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
      return (
        <div
          key={asset?.id || node.path}
          data-testid={asset ? `asset-${asset.id}` : `asset-path-${node.path}`}
          style={{ paddingLeft: `${8 + depth * 12}px` }}
          className="w-full pr-2 py-1 rounded-md flex items-center gap-2 text-left text-muted dark:text-zinc-400 hover:bg-[#f0ebe0] dark:hover:bg-[#262420] transition-colors"
        >
          {getFileIcon(node.name)}
          <span className="truncate flex-1 text-[11px]">{node.name}</span>
        </div>
      );
    });
  };

  // Outline generation
  const outlineItems = useMemo(() => {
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
      charCount += lineText.length + 1;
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
              <span className="px-1.5 py-0.2 rounded-full text-[10px] font-sans tabular-nums bg-stone-500/10 text-ink dark:text-zinc-200">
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
          title="Collapse Sidebar"
        >
          <PanelLeftClose className="w-4 h-4" />
        </button>
      </div>

      {/* 2. File Tree Tab View */}
      {activeSidebarTab === "files" && (
        <div
          className="flex-1 flex flex-col overflow-hidden"
          onContextMenu={(e) => handleRowContextMenu(e, null)}
          onDragOver={(e) => handleScopedDragOver(e, "")}
          onDragLeave={(e) => handleScopedDragLeave(e, "")}
          onDrop={(e) => handleDropOnDir(e, "")}
        >
          {/* Action buttons toolbar: + File, + Folder, Upload */}
          <div className="p-2 border-b border-[#ece8df] dark:border-[#2a2824] flex items-center gap-1 text-[11px] text-muted dark:text-zinc-400">
            <button
              type="button"
              data-testid="sidebar-new-file-btn"
              onClick={() => handleStartNewFile("")}
              className="p-1 rounded hover:bg-[#eae4d9] dark:hover:bg-[#282622] text-ink dark:text-zinc-200 flex items-center gap-1 cursor-pointer transition-colors"
              title="New File"
            >
              <FilePlus className="w-3.5 h-3.5 text-[#c15f3e]" />
              <span>+ File</span>
            </button>

            <button
              type="button"
              data-testid="sidebar-new-folder-btn"
              onClick={() => handleStartNewFolder("")}
              className="p-1 rounded hover:bg-[#eae4d9] dark:hover:bg-[#282622] text-ink dark:text-zinc-200 flex items-center gap-1 cursor-pointer transition-colors"
              title="New Folder"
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
              title="Upload Assets (.bib, .png, .sty, .zip)"
            >
              <Upload className="w-3.5 h-3.5 text-[#c15f3e]" />
              <span>Upload</span>
            </button>
          </div>

          {/* Explorer Error Banner */}
          {errorMessage && (
            <div
              role="alert"
              data-testid="explorer-error-banner"
              className="mx-2 my-1 px-2.5 py-1.5 rounded-md bg-rose-500/10 border border-rose-500/30 text-[11px] text-rose-700 dark:text-rose-300 flex items-center justify-between animate-in fade-in"
            >
              <span className="truncate">{errorMessage}</span>
              <button
                type="button"
                aria-label="Dismiss error"
                onClick={() => setErrorMessage(null)}
                className="p-0.5 hover:text-rose-900 dark:hover:text-rose-100 text-rose-500 cursor-pointer shrink-0 ml-1"
              >
                <X className="w-3 h-3" />
              </button>
            </div>
          )}

          {/* Explorer Feedback Banner for Cut / Copy / Path */}
          {feedbackMessage && (
            <div
              data-testid="explorer-feedback-banner"
              className="mx-2 my-1 px-2.5 py-1 rounded-md bg-stone-100 dark:bg-[#252320] border border-stone-200 dark:border-[#38342e] text-[11px] text-ink/80 dark:text-zinc-300 flex items-center justify-between animate-in fade-in"
            >
              <span className="truncate">{feedbackMessage}</span>
              <button
                type="button"
                onClick={() => setFeedbackMessage(null)}
                className="p-0.5 hover:text-ink dark:hover:text-zinc-100 text-zinc-400 cursor-pointer shrink-0 ml-1"
              >
                <X className="w-3 h-3" />
              </button>
            </div>
          )}

          {/* Inline Input for New File / New Folder at Root */}
          {inlineInputState &&
            (inlineInputState.type === "new-file" || inlineInputState.type === "new-folder") &&
            !inlineInputState.parentDir && (
              <div
                data-testid="inline-input-row"
                className="px-2 py-1.5 bg-coral-500/10 border-b border-coral-500/30 flex items-center gap-1.5 animate-in fade-in"
              >
                {inlineInputState.type === "new-folder" ? (
                  <Folder className="w-3.5 h-3.5 text-coral-600 shrink-0" />
                ) : (
                  <FileCode className="w-3.5 h-3.5 text-coral-600 shrink-0" />
                )}
                <input
                  type="text"
                  autoFocus
                  data-testid="explorer-inline-input"
                  value={inlineInputValue}
                  onChange={(e) => setInlineInputValue(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      commitInlineInput();
                    } else if (e.key === "Escape") {
                      e.preventDefault();
                      setInlineInputState(null);
                    }
                  }}
                  className="flex-1 px-1.5 py-0.5 text-xs bg-white dark:bg-[#1f1d1a] text-ink dark:text-zinc-100 border border-coral-500 rounded outline-none font-sans"
                  placeholder={
                    inlineInputState.type === "new-folder"
                      ? "folder-name"
                      : "filename.tex"
                  }
                />
              </div>
            )}

          {/* File Tree List */}
          <div
            data-testid="explorer-file-tree"
            className={cn(
              "flex-1 overflow-y-auto p-2 space-y-0.5 font-sans text-xs transition-colors",
              dragOverDir === "" && "bg-coral-500/5 ring-1 ring-inset ring-coral-500/30 rounded-md"
            )}
          >
            {normalizedWorkspaceFiles.length > 0 ? (
              renderWorkspaceNodes(normalizedWorkspaceFiles)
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
                    "pl-4 text-ink/90 dark:text-zinc-300",
                  item.type === "subsubsection" &&
                    "pl-6 text-muted dark:text-zinc-400"
                )}
              >
                <Hash className="w-3.5 h-3.5 text-zinc-400 group-hover:text-[#c15f3e] shrink-0 mt-0.5" />
                <span className="truncate flex-1 font-sans">{item.title}</span>
                <span className="text-[10px] font-sans tabular-nums text-zinc-400 shrink-0">
                  L{item.line}
                </span>
              </button>
            ))
          )}
        </div>
      )}

      {/* Positioned VS Code Explorer Context Menu */}
      {contextMenu && (
        <ExplorerContextMenu
          x={contextMenu.x}
          y={contextMenu.y}
          target={contextMenu.target}
          hasClipboard={Boolean(clipboard)}
          onClose={() => setContextMenu(null)}
          onOpen={(path) => openWorkspaceFile(path)}
          onAddToChat={(path, isDir) => onAddToChat?.(path, isDir)}
          onNewFile={(parentDir) => handleStartNewFile(parentDir)}
          onNewFolder={(parentDir) => handleStartNewFolder(parentDir)}
          onUploadHere={(dir) => {
            if (onUploadAsset) onUploadAsset(dir);
            else openAssetModal(dir);
          }}
          onCollapseAll={() => handleCollapseAll()}
          onCut={(path, isDir) => {
            if (path === "main.tex") return;
            setClipboard({ path, isDir, operation: "cut" });
            setFeedbackMessage(`Cut ${path}. Ready to paste.`);
          }}
          onCopy={(path, isDir) => {
            setClipboard({ path, isDir, operation: "copy" });
            setFeedbackMessage(`Copied ${path}. Ready to paste.`);
          }}
          onPaste={(targetDir) => void handlePaste(targetDir)}
          onDuplicate={(path, isDir) => void handleDuplicate(path, isDir)}
          onMoveTo={(path, isDir) => {
            if (path === "main.tex") return;
            setMoveModal({ path, isDir });
          }}
          onDownload={(path) => void handleDownloadFile(path)}
          onCopyRelativePath={(path) => {
            if (navigator.clipboard?.writeText) {
              void Promise.resolve(navigator.clipboard.writeText(path)).catch(() => {});
            }
            setFeedbackMessage(`Copied path: ${path}`);
          }}
          onCopyLatexSnippet={(path) => handleCopyLatexSnippet(path)}
          onRename={(path, isDir) => {
            if (path === "main.tex") return;
            handleStartRename(path, isDir);
          }}
          onDelete={(path, isDir) => {
            if (path === "main.tex") return;
            setDeleteModal({ path, isDir });
          }}
        />
      )}

      {/* Delete Confirmation Modal */}
      <DeleteConfirmModal
        isOpen={Boolean(deleteModal)}
        targetPath={deleteModal?.path || null}
        isDir={deleteModal?.isDir}
        onClose={() => setDeleteModal(null)}
        onConfirm={async (path) => {
          if (!activeDraftId) return;
          try {
            setErrorMessage(null);
            if (typeof draftsApi.deleteWorkspaceEntry === "function") {
              const delRes = await draftsApi.deleteWorkspaceEntry(activeDraftId, path);
              useWritingStore.getState().syncDraftVersion((delRes as unknown as { version?: number })?.version);
            }
            deleteWorkspaceFile(path);
            await fetchWorkspaceFiles(activeDraftId);
            setFeedbackMessage(`Deleted ${path}`);
          } catch (err) {
            reportExplorerError("Failed to delete entry", err);
          }
        }}
      />

      {/* Move Entry Modal */}
      <MoveEntryModal
        isOpen={Boolean(moveModal)}
        targetPath={moveModal?.path || null}
        isDir={moveModal?.isDir}
        availableDirs={availableDirs}
        onClose={() => setMoveModal(null)}
        onConfirm={async (sourcePath, destDir) => {
          if (!activeDraftId) return;
          const baseName = sourcePath.split("/").pop()!;
          const newPath = destDir ? `${destDir}/${baseName}` : baseName;
          if (newPath === sourcePath) return;

          try {
            setErrorMessage(null);
            if (typeof draftsApi.renameWorkspaceEntry === "function") {
              await draftsApi.renameWorkspaceEntry(activeDraftId, sourcePath, newPath);
            }
            renameWorkspaceFile(sourcePath, newPath);
            await fetchWorkspaceFiles(activeDraftId);
            setFeedbackMessage(`Moved to ${newPath}`);
          } catch (err) {
            reportExplorerError("Failed to move entry", err);
          }
        }}
      />
    </div>
  );
}
