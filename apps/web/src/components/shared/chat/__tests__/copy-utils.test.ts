import { describe, it, expect } from "vitest";
import { stripCitationMarkupForCopy } from "../copy-utils";

describe("stripCitationMarkupForCopy", () => {
  it("strips [Cite:N|Label], legacy [Cite:N], and [ ↪ Label ] while collapsing extra spaces", () => {
    const input = "Transformer achieves 28.4 BLEU [Cite:1|Translation Results] [Cite:2] on WMT [ ↪ Core Idea ].";
    expect(stripCitationMarkupForCopy(input)).toBe("Transformer achieves 28.4 BLEU on WMT.");
  });

  it("preserves headings, bullets, and LaTeX math brackets inside $...$ and $$...$$", () => {
    const input = "## Formula\n- Attention uses $A[i,j] = \\text{softmax}(QK^T)$ [Cite:1|Attention].\n\n$$M[0,1] = 1$$";
    expect(stripCitationMarkupForCopy(input)).toBe("## Formula\n- Attention uses $A[i,j] = \\text{softmax}(QK^T)$.\n\n$$M[0,1] = 1$$");
  });

  it("preserves backslash-delimited LaTeX math \\[...\\] and \\(...\\) identically to $...$ and $$...$$", () => {
    const input =
      "Inline \\( A[i, j]  =  n ! \\) and block:\n\\[ M[0, 1]  =  1 , \\quad \\text{[Cite:1|Keep]} \\]\nAfter [Cite:1|Matrix] [ ↪ Note ].";
    expect(stripCitationMarkupForCopy(input)).toBe(
      "Inline \\( A[i, j]  =  n ! \\) and block:\n\\[ M[0, 1]  =  1 , \\quad \\text{[Cite:1|Keep]} \\]\nAfter."
    );
  });
});
