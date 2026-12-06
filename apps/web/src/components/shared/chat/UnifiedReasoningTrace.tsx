import React, { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  Check,
  ChevronRight,
  Copy,
  Eye,
  FileEdit,
  FilePlus,
  FileText,
  Folder,
  Loader2,
  Search,
  Terminal,
  Trash2,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { AcademicMarkdownRenderer } from "@/components/shared/AcademicMarkdownRenderer";
import type { TimelineEventItem } from "@/features/writing/types";

export interface UnifiedReasoningTraceProps {
  /** Native model reasoning summary text (streamed or hydrated). */
  thought?: string;
  /** Structured tool/evidence execution steps. */
  timelineEvents?: TimelineEventItem[];
  /** Whether the assistant message is actively streaming. */
  isStreaming?: boolean;
  /** Explicit flag indicating native reasoning is currently active. */
  isThinkingActive?: boolean;
  /** Whether visible final answer tokens have begun streaming. */
  hasAnswerStarted?: boolean;
  /** Total elapsed duration from tool/execution timeline (seconds). */
  workedSeconds?: number;
  /** Elapsed duration from native reasoning (seconds). */
  durationSeconds?: number;
  /** Optional custom active status label (e.g. "Synthesizing grounded notes..."). */
  activeStatusLabel?: string;
  /** Callback when clicking a file-linked timeline item (e.g. in /writing). */
  onOpenFile?: (filePath: string, line?: number) => void;
  /** Override initial expanded state. */
  defaultExpanded?: boolean;
  className?: string;
  testId?: string;
  buttonTestId?: string;
  contentTestId?: string;
}

function formatDurationShort(seconds: number): string {
  const rounded = Math.max(1, Math.round(seconds));
  if (rounded < 60) return `${rounded}s`;
  const m = Math.floor(rounded / 60);
  const s = rounded % 60;
  return s > 0 ? `${m}m ${s}s` : `${m}m`;
}

function getStepIcon(kind: TimelineEventItem["kind"]) {
  switch (kind) {
    case "search":
    case "search_bib":
      return Search;
    case "create":
      return FilePlus;
    case "edit":
      return FileEdit;
    case "delete":
      return Trash2;
    case "list":
    case "library":
      return Folder;
    case "inspect_log":
      return Eye;
    case "command":
    case "compile":
      return Terminal;
    default:
      return FileText;
  }
}

/**
 * Splits a step title like 'Search paper: "weights"' or 'Analyzed main.tex #L1-40'
 * into a muted action verb + brighter target label (Antigravity-style visual hierarchy).
 */
function splitStepVerbAndTarget(title: string): { verb: string | null; target: string } {
  const trimmed = (title || "").trim();
  const colonIdx = trimmed.indexOf(":");
  if (colonIdx > 0 && colonIdx <= 24) {
    return {
      verb: trimmed.slice(0, colonIdx),
      target: trimmed.slice(colonIdx + 1).trim(),
    };
  }
  const verbMatch = trimmed.match(
    /^(Analyzed|Searched|Executed|Inspected|Edited|Created|Updated|Deleted|Compiled|Read|Listed)\s+(.+)$/i
  );
  if (verbMatch) {
    return { verb: verbMatch[1], target: verbMatch[2] };
  }
  return { verb: null, target: trimmed };
}

/**
 * UnifiedReasoningTrace:
 * Single cohesive Antigravity-style trace merging tool/evidence steps and native
 * model reasoning into ONE minimalist header and ONE clean vertical flow.
 *
 * Design principles (modeled after Antigravity):
 * - Single header ("Thinking  12s ⌄" while active -> "Thought for 19s ⌄" when done).
 * - Zero nested "Explored files, ran commands" wrapper and zero noisy green checkmarks.
 * - Typography hierarchy: muted action verb + readable target with subtle hover pill.
 * - Auto-expands while actively streaming before the answer begins, then collapses cleanly.
 */
export function UnifiedReasoningTrace({
  thought = "",
  timelineEvents,
  isStreaming = false,
  isThinkingActive,
  hasAnswerStarted = false,
  workedSeconds,
  durationSeconds,
  activeStatusLabel,
  onOpenFile,
  defaultExpanded,
  className,
  testId = "reasoning-accordion",
  buttonTestId = "reasoning-toggle",
  contentTestId = "reasoning-content",
}: UnifiedReasoningTraceProps) {
  const items = timelineEvents || [];
  const trimmedThought = thought.trim();
  const hasThought = trimmedThought.length > 0;
  const hasItems = items.length > 0;
  const runningItem = items.find((it) => it.status === "running");

  const isActive = Boolean(
    isStreaming &&
      !hasAnswerStarted &&
      (isThinkingActive || Boolean(runningItem) || hasThought || hasItems)
  );

  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  useEffect(() => {
    if (!isActive) return;
    const timer = setInterval(() => {
      setElapsedSeconds((prev) => prev + 1);
    }, 1000);
    return () => clearInterval(timer);
  }, [isActive]);

  const [userExpanded, setUserExpanded] = useState<boolean | null>(null);
  const [expandedItems, setExpandedItems] = useState<Record<string, boolean>>({});
  const [copiedThought, setCopiedThought] = useState(false);
  const [copiedCmdId, setCopiedCmdId] = useState<string | null>(null);
  const railScrollRef = useRef<HTMLDivElement | null>(null);

  const autoExpanded = defaultExpanded !== undefined ? defaultExpanded : isActive;
  const isExpanded = userExpanded !== null ? userExpanded : autoExpanded;

  useEffect(() => {
    if (!isActive || !isExpanded) return;
    const el = railScrollRef.current;
    if (el) {
      el.scrollTop = el.scrollHeight;
    }
  }, [thought, items.length, isActive, isExpanded]);

  if (!hasThought && !hasItems && !isThinkingActive) {
    return null;
  }

  const effectiveDuration = (() => {
    const candidates = hasItems
      ? [workedSeconds, durationSeconds, elapsedSeconds]
      : [durationSeconds, elapsedSeconds];
    const valid = candidates.filter(
      (v): v is number => typeof v === "number" && !Number.isNaN(v) && v > 0
    );
    return valid.length > 0 ? Math.max(...valid) : undefined;
  })();

  let primaryLabel: string;
  let durationBadge: string | null = null;

  if (isActive) {
    if (activeStatusLabel && !hasThought && !hasItems) {
      primaryLabel = activeStatusLabel;
    } else if (hasThought || isThinkingActive) {
      if (effectiveDuration !== undefined) {
        primaryLabel = "Thinking";
        durationBadge = formatDurationShort(effectiveDuration);
      } else {
        primaryLabel = "Thinking...";
      }
    } else {
      if (effectiveDuration !== undefined) {
        primaryLabel = "Working";
        durationBadge = formatDurationShort(effectiveDuration);
      } else {
        primaryLabel = "Working...";
      }
    }
  } else if (hasThought) {
    primaryLabel =
      effectiveDuration !== undefined
        ? `Thought for ${formatDurationShort(effectiveDuration)}`
        : "Thought process";
  } else {
    primaryLabel =
      effectiveDuration !== undefined
        ? `Worked for ${formatDurationShort(effectiveDuration)}`
        : "Worked";
  }

  const toggleItem = (id: string) => {
    setExpandedItems((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const handleCopyThought = (e: React.MouseEvent) => {
    e.stopPropagation();
    if (!trimmedThought) return;
    if (navigator?.clipboard?.writeText) {
      navigator.clipboard.writeText(trimmedThought).catch(() => {});
    }
    setCopiedThought(true);
    setTimeout(() => setCopiedThought(false), 2000);
  };

  const handleCopyCommand = (item: TimelineEventItem, e: React.MouseEvent) => {
    e.stopPropagation();
    const text =
      item.command && item.output
        ? `$ ${item.command}\n${item.output}`
        : item.command
        ? `$ ${item.command}`
        : item.output || "";
    if (navigator?.clipboard?.writeText) {
      navigator.clipboard.writeText(text).catch(() => {});
    }
    setCopiedCmdId(item.id);
    setTimeout(() => setCopiedCmdId(null), 2000);
  };

  return (
    <div data-testid={testId} className={cn("my-1.5 text-xs font-sans", className)}>
      {/* Minimalist single-line Antigravity-style header */}
      <div className="flex items-center gap-1.5">
        <button
          type="button"
          onClick={() => setUserExpanded(!isExpanded)}
          aria-expanded={isExpanded}
          data-testid={buttonTestId}
          className="group inline-flex items-center gap-1.5 text-xs font-sans text-zinc-500 hover:text-zinc-800 dark:text-zinc-400 dark:hover:text-zinc-200 transition-colors select-none py-0.5 rounded cursor-pointer focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-zinc-400"
        >
          <span className="font-medium">{primaryLabel}</span>
          {durationBadge && (
            <span className="text-zinc-400 dark:text-zinc-500 tabular-nums">{durationBadge}</span>
          )}
          <ChevronRight
            className={cn(
              "w-3.5 h-3.5 text-zinc-400/80 transition-transform duration-200 shrink-0",
              isExpanded && "rotate-90"
            )}
          />
        </button>

        {hasThought && isExpanded && (
          <button
            type="button"
            data-testid="copy-thinking-btn"
            onClick={handleCopyThought}
            aria-label="Copy thought process"
            className="p-1 text-zinc-400 hover:text-zinc-700 dark:hover:text-zinc-200 hover:bg-black/[0.04] dark:hover:bg-white/[0.04] rounded transition-colors cursor-pointer"
          >
            {copiedThought ? (
              <Check className="w-3 h-3 text-emerald-500" />
            ) : (
              <Copy className="w-3 h-3" />
            )}
          </button>
        )}
      </div>

      {/* Single clean vertical stream: flat tool steps + native reasoning */}
      {isExpanded && (
        <div
          ref={railScrollRef}
          data-testid={contentTestId}
          className="pl-2.5 mt-1.5 space-y-2 max-h-80 overflow-y-auto scrollbar-thin text-xs font-sans leading-relaxed"
        >
          {hasItems && (
            <div className="space-y-1">
              {items.map((item, idx) => {
                const Icon = getStepIcon(item.kind);
                const isCommand =
                  item.kind === "command" || item.kind === "compile" || Boolean(item.command);
                const isClickableFile = Boolean(item.file_path && onOpenFile);
                const hasOutput = Boolean(item.output && item.output.trim().length > 0);
                const isLatestItem = idx === items.length - 1;

                // While actively streaming without native thought yet, auto-show the latest step's
                // concrete evidence snippets; collapse once native thought starts or turn completes.
                const autoOpenOutput = Boolean(
                  !isCommand && hasOutput && isActive && !hasThought && isLatestItem
                );
                const isItemOpen =
                  expandedItems[item.id] !== undefined ? expandedItems[item.id] : autoOpenOutput;

                const outputLines =
                  !isCommand && hasOutput
                    ? (item.output || "")
                        .split("\n")
                        .map((l) => l.trim())
                        .filter(Boolean)
                    : [];

                const { verb, target } = splitStepVerbAndTarget(item.title);
                const isInteractiveRow = !isClickableFile && (hasOutput || isCommand);

                return (
                  <div key={item.id}>
                    <div
                      onClick={() => {
                        if (isInteractiveRow) {
                          toggleItem(item.id);
                        }
                      }}
                      className={cn(
                        "flex items-center gap-1.5 py-0.5 text-xs transition-colors min-w-0",
                        isInteractiveRow && "cursor-pointer group"
                      )}
                    >
                      {item.status === "running" && (
                        <Loader2 className="w-3 h-3 animate-spin text-coral-500 shrink-0" />
                      )}
                      {item.status === "error" && (
                        <AlertCircle className="w-3 h-3 text-red-500 shrink-0" />
                      )}

                      {verb && (
                        <span className="text-zinc-500 dark:text-zinc-500 shrink-0">{verb}</span>
                      )}

                      {isClickableFile ? (
                        <button
                          type="button"
                          onClick={() => onOpenFile?.(item.file_path!, item.start_line ?? 1)}
                          className="inline-flex items-center gap-1.5 px-1.5 py-0.5 -mx-1 rounded hover:bg-black/[0.05] dark:hover:bg-white/[0.07] text-zinc-700 dark:text-zinc-300 transition-colors truncate cursor-pointer text-left"
                          title={`Open ${item.file_path}${item.start_line ? ` at line ${item.start_line}` : ""}`}
                        >
                          <Icon className="w-3 h-3 text-zinc-400 shrink-0" />
                          <span className="truncate">{target}</span>
                        </button>
                      ) : (
                        <span
                          className={cn(
                            "inline-flex items-center gap-1.5 px-1.5 py-0.5 -mx-1 rounded text-zinc-700 dark:text-zinc-300 truncate transition-colors",
                            isInteractiveRow &&
                              "group-hover:bg-black/[0.05] dark:group-hover:bg-white/[0.07]"
                          )}
                        >
                          <Icon className="w-3 h-3 text-zinc-400 shrink-0" />
                          <span className="truncate">{target}</span>
                        </span>
                      )}

                      {item.matches_count !== undefined && (
                        <span className="text-[11px] tabular-nums text-zinc-400 dark:text-zinc-500 shrink-0">
                          {item.matches_count} matches
                        </span>
                      )}

                      {isInteractiveRow && (
                        <ChevronRight
                          className={cn(
                            "w-3 h-3 text-zinc-400/70 transition-transform duration-150 shrink-0",
                            isItemOpen && "rotate-90"
                          )}
                        />
                      )}
                    </div>

                    {/* Concrete evidence snippet preview */}
                    {!isCommand && isItemOpen && outputLines.length > 0 && (
                      <div
                        data-testid={`timeline-explore-output-${item.id}`}
                        className="ml-2 pl-2.5 mt-1 mb-1.5 border-l border-stone-200/80 dark:border-zinc-800 space-y-1 text-[11px] font-sans leading-snug text-zinc-500 dark:text-zinc-400 select-text"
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

                    {/* Command / Compile output card */}
                    {isCommand && isItemOpen && (
                      <div className="mt-1 mb-1.5 rounded-md p-2.5 border border-zinc-800/80 bg-zinc-950 text-zinc-200 space-y-2 font-mono text-xs select-text">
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
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          {/* Native model reasoning rendered seamlessly inside the exact same flow */}
          {hasThought && (
            <div
              data-testid="unified-trace-reasoning"
              className={cn(
                "text-xs text-zinc-600 dark:text-zinc-400 font-sans leading-relaxed select-text border-l border-stone-200/70 dark:border-zinc-800 pl-3",
                hasItems && "mt-1.5"
              )}
            >
              <AcademicMarkdownRenderer content={trimmedThought} isStreaming={isActive} />
            </div>
          )}

          {/* Subtle trailing "Working" status when active between steps (Antigravity pattern) */}
          {isActive && !runningItem && !hasThought && (
            <div className="text-xs text-zinc-400 dark:text-zinc-500 animate-pulse py-0.5">
              Working
            </div>
          )}
        </div>
      )}
    </div>
  );
}
