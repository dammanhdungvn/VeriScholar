import { describe, it, expect } from "vitest";
import {
  getPaperTier,
  compareScholarlyPriority,
} from "../lib/scholarlyRanking";
import type { ScholarlyPaper } from "../api/discoveryApi";

describe("scholarlyRanking", () => {
  const basePaper: ScholarlyPaper = {
    title: "Test Paper",
    authors: ["Author A"],
    publication_year: 2024,
    venue: "Test Venue",
    abstract: "Test abstract of paper.",
    access_status: "abstract_only",
    pdf_url: null,
    is_peer_reviewed: false,
  };

  it("classifies Bậc 1: Peer-Reviewed + arXiv Open Access PDF", () => {
    const paper: ScholarlyPaper = {
      ...basePaper,
      is_peer_reviewed: true,
      access_status: "open_access_pdf",
      pdf_url: "https://arxiv.org/pdf/1706.03762.pdf",
      arxiv_id: "1706.03762",
    };
    expect(getPaperTier(paper)).toBe(1);
  });

  it("classifies Bậc 2: Peer-Reviewed + Publisher Open Access PDF", () => {
    const paper: ScholarlyPaper = {
      ...basePaper,
      is_peer_reviewed: true,
      access_status: "open_access_pdf",
      pdf_url: "https://dl.acm.org/doi/pdf/10.1145/123456",
      doi: "10.1145/123456",
    };
    expect(getPaperTier(paper)).toBe(2);
  });

  it("classifies Bậc 3: High-Relevance arXiv Preprints (Open Access PDF)", () => {
    const paper: ScholarlyPaper = {
      ...basePaper,
      is_peer_reviewed: false,
      access_status: "open_access_pdf",
      pdf_url: "https://arxiv.org/pdf/2401.00001.pdf",
      arxiv_id: "2401.00001",
    };
    expect(getPaperTier(paper)).toBe(3);
  });

  it("classifies Bậc 4: Peer-Reviewed Abstract-Only (Closed Access)", () => {
    const paper: ScholarlyPaper = {
      ...basePaper,
      is_peer_reviewed: true,
      access_status: "abstract_only",
      pdf_url: null,
    };
    expect(getPaperTier(paper)).toBe(4);
  });

  it("classifies Bậc 5: General Open Access PDF (Unvetted)", () => {
    const paper: ScholarlyPaper = {
      ...basePaper,
      is_peer_reviewed: false,
      access_status: "open_access_pdf",
      pdf_url: "https://randomsite.org/paper.pdf",
    };
    expect(getPaperTier(paper)).toBe(5);
  });

  it("sorts strictly in ascending tier order and preserves order within same tier", () => {
    const tier1: ScholarlyPaper = {
      ...basePaper,
      title: "Tier 1 Paper",
      is_peer_reviewed: true,
      access_status: "open_access_pdf",
      arxiv_id: "1706.03762",
      pdf_url: "https://arxiv.org/pdf/1706.03762.pdf",
    };
    const tier2: ScholarlyPaper = {
      ...basePaper,
      title: "Tier 2 Paper",
      is_peer_reviewed: true,
      access_status: "open_access_pdf",
      pdf_url: "https://nature.com/articles/s41586.pdf",
    };
    const tier3A: ScholarlyPaper = {
      ...basePaper,
      title: "Tier 3 Preprint Relevant",
      is_peer_reviewed: false,
      access_status: "open_access_pdf",
      arxiv_id: "2104.04692",
      pdf_url: "https://arxiv.org/pdf/2104.04692.pdf",
      publication_year: 2021,
    };
    const tier3B: ScholarlyPaper = {
      ...basePaper,
      title: "Tier 3 Preprint Newer",
      is_peer_reviewed: false,
      access_status: "open_access_pdf",
      arxiv_id: "2501.00001",
      pdf_url: "https://arxiv.org/pdf/2501.00001.pdf",
      publication_year: 2025,
    };
    const tier4: ScholarlyPaper = {
      ...basePaper,
      title: "Tier 4 Paywalled",
      is_peer_reviewed: true,
      access_status: "abstract_only",
      pdf_url: null,
    };

    const papers = [tier4, tier3B, tier1, tier3A, tier2];
    const sorted = [...papers].sort(compareScholarlyPriority);

    expect(sorted.map((p) => p.title)).toEqual([
      "Tier 1 Paper",
      "Tier 2 Paper",
      "Tier 3 Preprint Newer",
      "Tier 3 Preprint Relevant",
      "Tier 4 Paywalled",
    ]);
  });
});
