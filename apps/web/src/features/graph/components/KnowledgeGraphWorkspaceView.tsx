import { useState, useMemo, useEffect, useRef } from "react";
import { useSearchParams, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Sparkles,
  Network,
  ChevronDown,
  Check,
} from "lucide-react";
import { KnowledgeGraphCanvas } from "@/features/library/components/KnowledgeGraphCanvas";
import { PaperInspectionDrawer } from "@/features/library/components/PaperInspectionDrawer";
import { PaperDeltaDrawer } from "@/features/library/components/PaperDeltaDrawer";
import { GraphAssistantPane } from "./GraphAssistantPane";
import { libraryApi } from "@/features/library/api/libraryApi";
import { useFoldersListQuery } from "@/features/library/hooks/useFolderQueries";
import { useKnowledgeGraphStore } from "../stores/useKnowledgeGraphStore";
import type {
  LibraryGraphNode,
  FolderItem,
} from "@/features/library/types";
import { cn } from "@/lib/utils";

export interface KnowledgeGraphWorkspaceViewProps {
  onSelectDocument?: (doc: { id: string; title?: string; filename: string }) => void;
}

export type WikiGraphWorkspaceViewProps = KnowledgeGraphWorkspaceViewProps;

interface FlatFolderNode {
  id: string;
  name: string;
  color: string;
  depth: number;
}

function buildFolderHierarchy(folders: FolderItem[]): FlatFolderNode[] {
  const byParent = new Map<string | null, FolderItem[]>();
  for (const f of folders) {
    const parentKey = f.parent_id || null;
    const list = byParent.get(parentKey) || [];
    list.push(f);
    byParent.set(parentKey, list);
  }

  const result: FlatFolderNode[] = [];
  function walk(parentId: string | null, depth: number) {
    const children = byParent.get(parentId) || [];
    for (const c of children) {
      result.push({
        id: c.id,
        name: c.name,
        color: c.color || "#c15f3e",
        depth,
      });
      walk(c.id, depth + 1);
    }
  }
  walk(null, 0);

  // Fallback for orphaned folders (if any)
  const visited = new Set(result.map((r) => r.id));
  for (const f of folders) {
    if (!visited.has(f.id)) {
      result.push({
        id: f.id,
        name: f.name,
        color: f.color || "#c15f3e",
        depth: 0,
      });
    }
  }

  return result;
}

export function KnowledgeGraphWorkspaceView({
  onSelectDocument,
}: KnowledgeGraphWorkspaceViewProps) {
  const [searchParams, setSearchParams] = useSearchParams();
  const focusParam = searchParams.get("focus");
  const urlThreadId = searchParams.get("thread");

  const activeThreadId = useKnowledgeGraphStore((s) => s.activeThreadId);
  const setActiveThreadId = useKnowledgeGraphStore((s) => s.setActiveThreadId);
  const setSelectedFolderId = useKnowledgeGraphStore((s) => s.setSelectedFolderId);
  const includeSubfolders = useKnowledgeGraphStore((s) => s.includeSubfolders);
  const setIncludeSubfolders = useKnowledgeGraphStore((s) => s.setIncludeSubfolders);

  const rawFolder = searchParams.get("folder");
  const folderParam = rawFolder && rawFolder.trim().toLowerCase() !== "all" ? rawFolder.trim() : null;
  const selectedFolderId = folderParam;

  useEffect(() => {
    if (useKnowledgeGraphStore.getState().selectedFolderId !== folderParam) {
      setSelectedFolderId(folderParam);
    }
  }, [folderParam, setSelectedFolderId]);

  const prevUrlThreadIdRef = useRef<string | null | undefined>(undefined);

  useEffect(() => {
    if (urlThreadId !== prevUrlThreadIdRef.current) {
      prevUrlThreadIdRef.current = urlThreadId;
      setActiveThreadId(urlThreadId ?? null);
    }
  }, [urlThreadId, setActiveThreadId]);

  const handleSelectThread = (threadId: string | null) => {
    prevUrlThreadIdRef.current = threadId;
    setActiveThreadId(threadId);
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      if (threadId) {
        next.set("thread", threadId);
      } else {
        next.delete("thread");
      }
      return next;
    });
  };

  const navigate = useNavigate();
  const [selectedNode, setSelectedNode] = useState<LibraryGraphNode | null>(null);
  const [selectedCommunityId, setSelectedCommunityId] = useState<number | null>(null);
  const [isAssistantOpen, setIsAssistantOpen] = useState(Boolean(urlThreadId));

  useEffect(() => {
    if (urlThreadId) {
      setIsAssistantOpen(true);
    }
  }, [urlThreadId]);
  const [assistantWidth, setAssistantWidth] = useState<number>(380);
  const [isDraggingAssistant, setIsDraggingAssistant] = useState<boolean>(false);
  const assistantContainerRef = useRef<HTMLDivElement | null>(null);
  const liveAssistantWidthRef = useRef<number>(assistantWidth);
  const rafAssistantIdRef = useRef<number | null>(null);
  const [isFolderDropdownOpen, setIsFolderDropdownOpen] = useState(false);
  const folderDropdownRef = useRef<HTMLDivElement | null>(null);
  const [spotlightState, setSpotlightState] = useState<{
    nodeIds: string[];
    edgeIds: string[];
    pathOrder?: string[];
  } | null>(null);

  const handleSelectNode = (node: LibraryGraphNode | null) => {
    setSelectedNode(node);
    if (node) {
      const isPaper = Boolean(
        node.type?.toLowerCase() === "paper" ||
          node.group?.toLowerCase() === "paper" ||
          node.metadata?.paper_id ||
          node.metadata?.document_id
      );
      if (isPaper && typeof window !== "undefined" && window.innerWidth < 1600) {
        setIsAssistantOpen(false);
      }
    }
  };

  const pendingAssistantPrompt = useKnowledgeGraphStore((s) => s.pendingAssistantPrompt);
  useEffect(() => {
    if (pendingAssistantPrompt && !isAssistantOpen) {
      setIsAssistantOpen(true);
    }
  }, [pendingAssistantPrompt, isAssistantOpen]);

  // Drag handler for Assistant Drawer Width (60fps DOM update via rAF)
  useEffect(() => {
    if (!isDraggingAssistant) return;
    liveAssistantWidthRef.current = assistantWidth;
    const prevCursor = document.body.style.cursor;
    const prevUserSelect = document.body.style.userSelect;
    document.body.style.cursor = "col-resize";
    document.body.style.userSelect = "none";
    if (assistantContainerRef.current) {
      assistantContainerRef.current.style.pointerEvents = "none";
    }

    const handlePointerMove = (e: PointerEvent) => {
      const currentX = window.innerWidth - e.clientX;
      const maxWidth = Math.min(850, Math.floor(window.innerWidth * 0.7));
      const newWidth = Math.max(320, Math.min(maxWidth, currentX));
      liveAssistantWidthRef.current = newWidth;
      if (rafAssistantIdRef.current !== null) cancelAnimationFrame(rafAssistantIdRef.current);
      rafAssistantIdRef.current = requestAnimationFrame(() => {
        if (assistantContainerRef.current) {
          assistantContainerRef.current.style.width = `${liveAssistantWidthRef.current}px`;
        }
        rafAssistantIdRef.current = null;
      });
    };
    const handlePointerUp = () => {
      if (rafAssistantIdRef.current !== null) {
        cancelAnimationFrame(rafAssistantIdRef.current);
        rafAssistantIdRef.current = null;
      }
      setAssistantWidth(liveAssistantWidthRef.current);
      setIsDraggingAssistant(false);
    };

    window.addEventListener("pointermove", handlePointerMove);
    window.addEventListener("pointerup", handlePointerUp);
    window.addEventListener("pointercancel", handlePointerUp);
    return () => {
      document.body.style.cursor = prevCursor;
      document.body.style.userSelect = prevUserSelect;
      if (assistantContainerRef.current) {
        assistantContainerRef.current.style.pointerEvents = "";
      }
      if (rafAssistantIdRef.current !== null) {
        cancelAnimationFrame(rafAssistantIdRef.current);
        rafAssistantIdRef.current = null;
      }
      window.removeEventListener("pointermove", handlePointerMove);
      window.removeEventListener("pointerup", handlePointerUp);
      window.removeEventListener("pointercancel", handlePointerUp);
    };
  }, [isDraggingAssistant]);

  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (
        folderDropdownRef.current &&
        !folderDropdownRef.current.contains(e.target as Node)
      ) {
        setIsFolderDropdownOpen(false);
      }
    }
    if (isFolderDropdownOpen) {
      document.addEventListener("mousedown", handleClickOutside);
    }
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, [isFolderDropdownOpen]);

  // Folders list
  const { data: folders = [] } = useFoldersListQuery();

  const flatFolderHierarchy = useMemo(
    () => buildFolderHierarchy(folders),
    [folders]
  );
  const selectedFolder = useMemo(
    () => folders.find((f) => f.id === selectedFolderId) || null,
    [folders, selectedFolderId]
  );
  const displayFolderName = selectedFolder ? selectedFolder.name : "Toàn bộ Thư viện";
  const dotColor = selectedFolder?.color || "#c15f3e";

  const handleSelectFolder = (newFolderId: string | null) => {
    setSelectedFolderId(newFolderId);
    setSelectedNode(null);
    setIsFolderDropdownOpen(false);
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      if (newFolderId) {
        next.set("folder", newFolderId);
      } else {
        next.delete("folder");
      }
      return next;
    });
  };

  // Knowledge Graph Data
  const {
    data: graphData,
    isLoading: isLoadingGraph,
  } = useQuery({
    queryKey: ["library", "graph", selectedFolderId, includeSubfolders],
    queryFn: () => libraryApi.getLibraryGraph(selectedFolderId, includeSubfolders, false),
  });

  const rawNodes = graphData?.nodes || [];
  const rawEdges = graphData?.edges || [];

  const isPaperNode = Boolean(
    selectedNode &&
      (selectedNode.type?.toLowerCase() === "paper" ||
        selectedNode.group?.toLowerCase() === "paper" ||
        selectedNode.metadata?.paper_id ||
        selectedNode.metadata?.document_id)
  );

  // Auto-focus on node if focus parameter is present
  useEffect(() => {
    if (focusParam && rawNodes.length > 0) {
      const match = rawNodes.find(
        (n) => n.id === focusParam || (n.metadata?.paper_id && String(n.metadata.paper_id) === focusParam)
      );
      if (match) {
        handleSelectNode(match);
      }
    }
  }, [focusParam, rawNodes]);

  // Auto-collapse AI Assistant if paper drawer is open on standard screens (< 1600px)
  useEffect(() => {
    if (selectedNode && isPaperNode && typeof window !== "undefined" && window.innerWidth < 1600) {
      setIsAssistantOpen(false);
    }
  }, [selectedNode, isPaperNode]);

  const folderScopeSlot = (
    <div className="relative" ref={folderDropdownRef}>
      <button
        type="button"
        data-testid="folder-scope-pill"
        onClick={() => setIsFolderDropdownOpen((prev) => !prev)}
        className="h-7 px-2.5 rounded-lg border border-[#e2dcd2]/80 dark:border-[#322f2a] bg-[#ede8df]/60 dark:bg-[#252320] text-xs font-medium text-ink dark:text-zinc-200 hover:bg-[#e4ded4] dark:hover:bg-[#2c2925] flex items-center gap-1.5 transition-colors cursor-pointer shadow-2xs font-sans"
        aria-haspopup="listbox"
        aria-expanded={isFolderDropdownOpen}
        title="Phạm vi Thư viện"
      >
        <span
          className="w-2 h-2 rounded-full shrink-0"
          style={{ backgroundColor: dotColor }}
        />
        <span className="truncate max-w-[130px] text-[11px] font-medium font-sans">{displayFolderName}</span>
        <ChevronDown
          className={cn(
            "w-3 h-3 text-muted transition-transform",
            isFolderDropdownOpen && "rotate-180"
          )}
        />
      </button>

      {isFolderDropdownOpen && (
        <div
          data-testid="folder-scope-dropdown"
          className="absolute left-0 top-full mt-1.5 w-64 max-h-80 overflow-y-auto scrollbar-thin z-50 p-1.5 rounded-2xl bg-white dark:bg-[#212120] text-ink dark:text-zinc-200 border border-[#e5dfd4] dark:border-[#38342e] shadow-xl animate-in fade-in zoom-in-95 duration-150"
        >
          <div className="px-2.5 py-1 text-xs font-medium text-muted dark:text-zinc-400 font-sans">
            Phạm vi Làm việc
          </div>

          {/* Option: All Library Papers */}
          <button
            type="button"
            data-testid="folder-scope-option-all"
            onClick={() => handleSelectFolder(null)}
            className={cn(
              "w-full flex items-center gap-2 px-2.5 py-1.5 rounded-xl text-xs font-medium cursor-pointer transition-colors text-left font-sans",
              selectedFolderId === null
                ? "bg-[#c15f3e]/10 text-[#c15f3e] font-semibold"
                : "hover:bg-black/5 dark:hover:bg-white/5 text-ink dark:text-zinc-200"
            )}
          >
            <span className="w-2.5 h-2.5 rounded-full bg-[#c15f3e]/40 shrink-0" />
            <span className="flex-1 truncate">Toàn bộ Thư viện</span>
            {selectedFolderId === null && <Check className="w-3.5 h-3.5 text-[#c15f3e]" />}
          </button>

          {/* Hierarchical Folders */}
          {flatFolderHierarchy.map((folderNode) => {
            const isSelected = selectedFolderId === folderNode.id;
            return (
              <button
                key={folderNode.id}
                type="button"
                data-testid={`folder-scope-option-${folderNode.id}`}
                onClick={() => handleSelectFolder(folderNode.id)}
                style={{ paddingLeft: `${folderNode.depth * 14 + 10}px` }}
                className={cn(
                  "w-full flex items-center gap-2 pr-2.5 py-1.5 rounded-xl text-xs font-medium cursor-pointer transition-colors text-left font-sans",
                  isSelected
                    ? "bg-[#c15f3e]/10 text-[#c15f3e] font-semibold"
                    : "hover:bg-black/5 dark:hover:bg-white/5 text-ink dark:text-zinc-200"
                )}
              >
                <span
                  className="w-2.5 h-2.5 rounded-full shrink-0"
                  style={{ backgroundColor: folderNode.color }}
                />
                <span className="flex-1 truncate">{folderNode.name}</span>
                {isSelected && <Check className="w-3.5 h-3.5 text-[#c15f3e]" />}
              </button>
            );
          })}

          {/* Divider */}
          <div className="my-1.5 border-t border-[#e8e4dc] dark:border-[#2e2b26]" />

          {/* Include subfolders toggle */}
          <label
            className="flex items-center justify-between px-2.5 py-1.5 rounded-xl hover:bg-black/5 dark:hover:bg-white/5 cursor-pointer text-xs font-sans"
            onClick={(e) => e.stopPropagation()}
          >
            <span className="text-muted dark:text-zinc-400 select-none">
              Bao gồm thư mục con
            </span>
            <input
              type="checkbox"
              data-testid="folder-scope-include-subfolders"
              checked={includeSubfolders}
              onChange={(e) => setIncludeSubfolders(e.target.checked)}
              className="rounded border-[#e2dcd2] text-[#c15f3e] focus:ring-[#c15f3e] cursor-pointer"
            />
          </label>
        </div>
      )}
    </div>
  );

  return (
    <div
      data-testid="wiki-graph-workspace"
      className="flex-1 flex flex-col h-screen w-full bg-[#fbf9f5] dark:bg-[#181715] text-ink dark:text-[#f3f2ef] overflow-hidden"
    >
      {/* 1. Header Toolbar */}
      <header className="h-14 px-6 border-b border-[#e8e4dc]/80 dark:border-[#2e2b26]/80 bg-[#fdfcf9]/95 dark:bg-[#1c1b18]/90 backdrop-blur-md flex items-center justify-between shrink-0 gap-4 z-20">
        <div className="flex items-center gap-3">
          <div
            data-testid="graph-header-badge"
            className="w-8 h-8 rounded-lg bg-[#c15f3e]/15 dark:bg-[#c15f3e]/25 text-[#c15f3e] dark:text-[#dc8d73] border border-[#c15f3e]/30 shadow-2xs flex items-center justify-center"
          >
            <Network className="w-4 h-4 stroke-[2]" />
          </div>
          <div className="flex items-center gap-2">
            <h1 className="text-sm font-semibold font-anthropic-serif text-ink dark:text-zinc-100">
              Knowledge Graph
            </h1>
            <span className="text-[11px] font-mono px-2 py-0.5 rounded-full bg-[#f2ece1] dark:bg-[#282622] text-muted dark:text-zinc-400 border border-[#e2dcd2] dark:border-[#33302b]">
              {rawNodes.length}
            </span>
          </div>
        </div>

        {/* Right Section: AI Assistant */}
        <div className="flex items-center gap-2">
          <button
            type="button"
            data-testid="assistant-toggle-btn"
            onClick={() => setIsAssistantOpen((prev) => !prev)}
            className={cn(
              "px-2.5 py-1.5 rounded-lg border text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer",
              isAssistantOpen
                ? "bg-[#c15f3e]/10 border-[#c15f3e]/30 text-[#c15f3e]"
                : "bg-white dark:bg-[#201e1a] border-[#e2dcd2] dark:border-[#322f2a] text-muted hover:text-ink"
            )}
            title="Mở / đóng AI Graph Assistant"
            aria-label="AI Graph Assistant"
          >
            <Sparkles className="w-3.5 h-3.5 text-[#c15f3e]" />
            <span className="hidden sm:inline">AI Graph Assistant</span>
          </button>
        </div>
      </header>

      {/* 2. Workspace Body */}
      <div className="flex-1 flex min-h-0 overflow-hidden relative">
        <div className="flex-1 flex flex-col min-w-0 relative h-full overflow-hidden">
          <div className="h-full w-full relative">
            <KnowledgeGraphCanvas
              graphData={graphData || null}
              isLoading={isLoadingGraph}
              focusNodeId={selectedNode?.id || null}
              spotlightNodeIds={spotlightState?.nodeIds || null}
              spotlightEdgeIds={spotlightState?.edgeIds || null}
              pathOrder={spotlightState?.pathOrder || null}
              selectedCommunityId={selectedCommunityId}
              onSelectCommunityId={setSelectedCommunityId}
              onSelectNode={(node) => handleSelectNode(node)}
              onSelectDocument={onSelectDocument}
              folderScopeSlot={folderScopeSlot}
            />

            {/* Paper 3-Second Technical Delta Drawer */}
            <div
              className={cn(
                "absolute top-0 right-0 bottom-0 transition-transform duration-300 ease-[cubic-bezier(0.2,0,0,1)] z-30 shadow-2xl",
                selectedNode && isPaperNode
                  ? "translate-x-0"
                  : "translate-x-full pointer-events-none"
              )}
            >
              {selectedNode && isPaperNode && (
                <PaperDeltaDrawer
                  key={
                    (selectedNode.metadata?.paper_id as string) ||
                    (selectedNode.metadata?.document_id as string) ||
                    selectedNode.id
                  }
                  isOpen={!!selectedNode && isPaperNode}
                  documentId={
                    (selectedNode.metadata?.paper_id as string) ||
                    (selectedNode.metadata?.document_id as string) ||
                    selectedNode.id
                  }
                  citationsCount={
                    selectedNode.citation_count ||
                    (selectedNode.metadata?.citation_count as number) ||
                    0
                  }
                  onClose={() => setSelectedNode(null)}
                  onOpenReader={(docId) => {
                    if (onSelectDocument && selectedNode) {
                      onSelectDocument({
                        id: docId,
                        title: selectedNode.label,
                        filename:
                          (selectedNode.metadata?.filename as string) || "document.pdf",
                      });
                    }
                  }}
                  onOpenStudio={() => navigate("/writing")}
                  onSelectPaper={(paperId) => {
                    const match = rawNodes.find(
                      (n) =>
                        n.id === paperId ||
                        n.metadata?.paper_id === paperId ||
                        n.metadata?.document_id === paperId
                    );
                    if (match) handleSelectNode(match);
                  }}
                />
              )}
            </div>

            {/* Entity / Concept Inspection Drawer (Non-Paper Nodes) */}
            <div
              className={cn(
                "absolute top-0 right-0 bottom-0 w-80 md:w-96 transition-transform duration-300 ease-[cubic-bezier(0.2,0,0,1)] z-30 shadow-2xl",
                selectedNode && !isPaperNode
                  ? "translate-x-0"
                  : "translate-x-full pointer-events-none"
              )}
            >
              {selectedNode && !isPaperNode && (
                <PaperInspectionDrawer
                  isOpen={!!selectedNode && !isPaperNode}
                  node={selectedNode}
                  allNodes={rawNodes}
                  allEdges={rawEdges}
                  onClose={() => setSelectedNode(null)}
                  onSelectNode={(id) => {
                    const target = rawNodes.find((n) => n.id === id);
                    if (target) handleSelectNode(target);
                  }}
                  onOpenReader={(docId) => {
                    if (onSelectDocument && selectedNode) {
                      const resolvedDocId =
                        (selectedNode.metadata?.paper_id as string) ||
                        (selectedNode.metadata?.document_id as string) ||
                        docId;
                      onSelectDocument({
                        id: resolvedDocId,
                        title: selectedNode.label,
                        filename:
                          (selectedNode.metadata?.filename as string) || "document.pdf",
                      });
                    }
                  }}
                />
              )}
            </div>
          </div>
        </div>

        {/* Right AI Assistant Sidebar with Draggable Resize Handle */}
        {isAssistantOpen && (
          <div
            ref={assistantContainerRef}
            data-testid="graph-assistant-container"
            style={{ width: `${assistantWidth}px` }}
            className="relative h-full shrink-0 flex flex-col"
          >
            {/* Draggable left border resize handle */}
            <div
              data-testid="assistant-resize-handle"
              onPointerDown={(e) => {
                e.preventDefault();
                setIsDraggingAssistant(true);
              }}
              className="absolute inset-y-0 -left-1.5 w-3 cursor-col-resize hover:bg-coral-500/25 active:bg-coral-500/40 transition-colors z-30 flex items-center justify-center group touch-none select-none"
              title="Kéo để thay đổi kích thước khung trợ lý (320px - 850px)"
            >
              <div className="w-0.5 h-8 rounded-full bg-stone-300 dark:bg-stone-600 group-hover:bg-coral-500 transition-colors" />
            </div>

            <GraphAssistantPane
              key={selectedFolderId ?? "all"}
              isOpen={true}
              onToggleOpen={() => setIsAssistantOpen(false)}
              folderId={selectedFolderId}
              threadId={activeThreadId}
              onSelectThread={handleSelectThread}
              onSpotlight={(payload) => {
                setSpotlightState({
                  nodeIds: payload.node_ids,
                  edgeIds: payload.edge_ids,
                  pathOrder: payload.path_order,
                });
              }}
              className="w-full flex-1"
            />
          </div>
        )}

        {/* Floating FAB to reopen assistant if collapsed (offset to bottom-20 to avoid zoom controls collision) */}
        {!isAssistantOpen && (
          <button
            type="button"
            data-testid="graph-assistant-fab"
            onClick={() => setIsAssistantOpen(true)}
            className="fixed bottom-20 right-6 z-30 px-3.5 py-2.5 rounded-full bg-[#1c1b18] text-[#fdfcf9] dark:bg-[#fdfcf9] dark:text-[#1c1b18] shadow-lg border border-[#e2dcd2]/20 dark:border-[#322f2a] text-xs font-medium flex items-center gap-2 hover:scale-105 active:scale-95 transition-all cursor-pointer"
            aria-label="AI Graph Assistant"
            title="Mở / đóng AI Graph Assistant"
          >
            <Sparkles className="w-4 h-4 text-[#c15f3e]" />
            <span>AI Graph Assistant</span>
          </button>
        )}
      </div>
    </div>
  );
}

export const WikiGraphWorkspaceView = KnowledgeGraphWorkspaceView;

