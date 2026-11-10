import { useState, useEffect, useMemo } from "react";
import {
  X,
  Sparkles,
  Copy,
  Check,
  BookOpen,
  Loader2,
  Table as TableIcon,
  Compass,
} from "lucide-react";
import { AcademicMarkdownRenderer } from "@/components/shared/AcademicMarkdownRenderer";
import { libraryApi } from "../api/libraryApi";
import type {
  ClusterSynthesisResponse,
  TradeOffMatrixItem,
} from "../types";
import { cn } from "@/lib/utils";

export interface TradeOffMatrixTableProps {
  matrix: TradeOffMatrixItem[];
  onSelectPaperTitle?: (title: string) => void;
  className?: string;
}

export function TradeOffMatrixTable({
  matrix,
  onSelectPaperTitle,
  className,
}: TradeOffMatrixTableProps) {
  if (!matrix || matrix.length === 0) {
    return (
      <div className="p-4 text-center text-xs text-zinc-500 font-sans italic border border-[#282522] rounded-xl bg-[#141210]">
        No comparative trade-off entries recorded for this cluster.
      </div>
    );
  }

  return (
    <div
      className={cn(
        "w-full overflow-x-auto border border-[#282522] rounded-xl bg-[#141210] shadow-sm font-sans",
        className
      )}
    >
      <table className="w-full text-left text-xs border-collapse">
        <thead>
          <tr className="border-b border-[#282522] bg-[#1a1816] text-zinc-400 font-mono text-[11px] uppercase tracking-wider">
            <th className="py-2.5 px-3 font-semibold">Paper Title</th>
            <th className="py-2.5 px-2 font-semibold text-center w-16">Year</th>
            <th className="py-2.5 px-3 font-semibold">Core Mechanism</th>
            <th className="py-2.5 px-3 font-semibold text-emerald-400">Primary Advantage</th>
            <th className="py-2.5 px-3 font-semibold text-amber-400">Major Limitation</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-[#24211e]">
          {matrix.map((row, idx) => (
            <tr
              key={`${row.paper_title}-${idx}`}
              className="hover:bg-[#1f1d1a] transition-colors group"
            >
              <td className="py-2.5 px-3 font-medium text-zinc-200">
                {onSelectPaperTitle ? (
                  <button
                    type="button"
                    onClick={() => onSelectPaperTitle(row.paper_title)}
                    className="text-left font-serif hover:text-[#f59e0b] hover:underline transition-colors cursor-pointer"
                  >
                    {row.paper_title}
                  </button>
                ) : (
                  <span className="font-serif">{row.paper_title}</span>
                )}
              </td>
              <td className="py-2.5 px-2 text-center text-zinc-400 font-mono text-[11px]">
                {row.year ? (
                  <span className="px-1.5 py-0.5 rounded bg-zinc-800 border border-zinc-700">
                    {row.year}
                  </span>
                ) : (
                  "-"
                )}
              </td>
              <td className="py-2.5 px-3 text-zinc-300 leading-snug">
                {row.core_mechanism}
              </td>
              <td className="py-2.5 px-3 text-emerald-300 leading-snug">
                {row.primary_advantage}
              </td>
              <td className="py-2.5 px-3 text-amber-300 leading-snug">
                {row.major_limitation}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export interface SynthesisDossierPaneProps {
  isOpen: boolean;
  onClose: () => void;
  clusterId?: string;
  topicName?: string;
  documentIds?: string[];
  folderId?: string | null;
  data?: ClusterSynthesisResponse | null;
  onSelectPaperTitle?: (title: string) => void;
  className?: string;
}

// Module-level cache for living synthesis responses
const clusterSynthesisCache = new Map<string, ClusterSynthesisResponse>();

export function SynthesisDossierPane({
  isOpen,
  onClose,
  clusterId,
  topicName,
  documentIds,
  folderId,
  data: propsData,
  onSelectPaperTitle,
  className,
}: SynthesisDossierPaneProps) {
  const cacheKey = useMemo(() => {
    if (propsData?.cluster_id) return propsData.cluster_id;
    if (clusterId) return clusterId;
    if (topicName) return topicName;
    if (documentIds && documentIds.length > 0) return documentIds.slice().sort().join(",");
    return "default-cluster";
  }, [propsData, clusterId, topicName, documentIds]);

  const [fetchedData, setFetchedData] = useState<ClusterSynthesisResponse | null>(() => {
    if (clusterSynthesisCache.has(cacheKey)) {
      return clusterSynthesisCache.get(cacheKey)!;
    }
    return null;
  });
  const [isLoading, setIsLoading] = useState(false);
  const [isError, setIsError] = useState(false);
  const [copied, setCopied] = useState(false);

  const activeTopic = propsData?.topic_name || topicName || "Cluster Synthesis Dossier";
  const activeClusterId = propsData?.cluster_id || clusterId || "cluster-default";

  useEffect(() => {
    if (!isOpen || propsData) return;

    if (clusterSynthesisCache.has(cacheKey)) {
      setFetchedData(clusterSynthesisCache.get(cacheKey)!);
      return;
    }

    setFetchedData(null);
    let isMounted = true;
    setIsLoading(true);
    setIsError(false);

    libraryApi
      .synthesizeCluster({
        cluster_id: activeClusterId,
        topic_name: activeTopic,
        document_ids: documentIds || [],
        folder_id: folderId || undefined,
      })
      .then((res) => {
        if (!isMounted) return;
        clusterSynthesisCache.set(cacheKey, res);
        setFetchedData(res);
      })
      .catch((err) => {
        if (!isMounted) return;
        console.error("Failed to generate cluster synthesis dossier:", err);
        setIsError(true);
      })
      .finally(() => {
        if (isMounted) setIsLoading(false);
      });

    return () => {
      isMounted = false;
    };
  }, [isOpen, propsData, cacheKey, activeClusterId, activeTopic, documentIds, folderId]);

  // Guard against stale fetchedData from a previously viewed cluster during switching
  const dossier =
    propsData ||
    (fetchedData && (!activeClusterId || fetchedData.cluster_id === activeClusterId)
      ? fetchedData
      : null);

  const handleCopy = async () => {
    if (!dossier) return;

    let markdown = `${dossier.synthesis_narrative_markdown || ""}\n\n`;

    if (dossier.trade_off_matrix && dossier.trade_off_matrix.length > 0) {
      markdown += `## Comparative Trade-Off Matrix\n\n`;
      markdown += `| Paper | Year | Core Mechanism | Primary Advantage | Major Limitation |\n`;
      markdown += `| --- | --- | --- | --- | --- |\n`;
      for (const item of dossier.trade_off_matrix) {
        markdown += `| ${item.paper_title} | ${item.year ?? ""} | ${item.core_mechanism} | ${item.primary_advantage} | ${item.major_limitation} |\n`;
      }
      markdown += `\n`;
    }

    if (dossier.open_frontiers && dossier.open_frontiers.length > 0) {
      markdown += `## Open Research Frontiers & Bottlenecks\n\n`;
      for (const frontier of dossier.open_frontiers) {
        markdown += `- ${frontier}\n`;
      }
    }

    try {
      if (navigator?.clipboard?.writeText) {
        await navigator.clipboard.writeText(markdown.trim());
      }
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (err) {
      console.warn("Failed to copy to clipboard:", err);
    }
  };

  if (!isOpen) return null;

  return (
    <aside
      aria-label="Living Synthesis Dossier Panel"
      className={cn(
        "w-[560px] max-w-full h-full flex flex-col bg-[#0f0e0d] text-[#f4f1ea] border-l border-[#282522] shadow-2xl z-30 font-sans select-text overflow-hidden transition-all duration-300",
        className
      )}
    >
      {/* 1. Header Toolbar */}
      <header className="px-5 py-4 border-b border-[#282522] bg-[#181614] flex items-start justify-between gap-3 shrink-0">
        <div className="space-y-1.5 flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-mono uppercase tracking-wider font-semibold bg-[#d97706]/15 text-[#f59e0b] border border-[#d97706]/30">
              <Sparkles className="w-3 h-3" />
              Living Synthesis Dossier
            </span>
            <span className="text-[11px] font-mono text-zinc-400 bg-zinc-800 px-2 py-0.5 rounded border border-zinc-700">
              {dossier?.cluster_id || activeClusterId}
            </span>
          </div>

          <h2
            title={dossier?.topic_name || activeTopic}
            className="text-lg font-serif font-bold text-[#f4f1ea] leading-snug line-clamp-2"
          >
            {dossier?.topic_name || activeTopic}
          </h2>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            onClick={handleCopy}
            disabled={!dossier}
            aria-label="Copy Academic Synthesis (LaTeX / Markdown)"
            className={cn(
              "px-2.5 py-1.5 rounded-lg border text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer",
              copied
                ? "bg-emerald-950/40 border-emerald-500/50 text-emerald-300"
                : "bg-zinc-800 hover:bg-zinc-700 border-zinc-700 text-zinc-200 hover:text-white"
            )}
            title="Copy academic review snippet with KaTeX formulas and matrix"
          >
            {copied ? (
              <>
                <Check className="w-3.5 h-3.5 text-emerald-400" />
                <span>Copied!</span>
              </>
            ) : (
              <>
                <Copy className="w-3.5 h-3.5 text-zinc-400" />
                <span className="hidden sm:inline">Copy Academic Synthesis</span>
              </>
            )}
          </button>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close dossier panel"
            className="p-1.5 rounded-lg text-zinc-400 hover:text-white hover:bg-zinc-800/80 transition-colors cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      </header>

      {/* 2. Main Content Area */}
      <div className="flex-1 overflow-y-auto p-5 space-y-6 scrollbar-thin scrollbar-thumb-zinc-700">
        {isLoading && (
          <div className="py-20 flex flex-col items-center justify-center space-y-3 text-zinc-400">
            <Loader2 className="w-7 h-7 animate-spin text-[#f59e0b]" />
            <p className="text-xs">Generating living cluster synthesis & trade-off matrix...</p>
          </div>
        )}

        {isError && (
          <div className="p-4 rounded-xl border border-red-500/30 bg-red-950/20 text-red-200 text-xs space-y-2">
            <p className="font-semibold">Failed to synthesize living dossier for this cluster.</p>
            <button
              type="button"
              onClick={() => {
                setIsLoading(true);
                setIsError(false);
                libraryApi
                  .synthesizeCluster({
                    cluster_id: activeClusterId,
                    topic_name: activeTopic,
                    document_ids: documentIds || [],
                    folder_id: folderId || undefined,
                  })
                  .then((res) => {
                    clusterSynthesisCache.set(cacheKey, res);
                    setFetchedData(res);
                  })
                  .catch(() => setIsError(true))
                  .finally(() => setIsLoading(false));
              }}
              className="px-2.5 py-1 rounded bg-red-900/50 hover:bg-red-800/60 border border-red-700 text-red-100 text-[11px] font-medium transition-colors cursor-pointer"
            >
              Retry
            </button>
          </div>
        )}

        {dossier && (
          <>
            {/* Section 1: Narrative Review */}
            <section aria-label="Synthesis Narrative" className="space-y-2">
              <div className="flex items-center gap-1.5 text-zinc-400 font-mono text-[11px] uppercase tracking-wider pb-1 border-b border-[#24211e]">
                <BookOpen className="w-3.5 h-3.5 text-[#f59e0b]" />
                <span>Synthesis Literature Review</span>
              </div>
              <div className="pt-2 text-zinc-200 text-xs leading-relaxed">
                <AcademicMarkdownRenderer
                  content={dossier.synthesis_narrative_markdown || ""}
                />
              </div>
            </section>

            {/* Section 2: Comparative Trade-Off Matrix */}
            <section aria-label="Comparative Trade-Off Matrix" className="space-y-2.5">
              <div className="flex items-center gap-1.5 text-zinc-400 font-mono text-[11px] uppercase tracking-wider pb-1 border-b border-[#24211e]">
                <TableIcon className="w-3.5 h-3.5 text-[#f59e0b]" />
                <span>Comparative Trade-Off Matrix</span>
              </div>
              <TradeOffMatrixTable
                matrix={dossier.trade_off_matrix}
                onSelectPaperTitle={onSelectPaperTitle}
              />
            </section>

            {/* Section 3: Open Frontiers & Bottlenecks */}
            {dossier.open_frontiers && dossier.open_frontiers.length > 0 && (
              <section aria-label="Open Frontiers" className="space-y-2.5">
                <div className="flex items-center gap-1.5 text-zinc-400 font-mono text-[11px] uppercase tracking-wider pb-1 border-b border-[#24211e]">
                  <Compass className="w-3.5 h-3.5 text-amber-400" />
                  <span>Open Frontiers & Unresolved Bottlenecks ({dossier.open_frontiers.length})</span>
                </div>
                <div className="space-y-2">
                  {dossier.open_frontiers.map((frontier, idx) => (
                    <div
                      key={idx}
                      className="p-3 rounded-xl border border-amber-500/20 bg-amber-950/10 text-xs text-zinc-200 leading-snug flex items-start gap-2.5"
                    >
                      <span className="w-1.5 h-1.5 rounded-full bg-amber-400 mt-1.5 shrink-0" />
                      <span>{frontier}</span>
                    </div>
                  ))}
                </div>
              </section>
            )}
          </>
        )}
      </div>
    </aside>
  );
}
