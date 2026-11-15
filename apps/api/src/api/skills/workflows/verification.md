---
name: verification
command: /verification
description: Strict completion check requiring fresh run_latex_compiler and log audit after edits before claiming build success.
category: workflow
always_on: false
---

# LaTeX Document Verification and Completion Gate

This workflow enforces the strict verification gate required before declaring any writing or editing task complete.

## 1. Core Principle: Evidence Over Assertion
- Never assert that a document compiles successfully without fresh compiler execution and logs confirming exit code 0.
- If any file (`.tex`, `.bib`, `.cls`, `.sty`) was created or modified during the turn, `run_latex_compiler` MUST be invoked before completing the turn.

## 2. Compilation Log Audit
Inspect the compilation output to verify:
- **Zero Fatal Errors:** No lines matching `! ` indicating compilation failure.
- **Zero Undefined Citations:** No warnings matching `LaTeX Warning: Citation '...' on page X undefined`.
- **Zero Undefined References:** No warnings matching `LaTeX Warning: Reference '...' on page X undefined`.
- **Zero Label Multiplicity:** No warnings matching `LaTeX Warning: There were multiply-defined labels`.

## 3. Structural and Typographical Check
- Verify all figure and table floats have valid captions and labels.
- Verify table styling complies with `booktabs` (strictly no vertical bars `|`).
- Verify math punctuation: formulas that end a sentence must terminate with a period; formulas continuing into clauses must terminate with a comma.
- Verify non-breaking tie spaces (`~`) precede citations and references (`\cite{...}`, `\ref{...}`).

## 4. Final Gate Pass
Only after all checks pass with zero unresolved warnings should the assistant present the completed result to the user.
