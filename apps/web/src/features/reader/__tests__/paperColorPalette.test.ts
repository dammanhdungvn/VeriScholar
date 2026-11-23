import { describe, it, expect } from "vitest";
import {
  TAB_ACCENT_COLORS,
  deriveShortPaperLabel,
  getSessionPaperMeta,
  isPageOnlyConcept,
} from "../utils/paperColorPalette";

describe("paperColorPalette", () => {
  describe("deriveShortPaperLabel", () => {
    it("derives smart concise short names for canonical academic papers", () => {
      expect(
        deriveShortPaperLabel("BERT: Pre-training of Deep Bidirectional Transformers")
      ).toBe("BERT");
      expect(deriveShortPaperLabel("Attention Is All You Need")).toBe("Attention");
      expect(
        deriveShortPaperLabel("LoRA: Low-Rank Adaptation of Large Language Models")
      ).toBe("LoRA");
      expect(
        deriveShortPaperLabel(
          "Self-RAG: Learning to Retrieve, Generate, and Critique through Self-Reflection"
        )
      ).toBe("Self-RAG");
    });

    it("falls back cleanly to filename when title is absent", () => {
      expect(deriveShortPaperLabel(null, "attention_is_all_you_need.pdf")).toBe(
        "attention"
      );
      expect(deriveShortPaperLabel("", "transformer.pdf")).toBe("transformer");
    });
  });

  describe("getSessionPaperMeta collision disambiguation", () => {
    it("disambiguates colliding short names using two-digit publication years when distinct", () => {
      const meta = getSessionPaperMeta(
        ["doc-1", "doc-2"],
        [
          {
            id: "doc-1",
            title: "Attention Is All You Need",
            publication_year: 2017,
          },
          {
            id: "doc-2",
            title: "Attention Is Not All You Need",
            publication_year: 2023,
          },
        ]
      );

      expect(meta["doc-1"]).toEqual({
        color: TAB_ACCENT_COLORS[0],
        shortLabel: "Attention '17",
      });
      expect(meta["doc-2"]).toEqual({
        color: TAB_ACCENT_COLORS[1],
        shortLabel: "Attention '23",
      });
    });

    it("disambiguates colliding short names with #N suffix when distinct years are unavailable", () => {
      const meta = getSessionPaperMeta(
        ["doc-1", "doc-2"],
        [
          {
            id: "doc-1",
            title: "Attention Is All You Need",
            publication_year: null,
          },
          {
            id: "doc-2",
            title: "Attention Is Not All You Need",
            publication_year: null,
          },
        ]
      );

      expect(meta["doc-1"]).toEqual({
        color: TAB_ACCENT_COLORS[0],
        shortLabel: "Attention",
      });
      expect(meta["doc-2"]).toEqual({
        color: TAB_ACCENT_COLORS[1],
        shortLabel: "Attention #2",
      });
    });

    it("assigns deterministic slot colors across up to 5 open papers", () => {
      const ids = ["d1", "d2", "d3", "d4", "d5"];
      const docs = ids.map((id, i) => ({
        id,
        title: `Paper${i + 1}: Study`,
      }));
      const meta = getSessionPaperMeta(ids, docs);
      ids.forEach((id, idx) => {
        expect(meta[id].color).toBe(TAB_ACCENT_COLORS[idx]);
      });
    });
  });

  describe("isPageOnlyConcept", () => {
    it("returns true for page-only labels across English and Vietnamese formats", () => {
      expect(isPageOnlyConcept("Page 2")).toBe(true);
      expect(isPageOnlyConcept("page 10")).toBe(true);
      expect(isPageOnlyConcept("Trang 4")).toBe(true);
      expect(isPageOnlyConcept("p. 3")).toBe(true);
    });

    it("returns false for genuine semantic concepts and academic entities", () => {
      expect(isPageOnlyConcept("Table 3")).toBe(false);
      expect(isPageOnlyConcept("Scaled Attention")).toBe(false);
      expect(isPageOnlyConcept("Core Idea")).toBe(false);
    });
  });
});
