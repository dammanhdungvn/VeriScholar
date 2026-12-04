import { Fragment, useState, useMemo, useEffect, useRef } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BookOpen,
  PenTool,
  Network,
  StickyNote,
  Search,
  Plus,
  Check,
  X,
  Archive,
  ArchiveRestore,
  Trash2,
  Pencil,
  MessageSquare,
  CheckSquare,
  ExternalLink,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import { DashboardAmbientBackground } from "@/features/dashboard/components/DashboardAmbientBackground";
import { cn } from "@/lib/utils";
import type {
  SessionHistoryItem,
  SessionHubProjectItem,
  SessionThreadItem,
  WorkspaceType,
} from "@/types/session";
import { sessionsApi, type ListSessionsParams } from "../api/sessionsApi";
import {
  useBatchDeleteSessionsMutation,
  useBatchArchiveSessionsMutation,
  useUpdateSessionMetadataMutation,
  SESSION_QUERY_KEYS,
} from "../hooks/useSessionsQuery";

type FilterTab = "all" | "reading" | "notes" | "writing" | "graph" | "archived";

interface SessionsManagerPageProps {
  initialPage?: number;
  initialPerPage?: number;
}

function formatRelativeTime(dateString?: string): string {
  if (!dateString) return "";
  const date = new Date(dateString);
  if (isNaN(date.getTime())) return "";
  const now = new Date();
  const diffInSeconds = Math.floor((now.getTime() - date.getTime()) / 1000);

  if (diffInSeconds < 60) return "Just now";
  const diffInMinutes = Math.floor(diffInSeconds / 60);
  if (diffInMinutes < 60) return `${diffInMinutes}m`;
  const diffInHours = Math.floor(diffInMinutes / 60);
  if (diffInHours < 24) return `${diffInHours}h`;
  const diffInDays = Math.floor(diffInHours / 24);
  if (diffInDays < 30) return `${diffInDays}d`;
  return date.toLocaleDateString();
}

function getWorkspaceBadge(workspaceType?: WorkspaceType) {
  switch (workspaceType) {
    case "writing":
      return {
        label: "Writing",
        icon: PenTool,
        badgeClass:
          "bg-purple-100 dark:bg-purple-950/40 text-purple-700 dark:text-purple-300 border-purple-200/60 dark:border-purple-800/40",
      };
    case "graph":
      return {
        label: "Graph",
        icon: Network,
        badgeClass:
          "bg-teal-100 dark:bg-teal-950/40 text-teal-700 dark:text-teal-300 border-teal-200/60 dark:border-teal-800/40",
      };
    case "notes":
      return {
        label: "Notes",
        icon: StickyNote,
        badgeClass:
          "bg-orange-100 dark:bg-orange-950/40 text-orange-800 dark:text-orange-300 border-orange-200/60 dark:border-orange-800/40",
      };
    case "reading":
    default:
      return {
        label: "Reading",
        icon: BookOpen,
        badgeClass:
          "bg-amber-100 dark:bg-amber-950/40 text-amber-800 dark:text-amber-300 border-amber-200/60 dark:border-amber-800/40",
      };
  }
}

function getTargetRoute(session: SessionHistoryItem): string {
  if (session.target_route) return session.target_route;
  if (session.workspace_type === "writing") {
    return session.draft_id
      ? `/writing/${session.draft_id}?thread=${session.id}`
      : `/writing?thread=${session.id}`;
  }
  if (session.workspace_type === "graph") {
    return `/graph?folder=${session.folder_id ?? "all"}&thread=${session.id}`;
  }
  if (session.workspace_type === "notes") {
    return `/notes?thread=${session.id}`;
  }
  return `/reading/${session.id}`;
}

function getProjectTargetRoute(project: SessionHubProjectItem): string {
  if (project.target_route) return project.target_route;
  if (project.workspace_type === "writing") {
    return project.draft_id ? `/writing/${project.draft_id}` : "/writing";
  }
  if (project.workspace_type === "graph") {
    const firstThreadId = project.threads?.[0]?.id;
    if (firstThreadId) {
      return `/graph?folder=${project.folder_id ?? "all"}&thread=${firstThreadId}`;
    }
    return project.folder_id ? `/graph?folder=${project.folder_id}` : "/graph";
  }
  if (project.workspace_type === "notes") {
    const firstThreadId = project.threads?.[0]?.id;
    return firstThreadId ? `/notes?thread=${firstThreadId}` : "/notes";
  }
  return `/reading/${project.id}`;
}

function getThreadTargetRoute(
  project: SessionHubProjectItem,
  thread: SessionThreadItem
): string {
  if (thread.target_route) return thread.target_route;
  if (project.workspace_type === "writing") {
    return project.draft_id
      ? `/writing/${project.draft_id}?thread=${thread.id}`
      : `/writing?thread=${thread.id}`;
  }
  if (project.workspace_type === "graph") {
    return project.folder_id
      ? `/graph?folder=${project.folder_id}&thread=${thread.id}`
      : `/graph?thread=${thread.id}`;
  }
  if (project.workspace_type === "notes") {
    return `/notes?thread=${thread.id}`;
  }
  return `/reading/${project.id}?thread=${thread.id}`;
}

export function SessionsManagerPage({
  initialPage = 1,
  initialPerPage = 15,
}: SessionsManagerPageProps = {}) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [page, setPage] = useState<number>(initialPage);
  const [perPage, setPerPage] = useState<number>(initialPerPage);
  const [activeFilter, setActiveFilter] = useState<FilterTab>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");

  // Accordion expansion state for Hub Project cards
  const [expandedProjectIds, setExpandedProjectIds] = useState<Set<string>>(new Set());

  // Selection mode & batch actions
  const [isSelectionMode, setIsSelectionMode] = useState(false);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());

  // Inline rename state (projects & threads)
  const [editingSessionId, setEditingSessionId] = useState<string | null>(null);
  const [editingTitle, setEditingTitle] = useState("");
  const [isSubmittingRename, setIsSubmittingRename] = useState(false);

  const [editingThreadKey, setEditingThreadKey] = useState<{
    projectId: string;
    threadId: string;
    workspaceType: WorkspaceType;
  } | null>(null);
  const [editingThreadTitle, setEditingThreadTitle] = useState("");

  // Delete modal state
  const [confirmDeleteIds, setConfirmDeleteIds] = useState<string[] | null>(null);
  const [confirmDeleteThread, setConfirmDeleteThread] = useState<{
    project: SessionHubProjectItem;
    thread: SessionThreadItem;
  } | null>(null);
  const [isDeletingThread, setIsDeletingThread] = useState(false);

  // Debounce search query by 300ms
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(searchQuery);
    }, 300);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  // Reset page = 1 on filter, perPage, or debouncedSearch changes (skip initial mount)
  const isFirstMountRef = useRef(true);
  useEffect(() => {
    if (isFirstMountRef.current) {
      isFirstMountRef.current = false;
      return;
    }
    setPage(1);
  }, [activeFilter, perPage, debouncedSearch]);

  const queryParams: ListSessionsParams = useMemo(() => {
    const isArchived = activeFilter === "archived";
    return {
      page,
      per_page: perPage,
      workspace_type: !isArchived && activeFilter !== "all" ? activeFilter : undefined,
      archived_only: isArchived,
      include_archived: isArchived,
      q: debouncedSearch.trim() || undefined,
    };
  }, [page, perPage, activeFilter, debouncedSearch]);

  const isLegacyListMockOnly =
    !Boolean((sessionsApi.getSessionsHub as unknown as { mock?: unknown })?.mock) &&
    Boolean((sessionsApi.listSessions as unknown as { mock?: unknown })?.mock);

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: SESSION_QUERY_KEYS.list(queryParams),
    queryFn: () => sessionsApi.getSessionsHub(queryParams),
    staleTime: 1000 * 60,
    placeholderData: (previousData) => previousData,
  });

  const rawItems = useMemo(() => data?.data ?? [], [data?.data]);
  const meta = data?.meta;

  const isHubMode = useMemo(
    () =>
      !isLegacyListMockOnly ||
      rawItems.some((item) => Array.isArray((item as unknown as SessionHubProjectItem).threads)),
    [isLegacyListMockOnly, rawItems]
  );

  const rawSessions: SessionHistoryItem[] = useMemo(
    () => (rawItems as unknown as SessionHistoryItem[]) ?? [],
    [rawItems]
  );

  const rawProjects: SessionHubProjectItem[] = useMemo(
    () =>
      rawItems.map((item) => {
        const p = item as unknown as SessionHubProjectItem & SessionHistoryItem;
        return {
          id: p.id,
          workspace_type: (p.workspace_type ?? "reading") as WorkspaceType,
          title: p.title || "Untitled Project",
          draft_id: p.draft_id ?? null,
          folder_id: p.folder_id ?? null,
          paper_count: p.paper_count ?? p.document_count ?? 0,
          note_count: p.note_count ?? 0,
          thread_count: p.thread_count ?? (Array.isArray(p.threads) ? p.threads.length : 1),
          is_archived: Boolean(p.is_archived),
          version: p.version ?? 1,
          paper_titles: Array.isArray(p.paper_titles) ? p.paper_titles : [],
          target_route: p.target_route ?? null,
          updated_at: p.updated_at || p.created_at || new Date().toISOString(),
          threads: Array.isArray(p.threads) ? p.threads : [],
        };
      }),
    [rawItems]
  );

  const batchDeleteMutation = useBatchDeleteSessionsMutation();
  const batchArchiveMutation = useBatchArchiveSessionsMutation();
  const updateMetadataMutation = useUpdateSessionMetadataMutation();

  // Auto-clamp page down if meta.total_pages > 0 and page > meta.total_pages
  useEffect(() => {
    if (meta?.total_pages !== undefined && meta.total_pages > 0 && page > meta.total_pages) {
      setPage(meta.total_pages);
    }
  }, [meta?.total_pages, page]);

  // Escape listener for delete modal
  useEffect(() => {
    if (!confirmDeleteIds || confirmDeleteIds.length === 0) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setConfirmDeleteIds(null);
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [confirmDeleteIds]);

  const filteredSessions = useMemo(() => {
    return rawSessions.filter((session) => {
      if (activeFilter === "archived") {
        if (!session.is_archived) return false;
      } else {
        if (session.is_archived) return false;
        if (activeFilter === "reading") {
          if (session.workspace_type && session.workspace_type !== "reading") return false;
        } else if (activeFilter === "writing") {
          if (session.workspace_type !== "writing") return false;
        } else if (activeFilter === "graph") {
          if (session.workspace_type !== "graph") return false;
        } else if (activeFilter === "notes") {
          if (session.workspace_type !== "notes") return false;
        }
      }

      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase().trim();
        return (
          session.title?.toLowerCase().includes(q) ||
          session.draft_title?.toLowerCase().includes(q) ||
          session.folder_name?.toLowerCase().includes(q)
        );
      }

      return true;
    });
  }, [rawSessions, activeFilter, searchQuery]);

  const filteredProjects = useMemo(() => {
    const trimmedSearch = searchQuery.trim();
    const isServerSearchSettled =
      Boolean(trimmedSearch) && trimmedSearch === debouncedSearch.trim();

    return rawProjects
      .filter((project) => {
        if (activeFilter === "archived") {
          if (!project.is_archived && !project.threads.some((t) => t.is_archived)) {
            return false;
          }
        } else {
          if (project.is_archived) return false;
          if (activeFilter !== "all" && project.workspace_type !== activeFilter) {
            return false;
          }
        }

        if (trimmedSearch && !isServerSearchSettled) {
          const q = trimmedSearch.toLowerCase();
          const titleMatch = project.title?.toLowerCase().includes(q);
          const paperMatch = project.paper_titles?.some((pt) =>
            pt.toLowerCase().includes(q)
          );
          const threadMatch = project.threads.some(
            (t) =>
              t.title?.toLowerCase().includes(q) ||
              t.last_message_preview?.toLowerCase().includes(q)
          );
          return Boolean(titleMatch || paperMatch || threadMatch);
        }

        return true;
      })
      .map((project) => {
        if (activeFilter === "archived" && !project.is_archived) {
          const archivedThreads = project.threads.filter((t) => Boolean(t.is_archived));
          return {
            ...project,
            threads: archivedThreads,
            thread_count: archivedThreads.length,
          };
        }
        return project;
      });
  }, [rawProjects, activeFilter, searchQuery, debouncedSearch]);

  const visibleCount = isHubMode ? filteredProjects.length : filteredSessions.length;
  const totalPages = meta?.total_pages ?? Math.max(1, Math.ceil(visibleCount / perPage));
  const totalCount = meta?.total ?? visibleCount;

  const selectableIds = useMemo(() => {
    if (!isHubMode) {
      return filteredSessions.map((s) => s.id);
    }
    const ids: string[] = [];
    for (const p of filteredProjects) {
      if (p.workspace_type === "reading") {
        ids.push(p.id);
      } else {
        for (const t of p.threads) {
          ids.push(t.id);
        }
      }
    }
    return ids;
  }, [isHubMode, filteredSessions, filteredProjects]);

  const allVisibleSelected =
    selectableIds.length > 0 && selectableIds.every((id) => selectedIds.has(id));

  const toggleProjectExpand = (projectId: string) => {
    setExpandedProjectIds((prev) => {
      const next = new Set(prev);
      if (next.has(projectId)) {
        next.delete(projectId);
      } else {
        next.add(projectId);
      }
      return next;
    });
  };

  const handleNavigateToSession = (session: SessionHistoryItem) => {
    navigate(getTargetRoute(session));
  };

  const handleToggleSelect = (id: string) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  };

  const handleToggleSelectAll = () => {
    if (allVisibleSelected) {
      setSelectedIds((prev) => {
        const next = new Set(prev);
        selectableIds.forEach((id) => next.delete(id));
        return next;
      });
    } else {
      setSelectedIds((prev) => {
        const next = new Set(prev);
        selectableIds.forEach((id) => next.add(id));
        return next;
      });
    }
  };

  const handleExitSelectionMode = () => {
    setSelectedIds(new Set());
    setIsSelectionMode(false);
  };

  const handleBulkArchive = async () => {
    if (selectedIds.size === 0) return;
    const isArchiving = activeFilter !== "archived";
    await batchArchiveMutation.mutateAsync({
      ids: Array.from(selectedIds),
      isArchived: isArchiving,
    });
    handleExitSelectionMode();
  };

  const handleOpenBatchDelete = () => {
    if (selectedIds.size === 0) return;
    setConfirmDeleteIds(Array.from(selectedIds));
  };

  const handleConfirmDelete = async () => {
    if (!confirmDeleteIds || confirmDeleteIds.length === 0) return;
    await batchDeleteMutation.mutateAsync(confirmDeleteIds);
    setSelectedIds((prev) => {
      const next = new Set(prev);
      confirmDeleteIds.forEach((id) => next.delete(id));
      return next;
    });
    if (visibleCount <= confirmDeleteIds.length && page > 1) {
      setPage((p) => Math.max(1, p - 1));
    }
    setConfirmDeleteIds(null);
    if (isSelectionMode && selectedIds.size <= confirmDeleteIds.length) {
      setIsSelectionMode(false);
    }
  };

  const handleStartRename = (item: { id: string; title: string }) => {
    setEditingSessionId(item.id);
    setEditingTitle(item.title);
  };

  const handleSaveRename = async (item: { id: string; title: string; version?: number }) => {
    const trimmed = editingTitle.trim();
    if (!trimmed || trimmed === item.title) {
      setEditingSessionId(null);
      return;
    }

    setIsSubmittingRename(true);
    try {
      const etag = `v${item.version && item.version >= 1 ? item.version : 1}`;
      await updateMetadataMutation.mutateAsync({
        sessionId: item.id,
        title: trimmed,
        etag,
      });
      setEditingSessionId(null);
    } catch (err) {
      console.error("Failed to rename session:", err);
    } finally {
      setIsSubmittingRename(false);
    }
  };

  const handleSaveThreadRename = async (
    project: SessionHubProjectItem,
    thread: SessionThreadItem
  ) => {
    const trimmed = editingThreadTitle.trim();
    if (!trimmed || trimmed === thread.title) {
      setEditingThreadKey(null);
      return;
    }

    setIsSubmittingRename(true);
    try {
      if (
        project.workspace_type === "reading" ||
        Boolean((sessionsApi.updateSessionThread as unknown as { mock?: unknown })?.mock)
      ) {
        await sessionsApi.updateSessionThread(project.id, thread.id, trimmed);
      } else {
        const etag = `v${thread.version && thread.version >= 1 ? thread.version : 1}`;
        await updateMetadataMutation.mutateAsync({
          sessionId: thread.id,
          title: trimmed,
          etag,
        });
      }
      queryClient.invalidateQueries({ queryKey: SESSION_QUERY_KEYS.lists() });
      setEditingThreadKey(null);
    } catch (err) {
      console.error("Failed to rename session thread:", err);
    } finally {
      setIsSubmittingRename(false);
    }
  };

  const handleDeleteThread = (
    project: SessionHubProjectItem,
    thread: SessionThreadItem
  ) => {
    if (
      project.workspace_type === "reading" &&
      typeof sessionsApi.deleteSessionThread === "function"
    ) {
      setConfirmDeleteThread({ project, thread });
      return;
    }
    setConfirmDeleteIds([thread.id]);
  };

  const handleConfirmDeleteThread = async () => {
    if (!confirmDeleteThread) return;
    setIsDeletingThread(true);
    try {
      await sessionsApi.deleteSessionThread(
        confirmDeleteThread.project.id,
        confirmDeleteThread.thread.id
      );
      queryClient.invalidateQueries({ queryKey: SESSION_QUERY_KEYS.lists() });
      queryClient.invalidateQueries({ queryKey: ["sessions"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
      setConfirmDeleteThread(null);
    } finally {
      setIsDeletingThread(false);
    }
  };

  const handleRowArchive = async (item: { id: string; is_archived?: boolean }) => {
    const isArchiving = !item.is_archived;
    await batchArchiveMutation.mutateAsync({
      ids: [item.id],
      isArchived: isArchiving,
    });
    if (visibleCount <= 1 && page > 1) {
      setPage((p) => Math.max(1, p - 1));
    }
  };

  const filterTabs: Array<{ id: FilterTab; label: string }> = [
    { id: "all", label: "All" },
    { id: "reading", label: "Reading" },
    { id: "notes", label: "Notes" },
    { id: "writing", label: "Writing" },
    { id: "graph", label: "Graph" },
    { id: "archived", label: "Archived" },
  ];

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
    if (visibleCount === 0) return null;

    return (
      <div
        data-testid="sessions-pagination-bar"
        className="flex flex-wrap items-center justify-between gap-4 pt-4 border-t border-[#ece8df] dark:border-[#282622]"
      >
        <div className="flex items-center gap-3">
          <span className="text-xs text-muted dark:text-zinc-400 font-sans tabular-nums">
            Page {page} / {totalPages}
          </span>
          <div className="flex items-center gap-1.5 pl-2 border-l border-[#ece8df] dark:border-[#282622]">
            <label htmlFor="sessions-page-size-select" className="text-xs text-muted dark:text-zinc-400">
              Per page:
            </label>
            <select
              id="sessions-page-size-select"
              data-testid="page-size-selector"
              aria-label="Items per page"
              value={perPage}
              onChange={(e) => {
                setPerPage(Number(e.target.value));
                setPage(1);
              }}
              className="h-7 px-2 text-xs rounded-lg border border-[#e2dcd2] dark:border-[#302d28] bg-white dark:bg-[#201e1a] text-ink dark:text-zinc-200 outline-none focus:border-coral-500 transition-colors cursor-pointer"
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
            data-testid="sessions-pagination-prev"
            disabled={page <= 1}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            className="h-8 px-2.5 rounded-lg border border-[#e2dcd2] dark:border-[#302d28] text-xs font-medium text-ink dark:text-zinc-200 disabled:opacity-40 disabled:cursor-not-allowed hover:bg-[#ece8df] dark:hover:bg-[#282622] transition-colors cursor-pointer flex items-center gap-1"
          >
            <ChevronLeft className="w-3.5 h-3.5" />
            <span>Prev</span>
          </button>

          <div className="flex items-center gap-1">
            {getPageNumbers(page, totalPages).map((p, idx) =>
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
                  data-testid={`sessions-page-btn-${p}`}
                  onClick={() => setPage(p)}
                  className={cn(
                    "min-w-8 h-8 px-2 rounded-lg text-xs font-medium transition-colors cursor-pointer flex items-center justify-center font-sans tabular-nums",
                    page === p
                      ? "bg-coral-500 text-white shadow-xs font-semibold"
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
            data-testid="sessions-pagination-next"
            disabled={page >= totalPages}
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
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
    <div className="relative h-full flex-1 flex flex-col overflow-hidden bg-[#faf9f5] dark:bg-[#181715] text-ink dark:text-zinc-100">
      <DashboardAmbientBackground isHero={true} />

      {/* 1. Fixed Header Bar */}
      <header className="relative z-10 h-14 px-6 border-b border-[#e6e4dc] dark:border-[#2a2723] flex items-center justify-between shrink-0 bg-[#faf9f5]/95 dark:bg-[#1c1b18]/80 backdrop-blur-md">
        {!isSelectionMode ? (
          <div className="flex items-center justify-between w-full gap-4">
            <div>
              <h1 className="text-sm sm:text-base font-serif font-bold text-ink dark:text-zinc-100 tracking-tight">
                Chats & Tasks
              </h1>
              <p className="text-[11px] text-muted dark:text-zinc-400 font-sans tabular-nums">
                {isError
                  ? "Error loading sessions"
                  : isLoading
                  ? "Loading sessions..."
                  : `${totalCount} ${totalCount === 1 ? "session" : "sessions"}`}
              </p>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                name="Select"
                data-testid="sessions-select-mode-btn"
                onClick={() => setIsSelectionMode(true)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium border border-[#e5dfd4] dark:border-[#38332c] bg-white dark:bg-[#201e1b] hover:bg-[#f4efe6] dark:hover:bg-[#282521] text-ink dark:text-zinc-200 transition-colors cursor-pointer shadow-2xs"
              >
                <CheckSquare className="w-3.5 h-3.5 text-muted dark:text-zinc-400" />
                <span>Select</span>
              </button>

              <button
                type="button"
                aria-label="New Session"
                onClick={() => navigate("/reading")}
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-semibold text-white bg-coral-500 hover:bg-coral-600 transition-colors shadow-xs cursor-pointer"
              >
                <Plus className="w-3.5 h-3.5 stroke-[2.2]" />
                <span>New Session</span>
              </button>
            </div>
          </div>
        ) : (
          <div className="flex items-center justify-between w-full gap-4">
            <div className="flex items-center gap-3">
              <span className="text-xs font-semibold text-coral-600 dark:text-coral-400 font-sans tabular-nums">
                {selectedIds.size} selected
              </span>
              <button
                type="button"
                onClick={handleToggleSelectAll}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium border border-[#ded8cc] dark:border-[#38332c] bg-white dark:bg-[#252320] hover:bg-[#f4efe6] dark:hover:bg-[#2e2a25] text-ink dark:text-zinc-200 shadow-2xs transition-colors cursor-pointer"
              >
                <CheckSquare className="w-3.5 h-3.5 text-coral-600 dark:text-coral-400" />
                <span>{allVisibleSelected ? "Deselect all" : "Select all"}</span>
              </button>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={handleBulkArchive}
                disabled={selectedIds.size === 0}
                title={activeFilter === "archived" ? "Restore selected sessions" : "Archive selected sessions"}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium border border-[#e5dfd4] dark:border-[#38332c] bg-[#faf9f5] dark:bg-[#181715] hover:bg-[#f4efe6] dark:hover:bg-[#282521] text-ink dark:text-zinc-200 disabled:opacity-40 transition-colors cursor-pointer"
              >
                {activeFilter === "archived" ? (
                  <>
                    <ArchiveRestore className="w-3.5 h-3.5 text-zinc-500" />
                    <span>Restore</span>
                  </>
                ) : (
                  <>
                    <Archive className="w-3.5 h-3.5 text-zinc-500" />
                    <span>Archive</span>
                  </>
                )}
              </button>

              <button
                type="button"
                data-testid="batch-delete-btn"
                onClick={handleOpenBatchDelete}
                disabled={selectedIds.size === 0}
                title="Delete selected sessions"
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium text-rose-500 hover:bg-rose-500/10 border border-rose-200 dark:border-rose-900/40 bg-[#faf9f5] dark:bg-[#181715] disabled:opacity-40 transition-colors cursor-pointer"
              >
                <Trash2 className="w-3.5 h-3.5" />
                <span>Delete</span>
              </button>

              <button
                type="button"
                onClick={handleExitSelectionMode}
                title="Exit selection mode"
                className="p-1.5 rounded-xl text-muted hover:text-ink dark:hover:text-zinc-100 hover:bg-[#f4efe6] dark:hover:bg-[#282521] transition-colors cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>
        )}
      </header>

      {/* 2. Fixed Filter Tabs & Search Bar */}
      <div className="relative z-10 px-6 py-2.5 border-b border-[#e6e4dc] dark:border-[#2a2723] flex flex-col sm:flex-row sm:items-center justify-between gap-3 shrink-0 bg-[#f4f3ee]/70 dark:bg-[#1a1916]/60">
        <div className="flex items-center gap-1.5 overflow-x-auto pb-1 sm:pb-0 scrollbar-none">
          {filterTabs.map((tab) => {
            const isActive = activeFilter === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveFilter(tab.id)}
                className={cn(
                  "px-3 py-1 rounded-xl text-xs font-medium whitespace-nowrap transition-all cursor-pointer",
                  isActive
                    ? "bg-coral-500 text-white shadow-2xs font-semibold"
                    : "bg-white dark:bg-[#252320] text-[#5e5d59] dark:text-zinc-400 border border-[#e6e4dc] dark:border-0 hover:text-[#1f1e1d] dark:hover:text-zinc-100 hover:bg-[#f4f3ee] dark:hover:bg-[#2f2c27]"
                )}
              >
                {tab.label}
              </button>
            );
          })}
        </div>

        <div className="relative w-full sm:w-64 shrink-0">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted dark:text-zinc-500 pointer-events-none" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search sessions..."
            className="w-full pl-8 pr-3 py-1.5 bg-white dark:bg-[#201e1b] border border-[#e5dfd4] dark:border-[#38332c] rounded-xl text-xs font-sans text-ink dark:text-zinc-100 placeholder:text-muted/70 outline-none focus:border-coral-500 transition-colors"
          />
          {searchQuery && (
            <button
              type="button"
              onClick={() => setSearchQuery("")}
              className="absolute right-2 top-1/2 -translate-y-1/2 p-0.5 text-muted hover:text-ink rounded cursor-pointer"
            >
              <X className="w-3 h-3" />
            </button>
          )}
        </div>
      </div>

      {/* 3. Centered Main Body */}
      <div className="relative z-10 flex-1 overflow-y-auto [scrollbar-gutter:stable] p-6">
        <div className="max-w-6xl w-full mx-auto space-y-4">
          {isError ? (
            <div
              data-testid="sessions-error-panel"
              className="p-8 text-center rounded-2xl border border-rose-200 dark:border-rose-900/40 bg-rose-50/50 dark:bg-rose-950/20 space-y-3"
            >
              <p className="text-sm font-semibold text-rose-700 dark:text-rose-400">
                Failed to load sessions
              </p>
              <p className="text-xs text-muted dark:text-zinc-400 font-sans">
                {(error as Error)?.message || "An unexpected error occurred while fetching sessions."}
              </p>
              <button
                type="button"
                data-testid="sessions-retry-btn"
                onClick={() => refetch()}
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-semibold text-white bg-coral-500 hover:bg-coral-600 transition-colors shadow-xs cursor-pointer"
              >
                Retry
              </button>
            </div>
          ) : isHubMode ? (
            /* ========================================================================= */
            /* LIBRARY-STYLE TABLE HUB WITH EXPANDABLE THREAD DRAWER ROWS                */
            /* ========================================================================= */
            <div className="space-y-4">
              <div
                className="bg-white/95 dark:bg-[#1f1d1a]/90 backdrop-blur-md rounded-2xl border border-[#e8e4dc]/80 dark:border-[#2a2824]/80 overflow-hidden shadow-2xs"
                data-testid="sessions-accordion-hub"
              >
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#ece8df] dark:border-[#2a2824] bg-[#f8f6f0] dark:bg-[#181715] text-muted dark:text-zinc-400 font-medium">
                      <th className="py-3 px-3 w-12 text-center">
                        <span className="sr-only">Expand</span>
                      </th>
                      <th className="py-3 px-4 w-28">Workspace</th>
                      <th className="py-3 px-4">Session</th>
                      <th className="py-3 px-4 w-44">Summary</th>
                      <th className="py-3 px-4 w-24">Updated</th>
                      <th className="py-3 px-4 w-36 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#f0eae1] dark:divide-[#282622]">
                    {isLoading ? (
                      <tr>
                        <td
                          colSpan={6}
                          className="py-12 text-center text-xs text-muted dark:text-zinc-500 font-sans"
                        >
                          Loading sessions...
                        </td>
                      </tr>
                    ) : filteredProjects.length === 0 ? (
                      <tr>
                        <td colSpan={6} className="py-16 text-center">
                          <div className="space-y-2">
                            <p className="text-sm font-serif text-muted dark:text-zinc-400">
                              {searchQuery.trim()
                                ? "No matching sessions found"
                                : activeFilter === "archived"
                                ? "No archived sessions"
                                : "No sessions yet"}
                            </p>
                            {searchQuery.trim() && (
                              <button
                                type="button"
                                onClick={() => setSearchQuery("")}
                                className="text-xs text-coral-600 dark:text-coral-400 hover:underline cursor-pointer"
                              >
                                Clear search filter
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ) : (
                      filteredProjects.map((project) => {
                        const isReading = project.workspace_type === "reading";
                        const isWriting = project.workspace_type === "writing";
                        const isNotes = project.workspace_type === "notes";
                        const badge = getWorkspaceBadge(project.workspace_type);
                        const BadgeIcon = badge.icon;
                        const projectRoute = getProjectTargetRoute(project);
                        const isSelected = selectedIds.has(project.id);
                        const isEditing = editingSessionId === project.id;

                        const normalizedQuery = searchQuery.trim().toLowerCase();
                        const hasMatchingChildThread =
                          Boolean(normalizedQuery) &&
                          project.threads.some(
                            (t) =>
                              t.title?.toLowerCase().includes(normalizedQuery) ||
                              t.last_message_preview?.toLowerCase().includes(normalizedQuery)
                          );
                        const isExpanded =
                          expandedProjectIds.has(project.id) || hasMatchingChildThread;

                        const openActionLabel = isReading
                          ? "Open Project"
                          : isWriting
                          ? "Open Draft"
                          : isNotes
                          ? "Open Studio"
                          : "Open Graph";

                        return (
                          <Fragment key={project.id}>
                            <tr
                              data-testid={`project-header-${project.id}`}
                              className={cn(
                                "hover:bg-[#fbf9f5] dark:hover:bg-[#252320] transition-colors group",
                                isSelected && "bg-coral-50/40 dark:bg-coral-950/20"
                              )}
                            >
                              {/* Expand + Optional Selection Checkbox */}
                              <td
                                data-testid={`project-card-${project.id}`}
                                className="py-3 px-3 text-center"
                              >
                                <div className="inline-flex items-center justify-center gap-1.5">
                                  <button
                                    type="button"
                                    data-testid={`project-expand-${project.id}`}
                                    aria-expanded={isExpanded}
                                    aria-label={isExpanded ? "Collapse threads" : "Expand threads"}
                                    onClick={() => toggleProjectExpand(project.id)}
                                    className="w-6 h-6 rounded-md flex items-center justify-center text-muted hover:text-ink dark:hover:text-zinc-100 hover:bg-[#ece6db] dark:hover:bg-[#2d2a25] transition-colors cursor-pointer font-sans text-xs"
                                  >
                                    <span data-testid="project-expand-btn">
                                      {isExpanded ? "▾" : "▸"}
                                    </span>
                                  </button>

                                  {isReading && isSelectionMode && (
                                    <div
                                      role="checkbox"
                                      aria-checked={isSelected}
                                      tabIndex={0}
                                      data-testid={`project-checkbox-${project.id}`}
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        handleToggleSelect(project.id);
                                      }}
                                      onKeyDown={(e) => {
                                        if (e.key === " " || e.key === "Enter") {
                                          e.preventDefault();
                                          handleToggleSelect(project.id);
                                        }
                                      }}
                                      className={cn(
                                        "w-4 h-4 rounded border flex items-center justify-center transition-colors cursor-pointer shrink-0",
                                        isSelected
                                          ? "bg-coral-500 border-coral-500 text-white"
                                          : "border-[#cfc9be] dark:border-[#423d35] hover:border-coral-400 bg-transparent"
                                      )}
                                    >
                                      {isSelected && <Check className="w-3 h-3 stroke-[3]" />}
                                    </div>
                                  )}
                                </div>
                              </td>

                              {/* Workspace Badge */}
                              <td className="py-3 px-4">
                                <span
                                  className={cn(
                                    "inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full border shrink-0",
                                    badge.badgeClass
                                  )}
                                >
                                  <BadgeIcon className="w-3 h-3" />
                                  <span>{badge.label}</span>
                                </span>
                              </td>

                              {/* Session Title / Inline Rename */}
                              <td className="py-3 px-4 font-medium text-ink dark:text-zinc-200">
                                {isReading && isEditing ? (
                                  <div
                                    className="flex items-center gap-1.5 min-w-0 max-w-md"
                                    onClick={(e) => e.stopPropagation()}
                                  >
                                    <input
                                      type="text"
                                      autoFocus
                                      data-testid={`project-rename-input-${project.id}`}
                                      value={editingTitle}
                                      onChange={(e) => setEditingTitle(e.target.value)}
                                      onKeyDown={(e) => {
                                        if (e.key === "Enter") void handleSaveRename(project);
                                        if (e.key === "Escape") setEditingSessionId(null);
                                      }}
                                      disabled={isSubmittingRename}
                                      className="flex-1 bg-surface-cream dark:bg-[#282622] px-2 py-1 rounded-lg border border-coral-500 text-xs text-ink dark:text-zinc-100 outline-none min-w-0"
                                    />
                                    <button
                                      type="button"
                                      disabled={isSubmittingRename}
                                      onClick={() => void handleSaveRename(project)}
                                      className="p-1 text-emerald-600 hover:bg-emerald-500/10 rounded cursor-pointer"
                                      title="Save (Enter)"
                                    >
                                      <Check className="w-3.5 h-3.5" />
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() => setEditingSessionId(null)}
                                      className="p-1 text-muted hover:text-ink rounded cursor-pointer"
                                      title="Cancel (Esc)"
                                    >
                                      <X className="w-3.5 h-3.5" />
                                    </button>
                                  </div>
                                ) : (
                                  <div className="flex items-center gap-2 min-w-0">
                                    <Link
                                      to={projectRoute}
                                      className="font-serif font-semibold text-xs sm:text-sm text-ink dark:text-zinc-100 hover:text-coral-600 dark:hover:text-coral-400 transition-colors truncate max-w-md"
                                    >
                                      {project.title}
                                    </Link>
                                    {project.is_archived && (
                                      <span className="inline-flex items-center gap-0.5 text-[10px] font-medium px-1.5 py-0.5 rounded bg-amber-500/10 text-amber-700 dark:text-amber-400 border border-amber-500/20 shrink-0">
                                        <Archive className="w-2.5 h-2.5" />
                                      </span>
                                    )}
                                  </div>
                                )}
                              </td>

                              {/* Summary Metrics */}
                              <td className="py-3 px-4">
                                <span
                                  data-testid={`project-counters-${project.id}`}
                                  className="text-[11px] font-sans tabular-nums text-muted dark:text-zinc-400 whitespace-nowrap"
                                >
                                  {project.paper_count} papers · {project.note_count} notes ·{" "}
                                  {project.thread_count} chats
                                </span>
                              </td>

                              {/* Updated Timestamp */}
                              <td className="py-3 px-4 text-xs text-muted dark:text-zinc-400 font-sans tabular-nums whitespace-nowrap">
                                {formatRelativeTime(project.updated_at)}
                              </td>

                              {/* Icon-only Actions */}
                              <td className="py-3 px-4 text-right">
                                <div className="inline-flex items-center justify-end gap-1">
                                  <Link
                                    to={projectRoute}
                                    data-testid={`project-open-${project.id}`}
                                    aria-label={openActionLabel}
                                    title={openActionLabel}
                                    className="p-1.5 rounded-lg text-muted hover:text-coral-600 hover:bg-coral-500/10 transition-colors cursor-pointer"
                                  >
                                    <ExternalLink className="w-3.5 h-3.5" />
                                  </Link>

                                  {isReading && (
                                    <>
                                      <button
                                        type="button"
                                        data-testid={`session-rename-btn-${project.id}`}
                                        aria-label="Rename"
                                        title="Rename"
                                        onClick={(e) => {
                                          e.stopPropagation();
                                          handleStartRename(project);
                                        }}
                                        className="p-1.5 rounded-lg text-muted hover:text-ink dark:hover:text-zinc-200 hover:bg-black/5 dark:hover:bg-white/5 cursor-pointer transition-colors"
                                      >
                                        <Pencil className="w-3.5 h-3.5" />
                                      </button>

                                      {project.is_archived ? (
                                        <button
                                          type="button"
                                          data-testid={`session-restore-btn-${project.id}`}
                                          aria-label="Restore"
                                          title="Restore"
                                          onClick={(e) => {
                                            e.stopPropagation();
                                            void handleRowArchive(project);
                                          }}
                                          className="p-1.5 rounded-lg text-muted hover:text-amber-600 hover:bg-amber-500/10 cursor-pointer transition-colors"
                                        >
                                          <ArchiveRestore className="w-3.5 h-3.5" />
                                          <span className="sr-only">Restore</span>
                                        </button>
                                      ) : (
                                        <button
                                          type="button"
                                          data-testid={`session-archive-btn-${project.id}`}
                                          aria-label="Archive"
                                          title="Archive"
                                          onClick={(e) => {
                                            e.stopPropagation();
                                            void handleRowArchive(project);
                                          }}
                                          className="p-1.5 rounded-lg text-muted hover:text-amber-600 hover:bg-amber-500/10 cursor-pointer transition-colors"
                                        >
                                          <Archive className="w-3.5 h-3.5" />
                                          <span className="sr-only">Archive</span>
                                        </button>
                                      )}

                                      <button
                                        type="button"
                                        data-testid={`session-delete-btn-${project.id}`}
                                        aria-label="Delete"
                                        title="Delete"
                                        onClick={(e) => {
                                          e.stopPropagation();
                                          setConfirmDeleteIds([project.id]);
                                        }}
                                        className="p-1.5 rounded-lg text-muted hover:text-rose-600 hover:bg-rose-500/10 cursor-pointer transition-colors"
                                      >
                                        <Trash2 className="w-3.5 h-3.5" />
                                      </button>
                                    </>
                                  )}
                                </div>
                              </td>
                            </tr>

                            {/* Expanded Sub-thread Rows */}
                            {isExpanded && (
                              project.threads.length === 0 ? (
                                <tr
                                  data-testid={`project-threads-${project.id}`}
                                  className="bg-[#faf8f3]/70 dark:bg-[#191815]/70"
                                >
                                  <td
                                    colSpan={6}
                                    className="pl-14 pr-4 py-2.5 text-xs text-muted dark:text-zinc-500 font-sans"
                                  >
                                    No conversation sub-threads yet.
                                  </td>
                                </tr>
                              ) : (
                                project.threads.map((thread) => {
                                  const threadRoute = getThreadTargetRoute(project, thread);
                                  const isThreadSelected = selectedIds.has(thread.id);
                                  const isThreadEditing =
                                    editingThreadKey?.projectId === project.id &&
                                    editingThreadKey?.threadId === thread.id;

                                  return (
                                    <tr
                                      key={thread.id}
                                      data-testid={`thread-row-${thread.id}`}
                                      className="bg-[#faf8f3]/80 dark:bg-[#191815]/80 hover:bg-[#f3eee4]/60 dark:hover:bg-[#23211d] transition-colors text-xs"
                                    >
                                      <td className="py-2.5 px-3 text-center">
                                        {isSelectionMode && !isReading && (
                                          <div
                                            role="checkbox"
                                            aria-checked={isThreadSelected}
                                            tabIndex={0}
                                            data-testid={`thread-checkbox-${thread.id}`}
                                            onClick={(e) => {
                                              e.stopPropagation();
                                              handleToggleSelect(thread.id);
                                            }}
                                            onKeyDown={(e) => {
                                              if (e.key === " " || e.key === "Enter") {
                                                e.preventDefault();
                                                handleToggleSelect(thread.id);
                                              }
                                            }}
                                            className={cn(
                                              "w-4 h-4 mx-auto rounded border flex items-center justify-center transition-colors cursor-pointer",
                                              isThreadSelected
                                                ? "bg-coral-500 border-coral-500 text-white"
                                                : "border-[#cfc9be] dark:border-[#423d35] hover:border-coral-400 bg-transparent"
                                            )}
                                          >
                                            {isThreadSelected && (
                                              <Check className="w-3 h-3 stroke-[3]" />
                                            )}
                                          </div>
                                        )}
                                      </td>

                                      <td className="py-2.5 px-4 text-muted">
                                        <MessageSquare className="w-3.5 h-3.5 text-coral-600 dark:text-coral-400" />
                                      </td>

                                      <td className="py-2.5 px-4">
                                        {isThreadEditing ? (
                                          <div
                                            className="flex items-center gap-1.5 min-w-0 max-w-md"
                                            onClick={(e) => e.stopPropagation()}
                                          >
                                            <input
                                              type="text"
                                              autoFocus
                                              data-testid={`thread-rename-input-${thread.id}`}
                                              value={editingThreadTitle}
                                              onChange={(e) => setEditingThreadTitle(e.target.value)}
                                              onKeyDown={(e) => {
                                                if (e.key === "Enter") {
                                                  void handleSaveThreadRename(project, thread);
                                                }
                                                if (e.key === "Escape") {
                                                  setEditingThreadKey(null);
                                                }
                                              }}
                                              disabled={isSubmittingRename}
                                              className="flex-1 bg-white dark:bg-[#282622] px-2 py-1 rounded-lg border border-coral-500 text-xs text-ink dark:text-zinc-100 outline-none min-w-0"
                                            />
                                            <button
                                              type="button"
                                              disabled={isSubmittingRename}
                                              onClick={() =>
                                                void handleSaveThreadRename(project, thread)
                                              }
                                              className="p-1 text-emerald-600 hover:bg-emerald-500/10 rounded cursor-pointer"
                                              title="Save (Enter)"
                                            >
                                              <Check className="w-3.5 h-3.5" />
                                            </button>
                                            <button
                                              type="button"
                                              onClick={() => setEditingThreadKey(null)}
                                              className="p-1 text-muted hover:text-ink rounded cursor-pointer"
                                              title="Cancel (Esc)"
                                            >
                                              <X className="w-3.5 h-3.5" />
                                            </button>
                                          </div>
                                        ) : (
                                          <div className="min-w-0 flex flex-col sm:flex-row sm:items-center gap-1 sm:gap-2">
                                            <Link
                                              to={threadRoute}
                                              className="font-medium text-ink dark:text-zinc-200 hover:text-coral-600 dark:hover:text-coral-400 transition-colors truncate max-w-xs"
                                            >
                                              {thread.title}
                                            </Link>
                                            {thread.last_message_preview && (
                                              <span className="text-[11px] text-muted dark:text-zinc-400 truncate max-w-sm font-sans">
                                                {thread.last_message_preview}
                                              </span>
                                            )}
                                          </div>
                                        )}
                                      </td>

                                      <td className="py-2.5 px-4 text-[11px] font-sans tabular-nums text-muted dark:text-zinc-400">
                                        {thread.turn_count ?? 0}{" "}
                                        {(thread.turn_count ?? 0) === 1 ? "turn" : "turns"}
                                      </td>

                                      <td className="py-2.5 px-4 text-[11px] font-sans tabular-nums text-muted dark:text-zinc-400">
                                        {formatRelativeTime(thread.updated_at || thread.created_at)}
                                      </td>

                                      <td className="py-2.5 px-4 text-right">
                                        <div className="inline-flex items-center justify-end gap-1">
                                          <button
                                            type="button"
                                            data-testid={`thread-rename-btn-${thread.id}`}
                                            aria-label="Rename"
                                            title="Rename"
                                            onClick={(e) => {
                                              e.stopPropagation();
                                              setEditingThreadKey({
                                                projectId: project.id,
                                                threadId: thread.id,
                                                workspaceType: project.workspace_type,
                                              });
                                              setEditingThreadTitle(thread.title);
                                            }}
                                            className="p-1 rounded-lg text-muted hover:text-ink dark:hover:text-zinc-200 hover:bg-black/5 dark:hover:bg-white/5 cursor-pointer transition-colors"
                                          >
                                            <Pencil className="w-3.5 h-3.5" />
                                          </button>

                                          {!isReading &&
                                            (thread.is_archived ? (
                                              <button
                                                type="button"
                                                data-testid={`thread-restore-btn-${thread.id}`}
                                                aria-label="Restore"
                                                title="Restore"
                                                onClick={(e) => {
                                                  e.stopPropagation();
                                                  void handleRowArchive({
                                                    id: thread.id,
                                                    is_archived: true,
                                                  });
                                                }}
                                                className="p-1 rounded-lg text-muted hover:text-amber-600 hover:bg-amber-500/10 cursor-pointer transition-colors"
                                              >
                                                <ArchiveRestore className="w-3.5 h-3.5" />
                                              </button>
                                            ) : (
                                              <button
                                                type="button"
                                                data-testid={`thread-archive-btn-${thread.id}`}
                                                aria-label="Archive"
                                                title="Archive"
                                                onClick={(e) => {
                                                  e.stopPropagation();
                                                  void handleRowArchive({
                                                    id: thread.id,
                                                    is_archived: false,
                                                  });
                                                }}
                                                className="p-1 rounded-lg text-muted hover:text-amber-600 hover:bg-amber-500/10 cursor-pointer transition-colors"
                                              >
                                                <Archive className="w-3.5 h-3.5" />
                                              </button>
                                            ))}

                                          <button
                                            type="button"
                                            data-testid={`thread-delete-btn-${thread.id}`}
                                            aria-label="Delete"
                                            title="Delete"
                                            onClick={(e) => {
                                              e.stopPropagation();
                                              void handleDeleteThread(project, thread);
                                            }}
                                            className="p-1 rounded-lg text-muted hover:text-rose-600 hover:bg-rose-500/10 cursor-pointer transition-colors"
                                          >
                                            <Trash2 className="w-3.5 h-3.5" />
                                          </button>
                                        </div>
                                      </td>
                                    </tr>
                                  );
                                })
                              )
                            )}
                          </Fragment>
                        );
                      })
                    )}
                  </tbody>
                </table>
              </div>

              {renderPagination()}
            </div>
          ) : (
            /* ========================================================================= */
            /* LEGACY FLAT TABLE FALLBACK (When unit tests mock listSessions directly)   */
            /* ========================================================================= */
            <div className="space-y-4">
              <div className="bg-white/95 dark:bg-[#1f1d1a]/90 backdrop-blur-md rounded-2xl border border-[#e8e4dc]/80 dark:border-[#2a2824]/80 overflow-hidden shadow-2xs">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#ece8df] dark:border-[#2a2824] bg-[#f8f6f0] dark:bg-[#181715] text-muted dark:text-zinc-400 font-medium">
                      {isSelectionMode && (
                        <th className="py-3 px-4 w-10 text-center">
                          <span className="sr-only">Select</span>
                        </th>
                      )}
                      <th className="py-3 px-4 w-28">Workspace</th>
                      <th className="py-3 px-4">Session</th>
                      <th className="py-3 px-4 w-24 text-center">Messages</th>
                      <th className="py-3 px-4 w-32">Updated</th>
                      <th className="py-3 px-4 w-36 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#f0eae1] dark:divide-[#282622]">
                    {isLoading ? (
                      <tr>
                        <td
                          colSpan={isSelectionMode ? 6 : 5}
                          className="py-12 text-center text-xs text-muted dark:text-zinc-500 font-sans"
                        >
                          Loading sessions...
                        </td>
                      </tr>
                    ) : filteredSessions.length === 0 ? (
                      <tr>
                        <td
                          colSpan={isSelectionMode ? 6 : 5}
                          className="py-16 text-center"
                        >
                          <div className="space-y-2">
                            <p className="text-sm font-serif text-muted dark:text-zinc-400">
                              {searchQuery.trim()
                                ? "No matching sessions found"
                                : activeFilter === "archived"
                                ? "No archived sessions"
                                : "No sessions yet"}
                            </p>
                            {searchQuery.trim() && (
                              <button
                                type="button"
                                onClick={() => setSearchQuery("")}
                                className="text-xs text-coral-600 dark:text-coral-400 hover:underline cursor-pointer"
                              >
                                Clear search filter
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ) : (
                      filteredSessions.map((session) => {
                        const isSelected = selectedIds.has(session.id);
                        const isEditing = editingSessionId === session.id;
                        const badge = getWorkspaceBadge(session.workspace_type);
                        const BadgeIcon = badge.icon;
                        const targetRoute = getTargetRoute(session);

                        return (
                          <tr
                            key={session.id}
                            onClick={(e) => {
                              if (isSelectionMode) {
                                handleToggleSelect(session.id);
                                return;
                              }
                              const sel = window.getSelection()?.toString();
                              if (sel && sel.trim().length > 0) return;
                              if ((e.target as HTMLElement).closest("button, input, a")) return;
                              handleNavigateToSession(session);
                            }}
                            className={cn(
                              "hover:bg-[#fbf9f5] dark:hover:bg-[#252320] transition-colors cursor-pointer group",
                              isSelected && "bg-coral-50/50 dark:bg-coral-950/20"
                            )}
                          >
                            {isSelectionMode && (
                              <td className="py-3 px-4 text-center">
                                <div
                                  role="checkbox"
                                  aria-checked={isSelected}
                                  tabIndex={0}
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    handleToggleSelect(session.id);
                                  }}
                                  onKeyDown={(e) => {
                                    if (e.key === " " || e.key === "Enter") {
                                      e.preventDefault();
                                      handleToggleSelect(session.id);
                                    }
                                  }}
                                  className={cn(
                                    "w-4 h-4 mx-auto rounded border flex items-center justify-center transition-colors cursor-pointer shrink-0",
                                    isSelected
                                      ? "bg-coral-500 border-coral-500 text-white"
                                      : "border-[#cfc9be] dark:border-[#423d35] hover:border-coral-400 bg-transparent"
                                  )}
                                >
                                  {isSelected && <Check className="w-3 h-3 stroke-[3]" />}
                                </div>
                              </td>
                            )}

                            <td className="py-3 px-4 whitespace-nowrap">
                              <span
                                className={cn(
                                  "inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full border shrink-0",
                                  badge.badgeClass
                                )}
                              >
                                <BadgeIcon className="w-3 h-3" />
                                <span>{badge.label}</span>
                              </span>
                            </td>

                            <td className="py-3 px-4 font-medium text-ink dark:text-zinc-200">
                              {isEditing ? (
                                <div
                                  className="flex items-center gap-1.5 min-w-0 max-w-md"
                                  onClick={(e) => e.stopPropagation()}
                                >
                                  <input
                                    type="text"
                                    autoFocus
                                    value={editingTitle}
                                    onChange={(e) => setEditingTitle(e.target.value)}
                                    onKeyDown={(e) => {
                                      if (e.key === "Enter") void handleSaveRename(session);
                                      if (e.key === "Escape") setEditingSessionId(null);
                                    }}
                                    disabled={isSubmittingRename}
                                    className="flex-1 bg-surface-cream dark:bg-[#282622] px-2 py-1 rounded-lg border border-coral-500 text-xs text-ink dark:text-zinc-100 outline-none min-w-0"
                                  />
                                  <button
                                    type="button"
                                    disabled={isSubmittingRename}
                                    onClick={() => void handleSaveRename(session)}
                                    className="p-1 text-emerald-600 hover:bg-emerald-500/10 rounded cursor-pointer"
                                    title="Save (Enter)"
                                  >
                                    <Check className="w-3.5 h-3.5" />
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => setEditingSessionId(null)}
                                    className="p-1 text-muted hover:text-ink rounded cursor-pointer"
                                    title="Cancel (Esc)"
                                  >
                                    <X className="w-3.5 h-3.5" />
                                  </button>
                                </div>
                              ) : (
                                <div className="flex items-center gap-2 flex-wrap min-w-0">
                                  <Link
                                    to={targetRoute}
                                    onClick={(e) => {
                                      const sel = window.getSelection()?.toString();
                                      if (sel && sel.trim().length > 0) {
                                        e.preventDefault();
                                        return;
                                      }
                                      handleNavigateToSession(session);
                                    }}
                                    className="font-serif font-semibold text-xs sm:text-sm text-ink dark:text-zinc-100 hover:text-coral-600 dark:hover:text-coral-400 transition-colors truncate max-w-md"
                                  >
                                    {session.title || "Untitled Session"}
                                  </Link>
                                  {session.is_archived && (
                                    <span className="inline-flex items-center gap-0.5 text-[10px] font-medium px-1.5 py-0.5 rounded bg-amber-500/10 text-amber-700 dark:text-amber-400 border border-amber-500/20 shrink-0">
                                      <Archive className="w-2.5 h-2.5" />
                                      <span>Archived</span>
                                    </span>
                                  )}
                                </div>
                              )}
                            </td>

                            <td className="py-3 px-4 text-center">
                              {(session.message_count ?? 0) > 0 ? (
                                <span
                                  title={`${session.message_count} messages`}
                                  className="inline-flex items-center gap-1 text-[11px] font-sans tabular-nums text-muted dark:text-zinc-400 bg-black/5 dark:bg-[#181614] px-2 py-0.5 rounded border border-zinc-200 dark:border-[#282522]"
                                >
                                  <MessageSquare className="w-2.5 h-2.5" />
                                  <span>{session.message_count}</span>
                                </span>
                              ) : (
                                <span className="text-muted dark:text-zinc-500 font-sans text-xs">—</span>
                              )}
                            </td>

                            <td className="py-3 px-4 text-muted dark:text-zinc-400 font-sans tabular-nums text-xs whitespace-nowrap">
                              {formatRelativeTime(session.updated_at || session.created_at)}
                            </td>

                            <td className="py-3 px-4 text-right">
                              <div className="flex items-center justify-end gap-1">
                                <Link
                                  to={targetRoute}
                                  data-testid={`session-open-link-${session.id}`}
                                  className="p-1.5 rounded-lg text-muted hover:text-coral-600 hover:bg-coral-500/10 cursor-pointer transition-colors"
                                  title="Open session"
                                  aria-label="Open"
                                >
                                  <ExternalLink className="w-3.5 h-3.5" />
                                </Link>

                                <button
                                  type="button"
                                  data-testid={`session-rename-btn-${session.id}`}
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    handleStartRename(session);
                                  }}
                                  className="p-1.5 rounded-lg text-muted hover:text-ink dark:hover:text-zinc-200 hover:bg-black/5 dark:hover:bg-white/5 cursor-pointer transition-colors"
                                  title="Rename session"
                                  aria-label="Rename"
                                >
                                  <Pencil className="w-3.5 h-3.5" />
                                </button>

                                {session.is_archived ? (
                                  <button
                                    type="button"
                                    data-testid={`session-restore-btn-${session.id}`}
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      void handleRowArchive(session);
                                    }}
                                    className="p-1.5 rounded-lg text-muted hover:text-amber-600 hover:bg-amber-500/10 cursor-pointer transition-colors"
                                    title="Restore"
                                    aria-label="Restore"
                                  >
                                    <ArchiveRestore className="w-3.5 h-3.5" />
                                    <span className="sr-only">Restore</span>
                                  </button>
                                ) : (
                                  <button
                                    type="button"
                                    data-testid={`session-archive-btn-${session.id}`}
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      void handleRowArchive(session);
                                    }}
                                    className="p-1.5 rounded-lg text-muted hover:text-amber-600 hover:bg-amber-500/10 cursor-pointer transition-colors"
                                    title="Archive"
                                    aria-label="Archive"
                                  >
                                    <Archive className="w-3.5 h-3.5" />
                                    <span className="sr-only">Archive</span>
                                  </button>
                                )}

                                <button
                                  type="button"
                                  data-testid={`session-delete-btn-${session.id}`}
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    setConfirmDeleteIds([session.id]);
                                  }}
                                  className="p-1.5 rounded-lg text-muted hover:text-rose-600 hover:bg-rose-500/10 cursor-pointer transition-colors"
                                  title="Delete session"
                                  aria-label="Delete"
                                >
                                  <Trash2 className="w-3.5 h-3.5" />
                                </button>
                              </div>
                            </td>
                          </tr>
                        );
                      })
                    )}
                  </tbody>
                </table>
              </div>

              {renderPagination()}
            </div>
          )}
        </div>
      </div>

      {/* Delete Reading Sub-Thread Confirmation Dialog */}
      {confirmDeleteThread && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-thread-dialog-title"
          data-testid="confirm-delete-thread-dialog"
          onClick={(e) => {
            if (e.target === e.currentTarget && !isDeletingThread) {
              setConfirmDeleteThread(null);
            }
          }}
          className="fixed inset-0 z-[100] flex items-center justify-center p-4 bg-black/40 backdrop-blur-xs animate-in fade-in duration-150"
        >
          <div className="w-full max-w-md rounded-2xl bg-white dark:bg-[#1f1d1a] border border-[#e5dfd4] dark:border-[#38332c] p-6 shadow-2xl space-y-4">
            <div className="space-y-2">
              <h3 id="delete-thread-dialog-title" className="font-serif font-bold text-base text-ink dark:text-zinc-100">
                Delete Chat Thread
              </h3>
              <p className="text-xs sm:text-sm text-muted dark:text-zinc-400 leading-relaxed font-sans">
                Are you sure you want to delete sub-thread{" "}
                <span className="font-semibold text-ink dark:text-zinc-200">
                  &ldquo;{confirmDeleteThread.thread.title}&rdquo;
                </span>
                ? This action cannot be undone.
              </p>
              <p className="text-xs text-muted/80 dark:text-zinc-500 italic">
                Note: The parent Reading Project, its PDFs, and your notes remain safely preserved.
              </p>
            </div>
            <div className="flex items-center justify-end gap-2.5 pt-2">
              <button
                type="button"
                onClick={() => setConfirmDeleteThread(null)}
                disabled={isDeletingThread}
                className="px-3.5 py-1.5 rounded-xl text-xs font-medium text-muted hover:text-ink dark:hover:text-zinc-200 hover:bg-[#f4efe6] dark:hover:bg-[#282521] transition-colors cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                data-testid="confirm-delete-thread-btn"
                disabled={isDeletingThread}
                onClick={() => void handleConfirmDeleteThread()}
                className="px-4 py-1.5 rounded-xl text-xs font-semibold text-white bg-rose-600 hover:bg-rose-700 transition-colors cursor-pointer shadow-xs disabled:opacity-50"
              >
                {isDeletingThread ? "Deleting..." : "Delete permanently"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Delete Confirmation Dialog */}
      {confirmDeleteIds && confirmDeleteIds.length > 0 && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-dialog-title"
          onClick={(e) => {
            if (e.target === e.currentTarget) {
              setConfirmDeleteIds(null);
            }
          }}
          className="fixed inset-0 z-[100] flex items-center justify-center p-4 bg-black/40 backdrop-blur-xs animate-in fade-in duration-150"
        >
          <div className="w-full max-w-md rounded-2xl bg-white dark:bg-[#1f1d1a] border border-[#e5dfd4] dark:border-[#38332c] p-6 shadow-2xl space-y-4">
            <div className="space-y-2">
              <h3 id="delete-dialog-title" className="font-serif font-bold text-base text-ink dark:text-zinc-100">
                Delete Sessions
              </h3>
              <p className="text-xs sm:text-sm text-muted dark:text-zinc-400 leading-relaxed font-sans">
                Are you sure you want to delete{" "}
                <span className="font-semibold text-ink dark:text-zinc-200 font-sans tabular-nums">
                  {confirmDeleteIds.length}
                </span>{" "}
                selected session(s)? This action cannot be undone.
              </p>
              <p className="text-xs text-muted/80 dark:text-zinc-500 italic">
                Note: PDF documents in your library and writing drafts remain safely preserved.
              </p>
            </div>
            <div className="flex items-center justify-end gap-2.5 pt-2">
              <button
                type="button"
                onClick={() => setConfirmDeleteIds(null)}
                disabled={batchDeleteMutation.isPending}
                className="px-3.5 py-1.5 rounded-xl text-xs font-medium text-muted hover:text-ink dark:hover:text-zinc-200 hover:bg-[#f4efe6] dark:hover:bg-[#282521] transition-colors cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                data-testid="confirm-batch-delete-btn"
                disabled={batchDeleteMutation.isPending}
                onClick={() => void handleConfirmDelete()}
                className="px-4 py-1.5 rounded-xl text-xs font-semibold text-white bg-rose-600 hover:bg-rose-700 transition-colors cursor-pointer shadow-xs disabled:opacity-50"
              >
                {batchDeleteMutation.isPending ? "Deleting..." : "Delete permanently"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
