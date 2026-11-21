import type { WorkspaceFileNode } from "../types";

function cleanRelativePath(rawPath: string): string {
  return rawPath.trim().replace(/^\/+|\/+$/g, "").replace(/\/+/g, "/");
}

/**
 * Normalize a workspace file list (flat from backend API, nested from fixtures, or mixed)
 * into a deduplicated, hierarchical tree where every nested entry lives solely inside its
 * parent folder's `children` array.
 */
export function normalizeWorkspaceTree(nodes: WorkspaceFileNode[]): WorkspaceFileNode[] {
  if (!nodes || nodes.length === 0) return [];

  const nodeMap = new Map<string, WorkspaceFileNode>();
  const insertionOrder: string[] = [];

  function registerNode(raw: WorkspaceFileNode) {
    const cleanPath = cleanRelativePath(raw.path || raw.name || "");
    if (!cleanPath) return;

    const parts = cleanPath.split("/").filter(Boolean);
    if (parts.length === 0) return;

    // Ensure every ancestor directory exists before registering the node itself
    let ancestorPath = "";
    for (let i = 0; i < parts.length - 1; i++) {
      ancestorPath = ancestorPath ? `${ancestorPath}/${parts[i]}` : parts[i];
      if (!nodeMap.has(ancestorPath)) {
        insertionOrder.push(ancestorPath);
        nodeMap.set(ancestorPath, {
          path: ancestorPath,
          name: parts[i],
          type: "directory",
          size: 0,
          is_text: false,
          is_build_artifact: false,
          children: [],
        });
      } else {
        const existingAncestor = nodeMap.get(ancestorPath)!;
        existingAncestor.type = "directory";
      }
    }

    const isDir = raw.type === "directory" || Boolean(raw.children);
    const existing = nodeMap.get(cleanPath);
    if (!existing) {
      insertionOrder.push(cleanPath);
      nodeMap.set(cleanPath, {
        ...raw,
        path: cleanPath,
        name: raw.name || parts[parts.length - 1],
        type: isDir ? "directory" : "file",
        children: isDir ? [] : undefined,
      });
    } else {
      const mergedIsDir = existing.type === "directory" || isDir;
      nodeMap.set(cleanPath, {
        ...existing,
        ...raw,
        path: cleanPath,
        name: raw.name || existing.name || parts[parts.length - 1],
        type: mergedIsDir ? "directory" : "file",
        children: mergedIsDir ? [] : undefined,
      });
    }

    if (raw.children && raw.children.length > 0) {
      for (const child of raw.children) {
        registerNode(child);
      }
    }
  }

  for (const node of nodes) {
    registerNode(node);
  }

  const roots: WorkspaceFileNode[] = [];
  for (const path of insertionOrder) {
    const node = nodeMap.get(path)!;
    const slashIdx = path.lastIndexOf("/");
    if (slashIdx === -1) {
      roots.push(node);
    } else {
      const parentPath = path.slice(0, slashIdx);
      const parent = nodeMap.get(parentPath);
      if (parent && parent.type === "directory") {
        if (!parent.children) parent.children = [];
        parent.children.push(node);
      } else {
        roots.push(node);
      }
    }
  }

  return roots;
}
