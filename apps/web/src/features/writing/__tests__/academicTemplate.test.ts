import { describe, it, expect } from "vitest";
import { STANDARD_ACADEMIC_LATEX_TEMPLATE } from "../constants/academicTemplate";

describe("Academic LaTeX Template", () => {
  it("provides a clean, welcoming starter template without mock text", () => {
    expect(STANDARD_ACADEMIC_LATEX_TEMPLATE).toContain("\\documentclass");
    expect(STANDARD_ACADEMIC_LATEX_TEMPLATE).toContain("\\title{Untitled Academic Paper}");
    expect(STANDARD_ACADEMIC_LATEX_TEMPLATE).toContain("Welcome to your research workspace");
    // Ensure no legacy Vietnamese mock text
    expect(STANDARD_ACADEMIC_LATEX_TEMPLATE).not.toContain("KIẾN TRÚC MÔ HÌNH");
    expect(STANDARD_ACADEMIC_LATEX_TEMPLATE).not.toContain("Học giả VeriScholar");
  });
});
