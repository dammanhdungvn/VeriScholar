import { useMemo } from "react";
import type { ReferenceItemResponse, DocumentReferenceItem } from "@/types/document";
import { SmartReferenceDrawer } from "./SmartReferenceDrawer";
import type { ResolvedReferenceCard, SessionIngestResponse } from "../types/reference";

export interface ReferenceListModalProps {
  isOpen: boolean;
  onClose: () => void;
  references: (ReferenceItemResponse | DocumentReferenceItem)[];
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
      references.map((r: any) => {
        const ext = r as unknown as Partial<ResolvedReferenceCard>;
        const parsed = r.parsed || {};
        const title = ext.parsed_title || ext.title || parsed.title || r.title || r.raw_text;
        const authors = ext.parsed_authors || ext.authors || parsed.authors || r.authors || [];
        const year = ext.parsed_year ?? ext.year ?? parsed.year ?? r.year;
        const arxivId = ext.arxiv_id ?? parsed.arxiv_id ?? r.arxiv_id ?? null;
        const doi = ext.doi ?? parsed.doi ?? r.doi ?? null;
        const pdfUrl =
          ext.pdf_url ??
          ext.open_access_pdf_url ??
          r.pdf_url ??
          r.open_access_pdf_url ??
          (arxivId ? `https://arxiv.org/pdf/${arxivId}.pdf` : null);
        return {
          ref_index: r.ref_index,
          raw_text: r.raw_text,
          title,
          parsed_title: ext.parsed_title ?? parsed.title ?? title,
          authors,
          parsed_authors: ext.parsed_authors ?? parsed.authors ?? authors,
          year,
          parsed_year: ext.parsed_year ?? parsed.year ?? year,
          arxiv_id: arxivId,
          doi,
          open_access_pdf_url: ext.open_access_pdf_url ?? pdfUrl,
          pdf_url: pdfUrl,
          access_status:
            ext.access_status ??
            r.access_status ??
            (pdfUrl ? "open_access_pdf" : "unverified"),
          landing_url:
            ext.landing_url ??
            r.landing_url ??
            (arxivId
              ? `https://arxiv.org/abs/${arxivId}`
              : doi
              ? `https://doi.org/${doi}`
              : null),
          sources: ext.sources ?? r.sources ?? (arxivId ? ["arXiv"] : []),
          is_in_session: ext.is_in_session ?? r.is_in_session ?? false,
          is_starred: ext.is_starred ?? r.is_starred ?? false,
          resolved_document_id: ext.resolved_document_id ?? r.resolved_document_id ?? null,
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
