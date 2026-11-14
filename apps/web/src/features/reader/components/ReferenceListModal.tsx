import { useMemo } from "react";
import type { ReferenceItemResponse } from "@/types/document";
import { SmartReferenceDrawer } from "./SmartReferenceDrawer";
import type { ResolvedReferenceCard, SessionIngestResponse } from "../types/reference";

export interface ReferenceListModalProps {
  isOpen: boolean;
  onClose: () => void;
  references: ReferenceItemResponse[];
  isLoading?: boolean;
  onReextract?: () => Promise<void>;
  onIngestSuccess?: (response: SessionIngestResponse) => void;
  documentId?: string;
  sessionId?: string | null;
}

/**
 * Upgraded ReferenceListModal conforming to PRD §3.3 specifications
 * by leveraging the SmartReferenceDrawer component.
 */
export function ReferenceListModal({
  isOpen,
  onClose,
  references,
  isLoading = false,
  onReextract,
  onIngestSuccess,
  documentId = "",
  sessionId,
}: ReferenceListModalProps) {
  const mappedReferences: ResolvedReferenceCard[] = useMemo(
    () =>
      references.map((r) => {
        const ext = r as unknown as Partial<ResolvedReferenceCard>;
        const pdfUrl =
          ext.pdf_url ??
          ext.open_access_pdf_url ??
          (r.parsed.arxiv_id ? `https://arxiv.org/pdf/${r.parsed.arxiv_id}.pdf` : null);
        return {
          ref_index: r.ref_index,
          raw_text: r.raw_text,
          title: r.parsed.title || r.raw_text,
          parsed_title: r.parsed.title,
          authors: r.parsed.authors || [],
          parsed_authors: r.parsed.authors,
          year: r.parsed.year,
          parsed_year: r.parsed.year,
          arxiv_id: r.parsed.arxiv_id,
          doi: r.parsed.doi,
          open_access_pdf_url: pdfUrl,
          pdf_url: pdfUrl,
          access_status:
            ext.access_status ??
            (pdfUrl ? "open_access_pdf" : "unverified"),
          landing_url:
            ext.landing_url ??
            (r.parsed.arxiv_id
              ? `https://arxiv.org/abs/${r.parsed.arxiv_id}`
              : r.parsed.doi
              ? `https://doi.org/${r.parsed.doi}`
              : null),
          sources: ext.sources ?? (r.parsed.arxiv_id ? ["arXiv"] : []),
          is_in_session: ext.is_in_session ?? false,
          is_starred: ext.is_starred ?? false,
          resolved_document_id: ext.resolved_document_id ?? null,
        };
      }),
    [references]
  );

  return (
    <SmartReferenceDrawer
      isOpen={isOpen}
      onClose={onClose}
      documentId={documentId}
      sessionId={sessionId}
      references={mappedReferences}
      isLoading={isLoading}
      onReextract={onReextract}
      onIngestSuccess={onIngestSuccess}
    />
  );
}
