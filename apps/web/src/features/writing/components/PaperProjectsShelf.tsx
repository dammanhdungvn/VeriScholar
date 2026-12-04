import { useState, useMemo } from "react";
import { useNavigate, Link } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  FileText,
  Plus,
  Search,
  Trash2,
  ExternalLink,
  Download,
  Clock,
  Loader2,
  AlertTriangle,
  FolderOpen,
} from "lucide-react";
import { draftsApi } from "../api/draftsApi";
import type { Draft } from "../types";
import { STANDARD_ACADEMIC_LATEX_TEMPLATE } from "../constants/academicTemplate";
import { DashboardAmbientBackground } from "@/features/dashboard/components/DashboardAmbientBackground";

function formatRelativeTime(dateString?: string): string {
  if (!dateString) return "Recently";
  const date = new Date(dateString);
  if (isNaN(date.getTime())) return "Recently";
  const diffMs = Date.now() - date.getTime();
  const diffMinutes = Math.floor(diffMs / (1000 * 60));
  const diffHours = Math.floor(diffMinutes / 60);
  const diffDays = Math.floor(diffHours / 24);

  if (diffMinutes < 1) return "Just now";
  if (diffMinutes < 60) return `${diffMinutes}m ago`;
  if (diffHours < 24) return `${diffHours}h ago`;
  if (diffDays === 1) return "Yesterday";
  if (diffDays < 30) return `${diffDays}d ago`;
  return date.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
}

export function PaperProjectsShelf() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [searchQuery, setSearchQuery] = useState("");
  const [deletingDraftId, setDeletingDraftId] = useState<string | null>(null);
  const [isCreating, setIsCreating] = useState(false);

  // 1. Fetch user drafts
  const { data: listResponse, isLoading, isError } = useQuery({
    queryKey: ["drafts", "shelf"],
    queryFn: () => draftsApi.listDrafts(1, 100),
    staleTime: 60_000,
    placeholderData: (prev) => prev,
  });

  const drafts: Draft[] = useMemo(() => {
    return listResponse?.data || [];
  }, [listResponse]);

  // 2. Filter drafts by search query
  const filteredDrafts = useMemo(() => {
    if (!searchQuery.trim()) return drafts;
    const q = searchQuery.toLowerCase();
    return drafts.filter(
      (d) =>
        d.title.toLowerCase().includes(q) ||
        (d.content && d.content.toLowerCase().includes(q))
    );
  }, [drafts, searchQuery]);

  // 3. Create Draft Mutation
  const createDraftMutation = useMutation({
    mutationFn: async (templateContent?: string) => {
      setIsCreating(true);
      return draftsApi.createDraft({
        title: "Untitled Research Paper",
        format: "latex",
        content: templateContent || STANDARD_ACADEMIC_LATEX_TEMPLATE,
      });
    },
    onSuccess: (newDraft) => {
      queryClient.invalidateQueries({ queryKey: ["drafts"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
      navigate(`/writing/${newDraft.id}`);
    },
    onError: (err) => {
      console.error("Failed to create draft:", err);
    },
    onSettled: () => {
      setIsCreating(false);
    },
  });

  // 4. Delete Draft Mutation
  const deleteDraftMutation = useMutation({
    mutationFn: async (draftId: string) => {
      await draftsApi.deleteDraft(draftId);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["drafts"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
      setDeletingDraftId(null);
    },
    onError: (err) => {
      console.error("Failed to delete draft:", err);
    },
  });

  // Handle Export .tex download
  const handleExportTex = (draft: Draft, e: React.MouseEvent) => {
    e.stopPropagation();
    const blob = new Blob([draft.content || ""], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${(draft.title || "paper").toLowerCase().replace(/[^a-z0-9]/g, "-")}.tex`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div
      data-testid="paper-projects-shelf"
      className="relative flex-1 flex flex-col min-h-screen overflow-hidden bg-[#faf9f5] dark:bg-[#181715] text-[#1f1e1d] dark:text-zinc-100 font-sans"
    >
      {/* Cosmic Knowledge Galaxy Ambient Background */}
      <DashboardAmbientBackground isHero={true} />

      {/* Top Header Bar matching /search and /library */}
      <header className="relative z-10 h-14 px-6 border-b border-[#e6e4dc] dark:border-[#2e2b26] bg-[#faf9f5]/95 dark:bg-[#1c1b18]/80 backdrop-blur-md flex items-center justify-between shrink-0 gap-4">
        <div className="flex items-center gap-3 shrink-0">
          <div className="w-8 h-8 rounded-lg bg-[#c15f3e]/10 dark:bg-[#c15f3e]/10 border border-[#c15f3e]/20 dark:border-0 flex items-center justify-center text-[#b85535] dark:text-[#c15f3e]">
            <FileText className="w-4 h-4 stroke-[2]" />
          </div>
          <div className="flex items-center gap-2">
            <h1 className="text-sm font-semibold font-anthropic-serif text-[#1f1e1d] dark:text-zinc-100">
              Paper Projects
            </h1>
            <span className="text-[11px] font-sans tabular-nums px-2 py-0.5 rounded-full bg-[#f4f3ee] dark:bg-[#282622] text-[#5e5d59] dark:text-zinc-400 border border-[#e6e4dc] dark:border-[#33302b]">
              {drafts.length}
            </span>
          </div>
        </div>

        {/* Action Row: Search & + New Paper */}
        <div className="flex items-center gap-3">
          <div className="relative w-64 hidden sm:block">
            <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-[#87867f] dark:text-muted pointer-events-none" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search papers..."
              className="w-full h-8 pl-8 pr-3 rounded-lg bg-white dark:bg-[#201e1a] border border-[#e6e4dc] dark:border-[#322f2a] text-xs text-[#1f1e1d] dark:text-zinc-100 placeholder:text-[#87867f] dark:placeholder:text-zinc-500 outline-none focus:border-[#c15f3e] transition-colors shadow-[0_1px_2px_rgba(31,30,29,0.03)] dark:shadow-none"
            />
          </div>

          <button
            type="button"
            data-testid="new-paper-btn"
            onClick={() => createDraftMutation.mutate(STANDARD_ACADEMIC_LATEX_TEMPLATE)}
            disabled={isCreating}
            className="h-8 px-3 rounded-lg bg-[#c15f3e] hover:bg-[#a84f32] text-white font-medium text-xs flex items-center gap-1.5 shadow-xs transition-colors cursor-pointer disabled:opacity-50 shrink-0"
          >
            {isCreating ? (
              <>
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                <span>Creating Paper...</span>
              </>
            ) : (
              <>
                <Plus className="w-3.5 h-3.5 stroke-[2.5]" />
                <span>New Paper</span>
              </>
            )}
          </button>
        </div>
      </header>

      {/* Main Content Area */}
      <div className="relative z-10 flex-1 max-w-6xl w-full mx-auto p-6 overflow-y-auto">
        {isLoading ? (
          <div className="py-20 flex flex-col items-center justify-center text-muted gap-2">
            <Loader2 className="w-6 h-6 animate-spin text-coral-500" />
            <span className="text-xs font-medium">Loading paper projects...</span>
          </div>
        ) : isError ? (
          <div className="py-16 text-center text-xs text-rose-500">
            Failed to load projects. Please refresh or try again later.
          </div>
        ) : filteredDrafts.length === 0 ? (
          <div
            data-testid="empty-projects-shelf"
            className="py-16 px-4 flex flex-col items-center justify-center text-center max-w-md mx-auto space-y-4"
          >
            <div className="w-14 h-14 rounded-2xl bg-coral-500/10 border border-coral-500/20 text-coral-600 dark:text-coral-400 flex items-center justify-center shadow-xs">
              <FolderOpen className="w-7 h-7" />
            </div>
            <div className="space-y-1.5">
              <h3 className="font-serif font-bold text-base text-ink dark:text-zinc-100">
                {searchQuery.trim() ? "No matching papers found" : "No Research Papers Yet"}
              </h3>
              <p className="text-xs text-muted dark:text-zinc-400 leading-relaxed max-w-sm mx-auto">
                {searchQuery.trim()
                  ? `No papers match "${searchQuery}". Clear your search query to see all papers.`
                  : "Start by creating a new academic paper. Your draft will be automatically synced and protected from template overwrites."}
              </p>
            </div>
            {!searchQuery.trim() && (
              <button
                type="button"
                onClick={() => createDraftMutation.mutate(STANDARD_ACADEMIC_LATEX_TEMPLATE)}
                className="px-4 py-2 rounded-xl bg-coral-500 hover:bg-coral-600 text-white font-medium text-xs flex items-center gap-2 shadow-xs transition-colors cursor-pointer"
              >
                <Plus className="w-4 h-4 stroke-[2.5]" />
                <span>Create First Paper</span>
              </button>
            )}
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {filteredDrafts.map((draft) => {
              return (
                <div
                  key={draft.id}
                  data-testid={`paper-card-${draft.id}`}
                  onClick={(e) => {
                    if (window.getSelection?.()?.toString().trim().length) {
                      return;
                    }
                    if ((e.target as HTMLElement).closest("button, a")) {
                      return;
                    }
                    navigate(`/writing/${draft.id}`);
                  }}
                  className="group relative p-5 rounded-2xl backdrop-blur-md bg-white dark:bg-[#1c1b18]/90 border border-[#e6e4dc] dark:border-[#2e2b26] shadow-[0_1px_2px_rgba(31,30,29,0.03),0_2px_8px_rgba(31,30,29,0.02)] dark:shadow-none hover:border-[#d2cfc5] dark:hover:border-coral-500/50 hover:shadow-[0_6px_20px_rgba(31,30,29,0.07)] dark:hover:shadow-md hover:-translate-y-0.5 dark:hover:translate-y-0 transition-all duration-200 cursor-pointer flex flex-col justify-between"
                >
                  <Link
                    to={`/writing/${draft.id}`}
                    onClick={(e) => {
                      if (window.getSelection?.()?.toString().trim().length) {
                        e.preventDefault();
                      }
                    }}
                    className="space-y-2.5 block focus:outline-none"
                  >
                    {/* Top Row: Format & Relative Modified Time */}
                    <div className="flex items-center justify-between text-xs text-muted dark:text-zinc-400 font-sans font-normal">
                      <span className="px-2 py-0.5 rounded-md dark:rounded-full bg-[#c15f3e]/8 dark:bg-white/5 border border-[#c15f3e]/20 dark:border-0 font-sans uppercase tracking-wider text-[10px] text-[#b85535] dark:text-coral-400 font-medium">
                        LaTeX
                      </span>
                      <span className="flex items-center gap-1 font-sans">
                        <Clock className="w-3 h-3 opacity-60" />
                        <span>{formatRelativeTime(draft.updated_at || draft.created_at)}</span>
                      </span>
                    </div>

                    {/* Paper Title */}
                    <h3 className="font-serif font-bold text-sm text-ink dark:text-zinc-100 group-hover:text-coral-600 dark:group-hover:text-coral-400 transition-colors line-clamp-2 leading-snug">
                      {draft.title || "Untitled Paper"}
                    </h3>
                  </Link>

                  {/* Bottom Stats & Actions */}
                  <div className="pt-4 mt-3 border-t border-[#efede6] dark:border-[#282622] flex items-center justify-end text-xs">
                    <div className="flex items-center gap-1">
                      {/* Export .tex */}
                      <button
                        type="button"
                        data-testid={`export-paper-${draft.id}`}
                        onClick={(e) => handleExportTex(draft, e)}
                        title="Tải mã nguồn .tex"
                        className="p-1.5 rounded-lg text-muted hover:text-ink dark:hover:text-zinc-200 hover:bg-black/5 dark:hover:bg-white/5 transition-colors cursor-pointer"
                      >
                        <Download className="w-3.5 h-3.5" />
                      </button>

                      {/* Delete Paper */}
                      <button
                        type="button"
                        data-testid={`delete-paper-${draft.id}`}
                        onClick={(e) => {
                          e.stopPropagation();
                          setDeletingDraftId(draft.id);
                        }}
                        title="Xóa bản thảo"
                        className="p-1.5 rounded-lg text-muted hover:text-rose-600 hover:bg-rose-500/10 transition-colors cursor-pointer"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>

                      {/* Open Studio */}
                      <button
                        type="button"
                        data-testid={`open-paper-${draft.id}`}
                        onClick={(e) => {
                          e.stopPropagation();
                          navigate(`/writing/${draft.id}`);
                        }}
                        className="ml-1 px-2.5 py-1 rounded-lg bg-[#faf9f5] dark:bg-coral-500/10 text-[#1f1e1d] dark:text-coral-400 border border-[#e6e4dc] dark:border-0 hover:bg-[#1f1e1d] hover:text-[#faf9f5] hover:border-[#1f1e1d] dark:hover:bg-coral-500 dark:hover:text-white text-xs font-medium flex items-center gap-1 transition-all cursor-pointer"
                      >
                        <span>Open Studio</span>
                        <ExternalLink className="w-3 h-3" />
                      </button>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Delete Confirmation Modal */}
      {deletingDraftId && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-2xs animate-in fade-in duration-150"
        >
          <div className="w-full max-w-sm rounded-2xl bg-white dark:bg-[#1e1c19] border border-[#e5dfd4] dark:border-[#38332c] shadow-2xl p-5 space-y-4 animate-in zoom-in-95 duration-150">
            <div className="flex items-start gap-3">
              <div className="w-9 h-9 rounded-xl bg-rose-500/10 flex items-center justify-center text-rose-600 shrink-0">
                <AlertTriangle className="w-5 h-5" />
              </div>
              <div className="space-y-1">
                <h4 className="font-serif font-bold text-sm text-ink dark:text-zinc-100">
                  Delete Research Paper?
                </h4>
                <p className="text-xs text-muted dark:text-zinc-400 leading-relaxed">
                  This paper and its LaTeX source will be permanently removed. This action cannot be undone.
                </p>
              </div>
            </div>

            <div className="flex items-center justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setDeletingDraftId(null)}
                className="px-3 py-1.5 rounded-lg border border-[#e2dcd2] dark:border-[#33302b] text-xs font-medium text-ink dark:text-zinc-200 hover:bg-black/5 dark:hover:bg-white/5 transition-colors cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                data-testid="confirm-delete-paper-btn"
                onClick={() => deleteDraftMutation.mutate(deletingDraftId)}
                disabled={deleteDraftMutation.isPending}
                className="px-3.5 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-medium transition-colors cursor-pointer flex items-center gap-1.5"
              >
                {deleteDraftMutation.isPending ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    <span>Deleting...</span>
                  </>
                ) : (
                  <span>Delete Paper</span>
                )}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
