import { useState } from "react";
import {
  Network,
  ArrowRightLeft,
  Sparkles,
  ArrowRight,
  Calendar,
  Users,
  Award,
} from "lucide-react";
import { MathRenderer } from "@/components/shared/MathRenderer";
import { AcademicMarkdownRenderer, sanitizeFrontmatter } from "@/components/shared/AcademicMarkdownRenderer";
import { MiniEgoGraph } from "./MiniEgoGraph";
import { PaperComparisonModal } from "./PaperComparisonModal";
import { useWikiGraphStore } from "../stores/useWikiGraphStore";
import type { WikiPageItem } from "@/features/library/types";

export interface PaperLineageDossierProps {
  page: WikiPageItem;
  fullPage?: WikiPageItem;
  allPages?: WikiPageItem[];
  onSelectSlug?: (slug: string) => void;
  onOpenOnGraph?: (page: WikiPageItem) => void;
}

export function PaperLineageDossier({
  page,
  fullPage,
  allPages = [],
  onSelectSlug,
  onOpenOnGraph,
}: PaperLineageDossierProps) {
  const [isCompareModalOpen, setIsCompareModalOpen] = useState(false);
  const setPendingAssistantPrompt = useWikiGraphStore((s) => s.setPendingAssistantPrompt);

  const meta = page.yaml_metadata || {};
  const authors = (meta.authors as string[]) || [];
  const year = (meta.year as number) || null;
  const citationsCount = (meta.citations_count as number) || (meta.citation_count as number) || null;
  const prereqSlugs = (meta.prerequisite_slugs as string[]) || [];
  const derivSlugs = (meta.derivative_slugs as string[]) || [];
  const formulas = (meta.formulas as any[]) || [];
  const benchmarks = (meta.benchmarks as any[]) || [];
  const breakthrough = typeof meta.breakthrough === "string" ? meta.breakthrough : null;

  const markdownContent = sanitizeFrontmatter(
    fullPage?.markdown_content ||
    page.markdown_content ||
    page.summary ||
    ""
  );

  // Resolve title from slug
  const resolveTitle = (slug: string) => {
    const found = allPages.find((p) => p.slug === slug);
    return found ? found.title : slug;
  };

  const handleAskAiPrereq = (formulaName: string, prereqName?: string) => {
    const pName = prereqName || prereqSlugs[0] || "theoretical prerequisite";
    const prompt = `Please explain in detail the transition step from prerequisite (${pName}) to formula (${formulaName}) in paper "${page.title}". Analyze mathematical intuition and why this step overcomes the previous limitation.`;
    setPendingAssistantPrompt(prompt);
  };

  return (
    <article data-testid="paper-lineage-dossier" className="max-w-4xl mx-auto space-y-6 pb-12">
      {/* 1. Header with Title, Authors, Year, badges, and Action Buttons */}
      <header className="pb-4 border-b border-[#ece8df] dark:border-[#2a2824] space-y-3">
        <div className="flex items-start justify-between gap-4 flex-wrap">
          <div className="space-y-1.5 flex-1 min-w-[280px]">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="px-2 py-0.5 rounded text-[10px] font-mono uppercase bg-[#c15f3e]/10 text-[#c15f3e] font-semibold">
                {page.page_type}
              </span>
              <span className="text-xs text-muted font-mono">
                {page.slug}
              </span>
              {citationsCount !== null && (
                <span className="inline-flex items-center gap-1 text-[11px] text-muted font-mono bg-black/5 dark:bg-white/5 px-2 py-0.5 rounded">
                  <Award className="w-3 h-3 text-amber-500" />
                  <span>{citationsCount.toLocaleString()} trích dẫn</span>
                </span>
              )}
            </div>

            <h1 className="font-serif font-bold text-2xl text-[#1a1918] dark:text-[#f4f1ea] leading-tight">
              {page.title}
            </h1>

            {(authors.length > 0 || year) && (
              <div className="flex items-center gap-3 text-xs text-muted flex-wrap">
                {authors.length > 0 && (
                  <span className="flex items-center gap-1">
                    <Users className="w-3.5 h-3.5 text-muted" />
                    <span>{authors.join(", ")}</span>
                  </span>
                )}
                {year && (
                  <span className="flex items-center gap-1 font-mono">
                    <Calendar className="w-3.5 h-3.5 text-muted" />
                    <span>{year}</span>
                  </span>
                )}
              </div>
            )}
          </div>

          {/* Quick Action Buttons */}
          <div className="flex items-center gap-2 shrink-0">
            {onOpenOnGraph && (
              <button
                type="button"
                onClick={() => onOpenOnGraph(page)}
                className="px-3 py-1.5 rounded-lg border border-[#e2dcd2] dark:border-[#322f2a] hover:bg-[#f5f2eb] dark:hover:bg-[#282622] text-xs font-medium text-ink dark:text-zinc-200 flex items-center gap-1.5 transition-colors cursor-pointer shadow-2xs"
                title="Xem trên Đồ thị Tri thức"
              >
                <Network className="w-3.5 h-3.5 text-[#c15f3e]" />
                <span>Xem trên Đồ thị</span>
              </button>
            )}

            <button
              type="button"
              onClick={() => setIsCompareModalOpen(true)}
              className="px-3 py-1.5 rounded-lg border border-[#c15f3e]/30 bg-[#c15f3e]/10 hover:bg-[#c15f3e]/20 text-[#c15f3e] text-xs font-semibold flex items-center gap-1.5 transition-colors cursor-pointer shadow-2xs"
              title="Đối chiếu với bài báo khác"
            >
              <ArrowRightLeft className="w-3.5 h-3.5" />
              <span>Đối chiếu Bài báo</span>
            </button>
          </div>
        </div>
      </header>

      {/* 2. Evolution Ribbon (Clean Academic Breadcrumb Flow) */}
      <nav
        data-testid="evolution-ribbon"
        aria-label="Tiến trình học thuật"
        className="p-4 rounded-2xl bg-white dark:bg-[#1a1916] border border-[#e8e4dc] dark:border-[#2e2b26] space-y-2.5 shadow-2xs"
      >
        <div className="flex items-center justify-between text-[11px] text-muted">
          <span className="font-semibold tracking-wider font-mono uppercase flex items-center gap-1.5 text-muted">
            <Sparkles className="w-3.5 h-3.5 text-[#c15f3e]" />
            <span>Tiến trình Kế thừa & Phát triển Tri thức</span>
          </span>
          <span className="text-[10px] text-muted italic hidden sm:inline">
            Nhấn vào liên kết để chuyển đến bài báo liên quan
          </span>
        </div>

        <div className="flex items-center gap-2 overflow-x-auto py-1 scrollbar-thin text-xs">
          {/* 1. Prerequisites (Kế thừa từ) */}
          <div className="flex items-center gap-1.5 shrink-0 bg-[#fbf9f5] dark:bg-[#201e1a] p-2 rounded-xl border border-[#ece8df] dark:border-[#2a2824]">
            <span className="text-[10px] font-semibold font-mono uppercase text-muted tracking-wider px-1">
              Kế thừa từ:
            </span>
            {prereqSlugs.length === 0 ? (
              <span className="text-xs text-muted/70 italic px-1.5 py-0.5 rounded bg-black/3 dark:bg-white/3">
                Gốc nghiên cứu
              </span>
            ) : (
              prereqSlugs.map((slug) => {
                const title = resolveTitle(slug);
                return (
                  <button
                    key={slug}
                    type="button"
                    onClick={() => onSelectSlug?.(slug)}
                    className="px-2.5 py-1 rounded-lg bg-white dark:bg-[#282622] border border-[#e2dcd2] dark:border-[#38352f] text-xs text-ink dark:text-zinc-200 hover:border-[#c15f3e] hover:text-[#c15f3e] font-medium transition-colors cursor-pointer shadow-2xs truncate max-w-[160px]"
                    title={`Chuyển đến: ${title}`}
                  >
                    {title}
                  </button>
                );
              })
            )}
          </div>

          {/* Arrow */}
          <ArrowRight className="w-3.5 h-3.5 text-muted/60 shrink-0" />

          {/* 2. Current Paper (Bài viết trọng tâm) */}
          <div className="flex items-center gap-1.5 shrink-0 bg-[#c15f3e]/10 border border-[#c15f3e]/40 p-2 rounded-xl shadow-2xs">
            <span className="text-[10px] font-bold font-mono uppercase text-[#c15f3e] tracking-wider px-1">
              Bài viết trọng tâm:
            </span>
            <span className="text-xs font-serif font-bold text-ink dark:text-zinc-100 px-1 truncate max-w-[200px]">
              {page.title}
            </span>
          </div>

          {/* Arrow */}
          <ArrowRight className="w-3.5 h-3.5 text-muted/60 shrink-0" />

          {/* 3. Derivatives (Công trình phát triển tiếp) */}
          <div className="flex items-center gap-1.5 shrink-0 bg-[#fbf9f5] dark:bg-[#201e1a] p-2 rounded-xl border border-[#ece8df] dark:border-[#2a2824]">
            <span className="text-[10px] font-semibold font-mono uppercase text-muted tracking-wider px-1">
              Công trình phát triển tiếp:
            </span>
            {derivSlugs.length === 0 ? (
              <span className="text-xs text-muted/70 italic px-1.5 py-0.5 rounded bg-black/3 dark:bg-white/3">
                Chưa có công trình kế thừa
              </span>
            ) : (
              derivSlugs.map((slug) => {
                const title = resolveTitle(slug);
                return (
                  <button
                    key={slug}
                    type="button"
                    onClick={() => onSelectSlug?.(slug)}
                    className="px-2.5 py-1 rounded-lg bg-white dark:bg-[#282622] border border-[#e2dcd2] dark:border-[#38352f] text-xs text-ink dark:text-zinc-200 hover:border-[#c15f3e] hover:text-[#c15f3e] font-medium transition-colors cursor-pointer shadow-2xs truncate max-w-[160px]"
                    title={`Chuyển đến: ${title}`}
                  >
                    {title}
                  </button>
                );
              })
            )}
          </div>
        </div>
      </nav>

      {/* 2.5 Breakthrough Callout (Điểm Đột Phá Nổi Bật) */}
      {breakthrough && (
        <section
          data-testid="breakthrough-callout"
          className="p-4 rounded-2xl bg-[#c15f3e]/5 dark:bg-[#c15f3e]/10 border border-[#c15f3e]/20 space-y-1.5 shadow-2xs"
        >
          <div className="flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-[#c15f3e]" />
            <h2 className="text-xs font-semibold font-mono uppercase tracking-wider text-[#c15f3e]">
              Điểm Đột Phá Nổi Bật
            </h2>
          </div>
          <p className="text-sm text-ink dark:text-zinc-200 leading-relaxed font-serif">
            {breakthrough}
          </p>
        </section>
      )}

      {/* 3. Interactive Formula Stepper / Provenance Card */}
      {formulas.length > 0 && (
        <section
          data-testid="formula-provenance-stepper"
          className="p-5 rounded-2xl bg-white dark:bg-[#1a1916] border border-[#e8e4dc] dark:border-[#2e2b26] space-y-4 shadow-2xs"
        >
          <div className="flex items-center justify-between pb-2 border-b border-[#ece8df] dark:border-[#2a2824]">
            <div className="flex items-center gap-2">
              <span className="text-sm font-serif font-bold text-ink dark:text-zinc-100">
                Nguồn gốc & Diễn giải Công thức Cốt lõi
              </span>
              <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[#c15f3e]/10 text-[#c15f3e]">
                Chuỗi diễn giải công thức
              </span>
            </div>
          </div>

          <div className="space-y-4">
            {formulas.map((formula, idx) => {
              const vars = formula.variables || meta.variables || {};
              const prereqTitle = formula.prerequisite_title || formula.prerequisite_slug;

              return (
                <div
                  key={idx}
                  className="p-4 rounded-xl bg-[#fdfcf9] dark:bg-[#201e1a] border border-[#ece8df] dark:border-[#2a2824] space-y-3"
                >
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <h3 className="font-serif font-bold text-sm text-ink dark:text-zinc-100">
                      {formula.name || `Công thức #${idx + 1}`}
                    </h3>

                    {formula.prerequisite_slug && (
                      <button
                        type="button"
                        onClick={() => onSelectSlug?.(formula.prerequisite_slug)}
                        className="text-[11px] text-[#c15f3e] hover:underline flex items-center gap-1 cursor-pointer font-medium"
                      >
                        <span>Tiền đề: {prereqTitle || formula.prerequisite_slug}</span>
                      </button>
                    )}
                  </div>

                  {/* KaTeX Equation Box */}
                  {formula.latex && (
                    <div className="p-3 rounded-lg bg-white dark:bg-[#161513] border border-[#e8e4dc] dark:border-[#2a2824] overflow-x-auto text-sm text-center">
                      <MathRenderer math={formula.latex} block />
                    </div>
                  )}

                  {/* Variable Glossary Legend */}
                  {vars && Object.keys(vars).length > 0 && (
                    <div className="space-y-1.5 pt-1">
                      <span className="text-[10px] font-semibold font-mono uppercase text-muted tracking-wider block">
                        Chú giải biến số:
                      </span>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
                        {Object.entries(vars).map(([sym, desc]) => (
                          <div
                            key={sym}
                            className="p-2 rounded-lg bg-[#f7f5ee] dark:bg-[#1b1917] border border-[#ece8df] dark:border-[#2a2824] flex items-center gap-2"
                          >
                            <span className="font-mono font-bold text-[#c15f3e] px-1.5 py-0.5 rounded bg-white dark:bg-[#262420] border border-[#e2dcd2] dark:border-[#35322c]">
                              {sym}
                            </span>
                            <span className="text-muted dark:text-zinc-300 truncate">
                              {String(desc)}
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Action Button: Hỏi AI giải thích bước tiền đề */}
                  <div className="pt-2 flex justify-end">
                    <button
                      type="button"
                      onClick={() => handleAskAiPrereq(formula.name, prereqTitle)}
                      className="px-3 py-1.5 rounded-lg bg-[#c15f3e]/10 text-[#c15f3e] hover:bg-[#c15f3e]/20 border border-[#c15f3e]/30 text-xs font-semibold flex items-center gap-1.5 transition-colors cursor-pointer shadow-2xs"
                    >
                      <Sparkles className="w-3.5 h-3.5" />
                      <span>Hỏi AI giải thích bước tiền đề</span>
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* 4. Benchmarks Table */}
      {benchmarks.length > 0 && (
        <section
          data-testid="benchmarks-table"
          className="p-5 rounded-2xl bg-white dark:bg-[#1a1916] border border-[#e8e4dc] dark:border-[#2e2b26] space-y-3 shadow-2xs"
        >
          <div className="flex items-center justify-between pb-2 border-b border-[#ece8df] dark:border-[#2a2824]">
            <h3 className="font-serif font-bold text-sm text-ink dark:text-zinc-100">
              Kết quả Thực nghiệm (Benchmarks)
            </h3>
            <span className="text-[10px] text-muted font-mono">{benchmarks.length} kết quả</span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-[#ece8df] dark:border-[#2a2824] text-muted font-mono text-[11px]">
                  <th className="py-2 px-3 font-semibold">Tập dữ liệu</th>
                  <th className="py-2 px-3 font-semibold">Chỉ số</th>
                  <th className="py-2 px-3 font-semibold text-right">Điểm số</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#f2eee6] dark:divide-[#252320]">
                {benchmarks.map((b, idx) => (
                  <tr key={idx} className="hover:bg-black/2 dark:hover:bg-white/2 transition-colors">
                    <td className="py-2.5 px-3 font-medium text-ink dark:text-zinc-100">
                      {b.dataset}
                    </td>
                    <td className="py-2.5 px-3 font-mono text-muted">
                      {b.metric}
                    </td>
                    <td className="py-2.5 px-3 font-mono font-bold text-right text-[#c15f3e]">
                      {b.value} {b.unit ? `(${b.unit})` : ""}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* 5. Mini Ego-Graph (Collapsible 1-hop SVG visualizer) */}
      <MiniEgoGraph
        activePage={page}
        allPages={allPages}
        onSelectSlug={onSelectSlug}
        onOpenOnGraph={onOpenOnGraph}
      />

      {/* 6. Extended Notes & Markdown Content */}
      <section className="pt-2 text-ink dark:text-zinc-100 text-sm leading-relaxed">
        <AcademicMarkdownRenderer content={markdownContent} />
      </section>

      {/* Comparison Modal */}
      <PaperComparisonModal
        isOpen={isCompareModalOpen}
        onClose={() => setIsCompareModalOpen(false)}
        basePaper={page}
        allPages={allPages}
        onSelectSlug={onSelectSlug}
      />
    </article>
  );
}
