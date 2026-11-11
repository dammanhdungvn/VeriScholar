import React, { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight, BookOpen } from "lucide-react";
import { cn } from "@/lib/utils";
import { sanitizeFrontmatter } from "@/components/shared/AcademicMarkdownRenderer";
import type { WikiPageItem } from "@/features/library/types";

export interface WikiWikilinkPopoverProps {
  slug: string;
  targetPage?: WikiPageItem;
  allPages?: WikiPageItem[];
  children?: React.ReactNode;
  onNavigate?: (slug: string) => void;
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
  if (!page) return "Academic concept linked in wiki knowledge graph.";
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
  return "Academic concept linked in wiki knowledge graph.";
}

export function WikiWikilinkPopover({
  slug,
  targetPage,
  allPages,
  children,
  onNavigate,
  className,
}: WikiWikilinkPopoverProps) {
  const [isOpen, setIsOpen] = useState(false);

  const page = targetPage || allPages?.find((p) => p.slug === slug);
  const title = page?.title || slug.split("-").map((w) => w.charAt(0).toUpperCase() + w.slice(1)).join(" ");
  const pageType = page?.page_type || "concept";
  const year = getPageYear(page);
  const snippet = getPageSnippet(page);

  const meta = page?.yaml_metadata || {};
  const readingId = (meta.session_id as string) || (meta.document_id as string) || null;

  const handleNavigate = () => {
    onNavigate?.(slug);
  };

  return (
    <span
      className={cn("relative inline-block align-baseline", className)}
      onMouseEnter={() => setIsOpen(true)}
      onMouseLeave={() => setIsOpen(false)}
      onFocus={() => setIsOpen(true)}
      onBlur={() => setIsOpen(false)}
    >
      {children ? (
        <span onClick={handleNavigate} className="cursor-pointer">
          {children}
        </span>
      ) : (
        <button
          type="button"
          onClick={handleNavigate}
          data-testid="wikilink-trigger"
          className="inline-flex items-center gap-0.5 px-1.5 py-0.5 mx-0.5 rounded text-xs font-mono font-medium bg-[#f4efe6] dark:bg-[#22211e] text-[#c15f3e] hover:bg-[#ede5d8] dark:hover:bg-[#2c2924] border border-[#e3ded3] dark:border-[#38342e] transition-colors cursor-pointer select-none"
        >
          <span>[[</span>
          <span className="underline underline-offset-2">{slug}</span>
          <span>]]</span>
        </button>
      )}

      {isOpen && (
        <div
          role="tooltip"
          data-testid="wikilink-popover"
          className={cn(
            "absolute z-50 bottom-full left-1/2 -translate-x-1/2 mb-2 w-72 sm:w-80 p-3.5 rounded-xl shadow-xl pointer-events-auto",
            "before:absolute before:top-full before:left-0 before:w-full before:h-2",
            "bg-[#1c1b18] text-[#e8e4dc] border border-[#38342e]",
            "animate-in fade-in zoom-in-95 duration-150 text-left"
          )}
        >
          {/* Header with Category Tag and Year Badge */}
          <div className="flex items-center justify-between gap-2 mb-2 pb-1.5 border-b border-[#38342e]/80">
            <div className="flex items-center gap-1.5">
              <span className="px-1.5 py-0.5 rounded text-[10px] font-mono uppercase bg-[#c15f3e]/20 text-[#e07a5f] font-semibold">
                {pageType}
              </span>
              {year && (
                <span className="px-1.5 py-0.5 rounded text-[10px] font-mono text-[#a8a29e] bg-white/5 border border-white/10">
                  {year}
                </span>
              )}
            </div>
            <span className="text-[10px] font-mono text-[#a8a29e] truncate max-w-[120px]">
              [[{slug}]]
            </span>
          </div>

          {/* Academic Serif Title */}
          <h4 className="font-serif font-bold text-sm text-[#f5f3ed] leading-snug line-clamp-1 mb-1.5">
            {title}
          </h4>

          {/* 2-line snippet */}
          <p className="text-xs text-[#c4beb3] leading-relaxed line-clamp-2 mb-3">
            {snippet}
          </p>

          {/* Quick Navigation Footer */}
          <div className="flex items-center justify-between pt-2 border-t border-[#38342e]/60 text-xs">
            <Link
              to={`/wiki/${slug}`}
              onClick={handleNavigate}
              className="inline-flex items-center gap-1 text-[#e07a5f] hover:underline font-medium"
            >
              <span>Open Wiki</span>
              <ArrowUpRight className="w-3.5 h-3.5" />
            </Link>

            {readingId && (
              <Link
                to={`/reading/${readingId}`}
                className="inline-flex items-center gap-1 text-[#a8a29e] hover:text-[#f5f3ed] transition-colors"
              >
                <BookOpen className="w-3.5 h-3.5" />
                <span>Read Paper</span>
              </Link>
            )}
          </div>
        </div>
      )}
    </span>
  );
}
