import { useState } from "react";
import {
  BookOpen,
  BookMarked,
  Check,
  ChevronRight,
  Globe,
  Loader2,
  Network,
  Plus,
  FileText,
} from "lucide-react";
import { cn } from "@/lib/utils";
import type { SourceAttributionItem } from "./UnifiedAssistantMessageList";

export type { SourceAttributionItem };

export interface SourceAttributionsStripProps {
  attributions: SourceAttributionItem[];
  workspace: "graph" | "writing";
  onSelectLibrarySource?: (item: SourceAttributionItem) => void;
  onSaveArxivSource?: (item: SourceAttributionItem) => void;
  onInsertBibtexSource?: (item: SourceAttributionItem) => void;
  savingIds?: Record<string, boolean> | Set<string>;
  savedIds?: Record<string, boolean> | Set<string>;
  className?: string;
}

function hasIdFlag(
  collection: Record<string, boolean> | Set<string> | undefined,
  id: string
): boolean {
  if (!collection) return false;
  if (collection instanceof Set) {
    return collection.has(id);
  }
  return Boolean(collection[id]);
}

/**
 * Collapsible `Sources (N)` provenance strip for `/graph` and `/writing` assistants.
 * Displays Library (graph/PDF) and ArXiv Live Cold-Start attributions with workspace actions.
 */
export function SourceAttributionsStrip({
  attributions,
  workspace,
  onSelectLibrarySource,
  onSaveArxivSource,
  onInsertBibtexSource,
  savingIds,
  savedIds,
  className,
}: SourceAttributionsStripProps) {
  const [isExpanded, setIsExpanded] = useState(false);
  const [expandedSnippets, setExpandedSnippets] = useState<Record<string, boolean>>({});

  if (!attributions || attributions.length === 0) {
    return null;
  }

  const toggleSnippet = (id: string) => {
    setExpandedSnippets((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  return (
    <div
      data-testid="sources-attributions-strip"
      className={cn("mt-2 text-xs font-sans", className)}
    >
      <button
        type="button"
        data-testid="sources-attributions-toggle"
        aria-expanded={isExpanded}
        onClick={() => setIsExpanded((prev) => !prev)}
        className="group inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-[#f5f1e8] hover:bg-[#ede7db] dark:bg-[#24221e] dark:hover:bg-[#2d2a25] border border-[#e3dcd0] dark:border-[#34302a] text-xs font-sans text-ink dark:text-zinc-200 transition-colors cursor-pointer select-none"
      >
        <BookOpen className="w-3.5 h-3.5 text-[#c15f3e] dark:text-coral-400 shrink-0" />
        <span className="font-medium font-sans tabular-nums">
          Sources ({attributions.length})
        </span>
        <ChevronRight
          className={cn(
            "w-3.5 h-3.5 text-muted dark:text-zinc-400 transition-transform duration-200 shrink-0",
            isExpanded && "rotate-90"
          )}
        />
      </button>

      {isExpanded && (
        <div
          data-testid="sources-attributions-list"
          className="border-l border-[#e2dcd2] dark:border-[#322f2a] pl-2.5 mt-2 space-y-1.5"
        >
          {attributions.map((item) => {
            const isArxiv = item.source_type === "arxiv_live";
            const isGraph = item.source_type === "library_graph";
            const isSaving = hasIdFlag(savingIds, item.id);
            const isSaved = hasIdFlag(savedIds, item.id);
            const isSnippetExpanded = Boolean(expandedSnippets[item.id]);
            const hasLongSnippet = Boolean(item.snippet && item.snippet.length > 140);

            const badge = isArxiv ? (
              <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md text-3xs font-sans font-medium bg-[#c15f3e]/10 text-[#a9583e] dark:text-coral-300 border border-[#c15f3e]/20 shrink-0">
                <Globe className="w-2.5 h-2.5 shrink-0" />
                <span>ArXiv Live</span>
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md text-3xs font-sans font-medium bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border border-emerald-500/20 shrink-0">
                {isGraph ? (
                  <Network className="w-2.5 h-2.5 shrink-0" />
                ) : (
                  <FileText className="w-2.5 h-2.5 shrink-0" />
                )}
                <span>Library</span>
              </span>
            );

            return (
              <div
                key={item.id}
                data-testid={`source-attribution-card-${item.id}`}
                title={item.snippet || item.title}
                className="p-2.5 rounded-lg bg-[#faf8f4] dark:bg-[#201f1c] border border-[#e5dfd4] dark:border-[#33302b] space-y-1.5 shadow-2xs"
              >
                <div className="flex items-start justify-between gap-2">
                  {!isArxiv && onSelectLibrarySource ? (
                    <button
                      type="button"
                      data-testid={`source-chip-${item.id}`}
                      onClick={() => onSelectLibrarySource(item)}
                      className="flex-1 text-left group cursor-pointer focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-coral-500 rounded"
                    >
                      <span className="text-xs font-medium font-sans text-ink dark:text-zinc-100 group-hover:text-[#c15f3e] dark:group-hover:text-coral-400 transition-colors line-clamp-2">
                        {item.title}
                      </span>
                    </button>
                  ) : (
                    <span className="flex-1 text-xs font-medium font-sans text-ink dark:text-zinc-100 line-clamp-2">
                      {item.title}
                    </span>
                  )}

                  {badge}
                </div>

                {/* Metadata row */}
                {(item.year || item.arxiv_id || (workspace === "writing" && item.bibtex_key)) && (
                  <div className="flex items-center flex-wrap gap-2 text-3xs font-sans text-muted dark:text-zinc-400">
                    {item.year && (
                      <span className="tabular-nums">{item.year}</span>
                    )}
                    {item.arxiv_id && (
                      <span className="tabular-nums px-1.5 py-0.2 rounded bg-[#ede7db]/70 dark:bg-[#2a2824]">
                        arXiv:{item.arxiv_id}
                      </span>
                    )}
                    {workspace === "writing" && item.bibtex_key && (
                      <span className="px-1.5 py-0.2 rounded bg-[#ede7db]/70 dark:bg-[#2a2824] text-ink/80 dark:text-zinc-300">
                        {`\\cite{${item.bibtex_key}}`}
                      </span>
                    )}
                  </div>
                )}

                {/* Snippet preview with optional expand drawer */}
                {item.snippet && (
                  <div className="space-y-1">
                    <p
                      className={cn(
                        "text-[11px] font-sans text-muted dark:text-zinc-400 leading-relaxed",
                        !isSnippetExpanded && "line-clamp-2"
                      )}
                    >
                      {item.snippet}
                    </p>
                    {hasLongSnippet && (
                      <button
                        type="button"
                        onClick={() => toggleSnippet(item.id)}
                        className="text-3xs font-sans font-medium text-[#c15f3e] dark:text-coral-400 hover:underline cursor-pointer"
                      >
                        {isSnippetExpanded ? "Hide excerpt" : "Show excerpt"}
                      </button>
                    )}
                  </div>
                )}

                {/* Action buttons */}
                {isArxiv && (
                  <div className="pt-0.5 flex items-center flex-wrap gap-1.5">
                    {onSaveArxivSource && (
                      <button
                        type="button"
                        data-testid={`save-arxiv-source-${item.id}`}
                        onClick={() => onSaveArxivSource(item)}
                        disabled={isSaving || isSaved}
                        className={cn(
                          "px-2 py-1 rounded-md text-[11px] font-sans font-medium inline-flex items-center gap-1 transition-colors cursor-pointer disabled:cursor-default",
                          isSaved
                            ? "bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border border-emerald-500/20"
                            : "bg-[#c15f3e]/10 text-[#c15f3e] hover:bg-[#c15f3e]/20 dark:text-coral-300 border border-[#c15f3e]/25"
                        )}
                      >
                        {isSaving ? (
                          <>
                            <Loader2 className="w-3 h-3 animate-spin" />
                            <span>Saving...</span>
                          </>
                        ) : isSaved ? (
                          <>
                            <Check className="w-3 h-3" />
                            <span>Saved</span>
                          </>
                        ) : (
                          <>
                            <Plus className="w-3 h-3" />
                            <span>Save to Library</span>
                          </>
                        )}
                      </button>
                    )}

                    {workspace === "writing" && onInsertBibtexSource && (
                      <button
                        type="button"
                        data-testid={`insert-bibtex-source-${item.id}`}
                        onClick={() => onInsertBibtexSource(item)}
                        className="px-2 py-1 rounded-md text-[11px] font-sans font-medium inline-flex items-center gap-1 bg-white hover:bg-[#f2ece1] dark:bg-[#262420] dark:hover:bg-[#2f2c27] text-ink dark:text-zinc-200 border border-[#dfd8cc] dark:border-[#38342e] transition-colors cursor-pointer"
                      >
                        <BookMarked className="w-3 h-3 text-emerald-600 dark:text-emerald-400 shrink-0" />
                        <span>Insert BibTeX</span>
                      </button>
                    )}
                  </div>
                )}

                {!isArxiv && workspace === "writing" && onSelectLibrarySource && (
                  <div className="pt-0.5 flex items-center">
                    <span className="text-3xs font-sans text-muted dark:text-zinc-400">
                      Click title to insert citation
                    </span>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
