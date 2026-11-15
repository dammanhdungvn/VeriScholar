---
name: writing_plans
command: /writing-plans
description: Produce a structured multi-file implementation blueprint mapping chapters, equations, tables, and BibTeX keys before execution.
category: workflow
always_on: false
---

# Academic Writing Plans and Multi-File LaTeX Blueprinting

This workflow establishes a rigorous, step-by-step implementation blueprint before authoring or modifying multi-file academic manuscripts.

## 1. Multi-File Architecture Blueprint
Map logical paper sections to modular workspace files:
- `main.tex`: Master document importing packages, defining macros, and including subfiles via `\input{...}`.
- `sections/01_introduction.tex`: Motivation, problem framing, summary of contributions.
- `sections/02_related_work.tex`: Thematic literature clustering and comparative synthesis.
- `sections/03_methodology.tex`: Formal problem definition, algorithm pseudocode, mathematical derivations.
- `sections/04_experiments.tex`: Datasets, baseline implementations, main comparative tables, ablation studies.
- `sections/05_conclusion.tex`: Summary of findings, limitations, and future directions.
- `references.bib`: Standardized BibTeX entries with deterministic keys (`AuthorYearKeyword`).

## 2. Mathematical Formalism Plan
- Define notation tables before drafting formulas to guarantee consistency across chapters.
- Enumerate core numbered equations, specifying labels (`\label{eq:objective}`) and surrounding textual justifications.
- Ensure all multi-letter variable names use `\mathit{...}` or `\mathrm{...}`.

## 3. Visual Assets and Tabular Plan
- Identify required figures (`figures/architecture.pdf`, `figures/convergence_plot.pdf`) with intended column widths (`0.48\textwidth` vs `\textwidth`).
- Specify required benchmark tables, ensuring strict adherence to `booktabs` (no vertical lines, `\toprule`, `\midrule`, `\bottomrule`).
- Assign unambiguous LaTeX labels (`tab:main_results`, `fig:system_overview`).

## 4. Incremental Execution Checkpoints
- Execute changes file-by-file in logical dependency order.
- Compile and verify with `run_latex_compiler` after modifying each subfile before proceeding to the next section.
- Avoid massive unverified edits that make error isolation difficult.
