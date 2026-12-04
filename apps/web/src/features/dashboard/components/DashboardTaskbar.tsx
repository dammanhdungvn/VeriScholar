import { useState, useMemo, useRef, useEffect, useContext } from "react";
import { Link, useNavigate, useLocation } from "react-router-dom";
import {
  Plus,
  BookOpen,
  Library,
  StickyNote,
  PenTool,
  Network,
  PanelLeftClose,
  PanelLeft,
  Search,
  Archive,
  ArchiveRestore,
  CheckCircle2,
  ChevronDown,
  MoreHorizontal,
  Pin,
  PinOff,
  Mail,
  MailOpen,
  Pencil,
  Trash2,
  Check,
  X,
  Filter,
} from "lucide-react";
import { AcademicLogo } from "@/components/shared/AcademicLogo";
import { useDashboardSessions } from "../hooks/useDashboardSessions";
import { useDashboardStore } from "../stores/useDashboardStore";
import { useAuthStore } from "@/features/auth/stores/useAuthStore";
import { AccountSettingsModal } from "@/features/auth/components/AccountSettingsModal";
import { AvatarDropdownPopover } from "@/features/auth/components/AvatarDropdownPopover";
import { getScholarInitials } from "@/features/auth/utils/avatarUtils";
import { useTheme } from "@/hooks/useTheme";
import { sessionsApi } from "@/features/sessions/api/sessionsApi";
import { QueryClientContext, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { SessionItem } from "@/types/dashboard";
import { cn } from "@/lib/utils";

const UNREAD_STORAGE_KEY = "verischolar_unread_sessions_v1";
const PINNED_STORAGE_KEY = "verischolar_pinned_sessions_v1";

function loadPinnedSessionIds(): Set<string> {
  if (typeof window === "undefined") return new Set();
  try {
    const raw = localStorage.getItem(PINNED_STORAGE_KEY);
    return raw ? new Set(JSON.parse(raw)) : new Set();
  } catch {
    return new Set();
  }
}

function savePinnedSessionIds(ids: Set<string>): void {
  if (typeof window === "undefined") return;
  try {
    localStorage.setItem(PINNED_STORAGE_KEY, JSON.stringify(Array.from(ids)));
  } catch {
    // ignore
  }
}

function loadUnreadSessionIds(): Set<string> {
  if (typeof window === "undefined") return new Set();
  try {
    const raw = localStorage.getItem(UNREAD_STORAGE_KEY);
    return raw ? new Set(JSON.parse(raw)) : new Set();
  } catch {
    return new Set();
  }
}

function saveUnreadSessionIds(ids: Set<string>): void {
  if (typeof window === "undefined") return;
  try {
    localStorage.setItem(UNREAD_STORAGE_KEY, JSON.stringify(Array.from(ids)));
  } catch {
    // ignore
  }
}

type RecentsFilter = "all" | "reading" | "notes" | "writing" | "graph" | "archived";

interface DashboardTaskbarProps {
  sessions?: SessionItem[];
  activeSessionId?: string;
  onSelectSession?: (sessionId: string) => void;
  onNewSession?: () => void;
  onOpenLibrary?: () => void;
  onRenameSession?: (sessionId: string, newTitle: string) => Promise<void>;
  onDeleteSession?: (sessionId: string) => Promise<void>;
}

const defaultTaskbarQueryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: false },
  },
});

export function computeTargetRoute(
  session: {
    id: string;
    target_route?: string | null;
    workspace_type?: string | null;
    draft_id?: string | null;
    folder_id?: string | null;
    thread_count?: number;
    note_count?: number;
    paper_count?: number;
  },
  topLevelOnly = false
): string {
  if (session.target_route) {
    return session.target_route;
  }
  const wsType = session.workspace_type ?? "reading";
  if (wsType === "writing") {
    const isTopLevelProject =
      topLevelOnly ||
      session.thread_count !== undefined ||
      session.note_count !== undefined ||
      session.paper_count !== undefined;
    if (session.draft_id) {
      return isTopLevelProject
        ? `/writing/${session.draft_id}`
        : `/writing/${session.draft_id}?thread=${session.id}`;
    }
    return `/writing?thread=${session.id}`;
  }
  if (wsType === "graph") {
    return `/graph?folder=${session.folder_id ?? "all"}&thread=${session.id}`;
  }
  if (wsType === "notes") {
    return `/notes?thread=${session.id}`;
  }
  return `/reading/${session.id}`;
}

function DashboardTaskbarContent({
  sessions: propSessions,
  activeSessionId,
  onSelectSession: propOnSelectSession,
  onNewSession: propOnNewSession,
  onOpenLibrary,
  onRenameSession,
  onDeleteSession,
}: DashboardTaskbarProps) {
  const navigate = useNavigate();
  const location = useLocation();
  const effectiveActiveSessionId = useMemo(() => {
    if (activeSessionId) return activeSessionId;
    const searchThread = new URLSearchParams(location.search).get("thread");
    if (searchThread) return searchThread;
    const readingMatch = location.pathname.match(/^\/reading\/([^/?#]+)/);
    if (readingMatch?.[1]) return decodeURIComponent(readingMatch[1]);
    return undefined;
  }, [activeSessionId, location.pathname, location.search]);
  const { theme } = useTheme();
  const isDark = theme === "dark";
  const { user } = useAuthStore();
  const sidebarState = useDashboardStore((s) => s.sidebarState);
  const toggleSidebar = useDashboardStore((s) => s.toggleSidebar);

  const queryClient = useContext(QueryClientContext);

  const [recentsFilter, setRecentsFilter] = useState<RecentsFilter>("all");
  const { sessions: fetchedSessions } = useDashboardSessions(
    recentsFilter === "graph" || recentsFilter === "notes"
      ? {
          includeArchived: false,
          workspaceType: recentsFilter,
          topLevelOnly: false,
        }
      : {
          includeArchived: recentsFilter === "archived",
        }
  );
  const sessions = useMemo(
    () => propSessions ?? fetchedSessions ?? [],
    [propSessions, fetchedSessions]
  );
  const isTopLevelOnlyMode = useMemo(
    () =>
      propSessions === undefined ||
      sessions.some((s) => {
        const meta = s as unknown as {
          thread_count?: number;
          note_count?: number;
          paper_count?: number;
        };
        return (
          meta.thread_count !== undefined ||
          meta.note_count !== undefined ||
          meta.paper_count !== undefined
        );
      }),
    [propSessions, sessions]
  );
  const onSelectSession =
    propOnSelectSession ??
    ((id: string) => {
      const session = sessions.find((s) => s.id === id);
      if (session) {
        navigate(computeTargetRoute(session, isTopLevelOnlyMode));
      } else {
        navigate(`/reading/${id}`);
      }
    });

  const isExpanded = sidebarState === "expanded";
  const [searchQuery, setSearchQuery] = useState("");
  const [isFilterPopoverOpen, setIsFilterPopoverOpen] = useState(false);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [isAvatarDropdownOpen, setIsAvatarDropdownOpen] = useState(false);
  const [isRecentsCollapsed, setIsRecentsCollapsed] = useState(false);
  const [activeMenuSessionId, setActiveMenuSessionId] = useState<string | null>(null);

  // Read / Unread session tracking
  const [unreadSessionIds, setUnreadSessionIds] = useState<Set<string>>(loadUnreadSessionIds);

  // Pinned session tracking
  const [pinnedSessionIds, setPinnedSessionIds] = useState<Set<string>>(loadPinnedSessionIds);

  // Inline rename state
  const [editingSessionId, setEditingSessionId] = useState<string | null>(null);
  const [editingTitle, setEditingTitle] = useState("");
  const [isSubmittingRename, setIsSubmittingRename] = useState(false);

  // Delete session modal state
  const [deletingSession, setDeletingSession] = useState<SessionItem | null>(null);
  const [isSubmittingDelete, setIsSubmittingDelete] = useState(false);

  const menuContainerRef = useRef<HTMLDivElement>(null);
  const filterContainerRef = useRef<HTMLDivElement>(null);

  // Click-outside listener for context menu & filter popover
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (
        menuContainerRef.current &&
        !menuContainerRef.current.contains(event.target as Node)
      ) {
        setActiveMenuSessionId(null);
      }
      if (
        filterContainerRef.current &&
        !filterContainerRef.current.contains(event.target as Node)
      ) {
        setIsFilterPopoverOpen(false);
      }
    }
    if (activeMenuSessionId || isFilterPopoverOpen) {
      document.addEventListener("mousedown", handleClickOutside);
    }
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, [activeMenuSessionId, isFilterPopoverOpen]);

  const handleSelectSession = (sessionId: string) => {
    if (unreadSessionIds.has(sessionId)) {
      setUnreadSessionIds((prev) => {
        const next = new Set(prev);
        next.delete(sessionId);
        saveUnreadSessionIds(next);
        return next;
      });
    }
    handleItemClick(() => onSelectSession(sessionId));
  };

  const handleToggleUnread = (sessionId: string) => {
    setUnreadSessionIds((prev) => {
      const next = new Set(prev);
      if (next.has(sessionId)) {
        next.delete(sessionId);
      } else {
        next.add(sessionId);
      }
      saveUnreadSessionIds(next);
      return next;
    });
    setActiveMenuSessionId(null);
  };

  const handleTogglePin = (sessionId: string) => {
    setPinnedSessionIds((prev) => {
      const next = new Set(prev);
      if (next.has(sessionId)) {
        next.delete(sessionId);
      } else {
        next.add(sessionId);
      }
      savePinnedSessionIds(next);
      return next;
    });
    setActiveMenuSessionId(null);
  };

  const handleStartRename = (session: SessionItem) => {
    setEditingSessionId(session.id);
    setEditingTitle(session.title);
    setActiveMenuSessionId(null);
  };

  const handleSaveRename = async (sessionId: string) => {
    const trimmed = editingTitle.trim();
    if (!trimmed) {
      setEditingSessionId(null);
      return;
    }
    try {
      setIsSubmittingRename(true);
      if (onRenameSession) {
        await onRenameSession(sessionId, trimmed);
      } else {
        const detail = await sessionsApi.getSessionDetail(sessionId);
        const etag =
          detail.etag ||
          detail.headers?.get?.("etag") ||
          detail.headers?.get?.("ETag") ||
          `v${detail.data?.version || 1}`;
        await sessionsApi.updateSessionMetadata(sessionId, trimmed, etag);
        queryClient?.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
        queryClient?.invalidateQueries({ queryKey: ["sessions"] });
      }
      const target = sessions.find((s) => s.id === sessionId);
      if (target) target.title = trimmed;
      setEditingSessionId(null);
    } catch (err) {
      console.error("Failed to rename session:", err);
    } finally {
      setIsSubmittingRename(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deletingSession) return;
    try {
      setIsSubmittingDelete(true);
      if (onDeleteSession) {
        await onDeleteSession(deletingSession.id);
      } else {
        await sessionsApi.deleteSession(deletingSession.id);
        queryClient?.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
        queryClient?.invalidateQueries({ queryKey: ["sessions"] });
      }
      if (effectiveActiveSessionId === deletingSession.id) {
        navigate("/dashboard");
      }
      setDeletingSession(null);
    } catch (err) {
      console.error("Failed to delete session:", err);
    } finally {
      setIsSubmittingDelete(false);
    }
  };

  const displayedSessions = useMemo(() => {
    // Outside "archived" mode, collapse multiple writing threads belonging to the same draft_id into one representative session,
    // preferring non-empty active threads and most recently updated entries.
    let baseSessions = sessions;
    if (recentsFilter !== "archived") {
      const bestByDraft = new Map<string, SessionItem>();
      let bestNotesSession: SessionItem | null = null;
      for (const s of sessions) {
        if (s.is_archived) continue;
        const wsType = s.workspace_type ?? "reading";
        if (wsType === "writing" && s.draft_id) {
          const existing = bestByDraft.get(s.draft_id);
          if (!existing) {
            bestByDraft.set(s.draft_id, s);
            continue;
          }
          const existingHasMsgs = (existing.message_count ?? 0) > 0 ? 1 : 0;
          const currHasMsgs = (s.message_count ?? 0) > 0 ? 1 : 0;
          if (currHasMsgs > existingHasMsgs) {
            bestByDraft.set(s.draft_id, s);
          } else if (
            currHasMsgs === existingHasMsgs &&
            new Date(s.updated_at).getTime() > new Date(existing.updated_at).getTime()
          ) {
            bestByDraft.set(s.draft_id, s);
          }
        } else if (isTopLevelOnlyMode && recentsFilter === "all" && wsType === "notes") {
          if (!bestNotesSession) {
            bestNotesSession = s;
            continue;
          }
          const existingHasMsgs = (bestNotesSession.message_count ?? 0) > 0 ? 1 : 0;
          const currHasMsgs = (s.message_count ?? 0) > 0 ? 1 : 0;
          if (currHasMsgs > existingHasMsgs) {
            bestNotesSession = s;
          } else if (
            currHasMsgs === existingHasMsgs &&
            new Date(s.updated_at).getTime() > new Date(bestNotesSession.updated_at).getTime()
          ) {
            bestNotesSession = s;
          }
        }
      }

      baseSessions = sessions.filter((s) => {
        const wsType = s.workspace_type ?? "reading";
        if (wsType === "writing" && s.draft_id) {
          return bestByDraft.get(s.draft_id)?.id === s.id;
        }
        if (isTopLevelOnlyMode && recentsFilter === "all" && wsType === "notes" && bestNotesSession) {
          return bestNotesSession.id === s.id;
        }
        return true;
      });
    }

    const filtered = baseSessions.filter((session) => {
      const wsType = session.workspace_type ?? "reading";
      if (isTopLevelOnlyMode && recentsFilter === "all" && wsType === "graph") {
        return false;
      }
      if (recentsFilter === "archived") {
        if (!session.is_archived) return false;
      } else {
        if (session.is_archived) return false;
        if (recentsFilter !== "all" && wsType !== recentsFilter) {
          return false;
        }
      }
      if (searchQuery.trim()) {
        const q = searchQuery.trim().toLowerCase();
        return session.title.toLowerCase().includes(q);
      }
      return true;
    });

    return filtered.sort((a, b) => {
      const aPinned = pinnedSessionIds.has(a.id) ? 1 : 0;
      const bPinned = pinnedSessionIds.has(b.id) ? 1 : 0;
      if (aPinned !== bPinned) {
        return bPinned - aPinned; // pinned sessions first
      }
      return 0;
    });
  }, [sessions, searchQuery, recentsFilter, pinnedSessionIds, isTopLevelOnlyMode]);

  const handleItemClick = (callback?: () => void) => {
    if (callback) callback();
    if (typeof window !== "undefined" && window.innerWidth < 768 && isExpanded) {
      toggleSidebar();
    }
  };

  const userInitials = getScholarInitials(user?.full_name, user?.email);

  const pathname = location.pathname;
  const isSearch = pathname.startsWith("/search") || pathname.startsWith("/discovery");
  const isLibrary = pathname.startsWith("/library");
  const isNotes = pathname.startsWith("/notes");
  const isWriting = pathname.startsWith("/writing");
  const isGraph = pathname.startsWith("/graph") || pathname.startsWith("/wiki-graph");

  const navItems = [
    {
      id: "search",
      label: "Paper Search",
      title: "Paper Search",
      icon: Search,
      to: "/search",
      testId: "nav-search-link",
      isActive: isSearch,
    },
    {
      id: "library",
      label: "My Library",
      title: "My Library",
      icon: Library,
      to: "/library",
      testId: "nav-library-link",
      isActive: isLibrary,
      onClick: () => {
        onOpenLibrary?.();
      },
    },
    {
      id: "notes",
      label: "Notes",
      title: "Notes",
      icon: StickyNote,
      to: "/notes",
      testId: "nav-notes-link",
      isActive: isNotes,
    },
    {
      id: "writing",
      label: "Writing",
      title: "Writing",
      icon: PenTool,
      to: "/writing",
      testId: "nav-writing-link",
      isActive: isWriting,
    },
    {
      id: "graph",
      label: "Graph",
      title: "Graph",
      icon: Network,
      to: "/graph",
      testId: "nav-graph-link",
      isActive: isGraph,
    },
  ];

  return (
    <>
      {/* Mobile Drawer Backdrop */}
      {isExpanded && (
        <div
          role="presentation"
          onClick={toggleSidebar}
          aria-hidden="true"
          data-testid="mobile-drawer-backdrop"
          className="fixed inset-0 bg-black/40 backdrop-blur-xs z-[55] md:hidden animate-in fade-in duration-200"
        />
      )}

      <aside
        aria-label="Main Navigation"
        className={cn(
          "h-screen border-r border-[#e6e4dc] dark:border-[#2e2b26] bg-[#f4f3ee] dark:bg-[#1c1b18] flex flex-col justify-between select-none transition-all duration-300 ease-[cubic-bezier(0.2,0,0,1)] shrink-0 overflow-hidden",
          isExpanded
            ? "w-72 lg:w-60 fixed inset-y-0 left-0 z-[60] shadow-2xl md:relative md:shadow-none"
            : "w-14 md:w-16 hidden md:flex md:relative z-30"
        )}
      >
      {/* 1. Top Section */}
      <div className="flex-1 min-h-0 flex flex-col w-full overflow-hidden">
        {/* Top Header Row with Seamless Synchronized Transition */}
        <div className="h-14 px-2 flex items-center border-b border-[#e6e4dc] dark:border-[#2a2824] relative overflow-hidden shrink-0">
          {/* Collapsed State: Logo Button (Hover reveals Expand icon) */}
          <div
            className={`absolute inset-y-2 left-0 right-0 flex items-center justify-center transition-all duration-300 ease-[cubic-bezier(0.2,0,0,1)] ${
              isExpanded
                ? "opacity-0 pointer-events-none scale-90 -translate-x-2"
                : "opacity-100 scale-100 translate-x-0"
            }`}
          >
            <button
              type="button"
              onClick={toggleSidebar}
              aria-label="Expand sidebar"
              title="Mở rộng thanh điều hướng"
              className="group min-h-[44px] min-w-[44px] w-10 h-10 flex items-center justify-center rounded-xl transition-colors cursor-pointer relative text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-100 hover:bg-[#eae8e0] dark:hover:bg-[#262420] focus:outline-none"
            >
              <span className="flex items-center justify-center transition-transform group-hover:hidden">
                <AcademicLogo size="sm" showWordmark={false} inverted={isDark} />
              </span>
              <span className="hidden items-center justify-center transition-transform group-hover:flex">
                <PanelLeft className="w-5 h-5 text-coral-600 dark:text-coral-400 stroke-[2.2]" />
              </span>
            </button>
          </div>

          {/* Expanded State: Logo Wordmark & Collapse Button */}
          <div
            className={`w-full px-1 flex items-center justify-between transition-all duration-300 ease-[cubic-bezier(0.2,0,0,1)] ${
              isExpanded
                ? "opacity-100 translate-x-0"
                : "opacity-0 -translate-x-6 pointer-events-none"
            }`}
          >
            <Link to="/" className="flex items-center gap-2.5 focus:outline-none group">
              <AcademicLogo size="sm" inverted={isDark} />
            </Link>
            <button
              type="button"
              onClick={toggleSidebar}
              aria-label="Collapse sidebar"
              title="Thu gọn thanh điều hướng"
              className="min-h-[44px] min-w-[44px] w-9 h-9 flex items-center justify-center text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-100 hover:bg-surface-cream-strong dark:hover:bg-[#282623] rounded-xl transition-colors cursor-pointer focus:outline-none"
            >
              <PanelLeftClose className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Action Controls - Fixed Axis Icons, Fluid Animated Text */}
        <div className="p-2 space-y-1 shrink-0">
          {/* 1. New Chat Button */}
          <Link
            to="/dashboard"
            data-testid="new-session-btn"
            onClick={(e) => {
              if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
              if (propOnNewSession) {
                propOnNewSession();
              }
              if (typeof window !== "undefined" && window.innerWidth < 768 && isExpanded) {
                toggleSidebar();
              }
            }}
            aria-label="New Session"
            title={!isExpanded ? "New Session" : undefined}
            className={cn(
              "flex items-center text-xs font-anthropic-serif font-semibold text-white bg-coral-500 hover:bg-coral-600 transition-all duration-300 ease-[cubic-bezier(0.2,0,0,1)] shadow-xs cursor-pointer overflow-hidden focus:outline-none mb-1",
              isExpanded
                ? "w-full min-h-[44px] md:min-h-0 md:h-9 rounded-xl"
                : "w-10 h-10 aspect-square rounded-full mx-auto justify-center p-0"
            )}
          >
            <div className={cn("shrink-0 flex items-center justify-center", isExpanded ? "w-10 min-h-[44px] md:min-h-0 md:h-9" : "w-10 h-10")}>
              <Plus className="w-4 h-4 stroke-[2.2]" />
            </div>
            <div
              className={`overflow-hidden whitespace-nowrap transition-all duration-300 ease-[cubic-bezier(0.2,0,0,1)] ${
                isExpanded
                  ? "max-w-[160px] opacity-100 translate-x-0 pr-3"
                  : "max-w-0 opacity-0 -translate-x-2 pointer-events-none"
              }`}
            >
              <span className="font-semibold whitespace-nowrap truncate font-anthropic-serif">
                New Session
              </span>
            </div>
          </Link>

          {/* Module Nav Items */}
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <Link
                key={item.id}
                to={item.to}
                data-testid={item.testId}
                onClick={(e) => {
                  if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
                  if (item.onClick) {
                    item.onClick();
                  }
                  if (typeof window !== "undefined" && window.innerWidth < 768 && isExpanded) {
                    toggleSidebar();
                  }
                }}
                aria-label={item.label}
                title={!isExpanded ? item.title : undefined}
                className={cn(
                  "group w-full min-h-[44px] md:min-h-0 md:h-9 flex items-center rounded-xl text-xs font-anthropic-serif transition-all duration-300 ease-[cubic-bezier(0.2,0,0,1)] cursor-pointer overflow-hidden focus:outline-none",
                  item.isActive
                    ? "bg-white dark:bg-transparent text-[#1f1e1d] dark:text-coral-700 font-semibold dark:font-bold shadow-[0_1px_2px_rgba(31,30,29,0.06)] dark:shadow-none border border-[#e6e4dc] dark:border-0"
                    : "text-[#5e5d59] hover:text-[#1f1e1d] dark:text-zinc-400 dark:hover:text-zinc-100 hover:bg-[#eae8e0] dark:hover:bg-[#262420] border border-transparent dark:border-0"
                )}
              >
                <div className="w-10 min-h-[44px] md:min-h-0 md:h-9 shrink-0 flex items-center justify-center">
                  <Icon
                    className={cn(
                      "w-4 h-4 stroke-[2.2] transition-colors",
                      item.isActive
                        ? "text-coral-600 dark:text-coral-400"
                        : "text-[#5e5d59] group-hover:text-[#1f1e1d] dark:text-coral-400 dark:group-hover:text-coral-400"
                    )}
                  />
                </div>
                <div
                  className={`overflow-hidden whitespace-nowrap transition-all duration-300 ease-[cubic-bezier(0.2,0,0,1)] ${
                    isExpanded
                      ? "max-w-[160px] opacity-100 translate-x-0 pr-3"
                      : "max-w-0 opacity-0 -translate-x-2 pointer-events-none"
                  }`}
                >
                  <span className="truncate whitespace-nowrap font-anthropic-serif font-semibold">
                    {item.label}
                  </span>
                </div>
              </Link>
            );
          })}
        </div>


        {/* Sessions List - Graceful Collapse Transition, Hidden in Collapsed State */}
        <div
          className={cn(
            "transition-all duration-300 ease-[cubic-bezier(0.2,0,0,1)]",
            isExpanded
              ? "flex-1 min-h-0 flex flex-col opacity-100"
              : "h-0 opacity-0 pointer-events-none overflow-hidden"
          )}
        >
          {/* Divider between Actions & Recent Sessions */}
          <div className="px-2 py-1 shrink-0">
            <div className="border-t border-[#e6e4dc] dark:border-[#2a2824]" />
          </div>

          {/* Search & Filter Bar */}
          <div className="px-2 py-1 space-y-1.5 shrink-0">
            <div className="relative">
              <Search className="w-3 h-3 text-muted absolute left-2 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search sessions..."
                className="w-full pl-6 pr-2 py-1 rounded-lg bg-white dark:bg-[#141311] border border-[#e6e4dc] dark:border-hairline focus:border-coral-500 outline-none text-[11px] font-sans text-[#1f1e1d] dark:text-zinc-200"
              />
            </div>
            <div className="flex items-center justify-between text-[11px] pt-1 relative">
              <button
                type="button"
                data-testid="recents-collapse-toggle"
                onClick={() => setIsRecentsCollapsed(!isRecentsCollapsed)}
                className="flex items-center gap-1.5 font-semibold text-muted hover:text-ink dark:hover:text-zinc-200 cursor-pointer focus:outline-none"
              >
                <span>Recents</span>
                <ChevronDown className={cn("w-3.5 h-3.5 transition-transform duration-200", isRecentsCollapsed && "-rotate-90")} />
                <span className="text-[10px] text-muted font-normal">({displayedSessions.length})</span>
              </button>

              {/* Perplexity-style Recents Filter Trigger & Popover */}
              <div className="relative" ref={filterContainerRef}>
                <button
                  type="button"
                  data-testid="recents-filter-btn"
                  aria-label="Filter recents"
                  aria-haspopup="menu"
                  aria-expanded={isFilterPopoverOpen}
                  onClick={() => setIsFilterPopoverOpen((prev) => !prev)}
                  className={cn(
                    "inline-flex items-center gap-1 px-1.5 py-0.5 rounded-lg transition-colors cursor-pointer text-[10px] font-medium focus:outline-none",
                    recentsFilter !== "all"
                      ? "bg-coral-500/10 text-coral-600 dark:text-coral-400 font-semibold"
                      : "text-muted hover:text-ink dark:hover:text-zinc-200 hover:bg-[#eae4d8] dark:hover:bg-[#282622]"
                  )}
                  title="Lọc phiên theo không gian làm việc"
                >
                  <Filter className="w-3 h-3" />
                  <span className="capitalize">{recentsFilter === "all" ? "Filter" : recentsFilter}</span>
                </button>

                {isFilterPopoverOpen && (
                  <div
                    role="menu"
                    data-testid="recents-filter-popover"
                    onClick={(e) => e.stopPropagation()}
                    className="absolute right-0 top-full mt-1 z-50 w-36 p-1 rounded-xl bg-white dark:bg-[#201e1b] border border-[#e5dfd4] dark:border-[#38332c] shadow-xl text-xs select-none animate-in fade-in zoom-in-95 duration-100"
                  >
                    {([
                      { id: "all", label: "All" },
                      { id: "reading", label: "Reading" },
                      { id: "notes", label: "Notes" },
                      { id: "writing", label: "Writing" },
                      { id: "graph", label: "Graph" },
                    ] as const).map((opt) => (
                      <button
                        key={opt.id}
                        role="menuitem"
                        type="button"
                        onClick={() => {
                          setRecentsFilter(opt.id);
                          setIsFilterPopoverOpen(false);
                        }}
                        className="w-full flex items-center justify-between px-2.5 py-1.5 rounded-lg text-left text-ink dark:text-zinc-200 hover:bg-[#f4efe6] dark:hover:bg-[#2c2925] transition-colors cursor-pointer text-xs"
                      >
                        <span>{opt.label}</span>
                        {recentsFilter === opt.id && (
                          <Check className="w-3.5 h-3.5 text-coral-500" />
                        )}
                      </button>
                    ))}
                    <div className="my-1 border-t border-hairline dark:border-[#2f2b26]" />
                    <button
                      role="menuitem"
                      type="button"
                      onClick={() => {
                        setRecentsFilter("archived");
                        setIsFilterPopoverOpen(false);
                      }}
                      className="w-full flex items-center justify-between px-2.5 py-1.5 rounded-lg text-left text-ink dark:text-zinc-200 hover:bg-[#f4efe6] dark:hover:bg-[#2c2925] transition-colors cursor-pointer text-xs"
                    >
                      <span>Archived</span>
                      {recentsFilter === "archived" && (
                        <Check className="w-3.5 h-3.5 text-coral-500" />
                      )}
                    </button>
                  </div>
                )}
              </div>
            </div>
          </div>

          {!isRecentsCollapsed && (
            <div data-testid="recents-scroll-container" className="flex-1 min-h-0 overflow-y-auto px-2 pt-1 pb-1 space-y-1 scrollbar-none">
              {displayedSessions.length === 0 ? (
                <div className="py-6 text-center text-muted text-[11px]">
                  {searchQuery.trim()
                    ? "No sessions found"
                    : recentsFilter === "archived"
                    ? "No archived sessions"
                    : "No sessions yet"}
                </div>
              ) : (
                displayedSessions.map((session, index) => {
                  const isActive = session.id === effectiveActiveSessionId;
                  const isMenuOpen = activeMenuSessionId === session.id;
                  const isEditing = editingSessionId === session.id;
                  const isUnread = unreadSessionIds.has(session.id);
                  const isPinned = pinnedSessionIds.has(session.id);
                  const isNearBottom = index >= Math.max(0, displayedSessions.length - 2);
                  const WorkspaceIcon =
                    session.workspace_type === "writing"
                      ? PenTool
                      : session.workspace_type === "graph"
                      ? Network
                      : session.workspace_type === "notes"
                      ? StickyNote
                      : BookOpen;

                  return (
                    <div key={session.id} className="relative group">
                      {isEditing ? (
                        <div className="flex items-center gap-1 px-2 py-1.5 w-full bg-white dark:bg-[#282622] rounded-xl border border-coral-500 shadow-2xs">
                          <input
                            type="text"
                            autoFocus
                            data-testid={`session-rename-input-${session.id}`}
                            value={editingTitle}
                            onChange={(e) => setEditingTitle(e.target.value)}
                            onKeyDown={(e) => {
                              if (e.key === "Enter") handleSaveRename(session.id);
                              if (e.key === "Escape") setEditingSessionId(null);
                            }}
                            disabled={isSubmittingRename}
                            className="flex-1 bg-transparent text-xs font-sans text-ink dark:text-zinc-100 outline-none min-w-0"
                          />
                          <button
                            type="button"
                            data-testid={`session-rename-save-${session.id}`}
                            disabled={isSubmittingRename}
                            onClick={() => handleSaveRename(session.id)}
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
                        <>
                          <Link
                            to={computeTargetRoute(session, isTopLevelOnlyMode)}
                            data-testid={`session-item-${session.id}`}
                            onClick={(e) => {
                              if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
                              handleSelectSession(session.id);
                            }}
                            title={activeMenuSessionId ? undefined : session.title}
                            className={cn(
                              "w-full text-left flex items-center gap-2 px-3 py-2 pr-7 min-h-[44px] md:min-h-0 rounded-xl text-xs font-anthropic-serif font-semibold transition-colors cursor-pointer relative overflow-hidden focus:outline-none",
                              isActive
                                ? "bg-white dark:bg-[#282622] text-[#1f1e1d] dark:text-zinc-100 shadow-[0_1px_2px_rgba(31,30,29,0.05)] dark:shadow-xs border border-[#e6e4dc] dark:border-[#38342e]"
                                : "text-[#5e5d59] hover:text-[#1f1e1d] dark:text-zinc-400 dark:hover:text-zinc-200 hover:bg-[#eae8e0] dark:hover:bg-[#24221e]"
                            )}
                          >
                            {isActive && (
                              <span className="absolute left-1 top-2 bottom-2 w-1 rounded-full bg-coral-500" />
                            )}
                            <WorkspaceIcon
                              className={cn(
                                "w-3.5 h-3.5 shrink-0",
                                isActive ? "text-coral-500" : "text-muted dark:text-zinc-500 group-hover:text-coral-500"
                              )}
                            />
                            <span className="truncate flex-1 whitespace-nowrap font-anthropic-serif font-semibold">
                              {session.title}
                            </span>
                            {isPinned && (
                              <span title="Đã ghim">
                                <Pin className="w-3 h-3 text-coral-500 fill-coral-500/20 shrink-0 rotate-45" />
                              </span>
                            )}
                            {isUnread && (
                              <span
                                data-testid={`session-unread-dot-${session.id}`}
                                title="Chưa đọc"
                                className="w-2 h-2 rounded-full bg-coral-500 shrink-0 shadow-2xs"
                              />
                            )}
                            {session.is_archived && (
                              <span title="Phiên đã lưu trữ">
                                <Archive className="w-3 h-3 text-amber-500 shrink-0" />
                              </span>
                            )}
                          </Link>

                          {/* More (...) Button */}
                          <button
                            type="button"
                            data-testid={`session-more-btn-${session.id}`}
                            aria-label={`Options for ${session.title}`}
                            title="Tùy chọn phiên"
                            onClick={(e) => {
                              e.stopPropagation();
                              setActiveMenuSessionId(isMenuOpen ? null : session.id);
                            }}
                            className={cn(
                              "absolute right-1.5 top-1/2 -translate-y-1/2 w-6 h-6 rounded-lg flex items-center justify-center text-muted hover:text-ink dark:hover:text-zinc-100 hover:bg-[#e8e3d8] dark:hover:bg-[#33302a] transition-all cursor-pointer z-10",
                              isMenuOpen ? "opacity-100 bg-[#e8e3d8] dark:bg-[#33302a]" : "opacity-0 group-hover:opacity-100"
                            )}
                          >
                            <MoreHorizontal className="w-3.5 h-3.5" />
                          </button>

                          {/* Context Menu Popup */}
                          {isMenuOpen && (
                            <div
                              ref={menuContainerRef}
                              data-testid={`session-context-menu-${session.id}`}
                              data-placement={isNearBottom ? "top" : "bottom"}
                              onClick={(e) => e.stopPropagation()}
                              className={cn(
                                "absolute right-0 z-50 w-44 p-1 rounded-xl bg-white dark:bg-[#201e1b] border border-[#e5dfd4] dark:border-[#38332c] shadow-xl text-xs select-none animate-in fade-in zoom-in-95 duration-100",
                                isNearBottom ? "bottom-full mb-1 origin-bottom-right" : "top-full mt-1 origin-top-right"
                              )}
                            >
                              <button
                                type="button"
                                onClick={() => handleTogglePin(session.id)}
                                className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-left text-ink dark:text-zinc-200 hover:bg-[#f4efe6] dark:hover:bg-[#2c2925] transition-colors cursor-pointer"
                              >
                                {isPinned ? (
                                  <>
                                    <PinOff className="w-3.5 h-3.5 text-coral-500" />
                                    <span>Unpin</span>
                                  </>
                                ) : (
                                  <>
                                    <Pin className="w-3.5 h-3.5 text-zinc-500" />
                                    <span>Pin</span>
                                  </>
                                )}
                              </button>
                              <button
                                type="button"
                                onClick={() => handleToggleUnread(session.id)}
                                className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-left text-ink dark:text-zinc-200 hover:bg-[#f4efe6] dark:hover:bg-[#2c2925] transition-colors cursor-pointer"
                              >
                                {isUnread ? (
                                  <>
                                    <MailOpen className="w-3.5 h-3.5 text-zinc-500" />
                                    <span>Mark as read</span>
                                  </>
                                ) : (
                                  <>
                                    <Mail className="w-3.5 h-3.5 text-zinc-500" />
                                    <span>Mark as unread</span>
                                  </>
                                )}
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
                                data-testid={`session-archive-btn-${session.id}`}
                                onClick={async () => {
                                  setActiveMenuSessionId(null);
                                  const willArchive = !session.is_archived;
                                  await sessionsApi.batchArchiveSessions([session.id], willArchive);
                                  queryClient?.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
                                  queryClient?.invalidateQueries({ queryKey: ["sessions"] });
                                  queryClient?.invalidateQueries({ queryKey: ["writing", "threads"] });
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
                              <div className="my-1 border-t border-hairline dark:border-[#2f2b26]" />
                              <button
                                type="button"
                                onClick={() => {
                                  setActiveMenuSessionId(null);
                                  setDeletingSession(session);
                                }}
                                className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-left text-rose-600 dark:text-rose-400 hover:bg-rose-500/10 transition-colors cursor-pointer font-medium"
                              >
                                <Trash2 className="w-3.5 h-3.5 text-rose-500" />
                                <span>Delete</span>
                              </button>
                            </div>
                          )}
                        </>
                      )}
                    </div>
                  );
                })
              )}
            </div>
          )}

          {/* Pinned View All Footer Link */}
          <div className="px-3 py-2 shrink-0 border-t border-[#ece8df]/60 dark:border-[#2a2824]/60">
            <Link
              to="/sessions"
              data-testid="recents-view-all-link"
              className="flex items-center justify-between text-xs font-medium text-muted hover:text-ink dark:hover:text-zinc-200 transition-colors"
            >
              <span>View all</span>
              <span aria-hidden="true" className="text-muted">→</span>
            </Link>
          </div>
        </div>
      </div>

      {/* 2. Bottom Rail: Unified User Profile Button (Cabinet Principle) */}
      <div className="p-2 border-t border-[#ece8df] dark:border-[#2a2824] shrink-0 relative">
        <button
          type="button"
          onClick={() => setIsAvatarDropdownOpen((prev) => !prev)}
          data-testid="taskbar-avatar-btn"
          title={!isExpanded ? (user?.full_name ? `${user.full_name} — Cài đặt tài khoản` : "Cài đặt tài khoản") : "Cài đặt tài khoản"}
          aria-label="Account Settings"
          className={cn(
            "w-full min-h-[44px] flex items-center rounded-xl transition-all duration-200 cursor-pointer text-left group",
            isExpanded
              ? "px-2.5 py-1.5 hover:bg-[#eae4d8] dark:hover:bg-[#252320]"
              : "justify-center p-0 hover:bg-[#eae4d8] dark:hover:bg-[#252320]"
          )}
        >
          {/* Avatar tròn DU */}
          <div className="w-8 h-8 rounded-full overflow-hidden border border-hairline dark:border-[#38332c] shrink-0 flex items-center justify-center bg-coral-500/10 text-coral-600 dark:text-coral-400 font-serif font-bold text-xs">
            {user?.avatar_url ? (
              <img
                src={user.avatar_url}
                alt={user.full_name || "Scholar avatar"}
                className="w-full h-full object-cover"
                referrerPolicy="no-referrer"
              />
            ) : (
              <span>{userInitials}</span>
            )}
          </div>

          {/* User Details (when expanded): Verified checkmark without redundant email (Rule Item 2) */}
          <div
            className={cn(
              "flex items-center min-w-0 transition-all duration-300 ease-[cubic-bezier(0.2,0,0,1)] overflow-hidden",
              isExpanded
                ? "flex-1 opacity-100 max-w-[170px] ml-2.5"
                : "max-w-0 opacity-0 ml-0 pointer-events-none"
            )}
          >
            <div className="flex items-center gap-1 min-w-0">
              <span className="text-xs font-semibold text-ink dark:text-zinc-100 truncate font-serif leading-tight">
                {user?.full_name ?? "Dam Manh Dung"}
              </span>
              <CheckCircle2 className="w-3.5 h-3.5 text-[#cc785c] shrink-0" />
            </div>
          </div>
        </button>

        {/* Avatar Dropdown Popover - Floating Overlay Layer */}
        <AvatarDropdownPopover
          isOpen={isAvatarDropdownOpen}
          onClose={() => setIsAvatarDropdownOpen(false)}
          onOpenSettings={() => setIsSettingsOpen(true)}
          className="bottom-16 left-3 shadow-[0_16px_48px_rgba(0,0,0,0.25)]"
        />
      </div>
    </aside>

    {/* Account Settings Modal */}
    <AccountSettingsModal
      isOpen={isSettingsOpen}
      onClose={() => setIsSettingsOpen(false)}
    />

    {/* Delete Session Confirmation Dialog */}
    {deletingSession && (
      <div
        data-testid="delete-session-dialog"
        className="fixed inset-0 z-[100] flex items-center justify-center p-4 bg-black/40 backdrop-blur-xs animate-in fade-in duration-150"
      >
        <div className="w-full max-w-sm rounded-2xl bg-white dark:bg-[#1f1d1a] border border-[#e5dfd4] dark:border-[#38332c] p-5 shadow-2xl space-y-4">
          <div className="space-y-1.5">
            <h3 className="font-serif font-bold text-sm sm:text-base text-ink dark:text-zinc-100">
              Delete Research Session
            </h3>
            <p className="text-xs text-muted dark:text-zinc-400 leading-relaxed font-sans">
              Are you sure you want to delete session <span className="font-semibold text-ink dark:text-zinc-200 font-serif">"{deletingSession.title}"</span>? This action cannot be undone.
            </p>
          </div>
          <div className="flex items-center justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setDeletingSession(null)}
              disabled={isSubmittingDelete}
              className="px-3 py-1.5 rounded-xl text-xs font-medium text-muted hover:text-ink dark:hover:text-zinc-200 hover:bg-[#f4efe6] dark:hover:bg-[#282521] transition-colors cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="button"
              data-testid="confirm-delete-session-btn"
              disabled={isSubmittingDelete}
              onClick={handleConfirmDelete}
              className="px-3.5 py-1.5 rounded-xl text-xs font-semibold text-white bg-rose-600 hover:bg-rose-700 transition-colors cursor-pointer shadow-xs disabled:opacity-50"
            >
              {isSubmittingDelete ? "Deleting..." : "Delete Session"}
            </button>
          </div>
        </div>
      </div>
    )}
  </>
  );
}

export function DashboardTaskbar(props: DashboardTaskbarProps) {
  const queryClient = useContext(QueryClientContext);
  if (!queryClient) {
    return (
      <QueryClientProvider client={defaultTaskbarQueryClient}>
        <DashboardTaskbarContent {...props} />
      </QueryClientProvider>
    );
  }
  return <DashboardTaskbarContent {...props} />;
}

