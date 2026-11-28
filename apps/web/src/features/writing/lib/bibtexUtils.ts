export interface BibtexPaperInput {
  id?: string | null;
  title?: string | null;
  authors?: string[] | string | null;
  publication_year?: number | null;
  year?: number | null;
  arxiv_id?: string | null;
}

export interface AttributionBibtexInput {
  id: string;
  title: string;
  year?: number | null;
  document_id?: string | null;
  arxiv_id?: string | null;
  bibtex_key?: string | null;
  bibtex_entry?: string | null;
}

const STOP_WORDS = new Set([
  "a",
  "an",
  "the",
  "of",
  "on",
  "in",
  "for",
  "to",
  "and",
  "with",
  "by",
]);

function normalizeAuthorList(authors?: string[] | string | null): string[] {
  if (Array.isArray(authors)) {
    return authors.map((a) => String(a).trim()).filter(Boolean);
  }
  if (typeof authors === "string" && authors.trim()) {
    return authors
      .split(/\s+and\s+|;/i)
      .map((a) => a.trim())
      .filter(Boolean);
  }
  return [];
}

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/**
 * Generate a deterministic BibTeX citation key mirroring backend conventions:
 * `<firstAuthorLast><year><firstNonStopwordTitleWord>` (lowercase alphanumeric).
 */
export function buildCiteKeyFromPaper(paper: BibtexPaperInput): string {
  const authorList = normalizeAuthorList(paper.authors);
  let firstAuthorLast = "scholar";
  if (authorList.length > 0) {
    const firstAuthor = authorList[0];
    const lastRaw = firstAuthor.includes(",")
      ? firstAuthor.split(",", 1)[0].trim()
      : (firstAuthor.split(/\s+/).pop() ?? firstAuthor);
    const cleanedLast = lastRaw.replace(/[^a-zA-Z0-9]/g, "").toLowerCase();
    if (cleanedLast) {
      firstAuthorLast = cleanedLast;
    }
  }

  const rawYear = paper.publication_year ?? paper.year;
  const yearMatch =
    rawYear !== null && rawYear !== undefined
      ? String(rawYear).match(/\b(19\d{2}|20\d{2})\b/)
      : null;
  const yearStr = yearMatch
    ? yearMatch[1]
    : rawYear !== null && rawYear !== undefined && String(rawYear).trim()
    ? String(rawYear).replace(/[^0-9]/g, "")
    : "";

  const titleWords = (paper.title || "")
    .split(/\s+/)
    .map((w) => w.replace(/[^a-zA-Z0-9]/g, "").toLowerCase())
    .filter(Boolean);

  const fallbackTok =
    (paper.id || "ref")
      .replace(/[^a-zA-Z0-9]/g, "")
      .toLowerCase()
      .slice(0, 10) || "ref";

  const firstWord =
    titleWords.find((w) => !STOP_WORDS.has(w)) ?? titleWords[0] ?? fallbackTok;

  return `${firstAuthorLast}${yearStr}${firstWord}`;
}

/**
 * Build a normalized `@article{...}` BibTeX entry from paper metadata.
 */
export function buildBibtexEntryFromPaper(
  paper: BibtexPaperInput,
  citeKey: string
): string {
  const authorList = normalizeAuthorList(paper.authors);
  const authorBib = authorList.length > 0 ? authorList.join(" and ") : "Unknown";
  const titleBib =
    (paper.title || "Untitled Paper").replace(/[{}]/g, "").trim() ||
    "Untitled Paper";
  const rawYear = paper.publication_year ?? paper.year;
  const yearBib =
    rawYear !== null && rawYear !== undefined && String(rawYear).trim()
      ? String(rawYear).trim()
      : "n.d.";

  const fields = [
    `  author={${authorBib}}`,
    `  title={${titleBib}}`,
    `  year={${yearBib}}`,
  ];

  if (paper.arxiv_id && String(paper.arxiv_id).trim()) {
    fields.push(`  eprint={${String(paper.arxiv_id).trim()}}`);
    fields.push("  archivePrefix={arXiv}");
  }

  return `@article{${citeKey},\n${fields.join(",\n")}\n}`;
}

/**
 * Idempotently insert a BibTeX entry into `currentBib` when its `citeKey` is not already present.
 */
export function upsertBibtexEntry(
  currentBib: string,
  citeKey: string,
  entry: string
): { bibContent: string; inserted: boolean } {
  const cleanKey = citeKey.trim();
  const cleanEntry = entry.trim();
  if (!cleanKey || !cleanEntry) {
    return { bibContent: currentBib, inserted: false };
  }

  const existingPattern = new RegExp(
    `@\\w+\\{\\s*${escapeRegExp(cleanKey)}\\s*,`,
    "i"
  );
  if (existingPattern.test(currentBib)) {
    return { bibContent: currentBib, inserted: false };
  }

  const trimmedCurrent = currentBib.trimEnd();
  const nextBib = trimmedCurrent
    ? `${trimmedCurrent}\n\n${cleanEntry}\n`
    : `${cleanEntry}\n`;

  return { bibContent: nextBib, inserted: true };
}

/**
 * Resolve `{ citeKey, bibEntry }` from a `SourceAttributionItem`, falling back to deterministic generation.
 */
export function resolveAttributionBibtex(item: AttributionBibtexInput): {
  citeKey: string;
  bibEntry: string;
} {
  const paperLike: BibtexPaperInput = {
    id: item.document_id || item.id,
    title: item.title,
    publication_year: item.year ?? null,
    arxiv_id: item.arxiv_id ?? null,
  };
  const citeKey = item.bibtex_key?.trim() || buildCiteKeyFromPaper(paperLike);
  const bibEntry =
    item.bibtex_entry?.trim() || buildBibtexEntryFromPaper(paperLike, citeKey);

  return { citeKey, bibEntry };
}

/**
 * Insert `\cite{citeKey}` at `selectionRange`, or right before `\end{document}`, or at EOF.
 */
export function insertCitationCommandIntoTex(
  currentTex: string,
  citeKey: string,
  selectionRange?: { start: number; end: number } | null
): { texContent: string; nextCursor: number } {
  const citeCmd = `\\cite{${citeKey}}`;

  if (
    selectionRange &&
    selectionRange.start >= 0 &&
    selectionRange.end >= selectionRange.start &&
    selectionRange.end <= currentTex.length
  ) {
    const texContent =
      currentTex.slice(0, selectionRange.start) +
      citeCmd +
      currentTex.slice(selectionRange.end);
    return {
      texContent,
      nextCursor: selectionRange.start + citeCmd.length,
    };
  }

  const endDocIdx = currentTex.lastIndexOf("\\end{document}");
  if (endDocIdx >= 0) {
    const before = currentTex.slice(0, endDocIdx);
    const needsLeadingSpace =
      before.length > 0 && !before.endsWith(" ") && !before.endsWith("\n");
    const insertion = `${needsLeadingSpace ? " " : ""}${citeCmd}\n`;
    const texContent = before + insertion + currentTex.slice(endDocIdx);
    return {
      texContent,
      nextCursor: before.length + insertion.length,
    };
  }

  const needsSpace =
    currentTex.length > 0 &&
    !currentTex.endsWith(" ") &&
    !currentTex.endsWith("\n");
  const texContent = `${currentTex}${needsSpace ? " " : ""}${citeCmd}`;
  return {
    texContent,
    nextCursor: texContent.length,
  };
}
