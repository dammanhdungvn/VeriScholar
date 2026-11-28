import { useState, useMemo, useRef, useEffect } from "react";
import { BookMarked, Search, Loader2, X } from "lucide-react";
import { useAllPersistentDocuments } from "@/features/documents/hooks/useDocumentQueries";
import { buildCiteKeyFromPaper } from "../lib/bibtexUtils";
import { cn } from "@/lib/utils";

export interface CitationPickerPaper {
  id: string;
  title?: string | null;
  authors?: string[] | null;
  publication_year?: number | null;
  year?: number | null;
  arxiv_id?: string | null;
}

export interface CitationPickerPopoverProps {
  onSelectPaper: (paper: CitationPickerPaper) => void;
  onClose: () => void;
  triggerRef?: React.RefObject<HTMLElement | null>;
  className?: string;
}

function formatPaperSubtitle(paper: CitationPickerPaper): string {
  const authors = Array.isArray(paper.authors)
    ? paper.authors.map((a) => a.trim()).filter(Boolean)
    : [];
  const firstAuthor = authors[0];
  const authorLabel =
    authors.length > 1
      ? `${firstAuthor} et al.`
      : firstAuthor || "Unknown author";
  const year = paper.publication_year ?? paper.year;
  return year != null ? `${authorLabel} · ${year}` : authorLabel;
}

export function CitationPickerPopover({
  onSelectPaper,
  onClose,
  triggerRef,
  className,
}: CitationPickerPopoverProps) {
  const { data: documents = [], isLoading } = useAllPersistentDocuments();
  const [searchQuery, setSearchQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);

  const popoverRef = useRef<HTMLDivElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    searchInputRef.current?.focus();
  }, []);

  useEffect(() => {
    const handlePointerDown = (event: MouseEvent) => {
      const target = event.target as Node | null;
      if (!target) return;
      if (popoverRef.current?.contains(target)) return;
      if (triggerRef?.current?.contains(target)) return;
      onClose();
    };

    document.addEventListener("mousedown", handlePointerDown);
    return () => document.removeEventListener("mousedown", handlePointerDown);
  }, [onClose, triggerRef]);

  const normalizedPapers = useMemo(() => {
    const deduped = new Map<string, CitationPickerPaper & { citeKey: string }>();
    for (const doc of documents) {
      if (!doc?.id || deduped.has(doc.id)) continue;
      const paper: CitationPickerPaper = {
        id: doc.id,
        title: doc.title || doc.filename || "Untitled Paper",
        authors: doc.authors ?? null,
        publication_year: doc.publication_year ?? doc.year ?? null,
        year: doc.year ?? doc.publication_year ?? null,
      };
      deduped.set(doc.id, {
        ...paper,
        citeKey: buildCiteKeyFromPaper(paper),
      });
    }
    return Array.from(deduped.values());
  }, [documents]);

  const filteredPapers = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return normalizedPapers;
    return normalizedPapers.filter((paper) => {
      const year = paper.publication_year ?? paper.year;
      const haystack = [
        paper.title || "",
        paper.citeKey,
        year != null ? String(year) : "",
        ...(paper.authors ?? []),
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });
  }, [normalizedPapers, searchQuery]);

  useEffect(() => {
    setActiveIndex(0);
  }, [searchQuery, filteredPapers.length]);

  const handleKeyDown = (e: React.KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      onClose();
      return;
    }
    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (filteredPapers.length > 0) {
        setActiveIndex((prev) => (prev + 1) % filteredPapers.length);
      }
      return;
    }
    if (e.key === "ArrowUp") {
      e.preventDefault();
      if (filteredPapers.length > 0) {
        setActiveIndex(
          (prev) => (prev - 1 + filteredPapers.length) % filteredPapers.length
        );
      }
      return;
    }
    if (e.key === "Enter" && filteredPapers.length > 0) {
      const chosen = filteredPapers[activeIndex] ?? filteredPapers[0];
      if (chosen) {
        e.preventDefault();
        onSelectPaper(chosen);
      }
    }
  };

  return (
    <div
      ref={popoverRef}
      data-testid="citation-picker-popover"
      role="dialog"
      aria-label="Insert citation"
      onKeyDown={handleKeyDown}
      className={cn(
        "absolute left-3 top-full mt-1 z-50 w-80 sm:w-96 rounded-xl border border-[#e5dfd4] dark:border-[#322e28] bg-[#ffffff] dark:bg-[#1e1c19] shadow-lg overflow-hidden font-sans",
        className
      )}
    >
      <div className="px-3 py-2 border-b border-[#ece8df] dark:border-[#2a2824] bg-[#fbf9f5] dark:bg-[#191815] flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-ink dark:text-zinc-100">
          <BookMarked className="w-3.5 h-3.5 text-coral-600 dark:text-coral-400 shrink-0" />
          <span>Insert Citation</span>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close citation picker"
          className="p-0.5 rounded hover:bg-[#eae4d9] dark:hover:bg-[#2a2824] text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-200 transition-colors cursor-pointer"
        >
          <X className="w-3.5 h-3.5" />
        </button>
      </div>

      <div className="p-2 border-b border-[#ece8df] dark:border-[#2a2824]">
        <div className="relative flex items-center">
          <Search className="w-3.5 h-3.5 text-muted dark:text-zinc-400 absolute left-2.5 pointer-events-none" />
          <input
            ref={searchInputRef}
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search library papers..."
            aria-label="Search library papers"
            className="w-full pl-8 pr-3 py-1.5 text-xs font-sans rounded-lg border border-[#e2dcd2] dark:border-[#2e2b26] bg-[#faf9f5] dark:bg-[#151412] text-ink dark:text-zinc-100 placeholder:text-muted dark:placeholder:text-zinc-500 focus:outline-none focus:border-coral-500/60"
          />
        </div>
      </div>

      <div
        role="listbox"
        aria-label="Library papers"
        className="max-h-64 overflow-y-auto p-1.5 space-y-0.5"
      >
        {isLoading ? (
          <div className="py-6 flex items-center justify-center gap-2 text-xs text-muted dark:text-zinc-400">
            <Loader2 className="w-3.5 h-3.5 animate-spin" />
            <span>Loading library papers...</span>
          </div>
        ) : filteredPapers.length === 0 ? (
          <div className="py-6 px-3 text-center text-xs text-muted dark:text-zinc-400">
            {normalizedPapers.length === 0
              ? "No saved papers in your library yet."
              : "No matching papers found."}
          </div>
        ) : (
          filteredPapers.map((paper, idx) => {
            const isActive = idx === activeIndex;
            return (
              <button
                key={paper.id}
                type="button"
                role="option"
                aria-selected={isActive}
                onMouseEnter={() => setActiveIndex(idx)}
                onClick={() => onSelectPaper(paper)}
                className={cn(
                  "w-full text-left px-2.5 py-2 rounded-lg transition-colors cursor-pointer flex flex-col gap-0.5 font-sans",
                  isActive
                    ? "bg-coral-500/10 text-ink dark:text-zinc-100"
                    : "hover:bg-[#f5f1e8] dark:hover:bg-[#26231f] text-ink dark:text-zinc-200"
                )}
              >
                <div className="text-xs font-medium leading-snug line-clamp-2">
                  {paper.title || "Untitled Paper"}
                </div>
                <div className="flex items-center justify-between gap-2 text-[11px] text-muted dark:text-zinc-400">
                  <span className="truncate">{formatPaperSubtitle(paper)}</span>
                  <span className="shrink-0 px-1.5 py-0.5 rounded bg-[#f2ede4] dark:bg-[#2a2722] text-coral-700 dark:text-coral-300 font-medium">
                    {`\\cite{${paper.citeKey}}`}
                  </span>
                </div>
              </button>
            );
          })
        )}
      </div>
    </div>
  );
}
