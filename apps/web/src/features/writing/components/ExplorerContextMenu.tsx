import { useEffect, useRef } from "react";
import { createPortal } from "react-dom";
import {
  FileCode,
  FilePlus,
  FolderPlus,
  MessageSquare,
  Scissors,
  Copy,
  CopyPlus,
  Clipboard,
  FolderInput,
  Download,
  Upload,
  Link,
  Code2,
  Edit2,
  Trash2,
  ChevronsDownUp,
} from "lucide-react";
import { cn } from "@/lib/utils";

export interface ContextMenuTarget {
  path: string;
  name: string;
  isDir: boolean;
}

export interface ExplorerContextMenuProps {
  x: number;
  y: number;
  target: ContextMenuTarget | null;
  hasClipboard: boolean;
  onClose: () => void;
  onOpen?: (path: string) => void;
  onAddToChat?: (path: string, isDir: boolean) => void;
  onNewFile?: (parentDir: string) => void;
  onNewFolder?: (parentDir: string) => void;
  onUploadHere?: (targetDir: string) => void;
  onCollapseAll?: () => void;
  onCut?: (path: string, isDir: boolean) => void;
  onCopy?: (path: string, isDir: boolean) => void;
  onPaste?: (targetDir: string) => void;
  onDuplicate?: (path: string, isDir: boolean) => void;
  onMoveTo?: (path: string, isDir: boolean) => void;
  onDownload?: (path: string) => void;
  onCopyRelativePath?: (path: string) => void;
  onCopyLatexSnippet?: (path: string) => void;
  onRename?: (path: string, isDir: boolean) => void;
  onDelete?: (path: string, isDir: boolean) => void;
}

export function ExplorerContextMenu({
  x,
  y,
  target,
  hasClipboard,
  onClose,
  onOpen,
  onAddToChat,
  onNewFile,
  onNewFolder,
  onUploadHere,
  onCollapseAll,
  onCut,
  onCopy,
  onPaste,
  onDuplicate,
  onMoveTo,
  onDownload,
  onCopyRelativePath,
  onCopyLatexSnippet,
  onRename,
  onDelete,
}: ExplorerContextMenuProps) {
  const menuRef = useRef<HTMLDivElement>(null);
  const onCloseRef = useRef(onClose);

  useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  useEffect(() => {
    const handleOutsideClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        onCloseRef.current();
      }
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onCloseRef.current();
      }
    };

    document.addEventListener("mousedown", handleOutsideClick);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handleOutsideClick);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, []);

  const isMain = target?.path === "main.tex";
  const isDir = Boolean(target?.isDir);
  const parentDir = target
    ? isDir
      ? target.path
      : target.path.includes("/")
        ? target.path.substring(0, target.path.lastIndexOf("/"))
        : ""
    : "";

  // Viewport clamping
  const menuWidth = 204;
  const menuHeight = target ? (isDir ? 350 : 415) : 195;
  const winWidth = typeof window !== "undefined" ? window.innerWidth : 1000;
  const winHeight = typeof window !== "undefined" ? window.innerHeight : 800;

  const clampedX = Math.min(x, winWidth - menuWidth - 10);
  const clampedY = Math.min(y, winHeight - menuHeight - 10);

  const menuContent = (
    <div
      ref={menuRef}
      data-testid="explorer-context-menu"
      style={{ left: `${Math.max(8, clampedX)}px`, top: `${Math.max(8, clampedY)}px` }}
      className="fixed z-[9999] w-52 rounded-xl bg-white dark:bg-[#201e1a] text-ink dark:text-zinc-200 border border-[#e5dfd4] dark:border-[#38342e] shadow-xl py-1 text-xs select-none animate-in fade-in zoom-in-95 duration-100"
    >
      {target && !isDir && (
        <>
          <button
            type="button"
            data-testid="ctx-menu-open"
            onClick={() => {
              onOpen?.(target.path);
              onClose();
            }}
            className="w-full px-2.5 py-1.5 flex items-center gap-2 hover:bg-black/5 dark:hover:bg-white/10 text-left cursor-pointer"
          >
            <FileCode className="w-3.5 h-3.5 text-muted dark:text-zinc-400" />
            <span>Open</span>
          </button>

          <button
            type="button"
            data-testid="ctx-menu-add-to-chat"
            onClick={() => {
              onAddToChat?.(target.path, false);
              onClose();
            }}
            className="w-full px-2.5 py-1.5 flex items-center gap-2 hover:bg-black/5 dark:hover:bg-white/10 text-left cursor-pointer"
          >
            <MessageSquare className="w-3.5 h-3.5 text-coral-600 dark:text-coral-400" />
            <span>Add to Chat</span>
          </button>

          <div className="my-1 border-t border-[#e5dfd4]/60 dark:border-[#38342e]/60" />
        </>
      )}

      {target && isDir && (
        <>
          <button
            type="button"
            data-testid="ctx-menu-add-to-chat"
            onClick={() => {
              onAddToChat?.(target.path, true);
              onClose();
            }}
            className="w-full px-2.5 py-1.5 flex items-center gap-2 hover:bg-black/5 dark:hover:bg-white/10 text-left cursor-pointer"
          >
            <MessageSquare className="w-3.5 h-3.5 text-coral-600 dark:text-coral-400" />
            <span>Add Folder to Chat</span>
          </button>

          <div className="my-1 border-t border-[#e5dfd4]/60 dark:border-[#38342e]/60" />
        </>
      )}

      {/* New File & New Folder */}
      <button
        type="button"
        data-testid="ctx-menu-new-file"
        onClick={() => {
          onNewFile?.(parentDir);
          onClose();
        }}
        className="w-full px-2.5 py-1.5 flex items-center gap-2 hover:bg-black/5 dark:hover:bg-white/10 text-left cursor-pointer"
      >
        <FilePlus className="w-3.5 h-3.5 text-muted dark:text-zinc-400" />
        <span>New File...</span>
      </button>

      <button
        type="button"
        data-testid="ctx-menu-new-folder"
        onClick={() => {
          onNewFolder?.(parentDir);
          onClose();
        }}
        className="w-full px-2.5 py-1.5 flex items-center gap-2 hover:bg-black/5 dark:hover:bg-white/10 text-left cursor-pointer"
      >
        <FolderPlus className="w-3.5 h-3.5 text-muted dark:text-zinc-400" />
        <span>New Folder...</span>
      </button>

      <button
        type="button"
        data-testid="ctx-menu-upload-here"
        onClick={() => {
          onUploadHere?.(parentDir);
          onClose();
        }}
        className="w-full px-2.5 py-1.5 flex items-center gap-2 hover:bg-black/5 dark:hover:bg-white/10 text-left cursor-pointer"
      >
        <Upload className="w-3.5 h-3.5 text-muted dark:text-zinc-400" />
        <span>Upload Here...</span>
      </button>

      {/* Paste option (for folders or root) */}
      {(!target || isDir) && (
        <button
          type="button"
          disabled={!hasClipboard}
          data-testid="ctx-menu-paste"
          onClick={() => {
            if (hasClipboard) {
              onPaste?.(target ? target.path : "");
              onClose();
            }
          }}
          className={cn(
            "w-full px-2.5 py-1.5 flex items-center gap-2 text-left",
            hasClipboard
              ? "hover:bg-black/5 dark:hover:bg-white/10 cursor-pointer text-ink dark:text-zinc-200"
              : "opacity-40 cursor-not-allowed text-muted"
          )}
        >
          <Clipboard className="w-3.5 h-3.5 text-muted dark:text-zinc-400" />
          <span>Paste</span>
        </button>
      )}

      {/* Collapse All (empty Explorer background only) */}
      {!target && (
        <>
          <div className="my-1 border-t border-[#e5dfd4]/60 dark:border-[#38342e]/60" />
          <button
            type="button"
            data-testid="ctx-menu-collapse-all"
            onClick={() => {
              onCollapseAll?.();
              onClose();
            }}
            className="w-full px-2.5 py-1.5 flex items-center gap-2 hover:bg-black/5 dark:hover:bg-white/10 text-left cursor-pointer"
          >
            <ChevronsDownUp className="w-3.5 h-3.5 text-muted dark:text-zinc-400" />
            <span>Collapse All</span>
          </button>
        </>
      )}

      {target && (
        <>
          <div className="my-1 border-t border-[#e5dfd4]/60 dark:border-[#38342e]/60" />

          {/* Cut & Copy */}
          <button
            type="button"
            disabled={isMain}
            data-testid="ctx-menu-cut"
            onClick={() => {
              if (!isMain) {
                onCut?.(target.path, isDir);
                onClose();
              }
            }}
            className={cn(
              "w-full px-2.5 py-1.5 flex items-center gap-2 text-left",
              isMain
                ? "opacity-40 cursor-not-allowed text-muted"
                : "hover:bg-black/5 dark:hover:bg-white/10 cursor-pointer"
            )}
          >
            <Scissors className="w-3.5 h-3.5 text-muted dark:text-zinc-400" />
            <span>Cut</span>
          </button>

          <button
            type="button"
            data-testid="ctx-menu-copy"
            onClick={() => {
              onCopy?.(target.path, isDir);
              onClose();
            }}
            className="w-full px-2.5 py-1.5 flex items-center gap-2 hover:bg-black/5 dark:hover:bg-white/10 text-left cursor-pointer"
          >
            <Copy className="w-3.5 h-3.5 text-muted dark:text-zinc-400" />
            <span>Copy</span>
          </button>

          <button
            type="button"
            data-testid="ctx-menu-duplicate"
            onClick={() => {
              onDuplicate?.(target.path, isDir);
              onClose();
            }}
            className="w-full px-2.5 py-1.5 flex items-center gap-2 hover:bg-black/5 dark:hover:bg-white/10 text-left cursor-pointer"
          >
            <CopyPlus className="w-3.5 h-3.5 text-muted dark:text-zinc-400" />
            <span>Duplicate</span>
          </button>

          <button
            type="button"
            disabled={isMain}
            data-testid="ctx-menu-move-to"
            onClick={() => {
              if (!isMain) {
                onMoveTo?.(target.path, isDir);
                onClose();
              }
            }}
            className={cn(
              "w-full px-2.5 py-1.5 flex items-center gap-2 text-left",
              isMain
                ? "opacity-40 cursor-not-allowed text-muted"
                : "hover:bg-black/5 dark:hover:bg-white/10 cursor-pointer"
            )}
          >
            <FolderInput className="w-3.5 h-3.5 text-muted dark:text-zinc-400" />
            <span>Move to...</span>
          </button>

          {!isDir && (
            <button
              type="button"
              data-testid="ctx-menu-download"
              onClick={() => {
                onDownload?.(target.path);
                onClose();
              }}
              className="w-full px-2.5 py-1.5 flex items-center gap-2 hover:bg-black/5 dark:hover:bg-white/10 text-left cursor-pointer"
            >
              <Download className="w-3.5 h-3.5 text-muted dark:text-zinc-400" />
              <span>Download</span>
            </button>
          )}

          <button
            type="button"
            data-testid="ctx-menu-copy-path"
            onClick={() => {
              onCopyRelativePath?.(target.path);
              onClose();
            }}
            className="w-full px-2.5 py-1.5 flex items-center gap-2 hover:bg-black/5 dark:hover:bg-white/10 text-left cursor-pointer"
          >
            <Link className="w-3.5 h-3.5 text-muted dark:text-zinc-400" />
            <span>Copy Relative Path</span>
          </button>

          {!isDir && (
            <button
              type="button"
              data-testid="ctx-menu-copy-latex"
              onClick={() => {
                onCopyLatexSnippet?.(target.path);
                onClose();
              }}
              className="w-full px-2.5 py-1.5 flex items-center gap-2 hover:bg-black/5 dark:hover:bg-white/10 text-left cursor-pointer"
            >
              <Code2 className="w-3.5 h-3.5 text-muted dark:text-zinc-400" />
              <span>Copy LaTeX Snippet</span>
            </button>
          )}

          <div className="my-1 border-t border-[#e5dfd4]/60 dark:border-[#38342e]/60" />

          {/* Rename & Delete */}
          <button
            type="button"
            disabled={isMain}
            data-testid="ctx-menu-rename"
            onClick={() => {
              if (!isMain) {
                onRename?.(target.path, isDir);
                onClose();
              }
            }}
            className={cn(
              "w-full px-2.5 py-1.5 flex items-center gap-2 text-left",
              isMain
                ? "opacity-40 cursor-not-allowed text-muted"
                : "hover:bg-black/5 dark:hover:bg-white/10 cursor-pointer"
            )}
          >
            <Edit2 className="w-3.5 h-3.5 text-muted dark:text-zinc-400" />
            <span>Rename</span>
          </button>

          <button
            type="button"
            disabled={isMain}
            data-testid="ctx-menu-delete"
            onClick={() => {
              if (!isMain) {
                onDelete?.(target.path, isDir);
                onClose();
              }
            }}
            className={cn(
              "w-full px-2.5 py-1.5 flex items-center gap-2 text-left",
              isMain
                ? "opacity-40 cursor-not-allowed text-muted"
                : "hover:bg-rose-500/10 text-rose-600 dark:text-rose-400 cursor-pointer"
            )}
          >
            <Trash2 className="w-3.5 h-3.5" />
            <span>Delete</span>
          </button>
        </>
      )}
    </div>
  );

  if (typeof document !== "undefined" && document.body) {
    return createPortal(menuContent, document.body);
  }
  return menuContent;
}
