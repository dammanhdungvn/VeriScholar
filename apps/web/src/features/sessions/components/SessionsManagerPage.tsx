import { useState, useMemo, useRef, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import {
  BookOpen,
  PenTool,
  Network,
  Search,
  Plus,
  Check,
  X,
  MoreHorizontal,
  Archive,
  ArchiveRestore,
  Trash2,
  Pencil,
  MessageSquare,
  CheckSquare,
  ExternalLink,
} from "lucide-react";
import { cn } from "@/lib/utils";
import type { SessionHistoryItem, WorkspaceType } from "@/types/session";
import {
  useSessionsList,
  useBatchDeleteSessionsMutation,
  useBatchArchiveSessionsMutation,
  useUpdateSessionMetadataMutation,
} from "../hooks/useSessionsQuery";

type FilterTab = "all" | "reading" | "writing" | "graph" | "archived";

const SESSIONS_PAGE_PARAMS = { include_archived: true, per_page: 100 };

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

export function SessionsManagerPage() {
  const navigate = useNavigate();

  // Queries & Mutations
  const { data, isLoading } = useSessionsList(SESSIONS_PAGE_PARAMS);
  const sessions: SessionHistoryItem[] = useMemo(() => data?.data ?? [], [data?.data]);

  const batchDeleteMutation = useBatchDeleteSessionsMutation();
  const batchArchiveMutation = useBatchArchiveSessionsMutation();
  const updateMetadataMutation = useUpdateSessionMetadataMutation();

  // Local state
  const [activeFilter, setActiveFilter] = useState<FilterTab>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [isSelectionMode, setIsSelectionMode] = useState(false);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());

  // Context menu & action state
  const [activeMenuSessionId, setActiveMenuSessionId] = useState<string | null>(null);
  const [editingSessionId, setEditingSessionId] = useState<string | null>(null);
  const [editingTitle, setEditingTitle] = useState("");
  const [isSubmittingRename, setIsSubmittingRename] = useState(false);

  // Delete modal state
  const [confirmDeleteIds, setConfirmDeleteIds] = useState<string[] | null>(null);

  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setActiveMenuSessionId(null);
      }
    }
    if (activeMenuSessionId) {
      document.addEventListener("mousedown", handleClickOutside);
      return () => document.removeEventListener("mousedown", handleClickOutside);
    }
  }, [activeMenuSessionId]);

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

  // Filtered session list
  const filteredSessions = useMemo(() => {
    return sessions.filter((session) => {
      // 1. Workspace / Archive filter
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
        }
      }

      // 2. Title search filter
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase().trim();
        return session.title.toLowerCase().includes(q);
      }

      return true;
    });
  }, [sessions, activeFilter, searchQuery]);

  const allVisibleSelected =
    filteredSessions.length > 0 &&
    filteredSessions.every((s) => selectedIds.has(s.id));

  // Navigation router
  const handleNavigateToSession = (session: SessionHistoryItem) => {
    if (session.target_route) {
      navigate(session.target_route);
    } else if (session.workspace_type === "writing") {
      navigate(
        session.draft_id
          ? `/writing/${session.draft_id}?thread=${session.id}`
          : `/writing?thread=${session.id}`
      );
    } else if (session.workspace_type === "graph") {
      navigate(`/graph?folder=${session.folder_id ?? "all"}&thread=${session.id}`);
    } else {
      navigate(`/reading/${session.id}`);
    }
  };

  // Selection toggles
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
        filteredSessions.forEach((s) => next.delete(s.id));
        return next;
      });
    } else {
      setSelectedIds((prev) => {
        const next = new Set(prev);
        filteredSessions.forEach((s) => next.add(s.id));
        return next;
      });
    }
  };

  const handleExitSelectionMode = () => {
    setSelectedIds(new Set());
    setIsSelectionMode(false);
  };

  // Bulk actions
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
    setConfirmDeleteIds(null);
    if (isSelectionMode && selectedIds.size <= confirmDeleteIds.length) {
      setIsSelectionMode(false);
    }
  };

  // Inline rename
  const handleStartRename = (session: SessionHistoryItem) => {
    setActiveMenuSessionId(null);
    setEditingSessionId(session.id);
    setEditingTitle(session.title);
  };

  const handleSaveRename = async (session: SessionHistoryItem) => {
    const trimmed = editingTitle.trim();
    if (!trimmed || trimmed === session.title) {
      setEditingSessionId(null);
      return;
    }

    setIsSubmittingRename(true);
    try {
      await updateMetadataMutation.mutateAsync({
        sessionId: session.id,
        title: trimmed,
        etag: "*",
      });
      setEditingSessionId(null);
    } finally {
      setIsSubmittingRename(false);
    }
  };

  const filterTabs: Array<{ id: FilterTab; label: string }> = [
    { id: "all", label: "All" },
    { id: "reading", label: "Reading" },
    { id: "writing", label: "Writing" },
    { id: "graph", label: "Graph" },
    { id: "archived", label: "Archived" },
  ];

  return (
    <div className="bg-[#faf9f5] dark:bg-[#181715] min-h-screen text-ink dark:text-zinc-100 p-4 sm:p-8 max-w-4xl mx-auto space-y-6">
      {/* Header Container */}
      <div className="border-b border-[#ece7de] dark:border-[#2a2723] pb-5 space-y-4">
        {!isSelectionMode ? (
          /* Header Mode A: Normal View */
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h1 className="text-xl sm:text-2xl font-serif font-bold text-ink dark:text-zinc-100 tracking-tight">
                Chats & Tasks
              </h1>
              <p className="text-xs text-muted dark:text-zinc-400 mt-1 font-sans">
                {isLoading ? "Loading sessions..." : `${filteredSessions.length} ${filteredSessions.length === 1 ? "session" : "sessions"}`}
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
                title="New Session"
                onClick={() => navigate("/reading")}
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-semibold text-white bg-coral-500 hover:bg-coral-600 transition-colors shadow-xs cursor-pointer"
              >
                <Plus className="w-3.5 h-3.5 stroke-[2.2]" />
                <span>New Session</span>
              </button>
            </div>
          </div>
        ) : (
          /* Header Mode B: Batch Selection Mode */
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-white dark:bg-[#201e1b] p-3 sm:px-4 sm:py-2.5 rounded-2xl border border-coral-500/30 shadow-xs animate-in fade-in duration-150">
            <div className="flex items-center gap-3">
              <span className="text-xs font-semibold text-coral-600 dark:text-coral-400 font-sans">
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
                title={activeFilter === "archived" ? "Restore selected" : "Archive selected"}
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
                title="Exit selection"
                className="p-1.5 rounded-xl text-muted hover:text-ink dark:hover:text-zinc-100 hover:bg-[#f4efe6] dark:hover:bg-[#282521] transition-colors cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>
        )}

        {/* Filter Tabs and Live Search Input */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-1">
          {/* Workspace Filter Pills */}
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
                      : "bg-[#f2ece1] dark:bg-[#252320] text-muted dark:text-zinc-400 hover:text-ink dark:hover:text-zinc-100 hover:bg-[#eae4d8] dark:hover:bg-[#2f2c27]"
                  )}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>

          {/* Search Input */}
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
      </div>

      {/* Sessions List */}
      <div className="space-y-1.5">
        {isLoading ? (
          <div className="py-12 text-center text-xs text-muted dark:text-zinc-500 font-sans">
            Loading sessions...
          </div>
        ) : filteredSessions.length === 0 ? (
          <div className="py-16 text-center space-y-2">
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
        ) : (
          filteredSessions.map((session) => {
            const isSelected = selectedIds.has(session.id);
            const isEditing = editingSessionId === session.id;
            const isMenuOpen = activeMenuSessionId === session.id;
            const badge = getWorkspaceBadge(session.workspace_type);
            const BadgeIcon = badge.icon;

            return (
              <div
                key={session.id}
                onClick={() => {
                  if (isSelectionMode) {
                    handleToggleSelect(session.id);
                  } else if (!isEditing) {
                    handleNavigateToSession(session);
                  }
                }}
                className={cn(
                  "group relative flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-xl border transition-all cursor-pointer",
                  isSelected
                    ? "bg-coral-50/50 dark:bg-coral-950/20 border-coral-500/50 shadow-2xs"
                    : "bg-white dark:bg-[#201e1b] border-[#ece7de] dark:border-[#2f2c27] hover:border-coral-500/40 hover:shadow-xs"
                )}
              >
                <div className="flex items-center gap-3 min-w-0 flex-1">
                  {/* Selection Checkbox */}
                  {isSelectionMode && (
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
                        "w-4 h-4 rounded border flex items-center justify-center transition-colors cursor-pointer shrink-0",
                        isSelected
                          ? "bg-coral-500 border-coral-500 text-white"
                          : "border-[#cfc9be] dark:border-[#423d35] hover:border-coral-400 bg-transparent"
                      )}
                    >
                      {isSelected && <Check className="w-3 h-3 stroke-[3]" />}
                    </div>
                  )}

                  {/* Workspace Micro-Pill */}
                  <span
                    className={cn(
                      "inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full border shrink-0",
                      badge.badgeClass
                    )}
                  >
                    <BadgeIcon className="w-3 h-3" />
                    <span>{badge.label}</span>
                  </span>

                  {/* Session Title or Inline Rename */}
                  {isEditing ? (
                    <div
                      className="flex items-center gap-1.5 flex-1 min-w-0"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <input
                        type="text"
                        autoFocus
                        value={editingTitle}
                        onChange={(e) => setEditingTitle(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") handleSaveRename(session);
                          if (e.key === "Escape") setEditingSessionId(null);
                        }}
                        disabled={isSubmittingRename}
                        className="flex-1 bg-surface-cream dark:bg-[#282622] px-2 py-1 rounded-lg border border-coral-500 text-xs text-ink dark:text-zinc-100 outline-none min-w-0"
                      />
                      <button
                        type="button"
                        disabled={isSubmittingRename}
                        onClick={() => handleSaveRename(session)}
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
                    <span className="font-serif font-semibold text-xs sm:text-sm text-ink dark:text-zinc-100 truncate flex-1 min-w-0">
                      {session.title || "Untitled Session"}
                    </span>
                  )}
                </div>

                {/* Right Metadata & Action Menu */}
                {!isEditing && (
                  <div className="flex items-center gap-2 sm:gap-3 shrink-0">
                    {/* Message Count Badge */}
                    {session.message_count !== undefined && session.message_count > 0 && (
                      <span
                        title={`${session.message_count} ${session.message_count === 1 ? "message" : "messages"}`}
                        className="hidden sm:inline-flex items-center gap-1 text-[10px] text-muted dark:text-zinc-400 bg-[#f4efe6] dark:bg-[#282622] px-1.5 py-0.5 rounded-full"
                      >
                        <MessageSquare className="w-2.5 h-2.5" />
                        <span>{session.message_count}</span>
                      </span>
                    )}

                    {/* Updated Relative Timestamp */}
                    <span className="text-[11px] text-muted/80 dark:text-zinc-500 whitespace-nowrap">
                      {formatRelativeTime(session.updated_at || session.created_at)}
                    </span>

                    {/* Action Menu (...) */}
                    <div className="relative" onClick={(e) => e.stopPropagation()}>
                      <button
                        type="button"
                        data-testid={`session-actions-${session.id}`}
                        aria-label={`Options for ${session.title}`}
                        onClick={() =>
                          setActiveMenuSessionId(isMenuOpen ? null : session.id)
                        }
                        className={cn(
                          "w-7 h-7 rounded-lg flex items-center justify-center text-muted hover:text-ink dark:hover:text-zinc-100 hover:bg-[#eae4d8] dark:hover:bg-[#2d2a25] transition-colors cursor-pointer",
                          isMenuOpen ? "bg-[#eae4d8] dark:bg-[#2d2a25] text-ink dark:text-zinc-100" : ""
                        )}
                      >
                        <MoreHorizontal className="w-3.5 h-3.5" />
                      </button>

                      {isMenuOpen && (
                        <div
                          ref={menuRef}
                          className="absolute right-0 top-full mt-1 z-50 w-44 p-1 rounded-xl bg-white dark:bg-[#201e1b] border border-[#e5dfd4] dark:border-[#38332c] shadow-xl text-xs select-none animate-in fade-in zoom-in-95 duration-100 space-y-0.5"
                        >
                          <button
                            type="button"
                            onClick={() => {
                              setActiveMenuSessionId(null);
                              handleNavigateToSession(session);
                            }}
                            className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-left text-ink dark:text-zinc-200 hover:bg-[#f4efe6] dark:hover:bg-[#2c2925] transition-colors cursor-pointer"
                          >
                            <ExternalLink className="w-3.5 h-3.5 text-zinc-500" />
                            <span>Open</span>
                          </button>

                          <button
                            type="button"
                            onClick={() => handleStartRename(session)}
                            className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-left text-ink dark:text-zinc-200 hover:bg-[#f4efe6] dark:hover:bg-[#2c2925] transition-colors cursor-pointer"
                          >
                            <Pencil className="w-3.5 h-3.5 text-zinc-500" />
                            <span>Rename</span>
                          </button>

                          <button
                            type="button"
                            onClick={async () => {
                              setActiveMenuSessionId(null);
                              await batchArchiveMutation.mutateAsync({
                                ids: [session.id],
                                isArchived: !session.is_archived,
                              });
                            }}
                            className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-left text-ink dark:text-zinc-200 hover:bg-[#f4efe6] dark:hover:bg-[#2c2925] transition-colors cursor-pointer"
                          >
                            {session.is_archived ? (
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

                          <div className="my-1 border-t border-[#ece7de] dark:border-[#2f2c27]" />

                          <button
                            type="button"
                            onClick={() => {
                              setActiveMenuSessionId(null);
                              setConfirmDeleteIds([session.id]);
                            }}
                            className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-left text-rose-600 dark:text-rose-400 hover:bg-rose-500/10 transition-colors cursor-pointer font-medium"
                          >
                            <Trash2 className="w-3.5 h-3.5 text-rose-500" />
                            <span>Delete</span>
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>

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
                <span className="font-semibold text-ink dark:text-zinc-200">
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
                onClick={handleConfirmDelete}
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
