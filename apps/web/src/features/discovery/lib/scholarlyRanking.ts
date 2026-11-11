import type { ScholarlyPaper } from "../api/discoveryApi";

/**
 * Maps a scholarly paper to the strict 6-tier academic priority hierarchy.
 *
 * Bậc 1: Peer-Reviewed + arXiv Open Access PDF
 * Bậc 2: Peer-Reviewed + Publisher Open Access PDF
 * Bậc 3: High-Relevance arXiv Preprints (Open Access PDF)
 * Bậc 4: Peer-Reviewed Abstract-Only (Closed Access)
 * Bậc 5: General Open Access PDF (Unvetted)
 * Bậc 6: Other / Filtered
 */
export function getPaperTier(paper: ScholarlyPaper): number {
  const hasOa =
    paper.access_status === "open_access_pdf" &&
    (paper.pdf_url === undefined || Boolean(paper.pdf_url));
  const isPeer = Boolean(paper.is_peer_reviewed);
  const isArxivOa =
    hasOa &&
    Boolean(
      paper.arxiv_id ||
        (paper.pdf_url && paper.pdf_url.toLowerCase().includes("arxiv.org"))
    );

  if (isPeer && isArxivOa) return 1;
  if (isPeer && hasOa) return 2;
  if (!isPeer && isArxivOa) return 3;
  if (isPeer && !hasOa) return 4;
  if (hasOa && !isPeer) return 5;
  return 6;
}

/**
 * Comparator for sorting scholarly papers by academic priority tier.
 * Preserves backend relevance/citation ordering for papers within the same tier.
 */
export function compareScholarlyPriority(
  a: ScholarlyPaper,
  b: ScholarlyPaper
): number {
  const tierA = getPaperTier(a);
  const tierB = getPaperTier(b);
  if (tierA !== tierB) return tierA - tierB;
  return 0;
}
