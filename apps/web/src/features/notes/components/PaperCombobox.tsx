import { useState, useMemo, useRef, useEffect, useCallback } from "react";
import { ChevronDown, Search, Check, X } from "lucide-react";
import { cn } from "@/lib/utils";

export interface PaperOption {
  id: string;
  title: string;
  year?: number | null;
  authors?: string[] | null;
}

interface NormalizedPaperOption extends PaperOption {
  displayTitle: string;
}

export interface PaperComboboxProps {
  papers: PaperOption[];
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  ariaLabel?: string;
  emptyLabel?: string;
  allowClear?: boolean;
  className?: string;
}

export function PaperCombobox({
  papers,
  value,
  onChange,
  placeholder = "All Papers",
  ariaLabel = "Filter by paper",
  emptyLabel = "All Papers",
  allowClear = true,
  className,
}: PaperComboboxProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState<number>(-1);

  const containerRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);

  const normalizedPapers = useMemo<NormalizedPaperOption[]>(() => {
    const deduped = new Map<string, PaperOption>();
    for (const paper of papers) {
      if (!paper.id) continue;
      if (!deduped.has(paper.id)) {
        deduped.set(paper.id, paper);
      }
    }

    const unique = Array.from(deduped.values());
    const titleCounts = new Map<string, number>();
    for (const paper of unique) {
      const key = paper.title.trim().toLowerCase();
      titleCounts.set(key, (titleCounts.get(key) ?? 0) + 1);
    }

    return unique.map((paper) => {
      const key = paper.title.trim().toLowerCase();
      const hasDuplicateTitle = (titleCounts.get(key) ?? 0) > 1;
      const displayTitle =
        hasDuplicateTitle && paper.year != null
          ? `${paper.title} (${paper.year})`
          : paper.title;
      return {
        ...paper,
        displayTitle,
      };
    });
  }, [papers]);

  const filteredPapers = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return normalizedPapers;
    return normalizedPapers.filter((paper) => {
      const haystack = [
        paper.title,
        paper.displayTitle,
        paper.year != null ? String(paper.year) : "",
        ...(paper.authors ?? []),
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });
  }, [normalizedPapers, searchQuery]);

  const showEmptyOption = allowClear && searchQuery.trim().length === 0;

  type ComboboxEntry =
    | { kind: "empty"; id: string; label: string }
    | { kind: "paper"; id: string; paper: NormalizedPaperOption };

  const entries = useMemo<ComboboxEntry[]>(() => {
    const list: ComboboxEntry[] = [];
    if (showEmptyOption) {
      list.push({ kind: "empty", id: "", label: emptyLabel });
    }
    for (const paper of filteredPapers) {
      list.push({ kind: "paper", id: paper.id, paper });
    }
    return list;
  }, [showEmptyOption, emptyLabel, filteredPapers]);

  const selectedPaper = useMemo(
    () => normalizedPapers.find((p) => p.id === value) ?? null,
    [normalizedPapers, value]
  );

  const closeDropdown = useCallback((restoreFocus = false) => {
    setIsOpen(false);
    setSearchQuery("");
    setActiveIndex(-1);
    if (restoreFocus) {
      triggerRef.current?.focus();
    }
  }, []);

  const selectEntry = useCallback(
    (entryId: string) => {
      onChange(entryId);
      closeDropdown(true);
    },
    [onChange, closeDropdown]
  );

  useEffect(() => {
    if (!isOpen) return;
    const handleOutsideClick = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        closeDropdown(false);
      }
    };
    document.addEventListener("mousedown", handleOutsideClick);
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, [isOpen, closeDropdown]);

  useEffect(() => {
    if (isOpen) {
      searchInputRef.current?.focus();
      setActiveIndex(showEmptyOption && value === "" ? 0 : -1);
    }
    // Only reset on open transition
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (!isOpen) {
      if (e.key === "ArrowDown" || e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        setIsOpen(true);
      }
      return;
    }

    if (e.key === "Escape") {
      e.preventDefault();
      closeDropdown(true);
      return;
    }

    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (entries.length === 0) return;
      setActiveIndex((prev) => (prev < entries.length - 1 ? prev + 1 : 0));
      return;
    }

    if (e.key === "ArrowUp") {
      e.preventDefault();
      if (entries.length === 0) return;
      setActiveIndex((prev) => (prev > 0 ? prev - 1 : entries.length - 1));
      return;
    }

    if (e.key === "Enter") {
      e.preventDefault();
      if (activeIndex >= 0 && activeIndex < entries.length) {
        selectEntry(entries[activeIndex].id);
      } else if (entries.length > 0) {
        selectEntry(entries[0].id);
      }
    }
  };

  return (
    <div ref={containerRef} className={cn("relative font-sans", className)}>
      <button
        ref={triggerRef}
        type="button"
        role="combobox"
        aria-expanded={isOpen}
        aria-haspopup="listbox"
        aria-label={ariaLabel}
        onClick={() => setIsOpen((prev) => !prev)}
        onKeyDown={handleKeyDown}
        className={cn(
          "w-full flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg bg-canvas dark:bg-[#141311] border text-xs text-left transition-colors outline-none cursor-pointer",
          isOpen
            ? "border-coral-500 ring-1 ring-coral-500/20"
            : "border-hairline dark:border-[#332f29] hover:border-coral-500/50",
          selectedPaper ? "text-ink dark:text-zinc-100" : "text-muted dark:text-zinc-400"
        )}
      >
        <span className="truncate font-sans">
          {selectedPaper ? selectedPaper.displayTitle : placeholder}
        </span>
        <ChevronDown
          className={cn(
            "w-3.5 h-3.5 text-muted shrink-0 transition-transform duration-150",
            isOpen && "rotate-180"
          )}
        />
      </button>

      {isOpen && (
        <div className="absolute left-0 right-0 mt-1 z-40 rounded-xl bg-canvas dark:bg-[#1a1917] border border-hairline dark:border-[#332f29] shadow-xl overflow-hidden">
          {/* Sticky Search Input */}
          <div className="sticky top-0 p-2 border-b border-hairline dark:border-[#2a2723] bg-surface-soft/60 dark:bg-[#1f1d1a] space-y-1.5">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-muted absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                ref={searchInputRef}
                type="text"
                value={searchQuery}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  setActiveIndex(-1);
                }}
                onKeyDown={handleKeyDown}
                placeholder="Search papers..."
                aria-label="Search papers"
                className="w-full pl-8 pr-7 py-1.5 rounded-lg bg-canvas dark:bg-[#141311] border border-hairline dark:border-[#332f29] text-xs font-sans text-ink dark:text-zinc-100 outline-none focus:border-coral-500"
              />
              {searchQuery && (
                <button
                  type="button"
                  aria-label="Clear paper search"
                  onClick={() => {
                    setSearchQuery("");
                    setActiveIndex(-1);
                    searchInputRef.current?.focus();
                  }}
                  className="absolute right-2 top-1/2 -translate-y-1/2 text-muted hover:text-ink cursor-pointer"
                >
                  <X className="w-3 h-3" />
                </button>
              )}
            </div>
            <div className="flex items-center justify-between px-1 text-2xs font-sans tabular-nums text-muted">
              <span>
                {filteredPapers.length}{" "}
                {filteredPapers.length === 1 ? "paper" : "papers"}
              </span>
              {allowClear && value && (
                <button
                  type="button"
                  onClick={() => selectEntry("")}
                  className="text-coral-600 dark:text-coral-400 hover:underline font-medium cursor-pointer"
                >
                  Reset to {emptyLabel}
                </button>
              )}
            </div>
          </div>

          {/* Options Listbox */}
          <div
            role="listbox"
            aria-label={ariaLabel}
            className="max-h-60 overflow-y-auto py-1"
          >
            {entries.length === 0 ? (
              <div className="px-3 py-4 text-center text-xs font-sans text-muted">
                No matching papers found.
              </div>
            ) : (
              entries.map((entry, idx) => {
                const isSelected = value === entry.id;
                const isActive = idx === activeIndex;
                return (
                  <button
                    key={entry.kind === "empty" ? "__all__" : entry.id}
                    type="button"
                    role="option"
                    aria-selected={isSelected}
                    onClick={() => selectEntry(entry.id)}
                    onMouseEnter={() => setActiveIndex(idx)}
                    className={cn(
                      "w-full flex items-center justify-between gap-2 px-3 py-2 text-left text-xs font-sans transition-colors cursor-pointer",
                      isActive && "bg-surface-soft dark:bg-[#27241f]",
                      isSelected
                        ? "text-coral-700 dark:text-coral-400 font-medium bg-coral-500/8"
                        : "text-ink dark:text-zinc-200 hover:bg-surface-soft dark:hover:bg-[#27241f]"
                    )}
                  >
                    <span className="truncate">
                      {entry.kind === "empty" ? entry.label : entry.paper.displayTitle}
                    </span>
                    <span className="flex items-center gap-1.5 shrink-0">
                      {entry.kind === "paper" && entry.paper.year != null && (
                        <span className="text-2xs font-sans tabular-nums text-muted">
                          {entry.paper.year}
                        </span>
                      )}
                      {isSelected && <Check className="w-3.5 h-3.5 text-coral-500" />}
                    </span>
                  </button>
                );
              })
            )}
          </div>
        </div>
      )}
    </div>
  );
}
