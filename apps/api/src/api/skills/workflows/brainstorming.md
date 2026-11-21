---
name: brainstorming
command: /brainstorming
description: Clarify paper argument, research contribution, chapter outline, and experiment structure before drafting bulk LaTeX.
category: workflow
always_on: false
---

# Academic Brainstorming and Conceptual Clarification

This workflow guides researchers through crystallizing their paper's core hypothesis, technical novelty, baseline comparisons, and narrative arc before writing bulk LaTeX code.

## 1. Interactive Socratic Clarification
Before generating extensive LaTeX sections, interrogate the conceptual foundations:
1. **Core Problem Statement:** What fundamental limitation or unanswered question does this research tackle? Why do existing approaches fail or scale poorly?
2. **Key Technical Insight:** What is the precise novel mechanism, mathematical reformulation, or algorithmic insight that solves the problem?
3. **Empirical Validation Plan:** What datasets, benchmarks, baselines, and ablation studies are strictly required to defend the central claims?
4. **Target Venue Constraints:** What are the formatting, page limit, and thematic expectations of the target conference or journal (IEEE, ACM, NeurIPS, ICML, ACL)?

## 2. Structured Narrative Arc
Formulate the paper structure following standard scientific rhetoric:
- **Context & Motivation:** Establish the real-world or theoretical significance.
- **The Friction Point:** Highlight the exact bottleneck in current literature.
- **Our Formulation:** State the proposed solution crisply in 1--2 sentences.
- **Key Contributions:** Enumerate 3--4 distinct, verifiable contributions (e.g., theoretical proof, novel architecture, new benchmark dataset, extensive empirical validation).

## 3. Section Blueprinting
Outline the document sections with estimated page budgets:
- Section 1: Introduction (1.5--2 pages)
- Section 2: Related Work & Background (1--1.5 pages)
- Section 3: Methodology & Theoretical Formulation (2--3 pages)
- Section 4: Experimental Setup & Results (2.5--3 pages)
- Section 5: Discussion, Limitations & Broader Impact (0.5--1 page)
- Section 6: Conclusion (0.5 page)

## 4. Transition to Execution
Once the outline and core claims are agreed upon, transition smoothly to `/writing-plans` to generate file-by-file LaTeX implementation targets.
