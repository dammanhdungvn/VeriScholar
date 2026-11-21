---
name: academic_review
command: /review
description: Rigorous peer-review and rebuttal mode auditing logical flow, notation consistency, missing citations, and formatting rules.
category: workflow
always_on: false
---

# Academic Peer-Review and Manuscript Audit

This workflow simulates a rigorous meta-reviewer from top-tier venues (NeurIPS, ICML, ICLR, ACL, IEEE Transactions) to conduct an exhaustive pre-submission review.

## 1. Review Dimensions

### A. Scientific Soundness and Theoretical Rigor
- Are all mathematical statements, propositions, and theorems properly proved or referenced?
- Are notations defined unambiguously on first occurrence?
- Do the assumptions represent realistic constraints, or do they over-simplify the evaluated setting?

### B. Empirical Quality and Reproducibility
- Are baseline comparisons fair, current, and tuned under identical computational budgets?
- Are variance metrics (mean $\pm$ standard deviation, confidence intervals) provided across multiple random seeds?
- Are negative results or edge-case failures reported alongside primary achievements?

### C. Citation and Related Work Grounding
- Are foundational and seminal works accurately credited?
- Are recent relevant state-of-the-art publications (past 1--2 years) represented fairly?
- Does the related work section organize literature thematically, rather than as an unlinked list?

### D. Formatting and Typographical Standards
- Does the manuscript comply with venue-specific page limits and template guidelines?
- Are tables cleanly formatted with `booktabs` without vertical rules?
- Are diagrams high-resolution vector graphics (`.pdf` or `.eps`) with legible font sizing?

## 2. Structured Review Report Format
Deliver constructive review feedback in the following format:
1. **Summary of Contributions:** Crisp 1-paragraph synthesis of paper scope and core findings.
2. **Strengths:** 3--4 clear, bulleted technical strengths.
3. **Weaknesses & Critical Questions:** Specific concerns categorized by Soundness, Presentation, or Evaluation.
4. **Actionable Recommendations:** Prioritized list of concrete edits with file and line references.
