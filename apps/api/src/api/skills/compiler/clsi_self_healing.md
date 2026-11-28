---
name: clsi_self_healing
command: /clsi
description: Diagnostic patterns and automated self-healing remediation for LaTeX compiler errors.
category: compiler
always_on: true
---

# CLSI and LaTeX Compiler Self-Healing Heuristics

This skill provides diagnostic patterns and automated remediation strategies for pdflatex, xelatex, and tectonic engine compilation failures.

## 1. Top Diagnostic Patterns and Immediate Fixes

### Pattern A: "Undefined control sequence"
- **Symptom:**
  ```text
  ! Undefined control sequence.
  l.42 \toprule
  ```
- **Root Cause:** A macro is invoked without importing the supporting LaTeX package.
- **Remediation Action:**
  1. Inspect the command name (e.g., `\toprule` -> `booktabs`, `\includegraphics` -> `graphicx`, `\bm` -> `bm`, `\align` -> `amsmath`, `\url` -> `hyperref`).
  2. Read preamble of `main.tex`.
  3. Insert `\usepackage{<package_name>}` before `\begin{document}` using `edit_file_block`.

### Pattern B: "LaTeX Error: File `XYZ.sty' not found"
- **Symptom:**
  ```text
  ! LaTeX Error: File `cleveref.sty' not found.
  ```
- **Root Cause:** Missing or unsupported CTAN package in minimal container/CLSI environment.
- **Remediation Action:**
  1. Either replace with standard alternatives (e.g., replace `cleveref` with standard `\ref` and explicit labels `Section~\ref{...}`).
  2. Remove non-essential styling packages if redundant.

### Pattern F: "LaTeX Error: File `IEEEtran.cls' (or other `.cls`) not found"
- **Symptom:**
  ```text
  ! LaTeX Error: File `IEEEtran.cls' not found.
  ```
- **Root Cause:** Venue class file (`IEEEtran.cls`, `acmart.cls`, etc.) is not installed in the container TeX Live distribution and not uploaded in the project workspace.
- **Remediation Action:**
  1. Check `list_directory` to see if the `.cls` file exists locally in the project.
  2. If absent, immediately adapt the preamble to an installed standard class such as `\documentclass[10pt,twocolumn]{article}` with `\usepackage{amsmath,booktabs,geometry}` and IEEE-style `\section`, `\author`, and `\bibliographystyle{plain}` so `run_latex_compiler()` succeeds cleanly, and note the class fallback in your final explanation.

### Pattern C: "Runaway argument?" or "Paragraph ended before \XYZ was complete"
- **Symptom:**
  ```text
  Runaway argument?
  {...
  ! Paragraph ended before \textbf was complete.
  ```
- **Root Cause:** A missing or mismatched closing curly brace `}` across paragraph boundaries or within section headers/captions.
- **Remediation Action:**
  1. Check line referenced in compiler log (`l.XX`).
  2. Trace open braces `{` and ensure every open brace has a paired closing brace `}` on the same logical block.

### Pattern D: "LaTeX Error: \begin{XYZ} on input line N ended by \end{ABC}"
- **Symptom:**
  ```text
  ! LaTeX Error: \begin{itemize} on input line 56 ended by \end{enumerate}.
  ```
- **Root Cause:** Mismatched environment names or unclosed nested environments.
- **Remediation Action:**
  1. Match environment names exactly (`\begin{equation} ... \end{equation}`).
  2. For tabular environments, ensure `\begin{tabular}{...}` matches `\end{tabular}` without unclosed inner brackets.

### Pattern E: "Missing $ inserted" or "Display math should end with $$"
- **Symptom:**
  ```text
  ! Missing $ inserted.
  l.88 The value of x_i is calculated as ...
  ```
- **Root Cause:** Math mode symbols (`_`, `^`, `\alpha`, `\beta`) used outside of math delimiters.
- **Remediation Action:**
  1. Wrap the variable or sub/superscript in inline math delimiters `$x_i$`.
  2. If an underscore is intended as literal text (e.g. filename or variable `my_variable`), escape it with a backslash `\_`: `my\_variable`.

## 2. Compiler Self-Healing Loop Protocol
When diagnosing compiler failures:
1. **Call `inspect_compiler_log(filter="errors_only")`** to locate the exact line number (`l.<line>`) and error message.
2. **Call `read_file(path="main.tex", start_line=line-5, end_line=line+5)`** to inspect the source context around the error.
3. **Execute targeted patch via `edit_file_block(path="main.tex", target_block=..., replacement_block=...)`**.
4. **Re-run `run_latex_compiler()`** to confirm clean compilation status (`exit_code == 0`).
5. Never regenerate the entire document; always perform surgical block-level replacements.
