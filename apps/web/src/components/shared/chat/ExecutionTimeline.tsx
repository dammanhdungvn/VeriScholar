import { useState } from "react";
import {
  Terminal,
  Loader2,
  ChevronDown,
  Check,
  Copy,
  AlertCircle,
  FileText,
  Search,
  FilePlus,
  FileEdit,
  Trash2,
  Folder,
  Eye,
} from "lucide-react";
import { cn } from "@/lib/utils";
import type { TimelineEventItem, TimelineGroup, TimelineKind } from "@/features/writing/types";

export type { TimelineEventItem, TimelineGroup, TimelineKind };

export function formatWorkedDuration(seconds?: number): string {
  if (typeof seconds !== "number" || isNaN(seconds) || seconds <= 0) {
    return "Worked for 0s";
  }
  const rounded = Math.round(seconds);
  if (rounded < 60) {
    return `Worked for ${rounded}s`;
  }
  const m = Math.floor(rounded / 60);
  const s = rounded % 60;
  return s > 0 ? `Worked for ${m}m ${s}s` : `Worked for ${m}m`;
}

export interface ExecutionTimelineProps {
  timelineEvents?: TimelineEventItem[];
  events?: TimelineEventItem[];
  workedSeconds?: number;
  isStreaming?: boolean;
  onOpenFile?: (filePath: string, line?: number) => void;
  defaultExpanded?: boolean;
  className?: string;
  testId?: string;
}

type TimelineSegment =
  | { type: "explore"; items: TimelineEventItem[] }
  | { type: "execute"; item: TimelineEventItem };

function isExploreItem(item: TimelineEventItem): boolean {
  if (item.group) {
    return item.group === "explore";
  }
  return ["read", "search", "list", "inspect_log", "search_bib", "library"].includes(
    item.kind
  );
}

function partitionTimelineSegments(items: TimelineEventItem[]): TimelineSegment[] {
  const segments: TimelineSegment[] = [];

  for (const item of items) {
    if (isExploreItem(item)) {
      const lastSeg = segments[segments.length - 1];
      if (lastSeg && lastSeg.type === "explore") {
        lastSeg.items.push(item);
      } else {
        segments.push({ type: "explore", items: [item] });
      }
    } else {
      segments.push({ type: "execute", item });
    }
  }

  return segments;
}

export function ExecutionTimeline({
  timelineEvents,
  events,
  workedSeconds,
  isStreaming = false,
  onOpenFile,
  defaultExpanded,
  className,
  testId = "execution-timeline",
}: ExecutionTimelineProps) {
  const items = timelineEvents || events || [];

  const [userExpanded, setUserExpanded] = useState<boolean | null>(null);
  const autoExpanded = Boolean(defaultExpanded ?? isStreaming);
  const isExpanded = userExpanded !== null ? userExpanded : autoExpanded;

  const [expandedCommands, setExpandedCommands] = useState<Record<string, boolean>>({});
  const [isExploreClusterOpen, setIsExploreClusterOpen] = useState(true);
  const [copiedCmdId, setCopiedCmdId] = useState<string | null>(null);

  const handleCopyCommand = (item: TimelineEventItem, e: React.MouseEvent) => {
    e.stopPropagation();
    let text = "";
    if (item.command && item.output) {
      text = `$ ${item.command}\n${item.output}`;
    } else if (item.command) {
      text = `$ ${item.command}`;
    } else {
      text = item.output || "";
    }
    if (navigator?.clipboard?.writeText) {
      navigator.clipboard.writeText(text).catch(() => {});
    }
    setCopiedCmdId(item.id);
    setTimeout(() => setCopiedCmdId(null), 2000);
  };

  if (items.length === 0 && !isStreaming && typeof workedSeconds !== "number") {
    return null;
  }

  const toggleCommandExpanded = (cmdId: string) => {
    setExpandedCommands((prev) => ({
      ...prev,
      [cmdId]: !prev[cmdId],
    }));
  };

  const headerLabel =
    isStreaming && typeof workedSeconds !== "number"
      ? "Working..."
      : formatWorkedDuration(workedSeconds);

  const segments = partitionTimelineSegments(items);

  const renderStatusIcon = (status: TimelineEventItem["status"]) => {
    if (status === "running") {
      return <Loader2 className="w-3.5 h-3.5 animate-spin text-coral-500 shrink-0" />;
    }
    if (status === "error") {
      return <AlertCircle className="w-3.5 h-3.5 text-red-500 shrink-0" />;
    }
    return <Check className="w-3.5 h-3.5 text-emerald-500 shrink-0" />;
  };

  const renderExploreItem = (item: TimelineEventItem) => {
    let Icon = FileText;
    if (item.kind === "search") Icon = Search;
    else if (item.kind === "create") Icon = FilePlus;
    else if (item.kind === "edit") Icon = FileEdit;
    else if (item.kind === "delete") Icon = Trash2;
    else if (item.kind === "list") Icon = Folder;
    else if (item.kind === "inspect_log") Icon = Eye;

    const isClickable = Boolean(item.file_path && onOpenFile);

    return (
      <div
        key={item.id}
        className="flex items-center justify-between gap-2 py-1 px-2 rounded-md hover:bg-black/5 dark:hover:bg-white/5 transition-colors text-xs text-zinc-600 dark:text-zinc-300"
      >
        <div className="flex items-center gap-2 min-w-0">
          {item.status === "running" ? (
            <Loader2 className="w-3.5 h-3.5 animate-spin text-coral-500 shrink-0" />
          ) : (
            <Icon className="w-3.5 h-3.5 text-zinc-400 shrink-0" />
          )}

          {isClickable ? (
            <button
              type="button"
              onClick={() => onOpenFile?.(item.file_path!, item.start_line ?? 1)}
              className="text-left font-mono truncate hover:text-coral-600 dark:hover:text-coral-400 hover:underline cursor-pointer"
              title={`Open ${item.file_path}${item.start_line ? ` at line ${item.start_line}` : ""}`}
            >
              {item.title}
            </button>
          ) : (
            <span className="font-mono truncate">{item.title}</span>
          )}
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          {item.matches_count !== undefined && (
            <span className="px-1.5 py-0.2 rounded-full text-3xs font-mono bg-zinc-200/70 dark:bg-zinc-800 text-zinc-600 dark:text-zinc-400">
              {item.matches_count} matches
            </span>
          )}
          {item.status !== "running" && renderStatusIcon(item.status)}
        </div>
      </div>
    );
  };

  return (
    <div data-testid={testId} className={cn("my-1.5 text-xs font-anthropic-sans", className)}>
      {/* 1. Header trace toggle button */}
      <button
        type="button"
        onClick={() => setUserExpanded(!isExpanded)}
        aria-expanded={isExpanded}
        data-testid="execution-timeline-toggle"
        className={cn(
          "group inline-flex items-center gap-1.5 text-xs text-zinc-600 hover:text-zinc-800 dark:text-zinc-400 dark:hover:text-zinc-200 transition-colors select-none py-1 px-2.5 -ml-1 rounded-md cursor-pointer focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-zinc-400",
          "bg-[#f4efe6]/60 dark:bg-[#211f1c]/60 border border-[#e5dfd4] dark:border-[#332f28] hover:border-zinc-300 dark:hover:border-zinc-700"
        )}
      >
        {isStreaming && typeof workedSeconds !== "number" ? (
          <Loader2 className="w-3.5 h-3.5 animate-spin text-coral-500 shrink-0" />
        ) : (
          <Terminal className="w-3.5 h-3.5 text-zinc-500 dark:text-zinc-400 group-hover:text-coral-600 transition-colors shrink-0" />
        )}
        <span className="font-mono text-xs font-medium">{headerLabel}</span>
        <ChevronDown
          className={cn(
            "w-3.5 h-3.5 text-zinc-400 transition-transform duration-200 shrink-0",
            isExpanded && "rotate-180"
          )}
        />
      </button>

      {/* 2. Expanded trace segments */}
      {isExpanded && items.length > 0 && (
        <div
          data-testid="execution-timeline-content"
          className="border-l-2 border-stone-200 dark:border-stone-800 pl-3.5 my-2 space-y-2 text-xs font-sans leading-relaxed"
        >
          {segments.map((segment, sIdx) => {
            if (segment.type === "explore") {
              return (
                <div
                  key={`explore-cluster-${sIdx}`}
                  className="rounded-lg border border-[#e8e4dc] dark:border-[#332f28] bg-white/40 dark:bg-[#1f1d1a]/40 overflow-hidden"
                >
                  <button
                    type="button"
                    onClick={() => setIsExploreClusterOpen(!isExploreClusterOpen)}
                    className="w-full flex items-center justify-between px-2.5 py-1.5 text-xs font-medium text-zinc-700 dark:text-zinc-300 hover:bg-black/5 dark:hover:bg-white/5 transition-colors cursor-pointer select-none"
                  >
                    <div className="flex items-center gap-1.5 min-w-0">
                      <Folder className="w-3.5 h-3.5 text-coral-600 dark:text-coral-400 shrink-0" />
                      <span className="truncate">Explored Files, ran commands</span>
                      <span className="text-3xs text-zinc-400 font-mono">
                        ({segment.items.length})
                      </span>
                    </div>
                    <ChevronDown
                      className={cn(
                        "w-3.5 h-3.5 text-zinc-400 transition-transform duration-200 shrink-0",
                        isExploreClusterOpen && "rotate-180"
                      )}
                    />
                  </button>

                  {isExploreClusterOpen && (
                    <div className="px-1.5 pb-1.5 space-y-0.5 border-t border-[#e8e4dc]/50 dark:border-[#332f28]/50 pt-1">
                      {segment.items.map(renderExploreItem)}
                    </div>
                  )}
                </div>
              );
            }

            // Execute item
            const item = segment.item;
            const isCommand =
              item.kind === "command" || item.kind === "compile" || Boolean(item.command);
            const isCmdOpen = Boolean(expandedCommands[item.id]);

            if (isCommand) {
              return (
                <div
                  key={item.id}
                  className="rounded-lg border border-[#e8e4dc] dark:border-[#332f28] bg-white/60 dark:bg-[#1f1d1a]/60 overflow-hidden"
                >
                  <button
                    type="button"
                    onClick={() => toggleCommandExpanded(item.id)}
                    className="w-full flex items-center justify-between px-2.5 py-1.5 text-xs text-zinc-700 dark:text-zinc-300 hover:bg-black/5 dark:hover:bg-white/5 transition-colors cursor-pointer select-none"
                  >
                    <div className="flex items-center gap-2 min-w-0">
                      <Terminal className="w-3.5 h-3.5 text-coral-600 dark:text-coral-400 shrink-0" />
                      <span className="font-mono font-medium truncate">{item.title}</span>
                    </div>

                    <div className="flex items-center gap-2 shrink-0">
                      {renderStatusIcon(item.status)}
                      <ChevronDown
                        className={cn(
                          "w-3.5 h-3.5 text-zinc-400 transition-transform duration-200",
                          isCmdOpen && "rotate-180"
                        )}
                      />
                    </div>
                  </button>

                  {isCmdOpen && (
                    <div className="p-2.5 border-t border-[#e8e4dc] dark:border-[#332f28] bg-zinc-950 text-zinc-200 space-y-2 font-mono text-xs select-text">
                      <div className="flex items-center justify-between gap-2">
                        {item.command && (
                          <div className="flex items-start gap-1.5 text-emerald-400 break-all font-mono flex-1">
                            <span>$ {item.command}</span>
                          </div>
                        )}
                        <button
                          type="button"
                          data-testid="copy-command-output-btn"
                          onClick={(e) => handleCopyCommand(item, e)}
                          title="Copy command and output"
                          className="p-1 text-zinc-400 hover:text-zinc-200 hover:bg-zinc-800 rounded transition-colors cursor-pointer shrink-0 ml-auto"
                        >
                          {copiedCmdId === item.id ? (
                            <Check className="w-3.5 h-3.5 text-emerald-400" />
                          ) : (
                            <Copy className="w-3.5 h-3.5" />
                          )}
                        </button>
                      </div>

                      {item.output && (
                        <pre className="p-2 bg-zinc-900 rounded text-zinc-300 text-3xs overflow-x-auto whitespace-pre-wrap max-h-48 border border-zinc-800 font-mono select-text">
                          {item.output}
                        </pre>
                      )}

                      {item.exit_code !== undefined && (
                        <div className="flex items-center justify-between pt-1 text-3xs">
                          <span
                            className={cn(
                              "px-1.5 py-0.5 rounded font-mono border",
                              item.exit_code === 0
                                ? "bg-emerald-500/10 text-emerald-400 border-emerald-500/30"
                                : "bg-red-500/10 text-red-400 border-red-500/30"
                            )}
                          >
                            exit {item.exit_code}
                          </span>
                          {item.duration_ms !== undefined && (
                            <span className="text-zinc-500">{item.duration_ms}ms</span>
                          )}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            }

            // Other execute items (create, edit, delete outside of explore cluster)
            return renderExploreItem(item);
          })}
        </div>
      )}
    </div>
  );
}
