---
name: bibtex_standard
command: /bibtex
description: Deterministic BibTeX entry schema, citation keys, and academic reference management.
category: references
always_on: true
---

# BibTeX Reference Management and Academic Citation Standards

This skill governs citation formatting, BibTeX entry integrity, and automated cross-referencing in academic LaTeX projects.

## 1. Key Naming Conventions
- **Standard Format:** `AuthorYearKeyword` (camel-case or hyphen-separated):
  - Single author: `vaswani2017attention`
  - Two authors: `devlin2019bert`
  - Three or more authors: `he2016deep`
- **Key Determinism:** Use consistent lower-case keys. Never create duplicate keys for the same publication.

## 2. Core Entry Types and Mandatory Fields
- **Conference Proceedings (`@inproceedings`):**
  ```bibtex
  @inproceedings{vaswani2017attention,
    author    = {Ashish Vaswani and Noam Shazeer and Niki Parmar and Jakob Uszkoreit and Llion Jones and Aidan N. Gomez and {\L}ukasz Kaiser and Illia Polosukhin},
    title     = {Attention Is All You Need},
    booktitle = {Advances in Neural Information Processing Systems (NeurIPS)},
    volume    = {30},
    pages     = {5998--6008},
    year      = {2017}
  }
  ```
- **Journal Articles (`@article`):**
  ```bibtex
  @article{lecun2015deep,
    author  = {Yann LeCun and Yoshua Bengio and Geoffrey Hinton},
    title   = {Deep Learning},
    journal = {Nature},
    volume  = {521},
    number  = {7553},
    pages   = {436--444},
    year    = {2015},
    doi     = {10.1038/nature14539}
  }
  ```
- **Books (`@book`):**
  ```bibtex
  @book{goodfellow2016deep,
    author    = {Ian Goodfellow and Yoshua Bengio and Aaron Courville},
    title     = {Deep Learning},
    publisher = {MIT Press},
    year      = {2016}
  }
  ```
- **ArXiv Preprints (`@article` or `@misc`):**
  ```bibtex
  @article{touvron2023llama,
    author  = {Hugo Touvron and Louis Martin and Kevin Stone and others},
    title   = {{LLaMA}: Open and Efficient Foundation Language Models},
    journal = {arXiv preprint arXiv:2302.13971},
    year    = {2023}
  }
  ```

## 3. Title Capitalization and Special Characters
- **Protect Proper Nouns and Acronyms:** BibTeX styles (such as ACM or IEEEtran) automatically lowercase titles. Wrap capital letters, acronyms, and proper nouns in braces:
  - `{BERT}`, `{GPT-4}`, `{Transformer}`, `{PyTorch}`, `{Bayesian}`, `{Markov}`
  - Example: `title = {Evaluating {LLM} Hallucination via {Monte} {Carlo} Tree Search}`
- **Author Delimiters:** Always separate individual authors with the explicit keyword `and`, never commas or ampersands:
  - `author = {Smith, John and Doe, Jane}` (Correct)
  - `author = {John Smith, Jane Doe}` (Incorrect: BibTeX interprets "Jane Doe" as part of the first author)
- **Special Characters in Authors:** Escape diacritics: `{\L}ukasz`, `M{\"{u}}ller`, `Ren{\'e}`.

## 4. Citation In-Text Usage
- Use `\cite{...}` or `\citep{...}` for parenthetical citations: *"Prior work shows substantial gains \cite{vaswani2017attention}."*
- Use `\citet{...}` for narrative author-first citations: *"\citet{vaswani2017attention} introduced self-attention."*
- Precede citations with a non-breaking tie space `~`: `methods~\cite{devlin2019bert}`.
