import { useState, useEffect, useMemo } from "react";
import { Folder, X } from "lucide-react";
import { cn } from "@/lib/utils";

export interface DeleteConfirmModalProps {
  isOpen: boolean;
  targetPath: string | null;
  isDir?: boolean;
  onClose: () => void;
  onConfirm: (path: string) => void;
}

export function DeleteConfirmModal({
  isOpen,
  targetPath,
  isDir = false,
  onClose,
  onConfirm,
}: DeleteConfirmModalProps) {
  if (!isOpen || !targetPath) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-2xs p-4 animate-in fade-in">
      <div
        data-testid="delete-confirm-modal"
        className="w-full max-w-sm rounded-2xl bg-white dark:bg-[#201e1a] text-ink dark:text-zinc-200 border border-[#e5dfd4] dark:border-[#38342e] shadow-2xl p-5 animate-in zoom-in-95 duration-150"
      >
        <div className="flex items-center justify-between pb-3 border-b border-[#e5dfd4]/60 dark:border-[#38342e]/60">
          <h3 className="text-sm font-semibold text-ink dark:text-zinc-100 font-sans">
            {isDir ? "Delete Folder" : "Delete File"}
          </h3>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="p-1 rounded-lg hover:bg-black/5 dark:hover:bg-white/10 text-muted hover:text-ink cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="py-4 text-xs text-muted dark:text-zinc-400 leading-relaxed font-sans">
          Are you sure you want to delete{" "}
          <span className="font-semibold text-ink dark:text-zinc-200 font-sans">
            {targetPath}
          </span>
          ? This action cannot be undone.
        </div>

        <div className="flex items-center justify-end gap-2 pt-2">
          <button
            type="button"
            data-testid="delete-modal-cancel-btn"
            onClick={onClose}
            className="px-3 py-1.5 rounded-xl border border-[#e5dfd4] dark:border-[#38342e] bg-white dark:bg-[#262420] text-xs font-medium hover:bg-black/5 dark:hover:bg-white/5 transition-colors cursor-pointer"
          >
            Cancel
          </button>
          <button
            type="button"
            data-testid="delete-modal-confirm-btn"
            onClick={() => {
              onConfirm(targetPath);
              onClose();
            }}
            className="px-3 py-1.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold shadow-xs transition-colors cursor-pointer"
          >
            Delete
          </button>
        </div>
      </div>
    </div>
  );
}

export interface MoveEntryModalProps {
  isOpen: boolean;
  targetPath: string | null;
  isDir?: boolean;
  availableDirs: string[];
  onClose: () => void;
  onConfirm: (sourcePath: string, destDir: string) => void;
}

export function MoveEntryModal({
  isOpen,
  targetPath,
  isDir = false,
  availableDirs,
  onClose,
  onConfirm,
}: MoveEntryModalProps) {
  const [selectedDir, setSelectedDir] = useState<string>("");

  // Filter out root (rendered separately), self, and any descendants
  const validDirs = useMemo(() => {
    if (!targetPath) return [];
    return availableDirs.filter((d) => {
      if (!d) return false;
      if (d === targetPath) return false;
      if (isDir && d.startsWith(targetPath + "/")) return false;
      return true;
    });
  }, [availableDirs, targetPath, isDir]);

  useEffect(() => {
    if (!isOpen || !targetPath) return;
    const currentParent = targetPath.includes("/")
      ? targetPath.slice(0, targetPath.lastIndexOf("/"))
      : "";
    const firstValidOtherDir = validDirs.find((d) => d !== currentParent);
    if (firstValidOtherDir) {
      setSelectedDir(firstValidOtherDir);
    } else if (currentParent !== "") {
      setSelectedDir("");
    } else {
      setSelectedDir("");
    }
  }, [isOpen, targetPath, validDirs]);

  if (!isOpen || !targetPath) return null;

  const baseName = targetPath.split("/").pop() || targetPath;
  const resolvedDestPath = selectedDir ? `${selectedDir}/${baseName}` : baseName;
  const isNoOp = resolvedDestPath === targetPath;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-2xs p-4 animate-in fade-in">
      <div
        data-testid="move-entry-modal"
        className="w-full max-w-sm rounded-2xl bg-white dark:bg-[#201e1a] text-ink dark:text-zinc-200 border border-[#e5dfd4] dark:border-[#38342e] shadow-2xl p-5 animate-in zoom-in-95 duration-150"
      >
        <div className="flex items-center justify-between pb-3 border-b border-[#e5dfd4]/60 dark:border-[#38342e]/60">
          <h3 className="text-sm font-semibold text-ink dark:text-zinc-100 font-sans">
            Move to...
          </h3>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="p-1 rounded-lg hover:bg-black/5 dark:hover:bg-white/10 text-muted hover:text-ink cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="py-3 text-xs text-muted dark:text-zinc-400 font-sans">
          Select destination folder for{" "}
          <span className="font-semibold text-ink dark:text-zinc-200 font-sans">
            {targetPath}
          </span>
          :
        </div>

        <div className="max-h-48 overflow-y-auto border border-[#e5dfd4] dark:border-[#38342e] rounded-xl p-1 space-y-0.5">
          {/* Root option */}
          <button
            type="button"
            data-testid="move-target-root"
            onClick={() => setSelectedDir("")}
            className={cn(
              "w-full px-2.5 py-1.5 rounded-lg flex items-center gap-2 text-xs text-left cursor-pointer transition-colors",
              selectedDir === ""
                ? "bg-coral-500/15 text-coral-700 dark:text-coral-300 font-semibold"
                : "hover:bg-black/5 dark:hover:bg-white/5 text-ink dark:text-zinc-300"
            )}
          >
            <Folder className="w-3.5 h-3.5 text-coral-600 shrink-0" />
            <span>/ (Root)</span>
          </button>

          {validDirs.map((dir) => {
            const safeTestId = `move-target-${dir.replace(/[/.]/g, "-")}`;
            const isSelected = selectedDir === dir;
            return (
              <button
                key={dir}
                type="button"
                data-testid={safeTestId}
                onClick={() => setSelectedDir(dir)}
                className={cn(
                  "w-full px-2.5 py-1.5 rounded-lg flex items-center gap-2 text-xs text-left cursor-pointer transition-colors",
                  isSelected
                    ? "bg-coral-500/15 text-coral-700 dark:text-coral-300 font-semibold"
                    : "hover:bg-black/5 dark:hover:bg-white/5 text-ink dark:text-zinc-300"
                )}
              >
                <Folder className="w-3.5 h-3.5 text-[#c15f3e] shrink-0" />
                <span className="truncate">{dir}</span>
              </button>
            );
          })}
        </div>

        <div className="flex items-center justify-end gap-2 pt-4">
          <button
            type="button"
            data-testid="move-modal-cancel-btn"
            onClick={onClose}
            className="px-3 py-1.5 rounded-xl border border-[#e5dfd4] dark:border-[#38342e] bg-white dark:bg-[#262420] text-xs font-medium hover:bg-black/5 dark:hover:bg-white/5 transition-colors cursor-pointer"
          >
            Cancel
          </button>
          <button
            type="button"
            data-testid="move-modal-confirm-btn"
            disabled={isNoOp}
            onClick={() => {
              if (isNoOp) return;
              onConfirm(targetPath, selectedDir);
              onClose();
            }}
            className="px-3 py-1.5 rounded-xl bg-coral-600 hover:bg-coral-700 text-white text-xs font-semibold shadow-xs transition-colors cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
          >
            Move
          </button>
        </div>
      </div>
    </div>
  );
}
