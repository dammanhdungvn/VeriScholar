import { useState } from "react";
import {
  BookOpen,
  FileText,
  ExternalLink,
  ChevronDown,
  ChevronUp,
  Loader2,
} from "lucide-react";
import { AccessStatusBadge } from "@/components/ui/AccessStatusBadge";
import { AcademicMarkdownRenderer } from "@/components/shared/AcademicMarkdownRenderer";
import type { ScholarlyPaper } from "../api/discoveryApi";

export function formatScholarlyAuthors(authors?: string[]): string {
  if (!authors || authors.length === 0) {
    return "Unknown authors";
  }
  if (authors.length <= 2) {
    return authors.join(", ");
  }
  return `${authors[0]}, ${authors[1]} et al.`;
}

export function sanitizeAcademicTitle(title: string): string {
  if (!title) return "";
  let clean = title;

  // Replace common LaTeX math symbols and arrows
  clean = clean.replace(/\\to\b|\\rightarrow\b/g, " -> ");
  clean = clean.replace(/\\leftarrow\b/g, " <- ");
  clean = clean.replace(/\\leftrightarrow\b/g, " <-> ");
  clean = clean.replace(/\\pm\b/g, " ± ");
  clean = clean.replace(/\\times\b/g, " × ");
  clean = clean.replace(/\\cdot\b/g, " · ");
  clean = clean.replace(/\\leq\b/g, " <= ");
  clean = clean.replace(/\\geq\b/g, " >= ");
  clean = clean.replace(/\\neq\b/g, " != ");
  clean = clean.replace(/\\approx\b/g, " ≈ ");
  clean = clean.replace(/\\infty\b/g, " ∞ ");

  // Greek letters
  clean = clean.replace(/\\mu\b/g, "mu");
  clean = clean.replace(/\\alpha\b/g, "alpha");
  clean = clean.replace(/\\beta\b/g, "beta");
  clean = clean.replace(/\\gamma\b/g, "gamma");
  clean = clean.replace(/\\theta\b/g, "theta");
  clean = clean.replace(/\\lambda\b/g, "lambda");
  clean = clean.replace(/\\pi\b/g, "pi");
  clean = clean.replace(/\\sigma\b/g, "sigma");

  // LaTeX text formatting commands: \text{abc}, \mathbf{abc}, etc.
  clean = clean.replace(/\\(?:text|mathbf|mathit|mathrm|mathcal|mathbb)\{([^}]*)\}/g, "$1");

  // Remove remaining curly braces
  clean = clean.replace(/[{}]/g, "");

  // Remove stray backslashes before words
  clean = clean.replace(/\\([a-zA-Z]+)/g, "$1");
  clean = clean.replace(/\\/g, "");

  // Remove all $ delimiters
  clean = clean.replace(/\$/g, "");

  // Collapse whitespace
  clean = clean.replace(/\s+/g, " ").trim();

  return clean;
}

export function cleanScholarlyAbstract(
  rawAbstract?: string | null,
  paperTitle?: string
): { preview: string; markdown: string } {
  if (!rawAbstract) return { preview: "", markdown: "" };
  let md = rawAbstract.trim();

  // 1. Strip standard YAML frontmatter if present
  md = md.replace(/^---\s*[\s\S]*?---\s*/, "");

  // 2. Normalize flattened markdown headings and list items (e.g. "text. ## Authors:" -> "text.\n\n## Authors:")
  md = md.replace(/([^\n])[ \t]+(##+\s+)/g, "$1\n\n$2");
  md = md.replace(/([^\n])[ \t]+(-\s+)/g, "$1\n$2");

  // 3. Strip duplicate title header line at start if it matches paperTitle or starts with # <Title>
  if (paperTitle) {
    const cleanTitle = paperTitle.replace(/[-/\\^$*+?.()|[\]{}]/g, "\\$&");
    const titleRegex = new RegExp(`^#+\\s*${cleanTitle}[^\\n]*(?:\\n+|$)`, "i");
    md = md.replace(titleRegex, "").trim();
  }

  // 4. Generate clean plaintext preview:
  // If there is an explicit Abstract section, extract it for the preview
  const abstractSectionMatch = md.match(/##+\s*Abstract[:\s]*([\s\S]*?)(?=\n##+|$)/i);
  const targetForPreview = abstractSectionMatch ? abstractSectionMatch[1] : md;

  let preview = targetForPreview
    .replace(/^#+\s+/gm, "")
    .replace(/(\*\*|__)(.*?)\1/g, "$2")
    .replace(/(\*|_)(.*?)\1/g, "$2")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/^-\s+/gm, "")
    .replace(/\$/g, "")
    .replace(/\s+/g, " ")
    .trim();

  return { preview, markdown: md };
}

interface ScholarlyResultCardProps {
  paper: ScholarlyPaper;
  onOpenReading: (paper: ScholarlyPaper) => void;
  isLoading?: boolean;
}

export function ScholarlyResultCard({
  paper,
  onOpenReading,
  isLoading = false,
}: ScholarlyResultCardProps) {
  const [isExpanded, setIsExpanded] = useState(false);
  const isOpenAccess = paper.access_status === "open_access_pdf";
  const { preview: abstractPreview, markdown: abstractMarkdown } = cleanScholarlyAbstract(
    paper.abstract,
    paper.title
  );

  return (
    <div className="h-full p-5 rounded-xl border border-hairline bg-white dark:bg-[#1c1b18] hover:border-zinc-300 dark:hover:border-zinc-700 transition-all duration-200 shadow-xs flex flex-col justify-between gap-4">
      <div className="space-y-2">
        {/* Header row: Access badge, Peer-Reviewed tag & Year */}
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <div className="flex items-center gap-1.5 flex-wrap">
            {isOpenAccess ? (
              <AccessStatusBadge status="open_access_pdf" />
            ) : (
              <AccessStatusBadge status="abstract_only" />
            )}

            {paper.is_peer_reviewed && (
              <AccessStatusBadge status="peer_reviewed" />
            )}
          </div>

          {paper.publication_year && (
            <span className="text-[11px] font-sans tabular-nums text-muted dark:text-zinc-400">
              {paper.publication_year}
            </span>
          )}
        </div>

        {/* Paper Title (Sanitized of raw LaTeX) */}
        <h3 className="text-base font-semibold font-anthropic-serif text-ink dark:text-zinc-100 leading-snug line-clamp-2">
          {sanitizeAcademicTitle(paper.title)}
        </h3>

        {/* Authors (Clamped to 2 authors + 'và cộng sự') and Venue */}
        <div className="text-xs text-muted dark:text-zinc-400">
          <span>{formatScholarlyAuthors(paper.authors)}</span>
          {paper.venue && (
            <>
              <span className="mx-1.5 text-zinc-300 dark:text-zinc-700">•</span>
              <span className="italic">{paper.venue}</span>
            </>
          )}
        </div>

        {/* Abstract (Clamped to line-clamp-2 when collapsed, rendered as Academic Markdown when expanded) */}
        {paper.abstract && (
          <div className="pt-1">
            {!isExpanded ? (
              <p className="text-xs text-zinc-600 dark:text-zinc-300 leading-relaxed font-sans line-clamp-2">
                {abstractPreview}
              </p>
            ) : (
              <div
                data-testid="scholarly-abstract-markdown"
                className="text-xs text-zinc-600 dark:text-zinc-300 leading-relaxed font-sans prose prose-sm dark:prose-invert max-w-none [&_h1]:text-xs [&_h1]:font-semibold [&_h1]:text-ink [&_h1]:dark:text-zinc-100 [&_h1]:mb-1 [&_h2]:text-xs [&_h2]:font-semibold [&_h2]:text-ink [&_h2]:dark:text-zinc-100 [&_h2]:mb-1 [&_h3]:text-xs [&_h3]:font-semibold [&_h3]:text-ink [&_h3]:dark:text-zinc-100 [&_h3]:mb-1 [&_p]:text-xs [&_p]:leading-relaxed [&_p]:mb-1.5 [&_li]:text-xs [&_ul]:list-disc [&_ul]:pl-4 [&_ul]:space-y-0.5"
              >
                <AcademicMarkdownRenderer content={abstractMarkdown} />
              </div>
            )}
            {paper.abstract.length > 120 && (
              <button
                type="button"
                onClick={() => setIsExpanded(!isExpanded)}
                className="mt-1 text-[11px] font-medium text-[#cc785c] dark:text-[#e08b6f] hover:underline flex items-center gap-1 cursor-pointer"
              >
                {isExpanded ? (
                  <>
                    <span>Collapse</span>
                    <ChevronUp className="w-3 h-3" />
                  </>
                ) : (
                  <>
                    <span>Read full abstract</span>
                    <ChevronDown className="w-3 h-3" />
                  </>
                )}
              </button>
            )}
          </div>
        )}

        {/* Direct Identifiers */}
        <div className="flex flex-wrap items-center gap-3 pt-1 text-[10px] font-mono text-muted dark:text-zinc-400">
          {paper.doi && (
            <a
              href={`https://doi.org/${paper.doi}`}
              target="_blank"
              rel="noreferrer"
              className="hover:text-coral-600 hover:underline flex items-center gap-0.5"
            >
              <span>DOI: {paper.doi}</span>
              <ExternalLink className="w-2.5 h-2.5 ml-0.5 opacity-60" />
            </a>
          )}
          {paper.arxiv_id && (
            <a
              href={`https://arxiv.org/abs/${paper.arxiv_id}`}
              target="_blank"
              rel="noreferrer"
              className="hover:text-coral-600 hover:underline flex items-center gap-0.5"
            >
              <span>arXiv: {paper.arxiv_id}</span>
              <ExternalLink className="w-2.5 h-2.5 ml-0.5 opacity-60" />
            </a>
          )}
        </div>
      </div>

      {/* Action footer */}
      <div className="mt-auto pt-3 border-t border-hairline flex items-center justify-end gap-2">
        <button
          type="button"
          onClick={() => onOpenReading(paper)}
          disabled={isLoading}
          className={`h-8 px-4 rounded-lg text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer disabled:opacity-50 ${
            isOpenAccess
              ? "bg-ink dark:bg-white text-white dark:text-black hover:opacity-90"
              : "bg-zinc-100 dark:bg-zinc-800 text-zinc-800 dark:text-zinc-200 hover:bg-zinc-200 dark:hover:bg-zinc-700"
          }`}
        >
          {isLoading ? (
            <>
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
              <span>Opening...</span>
            </>
          ) : isOpenAccess ? (
            <>
              <BookOpen className="w-3.5 h-3.5" />
              <span>Deep Read</span>
            </>
          ) : (
            <>
              <FileText className="w-3.5 h-3.5" />
              <span>View Abstract</span>
            </>
          )}
        </button>
      </div>
    </div>
  );
}
