import { useMemo, useState, useEffect } from "react";
import {
  X,
  BookOpen,
  Sparkles,
  Layers,
  Zap,
  AlertTriangle,
  ArrowRight,
  GitFork,
  ArrowUpRight,
  ArrowDownLeft,
  Calendar,
  PenTool,
  Quote,
  Loader2,
} from "lucide-react";
import { libraryApi } from "../api/libraryApi";
import type { TechnicalDeltaResponse } from "../types";
import { cn } from "@/lib/utils";

export interface PaperDeltaDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  documentId?: string | null;
  data?: TechnicalDeltaResponse | null;
  citationsCount?: number;
  onOpenReader?: (docId: string) => void;
  onOpenStudio?: (docId: string) => void;
  onOpenDossier?: (docId: string, title?: string) => void;
  onSelectPaper?: (paperId: string) => void;
  className?: string;
}

// Module-level cache for instant 3-second technical delta lookups
const technicalDeltaCache = new Map<string, TechnicalDeltaResponse>();

export function PaperDeltaDrawer({
  isOpen,
  onClose,
  documentId,
  data: propsData,
  citationsCount,
  onOpenReader,
  onOpenStudio,
  onOpenDossier,
  onSelectPaper,
  className,
}: PaperDeltaDrawerProps) {
  const [fetchedData, setFetchedData] = useState<TechnicalDeltaResponse | null>(() => {
    if (documentId && technicalDeltaCache.has(documentId)) {
      return technicalDeltaCache.get(documentId)!;
    }
    return null;
  });
  const [isLoading, setIsLoading] = useState(false);
  const [isError, setIsError] = useState(false);

  useEffect(() => {
    if (!isOpen || propsData || !documentId) {
      return;
    }

    if (technicalDeltaCache.has(documentId)) {
      setFetchedData(technicalDeltaCache.get(documentId)!);
      return;
    }

    setFetchedData(null);
    let isMounted = true;
    setIsLoading(true);
    setIsError(false);

    libraryApi
      .getTechnicalDelta(documentId)
      .then((res) => {
        if (!isMounted) return;
        technicalDeltaCache.set(documentId, res);
        setFetchedData(res);
      })
      .catch((err) => {
        if (!isMounted) return;
        console.error("Failed to fetch technical delta:", err);
        setIsError(true);
      })
      .finally(() => {
        if (isMounted) setIsLoading(false);
      });

    return () => {
      isMounted = false;
    };
  }, [isOpen, propsData, documentId]);

  // Guard against stale fetchedData from a previously viewed paper during switching
  const deltaData =
    propsData ||
    (fetchedData && (!documentId || fetchedData.document_id === documentId)
      ? fetchedData
      : null);

  const authorsString = useMemo(() => {
    if (!deltaData?.authors || deltaData.authors.length === 0) return null;
    return deltaData.authors.join(", ");
  }, [deltaData?.authors]);

  if (!isOpen) return null;

  const activeDocId = deltaData?.document_id || documentId || "";
  const activeTitle = deltaData?.title || "Academic Paper";

  return (
    <aside
      aria-label="3-Second Technical Delta Drawer"
      className={cn(
        "w-[440px] max-w-full h-full flex flex-col bg-[#0f0e0d] text-[#f4f1ea] border-l border-[#282522] shadow-2xl z-30 font-sans select-text overflow-hidden transition-all duration-300",
        className
      )}
    >
      {/* 1. Header Toolbar */}
      <header className="px-5 py-4 border-b border-[#282522] bg-[#181614] flex items-start justify-between gap-3 shrink-0">
        <div className="space-y-1.5 flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-mono uppercase tracking-wider font-semibold bg-[#f59e0b]/15 text-[#f59e0b] border border-[#f59e0b]/30">
              <Zap className="w-3 h-3" />
              Technical Delta
            </span>
            {deltaData?.publication_year && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-mono bg-zinc-800 text-zinc-300 border border-zinc-700">
                <Calendar className="w-3 h-3 text-zinc-400" />
                {deltaData.publication_year}
              </span>
            )}
            {typeof citationsCount === "number" && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-mono bg-zinc-800 text-zinc-300 border border-zinc-700">
                <Quote className="w-3 h-3 text-zinc-400" />
                {citationsCount} citations
              </span>
            )}
          </div>

          <h2
            title={activeTitle}
            className="text-base font-serif font-bold text-[#f4f1ea] leading-snug line-clamp-2"
          >
            {activeTitle}
          </h2>

          {authorsString && (
            <p className="text-xs text-zinc-400 font-sans line-clamp-1" title={authorsString}>
              {authorsString}
            </p>
          )}
        </div>

        <button
          type="button"
          onClick={onClose}
          aria-label="Close drawer"
          className="p-1.5 rounded-lg text-zinc-400 hover:text-white hover:bg-zinc-800/80 transition-colors cursor-pointer shrink-0"
        >
          <X className="w-4 h-4" />
        </button>
      </header>

      {/* 2. Main Body Content */}
      <div className="flex-1 overflow-y-auto p-5 space-y-4 scrollbar-thin scrollbar-thumb-zinc-700">
        {isLoading && (
          <div className="py-16 flex flex-col items-center justify-center space-y-3 text-zinc-400">
            <Loader2 className="w-6 h-6 animate-spin text-[#f59e0b]" />
            <p className="text-xs">Extracting 3-second technical delta...</p>
          </div>
        )}

        {isError && (
          <div className="p-4 rounded-xl border border-red-500/30 bg-red-950/20 text-red-200 text-xs space-y-2">
            <p className="font-semibold">Failed to load technical delta for this paper.</p>
            <button
              type="button"
              onClick={() => {
                if (documentId) {
                  setIsLoading(true);
                  setIsError(false);
                  libraryApi
                    .getTechnicalDelta(documentId)
                    .then((res) => {
                      technicalDeltaCache.set(documentId, res);
                      setFetchedData(res);
                    })
                    .catch(() => setIsError(true))
                    .finally(() => setIsLoading(false));
                }
              }}
              className="px-2.5 py-1 rounded bg-red-900/50 hover:bg-red-800/60 border border-red-700 text-red-100 text-[11px] font-medium transition-colors cursor-pointer"
            >
              Retry
            </button>
          </div>
        )}

        {deltaData && deltaData.technical_delta && (
          <>
            {/* Card 1: Inherited Foundation (Blue) */}
            <section
              aria-label="Inherited Foundation Card"
              className="p-4 rounded-xl border border-sky-500/30 bg-gradient-to-br from-sky-950/30 to-[#121110] space-y-2 shadow-xs transition-colors hover:border-sky-500/50"
            >
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-1.5 text-sky-400">
                  <Layers className="w-4 h-4" />
                  <span className="text-xs font-semibold uppercase tracking-wider">
                    Inherited Foundation
                  </span>
                </div>
                <span className="text-[10px] text-sky-400/70 font-mono">Baseline / Theory</span>
              </div>
              <p className="text-xs text-zinc-200 leading-relaxed font-sans">
                {deltaData.technical_delta.inherited_foundation}
              </p>
            </section>

            {/* Card 2: Breakthrough Delta (Green / Emerald) */}
            <section
              aria-label="Breakthrough Delta Card"
              className="p-4 rounded-xl border border-emerald-500/30 bg-gradient-to-br from-emerald-950/30 to-[#121110] space-y-2 shadow-xs transition-colors hover:border-emerald-500/50"
            >
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-1.5 text-emerald-400">
                  <Zap className="w-4 h-4" />
                  <span className="text-xs font-semibold uppercase tracking-wider">
                    Breakthrough Delta
                  </span>
                </div>
                <span className="text-[10px] text-emerald-400/70 font-mono">Architectural Deviation</span>
              </div>
              <p className="text-xs text-zinc-200 leading-relaxed font-sans">
                {deltaData.technical_delta.breakthrough_delta}
              </p>
            </section>

            {/* Card 3: Unsolved Vulnerability (Amber / Orange) */}
            <section
              aria-label="Unsolved Vulnerability Card"
              className="p-4 rounded-xl border border-amber-500/30 bg-gradient-to-br from-amber-950/30 to-[#121110] space-y-2 shadow-xs transition-colors hover:border-amber-500/50"
            >
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-1.5 text-amber-400">
                  <AlertTriangle className="w-4 h-4" />
                  <span className="text-xs font-semibold uppercase tracking-wider">
                    Unsolved Vulnerability
                  </span>
                </div>
                <span className="text-[10px] text-amber-400/70 font-mono">Open Limitation</span>
              </div>
              <p className="text-xs text-zinc-200 leading-relaxed font-sans">
                {deltaData.technical_delta.unsolved_bottleneck}
              </p>
            </section>

            {/* 1-Hop Epistemic Lineage */}
            {((deltaData.ancestors && deltaData.ancestors.length > 0) ||
              (deltaData.descendants && deltaData.descendants.length > 0)) && (
              <div className="pt-2 space-y-3">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400 flex items-center gap-1.5">
                  <GitFork className="w-3.5 h-3.5 text-[#f59e0b]" />
                  1-Hop Epistemic Lineage
                </h3>

                {/* Inbound Ancestors */}
                {deltaData.ancestors && deltaData.ancestors.length > 0 && (
                  <div className="space-y-1.5">
                    <span className="text-[10px] uppercase font-mono text-sky-400 font-semibold flex items-center gap-1">
                      <ArrowDownLeft className="w-3 h-3" />
                      Ancestors (Built Upon)
                    </span>
                    <div className="space-y-1">
                      {deltaData.ancestors.map((anc) => (
                        <button
                          key={anc.id}
                          type="button"
                          onClick={() => onSelectPaper?.(anc.id)}
                          className="w-full text-left p-2 rounded-lg bg-[#181614] border border-sky-500/20 hover:border-sky-500/40 text-xs transition-colors flex items-center justify-between gap-2 group cursor-pointer"
                        >
                          <span className="truncate text-zinc-200 group-hover:text-sky-300">
                            {anc.title}
                          </span>
                          <span className="px-1.5 py-0.5 rounded text-[9px] font-mono uppercase bg-sky-500/20 text-sky-300 shrink-0">
                            {anc.relation}
                          </span>
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {/* Outbound Descendants */}
                {deltaData.descendants && deltaData.descendants.length > 0 && (
                  <div className="space-y-1.5">
                    <span className="text-[10px] uppercase font-mono text-teal-400 font-semibold flex items-center gap-1">
                      <ArrowUpRight className="w-3 h-3" />
                      Descendants (Successors)
                    </span>
                    <div className="space-y-1">
                      {deltaData.descendants.map((desc) => (
                        <button
                          key={desc.id}
                          type="button"
                          onClick={() => onSelectPaper?.(desc.id)}
                          className="w-full text-left p-2 rounded-lg bg-[#181614] border border-teal-500/20 hover:border-teal-500/40 text-xs transition-colors flex items-center justify-between gap-2 group cursor-pointer"
                        >
                          <span className="truncate text-zinc-200 group-hover:text-teal-300">
                            {desc.title}
                          </span>
                          <span className="px-1.5 py-0.5 rounded text-[9px] font-mono uppercase bg-teal-500/20 text-teal-300 shrink-0">
                            {desc.relation}
                          </span>
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </>
        )}
      </div>

      {/* 3. Action Toolbar */}
      <footer className="p-4 border-t border-[#282522] bg-[#181614] space-y-2 shrink-0">
        <div className="grid grid-cols-2 gap-2">
          <button
            type="button"
            onClick={() => onOpenReader?.(activeDocId)}
            className="w-full px-3 py-2 rounded-lg bg-zinc-800 hover:bg-zinc-700 border border-zinc-700 text-xs font-medium text-zinc-200 hover:text-white transition-colors cursor-pointer flex items-center justify-center gap-1.5"
            aria-label="Open in Reader"
          >
            <BookOpen className="w-3.5 h-3.5 text-zinc-400" />
            <span>Open in Reader →</span>
          </button>

          <button
            type="button"
            onClick={() => onOpenStudio?.(activeDocId)}
            className="w-full px-3 py-2 rounded-lg bg-zinc-800 hover:bg-zinc-700 border border-zinc-700 text-xs font-medium text-zinc-200 hover:text-white transition-colors cursor-pointer flex items-center justify-center gap-1.5"
            aria-label="Open Studio / Co-Author"
          >
            <PenTool className="w-3.5 h-3.5 text-zinc-400" />
            <span>Open Studio →</span>
          </button>
        </div>

        <button
          type="button"
          onClick={() => onOpenDossier?.(activeDocId, deltaData?.title || undefined)}
          className="w-full px-3 py-2.5 rounded-lg bg-gradient-to-r from-[#d97706] to-[#f59e0b] hover:from-[#b45309] hover:to-[#d97706] text-white text-xs font-semibold shadow-xs transition-all cursor-pointer flex items-center justify-center gap-2"
          aria-label="Synthesize Cluster Dossier"
        >
          <Sparkles className="w-4 h-4 text-white" />
          <span>Synthesize Cluster Dossier</span>
          <ArrowRight className="w-3.5 h-3.5" />
        </button>
      </footer>
    </aside>
  );
}
