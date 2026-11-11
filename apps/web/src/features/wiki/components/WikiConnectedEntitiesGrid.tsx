import React from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight, BookOpen, Layers, GitFork } from "lucide-react";
import { cn } from "@/lib/utils";
import { sanitizeFrontmatter } from "@/components/shared/AcademicMarkdownRenderer";
import type { WikiPageItem } from "@/features/library/types";

export interface WikiConnectedEntitiesGridProps {
  currentPage: WikiPageItem;
  allPages?: WikiPageItem[];
  onSelectSlug?: (slug: string) => void;
  className?: string;
}

function getPageYear(page?: WikiPageItem): number | null {
  if (!page || !page.yaml_metadata) return null;
  const meta = page.yaml_metadata;
  const rawYear = meta.publication_year ?? meta.year ?? meta.published_year;
  if (typeof rawYear === "number" && !isNaN(rawYear)) return rawYear;
  if (typeof rawYear === "string") {
    const parsed = parseInt(rawYear, 10);
    if (!isNaN(parsed) && parsed > 1800 && parsed < 2100) return parsed;
  }
  return null;
}

function getPageSnippet(page?: WikiPageItem): string {
  if (!page) return "Connected academic concept in knowledge base.";
  if (page.summary) return page.summary;
  if (page.yaml_metadata?.abstract && typeof page.yaml_metadata.abstract === "string") {
    return page.yaml_metadata.abstract;
  }
  if (page.yaml_metadata?.breakthrough && typeof page.yaml_metadata.breakthrough === "string") {
    return page.yaml_metadata.breakthrough;
  }
  if (page.markdown_content) {
    const cleaned = sanitizeFrontmatter(page.markdown_content)
      .replace(/[#*`_\[\]]/g, "")
      .trim();
    if (cleaned) return cleaned.slice(0, 160);
  }
  return "Connected academic concept in knowledge base.";
}

export function WikiConnectedEntitiesGrid({
  currentPage,
  allPages = [],
  onSelectSlug,
  className,
}: WikiConnectedEntitiesGridProps) {
  const wikilinks = currentPage.wikilinks || [];
  if (wikilinks.length === 0) {
    return null;
  }

  // Resolve wikilink slugs to full page objects or readable fallbacks
  const resolvedPages = wikilinks.map((slug) => {
    const found = allPages.find((p) => p.slug === slug);
    if (found) return found;
    return {
      slug,
      title: slug
        .split("-")
        .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
        .join(" "),
      page_type: "paper",
      wikilinks: [],
      yaml_metadata: {},
      created_at: "",
      updated_at: "",
    } as WikiPageItem;
  });

  const currentMeta = currentPage.yaml_metadata || {};
  const prereqSlugs = (currentMeta.prerequisite_slugs as string[]) || [];
  const derivSlugs = (currentMeta.derivative_slugs as string[]) || [];
  const currentYear = getPageYear(currentPage);

  // Chronological inference threshold when currentYear is missing
  let yearThreshold: number | null = currentYear;
  if (yearThreshold === null) {
    const years = resolvedPages
      .map(getPageYear)
      .filter((y): y is number => y !== null);
    if (years.length > 0) {
      const minYear = Math.min(...years);
      const maxYear = Math.max(...years);
      if (minYear < maxYear) {
        yearThreshold = (minYear + maxYear) / 2;
      }
    }
  }

  const foundational: WikiPageItem[] = [];
  const derived: WikiPageItem[] = [];

  for (const page of resolvedPages) {
    // Explicit relation checks
    if (prereqSlugs.includes(page.slug)) {
      foundational.push(page);
      continue;
    }
    if (derivSlugs.includes(page.slug)) {
      derived.push(page);
      continue;
    }

    // Chronological categorization
    const itemYear = getPageYear(page);
    if (yearThreshold !== null && itemYear !== null) {
      if (itemYear < yearThreshold) {
        foundational.push(page);
      } else {
        derived.push(page);
      }
    } else {
      // Academic convention: citations default to foundational precedents
      foundational.push(page);
    }
  }

  const renderSection = (
    title: string,
    description: string,
    items: WikiPageItem[],
    icon: React.ReactNode
  ) => {
    if (items.length === 0) return null;

    return (
      <section className="space-y-3">
        <div className="flex items-center gap-2">
          {icon}
          <div>
            <h3 className="font-serif font-bold text-sm text-[#1a1918] dark:text-[#f4f1ea] tracking-tight">
              {title}
            </h3>
            <p className="text-[11px] text-muted">{description}</p>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3.5">
          {items.map((page) => {
            const year = getPageYear(page);
            const snippet = getPageSnippet(page);
            const meta = page.yaml_metadata || {};
            const readingId = (meta.session_id as string) || (meta.document_id as string) || null;

            return (
              <div
                key={page.slug}
                className={cn(
                  "group relative p-4 rounded-xl flex flex-col justify-between transition-all",
                  "bg-white dark:bg-[#1a1916] border border-[#e8e4dc] dark:border-[#2e2b26]",
                  "hover:border-[#c15f3e]/50 hover:shadow-sm"
                )}
              >
                <div className="space-y-2">
                  {/* Top metadata pill row */}
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <span className="px-2 py-0.5 rounded text-[10px] font-mono uppercase bg-[#c15f3e]/10 text-[#c15f3e] font-semibold">
                      {page.page_type || "paper"}
                    </span>
                    {year && (
                      <span className="px-2 py-0.5 rounded text-[10px] font-mono font-medium bg-[#f4efe6] dark:bg-[#252320] text-muted">
                        {year}
                      </span>
                    )}
                  </div>

                  {/* Paper / Entity Title */}
                  <Link
                    to={`/wiki/${page.slug}`}
                    onClick={() => onSelectSlug?.(page.slug)}
                    className="block font-serif font-bold text-sm text-[#1a1918] dark:text-[#f4f1ea] group-hover:text-[#c15f3e] transition-colors leading-snug line-clamp-2"
                  >
                    {page.title}
                  </Link>

                  {/* 1-line snippet */}
                  <p className="text-xs text-muted dark:text-zinc-400 line-clamp-1 leading-relaxed">
                    {snippet}
                  </p>
                </div>

                {/* Bottom Quick Navigation actions */}
                <div className="flex items-center justify-between pt-3 mt-3 border-t border-[#ece8df] dark:border-[#2a2824] text-xs">
                  <Link
                    to={`/wiki/${page.slug}`}
                    onClick={() => onSelectSlug?.(page.slug)}
                    className="inline-flex items-center gap-1 text-[#c15f3e] hover:underline font-medium text-xs"
                  >
                    <span>View Wiki</span>
                    <ArrowUpRight className="w-3.5 h-3.5" />
                  </Link>

                  {readingId && (
                    <Link
                      to={`/reading/${readingId}`}
                      className="inline-flex items-center gap-1 text-muted hover:text-[#c15f3e] transition-colors text-xs font-medium"
                    >
                      <BookOpen className="w-3.5 h-3.5" />
                      <span>Read Paper</span>
                    </Link>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </section>
    );
  };

  return (
    <div
      data-testid="wiki-connected-entities-grid"
      className={cn("space-y-6 pt-4 border-t border-[#ece8df] dark:border-[#2a2824]", className)}
    >
      {renderSection(
        "Foundational References",
        "Theoretical precedents, seminal baselines, and architectural foundations.",
        foundational,
        <Layers className="w-4 h-4 text-[#c15f3e]" />
      )}

      {renderSection(
        "Derived Lineages & Adaptations",
        "Subsequent optimizations, architectural derivatives, and empirical extensions.",
        derived,
        <GitFork className="w-4 h-4 text-[#c15f3e]" />
      )}
    </div>
  );
}
