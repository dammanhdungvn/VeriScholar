import type { DraftAsset } from "../types";

export function formatBytes(bytes: number, decimals = 1): string {
  if (bytes === 0) return "0 B";
  const k = 1024;
  const dm = decimals < 0 ? 0 : decimals;
  const sizes = ["B", "KB", "MB", "GB"];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(dm))} ${sizes[i]}`;
}

export const ALLOWED_LATEX_EXTENSIONS = new Set([
  ".png",
  ".jpg",
  ".jpeg",
  ".webp",
  ".pdf",
  ".eps",
  ".bib",
  ".cls",
  ".sty",
  ".tex",
  ".bst",
]);

export const ALLOWED_UPLOAD_EXTENSIONS = new Set([
  ...ALLOWED_LATEX_EXTENSIONS,
  ".zip",
]);

const IGNORED_UPLOAD_SEGMENTS = new Set([
  "__MACOSX",
  ".git",
  ".DS_Store",
  "Thumbs.db",
]);

export function normalizeRepoRelpath(rawPath: string): string {
  return rawPath
    .replace(/\\/g, "/")
    .replace(/^\/+/, "")
    .replace(/\/+/g, "/")
    .trim();
}

export function isIgnoredRepoEntry(relpath: string): boolean {
  const parts = normalizeRepoRelpath(relpath).split("/").filter(Boolean);
  if (parts.length === 0) return true;
  return parts.some(
    (part) => IGNORED_UPLOAD_SEGMENTS.has(part) || part.startsWith("._")
  );
}

export interface RepoUploadEntry {
  file: File;
  relpath: string;
}

export interface RepoUploadValidationResult {
  accepted: RepoUploadEntry[];
  rejected: { relpath: string; reason: string }[];
}

export function validateRepoUploadFiles(
  entries: RepoUploadEntry[]
): RepoUploadValidationResult {
  const accepted: RepoUploadEntry[] = [];
  const rejected: { relpath: string; reason: string }[] = [];

  for (const entry of entries) {
    const cleanPath = normalizeRepoRelpath(entry.relpath || entry.file.name);
    if (!cleanPath || isIgnoredRepoEntry(cleanPath)) {
      continue;
    }
    const parts = cleanPath.split("/");
    if (parts.some((p) => p === "." || p === ".." || p.startsWith("."))) {
      rejected.push({
        relpath: cleanPath,
        reason: "Đường dẫn chứa ký tự hoặc thư mục ẩn không hợp lệ",
      });
      continue;
    }
    const dotIdx = cleanPath.lastIndexOf(".");
    const ext = dotIdx >= 0 ? cleanPath.slice(dotIdx).toLowerCase() : "";
    if (!ext || !ALLOWED_UPLOAD_EXTENSIONS.has(ext)) {
      rejected.push({
        relpath: cleanPath,
        reason: `Định dạng '${ext || "(không có đuôi)"}' không được LaTeX hỗ trợ`,
      });
      continue;
    }
    accepted.push({ file: entry.file, relpath: cleanPath });
  }

  return { accepted, rejected };
}

export interface RepoTreeNode {
  name: string;
  path: string;
  isDir: boolean;
  asset?: DraftAsset;
  children: RepoTreeNode[];
}

export function buildRepoTree(assets: DraftAsset[]): RepoTreeNode[] {
  const root: RepoTreeNode[] = [];
  const dirMap = new Map<string, RepoTreeNode>();

  const ensureDir = (dirPath: string, name: string, parentChildren: RepoTreeNode[]) => {
    const existing = dirMap.get(dirPath);
    if (existing) return existing;
    const node: RepoTreeNode = {
      name,
      path: dirPath,
      isDir: true,
      children: [],
    };
    dirMap.set(dirPath, node);
    parentChildren.push(node);
    return node;
  };

  for (const asset of assets) {
    const cleanPath = normalizeRepoRelpath(asset.filename);
    const parts = cleanPath.split("/").filter(Boolean);
    if (parts.length === 0) continue;

    let currentChildren = root;
    let accum = "";
    for (let i = 0; i < parts.length - 1; i++) {
      const seg = parts[i];
      accum = accum ? `${accum}/${seg}` : seg;
      const dirNode = ensureDir(accum, seg, currentChildren);
      currentChildren = dirNode.children;
    }

    const leafName = parts[parts.length - 1];
    currentChildren.push({
      name: leafName,
      path: cleanPath,
      isDir: false,
      asset,
      children: [],
    });
  }

  const sortNodes = (nodes: RepoTreeNode[]) => {
    nodes.sort((a, b) => {
      if (a.isDir !== b.isDir) return a.isDir ? -1 : 1;
      return a.name.localeCompare(b.name);
    });
    for (const node of nodes) {
      if (node.isDir) sortNodes(node.children);
    }
  };
  sortNodes(root);
  return root;
}

export function generateLatexSnippet(asset: DraftAsset): string {
  const ext = asset.filename.split(".").pop()?.toLowerCase() || "";
  const nameWithoutExt = asset.filename.replace(/\.[^/.]+$/, "");
  const label = asset.latex_label || `fig:${nameWithoutExt.replace(/[^a-zA-Z0-9_-]/g, "-")}`;
  const caption = asset.caption || "";

  if (["png", "jpg", "jpeg", "webp", "eps"].includes(ext) || asset.asset_type === "image") {
    return `\\begin{figure}[htbp]
  \\centering
  \\includegraphics[width=0.8\\textwidth]{${asset.filename}}
  \\caption{${caption}}
  \\label{${label}}
\\end{figure}`;
  }

  if (ext === "bib" || asset.asset_type === "bibtex") {
    return `\\bibliographystyle{plain}
\\bibliography{${nameWithoutExt}}`;
  }

  if (ext === "cls") {
    return `\\documentclass{${nameWithoutExt}}`;
  }

  if (ext === "sty") {
    return `\\usepackage{${nameWithoutExt}}`;
  }

  if (ext === "pdf") {
    return `\\includegraphics[width=\\linewidth]{${asset.filename}}`;
  }

  return `\\input{${asset.filename}}`;
}
