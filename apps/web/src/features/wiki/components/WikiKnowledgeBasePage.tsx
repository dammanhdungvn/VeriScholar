import { useState, useEffect, useMemo, useRef } from "react";
import { useParams, useNavigate, Link } from "react-router-dom";
import {
  BookOpen,
  Search,
  Sparkles,
  Loader2,
  AlertCircle,
  ArrowLeft,
  ArrowUpRight,
  List,
  Calendar,
  X,
  FileText,
} from "lucide-react";
import { AcademicMarkdownRenderer, sanitizeFrontmatter } from "@/components/shared/AcademicMarkdownRenderer";
import { WikiConnectedEntitiesGrid } from "./WikiConnectedEntitiesGrid";
import { MiniEgoGraph } from "./MiniEgoGraph";
import { libraryApi } from "@/features/library/api/libraryApi";
import type { WikiPageItem } from "@/features/library/types";
import { cn } from "@/lib/utils";

export interface TocHeading {
  id: string;
  text: string;
  level: number;
}

export function extractTocHeadings(markdown?: string): TocHeading[] {
  if (!markdown) return [];
  const sanitized = sanitizeFrontmatter(markdown);
  const lines = sanitized.split("\n");
  const items: TocHeading[] = [];

  for (const line of lines) {
    const match = line.match(/^(#{1,3})\s+(.+)$/);
    if (match) {
      const level = match[1].length;
      const rawText = match[2].trim();
      // Strip markdown tags and math formatting from TOC title
      const cleanText = rawText
        .replace(/\*\*(.*?)\*\*/g, "$1")
        .replace(/\*(.*?)\*/g, "$1")
        .replace(/`([^`]+)`/g, "$1")
        .replace(/\[\[(.*?)\]\]/g, "$1")
        .replace(/\[(.*?)\]\(.*?\)/g, "$1")
        .replace(/\$(.*?)\$/g, "$1")
        .trim();
      const id = cleanText
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-|-$/g, "");
      items.push({ id, text: cleanText, level });
    }
  }
  return items;
}

type WikiCategory = "All" | "Papers" | "Synthesis" | "Formulas";

function getCategoryLabel(pageType?: string): string {
  if (!pageType) return "Articles";
  const pt = pageType.toLowerCase();
  if (pt === "paper") return "Papers";
  if (pt === "sota_matrix" || pt === "gap_synthesis" || pt.includes("synthesis") || pt.includes("matrix")) return "Synthesis";
  if (pt === "formula" || pt.includes("formula")) return "Formulas";
  if (pt === "concept" || pt === "method") return "Concepts";
  return pageType.charAt(0).toUpperCase() + pageType.slice(1);
}

function getPageYear(page?: WikiPageItem | null): number | null {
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

export function WikiKnowledgeBasePage() {
  const { slug } = useParams<{ slug?: string }>();
  const navigate = useNavigate();

  const [pages, setPages] = useState<WikiPageItem[]>([]);
  const [activePage, setActivePage] = useState<WikiPageItem | null>(null);
  const [isLoadingList, setIsLoadingList] = useState(true);
  const [isLoadingDetail, setIsLoadingDetail] = useState(false);
  const [isCompiling, setIsCompiling] = useState(false);
  const [notFound, setNotFound] = useState(false);

  const [categoryFilter, setCategoryFilter] = useState<WikiCategory>("All");
  const [searchQuery, setSearchQuery] = useState("");
  const [activeHeadingId, setActiveHeadingId] = useState<string>("");

  const contentContainerRef = useRef<HTMLDivElement>(null);
  const isMountedRef = useRef(true);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
    };
  }, []);

  // 1. Initial Load: list of wiki pages
  useEffect(() => {
    let isMounted = true;
    setIsLoadingList(true);

    async function fetchList() {
      try {
        const list = await libraryApi.listWikiPages();
        if (!isMounted) return;
        setPages(list || []);
      } catch (err) {
        if (!isMounted) return;
        console.error("Failed to load wiki pages:", err);
        setPages([]);
      } finally {
        if (isMounted) {
          setIsLoadingList(false);
        }
      }
    }

    fetchList();
    return () => {
      isMounted = false;
    };
  }, []);

  // 2. Direct Cold-Load / Active Page Resolution
  useEffect(() => {
    let isMounted = true;
    if (isLoadingList) return;

    if (pages.length === 0) {
      setActivePage(null);
      return;
    }

    // Determine target slug: if provided in URL use that, else default to first available page
    const targetSlug = slug || pages[0]?.slug;
    if (!targetSlug) return;

    setIsLoadingDetail(true);
    setNotFound(false);

    async function fetchPageDetail() {
      try {
        const detailedPage = await libraryApi.getWikiPage(targetSlug);
        if (!isMounted) return;
        setActivePage(detailedPage);
      } catch (err) {
        if (!isMounted) return;
        console.error(`Failed to load wiki page for slug '${targetSlug}':`, err);
        setNotFound(true);
      } finally {
        if (isMounted) {
          setIsLoadingDetail(false);
        }
      }
    }

    fetchPageDetail();
    return () => {
      isMounted = false;
    };
  }, [slug, pages, isLoadingList]);

  // Reset scroll position on active page switch
  useEffect(() => {
    if (contentContainerRef.current) {
      contentContainerRef.current.scrollTop = 0;
    }
  }, [activePage?.slug]);

  // Extract Table of Contents headings from active page markdown
  const tocHeadings = useMemo(() => {
    return extractTocHeadings(activePage?.markdown_content);
  }, [activePage?.markdown_content]);

  // Scroll spy for Table of Contents
  useEffect(() => {
    const container = contentContainerRef.current;
    if (!container || tocHeadings.length === 0) return;

    const handleScroll = () => {
      const headings = container.querySelectorAll("h1, h2, h3");
      if (!headings.length) return;
      const containerTop = container.getBoundingClientRect().top;
      let currentId = "";

      for (const h of headings) {
        const rect = h.getBoundingClientRect();
        if (rect.top - containerTop <= 140) {
          const text = (h.textContent || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
          currentId = h.id || text;
        }
      }

      if (currentId) {
        setActiveHeadingId(currentId);
      }
    };

    container.addEventListener("scroll", handleScroll, { passive: true });
    return () => container.removeEventListener("scroll", handleScroll);
  }, [tocHeadings, activePage?.slug]);

  const handleScrollToHeading = (heading: TocHeading) => {
    setActiveHeadingId(heading.id);
    const container = contentContainerRef.current;
    if (!container) return;

    const headings = container.querySelectorAll("h1, h2, h3");
    for (const h of headings) {
      const text = (h.textContent || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
      if (h.id === heading.id || text === heading.id || (h.textContent && h.textContent.includes(heading.text))) {
        h.scrollIntoView({ behavior: "smooth", block: "start" });
        break;
      }
    }
  };

  // Compile Wiki from Library action
  const handleCompileWiki = async () => {
    setIsCompiling(true);
    try {
      await libraryApi.compileWikiPages();
      if (!isMountedRef.current) return;

      const updatedList = await libraryApi.listWikiPages();
      if (!isMountedRef.current) return;
      setPages(updatedList || []);

      if (updatedList && updatedList.length > 0) {
        const nextSlug = slug || updatedList[0].slug;
        const freshPage = await libraryApi.getWikiPage(nextSlug);
        if (!isMountedRef.current) return;
        setActivePage(freshPage);
        if (!slug) {
          navigate(`/wiki/${nextSlug}`);
        }
      }
    } catch (err) {
      if (!isMountedRef.current) return;
      console.error("Failed to compile wiki pages:", err);
    } finally {
      if (isMountedRef.current) {
        setIsCompiling(false);
      }
    }
  };

  // Category counts
  const categoryCounts = useMemo(() => {
    return {
      All: pages.length,
      Papers: pages.filter((p) => (p.page_type || "").toLowerCase() === "paper").length,
      Synthesis: pages.filter((p) => {
        const pt = (p.page_type || "").toLowerCase();
        return (
          pt === "sota_matrix" ||
          pt === "gap_synthesis" ||
          pt === "synthesis" ||
          pt === "cluster_synthesis" ||
          pt.includes("synthesis") ||
          pt.includes("matrix")
        );
      }).length,
      Formulas: pages.filter((p) => {
        const pt = (p.page_type || "").toLowerCase();
        return pt === "formula" || pt === "concept" || pt === "method" || pt.includes("formula");
      }).length,
    };
  }, [pages]);

  // Filtered sidebar pages based on category and search query
  const filteredPages = useMemo(() => {
    let list = pages;

    // 1. Category filter
    if (categoryFilter === "Papers") {
      list = list.filter((p) => (p.page_type || "").toLowerCase() === "paper");
    } else if (categoryFilter === "Synthesis") {
      list = list.filter((p) => {
        const pt = (p.page_type || "").toLowerCase();
        return (
          pt === "sota_matrix" ||
          pt === "gap_synthesis" ||
          pt === "synthesis" ||
          pt === "cluster_synthesis" ||
          pt.includes("synthesis") ||
          pt.includes("matrix")
        );
      });
    } else if (categoryFilter === "Formulas") {
      list = list.filter((p) => {
        const pt = (p.page_type || "").toLowerCase();
        return pt === "formula" || pt === "concept" || pt === "method" || pt.includes("formula");
      });
    }

    // 2. Search query
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase().trim();
      list = list.filter(
        (p) =>
          (p.title || "").toLowerCase().includes(q) ||
          (p.slug || "").toLowerCase().includes(q) ||
          (p.page_type || "").toLowerCase().includes(q) ||
          (p.summary || "").toLowerCase().includes(q)
      );
    }

    return list;
  }, [pages, categoryFilter, searchQuery]);

  // Loading State
  if (isLoadingList || (slug && isLoadingDetail && !activePage && !notFound)) {
    return (
      <div className="h-full w-full flex flex-col items-center justify-center p-6 bg-[#fbf9f5] dark:bg-[#181715] text-[#1a1918] dark:text-[#f4f1ea] space-y-3">
        <Loader2 className="w-8 h-8 animate-spin text-[#c15f3e]" />
        <p className="text-xs font-mono text-muted">
          Loading academic wiki knowledge base...
        </p>
      </div>
    );
  }

  // Graceful Empty State (0 pages in library)
  if (!isLoadingList && pages.length === 0) {
    return (
      <div className="h-full w-full flex flex-col items-center justify-center p-8 text-center bg-[#fbf9f5] dark:bg-[#181715] text-[#1a1918] dark:text-[#f4f1ea] space-y-4">
        <div className="w-14 h-14 rounded-2xl bg-[#c15f3e]/10 border border-[#c15f3e]/30 flex items-center justify-center text-[#c15f3e]">
          <BookOpen className="w-7 h-7" />
        </div>
        <div className="space-y-1.5 max-w-md">
          <h2 className="font-serif font-bold text-xl text-ink dark:text-zinc-100">
            No wiki articles compiled yet
          </h2>
          <p className="text-xs text-muted leading-relaxed">
            Interconnect your research papers, mathematical formulas, and scientific matrices into a searchable academic knowledge base.
          </p>
        </div>
        <button
          type="button"
          data-testid="empty-compile-btn"
          onClick={handleCompileWiki}
          disabled={isCompiling}
          className="px-4 py-2.5 rounded-xl text-xs font-semibold bg-[#c15f3e] text-white hover:bg-[#a94f32] transition-colors flex items-center gap-2 shadow-sm cursor-pointer disabled:opacity-60"
        >
          {isCompiling ? (
            <>
              <Loader2 className="w-4 h-4 animate-spin" />
              <span>Compiling Wiki...</span>
            </>
          ) : (
            <>
              <Sparkles className="w-4 h-4" />
              <span>Compile Wiki from Library</span>
            </>
          )}
        </button>
      </div>
    );
  }

  // Graceful Not-Found State
  if (notFound || !activePage) {
    return (
      <div className="h-full w-full flex flex-col items-center justify-center p-8 text-center bg-[#fbf9f5] dark:bg-[#181715] text-[#1a1918] dark:text-[#f4f1ea] space-y-4">
        <div className="w-14 h-14 rounded-2xl bg-amber-500/10 border border-amber-500/30 flex items-center justify-center text-amber-500">
          <AlertCircle className="w-7 h-7" />
        </div>
        <div className="space-y-1.5 max-w-md">
          <h2 className="font-serif font-bold text-xl text-ink dark:text-zinc-100">
            Wiki article not found
          </h2>
          <p className="text-xs text-muted leading-relaxed">
            The requested article {slug ? `[[${slug}]]` : ""} could not be found in your scholarly knowledge base.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setNotFound(false);
            if (pages.length > 0) {
              navigate(`/wiki/${pages[0].slug}`);
            } else {
              navigate("/wiki");
            }
          }}
          className="px-4 py-2 rounded-xl text-xs font-semibold bg-[#c15f3e] text-white hover:bg-[#a94f32] transition-colors flex items-center gap-2 shadow-sm cursor-pointer"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Return to Knowledge Base</span>
        </button>
      </div>
    );
  }

  const activeMeta = activePage.yaml_metadata || {};
  const activeYear = getPageYear(activePage);
  const activeReadingId =
    (activeMeta.session_id as string) || (activeMeta.document_id as string) || null;

  return (
    <div className="h-full w-full flex flex-col bg-[#fbf9f5] dark:bg-[#181715] text-[#1a1918] dark:text-[#f4f1ea] overflow-hidden select-text">
      {/* 3-Pane Body */}
      <div className="flex-1 flex overflow-hidden min-h-0">
        {/* ========================================================================= */}
        {/* 1. Left Sidebar (w-72) */}
        {/* ========================================================================= */}
        <aside
          data-testid="wiki-sidebar"
          className="w-72 shrink-0 border-r border-[#e8e4dc] dark:border-[#2e2b26] bg-[#f7f4ed] dark:bg-[#1c1b18] flex flex-col h-full overflow-hidden select-none"
        >
          {/* Header Title */}
          <div className="p-3.5 pb-2.5 border-b border-[#e8e4dc] dark:border-[#2e2b26] flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <BookOpen className="w-4 h-4 text-[#c15f3e]" />
              <h2 className="font-serif font-bold text-sm text-ink dark:text-zinc-100">
                Academic Wiki
              </h2>
            </div>
            <span className="text-[10px] font-mono text-muted px-1.5 py-0.5 rounded bg-black/5 dark:bg-white/10">
              {pages.length} articles
            </span>
          </div>

          {/* Search bar */}
          <div className="p-3 pb-2 border-b border-[#e8e4dc]/60 dark:border-[#2e2b26]/60">
            <div className="relative flex items-center">
              <Search className="w-3.5 h-3.5 absolute left-2.5 text-muted pointer-events-none" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search scholarly wiki..."
                className="w-full pl-8 pr-7 py-1.5 text-xs rounded-lg bg-white dark:bg-[#22201d] border border-[#e2dcd2] dark:border-[#322f2a] text-ink dark:text-zinc-100 placeholder:text-muted focus:outline-none focus:border-[#c15f3e] transition-colors"
              />
              {searchQuery && (
                <button
                  type="button"
                  onClick={() => setSearchQuery("")}
                  className="absolute right-2 text-muted hover:text-ink cursor-pointer"
                >
                  <X className="w-3 h-3" />
                </button>
              )}
            </div>
          </div>

          {/* Category Filter Tabs */}
          <div
            role="tablist"
            aria-label="Wiki Categories"
            className="p-2 pb-2.5 border-b border-[#e8e4dc] dark:border-[#2e2b26] flex items-center gap-1 overflow-x-auto no-scrollbar"
          >
            {(["All", "Papers", "Synthesis", "Formulas"] as const).map((cat) => {
              const isSelected = categoryFilter === cat;
              return (
                <button
                  key={cat}
                  role="tab"
                  aria-selected={isSelected}
                  onClick={() => setCategoryFilter(cat)}
                  className={cn(
                    "px-2 py-1 text-xs font-medium rounded-lg transition-colors flex items-center gap-1 shrink-0 cursor-pointer",
                    isSelected
                      ? "bg-[#c15f3e] text-white shadow-2xs font-semibold"
                      : "text-muted hover:text-ink hover:bg-black/5 dark:hover:bg-white/5"
                  )}
                >
                  <span>{cat}</span>
                  <span
                    className={cn(
                      "text-[9px] font-mono px-1 rounded-full",
                      isSelected
                        ? "bg-white/20 text-white"
                        : "bg-black/5 dark:bg-white/10 text-muted"
                    )}
                  >
                    {categoryCounts[cat]}
                  </span>
                </button>
              );
            })}
          </div>

          {/* Page Item List */}
          <div className="flex-1 overflow-y-auto p-2 space-y-1">
            {filteredPages.length === 0 ? (
              <div className="p-4 text-center text-xs text-muted">
                No matching wiki pages found.
              </div>
            ) : (
              filteredPages.map((page) => {
                const isSelected = activePage.slug === page.slug;
                return (
                  <button
                    key={page.slug}
                    type="button"
                    onClick={() => navigate(`/wiki/${page.slug}`)}
                    className={cn(
                      "w-full text-left p-2.5 rounded-xl transition-all flex items-start gap-2.5 cursor-pointer",
                      isSelected
                        ? "bg-white dark:bg-[#252320] border border-[#e2dcd2] dark:border-[#38342e] shadow-2xs text-[#c15f3e]"
                        : "text-ink dark:text-zinc-200 hover:bg-white/60 dark:hover:bg-[#22201d] border border-transparent"
                    )}
                  >
                    <FileText
                      className={cn(
                        "w-4 h-4 mt-0.5 shrink-0",
                        isSelected ? "text-[#c15f3e]" : "text-muted"
                      )}
                    />
                    <div className="flex-1 min-w-0">
                      <div className="font-serif font-medium text-xs truncate leading-snug">
                        {page.title}
                      </div>
                      <div className="flex items-center gap-1.5 mt-1">
                        <span
                          className={cn(
                            "px-1.5 py-0.2 rounded text-[9px] font-mono uppercase",
                            isSelected
                              ? "bg-[#c15f3e]/15 text-[#c15f3e] font-semibold"
                              : "bg-black/5 dark:bg-white/10 text-muted"
                          )}
                        >
                          {page.page_type}
                        </span>
                        <span className="text-[10px] font-mono text-muted truncate">
                          [[{page.slug}]]
                        </span>
                      </div>
                    </div>
                  </button>
                );
              })
            )}
          </div>

          {/* Bottom Action: Compile Wiki from Library */}
          <div className="p-3 border-t border-[#e8e4dc] dark:border-[#2e2b26] bg-[#f2eee5] dark:bg-[#1a1916]">
            <button
              type="button"
              onClick={handleCompileWiki}
              disabled={isCompiling}
              className="w-full py-2 px-3 rounded-lg text-xs font-medium bg-white dark:bg-[#252320] border border-[#e2dcd2] dark:border-[#38342e] text-ink dark:text-zinc-100 hover:border-[#c15f3e] hover:text-[#c15f3e] transition-all flex items-center justify-center gap-2 shadow-2xs disabled:opacity-60 cursor-pointer"
            >
              {isCompiling ? (
                <>
                  <Loader2 className="w-3.5 h-3.5 animate-spin text-[#c15f3e]" />
                  <span>Compiling Wiki...</span>
                </>
              ) : (
                <>
                  <Sparkles className="w-3.5 h-3.5 text-[#c15f3e]" />
                  <span>Compile Wiki from Library</span>
                </>
              )}
            </button>
          </div>
        </aside>

        {/* ========================================================================= */}
        {/* 2. Center Stage (flex-1) */}
        {/* ========================================================================= */}
        <main className="flex-1 min-w-0 flex flex-col h-full overflow-hidden bg-white dark:bg-[#161513]">
          {/* Breadcrumb Navigation Bar */}
          <div className="px-6 py-3 border-b border-[#e8e4dc] dark:border-[#2a2824] bg-[#faf8f4] dark:bg-[#1a1916] flex items-center justify-between gap-4">
            <nav
              data-testid="wiki-breadcrumb"
              className="flex items-center gap-2 text-xs text-muted font-sans truncate"
            >
              <Link
                to="/wiki"
                className="hover:text-[#c15f3e] transition-colors flex items-center gap-1 text-ink dark:text-zinc-200 font-medium"
              >
                <BookOpen className="w-3.5 h-3.5 text-[#c15f3e]" />
                <span>Academic Wiki</span>
              </Link>
              <span className="text-[#a8a29e]">/</span>
              <span className="text-muted">{getCategoryLabel(activePage.page_type)}</span>
              <span className="text-[#a8a29e]">/</span>
              <span className="font-semibold text-ink dark:text-zinc-100 truncate">
                {activePage.title}
              </span>
            </nav>

            {activeReadingId && (
              <Link
                to={`/reading/${activeReadingId}`}
                className="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium text-[#c15f3e] bg-[#c15f3e]/10 hover:bg-[#c15f3e]/15 border border-[#c15f3e]/20 transition-colors"
              >
                <BookOpen className="w-3.5 h-3.5" />
                <span>Read Paper</span>
                <ArrowUpRight className="w-3 h-3" />
              </Link>
            )}
          </div>

          {/* Reading Stage Content */}
          <div
            ref={contentContainerRef}
            className="flex-1 overflow-y-auto px-6 py-8 md:px-12 md:py-10 space-y-8"
          >
            {/* Article Metadata Header */}
            <header className="pb-6 border-b border-[#ece8df] dark:border-[#2a2824] space-y-3">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="px-2 py-0.5 rounded text-[10px] font-mono uppercase bg-[#c15f3e]/15 text-[#c15f3e] font-semibold">
                  {activePage.page_type}
                </span>
                <span className="text-[11px] font-mono text-muted">
                  [[{activePage.slug}]]
                </span>
                {activeYear && (
                  <span className="px-2 py-0.5 rounded text-[10px] font-mono text-muted bg-black/5 dark:bg-white/10 border border-[#e2dcd2] dark:border-[#38342e]">
                    {activeYear}
                  </span>
                )}
                {activePage.updated_at && (
                  <span className="text-[11px] text-muted flex items-center gap-1 ml-auto">
                    <Calendar className="w-3 h-3 text-muted" />
                    <span>Updated {new Date(activePage.updated_at).toLocaleDateString()}</span>
                  </span>
                )}
              </div>

              <h1
                data-testid="article-title"
                className="font-serif font-bold text-2xl sm:text-3xl text-ink dark:text-[#f4f1ea] tracking-tight leading-tight"
              >
                {activePage.title}
              </h1>
            </header>

            {/* Academic Markdown Renderer */}
            <article className="prose dark:prose-invert max-w-none">
              <AcademicMarkdownRenderer
                content={activePage.markdown_content || activePage.summary || ""}
                onWikilinkClick={(targetSlug) => navigate(`/wiki/${targetSlug}`)}
              />
            </article>

            {/* Connected Entities Bento Grid */}
            <div className="pt-6">
              <WikiConnectedEntitiesGrid
                currentPage={activePage}
                allPages={pages}
                onSelectSlug={(targetSlug) => navigate(`/wiki/${targetSlug}`)}
              />
            </div>
          </div>
        </main>

        {/* ========================================================================= */}
        {/* 3. Right Context Rail (w-64) */}
        {/* ========================================================================= */}
        <aside
          data-testid="wiki-right-rail"
          className="w-64 shrink-0 border-l border-[#e8e4dc] dark:border-[#2e2b26] bg-[#f7f4ed]/60 dark:bg-[#1c1b18]/60 flex flex-col h-full overflow-y-auto p-4 space-y-6 select-none"
        >
          {/* Table of Contents */}
          <div data-testid="wiki-toc" className="space-y-3">
            <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-muted font-mono">
              <List className="w-3.5 h-3.5 text-[#c15f3e]" />
              <span>Table of Contents</span>
            </div>

            {tocHeadings.length === 0 ? (
              <p className="text-xs text-muted italic">No section headings detected</p>
            ) : (
              <ul className="space-y-1.5 text-xs">
                {tocHeadings.map((heading) => {
                  const isActive = activeHeadingId === heading.id;
                  return (
                    <li
                      key={`${heading.id}-${heading.level}`}
                      style={{ paddingLeft: `${Math.max(0, (heading.level - 1) * 10)}px` }}
                    >
                      <button
                        type="button"
                        onClick={() => handleScrollToHeading(heading)}
                        className={cn(
                          "text-left line-clamp-1 w-full transition-colors cursor-pointer",
                          isActive
                            ? "text-[#c15f3e] font-semibold"
                            : "text-muted hover:text-ink dark:hover:text-zinc-100"
                        )}
                      >
                        {heading.text}
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          {/* Interactive SVG Local Mini-Graph */}
          <div className="pt-3 border-t border-[#e8e4dc] dark:border-[#2e2b26]">
            <MiniEgoGraph
              activePage={activePage}
              allPages={pages}
              onSelectSlug={(targetSlug) => navigate(`/wiki/${targetSlug}`)}
              onOpenOnGraph={(page) => navigate(`/graph?focus=${page.slug}`)}
              initialOpen={true}
            />
          </div>
        </aside>
      </div>
    </div>
  );
}
