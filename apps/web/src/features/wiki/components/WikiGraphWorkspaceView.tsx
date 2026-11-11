import { useState, useMemo, useEffect, useRef } from "react";
import { useSearchParams, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Network,
  BookOpen,
  Sparkles,
  Search,
  ArrowRight,
  RefreshCw,
  ChevronDown,
  Check,
} from "lucide-react";
import { KnowledgeGraphCanvas } from "@/features/library/components/KnowledgeGraphCanvas";
import { PaperInspectionDrawer } from "@/features/library/components/PaperInspectionDrawer";
import { PaperDeltaDrawer } from "@/features/library/components/PaperDeltaDrawer";
import { SynthesisDossierPane } from "@/features/library/components/SynthesisDossierPane";
import { AcademicMarkdownRenderer } from "@/components/shared/AcademicMarkdownRenderer";
import { GraphAssistantPane } from "./GraphAssistantPane";
import { PaperLineageDossier } from "./PaperLineageDossier";
import { FormulaDerivationView } from "./FormulaDerivationView";
import { libraryApi } from "@/features/library/api/libraryApi";
import { useFoldersListQuery } from "@/features/library/hooks/useFolderQueries";
import { useWikiGraphStore } from "../stores/useWikiGraphStore";
import type {
  LibraryGraphNode,
  WikiPageItem,
  ResearchGapsResponseData,
  FolderItem,
} from "@/features/library/types";
import { cn } from "@/lib/utils";

export interface WikiGraphWorkspaceViewProps {
  onSelectDocument?: (doc: { id: string; title?: string; filename: string }) => void;
}

type ViewMode = "graph" | "wiki";
type WikiSubTab = "all" | "paper" | "formula" | "gaps";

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

export function WikiGraphWorkspaceView({
  onSelectDocument,
}: WikiGraphWorkspaceViewProps) {
  const [searchParams, setSearchParams] = useSearchParams();
  const focusParam = searchParams.get("focus");
  const modeParam = searchParams.get("mode");
  const urlThreadId = searchParams.get("thread");

  const activeThreadId = useWikiGraphStore((s) => s.activeThreadId);
  const setActiveThreadId = useWikiGraphStore((s) => s.setActiveThreadId);
  const setSelectedFolderId = useWikiGraphStore((s) => s.setSelectedFolderId);
  const includeSubfolders = useWikiGraphStore((s) => s.includeSubfolders);
  const setIncludeSubfolders = useWikiGraphStore((s) => s.setIncludeSubfolders);
  const activeWikiSlug = useWikiGraphStore((s) => s.activeWikiSlug);
  const setActiveWikiSlug = useWikiGraphStore((s) => s.setActiveWikiSlug);

  const folderParam = searchParams.get("folder")?.trim() || null;
  const selectedFolderId = folderParam;

  useEffect(() => {
    if (useWikiGraphStore.getState().selectedFolderId !== folderParam) {
      setSelectedFolderId(folderParam);
    }
  }, [folderParam, setSelectedFolderId]);

  useEffect(() => {
    if (urlThreadId !== activeThreadId) {
      setActiveThreadId(urlThreadId ?? null);
    }
  }, [urlThreadId, activeThreadId, setActiveThreadId]);

  const handleSelectThread = (threadId: string | null) => {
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
  const [mode, setMode] = useState<ViewMode>(
    modeParam === "wiki" ? "wiki" : "graph"
  );
  const [wikiSubTab, setWikiSubTab] = useState<WikiSubTab>("all");
  const [selectedNode, setSelectedNode] = useState<LibraryGraphNode | null>(null);
  const [selectedCommunityId, setSelectedCommunityId] = useState<number | null>(null);
  const [isDossierOpen, setIsDossierOpen] = useState(false);
  const [dossierClusterInfo, setDossierClusterInfo] = useState<{
    clusterId: string;
    topicName: string;
    documentIds: string[];
  } | null>(null);
  const [wikiSearch, setWikiSearch] = useState("");
  const [isAssistantOpen, setIsAssistantOpen] = useState(true);
  const [assistantWidth, setAssistantWidth] = useState<number>(380);
  const [isDraggingAssistant, setIsDraggingAssistant] = useState<boolean>(false);
  const [isFolderDropdownOpen, setIsFolderDropdownOpen] = useState(false);
  const folderDropdownRef = useRef<HTMLDivElement | null>(null);
  const [spotlightState, setSpotlightState] = useState<{
    nodeIds: string[];
    edgeIds: string[];
    pathOrder?: string[];
  } | null>(null);

  const pendingAssistantPrompt = useWikiGraphStore((s) => s.pendingAssistantPrompt);
  useEffect(() => {
    if (pendingAssistantPrompt && !isAssistantOpen) {
      setIsAssistantOpen(true);
    }
  }, [pendingAssistantPrompt, isAssistantOpen]);

  // Drag handler for Assistant Drawer Width (from right edge)
  useEffect(() => {
    if (!isDraggingAssistant) return;
    const prevCursor = document.body.style.cursor;
    const prevUserSelect = document.body.style.userSelect;
    document.body.style.cursor = "col-resize";
    document.body.style.userSelect = "none";

    const handlePointerMove = (e: PointerEvent) => {
      const currentX = window.innerWidth - e.clientX;
      const maxWidth = Math.min(850, Math.floor(window.innerWidth * 0.7));
      const newWidth = Math.max(320, Math.min(maxWidth, currentX));
      setAssistantWidth(newWidth);
    };
    const handlePointerUp = () => setIsDraggingAssistant(false);

    window.addEventListener("pointermove", handlePointerMove);
    window.addEventListener("pointerup", handlePointerUp);
    return () => {
      document.body.style.cursor = prevCursor;
      document.body.style.userSelect = prevUserSelect;
      window.removeEventListener("pointermove", handlePointerMove);
      window.removeEventListener("pointerup", handlePointerUp);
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
  const displayFolderName = selectedFolder ? selectedFolder.name : "All Library Papers";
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
    refetch: refetchGraph,
  } = useQuery({
    queryKey: ["library", "graph", selectedFolderId, includeSubfolders],
    queryFn: () => libraryApi.getLibraryGraph(selectedFolderId, includeSubfolders, false),
  });

  // Compiled Wiki Pages
  const {
    data: rawWikiPagesData,
    isLoading: isLoadingWiki,
    refetch: refetchWiki,
  } = useQuery({
    queryKey: ["wiki", "pages", selectedFolderId, includeSubfolders],
    queryFn: () => libraryApi.listWikiPages(selectedFolderId, includeSubfolders),
  });

  const wikiPages = useMemo<WikiPageItem[]>(() => {
    let rawList: WikiPageItem[] = [];
    if (Array.isArray(rawWikiPagesData)) {
      rawList = rawWikiPagesData;
    } else if (rawWikiPagesData && Array.isArray((rawWikiPagesData as { pages?: WikiPageItem[] }).pages)) {
      rawList = (rawWikiPagesData as { pages: WikiPageItem[] }).pages || [];
    }

    return rawList.filter((p) => {
      if (!p) return false;
      const title = (p.title || "").trim();
      const slug = (p.slug || "").trim();
      const hasContent = Boolean(
        (p.markdown_content && p.markdown_content.trim().length > 0) ||
        (p.summary && p.summary.trim().length > 0)
      );

      // Filter out empty, nameless or untitled pages that have no real content
      const isNamelessOrUntitled =
        !title ||
        title.toLowerCase() === "untitled" ||
        title.toLowerCase() === "untitled page" ||
        title.toLowerCase() === "nameless";

      if (isNamelessOrUntitled && !hasContent) {
        return false;
      }

      // If page has neither title nor slug, filter it out
      if (!title && !slug) {
        return false;
      }

      return true;
    });
  }, [rawWikiPagesData]);

  // Research Gaps Matrix
  const {
    data: gapsData,
    isLoading: isLoadingGaps,
    refetch: refetchGaps,
  } = useQuery<ResearchGapsResponseData>({
    queryKey: ["wiki", "research-gaps", selectedFolderId],
    queryFn: () => libraryApi.getResearchGaps(selectedFolderId),
  });

  const allPagesCount = wikiPages.length;
  const paperPagesCount = useMemo(
    () => wikiPages.filter((p) => p.page_type === "paper").length,
    [wikiPages]
  );
  const formulaPagesCount = useMemo(
    () =>
      wikiPages.filter(
        (p) =>
          p.page_type === "formula" ||
          p.page_type === "concept" ||
          p.page_type === "method"
      ).length,
    [wikiPages]
  );

  // Filtered wiki pages based on subTab & search query
  const filteredWikiPages = useMemo(() => {
    let list = wikiPages;
    if (wikiSubTab === "paper") {
      list = list.filter((p) => p.page_type === "paper");
    } else if (wikiSubTab === "formula") {
      list = list.filter(
        (p) =>
          p.page_type === "formula" ||
          p.page_type === "concept" ||
          p.page_type === "method"
      );
    }
    if (!wikiSearch.trim()) return list;
    const q = wikiSearch.toLowerCase().trim();
    return list.filter(
      (p) =>
        (p.title || "").toLowerCase().includes(q) ||
        (p.slug || "").toLowerCase().includes(q) ||
        (p.page_type || "").toLowerCase().includes(q)
    );
  }, [wikiPages, wikiSubTab, wikiSearch]);

  // Active selected wiki page
  const activeWikiPage = useMemo(() => {
    if (!filteredWikiPages || filteredWikiPages.length === 0) {
      if (wikiPages.length > 0 && activeWikiSlug) {
        return wikiPages.find((p) => p.slug === activeWikiSlug) || null;
      }
      return null;
    }
    if (activeWikiSlug) {
      const match = filteredWikiPages.find((p) => p.slug === activeWikiSlug);
      if (match) return match;
    }
    return filteredWikiPages[0];
  }, [filteredWikiPages, wikiPages, activeWikiSlug]);

  // Fetch full page markdown content on demand
  const activeSlug = activeWikiPage?.slug;
  const { data: fullActiveWikiPage, isLoading: isLoadingPage } = useQuery({
    queryKey: ["wiki-page", activeSlug],
    queryFn: () => libraryApi.getWikiPage(activeSlug!),
    enabled: !!activeSlug,
  });

  const activeMarkdownContent =
    fullActiveWikiPage?.markdown_content ||
    activeWikiPage?.markdown_content ||
    activeWikiPage?.summary ||
    "";

  const [isCompiling, setIsCompiling] = useState(false);
  const handleCompileWiki = async () => {
    setIsCompiling(true);
    try {
      await libraryApi.compileWikiPages(selectedFolderId, includeSubfolders);
      await refetchWiki();
      await refetchGaps();
    } catch (err) {
      console.error("Failed to compile wiki pages:", err);
    } finally {
      setIsCompiling(false);
    }
  };

  const handleSelectWikilink = (linkName: string) => {
    const clean = linkName.trim().toLowerCase();
    const slugCand = clean.replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
    const match = wikiPages.find(
      (p) =>
        p.slug.toLowerCase() === slugCand ||
        p.slug.toLowerCase() === clean ||
        p.title.toLowerCase() === clean ||
        p.title.toLowerCase().includes(clean)
    );
    if (match) {
      setActiveWikiSlug(match.slug);
    }
  };

  const rawNodes = graphData?.nodes || [];
  const rawEdges = graphData?.edges || [];

  const isPaperNode = Boolean(
    selectedNode &&
      (selectedNode.type?.toLowerCase() === "paper" ||
        selectedNode.group?.toLowerCase() === "paper" ||
        selectedNode.metadata?.paper_id ||
        selectedNode.metadata?.document_id)
  );

  const handleOpenDossierForPaper = (docId: string, title?: string) => {
    const node = rawNodes.find(
      (n) =>
        n.id === docId ||
        n.metadata?.paper_id === docId ||
        n.metadata?.document_id === docId
    );
    const commId = node?.community_id ?? 0;
    const commLabel =
      node?.community_label ||
      title ||
      (selectedFolder ? selectedFolder.name : "Thematic Lineage Cluster");
    const clusterDocIds = rawNodes
      .filter(
        (n) =>
          (node?.community_id != null ? n.community_id === node.community_id : true) &&
          (n.metadata?.paper_id || n.metadata?.document_id)
      )
      .map(
        (n) =>
          (n.metadata?.paper_id as string) ||
          (n.metadata?.document_id as string) ||
          n.id
      );

    const docIds = Array.from(new Set([docId, ...clusterDocIds]));

    setDossierClusterInfo({
      clusterId: `cluster-${commId}`,
      topicName: commLabel,
      documentIds: docIds,
    });
    setIsDossierOpen(true);
  };

  const activeClusterId = useMemo(() => {
    if (selectedCommunityId !== null) return String(selectedCommunityId);
    if (selectedNode?.community_id != null) return String(selectedNode.community_id);
    if (dossierClusterInfo?.clusterId) return dossierClusterInfo.clusterId.replace(/^cluster-/, "");
    return null;
  }, [selectedCommunityId, selectedNode, dossierClusterInfo]);

  // Auto-focus on node if focus parameter is present
  useEffect(() => {
    if (focusParam && rawNodes.length > 0) {
      const match = rawNodes.find(
        (n) => n.id === focusParam || (n.metadata?.paper_id && String(n.metadata.paper_id) === focusParam)
      );
      if (match) {
        setSelectedNode(match);
        setMode("graph");
      }
    }
  }, [focusParam, rawNodes]);

  return (
    <div
      data-testid="wiki-graph-workspace"
      className="flex-1 flex flex-col h-screen w-full bg-[#fbf9f5] dark:bg-[#181715] text-ink dark:text-[#f3f2ef] overflow-hidden"
    >
      {/* 1. Header Toolbar */}
      <header className="h-14 px-4 border-b border-[#e8e4dc] dark:border-[#2e2b26] bg-[#fdfcf9] dark:bg-[#1c1b18] flex items-center justify-between gap-3 shrink-0 z-20">
        <div className="flex items-center gap-3">
          {/* Mode Switcher Tabs (2 Modes) */}
          <nav
            aria-label="Graph Mode"
            className="flex items-center gap-1 bg-[#ede8df]/70 dark:bg-[#252320] p-0.5 rounded-lg border border-[#e2dcd2]/70 dark:border-[#322f2a]"
          >
            <button
              type="button"
              onClick={() => setMode("graph")}
              className={cn(
                "px-3 py-1 rounded-md text-xs font-medium transition-colors cursor-pointer flex items-center gap-1.5",
                mode === "graph"
                  ? "bg-white dark:bg-[#1e1c19] text-[#c15f3e] font-semibold shadow-2xs"
                  : "text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-200"
              )}
            >
              <Network className="w-3.5 h-3.5" />
              <span>Knowledge Graph</span>
            </button>
            <button
              type="button"
              onClick={() => setMode("wiki")}
              className={cn(
                "px-3 py-1 rounded-md text-xs font-medium transition-colors cursor-pointer flex items-center gap-1.5",
                mode === "wiki"
                  ? "bg-white dark:bg-[#1e1c19] text-[#c15f3e] font-semibold shadow-2xs"
                  : "text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-200"
              )}
            >
              <BookOpen className="w-3.5 h-3.5" />
              <span>Wiki Graph</span>
              {wikiPages.length > 0 && (
                <span className="text-[10px] opacity-75 font-mono">
                  ({wikiPages.length})
                </span>
              )}
            </button>
          </nav>

          {/* Top-Left Workspace Scope Pill */}
          <div className="relative" ref={folderDropdownRef}>
            <button
              type="button"
              data-testid="folder-scope-pill"
              onClick={() => setIsFolderDropdownOpen((prev) => !prev)}
              className="h-8 px-2.5 rounded-lg border border-[#e2dcd2] dark:border-[#322f2a] bg-white dark:bg-[#201e1a] text-xs font-medium text-ink dark:text-zinc-200 hover:bg-[#f5f2eb] dark:hover:bg-[#282622] flex items-center gap-2 transition-colors cursor-pointer shadow-2xs font-sans"
              aria-haspopup="listbox"
              aria-expanded={isFolderDropdownOpen}
              title="Workspace Scope"
            >
              <span
                className="w-2.5 h-2.5 rounded-full shrink-0"
                style={{ backgroundColor: dotColor }}
              />
              <span className="truncate max-w-[140px] font-medium font-sans">{displayFolderName}</span>
              <ChevronDown
                className={cn(
                  "w-3.5 h-3.5 text-muted transition-transform",
                  isFolderDropdownOpen && "rotate-180"
                )}
              />
            </button>

            {isFolderDropdownOpen && (
              <div
                data-testid="folder-scope-dropdown"
                className="absolute left-0 top-full mt-1.5 w-64 max-h-80 overflow-y-auto scrollbar-thin z-50 p-1.5 rounded-2xl bg-white dark:bg-[#212120] text-ink dark:text-zinc-200 border border-[#e5dfd4] dark:border-[#38342e] shadow-xl animate-in fade-in zoom-in-95 duration-150"
              >
                <div className="px-2.5 py-1 text-3xs font-semibold uppercase tracking-wider text-muted dark:text-zinc-500 font-sans">
                  Workspace Scope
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
                  <span className="flex-1 truncate">All Library Papers</span>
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
                    Include subfolders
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
        </div>

        {/* Right Section: Refresh & AI Assistant */}
        <div className="flex items-center gap-2">
          {/* Prominent Open Cluster Synthesis Workspace Button */}
          {activeClusterId && (
            <button
              type="button"
              data-testid="open-cluster-synthesis-btn"
              onClick={() => navigate(`/graph/clusters/${activeClusterId}`)}
              className="px-2.5 py-1.5 rounded-lg border border-[#d97706]/40 bg-[#d97706]/10 text-[#f59e0b] hover:bg-[#d97706]/20 text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer font-sans"
              title="Open full-screen cluster synthesis workspace"
              aria-label="Open Cluster Synthesis ↗"
            >
              <Sparkles className="w-3.5 h-3.5 text-[#f59e0b]" />
              <span className="hidden sm:inline">Open Cluster Synthesis ↗</span>
            </button>
          )}

          {/* Living Synthesis Cluster Dossier Button */}
          <button
            type="button"
            data-testid="cluster-dossier-toggle-btn"
            onClick={() => {
              const communityId = selectedNode?.community_id ?? 0;
              const communityLabel =
                selectedNode?.community_label ||
                (selectedFolder ? selectedFolder.name : "Cluster Synthesis Dossier");
              const clusterDocIds = rawNodes
                .filter(
                  (n) =>
                    (n.metadata?.paper_id || n.metadata?.document_id) &&
                    (selectedNode?.community_id != null
                      ? n.community_id === selectedNode.community_id
                      : true)
                )
                .map(
                  (n) =>
                    (n.metadata?.paper_id as string) ||
                    (n.metadata?.document_id as string) ||
                    n.id
                );

              setDossierClusterInfo({
                clusterId: `cluster-${communityId}`,
                topicName: communityLabel,
                documentIds: clusterDocIds,
              });
              setIsDossierOpen((prev) => !prev);
            }}
            className={cn(
              "px-2.5 py-1.5 rounded-lg border text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer font-sans",
              isDossierOpen
                ? "bg-[#d97706]/15 border-[#d97706]/40 text-[#f59e0b]"
                : "bg-white dark:bg-[#201e1a] border-[#e2dcd2] dark:border-[#322f2a] text-muted hover:text-ink"
            )}
            title="Cluster Dossier"
            aria-label="Cluster Dossier"
          >
            <Sparkles className="w-3.5 h-3.5 text-[#f59e0b]" />
            <span className="hidden sm:inline">Cluster Dossier</span>
          </button>

          <button
            type="button"
            onClick={() => {
              if (mode === "graph") refetchGraph();
              if (mode === "wiki") {
                if (wikiSubTab === "gaps") refetchGaps();
                else refetchWiki();
              }
            }}
            className="p-1.5 rounded-lg border border-[#e2dcd2] dark:border-[#322f2a] bg-white dark:bg-[#201e1a] hover:bg-[#f5f2eb] dark:hover:bg-[#282622] text-muted hover:text-ink transition-colors cursor-pointer"
            title="Refresh"
          >
            <RefreshCw className="w-3.5 h-3.5" />
          </button>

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
            title="AI Graph Assistant"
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
          {/* MODE 1: KNOWLEDGE GRAPH CANVAS */}
          {mode === "graph" && (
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
                onSelectNode={(node) => setSelectedNode(node)}
                onSelectDocument={onSelectDocument}
                onOpenClusterSynthesis={(clusterId) => navigate(`/graph/clusters/${clusterId}`)}
              />

            {/* Paper 3-Second Technical Delta Drawer */}
            <div
              className={cn(
                "absolute top-0 right-0 bottom-0 transition-transform duration-300 ease-[cubic-bezier(0.2,0,0,1)] z-30 shadow-2xl",
                selectedNode && isPaperNode && !isDossierOpen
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
                  isOpen={!!selectedNode && isPaperNode && !isDossierOpen}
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
                  onOpenDossier={handleOpenDossierForPaper}
                  onSelectPaper={(paperId) => {
                    const match = rawNodes.find(
                      (n) =>
                        n.id === paperId ||
                        n.metadata?.paper_id === paperId ||
                        n.metadata?.document_id === paperId
                    );
                    if (match) setSelectedNode(match);
                  }}
                />
              )}
            </div>

            {/* Entity / Concept Inspection Drawer (Non-Paper Nodes) */}
            <div
              className={cn(
                "absolute top-0 right-0 bottom-0 w-80 md:w-96 transition-transform duration-300 ease-[cubic-bezier(0.2,0,0,1)] z-30 shadow-2xl",
                selectedNode && !isPaperNode && !isDossierOpen
                  ? "translate-x-0"
                  : "translate-x-full pointer-events-none"
              )}
            >
              {selectedNode && !isPaperNode && (
                <PaperInspectionDrawer
                  isOpen={!!selectedNode && !isPaperNode && !isDossierOpen}
                  node={selectedNode}
                  allNodes={rawNodes}
                  allEdges={rawEdges}
                  onClose={() => setSelectedNode(null)}
                  onSelectNode={(id) => {
                    const target = rawNodes.find((n) => n.id === id);
                    if (target) setSelectedNode(target);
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
                  onViewWiki={(node) => {
                    setMode("wiki");
                    setWikiSubTab("all");
                    const match = wikiPages.find(
                      (p) =>
                        p.slug.toLowerCase().includes(node.label.toLowerCase()) ||
                        node.label.toLowerCase().includes(p.slug.toLowerCase()) ||
                        (p.yaml_metadata?.paper_id && String(p.yaml_metadata.paper_id) === node.id)
                    );
                    if (match) setActiveWikiSlug(match.slug);
                  }}
                />
              )}
            </div>

            {/* Living Synthesis Dossier Side-Panel */}
            <div
              className={cn(
                "absolute top-0 right-0 bottom-0 transition-transform duration-300 ease-[cubic-bezier(0.2,0,0,1)] z-40 shadow-2xl",
                isDossierOpen ? "translate-x-0" : "translate-x-full pointer-events-none"
              )}
            >
              <SynthesisDossierPane
                key={dossierClusterInfo?.clusterId || "dossier-panel"}
                isOpen={isDossierOpen}
                onClose={() => setIsDossierOpen(false)}
                clusterId={dossierClusterInfo?.clusterId}
                topicName={dossierClusterInfo?.topicName}
                documentIds={dossierClusterInfo?.documentIds}
                folderId={selectedFolderId}
                onOpenFullScreen={(cId) => navigate(`/graph/clusters/${cId.replace(/^cluster-/, "")}`)}
                onSelectPaperTitle={(title) => {
                  const matched = rawNodes.find(
                    (n) =>
                      n.label.toLowerCase().includes(title.toLowerCase()) ||
                      title.toLowerCase().includes(n.label.toLowerCase())
                  );
                  if (matched) {
                    setSelectedNode(matched);
                    setIsDossierOpen(false);
                  }
                }}
              />
            </div>
          </div>
        )}

        {/* MODE 2: WIKI GRAPH (COMPILED PAGES & RESEARCH GAPS) */}
        {mode === "wiki" && (
          <div className="h-full w-full flex flex-col overflow-hidden">
            {/* Sub-tab Switcher for Wiki Graph */}
            <div className="h-10 px-4 border-b border-[#ece8df] dark:border-[#2a2824] bg-[#f8f6f0] dark:bg-[#1c1b18] flex items-center justify-between shrink-0">
              <div className="flex items-center gap-2">
                <span className="text-xs text-muted font-medium font-sans">Category:</span>
                <select
                  data-testid="wiki-category-select"
                  value={wikiSubTab}
                  onChange={(e) => setWikiSubTab(e.target.value as any)}
                  className="h-7 px-2.5 rounded-lg border border-[#e2dcd2] dark:border-[#322f2a] bg-white dark:bg-[#201e1a] text-xs font-medium text-ink dark:text-zinc-200 outline-none focus:border-[#c15f3e] shadow-2xs font-sans cursor-pointer"
                >
                  <option value="all">All Pages ({allPagesCount})</option>
                  <option value="paper">Papers ({paperPagesCount})</option>
                  <option value="formula">Formulas & Concepts ({formulaPagesCount})</option>
                  <option value="gaps">Research Gaps</option>
                </select>
              </div>

              {/* Action Toolbar: Compile Wiki from Library */}
              <button
                type="button"
                data-testid="compile-wiki-toolbar-btn"
                onClick={handleCompileWiki}
                disabled={isCompiling}
                className="px-2.5 py-1 rounded-lg bg-[#c15f3e] text-white text-xs font-medium hover:bg-[#a54f33] transition-colors cursor-pointer flex items-center gap-1.5 shadow-2xs disabled:opacity-50 font-sans"
              >
                <RefreshCw className={cn("w-3 h-3", isCompiling && "animate-spin")} />
                <span>{isCompiling ? "Compiling..." : "Compile Wiki from Library"}</span>
              </button>
            </div>

            {/* Sub-view 1: Compiled Pages */}
            {wikiSubTab !== "gaps" && (
              <div className="flex-1 flex overflow-hidden font-sans">
                {/* Left: Wiki Pages Sidebar List */}
                <aside
                  aria-label="Wiki Pages List"
                  className="w-72 border-r border-[#e8e4dc] dark:border-[#2e2b26] bg-[#fcfbf7] dark:bg-[#1a1916] flex flex-col shrink-0"
                >
                  <div className="p-2.5 border-b border-[#ece8df] dark:border-[#2a2824]">
                    <div className="relative">
                      <Search className="w-3.5 h-3.5 absolute left-2.5 top-1/2 -translate-y-1/2 text-muted pointer-events-none" />
                      <input
                        type="text"
                        value={wikiSearch}
                        onChange={(e) => setWikiSearch(e.target.value)}
                        placeholder="Search wiki pages..."
                        className="w-full h-7 pl-8 pr-2 rounded-md bg-white dark:bg-[#22201d] border border-[#e2dcd2] dark:border-[#322f2a] text-xs text-ink dark:text-zinc-100 placeholder:text-muted outline-none focus:border-[#c15f3e] font-sans"
                      />
                    </div>
                  </div>

                  <div className="flex-1 overflow-y-auto p-2 space-y-1 scrollbar-none font-sans">
                    {isLoadingWiki ? (
                      <div className="p-4 text-center text-xs text-muted">
                        Loading wiki pages...
                      </div>
                    ) : filteredWikiPages.length === 0 ? (
                      <div className="p-4 text-center text-xs text-muted">
                        No compiled wiki pages found.
                      </div>
                    ) : (
                      filteredWikiPages.map((page) => {
                        const isSelected = activeWikiPage?.slug === page.slug;
                        return (
                          <button
                            key={page.id}
                            type="button"
                            onClick={() => setActiveWikiSlug(page.slug)}
                            title={`[[${page.slug}]]`}
                            className={cn(
                              "w-full text-left px-2.5 py-2 rounded-lg text-xs transition-colors cursor-pointer flex items-center justify-between gap-2 border",
                              isSelected
                                ? "bg-[#c15f3e]/10 border-[#c15f3e]/30 text-[#c15f3e] font-semibold"
                                : "bg-white/70 dark:bg-[#201e1a] border-transparent hover:border-[#e2dcd2] dark:hover:border-[#322f2a] text-ink dark:text-zinc-200 hover:bg-white dark:hover:bg-[#24221e]"
                            )}
                          >
                            <span className="truncate font-serif flex-1">{page.title}</span>
                            <span
                              className={cn(
                                "px-1.5 py-0.5 rounded text-[9px] font-mono uppercase shrink-0 transition-colors",
                                isSelected
                                  ? "bg-[#c15f3e]/15 text-[#c15f3e] font-medium"
                                  : "bg-black/5 dark:bg-white/10 text-muted"
                              )}
                            >
                              {page.page_type}
                            </span>
                          </button>
                        );
                      })
                    )}
                  </div>
                </aside>

                {/* Right: Wiki Page Preview / Lineage Dossier / Formula View */}
                <main className="flex-1 overflow-y-auto p-6 bg-white dark:bg-[#161513]">
                  {activeWikiPage ? (
                    activeWikiPage.page_type === "paper" ? (
                      <PaperLineageDossier
                        page={activeWikiPage}
                        fullPage={fullActiveWikiPage}
                        allPages={wikiPages}
                        onSelectSlug={setActiveWikiSlug}
                        onOpenOnGraph={(nodePage) => {
                          setMode("graph");
                          const docId = String(
                            nodePage.yaml_metadata?.source_document_id ||
                              nodePage.yaml_metadata?.document_id ||
                              nodePage.id
                          );
                          const matched = rawNodes.find(
                            (n) =>
                              n.label.toLowerCase() === nodePage.title.toLowerCase() ||
                              n.id === nodePage.slug ||
                              (n.metadata?.paper_id && String(n.metadata.paper_id) === docId)
                          );
                          if (matched) setSelectedNode(matched);
                        }}
                      />
                    ) : activeWikiPage.page_type === "formula" ? (
                      <FormulaDerivationView
                        page={activeWikiPage}
                        fullPage={fullActiveWikiPage}
                        allPages={wikiPages}
                        onSelectSlug={setActiveWikiSlug}
                        onOpenOnGraph={(nodePage) => {
                          setMode("graph");
                          const matched = rawNodes.find(
                            (n) =>
                              n.label.toLowerCase() === nodePage.title.toLowerCase() ||
                              n.id === nodePage.slug ||
                              (n.name && n.name.toLowerCase() === nodePage.title.toLowerCase()) ||
                              (n.metadata?.latex &&
                                nodePage.yaml_metadata?.latex &&
                                n.metadata.latex === nodePage.yaml_metadata.latex)
                          );
                          if (matched) setSelectedNode(matched);
                        }}
                      />
                    ) : (
                      <article className="max-w-3xl mx-auto space-y-4">
                        <header className="pb-3 border-b border-[#ece8df] dark:border-[#2a2824] flex items-center justify-between gap-2">
                          <div>
                            <div className="flex items-center gap-2 mb-1">
                              <span className="px-2 py-0.5 rounded text-[10px] font-mono uppercase bg-[#c15f3e]/10 text-[#c15f3e] font-semibold">
                                {activeWikiPage.page_type}
                              </span>
                              <span className="text-xs text-muted font-mono">
                                [[{activeWikiPage.slug}]]
                              </span>
                            </div>
                            <h2 className="font-serif font-bold text-xl text-[#1a1918] dark:text-[#f4f1ea]">
                              {activeWikiPage.title}
                            </h2>
                          </div>

                          <button
                            type="button"
                            onClick={() => {
                              setMode("graph");
                              const matched = rawNodes.find(
                                (n) =>
                                  n.label.toLowerCase() === activeWikiPage.title.toLowerCase() ||
                                  n.id === activeWikiPage.slug
                              );
                              if (matched) setSelectedNode(matched);
                            }}
                            className="px-2.5 py-1.5 rounded-lg border border-[#e2dcd2] dark:border-[#322f2a] hover:bg-[#f5f2eb] dark:hover:bg-[#282622] text-xs font-medium text-ink dark:text-zinc-200 flex items-center gap-1.5 cursor-pointer font-sans"
                            title="View in Graph"
                          >
                            <Network className="w-3.5 h-3.5 text-[#c15f3e]" />
                            <span>View in Graph</span>
                          </button>
                        </header>

                        {/* Wikilinks references */}
                        {activeWikiPage.wikilinks.length > 0 && (
                          <div className="flex items-center gap-1.5 flex-wrap text-xs text-muted font-sans">
                            <span className="font-medium">Wikilinks:</span>
                            {activeWikiPage.wikilinks.map((link) => (
                              <button
                                key={link}
                                type="button"
                                onClick={() => handleSelectWikilink(link)}
                                className="px-2 py-0.5 rounded bg-surface dark:bg-[#22201d] border border-[#e2dcd2] dark:border-[#322f2a] text-[#c15f3e] hover:underline cursor-pointer font-sans text-[11px]"
                              >
                                [[{link}]]
                              </button>
                            ))}
                          </div>
                        )}

                        {/* Markdown Content */}
                        <div className="pt-2 text-ink dark:text-zinc-100 text-sm leading-relaxed">
                          {isLoadingPage && !activeMarkdownContent ? (
                            <div className="py-8 text-center text-xs text-muted font-sans">
                              Loading wiki article content...
                            </div>
                          ) : (
                            <AcademicMarkdownRenderer content={activeMarkdownContent} />
                          )}
                        </div>
                      </article>
                    )
                  ) : filteredWikiPages.length === 0 ? (
                    <div className="h-full flex flex-col items-center justify-center p-8 text-center max-w-md mx-auto space-y-4 font-sans">
                      <div className="w-12 h-12 rounded-2xl bg-[#c15f3e]/10 flex items-center justify-center text-[#c15f3e]">
                        <BookOpen className="w-6 h-6" />
                      </div>
                      <div className="space-y-1">
                        <h3 className="font-serif font-bold text-base text-ink dark:text-zinc-100">
                          No Knowledge Wiki Pages Yet
                        </h3>
                        <p className="text-xs text-muted leading-relaxed font-sans">
                          Compile academic concepts, mathematical formulations, and [[wikilinks]] from library papers.
                        </p>
                      </div>
                    </div>
                  ) : (
                    <div className="h-full flex items-center justify-center text-xs text-muted font-sans">
                      Select a wiki page to view detailed analysis.
                    </div>
                  )}
                </main>
              </div>
            )}

            {/* Sub-view 2: Research Gaps Synthesis Matrix */}
            {wikiSubTab === "gaps" && (
              <div className="flex-1 overflow-y-auto p-6 bg-white dark:bg-[#161513] font-sans">
                <div className="max-w-4xl mx-auto space-y-6">
                  <header className="pb-3 border-b border-[#ece8df] dark:border-[#2a2824] flex items-center justify-between">
                    <div>
                      <div className="flex items-center gap-2 mb-1">
                        <Sparkles className="w-4 h-4 text-[#c15f3e]" />
                        <span className="text-xs font-semibold text-[#c15f3e] uppercase tracking-wider font-sans">
                          Research Gaps Matrix
                        </span>
                      </div>
                      <h2 className="font-serif font-bold text-xl text-[#1a1918] dark:text-[#f4f1ea]">
                        Synthesized Bottlenecks & Frontiers
                      </h2>
                    </div>

                    <span className="text-xs text-muted font-sans">
                      {gapsData?.total_papers_analyzed || 0} papers analyzed
                    </span>
                  </header>

                  {isLoadingGaps ? (
                    <div className="py-12 text-center text-xs text-muted font-sans">
                      Analyzing research gaps from library papers...
                    </div>
                  ) : gapsData ? (
                    <div className="space-y-6">
                      {/* Unsolved Frontiers Cards */}
                      {Array.isArray(gapsData.unsolved_frontiers) &&
                        gapsData.unsolved_frontiers.length > 0 && (
                          <div className="space-y-3">
                            <h3 className="font-serif font-semibold text-xs text-muted uppercase tracking-wider">
                              Unresolved Frontiers & Bottlenecks ({gapsData.unsolved_frontiers.length})
                            </h3>
                            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                              {gapsData.unsolved_frontiers.map((f, idx) => (
                                <div
                                  key={idx}
                                  className="p-3.5 rounded-xl bg-[#fdfcf9] dark:bg-[#1f1e1a] border border-[#ece8df] dark:border-[#2a2824] space-y-2 flex flex-col justify-between shadow-2xs font-sans"
                                >
                                  <div className="space-y-1.5">
                                    <span className="inline-block px-2 py-0.5 rounded text-[10px] font-sans font-medium bg-[#c15f3e]/10 text-[#c15f3e]">
                                      {f.domain}
                                    </span>
                                    <p className="text-xs text-ink dark:text-zinc-100 font-medium leading-snug font-sans">
                                      {f.bottleneck_description}
                                    </p>
                                    {f.acknowledged_by && f.acknowledged_by.length > 0 && (
                                      <p className="text-[10px] text-muted font-sans">
                                        Reported by: {f.acknowledged_by.join(", ")}
                                      </p>
                                    )}
                                  </div>
                                  {f.potential_solution && (
                                    <div className="pt-2 border-t border-[#f0ede6] dark:border-[#282622] text-[11px] text-muted font-sans">
                                      <span className="font-semibold text-ink dark:text-zinc-200">Recommendation: </span>
                                      {f.potential_solution}
                                    </div>
                                  )}
                                </div>
                              ))}
                            </div>
                          </div>
                        )}

                      {/* Recommended Directions */}
                      {Array.isArray(gapsData.recommended_directions) &&
                        gapsData.recommended_directions.length > 0 && (
                          <div className="p-4 rounded-xl bg-[#c15f3e]/5 border border-[#c15f3e]/20 space-y-2 font-sans">
                            <h3 className="font-serif font-semibold text-xs text-[#c15f3e] uppercase tracking-wider flex items-center gap-1.5">
                              <ArrowRight className="w-3.5 h-3.5" />
                              Recommended Directions
                            </h3>
                            <ul className="space-y-1.5 text-xs text-ink dark:text-zinc-200 font-sans">
                              {gapsData.recommended_directions.map((dir, idx) => (
                                <li key={idx} className="flex items-start gap-2">
                                  <span className="text-[#c15f3e] font-bold">•</span>
                                  <span>{typeof dir === "string" ? dir : (dir as any).title || ""}</span>
                                </li>
                              ))}
                            </ul>
                          </div>
                        )}

                      {/* Synthesized Matrix Markdown */}
                      {gapsData.synthesized_matrix_markdown && (
                        <div className="p-5 rounded-xl bg-[#fbf9f5] dark:bg-[#1a1916] border border-[#ece8df] dark:border-[#2a2824]">
                          <AcademicMarkdownRenderer
                            content={gapsData.synthesized_matrix_markdown}
                          />
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="py-12 text-center text-xs text-muted font-sans">
                      No research gap data available. Star ⭐ library papers to activate causal gap synthesis.
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        )}

        {/* Floating pill for active spotlight in wiki mode */}
        {mode === "wiki" && spotlightState && spotlightState.nodeIds && spotlightState.nodeIds.length > 0 && (
          <div className="absolute bottom-6 left-1/2 -translate-x-1/2 z-30 animate-in fade-in slide-in-from-bottom-2 duration-200">
            <button
              type="button"
              data-testid="spotlight-return-pill"
              onClick={() => setMode("graph")}
              className="px-4 py-2 rounded-full bg-[#1c1b18] text-[#fdfcf9] dark:bg-[#fdfcf9] dark:text-[#1c1b18] shadow-lg border border-[#e2dcd2]/20 dark:border-[#322f2a] text-xs font-medium flex items-center gap-2 hover:scale-105 transition-all cursor-pointer font-sans"
              aria-label={`View subgraph in canvas (${spotlightState.nodeIds.length} nodes)`}
            >
              <span>🗺️</span>
              <span>View subgraph in canvas ({spotlightState.nodeIds.length} nodes)</span>
            </button>
          </div>
        )}
      </div>

      {/* Right AI Assistant Sidebar with Draggable Resize Handle */}
      {isAssistantOpen && (
        <div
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
            title="Drag to resize assistant (320px - 850px)"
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
            onOpenWiki={(payload) => {
              setMode("wiki");
              setWikiSubTab("all");
              if (payload.slug) {
                setActiveWikiSlug(payload.slug);
              }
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
          aria-label="Open AI Graph Assistant"
          title="Open AI Graph Assistant"
        >
          <Sparkles className="w-4 h-4 text-[#c15f3e]" />
          <span>AI Graph Assistant</span>
        </button>
      )}
    </div>
  </div>
);
}
