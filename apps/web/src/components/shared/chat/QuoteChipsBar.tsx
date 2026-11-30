import { Quote, X } from "lucide-react";
import type { BoundingBox } from "@/types/api";
import { deriveShortPaperLabel } from "@/features/reader/utils/paperColorPalette";
import { cn } from "@/lib/utils";

export interface QueuedQuoteItem {
  id: string;
  text: string;
  sourceLabel: string;
  documentId?: string | null;
  pageNumber?: number | null;
  bbox?: BoundingBox | null;
  bboxes?: BoundingBox[] | null;
  filePath?: string | null;
  lineStart?: number | null;
  lineEnd?: number | null;
}

export const MAX_QUEUED_QUOTES = 5;

let quoteIdSeq = 0;

export function buildQuoteDedupeKey(
  q: Pick<
    QueuedQuoteItem,
    "text" | "documentId" | "pageNumber" | "filePath" | "lineStart" | "lineEnd"
  >
): string {
  return [
    q.text.trim(),
    q.documentId ?? "",
    q.pageNumber ?? "",
    q.filePath ?? "",
    q.lineStart ?? "",
    q.lineEnd ?? "",
  ].join("::");
}

export function appendQueuedQuote(
  prev: QueuedQuoteItem[],
  incoming: Omit<QueuedQuoteItem, "id"> & { id?: string }
): QueuedQuoteItem[] {
  const cleanText = incoming.text.trim();
  if (!cleanText) return prev;
  const normalized: QueuedQuoteItem = {
    ...incoming,
    id: incoming.id || `quote-${Date.now()}-${++quoteIdSeq}`,
    text: cleanText,
  };
  const key = buildQuoteDedupeKey(normalized);
  if (prev.some((item) => buildQuoteDedupeKey(item) === key)) {
    return prev;
  }
  if (prev.length >= MAX_QUEUED_QUOTES) {
    return prev;
  }
  return [...prev, normalized];
}

export function formatReadingQuoteSourceLabel(
  documentTitle?: string | null,
  pageNumber?: number | null,
  filename?: string | null
): string {
  const shortTitle =
    deriveShortPaperLabel(documentTitle, filename) ||
    documentTitle?.trim() ||
    "Document";
  return pageNumber != null ? `${shortTitle} · p.${pageNumber}` : shortTitle;
}

export function formatWritingQuoteSourceLabel(
  filePath: string,
  lineStart?: number | null,
  lineEnd?: number | null
): string {
  if (lineStart != null && lineEnd != null && lineEnd !== lineStart) {
    return `${filePath}:${lineStart}-${lineEnd}`;
  }
  if (lineStart != null) {
    return `${filePath}:${lineStart}`;
  }
  return filePath;
}

export function normalizeQuotesMetadata(
  raw: unknown
): QueuedQuoteItem[] | undefined {
  if (!Array.isArray(raw) || raw.length === 0) return undefined;
  const normalized: QueuedQuoteItem[] = [];
  raw.forEach((entry, idx) => {
    if (!entry || typeof entry !== "object") return;
    const obj = entry as Record<string, unknown>;
    const text = String(
      obj.text ?? obj.content ?? obj.excerpt ?? obj.quote ?? ""
    ).trim();
    if (!text) return;

    const documentId =
      typeof obj.documentId === "string"
        ? obj.documentId
        : typeof obj.document_id === "string"
        ? obj.document_id
        : null;

    const rawPage = obj.pageNumber ?? obj.page_number ?? obj.page;
    const pageNumber =
      typeof rawPage === "number" && Number.isFinite(rawPage) ? rawPage : null;

    const filePath =
      typeof obj.filePath === "string"
        ? obj.filePath
        : typeof obj.file_path === "string"
        ? obj.file_path
        : typeof obj.file === "string"
        ? obj.file
        : null;

    const rawLineStart = obj.lineStart ?? obj.line_start;
    const lineStart =
      typeof rawLineStart === "number" && Number.isFinite(rawLineStart)
        ? rawLineStart
        : null;

    const rawLineEnd = obj.lineEnd ?? obj.line_end;
    const lineEnd =
      typeof rawLineEnd === "number" && Number.isFinite(rawLineEnd)
        ? rawLineEnd
        : null;

    const rawBbox = obj.bbox;
    const bbox =
      Array.isArray(rawBbox) && rawBbox.length === 5
        ? (rawBbox as BoundingBox)
        : null;

    const rawBboxes = obj.bboxes;
    const bboxes = Array.isArray(rawBboxes)
      ? (rawBboxes.filter((b) => Array.isArray(b) && b.length === 5) as BoundingBox[])
      : null;

    const rawSource =
      obj.sourceLabel ??
      obj.source_label ??
      obj.source ??
      obj.document_title ??
      obj.title;

    let sourceLabel = typeof rawSource === "string" ? rawSource.trim() : "";
    if (!sourceLabel) {
      if (filePath) {
        sourceLabel = formatWritingQuoteSourceLabel(
          filePath,
          lineStart,
          lineEnd
        );
      } else if (pageNumber != null) {
        sourceLabel = `Document · p.${pageNumber}`;
      } else {
        sourceLabel = "Quote";
      }
    }

    normalized.push({
      id:
        typeof obj.id === "string" && obj.id
          ? obj.id
          : `hydrated-quote-${idx}`,
      text,
      sourceLabel,
      documentId,
      pageNumber,
      bbox,
      bboxes,
      filePath,
      lineStart,
      lineEnd,
    });
  });
  return normalized.length > 0 ? normalized : undefined;
}

export interface QuoteChipsBarProps {
  quotes?: QueuedQuoteItem[] | null;
  variant?: "composer" | "bubble";
  onRemoveQuote?: (id: string) => void;
  onQuoteClick?: (quote: QueuedQuoteItem) => void;
  className?: string;
}

export function QuoteChipsBar({
  quotes,
  variant = "composer",
  onRemoveQuote,
  onQuoteClick,
  className,
}: QuoteChipsBarProps) {
  if (!quotes || quotes.length === 0) {
    return null;
  }

  const isComposer = variant === "composer";

  return (
    <div
      data-testid={
        isComposer ? "composer-quote-chips-bar" : "bubble-quote-chips-bar"
      }
      aria-label={isComposer ? "Queued quotes" : "Quoted passages"}
      className={cn(
        "flex flex-wrap items-center gap-1.5 font-sans tabular-nums",
        isComposer ? "px-4 pt-3 pb-0.5" : "pt-0.5",
        className
      )}
    >
      {quotes.map((quote, idx) => {
        const chipTestId = `${variant}-quote-chip-${idx}`;

        if (isComposer) {
          return (
            <div
              key={quote.id || idx}
              data-testid={chipTestId}
              className="inline-flex items-center gap-1.5 max-w-full rounded-xl border border-coral-500/25 bg-coral-50/80 dark:bg-coral-950/30 text-ink dark:text-zinc-200 px-2.5 py-1 text-xs font-sans tabular-nums shadow-2xs animate-in fade-in"
            >
              <button
                type="button"
                onClick={() => onQuoteClick?.(quote)}
                title={
                  onQuoteClick
                    ? `Jump to ${quote.sourceLabel}`
                    : quote.text
                }
                className={cn(
                  "inline-flex items-center gap-1.5 min-w-0 text-left",
                  onQuoteClick ? "cursor-pointer" : "cursor-default"
                )}
              >
                <Quote className="w-3 h-3 text-coral-600 dark:text-coral-400 shrink-0" />
                <span className="font-semibold text-coral-800 dark:text-coral-300 shrink-0 whitespace-nowrap">
                  {quote.sourceLabel}
                </span>
                <span className="truncate max-w-[160px] sm:max-w-[220px] text-muted dark:text-zinc-400">
                  &ldquo;{quote.text}&rdquo;
                </span>
              </button>
              {onRemoveQuote && (
                <button
                  type="button"
                  data-testid={`remove-quote-chip-${idx}`}
                  aria-label="Remove quote"
                  title="Remove quote"
                  onClick={() => onRemoveQuote(quote.id)}
                  className="p-0.5 rounded-full text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-100 hover:bg-black/10 dark:hover:bg-white/10 transition-colors cursor-pointer shrink-0"
                >
                  <X className="w-3 h-3" />
                </button>
              )}
            </div>
          );
        }

        return (
          <button
            key={quote.id || idx}
            type="button"
            data-testid={chipTestId}
            onClick={() => onQuoteClick?.(quote)}
            title={`Jump to ${quote.sourceLabel}`}
            className={cn(
              "inline-flex items-center gap-1.5 max-w-full rounded-full border border-[#e2dcd2] dark:border-[#3b362e] bg-[#f7f4ee] dark:bg-[#1d1c19] hover:border-coral-500/45 hover:bg-coral-50/70 dark:hover:bg-coral-950/30 text-ink dark:text-zinc-200 px-2.5 py-1 text-2xs font-sans tabular-nums transition-colors text-left shadow-2xs",
              onQuoteClick ? "cursor-pointer" : "cursor-default"
            )}
          >
            <Quote className="w-3 h-3 text-coral-600 dark:text-coral-400 shrink-0" />
            <span className="font-semibold text-coral-800 dark:text-coral-300 shrink-0 whitespace-nowrap">
              {quote.sourceLabel}
            </span>
            <span className="truncate max-w-[150px] sm:max-w-[210px] text-muted dark:text-zinc-400">
              &ldquo;{quote.text}&rdquo;
            </span>
          </button>
        );
      })}
    </div>
  );
}
