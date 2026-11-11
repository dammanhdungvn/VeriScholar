import { describe, it, expect } from "vitest";
import { normalizeCitation } from "../hooks/useStreamingChat";

describe("normalizeCitation", () => {
  it("preserves full bounding_boxes array and assigns primary bbox", () => {
    const raw = {
      citation_id: "cit_1",
      paper_id: "doc-123",
      page_number: 1,
      bounding_boxes: [
        [0.1, 0.2, 0.4, 0.3, 1],
        [0.1, 0.35, 0.4, 0.45, 1],
      ],
      document_title: "Test Paper",
    };

    const normalized = normalizeCitation(raw);
    expect(normalized.citation_id).toBe("cit_1");
    expect(normalized.paper_id).toBe("doc-123");
    expect(normalized.page).toBe(1);
    expect(normalized.bbox).toEqual([0.1, 0.2, 0.4, 0.3, 1]);
    expect(normalized.bounding_boxes).toEqual([
      [0.1, 0.2, 0.4, 0.3, 1],
      [0.1, 0.35, 0.4, 0.45, 1],
    ]);
  });

  it("falls back to wrapping single bbox in bounding_boxes when bounding_boxes is missing", () => {
    const raw = {
      citation_id: "cit_2",
      document_id: "doc-456",
      page: 2,
      bbox: [0.05, 0.1, 0.5, 0.2, 2],
      paper_title: "Single Bbox Paper",
    };

    const normalized = normalizeCitation(raw);
    expect(normalized.citation_id).toBe("cit_2");
    expect(normalized.paper_id).toBe("doc-456");
    expect(normalized.page).toBe(2);
    expect(normalized.bbox).toEqual([0.05, 0.1, 0.5, 0.2, 2]);
    expect(normalized.bounding_boxes).toEqual([[0.05, 0.1, 0.5, 0.2, 2]]);
  });

  it("deduplicates citations with identical citation_id across multi-turn streaming chunks", () => {
    const rawList1 = [
      { citation_id: "cit_1", document_id: "doc-1", page_number: 1, title: "Paper 1" },
    ];
    const rawList2 = [
      { citation_id: "cit_1", document_id: "doc-1", page_number: 1, title: "Paper 1" },
      { citation_id: "cit_2", document_id: "doc-2", page_number: 2, title: "Paper 2" },
    ];

    const merged = new Map<string, ReturnType<typeof normalizeCitation>>();
    for (const c of [...rawList1.map(normalizeCitation), ...rawList2.map(normalizeCitation)]) {
      const key = c.citation_id || `${c.paper_id}:${c.page}:${c.snippet?.slice(0, 50)}`;
      merged.set(key, c);
    }
    const deduplicated = Array.from(merged.values());

    expect(deduplicated).toHaveLength(2);
    expect(deduplicated.map((c) => c.citation_id)).toEqual(["cit_1", "cit_2"]);
  });
});
