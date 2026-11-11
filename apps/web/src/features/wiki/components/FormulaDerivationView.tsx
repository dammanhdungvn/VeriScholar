import {
  Sparkles,
  Network,
  ArrowRight,
  GitFork,
  BookOpen,
} from "lucide-react";
import { MathRenderer } from "@/components/shared/MathRenderer";
import { AcademicMarkdownRenderer } from "@/components/shared/AcademicMarkdownRenderer";
import { useWikiGraphStore } from "../stores/useWikiGraphStore";
import type { WikiPageItem } from "@/features/library/types";

export interface FormulaDerivationViewProps {
  page: WikiPageItem;
  fullPage?: WikiPageItem;
  allPages?: WikiPageItem[];
  onSelectSlug?: (slug: string) => void;
  onOpenOnGraph?: (page: WikiPageItem) => void;
}

export function FormulaDerivationView({
  page,
  fullPage,
  allPages = [],
  onSelectSlug,
  onOpenOnGraph,
}: FormulaDerivationViewProps) {
  const setPendingAssistantPrompt = useWikiGraphStore((s) => s.setPendingAssistantPrompt);

  const meta = page.yaml_metadata || {};
  const latex =
    (meta.latex as string) ||
    ((meta.formulas as any[])?.[0]?.latex as string) ||
    "";
  const vars = (meta.variables as Record<string, string>) || {};
  const prereqSlugs = (meta.prerequisite_slugs as string[]) || [];
  const derivSlugs = (meta.derivative_slugs as string[]) || [];
  const definedInSlugs =
    (meta.defined_in as string[]) ||
    (meta.source_papers as string[]) ||
    [];
  const complexity = (meta.complexity as string) || null;

  const markdownContent =
    fullPage?.markdown_content ||
    page.markdown_content ||
    page.summary ||
    "";

  const resolveTitle = (slug: string) => {
    const found = allPages.find((p) => p.slug === slug);
    return found ? found.title : slug;
  };

  const handleAskAiDerivation = () => {
    const prompt = `Please provide a detailed step-by-step mathematical derivation and theoretical intuition for ${page.title}. Clearly outline foundational assumptions, intermediate algebraic transformations, and the significance of each variable.`;
    setPendingAssistantPrompt(prompt);
  };

  return (
    <article data-testid="formula-derivation-view" className="max-w-4xl mx-auto space-y-6 pb-12">
      {/* 1. Header */}
      <header className="pb-4 border-b border-[#ece8df] dark:border-[#2a2824] space-y-3">
        <div className="flex items-start justify-between gap-4 flex-wrap">
          <div className="space-y-1.5 flex-1 min-w-[280px]">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="px-2 py-0.5 rounded text-[10px] font-mono uppercase bg-amber-500/10 text-amber-700 dark:text-amber-400 font-semibold">
                {page.page_type}
              </span>
              <span className="text-xs text-muted font-mono">
                [[{page.slug}]]
              </span>
              {complexity && (
                <span className="text-xs font-mono font-medium px-2 py-0.5 rounded bg-black/5 dark:bg-white/5 text-ink dark:text-zinc-200">
                  Complexity: {complexity}
                </span>
              )}
            </div>

            <h1 className="font-serif font-bold text-2xl text-[#1a1918] dark:text-[#f4f1ea] leading-tight">
              {page.title}
            </h1>

            {page.summary && (
              <p className="text-xs text-muted leading-relaxed">
                {page.summary}
              </p>
            )}
          </div>

          {/* Actions */}
          <div className="flex items-center gap-2 shrink-0">
            {onOpenOnGraph && (
              <button
                type="button"
                onClick={() => onOpenOnGraph(page)}
                className="px-3 py-1.5 rounded-lg border border-[#e2dcd2] dark:border-[#322f2a] hover:bg-[#f5f2eb] dark:hover:bg-[#282622] text-xs font-medium text-ink dark:text-zinc-200 flex items-center gap-1.5 transition-colors cursor-pointer shadow-2xs"
                title="Open on Knowledge Graph"
              >
                <Network className="w-3.5 h-3.5 text-[#c15f3e]" />
                <span>Open on Graph</span>
              </button>
            )}

            <button
              type="button"
              onClick={handleAskAiDerivation}
              className="px-3 py-1.5 rounded-lg bg-[#c15f3e]/10 text-[#c15f3e] hover:bg-[#c15f3e]/20 border border-[#c15f3e]/30 text-xs font-semibold flex items-center gap-1.5 transition-colors cursor-pointer shadow-2xs"
              title="Ask AI to derive this formula"
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>Ask AI to derive this formula</span>
            </button>
          </div>
        </div>
      </header>

      {/* 2. Hero KaTeX Formula Card */}
      {latex && (
        <section className="p-6 rounded-2xl bg-white dark:bg-[#1a1916] border border-[#e8e4dc] dark:border-[#2e2b26] space-y-3 shadow-2xs text-center">
          <span className="text-[10px] font-mono font-semibold uppercase text-muted tracking-wider block">
            Canonical Formulation
          </span>
          <div className="py-3 px-4 rounded-xl bg-[#fdfcf9] dark:bg-[#201e1a] border border-[#ece8df] dark:border-[#2a2824] overflow-x-auto text-base">
            <MathRenderer math={latex} block />
          </div>
        </section>
      )}

      {/* 3. Variable Glossary */}
      {vars && Object.keys(vars).length > 0 && (
        <section className="p-5 rounded-2xl bg-white dark:bg-[#1a1916] border border-[#e8e4dc] dark:border-[#2e2b26] space-y-3 shadow-2xs">
          <span className="text-[10px] font-mono font-semibold uppercase text-muted tracking-wider block">
            Variable Glossary & Notation
          </span>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
            {Object.entries(vars).map(([sym, desc]) => (
              <div
                key={sym}
                className="p-2.5 rounded-xl bg-[#fbf9f5] dark:bg-[#201e1a] border border-[#ece8df] dark:border-[#2a2824] flex items-center gap-2.5"
              >
                <span className="font-mono font-bold text-[#c15f3e] px-2 py-0.5 rounded bg-white dark:bg-[#262420] border border-[#e2dcd2] dark:border-[#35322c]">
                  {sym}
                </span>
                <span className="text-ink dark:text-zinc-200 truncate">
                  {String(desc)}
                </span>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* 4. Provenance Chain Grid */}
      <section className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {/* Prerequisite Chain */}
        <div className="p-4 rounded-xl bg-white dark:bg-[#1a1916] border border-[#e8e4dc] dark:border-[#2e2b26] space-y-2">
          <div className="flex items-center gap-1.5 text-xs font-semibold text-muted uppercase tracking-wider font-mono">
            <GitFork className="w-3.5 h-3.5 text-amber-500" />
            <span>Theoretical Prerequisites</span>
          </div>
          <div className="space-y-1.5 pt-1">
            {prereqSlugs.length === 0 ? (
              <p className="text-xs text-muted italic">Origin (No prerequisites required)</p>
            ) : (
              prereqSlugs.map((slug) => {
                const title = resolveTitle(slug);
                return (
                  <button
                    key={slug}
                    type="button"
                    onClick={() => onSelectSlug?.(slug)}
                    className="w-full text-left p-2 rounded-lg bg-[#fbf9f5] dark:bg-[#201e1a] border border-[#ece8df] dark:border-[#2a2824] hover:border-[#c15f3e] text-xs font-medium text-ink dark:text-zinc-200 transition-colors cursor-pointer truncate block"
                    title={title}
                  >
                    {title}
                  </button>
                );
              })
            )}
          </div>
        </div>

        {/* Downstream Derivatives */}
        <div className="p-4 rounded-xl bg-white dark:bg-[#1a1916] border border-[#e8e4dc] dark:border-[#2e2b26] space-y-2">
          <div className="flex items-center gap-1.5 text-xs font-semibold text-muted uppercase tracking-wider font-mono">
            <ArrowRight className="w-3.5 h-3.5 text-cyan-500" />
            <span>Derived Variants</span>
          </div>
          <div className="space-y-1.5 pt-1">
            {derivSlugs.length === 0 ? (
              <p className="text-xs text-muted italic">No downstream derivations recorded yet</p>
            ) : (
              derivSlugs.map((slug) => {
                const title = resolveTitle(slug);
                return (
                  <button
                    key={slug}
                    type="button"
                    onClick={() => onSelectSlug?.(slug)}
                    className="w-full text-left p-2 rounded-lg bg-[#fbf9f5] dark:bg-[#201e1a] border border-[#ece8df] dark:border-[#2a2824] hover:border-[#c15f3e] text-xs font-medium text-ink dark:text-zinc-200 transition-colors cursor-pointer truncate block"
                    title={title}
                  >
                    {title}
                  </button>
                );
              })
            )}
          </div>
        </div>

        {/* Defining Papers */}
        <div className="p-4 rounded-xl bg-white dark:bg-[#1a1916] border border-[#e8e4dc] dark:border-[#2e2b26] space-y-2">
          <div className="flex items-center gap-1.5 text-xs font-semibold text-muted uppercase tracking-wider font-mono">
            <BookOpen className="w-3.5 h-3.5 text-[#c15f3e]" />
            <span>Proposed in Paper</span>
          </div>
          <div className="space-y-1.5 pt-1">
            {definedInSlugs.length === 0 ? (
              <p className="text-xs text-muted italic">Independent Mathematical Formulation</p>
            ) : (
              definedInSlugs.map((slug) => {
                const title = resolveTitle(slug);
                return (
                  <button
                    key={slug}
                    type="button"
                    onClick={() => onSelectSlug?.(slug)}
                    className="w-full text-left p-2 rounded-lg bg-[#fbf9f5] dark:bg-[#201e1a] border border-[#ece8df] dark:border-[#2a2824] hover:border-[#c15f3e] text-xs font-medium text-ink dark:text-zinc-200 transition-colors cursor-pointer truncate block"
                    title={title}
                  >
                    {title}
                  </button>
                );
              })
            )}
          </div>
        </div>
      </section>

      {/* 5. Markdown Content */}
      <section className="pt-2 text-ink dark:text-zinc-100 text-sm leading-relaxed">
        <AcademicMarkdownRenderer content={markdownContent} />
      </section>
    </article>
  );
}
