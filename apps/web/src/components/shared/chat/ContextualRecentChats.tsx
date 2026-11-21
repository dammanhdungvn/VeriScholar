import { MessageSquare, ChevronRight } from "lucide-react";
import { cn } from "@/lib/utils";

export interface RecentChatItem {
  id: string;
  title: string;
  updatedAt: string;
  messageCount?: number;
}

export interface ContextualRecentChatsProps {
  items: RecentChatItem[];
  activeChatId?: string | null;
  maxItems?: number;
  onSelect: (id: string) => void;
  className?: string;
}

const DEFAULT_UNTITLED_PATTERNS: RegExp[] = [
  /^$/,
  /^new chat$/i,
  /^new conversation$/i,
  /^new thread$/i,
  /^untitled(\s+(session|chat|thread|draft|document|paper))?$/i,
  /^knowledge graph inquiry$/i,
  /^graph chat thread$/i,
  /^nghiên cứu:\s+/i,
  /^phiên nghiên cứu:/i,
  /^phiên (nghiên cứu|viết|đồ thị)(\s+(mới|\d{1,2}\/\d{1,2}\/\d{4}.*))?$/i,
  /\s+—\s+new thread$/i,
];

function isDefaultUntitledTitle(title: string): boolean {
  const normalized = title.trim();
  return DEFAULT_UNTITLED_PATTERNS.some((pattern) => pattern.test(normalized));
}

const relativeTimeFormatter =
  typeof Intl !== "undefined" && typeof Intl.RelativeTimeFormat === "function"
    ? new Intl.RelativeTimeFormat("en", { numeric: "auto" })
    : null;

function formatRelativeTimestamp(isoString: string): string {
  if (!isoString) return "";
  const timestampMs = new Date(isoString).getTime();
  if (Number.isNaN(timestampMs)) return "";

  const diffSeconds = Math.min(0, Math.round((timestampMs - Date.now()) / 1000));
  const absSeconds = Math.abs(diffSeconds);

  if (!relativeTimeFormatter) {
    if (absSeconds < 60) return "just now";
    const mins = Math.round(absSeconds / 60);
    if (mins < 60) return `${mins}m ago`;
    const hours = Math.round(mins / 60);
    if (hours < 24) return `${hours}h ago`;
    return `${Math.round(hours / 24)}d ago`;
  }

  if (absSeconds < 60) {
    return relativeTimeFormatter.format(diffSeconds, "second");
  }
  const diffMinutes = Math.round(diffSeconds / 60);
  if (Math.abs(diffMinutes) < 60) {
    return relativeTimeFormatter.format(diffMinutes, "minute");
  }
  const diffHours = Math.round(diffSeconds / 3600);
  if (Math.abs(diffHours) < 24) {
    return relativeTimeFormatter.format(diffHours, "hour");
  }
  const diffDays = Math.round(diffSeconds / 86400);
  if (Math.abs(diffDays) < 30) {
    return relativeTimeFormatter.format(diffDays, "day");
  }
  const diffMonths = Math.round(diffDays / 30);
  if (Math.abs(diffMonths) < 12) {
    return relativeTimeFormatter.format(diffMonths, "month");
  }
  const diffYears = Math.round(diffDays / 365);
  return relativeTimeFormatter.format(diffYears, "year");
}

/**
 * Compact contextual recent conversations shelf rendered inside workspace assistant empty states.
 */
export function ContextualRecentChats({
  items,
  activeChatId,
  maxItems = 3,
  onSelect,
  className,
}: ContextualRecentChatsProps) {
  const eligible = items
    .filter((item) => {
      if (activeChatId && item.id === activeChatId) return false;
      if (item.messageCount === 0 && isDefaultUntitledTitle(item.title ?? "")) {
        return false;
      }
      return true;
    })
    .slice(0, Math.max(0, maxItems));

  if (eligible.length === 0) {
    return null;
  }

  return (
    <div
      data-testid="contextual-recent-chats"
      className={cn("w-full pt-4 space-y-2 text-left relative z-20 pointer-events-auto", className)}
    >
      <div className="px-1 text-[11px] font-medium text-muted dark:text-zinc-400">
        Continue a recent chat
      </div>
      <div className="space-y-1.5">
        {eligible.map((item) => {
          const relativeTime = formatRelativeTimestamp(item.updatedAt);
          const displayTitle = item.title?.trim() || "Untitled Chat";

          return (
            <button
              key={item.id}
              type="button"
              data-testid="recent-chat-item"
              onClick={() => onSelect(item.id)}
              className="w-full flex items-center justify-between gap-2.5 px-3 py-2 rounded-xl border border-[#e5dfd4] dark:border-[#38332c] bg-white/85 dark:bg-[#201e1a] hover:border-coral-500/60 hover:bg-coral-500/5 transition-all cursor-pointer shadow-2xs text-left group active:scale-[0.99] select-none"
            >
              <div className="flex items-center gap-2 min-w-0 flex-1">
                <MessageSquare className="w-3.5 h-3.5 text-muted dark:text-zinc-400 group-hover:text-coral-600 dark:group-hover:text-coral-400 shrink-0" />
                <span className="text-xs font-medium text-ink dark:text-zinc-200 truncate">
                  {displayTitle}
                </span>
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                {relativeTime && (
                  <span className="text-[11px] text-muted dark:text-zinc-500 whitespace-nowrap">
                    {relativeTime}
                  </span>
                )}
                <ChevronRight className="w-3.5 h-3.5 text-muted dark:text-zinc-500 group-hover:text-coral-600 dark:group-hover:text-coral-400 group-hover:translate-x-0.5 transition-all shrink-0" />
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}
