import React, { useMemo, useState, useRef, useCallback, useEffect } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { MathRenderer } from "./MathRenderer";
import { MermaidRenderer } from "./MermaidRenderer";
import { cn } from "@/lib/utils";
import type { CitationBadgeData } from "@/types/dashboard";
import {
  deriveShortPaperLabel,
  isPageOnlyConcept,
  type PaperTabMeta,
} from "@/features/reader/utils/paperColorPalette";

export interface AcademicMarkdownRendererProps {
  content: string;
  className?: string;
  citations?: CitationBadgeData[];
  onCitationClick?: (citation: CitationBadgeData | null | string, citId?: string) => void;
  onWikilinkClick?: (target: string) => void;
  isStreaming?: boolean;
  showPaperPrefix?: boolean;
  documentMetaById?: Record<string, PaperTabMeta>;
  isMultiPaper?: boolean;
}

export interface ConceptPillProps {
  concept: string;
  citation?: CitationBadgeData | null;
  citId?: string;
  paperPrefix?: string;
  dotColor?: string;
  isPaperLabel?: boolean;
  onClick?: (citation: CitationBadgeData | null | string, citId?: string) => void;
}

/**
 * Formats a concept title by separating PascalCase/camelCase into human-readable words with spaces,
 * replacing underscores with spaces, sanitizing verbose prompt instructions (e.g. from visual inspection tools),
 * and normalizing whitespace.
 * e.g. "SelectiveAttention" -> "Selective Attention"
 * e.g. "Table 3: transcribe all contents..." -> "Table 3"
 */
export function formatConceptTitle(raw: string, maxLength = 28): string {
  if (!raw) return "";
  let text = raw.trim();

  // 1. Academic entity prefix (e.g. "Table 3: transcribe...", "Figure 1: architecture...")
  const entityMatch = text.match(
    /^(Table\s*\d+|Figure\s*\d+|Bảng\s*\d+|Hình\s*\d+|Eq(?:uation)?\.?\s*\d+)/i
  );
  if (entityMatch && (text.includes(":") || text.includes("\n") || text.length > 25)) {
    const matched = entityMatch[1].trim();
    const parts = matched.split(/\s+/);
    if (parts.length === 2) {
      const prefix = parts[0];
      const normalizedPrefix = prefix.charAt(0).toUpperCase() + prefix.slice(1).toLowerCase();
      return `${normalizedPrefix} ${parts[1]}`;
    }
    return matched;
  }

  // 2. Strip prompt directives like ": transcribe...", ": extract...", ": trích xuất..."
  text = text.replace(
    /\s*:\s*(?:transcribe|extract|trích xuất|lấy|chi tiết|read|xem|đọc|analyze)[\s\S]*/i,
    ""
  );

  // 3. Take first line if multiline
  text = text.split("\n")[0].trim();

  // 4. If there's a colon and left side is concise (<= 30 chars), keep the entity name
  if (text.includes(":") && text.split(":")[0].trim().length <= 30) {
    text = text.split(":")[0].trim();
  }

  let formatted = text.replace(/_+/g, " ").trim();
  formatted = formatted.replace(/([a-z\d])([A-Z])/g, "$1 $2");
  formatted = formatted.replace(/([A-Z]+)([A-Z][a-z])/g, "$1 $2");
  formatted = formatted.replace(/\s+/g, " ").trim();

  if (formatted.length > maxLength) {
    formatted = formatted.slice(0, Math.max(1, maxLength - 3)).trimEnd() + "...";
  }

  return formatted;
}

function normalizeKey(str: string): string {
  return str.normalize("NFC").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "");
}

function getCitationPageNumber(citation?: CitationBadgeData | null): number | undefined {
  if (!citation) return undefined;
  const page = citation.page ?? citation.page_number ?? (citation.bbox ? citation.bbox[4] : undefined);
  return typeof page === "number" && !Number.isNaN(page) ? page : undefined;
}

function findNumericCitation(
  numStr: string,
  citations?: CitationBadgeData[]
): CitationBadgeData | null {
  if (!citations || citations.length === 0) return null;
  const trimmed = numStr.trim();
  if (!/^\d+$/.test(trimmed)) return null;
  const byCitId = citations.find((c) => c.citation_id === `cit_${trimmed}`);
  if (byCitId) return byCitId;
  const idx = parseInt(trimmed, 10) - 1;
  if (idx >= 0 && idx < citations.length) {
    return citations[idx];
  }
  return null;
}

const VIETNAMESE_DIACRITIC_RE =
  /[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]/i;

const GENERIC_EN_STOPWORDS = new Set([
  "the",
  "this",
  "that",
  "these",
  "those",
  "we",
  "our",
  "in",
  "on",
  "for",
  "with",
  "from",
  "table",
  "figure",
  "fig",
  "section",
  "paper",
  "preprint",
  "abstract",
  "introduction",
  "conclusion",
  "state",
  "however",
  "moreover",
]);

function stripLeadingSectionNumber(label: string): string {
  return label.replace(/^\d+(?:\.\d+)*\s+/, "").trim();
}

function extractEnglishTechnicalKeyword(
  matched: CitationBadgeData | null | undefined,
  shortPaperName: string,
  matchedTitle?: string
): string | undefined {
  if (!matched) return undefined;
  const normPaper = normalizeKey(shortPaperName);
  const normFullTitle = matchedTitle ? normalizeKey(matchedTitle) : "";

  // 1. Prefer English section / concept_name from chunk metadata when available
  const rawSection = matched.concept_name?.trim();
  if (
    rawSection &&
    !isPageOnlyConcept(rawSection) &&
    !VIETNAMESE_DIACRITIC_RE.test(rawSection)
  ) {
    const cleanedSec = stripLeadingSectionNumber(rawSection);
    const normSec = normalizeKey(cleanedSec);
    if (cleanedSec && normSec !== normPaper && normSec !== normFullTitle) {
      return cleanedSec;
    }
  }

  // 2. Extract canonical technical keyword/phrase (Multi-Word Capitalized, Hyphenated, or Acronym) from snippet
  const snippet = (matched.snippet || matched.content || "").trim();
  if (snippet && !VIETNAMESE_DIACRITIC_RE.test(snippet)) {
    const multiWordMatches =
      snippet.match(
        /\b(?:[A-Z][a-zA-Z0-9]+(?:\s+[A-Z][a-zA-Z0-9-]+){1,2}|[A-Z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)+|[A-Z]{3,}[0-9-]*)\b/g
      ) || [];
    for (const cand of multiWordMatches) {
      const trimmed = cand.trim();
      const firstWord = trimmed.split(/\s+/)[0].toLowerCase();
      if (GENERIC_EN_STOPWORDS.has(firstWord) && !trimmed.includes("-")) {
        continue;
      }
      const normCand = normalizeKey(trimmed);
      if (
        normCand.length >= 3 &&
        normCand !== normPaper &&
        normCand !== normFullTitle &&
        !normPaper.includes(normCand)
      ) {
        return trimmed;
      }
    }
  }

  const page = getCitationPageNumber(matched);
  return page ? `p.${page}` : undefined;
}

function resolveCitationLabelAndPrefix(
  matched: CitationBadgeData | null | undefined,
  explicitLabel?: string,
  fallbackConcept?: string,
  isMultiPaper = false,
  documentMetaById?: Record<string, PaperTabMeta>
): { concept: string; paperPrefix?: string; dotColor?: string; isPaperLabel?: boolean } {
  const docId = matched?.document_id || matched?.paper_id || "";
  const docMeta = docId && documentMetaById ? documentMetaById[docId] : undefined;
  const matchedTitle = matched?.paper_title?.trim() || matched?.document_title?.trim();
  const shortPaperName = docMeta?.shortLabel || deriveShortPaperLabel(matchedTitle) || "";
  const dotColor = isMultiPaper ? docMeta?.color : undefined;

  const isSourceVietnamese =
    VIETNAMESE_DIACRITIC_RE.test(matchedTitle || "") ||
    VIETNAMESE_DIACRITIC_RE.test(matched?.snippet || matched?.content || "");

  const rawExplicit = explicitLabel?.trim();
  let cleanExplicit = rawExplicit && !isPageOnlyConcept(rawExplicit) ? rawExplicit : undefined;
  if (cleanExplicit && !isSourceVietnamese && VIETNAMESE_DIACRITIC_RE.test(cleanExplicit)) {
    cleanExplicit = extractEnglishTechnicalKeyword(matched, shortPaperName, matchedTitle);
  }

  const rawMatchedConcept = matched?.concept_name?.trim();
  const isTitleLeak = Boolean(
    rawMatchedConcept && matchedTitle && rawMatchedConcept === matchedTitle
  );
  let cleanMatchedConcept =
    rawMatchedConcept && !isTitleLeak && !isPageOnlyConcept(rawMatchedConcept)
      ? stripLeadingSectionNumber(rawMatchedConcept)
      : undefined;
  if (
    cleanMatchedConcept &&
    !isSourceVietnamese &&
    VIETNAMESE_DIACRITIC_RE.test(cleanMatchedConcept)
  ) {
    cleanMatchedConcept = undefined;
  }

  const rawFallback = fallbackConcept?.trim();
  const cleanFallback =
    rawFallback && !isPageOnlyConcept(rawFallback) && !/^(?:cit_)?\d+$/i.test(rawFallback)
      ? rawFallback
      : undefined;

  const semanticConcept = cleanExplicit || cleanMatchedConcept || cleanFallback;

  if (!semanticConcept) {
    const label = shortPaperName || "Source";
    return {
      concept: label,
      paperPrefix: undefined,
      dotColor,
      isPaperLabel: Boolean(shortPaperName),
    };
  }

  if (isMultiPaper && shortPaperName) {
    if (normalizeKey(formatConceptTitle(semanticConcept)) === normalizeKey(shortPaperName)) {
      return {
        concept: shortPaperName,
        paperPrefix: undefined,
        dotColor,
        isPaperLabel: true,
      };
    }
    return {
      concept: semanticConcept,
      paperPrefix: shortPaperName,
      dotColor,
      isPaperLabel: false,
    };
  }

  return {
    concept: semanticConcept,
    paperPrefix: undefined,
    dotColor: undefined,
    isPaperLabel: false,
  };
}

function findBestCitationMatch(
  conceptName: string,
  pageNum?: number,
  chunkId?: string,
  citations?: CitationBadgeData[]
): CitationBadgeData | null {
  if (!citations || citations.length === 0) return null;

  // 0. Purely numeric index mapping (e.g. [Cite:2], [Cite:3])
  const trimmedConcept = conceptName.trim();
  if (/^\d+$/.test(trimmedConcept) && citations.length > 0) {
    return findNumericCitation(trimmedConcept, citations);
  }

  // 1. Direct chunk ID / citation ID match
  if (chunkId) {
    const byId = citations.find(
      (c) => c.citation_id === chunkId || c.paper_id === chunkId || c.document_id === chunkId
    );
    if (byId) return byId;
  }

  // 2. Direct page match if page is specified
  if (pageNum && !isNaN(pageNum)) {
    const byPage = citations.find((c) => getCitationPageNumber(c) === pageNum);
    if (byPage) return byPage;
  }

  const cleanConcept = normalizeKey(conceptName);

  // 3. Exact normalized match on concept_name
  const byConcept = citations.find(
    (c) => c.concept_name && normalizeKey(c.concept_name) === cleanConcept
  );
  if (byConcept) return byConcept;

  // 4. Exact normalized match on paper_title
  const byTitle = citations.find(
    (c) => c.paper_title && normalizeKey(c.paper_title) === cleanConcept
  );
  if (byTitle) return byTitle;

  // 5. Keyword match: words in conceptName contained in citation concept_name, snippet, or content
  const formatted = formatConceptTitle(conceptName);
  const words = formatted
    .toLowerCase()
    .split(/\s+/)
    .filter((w) => w.length > 2);

  if (words.length > 0) {
    let bestScore = 0;
    let bestMatch: CitationBadgeData | null = null;
    for (const c of citations) {
      const text = `${c.concept_name || ""} ${c.snippet || ""} ${c.content || ""}`.toLowerCase();
      const score = words.filter((w) => text.includes(w)).length;
      if (score > bestScore) {
        bestScore = score;
        bestMatch = c;
      }
    }
    if (bestMatch && bestScore > 0) {
      return bestMatch;
    }
  }

  // 6. Default to first citation
  return citations[0] || null;
}

export function ConceptPill({
  concept,
  citation,
  citId,
  paperPrefix,
  dotColor,
  isPaperLabel,
  onClick,
}: ConceptPillProps) {
  const [isHovered, setIsHovered] = useState(false);
  const [popoverCoords, setPopoverCoords] = useState<{
    left: number;
    top?: number;
    bottom?: number;
    width: number;
  } | null>(null);
  const pillContainerRef = useRef<HTMLSpanElement | null>(null);
  const closeTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    return () => {
      if (closeTimerRef.current) {
        clearTimeout(closeTimerRef.current);
      }
    };
  }, []);

  const pageNumber = getCitationPageNumber(citation) ?? 1;
  const paperTitle = citation?.paper_title || citation?.document_title;
  const snippet =
    citation?.snippet ||
    citation?.content ||
    paperTitle ||
    "Đoạn bằng chứng khoa học trích xuất từ tài liệu học thuật.";

  const resolvedCitId = citId || citation?.citation_id || "cit_1";
  const displayName = isPaperLabel
    ? concept.length > 28
      ? `${concept.slice(0, 25).trimEnd()}...`
      : concept
    : formatConceptTitle(concept);
  const accessibleLabel = paperPrefix ? `${paperPrefix} · ${displayName}` : displayName;
  const popoverHeaderTitle = paperTitle || displayName;

  const openPopover = () => {
    if (closeTimerRef.current) {
      clearTimeout(closeTimerRef.current);
      closeTimerRef.current = null;
    }
    const el = pillContainerRef.current;
    if (el && typeof window !== "undefined") {
      const rect = el.getBoundingClientRect();
      if (rect.width > 0 || rect.height > 0) {
        const vw = window.innerWidth;
        const vh = window.innerHeight;
        const margin = 12;
        const width = Math.min(320, Math.max(220, vw - margin * 2));
        const rawLeft = rect.left + rect.width / 2 - width / 2;
        const left = Math.max(margin, Math.min(vw - width - margin, rawLeft));
        const preferBelow = rect.top < 200;
        setPopoverCoords(
          preferBelow
            ? { left, top: Math.min(vh - margin, rect.bottom + 8), width }
            : { left, bottom: Math.max(margin, vh - rect.top + 8), width }
        );
      } else {
        setPopoverCoords(null);
      }
    }
    setIsHovered(true);
  };

  const scheduleClosePopover = () => {
    if (closeTimerRef.current) {
      clearTimeout(closeTimerRef.current);
    }
    closeTimerRef.current = setTimeout(() => {
      setIsHovered(false);
    }, 100);
  };

  return (
    <span
      ref={pillContainerRef}
      className="relative inline-block align-baseline my-0.5"
      onMouseEnter={openPopover}
      onMouseLeave={scheduleClosePopover}
    >
      <button
        type="button"
        data-testid="concept-pill"
        data-citation-id={resolvedCitId}
        aria-label={accessibleLabel}
        onClick={(e) => {
          e.stopPropagation();
          onClick?.(citation || null, resolvedCitId);
        }}
        className={cn(
          "inline-flex items-center gap-1 px-1.5 py-0.5 mx-0.5 rounded-md text-[11px] font-sans font-medium leading-tight transition-all cursor-pointer align-baseline select-none",
          "bg-[#f4efe6] hover:bg-[#ede5d8] text-[#38342e] hover:text-[#141413] border border-[#e3ded3]/90 hover:border-[#cc785c]",
          "dark:bg-[#22211e] dark:hover:bg-[#2a2824] dark:text-[#dcd7cc] dark:hover:text-[#f5f3ed] dark:border-[#38342e] dark:hover:border-[#cc785c]",
          "shadow-2xs active:scale-95"
        )}
      >
        {dotColor ? (
          <span
            data-testid="citation-paper-dot"
            className="w-1.5 h-1.5 rounded-full shrink-0"
            style={{ backgroundColor: dotColor }}
            aria-hidden="true"
          />
        ) : (
          <span className="text-[10px] opacity-70 text-[#cc785c]" aria-hidden="true">
            ↪
          </span>
        )}
        {paperPrefix && (
          <span className="opacity-70 font-normal truncate max-w-[90px]">{paperPrefix} ·</span>
        )}
        <span className="truncate max-w-[180px]">{displayName}</span>
        <span data-testid="citation-badge" className="hidden" aria-hidden="true" />
      </button>

      {isHovered && (
        <span
          role="tooltip"
          data-testid="concept-preview-popover"
          onMouseEnter={openPopover}
          onMouseLeave={scheduleClosePopover}
          style={
            popoverCoords
              ? {
                  position: "fixed",
                  left: `${popoverCoords.left}px`,
                  width: `${popoverCoords.width}px`,
                  ...(popoverCoords.top !== undefined
                    ? { top: `${popoverCoords.top}px` }
                    : { bottom: `${popoverCoords.bottom}px` }),
                }
              : undefined
          }
          className={cn(
            popoverCoords
              ? "block z-[70] p-3 rounded-lg shadow-xl pointer-events-auto"
              : "block absolute z-50 bottom-full left-1/2 -translate-x-1/2 mb-2 w-72 sm:w-80 p-3 rounded-lg shadow-xl pointer-events-auto",
            "bg-[#1c1b18] text-[#e8e4dc] border border-[#38342e]",
            "animate-in fade-in zoom-in-95 duration-150 text-left"
          )}
        >
          <span className="flex items-center justify-between gap-2 mb-2 pb-1.5 border-b border-[#38342e]/80">
            <span className="text-[11px] font-medium text-[#a8a29e] truncate flex items-center gap-1.5">
              {dotColor ? (
                <span
                  data-testid="popover-paper-dot"
                  className="w-2 h-2 rounded-full shrink-0"
                  style={{ backgroundColor: dotColor }}
                  aria-hidden="true"
                />
              ) : (
                <span className="text-[#cc785c]">↪</span>
              )}
              <span className="truncate">{popoverHeaderTitle}</span>
            </span>
            <span
              data-testid="popover-page-badge"
              className="shrink-0 px-1.5 py-0.5 rounded text-[10px] font-sans tabular-nums font-semibold bg-[#2a2723] text-[#cc785c] border border-[#3f3b35]"
            >
              Page {pageNumber}
            </span>
          </span>
          <span className="block text-xs leading-relaxed text-[#c4beb3] max-h-36 overflow-y-auto italic">
            "{snippet}"
          </span>
        </span>
      )}
    </span>
  );
}

/**
 * Strips standard YAML frontmatter (delimited by --- or ```yaml), single-line metadata dumps,
 * and raw multiline key-value metadata headers from the beginning of markdown content.
 */
export function sanitizeFrontmatter(content: string): string {
  if (!content) return "";
  let text = content;
  // 1. Strip standard YAML frontmatter blocks with or without leading whitespace
  text = text.replace(/^\s*---\s*[\s\S]*?---\s*/, "");
  // 2. Strip raw YAML code fences if present at the start
  text = text.replace(/^\s*```ya?ml\s*[\s\S]*?```\s*/i, "");
  // 3. Strip multiline raw key-value headers (case-insensitive)
  text = text.replace(/^(?:\s*(?:title|slug|source_document_id|id|document_id|created_at|updated_at):\s*.*(?:\n|$))+/i, "");
  // 4. Strip single-line space-separated metadata dumps
  text = text.replace(/^\s*title:\s*.*?\s+slug:\s*.*?\s+source_document_id:\s*[^\s\n]+(?:\n|$)/i, "");
  return text.trimStart();
}

/**
 * Normalizes LaTeX display math and bracketed math expressions so KaTeX renders them
 * cleanly in dedicated blocks, and sanitizes broken citation artifacts.
 */
function normalizeMathAndDelimiters(content: string): string {
  if (!content) return "";
  let text = sanitizeFrontmatter(content);

  // 0. Sanitize broken LaTeX citation tokens e.g. [^\text{cit}], [^{\text{cit}}], [^\text{cit_1}], [^\text{cit}_1], [^cit]
  text = text.replace(
    /\[\^?\{?\\?text\{cit(?:_?(\d+))?\}?\}?(?:_?(\d+))?\]/g,
    (_, n1, n2) => {
      const num = n1 || n2;
      return num ? `[${num}]` : "";
    }
  );
  text = text.replace(/\[\^cit\]/g, "");

  // 1. Convert standard LaTeX display math \[ ... \] to \n\n$$ ... $$\n\n
  text = text.replace(/\\\[([\s\S]*?)\\\]/g, (_, g) => `\n\n$$${g.trim()}$$\n\n`);

  // 2. Convert standard LaTeX inline math \( ... \) to $ ... $ before markdown stripping
  text = text.replace(/\\\(([\s\S]*?)\\\)/g, (_, g) => `$${g.trim()}$`);

  // 3. Convert bracket-enclosed LaTeX math formulas:
  // e.g. [ \mathrm{Attention}(Q,K,V) ... ] or [ \displaystyle ... ]
  text = text.replace(
    /(?:^|\n)\s*\[\s*(\\(?:mathrm|mathbf|mathit|frac|sum|int|prod|begin|sqrt|alpha|beta|gamma|lambda|sigma|theta|omega|nabla|partial)[\s\S]*?)\s*\]\s*(?:\n|$)/g,
    (_, g) => `\n\n$$${g.trim()}$$\n\n`
  );

  return text;
}

function parseInlineCitationsAndMath(
  text: string,
  citations?: CitationBadgeData[],
  onCitationClick?: (citation: CitationBadgeData | null | string, citId?: string) => void,
  onWikilinkClick?: (target: string) => void,
  isMultiPaper = false,
  documentMetaById?: Record<string, PaperTabMeta>
): React.ReactNode {
  // Regex matches:
  // 0. [[concept-or-slug]] (wikilink)
  // 1. [Cite:N|Label] or [cite:concept_name] or [cite:chunk_id:page:concept_name]
  // 2. [ ↪ concept_name ]
  // 3. [1], [2], [^1], [^2], [^cit_x], [cit_x]
  // 4. [ConceptName] (e.g. [Architecture])
  // 5. $...$ (inline math)
  // 6. \(...\) (LaTeX inline math)
  const regex =
    /(\[\[[^\]]+\]\]|\[(?:cite|Cite):[^\]]+\]|\[\s*↪\s*[^\]]+\]|\[\d+(?:\s*,\s*\d+)+\]|\[\^?\d+\]|\[\^(?:cit_)?[\w-]+\]|\[cit_[\w-]+\]|\[[A-Z][\w\s-]{1,50}\]|\$(?:\\.|[^$\n])+\$|\\\((?:\\.|(?!\\\))[^\n])+\\\))/g;
  const parts = text.split(regex);
  if (parts.length === 1) return text;

  type LastPillMeta = {
    citId: string;
    docKey: string;
    pageNum?: number;
    normalizedLabel: string;
  };

  const nodes: React.ReactNode[] = [];
  let lastPill: LastPillMeta | null = null;
  let pendingWhitespace = "";

  const flushWhitespace = () => {
    if (pendingWhitespace) {
      nodes.push(pendingWhitespace);
      pendingWhitespace = "";
    }
  };

  const pushPill = (
    key: number,
    concept: string,
    matched: CitationBadgeData | null | undefined,
    citId: string,
    paperPrefix?: string,
    dotColor?: string,
    isPaperLabel?: boolean
  ) => {
    const normalizedLabel = normalizeKey(
      isPaperLabel ? concept : formatConceptTitle(concept)
    );
    const pageNum = getCitationPageNumber(matched);
    const docKey = matched?.document_id || matched?.paper_id || paperPrefix || "";
    const dedupeCitId = matched?.citation_id || (matched ? citId : "");

    const isDuplicate =
      lastPill !== null &&
      ((Boolean(dedupeCitId) &&
        lastPill.docKey === docKey &&
        lastPill.citId === dedupeCitId) ||
        (lastPill.docKey === docKey &&
          (lastPill.pageNum ?? "") === (pageNum ?? "") &&
          lastPill.normalizedLabel === normalizedLabel));

    if (isDuplicate) {
      // Drop whitespace between consecutive duplicate pills so punctuation attaches cleanly
      pendingWhitespace = "";
      return;
    }

    flushWhitespace();
    nodes.push(
      <ConceptPill
        key={key}
        concept={concept}
        citation={matched}
        citId={citId}
        paperPrefix={paperPrefix}
        dotColor={dotColor}
        isPaperLabel={isPaperLabel}
        onClick={onCitationClick}
      />
    );
    lastPill = { citId: dedupeCitId, docKey, pageNum, normalizedLabel };
  };

  for (let index = 0; index < parts.length; index++) {
    const part = parts[index];
    if (!part) continue;

    // Preserve whitespace-only gaps until we know whether the next token is a duplicate pill
    if (/^\s+$/.test(part)) {
      if (lastPill !== null) {
        pendingWhitespace += part;
      } else {
        nodes.push(part);
      }
      continue;
    }

    // 0. Wikilink [[concept-or-slug]] or [[slug|display_text]]
    if (part.startsWith("[[") && part.endsWith("]]") && part.length > 4) {
      flushWhitespace();
      lastPill = null;
      const raw = part.slice(2, -2).trim();
      let slug = raw;
      let displayText = raw;
      if (raw.includes("|")) {
        const [s, ...rest] = raw.split("|");
        slug = s.trim();
        displayText = rest.join("|").trim();
      }
      nodes.push(
        <button
          key={index}
          type="button"
          data-testid="wikilink-pill"
          data-slug={slug}
          onClick={(e) => {
            e.stopPropagation();
            onWikilinkClick?.(slug);
          }}
          className="inline font-medium text-[#c15f3e] hover:text-[#a04828] dark:text-[#e07b5a] dark:hover:text-[#f09a7d] hover:underline underline-offset-2 transition-colors cursor-pointer select-text mx-0.5"
          title={`Khái niệm học thuật: ${slug}`}
        >
          {displayText}
        </button>
      );
      continue;
    }

    // 1. Explicit [Cite:N|Label] or [cite:...] concept tag
    if ((part.startsWith("[cite:") || part.startsWith("[Cite:")) && part.endsWith("]")) {
      const rawInner = part.slice(6, -1).trim();
      const pipeIdx = rawInner.indexOf("|");
      const refPart = (pipeIdx >= 0 ? rawInner.slice(0, pipeIdx) : rawInner).trim();
      const explicitLabel = pipeIdx >= 0 ? rawInner.slice(pipeIdx + 1).trim() : "";

      if (/^\d+$/.test(refPart)) {
        const matched = findNumericCitation(refPart, citations);
        if (!matched) {
          flushWhitespace();
          lastPill = null;
          nodes.push(part);
          continue;
        }
        const citId = matched.citation_id || `cit_${refPart}`;
        const { concept, paperPrefix, dotColor, isPaperLabel } = resolveCitationLabelAndPrefix(
          matched,
          explicitLabel,
          undefined,
          isMultiPaper,
          documentMetaById
        );
        pushPill(index, concept, matched, citId, paperPrefix, dotColor, isPaperLabel);
        continue;
      }

      const segments = refPart.split(":");
      const conceptName = segments[segments.length - 1].trim();
      const pageStr = segments.length >= 2 ? segments[segments.length - 2] : "";
      const pageNum = parseInt(pageStr, 10);
      let chunkId = segments.length >= 3 ? segments[0] : "";

      if (!chunkId && /^\d+$/.test(conceptName)) {
        chunkId = `cit_${conceptName}`;
      }

      const matched = findBestCitationMatch(
        conceptName,
        isNaN(pageNum) ? undefined : pageNum,
        chunkId,
        citations
      );

      // If numeric citation index is ungrounded (out of bounds), preserve as plain text
      if (!matched && /^\d+$/.test(conceptName)) {
        flushWhitespace();
        lastPill = null;
        nodes.push(part);
        continue;
      }

      const citId = matched?.citation_id || chunkId || "cit_1";
      const { concept, paperPrefix, dotColor, isPaperLabel } = resolveCitationLabelAndPrefix(
        matched,
        explicitLabel,
        /^\d+$/.test(conceptName) ? undefined : conceptName,
        isMultiPaper,
        documentMetaById
      );
      pushPill(index, concept, matched, citId, paperPrefix, dotColor, isPaperLabel);
      continue;
    }

    // 1b. Literal [ ↪ concept_name ] tag
    const literalArrowMatch = part.match(/^\[\s*↪\s*([^\]]+)\]$/);
    if (literalArrowMatch) {
      const conceptName = literalArrowMatch[1].trim();
      const matched = findBestCitationMatch(conceptName, undefined, undefined, citations);
      const citId = matched?.citation_id || "cit_1";
      const { concept, paperPrefix, dotColor, isPaperLabel } = resolveCitationLabelAndPrefix(
        matched,
        undefined,
        conceptName,
        isMultiPaper,
        documentMetaById
      );
      pushPill(index, concept, matched, citId, paperPrefix, dotColor, isPaperLabel);
      continue;
    }

    // 1c. Comma-separated numeric citation list e.g. [1, 2] or [1, 3, 5]
    const multiNumCitMatch = part.match(/^\[(\d+(?:\s*,\s*\d+)+)\]$/);
    if (multiNumCitMatch) {
      const nums = multiNumCitMatch[1].split(",").map((s) => s.trim()).filter(Boolean);
      const resolvedItems = nums.map((numStr) => {
        const matched = findNumericCitation(numStr, citations);
        return { numStr, matched };
      });
      if (resolvedItems.some((it) => Boolean(it.matched))) {
        resolvedItems.forEach(({ numStr, matched }, subIdx) => {
          if (!matched) return;
          const citId = matched.citation_id || `cit_${numStr}`;
          const { concept, paperPrefix, dotColor, isPaperLabel } =
            resolveCitationLabelAndPrefix(
              matched,
              undefined,
              undefined,
              isMultiPaper,
              documentMetaById
            );
          pushPill(
            index * 1000 + subIdx,
            concept,
            matched,
            citId,
            paperPrefix,
            dotColor,
            isPaperLabel
          );
        });
        continue;
      }
      flushWhitespace();
      lastPill = null;
      nodes.push(part);
      continue;
    }

    // 2. Numbered citation marker like [1], [2], [^1], [cit_1]
    const numCitMatch = part.match(/^\[(?:\^?([\w-]+))\]$/);
    if (numCitMatch) {
      const rawCitId = numCitMatch[1];
      const citId = rawCitId.startsWith("cit_") ? rawCitId : `cit_${rawCitId}`;
      const numericPart = rawCitId.replace(/\D/g, "");
      const numIndex = numericPart ? parseInt(numericPart, 10) - 1 : -1;

      const matchedCitation =
        citations?.find((c) => c.citation_id === rawCitId || c.citation_id === citId) ||
        (numIndex >= 0 && citations && citations[numIndex] ? citations[numIndex] : null);

      if (!matchedCitation) {
        flushWhitespace();
        lastPill = null;
        nodes.push(part);
        continue;
      }

      const { concept, paperPrefix, dotColor, isPaperLabel } = resolveCitationLabelAndPrefix(
        matchedCitation,
        undefined,
        undefined,
        isMultiPaper,
        documentMetaById
      );
      pushPill(
        index,
        concept,
        matchedCitation,
        matchedCitation.citation_id || citId,
        paperPrefix,
        dotColor,
        isPaperLabel
      );
      continue;
    }

    // 3. Bracketed concept name e.g. [Architecture]
    const conceptBracketMatch = part.match(/^\[([A-Z][\w\s-]{1,50})\]$/);
    if (conceptBracketMatch) {
      const candidate = conceptBracketMatch[1].trim();
      const matched = findBestCitationMatch(candidate, undefined, undefined, citations);

      if (matched) {
        const { concept, paperPrefix, dotColor, isPaperLabel } = resolveCitationLabelAndPrefix(
          matched,
          undefined,
          candidate,
          isMultiPaper,
          documentMetaById
        );
        pushPill(
          index,
          concept,
          matched,
          matched.citation_id || "cit_1",
          paperPrefix,
          dotColor,
          isPaperLabel
        );
        continue;
      }
    }

    // 4. Inline LaTeX math \( ... \)
    if (part.startsWith("\\(") && part.endsWith("\\)") && part.length > 4) {
      flushWhitespace();
      lastPill = null;
      nodes.push(
        <MathRenderer
          key={index}
          math={part.slice(2, -2).trim()}
          className="text-coral-600 dark:text-amber-400 px-0.5 inline-block align-middle font-serif"
        />
      );
      continue;
    }

    // 5. Inline math $ ... $
    if (part.startsWith("$") && part.endsWith("$") && part.length > 2) {
      flushWhitespace();
      lastPill = null;
      nodes.push(
        <MathRenderer
          key={index}
          math={part.slice(1, -1).trim()}
          className="text-coral-600 dark:text-amber-400 px-0.5 inline-block align-middle font-serif"
        />
      );
      continue;
    }

    flushWhitespace();
    lastPill = null;
    nodes.push(part);
  }

  flushWhitespace();
  return nodes;
}

function renderFormattedNode(
  node: React.ReactNode,
  citations?: CitationBadgeData[],
  onCitationClick?: (citation: CitationBadgeData | null | string, citId?: string) => void,
  onWikilinkClick?: (target: string) => void,
  isMultiPaper = false,
  documentMetaById?: Record<string, PaperTabMeta>
): React.ReactNode {
  if (typeof node === "string") {
    return parseInlineCitationsAndMath(
      node,
      citations,
      onCitationClick,
      onWikilinkClick,
      isMultiPaper,
      documentMetaById
    );
  }
  if (Array.isArray(node)) {
    return React.Children.map(node, (child) =>
      renderFormattedNode(
        child,
        citations,
        onCitationClick,
        onWikilinkClick,
        isMultiPaper,
        documentMetaById
      )
    );
  }
  return node;
}

const REMARK_PLUGINS = [remarkGfm];

function areAcademicMarkdownPropsEqual(
  prev: AcademicMarkdownRendererProps,
  next: AcademicMarkdownRendererProps
): boolean {
  return (
    prev.content === next.content &&
    prev.isStreaming === next.isStreaming &&
    prev.className === next.className &&
    prev.showPaperPrefix === next.showPaperPrefix &&
    prev.isMultiPaper === next.isMultiPaper &&
    prev.citations === next.citations &&
    prev.documentMetaById === next.documentMetaById
  );
}

/**
 * Pre-processes content to separate Math blocks ($$...$$ / \[...\]) from Markdown content,
 * renders Mermaid diagrams for architecture/mindmaps, and handles inline citation chips.
 */
export const AcademicMarkdownRenderer = React.memo(function AcademicMarkdownRenderer({
  content,
  className,
  citations,
  onCitationClick: onCitationClickProp,
  onWikilinkClick: onWikilinkClickProp,
  isStreaming = false,
  showPaperPrefix,
  documentMetaById,
  isMultiPaper,
}: AcademicMarkdownRendererProps) {
  const onCitationClickRef = useRef(onCitationClickProp);
  onCitationClickRef.current = onCitationClickProp;
  const onWikilinkClickRef = useRef(onWikilinkClickProp);
  onWikilinkClickRef.current = onWikilinkClickProp;

  const onCitationClick = useCallback(
    (citation: CitationBadgeData | null | string, citId?: string) => {
      onCitationClickRef.current?.(citation, citId);
    },
    []
  );
  const onWikilinkClick = useCallback((target: string) => {
    onWikilinkClickRef.current?.(target);
  }, []);
  // 1. Split block math ($$...$$) so KaTeX renders blocks cleanly without markdown interference
  const segments = useMemo(() => {
    if (!content) return [];
    const normalized = normalizeMathAndDelimiters(content);
    const parts = normalized.split("$$");
    return parts.map((part, index) => ({
      isMathBlock: index % 2 === 1,
      text: part,
    }));
  }, [content]);

  const effectiveShowPaperPrefix = useMemo(() => {
    if (isMultiPaper !== undefined) return isMultiPaper;
    if (showPaperPrefix !== undefined) return showPaperPrefix;
    if (!citations || citations.length === 0) return false;
    const distinctDocIds = new Set(
      citations
        .map((c) => c.document_id || c.paper_id)
        .filter((id): id is string => Boolean(id))
    );
    return distinctDocIds.size >= 2;
  }, [isMultiPaper, showPaperPrefix, citations]);

  return (
    <div
      className={cn(
        "space-y-3 font-sans text-xs sm:text-sm leading-[1.55] tracking-normal text-[#141413] dark:text-[#f5f3ed] select-text",
        className
      )}
    >
      {segments.map((seg, idx) => {
        if (seg.isMathBlock) {
          return (
            <div
              key={idx}
              className="my-3 p-3.5 rounded-xl bg-[#f7f4ee] dark:bg-[#21201d] border border-[#e5dfd4] dark:border-[#38332c] text-center overflow-x-auto text-coral-600 dark:text-amber-400 shadow-2xs"
            >
              <MathRenderer math={seg.text.trim()} block />
            </div>
          );
        }

        return (
          <ReactMarkdown
            key={idx}
            remarkPlugins={REMARK_PLUGINS}
            components={{
              h1: ({ children }) => (
                <h1 className="font-serif text-lg sm:text-xl font-medium tracking-tight text-[#141413] dark:text-zinc-100 mt-4 mb-2 first:mt-0">
                  {renderFormattedNode(children, citations, onCitationClick, onWikilinkClick, effectiveShowPaperPrefix, documentMetaById)}
                </h1>
              ),
              h2: ({ children }) => (
                <h2 className="font-serif text-base sm:text-lg font-medium tracking-tight text-[#141413] dark:text-zinc-100 mt-3.5 mb-2 first:mt-0 pb-1 border-b border-hairline/60 dark:border-zinc-800">
                  {renderFormattedNode(children, citations, onCitationClick, onWikilinkClick, effectiveShowPaperPrefix, documentMetaById)}
                </h2>
              ),
              h3: ({ children }) => (
                <h3 className="font-serif text-sm sm:text-base font-medium text-[#141413] dark:text-zinc-100 mt-3 mb-1.5 first:mt-0">
                  {renderFormattedNode(children, citations, onCitationClick, onWikilinkClick, effectiveShowPaperPrefix, documentMetaById)}
                </h3>
              ),
              h4: ({ children }) => (
                <h4 className="font-serif text-xs sm:text-sm font-semibold text-[#141413] dark:text-zinc-200 mt-2.5 mb-1 first:mt-0">
                  {renderFormattedNode(children, citations, onCitationClick, onWikilinkClick, effectiveShowPaperPrefix, documentMetaById)}
                </h4>
              ),
              p: ({ children }) => (
                <p className="my-2 leading-[1.55] text-[#3d3d3a] dark:text-zinc-200">
                  {renderFormattedNode(children, citations, onCitationClick, onWikilinkClick, effectiveShowPaperPrefix, documentMetaById)}
                </p>
              ),
              ul: ({ children }) => (
                <ul className="list-disc pl-5 my-2.5 space-y-1 marker:text-primary dark:marker:text-coral-400">
                  {children}
                </ul>
              ),
              ol: ({ children }) => (
                <ol className="list-decimal pl-5 my-2.5 space-y-1 marker:text-primary dark:marker:text-coral-400 font-sans">
                  {children}
                </ol>
              ),
              li: ({ children }) => (
                <li className="leading-[1.55] pl-1 text-[#3d3d3a] dark:text-zinc-200">
                  {renderFormattedNode(children, citations, onCitationClick, onWikilinkClick, effectiveShowPaperPrefix, documentMetaById)}
                </li>
              ),
              strong: ({ children }) => (
                <strong className="font-semibold text-[#141413] dark:text-zinc-100">
                  {renderFormattedNode(children, citations, onCitationClick, onWikilinkClick, effectiveShowPaperPrefix, documentMetaById)}
                </strong>
              ),
              em: ({ children }) => (
                <em className="italic text-[#3d3d3a] dark:text-zinc-200">
                  {renderFormattedNode(children, citations, onCitationClick, onWikilinkClick, effectiveShowPaperPrefix, documentMetaById)}
                </em>
              ),
              blockquote: ({ children }) => (
                <blockquote className="border-l-2 border-primary/60 dark:border-primary/40 pl-3.5 py-1 my-3 italic text-muted dark:text-zinc-400 bg-surface-soft/40 dark:bg-[#201e1b]/40 rounded-r-md">
                  {renderFormattedNode(children, citations, onCitationClick, onWikilinkClick, effectiveShowPaperPrefix, documentMetaById)}
                </blockquote>
              ),
              code: ({ className: codeClassName, children, ...props }) => {
                const match = /language-(\w+)/.exec(codeClassName || "");
                const language = match ? match[1] : "";
                const codeString = String(children || "").replace(/\n$/, "");

                // Check for Mermaid diagram
                if (
                  language === "mermaid" ||
                  (!language &&
                    typeof children === "string" &&
                    /^\s*(graph|flowchart|sequenceDiagram|classDiagram|stateDiagram|erDiagram|journey|gantt|pie|gitGraph|mindmap|timeline)/m.test(
                      children
                    ))
                ) {
                  if (!codeString || codeString.trim() === "undefined" || codeString.trim().length < 5) {
                    return null;
                  }
                  return <MermaidRenderer key={codeString} chart={codeString} />;
                }

                const isInline = !codeClassName && typeof children === "string" && !children.includes("\n");

                // Check for inline math `$formula$`
                if (
                  isInline &&
                  typeof children === "string" &&
                  children.startsWith("$") &&
                  children.endsWith("$") &&
                  children.length > 2
                ) {
                  return (
                    <MathRenderer
                      math={children.slice(1, -1)}
                      className="text-coral-600 dark:text-amber-400 px-0.5 inline-block align-middle font-serif"
                    />
                  );
                }

                // Check for citation marker like [^cit_x] or [cit_x] or [1] or cite:...
                if (
                  isInline &&
                  typeof children === "string" &&
                  /^(\^?cit_[\w-]+|\^\d+|\d+|cite:[\w:-]+)$/.test(children)
                ) {
                  const rawText = children;
                  if (rawText.startsWith("cite:")) {
                    const conceptName = rawText.slice(5).split(":").pop() || "Khái niệm";
                    const matched =
                      citations?.find(
                        (c) =>
                          (c.concept_name && c.concept_name.toLowerCase() === conceptName.toLowerCase()) ||
                          (c.paper_title && c.paper_title.toLowerCase() === conceptName.toLowerCase())
                      ) ||
                      citations?.[0] ||
                      null;
                    const { concept, paperPrefix, dotColor, isPaperLabel } = resolveCitationLabelAndPrefix(
                      matched,
                      undefined,
                      conceptName,
                      effectiveShowPaperPrefix,
                      documentMetaById
                    );
                    return (
                      <ConceptPill
                        concept={concept}
                        citation={matched}
                        citId={matched?.citation_id || "cit_1"}
                        paperPrefix={paperPrefix}
                        dotColor={dotColor}
                        isPaperLabel={isPaperLabel}
                        onClick={onCitationClick}
                      />
                    );
                  }

                  const rawCitId = rawText.replace(/^\^/, "");
                  const citId = rawCitId.startsWith("cit_") ? rawCitId : `cit_${rawCitId}`;
                  const numPart = rawCitId.replace(/\D/g, "");
                  const numIdx = numPart ? parseInt(numPart, 10) - 1 : -1;
                  const matched =
                    citations?.find((c) => c.citation_id === rawCitId || c.citation_id === citId) ||
                    (numIdx >= 0 && citations && citations[numIdx] ? citations[numIdx] : null);

                  if (!matched) {
                    return `[${children}]`;
                  }

                  const { concept, paperPrefix, dotColor, isPaperLabel } = resolveCitationLabelAndPrefix(
                    matched,
                    undefined,
                    undefined,
                    effectiveShowPaperPrefix,
                    documentMetaById
                  );

                  return (
                    <ConceptPill
                      concept={concept}
                      citation={matched}
                      citId={matched.citation_id || citId}
                      paperPrefix={paperPrefix}
                      dotColor={dotColor}
                      isPaperLabel={isPaperLabel}
                      onClick={onCitationClick}
                    />
                  );
                }

                if (isInline) {
                  return (
                    <code
                      className="px-1.5 py-0.5 rounded bg-[#f0eae1] dark:bg-[#262420] text-primary dark:text-coral-400 font-mono text-[11px] sm:text-xs border border-[#e5dfd4] dark:border-[#38332c]"
                      {...props}
                    >
                      {children}
                    </code>
                  );
                }

                return (
                  <pre className="my-3 p-3 rounded-xl bg-[#201e1b] dark:bg-[#141311] text-zinc-100 font-mono text-xs overflow-x-auto border border-[#38332c] shadow-xs">
                    <code className={codeClassName} {...props}>
                      {children}
                    </code>
                  </pre>
                );
              },
              table: ({ children }) => (
                <div className="my-3 w-full overflow-x-auto rounded-lg border border-hairline dark:border-[#38332c]">
                  <table className="w-full table-auto text-left border-collapse text-xs">
                    {children}
                  </table>
                </div>
              ),
              thead: ({ children }) => (
                <thead className="bg-surface-soft dark:bg-[#25221e] border-b border-hairline dark:border-[#38332c]">
                  {children}
                </thead>
              ),
              th: ({ children }) => (
                <th className="px-2.5 sm:px-3 py-2 font-semibold text-ink dark:text-zinc-100 border-r border-hairline/60 dark:border-[#38332c] last:border-r-0 align-top first:min-w-[96px]">
                  {renderFormattedNode(children, citations, onCitationClick, onWikilinkClick, effectiveShowPaperPrefix, documentMetaById)}
                </th>
              ),
              td: ({ children }) => (
                <td className="px-2.5 sm:px-3 py-2 border-b border-hairline/60 dark:border-[#38332c] border-r border-hairline/40 dark:border-[#38332c] last:border-r-0 text-[#3d3d3a] dark:text-zinc-200 align-top first:min-w-[96px]">
                  {renderFormattedNode(children, citations, onCitationClick, onWikilinkClick, effectiveShowPaperPrefix, documentMetaById)}
                </td>
              ),
              a: ({ href, children, ...props }) => {
                const anyProps = props as Record<string, unknown>;
                const isFootnote =
                  Boolean(anyProps["data-footnote-ref"]) ||
                  (typeof href === "string" && href.startsWith("#user-content-fn-"));

                if (isFootnote) {
                  const rawChildText = Array.isArray(children)
                    ? children.map(String).join("")
                    : typeof children === "string"
                    ? children
                    : "";
                  const rawCitId = rawChildText
                    ? rawChildText.replace(/^\^/, "")
                    : href?.replace(/^#user-content-fn-/, "") || "";
                  const citId = rawCitId.startsWith("cit_") ? rawCitId : `cit_${rawCitId}`;
                  const numPart = rawCitId.replace(/\D/g, "");
                  const numIdx = numPart ? parseInt(numPart, 10) - 1 : -1;
                  const matched =
                    citations?.find((c) => c.citation_id === rawCitId || c.citation_id === citId) ||
                    (numIdx >= 0 && citations && citations[numIdx] ? citations[numIdx] : null);

                  if (!matched) {
                    return `[${rawCitId}]`;
                  }

                  const { concept, paperPrefix, dotColor, isPaperLabel } = resolveCitationLabelAndPrefix(
                    matched,
                    undefined,
                    undefined,
                    effectiveShowPaperPrefix,
                    documentMetaById
                  );

                  return (
                    <ConceptPill
                      concept={concept}
                      citation={matched}
                      citId={matched.citation_id || citId}
                      paperPrefix={paperPrefix}
                      dotColor={dotColor}
                      isPaperLabel={isPaperLabel}
                      onClick={onCitationClick}
                    />
                  );
                }

                return (
                  <a
                    href={href}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-primary hover:underline font-medium inline-flex items-center gap-0.5"
                    {...props}
                  >
                    {children}
                  </a>
                );
              },
            }}
          >
            {seg.text}
          </ReactMarkdown>
        );
      })}

      {/* Subtle Inline Streaming Caret: Only renders immediately adjacent to streaming text, never on empty stream */}
      {isStreaming && Boolean(content && content.trim()) && (
        <span
          data-testid="typing-caret"
          className="inline-block w-1 h-3.5 ml-1 rounded-full bg-[#cc785c]/80 dark:bg-coral-400/80 align-middle animate-pulse"
          aria-hidden="true"
        />
      )}
    </div>
  );
}, areAcademicMarkdownPropsEqual);
