import { useState, useRef, useEffect } from "react";
import {
  MessageSquare,
  Plus,
  Check,
  ChevronDown,
  Clock,
  Loader2,
  Edit2,
  Archive,
  Trash2,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";

export interface WorkspaceThread {
  id: string;
  title: string;
  messageCount?: number;
  message_count?: number;
  updatedAt?: string | number | Date;
  updated_at?: string;
  createdAt?: string | number | Date;
  workspaceType?: "writing" | "graph" | "reading";
}

export interface WorkspaceThreadSwitcherProps {
  threads: WorkspaceThread[];
  activeThreadId: string | null;
  onSelectThread: (threadId: string) => void;
  onNewThread: () => void;
  onRenameThread?: (threadId: string, newTitle: string) => Promise<void> | void;
  onArchiveThread?: (threadId: string) => Promise<void> | void;
  onDeleteThread?: (threadId: string) => Promise<void> | void;
  className?: string;
  isLoading?: boolean;
  placeholder?: string;
  newThreadLabel?: string;
}

export function WorkspaceThreadSwitcher({
  threads,
  activeThreadId,
  onSelectThread,
  onNewThread,
  onRenameThread,
  onArchiveThread,
  onDeleteThread,
  className,
  isLoading = false,
  placeholder = "Chat History",
  newThreadLabel = "+ New Thread",
}: WorkspaceThreadSwitcherProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [editingThreadId, setEditingThreadId] = useState<string | null>(null);
  const [renameInput, setRenameInput] = useState("");
  const containerRef = useRef<HTMLDivElement>(null);

  const activeThread = threads.find((t) => t.id === activeThreadId);
  const displayTitle = activeThread?.title || placeholder;
  const messageCount = activeThread?.messageCount ?? activeThread?.message_count ?? 0;

  useEffect(() => {
    if (!isOpen) {
      setEditingThreadId(null);
      return;
    }

    const handleClickOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setIsOpen(false);
        setEditingThreadId(null);
      }
    };

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setIsOpen(false);
        setEditingThreadId(null);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    document.addEventListener("keydown", handleKeyDown);

    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [isOpen]);

  const handleSelect = (threadId: string) => {
    onSelectThread(threadId);
    setIsOpen(false);
    setEditingThreadId(null);
  };

  const handleNew = () => {
    onNewThread();
    setIsOpen(false);
    setEditingThreadId(null);
  };

  return (
    <div ref={containerRef} className={cn("relative inline-block text-left", className)}>
      {/* Trigger Button */}
      <button
        type="button"
        data-testid="thread-switcher-trigger"
        onClick={() => setIsOpen((prev) => !prev)}
        aria-haspopup="listbox"
        aria-expanded={isOpen}
        className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl border border-[#e5dfd4] dark:border-[#38342e] bg-white dark:bg-[#201e1a] text-ink dark:text-zinc-200 hover:border-coral-500/50 hover:bg-[#fcfaf7] dark:hover:bg-[#252320] transition-colors cursor-pointer text-xs font-medium max-w-[240px] shadow-2xs select-none"
      >
        {isLoading ? (
          <Loader2
            data-testid="thread-switcher-loading"
            className="w-3.5 h-3.5 animate-spin text-coral-500 shrink-0"
          />
        ) : (
          <MessageSquare className="w-3.5 h-3.5 text-coral-600 dark:text-coral-400 shrink-0" />
        )}
        <span className="truncate flex-1 text-left">{displayTitle}</span>
        {messageCount > 0 && (
          <span className="shrink-0 px-1.5 py-0.2 rounded-full text-3xs font-mono bg-black/5 dark:bg-white/10 text-muted dark:text-zinc-400">
            {messageCount}
          </span>
        )}
        <ChevronDown
          className={cn("w-3 h-3 opacity-60 shrink-0 transition-transform", isOpen && "rotate-180")}
        />
      </button>

      {/* Popover List */}
      {isOpen && (
        <div
          data-testid="thread-switcher-popover"
          role="listbox"
          className="absolute left-0 mt-1.5 w-76 max-h-80 overflow-y-auto scrollbar-thin z-50 p-1.5 rounded-2xl bg-white dark:bg-[#212120] text-ink dark:text-zinc-200 border border-[#e5dfd4] dark:border-[#38342e] shadow-xl animate-in fade-in zoom-in-95 duration-150"
        >
          {/* New Thread CTA */}
          <div className="p-1 border-b border-[#e5dfd4]/60 dark:border-[#38342e]/60 mb-1">
            <button
              type="button"
              data-testid="new-thread-btn"
              onClick={handleNew}
              className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-xl text-xs font-semibold text-coral-600 dark:text-coral-400 hover:bg-coral-500/10 transition-colors cursor-pointer text-left"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>{newThreadLabel}</span>
            </button>
          </div>

          {/* Thread List Header */}
          <div className="px-2.5 py-1 text-3xs font-semibold uppercase tracking-wider text-muted dark:text-zinc-500 font-mono">
            Chat History ({threads.length})
          </div>

          {/* Threads */}
          <div className="space-y-0.5">
            {threads.length === 0 ? (
              <div className="px-3 py-4 text-center text-xs text-muted dark:text-zinc-500">
                No conversations yet
              </div>
            ) : (
              threads.map((t) => {
                const isSelected = t.id === activeThreadId;
                const count = t.messageCount ?? t.message_count ?? 0;
                const isEditing = editingThreadId === t.id;

                return (
                  <div
                    key={t.id}
                    data-testid={`thread-row-${t.id}`}
                    className={cn(
                      "w-full flex items-center justify-between gap-1 px-2 py-1.5 rounded-xl text-xs transition-colors group",
                      isSelected
                        ? "bg-coral-500/10 text-coral-700 dark:text-coral-300 font-medium"
                        : "hover:bg-black/5 dark:hover:bg-white/5 text-ink dark:text-zinc-300"
                    )}
                  >
                    {isEditing ? (
                      <div
                        className="flex items-center gap-1 w-full"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <input
                          type="text"
                          autoFocus
                          data-testid={`rename-thread-input-${t.id}`}
                          value={renameInput}
                          onChange={(e) => setRenameInput(e.target.value)}
                          onKeyDown={(e) => {
                            if (e.key === "Enter") {
                              e.preventDefault();
                              if (renameInput.trim()) {
                                onRenameThread?.(t.id, renameInput.trim());
                              }
                              setEditingThreadId(null);
                            } else if (e.key === "Escape") {
                              setEditingThreadId(null);
                            }
                          }}
                          className="flex-1 px-2 py-0.5 text-xs rounded-lg border border-coral-500 bg-white dark:bg-[#1a1917] text-ink dark:text-zinc-100 outline-none"
                        />
                        <button
                          type="button"
                          title="Save"
                          aria-label="Save"
                          data-testid={`rename-thread-save-${t.id}`}
                          onClick={(e) => {
                            e.stopPropagation();
                            if (renameInput.trim()) {
                              onRenameThread?.(t.id, renameInput.trim());
                            }
                            setEditingThreadId(null);
                          }}
                          className="p-1 rounded hover:bg-black/5 dark:hover:bg-white/10 text-coral-600 dark:text-coral-400 cursor-pointer"
                        >
                          <Check className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          title="Cancel"
                          aria-label="Cancel"
                          data-testid={`rename-thread-cancel-${t.id}`}
                          onClick={(e) => {
                            e.stopPropagation();
                            setEditingThreadId(null);
                          }}
                          className="p-1 rounded hover:bg-black/5 dark:hover:bg-white/10 text-muted hover:text-ink cursor-pointer"
                        >
                          <X className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    ) : (
                      <>
                        <button
                          type="button"
                          data-testid={`thread-item-${t.id}`}
                          onClick={() => handleSelect(t.id)}
                          className="flex items-center gap-2 min-w-0 flex-1 text-left cursor-pointer overflow-hidden py-0.5"
                        >
                          <Clock className="w-3 h-3 text-muted dark:text-zinc-500 shrink-0 group-hover:text-coral-500" />
                          <span className="truncate flex-1">{t.title}</span>
                          {count > 0 && (
                            <span className="shrink-0 px-1.5 py-0.2 rounded-full text-3xs font-mono bg-black/5 dark:bg-white/10 text-muted dark:text-zinc-400">
                              {count}
                            </span>
                          )}
                          {isSelected && (
                            <Check className="w-3.5 h-3.5 text-coral-600 dark:text-coral-400 stroke-[2.5] shrink-0" />
                          )}
                        </button>

                        {/* Sibling action buttons */}
                        <div className="flex items-center gap-0.5 opacity-0 group-hover:opacity-100 transition-opacity shrink-0">
                          {onRenameThread && (
                            <button
                              type="button"
                              title="Rename"
                              aria-label="Rename"
                              data-testid={`rename-thread-btn-${t.id}`}
                              onClick={(e) => {
                                e.stopPropagation();
                                setEditingThreadId(t.id);
                                setRenameInput(t.title);
                              }}
                              className="p-1 rounded hover:bg-black/10 dark:hover:bg-white/10 text-muted hover:text-ink cursor-pointer"
                            >
                              <Edit2 className="w-3 h-3" />
                            </button>
                          )}
                          {onArchiveThread && (
                            <button
                              type="button"
                              title="Archive"
                              aria-label="Archive"
                              data-testid={`archive-thread-btn-${t.id}`}
                              onClick={(e) => {
                                e.stopPropagation();
                                onArchiveThread(t.id);
                              }}
                              className="p-1 rounded hover:bg-black/10 dark:hover:bg-white/10 text-muted hover:text-amber-600 cursor-pointer"
                            >
                              <Archive className="w-3 h-3" />
                            </button>
                          )}
                          {onDeleteThread && (
                            <button
                              type="button"
                              title="Delete"
                              aria-label="Delete"
                              data-testid={`delete-thread-btn-${t.id}`}
                              onClick={(e) => {
                                e.stopPropagation();
                                onDeleteThread(t.id);
                              }}
                              className="p-1 rounded hover:bg-black/10 dark:hover:bg-white/10 text-muted hover:text-rose-600 cursor-pointer"
                            >
                              <Trash2 className="w-3 h-3" />
                            </button>
                          )}
                        </div>
                      </>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </div>
      )}
    </div>
  );
}
