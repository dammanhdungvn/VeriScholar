import { useState, useEffect } from "react";
import { X, ArrowRightLeft, ExternalLink } from "lucide-react";
import { MathRenderer } from "@/components/shared/MathRenderer";
import type { WikiPageItem } from "@/features/library/types";

export interface PaperComparisonModalProps {
  isOpen: boolean;
  onClose: () => void;
  basePaper: WikiPageItem;
  allPages: WikiPageItem[];
  onSelectSlug?: (slug: string) => void;
}

export function PaperComparisonModal({
  isOpen,
  onClose,
  basePaper,
  allPages,
  onSelectSlug,
}: PaperComparisonModalProps) {
  // Candidate papers to compare against
  const candidatePapers = allPages.filter(
    (p) => p.id !== basePaper.id && (p.page_type === "paper" || p.page_type === "method" || p.yaml_metadata?.authors)
  );

  const [compareSlug, setCompareSlug] = useState<string>(() => {
    return candidatePapers.length > 0 ? candidatePapers[0].slug : "";
  });

  useEffect(() => {
    if (candidatePapers.length > 0 && !candidatePapers.some((p) => p.slug === compareSlug)) {
      setCompareSlug(candidatePapers[0].slug);
    }
  }, [candidatePapers, compareSlug]);

  // Listen for Escape key
  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const comparePaper = candidatePapers.find((p) => p.slug === compareSlug) || candidatePapers[0];

  const getMetadata = (p?: WikiPageItem) => {
    if (!p) return {};
    return p.yaml_metadata || {};
  };

  const baseMeta = getMetadata(basePaper);
  const compMeta = getMetadata(comparePaper);

  const baseFormula =
    (baseMeta.formulas as any[])?.[0]?.latex ||
    (baseMeta.latex as string) ||
    "";
  const compFormula =
    (compMeta.formulas as any[])?.[0]?.latex ||
    (compMeta.latex as string) ||
    "";

  const baseComplexity =
    (baseMeta.complexity as string) ||
    (baseMeta.computational_complexity as string) ||
    "Unspecified";
  const compComplexity =
    (compMeta.complexity as string) ||
    (compMeta.computational_complexity as string) ||
    "Unspecified";

  const baseBreakthrough =
    (baseMeta.breakthrough as string) ||
    (baseMeta.contribution as string) ||
    basePaper.summary ||
    "Primary Academic Breakthrough";
  const compBreakthrough =
    (compMeta.breakthrough as string) ||
    (compMeta.contribution as string) ||
    comparePaper?.summary ||
    "Academic Breakthrough";

  const baseLimitation =
    (baseMeta.limitation as string) ||
    (baseMeta.limitations as string) ||
    "No documented limitations";
  const compLimitation =
    (compMeta.limitation as string) ||
    (compMeta.limitations as string) ||
    "No documented limitations";

  const baseBenchmarks = (baseMeta.benchmarks as any[]) || [];
  const compBenchmarks = (compMeta.benchmarks as any[]) || [];

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="comparison-dialog-title"
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-xs animate-in fade-in duration-150"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="w-full max-w-4xl max-h-[90vh] bg-[#fdfcf9] dark:bg-[#1a1916] rounded-2xl border border-[#e8e4dc] dark:border-[#2e2b26] shadow-2xl flex flex-col overflow-hidden animate-in zoom-in-95 duration-150">
        {/* Header */}
        <div className="px-6 py-4 border-b border-[#ece8df] dark:border-[#2a2824] flex items-center justify-between bg-[#f8f6f0] dark:bg-[#1f1e1a]">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-[#c15f3e]/10 text-[#c15f3e] flex items-center justify-center">
              <ArrowRightLeft className="w-4 h-4" />
            </div>
            <div>
              <h2
                id="comparison-dialog-title"
                className="font-serif font-bold text-base text-ink dark:text-zinc-100"
              >
                Paper Comparison & Cross-Analysis
              </h2>
              <p className="text-xs text-muted">
                Direct comparative analysis of mathematical formulations, computational complexity, and breakthroughs
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="p-1.5 rounded-lg text-muted hover:text-ink hover:bg-black/5 dark:hover:bg-white/5 transition-colors cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Paper selector row */}
        <div className="px-6 py-3 border-b border-[#ece8df] dark:border-[#2a2824] bg-white dark:bg-[#161513] flex items-center justify-between gap-4">
          <div className="flex-1 text-xs">
            <span className="text-muted font-medium mr-1.5">Current Paper:</span>
            <span className="font-semibold text-ink dark:text-zinc-200">
              {basePaper.title}
            </span>
          </div>

          <div className="flex items-center gap-2">
            <label htmlFor="compare-paper-select" className="text-xs text-muted font-medium">
              Compare with:
            </label>
            <select
              id="compare-paper-select"
              data-testid="compare-paper-select"
              value={comparePaper?.slug || ""}
              onChange={(e) => setCompareSlug(e.target.value)}
              className="h-8 px-2.5 rounded-lg border border-[#e2dcd2] dark:border-[#322f2a] bg-white dark:bg-[#201e1a] text-xs text-ink dark:text-zinc-200 outline-none focus:border-[#c15f3e] cursor-pointer"
            >
              {candidatePapers.map((p) => (
                <option key={p.id} value={p.slug}>
                  {p.title}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Content Body: Side by side columns */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {/* Comparison Grid */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {/* Column 1: Base Paper */}
            <div className="p-4 rounded-xl bg-white dark:bg-[#201e1a] border border-[#e8e4dc] dark:border-[#2e2b26] space-y-4">
              <div className="pb-3 border-b border-[#ece8df] dark:border-[#2a2824]">
                <span className="px-2 py-0.5 rounded text-[10px] font-mono uppercase bg-[#c15f3e]/10 text-[#c15f3e] font-semibold">
                  {basePaper.page_type}
                </span>
                <h3 className="font-serif font-bold text-sm text-ink dark:text-zinc-100 mt-1">
                  {basePaper.title}
                </h3>
                {Array.isArray(baseMeta.authors) && (
                  <p className="text-[11px] text-muted mt-0.5">
                    {(baseMeta.authors as string[]).join(", ")} {baseMeta.year ? `(${baseMeta.year})` : ""}
                  </p>
                )}
              </div>

              {/* Core Formula */}
              <div className="space-y-1">
                <h4 className="text-xs font-semibold text-muted uppercase tracking-wider">
                  Core Formulation
                </h4>
                {baseFormula ? (
                  <div className="p-2.5 rounded-lg bg-[#fbf9f5] dark:bg-[#171614] border border-[#ece8df] dark:border-[#2a2824] overflow-x-auto text-xs">
                    <MathRenderer math={baseFormula} block />
                  </div>
                ) : (
                  <p className="text-xs text-muted italic">No formal mathematical formulation</p>
                )}
              </div>

              {/* Computational Complexity */}
              <div className="space-y-1">
                <h4 className="text-xs font-semibold text-muted uppercase tracking-wider">
                  Computational Complexity
                </h4>
                <p className="text-xs font-mono font-medium text-ink dark:text-zinc-200 bg-[#f5f1e9] dark:bg-[#1a1916] px-2 py-1 rounded inline-block">
                  {baseComplexity}
                </p>
              </div>

              {/* Breakthrough */}
              <div className="space-y-1">
                <h4 className="text-xs font-semibold text-muted uppercase tracking-wider">
                  Breakthroughs
                </h4>
                <p className="text-xs text-ink dark:text-zinc-200 leading-relaxed">
                  {baseBreakthrough}
                </p>
              </div>

              {/* Limitation */}
              <div className="space-y-1">
                <h4 className="text-xs font-semibold text-muted uppercase tracking-wider">
                  Limitations
                </h4>
                <p className="text-xs text-muted leading-relaxed">
                  {baseLimitation}
                </p>
              </div>

              {/* Benchmarks */}
              <div className="space-y-1">
                <h4 className="text-xs font-semibold text-muted uppercase tracking-wider">
                  Empirical Benchmarks
                </h4>
                {baseBenchmarks.length > 0 ? (
                  <ul className="text-xs space-y-1 text-ink dark:text-zinc-200">
                    {baseBenchmarks.map((b, idx) => (
                      <li key={idx} className="flex justify-between border-b border-[#f2eee6] dark:border-[#252320] pb-1">
                        <span className="text-muted">{b.dataset}:</span>
                        <span className="font-semibold">{b.metric} {b.value}{b.unit ? ` (${b.unit})` : ""}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-xs text-muted italic">No benchmarks recorded</p>
                )}
              </div>
            </div>

            {/* Column 2: Compare Paper */}
            {comparePaper ? (
              <div className="p-4 rounded-xl bg-white dark:bg-[#201e1a] border border-[#e8e4dc] dark:border-[#2e2b26] space-y-4">
                <div className="pb-3 border-b border-[#ece8df] dark:border-[#2a2824]">
                  <div className="flex items-center justify-between">
                    <span className="px-2 py-0.5 rounded text-[10px] font-mono uppercase bg-[#c15f3e]/10 text-[#c15f3e] font-semibold">
                      {comparePaper.page_type}
                    </span>
                    {onSelectSlug && (
                      <button
                        type="button"
                        onClick={() => {
                          onSelectSlug(comparePaper.slug);
                          onClose();
                        }}
                        className="text-[11px] text-[#c15f3e] hover:underline flex items-center gap-1 cursor-pointer"
                      >
                        <span>Open Wiki</span>
                        <ExternalLink className="w-3 h-3" />
                      </button>
                    )}
                  </div>
                  <h3 className="font-serif font-bold text-sm text-ink dark:text-zinc-100 mt-1">
                    {comparePaper.title}
                  </h3>
                  {Array.isArray(compMeta.authors) && (
                    <p className="text-[11px] text-muted mt-0.5">
                      {(compMeta.authors as string[]).join(", ")} {compMeta.year ? `(${compMeta.year})` : ""}
                    </p>
                  )}
                </div>

                {/* Core Formula */}
                <div className="space-y-1">
                  <h4 className="text-xs font-semibold text-muted uppercase tracking-wider">
                    Core Formulation
                  </h4>
                  {compFormula ? (
                    <div className="p-2.5 rounded-lg bg-[#fbf9f5] dark:bg-[#171614] border border-[#ece8df] dark:border-[#2a2824] overflow-x-auto text-xs">
                      <MathRenderer math={compFormula} block />
                    </div>
                  ) : (
                    <p className="text-xs text-muted italic">No formal mathematical formulation</p>
                  )}
                </div>

                {/* Computational Complexity */}
                <div className="space-y-1">
                  <h4 className="text-xs font-semibold text-muted uppercase tracking-wider">
                    Computational Complexity
                  </h4>
                  <p className="text-xs font-mono font-medium text-ink dark:text-zinc-200 bg-[#f5f1e9] dark:bg-[#1a1916] px-2 py-1 rounded inline-block">
                    {compComplexity}
                  </p>
                </div>

                {/* Breakthrough */}
                <div className="space-y-1">
                  <h4 className="text-xs font-semibold text-muted uppercase tracking-wider">
                    Breakthroughs
                  </h4>
                  <p className="text-xs text-ink dark:text-zinc-200 leading-relaxed">
                    {compBreakthrough}
                  </p>
                </div>

                {/* Limitation */}
                <div className="space-y-1">
                  <h4 className="text-xs font-semibold text-muted uppercase tracking-wider">
                    Limitations
                  </h4>
                  <p className="text-xs text-muted leading-relaxed">
                    {compLimitation}
                  </p>
                </div>

                {/* Benchmarks */}
                <div className="space-y-1">
                  <h4 className="text-xs font-semibold text-muted uppercase tracking-wider">
                    Empirical Benchmarks
                  </h4>
                  {compBenchmarks.length > 0 ? (
                    <ul className="text-xs space-y-1 text-ink dark:text-zinc-200">
                      {compBenchmarks.map((b, idx) => (
                        <li key={idx} className="flex justify-between border-b border-[#f2eee6] dark:border-[#252320] pb-1">
                          <span className="text-muted">{b.dataset}:</span>
                          <span className="font-semibold">{b.metric} {b.value}{b.unit ? ` (${b.unit})` : ""}</span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-xs text-muted italic">No benchmarks recorded</p>
                  )}
                </div>
              </div>
            ) : (
              <div className="p-8 text-center text-xs text-muted flex items-center justify-center">
                No comparable papers found.
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
