export const TAB_ACCENT_COLORS = [
  "#cc785c",
  "#6366f1",
  "#10b981",
  "#d97706",
  "#0ea5e9",
] as const;

export interface PaperTabMeta {
  color: string;
  shortLabel: string;
}

export interface SessionPaperDescriptor {
  id: string;
  title?: string | null;
  filename?: string | null;
  publication_year?: number | null;
  year?: number | null;
}

const STOP_WORDS = new Set([
  "a",
  "an",
  "the",
  "of",
  "in",
  "on",
  "for",
  "and",
  "or",
  "to",
  "with",
  "is",
  "are",
]);

/**
 * Returns true when a citation label carries only a page reference (e.g. "Page 2", "Trang 4", "p. 3")
 * rather than a semantic concept or section title.
 */
export function isPageOnlyConcept(label?: string | null): boolean {
  if (!label) return false;
  const trimmed = label.trim();
  if (!trimmed) return false;
  return /^(?:page|trang|pg\.?|p\.?|tr\.?)\s*#?\d+$/i.test(trimmed);
}

/**
 * Derives a compact, human-readable paper label from a document title or filename.
 * Examples:
 * - "BERT: Pre-training of Deep Bidirectional Transformers" -> "BERT"
 * - "Attention Is All You Need" -> "Attention"
 * - "LoRA: Low-Rank Adaptation..." -> "LoRA"
 * - "Self-RAG: Learning to Retrieve..." -> "Self-RAG"
 */
export function deriveShortPaperLabel(
  title?: string | null,
  filename?: string | null
): string {
  const cleanTitle = title?.trim();
  const rawSource =
    cleanTitle && cleanTitle !== "Tài liệu trích dẫn"
      ? cleanTitle
      : filename
          ?.trim()
          .replace(/\.pdf$/i, "")
          .replace(/[_]+/g, " ")
          .trim() || "";

  if (!rawSource) return "";

  const primary = rawSource.split(/[:\n]|(?:\s+[–—-]\s+)/)[0].trim();
  if (!primary || primary === "Tài liệu trích dẫn") return "";

  let words = primary.split(/\s+/).filter(Boolean);
  if (words.length > 1 && STOP_WORDS.has(words[0].toLowerCase())) {
    words = words.slice(1);
  }
  if (words.length === 0) return "";

  const first = words[0];
  if (first.length > 14) return `${first.slice(0, 13)}…`;

  if (words.length > 1 && !STOP_WORDS.has(words[1].toLowerCase())) {
    const two = `${first} ${words[1]}`;
    if (two.length <= 14) return two;
  }

  return first;
}

/**
 * Computes deterministic tab accent colors and disambiguated short labels
 * for all open papers in a `/reading` session.
 */
export function getSessionPaperMeta(
  openDocumentIds: string[],
  documents: SessionPaperDescriptor[]
): Record<string, PaperTabMeta> {
  const docMap = new Map(documents.map((doc) => [doc.id, doc]));
  const baseEntries = openDocumentIds.map((docId, idx) => {
    const doc = docMap.get(docId);
    const color = TAB_ACCENT_COLORS[idx % TAB_ACCENT_COLORS.length];
    const baseLabel =
      deriveShortPaperLabel(doc?.title, doc?.filename) || `Paper ${idx + 1}`;
    const rawYear = doc?.publication_year ?? doc?.year ?? null;
    const year =
      typeof rawYear === "number" && Number.isFinite(rawYear) && rawYear > 0
        ? rawYear
        : null;
    return { docId, color, baseLabel, year };
  });

  const groups = new Map<string, typeof baseEntries>();
  for (const entry of baseEntries) {
    const key = entry.baseLabel.toLowerCase();
    const list = groups.get(key) ?? [];
    list.push(entry);
    groups.set(key, list);
  }

  const result: Record<string, PaperTabMeta> = {};

  for (const group of groups.values()) {
    if (group.length === 1) {
      const only = group[0];
      result[only.docId] = { color: only.color, shortLabel: only.baseLabel };
      continue;
    }

    const years = group.map((item) => item.year);
    const allHaveDistinctYears =
      years.every((yr): yr is number => yr !== null) &&
      new Set(years).size === group.length;

    group.forEach((item, groupIdx) => {
      if (allHaveDistinctYears && item.year !== null) {
        const yy = String(item.year).slice(-2).padStart(2, "0");
        result[item.docId] = {
          color: item.color,
          shortLabel: `${item.baseLabel} '${yy}`,
        };
      } else {
        result[item.docId] = {
          color: item.color,
          shortLabel:
            groupIdx === 0
              ? item.baseLabel
              : `${item.baseLabel} #${groupIdx + 1}`,
        };
      }
    });
  }

  return result;
}
