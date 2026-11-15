---
name: systematic_debugging
command: /systematic-debugging
description: 4-step LaTeX/BibTeX/script diagnosis (inspect compiler .log errors -> isolate minimal conflict -> inspect preamble/packages -> repair root cause + verify).
category: workflow
always_on: false
---

# Systematic LaTeX and Compiler Debugging

This workflow provides a strict 4-step diagnostic protocol for resolving compiler failures, package conflicts, syntax errors, and broken references without trial-and-error guessing.

## 1. Step 1: Direct Log Inspection
- Read the compiler output and search for lines starting with `!` indicating fatal errors.
- Extract the exact error message and file line reference (`l.XX`).
- Distinguish between fatal compile blockers (`! Undefined control sequence`, `! LaTeX Error`, `! Package ... Error`) and non-critical warnings (`Overfull \hbox`).

## 2. Step 2: Fault Isolation
- Isolate the minimal code block triggering the failure.
- Check common syntax issues:
  - Unmatched braces `{}` or brackets `[]`.
  - Unescaped LaTeX reserved characters (`%`, `_`, `&`, `#`, `$`).
  - Mismatched environment boundaries (`\begin{align}` ended by `\end{equation}`).
  - Table cells exceeding defined column count.
- For BibTeX errors (`I couldn't open database file` or syntax errors), inspect `references.bib` for unclosed quotes or missing commas between fields.

## 3. Step 3: Preamble and Package Dependency Audit
- Check package load order:
  - `amsmath` must precede `cleveref`.
  - `hyperref` should generally be loaded as one of the last packages in the preamble.
  - Geometry and font settings should not conflict with document class defaults.
- Verify required packages are imported before commands are invoked (e.g., `\toprule` requires `booktabs`, `\bm` requires `bm`).

## 4. Step 4: Surgical Remediation and Verification
- Apply the minimal targeted fix using `edit_file_block`. Do not rewrite large unaffected paragraphs.
- Immediately execute `run_latex_compiler` to verify the error is eliminated.
- Confirm zero newly introduced errors in subsequent sections before declaring the issue resolved.
