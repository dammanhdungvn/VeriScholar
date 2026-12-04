import { useState } from "react";
import {
  Loader2,
  ChevronRight,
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
    const hasOutput = Boolean(item.output && item.output.trim().length > 0);
    const isOutputOpen = hasOutput
      ? expandedCommands[item.id] !== undefined
        ? expandedCommands[item.id]
        : isStreaming
      : false;
    const outputLines = hasOutput
      ? (item.output || "")
          .split("\n")
          .map((l) => l.trim())
          .filter(Boolean)
      : [];

    return (
      <div key={item.id} className="py-0.5">
        <div
          onClick={() => {
            if (!isClickable && hasOutput) {
              toggleCommandExpanded(item.id);
            }
          }}
          className={cn(
            "flex items-center justify-between gap-2 py-1 px-2 rounded-md hover:bg-black/[0.04] dark:hover:bg-white/[0.04] transition-colors text-xs text-zinc-600 dark:text-zinc-300",
            !isClickable && hasOutput && "cursor-pointer"
          )}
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
                className="text-left font-sans truncate hover:text-coral-600 dark:hover:text-coral-400 hover:underline cursor-pointer"
                title={`Open ${item.file_path}${item.start_line ? ` at line ${item.start_line}` : ""}`}
              >
                {item.title}
              </button>
            ) : (
              <span className="font-sans truncate">{item.title}</span>
            )}
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            {item.matches_count !== undefined && (
              <span className="px-1.5 py-0.2 rounded-full text-3xs font-sans tabular-nums bg-zinc-200/70 dark:bg-zinc-800 text-zinc-600 dark:text-zinc-400">
                {item.matches_count} matches
              </span>
            )}
            {hasOutput && (
              <ChevronRight
                className={cn(
                  "w-3 h-3 text-zinc-400 transition-transform duration-150 shrink-0",
                  isOutputOpen && "rotate-90"
                )}
              />
            )}
            {item.status !== "running" && renderStatusIcon(item.status)}
          </div>
        </div>

        {isOutputOpen && outputLines.length > 0 && (
          <div
            data-testid={`timeline-explore-output-${item.id}`}
            className="ml-5 pl-2.5 mt-1 mb-1.5 border-l border-stone-200/80 dark:border-zinc-700/80 space-y-1 text-[11px] font-sans leading-snug text-zinc-500 dark:text-zinc-400 select-text"
          >
            {outputLines.map((line, lineIdx) => {
              const colonIdx = line.indexOf(":");
              const hasLabel = colonIdx > 0 && colonIdx <= 42;
              return (
                <div key={lineIdx} className="break-words">
                  {hasLabel ? (
                    <>
                      <span className="font-medium text-zinc-700 dark:text-zinc-300">
                        {line.slice(0, colonIdx + 1)}
                      </span>
                      <span>{line.slice(colonIdx + 1)}</span>
                    </>
                  ) : (
                    <span>{line}</span>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    );
  };

  return (
    <div data-testid={testId} className={cn("my-1.5 text-xs font-sans", className)}>
      {/* 1. Minimalist borderless inline trace toggle */}
      <button
        type="button"
        onClick={() => setUserExpanded(!isExpanded)}
        aria-expanded={isExpanded}
        data-testid="execution-timeline-toggle"
        className="group inline-flex items-center gap-1 text-xs font-sans text-zinc-500 hover:text-zinc-800 dark:text-zinc-400 dark:hover:text-zinc-200 transition-colors select-none py-0.5 rounded cursor-pointer focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-zinc-400"
      >
        {isStreaming && typeof workedSeconds !== "number" && (
          <Loader2 className="w-3 h-3 animate-spin text-coral-500 shrink-0" />
        )}
        <span className="font-medium">{headerLabel}</span>
        <ChevronRight
          className={cn(
            "w-3.5 h-3.5 text-zinc-400 transition-transform duration-200 shrink-0",
            isExpanded && "rotate-90"
          )}
        />
      </button>

      {/* 2. Expanded trace segments under subtle vertical hairline guide */}
      {isExpanded && items.length > 0 && (
        <div
          data-testid="execution-timeline-content"
          className="border-l border-stone-200/80 dark:border-zinc-800 pl-3 mt-1.5 space-y-0.5 text-xs font-sans leading-relaxed"
        >
          {segments.map((segment, sIdx) => {
            if (segment.type === "explore") {
              return (
                <div key={`explore-cluster-${sIdx}`}>
                  <button
                    type="button"
                    aria-expanded={isExploreClusterOpen}
                    onClick={() => setIsExploreClusterOpen(!isExploreClusterOpen)}
                    className="w-full flex items-center justify-between hover:bg-black/[0.04] dark:hover:bg-white/[0.04] rounded-md px-2 py-1 text-xs text-zinc-600 dark:text-zinc-300 transition-colors cursor-pointer select-none"
                  >
                    <span className="truncate">
                      Explored files, ran commands ({segment.items.length})
                    </span>
                    <ChevronRight
                      className={cn(
                        "w-3.5 h-3.5 text-zinc-400 transition-transform duration-200 shrink-0",
                        isExploreClusterOpen && "rotate-90"
                      )}
                    />
                  </button>

                  {isExploreClusterOpen && (
                    <div className="pl-2 space-y-0.5 pt-0.5">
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
                <div key={item.id}>
                  <button
                    type="button"
                    aria-expanded={isCmdOpen}
                    onClick={() => toggleCommandExpanded(item.id)}
                    className="w-full hover:bg-black/[0.04] dark:hover:bg-white/[0.04] rounded-md px-2 py-1 flex items-center justify-between gap-2 text-xs text-zinc-700 dark:text-zinc-300 transition-colors cursor-pointer select-none"
                  >
                    <div className="flex items-center gap-2 min-w-0">
                      {renderStatusIcon(item.status)}
                      <span className="font-sans truncate">{item.title}</span>
                    </div>

                    <ChevronRight
                      className={cn(
                        "w-3.5 h-3.5 text-zinc-400 transition-transform duration-200 shrink-0",
                        isCmdOpen && "rotate-90"
                      )}
                    />
                  </button>

                  {isCmdOpen && (
                    <div className="mt-1 mb-1 rounded-md p-2.5 border border-zinc-800/80 bg-zinc-950 text-zinc-200 space-y-2 font-mono text-xs select-text">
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
                          aria-label="Copy command and output"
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
