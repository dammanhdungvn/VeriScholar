import { useState, useRef, useEffect } from "react";
import { MessageSquare, Plus, Check, ChevronDown, Clock, Loader2 } from "lucide-react";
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
  className,
  isLoading = false,
  placeholder = "Cuộc hội thoại",
  newThreadLabel = "+ Cuộc hội thoại mới",
}: WorkspaceThreadSwitcherProps) {
  const [isOpen, setIsOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  const activeThread = threads.find((t) => t.id === activeThreadId);
  const displayTitle = activeThread?.title || placeholder;
  const messageCount = activeThread?.messageCount ?? activeThread?.message_count ?? 0;

  useEffect(() => {
    if (!isOpen) return;

    const handleClickOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setIsOpen(false);
      }
    };

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setIsOpen(false);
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
  };

  const handleNew = () => {
    onNewThread();
    setIsOpen(false);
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
          className="absolute left-0 mt-1.5 w-72 max-h-80 overflow-y-auto scrollbar-thin z-50 p-1.5 rounded-2xl bg-white dark:bg-[#212120] text-ink dark:text-zinc-200 border border-[#e5dfd4] dark:border-[#38342e] shadow-xl animate-in fade-in zoom-in-95 duration-150"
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
            Lịch sử đối thoại ({threads.length})
          </div>

          {/* Threads */}
          <div className="space-y-0.5">
            {threads.length === 0 ? (
              <div className="px-3 py-4 text-center text-xs text-muted dark:text-zinc-500">
                Chưa có cuộc hội thoại nào
              </div>
            ) : (
              threads.map((t) => {
                const isSelected = t.id === activeThreadId;
                const count = t.messageCount ?? t.message_count ?? 0;
                return (
                  <button
                    key={t.id}
                    type="button"
                    data-testid={`thread-item-${t.id}`}
                    onClick={() => handleSelect(t.id)}
                    className={cn(
                      "w-full flex items-center justify-between gap-2 px-2.5 py-2 rounded-xl text-xs transition-colors cursor-pointer text-left group",
                      isSelected
                        ? "bg-coral-500/10 text-coral-700 dark:text-coral-300 font-medium"
                        : "hover:bg-black/5 dark:hover:bg-white/5 text-ink dark:text-zinc-300"
                    )}
                  >
                    <div className="flex items-center gap-2 min-w-0 flex-1">
                      <Clock className="w-3 h-3 text-muted dark:text-zinc-500 shrink-0 group-hover:text-coral-500" />
                      <span className="truncate flex-1">{t.title}</span>
                    </div>

                    <div className="flex items-center gap-1.5 shrink-0">
                      {count > 0 && (
                        <span className="px-1.5 py-0.2 rounded-full text-3xs font-mono bg-black/5 dark:bg-white/10 text-muted dark:text-zinc-400">
                          {count}
                        </span>
                      )}
                      {isSelected && (
                        <Check className="w-3.5 h-3.5 text-coral-600 dark:text-coral-400 stroke-[2.5]" />
                      )}
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </div>
      )}
    </div>
  );
}
