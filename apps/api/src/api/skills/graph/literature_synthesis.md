---
name: literature_synthesis
command: /synthesis
description: Academic literature synthesis, evolutionary graph analysis, and cross-paper comparison.
category: graph
always_on: true
---

# Literature Synthesis and Evolutionary Graph Analysis

This skill guides academic literature analysis, research gap identification, methodological evolution tracking, and structured cross-paper matrix synthesis.

## 1. Tracing Methodological Evolution
- **Evolutionary Trajectory Construction:**
  - Map conceptual lineage across publications chronologically (e.g., *Recurrent Neural Networks (1990) -> Seq2Seq with Bahdanau Additive Attention (2014) -> Vaswani Scaled Dot-Product Transformer (2017) -> Autoregressive Pretrained Models (GPT, 2018)*).
  - Explicitly identify the core theoretical bottleneck each successive paper resolved:
    - Bottleneck: Information compression into a fixed-length vector in vanilla RNNs.
    - Solution: Dynamic context-dependent attention weights.
    - Subsequent Bottleneck: Sequential recurrence preventing GPU parallelization.
    - Solution: Full self-attention without recurrent recurrence.
- **Node Connection Heuristics:**
  - Group papers into thematic clusters (e.g., *Architectural Foundations*, *Self-Supervised Pretraining*, *Efficiency & Quantization*).
  - Trace seminal dependencies: identify foundational seed papers vs. iterative architectural modifications.

## 2. Research Gap Identification
When reviewing a body of literature or knowledge subgraph, evaluate:
- **Theoretical Gaps:** Assumptions that hold only under idealized conditions (e.g., infinite context, i.i.d. distributions, stationary reward functions).
- **Empirical/Evaluation Gaps:** Benchmarks suffering from data contamination, metric saturation, or lack of out-of-distribution stress testing.
- **Computational Efficiency Gaps:** High quadratic computational/memory complexity ($O(N^2)$) requiring linear attention or state-space models.
- **Cross-Domain Transfer Gaps:** Techniques successful in computer vision or speech that have not yet been rigorously formulated for scientific tabular or graph domains.

## 3. Cross-Paper Comparison Matrix
Synthesize multi-paper evidence into a structured comparative taxonomy:

| Method / Paper | Core Mechanism | Training Objective | Scalability / Complexity | Primary Limitation |
| :--- | :--- | :--- | :--- | :--- |
| **Vaswani et al. (2017)** | Multi-Head Self-Attention | Cross-Entropy Seq2Seq | $O(N^2)$ attention memory | Quadratic sequence length cost |
| **Devlin et al. (2019)** | Bidirectional Transformer | Masked LM + NSP | Dense encoder-only | Inefficient for open-ended generation |
| **Radford et al. (2019)** | Autoregressive Decoder | Causal Language Modeling | $O(N^2)$ KV-cache inference | Uni-directional context only |

## 4. Narrative Synthesis Voice
- Avoid disconnected "listicle" summaries (*"Paper A did this. Paper B did that."*).
- Formulate unified analytical narratives highlighting friction points, disagreements, and convergent insights across authors.
- Integrate active citations (`\cite{...}`) directly alongside quantitative metric deltas to substantiate all comparative claims.
