import { draftsApi } from "../api/draftsApi";
import type { WorkspaceFileNode } from "../types";
import {
  normalizeRepoRelpath,
  validateRepoUploadFiles,
  type RepoUploadEntry,
} from "./assetUtils";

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
    const relpath = normalizeRepoRelpath(entry.fullPath || "") || file.name;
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

/**
 * Recursively collects dropped files and directories from a DataTransfer event.
 * Prefers DataTransferItem.webkitGetAsEntry() when available so nested folders
 * preserve their relative paths, and falls back to DataTransfer.files otherwise.
 */
export async function collectDroppedEntries(
  dataTransfer: DataTransfer | null | undefined
): Promise<RepoUploadEntry[]> {
  if (!dataTransfer) return [];

  const items = Array.from(dataTransfer.items || []);
  const fsEntries = items
    .map((item) => item?.webkitGetAsEntry?.())
    .filter((entry): entry is FileSystemEntry => Boolean(entry));

  if (fsEntries.length > 0) {
    const collected = await Promise.all(fsEntries.map(walkFileSystemEntry));
    return collected.flat();
  }

  return Array.from(dataTransfer.files || []).map((file) => ({
    file,
    relpath:
      (file as File & { webkitRelativePath?: string }).webkitRelativePath || file.name,
  }));
}

function cleanDirPath(rawDir: string): string {
  return normalizeRepoRelpath(rawDir).replace(/\/+$/, "");
}

/**
 * Validates and uploads workspace entries with bounded concurrency to
 * POST /api/v1/drafts/{id}/workspace/upload.
 * Rejects atomically if any non-ignored entry fails validation (0 uploads executed).
 */
export async function uploadWorkspaceEntries(
  draftId: string,
  entries: RepoUploadEntry[],
  baseTargetDir: string = "",
  concurrency: number = 4,
  options?: { preValidated?: boolean }
): Promise<{
  uploaded: WorkspaceFileNode[];
  rejected: { relpath: string; reason: string }[];
}> {
  const { accepted, rejected } = options?.preValidated
    ? { accepted: entries, rejected: [] }
    : validateRepoUploadFiles(entries);
  if (rejected.length > 0) {
    return { uploaded: [], rejected };
  }
  if (accepted.length === 0) {
    return { uploaded: [], rejected: [] };
  }

  const cleanBase = cleanDirPath(baseTargetDir);
  const limit = Math.max(1, concurrency);
  const results: WorkspaceFileNode[][] = new Array(accepted.length);
  let nextIndex = 0;

  const worker = async () => {
    while (true) {
      const idx = nextIndex++;
      if (idx >= accepted.length) break;

      const { file, relpath } = accepted[idx];
      const cleanRel = normalizeRepoRelpath(relpath).replace(/\/+$/, "");
      const lastSlash = cleanRel.lastIndexOf("/");
      const subDir = lastSlash >= 0 ? cleanRel.slice(0, lastSlash) : "";
      const leafName = lastSlash >= 0 ? cleanRel.slice(lastSlash + 1) : cleanRel;

      const effectiveTargetDir = [cleanBase, subDir].filter(Boolean).join("/");
      const uploadFile =
        file.name.includes("/") || file.name.includes("\\")
          ? new File([file], leafName, {
              type: file.type,
              lastModified: file.lastModified,
            })
          : file;

      const res = await draftsApi.uploadWorkspaceFile(
        draftId,
        uploadFile,
        effectiveTargetDir
      );
      results[idx] = Array.isArray(res) ? res : res ? [res] : [];
    }
  };

  await Promise.all(
    Array.from({ length: Math.min(limit, accepted.length) }, () => worker())
  );

  return {
    uploaded: results.flat(),
    rejected: [],
  };
}

/**
 * Flattens a workspace file tree into project resource files, excluding directories,
 * build artifacts, main.tex, and root references.bib (deduplicated by path).
 */
export function flattenWorkspaceProjectFiles(
  nodes: WorkspaceFileNode[]
): WorkspaceFileNode[] {
  const seen = new Set<string>();
  const files: WorkspaceFileNode[] = [];

  function walk(items: WorkspaceFileNode[]) {
    for (const node of items) {
      const isDir = node.type === "directory" || Boolean(node.children);
      if (isDir) {
        if (node.children && node.children.length > 0) {
          walk(node.children);
        }
        continue;
      }

      if (node.is_build_artifact) continue;

      const cleanPath = normalizeRepoRelpath(node.path || node.name || "").replace(
        /\/+$/,
        ""
      );
      if (!cleanPath) continue;
      if (cleanPath === "main.tex" || cleanPath === "references.bib") continue;
      if (seen.has(cleanPath)) continue;

      seen.add(cleanPath);
      files.push({ ...node, path: cleanPath });
    }
  }

  walk(nodes || []);
  return files;
}
