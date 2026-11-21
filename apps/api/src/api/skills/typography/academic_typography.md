---
name: academic_typography
command: /typography
description: Academic typography, page budget, and micro-typography standards for LaTeX publications.
category: typography
always_on: true
---

# Academic Typography and Page Budget Guidelines

This skill provides strict typographical standards for academic publication across major venues (IEEE, ACM, ACL, NeurIPS, ICML).

## 1. Page Budgeting and Vertical Spacing
- **Avoid Excessive `\vspace` and `\vfill`:** Do not insert negative or positive vertical space hacks (e.g., `\vspace{-5pt}`) arbitrarily to fit page limits. Major venues run automated layout checks that reject papers with hacked margins.
- **Section & Paragraph Spacing:** Rely on document class parameters (`\titlespacing*` or class defaults) rather than manual spacing before or after headings.
- **Widows and Orphans:** Maintain `\widowpenalty=10000` and `\clubpenalty=10000` to prevent single trailing lines at page breaks.

## 2. Font Sizing and Hierarchy
- **Standard Hierarchy:**
  - Title: `\huge` or `\LARGE \bfseries`
  - Section: `\Large \bfseries`
  - Subsection: `\large \bfseries`
  - Subsubsection: `\normalsize \bfseries`
  - Body Text: `\normalsize` (typically 10pt for two-column IEEE/ACM, 11pt for ACL)
  - Captions & Footnotes: `\small` or `\footnotesize`
- **Never Change Global Body Size Inline:** Do not enclose body paragraphs in `{\small ...}` or `{\footnotesize ...}` to cheat page limits.

## 3. Line Spreading and Micro-typography
- **Line Spread:** Do not modify `\linespread{...}` below 1.0. For peer review double spacing, use `\usepackage{setspace}` and `\doublespacing` instead of manual baselinestretch adjustments.
- **Microtype Package:** Always include `\usepackage{microtype}` when using `pdflatex` to enable font expansion and character protrusion, improving paragraph justification and eliminating spurious line overflows.

## 4. Punctuation, Quotes, and Dashes
- **Quotation Marks:** Use proper LaTeX opening and closing quotes:
  - Double quotes: `` ``text'' `` (NOT `"text"`).
  - Single quotes: `` `text' `` (NOT `'text'`).
- **Dashes:**
  - Hyphen (`-`): Compound words (e.g., *state-of-the-art*).
  - En-dash (`--`): Number ranges, citations, page ranges (e.g., *pages 12--25*).
  - Em-dash (`---`): Parenthetical clauses without outer spaces (e.g., *the model---built upon transformers---achieved*).
- **Tie Space (Non-breaking space `~`):** Always use `~` before cross-references and units to avoid awkward line breaks:
  - `Figure~\ref{fig:arch}`, `Table~\ref{tab:results}`, `Section~\ref{sec:methods}`
  - `Equation~(\ref{eq:loss})`, `Algorithm~\ref{alg:train}`
  - `10~GB`, `50~ms`, `$p < 0.05$`

## 5. Mathematical Formula Integration
- Mathematical formulas are grammatical parts of the sentence. Include punctuation (commas, periods) inside displayed math environments (`equation`, `align`).
- Multi-letter variables in math mode must use `\mathit{}` or `\mathrm{}` (e.g., $\mathit{Loss}$ or $\mathrm{Loss}$), NOT `$Loss$` which formats as $L \cdot o \cdot s \cdot s$.
